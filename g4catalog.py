"""
g4catalog.py - what this app can be asked, written down as data.

The interview is not a script. There is no page that knows the questions for
reactor physics, and none that knows them for creep or corrosion. Instead every
piece of physics describes itself here - what it can tell you, what it needs
first, and in what units - and the questions are worked out from those
descriptions at the moment they are needed.

That is the whole reason this file exists. Adding a capability entry gives the
app a new branch of questions and a new set of couplings without touching the
interview, the resolver or the file format. If a new phenomenon ever needs one
of those changed, the design is wrong and this is where it shows.

Five kinds of entry
-------------------
    Quantity    a physical quantity, its unit, and where it lives
    Capability  a phenomenon a user might want simulated, phrased their way
    Method      one way of computing a capability, at a stated cost and fidelity
    Engine      an external code, and the ways it may be used
    Criterion   an allowable to compare against, with its source
    StudyType   what to do with the model once it exists

Nothing here runs. There is no physics in this file: a Method names the block or
engine that would implement it and stops. Methods whose backend does not exist
yet carry `implemented=False`, and are listed rather than hidden - a catalog that
quietly omitted them would make the app look complete and leave the user to
discover the hole after choosing.

Units are SI unless the quantity says otherwise, and every quantity says.
"""

from g4system import Param

MODULE_VERSION = 7


# ===========================================================================
# Quantities
#
# The vocabulary. Two pieces of physics can only be connected automatically if
# they name the same thing the same way, so this registry is what makes coupling
# derivable rather than wired. `scope` says where a value lives; `kind` says how
# two contributions combine, which is the rule that decides whether a clash is a
# conflict or an ordinary sum.
# ===========================================================================

class Quantity:
    """One physical quantity the model can carry."""

    __slots__ = ("name", "unit", "scope", "kind", "help", "question",
                 "balance", "extensive", "components")

    SCOPES = ("region", "interface", "global")
    # state    - solved for; exactly one owner per region
    # source   - a rate or a load; contributions add
    # property - a material property; produced by one thing, read by many
    # derived  - reported, never integrated
    KINDS = ("state", "source", "property", "derived")

    def __init__(self, name, unit, scope="region", kind="state", help="",
                 question="", balance=False, extensive=None, components=1):
        self.name = name
        # How many numbers one value of it is: 1, or 6 for a symmetric tensor
        # in the order xx, yy, zz, xy, yz, xz. A tensor has no one number for a
        # body and no line through it, so it exists only as values at places
        # on a mesh, and nothing makes a scalar port or a profile of it.
        self.components = int(components)
        self.unit = unit
        self.scope = scope
        self.kind = kind
        self.help = help
        # Whether this quantity is a *conservation residual* - something that
        # ought to be zero, and whose distance from zero says how much the
        # model failed to account for. Marked rather than matched on the name,
        # because the run has to know which recorded signals to watch and a
        # name is not a contract. A converged answer whose interface balance
        # is open is converged onto the wrong thing, so the two travel out of
        # a run together.
        self.balance = bool(balance)
        # Whether this is an *amount* rather than a value at a point. It
        # decides what a `Field` of it means, and the two readings differ by
        # the number of cells: a distribution of watts is watts *per cell* and
        # its scalar is their sum, while a distribution of temperature is the
        # temperature *there* and its scalar is their average. Declaring one
        # and shaping the other produces a believable answer scaled by
        # however many cells the body happened to have - which is exactly the
        # kind of error that survives every check made of the physics.
        # `None` where it has not been decided, and then nothing is enforced.
        self.extensive = extensive
        # How a person would ask where this comes from. "What produces
        # heat_source in Core?" is the model's phrasing, not a question anybody
        # would say out loud, and a question nobody would say out loud is one
        # nobody can answer confidently.
        self.question = question

    def ask(self, where=None):
        place = "" if where in (None, "", "*") else f" in {where}"
        if self.question:
            return self.question.format(where=place).strip() + "?"
        return f"What produces {self.name}{place}?"

    def additive(self):
        return self.kind == "source"

    def label(self):
        return f"{self.name} [{self.unit}]" if self.unit else self.name

    def __repr__(self):
        return f"<Quantity {self.name}>"


def _q(*args, **kw):
    q = Quantity(*args, **kw)
    QUANTITIES[q.name] = q
    return q


QUANTITIES = {}

# -- thermal ---------------------------------------------------------------
_q("temperature", "K", "region", "state", "How hot each body is",
   question="What sets the temperature{where}", extensive=False)
_q("heat_source", "W", "region", "source", "Power deposited in a body",
   question="What is heating it{where}", extensive=True)
_q("heat_flux", "W/m2", "interface", "source", "Power crossing a contact",
   extensive=False)
# The same physics as heat_flux, integrated over the face rather than per unit
# of it. Both exist because conflating them is only invisible when the area
# happens to be one square metre: a slab a tenth of that reports ten times its
# real flux, and the number still looks like a heat flux.
_q("face_power", "W", "interface", "source",
   "Power crossing a contact, integrated over its area", extensive=True)
_q("conductivity", "W/m/K", "region", "property", "Thermal conductivity",
   question="What sets the thermal conductivity{where}")
_q("heat_capacity", "J/kg/K", "region", "property", "Specific heat")
_q("htc", "W/m2/K", "interface", "property", "Convective heat transfer coefficient")
_q("emissivity", "", "region", "property", "Surface emissivity, 0 to 1")
_q("melt_fraction", "", "region", "source", "Fraction melted")
_q("melted_mass", "kg", "region", "derived", "How much of it is liquid")

# -- matter ----------------------------------------------------------------
_q("moles", "mol", "region", "state", "Amount of each species present",
   question="What sets how much of each substance is there{where}")
_q("concentration", "mol/L", "region", "derived", "Species concentration")
_q("density", "g/cm3", "region", "property", "Bulk density")
_q("phase", "", "region", "derived", "Solid, liquid or gas")

# -- mechanics -------------------------------------------------------------
_q("stress_vm", "Pa", "region", "state", "Von Mises equivalent stress",
   question="What is loading it{where}")
_q("stress", "Pa", "region", "derived",
   "Stress tensor at each place, xx yy zz xy yz xz", components=6)
_q("strain", "", "region", "state", "Total strain, all mechanisms summed")
_q("strain_rate", "1/s", "region", "source", "Contributions to strain add",
   question="What is straining it{where}")
_q("displacement", "m", "region", "derived", "Deflection")
# The same answer at each place as three components, x y z in the mesh's own
# frame, where `displacement` keeps its magnitude for every reader it has; asked
# where something moves by it - the transport geometry following the body
# (stage 8, M1; Gate's ruling 3).
_q("displacement_vector", "m", "region", "derived",
   "Displacement at each place, x y z in the mesh's own frame", components=3)
_q("pressure", "Pa", "region", "state", "Internal or ambient pressure",
   question="What sets the pressure{where}")
_q("crack_length", "m", "region", "state", "Representative crack size")
_q("fatigue_usage", "", "region", "state", "Cumulative damage fraction, 1 = spent")
_q("applied_stress", "Pa", "region", "source",
   "Mechanical load applied from outside",
   question="What is pressing on it{where}")
_q("force", "N", "region", "source", "A force applied from outside",
   question="What is pushing on it{where}")
_q("yield_strength", "Pa", "region", "property", "Current yield strength")
_q("dbtt_shift", "K", "region", "state", "Ductile-to-brittle transition shift")

# -- fluids ----------------------------------------------------------------
_q("mass_flow", "kg/s", "interface", "state", "Flow between bodies",
   question="What is driving the flow{where}")
_q("velocity", "m/s", "region", "derived", "Bulk flow speed")
_q("void_fraction", "", "region", "state", "Vapour fraction in two-phase flow")
_q("chf_ratio", "", "region", "derived", "Margin to critical heat flux")
_q("air_concentration", "Bq/m3", "region", "derived", "Airborne concentration downwind")

# -- radiation -------------------------------------------------------------
_q("dose_rate", "Gy/s", "region", "source", "Total energy deposited per mass",
   question="What is irradiating it{where}")
_q("niel_rate", "Gy/s", "region", "source",
   "Non-ionising part only - never inferred from dose_rate",
   question="What is knocking atoms off their lattice sites{where}")
_q("dpa", "dpa", "region", "state", "Displacements per atom")
_q("defect_conc", "at.frac", "region", "state", "Vacancy and interstitial fractions")
_q("gas_produced", "mol", "region", "state", "Helium or fission gas generated")
_q("neutron_flux", "n/cm2/s", "region", "state", "Neutron flux, per energy group",
   question="What sets the neutron flux{where}")
_q("neutron_power", "", "region", "state",
   "Fission power relative to rated, and its delayed precursors",
   question="What sets the neutron power{where}")
_q("k_eff", "", "global", "state", "Effective multiplication factor")
# A live transport's own k and its standard deviation (stage 9, M1-3b): a check's number, recorded and read by nothing
# - k_eff keeps its one writer, and the reactivity is the model's.
_q("k_live", "", "global", "derived", "A live transport's own multiplication factor, a check read by nothing")
_q("k_live_sigma", "", "global", "derived", "The standard deviation of a live transport's own multiplication factor")
# Computed by the transport for the core it transports, by OpenMC's iterated
# fission probability method - never typed (stage 8, M2-6 (d)).
_q("beta_eff", "", "global", "derived", "Effective delayed neutron fraction")
_q("generation_time", "s", "global", "derived", "Neutron generation time")
_q("reactivity", "pcm", "global", "source", "Reactivity contributions add",
   question="What is changing the reactivity{where}")
_q("power_density", "W/m3", "region", "derived", "Fission power per volume",
   extensive=False)
_q("activity", "Bq", "region", "state", "Radionuclide inventory",
   question="What sets the radioactive inventory{where}")
_q("decay_heat", "W", "region", "source", "Power from decaying inventory")
_q("ambient_dose", "Sv/h", "region", "derived", "Dose rate to a person standing there")

# -- surfaces and ageing ---------------------------------------------------
_q("oxide_thickness", "m", "region", "state", "Grown corrosion layer")
_q("wall_loss", "m", "region", "state", "Metal consumed by corrosion")
_q("swelling", "", "region", "state", "Volumetric swelling fraction")
_q("grain_size", "m", "region", "state", "Mean grain diameter")
_q("phase_fraction", "", "region", "state", "Fraction transformed")

# -- electrical ------------------------------------------------------------
_q("voltage", "V", "region", "state", "Node voltage")
_q("current", "A", "interface", "state", "Current between nodes",
   question="What is driving the current{where}")
_q("resistivity", "ohm.m", "region", "property", "Electrical resistivity")
_q("carrier_lifetime", "s", "region", "state", "Minority carrier lifetime")
_q("state_of_charge", "", "region", "state", "Battery charge fraction, 0 to 1")

# -- control, reliability, money ------------------------------------------
_q("position", "cm", "region", "state",
   "Where a body is, when it does not stay put")
_q("control_signal", "", "global", "derived", "Controller output",
   question="What is controlling it{where}")
_q("trip_state", "", "global", "derived", "Whether a protective trip has fired")
_q("failure_rate", "1/s", "region", "source", "Hazard rate; contributions add")
_q("availability", "", "global", "derived", "Fraction of time in service")
_q("cost_rate", "currency/s", "global", "source", "Spend rate; contributions add")
_q("total_cost", "currency", "global", "state", "Accumulated cost")
_q("waste_mass", "kg", "global", "state", "Waste generated")

# -- mechanics, once something is solving for it ---------------------------
# Split from `strain` on purpose. Total strain is what a dimension changed by;
# creep strain is what will not come back when the load does, and only the
# second one consumes life. A model reporting one number for both cannot say
# whether a part has moved or been damaged.
_q("creep_strain", "", "region", "state", "Irreversible strain from creep")
_q("creep_life_fraction", "", "region", "state",
   "Creep life used, 1 = ruptured")
_q("creep_rate", "1/s", "region", "derived", "Instantaneous creep rate")
_q("time_to_rupture", "s", "region", "derived",
   "Time to creep rupture at the current stress and temperature")
_q("stress_relaxation", "Pa", "region", "derived",
   "Stress shed by creep, where the body is held to a strain")
_q("thermal_strain", "", "region", "derived", "Strain from expansion alone")
_q("stress_signed", "Pa", "region", "source",
   "Stress with its sign kept - compression closes a crack, tension opens it")
# The three principal directions of a gradient stress, reported as the worst
# cell's magnitude in each. Separate from `stress_vm` because they are what
# says *how* a body fails: a pellet cracks radially because its hoop stress is
# tensile at the rim, and a von Mises number cannot tell that from an axial
# one of the same size.
# A gap that a component's own expansion is closing. Reported because it is
# the thing the answer turns on: a fuel pin's centre temperature is decided
# more by how wide its gap currently is than by anything else about it, and a
# result that shows the temperature without the gap shows the effect without
# the cause.
# What a wall and the fluid against it exchange. `coolant_temperature` is the
# temperature the wall's convective face actually sees, which is neither the
# inlet nor the outlet: a stream that warms as it passes is somewhere between
# the two, and using either end puts the interface power out by the amount the
# fluid rose. `interface_power` is that exchange, published so the balance
# between the two sides can be checked rather than assumed.
_q("coolant_temperature", "K", "region", "derived",
   "The fluid temperature the wall's cooled face is exchanging against")
_q("wall_surface", "K", "region", "derived",
   "The wetted surface itself, which is not the outermost cell's centre")
_q("coolant_outlet", "K", "region", "derived",
   "What the stream leaves at, having picked the heat up")
_q("interface_power", "W", "region", "derived",
   "Power crossing from the solid into the fluid")
# What a reaction set does to the body it runs in, beyond changing what is in
# it. `reaction_heat` is the power an exothermic step is putting into the body;
# `rate_ratio` is how much faster the body really reacts than its own mean
# temperature says it does, which is the number that decides whether solving
# the chemistry locally was worth doing.
_q("reaction_heat", "W", "region", "derived",
   "Power the reactions are releasing - negative if they are absorbing it")
_q("composition_spread", "", "region", "derived",
   "Peak-to-trough concentration difference over the mean, worst species - 0 "
   "where the body is uniform, and the number that says whether holding one "
   "composition for it would have been an approximation or a mistake. A "
   "statement about this instant rather than a trend: a body that has "
   "depleted everywhere is uniform again, so it does not rise monotonically "
   "as the reaction gets faster")
_q("species_flux", "mol/s", "region", "derived",
   "Net material crossing the body's outer surfaces, summed over species")
_q("contact_pressure", "Pa", "interface", "derived",
   "What two surfaces press on each other with, once they have met")
_q("rate_ratio", "", "region", "derived",
   "The body's real reaction rate over the rate at its mean temperature - a "
   "temperature-spread diagnostic only, and not a test of whether the "
   "uniform-composition assumption holds")
_q("interface_balance", "", "region", "derived",
   "What the two sides of that interface disagree by, relative to what "
   "crosses it - zero by construction, and reported so that stays checkable",
   balance=True)
_q("joule_heat", "W", "region", "derived",
   "Electrical power dissipated in a body, summed over its cells",
   extensive=True)
_q("current_crowding", "", "region", "derived",
   "The largest current density in a body over its mean - 1 is an even share, "
   "and a hot metal core carrying less than its share shows as the cold cells "
   "going above it")
_q("energy_balance", "", "region", "derived",
   "What this body holds against what crossed into it, relative to the larger "
   "of the two - measured off the state rather than the derivative, so it is "
   "what the run did and not an identity",
   balance=True)
_q("species_balance", "", "region", "derived",
   "The worst chemical element's drift from the number of atoms this body "
   "started with, relative to how many that was - exactly zero in a closed "
   "body, whatever the reactions do",
   balance=True)
_q("energy_in", "J", "region", "derived",
   "Net heat that has crossed into this body since the run began, integrated "
   "alongside the physics")
_q("transfer_balance", "", "region", "derived",
   "What carrying values from one mesh of a body onto another gained or lost, "
   "relative to what was carried - the sum of an amount, or the integral of a "
   "density, where it arrived against where it left. Measured on the numbers "
   "that came back rather than assumed from the method",
   balance=True)
# Stage 6b: how much of a body's geometry the mesh an engine solves it on
# leaves out - the faceting of a curved surface, falling as the square of the
# mesh size. Per engine mesh, never per body: two engines meshing one body
# have two. A ratio, so it averages and never sums; and not a balance, since
# nothing about it ought to be zero.
_q("mesh_deficit", "", "region", "derived",
   "How much of the geometry's volume the elements an engine solves on leave "
   "out, relative to it: positive where the mesh encloses less than the "
   "geometry, below zero where it encloses more. Study 28's pin, whose mesh "
   "encloses 1.642 % less than its cylinder, reads +0.0164",
   extensive=False)
_q("gap_width", "m", "region", "derived",
   "How wide the gap against this body currently is")
_q("gap_conductance", "W/m2/K", "region", "derived",
   "What that gap currently conducts")
_q("gap_closed", "", "region", "derived",
   "1 once the surfaces have met and the width is the roughness floor - past "
   "which this models no contact pressure and no solid-to-solid conduction")
_q("stress_radial", "Pa", "region", "derived",
   "Peak stress through the thickness, zero at a free surface")
_q("stress_hoop", "Pa", "region", "derived",
   "Peak stress around the body - what opens a radial crack")
_q("stress_axial", "Pa", "region", "derived",
   "Peak stress along the body")
_q("stress_intensity", "Pa.m0.5", "region", "derived",
   "Stress intensity range at the crack tip")
_q("toughness", "Pa.m0.5", "region", "derived",
   "Fracture toughness, after whatever irradiation has done to it")
_q("toughness_margin", "", "region", "derived",
   "Fracture toughness over the stress intensity, 1 = about to run")
_q("yield_margin", "", "region", "derived", "Yield strength over stress")
_q("cycles_to_failure", "", "region", "derived",
   "Allowable cycles at the present amplitude")

# -- surfaces and matter changing -----------------------------------------
_q("corrosion_rate", "m/s", "region", "derived", "Metal or scale rate now")
_q("current_density", "A/m2", "region", "derived",
   "Corrosion or deposition current density")
_q("reaction_rate", "mol/s", "region", "derived", "Global reaction rate")
_q("transformation_rate", "1/s", "region", "derived", "Rate of transformation")
_q("release_fraction", "", "region", "derived", "Gas released over gas made")
_q("gas_pressure", "Pa", "region", "derived",
   "Pressure the released gas raises in the space it escapes into")
_q("recession_rate", "m/s", "region", "derived", "Surface receding by ablation")
_q("remaining_thickness", "m", "region", "derived", "What is left of a wall")

# -- fluids ----------------------------------------------------------------
_q("quality", "", "region", "derived", "Vapour mass fraction")
_q("wake_deficit", "", "region", "derived", "Velocity lost to upstream wakes")
_q("turbulence", "", "region", "source",
   "Turbulence intensity - what makes a load fluctuate rather than sit")
_q("power_output", "W", "region", "derived", "Useful power a body produces")
_q("release_rate", "Bq/s", "region", "derived", "Activity leaving per second")

# -- electrical ------------------------------------------------------------
_q("capacity_fade", "", "region", "state", "Capacity lost, 1 = nothing left")
_q("capacity_remaining", "A.h", "region", "derived", "Capacity still there")
_q("equivalent_cycles", "", "region", "derived", "Full cycles of throughput")
_q("resistance", "ohm", "region", "derived", "Resistance at this temperature")

# -- reliability -----------------------------------------------------------
_q("survival", "", "region", "state", "Probability it has not failed yet")
_q("shield_transmission", "", "region", "derived", "Fraction through a shield")

# -- biology ---------------------------------------------------------------
# Living tissue is another kind of matter, and these are what is asked of it.
# `dose` carries three slots rather than one because sublethal damage repairs
# while more arrives, and the repair state has to be integrated alongside.
_q("dose", "Gy", "region", "state", "Absorbed dose, with its repair state",
   question="What is irradiating it{where}")
