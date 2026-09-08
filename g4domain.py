"""
g4domain.py - several pieces of physics, one state vector.

The old arrangement had every domain written into one class: chemistry, heat,
diffusion and damage were four branches of a single `derivatives` method, which
worked and could not grow. Adding mechanics or neutronics meant editing that
method, so the catalog could describe physics the model had no way to hold.

The fix is not to split them into separate blocks wired by signals. Radical
recombination runs in nanoseconds while composition drifts over hours, and that
spread is what stiffness means: an implicit integrator has to see the whole
coupled system at once, so putting an explicit hand-off between chemistry and
temperature would be putting it in the worst possible place. The state vector
stays single.

What changes is who fills it. A domain *claims* a named group of slots, and any
other domain can find that group by name and add to it:

    SpeciesInventory    claims "moles"           one slot per species per body
    HeatLumped          claims "temperature"     one slot per body
    ChemistryKinetics   finds  "moles"           adds reaction terms
    RadiolysisG         finds  "moles"           adds production terms
    SpeciesInterface    finds  "moles"           adds flow between bodies
    DamageNRT           claims "dpa"

Owning and contributing are separate on purpose. Switching the reactions off
inside a lead shield should stop the reactions, not make the lead stop
existing: the inventory covers every body with matter, and the kinetics only
run where they were asked for.

So the set is open - a new domain claims a new group, or contributes to one that
already exists - while the integration stays exactly as tight as it was. Group
names come from the same quantity vocabulary the catalog and the couplings use,
which is what lets a domain written later find one written earlier.

The boundary
------------
Whatever a domain needs and no domain in the model provides becomes an input
port on the whole assembly - which is how engines reach in. Whatever the domains
own becomes an output port, which is how engines and the rest of the graph read
back out. The compiler connects those; nothing here knows what is on the other
end.
"""

import math

import g4physics
import g4regions
from g4system import Block, Port, SystemError

_FIELD = None


def _profile_field(values, measures=None, body=None):
    """A solved profile as a `Field`, so it can leave the model.

    `g4engine` is imported here rather than at the top: this module is the one
    `g4engine` builds on, and binding the class on first use keeps the two
    from depending on each other's import order.

    The cells are equal steps through the body and the values are local
    temperatures, which is what a method-of-lines bar solves. `measures` is
    how much body each of those steps actually is - equal for a slab, and very
    unequal for a pellet, where the outer cell holds hundreds of times the
    material of the centre. Averaging without it would be averaging by depth
    rather than by substance.
    """
    global _FIELD
    if _FIELD is None:
        from g4engine import Field
        _FIELD = Field
    return _FIELD.uniform(values, "local", measures=measures, axis="depth",
                          body=body)

MODULE_VERSION = 4

AVOGADRO = 6.02214076e23
EV_JOULE = 1.602176634e-19
G_TO_MOL_PER_J = 1.0 / (100.0 * EV_JOULE * AVOGADRO)
BOLTZMANN_EV = 8.617333262e-5


GAS_CONSTANT = 8.314462618          # J/mol/K
STEFAN_BOLTZMANN = 5.670374419e-8   # W/m2/K4
FARADAY = 96485.332                 # C/mol


def port_name(quantity, region):
    return quantity if region in (None, "", "*") else f"{quantity}@{region}"


def material_value(region, name, temperature=None, default=0.0):
    """
    One material property of a body, as a plain number.

    Anything the properties table cannot answer comes back as the default
    rather than as zero, because zero is a real value for most of these and a
    body with no Young's modulus is not a body with a modulus of nothing. A
    domain that gets the default should say so in what it reports.
    """
    try:
        found = region.material_property(name, temperature)
    except Exception:
        return float(default)
    if found is None or not getattr(found, "known", lambda: False)():
        return float(default)
    try:
        value = float(found.value)
    except (TypeError, ValueError):
        return float(default)
    return value if value != 0.0 else float(default)


def outer_area(region):
    """The body's external surface, m2 - what radiates, corrodes or ablates."""
    try:
        return float(g4regions.outer_area(region.volume))
    except Exception:
        return 0.0


def characteristic_length(region):
    """Volume over surface: the slab-equivalent half-thickness, in metres."""
    area = outer_area(region)
    try:
        volume = region.volume_m3()
    except Exception:
        return 0.0
    return volume / area if area > 0 else 0.0


# ===========================================================================
# Domains
# ===========================================================================

class Domain:
    """
    One piece of physics, contributing to a shared state.

    A subclass says what it provides and needs, claims whatever state it owns,
    and adds its terms. It never sees the whole state vector - only the slots it
    claimed and the ones it asked for by name.
    """

    ID = "domain"
    CAPABILITY = ""
    METHOD = ""
    PROVIDES = ()
    REQUIRES = ()
    # A domain that has to see the derivative other domains produced, rather
    # than only the state. Latent heat is the case that forced this: the
    # apparent-heat-capacity method corrects dT/dt, so it must run once dT/dt
    # exists. `configure` moves these to the end of the list, which is the only
    # place ordering is allowed to matter - everything else adds into `dy` and
    # is order independent by construction.
    LATE = False
    # Quantities this domain writes in `publish` without owning state for them.
    # They need ports of their own: output_specs only declares what is backed
    # by the state vector, so a derived value would otherwise be computed and
    # then have nowhere to go.
    PUBLISHES = ()
    # Of those, the ones whose value depends on a quantity arriving from
    # outside the model rather than on the state. The graph resolves this
    # block's non-feedthrough ports before it knows any inputs, so a port left
    # off this list but derived from a source is reported as zero while the
    # physics inside uses the real number - the same value in two places
    # disagreeing, which is worse than either being wrong. Reading a quantity
    # the model *owns* is not feedthrough: `input` takes those off the state.
    FEEDTHROUGH = ()

    def __init__(self, where=(), params=None):
        self.where = list(where)
        self.params = dict(params or {})

    def p(self, key, default=None):
        return self.params.get(key, default)

    def regions(self, model):
        """The bodies this domain acts in, in the model's own order."""
        if not self.where:
            return list(model.regions)
        wanted = set(self.where)
        return [r for r in model.regions if r.name in wanted]

    # -- lifecycle -----------------------------------------------------------
    def claim(self, model):
        """Take the state slots this domain owns. Optional."""

    def initial(self, model, y):
        """Write starting values into the slots this domain claimed."""

    def sources(self, model, t, y, u):
        """
        Publish source terms other domains will read this substep.

        Separate from `derivatives` because of ordering: fission power has to
        exist before the heat balance reads it, and both happen inside one
        evaluation of the right-hand side. Everything published here is summed,
        so several domains heating the same body is an ordinary case rather
        than a conflict.
        """

    def derivatives(self, model, t, y, dy, u):
        """Add this domain's terms. Never assign - other domains add too."""

    def publish(self, model, t, y, u, out):
        """Write anything worth reporting into the output ports."""

    def next_discontinuity(self, model, t, t_end):
        """Next known source jump or slope change in (t, t_end], if any."""
        return None

    def publishes(self, model, region):
        """
        Which of `PUBLISHES` this domain will really write, here.

        Asked rather than declared, for the same reason `Method.ready()` is: a
        class-level list is a claim, and a claim that is only true when some
        parameter was set drifts the moment it was not. Several of these are
        conditional - a complication probability needs a stated tolerance, a
        gas pressure needs a free volume to rise in - and a port declared but
        never written comes back as NaN, which is a silent zero that has
        learned to look like an error.
        """
        return tuple(self.PUBLISHES)

    def __repr__(self):
        return f"<{type(self).__name__} {self.where or 'everywhere'}>"


class SpeciesInventory(Domain):
    """
    How much of each species each body holds.

    Owns the amounts; runs no chemistry. Split from the kinetics on purpose:
    switching reactions off inside a lead shield should stop the reactions, not
    make the lead stop existing. It still has mass, and species can still
    diffuse into it.
    """

    ID = "species_inventory"
    PROVIDES = ("moles",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "moles", region.name, model.species,
                        _initial_moles(region, model.species))


class ChemistryKinetics(Domain):
    """Mass-action kinetics on the molecules in each body."""

    ID = "chemistry.kinetics"
    CAPABILITY, METHOD = "chemistry", "kinetics"
    PROVIDES = ("moles",)
    REQUIRES = ("temperature",)

    # Contributes to the inventory rather than owning it: see SpeciesInventory.
    def derivatives(self, model, t, y, dy, u):
        stoich = model.stoichiometry()
        if not stoich:
            return
        for region in self.regions(model):
            base = model.find("moles", region.name)
            if base is None:
                continue
            volume_l = region.volume_litres()
            if volume_l <= 0:
                continue
            temperature = max(model.temperature(y, region.name), 1.0)
            conc = [max(y[base + k], 0.0) / volume_l
                    for k in range(len(model.species))]
            for reaction, (orders, delta) in zip(model.reactions, stoich):
                rate = reaction.rate_constant(temperature)
                if rate == 0.0:
                    continue
                for index, order in orders:
                    c = conc[index]
                    if order == 1.0:
                        rate *= c
                    elif order == 2.0:
                        rate *= c * c
                    else:
                        rate = rate * (c ** order) if c > 0 else 0.0
                    if rate == 0.0:
                        break
                if rate == 0.0:
                    continue
                flow = rate * volume_l              # mol/L/s -> mol/s
                for index, d in delta:
                    dy[base + index] += d * flow


class RadiolysisG(Domain):
    """Dose creates radicals at their G values. Contributes; owns nothing."""

    ID = "radiolysis.g_values"
    CAPABILITY, METHOD = "radiolysis", "g_values"
    PROVIDES = ("moles",)
    REQUIRES = ("dose_rate",)

    def derivatives(self, model, t, y, dy, u):
        yields = model.g_values_indexed()
        if not yields:
            return
        for region in self.regions(model):
            base = model.find("moles", region.name)
            if base is None:
                continue
            dose = max(model.input(u, "dose_rate", region.name), 0.0)
            if dose <= 0:
                continue
            # G [mol/J] * dose [J/kg/s] * mass [kg] = mol/s
            factor = dose * region.mass_kg()
            for index, g_mol in yields:
                dy[base + index] += g_mol * factor


