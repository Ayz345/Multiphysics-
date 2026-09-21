"""
g4physics.py - the domain blocks: chemistry, radiolysis, lattice damage, decay.

This is the part of a scenario that Geant4 cannot express. Geant4 stops at energy
deposition; what that energy does afterwards - break a bond, make a radical,
knock an atom off its lattice site, degrade a carrier lifetime - is here, written
as rate equations that share the engine's clock with everything else.

Every block carries, in its own docstring, the model it implements and where that
model stops being trustworthy. Read those before quoting a number: several of
these are engineering correlations with a validity window, not first-principles
physics, and a correlation used outside its window is confidently wrong.

Units, throughout:
    concentration   mol/L (chemistry) or atomic fraction (lattice defects)
    dose            Gy = J/kg;  dose rate Gy/s
    G value         molecules per 100 eV, the convention the literature uses
    temperature     K
    energy          eV for atomic-scale quantities, J elsewhere
"""

import math
import re

from g4blocks import GAS_CONSTANT, BOLTZMANN_EV, compile_expr, eval_expr, parse_pairs
from g4system import Block, NeedsInput, Param, Port, SystemError, register

MODULE_VERSION = 1

AVOGADRO = 6.02214076e23
EV_JOULE = 1.602176634e-19

# One molecule per 100 eV, expressed in mol per joule. Multiplying a G value by
# this and by a dose rate in Gy/s gives mol/kg/s directly.
G_TO_MOL_PER_J = 1.0 / (100.0 * EV_JOULE * AVOGADRO)

LN2 = math.log(2.0)


# ===========================================================================
# Chemistry
# ===========================================================================

_ARROW = re.compile(r"<=>|<->|=>|->")


def _parse_side(text, lineno):
    """Parse 'A + 2 B' into [(1,'A'), (2,'B')]. An empty side is legal."""
    out = []
    text = text.strip()
    if not text or text in ("0", "-"):
        return out
    for term in text.split("+"):
        term = term.strip()
        if not term:
            raise SystemError(f"line {lineno}: empty term in {text!r}")
        m = re.match(r"^(\d+(?:\.\d+)?)?\s*\*?\s*([A-Za-z_][A-Za-z0-9_+\-]*)$", term)
        if not m:
            raise SystemError(
                f"line {lineno}: {term!r} is not a species term. Write them like "
                "'OH', '2 H2O' or '2*H2O'.")
        count = float(m.group(1)) if m.group(1) else 1.0
        out.append((count, m.group(2)))
    return out


def _parse_options(text, lineno):
    """Parse the 'k=1e3 Ea=40' tail of a reaction line."""
    options = {}
    for chunk in text.replace(",", " ").split():
        if "=" not in chunk:
            raise SystemError(f"line {lineno}: {chunk!r} should look like 'k=1e3'")
        key, _, value = chunk.partition("=")
        try:
            options[key.strip()] = float(value)
        except ValueError:
            raise SystemError(f"line {lineno}: {value!r} is not a number")
    return options


class Reaction:
    """One elementary step, with mass-action kinetics and an optional Arrhenius k."""

    __slots__ = ("reactants", "products", "k", "a_factor", "ea", "t_exp",
                 "dh", "text")

    def __init__(self, reactants, products, options, lineno, text):
        self.reactants = reactants
        self.products = products
        self.text = text
        self.k = options.get("k")
        self.a_factor = options.get("A")
        self.ea = options.get("Ea", 0.0)          # kJ/mol
        self.t_exp = options.get("n", 0.0)
        # Reaction enthalpy, kJ per mole of reaction as written, in the sign
        # convention chemistry uses: negative is exothermic. Absent means the
        # step releases nothing, which is what every reaction in this app did
        # before there was anywhere to say otherwise - so an existing model
        # keeps the answer it had.
        self.dh = options.get("dH", 0.0)
        if self.k is None and self.a_factor is None:
            raise SystemError(
                f"line {lineno}: give this reaction a rate - either 'k=...' for a "
                "fixed constant, or 'A=... Ea=...' for an Arrhenius form.")
        if self.k is not None and self.k < 0:
            raise SystemError(f"line {lineno}: a rate constant cannot be negative")

    def heat_release(self):
        """Joules released per mole of reaction. Positive warms the body."""
        return -self.dh * 1000.0

    def rate_constant(self, temperature, t_ref=298.15):
        if self.a_factor is None:
            return self.k
        t = max(temperature, 1e-6)
        k = self.a_factor * math.exp(-self.ea * 1000.0 / (GAS_CONSTANT * t))
        if self.t_exp:
            k *= (t / t_ref) ** self.t_exp
        return k


