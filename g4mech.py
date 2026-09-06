"""
g4mech.py - mechanics, as domains sharing the model's state vector.

The catalog has described mechanics since it was written: thermal stress,
creep, fatigue, crack growth, with criteria (`yield_ss316`, `dbtt_limit`) and
material properties (`youngs_modulus`, `expansion`, `poisson_ratio`) already in
place and unused. Nothing computed any of it, so every question of the form
"does it survive" stopped at the temperature.

These are the textbook forms rather than a finite element solve, which is a
deliberate choice and not a placeholder: a lumped body has one temperature, so
the honest stress to compute from it is the one a uniform temperature change
produces against whatever restrains it. A stress field needs a mesh, and a mesh
needs an engine.

Why they are domains and not blocks
-----------------------------------
Creep strain over ten thousand hours next to a thermal transient in seconds is
the same stiffness problem the chemistry has, and for the same reason it wants
the same treatment: one state vector, one implicit solve. Creep also feeds back
- it relaxes the stress that drives it - and a feedback loop closed across a
macro step is a loop with a lag in the worst possible place.

How they connect
----------------
`stress_vm` is published as a *source*, not claimed as state. An elastic stress
is algebraic - it follows from the temperature at this instant, it is not
integrated - so the thing that computes it contributes it in the sources pass,
and creep, fatigue and crack growth read it in the derivatives pass at the same
substep. That ordering is the same one fission power and the heat balance use.

Being a source also means several things can contribute to it, and one does:
creep relaxation subtracts. So what gets *reported* as `stress_vm` is the sum,
read back the same way every other domain reads it - not the elastic term on
its own. Reporting the elastic term would have shown a stress that never came
down while creep, fatigue and crack growth were all working from one that did.

Where this stops being trustworthy is written on each class.
"""

import math

from g4domain import (Domain, GAS_CONSTANT, characteristic_length,
                      material_value, outer_area, port_name)


def _stress_state(model, y, region, u):
    """The stress a body is under this substep, in Pa, or 0 if nothing says."""
    return max(model.input(u, "stress_vm", region.name), 0.0)


# ===========================================================================
# Stress from a temperature change
# ===========================================================================

class ThermalStressFree(Domain):
    """
    A body free to expand: strain, and no stress from the expansion itself.

    Worth having rather than obviously trivial. It is the reference case that
    says how much of a stress is really thermal, it produces the strain a
    dimensional tolerance is checked against, and it is the correct model for a
    body that genuinely is unrestrained - a free-standing crucible, a fuel
    pellet with a gap still open.

    Any `applied_stress` stated as a load still reaches the mechanics through
    it, so a free body under an external pull is not a body under nothing.

    Not trustworthy where: the body is restrained at all. A pellet that has
    closed its gap onto the cladding is `constrained_1d`, and the difference is
    the whole answer.
    """

    ID = "thermal_stress.free_expansion"
    CAPABILITY, METHOD = "thermal_stress", "free_expansion"
    PROVIDES = ("stress_vm", "strain")
    REQUIRES = ("temperature", "applied_stress")
    PUBLISHES = ("stress_vm", "strain", "thermal_strain")
    # applied_stress and force arrive from outside, so the reported
    # stress has to be resolved after them.
    FEEDTHROUGH = ("stress_vm",)

    CONSTRAINT = 0.0

    def reference(self, region):
        stated = self.p("stress_free_temperature")
        if stated is not None:
            return float(stated)
        return float(region.temperature)

    def _terms(self, model, t, y, u, region):
        """(thermal strain, thermal stress, applied stress) for one body."""
        temperature = model.temperature(y, region.name)
        reference = self.reference(region)
        alpha = float(self.p("expansion",
                             material_value(region, "expansion", temperature,
                                            0.0)))
        strain = alpha * (temperature - reference)

        stress = 0.0
        if self.CONSTRAINT or self.p("constraint") is not None:
            modulus = float(self.p("youngs_modulus",
                                   material_value(region, "youngs_modulus",
                                                  temperature, 0.0)))
            nu = float(self.p("poisson_ratio",
                              material_value(region, "poisson_ratio",
                                             temperature, 0.3)))
            constraint = float(self.p("constraint", self.CONSTRAINT))
            # Biaxial restraint - a coating on a substrate, a wall held at its
            # edges - carries 1/(1-nu) more stress than a bar in a vice, which
            # is a 43% difference for steel and not a detail.
            if self.p("biaxial", True) and nu < 0.95:
                modulus = modulus / (1.0 - nu)
            stress = -constraint * modulus * strain

        applied = model.input(u, "applied_stress", region.name)
        force = model.input(u, "force", region.name)
        # A section that is being eaten away carries the same load on less
        # metal. Where something in the model is solving for `wall_loss` and a
        # wall thickness has been stated, the stress rises as the wall goes -
        # which is the loop that turns two slow mechanisms into one fast one.
        thinning = 1.0
        thickness = float(self.p("wall_thickness", 0.0))
        if thickness > 0:
            slot = model.find("wall_loss", region.name)
            if slot is not None:
                lost = max(y[slot], 0.0) / thickness
                thinning = 1.0 / max(1.0 - min(lost, 0.95), 0.05)
        if force:
            area = outer_area(region)
            # A force needs an area to become a stress. Half the outer surface
            # is the crude stand-in for a cross-section, and it is crude: state
            # `section_area` where the answer matters.
            section = float(self.p("section_area", 0.0)) or (0.5 * area)
            if section > 0:
                applied += force / section
        return strain, stress, applied * thinning

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            strain, thermal, applied = self._terms(model, t, y, u, region)
            total = thermal + applied
            # Von Mises of a uniaxial or equibiaxial state is the magnitude.
            # Sign is kept separately because crack growth only cares about the
            # tensile part and compression closes a crack rather than driving
            # it.
            model.contribute("stress_vm", region.name, abs(total))
            model.contribute("strain", region.name, strain)
            model.contribute("stress_signed", region.name, total)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            strain, _thermal, _applied = self._terms(model, t, y, u, region)
            # The total everything contributed, not this domain's own term.
            # Creep relaxation subtracts from `stress_vm`, and reporting only
            # the elastic part would have shown a stress that never came down
            # while creep, fatigue and crack growth were all reading one that
            # did. Two numbers for the same quantity is the failure this app is
            # most prone to, and it does not stop being one because both are
            # arithmetically correct.
            out[port_name("stress_vm", region.name)] = \
                max(model.input(u, "stress_vm", region.name), 0.0)
            out[port_name("strain", region.name)] = strain
            out[port_name("thermal_strain", region.name)] = strain