class SpeciesInterface(Domain):
    """Species crossing between bodies that touch. Contributes; owns nothing."""

    ID = "species_transport.interface"
    CAPABILITY, METHOD = "species_transport", "interface"
    PROVIDES = ("moles",)
    REQUIRES = ("moles",)

    def derivatives(self, model, t, y, dy, u):
        diffusivity = model.diffusivity_indexed()
        if not any(diffusivity):
            return
        for name_a, name_b, area, distance in model.interfaces:
            base_a = model.find("moles", name_a)
            base_b = model.find("moles", name_b)
            if base_a is None or base_b is None or distance <= 0:
                continue
            litres_a = model.region(name_a).volume_litres()
            litres_b = model.region(name_b).volume_litres()
            if litres_a <= 0 or litres_b <= 0:
                continue
            for k, d in enumerate(diffusivity):
                if d <= 0:
                    continue
                # mol/L -> mol/m3 is a factor of 1000.
                ca = max(y[base_a + k], 0.0) / litres_a * 1000.0
                cb = max(y[base_b + k], 0.0) / litres_b * 1000.0
                flow = d * area / distance * (ca - cb)          # mol/s
                dy[base_a + k] -= flow
                dy[base_b + k] += flow


class HeatLumped(Domain):
    """One temperature per body, with conduction across the contacts."""

    ID = "heat.lumped"
    CAPABILITY, METHOD = "heat", "lumped"
    PROVIDES = ("temperature",)
    # dose_rate is declared as well as heat_source because this domain really
    # does read it - deposited dose is a heating power. An undeclared read is
    # worse than useless: the boundary port would not exist, so whatever was
    # meant to supply it would have nowhere to connect and the term would
    # silently be zero.
    REQUIRES = ("heat_source", "dose_rate")

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "temperature", region.name, ["T"],
                        [region.temperature])

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            if region.fixed_temperature:
                continue
            slot = model.find("temperature", region.name)
            if slot is None:
                continue
            capacity = region.heat_capacity(model.at_temperature(y, region.name))
            if capacity <= 0:
                continue
            # Deposited dose is heat. The part that goes into breaking bonds is
            # accounted for by the chemistry and is a small fraction of a
            # percent, so counting the whole deposition here is not double
            # counting to any accuracy that matters.
            power = model.input(u, "heat_source", region.name)
            power += model.dose_heating(u, region)
            dy[slot] += power / capacity

        if not model.conduction:
            return
        for name_a, name_b, area, distance in model.interfaces:
            a, b = model.region(name_a), model.region(name_b)
            slot_a = model.find("temperature", name_a)
            slot_b = model.find("temperature", name_b)
            if slot_a is None or slot_b is None or distance <= 0:
                continue
            ka = a.conductivity(model.at_temperature(y, name_a))
            kb = b.conductivity(model.at_temperature(y, name_b))
            if ka <= 0 or kb <= 0:
                continue
            # Series resistance of the two halves, which is what makes an
            # insulating layer beside a conductor behave like an insulator.
            conductance = area / (0.5 * distance / ka + 0.5 * distance / kb)
            flow = conductance * (y[slot_a] - y[slot_b])
            ca = a.heat_capacity(model.at_temperature(y, name_a))
            cb = b.heat_capacity(model.at_temperature(y, name_b))
            if not a.fixed_temperature and ca > 0:
                dy[slot_a] -= flow / ca
            if not b.fixed_temperature and cb > 0:
                dy[slot_b] += flow / cb


class DamageNRT(Domain):
    """NRT displacements from the non-ionising dose."""

    ID = "lattice_damage.niel_dpa"
    CAPABILITY, METHOD = "lattice_damage", "niel_dpa"
    PROVIDES = ("dpa",)
    REQUIRES = ("niel_rate",)

    def claim(self, model):
        # A component part-way through its life starts part-way through its
        # dose. Without this every study begins with pristine metal, which
        # rules out the question anybody actually asks about an old vessel.
        start = float(self.p("initial_dpa", 0.0))
        for region in self.regions(model):
            model.claim(self, "dpa", region.name, ["dpa"], [start])

    def rate(self, model, region, u):
        niel = max(model.input(u, "niel_rate", region.name), 0.0)
        if niel <= 0:
            return 0.0
        molar = region.mean_molar_mass()
        if molar <= 0:
            return 0.0
        atoms_per_kg = 1000.0 * AVOGADRO / molar
        ev_per_atom = niel / (atoms_per_kg * EV_JOULE)
        # The material knows its own displacement threshold - 90 eV for
        # tungsten, 25 for aluminium - and taking a blanket 40 makes the damage
        # in a heavy metal more than twice what it should be. A value set on
        # the domain wins, then the material, then the body's own setting.
        threshold = float(self.p("displacement_energy", 0.0) or 0.0)
        if threshold <= 0:
            found = region.material_property("displacement_energy")
            if found is not None and found.value > 0:
                threshold = float(found.value)
        if threshold <= 0:
            threshold = float(getattr(region, "displacement_energy", 40.0))
        if threshold <= 0:
            return 0.0
        return 0.8 * ev_per_atom / (2.0 * threshold)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("dpa", region.name)
            if slot is not None:
                dy[slot] += self.rate(model, region, u)


class DefectRateTheory(Domain):
    """Vacancy and interstitial kinetics under irradiation."""

    ID = "defect_kinetics.rate_theory"
    CAPABILITY, METHOD = "defect_kinetics", "rate_theory"
    PROVIDES = ("defect_conc",)
    REQUIRES = ("dpa", "temperature")

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "defect_conc", region.name, ["Cv", "Ci"],
                        [0.0, 0.0])

    def derivatives(self, model, t, y, dy, u):
        damage = model.domain_of("dpa")
        for region in self.regions(model):
            base = model.find("defect_conc", region.name)
            if base is None:
                continue
            temperature = max(model.temperature(y, region.name), 1.0)
            dpa_rate = damage.rate(model, region, u) if damage else 0.0
            cv, ci = max(y[base], 0.0), max(y[base + 1], 0.0)
            efficiency = float(self.p("cascade_efficiency",
                                      getattr(region, "cascade_efficiency", 0.3)))
            sink = float(self.p("sink_strength",
                                getattr(region, "sink_strength", 1e14)))
            # Mobility is what separates a vacancy from an interstitial: both
            # are made in pairs, and only the difference in how fast they leave
            # decides what is left behind. Constants as in g4physics.
            kt = BOLTZMANN_EV * temperature
            dv = 1e-5 * math.exp(-1.3 / kt)
            di = 1e-7 * math.exp(-0.3 / kt)
            k_iv = 4.0 * math.pi * 5e-10 * (dv + di) / 1.18e-29
            production = efficiency * dpa_rate
            recombination = k_iv * cv * ci
            dy[base] += production - recombination - sink * dv * cv
            dy[base + 1] += production - recombination - sink * 1.05 * di * ci


class PointKinetics(Domain):
    """
    Neutron power and its delayed precursors, integrated with everything else.

    This is the answer to a transport code being too slow to couple tightly. It
    is not asked to be fast: it is asked for *coefficients* - how reactivity
    responds to fuel temperature, to coolant temperature, to where the rod is,
    plus the delayed fractions and the generation time - and those go into the
    equations below, which are cheap enough to solve at whatever resolution the
    integrator wants.

        dn/dt   = (rho - beta)/Lambda * n + sum_i lambda_i * C_i
        dC_i/dt = beta_i/Lambda * n - lambda_i * C_i

    So the power follows a rod movement in milliseconds while the transport
    code runs once a minute, and the feedback closes inside a single implicit
    solve rather than across a macro step. The generation time is around 2e-5 s
    and the slowest precursor decays in about a minute, which is six orders of
    magnitude in one system - stiff by construction, and exactly what ros2 is
    for.

    What this is not: a spatial calculation. Point kinetics assumes the flux
    shape does not change, so it is wrong for anything where the shape is the
    story - a rod worth several dollars, a large loosely coupled core, a
    local excursion. The shape is what the engine is for, and re-running it is
    what keeps these coefficients honest.
    """

    ID = "neutronics.point_kinetics"
    CAPABILITY, METHOD = "neutronics", "point_kinetics"
    PROVIDES = ("neutron_power", "heat_source", "reactivity")
    PUBLISHES = ("reactivity",)
    REQUIRES = ("temperature",)

    # Six-group delayed data for thermal fission in U-235. Conventional values;
    # an engine that reports its own replaces them.
    BETA = (0.000215, 0.001424, 0.001274, 0.002568, 0.000748, 0.000273)
    LAMBDA = (0.0124, 0.0305, 0.111, 0.301, 1.14, 3.01)

    def claim(self, model):
        for region in self.regions(model):
            names = ["n"] + ["C%d" % (i + 1) for i in range(len(self.BETA))]
            beta = self._beta(model)
            gen = self._generation(model)
            # Start critical and in equilibrium, so nothing moves until
            # something actually perturbs it.
            initial = [1.0] + [b / (gen * lam)
                               for b, lam in zip(beta, self._lambda(model))]
            model.claim(self, "neutron_power", region.name, names, initial)

    # -- coefficients, from the engine where it gave any ------------------
    def _beta(self, model):
        given = model.coefficients.get("beta_groups")
        if given and len(given) == len(self.BETA):
            return [float(b) for b in given]
        return list(self.BETA)

    def _lambda(self, model):
        given = model.coefficients.get("lambda_groups")
        if given and len(given) == len(self.LAMBDA):
            return [float(v) for v in given]
        return list(self.LAMBDA)

    def _generation(self, model):
        return max(model.coefficient("generation_time",
                                     self.p("generation_time", 2.0e-5)), 1e-9)

    def reactivity(self, model, y, region, t=0.0):
        """Absolute reactivity now: external, plus every feedback in force."""
        rho = model.coefficient("reactivity_external",
                                self.p("reactivity_external", 0.0))
        reference = float(self.p("reference_temperature", 293.15))
        for name, coefficient in (("fuel", "alpha_fuel"),
                                  ("moderator", "alpha_moderator")):
            # An engine's number wins; a stated one is the fallback. Without
            # the fallback these coefficients were zero unless some engine had
            # reported them, so point kinetics run on its own had no Doppler
            # feedback at all - a reactor model with no feedback, quietly.
            alpha = model.coefficient(coefficient, self.p(coefficient, 0.0))
            if alpha == 0.0:
                continue
            body = self.p(name + "_body", region.name)
            temperature = model.temperature(y, body)
            rho += alpha * (temperature - reference)

        # A control rod is worth reactivity by where it is, and where it is
        # comes from its motion formula evaluated at this instant - not from
        # the last time the transport code ran. The engine supplies how much a
        # centimetre is worth; the model supplies the centimetres, continuously.
        alpha_rod = model.coefficient("alpha_rod", self.p("alpha_rod", 0.0))
        if alpha_rod:
            rod = self.p("rod_body", "")
            position = model.body_position(rod, t)
            if position is not None:
                rho += alpha_rod * (position - float(self.p("rod_reference", 0.0)))
        return rho

    def derivatives(self, model, t, y, dy, u):
        beta = self._beta(model)
        lam = self._lambda(model)
        gen = self._generation(model)
        total_beta = sum(beta)
        for region in self.regions(model):
            base = model.find("neutron_power", region.name)
            if base is None:
                continue
            n = y[base]
            rho = self.reactivity(model, y, region, t)
            precursors = sum(lam[i] * y[base + 1 + i] for i in range(len(beta)))
            dy[base] += (rho - total_beta) / gen * n + precursors
            for i, (b, l) in enumerate(zip(beta, lam)):
                dy[base + 1 + i] += b / gen * n - l * y[base + 1 + i]

    def sources(self, model, t, y, u):
        """Fission power, published where the heat balance will read it."""
        rated = float(self.p("rated_power", 0.0))
        if rated <= 0:
            return
        for region in self.regions(model):
            base = model.find("neutron_power", region.name)
            if base is not None:
                model.contribute("heat_source", region.name,
                                 rated * max(y[base], 0.0))

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            base = model.find("neutron_power", region.name)
            if base is None:
                continue
            out[port_name("neutron_power", region.name)] = y[base]
            out[port_name("reactivity", region.name)] = \
                self.reactivity(model, y, region, t) * 1e5   # pcm