_q("survival_fraction", "", "region", "derived", "Fraction of cells surviving")
_q("tcp", "", "region", "derived", "Tumour control probability")
_q("ntcp", "", "region", "derived", "Normal tissue complication probability")
_q("bed", "Gy", "region", "derived", "Biologically effective dose")
_q("membrane_potential", "", "region", "state",
   "Transmembrane potential and its gate, dimensionless",
   question="What is exciting it{where}")
_q("activation", "", "region", "derived", "Whether the tissue is depolarised")
_q("block_fraction", "", "region", "derived", "Channel occupied by a drug")
_q("conduction_velocity", "m/s", "region", "derived", "Wave speed in tissue")
_q("growth_rate", "1/s", "region", "derived", "Specific growth rate")
_q("metabolic_heat", "W", "region", "derived",
   "Heat a growing culture makes - what a jacket is sized on")

# -- resolved profiles -----------------------------------------------------
# A body with a stack or a slab under it holds many values where a lumped one
# holds a single number, and the extremes are what a limit is written against.
_q("temperature_max", "K", "region", "derived", "Hottest node in the stack")
_q("temperature_back", "K", "region", "derived", "Temperature at the far face")
_q("concentration_profile", "mol/L", "region", "state",
   "Concentration through the thickness")
_q("permeation_flux", "mol/m2/s", "region", "derived",
   "Species leaving the far face")
_q("wall_inventory", "mol/L.m", "region", "derived", "Held in the wall")
_q("position_demand", "cm", "region", "derived",
   "Where the formula asks a body to be, before the drive's speed limit")


def quantity(name):
    return QUANTITIES.get(name)


# ===========================================================================
# Applicability predicates
#
# A capability that is irrelevant to a body should never be offered for it, and
# that is most of what keeps the interview short. Predicates are named rather
# than written as expressions: a catalog is data, and data that can execute is a
# different and much worse thing.
# ===========================================================================

PREDICATES = {
    "always": lambda region, view: True,
    "has_matter": lambda region, view: region.has_matter,
    "solid": lambda region, view: region.phase == "solid",
    "fluid": lambda region, view: region.phase in ("liquid", "gas"),
    "liquid": lambda region, view: region.phase == "liquid",
    "gas": lambda region, view: region.phase == "gas",
    "closed_gas_reactor": lambda region, view: (
        region.phase == "gas" and not view.conduction and not view.moves),
    "aqueous": lambda region, view: region.aqueous,
    "metal": lambda region, view: region.metallic,
    "fissile": lambda region, view: region.fissile,
    "radioactive": lambda region, view: region.radioactive,
    "is_mesh": lambda region, view: region.mesh,
    "touches_something": lambda region, view: bool(region.touches),
    # a tube a found contact meets across its END: its radial profile has no
    # cell there (core finding F-7, R-212; g4regions.ends_met)
    "no_contact_across_its_end": lambda region, view: not region.ends_met,
    "isolated_thermal_profile": lambda region, view: (
        not view.conduction or not any(view.region(name) and view.region(name).has_matter
                                       for name in region.touches)),
    "several_regions": lambda region, view: len(view.regions) > 1,
}


def applies(predicate, region, view):
    fn = PREDICATES.get(predicate or "always")
    if fn is None:
        return False
    try:
        return bool(fn(region, view))
    except Exception:
        return False


# ===========================================================================
# Methods and capabilities
# ===========================================================================

TIERS = [
    ("screening", "Screening - simplified model; check its assumptions"),
    ("working", "Working - more detail; validate for your application"),
    ("reference", "Reference - specialist method; validation still required"),
]

COSTS = ["free", "seconds", "minutes", "hours"]

# Which tier to recommend for each level of rigor the user asked for.
RIGOR_TIER = {
    "sizing": "screening",
    "design": "working",
    "publication": "reference",
    "safety": "reference",
}

RIGOR_LEVELS = [
    ("sizing", "Rough sizing - I want to know if this is even close"),
    ("design", "Design work - numbers I will act on"),
    ("publication", "Publishable - I will have to defend these"),
    ("safety", "Safety or licensing case - somebody audits this"),
]


class Method:
    """One way of computing a capability."""

    def __init__(self, id, label, tier="working", cost="free", provides=(),
                 requires=(), params=(), limits="", backend="", engine="",
                 usage="per_step", applies_when=None, note=""):
        self.id = id
        self.label = label
        self.tier = tier
        self.cost = cost
        self.provides = list(provides)      # extra to the capability's own
        self.requires = list(requires)
        self.params = list(params)
        self.limits = limits                # shown verbatim on the contract page
        self.backend = backend              # block type it would instantiate
        self.engine = engine                # or the engine that would run it
        self.usage = usage                  # how that engine is used, if any
        self.applies_when = applies_when    # narrower than the capability's
        self.note = note
        self.capability = ""                # filled in when the catalog is built

    def ready(self):
        """
        Whether this can actually be built, as opposed to described.

        There is deliberately no flag behind this. A hand-written
        `implemented=True` drifted from reality on fourteen methods - the
        review page called them ready, the contract page said nothing was
        missing, and the compiler then refused to build the study. A fact that
        has to be maintained by hand will eventually be wrong, so this asks the
        registry that whoever builds things fills in.
        """
        return is_buildable(self.capability, self.id)

    # Kept as a name because the rest of the app and the docs use it; it is now
    # the same question, not a second answer to it.
    @property
    def implemented(self):
        return self.ready()

    def __repr__(self):
        return f"<Method {self.id}>"


# Backends that are not physics but a number the model holds. The compiler
# builds these directly, so a method using one is buildable without a domain.
STATED_BACKENDS = ("constant", "source_dose")

# Filled in at import by whatever can actually construct a method - g4domain
# registers every domain it defines. Kept as a registry rather than a flag
# because a flag drifts: `implemented=True` was hand-written on fourteen
# methods that no longer had anything behind them, and the review page went on
# reporting them ready until the compiler refused to build the study.
_BUILDABLE = set()


_REGISTERED = False


def register_backend(capability, method, provides=()):
    """
    Say that something can construct this capability by this method, and what
    it turns out to produce.

    The second half exists because the first half was not enough. A
    capability's `provides` list and its backend's `PROVIDES` are two
    hand-written copies of one fact, and they drifted the moment mechanics
    arrived: `creep` declared `strain_rate` while its backend produced
    `creep_life_fraction`, so a goal asking how much creep life was left
    resolved to nothing at all. The interview simply could not reach it.

    So whatever registers itself says what it produces, and that is merged in.
    A method with no backend keeps its declaration - that is the whole point of
    describing physics the app cannot yet do - but a method that *has* one can
    no longer under-declare it.
    """
    _BUILDABLE.add((capability, method))
    if not provides:
        return
    cap = CAPABILITY_BY_ID.get(capability)
    entry = cap.method(method) if cap else None
    if cap is None:
        return
    for quantity in provides:
        # On the capability, so a goal can find it at all; and on the method,
        # so the resolver can tell which of them actually produces it. Only the
        # first was recorded at first, which made every creep method look like
        # a provider of creep *life* - and a goal asking how much life was left
        # resolved to the strain law, which does not compute it.
        if quantity not in cap.provides:
            cap.provides.append(quantity)
        if entry is not None and quantity not in entry.provides:
            entry.provides.append(quantity)


def _ensure_registered():
    """
    Make sure whoever builds things has had a chance to say so.

    Without this the answer depends on import order: a caller that imported the
    catalog but not the domains would be told nothing can be built, which is
    both wrong and exactly the kind of wrong that looks like a data problem.
    """
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    try:
        import g4domain                       # registers itself on import
    except Exception:
        pass


def is_buildable(capability, method):
    _ensure_registered()
    if (capability, method) in _BUILDABLE:
        return True
    cap = CAPABILITY_BY_ID.get(capability)
    entry = cap.method(method) if cap else None
    if entry and entry.backend in STATED_BACKENDS:
        return True
    # Only explicit method outputs constitute an engine contract. Broad
    # capability outputs can include quantities belonging to another method.
    if not entry or not entry.engine or not entry.provides:
        return False
    import g4engine
    adapter_cls = (g4engine.Geant4Adapter if entry.engine == "geant4"
                   else g4engine.native_adapters().get(entry.engine))
    eng = engine(entry.engine)
    if adapter_cls is None or eng is None:
        return False
    outputs = set(adapter_cls.PRODUCES)
    return set(entry.provides) <= outputs & set(eng.produces(entry.usage))


def drift():
    """
    Backends registered for methods this catalog does not have.

    The old direction of this check - a method claiming a backend that did not
    exist - cannot happen any more, because there is no longer a claim to make.
    What can still happen is a domain registering itself under a name nobody
    offers, which would make it unreachable, so that is what is checked.
    """
    _ensure_registered()
    out = []
    for capability, method in sorted(_BUILDABLE):
        cap = CAPABILITY_BY_ID.get(capability)
        if cap is None:
            out.append(f"a backend is registered for capability "
                       f"{capability!r}, which is not in the catalog")
        elif cap.method(method) is None:
            out.append(f"a backend is registered for {capability}.{method}, "
                       f"which that capability does not offer")
    return out


class Capability:
    """A phenomenon a user might want simulated."""

    def __init__(self, id, label, field, question, provides=(), requires=(),
                 applies_when="has_matter", methods=(), off_means="",
                 keywords=(), timescale=None):
        self.id = id
        self.label = label
        self.field = field                  # grouping for the interview
        self.question = question            # asked in the user's words
        self.provides = list(provides)
        self.requires = list(requires)
        self.applies_when = applies_when
        self.methods = list(methods)
        self.off_means = off_means          # the consequence of leaving it out
        self.keywords = list(keywords)
        # The shortest time this phenomenon does anything in, in seconds, or
        # None where it has no inherent one.
        #
        # This is about the *macro* step, not the integrator: the ODE solver
        # subdivides adaptively and needs no help. What the macro step sets is
        # how often signals are recorded and how long an engine's inputs are
        # held, so a macro step longer than this means a transient that
        # happened is not merely inaccurate - it is absent, and the run says
        # nothing happened. Only filled in where the number is unarguable;
        # None means "not known", never "slow".
        self.timescale = timescale

    def method(self, id):
        for m in self.methods:
            if m.id == id:
                return m
        return None

    def applicable_methods(self, region, view):
        return [m for m in self.methods
                if m.applies_when is None or applies(m.applies_when, region, view)]

    def any_implemented(self):
        return any(m.implemented for m in self.methods)

    def __repr__(self):
        return f"<Capability {self.id}>"


FIELDS = [
    ("heat", "Heat"),
    ("mechanics", "Mechanics"),
    ("fluids", "Fluids"),
    ("chemistry", "Chemistry"),
    ("materials", "Materials"),
    ("nuclear", "Nuclear"),
    ("electrical", "Electrical"),
    ("environment", "Environment"),
    ("control", "Control and operation"),
    ("reliability", "Reliability"),
    ("economics", "Cost and waste"),
    ("biology", "Living systems"),
]