class ThermalStressConstrained(ThermalStressFree):
    """
    A body restrained against its own expansion.

        sigma = -c * E * alpha * (T - T_ref) / (1 - nu)

    with `c` from 0 (free) to 1 (rigidly held). Heating something that cannot
    grow puts it in compression; cooling it puts it in tension, which is why a
    weld cracks on the way down rather than on the way up.

    The 1/(1-nu) is for biaxial restraint - a layer bonded to a substrate, a
    vessel wall held by its own hoop. Set `biaxial=False` for a bar in a vice.

    Not trustworthy where: a gradient inside the body is the load. The classic
    thermal shock stress is E*alpha*dT/(1-nu) across the *thickness*, and a
    lumped body has no thickness to have a gradient across. Split it into
    layers and this becomes right again, because then the difference between
    two bodies' temperatures is a real difference. Also elastic only: past
    yield the real stress stops here and the strain goes on, and nothing below
    knows that unless creep is on.
    """

    ID = "thermal_stress.constrained_1d"
    CAPABILITY, METHOD = "thermal_stress", "constrained_1d"
    PUBLISHES = ("stress_vm", "strain", "thermal_strain", "yield_margin")
    FEEDTHROUGH = ("stress_vm", "yield_margin")
    CONSTRAINT = 1.0

    def publish(self, model, t, y, u, out):
        super().publish(model, t, y, u, out)
        for region in self.regions(model):
            temperature = model.temperature(y, region.name)
            yield_strength = float(self.p("yield_strength",
                                          material_value(region,
                                                         "yield_strength",
                                                         temperature, 0.0)))
            if yield_strength > 0:
                # Against the same total `stress_vm` the rest of the model
                # reads, so a margin cannot disagree with the stress beside it.
                stress = out.get(port_name("stress_vm", region.name), 0.0)
                out[port_name("yield_margin", region.name)] = \
                    yield_strength / max(abs(stress), 1.0)


# ===========================================================================
# Creep
# ===========================================================================

