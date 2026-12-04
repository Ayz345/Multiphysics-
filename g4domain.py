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
    SpeciesCells        claims "moles"           one slot per species per cell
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
import g4placement
import g4regions
from g4system import (Block, NeedsInput, Port, SystemError, Unavailable,
                      Unfit, profile_port_name, shape_port_of)

_FIELD = None


class _said_by:
    """
    Say which domain a refusal is about, on the error itself.

    `with _said_by(domain): domain.check(model)` sets `error.domain` on a
    refusal leaving that domain's claim or check, or the model's check of it,
    unless a nearer one already said whose it is. It is the object, never its
    name read out of the words: the resolver asks it before it goes back on a
    choice of its own (roadmap stage 6b), and a message is for a person. Whose
    a refusal is says nothing of what it is - that is its kind, said where it
    is raised (`Unfit`, `NeedsInput`). What the machine lacks (`Unavailable`)
    is nobody's choice, and is left as it is.
    """

    def __init__(self, domain):
        self.domain = domain

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        if (isinstance(error, SystemError) and not isinstance(error, Unavailable)
                and getattr(error, "domain", None) is None):
            error.domain = self.domain
        return False


def _profile_field(values, measures=None, body=None, axis="depth"):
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

    `axis` is which direction those steps run along, and it comes from the
    owner rather than being assumed. Every profile used to leave here labelled
    "depth", a pellet's radial one included - so a radial temperature could
    not be handed to a consumer that correctly required `r`, and the guard
    that exists to catch a mismatched direction had nothing true to compare.
    """
    global _FIELD
    if _FIELD is None:
        from g4engine import Field
        _FIELD = Field
    return _FIELD.uniform(values, "local", measures=measures, axis=axis,
                          body=body)

MODULE_VERSION = 7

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
    value = material_known(region, name, temperature)
    return value if value is not None else float(default)


def material_known(region, name, temperature=None):
    """
    One material property of a body, or None where the properties table
    cannot answer - which `material_value` cannot say, since it answers with
    its default. For a domain that has to ask for a number nobody gave
    rather than run on one it made up (roadmap stage 6b).
    """
    try:
        found = region.material_property(name, temperature)
    except Exception:
        return None
    if found is None or not getattr(found, "known", lambda: False)():
        return None
    try:
        value = float(found.value)
    except (TypeError, ValueError):
        return None
    return value if value != 0.0 else None


# What a method does where a body's material has no value for a property it
# reads - each method's READS table says it, property by property, and the
# method reads through `Domain.material`, so the table and the code cannot
# disagree (stage 7b, M0c (A)). Besides a number - the method's own default,
# computed on and said at compile:
REQUIRED = "required"
# refused at compile, by name, where the method states none and the material
# has none (`Domain.check_reads`)
REQUIRED_FROM_M0B = "required from M0b"
# a zero is no default (Gate's condition on M0c's plan): said at compile
# until M0b, refused at compile as REQUIRED is since M0b's re-make
OPTIONAL = "optional"
# what the method makes from it is withheld, in its own words, where nothing
# gives it (a yield margin)
BODY = "the body's own"
# the body's conductivity, specific heat or density, which the body always
# answers - a mixing estimate at worst
SETTING = "the body's own setting"
# the body's own setting of the same name stands in (a displacement energy)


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
    # Whether this domain can cope with a body whose inventory is held cell by
    # cell rather than as one number per species.
    #
    # The default is no, and that is the point. Almost every domain that
    # touches `moles` was written when a body had one composition, and reads
    # the group's first slots as if they were the body's total - which, once
    # some other domain is holding an amount per cell, is the first cell read
    # as the whole body. That is silently wrong rather than loudly wrong, so
    # the model refuses the combination unless the domain says here that it
    # knows the difference. Saying it means: use `model.body_moles` or the
    # per-cell accessors, never `find` plus an index.
    CELL_MOLES = False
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

    def carries(self, model, name_a, name_b):
        """Whether this domain carries anything across a found contact of
        these two bodies (core finding F-7, R-215). A method that conducts,
        diffuses or presses across contacts says its own rule, and its own
        wiring reads it - as the model step's refusal of a contact it cannot
        measure does (`CoupledModel._contact_readers`), so the two cannot
        drift. Nothing else carries anything."""
        return False

    def stated_or(self, key, otherwise):
        """The number stated for `key`, or `otherwise` where none was: absent,
        blank, or zero.

        For a parameter whose catalogue words say a zero takes the material's
        own value, or the body's (roadmap stage 6b, review N1). Every door
        that makes a domain - the resolver, the chooser, the method dialog -
        writes the catalogue's defaults in, so a zero there is the same
        statement as no number at all, and `p(key, otherwise)` would read it
        as the number zero: a stress from no modulus, a fatigue from no swing.
        """
        value = self.params.get(key)
        if value is None or value == "":
            return otherwise
        value = float(value)
        return value if value else otherwise

    # -- what it reads of a body's material (stage 7b, M0c) -----------------
    # {property: a default, or REQUIRED, REQUIRED_FROM_M0B, OPTIONAL, BODY or
    # SETTING} - every property it reads of a body, and what it does where
    # the body's material has none.
    READS = {}
    # The parameter that states a property on the method, where it is not
    # the property's own name.
    STATED_BY = {}
    # Words a REQUIRED refusal ends with: what reading the property as zero
    # would compute.
    REQUIRED_WHY = ""

    def reads(self, model):
        """READS as this method, configured as it is, reads it."""
        return dict(self.READS)

    def stated_property(self, name, region, model):
        """The number this method states for a property in place of the
        body's material, or None."""
        return self.stated_or(self.STATED_BY.get(name, name), None)

    def material(self, region, name, temperature=None):
        """One property of a body's material, or the default this method's
        READS gives it where the material has none (zero for a REQUIRED one,
        which the compile refuses before it is read)."""
        rule = self.READS[name]
        default = rule if isinstance(rule, (int, float)) else 0.0
        return material_value(region, name, temperature, default)

    def material_known(self, region, name, temperature=None):
        """One property of a body's material, or None where it has none."""
        self.READS[name]
        return material_known(region, name, temperature)

    def material_found(self, region, name, temperature=None):
        """One property of a body's material with its provenance."""
        self.READS[name]
        return region.material_property(name, temperature)

    def read_regions(self, model):
        """The bodies whose material it reads: those it acts in."""
        return self.regions(model)

    def property_uses(self, model):
        """(body, property, rule, stated) for each property this method reads
        of each body it acts in - the one source of `g4study.properties_used`
        and of the compile check."""
        for region in self.read_regions(model):
            for name, rule in self.reads(model).items():
                yield region, name, rule, self.stated_property(name, region, model)

    def check_reads(self, model):
        """The compile check: a REQUIRED property the method states none of
        and the body's material has none of is asked for by name - an input
        nobody gave, never read as zero (stage 7b, M0c (B))."""
        import g4props
        for region, name, rule, stated in self.property_uses(model):
            refused = None if stated is None else g4props.range_refusal(name, stated)
            if refused:
                # A value the method states that no material has (stage 7b,
                # Reviewer's H2 on piece 2's merge).
                raise NeedsInput(f"{self.ID} in {region.name}: {refused}",
                                 region=region.name)
            if rule not in (REQUIRED, REQUIRED_FROM_M0B) or stated is not None or \
                    material_known(region, name, region.temperature) is not None:
                continue
            words = getattr(self, "CONSTANTS", {}).get(name) or g4props.PROPERTIES[name].label
            raise NeedsInput(
                f"{self.ID} in {region.name}: nothing gives {region.name} a "
                f"{words} - the method states none and its material has none"
                f"{self.REQUIRED_WHY}. State {self.STATED_BY.get(name, name)} on "
                f"the method, or give the material one.", region=region.name)

    def read_notes(self, model):
        """What this method computes on that the body's material does not
        give it - its own default, a zero, the body's own setting - said,
        never silent; nothing it computes moves (stage 7b, M0c (B))."""
        said = []
        for region, name, rule, stated in self.property_uses(model):
            if rule in (REQUIRED, REQUIRED_FROM_M0B, OPTIONAL, BODY) or stated is not None or \
                    material_known(region, name, region.temperature) is not None:
                continue
            body = region.name
            if rule == SETTING:
                said.append(f"{self.ID} in {body} computes on {name} "
                            f"{float(getattr(region, name, 0.0)):g}, the body's own "
                            f"setting: {body}'s material has none. State it on the "
                            f"method, or give the material one.")
            else:
                said.append(f"{self.ID} in {body} computes on {name} {rule:g}, the "
                            f"method's own default: {body}'s material has none. "
                            f"State it on the method, or give the material one.")
        return said

    def regions(self, model):
        """The bodies this domain acts in, in the model's own order."""
        if not self.where:
            return list(model.regions)
        wanted = set(self.where)
        return [r for r in model.regions if r.name in wanted]

    # -- lifecycle -----------------------------------------------------------
    def claim(self, model):
        """Take the state slots this domain owns. Optional."""

    def claim_late(self, model):
        """Take state whose *shape* another domain decides. Optional.

        An inventory held cell by cell needs to know how many cells there
        are, and that is the heat method's mesh - which does not exist until
        that domain has claimed. Ordering the domain list would work until two
        of them needed opposite orders, so there are simply two passes: what a
        domain owns by itself, then what it owns on somebody else's mesh.
        """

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

    def jacobian_pattern(self, model):
        """
        Which state this domain reads, and which derivatives it can move.

        None - the default - means it cannot say, and then the whole model is
        taken to couple everything to everything, which is always safe and is
        what every model did before this existed. A domain that can say returns
        a dict with any of these, all in the model's global state indices:

            "pairs"    (rows, cols): this domain's own `derivatives` can move
                       dy[rows[k]] when y[cols[k]] moves
            "sources"  the states its `sources` read. What it publishes there
                       is summed into whatever reads that quantity, so it can
                       reach any domain that reads an input
            "inputs"   the rows whose terms read a source or an input

        This is what lets the stiff integrator build a Jacobian from a handful
        of evaluations rather than one per state, so it has to be a superset of
        the truth. Leaving a real dependency out does not make an answer wrong
        - the integrator's order does not rest on its Jacobian - but it can make
        a stiff run crawl, and every structured Jacobian is checked for exactly
        that before it is used.
        """
        return None

    def shaped_inputs(self, model):
        """
        The quantities this domain can read as a distribution, not only a number.

        Asked so the coupled model offers a profile input only where something
        inside it would use one. A heat method solved as cells can place a
        power profile cell by cell; a lumped one cannot, and a port it would
        never read is a port somebody wires in the belief that it matters.
        """
        return ()

    def publish(self, model, t, y, u, out):
        """Write anything worth reporting into the output ports."""

    def next_discontinuity(self, model, t, t_end):
        """Next known source jump or slope change in (t, t_end], if any."""
        return None

    def check(self, model):
        """
        Refuse anything unanswerable, once every domain has claimed its state.

        Separate from `claim` because what a domain needs is often owned by a
        different one: a stress computed from a gradient needs the body to be
        solved as a profile, and whether it is depends on which heat method
        claimed it. Asking during `claim` would make the answer depend on the
        order the domains happen to sit in.
        """

    def assumptions(self, model):
        """
        What this domain is taking for granted, in the user's words.

        A limit written in a docstring is read by whoever is editing the code.
        A limit that decides whether an answer means anything has to reach
        whoever is reading the answer, so these are collected onto the study
        and shown with it. Only say things that are true of *this* study - a
        list of every caveat the method could ever carry is noise, and noise
        is how a real one gets missed.
        """
        return ()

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

    def withheld(self, model, region, quantity):
        """
        Why this names `quantity` but will not write it in `region`, or None.

        What `publishes` leaves out is not recorded, so no NaN is - and a goal
        that asks for it must then be refused rather than read as nothing,
        in words that name the input that would make it (stage 6b, M1's
        second review, R2). None: it writes it there, or never named it.
        """
        return None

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
    CELL_MOLES = True           # by leaving those bodies to whoever owns them

    def claim(self, model):
        for region in self.regions(model):
            # A body whose inventory is already held cell by cell has an
            # owner. Claiming it again would be two states for one amount -
            # and the one nobody wrote to would read as an empty body.
            if model.find("moles", region.name) is not None:
                continue
            if region.name in getattr(model, "_cell_moles_regions", ()):
                continue        # claimed in the late pass, on somebody's mesh
            model.claim(self, "moles", region.name, model.species,
                        _initial_moles(region, model.species))


def _mass_action(reaction, orders, conc, temperature):
    """mol/L/s for one elementary step at one temperature and composition.

    The one place the rate law lives, because there are now two callers - a
    body evaluated at its own single temperature, and a body evaluated cell by
    cell - and two copies of a rate law is two rate laws the moment either is
    touched.
    """
    rate = reaction.rate_constant(temperature)
    if rate == 0.0:
        return 0.0
    for index, order in orders:
        c = conc[index]
        if order == 1.0:
            rate *= c
        elif order == 2.0:
            rate *= c * c
        else:
            rate = rate * (c ** order) if c > 0 else 0.0
        if rate == 0.0:
            return 0.0
    return rate


class ChemistryKinetics(Domain):
    """
    Mass-action kinetics on the molecules in each body, at one temperature.

    The body is taken to be well mixed and all of one temperature, which is
    what `heat.lumped` says it is. Where it is not - where the heat method is
    solving a profile through it - `chemistry.local_kinetics` evaluates the
    same rate law cell by cell instead, and the two are not interchangeable:
    an Arrhenius rate averaged over a temperature spread is not the rate at
    the average temperature.

    Reaction heat is released where `dH` is stated on the step, in the sign
    convention chemistry uses - negative is exothermic. It arrives as an
    ordinary `heat_source` contribution, so a body warming itself by reacting
    is the same kind of thing to the heat balance as a body warmed from
    outside.
    """

    ID = "chemistry.kinetics"
    CAPABILITY, METHOD = "chemistry", "kinetics"
    PROVIDES = ("moles",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("reaction_heat",)

    def publishes(self, model, region):
        # Only where some step says what it releases; a port declared and
        # never written comes back as NaN.
        if not any(r.dh for r in model.reactions):
            return ()
        return self.PUBLISHES

    def _heat(self, model, t, y, u, region):
        """Watts this body's reactions are releasing, at its one temperature."""
        stoich = model.stoichiometry()
        base = model.find("moles", region.name)
        volume_l = region.volume_litres()
        if not stoich or base is None or volume_l <= 0:
            return 0.0
        temperature = max(model.temperature(y, region.name), 1.0)
        conc = [max(y[base + k], 0.0) / volume_l
                for k in range(len(model.species))]
        total = 0.0
        for reaction, (orders, _delta) in zip(model.reactions, stoich):
            if not reaction.dh:
                continue
            rate = _mass_action(reaction, orders, conc, temperature)
            total += rate * volume_l * reaction.heat_release()
        return total

    def sources(self, model, t, y, u):
        if not any(r.dh for r in model.reactions):
            return
        for region in self.regions(model):
            model.contribute("heat_source", region.name,
                             self._heat(model, t, y, u, region))

    def publish(self, model, t, y, u, out):
        if not any(r.dh for r in model.reactions):
            return
        for region in self.regions(model):
            out[port_name("reaction_heat", region.name)] =                 self._heat(model, t, y, u, region)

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
                rate = _mass_action(reaction, orders, conc, temperature)
                if rate == 0.0:
                    continue
                flow = rate * volume_l              # mol/L/s -> mol/s
                for index, d in delta:
                    dy[base + index] += d * flow


class ChemistryLocal(Domain):
    """
    The same rate law, evaluated at each cell's own temperature.

    A body solved as a profile is not one temperature, and an Arrhenius rate
    is exponential in it, so the rate at the mean temperature is not the mean
    rate:

        <k(T)>  !=  k(<T>)

    and where the rate is convex in temperature - which for `A exp(-Ea/RT)`
    means below `T = Ea/2R`, the regime a solid in a reactor is in, and see
    below for where it is not - Jensen's inequality makes the true rate the
    larger of the two. How much larger is not a correction factor - it depends
    on the activation energy and on how wide the spread is - and it is
    routinely a factor of several. A fuel pellet at 1250 K in the middle and
    700 K at the rim, running a step with Ea = 150 kJ/mol, reacts about forty
    times faster than its mean temperature says it does. That is not an
    accuracy problem; it is a different answer.

    So this integrates the rate over the body instead of evaluating it once:

        d(moles)/dt = sum over cells of  k(T_cell) * prod(c^order) * V_cell

    and the heat each step releases goes into the cell that released it,
    rather than being spread through a body that is not uniformly reacting.
    The hot middle of a body running an exothermic step heats itself further,
    which is the runaway this cannot see when it is lumped.

    **`rate_ratio` measures the temperature spread and nothing else.** It is
    the rate this integral gives over the rate the mean temperature would have
    given, and it is worth reporting because it says how much solving the
    chemistry locally changed the answer. It is *not* a test of whether the
    uniform-composition assumption below is safe: multiply `A` by a million
    and the reaction becomes a million times faster while this number does not
    move at all. Judging mixing needs a mixing timescale to compare against a
    consumption timescale, and neither is in here.

    It is also not bounded below by one. Jensen's inequality applies where the
    rate is convex in temperature, and `A exp(-Ea/RT)` is convex only below
    `T = Ea/2R` - above that a spread makes a body react *slower* than its
    mean says. A temperature exponent moves that boundary again. So the ratio
    is reported as it comes out, in either direction.

    What stays uniform is the *composition*. Species amounts are held per body,
    not per cell, so this is the regime where the reacting species mixes fast
    compared with how fast heat spreads - a gas or a liquid in a vessel with a
    temperature gradient across it. A species that does not mix would deplete
    in the hot cells and this would go on consuming it there, drawing material
    from colder cells that nothing is actually transporting. Per-cell
    inventories are not built; this is a named approximation, not a resolved
    one.

    Not trustworthy where: the composition varies through the body as much as
    the temperature does (see above), the reaction is fast enough that it is
    limited by mixing rather than by kinetics, or the profile is coarse enough
    that a few cells are standing in for a steep exponential - the integral is
    a midpoint sum over the cells the heat method chose, and it is only as
    resolved as they are.
    """

    ID = "chemistry.local_kinetics"
    CAPABILITY, METHOD = "chemistry", "local_kinetics"
    PROVIDES = ("moles",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("reaction_heat", "rate_ratio")

    def assumptions(self, model):
        bodies = ", ".join(r.name for r in self.regions(model))
        return (
            f"Local chemistry in {bodies} evaluates reaction rates at each "
            f"cell's own temperature but holds one composition for the whole "
            f"body. That is a well-mixed approximation: it assumes the "
            f"reacting species is resupplied across the body faster than the "
            f"reaction consumes it locally. Nothing here checks that - "
            f"rate_ratio measures the temperature spread only - so a species "
            f"that cannot move (a reacting solid, a diffusion-limited step, a "
            f"depletion front) is outside what this models.",)

    def check(self, model):
        """A cell-by-cell rate needs cells to be evaluated in."""
        for region in self.regions(model):
            if self._cells(model, region.name) is None:
                raise Unfit(
                    f"{self.ID} in {region.name}: this evaluates reaction "
                    f"rates at each cell's own temperature, and {region.name} "
                    f"is solved as one temperature, which has one cell. Solve "
                    f"it with heat.stack_1d, or use chemistry.kinetics, which "
                    f"is the same rate law at the body's single temperature.",
                    region=region.name)

    def _cells(self, model, region_name):
        """(owner, geometry, base, width) for a body solved as a profile."""
        owner = model._owner.get(("temperature", region_name))
        geometry = getattr(owner, "stack_geometry", lambda _n: None)(region_name)
        if geometry is None:
            return None
        entry = owner._blocks.get(region_name)
        if entry is None:
            return None
        block, base, width = entry
        if base is None or width < 2:
            return None
        return owner, geometry, block, base, width

    def _shares(self, geometry, volume_l):
        """Each cell's share of the body's volume, in litres.

        Taken as a fraction of the stack's own cells rather than from the
        stack's absolute shell volumes, so this and the lumped method are
        integrating over exactly the same amount of matter. The stack is an
        *equivalent* geometry - its shells need not sum to the body's stated
        volume - and a chemistry that quietly used a different volume from the
        heat balance beside it would be the worst kind of disagreement.
        """
        volumes = geometry["volumes"]
        total = math.fsum(volumes)
        if total <= 0:
            return None
        return [volume_l * v / total for v in volumes]

    def _work(self, model, y, region):
        """
        Per-reaction extent and heat, cell by cell.

        Returns (per-reaction mol/s summed over cells, per-cell watts, the
        ratio of this rate to the one the mean temperature would have given).
        """
        found = self._cells(model, region.name)
        stoich = model.stoichiometry()
        base = model.find("moles", region.name)
        volume_l = region.volume_litres()
        if found is None or not stoich or base is None or volume_l <= 0:
            return None
        _owner, geometry, _block, temp_base, width = found
        shares = self._shares(geometry, volume_l)
        if shares is None:
            return None
        conc = [max(y[base + k], 0.0) / volume_l
                for k in range(len(model.species))]
        temperatures = [max(y[temp_base + i], 1.0) for i in range(width)]
        mean = math.fsum(t * v for t, v in zip(temperatures, shares)) / volume_l

        flows, heat = [], [0.0] * width
        ratio = 1.0
        for reaction, (orders, _delta) in zip(model.reactions, stoich):
            release = reaction.heat_release()
            flow = 0.0
            for index in range(width):
                rate = _mass_action(reaction, orders, conc,
                                    temperatures[index])
                if rate == 0.0:
                    continue
                moved = rate * shares[index]        # mol/L/s * L -> mol/s
                flow += moved
                if release:
                    heat[index] += moved * release
            flows.append(flow)
            # How much the temperature spread is worth for this step, from the
            # rate constants alone. The concentration factor is the same in
            # every cell - that is the assumption this method is built on - so
            # it cancels out of the ratio exactly, which makes this a
            # statement about the profile rather than about how far the
            # reaction has run. It is also defined before anything has
            # reacted, when a ratio built from the rates themselves would be
            # zero over zero.
            lumped = reaction.rate_constant(mean)
            if lumped > 0:
                spread = math.fsum(reaction.rate_constant(temperatures[i])
                                   * shares[i] for i in range(width))
                found = spread / (lumped * volume_l)
                # The step furthest from one, in whichever direction - not
                # the largest. `A exp(-Ea/RT)` is convex only below
                # `T = Ea/2R`, so above that a spread makes a body react
                # *slower* than its mean temperature says, and taking a
                # maximum against one hid every such case behind a number
                # that looked like agreement.
                if found > 0 and abs(math.log(found)) > abs(math.log(ratio)):
                    ratio = found
        return {"flows": flows, "heat": heat, "ratio": ratio,
                "temp_base": temp_base, "width": width, "mean": mean}

    def released_power(self, model, y, u, region):
        """Watts this domain is putting into that body right now.

        Asked by `conservation.ledger`, which has to account for every source
        a body has and cannot see this one: reaction heat goes in cell by cell
        through `add_cell_heat`, straight into the temperature derivative,
        rather than arriving on the `heat_source` port the heat method reads.
        A ledger that summed only what crossed the boundary would report a
        reacting body as having produced energy from nowhere - which is the
        alarm going off about the model working correctly.

        Recomputed from the same `_work` the derivative uses rather than
        remembered from it, because the ledger is evaluated at the same state
        and a remembered number is a second copy of one fact.
        """
        found = self._work(model, y, region)
        return math.fsum(found["heat"]) if found else 0.0

    def derivatives(self, model, t, y, dy, u):
        stoich = model.stoichiometry()
        if not stoich:
            return
        for region in self.regions(model):
            found = self._work(model, y, region)
            if found is None:
                continue
            base = model.find("moles", region.name)
            for flow, (_orders, delta) in zip(found["flows"], stoich):
                if flow == 0.0:
                    continue
                for index, d in delta:
                    dy[base + index] += d * flow
            # The heat goes into the cell that made it, rather than being
            # contributed as a `heat_source`. A scalar source is spread
            # through the body by volume, which for a reaction running a
            # hundred times faster in the middle than at the rim would put
            # most of the heat where it was not released - and the whole point
            # of evaluating this cell by cell is where it happens.
            owner = model._owner.get(("temperature", region.name))
            owner.add_cell_heat(model, y, dy, region.name, found["heat"])

    def publishes(self, model, region):
        declared = ["rate_ratio"]
        if any(r.dh for r in model.reactions):
            declared.insert(0, "reaction_heat")
        return tuple(declared)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            found = self._work(model, y, region)
            if found is None:
                continue
            # How much the body's real rate differs from the rate at its mean
            # temperature. Published because it says whether solving this
            # locally changed the answer - and for no other purpose: it says
            # nothing about whether the uniform-composition assumption holds,
            # which needs transport information this does not have.
            out[port_name("rate_ratio", region.name)] = found["ratio"]
            if any(r.dh for r in model.reactions):
                out[port_name("reaction_heat", region.name)] = \
                    math.fsum(found["heat"])


class RadiolysisG(Domain):
    """Dose creates radicals at their G values. Contributes; owns nothing."""

    ID = "radiolysis.g_values"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"density": BODY}
    # Dose arrives as one rate for the body, so the production it drives is
    # spread through the body by volume - which is what a uniform dose does,
    # and is stated in `assumptions` rather than assumed silently.
    CELL_MOLES = True
    CAPABILITY, METHOD = "radiolysis", "g_values"
    PROVIDES = ("moles",)
    REQUIRES = ("dose_rate",)

    def assumptions(self, model):
        said = []
        for region in self.regions(model):
            if model.moles_cells(region.name) > 1:
                said.append(
                    f"Radiolysis in {region.name} is driven by one dose rate "
                    f"for the whole body, so the radicals it makes are spread "
                    f"through the cells by volume. The inventory there is "
                    f"resolved cell by cell but its production is not: a "
                    f"self-shielding body really absorbs more where the "
                    f"radiation enters, and nothing here represents that.")
        return tuple(said)

    def derivatives(self, model, t, y, dy, u):
        yields = model.g_values_indexed()
        if not yields:
            return
        for region in self.regions(model):
            base = model.find("moles", region.name)
            if base is None:
                continue
            dose = max(model.input(u, "dose_rate", region.name), 0.0)
            # The dose is one rate for the body, so the radicals it makes are
            # spread through the body by volume. Where the inventory is held
            # cell by cell that is a statement, not a formality: a shielded
            # body absorbs more dose at the face it is irradiated through,
            # and this puts the same production everywhere.
            if dose <= 0:
                continue
            # G [mol/J] * dose [J/kg/s] * mass [kg] = mol/s
            factor = dose * region.mass_kg()
            for index, g_mol in yields:
                model.spread_moles(dy, region.name, index, g_mol * factor)


class SpeciesInterface(Domain):
    """Species crossing between bodies that touch. Contributes; owns nothing."""

    ID = "species_transport.interface"
    CAPABILITY, METHOD = "species_transport", "interface"
    PROVIDES = ("moles",)
    REQUIRES = ("moles",)

    def carries(self, model, name_a, name_b):
        """Species cross where a species diffuses and both bodies hold moles,
        whichever domain claimed them (F-7 R-215; the wiring below)."""
        return (any(model.diffusivity_indexed())
                and model.find("moles", name_a) is not None
                and model.find("moles", name_b) is not None)

    def derivatives(self, model, t, y, dy, u):
        diffusivity = model.diffusivity_indexed()
        if not any(diffusivity):
            return
        for name_a, name_b, area, distance in model.interfaces:
            if not self.carries(model, name_a, name_b) or distance <= 0:
                continue
            base_a = model.find("moles", name_a)
            base_b = model.find("moles", name_b)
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


def integrate_capacity(capacity_at, reference, temperature, intervals=40):
    """The heat it took to bring one cell from `reference` to `temperature`.

    `int C(T) dT`, by Simpson. Where the capacity does not depend on
    temperature this is exact; where it does, the quadrature is what makes
    stored energy computable from the *state* rather than from the derivative -
    and computing it from the state is the whole point. A ledger built on
    `sum(C dT/dt)` would be an identity, since that is exactly what the heat
    block divides by to get its derivative in the first place, and it would
    report zero however badly the run integrated.

    `intervals` is intervals and not points, and it is forced even, because
    Simpson's rule is derived on pairs of them. Written with an odd count this
    was wrong by `1/(n+1)` on a capacity it should have integrated exactly -
    0.8% at forty - and it was the conservation ledger that caught it, which is
    the argument for the ledger in one line.
    """
    span = float(temperature) - float(reference)
    if span == 0.0:
        return 0.0
    count = max(2, int(intervals))
    if count % 2:
        count += 1
    step = span / count
    total = capacity_at(reference) + capacity_at(temperature)
    for i in range(1, count):
        total += (4.0 if i % 2 else 2.0) * capacity_at(reference + i * step)
    return total * step / 3.0


def conduct_contacts(domain, model, y, dy):
    """Heat across every contact `domain` conducts, into dy.

    Which domain conducts a contact is the model's answer
    (`CoupledModel.contact_owner`), so none is conducted twice, and what
    crosses it is that domain's `contact_flow`: the number `net_power` reads
    too (`contact_power`), so what a body is given and what its ledger is told
    it was given cannot drift (core findings F-1 and F-5).
    """
    if not model.conduction:
        return
    for name_a, name_b, area, distance in model.interfaces:
        if not domain.carries(model, name_a, name_b):
            continue
        found = domain.contact_flow(model, y, name_a, name_b, area, distance)
        if found is None:
            continue
        flow, (slot_a, cap_a, fixed_a), (slot_b, cap_b, fixed_b) = found
        if not fixed_a and cap_a > 0:
            dy[slot_a] -= flow / cap_a
        if not fixed_b and cap_b > 0:
            dy[slot_b] += flow / cap_b


def contact_power(model, y, name):
    """Watts into body `name` across its contacts, each by whichever domain
    conducts it: the flow `conduct_contacts` applies."""
    if not model.conduction:
        return 0.0
    power = 0.0
    for name_a, name_b, area, distance in model.interfaces:
        if name not in (name_a, name_b):
            continue
        owner = model.contact_owner(name_a, name_b)
        if owner is None or not owner.carries(model, name_a, name_b):
            continue
        found = owner.contact_flow(model, y, name_a, name_b, area, distance)
        if found is not None:
            power += -found[0] if name == name_a else found[0]
    return power


def _conducts(domain, model, name_a, name_b):
    """Whether heat domain `domain` conducts the contact of these two: the
    model conducts, `CoupledModel.contact_owner` gives the pair this domain -
    one heat domain holding both, or two (lumped and lumped, lumped and a
    stack) - and both bodies hold a temperature. What `conduct_contacts` reads
    before it asks `contact_flow`, and what the model step's refusals read
    (F-7 R-215)."""
    return (bool(model.conduction)
            and model.contact_owner(name_a, name_b) is domain
            and model.find("temperature", name_a) is not None
            and model.find("temperature", name_b) is not None)


class HeatLumped(Domain):
    """One temperature per body, with conduction across the contacts."""

    ID = "heat.lumped"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"conductivity": BODY, "specific_heat": BODY}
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

    def net_power(self, model, y, u, region):
        """Everything crossing into this body right now, in watts.

        The same terms `derivatives` uses, read off the same inputs - one
        implementation, because two statements of what is heating a body drift
        apart the first time either is touched, and the whole use of this is
        to be compared against what the body stored.
        """
        power = model.input(u, "heat_source", region.name)
        power += model.dose_heating(u, region)
        return power + contact_power(model, y, region.name)

    carries = _conducts

    def contact_flow(self, model, y, name_a, name_b, area, distance):
        """(watts from a to b, (slot, capacity, fixed) of a, the same of b)
        for a contact between two bodies with one temperature each, or None."""
        a, b = model.region(name_a), model.region(name_b)
        slot_a = model.find("temperature", name_a)
        slot_b = model.find("temperature", name_b)
        if slot_a is None or slot_b is None or distance <= 0:
            return None
        ka = a.conductivity(model.at_temperature(y, name_a))
        kb = b.conductivity(model.at_temperature(y, name_b))
        if ka <= 0 or kb <= 0:
            return None
        # Series resistance of the two halves, which is what makes an
        # insulating layer beside a conductor behave like an insulator.
        conductance = area / (0.5 * distance / ka + 0.5 * distance / kb)
        flow = conductance * (y[slot_a] - y[slot_b])
        ca = a.heat_capacity(model.at_temperature(y, name_a))
        cb = b.heat_capacity(model.at_temperature(y, name_b))
        return (flow, (slot_a, ca, a.fixed_temperature),
                (slot_b, cb, b.fixed_temperature))

    def stored_energy(self, model, y, region):
        """How much heat this body holds above the temperature it started at."""
        slot = model.find("temperature", region.name)
        if slot is None:
            return None
        return integrate_capacity(region.heat_capacity, region.temperature,
                                  y[slot])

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

        conduct_contacts(self, model, y, dy)