DOMAINS = {cls.ID: cls for cls in (
    SpeciesInventory, ChemistryKinetics, RadiolysisG, SpeciesInterface,
    HeatLumped, DamageNRT, DefectRateTheory, PointKinetics)}


# ===========================================================================
# Existing blocks, as domains
#
# g4blocks and g4physics already hold a good deal of working physics - a PID
# controller, a trip, a decay chain, defect hardening, a convective link - all
# written as g4system Blocks with their own ports. None of it was reachable
# from a study, because a study speaks in catalog quantities and a block speaks
# in whatever its author called things.
#
# So this is a translation layer rather than new physics: the block keeps its
# own state inside the shared vector, and a declared map turns its port names
# into catalog quantities. That is the only reason it needs to exist, and it is
# why the map is written out per block instead of guessed - `q`, `out`, `over`
# and `tau` are not quantities, and pretending they were would connect things
# that should not be connected.
# ===========================================================================

class BlockDomain(Domain):
    """One existing g4system Block, participating as a domain."""

    BLOCK = ""              # registered block type
    GROUP = ""              # state group to claim
    INPUTS = {}             # block port -> catalog quantity
    PARAM_INPUTS = {}       # block port -> domain parameter holding a constant
    OUTPUTS = {}            # block port -> catalog quantity, published
    SOURCES = {}            # block port -> catalog quantity, added as a source
    SOURCE_SIGN = {}        # block port -> +1 or -1 when it is a loss
    # block port -> factor turning the block's unit into the catalog's.
    #
    # A block was written for whoever wired it up and says what it likes: the
    # swelling block reports per cent and megapascals, while the catalog's
    # `swelling` is a fraction and `yield_strength` is in pascals. Connecting
    # those names without a factor is a hundredfold error that looks like a
    # working model - the criterion `swelling_limit` is 0.05, and 5% arriving
    # as 5.0 breaks it at once and silently. A translation layer that does not
    # translate the units is not a translation layer.
    OUTPUT_SCALE = {}

    def __init__(self, where=(), params=None):
        super().__init__(where, params)
        self._blocks = {}       # region -> (block, base index, width)

    def _make(self, region):
        import g4system
        block = g4system.make_block(self.BLOCK, f"{self.ID}:{region.name}",
                                    self._block_params())
        block.configure()
        return block

    def _block_params(self):
        """Everything the user set that is not one of our own knobs."""
        reserved = set(self.PARAM_INPUTS.values()) | {"watch"}
        return {k: v for k, v in self.params.items() if k not in reserved}

    def claim(self, model):
        for region in self.regions(model):
            try:
                block = self._make(region)
            except Exception as error:
                raise SystemError(
                    f"{self.ID} in {region.name}: cannot configure {self.BLOCK}: {error}"
                ) from error
            # Done here rather than in `_make` so that no subclass has to know
            # about it: several override `_make` with their own signature.
            if hasattr(block, "field_in"):
                block.field_in = self._field_reader(model, region)
            names = block.state_names()
            base = None
            if names:
                base = model.claim(self, self.GROUP or self.ID, region.name,
                                   names, block.initial_state())
            self._blocks[region.name] = (block, base, len(names))

    # -- talking to the block ------------------------------------------------
    def _inputs(self, model, u, region):
        # Start from the block's own declared defaults, then override with the
        # ports this map actually connects. A block reads whatever ports it
        # declares, and a wrapper that only supplies the mapped ones leaves the
        # rest missing entirely - `diffusion1d` raises a KeyError on its
        # `source` port rather than treating it as zero. Not every port a block
        # offers has a catalog quantity worth connecting it to, and the ones
        # that do not should be at their defaults rather than absent.
        values = {}
        entry = self._blocks.get(region.name)
        if entry is not None and entry[0] is not None:
            for spec in entry[0].input_specs():
                values[spec.name] = spec.default
        for port, quantity in self.INPUTS.items():
            name = self.p("watch", quantity) if quantity == "$watch" else quantity
            values[port] = model.input(u, name, region.name)
        for port, param in self.PARAM_INPUTS.items():
            values[port] = float(self.p(param, 0.0) or 0.0)
        return values

    def _slice(self, y, base, width):
        return list(y[base:base + width]) if base is not None else []

    def next_discontinuity(self, model, t, t_end):
        events = [block.next_discontinuity(t, t_end)
                  for block, _base, _width in self._blocks.values()
                  if hasattr(block, "next_discontinuity")]
        return min((event for event in events if event is not None), default=None)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            entry = self._blocks.get(region.name)
            if entry is None:
                continue
            block, base, width = entry
            if base is None or not width:
                continue
            values = block.derivatives(t, self._slice(y, base, width),
                                       self._inputs(model, u, region))
            for index, value in enumerate(values[:width]):
                dy[base + index] += value

    def sources(self, model, t, y, u):
        if not self.SOURCES:
            return
        for region in self.regions(model):
            out = self._outputs(model, t, y, u, region)
            for port, quantity in self.SOURCES.items():
                if port in out:
                    sign = self.SOURCE_SIGN.get(port, 1.0)
                    model.contribute(quantity, region.name, sign * out[port])

    def publish(self, model, t, y, u, out_ports):
        for region in self.regions(model):
            out = self._outputs(model, t, y, u, region)
            for port, quantities in self.OUTPUTS.items():
                if port not in out:
                    continue
                # One port may answer for more than one catalog quantity: a
                # face's power and that same power per unit area are one
                # number measured two ways, and publishing only one of them
                # leaves the other to be guessed at downstream.
                if isinstance(quantities, str):
                    quantities = (quantities,)
                for quantity in quantities:
                    out_ports[port_name(quantity, region.name)] =                         self.convert_output(port, quantity, out[port], region)

    def convert_output(self, port, quantity, value, region):
        """
        A block's own output, in the units the catalog defines the quantity in.

        A block speaks its own language - `q_right` is a power in watts,
        because that is what a conduction bar computes - and the quantity it
        publishes as may be defined differently. `OUTPUT_SCALE` covers the
        constant conversions; anything needing the body itself overrides this.
        """
        return value * self.OUTPUT_SCALE.get(port, 1.0)

    def _outputs(self, model, t, y, u, region):
        entry = self._blocks.get(region.name)
        if entry is None:
            return {}
        block, base, width = entry
        try:
            return block.outputs(t, self._slice(y, base, width),
                                 self._inputs(model, u, region))
        except Exception:
            return {}


def _block_domain(id, capability, method, block, group, provides=(),
                  requires=(), publishes=(), inputs=None, param_inputs=None,
                  outputs=None, sources=None, signs=None, defaults=None,
                  scale=None):
    """Define one wrapped block, and hand the class back for registration."""
    return type("Wrapped_" + block.title().replace("_", ""), (BlockDomain,), {
        "ID": id, "CAPABILITY": capability, "METHOD": method,
        "BLOCK": block, "GROUP": group,
        "PROVIDES": tuple(provides), "REQUIRES": tuple(requires),
        "PUBLISHES": tuple(publishes),
        "INPUTS": dict(inputs or {}), "PARAM_INPUTS": dict(param_inputs or {}),
        "OUTPUTS": dict(outputs or {}), "SOURCES": dict(sources or {}),
        "SOURCE_SIGN": dict(signs or {}), "OUTPUT_SCALE": dict(scale or {}),
        "__doc__": f"{capability}.{method}, on the existing {block!r} block.",
    })