class CreepNorton(Domain):
    """
    Secondary creep by the Norton-Bailey power law.

        de/dt = A * (sigma / sigma_ref)^n * exp(-Q / R T)

    Three numbers decide a component's life at temperature and none of them can
    be derived: A, n and Q are fits to creep tests on that alloy in that heat
    treatment. The defaults here are for austenitic stainless in the 800-1000 K
    range and are a starting point rather than a datasheet.

    It relaxes what drives it. Where a body is displacement-controlled - held
    to a fixed strain by something stiffer - creep strain replaces elastic
    strain and the stress falls. That is `relaxation=True`, and it is the
    difference between a bolt that stays tight and one that does not.

    Not trustworthy where: primary creep matters (the first few percent of
    life, where the rate is falling and this says it is constant), where
    tertiary creep has started (the rate accelerates into rupture and this does
    not), or outside the stress range the fit came from - a power law
    extrapolated down two decades in stress is a guess with a curve through it.
    """

    ID = "creep.norton"
    CAPABILITY, METHOD = "creep", "norton"
    PROVIDES = ("creep_strain", "strain_rate")
    REQUIRES = ("stress_vm", "temperature")
    PUBLISHES = ("creep_rate", "stress_relaxation")
    # the stress it reads is contributed, not owned
    FEEDTHROUGH = ("creep_rate",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "creep_strain", region.name, ["eps_cr"], [0.0])

    def rate(self, model, y, region, u):
        stress = _stress_state(model, y, region, u)
        if stress <= 0:
            return 0.0
        temperature = max(model.temperature(y, region.name), 1.0)
        a = float(self.p("A", 1e-10))
        n = float(self.p("n", 5.0))
        q = float(self.p("Q", 280e3))
        reference = float(self.p("sigma_ref", 1e6))     # so sigma is in MPa
        try:
            return a * (stress / reference) ** n * math.exp(-q / (GAS_CONSTANT
                                                                  * temperature))
        except (OverflowError, ValueError):
            return 0.0

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("creep_strain", region.name)
            if slot is None:
                continue
            dy[slot] += self.rate(model, y, region, u)

    def sources(self, model, t, y, u):
        """Creep strain that replaces elastic strain unloads the body."""
        if not self.p("relaxation", False):
            return
        for region in self.regions(model):
            slot = model.find("creep_strain", region.name)
            if slot is None:
                continue
            temperature = model.temperature(y, region.name)
            modulus = float(self.p("youngs_modulus",
                                   material_value(region, "youngs_modulus",
                                                  temperature, 0.0)))
            if modulus <= 0:
                continue
            model.contribute("stress_vm", region.name,
                             -modulus * max(y[slot], 0.0))

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("creep_strain", region.name)
            if slot is None:
                continue
            out[port_name("creep_rate", region.name)] = \
                self.rate(model, y, region, u)
            temperature = model.temperature(y, region.name)
            modulus = material_value(region, "youngs_modulus", temperature, 0.0)
            out[port_name("stress_relaxation", region.name)] = \
                modulus * max(y[slot], 0.0)


class CreepLarsonMiller(Domain):
    """
    Time to rupture by the Larson-Miller parameter, consumed as life fraction.

        LMP = T * (C + log10 t_r)          t_r in hours
        LMP = a - b * log10(sigma / MPa)   the usual straight-line fit
        d(life)/dt = 1 / t_r(sigma, T)     Robinson's rule

    This answers the question creep strain does not: not "how far has it
    stretched" but "how much of its life has it used", which is what an
    inspection interval is written against. Because it integrates a rate, a
    varying duty cycle is handled correctly - an hour at 900 K and an hour at
    950 K spend different fractions, and the sum is what matters.

    Not trustworthy where: the fit is extrapolated. Larson-Miller collapses
    decades of test data onto one line and the line is only a line over the
    range tested; past it, and especially at low stress where a different
    mechanism takes over, it is optimistic. Robinson's rule also assumes damage
    accumulates independently of order, and it does not - a hot excursion early
    does more harm than the same excursion late.
    """

    ID = "creep.larson_miller"
    CAPABILITY, METHOD = "creep", "larson_miller"
    PROVIDES = ("creep_life_fraction",)
    REQUIRES = ("stress_vm", "temperature")
    PUBLISHES = ("time_to_rupture",)
    FEEDTHROUGH = ("time_to_rupture",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "creep_life_fraction", region.name,
                        ["life"], [0.0])

    def rupture_seconds(self, model, y, region, u):
        stress = _stress_state(model, y, region, u)
        temperature = max(model.temperature(y, region.name), 1.0)
        if stress <= 0:
            return float("inf")
        a = float(self.p("lmp_a", 30000.0))
        b = float(self.p("lmp_b", 5000.0))
        constant = float(self.p("C", 20.0))
        lmp = a - b * math.log10(max(stress, 1.0) / 1e6)
        exponent = lmp / temperature - constant
        if exponent > 300:
            return float("inf")
        if exponent < -30:
            return 1e-6
        return 3600.0 * (10.0 ** exponent)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("creep_life_fraction", region.name)
            if slot is None:
                continue
            life = self.rupture_seconds(model, y, region, u)
            if life > 0 and life != float("inf"):
                dy[slot] += 1.0 / life

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("creep_life_fraction", region.name) is None:
                continue
            life = self.rupture_seconds(model, y, region, u)
            out[port_name("time_to_rupture", region.name)] = \
                min(life, 1e30)