CAPABILITIES = [

    # -- heat ---------------------------------------------------------------
    Capability(
        "heat", "Temperature", "heat",
        "Does anything get hotter or colder, and does that matter?",
        provides=["temperature"], requires=["heat_source", "conductivity",
                                            "heat_capacity"],
        off_means="every body stays at the temperature you gave it",
        keywords=["temperature", "hot", "cool", "thermal"],
        methods=[
            Method("lumped", "One temperature per body, conduction across contacts",
                   "screening", "free", backend="region_field",
                   limits="No gradient inside a body. Split it into layers to "
                          "resolve one.",
                   requires=["heat_source"]),
            # Its settings are METHOD_PARAMS' "heat.stack_1d": `nodes` was
            # declared here as 20 over the table's 10 (stage 6b, M1b).
            Method("stack_1d", "Finite elements through a body's thickness",
                   "working", "seconds", backend="thermal_bar",
                   applies_when="no_contact_across_its_end",
                   limits="One direction: through the thickness, or from the "
                          "centre outward. A tube is solved as cylindrical "
                          "shells and a sphere as spherical ones, so a pellet "
                          "is not flattened into a slab; anything else is an "
                          "equivalent slab, and there is no lateral spreading "
                          "and no second direction. Conductivity and specific "
                          "heat may each vary with each cell's own "
                          "temperature. Heat crosses a contact into a named "
                          "face - read from the geometry where bodies nest "
                          "and share a radius, otherwise set `contact_face`, "
                          "since a body with a gradient has a near side and a "
                          "far side and nothing else in the model says which "
                          "is which. Zero face temperature means insulated. "
                          "Solved by the finite-element backend, g4fem, which "
                          "also carries transport_1d and joule_heating."
                          "spatial_1d on the same cells."),
            Method("fem", "Temperature from a supplied CalculiX case",
                   "reference", "minutes", engine="fem", applies_when="is_mesh",
                   provides=["temperature"],
                   limits="Reads temperature from a configured reference case. "
                          "Its mesh and heat loads must be defined in that case; "
                          "app geometry and heating loads are not automatically meshed "
                          "or translated to CalculiX boundary conditions. To have "
                          "the app mesh one of its own bodies and write the deck "
                          "itself, attach the `meshfem` engine instead - it needs "
                          "gmsh, and solves steady conduction in a primitive body "
                          "with its boundary faces named from where they are."),
        ]),

    Capability(
        "heat_load", "A heating power", "heat",
        "Is something heating it that the model need not work out?",
        provides=["heat_source"], requires=[], applies_when="has_matter",
        off_means="nothing heats it except what the model computes",
        keywords=["heater", "power", "watts", "heat load", "q"],
        methods=[
            Method("stated", "A heating power I state, in watts",
                   "screening", "free", backend="constant",
                   limits="A number you supplied. Nothing checks it against "
                          "anything, and it does not change as the model does."),
            Method("profile", "A power that follows a schedule",
                   "working", "free",
                   limits="Still a number you supplied, just a changing one."),
        ]),

    Capability(
        "convection", "Convective cooling", "heat",
        "Is anything cooled by a fluid moving past it?",
        provides=["htc"], requires=["temperature", "mass_flow"],
        off_means="surfaces exchange heat only by conduction and radiation",
        keywords=["cooling", "coolant", "convection", "forced", "natural"],
        methods=[
            Method("wall_film", "A stream against a wall's cooled face",
                   "working", "free", backend="convection.wall_film",
                   limits="Single phase, one direction, and the correlation "
                          "is Dittus-Boelter above Re 2300 with the laminar "
                          "constant below it - the transition is a step, not "
                          "a range. Fluid properties are constants, so a "
                          "channel long enough for them to change along it is "
                          "outside this. Boiling is two_phase, not this."),
            Method("correlation", "Standard correlation for the flow regime",
                   "working", "free", backend="coolant", 
                   limits="Correlations hold inside their Reynolds and Prandtl "
                          "range only. Outside it the number is confidently wrong."),
            Method("cfd", "Resolved flow field from a CFD run",
                   "reference", "hours", engine="cfd", usage="precompute",
                   limits="Needs a CFD code and a mesh."),
        ]),

    Capability(
        "radiative_exchange", "Radiative heat transfer", "heat",
        "Do hot surfaces radiate to each other or to the surroundings?",
        provides=["heat_flux"], requires=["temperature", "emissivity"],
        off_means="radiation carries no heat, which understates cooling above "
                  "about 700 K",
        keywords=["radiate", "emissivity", "glow", "vacuum"],
        methods=[
            Method("gray_ambient", "Grey body to a fixed ambient",
                   "screening", "free", backend="thermal_link",
                   limits="No view factors: every surface sees only the ambient."),
            Method("view_factors", "Grey enclosure with view factors",
                   "working", "seconds",
                   limits="Assumes diffuse grey surfaces."),
        ]),

    Capability(
        "phase_change", "Melting and boiling", "heat",
        "Does anything melt, freeze or boil?",
        provides=["melt_fraction"], requires=["temperature"],
        off_means="a body can be driven past its melting point and nothing happens",
        keywords=["melt", "freeze", "boil", "latent"],
        methods=[
            Method("enthalpy", "Enthalpy method with latent heat",
                   "working", "free",
                   limits="Homogeneous - no melt front is tracked."),
        ]),

    # -- mechanics ----------------------------------------------------------
    Capability(
        "thermal_stress", "Stress and strain", "mechanics",
        "Does it stretch, bend or build up stress?",
        provides=["stress_vm", "strain"], requires=["temperature"],
        applies_when="solid",
        off_means="nothing deforms, and no mechanical limit can be checked",
        keywords=["stress", "strain", "expansion", "deform", "bend"],
        methods=[
            Method("gradient_1d", "Stress from the temperature profile itself",
                   "working", "free", backend="thermal_stress.gradient_1d",
                   limits="Needs the body solved as a profile by heat.stack_1d "
                          "- a lumped body has no gradient to be stressed by. "
                          "The gradient term only: a body also held from "
                          "outside needs constrained_1d added, and the two "
                          "superpose. Elastic, and one direction through the "
                          "body."),
            Method("free_expansion", "Free thermal expansion, no restraint",
                   "screening", "free",
                   limits="Zero stress by construction - use it for movement, "
                          "not for strength."),
            Method("constrained_1d", "Constrained expansion between neighbours",
                   "working", "free",
                   limits="Uniaxial. No bending, no stress concentration."),
            Method("fem", "Finite element stress solve",
                   "reference", "minutes", engine="fem", applies_when="is_mesh",
                   limits="Needs a mesh and an external solver."),
        ]),

    Capability(
        "contact", "Contact between touching bodies", "mechanics",
        "What happens after two surfaces meet?",
        provides=["contact_pressure"], requires=["temperature"],
        applies_when="touches_something",
        off_means="a closing gap stops narrowing at its roughness and nothing "
                  "presses on anything: no contact pressure, no "
                  "solid-to-solid conduction, no change to the stress",
        keywords=["contact", "touch", "interference", "press", "gap closure",
                  "shrink fit", "pellet clad"],
        methods=[
            Method("elastic_1d", "Elastic interference fit, with its stress "
                                 "and its conductance",
                   "working", "free", backend="contact.elastic_1d",
                   applies_when="no_contact_across_its_end",
                   limits="Both bodies must be solved as profiles by "
                          "heat.stack_1d, and one must be inside the other. "
                          "Elastic only: a pressure past either body's yield "
                          "is one this keeps computing and the metal does "
                          "not. No friction, and no history - unloading "
                          "retraces loading exactly. The conductance is the "
                          "Cooper-Mikic-Yovanovich correlation for conforming "
                          "rough surfaces, added in parallel with the gas."),
        ]),

    Capability(
        "creep", "Creep", "mechanics",
        "Does it slowly deform under load at temperature?",
        provides=["strain_rate"], requires=["stress_vm", "temperature"],
        applies_when="solid",
        off_means="deformation stops as soon as the load stops changing",
        keywords=["creep", "sag", "long term", "deform"],
        methods=[
            # Its settings are METHOD_PARAMS' "creep.norton": an activation
            # energy declared here as 280 labelled kJ/mol won over the table's
            # 280e3 J/mol, and the domain reads J/mol - so a creep every door
            # made ran a thousand times too easy (stage 6b, M1b).
            Method("norton", "Norton power law with Arrhenius temperature",
                   "working", "free",
                   limits="Secondary creep only. No primary transient, no "
                          "tertiary run-away before rupture."),
            Method("larson_miller", "Larson-Miller rupture correlation",
                   "screening", "free",
                   limits="Gives time to rupture, not a strain history."),
        ]),

    Capability(
        "fatigue", "Fatigue", "mechanics",
        "Does cyclic loading use it up?",
        provides=["fatigue_usage"], requires=["stress_vm"],
        applies_when="solid",
        off_means="cycling costs nothing, so a component that would crack "
                  "appears to last forever",
        keywords=["fatigue", "cycles", "cyclic", "endurance"],
        methods=[
            Method("miner", "Cycle counting against an S-N curve",
                   "working", "free",
                   limits="Miner's rule ignores load order, which matters for "
                          "variable amplitude."),
        ]),

    Capability(
        "crack_growth", "Crack growth", "mechanics",
        "Does an existing flaw grow?",
        provides=["crack_length"], requires=["stress_vm"],
        applies_when="solid",
        off_means="flaws stay the size you assumed",
        keywords=["crack", "fracture", "flaw", "growth"],
        methods=[
            Method("paris", "Paris law from a starting flaw size",
                   "working", "free",
                   params=[Param("a0", "Initial flaw size", kind="float",
                                 default=1e-3, unit="m")],
                   limits="Linear elastic fracture mechanics: small scale "
                          "yielding only."),
        ]),

    Capability(
        "embrittlement", "Embrittlement", "mechanics",
        "Does irradiation or ageing make it brittle?",
        provides=["dbtt_shift", "yield_strength", "swelling"], requires=["dpa"],
        applies_when="metal",
        off_means="the material stays as tough as it started",
        keywords=["embrittle", "brittle", "dbtt", "toughness"],
        methods=[
            Method("hardening", "Hardening and transition shift from dose",
                   "working", "free", backend="swelling",
                   limits="Fitted to steels in a limited dose and temperature "
                          "window; extrapolation is not supported by the fit."),
        ]),

    # -- fluids -------------------------------------------------------------
    Capability(
        "flow_network", "Flow between bodies", "fluids",
        "Does fluid move from one place to another?",
        provides=["mass_flow", "pressure"], requires=[],
        applies_when="fluid",
        off_means="fluid stays where it is and carries no heat with it",
        keywords=["flow", "pump", "pipe", "circulate", "loop"],
        methods=[
            Method("resistance", "Pressure drop across hydraulic resistances",
                   "working", "free",
                   limits="Steady, incompressible, one-dimensional."),
            Method("natural_circulation", "Buoyancy-driven loop",
                   "working", "free", requires=["temperature"],
                   limits="Single phase. Loses validity once voiding starts."),
            Method("fmu", "A network model from another tool (FMI 2.0 Model Exchange)",
                   "working", "seconds", requires=["heat_source"],
                   limits="Its equations are the exporting tool's library's, and only what it publishes reaches "
                          "the model. Refused: anything but Model Exchange, an FMU with events (the block handles "
                          "none, whatever the FMU declares), "
                          "one whose derivative depends on its history. Needs FMPy, here or in .venv-engines."),
        ]),

    Capability(
        "two_phase", "Boiling", "fluids",
        "Does the coolant boil, and how close is it to burning out?",
        provides=["void_fraction", "chf_ratio"],
        requires=["heat_flux", "mass_flow"], applies_when="liquid",
        off_means="the coolant is assumed to stay liquid however hard it is heated",
        keywords=["boil", "chf", "dryout", "two phase", "void"],
        methods=[
            Method("correlation", "Void and critical heat flux correlations",
                   "working", "free",
                   limits="Correlation bands are wide. Treat the margin, not "
                          "the value, as the answer."),
        ]),

    Capability(
        "dispersion", "Release and dispersion", "environment",
        "If it gets out, where does it go?",
        provides=["air_concentration"], requires=["activity"],
        applies_when="always",
        off_means="a release is tracked as an amount, not as a concentration "
                  "anyone is exposed to",
        keywords=["release", "plume", "downwind", "dispersion", "leak"],
        methods=[
            Method("gaussian_plume", "Gaussian plume with a stability class",
                   "screening", "free",
                   limits="Flat terrain, steady wind, no buildings. A screening "
                          "tool, not a consequence assessment."),
        ]),

    # -- chemistry ----------------------------------------------------------
    Capability(
        "chemistry", "Chemical reactions", "chemistry",
        "Do the substances react with each other?",
        provides=["moles"], requires=["temperature"],
        off_means="composition only changes through radiolysis and transport",
        keywords=["react", "chemistry", "kinetics", "consume", "produce"],
        methods=[
            Method("kinetics", "Mass-action kinetics on your reaction set",
                   "working", "free", backend="region_field",
                   limits="One temperature and one composition per body - no "
                          "spur chemistry, and no gradients inside a body. "
                          "Where the heat method is solving a profile, "
                          "local_kinetics is the same rate law evaluated cell "
                          "by cell, and it is not the same answer."),
            Method("local_kinetics",
                   "The same rate law, at each cell's own temperature",
                   "working", "free", backend="chemistry.local_kinetics",
                   limits="Needs the body solved as a profile by heat.stack_1d. "
                          "The composition stays uniform through the body - "
                          "only the temperature varies - so this is the regime "
                          "where the reacting species mixes faster than heat "
                          "spreads. A species that does not mix would deplete "
                          "where it is hot and this would go on consuming it "
                          "there."),
            Method("cell_kinetics",
                   "The rate law on each cell's own material",
                   "working", "free", backend="chemistry.cell_kinetics",
                   requires=["temperature"],
                   limits="Needs species_field.cell_inventory on the body, "
                          "which needs heat.stack_1d. Each cell reacts with "
                          "what it holds and stops when that runs out, so "
                          "with no transport beside it this is the "
                          "diffusion-limited end of the range rather than a "
                          "general answer. The extent is a midpoint value for "
                          "a whole cell: a front thinner than one cell is a "
                          "front this smears over one."),
            Method("equilibrium", "Equilibrium speciation by energy minimisation",
                   "working", "seconds", engine="thermo", usage="per_step",
                   limits="Says where it ends up, never how long it takes."),
            Method("cantera", "Cantera closed gas reactor at every solver stage",
                   "working", "seconds", backend="cantera",
                   applies_when="closed_gas_reactor",
                   params=[Param("mechanism", "Cantera YAML mechanism", kind="text", default="")],
                   limits="Requires Cantera and all mechanism species. Owns gas composition and temperature. "
                          "Fixed volume, no flow or conduction; external heating is supported."),
        ]),

    Capability(
        "radiolysis", "Radiolysis", "chemistry",
        "Does radiation break the molecules apart?",
        provides=["moles"], requires=["dose_rate"],
        off_means="radiation heats but does not decompose anything",
        keywords=["radiolysis", "radical", "decompose", "g value"],
        methods=[
            Method("g_values", "Radical production at stated G values",
                   "working", "free", backend="region_field",
                   limits="G values already absorb the first microsecond, so "
                          "spur chemistry is out of scope by construction."),
        ]),

    Capability(
        "corrosion", "Corrosion", "chemistry",
        "Does the surface corrode away?",
        provides=["oxide_thickness", "wall_loss"],
        requires=["temperature"], applies_when="metal",
        off_means="walls keep their original thickness for ever",
        keywords=["corrode", "corrosion", "oxide", "rust", "wall loss",
                  "wall thinning", "thinning"],
        methods=[
            Method("parabolic", "Parabolic oxide growth law",
                   "screening", "free",
                   limits="Assumes a protective, adherent oxide. Breakaway "
                          "corrosion is not captured."),
            Method("electrochemical", "Mixed potential electrochemistry",
                   "working", "seconds", requires=["moles"],
                   limits="Needs a water chemistry model and a potential."),
        ]),

    Capability(
        "combustion", "Combustion", "chemistry",
        "Can it ignite or burn?",
        provides=["heat_source", "moles"], requires=["temperature"],
        applies_when="fluid",
        off_means="a flammable mixture simply sits there",
        keywords=["burn", "ignite", "combust", "fire", "explosion"],
        methods=[
            Method("global_rate", "Single-step global reaction rate",
                   "screening", "free",
                   limits="No flame structure, no ignition delay chemistry."),
            Method("detailed", "Detailed kinetic mechanism",
                   "reference", "minutes", engine="cantera",
                   limits="Needs an external kinetics library."),
        ]),

    # -- materials ----------------------------------------------------------
    Capability(
        "species_transport", "Species moving between bodies", "materials",
        "Do substances cross from one body into another?",
        provides=["moles"], requires=["moles"], applies_when="touches_something",
        off_means="each body keeps its own contents; nothing migrates",
        keywords=["diffuse", "diffusion", "migrate", "permeate", "transport"],
        methods=[
            Method("interface", "Fickian diffusion across shared interfaces",
                   "working", "free", backend="region_field",
                   limits="Driven by the difference between two well-mixed "
                          "bodies, not by a resolved gradient."),
            Method("profile_1d", "Resolved one-dimensional concentration profile",
                   "reference", "seconds", backend="diffusion1d",
                   limits="One direction only."),
        ]),

    Capability(
        "species_field", "Composition inside a body", "materials",
        "Does it matter where inside a body each substance is?",
        provides=["moles"], requires=["temperature"],
        applies_when="has_matter",
        off_means="each body holds one composition, mixed instantly "
                  "throughout itself",
        keywords=["depletion", "front", "profile", "local", "cell",
                  "diffusion", "gradient", "composition"],
        methods=[
            Method("cell_inventory",
                   "An inventory in every cell of the temperature mesh",
                   "working", "free", backend="species_field.cell_inventory",
                   limits="Needs the body solved as a profile by "
                          "heat.stack_1d, and shares that mesh. Holds the "
                          "amounts; reactions are chemistry.cell_kinetics and "
                          "movement between cells is transport_1d. A "
                          "depletion front is only as resolved as the mesh "
                          "under it."),
            Method("transport_1d",
                   "Conservative diffusion and flow between those cells",
                   "working", "free", backend="species_field.transport_1d",
                   limits="One direction, along the same cells the heat uses. "
                          "Fick's law with a stated diffusivity, which is the "
                          "dilute limit - a concentrated mixture where the "
                          "species interact needs a mixture law this does not "
                          "have. Flow is a stated velocity, not a solved "
                          "field: a stream's mass flow rate does not "
                          "determine a velocity inside a body."),
        ]),

    Capability(
        "material_state", "Properties that follow composition", "materials",
        "Do the material's properties change as it reacts?",
        provides=["conductivity"], requires=["moles", "temperature"],
        applies_when="has_matter",
        off_means="properties stay those of the mixture the body was made of, "
                  "however much of it has since turned into something else",
        keywords=["property", "mixture", "conductivity", "composition",
                  "constitutive"],
        methods=[
            Method("local_mixture",
                   "Conductivity and heat capacity from each cell's mixture",
                   "working", "free", backend="material_state.local_mixture",
                   limits="Needs species_field.cell_inventory on the body. "
                          "The mixture laws are the Wiener forms with mole "
                          "fractions standing in for volume fractions, which "
                          "is a bound only where the species take up the same "
                          "room per mole, and neither is a microstructure "
                          "model. Every species needs a value - "
                          "the inventory is taken to be the material, so a "
                          "trace species in a matrix that is not in the "
                          "inventory is outside this. Density, stiffness and "
                          "expansion do not follow composition, so a stress "
                          "solved beside it is still a constant-property "
                          "solution."),
        ]),

    Capability(
        "lattice_damage", "Displacement damage", "materials",
        "Does radiation knock atoms off their lattice sites?",
        provides=["dpa"], requires=["niel_rate"], applies_when="solid",
        off_means="irradiation deposits heat but leaves the lattice perfect",
        keywords=["dpa", "damage", "displacement", "lattice", "niel"],
        methods=[
            Method("niel_dpa", "NRT displacements from the non-ionising dose",
                   "working", "free", backend="region_field",
                   params=[Param("displacement_energy",
                                 "Displacement energy (0 = from the material)",
                                 kind="float", default=0.0, unit="eV")],
                   limits="Needs niel_rate. Feeding it total dose overstates "
                          "damage by orders of magnitude."),
        ]),

    Capability(
        "defect_kinetics", "Defect evolution", "materials",
        "Do the defects recombine, cluster or anneal out?",
        # Not `swelling`: rate theory here follows defect populations, and the
        # volume change they produce is computed from dose by the swelling
        # backend, under `embrittlement`. Advertising it in both places let a
        # goal for swelling resolve to a method that cannot answer it.
        provides=["defect_conc"], requires=["dpa", "temperature"],
        applies_when="solid",
        off_means="damage accumulates linearly and never heals",
        keywords=["defect", "vacancy", "anneal", "swell", "void"],
        methods=[
            Method("rate_theory", "Vacancy and interstitial rate theory",
                   "working", "free", backend="region_field",
                   limits="Mean field: no spatial correlation, no cascade "
                          "structure."),
        ]),

    Capability(
        "gas_release", "Gas generation and release", "materials",
        "Does gas build up inside it, and does it get out?",
        provides=["gas_produced", "pressure"], requires=["dpa", "temperature"],
        applies_when="solid",
        off_means="gas produced stays dissolved and applies no pressure",
        keywords=["helium", "fission gas", "bubble", "swell", "pressure"],
        methods=[
            Method("booth", "Booth diffusion to grain boundaries",
                   "working", "free",
                   limits="Equivalent-sphere grains; no bubble interconnection."),
        ]),

    Capability(
        "phase_transformation", "Phase change in a solid", "materials",
        "Does the microstructure transform?",
        provides=["phase_fraction"], requires=["temperature"],
        applies_when="solid",
        off_means="the microstructure you started with is the one you keep",
        keywords=["transform", "precipitate", "phase", "temper", "microstructure"],
        methods=[
            Method("jmak", "Johnson-Mehl-Avrami-Kolmogorov kinetics",
                   "working", "free",
                   limits="Isothermal fit applied through additivity; poor "
                          "across fast ramps."),
        ]),

    Capability(
        "grain_growth", "Grain growth", "materials",
        "Do the grains coarsen at temperature?",
        provides=["grain_size"], requires=["temperature"], applies_when="solid",
        off_means="grain size is frozen at its initial value",
        keywords=["grain", "coarsen", "recrystallise", "sinter"],
        methods=[
            Method("power_law", "Parabolic grain growth law",
                   "screening", "free",
                   limits="Pure material assumption; pinning by particles is "
                          "not modelled."),
        ]),

    # -- nuclear ------------------------------------------------------------
    Capability(
        "radiation_field", "Radiation reaching each body", "nuclear",
        "How much radiation lands where?",
        provides=["dose_rate", "niel_rate", "heat_source"], requires=[],
        applies_when="always",
        off_means="nothing is irradiated; chemistry and heat still run",
        keywords=["dose", "radiation", "beam", "irradiate", "flux"],
        methods=[
            Method("stated", "A dose rate I state, per body",
                   "screening", "free", backend="constant",
                   limits="No transport behind it. The number is exactly as "
                          "good as your estimate."),
            Method("attenuation", "Analytic attenuation from a source",
                   "screening", "free", backend="source_dose",
                   limits="Point source, exponential attenuation, no buildup "
                          "unless you supply a factor."),
            Method("geant4_table", "Geant4 once, tabulated for the whole run",
                   "working", "minutes", engine="geant4", usage="precompute",
                   provides=["dose_rate", "niel_rate", "heat_source"],
                   limits="Fixed once. If the material changes enough to change "
                          "transport, the table goes stale."),
            Method("geant4_live", "Geant4 every macro step",
                   "reference", "hours", engine="geant4", 
                   provides=["dose_rate", "niel_rate", "heat_source"],
                   limits="Statistical noise enters the model as a real signal. "
                          "The macro step is the coupling error."),
        ]),

    Capability(
        "neutronics", "Neutron flux and criticality", "nuclear",
        "What is the neutron population doing?",
        provides=["neutron_flux", "k_eff", "power_density", "neutron_power"],
        requires=["temperature"], applies_when="fissile",
        off_means="fission power is whatever you state, and does not respond "
                  "to temperature",
        keywords=["neutron", "flux", "critical", "keff", "reactor", "fission"],
        # The fastest delayed-neutron precursor group has lambda = 3.01/s,
        # so 0.33 s; the prompt jump is faster still. See g4domain.LAMBDA.
        timescale=0.1,
        methods=[
            Method("point_kinetics", "Point kinetics with reactivity feedback",
                   "screening", "free", 
                   backend="point_kinetics",
                   params=[Param("rated_power", "Rated power", kind="float",
                                 default=0.0, unit="W"),
                           Param("generation_time", "Neutron generation time",
                                 kind="float", default=2.0e-5, unit="s"),
                           Param("reference_temperature", "Reference temperature",
                                 kind="float", default=293.15, unit="K")],
                   limits="One lumped core. No spatial flux shape, so it cannot "
                          "see tilts or local peaking, and it is wrong wherever "
                          "the shape is the story. Its coefficients are only as "
                          "current as the last transport run behind them."),
            Method("few_group", "Few-group diffusion on the region mesh",
                   "working", "seconds",
                   limits="Diffusion theory fails near strong absorbers and "
                          "at boundaries."),
            Method("monte_carlo", "Monte Carlo transport",
                   "reference", "hours", engine="openmc",
                   provides=["neutron_flux", "k_eff", "power_density"],
                   limits="Needs an OpenMC reference model, matching region/material "
                          "mappings and continuous-energy data. k_eff requires an "
                          "eigenvalue case. Does not integrate lumped neutron power."),
        ]),

    Capability(
        "depletion", "Burnup and inventory", "nuclear",
        "How does the isotopic inventory change?",
        provides=["activity"], requires=["neutron_flux"],
        off_means="composition is fixed; nothing burns up and nothing builds in",
        keywords=["burnup", "depletion", "inventory", "isotope", "activation"],
        methods=[
            Method("bateman", "Bateman chains on the activation library",
                   "working", "seconds", backend="decay_chain",
                   limits="Cross sections are single-group unless you supply "
                          "a spectrum."),
            Method("mc_depletion", "Coupled Monte Carlo depletion",
                   "reference", "hours", engine="openmc", usage="post",
                   limits="Runs a configured depletion schedule once at the end. "
                          "Inventory is not carried through the app's macro steps; "
                          "this cannot drive transient burnup feedback."),
        ]),

    Capability(
        "decay_heat", "Decay heat", "nuclear",
        "How much heat keeps coming out after shutdown?",
        provides=["decay_heat"], requires=["activity"],
        off_means="power drops to zero the instant the source stops",
        keywords=["decay heat", "afterheat", "shutdown", "cooling"],
        methods=[
            Method("from_inventory", "Summed from the isotopic inventory",
                   "working", "free", backend="decay_chain",
                   limits="Only as complete as the inventory feeding it."),
            Method("standard_curve", "Standard decay heat curve",
                   "screening", "free",
                   limits="Fitted to one fuel type and irradiation history."),
        ]),

    Capability(
        "shielding_dose", "Dose to people", "nuclear",
        "How much dose does somebody standing there receive?",
        provides=["ambient_dose"], requires=["activity"],
        applies_when="always",
        off_means="the model tracks activity but never converts it to a dose "
                  "anybody receives",
        keywords=["shield", "dose", "worker", "public", "sievert"],
        methods=[
            Method("line_of_sight", "Attenuation along a line of sight",
                   "screening", "free", backend="attenuation",
                   limits="No scatter unless you supply a buildup factor."),
            Method("geant4_dose", "Geant4 transport to a phantom point",
                   "reference", "minutes", engine="geant4", usage="post",
                   limits="Needs Geant4 and a defined receptor position."),
        ]),

    # -- electrical ---------------------------------------------------------
    Capability(
        "joule_heating", "Electrical heating", "electrical",
        "Does current heat anything up?",
        provides=["heat_source"], requires=["current", "resistivity"],
        off_means="current flows without warming anything",
        keywords=["joule", "ohmic", "resistive", "heater", "current"],
        methods=[
            Method("resistive", "I squared R into the body",
                   "working", "free", backend="rc_circuit",
                   limits="Resistivity is taken as uniform in each body."),
            Method("spatial_1d", "The current on the body's own cells, and "
                                 "the heat it leaves where it went",
                   "working", "free", backend="joule_heating.spatial_1d",
                   limits="Needs heat.stack_1d. DC only - no skin effect - "
                          "and a current running either along the stack or "
                          "across it; a constriction that bends the current in "
                          "two dimensions is not representable."),
        ]),

    Capability(
        "semiconductor_damage", "Electronics degradation", "electrical",
        "Do the electronics degrade under radiation?",
        provides=["carrier_lifetime"], requires=["dose_rate", "niel_rate"],
        applies_when="solid",
        off_means="devices work identically at the end of life",
        keywords=["electronics", "tid", "displacement", "carrier", "device"],
        methods=[
            Method("lifetime_damage", "Carrier lifetime damage constant",
                   "working", "free", backend="carriers",
                   limits="Bulk lifetime only. Nothing about threshold shift "
                          "or single-event effects."),
        ]),

    Capability(
        "battery_ageing", "Battery ageing", "electrical",
        "Does the cell lose capacity over its life?",
        provides=["state_of_charge"], requires=["temperature"],
        off_means="capacity never fades",
        keywords=["battery", "cell", "capacity", "fade", "charge"],
        methods=[
            Method("empirical_fade", "Empirical calendar and cycle fade",
                   "screening", "free",
                   limits="Fitted to one chemistry and duty cycle."),
        ]),

    # -- control and operation ---------------------------------------------
    Capability(
        "control_loop", "Control", "control",
        "Is something actively held at a setpoint?",
        provides=["control_signal"], requires=[], applies_when="always",
        off_means="nothing regulates anything; the system runs open loop",
        keywords=["control", "setpoint", "pid", "regulate", "feedback"],
        # A controller is built to act faster than the thing it controls, so
        # it is never the slow part of a model that contains one.
        timescale=1.0,
        methods=[
            Method("pid", "PID controller on a measured quantity",
                   "working", "free", backend="pid",
                   limits="Linear controller; no anti-windup beyond a clamp."),
            Method("on_off", "On/off control with a deadband",
                   "screening", "free", backend="threshold",
                   limits="Chatters if the deadband is too narrow for the step."),
        ]),

    Capability(
        "motion", "Movement", "control",
        "Does anything move during the run - a rod, a level, a shutter?",
        provides=["position"], requires=[], applies_when="always",
        off_means="every body stays exactly where you placed it",
        keywords=["move", "rod", "insert", "withdraw", "position", "level",
                  "shutter", "actuator"],
        methods=[
            Method("scheduled", "A position I write as a function of time",
                   "screening", "free", backend="expression",
                   limits="Open loop. The body goes where the formula says "
                          "whether or not that makes sense for what the model "
                          "is doing."),
            Method("feedback", "Driven by something the model works out",
                   "working", "free", requires=["control_signal"],
                   limits="A body that moves changes the transport problem, so "
                          "Geant4 must be regenerated and rebuilt when it does - "
                          "much more expensive than re-running it."),
            Method("rate_limited", "Follows a demand, at no more than drive speed",
                   "working", "free", requires=["control_signal"],
                   limits="The rate limit is carried but not yet enforced; "
                          "nothing integrates the drive."),
        ]),

    Capability(
        "trips", "Trips and interlocks", "control",
        "Does anything shut it down automatically?",
        provides=["trip_state"], requires=[], applies_when="always",
        off_means="the system is allowed to run past every protective limit",
        keywords=["trip", "scram", "interlock", "protection", "shutdown"],
        # A trip that took a minute to act would not be a protective one.
        timescale=0.1,
        methods=[
            Method("threshold", "Trip when a quantity crosses a limit",
                   "working", "free", backend="threshold",
                   limits="Instrument delay and failure to act are not modelled "
                          "unless you add them."),
        ]),

    # -- reliability and money ---------------------------------------------
    Capability(
        "reliability", "Failure and availability", "reliability",
        "How often does it fail, and how much is it out of service?",
        provides=["failure_rate", "availability"], requires=[],
        applies_when="always",
        off_means="every component works perfectly for the whole run",
        keywords=["failure", "reliability", "availability", "maintenance", "mtbf"],
        methods=[
            Method("constant_rate", "Constant hazard rate per component",
                   "screening", "free",
                   limits="No wear-out, no infant mortality - the flat part of "
                          "the bathtub only."),
            Method("degradation_linked", "Hazard rate driven by model damage",
                   "working", "free",
                   requires=["fatigue_usage", "wall_loss"],
                   limits="Only as good as the mapping from damage to hazard, "
                          "which is usually fitted rather than derived."),
        ]),

    Capability(
        "cost", "Cost", "economics",
        "What does running this cost?",
        provides=["cost_rate", "total_cost"], requires=[], applies_when="always",
        off_means="the model says nothing about money",
        keywords=["cost", "money", "economics", "opex", "capex"],
        methods=[
            Method("itemised", "Rates per consumable, per outage, per unit energy",
                   "working", "free", requires=["availability"],
                   limits="Bookkeeping, not an economic model. No discounting "
                          "unless you supply a rate."),
        ]),

    Capability(
        "waste", "Waste", "economics",
        "How much waste comes out, and how does it classify?",
        provides=["waste_mass"], requires=["activity"], applies_when="always",
        off_means="activated and contaminated material is never counted",
        keywords=["waste", "disposal", "classification", "activation"],
        methods=[
            Method("inventory_based", "Classified from the isotopic inventory",
                   "working", "free",
                   limits="Classification thresholds are jurisdictional; check "
                          "the ones loaded are yours."),
        ]),

    # -- sources with a shape in time ---------------------------------------
    #
    # Every stated source used to be a constant, which quietly ruled out every
    # transient whose character is that the source stops: one particle hit, a
    # beam-off decay, a fractionated treatment, a charge and discharge cycle.
    # These are the same "a number I supply" answer with a clock attached.

    Capability(
        "dose_schedule", "A dose rate over time", "nuclear",
        "Is it irradiated to a schedule rather than steadily?",
        provides=["dose_rate"], requires=[], applies_when="has_matter",
        off_means="nothing irradiates it except what the model computes",
        keywords=["pulse", "beam", "fraction", "schedule", "shot", "burst"],
        methods=[
            Method("profile", "A dose rate that follows a schedule",
                   "screening", "free", backend="profile_source",
                   limits="A shape you supplied. Nothing checks it, and a "
                          "pulse narrower than the solver's step can be "
                          "stepped over - shorten dt if the pulse is the "
                          "answer."),
        ]),

    Capability(
        "flux_schedule", "A neutron flux over time", "nuclear",
        "Does the neutron flux follow a schedule?",
        provides=["neutron_flux"], requires=[], applies_when="has_matter",
        off_means="the flux is whatever else in the model produces one",
        keywords=["irradiation", "campaign", "cycle", "shutdown", "schedule"],
        methods=[
            Method("profile", "A flux that follows a schedule",
                   "screening", "free", backend="profile_source",
                   limits="A shape you supplied, not a transport result."),
        ]),

    Capability(
        "flow_schedule", "A coolant flow over time", "fluids",
        "Is the flow through it set from outside, on a schedule?",
        provides=["mass_flow"], requires=[], applies_when="has_matter",
        off_means="the flow is whatever the model works out, or nothing",
        keywords=["pump", "duty cycle", "load follow", "throttle", "flow rate",
                  "coastdown", "trip"],
        methods=[
            Method("profile", "A mass flow that follows a schedule",
                   "screening", "free", backend="profile_source",
                   limits="A shape you supplied. No pump curve, no inertia, so "
                          "a coastdown is whatever you drew rather than what "
                          "the rotating mass would give."),
        ]),

    Capability(
        "electrical_load", "A current", "electrical",
        "Is a current being driven through it?",
        provides=["current"], requires=[], applies_when="has_matter",
        off_means="no current flows unless something else drives one",
        keywords=["current", "amps", "charge", "discharge", "duty cycle"],
        methods=[
            Method("profile", "A current that follows a schedule",
                   "screening", "free", backend="profile_source",
                   limits="A shape you supplied. No circuit is solved, so "
                          "nothing checks the current against a voltage."),
        ]),

    # -- ablation ------------------------------------------------------------

    Capability(
        "ablation", "Ablation", "materials",
        "Does the surface survive by being carried away?",
        provides=["wall_loss"], requires=["temperature", "heat_source"],
        applies_when="solid",
        off_means="the surface stays where it is and all the heat goes inwards",
        keywords=["ablation", "recession", "heat shield", "char", "TPS",
                  "re-entry", "nozzle"],
        methods=[
            Method("surface_energy_balance",
                   "Recession from a surface energy balance",
                   "working", "free", backend="ablation",
                   limits="One effective heat of ablation stands for pyrolysis, "
                          "charring, oxidation and spallation together. It is "
                          "an arc-jet fit, not a property, and there is no "
                          "in-depth gradient in a lumped body."),
        ]),

    # -- living systems -----------------------------------------------------
    #
    # The catalog was written around engineering materials, which is why there
    # was no way to carry a dose the model computed through to what it does to
    # anything alive. These are screening models and say so; the point is that
    # the chain does not stop at the physics.

    Capability(
        "biological_response", "Dose response", "biology",
        "What does the dose do to the tissue?",
        provides=["dose", "survival_fraction"], requires=["dose_rate"],
        applies_when="has_matter",
        off_means="dose is reported as energy and never as an effect",
        keywords=["survival", "radiotherapy", "TCP", "cell kill", "biology",
                  "fractionation", "BED"],
        methods=[
            Method("linear_quadratic",
                   "Linear-quadratic survival, with repair during exposure",
                   "screening", "free", backend="linear_quadratic",
                   limits="Textbook constants, no hypoxia, no repopulation, no "
                          "cell cycle and no LET dependence - a proton's alpha "
                          "near the Bragg peak is not a photon's. For carrying "
                          "a computed dose through to an endpoint, not for "
                          "planning a treatment."),
        ]),

    Capability(
        "electrophysiology", "Excitable tissue", "biology",
        "Does an electrical wave travel through it?",
        provides=["membrane_potential"], requires=["moles"],
        applies_when="has_matter",
        off_means="the tissue is inert - no beat, no wave, no conduction",
        # An action potential is milliseconds wide.
        timescale=0.001,
        keywords=["heart", "action potential", "arrhythmia", "conduction",
                  "excitable", "nerve", "propagation"],
        methods=[
            Method("mitchell_schaeffer",
                   "Two-variable action potential, coupled across contacts",
                   "screening", "free", backend="mitchell_schaeffer",
                   limits="Two variables are not an ionic model: no calcium, no "
                          "potassium, no alternans mechanism, and u is not a "
                          "voltage in millivolts. It can show a conduction "
                          "block appear as a binding constant changes. It "
                          "cannot predict proarrhythmia."),
        ]),

    Capability(
        "population_dynamics", "A growing population", "biology",
        "Is something in it growing and eating?",
        provides=["moles"], requires=["moles", "temperature"],
        applies_when="has_matter",
        off_means="the biomass sits there as an inert species",
        keywords=["growth", "culture", "fermentation", "biomass", "monod",
                  "bioreactor", "microbial"],
        methods=[
            Method("monod", "Monod growth on a limiting substrate",
                   "working", "free", backend="monod",
                   limits="No product inhibition, no lag phase, no maintenance "
                          "metabolism, no oxygen limit, and no split between "
                          "viable and total biomass. Real reactors are usually "
                          "limited by mixing or oxygen, and neither is here."),
        ]),

    # -- wakes ---------------------------------------------------------------

    Capability(
        "conservation", "Whether the accounting closed", "reliability",
        "Did every accepted step account for the energy and matter it moved?",
        provides=["energy_balance", "species_balance", "energy_in"],
        requires=["temperature"],
        applies_when="always",
        off_means="the answer is reported without anything checking that the "
                  "run conserved what it was given",
        keywords=["conservation", "balance", "energy balance", "closure",
                  "residual", "accounting", "verification"],
        methods=[
            Method("ledger", "Integrate the boundary, compare it with what is "
                             "stored",
                   "working", "free", backend="conservation.ledger",
                   limits="Costs one state variable per body. The energy "
                          "residual needs a heat method to have stored "
                          "something; the element residual needs the species "
                          "to be nameable and every surface closed, and is "
                          "absent rather than wrong where they are not."),
        ]),

    Capability(
        "wake_field", "Wakes between machines", "fluids",
        "Does one machine stand in another's wake?",
        provides=["velocity", "power_output", "force", "turbulence"],
        requires=[],
        applies_when="always",
        off_means="every machine sees the free stream and none affects another",
        keywords=["wake", "wind farm", "array", "turbine", "spacing", "yield"],
        methods=[
            Method("jensen", "Jensen (Park) wake, wakes summed in quadrature",
                   "screening", "free", backend="jensen_wake",
                   limits="No turbulence, and turbulence is what drives the "
                          "fatigue - the load here follows the mean thrust "
                          "only and understates the damage. No meandering, no "
                          "partial waking, no deep-array effect."),
        ]),
]