# The seven that map cleanly. Anything whose ports do not line up with a
# catalog quantity is deliberately left out rather than connected loosely:
# a shielding block wired to the wrong units is worse than one that says it is
# not built.
WRAPPED = [
    _block_domain("trips.threshold", "trips", "threshold", "threshold", "trip",
                  provides=["trip_state"], requires=["temperature"],
                  publishes=["trip_state"],
                  inputs={"in": "$watch"}, outputs={"over": "trip_state"}),

    _block_domain("control_loop.pid", "control_loop", "pid", "pid", "pid",
                  provides=["control_signal"], requires=["temperature"],
                  publishes=["control_signal"],
                  inputs={"measurement": "$watch"},
                  param_inputs={"setpoint": "setpoint"},
                  outputs={"out": "control_signal"}),

    _block_domain("control_loop.on_off", "control_loop", "on_off", "threshold",
                  "onoff", provides=["control_signal"],
                  requires=["temperature"], publishes=["control_signal"],
                  inputs={"in": "$watch"}, outputs={"over": "control_signal"}),

    _block_domain("semiconductor_damage.lifetime_damage",
                  "semiconductor_damage", "lifetime_damage", "carriers",
                  "carriers", provides=["carrier_lifetime"],
                  requires=["dose_rate", "neutron_flux"],
                  publishes=["carrier_lifetime"],
                  inputs={"dose_rate": "dose_rate",
                          "fluence_rate": "neutron_flux"},
                  outputs={"tau": "carrier_lifetime"}),

    _block_domain("embrittlement.hardening", "embrittlement", "hardening",
                  "swelling", "hardening",
                  provides=["swelling", "yield_strength", "dbtt_shift"],
                  requires=["dpa", "defect_conc"],
                  publishes=["swelling", "yield_strength", "dbtt_shift"],
                  inputs={"dpa": "dpa", "defect_density": "defect_conc"},
                  outputs={"swelling": "swelling",
                           "yield_strength": "yield_strength",
                           "dbtt_shift": "dbtt_shift"},
                  # per cent -> fraction, MPa -> Pa. The transition shift is
                  # already in the kelvin the catalog asks for.
                  scale={"swelling": 0.01, "yield_strength": 1e6}),

    # The activity is *contributed* as well as published. Publishing alone puts
    # it on an output port, which anything outside the model can read and
    # nothing inside it can: a decay-heat or a dose domain in the same model
    # asking for `activity` would find no state, no source and no input port,
    # and get zero. Contributing puts it where `input` looks, in the same
    # substep, which is how one domain inside the model feeds another.
    _block_domain("depletion.bateman", "depletion", "bateman", "decay_chain",
                  "inventory", provides=["activity"],
                  requires=["neutron_flux"], publishes=["activity"],
                  inputs={"production": "neutron_flux"},
                  outputs={"total_Bq": "activity"},
                  sources={"total_Bq": "activity"}),

    _block_domain("radiative_exchange.gray_ambient", "radiative_exchange",
                  "gray_ambient", "thermal_link", "radiation",
                  provides=["heat_flux"], requires=["temperature"],
                  inputs={"T_hot": "temperature"},
                  param_inputs={"T_cold": "ambient_temperature"},
                  sources={"q": "heat_source"}, signs={"q": -1.0}),

    _block_domain("convection.correlation", "convection", "correlation",
                  "coolant", "convection", provides=["htc"],
                  requires=["temperature", "mass_flow"],
                  inputs={"T_wall": "temperature", "m_dot": "mass_flow"},
                  sources={"q": "heat_source"}, signs={"q": -1.0}),
]

for _cls in WRAPPED:
    DOMAINS[_cls.ID] = _cls


# ---------------------------------------------------------------------------
# Two wrapped blocks that need the body's own numbers
#
# `thermal_bar` and `diffusion1d` are the two blocks whose parameters are
# material properties rather than settings. Handing them the block defaults -
# aluminium, 100 mm long - while the body they stand for is something else
# entirely would be worse than not offering them, so these fill the geometry
# and the properties in from the region before the block is made. Anything
# stated on the domain still wins.
# ---------------------------------------------------------------------------

class MaterialBlockDomain(BlockDomain):
    """A wrapped block whose parameters come from the body it stands for."""

    def _from_region(self, region):
        return {}

    def _make(self, region):
        import g4system
        params = dict(self._from_region(region))
        params.update(self._block_params())         # anything stated wins
        block = g4system.make_block(self.BLOCK, f"{self.ID}:{region.name}",
                                    params)
        block.configure()
        return block

    def _field_reader(self, model, region):
        """Let a wrapped block see the shape behind an input it is given.

        The block's port names its own idea of a quantity; `INPUTS` says which
        catalog quantity that is, and the coupled model is what receives the
        distribution from outside. Read through at call time rather than
        bound now, because the model is only wired to its neighbours once the
        run starts.
        """
        def read(port, _name=region.name):
            quantity = self.INPUTS.get(port)
            if quantity is None:
                return None
            reader = getattr(model, "field_for_port", None)
            if reader is None:
                return None
            return reader(port_name(quantity, _name))
        return read


def _region_shape(region):
    """(shape, (inner, outer)) for a body, in metres, or planar if unclear."""
    volume = getattr(region, "volume", None)
    if not isinstance(volume, dict):
        return "planar", (0.0, 0.0)
    scale = g4regions._scale(volume)
    params = volume.get("params") or {}
    kind = volume.get("shape")
    if kind == "sphere":
        return "spherical", (float(params.get("rmin", 0.0)) * scale,
                             float(params.get("rmax", 0.0)) * scale)
    if kind == "tube":
        return "cylindrical", (float(params.get("rmin", 0.0)) * scale,
                               float(params.get("rmax", 0.0)) * scale)
    return "planar", (0.0, 0.0)