# ===========================================================================
# Fatigue and cracks
# ===========================================================================

class FatigueMiner(Domain):
    """
    Cycles spent, by Basquin and Miner.

        N_f    = 0.5 * (sigma_a / sigma_f)^(1/b)      b negative, ~ -0.1
        d(usage)/dt = cycles_per_second / N_f

    Usage of 1 means the life is spent. Because it is a rate, a duty cycle
    whose amplitude changes as the model runs is integrated correctly rather
    than binned afterwards, which is the one thing this form does better than a
    hand calculation.

    Where the amplitude comes from is stated, not counted. Give
    `stress_amplitude` and `cycles_per_second` and it uses them; leave the
    amplitude out and it takes `amplitude_fraction` of the current mean stress,
    which is the standard screening assumption for a pulsating load.

    Not trustworthy where: the load is irregular. There is no rainflow counting
    here - a real spectrum has to be reduced to an amplitude and a rate before
    it arrives, and the reduction is where the engineering judgement lives.
    Miner's rule itself is order independent and known to be non-conservative
    for a spectrum with occasional large cycles. Mean stress is handled by
    Goodman only if `ultimate_strength` is set.
    """

    ID = "fatigue.miner"
    CAPABILITY, METHOD = "fatigue", "miner"
    PROVIDES = ("fatigue_usage",)
    REQUIRES = ("stress_vm", "turbulence")
    PUBLISHES = ("cycles_to_failure",)
    FEEDTHROUGH = ("cycles_to_failure",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "fatigue_usage", region.name, ["usage"], [0.0])

    def amplitude(self, model, y, region, u):
        stated = self.p("stress_amplitude")
        if stated is not None:
            return float(stated)
        mean = _stress_state(model, y, region, u)
        # A load that fluctuates because the flow around it does. Reading the
        # turbulence intensity another domain computed is what lets a blade in
        # a wake see a rougher load than one in clean air - the mean thrust
        # there is *lower*, so a model taking a fixed fraction of the mean
        # reports less damage in the wake, which has the wrong sign.
        if self.p("amplitude_from") == "turbulence":
            gust = float(self.p("gust_factor", 3.0))
            return gust * model.input(u, "turbulence", region.name) * mean
        return float(self.p("amplitude_fraction", 0.5)) * mean

    def cycles_to_failure(self, model, y, region, u):
        amplitude = self.amplitude(model, y, region, u)
        if amplitude <= 0:
            return float("inf")
        temperature = model.temperature(y, region.name)
        coefficient = float(self.p("sigma_f", 0.0)) or \
            1.5 * material_value(region, "yield_strength", temperature, 2e8)
        ultimate = float(self.p("ultimate_strength", 0.0))
        if ultimate > 0:
            mean = _stress_state(model, y, region, u)
            # Goodman: a tensile mean stress makes the same swing worse.
            factor = 1.0 - min(max(mean / ultimate, 0.0), 0.95)
            amplitude = amplitude / max(factor, 0.05)
        exponent = float(self.p("b", -0.1))
        if exponent >= 0:
            return float("inf")
        try:
            cycles = 0.5 * (amplitude / coefficient) ** (1.0 / exponent)
        except (OverflowError, ValueError, ZeroDivisionError):
            return float("inf")
        return max(cycles, 1.0)

    def derivatives(self, model, t, y, dy, u):
        frequency = float(self.p("cycles_per_second", 0.0))
        if frequency <= 0:
            return
        for region in self.regions(model):
            slot = model.find("fatigue_usage", region.name)
            if slot is None:
                continue
            cycles = self.cycles_to_failure(model, y, region, u)
            if cycles and cycles != float("inf"):
                dy[slot] += frequency / cycles

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("fatigue_usage", region.name) is None:
                continue
            out[port_name("cycles_to_failure", region.name)] = \
                min(self.cycles_to_failure(model, y, region, u), 1e30)