CAPABILITY_BY_ID = {c.id: c for c in CAPABILITIES}

# Back-reference, so a method can answer for itself.
for _cap in CAPABILITIES:
    for _method in _cap.methods:
        _method.capability = _cap.id


# ===========================================================================
# The knobs, as data
#
# A method's `params` are what the interview can offer and what a study keeps:
# `g4interview` rebuilds a domain's params from this list, so a constant that
# is not declared here cannot be set from the app at all.
#
# They live in a table rather than inline with the methods for two reasons.
# There are a couple of hundred of them and threading them through the
# capability entries would bury the physics those entries describe; and a
# hundred Arrhenius prefactors are far easier to keep honest when they can be
# read against each other.
#
# What belongs here is the numbers that change the answer - an activation
# energy, a rate constant, a geometry factor. Numerical knobs that exist to
# keep an integrator happy are deliberately left out and keep their defaults;
# they survive a round trip because `Domain.params` no longer discards what it
# does not recognise.
# ===========================================================================

def _P(name, label=None, default=0.0, unit="", help="", kind="float",
       minimum=None, maximum=None, choices=None):
    return Param(name, label, kind=kind, default=default, unit=unit,
                 help=help, minimum=minimum, maximum=maximum, choices=choices)


# Constants that recur, written once so they cannot disagree with each other.
def _arrhenius(prefactor, pre_default, pre_unit, q_default, pre_help="",
               q_name="Q"):
    return [
        _P(prefactor, default=pre_default, unit=pre_unit, minimum=0.0,
           help=pre_help or "Rate at infinite temperature. A fit, not a "
                            "property - it comes from the tests on your own "
                            "material."),
        _P(q_name, "Activation energy", default=q_default, unit="J/mol",
           minimum=0.0,
           help="How steeply the rate rises with temperature. Roughly 100 "
                "kJ/mol doubles it every 20 K near 800 K."),
    ]