class DamageNRT(Domain):
    """NRT displacements from the non-ionising dose."""

    ID = "lattice_damage.niel_dpa"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"displacement_energy": SETTING}
    CAPABILITY, METHOD = "lattice_damage", "niel_dpa"
    PROVIDES = ("dpa",)
    REQUIRES = ("niel_rate",)

    @staticmethod
    def phase_of(region):
        """The phase the body's material reads as, or None with no matter."""
        mixture = getattr(region, "mixture", None)
        return mixture.dominant_phase() if mixture else None

    def displaces(self, region):
        """Whether displacement damage is a number in this body: a lattice
        to displace - the phases g4props gives a displacement energy in
        (solid). A liquid or a gas has none, and its dpa is withheld and
        said, never computed on a solid's threshold (stage 7b, M0b, on
        the project owner's word: 02's Breeder, FLiBe, reads liquid)."""
        import g4props
        phase = self.phase_of(region)
        return phase is None or phase in g4props.PROPERTIES["displacement_energy"].phases

    def withheld_signal(self, model, region, quantity):
        if quantity != "dpa" or self.displaces(region):
            return None
        mixture = region.mixture
        what = getattr(mixture, "label", None) or mixture.describe().split("   ")[0]
        return (f"displacement damage is a solid's, and {region.name} reads "
                f"{self.phase_of(region)} ({what})")

    def withheld(self, model, region, quantity):
        words = self.withheld_signal(model, region, quantity)
        return None if words is None else f"{self.ID} withholds it: {words}"

    def claim(self, model):
        # A component part-way through its life starts part-way through its
        # dose. Without this every study begins with pristine metal, which
        # rules out the question anybody actually asks about an old vessel.
        start = float(self.p("initial_dpa", 0.0))
        for region in self.regions(model):
            if not self.displaces(region):
                continue            # withheld and said (withheld_signal)
            model.claim(self, "dpa", region.name, ["dpa"], [start])

    def rate(self, model, region, u):
        if not self.displaces(region):
            # No reader computes from it here: a gas release that would is
            # refused at its check (GasReleaseBooth.check).
            return 0.0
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
            found = self.material_found(region, "displacement_energy")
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


# -- the sensitivities' block at a state, and the k check's rule (stage 9, M1-3c) --------------------------------
FEEDBACK_DIMENSIONS = ("rmax", "rmin", "half_z")


def feedback_at(block, state):
    """(terms in k-units by name, sigma in quadrature) of a reactivity_feedback block at `state` - the followed
    dimensions as handed (in the block's unit) and the fuel's temperature (K) - or a SystemError outside the range it
    was computed on. ONE function with two callers: point kinetics' _feedback, at the model's state, and the k checks,
    at the state each live call was handed (Gate's (e)). The steps are the state less the block's start, the terms
    each slope times its step, and the sigma the four terms' sigmas in quadrature, not the measurement's full
    correlation."""
    start, sensitivity, span = block["start"], block["sensitivities"], block["range"]
    changes = {key: float(state[key]) - float(start[key]) for key in FEEDBACK_DIMENSIONS}
    checked = dict(changes, temperature=float(state["temperature"]))
    for key, value in checked.items():
        low, high = (float(v) for v in span[key])
        slack = 1e-9 * max(abs(low), abs(high))
        if not low - slack <= value <= high + slack:
            what = "temperature" if key == "temperature" else f"{key} change"
            raise SystemError(
                f"reactivity_feedback is refused outside the range it was "
                f"computed on: the {what} {value:.9g} is outside "
                f"[{low:.9g}, {high:.9g}] (1e-9 relative slack)")
    steps = dict(changes, temperature=float(state["temperature"]) - float(start["temperature"]))
    terms = {key: float(sensitivity[key][0]) * steps[key] for key in steps}
    sigma = math.sqrt(math.fsum((float(sensitivity[key][1]) * steps[key]) ** 2 for key in steps))
    return terms, sigma


def rho_live(k0, k):
    """A live k's reactivity against the start's live k_0, the block's own definition: 1/k_0 - 1/k."""
    return 1.0 / k0 - 1.0 / k


def rho_live_sigma(k0, s0, k, s):
    """rho_live's sigma from the two k's sigmas, the calls independent (seed_per_call, Gate's (g))."""
    return math.sqrt((s0 / k0 ** 2) ** 2 + (s / k ** 2) ** 2)


def k_check(k0, s0, k, s, rho_pred, s_pred, n=3.0):
    """One k check point (Gate's (f)): rho_live against the block's prediction at the handed state, within n combined
    sigma. A point whose bound exceeds |rho_pred| is said "uninformative" - it cannot tell the prediction from zero -
    and never said to agree. Beyond the bound is a FINDING, said; the prediction is never moved."""
    live, s_live = rho_live(k0, k), rho_live_sigma(k0, s0, k, s)
    bound = n * math.sqrt(s_live ** 2 + s_pred ** 2)
    miss = live - rho_pred
    within, informative = abs(miss) <= bound, bound < abs(rho_pred)
    numbers = (f"rho_live {live * 1e5:+.4g} pcm +/- {s_live * 1e5:.3g}, rho_pred {rho_pred * 1e5:+.4g} pcm +/- "
               f"{s_pred * 1e5:.3g}, miss {miss * 1e5:+.4g} pcm, bound {bound * 1e5:.4g} pcm ({n:g} sigma)")
    if not informative:
        said = f"uninformative: the bound exceeds |rho_pred|; {numbers}"
    elif within:
        said = f"agrees within the bound; {numbers}"
    else:
        said = f"beyond the bound: a FINDING, its cause to be found; {numbers}"
    return {"rho_live": live, "sigma_live": s_live, "rho_pred": rho_pred, "sigma_pred": s_pred, "bound": bound,
            "miss": miss, "within": within, "informative": informative, "said": said}


def k0_check(k0, s0, k_ref, s_ref, t_live, t_ref, s_t, rounding_cm=0.0, slopes=None, n=3.0):
    """The live k_0 against S4's reference k (Gate's (d)), judged first, since every later point shares k_0: the
    reference moved by the live start's temperature, S_T (t_live - t_ref) in rho, and the bound n sqrt(s0^2 + s_ref^2)
    widened by S4's rounding of the dimensions, k_ref^2 x the sum of |S_dim| x rounding_cm (zero at the placed
    dimensions, where nothing was rounded). Beyond it is a FINDING before any later point is read."""
    rho_shift = s_t * (t_live - t_ref)
    k_expected = 1.0 / (1.0 / k_ref - rho_shift)
    rounding_k = k_ref ** 2 * sum(abs(float((slopes or {})[key][0])) for key in FEEDBACK_DIMENSIONS) * rounding_cm \
        if rounding_cm else 0.0
    bound = n * math.sqrt(s0 ** 2 + s_ref ** 2) + rounding_k
    within = abs(k0 - k_expected) <= bound
    said = (f"k_0 {k0:.6f} +/- {s0:.2g} against S4's {k_ref:.6f} +/- {s_ref:.2g} at {t_ref:g} K, moved by the live "
            f"start's {abs(t_live - t_ref):g} K ({rho_shift * 1e5:+.3g} pcm) to {k_expected:.6f}; |difference| "
            f"{abs(k0 - k_expected):.2g} against the bound {bound:.2g} ({n:g} sigma, rounding {rounding_k:.2g}): "
            + ("within" if within else "beyond - a FINDING, before any later point is read"))
    return {"k_expected": k_expected, "rounding_k": rounding_k, "bound": bound, "within": within, "said": said}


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
    # The reactivity follows from the fuel's temperature, which arrives from
    # outside this domain when an engine solves that body - so it is declared,
    # as ConvectionWallFilm declares the quantities that follow from its wall
    # temperature. Undeclared, phase one computed it against default inputs:
    # the recorded reactivity, and every wire reading it, lost the Doppler term
    # while the derivatives used it (stage 8, M3-6's F5, measured 20 Oct 10:07).
    FEEDTHROUGH = ("reactivity",)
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
    # The state is six groups, claimed before any engine has spoken, so a set of
    # another length - or a beta and a lambda of different lengths - is refused
    # by name rather than dropped for the typed six (stage 8, M3-1).
    def _groups(self, model):
        beta = model.coefficients.get("beta_groups")
        lam = model.coefficients.get("lambda_groups")
        if beta is None and lam is None:
            return list(self.BETA), list(self.LAMBDA), False
        if beta is None or lam is None or len(beta) != len(lam):
            raise SystemError(
                f"point kinetics was handed beta_groups ({'none' if beta is None else len(beta)}) and "
                f"lambda_groups ({'none' if lam is None else len(lam)}) of different lengths; an engine hands "
                f"both, one per delayed group")
        if len(beta) != len(self.BETA):
            raise SystemError(
                f"point kinetics holds six delayed groups, claimed before any engine speaks; beta_groups has "
                f"{len(beta)} - a core with another count is a piece of its own, its count stated before claim")
        beta, lam = [float(b) for b in beta], [float(v) for v in lam]
        # Their ranges, as their lengths are (stage 8, M3; review 37, AK5): a
        # decay constant of zero never decays (the start divides by it), a
        # negative one grows, and a negative beta starts a negative precursor.
        low = [i + 1 for i, b in enumerate(beta) if not (math.isfinite(b) and b >= 0.0)]
        if low:
            raise SystemError(
                f"point kinetics was handed beta_groups {beta}: each beta_i is zero or more, and "
                f"group(s) {', '.join(map(str, low))} are not")
        low = [i + 1 for i, v in enumerate(lam) if not (math.isfinite(v) and v > 0.0)]
        if low:
            raise SystemError(
                f"point kinetics was handed lambda_groups {lam}: each decay constant is more than zero, "
                f"and group(s) {', '.join(map(str, low))} are not")
        return beta, lam, True

    def _beta(self, model):
        return self._groups(model)[0]

    def _lambda(self, model):
        return self._groups(model)[1]

    def rebalance_start(self, model, y):
        """At the start, after the engines' first answer and before the first step: the precursors in equilibrium
        with the power on the constants then in force - handed, or the typed six - and what those were, said. With
        the typed six this writes the values claim wrote, so a study no engine feeds starts as it always did."""
        self.exchanged("rebalance")
        said = ("; reactivity_feedback: before this the start's own dimensions and temperature, exactly "
                "zero - from here the dimensions a following step hands"
                if self.p("reactivity_feedback") else "")
        beta, lam, handed = self._groups(model)
        gen = self._generation(model)
        for region in self.regions(model):
            base = model.find("neutron_power", region.name)
            if base is None:
                continue
            n = y[base]
            for i, (b, l) in enumerate(zip(beta, lam)):
                y[base + 1 + i] = b / (gen * l) * n
        if handed:
            return (f"point kinetics: the delayed constants handed by the engine (six groups, beta {sum(beta):.6g}, "
                    f"generation time {gen:.6g} s); the precursors balanced on them at the start" + said)
        return ("point kinetics: the delayed constants are the conventional, typed six (U-235 thermal); no engine "
                "handed its own" + said)

    def exchanged(self, door="rebalance"):
        """The engines have answered at least once in this study: a stated
        feedback block reads the dimensions they handed, and none ever handed
        is refused. Before it - the first exchange, where the kinetics publish
        runs before any engine answers (g4system 3218) - the block is the
        start's own. Called by rebalance_start on a study's first sitting
        (door "rebalance", whose own message says so) and by g4system when a
        restart record has been applied, the dimensions restored with the
        engines' coefficients (door "restart") - and by nothing else (stage 8,
        M3-5; Gate's F2). Returns what is said of a resume."""
        self._exchanged = True
        if door == "restart" and self.p("reactivity_feedback"):
            return ("point kinetics: reactivity_feedback reads the restored dimensions from the resumed sitting's "
                    "first sample (the restart record restored them)")
        return None

    def _generation(self, model):
        generation = model.coefficient("generation_time",
                                       self.p("generation_time", 2.0e-5))
        # A generation time of zero or below is refused, not clamped (stage
        # 8, M3; review 37, AK5); a tiny positive one is floored as before.
        if not (math.isfinite(generation) and generation > 0.0):
            raise SystemError(
                f"point kinetics: generation_time {generation!r} s - the prompt "
                f"neutron generation time is more than zero")
        return max(generation, 1e-9)

    # -- route (C)'s feedback (stage 8, M3-2) -----------------------------
    # Four sensitivities a transport code computed on the core - per unit
    # change of each followed dimension of the fuel and per kelvin of its
    # temperature - handed as one coefficient, `reactivity_feedback`, with the
    # start state that is its zero and the range it was computed on. Read
    # against the followed dimensions a following step hands and the fuel's
    # temperature in the model (stage 8, M3-6 makes that the field's volume
    # mean). Refused outside its range, beside a second feedback of the same
    # fuel, and with nothing followed unless the study says so.
    REFERENCE_DEFAULT = 293.15      # the catalogue's reference_temperature
    FOLLOWED = ("rmax", "rmin", "half_z")

    def _stated_feedback(self):
        """The block the study states under `reactivity_feedback` - a path and
        its sha256, {"path": ..., "sha256": ...} - read once and checked against
        its hash; None where none is stated. It is a stated input and not an
        engine's coefficient: it has words in it, and an engine's coefficients
        are numbers (Response.validate) - Gate's ruling F1, stage 8."""
        import hashlib
        import json
        from pathlib import Path
        stated = self.p("reactivity_feedback")
        if not stated:
            return None
        if (not isinstance(stated, dict) or not stated.get("path")
                or not stated.get("sha256")):
            raise SystemError(
                "point kinetics: reactivity_feedback is stated as a path and its "
                "sha256, {\"path\": ..., \"sha256\": ...}; the block itself is not "
                "typed into a study")
        key = (str(stated["path"]), str(stated["sha256"]).lower())
        read = getattr(self, "_feedback_read", None)
        if read is not None and read[0] == key:
            return read[1]
        path = Path(key[0])
        if not path.is_absolute():
            path = Path(__file__).resolve().parent / path
        if not path.is_file():
            raise SystemError(
                f"point kinetics: reactivity_feedback names {key[0]}, and there "
                f"is no such file ({path})")
        data = path.read_bytes()
        found = hashlib.sha256(data).hexdigest()
        if found != key[1]:
            raise SystemError(
                f"point kinetics: reactivity_feedback {key[0]} has sha256 "
                f"{found}, not the {key[1]} the study states - the file changed "
                f"or the study names another")
        block = json.loads(data.decode("utf-8"))
        self._feedback_read = (key, block)
        return block

    def _feedback(self, model, y, region):
        """(terms in k-units by name, sigma in quadrature, what was in force) of
        the stated block, or None where none is stated."""
        block = self._stated_feedback()
        if block is None:
            return None
        import g4follow
        if block.get("unit") != g4follow.FOLLOWED_UNIT:
            raise SystemError(
                f"point kinetics: reactivity_feedback's unit is "
                f"{block.get('unit')!r} and the followed dimensions are handed in "
                f"{g4follow.FOLLOWED_UNIT!r} (g4follow.FOLLOWED_UNIT); nothing is "
                f"converted")
        if model.coefficient("alpha_fuel", self.p("alpha_fuel", 0.0)):
            raise SystemError(
                "point kinetics was handed reactivity_feedback and an alpha_fuel "
                "together: two feedbacks of one fuel count it twice - keep one")
        stated = self.p("reference_temperature", self.REFERENCE_DEFAULT)
        # Every door writes the catalogue's 293.15 K in, so a value equal to it
        # is read as UNSTATED BY VALUE (a study that types 293.15 on purpose is
        # read the same way - the block never uses it); only another value is
        # something the study said.
        if stated is not None and float(stated) != self.REFERENCE_DEFAULT:
            raise SystemError(
                f"point kinetics: reference_temperature {float(stated):g} K is "
                f"stated beside reactivity_feedback, whose zero is its own start "
                f"({float(block['start']['temperature']):g} K) - take it out")
        # The block reads ONE body's temperature and dimensions. A body that
        # is no body of this model would be read at the catalogue's 293.15 K
        # (CoupledModel.temperature), a wrong number with no error - refused
        # by name (stage 8, M3; review 37, AK2).
        body = block.get("body", region.name)
        bodies = [r.name for r in getattr(model, "regions", ())]
        if body not in bodies:
            raise SystemError(
                f"point kinetics: reactivity_feedback "
                f"({self.p('reactivity_feedback').get('path')}) reads {body}, "
                f"which is no body of this model ({', '.join(bodies) or 'none'}): "
                f"its Doppler term would read a 293.15 K fallback. Name the "
                f"body the block was computed for, as the model names it")
        if not getattr(self, "_exchanged", False):
            # Before the first exchange: the start's own state - every
            # change zero and the temperature the start's - exactly zero.
            zero = {key: 0.0 for key in self.FOLLOWED + ("temperature",)}
            return zero, 0.0, ("feedback at the start: the start's own dimensions, before any "
                               "following step answered")
        start = block["start"]
        body = block.get("body", region.name)
        temperature = float(model.temperature(y, body))
        follow = self.p("follow", True)
        if follow is False or str(follow).strip().lower() == "false":
            handed = {key: float(start[key]) for key in self.FOLLOWED}
            said = ("expansion not followed - the Doppler part alone, as the "
                    "study says (follow: false)")
        else:
            dims = (model.coefficients.get("followed_dimensions") or {}).get(body)
            if dims is None:
                raise SystemError(
                    f"point kinetics reads reactivity_feedback on {body}, and no "
                    f"followed_dimensions were ever handed for it: the expansion "
                    f"part would be zero, quietly. Hand them from a following "
                    f"step, or say follow: false for the Doppler part alone")
            handed = {key: float(dims[key]) for key in self.FOLLOWED}
            said = "expansion followed (the last dimensions handed)"
        terms, sigma = feedback_at(block, dict(handed, temperature=temperature))
        return terms, sigma, (said + "; sigma in quadrature of the four terms, "
                              "not the measurement's full correlation")

    def feedback_terms(self, model, y, region):
        """The feedback block's four terms in pcm, its sigma in pcm, and what was
        in force - said beside the reactivity; None where no block was handed."""
        found = self._feedback(model, y, region)
        if found is None:
            return None
        terms, sigma, said = found
        return {"pcm": {key: value * 1e5 for key, value in terms.items()},
                "sigma_pcm": sigma * 1e5, "said": said}

    @staticmethod
    def _path_points(path):
        """reactivity_external_path as stated: [[t, rho], ...], t in model
        seconds strictly rising, rho absolute; at least two pairs. Anything
        else is refused, never mended."""
        try:
            points = [(float(t), float(rho)) for t, rho in path]
        except (TypeError, ValueError):
            raise SystemError(
                "point kinetics: reactivity_external_path is a list of [t, rho] "
                "pairs (t in model seconds, rho absolute); %r is not" % (path,))
        if len(points) < 2 or not all(math.isfinite(t) and math.isfinite(rho)
                                      for t, rho in points):
            raise SystemError(
                "point kinetics: reactivity_external_path needs at least two "
                "finite [t, rho] pairs; %r has not" % (path,))
        if any(b[0] <= a[0] for a, b in zip(points, points[1:])):
            raise SystemError(
                "point kinetics: reactivity_external_path's t must rise "
                "strictly; %r does not" % (path,))
        return points

    def _external(self, model, t):
        """The external reactivity at t (stage 9, M5 P-4, form a2).

        Where "reactivity_external_path" is stated, its piecewise-linear
        value at t, held at the first and the last rho outside the span.
        Where it is not, exactly as before: an engine's number wins and the
        stated scalar is the fallback. A stated path beside an engine's
        reactivity_external is refused: neither may win silently."""
        path = self.p("reactivity_external_path")
        if path is None:
            return model.coefficient("reactivity_external",
                                     self.p("reactivity_external", 0.0))
        if "reactivity_external" in (getattr(model, "coefficients", None) or {}):
            raise SystemError(
                "point kinetics: reactivity_external_path is stated and an "
                "engine reported reactivity_external; the two would compete, "
                "so neither is used")
        points = self._path_points(path)
        t = float(t)
        if t <= points[0][0]:
            return points[0][1]
        if t >= points[-1][0]:
            return points[-1][1]
        for (t0, r0), (t1, r1) in zip(points, points[1:]):
            if t <= t1:
                return r0 + (r1 - r0) * (t - t0) / (t1 - t0)
        return points[-1][1]

    def reactivity(self, model, y, region, t=0.0):
        """Absolute reactivity now: external, plus every feedback in force."""
        rho = self._external(model, t)
        feedback = self._feedback(model, y, region)
        if feedback is not None:
            rho += math.fsum(feedback[0].values())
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

    def _rated(self):
        """rated_power, the power at n = 1 (P0): a positive number states it;
        the catalogue's 0.0, which every door writes in, does not."""
        return float(self.p("rated_power", 0.0) or 0.0)

    def power(self, model, y, region):
        """A body's fission power, rated_power x max(n, 0) - the ONE formula:
        sources() contributes it and the heat_source port publishes it (stage 8,
        M3-6), never two copies. None where the body has no neutron power."""
        base = model.find("neutron_power", region.name)
        if base is None:
            return None
        return self._rated() * max(y[base], 0.0)

    def publishes(self, model, region):
        # heat_source only where a power is stated: a port that would publish
        # zero for an unstated power is a silent nil (Domain.publishes' rule).
        out = tuple(self.PUBLISHES)
        return out + ("heat_source",) if self._rated() > 0 else out

    def sources(self, model, t, y, u):
        """Fission power, published where the heat balance will read it."""
        if self._rated() <= 0:
            return
        for region in self.regions(model):
            power = self.power(model, y, region)
            if power is not None:
                model.contribute("heat_source", region.name, power)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            base = model.find("neutron_power", region.name)
            if base is None:
                continue
            out[port_name("neutron_power", region.name)] = y[base]
            out[port_name("reactivity", region.name)] = \
                self.reactivity(model, y, region, t) * 1e5   # pcm
            if self._rated() > 0:
                # The same number sources() contributed: a study wires it to an
                # engine that solves the body's heat (stage 8, M3-6).
                out[port_name("heat_source", region.name)] = self.power(model, y, region)