class CrackParis(Domain):
    """
    A crack growing under cyclic load, by Paris.

        dK     = dsigma * Y * sqrt(pi a)
        da/dN  = C * dK^m          above the threshold, zero below
        da/dt  = f * da/dN

    Started from `a0`, which is not a measurement of a crack anybody found -
    it is the largest crack the inspection could have missed, which is what a
    damage tolerance case is actually built on.

    It reports the stress intensity beside the length, because the length on
    its own says nothing: a crack is dangerous when K reaches the toughness,
    and where that happens depends on the stress as much as on the size.

    Not trustworthy where: the geometry factor Y is wrong. Y is 1.12 for an
    edge crack in a wide plate and goes to several for a crack at a hole or in
    a thin section, and nothing here works it out - it is a stated number and
    it is the largest source of error in the answer. Also long-crack data only:
    short cracks grow below the threshold this model stops at. Retardation
    after an overload is ignored, which is conservative.
    """

    ID = "crack_growth.paris"
    CAPABILITY, METHOD = "crack_growth", "paris"
    PROVIDES = ("crack_length",)
    REQUIRES = ("stress_vm", "dpa")
    PUBLISHES = ("stress_intensity", "toughness_margin", "toughness")
    FEEDTHROUGH = ("stress_intensity", "toughness_margin")

    def claim(self, model):
        a0 = float(self.p("a0", 1e-3))
        for region in self.regions(model):
            model.claim(self, "crack_length", region.name, ["a"], [a0])

    def _range(self, model, y, region, u):
        stated = self.p("stress_range")
        if stated is not None:
            return float(stated)
        return float(self.p("range_fraction", 1.0)) * \
            _stress_state(model, y, region, u)

    def intensity(self, model, y, region, u, length=None):
        if length is None:
            slot = model.find("crack_length", region.name)
            length = y[slot] if slot is not None else 0.0
        length = max(length, 1e-9)
        shape = float(self.p("Y", 1.12))
        return self._range(model, y, region, u) * shape * math.sqrt(math.pi *
                                                                    length)

    def derivatives(self, model, t, y, dy, u):
        frequency = float(self.p("cycles_per_second", 0.0))
        if frequency <= 0:
            return
        coefficient = float(self.p("C", 1e-12))     # m/cycle at dK in MPa.m^0.5
        exponent = float(self.p("m", 3.0))
        threshold = float(self.p("dK_threshold", 5e6))
        limit = self.p("max_length")
        for region in self.regions(model):
            slot = model.find("crack_length", region.name)
            if slot is None:
                continue
            ceiling = float(limit) if limit is not None else \
                2.0 * characteristic_length(region)
            if ceiling > 0 and y[slot] >= ceiling:
                continue                    # through-wall; it has failed
            dk = self.intensity(model, y, region, u)
            if dk <= threshold:
                continue
            try:
                growth = coefficient * (dk / 1e6) ** exponent
            except (OverflowError, ValueError):
                continue
            dy[slot] += frequency * growth

    def toughness(self, model, y, region):
        """
        Fracture toughness now, after whatever irradiation has done to it.

        Embrittlement is the reason a vessel's life is a question at all: the
        flaw barely grows over forty years, and what closes the margin is the
        toughness coming down to meet it. A crack model with a constant
        toughness cannot see that, and reports a forty-year-old vessel as being
        in the same condition as a new one.

        `toughness_per_dpa` is the fractional loss per dpa. It is a fit to a
        surveillance programme, not anything derivable, and it is the number
        the whole answer turns on.
        """
        base = float(self.p("fracture_toughness", 100e6))
        per_dpa = float(self.p("toughness_per_dpa", 0.0))
        if per_dpa <= 0:
            return base
        slot = model.find("dpa", region.name)
        if slot is None:
            return base
        floor = float(self.p("toughness_floor", 0.15))
        return base * max(1.0 - per_dpa * max(y[slot], 0.0), floor)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("crack_length", region.name)
            if slot is None:
                continue
            dk = self.intensity(model, y, region, u)
            toughness = self.toughness(model, y, region)
            out[port_name("stress_intensity", region.name)] = dk
            out[port_name("toughness", region.name)] = toughness
            out[port_name("toughness_margin", region.name)] = \
                toughness / max(dk, 1.0)


DOMAINS = [ThermalStressFree, ThermalStressConstrained, CreepNorton,
           CreepLarsonMiller, FatigueMiner, CrackParis]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