class HeatStack1D(MaterialBlockDomain):
    """
    A temperature profile through a body, instead of one number for it.

    The answer to the limit written on `heat.lumped`: no gradient inside a
    body. Where the gradient is the story - the back face of a heat shield, the
    centre of a fuel pellet, the through-wall stress in a vessel - one lumped
    temperature is not a coarse answer, it is the wrong question.

    Length, area, conductivity, density and specific heat are taken from the
    body itself, so the stack really is that body: the length is its
    slab-equivalent thickness and the area is what that length is a thickness
    of. State any of them to override.

    Owning `temperature` for a body means `heat.lumped` cannot also have it,
    which is the point - two things solving for one temperature is the error
    `claim` exists to catch. What the rest of the model reads as this body's
    temperature is the first node, and `T_max` is published beside it.
    """

    ID = "heat.stack_1d"
    CAPABILITY, METHOD = "heat", "stack_1d"
    BLOCK, GROUP = "thermal_bar", "temperature"
    PROVIDES = ("temperature",)
    # dose_rate for the same reason `heat.lumped` declares it: deposited dose
    # is a heating power, and a heat method that reads only `heat_source` turns
    # every irradiation into a body that never warms up. Declaring it is what
    # creates the port for it to arrive on.
    REQUIRES = ("heat_source", "dose_rate")
    PUBLISHES = ("temperature_max", "temperature_back", "heat_flux",
                 "face_power")
    INPUTS = {"q_in": "heat_source"}
    PARAM_INPUTS = {"T_left": "left_temperature", "T_right": "right_temperature"}
    # `q_right` is the power leaving the right face, in watts. It answers for
    # both quantities: as itself for `face_power`, and divided by the face
    # area for `heat_flux`. It used to be published straight into `heat_flux`,
    # which the catalog defines in W/m2 - correct only for a face of exactly
    # one square metre, and wrong by the area everywhere else while still
    # looking entirely like a heat flux.
    OUTPUTS = {"T_max": "temperature_max", "T_last": "temperature_back",
               "q_right": ("heat_flux", "face_power")}

    def convert_output(self, port, quantity, value, region):
        if quantity != "heat_flux":
            return super().convert_output(port, quantity, value, region)
        entry = self._blocks.get(region.name)
        if entry is None:
            return 0.0
        # The area of the face the power actually crosses. For a slab that is
        # the cross-section it was built with; for a pellet or a shell it is
        # the curved outer surface, which is a different number - dividing by
        # the equivalent slab's area overstated a pellet's flux by half.
        area = float(entry[0].surface_area("right"))
        if not area > 0:
            raise SystemError(
                f"{self.ID} in {region.name}: a heat flux needs a face area, "
                f"and this stack has {area!r}")
        return value / area

    def _from_region(self, region):
        temperature = region.temperature
        thickness = max(2.0 * characteristic_length(region), 1e-6)
        # This is an equivalent planar slab. Its cross-section times length
        # must equal the material volume, not twice it via the total surface.
        area = region.volume_m3() / thickness
        # A face nobody said anything about is insulated, not held at zero.
        # The block's own default for the right face is "fixed", and fixed to
        # an unstated temperature is fixed to 0 K - a boundary condition that
        # is both catastrophic and quiet. Stating a face temperature is what
        # turns that face on.
        params = {"length": thickness, "area": max(area, 1e-9),
                  "k": max(region.conductivity(temperature), 1e-6),
                  "rho": max(region.density() * 1000.0, 1e-3),
                  "cp": max(region.heat_capacity(temperature)
                            / max(region.mass_kg(), 1e-12), 1.0),
                  "T0": temperature,
                  "left_bc": "fixed" if self._fixed_face("left_temperature")
                             else "insulated",
                  "right_bc": "fixed" if self._fixed_face("right_temperature")
                              else "insulated",
                  "n_nodes": int(self.p("nodes", 10)),
                  "heat_remainder": str(self.p("heat_remainder", "volume"))}
        params.update(self._shape_of(region))
        for knob in ("k_of_T", "cp_of_T"):
            expression = str(self.p(knob, "") or "").strip()
            if expression:
                params[knob] = expression
        return params

    def derivatives(self, model, t, y, dy, u):
        super().derivatives(model, t, y, dy, u)
        self._conduct_contacts(model, y, dy)

    def _conduct_contacts(self, model, y, dy):
        """Heat across every contact this domain is responsible for.

        Series resistance, written out rather than approximated: from the
        touching node to its own surface on each side, plus a gap between them
        if one was stated. A profile's side is the exact half-cell conductance
        the block already computes, so the resistance is the one the mesh
        actually has - not half a body, which is what a lumped contact must
        assume because a lumped body has no inside.

        Only one domain may add each contact or the heat crosses twice. The
        owner of the first-named body claims it; where that owner is not a
        stack, the second's does.
        """
        if not model.conduction:
            return
        for name_a, name_b, area, _distance in model.interfaces:
            if area <= 0:
                continue
            owner_a = model._owner.get(("temperature", name_a))
            owner_b = model._owner.get(("temperature", name_b))
            responsible = owner_a if isinstance(owner_a, HeatStack1D) else owner_b
            if responsible is not self:
                continue
            sides = []
            for near, far, owner in ((name_a, name_b, owner_a),
                                     (name_b, name_a, owner_b)):
                side = self._side(model, y, near, far, owner, area)
                if side is None:
                    break
                sides.append(side)
            if len(sides) != 2:
                continue
            (slot_a, res_a, cap_a, fixed_a), (slot_b, res_b, cap_b, fixed_b) = sides
            gap = self._gap_resistance(model, name_a, name_b, area)
            total = res_a + res_b + gap
            if total <= 0:
                continue
            flow = (y[slot_a] - y[slot_b]) / total
            if not fixed_a and cap_a > 0:
                dy[slot_a] -= flow / cap_a
            if not fixed_b and cap_b > 0:
                dy[slot_b] += flow / cap_b

    def _gap_resistance(self, model, name_a, name_b, area):
        """K/W of an imperfect contact, from whichever side stated one.

        One interface has one conductance. If both bodies state one and they
        differ, that is two answers to a single physical question and there is
        no defensible way to pick - so it is refused rather than resolved by
        whichever happens to be larger.
        """
        stated = {}
        for name in (name_a, name_b):
            owner = model._owner.get(("temperature", name))
            if not isinstance(owner, HeatStack1D):
                continue
            conductance = float(owner.p("gap_conductance", 0.0) or 0.0)
            if conductance < 0:
                raise SystemError(f"{name}: a gap conductance cannot be negative")
            if conductance > 0:
                stated[name] = conductance
        if len(set(stated.values())) > 1:
            raise SystemError(
                f"Contact {name_a} / {name_b}: " +
                " and ".join(f"{n} says {v:g} W/m2/K" for n, v in stated.items())
                + ". One interface has one conductance; state it on one side, "
                  "or state the same value on both.")
        if not stated:
            return 0.0
        return 1.0 / (next(iter(stated.values())) * area)

    def _side(self, model, y, near, far, owner, area):
        """(slot, resistance to the surface, capacity, fixed) for one side."""
        region = model.region(near)
        if region is None:
            return None
        if isinstance(owner, HeatStack1D):
            face = model.face_of(near, far)
            entry = owner._blocks.get(near)
            if face is None or entry is None:
                return None
            _block, base, _width = entry
            slot = base + face
            conductance = owner.face_conductance(near, y[slot], face)
            if conductance <= 0:
                return None
            # The face cell's capacity where it currently is, since a
            # temperature-dependent specific heat makes that a different
            # number at 300 K and at 1500 K.
            return (slot, 1.0 / conductance,
                    entry[0].capacity_of(face, y[slot]),
                    region.fixed_temperature)
        slot = model.find("temperature", near)
        if slot is None:
            return None
        temperature = model.at_temperature(y, near)
        conductivity = region.conductivity(temperature)
        half = 0.5 * max(2.0 * characteristic_length(region), 1e-9)
        if conductivity <= 0:
            return None
        return (slot, half / (conductivity * area),
                region.heat_capacity(temperature), region.fixed_temperature)

    def contact_face(self, model, near, far):
        """Which cell of `near`'s profile touches `far`, or None if unknown.

        Nested bodies answer this themselves: two shells meet where one's
        outer radius is the other's inner radius, so whichever radius they
        share names the face. A stated `contact_face` overrides that and is
        the only answer available for a body with no radii - a box's
        equivalent slab has no orientation in the model, and inventing one
        would put the heat in at the wrong end silently.
        """
        stated = str(self.p("contact_face", "auto") or "auto")
        entry = self._blocks.get(near)
        last = (len(entry[0]._centres) - 1) if entry else 0
        if stated == "front":
            return 0
        if stated == "back":
            return last
        if stated != "auto":
            raise SystemError(
                f"{self.ID} in {near}: contact_face must be 'auto', 'front' "
                f"or 'back', not {stated!r}")
        here, there = model.region(near), model.region(far)
        if here is None or there is None:
            return None
        mine, theirs = _region_shape(here), _region_shape(there)
        if mine[0] == "planar" or theirs[0] == "planar":
            return None
        (inner, outer), (other_in, other_out) = mine[1], theirs[1]
        if outer > 0 and abs(outer - other_in) <= 1e-9 * max(outer, 1.0):
            return last              # my outer surface is their inner one
        if inner > 0 and abs(inner - other_out) <= 1e-9 * max(inner, 1.0):
            return 0                 # my inner surface is their outer one
        return None

    def cell_measures(self, region_name):
        """How much body each cell of this profile is, in cubic metres."""
        entry = self._blocks.get(region_name)
        return list(entry[0]._volumes) if entry else None

    def face_conductance(self, region_name, temperature, face):
        """W/K from the touching cell's node out to the surface it touches."""
        entry = self._blocks.get(region_name)
        if entry is None:
            return 0.0
        block = entry[0]
        conductance = (block._left_cond if face == 0 else block._right_cond)
        return conductance * block._k_at(temperature)

    def _block_params(self):
        """Our own knobs are not the block's.

        `geometry: auto` means "ask the body", which `_from_region` has
        already done; passing the word through would hand the block a shape it
        has never heard of. An empty `k_of_T` or `cp_of_T` means "use the
        constant", and the block reads an empty expression the same way, but
        dropping it here keeps the two from disagreeing later.
        """
        params = super()._block_params()
        if params.get("geometry") in (None, "", "auto"):
            params.pop("geometry", None)
        params.pop("contact_face", None)
        params.pop("gap_conductance", None)
        for knob in ("k_of_T", "cp_of_T"):
            if not str(params.get(knob, "") or "").strip():
                params.pop(knob, None)
        params.pop("reduction", None)
        return params

    def _shape_of(self, region):
        """Solve the body as the shape it is, when it is one this can solve.

        A pellet is not a slab. Its outer cells hold hundreds of times the
        material of its centre and conduct across a much larger face, so the
        equivalent planar slab gets both the shape of the profile and the peak
        wrong however carefully its volume is preserved. The body already says
        which shape it is, so ask it rather than making the user restate it.

        Anything else - a box, an imported mesh - stays the equivalent slab it
        always was, and `geometry` overrides all of this.
        """
        stated = str(self.p("geometry", "auto") or "auto")
        volume = region.volume_m3()
        shape, sizes = _region_shape(region)
        if stated != "auto":
            shape = stated
        if shape == "planar" or volume <= 0:
            return {}
        inner, outer = sizes
        if not outer > inner >= 0:
            return {}
        if shape == "spherical":
            return {"geometry": "spherical", "r_inner": inner,
                    "length": outer - inner}
        # A cylinder's shells depend on how tall it is, and the height that
        # matters is the one that reproduces this body's volume.
        span = math.pi * (outer * outer - inner * inner)
        return {"geometry": "cylindrical", "r_inner": inner,
                "length": outer - inner,
                "length_z": max(volume / span, 1e-12) if span > 0 else 1e-12}

    def claim(self, model):
        super().claim(model)
        how = str(self.p("reduction", "mean") or "mean")
        if how not in model.REDUCTIONS:
            raise SystemError(
                f"{self.ID}: unknown temperature reduction {how!r}. Choose "
                f"one of {', '.join(model.REDUCTIONS)}.")
        # Whoever owns the profile decides what a single temperature means for
        # this body, so a consumer asking for one gets a named answer rather
        # than whichever node happened to be first.
        for region in self.regions(model):
            model.temperature_reduction[region.name] = how

    def _fixed_face(self, name):
        value = self.p(name)
        if value is None:
            return False
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise SystemError(f"{name} must be finite and nonnegative; zero means insulated")
        return value > 0

    def _inputs(self, model, u, region):
        values = super()._inputs(model, u, region)
        # And if a face is fixed but the number went missing anywhere along the
        # way, hold it at the body's own starting temperature rather than at
        # absolute zero.
        for port, param in (("T_left", "left_temperature"),
                            ("T_right", "right_temperature")):
            if not self._fixed_face(param):
                values[port] = region.temperature
        values["q_in"] = values.get("q_in", 0.0) + model.dose_heating(u, region)
        return values