METHOD_PARAMS = {

    # -- mechanics ---------------------------------------------------------
    "contact.elastic_1d": [
        _P("roughness", "Surface roughness (RMS)", 1e-6, "m", minimum=0.0,
           help="The two surfaces combined. A machined surface is around a "
                "micron, a ground one a tenth of that. This is also the width "
                "the gap stops narrowing at, so it is what 'closed' means."),
        _P("asperity_slope", "Effective asperity slope", 0.1, "", minimum=0.0,
           help="How steep the peaks are, between about 0.05 and 0.15 for "
                "most machined surfaces. It sets how many of them touch at a "
                "given pressure."),
        _P("microhardness", "Microhardness of the softer surface", 0.0, "Pa",
           minimum=0.0,
           help="Roughly three times the yield strength. The contact "
                "conductance scales as (P/H)^0.95, so this is what says how "
                "much pressure it takes to flatten the asperities."),
    ],

    "thermal_stress.free_expansion": [
        _P("stress_free_temperature", "Stress-free temperature", 0.0, "K",
           "The temperature it was at when it carried no stress. A weld is "
           "stress-free near its solidus; a relieved vessel is stress-free at "
           "its operating temperature, and the difference is the whole "
           "answer. Zero takes the body's own starting temperature."),
        _P("section_area", "Section area", 0.0, "m2", minimum=0.0,
           help="What an applied force acts over. Left at zero, half the "
                "body's outer surface is used, which is crude."),
        _P("wall_thickness", "Wall thickness", 0.0, "m", minimum=0.0,
           help="Set this and a wall being eaten by corrosion raises the "
                "stress on what is left. Left at zero, the section is "
                "constant however much metal goes."),
        _P("expansion", "Thermal expansion", 0.0, "1/K", minimum=0.0,
           help="Overrides the material's own value. Zero uses the "
                "table; a material with none asks for one."),
        _P("youngs_modulus", "Young's modulus", 0.0, "Pa", minimum=0.0,
           help="Overrides the material's own value. Zero uses the "
                "table; where the body is held, a material with none asks "
                "for one."),
    ],
    "thermal_stress.gradient_1d": [
        _P("stress_free_temperature", "Stress-free temperature", 0.0, "K",
           "The temperature it was at when it carried no stress. Zero takes "
           "the body's own starting temperature."),
        _P("applied_direction", "Which way an applied load acts", "axial",
           kind="choice", choices=["axial", "hoop", "biaxial", "all"],
           help="An applied stress is added to the gradient stress component "
                "by component, with its sign, so it has to act along "
                "something. 'axial' is a rod pulled along its length, 'hoop' "
                "a ring under internal pressure, 'biaxial' both - a vessel "
                "wall - and 'all' is hydrostatic, which changes no von Mises "
                "at all because von Mises does not see it."),
        _P("expansion", "Expansion coefficient", 0.0, "1/K", minimum=0.0,
           help="Zero takes the material's own value at the body's mean "
                "temperature; a material with none asks for one."),
        _P("youngs_modulus", "Young's modulus", 0.0, "Pa", minimum=0.0,
           help="Zero takes the material's own; a material with none "
                "asks for one."),
        _P("poisson_ratio", "Poisson ratio", 0.0, "", minimum=0.0, maximum=0.95,
           help="Zero takes the material's own; a material with none "
                "asks for one."),
        _P("section_area", "Section area", 0.0, "m2", minimum=0.0),
        _P("yield_strength", "Yield strength", 0.0, "Pa", minimum=0.0,
           help="For the reported margin. Zero uses the material's "
                "own; a material with none reports no margin."),
    ],
    "thermal_stress.constrained_1d": [
        _P("stress_free_temperature", "Stress-free temperature", 0.0, "K",
           "The temperature it was at when it carried no stress. Zero takes "
           "the body's own starting temperature."),
        _P("constraint", "Constraint", 1.0, "", minimum=0.0, maximum=1.0,
           help="0 is free to expand, 1 is rigidly held. A vessel restrained "
                "by its own hoop is around 0.2; a coating on a substrate is "
                "near 1."),
        _P("biaxial", "Biaxial restraint", True, kind="bool",
           help="Held in two directions rather than one, which carries "
                "1/(1-nu) more stress - 43% more for steel."),
        _P("section_area", "Section area", 0.0, "m2", minimum=0.0),
        _P("wall_thickness", "Wall thickness", 0.0, "m", minimum=0.0,
           help="Set this and corrosion raises the stress on what is left."),
        _P("yield_strength", "Yield strength", 0.0, "Pa", minimum=0.0,
           help="For the reported margin. Zero uses the material's "
                "own; a material with none reports no margin."),
    ],
    "convection.wall_film": [
        _P("T_in", "Inlet temperature", 293.15, "K",
           "What the stream arrives at."),
        _P("mass_flow", "Mass flow", 0.0, "kg/s", minimum=0.0,
           help="Used where nothing in the model supplies one. Zero flow "
                "carries nothing away, which is the correct limit rather than "
                "an error."),
        _P("cp", "Fluid specific heat", 4182.0, "J/kg/K", minimum=1e-9),
        _P("area", "Wetted area", 0.0, "m2", minimum=0.0,
           help="Zero takes the area of the face the stream is against, from "
                "the geometry."),
        _P("h", "Film coefficient", 0.0, "W/m2/K", minimum=0.0,
           help="State this to skip the correlation. Zero works one out from "
                "the flow, which needs the four settings below."),
        _P("hydraulic_diameter", "Hydraulic diameter", 0.0, "m", minimum=0.0),
        _P("flow_area", "Channel flow area", 0.0, "m2", minimum=0.0),
        _P("fluid_conductivity", "Fluid conductivity", 0.0, "W/m/K",
           minimum=0.0,
           help="About 0.6 W/m/K for water at 300 K, 0.56 at 560 K, 0.03 for "
                "air."),
        _P("viscosity", "Dynamic viscosity", 0.0, "Pa.s", minimum=0.0,
           help="About 8.9e-4 Pa.s for water at 300 K and 9e-5 at 560 K."),
    ],
    "creep.norton": [
        _P("A", "Norton coefficient", 1e-10, "1/s", minimum=0.0,
           help="Creep rate at the reference stress and infinite temperature."),
        _P("n", "Stress exponent", 5.0, "", minimum=1.0, maximum=15.0,
           help="Around 5 for dislocation creep in a metal, nearer 1 where "
                "diffusion controls it."),
        _P("Q", "Activation energy", 280e3, "J/mol", minimum=0.0,
           help="Close to the self-diffusion energy for the alloy."),
        _P("sigma_ref", "Reference stress", 1e6, "Pa", minimum=1.0,
           help="What the stress is divided by before the power. 1 MPa means "
                "the coefficient is quoted per MPa."),
        _P("relaxation", "Relaxes the stress", False, kind="bool",
           help="For a body held to a fixed strain by something stiffer, "
                "where creep replaces elastic strain and the stress falls. "
                "The difference between a bolt that stays tight and one that "
                "does not."),
    ],
    "creep.larson_miller": [
        _P("lmp_a", "LMP intercept", 30000.0, "",
           help="The Larson-Miller parameter extrapolated to 1 MPa."),
        _P("lmp_b", "LMP slope", 5000.0, "",
           help="How far the parameter falls per decade of stress. LMP = a - "
                "b log10(sigma in MPa)."),
        _P("C", "Larson-Miller constant", 20.0, "", minimum=1.0, maximum=40.0,
           help="20 for most steels and superalloys. It is a fitting "
                "constant, not a property."),
    ],
    "fatigue.miner": [
        _P("cycles_per_second", "Cycle rate", 0.0, "1/s", minimum=0.0,
           help="How often the load swings. Nothing accumulates at zero."),
        _P("stress_amplitude", "Stress amplitude", 0.0, "Pa", minimum=0.0,
           help="Half the stress range. Leave at zero to take a fraction of "
                "the mean stress instead - there is no rainflow counting "
                "here, so the reduction from a real spectrum happens before "
                "this point."),
        _P("amplitude_fraction", "Amplitude as a fraction", 0.5, "",
           minimum=0.0, maximum=2.0,
           help="Used when no amplitude is stated."),
        _P("amplitude_from", "Amplitude driven by", "", kind="choice",
           choices=["", "turbulence"],
           help="'turbulence' takes the amplitude from the turbulence "
                "intensity another domain computed, which is what makes a "
                "waked machine the damaged one."),
        _P("gust_factor", "Gust factor", 3.0, "", minimum=0.0,
           help="Peak over standard deviation, when driven by turbulence."),
        _P("sigma_f", "Fatigue strength coefficient", 0.0, "Pa", minimum=0.0,
           help="Basquin's intercept. Zero takes 1.5x the yield strength, "
                "which is a screening estimate and no more."),
        _P("b", "Basquin exponent", -0.1, "", maximum=0.0,
           help="Around -0.1 for a metal. It must be negative."),
        _P("ultimate_strength", "Ultimate strength", 0.0, "Pa", minimum=0.0,
           help="Set it to apply a Goodman mean-stress correction, which "
                "makes the same swing worse under tension."),
    ],
    "crack_growth.paris": [
        _P("a0", "Starting flaw", 1e-3, "m", minimum=0.0,
           help="Not a crack anybody found - the largest one the inspection "
                "could have missed, which is what a damage tolerance case is "
                "built on."),
        _P("C", "Paris coefficient", 1e-12, "", minimum=0.0,
           help="Growth per cycle at 1 MPa.m^0.5."),
        _P("m", "Paris exponent", 3.0, "", minimum=1.0, maximum=8.0,
           help="Around 3 for steels, higher for brittle materials."),
        _P("Y", "Geometry factor", 1.12, "", minimum=0.1,
           help="1.12 for an edge crack in a wide plate, several for a crack "
                "at a nozzle corner. Nothing here works it out, and it is the "
                "largest source of error in the answer."),
        _P("cycles_per_second", "Cycle rate", 0.0, "1/s", minimum=0.0),
        _P("stress_range", "Stress range", 0.0, "Pa", minimum=0.0,
           help="The swing that drives the crack. Zero uses a fraction of "
                "whatever stress the model reached, which is what a thermal "
                "shock needs."),
        _P("range_fraction", "Range as a fraction", 1.0, "", minimum=0.0),
        _P("dK_threshold", "Threshold", 5e6, "Pa.m0.5", minimum=0.0,
           help="Below this the crack does not grow. Long-crack data only - "
                "short cracks grow below it."),
        _P("fracture_toughness", "Fracture toughness", 100e6, "Pa.m0.5",
           minimum=0.0, help="Unirradiated. The reported margin is against "
                             "this."),
        _P("toughness_per_dpa", "Toughness lost per dpa", 0.0, "1/dpa",
           minimum=0.0,
           help="Fractional loss per displacement per atom. This is what "
                "makes an old vessel different from a new one, and it is a "
                "fit to a surveillance programme."),
        _P("max_length", "Through-wall length", 0.0, "m", minimum=0.0,
           help="Growth stops here. Zero uses the body's own thickness."),
    ],

    # -- matter ------------------------------------------------------------
    "corrosion.parabolic": [
        _P("kp0", "Parabolic prefactor", 1e-6, "m2/s", minimum=0.0,
           help="Diffusion through the scale, at infinite temperature."),
        _P("Q", "Activation energy", 140e3, "J/mol", minimum=0.0),
        _P("k_linear", "Linear prefactor", 1e-3, "m/s", minimum=0.0,
           help="The surface reaction, in series with the diffusion. High "
                "makes it parabolic throughout - a protective scale. Low "
                "makes it linear for ever, which is the fluoride-salt case."),
        _P("Q_linear", "Linear activation energy", 0.0, "J/mol", minimum=0.0,
           help="Zero uses the same energy as the diffusion term."),
        _P("pilling_bedworth", "Pilling-Bedworth ratio", 1.6, "", minimum=0.1,
           help="How much bulkier the oxide is than the metal it consumed. "
                "Using the scale thickness as the wall loss overstates the "
                "damage by this factor."),
        _P("x0", "Starting scale", 0.0, "m", minimum=0.0),
    ],
    "corrosion.electrochemical": [
        _P("i0", "Exchange current density", 1e-3, "A/m2", minimum=0.0),
        _P("overpotential", "Overpotential", 0.1, "V",
           help="How far from equilibrium the surface is driven."),
        _P("tafel_slope", "Tafel slope", 0.12, "V/decade", minimum=0.001,
           help="Around 0.12 V for a one-electron step."),
        _P("Q", "Activation energy", 40e3, "J/mol", minimum=0.0,
           help="On the exchange current, which is where most of the "
                "temperature dependence of a wet rate lives."),
        _P("oxidant", "Oxidant species", "Dissolved oxygen", kind="text",
           help="What is consumed at the cathode."),
        _P("oxidant_body", "Oxidant comes from", "", kind="text",
           help="The body the reactant lives in - the water beside the pipe, "
                "not the metal. Blank means this body, which is right only "
                "for a fluid corroding its own container."),
        _P("oxidant_concentration", "Stated concentration", 0.26, "mol/m3",
           minimum=0.0,
           help="Used when the oxidant is not a species in the inventory. "
                "0.26 is air-saturated water."),
        _P("D", "Diffusivity", 2e-9, "m2/s", minimum=0.0),
        _P("boundary_layer", "Boundary layer", 1e-4, "m", minimum=1e-9,
           help="How far the reactant has to travel. Microns in a solid "
                "electrolyte, a hundred microns in a stirred liquid - and it "
                "is what decides whether the deposit is even or dendritic."),
        _P("n", "Electrons per oxidant", 4.0, "", minimum=1.0),
        _P("n_metal", "Electrons per metal atom", 2.0, "", minimum=1.0),
        _P("molar_mass", "Molar mass", 0.0, "kg/mol", minimum=0.0,
           help="Of the metal leaving. Zero uses the body's mean."),
        _P("area", "Reacting area", 0.0, "m2", minimum=0.0,
           help="Zero uses the body's outer surface."),
        _P("plating", "Deposits rather than dissolves", False, kind="bool",
           help="The same equation with the sign reversed."),
    ],
    "combustion.global_rate": [
        _P("fuel", "Fuel species", "", kind="text",
           help="What is consumed. Must be a species the model carries."),
        _P("oxidiser", "Oxidiser species", "", kind="text",
           help="Leave blank for a unimolecular decomposition, which is what "
                "a battery runaway is."),
        _P("product", "Product species", "", kind="text"),
        _P("A", "Pre-exponential", 1e10, "", minimum=0.0),
        _P("Ea", "Activation energy", 120e3, "J/mol", minimum=0.0,
           help="With the prefactor, this sets the onset temperature."),
        _P("heat_of_reaction", "Heat of reaction", 400e3, "J/mol", minimum=0.0,
           help="Per mole of fuel. Against the body's heat capacity this is "
                "the adiabatic temperature rise, and whether it runs away."),
        _P("order_fuel", "Order in fuel", 1.0, "", minimum=0.0),
        _P("order_oxidiser", "Order in oxidiser", 1.0, "", minimum=0.0),
        _P("oxidiser_per_fuel", "Oxidiser per fuel", 1.0, "", minimum=0.0),
        _P("product_per_fuel", "Product per fuel", 1.0, "", minimum=0.0),
    ],
    "phase_change.enthalpy": [
        _P("melting_point", "Melting point", 0.0, "K", minimum=0.0,
           help="Zero uses the material's own."),
        _P("latent_heat", "Latent heat", 3.0e5, "J/kg", minimum=0.0,
           help="Not a small correction: aluminium's is worth about 400 K of "
                "sensible heat."),
        _P("mushy_width", "Mushy range", 1.0, "K", minimum=0.1,
           help="A pure substance melts at a point, which no integrator can "
                "cross, so it is smeared over this much."),
        _P("solidus", "Solidus", 0.0, "K", minimum=0.0,
           help="Overrides the melting point and range together."),
        _P("liquidus", "Liquidus", 0.0, "K", minimum=0.0),
    ],
    "phase_transformation.jmak": [
        _P("k0", "Rate prefactor", 1e6, "1/s", minimum=0.0),
        _P("Q", "Activation energy", 150e3, "J/mol", minimum=0.0),
        _P("n", "Avrami exponent", 2.0, "", minimum=0.1, maximum=4.0,
           help="Between 1 and 4 depending on how it nucleates and grows."),
        _P("X0", "Starting fraction", 0.0, "", minimum=0.0, maximum=1.0),
        _P("start_temperature", "Starts above", 0.0, "K", minimum=0.0,
           help="Zero for no lower bound."),
        _P("stop_temperature", "Stops above", 0.0, "K", minimum=0.0,
           help="The transus. Zero for no upper bound."),
    ],
    "grain_growth.power_law": [
        _P("d0", "Starting grain size", 2e-5, "m", minimum=0.0),
        _P("k0", "Rate prefactor", 1e-4, "", minimum=0.0),
        _P("Q", "Activation energy", 250e3, "J/mol", minimum=0.0),
        _P("n", "Growth exponent", 2.0, "", minimum=1.0, maximum=5.0,
           help="2 for ideal growth, 3 or more where particles pin the "
                "boundaries - which is what a real alloy is designed to do."),
        _P("d_limit", "Limiting size", 0.0, "m", minimum=0.0,
           help="Where pinning stalls it. Zero means unbounded, which no real "
                "alloy is."),
    ],
    "gas_release.booth": [
        _P("production_rate", "Production rate", 0.0, "mol/s", minimum=0.0,
           help="Stated directly. Use this or the per-dpa yield, not both."),
        _P("appm_per_dpa", "Yield per dpa", 0.0, "appm/dpa", minimum=0.0,
           help="Helium from (n,alpha), as atomic parts per million per "
                "displacement per atom."),
        _P("D0", "Diffusivity prefactor", 1e-8, "m2/s", minimum=0.0),
        _P("Q", "Activation energy", 300e3, "J/mol", minimum=0.0),
        _P("grain_radius", "Equivalent sphere radius", 5e-6, "m",
           minimum=1e-9,
           help="Booth's equivalent sphere: the real grain structure replaced "
                "by spheres this size."),
        _P("free_volume", "Free volume", 0.0, "m3", minimum=0.0,
           help="Where the released gas collects. Zero reports no pressure "
                "rather than an infinite one."),
        _P("gas_temperature", "Gas temperature", 0.0, "K", minimum=0.0,
           help="Zero uses the body's own."),
    ],
    "ablation.surface_energy_balance": [
        _P("ablation_temperature", "Ablation onset", 2000.0, "K", minimum=0.0),
        _P("heat_of_ablation", "Heat of ablation", 1.5e7, "J/kg", minimum=1.0,
           help="One number standing for pyrolysis, charring, oxidation and "
                "spallation together. It is a fit to arc-jet tests, not a "
                "property, and it is where the uncertainty lives."),
        _P("emissivity", "Emissivity", 0.0, "", minimum=0.0, maximum=1.0,
           help="Zero uses the material's own. A surface at 2000 K radiates "
                "away most of what arrives."),
        _P("area", "Heated area", 0.0, "m2", minimum=0.0),
        _P("thickness", "Starting thickness", 0.0, "m", minimum=0.0,
           help="For reporting what is left. Zero uses the body's own."),
        _P("heat_flux", "Stated heat flux", 0.0, "W/m2", minimum=0.0,
           help="Zero takes the flux from whatever is heating the body."),
        _P("blowing_coefficient", "Blowing coefficient", 0.0, "", minimum=0.0,
           help="Mass leaving the surface thickens the boundary layer and "
                "reduces the heating that caused it. It is why an ablator "
                "beats the same mass of heat sink."),
    ],

    # -- fluids ------------------------------------------------------------
    "flow_network.resistance": [
        _P("mass_flow", "Stated flow", 0.0, "kg/s", minimum=0.0,
           help="Overrides the head and resistance together. Zero leaves "
                "the flow to them; a stopped pump is a pressure rise of "
                "zero."),
        _P("pressure_rise", "Pressure rise", 0.0, "Pa", minimum=0.0,
           help="What the pump supplies."),
        _P("K", "Loss coefficient", 10.0, "", minimum=1e-9,
           help="Everything in the path, added up."),
        _P("flow_area", "Flow area", 0.0, "m2", minimum=0.0),
        _P("density", "Fluid density", 0.0, "kg/m3", minimum=0.0,
           help="What is flowing, not what it flows past. Zero uses the "
                "body's own, which is right only for a body made of its own "
                "coolant - and wrong by a thousand when the coolant is air."),
    ],
    "flow_network.fmu": [
        _P("fmu", "FMU file", "", kind="text",
           help="An FMI 2.0 Model Exchange FMU; a path from the app's folder or absolute."),
        _P("heat_input", "Its heat input", "", kind="text",
           help="The FMU input, in W, fed with the heat put into this body by the model. Blank feeds none."),
        _P("mass_flow_output", "Its flow output", "", kind="text",
           help="The FMU output, in kg/s, published as this body's mass flow."),
        _P("heat_in_output", "Its heat in", "", kind="text",
           help="The FMU output, in W, of the heat it takes in - for the energy balance."),
        _P("heat_out_output", "Its heat out", "", kind="text",
           help="The FMU output, in W, of the heat it gives off - for the energy balance."),
        _P("stored_output", "Its energy held", "", kind="text",
           help="The FMU output, in J, of the energy it holds - for the energy balance."),
        _P("boundary_output", "Its boundary enthalpy", "", kind="text",
           help="The FMU output, in W, of enthalpy carried in across its boundary - for the energy balance."),
        _P("where", "Runs", "auto", kind="choice", choices=["auto", "process", "worker"],
           help="In this process when its Python has FMPy (auto), or in a worker under .venv-engines."),
        _P("timeout", "Worker timeout", 60.0, "s", minimum=1.0,
           help="How long one answer from the worker may take before the FMU is refused."),
    ],
    "flow_network.natural_circulation": [
        _P("hot", "Hot body", "", kind="text",
           help="Blank uses this body."),
        _P("cold", "Cold body", "", kind="text",
           help="Blank uses the stated cold temperature."),
        _P("cold_temperature", "Cold temperature", 293.15, "K"),
        _P("height", "Loop height", 0.0, "m", minimum=0.0,
           help="The thermal centre separation. Zero estimates it from the "
                "body."),
        _P("K", "Loss coefficient", 10.0, "", minimum=1e-9),
        _P("flow_area", "Flow area", 0.0, "m2", minimum=0.0),
        _P("beta", "Expansion coefficient", 0.0, "1/K", minimum=0.0,
           help="Of the fluid. Zero estimates it from the body."),
        _P("density", "Fluid density", 0.0, "kg/m3", minimum=0.0,
           help="What is flowing, not what it flows past. Zero uses the "
                "body's own, which is right only for a body made of its own "
                "coolant."),
    ],
    "two_phase.correlation": [
        _P("saturation_temperature", "Saturation temperature", 373.15, "K",
           minimum=0.0),
        _P("latent_heat", "Latent heat", 2.257e6, "J/kg", minimum=0.0),
        _P("liquid_density", "Liquid density", 0.0, "kg/m3", minimum=0.0,
           help="Zero uses the body's own."),
        _P("vapour_density", "Vapour density", 0.6, "kg/m3", minimum=0.0),
        _P("surface_tension", "Surface tension", 0.0589, "N/m", minimum=0.0),
        _P("slip_ratio", "Slip ratio", 1.0, "", minimum=1.0,
           help="How much faster the vapour travels than the liquid."),
        _P("heated_area", "Heated area", 0.0, "m2", minimum=0.0),
    ],
    "dispersion.gaussian_plume": [
        _P("release_fraction_per_second", "Release fraction", 0.0, "1/s",
           minimum=0.0,
           help="Of the inventory, per second. A leak that shrinks as the "
                "inventory decays does the right thing on its own."),
        _P("release_rate", "Stated release rate", 0.0, "Bq/s", minimum=0.0,
           help="Overrides the fraction."),
        _P("wind_speed", "Wind speed", 3.0, "m/s", minimum=0.1),
        _P("distance", "Distance downwind", 1000.0, "m", minimum=1.0),
        _P("release_height", "Release height", 10.0, "m", minimum=0.0),
        _P("stability", "Stability class", "D", kind="choice",
           choices=["A", "B", "C", "D", "E", "F"],
           help="Pasquill class: A is a sunny afternoon, F a still night. F "
                "is the one that concentrates a plume."),
    ],
    "wake_field.jensen": [
        _P("wind_speed", "Free stream", 9.0, "m/s", minimum=0.1),
        _P("rotor_diameter", "Rotor diameter", 120.0, "m", minimum=1.0),
        _P("Ct", "Thrust coefficient", 0.75, "", minimum=0.0, maximum=0.99),
        _P("Cp", "Power coefficient", 0.45, "", minimum=0.0, maximum=0.59,
           help="Betz's limit is 0.593."),
        _P("wake_decay", "Wake decay", 0.05, "", minimum=0.001,
           help="How fast the wake spreads. 0.04 offshore, 0.075 onshore."),
        _P("turbulence_intensity", "Ambient turbulence", 0.08, "",
           minimum=0.0,
           help="What the front machine sees. The added turbulence inside a "
                "wake is computed, and it is what actually drives fatigue."),
        _P("air_density", "Air density", 1.225, "kg/m3", minimum=0.0),
        _P("rated_power", "Rated power", 0.0, "W", minimum=0.0,
           help="Output is capped here. Zero for no cap."),
        _P("wind_axis", "Wind along", "x", kind="choice",
           choices=["x", "y", "z"]),
    ],

    # -- electrical --------------------------------------------------------
    "joule_heating.resistive": [
        _P("resistivity", "Resistivity", 0.0, "ohm.m", minimum=0.0,
           help="Zero uses the material's own."),
        _P("alpha_resistivity", "Temperature coefficient", 0.0, "1/K",
           help="Positive in a metal, which is what makes joule heating a "
                "runaway risk. Negative where conduction improves when hot."),
        _P("reference_temperature", "Reference temperature", 293.15, "K"),
        _P("length", "Current path length", 0.0, "m", minimum=0.0),
        _P("section_area", "Section area", 0.0, "m2", minimum=0.0),
    ],
    "joule_heating.spatial_1d": [
        _P("direction", "Current runs", "along", kind="choice",
           choices=["along", "through"],
           help="Along the conductor while heat leaves through it - a busbar, "
                "a wire - puts the cells in parallel, and the current avoids "
                "the hot core. Through the body puts them in series, and the "
                "heat concentrates where it is hot."),
        _P("drive", "Driven by", "current", kind="choice",
           choices=["current", "voltage"],
           help="A stated current makes a metal dissipate more as it warms, "
                "and past a critical current there is no steady state. A "
                "stated voltage makes it dissipate less, and it settles."),
        _P("voltage", "Voltage", 0.0, "V", minimum=0.0,
           help="Across the conductor, when it is voltage-driven."),
        _P("resistivity", "Resistivity", 0.0, "ohm.m", minimum=0.0,
           help="Zero uses the material's own."),
        _P("alpha_resistivity", "Temperature coefficient", 0.0, "1/K",
           help="Positive in a metal. It is what makes the hot cells matter."),
        _P("reference_temperature", "Reference temperature", 293.15, "K"),
        _P("conductor_length", "Conductor length", 0.0, "m", minimum=0.0,
           help="How far the current runs, when it runs along the body. Zero "
                "takes a cylinder's own length."),
    ],
    "battery_ageing.empirical_fade": [
        _P("capacity_Ah", "Nameplate capacity", 50.0, "A.h", minimum=1e-6),
        _P("initial_soc", "Starting charge", 0.8, "", minimum=0.0, maximum=1.0),
        _P("calendar_B0", "Calendar rate", 0.02, "1/sqrt(day)", minimum=0.0,
           help="Fade goes as the square root of time - the same self-"
                "limiting law as a protective oxide, for the same reason."),
        _P("Ea", "Activation energy", 50e3, "J/mol", minimum=0.0,
           help="Ten degrees is roughly a factor of two, which is why the "
                "fade cannot be tabulated against a duty cycle in advance."),
        _P("soc_exponent", "Charge exponent", 1.0, "", minimum=0.0,
           help="How much worse it is to sit full."),
        _P("cycle_fade_per_cycle", "Fade per full cycle", 2e-4, "",
           minimum=0.0,
           help="Cycling fade is what kills a cell that works; calendar fade "
                "kills one that sits. A pack sized on one of them is sized "
                "wrong."),
        _P("cycles_per_second", "Stated cycle rate", 0.0, "1/s", minimum=0.0,
           help="Equivalent full cycles per second, for a lifetime run that "
                "cannot resolve the duty cycle producing them. Used only "
                "where no current is supplied."),
    ],
    "reliability.constant_rate": [
        _P("failure_rate", "Failure rate", 1e-8, "1/s", minimum=0.0,
           help="The flat part of the bathtub."),
        _P("activation_energy", "Activation energy", 0.0, "eV", minimum=0.0,
           help="Set it and the hazard becomes Arrhenius in whatever "
                "temperature the model reaches - which is how "
                "electromigration and dielectric breakdown are quoted, and "
                "why the hazard belongs inside the thermal model."),
        _P("reference_temperature", "Quoted at", 358.15, "K", minimum=1.0),
    ],
    "reliability.degradation_linked": [
        _P("failure_rate", "Base failure rate", 1e-8, "1/s", minimum=0.0),
        _P("activation_energy", "Activation energy", 0.0, "eV", minimum=0.0),
        _P("reference_temperature", "Quoted at", 358.15, "K", minimum=1.0),
        _P("a_fatigue", "Fatigue multiplier", 10.0, "", minimum=0.0,
           help="How much a unit of fatigue usage multiplies the hazard. "
                "Nothing derives these - they come from field data on that "
                "population, or they are an opinion."),
        _P("b_corrosion", "Corrosion multiplier", 10.0, "", minimum=0.0),
        _P("c_creep", "Creep multiplier", 10.0, "", minimum=0.0),
        _P("corrosion_allowance", "Corrosion allowance", 0.0, "m",
           minimum=0.0,
           help="What the multiplier is measured against. Zero uses the "
                "body's own thickness."),
    ],

    # -- living systems ----------------------------------------------------
    "biological_response.linear_quadratic": [
        _P("alpha", "Alpha", 0.3, "1/Gy", minimum=0.0),
        _P("beta", "Beta", 0.03, "1/Gy2", minimum=0.0,
           help="The ratio alpha/beta is what a treatment is planned on: "
                "about 10 Gy for a tumour, 3 or less for late-responding "
                "normal tissue. That difference is the therapeutic window."),
        _P("repair_half_life", "Repair half-life", 1800.0, "s", minimum=1.0,
           help="How fast sublethal damage repairs during and between "
                "fractions. It is what makes protraction come out right "
                "without anybody choosing a G factor."),
        _P("clonogens", "Clonogens", 1e7, "", minimum=1.0,
           help="How many cells have to be killed for control."),
        _P("ntcp_d50", "Complication BED50", 0.0, "Gy", minimum=0.0,
           help="The biologically effective dose at which half of normal "
                "tissues complicate. Zero reports no complication "
                "probability rather than a meaningless one."),
        _P("ntcp_gamma", "Complication steepness", 2.0, "", minimum=0.1),
    ],
    "electrophysiology.mitchell_schaeffer": [
        _P("tau_in", "Inward time constant", 0.003, "s", minimum=1e-6,
           help="The fast current that makes the upstroke. A blocker slows "
                "it, and that is how a binding constant becomes a conduction "
                "velocity."),
        _P("tau_out", "Outward time constant", 0.10, "s", minimum=1e-6),
        _P("tau_open", "Gate opening", 0.13, "s", minimum=1e-6),
        _P("tau_close", "Gate closing", 0.15, "s", minimum=1e-6,
           help="With tau_open this sets the refractory period, and so "
                "whether an early beat propagates or blocks."),
        _P("u_gate", "Gate threshold", 0.13, "", minimum=0.0, maximum=1.0),
        _P("gap_conductance", "Gap conductance", 0.0, "", minimum=0.0,
           help="Coupling between bodies that touch. It is what makes a row "
                "of cells a cable rather than a row of cells."),
        _P("drug", "Blocker species", "", kind="text",
           help="A species in the inventory. Its occupancy of the channel "
                "scales the inward time constant."),
        _P("Kd", "Dissociation constant", 1e-6, "mol/L", minimum=0.0),
        _P("block_effect", "Block effect", 3.0, "", minimum=0.0,
           help="How much a fully occupied channel slows the upstroke."),
        _P("pace", "Paced bodies", "", kind="text",
           help="Comma separated. Where the stimulus is applied."),
        _P("period", "Pacing period", 1.0, "s", minimum=1e-6),
        _P("stimulus", "Stimulus strength", 0.3, "", minimum=0.0),
        _P("stimulus_width", "Stimulus width", 0.005, "s", minimum=1e-9),
        _P("first_beat", "First beat at", 0.01, "s", minimum=0.0),
        _P("beats", "Number of beats", 0.0, "", minimum=0.0,
           help="Zero paces for the whole run."),
        _P("peak_tension", "Peak active tension", 0.0, "Pa", minimum=0.0,
           help="A stand-in a mechanics model can read. It is proportional "
                "to the action potential, not a cross-bridge model."),
        _P("reference_velocity", "Unblocked velocity", 0.5, "m/s",
           minimum=0.0, help="For the reported conduction velocity."),
    ],
    "population_dynamics.monod": [
        _P("biomass", "Biomass species", "Biomass", kind="text"),
        _P("substrate", "Substrate species", "Substrate", kind="text"),
        _P("mu_max", "Maximum growth rate", 3e-4, "1/s", minimum=0.0),
        _P("Ks", "Half-saturation", 0.05, "mol/L", minimum=1e-12,
           help="Growth saturates above this and goes linear below it, which "
                "is the shape every batch fermentation has."),
        _P("yield_coefficient", "Yield", 0.4, "", minimum=1e-9,
           help="Biomass made per substrate consumed."),
        _P("death_rate", "Death rate", 0.0, "1/s", minimum=0.0),
        _P("heat_per_mol", "Metabolic heat", 0.0, "J/mol", minimum=0.0,
           help="Per mole of substrate. At high cell density this is what "
                "sizes the cooling, and the peak lasts about one doubling "
                "time in a run of twenty."),
        _P("Ea", "Activation energy", 0.0, "J/mol", minimum=0.0,
           help="Zero holds the growth rate independent of temperature."),
        _P("reference_temperature", "Quoted at", 310.15, "K", minimum=1.0),
    ],

    # -- nuclear -----------------------------------------------------------
    "decay_heat.standard_curve": [
        _P("rated_power", "Power while operating", 0.0, "W", minimum=0.0,
           help="What it ran at, not what it makes now."),
        _P("irradiation_time", "Time at power", 3.156e7, "s", minimum=1.0,
           help="How long it ran matters as much as how long ago it stopped: "
                "the long-lived part only builds up if there was time."),
        _P("cooling_time", "Cooled for", 0.0, "s", minimum=0.0,
           help="Before the clock starts. Fifty years in a pond, say."),
    ],
    "decay_heat.from_inventory": [
        _P("mean_decay_energy", "Mean decay energy", 0.4, "MeV", minimum=0.0,
           help="Per decay, averaged over the inventory."),
        _P("local_fraction", "Deposited locally", 0.95, "", minimum=0.0,
           maximum=1.0,
           help="Neutrinos carry off about 5% and are gone; a gamma from a "
                "small body deposits somewhere else entirely."),
    ],
    "shielding_dose.line_of_sight": [
        _P("gamma_constant", "Specific gamma constant", 1.4e-13,
           "Sv/h per Bq at 1 m", minimum=0.0,
           help="Nuclide specific. The default is about right for Co-60."),
        _P("distance", "Distance", 1.0, "m", minimum=1e-3,
           help="Close to an extended source the inverse square is badly "
                "wrong - a line source falls as 1/d."),
        _P("mu", "Attenuation coefficient", 0.0, "1/m", minimum=0.0,
           help="Zero for no shield."),
        _P("shield_thickness", "Shield thickness", 0.0, "m", minimum=0.0),
        _P("through", "Shielded by body", "", kind="text",
           help="Takes the thickness from a named body, so moving a shield "
                "changes the dose without re-entering a number."),
        _P("buildup", "Buildup factor", 1.0, "", minimum=1.0,
           help="Scattered photons can double or treble what a bare "
                "exponential predicts through a thick shield. Leaving it at 1 "
                "is the classic way to design a shield that fails its "
                "survey."),
    ],

    # -- sources with a shape in time --------------------------------------
    "heat_load.profile": [
        _P("shape", "Shape", "pulse", kind="choice",
           choices=["constant", "pulse", "train", "ramp", "step", "exp",
                    "table"],
           help="A pulse narrower than the solver's step is stepped over "
                "entirely and nothing happens at all - widen the source or "
                "shorten dt."),
        _P("value", "Amplitude", 0.0, ""),
        _P("baseline", "Baseline", 0.0, ""),
        _P("start", "Starts at", 0.0, "s", minimum=0.0),
        _P("width", "Width", 1.0, "s", minimum=1e-12),
        _P("period", "Period", 1.0, "s", minimum=1e-12,
           help="For a train."),
        _P("tau", "Decay constant", 1.0, "s", minimum=1e-12,
           help="For an exponential."),
        _P("stop", "Stops at", 0.0, "s", minimum=0.0,
           help="Zero runs to the end of the clock. Set it to see what "
                "happens once the source stops, which is usually the "
                "question."),
        _P("points", "Table", "", kind="table",
           help="Time and value pairs, interpolated between."),
    ],

    # -- resolved profiles -------------------------------------------------
    "heat.stack_1d": [
        _P("nodes", "Nodes through the thickness", 20, kind="int", minimum=3,
           maximum=200),
        _P("left_temperature", "Near face held at", 0.0, "K", minimum=0.0,
           help="Zero leaves the face insulated. A fixed face at an unstated "
                "temperature would be a face fixed at absolute zero."),
        _P("right_temperature", "Far face held at", 0.0, "K", minimum=0.0,
           help="Zero leaves the face insulated."),
        _P("geometry", "Solve it as", "auto", kind="choice",
           choices=["auto", "planar", "cylindrical", "spherical"],
           help="'auto' takes the shape from the body: a tube is solved as "
                "cylindrical shells and a sphere as spherical ones, and "
                "anything else as an equivalent slab. A pellet solved as a "
                "slab gets both the shape of the profile and the peak wrong, "
                "however carefully its volume is preserved."),
        _P("k_of_T", "Conductivity against temperature", "", kind="text",
           help="An expression in T, evaluated at each cell's own "
                "temperature. Empty uses the body's conductivity as a "
                "constant. Example: 1.0 + 3000.0 / (T - 100.0)"),
        _P("cp_of_T", "Specific heat against temperature", "", kind="text",
           help="An expression in T, evaluated at each cell's own "
                "temperature. Empty uses the body's specific heat as a "
                "constant. A solid's rises appreciably with temperature, and "
                "one constant value chosen for the whole range gets the pace "
                "of a transient wrong even where the steady answer is right. "
                "Example: 296.7 + 0.0243 * T"),
        _P("heat_remainder", "Where the rest of the heat goes", "volume",
           kind="choice", choices=["volume", "surface"],
           help="When a heating profile arrives for this body, it describes "
                "one contribution and the body's net heat input is the sum of "
                "all of them. This says where the difference goes - which "
                "matters most when it is negative, because then it is "
                "cooling. 'volume' spreads it by how much material each cell "
                "holds, which is what decay heat or ambient radiation from a "
                "transparent body does. 'surface' puts all of it in the "
                "outermost cell, which is what convection to a coolant does. "
                "The two reach the same total and give different profiles."),
        _P("contact_face", "The face that touches a neighbour", "auto",
           kind="choice", choices=["auto", "front", "back"],
           help="'auto' reads it from the geometry, which works when the "
                "bodies are nested and share a radius. A box has no "
                "orientation in the model, so it has to be said: heat "
                "crossing into the wrong face enters at the far side of the "
                "body and has the whole thickness to cross."),
        _P("orientation", "Which way a slab's thickness runs", "", kind="text",
           help="Only for a planar body, and only where something else has to "
                "know which direction its profile runs along: a curved body "
                "takes that from its shape. An equivalent slab has a "
                "thickness and no orientation in the model, so its profiles "
                "are labelled 'depth' until this says 'x', 'y' or 'z'."),
        _P("cooled_face", "The face a fluid flows against", "none",
           kind="choice", choices=["none", "front", "back"],
           help="Turns that face into a convective boundary that takes its "
                "film coefficient and its fluid temperature from the model, "
                "so a coolant which warms as it passes and a correlation "
                "which depends on the flow both reach the surface they are "
                "about. The face may not also be held at a temperature - that "
                "is two boundary conditions on one surface."),
        _P("gap_width", "Cold gap width", 0.0, "m", minimum=0.0,
           help="The gap as measured at gap_reference_temperature. State this "
                "instead of a conductance and the gap follows the metal: the "
                "inner body's expansion closes it, the outer body's opens it, "
                "and the conductance rises as it narrows. That loop is why a "
                "fuel pellet runs cooler once it has grown into its cladding, "
                "and a fixed conductance cannot represent it."),
        _P("gap_gas_conductivity", "Conductivity of what is in the gap", 0.0,
           "W/m/K", minimum=0.0,
           help="Needed by gap_width. Helium is about 0.15 W/m/K at 500 K, "
                "air about 0.04, argon about 0.02."),
        _P("gap_min_width", "Roughness floor", 0.0, "m", minimum=0.0,
           help="How close the surfaces get before they are touching. Below "
                "this the gas gap stops meaning anything and what conducts is "
                "the contact between asperities. A few micrometres for "
                "machined metal. Zero lets the gap close to nothing, which "
                "gives an unbounded conductance no real surface has."),
        _P("gap_reference_temperature", "Where the gap was measured", None, "K",
           help="The temperature the cold gap was measured at. Empty uses the "
                "body's own starting temperature."),
        _P("gap_conductance", "Contact conductance", 0.0, "W/m2/K", minimum=0.0,
           help="A fixed conductance, which does not change as the component "
                "heats. Zero is perfect contact. A real gap - a fuel-clad gap, a "
                "bolted joint - adds a temperature step across the interface "
                "of q/h, which for a fresh fuel rod is a few hundred kelvin."),
        _P("reduction", "One temperature for this body means", "mean",
           kind="choice", choices=["mean", "front", "back", "max", "min"],
           help="This body has a temperature at every node, and anything "
                "asking it for one number - a reaction rate, a material "
                "property, a creep law - has to be given one of them. The "
                "volume average is what 'the temperature of this body' "
                "usually means; 'max' is the conservative choice against a "
                "limit, and 'front' is the near face."),
    ],
    "species_field.cell_inventory": [
        _P("initial_profile", "Starting shape through the body", "",
           kind="text",
           help="Empty starts every cell at the same concentration, which is "
                "what a body made of a mixture means. Otherwise an expression "
                "in x, running 0 at the near face to 1 at the far one (r is "
                "the radius in metres). It is a shape, not an amount: it is "
                "renormalised so the body still starts with exactly what its "
                "mixture says. Example: exp(-5 * x)"),
    ],

    "chemistry.cell_kinetics": [
        _P("enthalpy_reference", "Reaction enthalpy stated at", 298.15, "K",
           minimum=0.0,
           help="The temperature your dH values are for. Where "
                "material_state.local_mixture is supplying molar heat "
                "capacities, the enthalpy is carried from here to each cell's "
                "own temperature by Kirchhoff's law, so the sensible heat of "
                "turning one substance into another is counted once."),
    ],

    "species_field.transport_1d": [
        _P("diffusivity", "Diffusivity", 0.0, "m2/s", minimum=0.0,
           help="One value for every species. Zero leaves the cells isolated, "
                "which is the diffusion-limited limit and a legitimate thing "
                "to ask for."),
        _P("diffusivity_by_species", "Diffusivity per species", "",
           kind="text",
           help="Overrides the single value for the species named. Written as "
                "'H2: 1e-9, O2: 3e-10', in m2/s."),
        _P("diffusion_Q", "Activation energy for diffusion", 0.0, "J/mol",
           minimum=0.0,
           help="Zero holds the diffusivity constant. Otherwise D is "
                "D0*exp(-Q/RT) at the face temperature, which is where the "
                "material crosses."),
        _P("velocity", "Flow along the cells", 0.0, "m/s",
           help="Positive carries material from the near face towards the far "
                "one. A statement, not a solved flow: nothing here relates it "
                "to a pressure drop or to a stream's mass flow."),
        _P("inlet_temperature", "Incoming material temperature", 0.0, "K",
           minimum=0.0, help="Temperature of species entering either surface. "
                "Zero uses the body's initial temperature. With local mixture "
                "heat capacity, transported sensible enthalpy enters the heat balance."),
        _P("inlet_concentration", "What the flow brings in", "", kind="text",
           help="Per species, in mol/L, as 'H2O: 55.5'. Only used where a "
                "velocity is set; unnamed species arrive at zero."),
        _P("left_boundary", "Near surface", "closed", kind="choice",
           choices=["closed", "concentration", "flux"],
           help="'closed' lets nothing across, which is the case whose "
                "accounting can be checked. 'concentration' equilibrates the "
                "surface with a stated outside concentration; 'flux' drives a "
                "stated amount in."),
        _P("left_concentration", "Concentration outside the near face", "",
           kind="text", help="Per species, in mol/L, as 'H2: 0.001'."),
        _P("left_flux", "Flux into the near face", "", kind="text",
           help="Per species, in mol/s per m2 of that surface. Positive goes "
                "into the body."),
        _P("right_boundary", "Far surface", "closed", kind="choice",
           choices=["closed", "concentration", "flux"]),
        _P("right_concentration", "Concentration outside the far face", "",
           kind="text", help="Per species, in mol/L."),
        _P("right_flux", "Flux into the far face", "", kind="text",
           help="Per species, in mol/s per m2. Positive goes into the body."),
    ],

    "material_state.local_mixture": [
        _P("conductivity_by_species", "Conductivity of each species", "",
           kind="text",
           help="In W/m/K, as 'UO2: 3.2, He: 0.15'. Every species in the "
                "study needs one: this treats what the inventory holds as "
                "what the material is."),
        _P("heat_capacity_by_species", "Molar heat capacity of each species",
           "", kind="text",
           help="In J/mol/K, as 'UO2: 63.6, He: 20.8'. Every species needs "
                "one. Heat capacity is additive in moles, so no mixture law "
                "is involved in this one."),
        _P("mixture_law", "Conductivity mixture law", "parallel",
           kind="choice", choices=["parallel", "series"],
           help="The Wiener forms, with mole fractions where they use volume "
                "fractions - the same arithmetic, and a true bound only where "
                "the species take up the same room per mole. 'parallel' is "
                "the average and 'series' the harmonic one; series never "
                "exceeds parallel, a real microstructure is somewhere between "
                "them, and where the components differ by a factor of ten so "
                "do the two answers."),
    ],

    "species_transport.profile_1d": [
        _P("nodes", "Nodes", 20, kind="int", minimum=3, maximum=200),
        _P("D0", "Diffusivity prefactor", 1e-7, "m2/s", minimum=0.0),
        _P("Ea", "Activation energy", 0.5, "eV", minimum=0.0),
        _P("inlet_concentration", "Near face at", 0.0, "mol/L", minimum=0.0),
        _P("outlet_concentration", "Far face at", 0.0, "mol/L", minimum=0.0),
        _P("tau_trap", "Trapping time", 0.0, "s", minimum=0.0,
           help="A first-order sink covering trapping or decay. Zero for "
                "none."),
    ],

    # -- motion ------------------------------------------------------------
    "motion.rate_limited": [
        _P("speed", "Drive speed", 0.01, "unit/s", minimum=0.0,
           help="How fast the drive can actually move. A rod asked to scram "
                "does not arrive instantly, and the difference is most of "
                "what a protection argument is about."),
        _P("lag", "Response lag", 1.0, "s", minimum=1e-6),
        _P("initial_position", "Starts at", None, "",
           help="Where the body is, not where its formula wants it. Blank "
                "takes it from the geometry."),
    ],

    # -- nuclear, already present but never offered ------------------------
    "neutronics.point_kinetics": [
        _P("rated_power", "Rated power", 0.0, "W", minimum=0.0),
        _P("generation_time", "Generation time", 2e-5, "s", minimum=1e-9,
           help="Around 2e-5 s in a thermal reactor, 4e-4 in a graphite-"
                "moderated one. Beside a precursor decaying over a minute "
                "this is six orders of magnitude in one system."),
        _P("alpha_fuel", "Fuel temperature coefficient", 0.0, "1/K",
           help="Negative for a stable reactor. An engine's value wins over "
                "this one."),
        _P("alpha_moderator", "Moderator coefficient", 0.0, "1/K"),
        _P("reference_temperature", "Coefficients quoted at", 293.15, "K"),
        _P("alpha_rod", "Rod worth per unit", 0.0, "1/cm",
           help="What a centimetre of rod is worth."),
        _P("rod_body", "Rod body", "", kind="text",
           help="Whose motion formula gives the position."),
        _P("rod_reference", "Rod reference position", 0.0, "cm"),
        _P("reactivity_external", "External reactivity", 0.0, ""),
        _P("fuel_body", "Fuel temperature from", "", kind="text"),
        _P("moderator_body", "Moderator temperature from", "", kind="text"),
    ],
    "lattice_damage.niel_dpa": [
        _P("displacement_energy", "Displacement threshold", 0.0, "eV",
           minimum=0.0,
           help="90 eV for tungsten, 25 for aluminium. Zero uses the "
                "material's own - a blanket 40 makes the damage in a heavy "
                "metal more than twice what it should be."),
        _P("initial_dpa", "Starting dose", 0.0, "dpa", minimum=0.0,
           help="For a component part way through its life."),
    ],
}