# ===========================================================================
# Composition that varies inside a body
#
# Everything above holds one composition per body. That is right for a stirred
# vessel and wrong for almost anything solid: a reaction running in the hot
# middle of a pellet draws its reactant from the cold rim, which nothing is
# transporting, and the answer is a body that goes on reacting long after the
# material where it is reacting has run out.
#
# What follows resolves it. The inventory gets a slot per species *per cell*,
# on the mesh the heat method already made, so a cell's temperature and a
# cell's composition are the same cell by construction. Reactions consume what
# is in front of them; diffusion and flow move material between neighbours,
# one face at a time and equal and opposite; and the properties that the heat
# balance uses can follow what each cell is currently made of.
#
# The body-wide total is a sum over the cells and never a second state. Two
# numbers for one amount drift apart the first time anything moves, and then
# the plot and the total are describing different bodies.
# ===========================================================================


def _by_species(text, species, what, where, default=0.0, required=False):
    """A per-species table, written as `H2: 1e-9, O2: 2e-9`, as a list.

    One species per entry, named rather than positional: a list of bare
    numbers would silently mean something different the moment a species was
    added to the study, and the numbers here are measurements for a particular
    substance in a particular material.
    """
    import g4blocks
    values = [float(default)] * len(species)
    given = set()
    # Commas and colons are what somebody types into a one-line field; the
    # app's own tables are lines of "name value". Both reach the same parser
    # rather than a second one written here.
    text = str(text or "").replace(";", "\n").replace(",", "\n")
    try:
        pairs = g4blocks.parse_pairs(text.replace(":", " = "), "species")
    except SystemError as problem:
        raise SystemError(f"{where}: {what} - {problem}") from None
    for name, value in pairs:
        if name not in species:
            raise SystemError(
                f"{where}: {what} names {name!r}, which is not a species in "
                f"this study. It has "
                f"{', '.join(species) if species else 'none'}.")
        values[species.index(name)] = value
        given.add(name)
    if required:
        missing = [n for n in species if n not in given]
        if missing:
            raise NeedsInput(
                f"{where}: {what} is missing {', '.join(missing)}. Every "
                f"species in the study needs one, because this treats what "
                f"the inventory holds as what the material *is* - a mixture "
                f"law with a hole in it would quietly describe a different "
                f"material from the one being solved for.")
    return values