def parse_reactions(text):
    """
    Parse a reaction block into a list of Reaction objects.

        OH + OH -> H2O2          ; k=5.5e9
        H2O2 -> 2 OH             ; A=1e14 Ea=200
        A + B <=> C              ; kf=1e3 kr=2e-2

    Reversible steps are split into two elementary reactions, because that is
    what they are: the engine integrates rates, not equilibria, and a pair of
    opposing rates reaches the same equilibrium while also giving the right
    approach to it.
    """
    reactions = []
    for lineno, raw in enumerate((text or "").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        body, _, tail = line.partition(";")
        arrow = _ARROW.search(body)
        if not arrow:
            raise SystemError(
                f"line {lineno}: no arrow. A reaction looks like "
                "'A + B -> C ; k=1e3'.")
        left = _parse_side(body[:arrow.start()], lineno)
        right = _parse_side(body[arrow.end():], lineno)
        if not left and not right:
            raise SystemError(f"line {lineno}: the reaction has no species")
        options = _parse_options(tail, lineno)
        reversible = arrow.group(0) in ("<=>", "<->")

        if reversible:
            if "kf" not in options and "k" not in options:
                raise SystemError(f"line {lineno}: a reversible step needs 'kf=' "
                                  "and 'kr='")
            forward = dict(options)
            forward["k"] = options.get("kf", options.get("k"))
            reverse = dict(options)
            reverse["k"] = options.get("kr")
            # Running the same step backwards absorbs what it released. A
            # reversible pair that warmed the body in both directions would
            # make heat out of an equilibrium sitting still.
            if "dH" in options:
                reverse["dH"] = -float(options["dH"])
            if reverse["k"] is None:
                raise SystemError(f"line {lineno}: missing 'kr=' for the reverse "
                                  "direction")
            for key in ("kf", "kr"):
                forward.pop(key, None)
                reverse.pop(key, None)
            reactions.append(Reaction(left, right, forward, lineno, line))
            reactions.append(Reaction(right, left, reverse, lineno, line + " (reverse)"))
        else:
            if "kf" in options:
                options["k"] = options.pop("kf")
            reactions.append(Reaction(left, right, options, lineno, line))
    return reactions


@register
class ReactionNetwork(Block):
    """
    A set of species evolving under mass-action kinetics.

    This is the block that answers "what do the broken bonds do next". Radiation
    chemistry is its motivating case: wire a dose rate in, list G values, and the
    primary radicals appear at the right rate and then react with each other and
    with whatever else is in solution.

    Model and its limits:

      * Mass action on elementary steps. Writing an overall stoichiometry with a
        fitted rate will integrate happily and mean nothing - the rate law of a
        multi-step reaction is not its stoichiometry.
      * Homogeneous and well mixed. Spur chemistry - the first ~1 microsecond,
        while radicals are still in tracks and their local concentration is
        enormous - is NOT modelled. G values are conventionally quoted at 1
        microsecond precisely to absorb that stage, and the numbers you enter
        should be escape yields on that basis.
      * Rate constants are as entered. Ionic strength, pH and diffusion limits
        are yours to fold in.
      * Temperature enters only through the Arrhenius form, when you give one.

    Stiff by nature: radical recombination runs in nanoseconds while the bulk
    composition drifts over hours. Use the ros2 integrator.
    """

    TYPE = "reactions"
    LABEL = "Reaction network"
    CATEGORY = "Chemistry"
    DESCRIPTION = "Species and reactions integrated as mass-action kinetics."
    PARAMS = (
        Param("species", kind="species", default="A = 1.0\nB = 0.0",
              help="One 'name = initial concentration' per line, in mol/L."),
        Param("reactions", kind="reactions", default="A -> B ; k=0.1",
              help="One elementary step per line: 'A + B -> C ; k=1e3'. "
                   "Use '<=>' with kf= and kr= for a reversible step, or "
                   "'A=... Ea=...' (kJ/mol) for an Arrhenius rate constant."),
        Param("g_values", kind="table", default="",
              help="Optional 'species = G' lines, in molecules per 100 eV. Each "
                   "listed species is produced at G * dose_rate * density."),
        Param("density", default=1.0, unit="kg/L", minimum=1e-9,
              help="Of the medium, for turning a dose rate into mol/L/s. "
                   "1.0 for water."),
        Param("driven_species", kind="text", default="",
              help="Species that get an extra input port carrying a production "
                   "rate in mol/L/s, for feeding one network from another."),
        Param("clamp_negative", kind="bool", default=True,
              help="Hold concentrations at zero rather than letting solver "
                   "error push a nearly-depleted species below it."),
    )
    FEEDTHROUGH = "none"

    # -- declaration ---------------------------------------------------------
    def _species_list(self):
        return [name for name, _ in parse_pairs(self.p("species"), "species")]

    def input_specs(self):
        ports = [
            Port("T", "temperature", "K", default=298.15,
                 help="Only used by reactions written in Arrhenius form."),
            Port("dose_rate", "dose_rate", "Gy/s", default=0.0,
                 help="Drives the G-value production terms."),
        ]
        try:
            for name in (self.p("driven_species") or "").replace(",", " ").split():
                ports.append(Port(f"in_{name}", "production", "mol/L/s"))
        except Exception:
            pass
        return ports

    def output_specs(self):
        try:
            names = self._species_list()
        except SystemError:
            names = []
        ports = [Port(n, "concentration", "mol/L") for n in names]
        ports.append(Port("total", "concentration", "mol/L"))
        return ports

    # -- setup ---------------------------------------------------------------
    def configure(self):
        rows = parse_pairs(self.p("species"), "species")
        if not rows:
            raise NeedsInput("list at least one species")
        names = [n for n, _ in rows]
        if len(set(names)) != len(names):
            dupes = sorted({n for n in names if names.count(n) > 1})
            raise SystemError("listed twice: " + ", ".join(dupes))
        index = {n: i for i, n in enumerate(names)}

        reactions = parse_reactions(self.p("reactions"))
        for r in reactions:
            for _, species in list(r.reactants) + list(r.products):
                if species not in index:
                    raise SystemError(
                        f"{species!r} appears in a reaction but is not in the "
                        f"species list. Known species: {', '.join(names)}")

        g_rows = parse_pairs(self.p("g_values"), "species")
        for name, _ in g_rows:
            if name not in index:
                raise SystemError(f"a G value is given for {name!r}, which is not "
                                  "in the species list")

        driven = (self.p("driven_species") or "").replace(",", " ").split()
        for name in driven:
            if name not in index:
                raise SystemError(f"{name!r} is listed as driven but is not in the "
                                  "species list")

        self._names = names
        self._index = index
        self._initial = [value for _, value in rows]
        self._reactions = reactions
        self._g = [(index[n], value * G_TO_MOL_PER_J) for n, value in g_rows]
        self._driven = driven
        # Precompute the stoichiometry once: which state index each reaction
        # moves, and by how much. Integration touches this on every substep, and
        # a stiff run makes a great many substeps.
        self._stoich = []
        for r in reactions:
            delta = {}
            for count, species in r.reactants:
                delta[index[species]] = delta.get(index[species], 0.0) - count
            for count, species in r.products:
                delta[index[species]] = delta.get(index[species], 0.0) + count
            orders = [(index[s], c) for c, s in r.reactants]
            self._stoich.append((orders, [(i, d) for i, d in delta.items() if d]))

    def state_names(self):
        try:
            return self._species_list()
        except SystemError:
            return []

    def initial_state(self):
        return list(self._initial)

    # -- dynamics ------------------------------------------------------------
    def derivatives(self, t, y, u):
        n = len(y)
        dy = [0.0] * n
        temperature = u.get("T", 298.15)
        clamp = self.p("clamp_negative")
        conc = [max(v, 0.0) for v in y] if clamp else list(y)

        for reaction, (orders, delta) in zip(self._reactions, self._stoich):
            rate = reaction.rate_constant(temperature)
            if rate == 0.0:
                continue
            for idx, order in orders:
                c = conc[idx]
                if order == 1.0:
                    rate *= c
                elif order == 2.0:
                    rate *= c * c
                else:
                    rate *= c ** order if c > 0 else 0.0
                if rate == 0.0:
                    break
            if rate == 0.0:
                continue
            for idx, d in delta:
                dy[idx] += d * rate

        dose_rate = u.get("dose_rate", 0.0)
        if dose_rate and self._g:
            factor = dose_rate * self.p("density")
            for idx, g_mol in self._g:
                dy[idx] += g_mol * factor

        for name in self._driven:
            dy[self._index[name]] += u.get(f"in_{name}", 0.0)

        if clamp:
            for i in range(n):
                if y[i] <= 0.0 and dy[i] < 0.0:
                    dy[i] = 0.0
        return dy

    def outputs(self, t, y, u):
        out = {}
        total = 0.0
        for i, name in enumerate(self._names):
            value = max(y[i], 0.0) if self.p("clamp_negative") else y[i]
            out[name] = value
            total += value
        out["total"] = total
        return out


@register
class Radiolysis(Block):
    """
    Primary radical production from a dose rate.

    Production rate = G * dose_rate * density, with G in molecules per 100 eV.
    Feeds a Reaction network's driven inputs when the two are kept separate; the
    Reaction network can also do this internally through its own g_values field,
    which is usually tidier. Use this block when the same radiolytic source has
    to drive more than one network, or when you want the production rates
    themselves on a plot.

    Reference G values for neutral water under low-LET radiation, at 1 us
    (Elliot & Bartels-style compilations - check against your own reference
    before publishing):

        e_aq 2.6   OH 2.7   H 0.6   H2 0.45   H2O2 0.7   H+ 3.1   OH- 0.5

    High-LET radiation - alphas, recoil protons, fission fragments - changes
    these substantially: molecular yields (H2, H2O2) rise and radical yields
    fall, because a dense track recombines with itself. If a Geant4 block is
    feeding this one, its dose rate carries no LET information, so choose the G
    set to match the radiation you are actually simulating.
    """

    TYPE = "radiolysis"
    LABEL = "Radiolysis source"
    CATEGORY = "Chemistry"
    DESCRIPTION = "Turns a dose rate into radical production rates via G values."
    INPUTS = (Port("dose_rate", "dose_rate", "Gy/s", default=0.0),)
    PARAMS = (
        Param("g_values", kind="table",
              default="e_aq = 2.6\nOH = 2.7\nH = 0.6\nH2 = 0.45\n"
                      "H2O2 = 0.7\nHplus = 3.1",
              help="'species = G' per line, molecules per 100 eV."),
        Param("density", default=1.0, unit="kg/L", minimum=1e-9),
    )

    def output_specs(self):
        try:
            rows = parse_pairs(self.p("g_values"), "species")
        except SystemError:
            rows = []
        return [Port(name, "production", "mol/L/s") for name, _ in rows]

    def configure(self):
        rows = parse_pairs(self.p("g_values"), "species")
        if not rows:
            raise NeedsInput("give at least one G value")
        self._g = [(name, value * G_TO_MOL_PER_J) for name, value in rows]

    def outputs(self, t, y, u):
        factor = u["dose_rate"] * self.p("density")
        return {name: g * factor for name, g in self._g}


@register
class ArrheniusRate(Block):
    TYPE = "arrhenius"
    LABEL = "Arrhenius rate"
    CATEGORY = "Chemistry"
    DESCRIPTION = ("k = A * exp(-Ea / RT), as a signal. For driving anything whose "
                   "speed depends on temperature - a corrosion rate, a diffusion "
                   "coefficient, an annealing rate.")
    INPUTS = (Port("T", "temperature", "K", default=298.15),)
    OUTPUTS = (Port("k", "rate", "1/s"), Port("relative", "fraction", ""))
    PARAMS = (
        Param("A", "Pre-exponential", default=1e13, unit="1/s"),
        Param("Ea", "Activation energy", default=80.0, unit="kJ/mol"),
        Param("T_ref", "Reference temperature", default=298.15, unit="K"),
    )

    def outputs(self, t, y, u):
        temperature = max(u["T"], 1e-6)
        k = self.p("A") * math.exp(-self.p("Ea") * 1000.0 /
                                   (GAS_CONSTANT * temperature))
        k_ref = self.p("A") * math.exp(-self.p("Ea") * 1000.0 /
                                       (GAS_CONSTANT * max(self.p("T_ref"), 1e-6)))
        return {"k": k, "relative": k / k_ref if k_ref else float("nan")}


@register
class BondDamage(Block):
    """
    Bond scission and crosslinking in a polymer under irradiation.

    Charlesby-Pinner in rate form. Scissions and crosslinks accumulate in
    proportion to absorbed dose through their own G values, and the
    number-average molecular weight follows

        1/Mn(D) = 1/Mn0 + (G_s - 4*G_x) * D * 1.036e-7

    with D in Gy and G in events per 100 eV. Whether a polymer degrades or
    hardens under radiation is decided by the sign of that bracket: PMMA and PTFE
    scission (G_s dominant), polyethylene crosslinks (G_x dominant).

    What this does NOT model: oxygen. Irradiation in air is a different problem -
    oxidation runs ahead of the radiation chemistry, is diffusion-limited, and
    produces a depth-dependent damage profile that a lumped model cannot express.
    These numbers describe an inert environment or a dose rate low enough for
    oxygen to be irrelevant.
    """

    TYPE = "bond_damage"
    LABEL = "Bond scission"
    CATEGORY = "Chemistry"
    DESCRIPTION = "Polymer chain scission and crosslinking against absorbed dose."
    INPUTS = (Port("dose_rate", "dose_rate", "Gy/s", default=0.0),)
    OUTPUTS = (
        Port("dose", "dose", "Gy"),
        Port("Mn", "molar_mass", "g/mol"),
        Port("scissions", "concentration", "mol/kg"),
        Port("crosslinks", "concentration", "mol/kg"),
        Port("broken_fraction", "fraction", ""),
    )
    PARAMS = (
        Param("G_scission", default=1.5, unit="/100eV", minimum=0.0),
        Param("G_crosslink", default=0.5, unit="/100eV", minimum=0.0),
        Param("Mn0", "Initial Mn", default=1e5, unit="g/mol", minimum=1.0),
        Param("bond_density", default=35.0, unit="mol/kg", minimum=1e-9,
              help="Backbone bonds per kg. About 1000/M_monomer * n_bonds; "
                   "35 mol/kg is roughly polyethylene."),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["dose"]

    def initial_state(self):
        return [0.0]

    def derivatives(self, t, y, u):
        return [u["dose_rate"]]

    def outputs(self, t, y, u):
        dose = y[0]
        scissions = self.p("G_scission") * G_TO_MOL_PER_J * dose      # mol/kg
        crosslinks = self.p("G_crosslink") * G_TO_MOL_PER_J * dose
        inverse = 1.0 / self.p("Mn0") + (scissions - 4.0 * crosslinks)
        mn = 1.0 / inverse if inverse > 0 else float("inf")
        return {"dose": dose, "Mn": mn, "scissions": scissions,
                "crosslinks": crosslinks,
                "broken_fraction": scissions / self.p("bond_density")}


# ===========================================================================
# Lattice damage and solid-state
# ===========================================================================

@register
class DisplacementDamage(Block):
    """
    Displacements per atom, by the NRT standard.

        nu(T) = 0.8 * T_dam / (2 * E_d)

    where T_dam is the damage energy - the part of the deposited energy that goes
    into nuclear stopping rather than electronic excitation. That distinction is
    the whole point: Geant4 reports total energy deposition, and only the NIEL
    fraction of it displaces atoms. Feeding this block a total dose overstates
    damage by orders of magnitude for electrons and gammas.

    Two ways in, pick one:
      niel_dose_rate  Gy/s of non-ionising energy loss.
      flux + sigma_d  particle flux and a displacement cross section in barns,
                      which is how reactor dosimetry usually states it.

    NRT is a convention, not a measurement. It systematically overpredicts
    surviving defects - most Frenkel pairs recombine inside the cascade within
    picoseconds - which is why athermal recombination corrections (arc-dpa)
    exist, and why the efficiency parameter below is here. Set it to 1.0 to
    report standard NRT dpa for comparison with published damage doses, and to
    ~0.3 to feed a defect model something closer to what survives the cascade.
    """

    TYPE = "dpa"
    LABEL = "Displacement damage"
    CATEGORY = "Solid state"
    DESCRIPTION = "NRT displacements per atom from NIEL dose rate or flux."
    INPUTS = (
        Port("niel_dose_rate", "dose_rate", "Gy/s", default=0.0),
        Port("flux", "flux", "1/cm2/s", default=0.0),
    )
    OUTPUTS = (
        Port("dpa_rate", "dpa_rate", "dpa/s"),
        Port("dpa", "dpa", "dpa"),
        Port("defect_rate", "dpa_rate", "dpa/s",
             help="dpa_rate times the cascade survival efficiency."),
    )
    PARAMS = (
        Param("source", kind="choice", default="niel", choices=["niel", "flux"]),
        Param("E_d", "Displacement threshold", default=40.0, unit="eV", minimum=1.0,
              help="40 Fe/steel, 25 Al, 30 Cu, 90 W, 20 Si, 60 SiC."),
        Param("molar_mass", default=55.85, unit="g/mol", minimum=1e-6),
        Param("sigma_d", "Displacement cross section", default=1000.0, unit="barn",
              minimum=0.0, help="Flux mode only."),
        Param("efficiency", "Cascade survival", default=1.0, minimum=0.0, maximum=1.0),
    )
    FEEDTHROUGH = ("dpa_rate", "defect_rate")

    def configure(self):
        # Damage energy per atom, per Gy of NIEL: turn J/kg into eV/atom.
        atoms_per_kg = 1000.0 * AVOGADRO / self.p("molar_mass")
        self._ev_per_atom_per_gy = 1.0 / (atoms_per_kg * EV_JOULE)

    def _rate(self, u):
        if self.p("source") == "flux":
            # nu per atom per second = sigma_d [cm2] * flux [1/cm2/s]
            return self.p("sigma_d") * 1e-24 * u["flux"]
        damage_ev = u["niel_dose_rate"] * self._ev_per_atom_per_gy
        return 0.8 * damage_ev / (2.0 * self.p("E_d"))

    def state_names(self):
        return ["dpa"]

    def initial_state(self):
        return [0.0]

    def derivatives(self, t, y, u):
        return [self._rate(u)]

    def outputs(self, t, y, u):
        rate = self._rate(u)
        return {"dpa_rate": rate, "dpa": y[0],
                "defect_rate": rate * self.p("efficiency")}


@register
class DefectKinetics(Block):
    """
    Vacancy and interstitial populations under irradiation - chemical rate theory.

        dCv/dt = P - K_iv*Ci*Cv - kv^2*Dv*Cv
        dCi/dt = P - K_iv*Ci*Cv - ki^2*Di*Ci
        K_iv   = 4*pi*r_iv*(Di + Dv)/Omega
        D      = D0 * exp(-Em / kT)

    Concentrations are atomic fractions. This is the standard mean-field model
    behind every discussion of void swelling, radiation-induced segregation and
    irradiation creep, and it captures the thing that matters: interstitials are
    far more mobile than vacancies, so sinks absorb them preferentially and the
    surviving vacancy supersaturation is what drives voids.

    Mean field means no spatial structure - no cascades, no defect clusters, no
    dislocation microstructure evolving under its own damage. Sink strengths are
    entered as constants when in reality they grow with dose. Treat the output as
    a trend with dose rate and temperature, not as a prediction of swelling in a
    specific alloy.

    Very stiff: recombination is fast, sink absorption slow, and at low
    temperature vacancies barely move at all. Use ros2.
    """

    TYPE = "defects"
    LABEL = "Defect kinetics"
    CATEGORY = "Solid state"
    DESCRIPTION = "Vacancy/interstitial rate theory with recombination and sinks."
    INPUTS = (
        Port("defect_rate", "dpa_rate", "dpa/s", default=0.0,
             help="Frenkel pair production per atom per second."),
        Port("T", "temperature", "K", default=573.0),
    )
    OUTPUTS = (
        Port("Cv", "fraction", "at.frac"), Port("Ci", "fraction", "at.frac"),
        Port("recombined", "fraction", "at.frac"),
        Port("v_to_sinks", "fraction", "at.frac"),
        Port("supersaturation", "fraction", ""),
    )
    PARAMS = (
        Param("Dv0", "Vacancy D0", default=1e-5, unit="m2/s", minimum=0.0),
        Param("Emv", "Vacancy migration energy", default=1.3, unit="eV"),
        Param("Di0", "Interstitial D0", default=1e-7, unit="m2/s", minimum=0.0),
        Param("Emi", "Interstitial migration energy", default=0.3, unit="eV"),
        Param("r_iv", "Recombination radius", default=5e-10, unit="m", minimum=0.0),
        Param("omega", "Atomic volume", default=1.18e-29, unit="m3", minimum=1e-32),
        Param("kv2", "Vacancy sink strength", default=1e14, unit="1/m2", minimum=0.0),
        Param("ki2", "Interstitial sink strength", default=1.05e14, unit="1/m2",
              minimum=0.0, help="Usually a few percent above the vacancy value - "
                                "that bias is what makes voids grow."),
        Param("Cv_thermal", "Thermal vacancy fraction", default=0.0, minimum=0.0,
              help="Equilibrium concentration the lattice returns to. 0 disables it."),
    )
    FEEDTHROUGH = ("recombined", "v_to_sinks")

    def state_names(self):
        return ["Cv", "Ci"]

    def initial_state(self):
        return [self.p("Cv_thermal"), 0.0]

    def _diffusivities(self, temperature):
        kt = BOLTZMANN_EV * max(temperature, 1.0)
        dv = self.p("Dv0") * math.exp(-self.p("Emv") / kt)
        di = self.p("Di0") * math.exp(-self.p("Emi") / kt)
        return dv, di

    def derivatives(self, t, y, u):
        cv, ci = max(y[0], 0.0), max(y[1], 0.0)
        dv, di = self._diffusivities(u["T"])
        k_iv = 4.0 * math.pi * self.p("r_iv") * (dv + di) / self.p("omega")
        production = max(u["defect_rate"], 0.0)
        recombination = k_iv * cv * ci
        sink_v = self.p("kv2") * dv * (cv - self.p("Cv_thermal"))
        sink_i = self.p("ki2") * di * ci
        return [production - recombination - sink_v,
                production - recombination - sink_i]

    def outputs(self, t, y, u):
        cv, ci = max(y[0], 0.0), max(y[1], 0.0)
        dv, di = self._diffusivities(u["T"])
        k_iv = 4.0 * math.pi * self.p("r_iv") * (dv + di) / self.p("omega")
        thermal = self.p("Cv_thermal")
        return {
            "Cv": cv, "Ci": ci,
            "recombined": k_iv * cv * ci,
            "v_to_sinks": self.p("kv2") * dv * max(cv - thermal, 0.0),
            "supersaturation": cv / thermal if thermal > 0 else float("nan"),
        }


@register
class Swelling(Block):
    """
    Void swelling and irradiation hardening as functions of accumulated dpa.

    Two empirical correlations, both standard in the fission materials
    literature and both only as good as the alloy they were fitted to:

        swelling      S = R * max(0, dpa - dpa_incubation)     [% volume]
        hardening     dSigma = alpha * M * mu * b * sqrt(N*d)

    Austenitic stainless steels swell at roughly 1 %/dpa after an incubation
    period of tens of dpa, and the incubation period is strongly temperature
    dependent with a peak near 0.4-0.5 of the melting temperature. Ferritic-
    martensitic steels are far more swelling-resistant. None of that temperature
    dependence is built in here: if you need it, drive the incubation dose from
    an Expression block reading a temperature.

    The hardening term is dispersed-barrier hardening, which saturates in reality
    and does not here.
    """

    TYPE = "swelling"
    LABEL = "Swelling and hardening"
    CATEGORY = "Solid state"
    DESCRIPTION = "Volume swelling and yield-strength increase against dpa."
    INPUTS = (
        Port("dpa", "dpa", "dpa", default=0.0),
        Port("defect_density", "density", "1/m3", default=0.0,
             help="Number density of the obstacles doing the hardening."),
    )
    OUTPUTS = (
        Port("swelling", "fraction", "%"),
        Port("linear_strain", "fraction", ""),
        Port("hardening", "stress", "MPa"),
        Port("yield_strength", "stress", "MPa"),
        Port("dbtt_shift", "temperature shift", "K"),
    )
    PARAMS = (
        Param("rate", "Swelling rate", default=1.0, unit="%/dpa", minimum=0.0),
        Param("incubation", default=20.0, unit="dpa", minimum=0.0),
        Param("alpha", "Barrier strength", default=0.3, minimum=0.0),
        Param("taylor", "Taylor factor", default=3.06, minimum=0.0),
        Param("shear_modulus", default=76.0, unit="GPa", minimum=0.0),
        Param("burgers", default=2.5e-10, unit="m", minimum=0.0),
        Param("defect_size", default=2e-9, unit="m", minimum=0.0),
        Param("yield0", "Unirradiated yield strength", default=250.0, unit="MPa"),
        Param("dbtt_per_mpa", "Transition shift per MPa of hardening",
              default=0.45, unit="K/MPa", minimum=0.0,
              help="The hardening-embrittlement correlation: the ductile-to-"
                   "brittle transition moves up in proportion to the yield "
                   "strength increase. Reported values for ferritic pressure-"
                   "vessel steels sit between about 0.4 and 0.7 K/MPa. It is "
                   "a fitted proportionality for hardening-dominated "
                   "embrittlement and says nothing about non-hardening "
                   "mechanisms such as phosphorus segregation to grain "
                   "boundaries, which shift the transition with no change in "
                   "yield strength at all."),
    )

    def outputs(self, t, y, u):
        excess = max(u["dpa"] - self.p("incubation"), 0.0)
        swelling = self.p("rate") * excess
        hardening = 0.0
        if u["defect_density"] > 0:
            hardening = (self.p("alpha") * self.p("taylor") *
                         self.p("shear_modulus") * 1e3 * self.p("burgers") *
                         math.sqrt(u["defect_density"] * self.p("defect_size")))
        return {
            "swelling": swelling,
            # A volume change of S% is a linear strain of (1+S/100)^(1/3) - 1.
            "linear_strain": (1.0 + swelling / 100.0) ** (1.0 / 3.0) - 1.0,
            "hardening": hardening,
            "yield_strength": self.p("yield0") + hardening,
            # Hardening-dominated embrittlement: the transition temperature
            # moves up with the yield strength, which is the correlation the
            # surveillance-capsule literature is built on. Zero hardening is
            # zero shift here, which is the assumption rather than a result -
            # a steel can embrittle without hardening at all.
            "dbtt_shift": self.p("dbtt_per_mpa") * hardening,
        }


@register
class Annealing(Block):
    """
    Thermal recovery of a damage population: first-order Arrhenius decay.

        dN/dt = production - N * nu * exp(-Ea / kT)

    One recovery stage with one activation energy. Real isochronal annealing
    curves show several distinct stages, each a different defect species becoming
    mobile at its own temperature; to model that, chain several of these blocks
    with different Ea.
    """

    TYPE = "annealing"
    LABEL = "Thermal annealing"
    CATEGORY = "Solid state"
    DESCRIPTION = "Damage that accumulates under irradiation and recovers with heat."
    INPUTS = (
        Port("production", "rate", "1/s", default=0.0),
        Port("T", "temperature", "K", default=300.0),
    )
    OUTPUTS = (Port("N", "fraction", ""), Port("recovery_rate", "rate", "1/s"),
               Port("recovered_fraction", "fraction", ""))
    PARAMS = (
        Param("nu", "Attempt frequency", default=1e13, unit="1/s", minimum=0.0),
        Param("Ea", "Recovery energy", default=1.0, unit="eV"),
        Param("N0", default=0.0, minimum=0.0),
    )
    FEEDTHROUGH = ("recovery_rate",)

    def state_names(self):
        return ["N", "produced"]

    def initial_state(self):
        return [self.p("N0"), 0.0]

    def _k(self, temperature):
        return self.p("nu") * math.exp(-self.p("Ea") /
                                       (BOLTZMANN_EV * max(temperature, 1.0)))

    def derivatives(self, t, y, u):
        n = max(y[0], 0.0)
        return [u["production"] - self._k(u["T"]) * n, u["production"]]

    def outputs(self, t, y, u):
        n = max(y[0], 0.0)
        produced = y[1] + self.p("N0")
        return {"N": n, "recovery_rate": self._k(u["T"]) * n,
                "recovered_fraction": (produced - n) / produced if produced > 0 else 0.0}


@register
class CarrierLifetime(Block):
    """
    Semiconductor carriers under irradiation: generation, recombination, and the
    permanent damage that shortens the lifetime.

        g       = dose_rate * density / E_ehp        electron-hole pairs per m3/s
        dn/dt   = g - n/tau
        1/tau   = 1/tau0 + K * fluence               (Messenger-Spratt)

    The second line is the one that matters for a detector or a solar cell: the
    prompt photocurrent recovers when the beam stops, the lifetime damage does
    not. K is the damage constant for the particle in question and varies by
    orders of magnitude between species and energies - a 1 MeV neutron equivalent
    fluence is the usual way to compare them.

    Silicon defaults: 3.6 eV per pair, 2329 kg/m3.
    """

    TYPE = "carriers"
    LABEL = "Carrier lifetime"
    CATEGORY = "Solid state"
    DESCRIPTION = "Excess carrier density and lifetime damage in a semiconductor."
    INPUTS = (
        Port("dose_rate", "dose_rate", "Gy/s", default=0.0),
        Port("fluence_rate", "flux", "1/cm2/s", default=0.0),
    )
    OUTPUTS = (
        Port("n", "density", "1/m3"), Port("tau", "time", "s"),
        Port("fluence", "fluence", "1/cm2"),
        Port("photocurrent_density", "current_density", "A/m2"),
    )
    PARAMS = (
        Param("E_ehp", "Energy per pair", default=3.6, unit="eV", minimum=0.1),
        Param("density", default=2329.0, unit="kg/m3", minimum=1e-9),
        Param("tau0", "Initial lifetime", default=1e-4, unit="s", minimum=1e-15),
        Param("K_tau", "Damage constant", default=1e-6, unit="cm2/s", minimum=0.0),
        Param("thickness", default=300e-6, unit="m", minimum=0.0,
              help="For turning a generation rate into a current density."),
    )
    FEEDTHROUGH = "none"

    def state_names(self):
        return ["n", "fluence"]

    def initial_state(self):
        return [0.0, 0.0]

    def _tau(self, fluence):
        return 1.0 / (1.0 / self.p("tau0") + self.p("K_tau") * max(fluence, 0.0))

    def _generation(self, u):
        energy_per_pair = self.p("E_ehp") * EV_JOULE
        return u["dose_rate"] * self.p("density") / energy_per_pair

    def derivatives(self, t, y, u):
        n = max(y[0], 0.0)
        return [self._generation(u) - n / self._tau(y[1]), u["fluence_rate"]]

    def outputs(self, t, y, u):
        n = max(y[0], 0.0)
        tau = self._tau(y[1])
        # Collected charge per unit area per second, if every pair in the
        # thickness is swept out.
        current = n / tau * self.p("thickness") * 1.602176634e-19
        return {"n": n, "tau": tau, "fluence": y[1],
                "photocurrent_density": current}


@register
class Diffusion1D(Block):
    """
    One species diffusing through a slab, by method of lines.

        dC/dt = D d2C/dx2 - C/tau + S

    with an Arrhenius diffusivity. Hydrogen or tritium through a wall, a dopant
    redistributing during an anneal, a corrosion product working inwards, oxygen
    ingress into a polymer. A first-order sink covers trapping or decay.

    Boundary conditions are a fixed concentration or a sealed face at each side.
    Constant D across the slab, one species, no coupling to stress or to the
    other species present.
    """

    TYPE = "diffusion1d"
    LABEL = "1-D diffusion"
    CATEGORY = "Solid state"
    DESCRIPTION = "A species diffusing through a slab, with Arrhenius mobility."
    INPUTS = (
        Port("C_left", "concentration", "mol/L", default=1.0),
        Port("C_right", "concentration", "mol/L", default=0.0),
        Port("T", "temperature", "K", default=300.0),
        Port("source", "production", "mol/L/s", default=0.0,
             help="Produced uniformly through the slab."),
    )
    OUTPUTS = (
        Port("C_first", "concentration", "mol/L"),
        Port("C_mid", "concentration", "mol/L"),
        Port("C_last", "concentration", "mol/L"),
        Port("inventory", "amount", "mol/L.m"),
        Port("flux_out", "flux", "mol/m2/s"),
    )
    PARAMS = (
        Param("n_nodes", kind="int", default=20, minimum=3, maximum=400),
        Param("thickness", default=1e-3, unit="m", minimum=1e-12),
        Param("D0", default=1e-7, unit="m2/s", minimum=0.0),
        Param("Ea", "Migration energy", default=0.5, unit="eV"),
        Param("tau_trap", "Trapping time constant", default=0.0, unit="s",
              minimum=0.0, help="0 disables the sink."),
        Param("C0", "Initial concentration", default=0.0),
        Param("left_bc", kind="choice", default="fixed", choices=["fixed", "sealed"]),
        Param("right_bc", kind="choice", default="fixed", choices=["fixed", "sealed"]),
    )
    FEEDTHROUGH = ("flux_out",)

    def configure(self):
        self._n = int(self.p("n_nodes"))
        self._dx = self.p("thickness") / self._n

    def state_names(self):
        return [f"C{i + 1}" for i in range(int(self.p("n_nodes")))]

    def initial_state(self):
        return [self.p("C0")] * int(self.p("n_nodes"))

    def _diffusivity(self, temperature):
        return self.p("D0") * math.exp(-self.p("Ea") /
                                       (BOLTZMANN_EV * max(temperature, 1.0)))

    def derivatives(self, t, y, u):
        n, dx = self._n, self._dx
        d = self._diffusivity(u["T"])
        coeff = d / (dx * dx)
        dy = [0.0] * n
        for i in range(n - 1):
            flow = coeff * (y[i] - y[i + 1])
            dy[i] -= flow
            dy[i + 1] += flow
        if self.p("left_bc") == "fixed":
            dy[0] += 2.0 * coeff * (u["C_left"] - y[0])
        if self.p("right_bc") == "fixed":
            dy[-1] += 2.0 * coeff * (u["C_right"] - y[-1])

        tau = self.p("tau_trap")
        source = u["source"]
        for i in range(n):
            dy[i] += source
            if tau > 0:
                dy[i] -= y[i] / tau
        return dy

    def outputs(self, t, y, u):
        d = self._diffusivity(u["T"])
        flux_out = 0.0
        if self.p("right_bc") == "fixed":
            flux_out = 2.0 * d * (y[-1] - u["C_right"]) / self._dx
        return {"C_first": y[0], "C_mid": y[len(y) // 2], "C_last": y[-1],
                "inventory": sum(y) * self._dx, "flux_out": flux_out}


# ===========================================================================
# Radiation transport and decay
# ===========================================================================

@register
class DecayChain(Block):
    """
    A radioactive decay chain, integrated rather than solved as Bateman.

    Nuclides are listed with their half-lives and starting inventories, and the
    chain is written as parent -> daughter lines with branching ratios. Because
    it is integrated with everything else, production can be time dependent - an
    activation source that switches on and off, which is exactly the case the
    closed-form Bateman solution cannot handle.

    Half-lives accept a unit suffix: 5.27 y, 12.7 h, 30 m, 100 s, or a bare
    number meaning seconds. A stable nuclide is written as 'stable'.
    """

    TYPE = "decay_chain"
    LABEL = "Decay chain"
    CATEGORY = "Radiation"
    DESCRIPTION = "Nuclide inventories and activities through a decay chain."
    INPUTS = (Port("production", "rate", "atoms/s", default=0.0,
                   help="Feeds the first nuclide listed."),)
    PARAMS = (
        Param("nuclides", kind="table",
              default="Mo99   = 65.94 h\nTc99m  = 6.007 h\nTc99   = stable",
              help="One 'name = half-life' per line. Units y, d, h, m, s; "
                   "'stable' for a stable end point."),
        Param("initial", kind="table", default="Mo99 = 1e12",
              help="'name = atoms' per line. Anything not listed starts empty."),
        Param("chain", kind="table", default="Mo99 -> Tc99m : 0.875\n"
                                             "Mo99 -> Tc99 : 0.125\n"
                                             "Tc99m -> Tc99 : 1.0",
              help="'parent -> daughter : branching ratio' per line."),
    )
    FEEDTHROUGH = "none"

    _UNITS = {"y": 3.15576e7, "d": 86400.0, "h": 3600.0, "m": 60.0, "s": 1.0}

    @classmethod
    def _half_life(cls, text, lineno):
        text = text.strip().lower()
        if text in ("stable", "inf", "-"):
            return float("inf")
        m = re.match(r"^([0-9.eE+\-]+)\s*([ydhms]?)$", text)
        if not m:
            raise SystemError(f"line {lineno}: {text!r} is not a half-life. Write "
                              "'6.007 h', '30 s' or 'stable'.")
        try:
            value = float(m.group(1))
        except ValueError:
            raise SystemError(f"line {lineno}: {m.group(1)!r} is not a number")
        return value * cls._UNITS.get(m.group(2) or "s", 1.0)

    def _nuclide_list(self):
        names = []
        for lineno, raw in enumerate((self.p("nuclides") or "").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, _, _ = line.partition("=")
            names.append(name.strip())
        return names

    def output_specs(self):
        ports = []
        for name in self._nuclide_list():
            ports.append(Port(name, "amount", "atoms"))
            ports.append(Port(f"{name}_Bq", "activity", "Bq"))
        ports.append(Port("total_Bq", "activity", "Bq"))
        return ports

    def configure(self):
        names, lambdas = [], []
        for lineno, raw in enumerate((self.p("nuclides") or "").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, sep, value = line.partition("=")
            if not sep:
                raise SystemError(f"line {lineno}: expected 'name = half-life'")
            name = name.strip()
            if name in names:
                raise SystemError(f"{name} is listed twice")
            half_life = self._half_life(value, lineno)
            names.append(name)
            lambdas.append(0.0 if math.isinf(half_life) else LN2 / half_life)
        if not names:
            raise NeedsInput("list at least one nuclide")
        index = {n: i for i, n in enumerate(names)}

        initial = [0.0] * len(names)
        for name, value in parse_pairs(self.p("initial"), "nuclide"):
            if name not in index:
                raise SystemError(f"{name!r} has a starting inventory but is not "
                                  "in the nuclide list")
            initial[index[name]] = value

        branches = []
        for lineno, raw in enumerate((self.p("chain") or "").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            body, _, ratio_text = line.partition(":")
            if "->" not in body:
                raise SystemError(f"line {lineno}: expected 'parent -> daughter : ratio'")
            parent, _, daughter = body.partition("->")
            parent, daughter = parent.strip(), daughter.strip()
            for who in (parent, daughter):
                if who not in index:
                    raise SystemError(f"line {lineno}: {who!r} is not in the "
                                      "nuclide list")
            try:
                ratio = float(ratio_text) if ratio_text.strip() else 1.0
            except ValueError:
                raise SystemError(f"line {lineno}: {ratio_text.strip()!r} is not a "
                                  "branching ratio")
            branches.append((index[parent], index[daughter], ratio))

        for i, name in enumerate(names):
            if lambdas[i] > 0:
                total = sum(r for p, _, r in branches if p == i)
                if total and abs(total - 1.0) > 1e-6:
                    raise SystemError(
                        f"the branching ratios out of {name} add up to {total:g}, "
                        "not 1. Add the missing branch or fix the ratios.")

        self._names, self._lambdas = names, lambdas
        self._initial, self._branches = initial, branches

    def state_names(self):
        return list(self._nuclide_list())

    def initial_state(self):
        return list(self._initial)

    def derivatives(self, t, y, u):
        n = len(y)
        dy = [0.0] * n
        for i in range(n):
            if self._lambdas[i] > 0:
                dy[i] -= self._lambdas[i] * max(y[i], 0.0)
        for parent, daughter, ratio in self._branches:
            dy[daughter] += ratio * self._lambdas[parent] * max(y[parent], 0.0)
        dy[0] += u["production"]
        return dy

    def outputs(self, t, y, u):
        out = {}
        total = 0.0
        for i, name in enumerate(self._names):
            atoms = max(y[i], 0.0)
            activity = self._lambdas[i] * atoms
            out[name] = atoms
            out[f"{name}_Bq"] = activity
            total += activity
        out["total_Bq"] = total
        return out


@register
class Attenuation(Block):
    """
    Beer-Lambert attenuation through a shield: I = I0 * exp(-mu * x) * B.

    Narrow-beam attenuation with an optional constant buildup factor. Real
    broad-beam geometry scatters photons back into the beam, and the buildup
    factor that corrects for it depends on energy, material and thickness - for
    anything load-bearing, transport the photons in Geant4 instead and use this
    block only for a first estimate.
    """

    TYPE = "attenuation"
    LABEL = "Shield attenuation"
    CATEGORY = "Radiation"
    DESCRIPTION = "Exponential attenuation with an optional buildup factor."
    INPUTS = (Port("incident", "signal", "", default=1.0),
              Port("thickness", "length", "cm", default=-1.0,
                   help="Negative means use the parameter instead."))
    OUTPUTS = (Port("transmitted", "signal", ""),
               Port("absorbed", "signal", ""),
               Port("transmission", "fraction", ""))
    PARAMS = (
        Param("mu", "Attenuation coefficient", default=0.1, unit="1/cm", minimum=0.0),
        Param("thickness", default=1.0, unit="cm", minimum=0.0),
        Param("buildup", default=1.0, minimum=1.0),
    )

    def outputs(self, t, y, u):
        thickness = u["thickness"] if u["thickness"] >= 0 else self.p("thickness")
        transmission = min(1.0, self.p("buildup") *
                           math.exp(-self.p("mu") * thickness))
        incident = u["incident"]
        return {"transmitted": incident * transmission,
                "absorbed": incident * (1.0 - transmission),
                "transmission": transmission}


@register
class DoseRateFromSource(Block):
    """
    Dose rate at a distance from a point gamma source, by specific gamma-ray
    constant: H = Gamma * A / d^2, with inverse-square falloff and optional
    shielding.

    A point source in air with no scatter. Close to an extended source, or in a
    room whose walls scatter, this underestimates - it is a planning number, not
    a survey.
    """

    TYPE = "source_dose"
    LABEL = "Point source dose rate"
    CATEGORY = "Radiation"
    DESCRIPTION = "Dose rate at a distance from an activity, by gamma constant."
    INPUTS = (Port("activity", "activity", "Bq", default=0.0),
              Port("distance", "length", "m", default=-1.0))
    OUTPUTS = (Port("dose_rate", "dose_rate", "Gy/s"),
               Port("dose_rate_uSv_h", "dose_rate", "uSv/h"))
    PARAMS = (
        Param("gamma_constant", default=1.3e-13, unit="Gy.m2/(Bq.s)",
              help="Specific gamma-ray constant. 1.3e-13 is roughly Co-60; "
                   "Cs-137 is about 5.9e-14."),
        Param("distance", default=1.0, unit="m", minimum=1e-6),
        Param("attenuation", "Shield transmission", default=1.0,
              minimum=0.0, maximum=1.0),
    )

    def outputs(self, t, y, u):
        distance = u["distance"] if u["distance"] > 0 else self.p("distance")
        rate = (self.p("gamma_constant") * max(u["activity"], 0.0) *
                self.p("attenuation") / (distance * distance))
        return {"dose_rate": rate, "dose_rate_uSv_h": rate * 1e6 * 3600.0}