class SpeciesProfile1D(MaterialBlockDomain):
    """
    One species diffusing through a wall, resolved across the thickness.

    `species_transport.interface` moves material between bodies as if each were
    well mixed, which is right for a fluid and wrong for a wall: what a
    permeation problem wants is the profile, because the breakthrough time is
    set by the profile filling and the steady flux by its slope.

    Tritium out of a breeder and through a coolant pipe is the case this was
    built for, and hydrogen into a pressure vessel is the same equation.

    The thickness comes from the body. `D0` and `Ea` do not - they are
    measurements for that species in that material, and the block's defaults
    are hydrogen-in-steel-ish rather than anything specific.
    """

    ID = "species_transport.profile_1d"
    CAPABILITY, METHOD = "species_transport", "profile_1d"
    BLOCK, GROUP = "diffusion1d", "concentration_profile"
    PROVIDES = ("concentration_profile",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("permeation_flux", "wall_inventory", "concentration")
    INPUTS = {"T": "temperature"}
    PARAM_INPUTS = {"C_left": "inlet_concentration",
                    "C_right": "outlet_concentration"}
    OUTPUTS = {"flux_out": "permeation_flux", "inventory": "wall_inventory",
               "C_mid": "concentration"}

    def _from_region(self, region):
        return {"thickness": max(2.0 * characteristic_length(region), 1e-9),
                "n_nodes": int(self.p("nodes", 20))}


DOMAINS[HeatStack1D.ID] = HeatStack1D
DOMAINS[SpeciesProfile1D.ID] = SpeciesProfile1D


# ---------------------------------------------------------------------------
# Motion
#
# A body's position was already a formula - g4motion parses it, the preview
# scrubs it, and `body_position` evaluates it every substep. What was missing
# was any of that being reachable from a study, and one piece of physics: a
# drive can only move so fast, and `rate_limit` was stored and never applied.
# ---------------------------------------------------------------------------

class MotionScheduled(Domain):
    """
    Where a body is, from a formula in time.

    Owns nothing: the formula is on the region and `body_position` already
    evaluates it. This exists so a study can say the motion is part of the
    model, and so the position is recorded beside everything else rather than
    being visible only in the preview.

    Not trustworthy where: the geometry change matters to transport. Moving a
    body changes the problem Geant4 was built for, and nothing here regenerates
    it - see the note on the geometry page.
    """

    ID = "motion.scheduled"
    CAPABILITY, METHOD = "motion", "scheduled"
    PROVIDES = ("position",)
    REQUIRES = ()
    PUBLISHES = ("position",)

    def publishes(self, model, region):
        return self.PUBLISHES if getattr(region, "motions", None) else ()

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            where = model.body_position(region.name, t)
            if where is not None:
                out[port_name("position", region.name)] = where


class MotionFeedback(MotionScheduled):
    """
    A body driven by something the model works out.

    The same evaluation as `scheduled` - the difference is what the formula is
    allowed to mention. A rod whose position follows the temperature it is
    controlling, or a controller's output, is a loop closed through the
    geometry, and it is evaluated against the state as it stands at that
    substep rather than at the top of the step.

    Not trustworthy where: the drive has limits. A formula says where the body
    would be, instantly. `rate_limited` says where it can actually have got to.
    """

    ID = "motion.feedback"
    CAPABILITY, METHOD = "motion", "feedback"
    REQUIRES = ("control_signal",)


class MotionRateLimited(Domain):
    """
    A body chasing its formula at a finite speed.

        dp/dt = clamp( (target - p) / lag , -speed , +speed )

    The one piece of motion that is physics rather than bookkeeping. A control
    rod drive moves at centimetres per second; asked to scram it does not
    arrive instantly, and the difference between "the formula says out" and
    "the drive is still moving" is most of what a protection system argument
    is about.

    Because the position is a state, everything that reads a body's position -
    the reactivity in `PointKinetics`, the contact map, the preview after a run
    - sees where the drive actually got to.

    Not trustworthy where: the drive dynamics matter in detail. One speed limit
    and a first-order lag; no acceleration, no backlash, no stiction, and no
    failure to move at all, which is the interesting case.
    """

    ID = "motion.rate_limited"
    CAPABILITY, METHOD = "motion", "rate_limited"
    PROVIDES = ("position",)
    REQUIRES = ("control_signal",)
    PUBLISHES = ("position", "position_demand")

    def target(self, model, t, region):
        for motion in getattr(region, "motions", None) or []:
            if motion.target.startswith("pos."):
                try:
                    return motion.value(model.motion_env(t))
                except Exception:
                    return None
        return None

    def claim(self, model):
        for region in self.regions(model):
            if self.target(model, 0.0, region) is None:
                continue                    # no motion formula, nothing to do
            model.claim(self, "position", region.name, ["pos"],
                        [self.start_position(region)])

    def start_position(self, region):
        """
        Where the body actually is, not where its formula wants it.

        Seeding the state from the formula's value at t = 0 put the drive at
        its own demand before it had moved, so a rod told to withdraw was
        already out and the speed limit modelled nothing at all. The starting
        place is the geometry's, which is exactly what the Geant4 pages mean by
        a body's position.
        """
        stated = self.p("initial_position")
        if stated is not None:
            return float(stated)
        axis = "z"
        for motion in getattr(region, "motions", None) or []:
            if motion.target.startswith("pos."):
                axis = motion.target[4:]
                break
        try:
            return float((region.volume.get("pos") or {}).get(axis, 0.0))
        except (AttributeError, TypeError, ValueError):
            return 0.0

    def derivatives(self, model, t, y, dy, u):
        speed = abs(float(self.p("speed", 0.01)))       # unit of the target /s
        lag = max(float(self.p("lag", 1.0)), 1e-6)
        for region in self.regions(model):
            slot = model.find("position", region.name)
            if slot is None:
                continue
            target = self.target(model, t, region)
            if target is None:
                continue
            demand = (target - y[slot]) / lag
            dy[slot] += max(-speed, min(speed, demand))

    def publishes(self, model, region):
        return self.PUBLISHES if getattr(region, "motions", None) else ()

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("position", region.name)
            if slot is None:
                continue
            out[port_name("position", region.name)] = y[slot]
            target = self.target(model, t, region)
            if target is not None:
                out[port_name("position_demand", region.name)] = target


for _cls in (MotionScheduled, MotionFeedback, MotionRateLimited):
    DOMAINS[_cls.ID] = _cls


def _register():
    """Tell the catalog what actually exists, so nothing has to be asserted."""
    try:
        import g4catalog
    except ImportError:
        return
    for cls in DOMAINS.values():
        if not (cls.CAPABILITY and cls.METHOD):
            continue
        # Everything the domain owns, plus everything it derives and reports.
        # Both are answers a goal can legitimately ask for - `tcp` is never a
        # state and is exactly what a radiotherapy question is about.
        produced = tuple(cls.PROVIDES) + tuple(cls.PUBLISHES)
        g4catalog.register_backend(cls.CAPABILITY, cls.METHOD, produced)


# ===========================================================================
# Domains defined elsewhere
#
# Mechanics, fluids, matter, electrical and biology live in their own modules -
# this file was already the largest in the app and doubling it would have made
# the shared machinery harder to find, not the physics easier.
#
# `adopt` is how they join. It works whichever module is imported first, which
# matters: a caller reaching for g4mech directly would otherwise get a domain
# the catalog had never been told about, and the catalog would go on reporting
# it as not built.
# ===========================================================================

EXTENSIONS = ("g4mech", "g4matter", "g4flow", "g4elec", "g4life", "g4nuc")

# Any extension that failed to load, and why. Reported rather than swallowed:
# a domain that vanished because of a typo three modules away is exactly the
# kind of silence this app is written against.
EXTENSION_PROBLEMS = []


def adopt(classes):
    """Add domains defined in another module, and register them."""
    for cls in classes:
        DOMAINS[cls.ID] = cls
    _register()


def _load_extensions():
    import importlib
    for name in EXTENSIONS:
        try:
            module = importlib.import_module(name)
        except Exception as problem:                # pragma: no cover
            EXTENSION_PROBLEMS.append((name, f"{type(problem).__name__}: "
                                             f"{problem}"))
            continue
        adopt(getattr(module, "DOMAINS", ()))


_register()
_load_extensions()


def domain_for(capability, method):
    """The domain class implementing one catalog method, or None."""
    for cls in DOMAINS.values():
        if cls.CAPABILITY == capability and cls.METHOD == method:
            return cls
    return None


def _initial_moles(region, species):
    values = [0.0] * len(species)
    if not region.mixture:
        return values
    try:
        moles = region.mixture.initial_moles(region.volume_litres())
    except Exception:
        return values
    index = {name: i for i, name in enumerate(species)}
    for name, amount in moles.items():
        if name in index:
            values[index[name]] = amount
    return values


# ===========================================================================
# The assembly
# ===========================================================================

class CoupledModel(Block):
    """
    Every domain, integrated together as one system.

    One block in the graph, one state vector inside it, and as many domains as
    the study asked for. Coupling between the domains is immediate - the
    chemistry reads the temperature the heat balance has reached at that
    substep, not the one it had at the top of the step - which is the whole
    reason they share a vector rather than exchanging signals.
    """

    TYPE = "coupled_model"
    LABEL = "Coupled model"
    CATEGORY = "System"
    DESCRIPTION = "Every domain, on one clock."
    FEEDTHROUGH = "none"

    def __init__(self, name, spec, domains=()):
        super().__init__(name)
        self.spec = spec
        self.domains = list(domains)
        self.regions = []
        self.species = []
        self.interfaces = []
        # (near, far) -> which cell of `near`'s profile touches `far`.
        self.contact_faces = {}
        self.reactions = []
        self.conduction = True
        # Material properties follow the temperature the model reaches. Turn
        # this off to hold everything at its room-temperature value.
        self.use_temperature_curves = True
        # The most recent state, so anything asking what the model has reached
        # gets an answer rather than the starting values.
        self.last_state = None
        # Stand-ins for the engines, evaluated at every substep. See
        # g4engine.Surrogate: this is how an engine that runs ten times gets to
        # influence a model that is evaluated a hundred and twenty.
        self.surrogates = []
        self.coefficients = {}      # whatever the engines last reported
        # Region names whose external heat_source already contains the same
        # engine's deposited dose. Local scheduled dose remains additive.
        self.dose_in_heat_source = set()
        self._sources = {}
        self._live_cache = None
        # The motion formulas' vocabulary, and the values behind it at this
        # instant. Both are rebuilt far more often than they change.
        self._motion_names = None
        self._motion_tags = []
        self._motion_cache = None
        self._layout = {}          # (group, region) -> base index
        self._widths = {}          # (group, region) -> how many slots
        self._owner = {}           # (group, region) -> domain
        # region -> how a profile is reduced when something asks this body for
        # one temperature. Set by whoever owns the profile, from a parameter
        # the user can see, rather than fixed here.
        self.temperature_reduction = {}
        # port -> the engine block that computes it, for quantities that reach
        # this model through a surrogate rather than through a wire.
        self.field_providers = {}
        self._names = []
        self._initial = []
        self._prepared = False

    # -- preparation ---------------------------------------------------------
    def configure(self):
        spec = self.spec
        self._prepared = False
        self.last_state = None
        self._external_inputs = {}
        self._live_cache = self._motion_cache = None
        self.regions = [r for r in spec.region_list() if r.mixture]
        if not self.regions:
            raise SystemError(
                "no body has any matter in it, so there is nothing to evolve. "
                "Give at least one a mixture on the geometry step.")
        self.species = spec.species_list()
        self.conduction = getattr(spec, "conduction", True)
        self.reactions = g4physics.parse_reactions(spec.reactions)
        self._by_name = {r.name: r for r in self.regions}

        self._live_names = {r.name for r in self.regions}
        self.interfaces = self._contacts_at(0.0)
        # Contact geometry must describe the current RHS state even during a
        # rejected step or numerical-Jacobian probe. Cache geometry, not time:
        # a clock-based cache can leave a future contact in a retried old step.
        self._moves = bool(getattr(spec, "moves", lambda: False)())
        self._contacts_geometry = None

        self._check_reaction_species()

        # Anything that touches a group nobody owns needs somewhere to put it.
        # A domain owns a group only if it actually claims slots for it, so
        # chemistry restricted to one body does not stop the others holding
        # matter - they still have mass, and species still diffuse into them.
        owned = {q for d in self.domains for q in d.PROVIDES
                 if type(d).claim is not Domain.claim and not getattr(d, "OWNS_NO_STATE", False)}
        touched = {q for d in self.domains
                   for q in tuple(d.PROVIDES) + tuple(d.REQUIRES)}
        if "moles" in touched and "moles" not in owned:
            self.domains.insert(0, SpeciesInventory())

        # Domains that read dy go last. See Domain.LATE.
        self.domains.sort(key=lambda d: 1 if getattr(d, "LATE", False) else 0)

        self._layout, self._owner, self._names, self._initial = {}, {}, [], []
        for domain in self.domains:
            domain.claim(self)
        self._check_stack_contacts()
        self._prepared = True

    def _check_stack_contacts(self):
        """Every contact touching a profile must know which face it touches.

        A lumped body has one temperature and a contact can simply use it. A
        profile has two faces, and heat crossing into the wrong one is not a
        small error: it enters at the far side of the body and has the whole
        thickness to cross before it reaches where it belongs.

        For nested bodies the geometry settles it - two shells meet where one's
        outer radius is the other's inner radius, and that names both faces at
        once. For anything else nothing in the model says which face is which,
        so `contact_face` on the method has to, and this is where an
        unanswerable contact is refused rather than guessed.
        """
        if not self.conduction:
            return
        self.contact_faces = {}
        for a, b, area, _distance in self.interfaces:
            if area <= 0:
                continue
            for near, far in ((a, b), (b, a)):
                owner = self._owner.get(("temperature", near))
                if not isinstance(owner, HeatStack1D):
                    continue
                face = owner.contact_face(self, near, far)
                if face is None:
                    raise SystemError(
                        f"Contact {a} / {b}: nothing says which face of {near} "
                        f"it touches. Its temperature is a profile, so heat "
                        f"crossing into the wrong face enters at the far side "
                        f"of the body. Nest the bodies so they share a radius, "
                        f"or set contact_face on {near}'s heat method to "
                        f"'front' or 'back'.")
                self.contact_faces[(near, far)] = face

    def face_of(self, near, far):
        """Which end of `near`'s profile touches `far`: 0 or the last cell."""
        return getattr(self, "contact_faces", {}).get((near, far))

    def _contacts_at(self, t, volumes=None):
        """Which bodies touch, with the geometry where it is at that moment."""
        spec = self.spec
        try:
            if volumes is None:
                config = self.geometry_at(t) if self._prepared else spec.config
                volumes = [v for v in config.get("volumes", [])
                           if v.get("name") in self._live_names]
            found = g4regions.find_interfaces(volumes)
        except Exception as error:
            raise SystemError(f"Cannot resolve contact geometry at t={t:g}: {error}") from error
        return [(a, b, area, distance) for a, b, area, distance in found
                if a in self._live_names and b in self._live_names]

    def refresh_contacts(self, t):
        """Re-measure contacts whenever the evaluated geometry changes."""
        if not getattr(self, "_moves", False):
            return
        volumes = [v for v in self.geometry_at(t).get("volumes", [])
                   if v.get("name") in self._live_names]
        if volumes == self._contacts_geometry:
            return
        self.interfaces = self._contacts_at(t, volumes)
        self._check_stack_contacts()
        self._contacts_geometry = volumes

    def _check_reaction_species(self):
        known = set(self.species)
        for reaction in self.reactions:
            for _count, name in list(reaction.reactants) + list(reaction.products):
                if name not in known:
                    raise SystemError(
                        f"the reaction set uses {name!r}, which is in no body's "
                        "mixture and is not listed as a transient species.")

    def claim(self, domain, group, region, names, initial):
        """Take slots for one group in one body. Returns the base index."""
        key = (group, region)
        if key in self._layout:
            raise SystemError(
                f"two domains both want to own {group} in {region}: "
                f"{type(self._owner[key]).__name__} and "
                f"{type(domain).__name__}. Only one may solve for it.")
        base = len(self._names)
        self._layout[key] = base
        self._owner[key] = domain
        # How many slots the group spans, so a consumer can ask about all of
        # them rather than only the first. Without this, "the temperature of
        # this body" could only ever mean node one.
        self._widths[key] = len(names)
        for name, value in zip(names, initial):
            self._names.append(f"{region}:{name}")
            self._initial.append(float(value))
        return base

    def find(self, group, region):
        """Where a group lives for a body, or None if nothing owns it."""
        return self._layout.get((group, region))

    def span(self, group, region):
        """(base, width) for a group in a body, or None if nothing owns it."""
        base = self._layout.get((group, region))
        if base is None:
            return None
        return base, self._widths.get((group, region), 1)

    def domain_of(self, group):
        for (owned_group, _region), domain in self._owner.items():
            if owned_group == group:
                return domain
        return None

    def region(self, name):
        return self._by_name.get(name)

    # -- what the outside world sees ----------------------------------------
    def provided(self):
        return {q for domain in self.domains for q in domain.PROVIDES}

    def required(self):
        return {q for domain in self.domains for q in domain.REQUIRES}

    def open_inputs(self):
        """Quantities no domain here provides - the model's boundary."""
        return sorted(self.required() - self.provided())

    def input_names(self):
        """Port names on the boundary, for whoever is wiring them up."""
        return [p.name for p in self.input_specs()]

    def input_specs(self):
        ports = []
        for quantity in self.open_inputs():
            for region in self._region_names():
                ports.append(Port(port_name(quantity, region), quantity,
                                  _unit(quantity), default=0.0))
        return ports

    def output_specs(self):
        """
        Only what actually exists.

        A port for a quantity no domain owns in that body would read zero
        forever, which is indistinguishable from a real answer of zero - so a
        body without a heat balance simply has no temperature port, and
        anything trying to read one is a wiring error rather than a silent nil.
        """
        ports = []
        for quantity in sorted(self.provided()):
            if quantity == "moles":
                continue                       # published per species below
            for region in self._region_names():
                if self.find(quantity, region) is None:
                    continue
                ports.append(Port(port_name(quantity, region), quantity,
                                  _unit(quantity)))
        for region in self._region_names():
            if self.find("moles", region) is None:
                continue
            for name in self.species:
                ports.append(Port(port_name(f"moles.{name}", region),
                                  "moles", "mol"))
        seen = {p.name for p in ports}
        for domain in self.domains:
            for region in domain.regions(self):
                for quantity in domain.publishes(self, region):
                    name = port_name(quantity, region.name)
                    if name not in seen:
                        seen.add(name)
                        ports.append(Port(name, quantity, _unit(quantity)))
        return ports

    def feedthrough_outputs(self):
        """
        Only the ports whose value depends on an input.

        Everything the state owns is computed from the state alone, and saying
        so is what lets this block be resolved before the graph knows its
        inputs - which is also what breaks the algebraic loop between an engine
        and the model it drives. That is worth keeping.

        A domain that *derives* a value from a source it was handed is the
        other case. Phase one evaluates non-feedthrough ports against a
        dictionary of defaults, so such a port would be reported as zero while
        the derivatives used the real number: the same quantity, in two places,
        disagreeing. Those ports are declared here and nothing else is.
        """
        names = set()
        for domain in self.domains:
            wanted = tuple(getattr(domain, "FEEDTHROUGH", ()))
            if not wanted:
                continue
            try:
                where = [r.name for r in domain.regions(self)]
            except Exception:
                where = self._region_names()
            for quantity in wanted:
                for region in where:
                    names.add(port_name(quantity, region))
        return names

    def _region_names(self):
        if self.regions:
            return [r.name for r in self.regions]
        try:
            return [r.name for r in self.spec.region_list() if r.mixture]
        except Exception:
            return []

    def input(self, u, quantity, region):
        """
        Read an external quantity: from a surrogate if one speaks for it, from
        a port otherwise.

        Every domain reads the outside world through here, which is why the
        surrogates go in at this one place - a domain does not need to know
        whether the number it just read came from a held constant or from a
        linearised engine response, and should not.
        """
        # A quantity this model solves for is read off the state, not off a
        # port. Without this a wrapped block asking for the temperature of a
        # body the model owns gets zero - which looks like a cold body rather
        # than like a missing connection, and a controller handed a zero winds
        # its output up until something else notices.
        slot = self.find(quantity, region)
        if slot is not None and self.last_state is not None:
            return self.last_state[slot]

        total = self._sources.get((quantity, region), 0.0)
        for surrogate in self.surrogates:
            value = surrogate.value(quantity, region, self._live_inputs())
            if value is not None:
                return total + value
        value = u.get(port_name(quantity, region))
        if value is None:
            value = u.get(quantity, 0.0)
        return total + value

    def contribute(self, quantity, region, value):
        """Add to a source this substep. Contributions sum; nothing replaces."""
        key = (quantity, region)
        self._sources[key] = self._sources.get(key, 0.0) + float(value)

    def dose_heating(self, u, region):
        """Convert deposited dose to W once, keeping independent dose sources."""
        if region.name in self.dose_in_heat_source:
            dose = self._sources.get(("dose_rate", region.name), 0.0)
        else:
            dose = self.input(u, "dose_rate", region.name)
        return max(dose, 0.0) * region.mass_kg()

    def geometry_at(self, t):
        """Geometry evaluated against the current coupled state."""
        import copy
        import g4motion
        laws = self.spec.motions()
        if not laws:
            return self.spec.config
        config = copy.deepcopy(self.spec.config)
        env = self.motion_env(t)
        for volume in config.get("volumes", []):
            name = volume.get("name")
            actual = self.find("position", name)
            positioned = False
            for motion in laws.get(name, []):
                if (not positioned and motion.target.startswith("pos.")
                        and actual is not None and self.last_state is not None):
                    volume.setdefault("pos", {})[motion.target[4:]] = \
                        self.last_state[actual]
                    positioned = True
                else:
                    motion.apply(volume, env)
        return config

    def body_position(self, name, t):
        """
        Where a body is at this instant, from its motion formula.

        Evaluated per substep, which is the point: a rod that moves smoothly
        should enter the reactivity smoothly, not in macro-step jumps.

        A formula driven by what the model computes - a rod chasing the
        temperature it controls - is evaluated the same way, against the state
        as it stands now. It used to be skipped, which meant a feedback rod
        silently contributed no reactivity at all while a scheduled one worked;
        the loop that mattered most was the one that quietly did nothing.
        """
        if not name:
            return None
        region = self._by_name.get(name)
        if region is None or not getattr(region, "motions", None):
            return None
        # A drive with a speed limit solves for its own position, and where it
        # actually got to outranks where the formula says it would be. Without
        # this the reactivity would follow the demand while the rod was still
        # moving, which is the one case a rate limit exists to model.
        slot = self.find("position", name)
        if slot is not None and self.last_state is not None:
            return self.last_state[slot]
        env = self.motion_env(t)
        for motion in region.motions:
            if not motion.target.startswith("pos."):
                continue
            try:
                return motion.value(env)
            except Exception:
                return None
        return None

    def motion_env(self, t):
        """
        What a motion formula may refer to, read off the state as it stands.

        The same names g4motion offers the user in the dialog, so a formula
        that validated there evaluates here.

        Built once per right-hand-side evaluation rather than once per read.
        The names cannot change during a run and the state does not move inside
        one evaluation, but this is asked for by every body with a motion and
        again by the reactivity - and rebuilding the signal list each time was
        four fifths of the run time of a reactor with a moving rod. The cache
        is dropped wherever `_live_cache` is, which is exactly where the state
        is allowed to have moved.
        """
        if self._motion_cache is not None:
            cached_t, env = self._motion_cache
            if cached_t == t:
                return env
        import g4motion
        if self._motion_names is None:
            self._motion_names = tuple(g4motion.available_signals(self.spec))
            self._motion_tags = [(r.name, g4motion._ident(r.name))
                                 for r in self.regions]
        env = dict.fromkeys(self._motion_names, 0.0)
        env["t"] = float(t)
        y = self.last_state
        if y is not None:
            for name, tag in self._motion_tags:
                env["T_" + tag] = self.region(name).temperature
                slot = self.find("temperature", name)
                if slot is not None:
                    env["T_" + tag] = y[slot]
                slot = self.find("dpa", name)
                if slot is not None:
                    env["dpa_" + tag] = y[slot]
                slot = self.find("moles", name)
                if slot is not None:
                    for index, species in enumerate(self.species):
                        env["n_" + tag + "_" + g4motion._ident(species)] = \
                            y[slot + index]
        else:
            for name, tag in self._motion_tags:
                env["T_" + tag] = self.region(name).temperature
        self._motion_cache = (t, env)
        return env

    def coefficient(self, name, default=0.0):
        """A number an engine reported for the model to integrate."""
        try:
            return float(self.coefficients.get(name, default))
        except (TypeError, ValueError):
            return default

    def _live_inputs(self):
        """
        What the surrogates respond to, read off the state as it stands now.

        Cached per derivative evaluation: the state does not move inside one,
        and rebuilding this for every quantity every domain reads would cost
        more than the physics.
        """
        if self._live_cache is not None:
            return self._live_cache
        y = self.last_state
        out = {}
        if y is not None:
            for (group, region), base in self._layout.items():
                if group in ("temperature", "dpa"):
                    out[(group, region)] = y[base]
        self._live_cache = out
        return out

    def state_value(self, quantity, region, y):
        """The current value of a scalar state group, or None."""
        slot = self.find(quantity, region)
        return None if slot is None else y[slot]

    def at_temperature(self, y, region):
        """
        The temperature to look material properties up at, or None to use the
        room-temperature values.

        None is not a fallback, it is a setting: with the curves switched off
        this model reproduces the old constant-property behaviour exactly,
        which is what makes the two comparable.
        """
        if not self.use_temperature_curves:
            return None
        return self.temperature(y, region)

    field_out = {}      # port -> Field, for groups solved as a profile
    # Set by System._wire_fields when something upstream publishes a shape for
    # one of this model's input ports. The domains inside read through it, so
    # a spatial heat source reaches the cells it was computed for rather than
    # being averaged on the way in.
    field_in = None

    REDUCTIONS = ("mean", "front", "back", "max", "min")

    def field_for_port(self, port):
        """The distribution behind one of this model's inputs, if there is one.

        Two routes, because an engine reaches a domain by two different roads.
        Wired to a port, it is found the ordinary way. Feeding a *quantity*
        the model consumes, it arrives through a surrogate instead - which is
        invariant 4 doing its job, and which carries a scalar response and
        nothing else. So the engine that produced the number is asked directly
        for the shape behind it, rather than the shape being lost because the
        two travelled by different means.
        """
        if self.field_in is not None:
            found = self.field_in(port)
            if found is not None:
                return found
        provider = self.field_providers.get(port)
        return getattr(provider, "field_out", {}).get(port) if provider else None

    def temperature(self, y, region, reduce=None):
        """
        One temperature for a body, and which one is not left to chance.

        A body solved as a single lump has one temperature and there is
        nothing to choose. A body solved as a profile has several, and every
        consumer that wants a number - a reaction rate, a material property, a
        creep law - has to be answered with one of them. That choice used to
        be made here, silently, and always the same way: the first node, which
        is one face of the body. For a wall heated on that face it is the
        hottest point, so every rate computed from it was the rate at the hot
        face reported as the rate of the body.

        The reduction is now named, and the body that owns the profile says
        which - `mean` unless it was told otherwise. A volume average is what
        "the temperature of this body" means to a lumped consumer; `front`
        restores the old behaviour exactly, and `max` is the conservative
        choice for a limit.
        """
        span = self.span("temperature", region)
        if span is not None:
            base, width = span
            if width <= 1:
                return y[base]
            cells = y[base:base + width]
            how = reduce or self.temperature_reduction.get(region, "mean")
            owner = self._owner.get(("temperature", region))
            measures = getattr(owner, "cell_measures", lambda _r: None)(region)
            if how == "front":
                return cells[0]
            if how == "back":
                return cells[-1]
            if how == "max":
                return max(cells)
            if how == "min":
                return min(cells)
            if how != "mean":
                raise SystemError(
                    f"{region}: unknown temperature reduction {how!r}. "
                    f"Choose one of {', '.join(self.REDUCTIONS)}.")
            if measures and len(measures) == width:
                # Weighted by how much body each cell is. For a slab those are
                # equal and this is the arithmetic mean; for a pellet the
                # outer cells hold most of the material and dominate, which is
                # what "the temperature of this body" has to mean.
                total = math.fsum(measures)
                if total > 0:
                    return math.fsum(v * m for v, m in zip(cells, measures)) / total
            return math.fsum(cells) / width
        external = getattr(self, "_external_inputs", {}).get(port_name("temperature", region))
        if external is not None and external != 0:
            if not math.isfinite(external) or external <= 0:
                raise SystemError(f"invalid external temperature for {region}")
            return external
        body = self.region(region)
        return body.temperature if body else 293.15

    # -- cached derived data -------------------------------------------------
    def stoichiometry(self):
        if not hasattr(self, "_stoich"):
            index = {name: i for i, name in enumerate(self.species)}
            self._stoich = []
            for reaction in self.reactions:
                delta = {}
                for count, name in reaction.reactants:
                    i = index[name]
                    delta[i] = delta.get(i, 0.0) - count
                for count, name in reaction.products:
                    i = index[name]
                    delta[i] = delta.get(i, 0.0) + count
                orders = [(index[n], c) for c, n in reaction.reactants]
                self._stoich.append(
                    (orders, [(i, d) for i, d in delta.items() if d]))
        return self._stoich

    def g_values_indexed(self):
        if not hasattr(self, "_g"):
            index = {name: i for i, name in enumerate(self.species)}
            self._g = [(index[n], g * G_TO_MOL_PER_J)
                       for n, g in self.spec.g_values.items() if n in index]
        return self._g

    def diffusivity_indexed(self):
        if not hasattr(self, "_diff"):
            self._diff = [self.spec.diffusivity.get(s, 0.0) for s in self.species]
        return self._diff

    # -- the block interface -------------------------------------------------
    def state_names(self):
        if not self._prepared:
            try:
                self.configure()
            except SystemError:
                return []
        return list(self._names)

    def initial_state(self):
        return list(self._initial)

    def nonnegative_state_indices(self):
        return [base + index for (group, _region), base in self._layout.items()
                if group == "moles" for index in range(len(self.species))]

    def next_discontinuity(self, t, t_end):
        events = [domain.next_discontinuity(self, t, t_end)
                  for domain in self.domains]
        return min((event for event in events if event is not None), default=None)

    def derivatives(self, t, y, u):
        self.last_state = y
        self._external_inputs = u
        self._live_cache = None
        self._motion_cache = None
        self.refresh_contacts(t)
        # Two passes on purpose: everything that produces a source publishes
        # first, so that whatever consumes one sees it at this substep rather
        # than one step late. A one-step lag here would be invisible and would
        # quietly cap the resolution of every coupling inside the model.
        self._sources = {}
        for domain in self.domains:
            domain.sources(self, t, y, u)
        dy = [0.0] * len(self._names)
        for domain in self.domains:
            domain.derivatives(self, t, y, dy, u)
        # Stop outward rates at an empty inventory. The integrator separately
        # rejects accepted states below the allowed absolute error tolerance.
        for region in self.regions:
            base = self.find("moles", region.name)
            if base is None:
                continue
            for k in range(len(self.species)):
                if y[base + k] <= 0.0 and dy[base + k] < 0.0:
                    dy[base + k] = 0.0
        return dy

    def outputs(self, t, y, u):
        self.last_state = y
        self._external_inputs = u
        self._live_cache = None
        self._motion_cache = None
        self._sources = {}
        for domain in self.domains:
            domain.sources(self, t, y, u)
        out = {}
        # Every group anybody claimed, reported at its first slot.
        #
        # This used to name the four groups it knew about - temperature, dpa,
        # defect_conc, moles - which was fine while those were the only ones.
        # A domain added later claims state, `output_specs` declares a port for
        # it because the state exists, and then nothing writes it: the port
        # comes back as NaN. A quantity the model is actively solving for,
        # reported as no number at all, is the same failure as a silent zero
        # wearing a different mask. Anything claimed is published.
        self.field_out = {}
        for (group, region), base in self._layout.items():
            if group == "moles":
                for k, name in enumerate(self.species):
                    out[port_name(f"moles.{name}", region)] = y[base + k]
                continue
            width = self._widths.get((group, region), 1)
            if group == "temperature":
                # The same number every consumer inside the model reads, by
                # the same named reduction. Publishing the first slot here
                # while chemistry averaged would put two different answers to
                # one question in front of the user.
                out[port_name(group, region)] = self.temperature(y, region)
            else:
                out[port_name(group, region)] = y[base]
            if width > 1:
                # And the profile itself, for anything that can use it. The
                # reduction above is what a lumped consumer gets; this is what
                # the body actually looks like, and it reduces to the same
                # number when the reduction is the mean.
                owner = self._owner.get((group, region))
                measures = getattr(owner, "cell_measures", lambda _r: None)(region)
                self.field_out[port_name(group, region)] = _profile_field(
                    list(y[base:base + width]), measures, region)
        # Domains publish afterwards, so one that has a better answer for its
        # own group than the first slot can say so.
        for domain in self.domains:
            domain.publish(self, t, y, u, out)
        return out


def _unit(quantity):
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.unit if spec else ""
    except Exception:
        return ""


import g4cantera  # optional native chemistry backend; package loaded only when selected