class SpeciesCells(Domain):
    """
    An inventory in every cell, rather than one for the whole body.

    The answer to the limit written on `chemistry.local_kinetics` - "the
    composition stays uniform through the body" - rather than a restatement of
    it. Amounts are held per species per cell, on the mesh `heat.stack_1d`
    already built, so a cell's temperature and a cell's composition are the
    same cell and no remapping stands between them.

    It owns the amounts and runs no physics, for the same reason
    `SpeciesInventory` does: switching the reactions off inside a body should
    stop the reactions, not make the body stop holding material. Reactions are
    `chemistry.cell_kinetics`; movement between cells is
    `species_field.transport_1d`; with neither, this is simply a body whose
    contents are described where they are.

    The body's total is the sum over its cells. Nothing keeps a second copy of
    it, so a plot of the profile and the reported total cannot disagree.

    Starting amounts come from the body's mixture, distributed so that every
    cell starts at the same *concentration* - which is what "this body is made
    of that" means. `initial_profile` states a different shape, as an
    expression in `x` from 0 at the first face to 1 at the last; it is
    renormalised so the body still starts with exactly the amount its mixture
    says, because a shape is a statement about where the material is and not
    about how much of it there is.

    Not trustworthy where: the mesh is too coarse for the front that develops
    in it - a depletion front is a moving discontinuity, and a profile is only
    as resolved as its cells - or where the body is genuinely stirred, in
    which case this is a more expensive way to compute what the body-wide
    inventory already gets right.
    """

    ID = "species_field.cell_inventory"
    CAPABILITY, METHOD = "species_field", "cell_inventory"
    PROVIDES = ("moles",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("composition_spread",)
    CELL_MOLES = True

    def claim_late(self, model):
        for region in self.regions(model):
            volumes = self._volumes(model, region)
            weights = self._weights(model, region, volumes)
            totals = _initial_moles(region, model.species)
            scale = math.fsum(w * v for w, v in zip(weights, volumes))
            names, initial = [], []
            for index, volume in enumerate(volumes):
                share = weights[index] * volume / scale if scale > 0 else 0.0
                for amount, species in zip(totals, model.species):
                    names.append(f"{species}#{index + 1}")
                    initial.append(amount * share)
            model.claim(self, "moles", region.name, names, initial)

    def _volumes(self, model, region):
        volumes = model.cell_volumes(region.name)
        if volumes is None or len(volumes) < 2:
            raise Unfit(
                f"{self.ID} in {region.name}: an inventory per cell needs "
                f"cells to hold it, and {region.name} is solved as one "
                f"temperature. Solve it with heat.stack_1d, or leave its "
                f"inventory body-wide - one composition for a body that has "
                f"one temperature is not an approximation, it is the same "
                f"statement twice.", region=region.name)
        return volumes

    def _weights(self, model, region, volumes):
        """Relative starting concentration in each cell."""
        text = str(self.p("initial_profile", "") or "").strip()
        if not text:
            return [1.0] * len(volumes)
        import g4blocks
        code = g4blocks.compile_expr(text, {"x", "r"},
                                     where=f"{self.ID}.initial_profile")
        geometry = model.mesh_of(region.name)
        faces = geometry["faces"]
        span = faces[-1] - faces[0]
        out = []
        for centre in geometry["centres"]:
            x = (centre - faces[0]) / span if span > 0 else 0.0
            value = g4blocks.eval_expr(code, {"x": x, "r": centre})
            if not math.isfinite(value) or value < 0:
                raise SystemError(
                    f"{self.ID} in {region.name}: initial_profile came out "
                    f"{value!r} at x={x:g}. A concentration shape has to stay "
                    f"finite and nonnegative everywhere in the body.")
            out.append(float(value))
        if math.fsum(out) <= 0:
            raise SystemError(
                f"{self.ID} in {region.name}: initial_profile is zero in "
                f"every cell, which would start the body empty however much "
                f"its mixture says is in it.")
        return out

    def check(self, model):
        """The species mesh and the heat mesh must be the same body."""
        for region in self.regions(model):
            geometry = model.mesh_of(region.name)
            if geometry is None:
                self._volumes(model, region)        # raises with the reason
                continue
            mesh = math.fsum(geometry.get("volumes") or [])
            stated = region.volume_m3()
            if mesh <= 0 or stated <= 0:
                raise SystemError(
                    f"{self.ID} in {region.name}: the body has no volume to "
                    f"hold anything in ({stated!r} m3).")
            if abs(mesh - stated) > 1e-6 * max(mesh, stated):
                raise SystemError(
                    f"{self.ID} in {region.name}: the mesh the temperature is "
                    f"solved on holds {mesh:g} m3 and the body says it is "
                    f"{stated:g} m3. Those are two different amounts of "
                    f"matter, and scaling the chemistry onto the heat mesh "
                    f"would hide the disagreement rather than settle it - a "
                    f"concentration would then be computed in one volume "
                    f"while the temperature beside it was solved in another.")

    def assumptions(self, model):
        said = []
        for region in self.regions(model):
            said.append(
                f"{region.name} holds its inventory in each of its "
                f"{model.moles_cells(region.name)} cells, so where a species "
                f"is inside the body is solved rather than assumed. Nothing "
                f"moves material between those cells unless "
                f"species_field.transport_1d says so: with no transport, each "
                f"cell reacts with what it started with and stops when that "
                f"runs out, which is the diffusion-limited end of the range "
                f"exactly as the well-mixed inventory is the other end.")
        return tuple(said)

    def spread_of(self, model, y, name):
        """How far from well mixed this body is now: 0 uniform, 2 empty-to-double.

        The peak-to-trough concentration difference over the mean, worst
        species. Reported because it is the number that says whether holding
        one composition for the body would have been an approximation or a
        mistake - and unlike a rate ratio it is made of the composition
        itself, so it moves when the mixing does.

        It is a statement about *now*, not a trend. Speeding the reaction up
        does not raise it monotonically: past a point the cold cells deplete
        too, and a body that has burned out everywhere is uniform again. So it
        answers "how unevenly is this body's material sitting at this
        instant", and reading it as "how much worse is this getting" would be
        `rate_ratio`'s mistake wearing different clothes.
        """
        cells = model.moles_cells(name)
        volumes = model.cell_volumes(name)
        if cells <= 1 or not volumes:
            return None
        whole = math.fsum(volumes)
        worst = 0.0
        for index in range(len(model.species)):
            amounts = [y[model.moles_slot(name, i, index)]
                       for i in range(cells)]
            total = math.fsum(amounts)
            if total <= 0 or whole <= 0:
                continue
            mean = total / whole
            values = [a / v if v > 0 else 0.0 for a, v in zip(amounts, volumes)]
            worst = max(worst, (max(values) - min(values)) / mean)
        return worst

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            spread = self.spread_of(model, y, region.name)
            if spread is not None:
                out[port_name("composition_spread", region.name)] = spread


class ChemistryCells(Domain):
    """
    The rate law evaluated in each cell, on that cell's own material.

    `chemistry.local_kinetics` evaluates the rate at each cell's temperature
    and then takes the material out of one shared pot. This takes it out of
    the cell that reacted. The difference is the whole of what a well-mixed
    assumption was standing in for: with a reactant that cannot move, the hot
    middle of a body exhausts itself and stops while the cold rim still holds
    everything it started with, and the body's rate collapses at a time no
    lumped model has any way to predict.

    One extent per reaction per cell, used for both the stoichiometry and the
    heat, so the material that disappeared and the energy that appeared are
    the same event. The extent is bounded by what the cell has: a cell that is
    out of a reactant has an extent of zero for every reaction needing it,
    which stops the reaction as a whole rather than clipping the species that
    went negative and leaving its partners to carry on - that is how a
    conservation law gets broken by a repair.

    Reaction heat goes into the cell that released it, through the heat
    method's own interface. Where the material domain supplies molar heat
    capacities, the enthalpy of reaction is carried to the cell's temperature
    by Kirchhoff's law rather than held at its reference value, so the
    sensible heat of turning one substance into another is counted once.

    Not trustworthy where: the mesh is too coarse for the front - the extent
    is a midpoint value for the whole cell, and a front thinner than a cell is
    a front this smears over one - or where the reaction is fast enough that
    it is limited by how quickly material reaches the cell rather than by the
    kinetics, which is a statement about the transport beside it and not about
    this.
    """

    ID = "chemistry.cell_kinetics"
    CAPABILITY, METHOD = "chemistry", "cell_kinetics"
    PROVIDES = ("moles",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("reaction_heat", "reaction_rate")
    CELL_MOLES = True

    def check(self, model):
        for region in self.regions(model):
            if model.moles_cells(region.name) <= 1:
                raise Unfit(
                    f"{self.ID} in {region.name}: this consumes the material "
                    f"in each cell, and {region.name} holds one amount for "
                    f"the whole body. Add species_field.cell_inventory there, "
                    f"or use chemistry.local_kinetics, which is the same rate "
                    f"law cell by cell out of one shared inventory.",
                    region=region.name)
            owner = model._owner.get(("temperature", region.name))
            if not hasattr(owner, "add_cell_heat"):
                # The heat has to go into the cell that made it, and only
                # whoever owns the profile can put it there. A heat method
                # with cells but no way to be handed one cell's watts would
                # leave every reaction here releasing nothing, silently.
                raise Unfit(
                    f"{self.ID} in {region.name}: the reaction heat has to go "
                    f"into the cell that released it, and "
                    f"{type(owner).__name__} offers no way to put it there. "
                    f"Solve {region.name} with heat.stack_1d.",
                    region=region.name)

    def _release(self, model, reader, scale, reaction, delta, temperature, sensible_span=None):
        """Heat released per mole of extent, at the cell's own temperature.

        `dH` is stated at a reference temperature. Where the material is being
        followed by molar heat capacities, the enthalpy of reaction at another
        temperature is that value plus the difference in sensible heat between
        products and reactants - Kirchhoff's law. Without it, a run that turns
        one substance into another at 900 K would release the heat of doing it
        at 298 K while the mixture heat capacity beside it had already
        changed, and the two would be accounting for the same energy twice.
        """
        release = reaction.heat_release()
        if reader is None:
            return release
        capacities = reader.molar_cp()
        if not capacities:
            return release
        # In the heat capacity the temperature equation actually uses, which
        # is the body's own moved by how far the mixture has moved - not the
        # table's absolute joules. Getting this wrong does not look wrong: the
        # run completes and an adiabatic closed body slowly gains or loses
        # enthalpy that nothing put there.
        change = scale * math.fsum(d * capacities[i] for i, d in delta)
        reference = float(self.p("enthalpy_reference", 298.15))
        span = temperature - reference if sensible_span is None else sensible_span
        return release - change * span

    def _work(self, model, y, region):
        """Per-cell extents and heat, or None where this body has no cells."""
        name = region.name
        cells = model.moles_cells(name)
        stoich = model.stoichiometry()
        volumes = model.cell_volumes(name)
        if cells <= 1 or not stoich or not volumes:
            return None
        owner = model._owner.get(("temperature", name))
        span = model.span("temperature", name)
        if owner is None or span is None or span[1] < cells:
            return None
        temp_base = span[0]
        count = len(model.species)
        # Whatever is following this body's composition, found once. Asking
        # per cell per reaction would walk the domain list a few thousand
        # times an evaluation for an answer that cannot change inside one.
        reader = model.material_reader(name)
        extents, heat = [], [0.0] * cells
        for index in range(cells):
            base = model.moles_slot(name, index, 0)
            litres = volumes[index] * 1000.0
            temperature = max(y[temp_base + index], 1.0)
            scale = (reader.enthalpy_scale(name, index)
                     if reader is not None else 1.0)
            # mol/L, the unit every rate constant in the study is written in.
            conc = [max(y[base + k], 0.0) / litres for k in range(count)]
            row = []
            for reaction, (orders, delta) in zip(model.reactions, stoich):
                rate = _mass_action(reaction, orders, conc, temperature)
                extent = rate * litres              # mol/L/s * L -> mol/s
                if extent > 0 and any(y[base + i] <= 0.0 for i, _o in orders):
                    # Out of a reactant. The whole step stops, not the species
                    # that went first: zeroing one slot and leaving its
                    # partners running is how a stoichiometric balance breaks.
                    extent = 0.0
                row.append(extent)
                if extent:
                    heat[index] += extent * self._release(
                        model, reader, scale, reaction, delta, temperature,
                        reader.temperature_integral(model, name, temperature,
                            float(self.p("enthalpy_reference", 298.15)))
                        if reader is not None else None)
            extents.append(row)
        return {"extents": extents, "heat": heat, "cells": cells}

    def conserved_power(self, model, y, u, region):
        """Formation energy converted to sensible energy, before cp correction."""
        found = self._work(model, y, region)
        if not found:
            return 0.0
        return math.fsum(extent * reaction.heat_release()
                         for row in found['extents']
                         for extent, reaction in zip(row, model.reactions))

    def released_power(self, model, y, u, region):
        """Watts this domain is putting into that body right now.

        Asked by `conservation.ledger`, which has to account for every source
        a body has and cannot see this one: reaction heat goes in cell by cell
        through `add_cell_heat`, straight into the temperature derivative,
        rather than arriving on the `heat_source` port the heat method reads.
        A ledger that summed only what crossed the boundary would report a
        reacting body as having produced energy from nowhere - which is the
        alarm going off about the model working correctly.

        Recomputed from the same `_work` the derivative uses rather than
        remembered from it, because the ledger is evaluated at the same state
        and a remembered number is a second copy of one fact.
        """
        found = self._work(model, y, region)
        return math.fsum(found["heat"]) if found else 0.0

    def derivatives(self, model, t, y, dy, u):
        stoich = model.stoichiometry()
        if not stoich:
            return
        for region in self.regions(model):
            found = self._work(model, y, region)
            if found is None:
                continue
            name = region.name
            for index in range(found["cells"]):
                base = model.moles_slot(name, index, 0)
                for extent, (_orders, delta) in zip(found["extents"][index],
                                                    stoich):
                    if extent == 0.0:
                        continue
                    for species, d in delta:
                        dy[base + species] += d * extent
            owner = model._owner.get(("temperature", name))
            if any(found["heat"]):
                owner.add_cell_heat(model, y, dy, name, found["heat"])

    def publishes(self, model, region):
        declared = ["reaction_rate"]
        if any(r.dh for r in model.reactions) or model.material_reader(region.name) is not None:
            declared.insert(0, "reaction_heat")
        return tuple(declared)

    def publish(self, model, t, y, u, out):
        heating = any(r.dh for r in model.reactions) or any(
            model.material_reader(r.name) is not None for r in self.regions(model))
        for region in self.regions(model):
            found = self._work(model, y, region)
            if found is None:
                continue
            name = region.name
            # How fast the body is reacting, summed over its cells and over
            # its steps - and the profile behind it, because a body reacting
            # at one rate everywhere and a body reacting entirely in one cell
            # are the same number and not the same body.
            rates = [math.fsum(row) for row in found["extents"]]
            out[port_name("reaction_rate", name)] = math.fsum(rates)
            self._as_field(model, name, "reaction_rate", rates)
            if not heating:
                continue
            out[port_name("reaction_heat", name)] = math.fsum(found["heat"])
            # And where in the body it was released, on the same mesh as the
            # temperature it is heating. The scalar is the sum of this, so the
            # plot and the total are one answer - and "where does it run away"
            # is a question the result can answer rather than one it reduces
            # away.
            self._as_field(model, name, "reaction_heat", found["heat"])

    @staticmethod
    def _as_field(model, name, quantity, values):
        """One of these per-cell answers, on the mesh that produced it."""
        fields = getattr(model, "recorded_fields", None)
        if fields is None:
            return
        owner = model._owner.get(("temperature", name))
        fields[port_name(quantity, name)] = _profile_field(
            list(values),
            getattr(owner, "cell_measures", lambda _r: None)(name),
            name,
            getattr(owner, "cell_axis", lambda _r: "depth")(name))


class SpeciesCellTransport(Domain):
    """
    Material moving from one cell to the next, conservatively.

    Written as fluxes across faces rather than as a divergence per cell: each
    interior face is evaluated once and the same number is taken out of one
    neighbour and put into the other, so the body's total inventory changes by
    exactly what crossed its two outer surfaces and by nothing else. That is
    not an accuracy property, it is an identity - and it is the one worth
    having, because a transport scheme that leaks slowly is indistinguishable
    from chemistry that is running slowly.

    Diffusion first: Fick's law across the mesh's real face areas and real
    centre-to-centre distances, so a pellet's inner cells exchange across the
    small area they actually have. `diffusivity` may follow temperature
    through an activation energy, evaluated at the face - which is where the
    material crosses.

    Then advection, for a body the study says is flowing: an upwind flux at a
    stated velocity along the same axis, with the inlet concentration stated
    and the outlet carrying whatever reaches it. A mass flow rate on a stream
    is not a velocity field inside a body, so this is stated rather than
    inferred from anything.

    The two outer faces are closed unless something says otherwise: a stated
    concentration outside (which the surface then equilibrates with) or a
    stated flux in. A closed body is the default because it is the one whose
    accounting can be checked.

    Not trustworthy where: the concentration is high enough that the species
    interact - Fick with a constant diffusivity is the dilute limit, and a
    concentrated mixture needs a mixture law this does not have - or where
    the flow is fast enough that one cell per step is a coarse description of
    where the material went.
    """

    ID = "species_field.transport_1d"
    CAPABILITY, METHOD = "species_field", "transport_1d"
    PROVIDES = ("moles",)
    REQUIRES = ("moles", "temperature")
    PUBLISHES = ("species_flux",)
    CELL_MOLES = True

    BOUNDARIES = ("closed", "concentration", "flux")

    def opens_surfaces(self, model, region):
        """Whether material crosses this body's outer faces at all.

        Asked by `conservation.ledger`, which counts atoms and would otherwise
        report a body doing exactly what it was told - passing material through
        a stated surface - as having lost some. A closed body's element totals
        are an exact invariant and are worth checking; an open one's are not an
        invariant at all, and a number that looks like a conservation failure
        but is not would be worse than no number.
        """
        settings = getattr(self, "_settings", {}).get(region.name)
        if settings is None:
            return True             # unparsed: assume the worst, claim nothing
        if float(self.p("velocity", 0.0) or 0.0):
            return True             # material flows in one face and out the other
        return any(settings[face][0] != "closed" for face in ("left", "right"))

    def check(self, model):
        # Every stated table, parsed here and kept. `check` runs once when the
        # study is compiled and `derivatives` runs at every stage of every
        # step, so anything read from text belongs on this side of that line -
        # and a refusal belongs here too, where it stops the study rather than
        # arriving in the middle of an integration.
        self._settings = {}
        inlet_temperature = float(self.p('inlet_temperature', 0.0) or 0.0)
        if not math.isfinite(inlet_temperature) or inlet_temperature < 0:
            raise SystemError(f'{self.ID}: inlet_temperature must be finite and nonnegative.')
        for region in self.regions(model):
            if model.moles_cells(region.name) <= 1:
                raise Unfit(
                    f"{self.ID} in {region.name}: this moves material from "
                    f"one cell to the next, and {region.name} has one "
                    f"inventory for the whole body - there is nowhere for "
                    f"anything to move to. Add species_field.cell_inventory "
                    f"there, or use species_transport.interface, which moves "
                    f"material between whole bodies.", region=region.name)
            self._diffusivities(model, region)
            self._inlet(model, region)
            for face in ("left", "right"):
                self._boundary(model, region, face)
                # Everything stated, including what the chosen boundary does
                # not use. A concentration table typed in beside a face that
                # was left closed is somebody expecting it to do something,
                # and a table that is only checked when it is read would let a
                # misspelt species sit there being ignored.
                for kind in ("concentration", "flux"):
                    text = str(self.p(f"{face}_{kind}", "") or "").strip()
                    if text:
                        _by_species(text, model.species, f"{face}_{kind}",
                                    f"{self.ID} in {region.name}")
            self._settings[region.name] = {
                "diffusivity": self._diffusivities(model, region),
                "inlet": self._inlet(model, region),
                "left": self._boundary(model, region, "left"),
                "right": self._boundary(model, region, "right")}
            self._settings[region.name]["operator"] = self._operator(
                model, region, self._settings[region.name])
            velocity = float(self.p("velocity", 0.0) or 0.0)
            if velocity:
                inlet = "left" if velocity > 0 else "right"
                if self._boundary(model, region, inlet)[0] != "closed":
                    raise SystemError(
                        f"{self.ID} in {region.name}: the flow enters through "
                        f"the {inlet} face at {velocity:g} m/s, and that face "
                        f"also states a {self._boundary(model, region, inlet)[0]} "
                        f"boundary condition. What arrives with the flow is "
                        f"inlet_concentration; a surface condition on the "
                        f"same face would be a second answer for the same "
                        f"material.")

    def _diffusivities(self, model, region):
        where = f"{self.ID} in {region.name}"
        base = float(self.p("diffusivity", 0.0) or 0.0)
        values = _by_species(self.p("diffusivity_by_species", ""),
                             model.species, "diffusivity_by_species", where,
                             default=base)
        for value in values:
            if value < 0:
                raise SystemError(
                    f"{where}: a diffusivity cannot be negative. A negative "
                    f"one would move material up its own gradient and grow "
                    f"whatever difference it started with.")
        return values

    def _inlet(self, model, region):
        """What the flow brings in, in mol/m3 - stated in mol/L."""
        return [v * 1000.0 for v in
                _by_species(self.p("inlet_concentration", ""), model.species,
                            "inlet_concentration",
                            f"{self.ID} in {region.name}")]

    def _boundary(self, model, region, face):
        """(kind, per-species value) for one outer surface."""
        where = f"{self.ID} in {region.name}"
        kind = str(self.p(f"{face}_boundary", "closed") or "closed")
        if kind not in self.BOUNDARIES:
            raise SystemError(
                f"{where}: {face}_boundary must be one of "
                f"{', '.join(self.BOUNDARIES)}, not {kind!r}.")
        if kind == "closed":
            return kind, [0.0] * len(model.species)
        what = ("concentration outside" if kind == "concentration"
                else "flux in")
        values = _by_species(self.p(f"{face}_{kind}", ""), model.species,
                             f"{face}_{kind} ({what})", where)
        if kind == "concentration":
            # Stated in mol/L, like every concentration a reaction is written
            # in; the mesh is in metres. The conversion is here, once.
            values = [v * 1000.0 for v in values]
        return kind, values

    def _energy(self):
        if not hasattr(self, "_energy_value"):
            self._energy_value = float(self.p("diffusion_Q", 0.0) or 0.0)
        return self._energy_value

    def _diffusivity_at(self, base, temperature):
        """m2/s where the material is crossing, from D0 and an activation
        energy. Evaluated at the face temperature, because that is where the
        jump happens - taking either cell's would make the flux depend on
        which neighbour was asked first."""
        energy = self._energy()
        if energy <= 0 or base <= 0:
            return base
        return base * math.exp(-energy / (g4physics.GAS_CONSTANT * max(temperature, 1.0)))

    def _temperatures(self, model, y, name, cells):
        span = model.span("temperature", name)
        if span is None or span[1] < cells:
            return None
        return [y[span[0] + i] for i in range(cells)]

    def _operator(self, model, region, stated):
        """The finite-element backend's operator on this body's own cells.

        The same stack the heat is solved on - one mesh, so a cell's
        concentration and a cell's temperature are one cell - with this
        domain's own faces: a stated concentration outside holds its face, a
        stated flux passes through it, and a closed face is not there. Fick's
        law is the heat equation with a diffusivity for a conductivity, so
        the operator is the heat's, and a curved body's cells exchange across
        the exact conductance of the shell between them.
        """
        owner = model._owner.get(("temperature", region.name))
        stack = getattr(owner, "stack_of", lambda _n: None)(region.name)
        if stack is None:
            return None
        held = tuple(face for face in ("left", "right")
                     if stated[face][0] == "concentration")
        passing = tuple(face for face in ("left", "right")
                        if stated[face][0] == "flux")
        return stack.operator(held=held, exchanging=passing)

    def _flows(self, model, y, region):
        """Every flux, in mol/s, positive towards the last face.

        Returns (interior, into_left, into_right): one number per face per
        species, and what crosses the two outer surfaces into the body.
        """
        name = region.name
        cells = model.moles_cells(name)
        volumes = model.cell_volumes(name)
        geometry = model.mesh_of(name)
        if cells <= 1 or not volumes or geometry is None:
            return None
        temperatures = self._temperatures(model, y, name, cells)
        if temperatures is None:
            return None
        areas = geometry.get("areas") or []
        if len(areas) != cells + 1:
            return None
        species = model.species
        stated = getattr(self, "_settings", {}).get(name)
        if stated is None:                      # asked before `check` ran
            stated = {"diffusivity": self._diffusivities(model, region),
                      "inlet": self._inlet(model, region),
                      "left": self._boundary(model, region, "left"),
                      "right": self._boundary(model, region, "right")}
        diffusivity = stated["diffusivity"]
        inlet = stated["inlet"]
        conditions = {face: stated[face] for face in ("left", "right")}
        operator = stated.get("operator") or self._operator(model, region,
                                                            stated)
        if operator is None or operator.states != cells:
            return None
        velocity = float(self.p("velocity", 0.0) or 0.0)
        count = len(species)
        interior = [[0.0] * count for _ in range(cells - 1)]
        into = {"left": [0.0] * count, "right": [0.0] * count}
        # Where the diffusivity follows temperature, each element takes it at
        # its own: the mean of the two cells a face lies between, which is
        # where the material crosses, and the cell's own against a surface.
        means = (operator.element_means(temperatures)
                 if self._energy() > 0 else None)
        for k in range(count):
            base = diffusivity[k]
            if base <= 0 and not any(conditions[face][0] == "flux"
                                     for face in ("left", "right")):
                continue
            coefficient = (base if means is None else
                           [self._diffusivity_at(base, t) for t in means])
            # mol/m3 in every cell. The inventory is in moles and the mesh is
            # in metres, so this conversion is written out rather than folded
            # into a constant somewhere.
            concentration = [y[model.moles_slot(name, i, k)] / volumes[i]
                             for i in range(cells)]
            held = {face: conditions[face][1][k] for face in ("left", "right")
                    if conditions[face][0] == "concentration"}
            flux = {face: conditions[face][1][k] for face in ("left", "right")
                    if conditions[face][0] == "flux"}
            if base > 0:
                first, _second, amounts = operator.pair_flows(
                    coefficient, concentration, held=held)
                for index, amount in zip(first, amounts):
                    interior[int(index)][k] = float(amount)
            crossing = operator.face_flows(coefficient, concentration,
                                           held=held, flux=flux)
            for face in ("left", "right"):
                into[face][k] += crossing.get(face, 0.0)
        if velocity:
            for index in range(cells - 1):
                area = areas[index + 1]
                if area <= 0:
                    continue
                for k in range(count):
                    # Upwind: what crosses is what is on the side the flow is
                    # coming from. Central differencing here would oscillate
                    # on any front worth resolving - which is also why this is
                    # not the backend's: a Galerkin form of it would.
                    left = y[model.moles_slot(name, index, k)] / volumes[index]
                    right = (y[model.moles_slot(name, index + 1, k)]
                             / volumes[index + 1])
                    interior[index][k] += velocity * area * (
                        left if velocity > 0 else right)
        for face, index in (("left", 0), ("right", cells - 1)):
            area = areas[0] if face == "left" else areas[-1]
            if velocity and area > 0:
                entering = (face == "left") == (velocity > 0)
                for k in range(count):
                    slot = model.moles_slot(name, index, k)
                    speed = abs(velocity) * area
                    into[face][k] += (speed * inlet[k] if entering
                                      else -speed * y[slot] / volumes[index])
        return interior, into["left"], into["right"]

    def _thermal_transport(self, model, y, region, flows):
        reader = model.material_reader(region.name)
        if reader is None:
            return None, 0.0
        name = region.name
        cells = model.moles_cells(name)
        temp_base = model.span('temperature', name)[0]
        h = [reader.sensible_molar(model, name, i, y[temp_base + i]) for i in range(cells)]
        powers = [0.0] * cells
        interior, left, right = flows
        for i, row in enumerate(interior):
            for k, flow in enumerate(row):
                donor = i if flow >= 0 else i + 1
                carried = flow * h[donor][k]
                powers[i] += -carried + flow * h[i][k]
                powers[i + 1] += carried - flow * h[i + 1][k]
        boundary_power = 0.0
        inlet = float(self.p('inlet_temperature', 0.0) or region.temperature)
        for i, row in ((0, left), (cells - 1, right)):
            incoming = reader.sensible_molar(model, name, i, inlet)
            for k, flow in enumerate(row):
                carried = flow * (incoming[k] if flow > 0 else h[i][k])
                boundary_power += carried
                powers[i] += carried - flow * h[i][k]
        return powers, boundary_power

    def conserved_power(self, model, y, u, region):
        flows = self._flows(model, y, region)
        return self._thermal_transport(model, y, region, flows)[1] if flows else 0.0

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            found = self._flows(model, y, region)
            if found is None:
                continue
            interior, left, right = found
            powers, _boundary_power = self._thermal_transport(model, y, region, found)
            if powers is not None:
                model._owner[('temperature', region.name)].add_cell_heat(
                    model, y, dy, region.name, powers)
            name = region.name
            cells = model.moles_cells(name)
            for index, row in enumerate(interior):
                for k, flow in enumerate(row):
                    if flow == 0.0:
                        continue
                    # One face, one number, both ways. Whatever leaves the
                    # cell on one side arrives in the cell on the other, and
                    # the body's total cannot move because of it.
                    dy[model.moles_slot(name, index, k)] -= flow
                    dy[model.moles_slot(name, index + 1, k)] += flow
            for k, flow in enumerate(left):
                if flow:
                    dy[model.moles_slot(name, 0, k)] += flow
            for k, flow in enumerate(right):
                if flow:
                    dy[model.moles_slot(name, cells - 1, k)] += flow

    def publishes(self, model, region):
        return ("species_flux",)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            found = self._flows(model, y, region)
            if found is None:
                continue
            _interior, left, right = found
            # What the body is gaining through its two surfaces, in mol/s.
            # Everything else this domain does is internal and sums to zero,
            # so this is the whole of the body's transport accounting.
            out[port_name("species_flux", region.name)] = \
                math.fsum(left) + math.fsum(right)

    def assumptions(self, model):
        said = []
        velocity = float(self.p("velocity", 0.0) or 0.0)
        for region in self.regions(model):
            closed = all(self._boundary(model, region, f)[0] == "closed"
                         for f in ("left", "right")) and not velocity
            if closed:
                said.append(
                    f"Transport in {region.name} is closed at both surfaces, "
                    f"so its total inventory changes only by reaction. That "
                    f"is checkable and it is a choice: a body that really "
                    f"exchanges with what is around it needs a boundary "
                    f"condition stating so.")
            if velocity:
                said.append(
                    f"Material in {region.name} is carried along its cells at "
                    f"a stated {velocity:g} m/s. That velocity is a statement, "
                    f"not a solved flow field - nothing here relates it to a "
                    f"pressure drop, a stream's mass flow or the body's shape, "
                    f"and the profile it produces is only as good as it is.")
        return tuple(said)


class MaterialLocal(Domain):
    """
    Thermal properties that follow what each cell is currently made of.

    The last piece of the loop. Without it a body can react cell by cell,
    deplete at one end and heat unevenly while conducting exactly as well as
    it did when it was made of something else - the composition is solved for
    and then not used for anything but the composition.

    The mixture laws are the Wiener forms - `parallel` the weighted average,
    `series` the weighted harmonic one - with **mole** fractions where Wiener
    uses volume fractions. That substitution is exact only where the species
    take up the same room per mole, so these are the bounds' arithmetic rather
    than the bounds' guarantee: for a mixture whose components differ greatly
    in molar volume, the true value can sit outside both. What survives the
    substitution is the ordering - series never exceeds parallel - and the two
    limits, since a pure cell gives that species' own value either way. A real
    microstructure lies between them, and where two components differ by a
    factor of ten so do the two answers - so a study that depends on which is
    chosen has an answer this cannot give it.

    Heat capacity needs no law: it is additive in moles, so a cell holding
    `n_k` of each species has `sum(n_k * cp_k)` joules per kelvin in it. What
    the block gets is the ratio of that to what the same cell started with,
    which is exactly one for a body whose composition never changes.

    So the table is read as a statement about *change*, not about absolute
    size: the body's own material sets how many joules per kelvin a cell has,
    and this says how that moves as the cell turns into something else. Where
    the two disagree about the starting value, the ratio is still right and
    the absolute number is the body's. `enthalpy_scale` carries the same ratio
    to anything else that wants to quote the table in joules - the reaction
    enthalpy's temperature correction is the one that needs it.

    The inventory is taken to *be* the material, so every species needs a
    value - a mixture law with a hole in it describes a different material
    from the one being solved for. That is also why this is not a general
    constitutive model: a trace species in a matrix that is not in the
    inventory is outside it.

    It changes conductivity and heat capacity, and nothing else. Density,
    stiffness and expansion stay the body's own, which is why the closed-form
    gradient-stress solver beside it is still solving a constant-property
    problem - it is exact for one, and there is no version of it that is exact
    for a body whose stiffness varies with depth.
    """

    ID = "material_state.local_mixture"
    CAPABILITY, METHOD = "material_state", "local_mixture"
    REQUIRES = ("moles", "temperature")
    PUBLISHES = ("conductivity",)
    CELL_MOLES = True

    LAWS = ("parallel", "series")

    def _law(self):
        stated = getattr(self, "_law_name", None)
        if stated is not None:
            return stated
        stated = str(self.p("mixture_law", "parallel") or "parallel")
        if stated not in self.LAWS:
            raise SystemError(
                f"{self.ID}: mixture_law must be 'parallel' (a mole-fraction "
                f"average, the Wiener upper form) or 'series' (the harmonic "
                f"one, the lower), not {stated!r}.")
        self._law_name = stated
        return stated

    def molar_cp(self):
        """J/mol/K for each species, or () where none were given."""
        return self._capacities

    def enthalpy_scale(self, region, cell=0):
        """How much of a joule per kelvin one table joule per kelvin is worth.

        The table says how the heat capacity *changes* with composition; the
        body's own material says how big it is. Everything here is a ratio for
        that reason - a cell's capacity is its base value times how far the
        mixture has moved - so anything else quoting the table in joules has
        to be scaled the same way or the two are in different units.

        The case that forced this is Kirchhoff's law. The enthalpy of reaction
        at a cell's temperature is its value at the reference plus the change
        in sensible heat between products and reactants, and that change has
        to be measured with the heat capacity the temperature equation is
        really using. Without this factor the correction is the table's
        `sum(nu*cp)` while the capacity beside it is the body's, and the two
        no longer describe one substance: an adiabatic closed body then drifts
        in total enthalpy at a rate proportional to how far apart they are.
        """
        found = self._scale.get(region)
        if not found or cell >= len(found):
            return 1.0
        return found[cell]

    def temperature_integral(self, model, name, temperature, reference=None):
        if reference is None:
            reference = self.energy_reference(model, name)
        owner = model._owner[('temperature', name)]
        block = owner._blocks[name][0]
        if block._cp_code is None:
            return temperature - reference
        cache = getattr(self, '_integral_cache', {})
        key = (name, temperature, reference)
        if key not in cache:
            if len(cache) > 256:
                cache.clear()
            cache[key] = integrate_capacity(block._cp_at, reference, temperature)
        self._integral_cache = cache
        return cache[key]

    def energy_reference(self, model, name):
        for domain in model.domains:
            if isinstance(domain, ChemistryCells) and any(r.name == name for r in domain.regions(model)):
                return float(domain.p('enthalpy_reference', 298.15))
        return 298.15

    def sensible_molar(self, model, name, cell, temperature):
        factor = self.enthalpy_scale(name, cell) * self.temperature_integral(model, name, temperature)
        return [factor * cp for cp in self.molar_cp()]

    def claim_late(self, model):
        # Nothing is claimed. This runs in the late pass because it needs the
        # cell inventory to exist before it can say whether it has one.
        self._capacities = ()
        self._conductivities = ()
        self._reference = {}
        self._scale = {}
        self._law_name = None

    def check(self, model):
        species = model.species
        for region in self.regions(model):
            where = f"{self.ID} in {region.name}"
            if model.moles_cells(region.name) <= 1:
                raise Unfit(
                    f"{where}: this reads what each cell is made of, and "
                    f"{region.name} holds one composition for the whole body. "
                    f"Add species_field.cell_inventory there, or leave the "
                    f"properties to the body's own material.",
                    region=region.name)
            self._law()
            self._conductivities = _by_species(
                self.p("conductivity_by_species", ""), species,
                "conductivity_by_species", where, required=True)
            self._capacities = _by_species(
                self.p("heat_capacity_by_species", ""), species,
                "heat_capacity_by_species", where, required=True)
            for values, what in ((self._conductivities, "conductivity"),
                                 (self._capacities, "heat capacity")):
                if any(v <= 0 for v in values):
                    raise NeedsInput(
                        f"{where}: every species needs a positive {what}. A "
                        f"zero would make a cell made only of that species "
                        f"store or carry no heat at all.", region=region.name)
            self._install(model, region)

    def _install(self, model, region):
        """Hand the heat block a way to ask what its cells are made of."""
        owner = model._owner.get(("temperature", region.name))
        entry = getattr(owner, "_blocks", {}).get(region.name)
        if entry is None:
            return
        block = entry[0]
        name = region.name
        cells = model.moles_cells(name)
        # What each cell actually started as - read off the starting state
        # rather than worked out again from the body's mixture, because a
        # stated `initial_profile` means those are not the same distribution.
        # Everything below is relative to this, so a body whose composition
        # never moves gets exactly the numbers it always did, whatever shape
        # it began in.
        first = model.initial_state()
        start = [model.cell_moles(first, name, index) or []
                 for index in range(cells)]
        capacities = [self._capacity(row) for row in start]
        self._reference[name] = ([self._conductivity(row) for row in start],
                                 capacities)
        # What one joule per kelvin of the table is worth in the body's own
        # terms, cell by cell. One where the table describes exactly the
        # material the block was built from, and it says so in the notes when
        # it does not.
        self._scale[name] = [
            (block._cell_c[index] / capacities[index])
            if index < len(block._cell_c) and capacities[index] > 0 else 1.0
            for index in range(cells)]
        block.k_scale = lambda index, _t, n=name: self._multiplier(model, n,
                                                                   index, 0)
        block.c_scale = lambda index, _t, n=name: self._multiplier(model, n,
                                                                   index, 1)

    def _conductivity(self, amounts):
        total = math.fsum(amounts)
        if total <= 0:
            return 0.0
        fractions = [a / total for a in amounts]
        if self._law() == "series":
            below = math.fsum(f / k for f, k in zip(fractions,
                                                    self._conductivities) if k)
            return 1.0 / below if below > 0 else 0.0
        return math.fsum(f * k for f, k in zip(fractions,
                                               self._conductivities))

    def _capacity(self, amounts):
        return math.fsum(a * c for a, c in zip(amounts, self._capacities))

    def _multiplier(self, model, name, index, which):
        """How much this cell's property differs from the one it started at."""
        state = getattr(model, "last_state", None)
        reference = self._reference.get(name)
        if state is None or reference is None:
            return 1.0
        amounts = model.cell_moles(state, name, index)
        if amounts is None:
            return 1.0
        amounts = [max(a, 0.0) for a in amounts]
        now = (self._conductivity(amounts) if which == 0
               else self._capacity(amounts))
        was = reference[which][index]
        if was <= 0:
            return 1.0
        return now / was

    def publishes(self, model, region):
        return ("conductivity",)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            name = region.name
            cells = model.moles_cells(name)
            volumes = model.cell_volumes(name)
            owner = model._owner.get(("temperature", name))
            entry = getattr(owner, "_blocks", {}).get(name)
            if cells <= 1 or not volumes or entry is None:
                continue
            base = float(entry[0].p("k", 0.0))
            whole = math.fsum(volumes)
            if base <= 0 or whole <= 0:
                continue
            # The body's conductivity as it now is, averaged over its own
            # material. Published because a run where this has moved a long
            # way is a run whose thermal answer is being set by the chemistry.
            out[port_name("conductivity", name)] = base * math.fsum(
                self._multiplier(model, name, i, 0) * volumes[i]
                for i in range(cells)) / whole

    def assumptions(self, model):
        said = []
        for region in self.regions(model):
            said.append(
                f"Conductivity in {region.name} follows what each cell "
                f"currently holds, through a {self._law()} mixture law: the "
                f"Wiener arithmetic with mole fractions standing in for "
                f"volume fractions, which is a bound only where the species "
                f"take up the same room per mole. It is not a microstructure "
                f"model. Heat capacity needs no law - it is additive in moles "
                f"- but density, stiffness and thermal expansion do not "
                f"follow composition at all: they stay the body's own, so a "
                f"stress solved beside this is still a constant-property "
                f"solution.")
        return tuple(said)


DOMAINS = {cls.ID: cls for cls in (
    SpeciesInventory, ChemistryKinetics, ChemistryLocal, RadiolysisG,
    SpeciesInterface, SpeciesCells, ChemistryCells, SpeciesCellTransport,
    MaterialLocal, HeatLumped, DamageNRT, DefectRateTheory, PointKinetics)}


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
    # Parameters that have no meaningful default: nothing is assumed, and a
    # domain nobody gave one is refused as an input nobody gave, by name
    # ({parameter: what it is}; stage 6b, M1b's first review, T2).
    GIVEN = {}
    # Whether what nothing states is the catalogue's default, as every door
    # that seeds the catalogue writes it (stage 6b, M1b's first review, T1).
    # The wrapped blocks: yes. A block filled from the body's own material
    # and geometry keeps its own order - stated, then the body's.
    FROM_CATALOGUE = False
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
        """Everything the user set that is not one of our own knobs - and,
        for a wrapped block, what the catalogue gives where nothing is
        stated, as every door that seeds it does: so the two doors hand the
        block the same settings (stage 6b, M1b's first review, T1)."""
        reserved = set(self.PARAM_INPUTS.values()) | {"watch"}
        keys = set(self.params) | (set(self._catalogue())
                                   if self.FROM_CATALOGUE else set())
        out = {}
        for key in sorted(keys - reserved):
            value = self._setting(key)
            if value is not None:
                out[key] = value
        return out

    def _catalogue(self):
        """{parameter: default} the catalogue declares for this method."""
        import g4catalog
        cap = g4catalog.capability(self.CAPABILITY)
        method = cap.method(self.METHOD) if cap else None
        return {p.name: p.default for p in (method.params if method else [])}

    def _setting(self, key, fallback=None):
        """What stands for `key`: what is stated - a zero included, since a
        setpoint of zero is a real one - or else, for a wrapped block, the
        catalogue's default, or else `fallback`. Absent and blank are the
        same: nothing stated."""
        value = self.params.get(key)
        if value is not None and value != "":
            return value
        if self.FROM_CATALOGUE:
            value = self._catalogue().get(key)
            if value is not None:
                return value
        return fallback

    def _given(self, region):
        """Refuse, by name, a parameter with no meaningful default that nobody
        gave (`GIVEN`): an input nobody gave, never a number assumed."""
        for key, what in self.GIVEN.items():
            if self._setting(key) is None:
                watched = self._setting("watch", "the quantity it watches")
                raise NeedsInput(
                    f"{self.ID} in {region.name}: nothing says {what} - "
                    f"state {key}, in the unit of {watched}. A number nobody "
                    f"gave is not assumed.", region=region.name)

    def claim(self, model):
        for region in self.regions(model):
            self._given(region)
            try:
                block = self._make(region)
            except Unavailable as error:
                # What this machine lacks stays the machine's, said as such
                # on the way out: the compile asks for an install, and the
                # resolver never goes back on it (stage 6b).
                raise Unavailable(
                    f"{self.ID} in {region.name}: cannot configure {self.BLOCK}: {error}"
                ) from error
            except (NeedsInput, Unfit) as error:
                # And what a refusal is stays what it is, in this body: an
                # input nobody gave is still the user's to give, and never
                # the resolver's to go back on (stage 6b).
                kind = NeedsInput if isinstance(error, NeedsInput) else Unfit
                raise kind(
                    f"{self.ID} in {region.name}: cannot configure {self.BLOCK}: {error}",
                    region=region.name) from error
            except Exception as error:
                raise SystemError(
                    f"{self.ID} in {region.name}: cannot configure {self.BLOCK}: {error}"
                ) from error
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
            name = (self._setting("watch", quantity) if quantity == "$watch"
                    else quantity)
            values[port] = model.input(u, name, region.name)
            # And the distribution behind that number, on the port the block
            # declares beside it for one - the same shape the model was handed
            # on its own profile input, and nothing found any other way.
            shape = shape_port_of(port)
            if shape in values:
                values[shape] = model.shape_of(u, name, region.name)
        for port, param in self.PARAM_INPUTS.items():
            values[port] = float(self._setting(param, 0.0) or 0.0)
        return values

    def _slice(self, y, base, width):
        return list(y[base:base + width]) if base is not None else []

    def shaped_inputs(self, model):
        """What the wrapped block takes as a shape, as catalog quantities.

        An input the block declares a profile port beside - the conduction
        bar's `q_in.profile` beside `q_in` - is one it can place cell by cell,
        which is the same test `_inputs` uses to hand it one.
        """
        for block, _base, _width in self._blocks.values():
            if block is None:
                return ()
            return tuple(quantity for port, quantity in self.INPUTS.items()
                         if quantity != "$watch"
                         and block.input_spec(shape_port_of(port)) is not None)
        return ()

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
                  scale=None, given=None):
    """Define one wrapped block, and hand the class back for registration."""
    return type("Wrapped_" + block.title().replace("_", ""), (BlockDomain,), {
        "ID": id, "CAPABILITY": capability, "METHOD": method,
        "BLOCK": block, "GROUP": group,
        "GIVEN": dict(given or {}), "FROM_CATALOGUE": True,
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
                  inputs={"in": "$watch"}, outputs={"over": "trip_state"},
                  given={"limit": "what it trips at"}),

    _block_domain("control_loop.pid", "control_loop", "pid", "pid", "pid",
                  provides=["control_signal"], requires=["temperature"],
                  publishes=["control_signal"],
                  inputs={"measurement": "$watch"},
                  param_inputs={"setpoint": "setpoint"},
                  outputs={"out": "control_signal"},
                  given={"setpoint": "what it holds its quantity at"}),

    _block_domain("control_loop.on_off", "control_loop", "on_off", "threshold",
                  "onoff", provides=["control_signal"],
                  requires=["temperature"], publishes=["control_signal"],
                  inputs={"in": "$watch"}, outputs={"over": "control_signal"},
                  given={"limit": "what it switches at"}),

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

def face_movement(geometry, delta_mean, alpha, face):
    """
    How far one face of a freely expanding body moves, in metres.

    Positive is outward - away from the centre for a curved body, along the
    thickness for a slab. `delta_mean` is how much hotter the body is than
    wherever it was measured, averaged over its own material.

    One function, two callers, on purpose. A gap needs this to know whether it
    has closed, and the mechanics needs it to report a displacement. Computing
    it twice would put two numbers for one movement in front of the user, and
    they would drift the first time either was touched.

    The elastic constants are absent, and that is the result rather than an
    approximation: for a solid cylinder in plane stress the `(1+nu)` from the
    strain and the `(1-nu)` from the free-surface condition cancel exactly,
    leaving `alpha * R * T_bar`. The same cancellation happens in the slab and
    the sphere. What is approximate is applying it to a body whose gradient is
    steep enough that `alpha` itself varies across it.
    """
    if not alpha or not delta_mean:
        return 0.0
    faces = geometry["faces"]
    if geometry["shape"] == "planar":
        # A slab has a thickness, not a radius. Its outer face moves away from
        # its inner one by the thickness change; nothing here says where the
        # slab sits, so nothing here may claim the inner face moved.
        if face == "inner":
            return 0.0
        return alpha * (faces[-1] - faces[0]) * delta_mean
    return alpha * (faces[0] if face == "inner" else faces[-1]) * delta_mean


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
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"conductivity": BODY, "specific_heat": BODY, "density": BODY,
             "expansion": REQUIRED_FROM_M0B}

    def reads(self, model):
        """The expansion only where a gap on a stacked body is closed by it."""
        table = dict(self.READS)
        if not any(isinstance(d, HeatStack1D) and float(d.p("gap_width", 0.0) or 0.0) > 0
                   for d in getattr(model, "domains", ())):
            del table["expansion"]
        return table
    CAPABILITY, METHOD = "heat", "stack_1d"
    BLOCK, GROUP = "thermal_bar", "temperature"
    PROVIDES = ("temperature",)
    # dose_rate for the same reason `heat.lumped` declares it: deposited dose
    # is a heating power, and a heat method that reads only `heat_source` turns
    # every irradiation into a body that never warms up. Declaring it is what
    # creates the port for it to arrive on. htc and coolant_temperature are
    # there for the same reason, and a face that is not cooled reads them and
    # ignores them.
    REQUIRES = ("heat_source", "dose_rate", "htc", "coolant_temperature")
    PUBLISHES = ("temperature_max", "temperature_back", "heat_flux",
                 "face_power", "gap_width", "gap_conductance", "gap_closed")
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

    def _face_condition(self, face):
        """What one end of the stack is doing: cooled, held, or nothing.

        Cooled wins, and a face that is both cooled and held is refused rather
        than resolved: those are two different boundary conditions on one
        surface, and picking either quietly would make the answer depend on
        which line of the settings happened to be read last.
        """
        stated = self._fixed_face(f"{face}_temperature")
        if self.cooled_face() == face:
            if stated:
                raise SystemError(
                    f"{self.ID}: the {face} face is both cooled by a stream "
                    f"and held at {face}_temperature. A surface has one "
                    f"boundary condition; clear the held temperature, or cool "
                    f"the other face.")
            return "convective"
        return "fixed" if stated else "insulated"

    def assumptions(self, model):
        said = []
        for region in self.regions(model):
            axis = getattr(model, "stack_directions", {}).get(region.name)
            if axis:
                along = getattr(self, "_along", {}).get(region.name)
                long = (f" It is the box's own {along[1]:.6g} m long on that "
                        f"axis, and its own cross-section across it."
                        if along else "")
                # A stated length or area wins, as it always did - and then
                # the sentence above is not true (fourth review, L1).
                stated = {knob: self._block_params()[knob]
                          for knob in ("length", "area")
                          if knob in self._block_params()}
                if along and stated:
                    long = (f" The box is {along[1]:.6g} m long on that axis; "
                            f"the profile is as stated instead - "
                            + " and ".join(
                                f"{knob} {stated[knob]}"
                                + (" m" if knob == "length" else " m2")
                                for knob in stated)
                            + " - and that is what heat is conducted through, "
                              "whatever the box measures.")
                said.append(
                    f"{region.name}'s profile runs along {axis}, from its "
                    f"{axis}- face (the front, its first cell) to its {axis}+ "
                    f"face (the back): nothing stated a direction, and that "
                    f"is the axis on which it touches the bodies beside it."
                    f"{long} "
                    f"Anything set on its front or back - a held face, a "
                    f"cooled one - is on those faces.")
        for region in self.regions(model):
            if not self._has_live_gap(model, region.name):
                continue
            if self._contact_on(model, region.name):
                # Something is solving what happens after they touch, and it
                # states its own limits. Repeating the pre-contact caveat here
                # would be telling the reader the opposite of what is true.
                continue
            said.append(
                f"The gap against {region.name} follows free thermal "
                f"expansion and conducts through the gas in it, with a "
                f"roughness floor below which it stops narrowing. That floor "
                f"prevents an unbounded conductance; it is not contact. Once "
                f"gap_closed reads 1 there is no contact pressure, no "
                f"solid-to-solid conduction and no change to the stress, so "
                f"anything past first touch is outside this.")
        return tuple(said)

    def _contact_on(self, model, region_name):
        """Whether anything is solving contact for a gap on this body."""
        for pair in getattr(model, "contact_models", {}):
            if region_name in pair:
                return True
        return False

    def cooled_face(self):
        """Which face a fluid is against: 'left', 'right' or None.

        Said rather than inferred. A face could be handed a film coefficient
        by something in the model at any point in a run, and a boundary
        condition that appeared and disappeared with a number would make one
        model two different problems depending on when it was asked.
        """
        stated = str(self.p("cooled_face", "none") or "none")
        if stated in ("none", ""):
            return None
        if stated == "front":
            return "left"
        if stated == "back":
            return "right"
        raise SystemError(
            f"{self.ID}: cooled_face must be 'none', 'front' or 'back', "
            f"not {stated!r}")

    def publishes(self, model, region):
        """The gap ports exist only where there is a gap to report.

        Declared conditionally rather than always, because a port that is
        declared and never written comes back as NaN - a silent zero that has
        learned to look like an error.
        """
        declared = tuple(self.PUBLISHES)
        if not self._has_live_gap(model, region.name):
            declared = tuple(q for q in declared
                             if q not in ("gap_width", "gap_conductance",
                                          "gap_closed"))
        return declared

    def _has_live_gap(self, model, region_name):
        """Whether some interface on this body states a width rather than a
        conductance. Cheap enough to ask before the run, and asked there."""
        if not getattr(model, "conduction", True):
            return False
        for name_a, name_b, area, _distance in getattr(model, "interfaces", ()):
            if area <= 0 or region_name not in (name_a, name_b):
                continue
            for name in (name_a, name_b):
                owner = model._owner.get(("temperature", name))
                if isinstance(owner, HeatStack1D) and                         float(owner.p("gap_width", 0.0) or 0.0) > 0:
                    return True
        return False

    def publish(self, model, t, y, u, out):
        super().publish(model, t, y, u, out)
        for region in self.regions(model):
            found = self.gap_at(model, y, region.name)
            if found is None:
                continue
            width, conductance = found
            out[port_name("gap_width", region.name)] = width
            out[port_name("gap_conductance", region.name)] = conductance
            # Whether the surfaces have met. Published rather than left to be
            # inferred from the width, because past this point the width stops
            # being a physical gap and becomes the roughness floor - and what
            # happens after two surfaces touch is contact mechanics, which
            # this does not solve.
            closed = False
            for name_a, name_b, area, _distance in model.interfaces:
                if area <= 0 or region.name not in (name_a, name_b):
                    continue
                free_gap = self.free_gap(model, y, name_a, name_b)
                if free_gap is not None:
                    free, floor = free_gap
                    closed = free <= max(floor, 0.0)
                    break
            out[port_name("gap_closed", region.name)] = float(closed)
            # Which is also exactly when a contact model, if there is one,
            # starts reporting a pressure: the two answers are the same event
            # rather than two thresholds that can drift apart.

    def net_power(self, model, y, u, region):
        """Everything crossing into this body right now, in watts.

        Its own block's terms, asked of the block rather than restated here:
        the cell heating it was handed, plus what each end face is exchanging
        with whatever is outside it. The interior conductances cancel pairwise
        by construction and are not part of a boundary balance. What crosses
        its contacts is, as the model conducts them (`contact_power`).
        """
        entry = self._blocks.get(region.name)
        if entry is None:
            return 0.0
        block, base, width = entry
        if base is None or not width:
            return 0.0
        cells = self._slice(y, base, width)
        values = self._inputs(model, u, region)
        power = math.fsum(block.heating(values))
        power += block._boundary_flux("left", cells[0], values["T_left"],
                                      values.get("h_left", 0.0))
        power += block._boundary_flux("right", cells[-1], values["T_right"],
                                      values.get("h_right", 0.0))
        return power + contact_power(model, y, region.name)

    def stored_energy(self, model, y, region):
        """How much heat this body holds above the temperature it started at.

        Cell by cell at each cell's own capacity, because that is what the
        body is: a pellet's outer shell holds hundreds of times the material
        of its centre, and a mean temperature times a total capacity is a
        different number from the sum of the cells.
        """
        entry = self._blocks.get(region.name)
        if entry is None:
            return None
        block, base, width = entry
        if base is None or not width:
            return None
        cells = self._slice(y, base, width)
        reader = model.material_reader(region.name)
        if reader is not None:
            return math.fsum(n * h
                for i, temperature in enumerate(cells)
                for n, h in zip(model.cell_moles(y, region.name, i),
                                reader.sensible_molar(model, region.name, i, temperature)))
        return math.fsum(
            integrate_capacity(lambda T, i=index: block.capacity_of(i, T),
                               region.temperature, value)
            for index, value in enumerate(cells))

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
        # A box whose contacts gave its profile a direction is as long as it
        # is along that direction, and as wide as it is across it. The
        # equivalent slab - volume over surface - is what a body with no
        # direction has; given one and still measured that way, study 11's
        # 2 x 2 x 1 cm cell stacked on z resisted heat four times too little,
        # and a plate touched edge-on ten thousand times (stage 6, third
        # review, K5). Length times area is the material's volume either way.
        along = getattr(self, "_along", {}).get(region.name)
        if along is not None and along[1] > 0:
            thickness = along[1]
            area = region.volume_m3() / thickness
        params = {"length": thickness, "area": max(area, 1e-9),
                  "k": max(region.conductivity(temperature), 1e-6),
                  "rho": max(region.density() * 1000.0, 1e-3),
                  "cp": max(region.heat_capacity(temperature)
                            / max(region.mass_kg(), 1e-12), 1.0),
                  "T0": temperature,
                  "left_bc": self._face_condition("left"),
                  "right_bc": self._face_condition("right"),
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
        conduct_contacts(self, model, y, dy)

    def jacobian_pattern(self, model):
        """
        Each cell against its neighbours, a contact against the cells either
        side of it, and every cell reading its inputs.

        Declines - making the model dense - wherever the structure depends on
        more than the stacks themselves. A gap whose width follows the metal
        reads both bodies' mean temperatures, so every cell of both moves the
        contact; a contact model decides for itself what it reads; geometry
        that moves can change which cells touch in the middle of a run, after
        the structure was written down; and a composition hook on the block
        reads an inventory this domain cannot see.
        """
        if getattr(model, "_moves", False) and model.conduction:
            return None
        rows, cols, inputs = [], [], set()
        for region in self.regions(model):
            entry = self._blocks.get(region.name)
            if entry is None:
                continue
            block, base, width = entry
            if base is None or not width:
                continue
            local = block.jacobian_pattern()
            if local is None:
                return None
            local_rows, local_cols = local
            rows.extend(base + i for i in local_rows)
            cols.extend(base + j for j in local_cols)
            # Heating reaches every cell and a cooled face reads the stream,
            # both through inputs, so every cell is listed as reading one.
            cells = range(base, base + width)
            inputs.update(cells)
            # A quantity the model itself solves for is read off the state
            # rather than off a port, and then it is a state this reads.
            for quantity in ("heat_source", "dose_rate", "htc",
                             "coolant_temperature"):
                slot = model.find(quantity, region.name)
                if slot is not None:
                    rows.extend(cells)
                    cols.extend([slot] * width)
        if model.conduction:
            for name_a, name_b, area, _distance in model.interfaces:
                if area <= 0:
                    continue
                if not self.carries(model, name_a, name_b):
                    continue
                owner_a = model._owner.get(("temperature", name_a))
                owner_b = model._owner.get(("temperature", name_b))
                if model.contact_between(name_a, name_b) is not None:
                    return None
                for name in (name_a, name_b):
                    owner = model._owner.get(("temperature", name))
                    if isinstance(owner, HeatStack1D) and \
                            float(owner.p("gap_width", 0.0) or 0.0) > 0:
                        return None
                touching = []
                for near, far, owner in ((name_a, name_b, owner_a),
                                         (name_b, name_a, owner_b)):
                    slots = self._contact_slots(model, near, far, owner)
                    if not slots:
                        break
                    touching.extend(slots)
                else:
                    for a in touching:
                        rows.extend([a] * len(touching))
                        cols.extend(touching)
        return {"pairs": (rows, cols), "inputs": inputs}

    def _contact_slots(self, model, near, far, owner):
        """The states one side of a contact reads, or nothing if it has none.

        The cell against the surface for a stack. For anything else, the whole
        of that body's temperature, because its side of the contact is looked
        up at whatever single temperature the body reduces to.
        """
        if isinstance(owner, HeatStack1D):
            face = model.face_of(near, far)
            entry = owner._blocks.get(near)
            if face is None or entry is None or entry[1] is None:
                return []
            return [entry[1] + face]
        span = model.span("temperature", near)
        if span is None:
            return []
        return list(range(span[0], span[0] + span[1]))

    carries = _conducts

    def contact_flow(self, model, y, name_a, name_b, area, distance):
        """(watts from a to b, (slot, capacity, fixed) of a, the same of b)
        for a contact this domain conducts, or None.

        Series resistance, written out rather than approximated: from the
        touching node to its own surface on each side, plus a gap between them
        if one was stated. A profile's side is the exact half-cell conductance
        the block already computes, so the resistance is the one the mesh
        actually has - not half a body, which is what a lumped contact must
        assume because a lumped body has no inside.

        Only one domain may add each contact or the heat crosses twice
        (`CoupledModel.contact_owner` says which).
        """
        if area <= 0:
            return None
        sides = []
        for near, far in ((name_a, name_b), (name_b, name_a)):
            owner = model._owner.get(("temperature", near))
            side = self._side(model, y, near, far, owner, area)
            if side is None:
                return None
            sides.append(side)
        (slot_a, res_a, cap_a, fixed_a), (slot_b, res_b, cap_b, fixed_b) = sides
        gap = self._gap_resistance(model, y, name_a, name_b, area)
        total = res_a + res_b + gap
        if total <= 0:
            return None
        flow = (y[slot_a] - y[slot_b]) / total
        return flow, (slot_a, cap_a, fixed_a), (slot_b, cap_b, fixed_b)

    def _gap_resistance(self, model, y, name_a, name_b, area):
        """K/W of an imperfect contact, from whichever side stated one.

        One interface has one conductance. If both bodies state one and they
        differ, that is two answers to a single physical question and there is
        no defensible way to pick - so it is refused rather than resolved by
        whichever happens to be larger.

        Two ways to state it. A fixed `gap_conductance` is a number somebody
        measured or assumed, and it does not change as the component heats. A
        `gap_width` is the cold gap, and then the conductance is computed from
        the gap the metal currently leaves - which is the point: a fuel pellet
        expands into its cladding, the gap narrows, the conductance rises, the
        pellet runs cooler, and it expands less. That loop is a real one and a
        fixed conductance cannot represent it in either direction.
        """
        live = self._live_gap(model, y, name_a, name_b)
        if live is not None:
            return 1.0 / (live[1] * area)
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

    def free_gap(self, model, y, name_a, name_b):
        """(the width free expansion leaves, the roughness floor), or None.

        The half of `_live_gap` that is about where the metal is rather than
        about what crosses it. Handed out because the contact mechanics needs
        exactly this number: how far past each other the two bodies would have
        grown is what sets the pressure, and computing it a second time inside
        the mechanics would be two answers to one question the first time
        either side's reference moved.
        """
        found = self._live_gap(model, y, name_a, name_b, wanted="free")
        return found

    def _live_gap(self, model, y, name_a, name_b, wanted="gap"):
        """
        (width in metres, W/m2/K) across a gap that follows the metal, or None
        if nobody stated a width.

        The gap closes by however much the body on the inside grew outward,
        and opens by however much the body on the outside grew away from it.
        Both movements are read from the same `face_movement` the mechanics
        reports a displacement with, so a narrowing gap and a growing pellet
        cannot disagree about the same expansion.

        Below `gap_min_width` the surfaces are touching and the width stops
        meaning anything: real surfaces are rough, and what conducts then is
        the contact between asperities rather than the gas between them. That
        floor is the roughness, and it is stated rather than zero because a
        zero-width gap has infinite conductance and no metal does.
        """
        widths, conductivities, floors = {}, {}, {}
        for name in (name_a, name_b):
            owner = model._owner.get(("temperature", name))
            if not isinstance(owner, HeatStack1D):
                continue
            width = float(owner.p("gap_width", 0.0) or 0.0)
            if width < 0:
                raise SystemError(f"{name}: a gap width cannot be negative")
            if width > 0:
                widths[name] = width
                conductivities[name] = float(
                    owner.p("gap_gas_conductivity", 0.0) or 0.0)
                floors[name] = float(owner.p("gap_min_width", 0.0) or 0.0)
        if not widths:
            return None
        if len(set(widths.values())) > 1:
            raise SystemError(
                f"Contact {name_a} / {name_b}: " +
                " and ".join(f"{n} says a {v:g} m gap" for n, v in widths.items())
                + ". One interface has one gap; state it on one side, or state "
                  "the same width on both.")
        for name in widths:
            if float(model._owner[("temperature", name)].p(
                    "gap_conductance", 0.0) or 0.0) > 0:
                raise SystemError(
                    f"{name} states both a gap width and a gap conductance. "
                    f"The width computes the conductance as the component "
                    f"heats, so stating both is two answers to one question - "
                    f"keep the width, or keep the conductance and accept that "
                    f"it will not change.")
        cold = next(iter(widths.values()))
        conductivity = max(conductivities.values())
        if conductivity <= 0 and not wanted:
            conductivity = 1.0          # the caller wants the width, not heat
        if conductivity <= 0 and wanted != "free":
            raise NeedsInput(
                f"Contact {name_a} / {name_b}: a gap width needs the "
                f"conductivity of whatever is in the gap. Helium is about "
                f"0.15 W/m/K at 500 K, air about 0.04; state "
                f"gap_gas_conductivity.")
        floor = max(floors.values())
        contact = model.contact_between(name_a, name_b)
        if floor <= 0 and contact is not None:
            floor = float(contact.p("roughness", 0.0) or 0.0)
        # Which body is inside decides the sign: the inner one closes the gap
        # by growing, the outer one opens it.
        # (`change` is filled in below and is the same for both callers.)
        change = 0.0
        for name, other in ((name_a, name_b), (name_b, name_a)):
            owner = model._owner.get(("temperature", name))
            if not isinstance(owner, HeatStack1D):
                continue
            face = model.face_of(name, other)
            if face is None:
                continue
            geometry = owner.stack_geometry(name)
            if geometry is None:
                continue
            outermost = len(geometry["centres"]) - 1
            side = "outer" if face == outermost else "inner"
            moved = owner.face_movement_of(model, y, name, side)
            # A body touching through its outer face is the inner one, and its
            # growth eats the gap; one touching through its inner face is the
            # outer one, and its growth makes room.
            change += moved if side == "inner" else -moved
        free = cold + change
        if wanted == "free":
            return free, floor
        # Past first touch the width is no longer a gap and what conducts is
        # no longer only the gas. Whether anything is solving for that is the
        # contact model's business, so it is asked rather than assumed.
        contact = model.contact_between(name_a, name_b)
        if contact is not None:
            return contact.gap(model, y, name_a, name_b, free, floor,
                               conductivity)
        width = max(free, floor if floor > 0 else 1e-9)
        return width, conductivity / width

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
        if stated in ("front", "back"):
            # A stated face must be where a radial contact lies (F-7 R-221):
            # stated against it, the heat would go in at the far side.
            face = 0 if stated == "front" else last
            found = self._radial_face(model, near, far, last)
            if found is not None and found[0] != face:
                cell, where = found
                right = "front" if cell == 0 else "back"
                raise SystemError(
                    f"Contact {near} / {far}: {far} meets {near} {where}, "
                    f"which is the {right} of {near}'s profile, and "
                    f"contact_face on {near}'s {self.ID} is stated "
                    f"{stated!r} - its other face, so that heat would go in at "
                    f"the far side of the body. State contact_face {right!r} "
                    f"on {near}, or leave it unstated.")
            return face
        if stated != "auto":
            raise SystemError(
                f"{self.ID} in {near}: contact_face must be 'auto', 'front' "
                f"or 'back', not {stated!r}")
        here, there = model.region(near), model.region(far)
        if here is None or there is None:
            return None
        mine, theirs = _region_shape(here), _region_shape(there)
        if mine[0] == "planar" and theirs[0] == "planar":
            return self._box_face(model, here, there, last)
        if mine[0] == "planar" or theirs[0] == "planar":
            return None
        (inner, outer), (other_in, other_out) = mine[1], theirs[1]
        if outer > 0 and abs(outer - other_in) <= 1e-9 * max(outer, 1.0):
            return last              # my outer surface is their inner one
        if inner > 0 and abs(inner - other_out) <= 1e-9 * max(inner, 1.0):
            return 0                 # my inner surface is their outer one
        return None

    def _radial_face(self, model, near, far, last):
        """(cell, words) where `far` meets `near` radially - (last, "at its
        outer side") or (0, "at its bore") - or None (F-7 R-221): R-203's
        shells radius to radius by the two bodies' radii, as the unstated
        face reads them; a CAD part by where OpenCASCADE's shared faces lie
        (`g4regions.radial_place`, R-220). The one check a stated face meets."""
        here, there = model.region(near), model.region(far)
        if here is None or there is None:
            return None
        mine, theirs = _region_shape(here), _region_shape(there)
        if mine[0] != "planar" and theirs[0] != "planar":
            (inner, outer), (other_in, other_out) = mine[1], theirs[1]
            if outer > 0 and abs(outer - other_in) <= 1e-9 * max(outer, 1.0):
                return last, f"at {near}'s outer side"
            if inner > 0 and abs(inner - other_out) <= 1e-9 * max(inner, 1.0):
                return 0, f"at {near}'s bore"
            return None
        by_name = {v.get("name"): v for v in getattr(model, "_contact_volumes", None) or ()}
        if near not in by_name or far not in by_name:
            return None
        place = g4regions.radial_place(by_name[near], by_name[far], by_name)
        if place == "outer":
            return last, f"at {near}'s outer side"
        if place == "bore":
            return 0, f"at {near}'s bore"
        return None

    def _contact_axis(self, model, region):
        """
        (axis, the box's length along it in metres) for a box that touches
        other boxes on exactly one axis; None for anything else.

        The one rule for a box's direction: `_box_face` answers which end a
        contact is on by it, and the block is built as long as the box is
        along it. Touched on two axes, or on none, there is no direction.
        """
        spec = getattr(model, "spec", None)
        if spec is None or not isinstance(getattr(region, "volume", None), dict):
            return None
        volumes = [other.volume for other in spec.region_list()
                   if isinstance(getattr(other, "volume", None), dict)]
        by_name = {volume.get("name"): volume for volume in volumes}
        axes = set()
        for other in volumes:
            if other is region.volume:
                continue
            found = g4regions.touching_faces(region.volume, other, by_name)
            if found is not None:
                axes.add(found[0][0])
        if len(axes) != 1:
            return None
        axis = axes.pop()
        low, high = g4regions._box_extent(region.volume, by_name)["xyz".index(axis)]
        return axis, high - low

    def _box_face(self, model, here, there, last):
        """
        Which end of a box's profile touches a neighbouring box, or None.

        A box's slab has no direction of its own, which is why this used to
        answer None for every box, and why a stack recommended between touching
        boxes was then refused for a contact face nothing stated (stage 5d's
        D3b). The geometry does say which faces touch (`g4regions.
        touching_faces`), and a contact gives the slab its direction: it runs
        along the axis the contact is on, from the body's minus face - the
        front, cell 0 - to its plus face. That holds only while every box this
        body touches is on that one axis; touched on two, a profile along one
        line cannot say where the other's heat comes in, and the answer is
        still None - refused, with `contact_face` the way to state it.
        """
        volumes = [region.volume for region in model.spec.region_list()
                   if isinstance(getattr(region, "volume", None), dict)]
        by_name = {volume.get("name"): volume for volume in volumes}
        found = g4regions.touching_faces(here.volume, there.volume, by_name)
        if found is None or self._contact_axis(model, here) is None:
            return None
        # Kept, to be said: a direction nobody stated is one the reader of the
        # answer has to be told, since `left_temperature`, a cooled face and
        # `temperature_back` all mean an end of it.
        directions = getattr(model, "stack_directions", None)
        if directions is None:
            directions = model.stack_directions = {}
        directions[here.name] = found[0][0]
        return 0 if found[0].endswith("-") else last

    def gap_at(self, model, y, region_name):
        """
        (width, conductance) of the gap this body sits against, or None.

        Reported rather than recomputed by whoever wants it: this is the same
        call the conduction makes, so the gap in the answer and the gap in the
        result are one number. Recomputing it outside would be two, and they
        would drift the first time the floor or the reference moved.
        """
        if not model.conduction:
            return None
        for name_a, name_b, area, _distance in model.interfaces:
            if area <= 0 or region_name not in (name_a, name_b):
                continue
            found = self._live_gap(model, y, name_a, name_b)
            if found is not None:
                return found
        return None

    def add_cell_heat(self, model, y, dy, region_name, powers):
        """Watts released in each cell, into that cell's own temperature.

        The supported way for another domain to heat one cell rather than the
        body. It has to go through whoever owns the profile, because only that
        domain knows where this body's temperatures sit in the state vector
        and what each cell's heat capacity currently is - a caller working
        that out from the block's internals is right until the next time the
        layout changes, and then it is heating whatever now lives at those
        offsets.

        A scalar `heat_source` is the alternative and it is a different
        statement: that is spread through the body by volume, which for a
        reaction running a hundred times faster in the middle than at the rim
        would put most of the heat where it was not released.
        """
        entry = self._blocks.get(region_name)
        if entry is None:
            return False
        block, base, width = entry
        for index in range(min(width, len(powers))):
            power = powers[index]
            if power == 0.0:
                continue
            capacity = block.capacity_of(index, y[base + index])
            if capacity > 0:
                dy[base + index] += power / capacity
        return True

    def cell_axis(self, region_name):
        """Which direction this body's cells run along, from its own shape."""
        entry = self._blocks.get(region_name)
        return entry[0].axis() if entry else "depth"

    def stack_geometry(self, region_name):
        """Where this body's cells are, in metres, or None if it has none."""
        entry = self._blocks.get(region_name)
        return entry[0].cell_geometry() if entry else None

    def mean_temperature(self, y, region_name):
        """This body's temperature averaged over its own material."""
        entry = self._blocks.get(region_name)
        geometry = self.stack_geometry(region_name)
        if entry is None or geometry is None:
            return None
        _block, base, width = entry
        volumes = geometry["volumes"]
        total = math.fsum(volumes)
        if total <= 0:
            return None
        return math.fsum(y[base + i] * volumes[i]
                         for i in range(width)) / total

    def face_movement_of(self, model, y, region_name, face):
        """
        How far one of this body's faces has moved since the gap was measured.

        The reference is `gap_reference_temperature` rather than the stress-free
        temperature: a gap is a dimension somebody measured at assembly, and
        what matters to it is how much the metal has grown since then. That is
        a different question from how much stress the same growth causes, and
        conflating them would make a gap depend on a mechanics setting it has
        nothing to do with.
        """
        geometry = self.stack_geometry(region_name)
        mean = self.mean_temperature(y, region_name)
        if geometry is None or mean is None:
            return 0.0
        region = model.region(region_name)
        if region is None:
            return 0.0
        reference = self.p("gap_reference_temperature", None)
        reference = float(reference) if reference is not None \
            else float(region.temperature)
        alpha = float(self.p("expansion",
                             self.material(region, "expansion", mean)))
        return face_movement(geometry, mean - reference, alpha, face)

    def cell_measures(self, region_name):
        """How much body each cell of this profile is, in cubic metres."""
        entry = self._blocks.get(region_name)
        return list(entry[0]._volumes) if entry else None

    def stack_of(self, region_name):
        """The finite-element backend's stack this body is solved on, or None.

        Handed out so that whatever else moves through the same cells - matter,
        a current - is assembled on the one mesh the temperature is, rather
        than on a second description of it.
        """
        entry = self._blocks.get(region_name)
        return getattr(entry[0], "_stack", None) if entry else None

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
        for knob in ("gap_conductance", "gap_width", "gap_gas_conductivity",
                     "gap_min_width", "gap_reference_temperature",
                     "cooled_face"):
            params.pop(knob, None)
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
        # Before any block is made: which boxes have a direction, and how long
        # each is along it.
        self._along = {}
        for region in self.regions(model):
            found = self._contact_axis(model, region)
            if found is not None:
                self._along[region.name] = found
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
        # A cooled face is last, because on it the stated temperature is not a
        # fallback: there is no number to fall back to, and a face held at one
        # temperature while a stream at another flows over it is two boundary
        # conditions on one surface. The film coefficient comes the same way,
        # because a correlation that depends on the flow cannot be a setting.
        face = self.cooled_face()
        if face is not None:
            values[f"T_{face}"] = model.input(u, "coolant_temperature",
                                              region.name)
            values[f"h_{face}"] = model.input(u, "htc", region.name)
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


class ConvectionWallFilm(Domain):
    """
    A stream taking heat off a wall, with both sides of the interface agreeing.

    The existing `correlation` method computes a film coefficient and subtracts
    the heat it implies from the body's `heat_source`. Two things are wrong
    with that as soon as the wall is solved as a profile. The temperature it
    uses is the body's *reduction* - its mean - and a coolant does not touch a
    body's mean, it touches its surface, which on a heated wall is the coldest
    part of it. And the heat comes off by volume, so a wall cooled on one face
    loses heat evenly through its thickness, which is the one thing convection
    does not do.

    This drives the wall's convective face instead. It computes the film
    coefficient, works out what the stream does, and hands that face a fluid
    temperature and a coefficient; the wall's own boundary term then takes the
    heat off at the surface, where it belongs.

    **Three temperatures, and they are not the same one.** `T_node` is the
    outermost cell's centre, which is where the wall's state actually lives.
    The surface is colder than that by the half-cell conduction drop. And the
    fluid is colder again by the film drop. So the resistance between the wall
    and the stream is the two in series,

        R = 1/(h*A) + R_half

    and both sides of the interface have to be using it, or agreement between
    them is a coincidence rather than a balance.

    **The balance is an identity, not a check that happens to pass.** A stream
    that warms as it passes is at neither its inlet nor its outlet temperature,
    so using either at the wall puts the interface power out by roughly the
    amount the fluid rose. What is used instead is the temperature that makes
    the two sides equal by construction:

        NTU = 1 / (R*m_dot*cp)             how much wall the stream sees
        eps = 1 - exp(-NTU)                how far it gets towards the wall
        q   = m_dot*cp*eps*(T_node - T_in) what the stream actually picks up
        T_f = T_node - q*R                 what the wall exchanges against

    Substituting the last into `(T_node - T_f)/R` gives back `q` exactly. `T_f`
    is the log-mean temperature difference written the other way round, and
    the identity is why `interface_balance` is reported as a residual rather
    than checked against a tolerance: it should be zero to rounding, and if it
    ever is not, something has changed that should not have.

    With no flow at all the stream cannot carry anything away, so it sits at
    the wall and the interface passes no power. That is the correct limit and
    it is worth stating, because the naive form - `h*A*(T_s - T_in)` with a
    stationary fluid - goes on removing heat forever from a stream that is not
    going anywhere.

    Not trustworthy where: the stream boils (use `two_phase` for the crisis),
    the flow reverses, the film coefficient depends on the wall temperature
    strongly enough to need solving for rather than evaluating, or the channel
    is long enough that the fluid property changes along it matter.
    """

    ID = "convection.wall_film"
    CAPABILITY, METHOD = "convection", "wall_film"
    PROVIDES = ("htc", "coolant_temperature")
    REQUIRES = ("temperature", "mass_flow")
    PUBLISHES = ("htc", "coolant_temperature", "coolant_outlet",
                 "interface_power", "interface_balance", "wall_surface")
    # Every one of these follows from the wall temperature and the flow, both
    # of which arrive from outside this domain.
    FEEDTHROUGH = ("htc", "coolant_temperature", "coolant_outlet",
                   "interface_power", "interface_balance", "wall_surface")

    def check(self, model):
        """The wall has to have a face for this to be against, of one size."""
        for region in self.regions(model):
            owner = model._owner.get(("temperature", region.name))
            face = getattr(owner, "cooled_face", lambda: None)()
            if face is None and hasattr(owner, "stack_geometry"):
                raise NeedsInput(
                    f"{self.ID} in {region.name}: {region.name} is solved as a "
                    f"profile, so a stream flowing over it has to be told "
                    f"which face it flows over. Set cooled_face on that "
                    f"body's heat method to 'front' or 'back'.",
                    region=region.name)
            stated = float(self.p("area", 0.0) or 0.0)
            if face is None or stated <= 0:
                continue
            block = owner._blocks[region.name][0]
            actual = block.surface_area(face)
            if abs(stated - actual) > 1e-9 * max(actual, 1.0):
                raise SystemError(
                    f"{self.ID} in {region.name}: the stream says it wets "
                    f"{stated:g} m2 and the face it flows over is {actual:g} "
                    f"m2. The wall's boundary term can only exchange over the "
                    f"whole face, so a different area would have the stream "
                    f"gaining one power while the wall lost another - and the "
                    f"two would not be the same number. Leave the area unset "
                    f"to use the face, or resize the body. Partial wetting is "
                    f"not modelled.")

    def jacobian_pattern(self, model):
        """
        What the stream reads, since it moves no derivative of its own.

        Its film coefficient and fluid temperature reach the wall as sources,
        and they are computed from the cell against the wetted face - or from
        the whole body, if the body has no cells and its single temperature is
        a reduction of all of them. A flow the model solves for is read off the
        state as well.
        """
        sources = set()
        for region in self.regions(model):
            name = region.name
            owner = model._owner.get(("temperature", name))
            entry = None
            if hasattr(owner, "stack_geometry"):
                entry = owner._blocks.get(name)
            face = owner.cooled_face() if entry is not None else None
            if entry is not None and face is not None and entry[1] is not None:
                _block, base, width = entry
                sources.add(base + (0 if face == "left" else width - 1))
            else:
                span = model.span("temperature", name)
                if span is not None:
                    sources.update(range(span[0], span[0] + span[1]))
            slot = model.find("mass_flow", name)
            if slot is not None:
                sources.add(slot)
        return {"sources": sources}

    # -- the wall's own surface ---------------------------------------------
    def _surface(self, model, y, region):
        """
        (node temperature, wetted area, K/W from that node to the surface).

        The node rather than the surface, with the resistance between them
        alongside, because that is what the wall's own boundary term uses: an
        outermost cell centre is not a surface, and the heat conducts across
        the half cell before the film gets it. Both sides of an interface have
        to be talking about the same two points, or agreement between them is
        a coincidence rather than a balance.
        """
        name = region.name
        owner = model._owner.get(("temperature", name))
        geometry = getattr(owner, "stack_geometry", lambda _n: None)(name)
        area = float(self.p("area", 0.0) or 0.0)
        if geometry is not None:
            entry = owner._blocks.get(name)
            face = owner.cooled_face()
            if entry is not None and face is not None:
                block, base, width = entry
                index = 0 if face == "left" else width - 1
                node = y[base + index]
                if area <= 0:
                    area = block.surface_area(face)
                return node, area, block.face_resistance(face, node)
        # A lumped body has no surface distinct from itself, and saying so is
        # better than pretending its mean is one. The half-cell comes back as
        # None rather than zero, which is how the caller tells the two kinds
        # of body apart.
        if area <= 0:
            area = outer_area(region)
        return model.at_temperature(y, name), area, None

    def _film(self, model, t, y, u, region, surface, flow):
        """W/m2/K at the wall. A stated value wins; otherwise Dittus-Boelter.

        The correlation is the textbook one for fully developed turbulent flow
        in a smooth tube, `Nu = 0.023 Re^0.8 Pr^0.4`, which needs a hydraulic
        diameter and the fluid's own properties. Below Re = 2300 it is not
        turbulent and the correlation does not apply, so the laminar value
        `Nu = 4.36` is used instead - constant heat flux, round tube - and the
        transition between them is a step, because the real one is a range
        this does not resolve.
        """
        stated = float(self.p("h", 0.0) or 0.0)
        if stated > 0:
            return stated
        diameter = float(self.p("hydraulic_diameter", 0.0) or 0.0)
        conductivity = float(self.p("fluid_conductivity", 0.0) or 0.0)
        if diameter <= 0 or conductivity <= 0:
            raise NeedsInput(
                f"{self.ID} in {region.name}: with no stated film coefficient "
                f"this needs a hydraulic diameter and the fluid's "
                f"conductivity to work one out. State h, or state both.",
                region=region.name)
        viscosity = float(self.p("viscosity", 0.0) or 0.0)
        cp = float(self.p("cp", 4182.0) or 4182.0)
        section = float(self.p("flow_area", 0.0) or 0.0)
        if viscosity <= 0 or section <= 0:
            raise NeedsInput(
                f"{self.ID} in {region.name}: the correlation needs the "
                f"fluid's viscosity and the channel's flow area to know "
                f"whether the flow is turbulent at all.", region=region.name)
        reynolds = abs(flow) * diameter / (section * viscosity)
        prandtl = cp * viscosity / conductivity
        if reynolds >= 2300.0:
            nusselt = 0.023 * reynolds ** 0.8 * prandtl ** 0.4
        else:
            nusselt = 4.36
        return nusselt * conductivity / diameter

    def _state(self, model, t, y, u, region):
        """Everything about this interface, computed once and used by all."""
        node, area, half_cell = self._surface(model, y, region)
        # A supplied flow wins, zero included: a pump that has stopped is not
        # the same as no pump being connected, and falling back to a stated
        # default on a live zero leaves forced cooling running through a trip.
        if model.supplies("mass_flow", region.name):
            flow = model.input(u, "mass_flow", region.name)
        else:
            flow = float(self.p("mass_flow", 0.0) or 0.0)
        if flow < 0:
            raise SystemError(
                f"{self.ID} in {region.name}: the flow is {flow:g} kg/s. "
                f"Reverse flow is outside this model - the stream is taken to "
                f"enter at T_in and warm along the wall, which a backwards "
                f"stream does not do. Substituting the forward value would "
                f"hide the case rather than solve it.")
        cp = float(self.p("cp", 4182.0) or 4182.0)
        inlet = float(self.p("T_in", 293.15))
        film = self._film(model, t, y, u, region, node, flow)
        # Film and half-cell in series, which is the resistance the wall's own
        # boundary term uses. The film alone here against the series there
        # would leave the two sides solving different problems and calling the
        # difference a coupling.
        resistance = 0.0 if half_cell is None else half_cell
        resistance += (1.0 / (film * area) if film > 0 and area > 0
                       else float("inf"))
        found = {"node": node, "area": area, "htc": film, "flow": flow,
                 "cp": cp, "inlet": inlet, "resistance": resistance,
                 "surface": node, "lumped": half_cell is None}
        if flow <= 0 or cp <= 0 or not math.isfinite(resistance) \
                or resistance <= 0:
            # Nothing is flowing, so nothing is carried away. The stream sits
            # at the wall and the interface passes no power - the right limit,
            # and not what h*A*(T_node - T_in) would say about a fluid that is
            # not going anywhere.
            found.update(fluid=node, outlet=inlet, power=0.0)
            return found
        ntu = 1.0 / (resistance * flow * cp)
        effectiveness = 1.0 - math.exp(-ntu)
        power = flow * cp * effectiveness * (node - inlet)
        found.update(
            # The temperature that makes (T_node - T_f)/R equal the power the
            # stream really picked up. See the class docstring.
            fluid=node - power * resistance,
            outlet=inlet + effectiveness * (node - inlet),
            power=power,
            # The wall's own surface, which is neither the node nor the fluid.
            surface=node - power * (half_cell or 0.0))
        return found

    # -- what the rest of the model reads ------------------------------------
    def sources(self, model, t, y, u):
        for region in self.regions(model):
            found = self._state(model, t, y, u, region)
            model.contribute("htc", region.name, found["htc"])
            model.contribute("coolant_temperature", region.name,
                             found["fluid"])
            if found["lumped"]:
                # A stack takes the heat off through its own convective face,
                # which is where convection happens. A lumped body has no
                # face, so the only way to make it lose what the stream gains
                # is a negative heat source - and without this it lost
                # nothing at all while the stream went on reporting a gain.
                model.contribute("heat_source", region.name, -found["power"])

    def _wall_loss(self, model, y, region, found):
        """What the wall really loses, asked of the wall rather than assumed.

        The whole point of a balance is that it is measured on both
        participants. Reconstructing the wall side from the stream's own
        resistance would agree with the stream by construction and would have
        agreed just as well while the two were exchanging over different
        areas.
        """
        if found["lumped"]:
            # It is the contributed source, which is this same number - so the
            # honest thing is to say so rather than to dress it up as an
            # independent measurement.
            return found["power"]
        owner = model._owner.get(("temperature", region.name))
        entry = owner._blocks.get(region.name)
        face = owner.cooled_face()
        if entry is None or face is None:
            return found["power"]
        block, base, width = entry
        index = 0 if face == "left" else width - 1
        return -block._boundary_flux(face, y[base + index], found["fluid"],
                                     found["htc"])

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            found = self._state(model, t, y, u, region)
            name = region.name
            out[port_name("htc", name)] = found["htc"]
            out[port_name("coolant_temperature", name)] = found["fluid"]
            out[port_name("coolant_outlet", name)] = found["outlet"]
            out[port_name("interface_power", name)] = found["power"]
            # The wetted surface, which is not the outermost cell's centre and
            # not the fluid. Published because otherwise the nearest number to
            # hand is `temperature_back`, and reading a cell centre as a
            # surface is out by the half-cell drop - 13 K on this plate, and
            # it looks exactly like an answer.
            out[port_name("wall_surface", name)] = found["surface"]
            # Both sides of the interface, differenced. The wall loses
            # h*A*(T_s - T_f); the stream gains m_dot*cp*(T_out - T_in). They
            # are the same number by construction, and this is what says so
            # rather than leaving it to be believed.
            wall = self._wall_loss(model, y, region, found)
            stream = found["flow"] * found["cp"] * \
                (found["outlet"] - found["inlet"])
            scale = max(abs(wall), abs(stream), 1.0)
            out[port_name("interface_balance", name)] = (wall - stream) / scale


DOMAINS[HeatStack1D.ID] = HeatStack1D
DOMAINS[SpeciesProfile1D.ID] = SpeciesProfile1D
DOMAINS[ConvectionWallFilm.ID] = ConvectionWallFilm


# ---------------------------------------------------------------------------
# Motion
#
# A body's position was already a formula - g4motion parses it, the preview
# scrubs it, and `body_position` evaluates it every substep. What was missing
# was any of that being reachable from a study, and one piece of physics: a
# drive can only move so fast, and `rate_limit` was stored and never applied.
# ---------------------------------------------------------------------------

class ConservationLedger(Domain):
    """
    What every accepted step did with the energy and the matter it was given.

    A model can be converged to six figures and still be wrong about where the
    heat went, and nothing in the answer says so. Every other check in this app
    is local: an interface reports what its two sides disagree by, a stack
    conserves energy across its own faces, a reaction network balances its own
    stoichiometry. Each of those is an identity of one piece. None of them says
    whether the *run* accounted for everything, because that is a statement
    about the integration - about steps that were rejected and retried, sweeps
    that were rewound, a restart that had to put the state back - and no single
    domain can see it.

    So this owns state of its own and integrates the boundary alongside the
    physics:

        `E_in`   the net power crossing into each body, integrated by the same
                 solver, over the same accepted steps, with the same rejections
                 and rewinds as everything else

    and then, at every reported instant, compares that against what the body is
    actually *holding*, computed from the state:

        energy_balance = (stored(y) - stored(y0) - E_in) / scale

    The important word is `stored(y)`. Computing the left-hand side from the
    derivative instead would make this an identity - `sum(C dT/dt)` is exactly
    what the heat block divides by to get that derivative - and it would report
    zero however badly the run integrated. Read off the state, it is a genuine
    measurement of the accounting, and it is the one that catches an integrator
    taking a step it should not have.

    The species half is the same idea on a quantity that cannot be created at
    all. Reactions move atoms between molecules and never make them: for each
    chemical element, the total number of atoms in a closed body is invariant
    whatever the network does. So `species_balance` is the worst element's
    drift from where it started, relative to how much of it there is - and
    because the invariant holds exactly rather than approximately, any drift at
    all is the integrator, the positivity handling, or a stoichiometry that
    does not balance.

    Not trustworthy where: a body exchanges species across its surfaces without
    the transport method saying so. A stated-concentration surface passes
    material this has no term for, and reporting the resulting drift as a
    conservation failure would be raising an alarm about the model doing what
    it was told. `species_balance` is published only where the atoms can be
    counted and nothing is opening a surface; elsewhere it is absent, and
    `assumptions` says which case a body is in rather than leaving a reader to
    infer it from a missing signal.
    """

    ID = "conservation.ledger"
    CAPABILITY, METHOD = "conservation", "ledger"
    PROVIDES = ("energy_balance",)
    REQUIRES = ("temperature", "heat_source", "dose_rate")
    PUBLISHES = ("energy_balance", "species_balance", "energy_in")
    # Claimed late, so every other domain has taken its state and this can ask
    # which of them owns the heat before deciding what it is able to account
    # for. A ledger that guessed would account for the wrong thing.
    LATE = True

    def claim_late(self, model):
        for region in self.regions(model):
            if self._heat(model, region.name) is None:
                continue
            model.claim(self, "energy_in", region.name, ["E_in"], [0.0])

    def check(self, model):
        for region in self.regions(model):
            if self._heat(model, region.name) is None:
                raise Unfit(
                    f"{self.ID} in {region.name}: a ledger accounts for what "
                    f"crossed a body's boundary against what it stored, and "
                    f"{region.name} has no heat method to have stored anything. "
                    f"Give it one, or leave the ledger off this body.",
                    region=region.name)

    def assumptions(self, model):
        said = []
        for region in self.regions(model):
            if self._elements(model, region.name) is not None:
                said.append(
                    f"{region.name} reports a conservation residual for its "
                    f"energy and for every chemical element in it. Both are "
                    f"measured against the state rather than against the "
                    f"derivative, so they say what the run actually did rather "
                    f"than repeating an identity that would read zero either "
                    f"way.")
            else:
                said.append(
                    f"{region.name} reports an energy conservation residual "
                    f"but no residual on its atoms, because "
                    + self._why_no_atoms(model, region.name))
        return said

    def _why_no_atoms(self, model, name):
        """Which of the three reasons applies here, rather than all of them.

        The ledger knows exactly why it declined; offering a reader "either
        this or that or the other" when the answer is on hand is how a caveat
        becomes something nobody reads.
        """
        if model.find("moles", name) is None:
            return ("nothing in it evolves - it holds no inventory for a "
                    "reaction to move around")
        broken = self.unbalanced_reactions(model)
        if broken:
            return ("; ".join(broken) + ". An element balance would be "
                    "measuring the network as written rather than the run "
                    "that integrated it")
        for domain in model.domains:
            asked = getattr(domain, "opens_surfaces", None)
            if asked is None:
                continue
            for region in domain.regions(model):
                if region.name == name and asked(model, region):
                    return (f"one of its surfaces is open - {domain.ID} lets "
                            f"material cross it, and this ledger has no term "
                            f"for what leaves")
        return "its atoms cannot be counted"

    # -- who owns what -------------------------------------------------------
    def _heat(self, model, name):
        """The domain solving this body's temperature, if it can be asked."""
        owner = model._owner.get(("temperature", name))
        return owner if hasattr(owner, "stored_energy") else None

    def _atoms(self, model):
        """Atoms per element for each species, or None if any cannot be named."""
        if not model.species:
            return None
        # Imported here rather than at the top: this module is what the
        # molecule table is built on top of in the other direction, and the
        # only thing wanted from it is a name lookup for species a mixture did
        # not already carry.
        import g4molecule
        known = dict(getattr(model.spec, "molecules", {}) or {})
        for region in model.regions:
            for item in region.mixture.molecules():
                known.setdefault(getattr(item, "name", ""), item)
        counts = []
        for species in model.species:
            molecule = known.get(species)
            if molecule is None:
                # Narrow on purpose. A bare `except` here once turned a
                # NameError on the import above into "this species has no
                # elements", which reads as a statement about the chemistry
                # and was a statement about this file.
                try:
                    molecule = g4molecule.lookup(species)
                except (ValueError, KeyError):
                    return None      # a species nobody can name the atoms of
            elements = getattr(molecule, "elements", None)
            if not elements:
                return None
            counts.append({str(element): float(number)
                           for element, number in dict(elements).items()})
        return counts

    def unbalanced_reactions(self, model):
        """Reactions that create or destroy atoms, as complaints in words.

        A conservation residual on the elements is only worth reporting where
        the invariant holds by construction. Where the *network itself* does
        not balance - an abstract product standing in for a real one, which is
        an entirely reasonable thing to write - the residual would be measuring
        the reaction as typed rather than the run that integrated it, and those
        are two different findings that must not arrive as one number.

        So this separates them, once, at compile time: a network that does not
        balance is named here and the species half is declined, while the
        energy half carries on. It is also a useful thing to be told on its
        own - `Ethanol -> P` is fine as a stand-in and is not fine as
        chemistry.
        """
        counts = self._atoms(model)
        if counts is None:
            return ["the species in this body cannot all be resolved to "
                    "elements, so their atoms cannot be counted"]
        complaints = []
        for index, (_orders, delta) in enumerate(model.stoichiometry()):
            totals = {}
            for species, number in delta:
                for element, per in counts[species].items():
                    totals[element] = totals.get(element, 0.0) + number * per
            broken = {e: v for e, v in totals.items() if abs(v) > 1e-9}
            if not broken:
                continue
            written = getattr(model.reactions[index], "text", None) or                 f"reaction {index + 1}"
            complaints.append(
                f"{written} does not balance: " + ", ".join(
                    f"{element} by {value:+g} per event"
                    for element, value in sorted(broken.items())))
        return complaints

    def _elements(self, model, name):
        """Atoms per element for each species, or None if this cannot be checked.

        `None` rather than an empty answer for a body whose surfaces are open:
        material really does cross them, this has no term for it, and reporting
        the resulting drift as a conservation failure would be an alarm about
        the model doing what it was told.
        """
        if model.find("moles", name) is None:
            return None
        if self.unbalanced_reactions(model):
            return None
        for domain in model.domains:
            asked = getattr(domain, "opens_surfaces", None)
            if asked is None:
                continue
            for region in domain.regions(model):
                if region.name == name and asked(model, region):
                    return None
        return self._atoms(model)

    def _element_totals(self, model, state, name, counts):
        """Moles of each element in this body, whatever shape its inventory has."""
        amounts = model.body_moles(state, name)
        totals = {}
        for index, per_element in enumerate(counts):
            amount = float(amounts[index])
            for element, number in per_element.items():
                totals[element] = totals.get(element, 0.0) + amount * number
        return totals

    # -- the accounting ------------------------------------------------------
    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("energy_in", region.name)
            owner = self._heat(model, region.name)
            if slot is None or owner is None:
                continue
            dy[slot] += owner.net_power(model, y, u, region)
            dy[slot] += self._released(model, y, u, region)

    def _released(self, model, y, u, region):
        """Power put into this body by something other than its boundary.

        Reaction heat goes in cell by cell, straight into the temperature
        derivative, rather than arriving on the `heat_source` port the heat
        method reads - so a ledger summing only the boundary would report a
        reacting body as having made energy from nowhere. Every domain that
        heats a body this way answers `released_power`; anything that does not
        is not heating it, and asking costs nothing.
        """
        total = 0.0
        for domain in model.domains:
            asked = getattr(domain, "conserved_power", None) or getattr(domain, "released_power", None)
            if asked is None or domain is self:
                continue
            if region.name not in {r.name for r in domain.regions(model)}:
                continue
            total += float(asked(model, y, u, region))
        return total

    def publish(self, model, t, y, u, out):
        start = model.initial_state()
        for region in self.regions(model):
            name = region.name
            owner = self._heat(model, name)
            slot = model.find("energy_in", name)
            if owner is None or slot is None:
                continue
            crossed = float(y[slot])
            out[port_name("energy_in", name)] = crossed
            stored = owner.stored_energy(model, y, region)
            if stored is None:
                continue
            was = owner.stored_energy(model, start, region) or 0.0
            # Relative to whichever is larger of what crossed and what is held,
            # and never to zero: a body that has neither gained nor stored
            # anything has a residual of zero over a scale of zero, and
            # dividing those turns rounding into a percentage.
            scale = max(abs(crossed), abs(stored - was), 1e-30)
            out[port_name("energy_balance", name)] = (
                (stored - was - crossed) / scale)

            counts = self._elements(model, name)
            if counts is None:
                continue
            now = self._element_totals(model, y, name, counts)
            before = self._element_totals(model, start, name, counts)
            worst = 0.0
            for element, amount in now.items():
                had = before.get(element, 0.0)
                if abs(had) < 1e-30:
                    continue
                worst = max(worst, abs(amount - had) / abs(had))
            out[port_name("species_balance", name)] = worst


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


for _cls in (ConservationLedger, MotionScheduled, MotionFeedback,
             MotionRateLimited):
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

EXTENSIONS = ("g4mech", "g4matter", "g4flow", "g4elec", "g4life", "g4nuc", "g4fmu")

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
        # (a, b) -> whatever is solving for what happens after they touch.
        # Empty means nothing is, and a closed gap stops at its roughness
        # floor with no pressure behind it.
        self.contact_models = {}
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
        # Bodies whose inventory is held cell by cell. Filled in by
        # `configure`; empty means every body has one composition.
        self._cell_moles_regions = set()
        self._layout = {}          # (group, region) -> base index
        self._widths = {}          # (group, region) -> how many slots
        self._owner = {}           # (group, region) -> domain
        # region -> how a profile is reduced when something asks this body for
        # one temperature. Set by whoever owns the profile, from a parameter
        # the user can see, rather than fixed here.
        self.temperature_reduction = {}
        self._names = []
        self._initial = []
        self._prepared = False

    # -- preparation ---------------------------------------------------------
    def configure(self):
        spec = self.spec
        self._prepared = False
        self._shaped = None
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
        self.contact_models = {}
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
        # Which bodies hold their inventory cell by cell. Known before
        # anything claims, so the body-wide inventory can leave them alone
        # without depending on which order the domains happen to sit in.
        self._cell_moles_regions = {
            region.name for domain in self.domains
            if isinstance(domain, SpeciesCells)
            for region in domain.regions(self)}

        if "moles" in touched and "moles" not in owned:
            self.domains.insert(0, SpeciesInventory())

        # Domains that read dy go last. See Domain.LATE.
        self.domains.sort(key=lambda d: 1 if getattr(d, "LATE", False) else 0)

        if "moles" in touched and self._cell_moles_regions and not any(
                isinstance(d, SpeciesInventory) for d in self.domains):
            # Some bodies hold an inventory per cell; the rest still hold
            # matter and species can still reach it. This one goes on the end
            # so it claims after everything, taking only what is left.
            self.domains.append(SpeciesInventory())

        self._layout, self._owner, self._names, self._initial = {}, {}, [], []
        # A refusal from here on says whose it is on the error itself
        # (`_said_by`), and its kind says what it is: the resolver goes back
        # on a method of its own choosing that cannot mean anything in a body
        # (`Unfit`), in whichever step that is found, and never on an input
        # nobody gave (`NeedsInput`) - roadmap stage 6b.
        for domain in self.domains:
            with _said_by(domain):
                domain.claim(self)
        # Then whatever needed one of those meshes to exist first.
        for domain in self.domains:
            with _said_by(domain):
                domain.claim_late(self)
        # After every claim, so a domain can ask what another one owns.
        self._check_cell_inventories()
        for domain in self.domains:
            with _said_by(domain):
                domain.check(self)
        # What each method needs of a body's material, after every method's
        # own check, so a method that cannot mean anything in a body is said
        # to first and the resolver's go-back is unchanged (stage 7b, M0c (B)).
        for domain in self.domains:
            with _said_by(domain):
                domain.check_reads(self)
        self._check_stack_contacts()
        self._check_stated_interfaces()
        self._check_mesh_contacts()
        self._check_unmeasured_contacts()
        self._source_domains = self._order_sources()
        self._prepared = True

    def finish(self, ctx):
        """Each domain told the run is over, so one holding a process (a network FMU's worker) lets it go."""
        for domain in self.domains:
            done = getattr(domain, "finish", None)
            if done is not None:
                done(ctx)

    def withheld_signals(self):
        """{signal: why} for each number a method names but does not write
        in a body, in the run's account (`Result.withheld`; stage 7b, M0c)."""
        out = {}
        for domain in self.domains:
            say = getattr(domain, "withheld_signal", None)
            if say is None:
                continue
            for region in domain.regions(self):
                # What it publishes, and the state it claims (a dpa withheld
                # on a liquid, stage 7b, M0b).
                for quantity in tuple(domain.PUBLISHES) + tuple(domain.PROVIDES):
                    words = say(self, region, quantity)
                    if words:
                        out[f"{self.name}.{port_name(quantity, region.name)}"] = words
        return out

    def contact_between(self, name_a, name_b):
        """Whatever is solving contact for this pair, in either order."""
        models = getattr(self, "contact_models", None) or {}
        return models.get((name_a, name_b)) or models.get((name_b, name_a))

    def contact_owner(self, name_a, name_b):
        """The one domain that conducts the contact of these two, or None.

        A profile knows which of its faces touches, so a stack conducts where
        either body is one's: the first-named body's, else the second's. Where
        neither is, the first-named body's lumped domain does, else the
        second's. Each contact is conducted once (core finding F-1, R-158).
        """
        owners = [self._owner.get(("temperature", name))
                  for name in (name_a, name_b)]
        for kind in (HeatStack1D, HeatLumped):
            for owner in owners:
                if isinstance(owner, kind):
                    return owner
        return None

    def _check_cell_inventories(self):
        """Refuse a domain that would read the first cell as the whole body.

        Every domain written before inventories had cells reads `moles` at a
        base index, and a spatial inventory's base index is its first cell.
        Nothing about that fails: the run completes, the reaction consumes a
        tenth of the material it should have, and the answer is wrong by the
        number of cells in the mesh with no sign of it anywhere.

        So the default is a refusal and a domain opts in by declaring
        `CELL_MOLES`, which means it has been read and uses the accessors.
        That way a domain written next year is refused rather than quietly
        wrong, which is the direction this error should point.
        """
        for domain in self.domains:
            if getattr(domain, "CELL_MOLES", False):
                continue
            if "moles" not in tuple(domain.PROVIDES) + tuple(domain.REQUIRES):
                continue
            for region in domain.regions(self):
                cells = self.moles_cells(region.name)
                if cells <= 1:
                    continue
                error = Unfit(
                    f"{getattr(domain, 'ID', type(domain).__name__)} in "
                    f"{region.name}: this reads one composition for the whole "
                    f"body, and {region.name} holds its own inventory in each "
                    f"of {cells} cells. Reading the first cell as if it were "
                    f"the body would understate the contents by roughly that "
                    f"factor and look entirely normal. Use "
                    f"chemistry.cell_kinetics for reactions there and "
                    f"species_field.transport_1d to move material between "
                    f"cells, or take the cell inventory off {region.name}.",
                    region=region.name)
                error.domain = domain
                raise error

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
        # The one answer the catalog's offer reads too (F-7 R-212).
        ends = g4regions.ends_met(getattr(self, "_contact_volumes", None) or (),
                                  self.interfaces)
        placed = {v.get("name"): v for v in getattr(self, "_contact_volumes", None) or ()}
        for a, b, area, _distance in self.interfaces:
            if area <= 0:
                continue
            # A tube's profile runs from its bore to its rim: a body met across
            # the tube's END has no cell to give its heat to, whatever
            # contact_face says (F-7 R-207). Asked of both sides first, so the
            # other side's question cannot stand in front of it.
            for near, far in ((a, b), (b, a)):
                owner = self._owner.get(("temperature", near))
                if not isinstance(owner, HeatStack1D):
                    continue
                if far in ends.get(near, ()):
                    where = g4regions.how_met(placed[near], placed[far], placed)
                    why = ("which has no cell at its end" if where == f"across {near}'s end" else
                           "which has one cell at its bore and one at its rim, none at its end, and gives a "
                           "contact one face, not two")
                    with _said_by(owner):
                        raise SystemError(
                            f"Contact {a} / {b}: {far} meets {near} {where}, "
                            f"and {owner.ID} solves {near} "
                            f"as a profile from its bore to its rim, {why} - "
                            f"so no contact_face, stated "
                            f"or not, can say where that heat goes in. Solve "
                            f"{near} with heat.lumped, or the two together with "
                            f"the finite-element solve (the meshfem engine).")
            for near, far in ((a, b), (b, a)):
                owner = self._owner.get(("temperature", near))
                if not isinstance(owner, HeatStack1D):
                    continue
                # The stack's to answer, so a refusal here is the stack's.
                with _said_by(owner):
                    face = owner.contact_face(self, near, far)
                    if face is None:
                        raise NeedsInput(
                            f"Contact {a} / {b}: nothing says which face of "
                            f"{near} it touches. Its temperature is a profile, "
                            f"so heat crossing into the wrong face enters at "
                            f"the far side of the body. Two boxes that meet "
                            f"face to face say it themselves, as two shells "
                            f"that share a radius do - unless {near} is "
                            f"touched on more than one axis, which a profile "
                            f"along one line cannot hold. Otherwise set "
                            f"contact_face on {near}'s heat method to 'front' "
                            f"or 'back'.", region=near)
                self.contact_faces[(near, far)] = face

    # The methods that conduct or diffuse across the contacts found in the
    # shapes (F-7, D-7d); heat only where the model conducts.
    CONTACT_READERS = ("heat.lumped", "heat.stack_1d",
                       "species_transport.interface",
                       "electrophysiology.mitchell_schaeffer",
                       "contact.elastic_1d")

    def _check_mesh_contacts(self):
        """Refuse a mesh body that may touch a sibling where this model would
        carry something across a contact of the two (F-7 R-206, R-215).

        What an imported surface mesh shares with a sibling cannot be measured
        (`g4regions._sibling_contact` leaves meshes out), so such a pair finds
        no contact and nothing crosses it, with nothing said. Where the two
        bodies' boxes may touch (`g4regions.may_touch`) and a method would
        carry something across their contact (`_contact_readers`: one heat
        domain or two, species, a membrane's gap, a contact pressure), the
        compile says so by name; where none would, nothing is refused.
        """
        volumes = list(getattr(self, "_contact_volumes", None) or ())
        by_name = {v.get("name"): v for v in volumes}
        for i, a in enumerate(volumes):
            for b in volumes[i + 1:]:
                if a.get("mother") != b.get("mother"):
                    continue
                if "mesh" not in (a.get("shape"), b.get("shape")):
                    continue
                readers = self._contact_readers(a.get("name"), b.get("name"))
                if not readers or not g4regions.may_touch(a, b, by_name):
                    continue
                mesh, other = (a, b) if a.get("shape") == "mesh" else (b, a)
                raise SystemError(
                    f"Contact {a.get('name')} / {b.get('name')}: "
                    f"{mesh.get('name')} is an imported surface mesh, and what "
                    f"it shares with {other.get('name')} cannot be measured "
                    f"here, so {' and '.join(dict.fromkeys(readers))} would "
                    f"carry nothing across it, though the two may touch. Put "
                    f"{mesh.get('name')} inside a mother body to couple it, or "
                    f"solve the two together with the finite-element solve "
                    f"(the meshfem engine).")

    def _contact_readers(self, name_a, name_b):
        """The methods this model would have carry something across a found
        contact of these two, each by its own rule - the `carries` its own
        wiring reads (F-7 R-215): what the model would conduct, diffuse or
        press across, whether one domain holds both bodies or two do."""
        return [d.ID for d in self.domains
                if getattr(d, "ID", "") in self.CONTACT_READERS
                and d.carries(self, name_a, name_b)]

    def _check_unmeasured_contacts(self):
        """Refuse a pair whose shared area could not be measured, where this
        model would carry something across a contact of the two (F-7 R-213,
        R-215). `g4regions.find_interfaces` gives such a pair no area and
        marks it - a CAD part where OpenCASCADE cannot be asked - so nothing
        would cross a face that may be there; where no method would carry
        anything across it (`_contact_readers`), nothing is refused.
        """
        for a, b, why in getattr(self, "_unmeasured_contacts", None) or ():
            readers = self._contact_readers(a, b)
            if not readers:
                continue
            raise SystemError(
                f"Contact {a} / {b}: the two may touch, and "
                f"{' and '.join(dict.fromkeys(readers))} would carry nothing "
                f"across them, since {why.rstrip('. ')}. Make OpenCASCADE "
                f"available "
                f"(gmsh) and the part's file readable, or solve the two "
                f"together with the finite-element solve (the meshfem "
                f"engine).")

    def _check_stated_interfaces(self):
        """Refuse a stated interface this model's heat would not cross.

        The geometry may state the face two bodies share (a CAD file's two
        solids). `heat.lumped` and `heat.stack_1d` conduct only across the
        contacts found in the shapes (`g4regions.find_interfaces`), which finds
        none between two parts, so with a temperature in both bodies nothing
        crossed the stated face and nothing said so (core finding F-3, R-162).
        Where both are held at their temperatures there is nothing to conduct.
        """
        if not self.conduction:
            return
        config = getattr(self.spec, "config", None) or {}
        found = {frozenset((a, b)) for a, b, area, _distance in self.interfaces
                 if area > 0}
        for entry in config.get("interfaces") or ():
            between = [str(name) for name in entry.get("between") or ()]
            if len(between) != 2 or frozenset(between) in found:
                continue
            owners = [self._owner.get(("temperature", name)) for name in between]
            if not all(isinstance(owner, (HeatLumped, HeatStack1D))
                       for owner in owners):
                continue
            if all(self.region(name).fixed_temperature for name in between):
                continue
            named = list(dict.fromkeys(owner.ID for owner in owners))
            conduct = "conducts" if len(named) == 1 else "conduct"
            raise SystemError(
                f"Interface {entry.get('name')}: the geometry states that "
                f"{between[0]} and {between[1]} share this face, and "
                f"{' and '.join(named)} {conduct} only across the contacts "
                f"found in the shapes, which "
                f"finds none between these two - so no heat would cross it. "
                f"The finite-element solve (the meshfem engine) reads the "
                f"stated face and solves the two as one; or take the heat "
                f"method off one of them.")

    def face_of(self, near, far):
        """Which end of `near`'s profile touches `far`: 0 or the last cell."""
        return getattr(self, "contact_faces", {}).get((near, far))

    def _contacts_at(self, t, volumes=None):
        """Which bodies touch, with the geometry where it is at that moment."""
        spec = self.spec
        try:
            if volumes is None:
                config = self.geometry_at(t) if self._prepared else spec.config
                volumes = [v for v in g4placement.volumes(config)
                           if v.get("name") in self._live_names]
            # the material's own thickness at an interface, its children's
            # space cut out (stage 7b, the cut's review 1, D2)
            cut = {name: sum(v for _n, v in getattr(region, "cut", ()))
                   for name, region in getattr(spec, "regions", {}).items()}
            # the bodies as they stand, for the mesh check (F-7 R-206)
            self._contact_volumes = volumes
            unmeasured = []
            found = g4regions.find_interfaces(volumes, cut=cut, unmeasured=unmeasured)
        except Exception as error:
            raise SystemError(f"Cannot resolve contact geometry at t={t:g}: {error}") from error
        # the pairs it could not measure, for the model step (F-7 R-213)
        self._unmeasured_contacts = [(a, b, why) for a, b, why in unmeasured
                                     if a in self._live_names and b in self._live_names]
        return [(a, b, area, distance) for a, b, area, distance in found
                if a in self._live_names and b in self._live_names]

    def refresh_contacts(self, t):
        """Re-measure contacts whenever the evaluated geometry changes."""
        if not getattr(self, "_moves", False):
            return
        volumes = [v for v in g4placement.volumes(self.geometry_at(t))
                   if v.get("name") in self._live_names]
        if volumes == self._contacts_geometry:
            return
        self.interfaces = self._contacts_at(t, volumes)
        self._check_stack_contacts()
        self._check_mesh_contacts()
        self._check_unmeasured_contacts()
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
            raise Unfit(
                f"two domains both want to own {group} in {region}: "
                f"{type(self._owner[key]).__name__} and "
                f"{type(domain).__name__}. Only one may solve for it.",
                region=region)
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

    # -- inventories ---------------------------------------------------------
    #
    # A body's amounts live in the "moles" group, and there are two shapes it
    # can have: one slot per species, or one slot per species per cell. Every
    # consumer goes through these rather than through `find` plus an index,
    # because the two shapes are indistinguishable from a base pointer - the
    # first cell of a spatial inventory looks exactly like a body-wide one,
    # and reading it as the body would understate a wall's contents by the
    # number of cells in it without anything going wrong anywhere.

    def moles_cells(self, region):
        """How many cells this body's inventory is held in.

        1 for a body-wide inventory, 0 where nothing owns one.
        """
        found = self.span("moles", region)
        if found is None:
            return 0
        return max(1, found[1] // max(1, len(self.species)))

    def moles_slot(self, region, cell, index):
        """Where one species of one cell sits, or None if nothing owns it."""
        base = self._layout.get(("moles", region))
        if base is None:
            return None
        return base + cell * max(1, len(self.species)) + index

    def cell_moles(self, y, region, cell):
        """What one cell holds, species by species, in moles."""
        base = self.moles_slot(region, cell, 0)
        if base is None:
            return None
        return list(y[base:base + max(1, len(self.species))])

    def body_moles(self, y, region):
        """What the whole body holds, species by species, in moles.

        A sum over the cells where the inventory has them. The body-wide
        amount is deliberately not a state of its own: two numbers for one
        quantity drift apart the moment anything moves material between
        cells, and then the profile and the total describe different bodies.
        """
        found = self.span("moles", region)
        if found is None:
            return None
        base, width = found
        count = max(1, len(self.species))
        cells = max(1, width // count)
        if cells == 1:
            return list(y[base:base + count])
        return [math.fsum(y[base + i * count + k] for i in range(cells))
                for k in range(count)]

    def whole_body_moles(self, region, who=""):
        """The base index of a body-wide inventory, or a refusal.

        For the domains that read one composition per body. Where the body
        holds one per cell there is no such number to hand out, and handing
        out the first cell instead is the failure this exists to prevent.
        """
        cells = self.moles_cells(region)
        if cells > 1:
            raise Unfit(
                f"{who or 'this domain'} reads one composition for all of "
                f"{region}, which holds an inventory in each of its {cells} "
                f"cells.", region=region)
        return self._layout.get(("moles", region))

    def mesh_of(self, region):
        """The cell mesh this body is solved on, or None if it has none.

        Whoever owns the temperature owns the mesh. Chemistry and transport
        use the same one rather than making their own, which is what keeps a
        cell's reaction heat and a cell's temperature the same cell.
        """
        owner = self._owner.get(("temperature", region))
        if owner is None:
            return None
        return getattr(owner, "stack_geometry", lambda _n: None)(region)

    def cell_volumes(self, region):
        """Each cell's share of the body, in m3, or None if it has no cells.

        The body's stated volume divided in the mesh's proportions, rather
        than the mesh's own absolute shells. The stack is an *equivalent*
        geometry - its shells need not sum to the body's volume - and an
        inventory sitting in a different amount of matter from the heat
        balance beside it would be the worst kind of disagreement: both
        answers self-consistent, neither about the same body.
        """
        geometry = self.mesh_of(region)
        body = self.region(region)
        if geometry is None or body is None:
            return None
        volumes = geometry.get("volumes") or []
        total = math.fsum(volumes)
        if total <= 0:
            return None
        whole = body.volume_m3()
        return [whole * v / total for v in volumes]

    def spread_moles(self, dy, region, index, rate, shares=None):
        """Add a body-wide molar rate, spread over whatever cells there are.

        `shares` are fractions that sum to one; by volume when nothing says
        otherwise, which is what a uniform source does. A domain calling this
        is making a statement about where its material goes, and it should be
        able to say why that is the right place.
        """
        found = self.span("moles", region)
        if found is None:
            return
        base, width = found
        count = max(1, len(self.species))
        cells = max(1, width // count)
        if cells == 1:
            dy[base + index] += rate
            return
        if shares is None:
            volumes = self.cell_volumes(region)
            total = math.fsum(volumes) if volumes else 0.0
            if not volumes or total <= 0:
                return
            shares = [v / total for v in volumes]
        for i in range(cells):
            dy[base + i * count + index] += rate * shares[i]

    def material_at(self, y, region, cell=0):
        """What one cell of one body is made of, and how hot it is.

        The reader the constitutive laws are meant to consume: a body's
        initial mixture answers what it was made of at t=0, and after a
        reaction has run in one end of it that is no longer a description of
        anywhere in particular. Amounts, fractions, volume and temperature
        come back together because a property law needs all four and reading
        them from four places is how they end up describing four instants.
        """
        amounts = self.cell_moles(y, region, cell) if self.moles_cells(region) \
            else None
        if amounts is None:
            amounts = self.body_moles(y, region) or []
        volumes = self.cell_volumes(region)
        body = self.region(region)
        volume = (volumes[cell] if volumes and cell < len(volumes)
                  else (body.volume_m3() if body else 0.0))
        total = math.fsum(amounts)
        base = self.find("temperature", region)
        width = self._widths.get(("temperature", region), 1)
        if base is None:
            temperature = body.temperature if body else 0.0
        elif width > 1:
            temperature = y[base + min(cell, width - 1)]
        else:
            temperature = y[base]
        return {"region": region, "cell": cell, "temperature": temperature,
                "moles": list(amounts), "volume_m3": volume,
                "volume_litres": volume * 1000.0,
                "fractions": [a / total if total > 0 else 0.0
                              for a in amounts],
                "species": list(self.species)}

    def material_reader(self, region):
        """Whatever is following this body's local composition, or None."""
        for domain in self.domains:
            if not hasattr(domain, "molar_cp"):
                continue
            if any(r.name == region for r in domain.regions(self)):
                return domain
        return None

    def domain_of(self, group):
        for (owned_group, _region), domain in self._owner.items():
            if owned_group == group:
                return domain
        return None

    def region(self, name):
        return self._by_name.get(name)

    def _order_sources(self):
        """Resolve algebraic source providers before their consumers."""
        pending = list(self.domains)
        regions = {id(d): {r.name for r in d.regions(self)} for d in pending}
        dependencies = {}
        for d in pending:
            dependencies[id(d)] = {
                id(p) for p in pending if p is not d
                for q in set(d.REQUIRES) & set(p.PROVIDES)
                if any(self.find(q, name) is None
                       for name in regions[id(d)] & regions[id(p)])}
        ordered, done = [], set()
        while pending:
            ready = [d for d in pending if dependencies[id(d)] <= done]
            if not ready:
                raise SystemError('Algebraic domain source cycle: ' +
                                  ', '.join(d.ID for d in pending))
            for d in ready:
                pending.remove(d)
                ordered.append(d)
                done.add(id(d))
        return ordered

    def spatial_signature(self):
        """The physical support of every saved body inventory and temperature."""
        return {r.name: {
            'volume_m3': r.volume_m3(),
            'geometry': getattr(self._owner.get(('temperature', r.name)),
                                'stack_geometry', lambda n: None)(r.name)}
                for r in self.regions}

    # -- what the outside world sees ----------------------------------------
    def provided(self):
        return {q for domain in self.domains for q in domain.PROVIDES}

    def required(self):
        return {q for domain in self.domains for q in domain.REQUIRES}

    def open_inputs(self):
        """Quantities no domain here provides - the model's boundary."""
        return sorted({q for q in self.required() for r in self._region_names()
                       if not self._internally_supplies(q, r)})

    def _internally_supplies(self, quantity, region):
        return any(quantity in d.PROVIDES and
                   any(r.name == region for r in d.regions(self))
                   for d in self.domains)

    def supplies(self, quantity, region):
        """
        Whether anything is actually supplying this quantity for this body.

        Not the same question as "is it zero". A flow of zero from a pump that
        has stopped is a fact about the system; a flow of zero because nothing
        is connected is the absence of one, and a domain that falls back to a
        stated default has to be able to tell them apart. Without this, a
        stated flow keeps cooling a wall after the pump trips.
        """
        if self._internally_supplies(quantity, region):
            return True
        return port_name(quantity, region) in getattr(
            self, "connected_inputs", frozenset())

    def input_names(self):
        """Port names on the boundary, for whoever is wiring them up."""
        return [p.name for p in self.input_specs()]

    def input_specs(self):
        ports = []
        for quantity in self.open_inputs():
            for region in self._region_names():
                if self._internally_supplies(quantity, region):
                    continue
                ports.append(Port(port_name(quantity, region), quantity,
                                  _unit(quantity), default=0.0))
                # And the same quantity as a distribution, where a domain in
                # this body can place one cell by cell. Optional: the number
                # above is still the net of everything arriving.
                if quantity in self._shaped_inputs().get(region, ()):
                    ports.append(Port(profile_port_name(quantity, region),
                                      quantity, _unit(quantity),
                                      rank="profile", support="body"))
        return ports

    def _shaped_inputs(self):
        """{region: quantities some domain there reads as a shape}, once per
        configure - the ports are asked for on every evaluation."""
        if getattr(self, "_shaped", None) is None:
            shaped = {}
            for domain in self.domains:
                wanted = tuple(domain.shaped_inputs(self))
                if not wanted:
                    continue
                for region in domain.regions(self):
                    shaped.setdefault(region.name, set()).update(wanted)
            if not getattr(self, "_prepared", False):
                return shaped
            self._shaped = shaped
        return self._shaped

    def _solved_as_cells(self, group, region):
        """
        Whether a group's slots in a body are cells of that body.

        Several slots are not the same thing as a profile. A vacancy and an
        interstitial concentration, a neutron population and its precursor
        groups, the gating variables of a cell membrane: each is several
        numbers sharing one group, and laid out as cells along a depth they
        would make a distribution that looks entirely plausible and describes
        nothing. Only an owner that can say where its cells are, and how much
        body each one is, has cells.
        """
        owner = self._owner.get((group, region))
        return hasattr(owner, "cell_axis") and hasattr(owner, "cell_measures")

    def bodies_in_cells(self):
        """Every (quantity, body, cells) this model solves on cells of a body.

        Empty when nothing is divided: every body is one value, and there is
        no space in the model for a refinement to say anything about. A
        qualification report reads this to tell a resolved mesh from the
        absence of one - which a small band, on its own, cannot.
        """
        found = []
        for group, region in sorted(self._owner):
            span = self.span(group, region)
            if span and span[1] > 1 and self._solved_as_cells(group, region):
                found.append((group, region, span[1]))
        return found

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
        # A body solved as cells publishes the cells too, whole, on a port of
        # their own: the same measurement as the number beside it, at the rank
        # that keeps its shape. Declared from the layout, which is exactly what
        # `outputs` builds them from, so the port and its value cannot drift.
        for (group, region), width in self._widths.items():
            if (group == "moles" or width <= 1
                    or (group, region) not in self._layout
                    or not self._solved_as_cells(group, region)):
                continue
            owner = self._owner.get((group, region))
            axis = getattr(owner, "cell_axis", lambda _r: "depth")(region)
            name = profile_port_name(group, region)
            if name not in seen:
                seen.add(name)
                ports.append(Port(name, group, _unit(group), rank="profile",
                                  support="body", frame=axis))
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
        value = self._outside(u, quantity, region)
        return total + (0.0 if value is None else value)

    def _outside(self, u, quantity, region):
        """An outside quantity: a surrogate that speaks for it first - an
        engine's number reaches the model through its surrogate, and no wire is
        drawn for it (g4compile) - then the port, then the bare quantity; None
        where none says anything. The ONE rule input() and temperature() read
        (stage 8, M3-6's F6: temperature() asked only the port, so in a compiled
        study an engine's temperature never reached a domain that reads
        model.temperature - measured 20 Oct 10:16 and 17:04)."""
        for surrogate in self.surrogates:
            value = surrogate.value(quantity, region, self._live_inputs())
            if value is not None:
                return value
        value = u.get(port_name(quantity, region))
        if value is None:
            value = u.get(quantity)
        return value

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
        for volume in g4placement.described(config):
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
                amounts = self.body_moles(y, name)
                if amounts is not None:
                    for index, species in enumerate(self.species):
                        env["n_" + tag + "_" + g4motion._ident(species)] = \
                            amounts[index]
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

    # port -> Field: every distribution this model solved or derived at its
    # last evaluation, for the run's record - the temperature through a body,
    # and the reaction heat, the stress and the inventory in each cell, which
    # have a number on a port and a shape nowhere else. Kept, not sent: no
    # block reads it, and a shape that goes anywhere goes on a profile port.
    recorded_fields = {}

    REDUCTIONS = ("mean", "front", "back", "max", "min")

    def shape_of(self, u, quantity, region):
        """The distribution behind one of this model's inputs, or None.

        Read off the profile input beside that quantity's number - wired from
        whoever sends the number, or, where an engine's surrogate carries it,
        from that engine (`g4compile`) - and nowhere else. It used to be found
        by following the number's wire back, or by asking the engine directly,
        which put whichever shape answered behind whichever number did.

        Where a surrogate carries the number, the two are kept one answer. The
        engine answers at a macro boundary with a number and the shape behind
        it; between boundaries its surrogate moves the number with the state.
        So the shape handed on is the engine's last shape scaled by the
        surrogate's number over the number the engine gave with it: it sums to
        the number the model is using for that engine at every evaluation, in
        the proportions the engine last computed, and at a boundary the factor
        is one and the shape is exactly what was sent. Everything else a body
        receives on the same quantity - a deposited dose, a load stated in the
        study - is the difference between that and the net, and is placed the
        way the reader is told to place it. A shape of nothing is not scaled
        into something: with no watts behind it there are no proportions to
        keep, and the number arrives as that difference instead.
        """
        arrived = u.get(profile_port_name(quantity, region))
        if arrived is None:
            return None
        live = self._live_inputs()
        for surrogate in self.surrogates:
            now = surrogate.value(quantity, region, live, count=False)
            if now is None:
                continue
            sent = surrogate.values.get((quantity, region))
            if not sent or now == sent:
                return arrived
            return arrived.scaled(now / sent)
        return arrived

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
        external = self._outside(getattr(self, "_external_inputs", {}) or {}, "temperature", region)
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

    def rebalance_start(self, t, y):
        """Each domain's start set again on what the engines' first answer handed it (stage 8, M3-1), before the
        first step integrates: (the state, what each said). Called once per study, never on a resumed run."""
        y = list(y)
        said = []
        for domain in self.domains:
            rebalance = getattr(domain, "rebalance_start", None)
            if rebalance is not None:
                note = rebalance(self, y)
                if note:
                    said.append(note)
        return y, said

    def exchanged(self, door="rebalance"):
        """Each domain told that the engines have answered in this study - on a
        resumed sitting, by the restart record's restored coefficients (stage 8,
        M3-5; Gate's F2): what they say of it. Nothing is rebalanced here."""
        said = []
        for domain in self.domains:
            told = getattr(domain, "exchanged", None)
            note = told(door) if told is not None else None
            if note:
                said.append(note)
        return said

    def nonnegative_state_indices(self):
        # Every slot of the group, which for a spatial inventory is every
        # species in every cell rather than the first cell's worth.
        return [base + index
                for (group, region), base in self._layout.items()
                if group == "moles"
                for index in range(self._widths.get((group, region),
                                                    len(self.species)))]

    def next_discontinuity(self, t, t_end):
        events = [domain.next_discontinuity(self, t, t_end)
                  for domain in self.domains]
        return min((event for event in events if event is not None), default=None)

    # Past this many entries a structure is not worth describing: colouring it
    # would need about as many evaluations as there are states anyway, and
    # writing it down would cost more memory than the dense matrix it saves.
    PATTERN_LIMIT = 5_000_000

    def jacobian_pattern(self):
        """
        This model's Jacobian structure, put together from its domains'.

        Only when every domain can describe its own part. One that cannot makes
        the whole model dense, because what it reads and what it moves are then
        unknown, and a structure that is right about nine domains and silent
        about the tenth is wrong. Surrogates are the same case from the other
        side: they stand in for an engine by reading the state at every
        evaluation, from inside `input`, where no domain declares it.

        Sources are where domains reach each other. A source is summed into
        whatever reads that quantity, so every row that reads an input is taken
        to depend on every state any source was computed from. That is coarser
        than the truth - a cooled face reads the fluid temperature and the cell
        in the middle of the wall does not - but it costs one extra column per
        state a source reads, and it cannot miss a path.
        """
        if not self._prepared or self.surrogates:
            return None
        rows, cols, sources, inputs = [], [], set(), set()
        for domain in self.domains:
            declared = domain.jacobian_pattern(self)
            if declared is None:
                return None
            pair_rows, pair_cols = declared.get("pairs", ((), ()))
            rows.extend(pair_rows)
            cols.extend(pair_cols)
            sources.update(declared.get("sources", ()))
            inputs.update(declared.get("inputs", ()))
        if len(inputs) * len(sources) + len(rows) > self.PATTERN_LIMIT:
            return None
        if inputs and sources:
            reading = sorted(inputs)
            for col in sorted(sources):
                rows.extend(reading)
                cols.extend([col] * len(reading))
        return rows, cols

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
        for domain in self._source_domains:
            domain.sources(self, t, y, u)
        dy = [0.0] * len(self._names)
        for domain in self.domains:
            domain.derivatives(self, t, y, dy, u)
        # Stop outward rates at an empty inventory. The integrator separately
        # rejects accepted states below the allowed absolute error tolerance.
        for region in self.regions:
            found = self.span("moles", region.name)
            if found is None:
                continue
            base, width = found
            for k in range(width):
                if y[base + k] <= 0.0 and dy[base + k] < 0.0:
                    dy[base + k] = 0.0
        return dy

    def outputs(self, t, y, u):
        self.last_state = y
        self._external_inputs = u
        self._live_cache = None
        self._motion_cache = None
        self._sources = {}
        for domain in self._source_domains:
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
        self.recorded_fields = {}
        for (group, region), base in self._layout.items():
            if group == "moles":
                # The body's total, which is a sum over its cells where it
                # has them - the same number `output_specs` declares a port
                # for, whichever shape the inventory has.
                amounts = self.body_moles(y, region)
                for k, name in enumerate(self.species):
                    out[port_name(f"moles.{name}", region)] = amounts[k]
                self._publish_cell_moles(y, region)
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
            if width > 1 and self._solved_as_cells(group, region):
                # And the profile itself, for anything that can use it - where
                # the slots really are cells of the body. The reduction above
                # is what a lumped consumer gets; this is what the body
                # actually looks like, and it reduces to the same number when
                # the reduction is the mean. A group that is only several
                # numbers publishes no shape at all: a vacancy and an
                # interstitial laid out along a depth would look like any
                # other profile and describe nothing.
                owner = self._owner.get((group, region))
                measures = getattr(owner, "cell_measures", lambda _r: None)(region)
                axis = getattr(owner, "cell_axis", lambda _r: "depth")(region)
                profile = _profile_field(
                    list(y[base:base + width]), measures, region, axis)
                self.recorded_fields[port_name(group, region)] = profile
                # And on its own port, at the rank that keeps its shape. The
                # same object, so the shape and the port cannot disagree.
                out[profile_port_name(group, region)] = profile
        # Domains publish afterwards, so one that has a better answer for its
        # own group than the first slot can say so.
        for domain in self.domains:
            domain.publish(self, t, y, u, out)
        return out

    def _publish_cell_moles(self, y, region):
        """Where each species is inside the body, not only how much of it.

        A spatial inventory whose only output was a total would be solving
        for a depletion front and then reporting the one number that cannot
        show one. Published on the same mesh, with the same axis and the same
        cell measures as the temperature, so a plot of where the reactant went
        and a plot of where the body is hot are the same picture.
        """
        cells = self.moles_cells(region)
        if cells <= 1:
            return
        fields = getattr(self, "recorded_fields", None)
        if fields is None:
            return
        owner = self._owner.get(("temperature", region))
        measures = getattr(owner, "cell_measures", lambda _r: None)(region)
        axis = getattr(owner, "cell_axis", lambda _r: "depth")(region)
        volumes = self.cell_volumes(region)
        for k, name in enumerate(self.species):
            values = [y[self.moles_slot(region, i, k)] for i in range(cells)]
            fields[port_name(f"moles.{name}", region)] = _profile_field(
                values, measures, region, axis)
            if volumes:
                # And as a concentration, in mol/m3, which is what a rate law
                # and a diffusion coefficient are both written in terms of.
                fields[port_name(f"concentration.{name}", region)] = \
                    _profile_field([v / w if w > 0 else 0.0
                                    for v, w in zip(values, volumes)],
                                   measures, region, axis)
        return


def _unit(quantity):
    try:
        import g4catalog
        spec = g4catalog.quantity(quantity)
        return spec.unit if spec else ""
    except Exception:
        return ""


import g4cantera  # optional native chemistry backend; package loaded only when selected