# The four schedule capabilities share one shape and differ only in what they
# drive, so they share one parameter list with the amplitude relabelled.
for _cap, _unit, _what in (("dose_schedule", "Gy/s", "Dose rate"),
                           ("flux_schedule", "n/cm2/s", "Flux"),
                           ("flow_schedule", "kg/s", "Mass flow"),
                           ("electrical_load", "A", "Current")):
    _shared = []
    for _p in METHOD_PARAMS["heat_load.profile"]:
        _shared.append(_P(_p.name, _what if _p.name == "value" else _p.label,
                          _p.default, _unit if _p.name in ("value", "baseline")
                          else _p.unit, _p.help, _p.kind, _p.minimum,
                          _p.maximum, _p.choices))
    METHOD_PARAMS["%s.profile" % _cap] = _shared

# `heat_load.profile` drives watts; label its amplitude accordingly.
for _p in METHOD_PARAMS["heat_load.profile"]:
    if _p.name in ("value", "baseline"):
        _p.unit = "W"


def _attach_params():
    """
    Hang the table on the methods it belongs to.

    Reported rather than silently skipped where a name does not match: a knob
    declared for a method that does not exist is a knob nobody will ever see,
    and it would look exactly like a method that simply has no settings.
    """
    unknown = []
    for key, params in METHOD_PARAMS.items():
        capability_id, _, method_id = key.partition(".")
        cap = CAPABILITY_BY_ID.get(capability_id)
        method = cap.method(method_id) if cap else None
        if method is None:
            unknown.append(key)
            continue
        have = {p.name for p in method.params}
        method.params.extend(p for p in params if p.name not in have)
    return unknown


PARAM_PROBLEMS = _attach_params()


# The wrapped blocks, whose settings were never declared either.
#
# These predate the build-out and had the same hole: the physics was reachable
# and its constants were not, so a study could ask for convective cooling and
# not say how much. A block's own `PARAMS` are passed straight through by
# `BlockDomain`, so declaring them here by the block's own names is enough -
# except `watch`, which is the domain's, and names the quantity a controller
# or a trip is looking at.

METHOD_PARAMS.update({

    "convection.correlation": [
        _P("T_in", "Coolant inlet temperature", 293.15, "K"),
        _P("h", "Heat transfer coefficient", 5000.0, "W/m2/K", minimum=0.0,
           help="A few tens for air, thousands for water, tens of thousands "
                "for boiling."),
        _P("area", "Wetted area", 0.01, "m2", minimum=0.0),
        _P("cp", "Coolant specific heat", 4182.0, "J/kg/K", minimum=1.0,
           help="With the mass flow, this decides how much the coolant warms "
                "on its way past rather than how fast it takes heat off."),
    ],
    "radiative_exchange.gray_ambient": [
        _P("mode", "Loses heat by", "radiation", kind="choice",
           choices=["radiation", "convection", "conduction"]),
        _P("ambient_temperature", "Ambient temperature", 293.15, "K",
           help="What it is losing heat to. 4 K for deep space, 300 K for a "
                "room."),
        _P("area", "Radiating area", 0.01, "m2", minimum=0.0),
        _P("emissivity", "Emissivity", 0.8, "", minimum=0.0, maximum=1.0,
           help="A surface property, not a bulk one - a steel shell around "
                "polystyrene radiates like steel."),
        _P("h", "Heat transfer coefficient", 25.0, "W/m2/K", minimum=0.0,
           help="For the convection mode."),
        _P("k", "Conductivity", 200.0, "W/m/K", minimum=0.0,
           help="For the conduction mode."),
        _P("length", "Path length", 0.05, "m", minimum=0.0,
           help="For the conduction mode."),
    ],
    "control_loop.pid": [
        _P("watch", "Controls", "temperature", kind="text",
           help="The quantity the controller is trying to hold."),
        _P("setpoint", "Setpoint", None, "",
           help="What the controller holds its quantity at, in that "
                "quantity's own unit - kelvin for a temperature. Nothing is "
                "assumed: a controller nobody gave a setpoint asks for one."),
        _P("kp", "Proportional gain", 1.0, ""),
        _P("ki", "Integral gain", 0.0, "1/s"),
        _P("kd", "Derivative gain", 0.0, "s"),
        _P("tau_d", "Derivative filter", 1.0, "s", minimum=1e-6),
        _P("lower", "Output floor", -1e30, ""),
        _P("upper", "Output ceiling", 1e30, ""),
    ],
    "control_loop.on_off": [
        _P("watch", "Controls", "temperature", kind="text"),
        _P("limit", "Switches at", None, "",
           help="Where it switches, in the watched quantity's own unit. "
                "Nothing is assumed: a switch nobody gave a limit asks for "
                "one."),
        _P("direction", "Switches when", "above", kind="choice",
           choices=["above", "below"]),
    ],
    "trips.threshold": [
        _P("watch", "Watches", "temperature", kind="text",
           help="The quantity the protection is looking at."),
        _P("limit", "Trips at", None, "",
           help="Where it trips, in the watched quantity's own unit. Nothing "
                "is assumed: a trip nobody gave a limit asks for one."),
        _P("direction", "Trips when", "above", kind="choice",
           choices=["above", "below"]),
    ],
    "embrittlement.hardening": [
        _P("rate", "Swelling rate", 1.0, "%/dpa", minimum=0.0,
           help="Austenitic stainless swells at roughly 1%/dpa once it "
                "starts. Ferritic-martensitic steels are far more resistant."),
        _P("incubation", "Incubation dose", 20.0, "dpa", minimum=0.0,
           help="Nothing swells below this, which is why a month of a fusion "
                "first wall shows none. Strongly temperature dependent, and "
                "that dependence is not in here."),
        _P("yield0", "Unirradiated yield", 250.0, "MPa", minimum=0.0),
        _P("alpha", "Barrier strength", 0.3, "", minimum=0.0),
        _P("defect_size", "Obstacle size", 2e-9, "m", minimum=0.0),
        _P("shear_modulus", "Shear modulus", 76.0, "GPa", minimum=0.0),
        _P("burgers", "Burgers vector", 2.5e-10, "m", minimum=0.0),
        _P("taylor", "Taylor factor", 3.06, "", minimum=1.0),
    ],
    "depletion.bateman": [
        _P("nuclides", "Nuclides and half-lives", "", kind="text",
           help="One per line, as 'Cs137 = 30.08 y'. Write 'stable' for a "
                "stable end of the chain."),
        _P("initial", "Starting amounts", "", kind="text",
           help="Atom counts, not becquerels - the block integrates numbers "
                "of nuclei and reports the activity."),
        _P("chain", "Decay chain", "", kind="text",
           help="One per line, as 'Am241 -> Np237 : 1.0', with the branching "
                "fraction last."),
    ],
    "semiconductor_damage.lifetime_damage": [
        _P("tau0", "Unirradiated lifetime", 1e-4, "s", minimum=1e-15),
        _P("K_tau", "Damage constant", 1e-6, "cm2/s", minimum=0.0,
           help="Messenger-Spratt. It varies by orders of magnitude between "
                "particle species and energies, which is why fluences are "
                "compared as 1 MeV neutron equivalent."),
        _P("E_ehp", "Energy per pair", 3.6, "eV", minimum=0.1,
           help="3.6 eV in silicon."),
        _P("density", "Density", 2329.0, "kg/m3", minimum=1e-9),
        _P("thickness", "Collection thickness", 3e-4, "m", minimum=0.0,
           help="For turning a generation rate into a current density."),
    ],
    "defect_kinetics.rate_theory": [
        _P("cascade_efficiency", "Cascade efficiency", 0.3, "", minimum=0.0,
           maximum=1.0,
           help="What fraction of the displacements survive the cascade. Most "
                "recombine within picoseconds."),
        _P("sink_strength", "Sink strength", 1e14, "1/m2", minimum=0.0,
           help="Dislocations and boundaries that absorb defects. Higher in "
                "cold-worked metal."),
    ],
})

PARAM_PROBLEMS.extend(_attach_params())


def capability(id):
    return CAPABILITY_BY_ID.get(id)


def timescale(capability_id):
    """The shortest time that capability does anything in, or None."""
    cap = CAPABILITY_BY_ID.get(capability_id)
    return cap.timescale if cap else None


def capabilities_in(field):
    return [c for c in CAPABILITIES if c.field == field]


def providers_of(name):
    """
    Every (capability, method) pair that can produce this quantity.

    A capability's own `provides` is the loose answer: it says the phenomenon
    covers this quantity, without saying which way of computing it does. Where
    the backends have been more precise - `register_backend` records what each
    one actually produces - that precision is used instead, because within one
    capability the methods genuinely differ. Norton creep gives a strain and
    Larson-Miller gives a life fraction, and offering either for either is how
    a goal gets answered by a method that cannot answer it.

    `_ensure_registered` for the same reason `is_buildable` calls it: the
    precise answer only exists once the backends have said what they produce,
    and without this the result would depend on whether the caller happened to
    have imported the domains - which is both wrong and the kind of wrong that
    looks like a data problem.
    """
    _ensure_registered()
    out = []
    for cap in CAPABILITIES:
        precise = [m for m in cap.methods if name in m.provides]
        if precise:
            out.extend((cap, m) for m in precise)
        elif name in cap.provides:
            out.extend((cap, m) for m in cap.methods)
    return out


# ===========================================================================
# Engines
#
# An external code is not one thing in a model. The same code run once to build
# a table, run every macro step, or run at the end on the final state answers
# three different questions - so the usage mode is a field here rather than
# something baked into a beam setting.
# ===========================================================================

USAGE_MODES = [
    ("precompute", "Once, before the clock starts",
     "Produces constants and tables the model then reads for free."),
    ("per_step", "Every macro step, with inputs frozen",
     "Fresh numbers at the current state. The macro step is the coupling error."),
    ("on_trigger", "When a stated condition fires",
     "Refreshes a stale table without paying for it every step."),
    ("post", "Once, on the final state",
     "Answers a question about the end condition."),
]


class Engine:
    """An external code, and what it can be asked for in each usage mode."""

    def __init__(self, id, label, modes=None, needs=(), detect="", cost="",
                 installed=None, note="", meshes=False):
        self.id = id
        self.label = label
        self.modes = modes or {}            # usage mode -> [quantity names]
        self.needs = list(needs)
        self.detect = detect                # dotted name of a detector function
        self.cost = cost
        self.installed = installed          # None = unknown until checked
        self.note = note
        # Whether its bridge solves on a mesh the app makes of the body's own
        # geometry - and so has a `mesh_deficit` to answer for each body it
        # meshes (stage 6b). A fact about the bridge, not a mode: held against
        # what the bridge does by tests/test_two_descriptions.py. A bridge
        # that runs a case somebody wrote solves on that case's mesh, which
        # the app has no geometry to measure against.
        self.meshes = bool(meshes)

    def produces(self, mode):
        return list(self.modes.get(mode, []))

    def mode_ids(self):
        return [m for m, _l, _h in USAGE_MODES if m in self.modes]

    def __repr__(self):
        return f"<Engine {self.id}>"


ENGINES = [
    Engine("geant4", "Geant4 - Monte Carlo particle transport",
           modes={
               "precompute": ["dose_rate", "niel_rate", "heat_source", "ambient_dose"],
               "per_step": ["dose_rate", "niel_rate", "heat_source"],
               "post": ["ambient_dose"],
           },
           needs=["geometry", "materials from mixtures", "a source"],
           detect="g4build.find_geant4",
           cost="compiles once, then one subprocess per invocation",
           note="Leakage, mean free path and kerma factors are precompute "
                "answers; live dose is a per-step answer. Same code."),

    Engine("openmc", "OpenMC - reference-model neutron transport",
           modes={
               "precompute": ["neutron_flux", "k_eff", "beta_eff", "generation_time"],
               # k_live and k_live_sigma: a live call's own k and its sigma, a check read by nothing (stage 9, M1-3b)
               "per_step": ["neutron_flux", "power_density", "heat_source", "k_eff", "k_live", "k_live_sigma"],
               # Activity and decay heat are what a depletion run answers with,
               # asked of this engine rather than of Geant4 because
               # depletion.mc_depletion is the method that wants them. A
               # depletion runs a whole schedule in one invocation and reports
               # its end, so it is a post answer rather than a per-step one.
               "post": ["neutron_flux", "k_eff", "activity", "decay_heat", "beta_eff",
                        "generation_time"],
           },
           needs=["geometry", "materials", "cross section data"],
           cost="minutes to hours per invocation",
           note="On Windows this needs a Linux runtime: there is no Windows "
                "build of the transport executable. It can also report a "
                "Doppler coefficient rather than a value - two eigenvalue "
                "runs - which point kinetics then integrates at the solver's "
                "own resolution instead of the macro step's. With the "
                "connection's \"kinetics\": \"groups\" it hands point kinetics "
                "its delayed constants as coefficients - beta_groups, "
                "lambda_groups and generation_time, six groups each, each "
                "with its _std_dev - computed for this core (stage 8, M3-1)."),

    Engine("fem", "CalculiX - stress and heat on a reference mesh",
           modes={"per_step": ["stress_vm", "stress", "strain", "displacement",
                               "displacement_vector", "temperature"],
                  "post": ["stress_vm", "stress", "displacement",
                           "displacement_vector"]},
           needs=["a mesh", "boundary conditions"],
           cost="minutes per invocation"),

    Engine("cfd", "OpenFOAM - reference-case flow and convection",
           modes={"precompute": ["htc", "heat_flux", "pressure", "temperature",
                                 "velocity", "interface_balance"],
                  "per_step": ["htc", "mass_flow", "pressure", "temperature",
                               "heat_flux"]},
           needs=["a mesh", "inlet conditions"],
           cost="hours per invocation",
           note="Usually worth running once to fit a heat transfer "
                "coefficient rather than every step. Two participants "
                "coupled by preCICE - a fluid and a solid, conjugate heat "
                "transfer - run in precompute only (stage 7b)."),

    Engine("opencourant", "OpenCourant - explicit dynamics of structures",
           modes={},
           needs=["a structural model: nodes, shell or brick parts, an elastic material, and supports, a pressure "
                  "table, initial velocities or contacts between parts"],
           cost="seconds to minutes per invocation",
           note="Runs a structural model the app writes out - shells under a pressure that changes with time, or "
                "solid parts meeting in contact, a run stopped and continued - and reads back how chosen points, "
                "parts and contacts move. It answers no study quantity."),

    Engine("meshfem", "Conduction on a mesh built from the geometry",
           modes={"per_step": ["temperature", "energy_balance",
                               "displacement_vector", "energy_stored",
                               "energy_lost", "energy_stored_coupled",
                               "energy_stored_node_b", "energy_into_node_b",
                               "temperature_node_b"],
                  "precompute": ["temperature", "energy_balance",
                                 "displacement_vector"]},
           needs=["a body the geometry describes exactly", "gmsh",
                  "CalculiX, or scikit-fem for the in-process backend"],
           cost="seconds to minutes per invocation",
           note="The only bridge with no case to supply: it meshes the body "
                "out of the geometry itself, names the boundary faces from "
                "where they are - side, outer, z+ - and solves it. A "
                "boundary condition names a face and may be held at a number "
                "or at another quantity the model already has. `backend` says "
                "who solves it: CalculiX from a deck written here, or g4fem, "
                "the app's own finite-element backend, in process on the same "
                "tetrahedra. It answers with a volume-averaged temperature and "
                "the profile behind it. Heat may arrive on a mesh from another "
                "engine, carried onto the mesh this one solves on; the nodal "
                "temperature then comes back on that mesh too, and "
                "energy_balance is the heat put in against what left through "
                "the held faces. Each mesh's shortfall against the geometry "
                "it is a mesh of is recorded as mesh_deficit, which a goal "
                "may ask for. energy_stored and energy_lost are a transient "
                "g4fem step's own flows - what it stored over the step and "
                "what left through its faces - asked of a transient "
                "connection with backend g4fem, per step, and refused of any "
                "other. Beside them, the same step answers "
                "energy_stored_coupled where its connection states a coupled "
                "capacity, and a lumped node B's temperature, the heat it took "
                "in and the heat it stored where its connection states a "
                "node_b; asked of a connection that does not state the one it "
                "needs, the step says so and does not run.",
           meshes=True),

    Engine("cantera", "Cantera - gas reaction rates and heat",
           modes={"per_step": ["heat_source"], "precompute": ["heat_source"]},
           needs=["a mechanism file"], cost="seconds per invocation",
           note="For evolving species inventories select Chemistry / Cantera; "
                "that backend evaluates rates at every internal solver stage."),

    Engine("thermo", "A CALPHAD database - equilibrium speciation",
           modes={"precompute": ["phase_fraction", "melt_fraction"],
                  "per_step": ["moles", "phase_fraction", "melt_fraction"],
                  "post": ["phase_fraction", "melt_fraction"]},
           needs=["a thermodynamic database"], cost="seconds per invocation",
           note="pycalphad answers with phase fractions and a melt fraction "
                "against a database you supply. Equilibrium speciation back "
                "into the inventory (moles) is not implemented: that would "
                "have the engine overwrite state the model integrates."),
]

ENGINE_BY_ID = {e.id: e for e in ENGINES}


def engine(id):
    return ENGINE_BY_ID.get(id)


def engines_producing(name, mode=None):
    out = []
    for eng in ENGINES:
        for usage, quantities in eng.modes.items():
            if mode and usage != mode:
                continue
            if name in quantities:
                out.append((eng, usage))
    return out


# ===========================================================================
# External effects
#
# Things done to the system from outside it. They are not physics the model
# works out - they are the conditions it works under, and a model asked to
# discover its own ambient pressure would be a strange one.
#
# Kept separate from capabilities because the question is different in kind:
# a capability asks "should this be computed", a load asks "is this being done
# to it, and how much". Almost every model has some, most have a pressure, and
# nobody should have to go looking for where to say so.
# ===========================================================================

class Load:
    """One condition imposed on the system from outside."""

    def __init__(self, id, label, question, quantity, unit="", default=0.0,
                 applies_when="has_matter", note="", typical=(), common=False,
                 above=None, above_why=""):
        self.id = id
        self.label = label
        self.question = question
        self.quantity = quantity
        self.unit = unit
        self.default = default
        self.applies_when = applies_when
        self.note = note
        self.typical = list(typical)     # [(label, value)] worth offering
        self.common = common             # offered switched on, with its default
        # A value at or below `above` is refused by name at compile, with
        # `above_why` (stage 7b, M0b's review N1: a stated flow of 0 ran the
        # coolant as endless).
        self.above = above
        self.above_why = above_why

    def describe(self, value=None):
        value = self.default if value is None else value
        return f"{self.label}: {value:g} {self.unit}".strip()

    def __repr__(self):
        return f"<Load {self.id}>"


LOADS = [
    Load("ambient_pressure", "Ambient pressure",
         "What pressure is it under?", "pressure", "Pa", 101325.0,
         applies_when="has_matter", common=True,
         note="One atmosphere unless it is inside a vessel or outside one.",
         typical=[("1 atm, sea level", 101325.0),
                  ("Vacuum", 0.0),
                  ("PWR primary, 155 bar", 1.55e7),
                  ("BWR, 70 bar", 7.0e6),
                  ("Gas cylinder, 200 bar", 2.0e7)]),

    Load("heat_load", "Heating power", "How much heat is going into it?",
         "heat_source", "W", 0.0,
         note="A heater, a neighbouring process, anything the model is not "
              "being asked to work out for itself.",
         typical=[("A small heater, 100 W", 100.0),
                  ("A kilowatt", 1000.0)]),

    Load("dose_rate", "Dose rate", "How hard is it being irradiated?",
         "dose_rate", "Gy/s", 0.0,
         note="Energy deposited per kilogram per second. State this when you "
              "do not want transport computed for it.",
         typical=[("A strong gamma cell, 10 Gy/s", 10.0),
                  ("In-core, 1000 Gy/s", 1000.0)]),

    Load("niel_rate", "Displacement dose rate",
         "How fast is it taking lattice damage?", "niel_rate", "Gy/s", 0.0,
         applies_when="solid",
         note="The non-ionising part only. Never the same number as the dose "
              "rate, and usually a small fraction of it."),

    Load("applied_stress", "Applied stress", "What load is on it?",
         "applied_stress", "Pa", 0.0, applies_when="solid",
         note="A mechanical load from outside - internal pressure on a wall, "
              "the weight of what it carries, a bolt preload.",
         typical=[("100 MPa", 1.0e8), ("Half of typical steel yield", 1.0e8)]),

    Load("applied_force", "Applied force", "What force is on it?",
         "force", "N", 0.0, applies_when="solid"),

    Load("strain_rate", "Imposed strain rate",
         "Is it being stretched or compressed at a set rate?",
         "strain_rate", "1/s", 0.0, applies_when="solid",
         note="For a test piece pulled at a fixed rate, rather than one under "
              "a fixed load."),

    Load("neutron_flux", "Neutron flux", "What neutron flux is it in?",
         "neutron_flux", "n/cm2/s", 0.0,
         typical=[("Research reactor thermal, 1e13", 1e13),
                  ("Power reactor fast, 1e14", 1e14)]),

    Load("current", "Electrical current", "What current is flowing through it?",
         "current", "A", 0.0, applies_when="has_matter"),

    # Stage 7b, M0b, on the project owner's word (8 October 2026): 08 and 15 stated a
    # coolant flow that was no load, so the coolant ran its zero-flow branch.
    Load("mass_flow", "Coolant flow", "How much coolant flows past it?",
         "mass_flow", "kg/s", 0.0, applies_when="has_matter", above=0.0,
         above_why="a stopped pump is not a coolant held at its inlet",
         note="The coolant's mass flow, read by a coolant method on the same "
              "body (convection.correlation's m_dot). With none, the coolant "
              "is held at its inlet temperature, as if it were endless."),
]

LOAD_BY_ID = {entry.id: entry for entry in LOADS}


def load(id):
    return LOAD_BY_ID.get(id)


def loads_for(region, view):
    """Which external effects make sense for one body."""
    return [entry for entry in LOADS if applies(entry.applies_when, region, view)]


# ===========================================================================
# Criteria
#
# "Does it survive" is not answerable from a stress history. It needs something
# to compare against, and that allowable has a source and a range outside which
# quoting it is worse than quoting nothing - so a limit is an entry in its own
# right rather than a number typed into a goal.
# ===========================================================================

class Criterion:
    """An allowable a goal can be measured against."""

    def __init__(self, id, label, quantity, compare, value, unit="",
                 applies_to="", source="", validity="", note=""):
        self.id = id
        self.label = label
        self.quantity = quantity
        self.compare = compare              # "max" or "min"
        self.value = value
        self.unit = unit
        self.applies_to = applies_to        # free text: what material or role
        self.source = source                # where the number came from
        self.validity = validity            # when it stops applying
        self.note = note

    def describe(self):
        arrow = "must stay below" if self.compare == "max" else "must stay above"
        return f"{self.quantity} {arrow} {self.value:g} {self.unit}".strip()

    def __repr__(self):
        return f"<Criterion {self.id}>"


CRITERIA = [
    Criterion("melt_generic", "Melting point", "temperature", "max", 1700.0, "K",
              applies_to="structural steel",
              source="placeholder - replace with the value for your alloy",
              validity="pure melting point, ignores eutectics with neighbours"),
    Criterion("yield_ss316", "Yield strength, 316 stainless", "stress_vm", "max",
              2.0e8, "Pa", applies_to="316 stainless steel",
              source="placeholder - room temperature value",
              validity="falls steeply above about 800 K"),
    Criterion("fatigue_spent", "Fatigue life used up", "fatigue_usage", "max",
              1.0, "", applies_to="any cyclically loaded part",
              source="Miner's rule, usage fraction of one",
              validity="ignores load sequence effects"),
    Criterion("dbtt_limit", "Transition temperature shift limit", "dbtt_shift",
              "max", 50.0, "K", applies_to="ferritic steel",
              source="placeholder - set from your surveillance programme"),
    Criterion("dose_worker", "Worker dose limit", "ambient_dose", "max",
              0.0025, "Sv/h", applies_to="occupied areas",
              source="placeholder - derived from an annual limit and occupancy",
              validity="check against your own regulator's limit"),
    Criterion("chf_margin", "Margin to critical heat flux", "chf_ratio", "min",
              1.3, "", applies_to="heated channels",
              source="placeholder - typical design margin"),
    Criterion("oxide_limit", "Oxide thickness limit", "oxide_thickness", "max",
              1.0e-4, "m", applies_to="cladding",
              source="placeholder - set from your acceptance criteria"),
    Criterion("swelling_limit", "Swelling limit", "swelling", "max", 0.05, "",
              applies_to="structural components",
              source="placeholder - 5% volumetric swelling"),
    Criterion("creep_spent", "Creep life used up", "creep_life_fraction",
              "max", 1.0, "", applies_to="anything hot and loaded",
              source="Robinson's rule, life fraction of one",
              validity="assumes damage is independent of the order it came in"),
    Criterion("creep_strain_limit", "Creep strain limit", "creep_strain",
              "max", 0.01, "", applies_to="dimensionally critical parts",
              source="placeholder - 1% is a common design allowable",
              validity="says nothing about rupture, which can follow later"),
    Criterion("crack_unstable", "Crack about to run", "toughness_margin",
              "min", 1.0, "", applies_to="anything with a postulated flaw",
              source="K reaching the fracture toughness",
              validity="linear elastic; a ductile section tears instead"),
    Criterion("wall_thinned", "Wall thinning allowance", "wall_loss", "max",
              1.0e-3, "m", applies_to="pressure boundaries",
              source="placeholder - set from your corrosion allowance"),
    Criterion("battery_eol", "Battery end of life", "capacity_fade", "max",
              0.2, "", applies_to="lithium ion cells",
              source="the usual 80% of nameplate definition"),
    Criterion("survival_target", "Reliability target", "survival", "min",
              0.95, "", applies_to="mission critical items",
              source="placeholder - set from your own availability case"),
    Criterion("tcp_target", "Tumour control target", "tcp", "min", 0.9, "",
              applies_to="target volume",
              source="a common planning aim, not a clinical standard",
              validity="model constants are textbook values, not patient data"),
    Criterion("melt_started", "Melting has begun", "melt_fraction", "max",
              0.0, "", applies_to="anything that must stay solid",
              source="any melting at all"),
]

CRITERION_BY_ID = {c.id: c for c in CRITERIA}


def criterion(id):
    return CRITERION_BY_ID.get(id)


def criteria_for(quantity_name):
    return [c for c in CRITERIA if c.quantity == quantity_name]


# ===========================================================================
# Study types
#
# The second axis. "How hot does it get" and "what thickness keeps it under
# 900 K" use the same model - the second is a root find over the first. None of
# that is a new domain, and all of it is invisible to a design that only knows
# how to run forward.
# ===========================================================================

class StudyType:
    """What to do with the model once it exists."""

    def __init__(self, id, label, says, needs=(), produces="", clock=True,
                 runs="one", implemented=None, note=""):
        self.id = id
        self.label = label
        self.says = says                    # how a user phrases it
        self.needs = list(needs)            # extra spec sections: vary, data...
        self.produces = produces
        self.clock = clock                  # does it need a time axis at all
        self.runs = runs                    # "one", "many", "iterative"
        self._declared = implemented
        self.note = note

    @property
    def implemented(self):
        """
        Whether an executor exists for this, asked rather than declared - the
        same lesson as Method.ready(). A study type the app cannot execute
        should not appear ready on the page that offers it.
        """
        if self._declared is not None:
            return bool(self._declared)
        try:
            import g4studytypes
            return self.id in g4studytypes.EXECUTORS
        except Exception:
            return False

    def __repr__(self):
        return f"<StudyType {self.id}>"


STUDY_TYPES = [
    StudyType("transient", "Watch it happen",
              "What happens over the next stretch of time",
              produces="Histories of everything you asked for",
              clock=True, runs="one"),
    StudyType("steady_state", "Find where it settles",
              "Where does it end up if nothing changes",
              produces="One operating point",
              clock=False, runs="one"),
    StudyType("event", "Find when it crosses a line",
              "When does it cross a limit, and does it ever",
              needs=["criteria"], produces="A time, or 'never'",
              clock=True, runs="one"),
    StudyType("lifetime", "Find how long it lasts",
              "How long until this fails",
              needs=["criteria"], produces="Time to failure, and margin",
              clock=True, runs="one"),
    StudyType("design_point", "Find the value that works",
              "What value of something gets me the answer I need",
              needs=["vary", "criteria"], produces="The value, and its sensitivity",
              clock=True, runs="iterative"),
    StudyType("optimise", "Find the best one",
              "The best design subject to constraints",
              needs=["vary", "criteria", "objective"],
              produces="A design, and which constraint binds it",
              clock=True, runs="iterative"),
    StudyType("map", "Map a range",
              "How does behaviour change across this range",
              needs=["vary"], produces="A surface or a family of curves",
              clock=True, runs="many"),
    StudyType("sensitivity", "Find what matters",
              "Which inputs actually move the answer",
              needs=["vary"], produces="A ranking",
              clock=True, runs="many"),
    StudyType("uncertainty", "Find how sure we are",
              "How uncertain is that number, given uncertain inputs",
              needs=["vary"], produces="A distribution and an interval",
              clock=True, runs="many"),
    StudyType("sobol", "Find what matters, together",
              "Which inputs move the answer, alone and through each other, "
              "as shares of its variance",
              needs=["vary"],
              produces="First-order and total Sobol' indices, with intervals",
              clock=True, runs="many",
              note="Independent inputs only; the sample count is a power of "
                   "two, and the study makes count x (inputs + 2) runs."),
    StudyType("calibrate", "Match measurements",
              "Fit the model to data I already have",
              needs=["vary", "data"], produces="Fitted values and residuals",
              clock=True, runs="iterative"),
    StudyType("compare", "Compare two",
              "A against B, and whether the difference is real",
              needs=["variants"], produces="A difference, with significance",
              clock=True, runs="many"),
    StudyType("bound", "Find the worst case",
              "The worst it could plausibly be",
              needs=["vary"], produces="A bounding value",
              clock=True, runs="many"),
    StudyType("screen", "Find what to include",
              "Which physics do I even need for this question",
              produces="A ranked shortlist, with a reason against each omission",
              clock=True, runs="many",
              note="Runs the cheapest applicable method for everything the "
                   "question rule reaches, perturbs each in turn, and ranks "
                   "them by how much they move your goal."),
    StudyType("regression", "Check nothing moved",
              "Did my change alter the answer",
              needs=["baseline"], produces="A diff, and where it came from",
              clock=True, runs="many"),
    StudyType("converge", "Check the answer is resolved",
              "Is this a physics answer or a mesh answer",
              needs=["vary"],
              produces="An extrapolated value, an error band, and which "
                       "setting is still costing accuracy",
              clock=True, runs="many",
              note="List levels for a discretisation setting - `schedule.dt`, "
                   "a method's `nodes` - coarse to fine, as a 'try these "
                   "values' entry, and include the level the study itself "
                   "runs at. Each is refined on its own, and the observed "
                   "order, the Richardson extrapolation and the band come out "
                   "of the answers. A *distribution* on a physical input is "
                   "the other kind of entry: it is sampled rather than "
                   "refined, and reported as its own term, because no amount "
                   "of mesh buys back an input nobody measured. Set "
                   "`check_restart` in the schedule to have it stop halfway "
                   "and continue through a restart record, which costs two "
                   "more runs and is the only way reproducibility is a "
                   "measurement rather than a hope."),
]

STUDY_BY_ID = {s.id: s for s in STUDY_TYPES}


def study_type(id):
    return STUDY_BY_ID.get(id)


# ===========================================================================
# A view of the user's system
#
# Predicates need something to test. This reads the geometry and mixtures the
# System workspace already holds and reduces them to the handful of facts the
# catalog actually asks about, so that nothing here has to know how a region is
# stored.
# ===========================================================================

FISSILE_ELEMENTS = {"U", "Pu", "Th", "Am", "Cm", "Np"}
METAL_ELEMENTS = {"Fe", "Cr", "Ni", "Al", "Cu", "Zr", "Ti", "W", "Mo", "Nb",
                  "Ta", "V", "Mn", "Co", "Sn", "Pb", "Ag", "Au", "Mg", "Be",
                  "Zn", "Na", "K", "Li"}


class RegionView:
    """The facts about one body that the catalog's predicates ask about."""

    def __init__(self, region, touches=(), ends_met=()):
        self.name = region.name
        self.has_matter = bool(region.mixture)
        self.phase = "none"
        self.fissile = False
        self.metallic = False
        self.aqueous = False
        self.radioactive = False
        self.mesh = (region.volume or {}).get("shape") == "mesh"
        self.touches = list(touches)
        # the bodies a found contact meets across this tube's end (F-7 R-212)
        self.ends_met = list(ends_met)
        self.temperature = getattr(region, "temperature", 293.15)
        self.volume_cm3 = 0.0
        try:
            self.volume_cm3 = region.volume_m3() * 1e6
        except Exception:
            pass

        mixture = region.mixture
        if not mixture:
            return
        try:
            self.phase = mixture.dominant_phase()
        except Exception:
            self.phase = "solid"
        try:
            elements = mixture.element_mass_fractions()
        except Exception:
            elements = {}
        self.fissile = any(e in FISSILE_ELEMENTS for e in elements)
        self.radioactive = self.fissile
        metal_fraction = sum(f for e, f in elements.items() if e in METAL_ELEMENTS)
        self.metallic = metal_fraction > 0.5 and self.phase == "solid"
        try:
            self.aqueous = any(m.name.lower() in ("water", "h2o")
                               for m in mixture.molecules())
        except Exception:
            self.aqueous = False

    def summary(self):
        if not self.has_matter:
            return "empty"
        tags = [self.phase]
        if self.fissile:
            tags.append("fissile")
        if self.metallic:
            tags.append("metal")
        if self.aqueous:
            tags.append("aqueous")
        if self.mesh:
            tags.append("mesh")
        return ", ".join(tags)

    def __repr__(self):
        return f"<RegionView {self.name}>"


class SystemView:
    """Everything the catalog needs to know about the user's system."""

    def __init__(self, spec=None):
        # The system itself, so that whoever resolves against this view can
        # ask the compiler about the same one (stage 6b).
        self.spec = spec
        self.regions = []
        self.interfaces = []
        self.conduction = getattr(spec, "conduction", True)
        self.moves = bool(spec.moves()) if spec is not None else False
        if spec is None:
            return
        try:
            self.interfaces = list(spec.interfaces())
        except Exception:
            self.interfaces = []
        contacts = {}
        for a, b, _area, _distance in self.interfaces:
            contacts.setdefault(a, []).append(b)
            contacts.setdefault(b, []).append(a)
        try:
            regions = spec.region_list()
        except Exception:
            regions = []
        # the one answer heat.stack_1d's compile reads too (F-7 R-212)
        import g4regions
        try:
            ends = g4regions.ends_met([r.volume for r in spec.active_regions()],
                                      self.interfaces)
        except Exception:
            ends = {}
        self.regions = [RegionView(r, contacts.get(r.name, []), ends.get(r.name, []))
                        for r in regions]

    def region(self, name):
        for r in self.regions:
            if r.name == name:
                return r
        return None

    def names(self):
        return [r.name for r in self.regions]

    def filled(self):
        return [r for r in self.regions if r.has_matter]

    def applicable(self, cap):
        """Which bodies this capability could apply to."""
        return [r for r in self.regions if applies(cap.applies_when, r, self)]

    def __repr__(self):
        return f"<SystemView {len(self.regions)} regions>"
