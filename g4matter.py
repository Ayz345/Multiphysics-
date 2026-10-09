"""
g4matter.py - what matter does to itself over time.

Corrosion, combustion, melting, transformation, grain growth, gas release and
ablation. What these have in common is that they are all *the material changing*
rather than the material responding: a temperature is a response and goes away
when the heat does, while an oxide layer, a burnt fuel, a coarsened grain and a
receded surface are all one-way and all remember.

That is why they belong in the state vector rather than beside it. Each one is
slow compared with the heat balance and fast compared with the mission, and
each one feeds back into the thing that drives it - an oxide insulates, a burn
heats, melting absorbs, ablation carries heat away by leaving.

Every model here is a lumped, single-mechanism form. Each says on itself where
that stops being enough.
"""

import math

from g4domain import (BODY, Domain, FARADAY, GAS_CONSTANT,
                      STEFAN_BOLTZMANN, characteristic_length, outer_area,
                      port_name)


def _species_index(model, name):
    try:
        return model.species.index(name)
    except (ValueError, AttributeError):
        return None


# ===========================================================================
# Corrosion
# ===========================================================================

class CorrosionParabolic(Domain):
    """
    An oxide layer that grows and then slows itself down.

        dx/dt = kp / (2x + kp/k_lin)
        kp    = kp0 * exp(-Q / R T)        diffusion through the scale
        k_lin = k0_lin * exp(-Q_lin / R T) the reaction at the surface

    The Deal-Grove form rather than the bare parabolic one. Parabolic is what
    the scale does once it is a barrier: every angstrom grown makes the next
    slower, because the reactant has further to diffuse. But the first
    monolayers have nothing to diffuse through, so the bare law says the very
    first instant grows infinitely fast - which is wrong physically and, in an
    integrator, is a singularity that drags the whole model's step size down to
    microseconds. Both problems have the same fix: the surface reaction is the
    other resistance in series, and it is finite at zero thickness.

    Set `k_linear` high and this is parabolic throughout - steam on zirconium
    before breakaway, chromia on stainless, alumina on a superalloy. Set it low
    and the scale never protects, which is the fluoride-salt and molten-metal
    case: linear loss for ever.

    Metal loss follows from the thickness through the Pilling-Bedworth ratio:
    an oxide is bulkier than the metal it consumed, so the wall lost is always
    less than the scale grown, and using the scale thickness as the wall loss
    overstates the damage by two or three times.

    Not trustworthy where: the scale stops protecting *part way through*.
    Breakaway oxidation and spallation on thermal cycling are transitions, and
    a transition is not in this model - it will happily extrapolate whichever
    regime it started in. Nor does it know that a scale which cracks lets the
    clock start again.
    """

    ID = "corrosion.parabolic"
    CAPABILITY, METHOD = "corrosion", "parabolic"
    PROVIDES = ("oxide_thickness", "wall_loss")
    REQUIRES = ("temperature",)
    PUBLISHES = ("corrosion_rate",)

    def claim(self, model):
        seed = float(self.p("x0", 0.0))
        for region in self.regions(model):
            model.claim(self, "oxide_thickness", region.name, ["x"], [seed])
            model.claim(self, "wall_loss", region.name, ["loss"], [0.0])

    def growth(self, model, y, region):
        slot = model.find("oxide_thickness", region.name)
        if slot is None:
            return 0.0
        temperature = max(model.temperature(y, region.name), 1.0)
        kp0 = float(self.p("kp0", 1e-6))            # m2/s prefactor
        q = float(self.p("Q", 140e3))               # J/mol
        try:
            kp = kp0 * math.exp(-q / (GAS_CONSTANT * temperature))
        except (OverflowError, ValueError):
            return 0.0
        if kp <= 0:
            return 0.0
        # The surface reaction, in series with the diffusion. Its default is
        # fast enough to be invisible after the first micron and finite enough
        # to keep the first instant from being infinite.
        linear0 = float(self.p("k_linear", 1e-3))   # m/s prefactor
        q_linear = float(self.stated_or("Q_linear", q))
        try:
            k_linear = linear0 * math.exp(-q_linear / (GAS_CONSTANT
                                                       * temperature))
        except (OverflowError, ValueError):
            k_linear = 0.0
        if k_linear <= 0:
            return 0.0
        thickness = max(y[slot], 0.0)
        return kp / (2.0 * thickness + kp / k_linear)

    def derivatives(self, model, t, y, dy, u):
        pbr = max(float(self.p("pilling_bedworth", 1.6)), 1e-6)
        for region in self.regions(model):
            slot = model.find("oxide_thickness", region.name)
            loss = model.find("wall_loss", region.name)
            if slot is None:
                continue
            rate = self.growth(model, y, region)
            dy[slot] += rate
            if loss is not None:
                dy[loss] += rate / pbr

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("oxide_thickness", region.name) is None:
                continue
            out[port_name("corrosion_rate", region.name)] = \
                self.growth(model, y, region)


class CorrosionElectrochemical(Domain):
    """
    Metal dissolving at a mixed potential, by Tafel and a limiting current.

        i_corr = min( i_activation , i_limiting )
        i_activation = i0 * exp(2.303 * eta / beta)
        i_limiting   = n F D C / delta          the cathodic reactant runs out
        dx/dt = i_corr * M / (n F rho)          Faraday's law

    Wet corrosion, unlike dry oxidation, is usually limited by how fast the
    oxidant arrives rather than by how fast the metal wants to leave - which is
    why stirring a solution changes the rate and heating it sometimes does not.
    Both branches are here and the smaller one wins.

    The sign is not fixed. A negative current plates metal on instead of taking
    it off, which is the same equation and the same limiting behaviour - and a
    limiting-current-controlled deposit is exactly the condition that grows
    dendrites rather than a flat film.

    Not trustworthy where: passivity decides the answer. A real passive metal
    sits at a current a thousand times below the Tafel line until the film
    breaks down, and this has no film. It does not do pitting, crevices, or
    galvanic couples between bodies. Where a `moles` inventory exists the
    oxidant is consumed from it and depletion is real; otherwise the
    concentration is held at what you stated.
    """

    ID = "corrosion.electrochemical"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"density": BODY}
    CAPABILITY, METHOD = "corrosion", "electrochemical"
    PROVIDES = ("wall_loss",)
    REQUIRES = ("temperature", "moles")
    PUBLISHES = ("current_density", "corrosion_rate")

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "wall_loss", region.name, ["loss"], [0.0])

    def _oxidant_region(self, model, region):
        """
        Where the reactant comes from.

        Not from inside the metal, in general. Oxygen dissolves in the water
        beside the pipe, lithium arrives through the electrolyte beside the
        anode - the reactant lives in the *other* body, and reading it from the
        corroding one gives a concentration of zero and a rate of nothing,
        which looks exactly like a metal that does not corrode.

        Defaults to the body itself, which is right for a fluid corroding its
        own container wall.
        """
        named = self.p("oxidant_body", "")
        if named:
            other = model.region(named)
            if other is not None:
                return other
        return region

    def concentration(self, model, y, region):
        """Oxidant concentration in mol/m3, from the inventory if there is one."""
        name = self.p("oxidant", "Dissolved oxygen")
        index = _species_index(model, name)
        source = self._oxidant_region(model, region)
        base = model.find("moles", source.name)
        if index is not None and base is not None:
            litres = source.volume_litres()
            if litres > 0:
                return max(y[base + index], 0.0) / litres * 1000.0
        return float(self.p("oxidant_concentration", 0.26))    # mol/m3, air-sat

    def current(self, model, y, region, u):
        temperature = max(model.temperature(y, region.name), 1.0)
        i0 = float(self.p("i0", 1e-3))              # A/m2
        eta = float(self.p("overpotential", 0.1))   # V
        beta = float(self.p("tafel_slope", 0.12))   # V/decade
        try:
            activation = i0 * math.exp(2.302585 * eta / max(beta, 1e-6))
        except OverflowError:
            activation = 1e12
        # Arrhenius on the exchange current, which is where most of the
        # temperature dependence of a wet corrosion rate actually lives.
        q = float(self.p("Q", 40e3))
        activation *= math.exp(-q / GAS_CONSTANT * (1.0 / temperature
                                                    - 1.0 / 298.15))

        n = float(self.p("n", 4.0))
        diffusivity = float(self.p("D", 2e-9))      # m2/s
        layer = max(float(self.p("boundary_layer", 100e-6)), 1e-9)
        limiting = n * FARADAY * diffusivity * self.concentration(model, y,
                                                                  region) / layer
        sign = -1.0 if self.p("plating", False) else 1.0
        return sign * min(activation, limiting)

    def rate(self, model, y, region, u):
        """Metres of metal per second, positive for loss."""
        current = self.current(model, y, region, u)
        n = float(self.p("n_metal", 2.0))
        molar = float(self.p("molar_mass", 0.0)) or \
            region.mean_molar_mass() * 1e-3          # g/mol -> kg/mol
        density = max(region.density() * 1000.0, 1.0)
        return current * molar / (n * FARADAY * density)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("wall_loss", region.name)
            if slot is None:
                continue
            dy[slot] += self.rate(model, y, region, u)

        # Consuming the oxidant is what makes a closed system stop corroding.
        name = self.p("oxidant", "Dissolved oxygen")
        index = _species_index(model, name)
        if index is None:
            return
        n = float(self.p("n", 4.0))
        for region in self.regions(model):
            # Consumed from wherever it came from, which is what makes a closed
            # system stop corroding once the oxidant is gone.
            source = self._oxidant_region(model, region)
            base = model.find("moles", source.name)
            if base is None:
                continue
            area = float(self.p("area", 0.0)) or outer_area(region)
            flux = self.current(model, y, region, u) * area / (n * FARADAY)
            if y[base + index] > 0 or flux < 0:
                dy[base + index] -= flux

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("wall_loss", region.name) is None:
                continue
            out[port_name("current_density", region.name)] = \
                self.current(model, y, region, u)
            out[port_name("corrosion_rate", region.name)] = \
                self.rate(model, y, region, u)


# ===========================================================================
# Combustion and exothermic decomposition
# ===========================================================================

class CombustionGlobal(Domain):
    """
    One global reaction step that consumes a fuel and gives out heat.

        rate = A * [F]^a * [O]^b * exp(-Ea / R T)      mol/L/s
        heat = rate * volume * dH                      W

    Deliberately not a mechanism. A single Arrhenius step with fitted orders is
    what a system-level code uses for a fire, a runaway or a furnace, because
    what matters at that level is how fast the energy comes out and whether the
    heat balance can carry it away - and those are set by the overall rate, not
    by which radical did it.

    It is the same equation for a flame and for a battery cell tearing itself
    apart, which is the point: `oxidiser` may be left empty, and then this is a
    unimolecular decomposition whose fuel is the electrolyte and whose heat has
    nowhere to go. Runaway is not a special mode here - it is what this ODE does
    on its own when the heat generated outruns the heat removed.

    Not trustworthy where: ignition timing or emissions are the question. A
    global step has no radical pool, so it cannot predict an induction time, an
    extinction limit, a flame position or any species that is not in it. Use
    `detailed` with a chemistry engine for those. Also there is no mixing model:
    reactants are assumed perfectly mixed inside a body, which for a fire is
    the assumption that is usually wrong.
    """

    ID = "combustion.global_rate"
    CAPABILITY, METHOD = "combustion", "global_rate"
    PROVIDES = ("heat_source", "moles")
    REQUIRES = ("temperature", "moles")
    PUBLISHES = ("reaction_rate",)

    def rate(self, model, y, region):
        """mol of fuel per second in this body."""
        base = model.find("moles", region.name)
        if base is None:
            return 0.0
        litres = region.volume_litres()
        if litres <= 0:
            return 0.0
        fuel = _species_index(model, self.p("fuel", ""))
        if fuel is None:
            return 0.0
        temperature = max(model.temperature(y, region.name), 1.0)
        a = float(self.p("A", 1e10))
        ea = float(self.p("Ea", 120e3))
        try:
            rate = a * math.exp(-ea / (GAS_CONSTANT * temperature))
        except (OverflowError, ValueError):
            return 0.0
        rate *= max(y[base + fuel], 0.0) / litres ** float(self.p("order_fuel", 1.0))
        oxidiser = _species_index(model, self.p("oxidiser", ""))
        if oxidiser is not None:
            order = float(self.p("order_oxidiser", 1.0))
            concentration = max(y[base + oxidiser], 0.0) / litres
            rate *= concentration ** order if concentration > 0 else 0.0
        return max(rate * litres, 0.0)              # mol/s

    def sources(self, model, t, y, u):
        heat = float(self.p("heat_of_reaction", 400e3))     # J per mol of fuel
        for region in self.regions(model):
            burn = self.rate(model, y, region)
            if burn > 0:
                model.contribute("heat_source", region.name, burn * heat)

    def derivatives(self, model, t, y, dy, u):
        fuel = _species_index(model, self.p("fuel", ""))
        oxidiser = _species_index(model, self.p("oxidiser", ""))
        product = _species_index(model, self.p("product", ""))
        stoichiometry = float(self.p("oxidiser_per_fuel", 1.0))
        yield_product = float(self.p("product_per_fuel", 1.0))
        for region in self.regions(model):
            base = model.find("moles", region.name)
            if base is None or fuel is None:
                continue
            burn = self.rate(model, y, region)
            if burn <= 0:
                continue
            dy[base + fuel] -= burn
            if oxidiser is not None:
                dy[base + oxidiser] -= burn * stoichiometry
            if product is not None:
                dy[base + product] += burn * yield_product

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            out[port_name("reaction_rate", region.name)] = \
                self.rate(model, y, region)


# ===========================================================================
# Melting, transforming, coarsening
# ===========================================================================

class PhaseChangeEnthalpy(Domain):
    """
    Melting and freezing, by apparent heat capacity.

        f       = (T - T_solidus) / (T_liquidus - T_solidus)   clipped to [0,1]
        c_eff   = c + L / (T_liquidus - T_solidus)             inside the range

    Latent heat is not a small correction. Aluminium's heat of fusion is worth
    about 400 K of sensible heat; a model without it walks straight through the
    melting point at the wrong speed and arrives somewhere that never happens.

    This is the one domain that reads what the other domains produced rather
    than only the state, because the correction is to dT/dt itself. It is
    ordered last for that reason - see `Domain.LATE` - and it adds a term
    rather than replacing one, so several heat paths still sum as they should.

    The fraction itself is *not* integrated. In this method f is a function of
    temperature and nothing else, so solving for it separately would be solving
    for something already determined - and it went wrong exactly the way that
    always goes wrong: an integrator stepping over a narrow mushy range in one
    step accumulated nothing, and a body 500 K past its melting point reported
    a melt fraction of zero. Read off the temperature, it cannot do that.

    Not trustworthy where: the mushy range is narrow. A pure substance melts at
    one temperature, and a zero-width range would be a discontinuity no
    integrator can cross, so a pure material is given a small artificial range
    (`mushy_width`, 1 K by default) and the transition is smeared by that much
    - which softens the latent heat's effect on the temperature, though not on
    the fraction. It also does not move anything: melted material stays where
    it was, does not flow and does not convect, and once a real thing has
    melted, moving is usually what it does next. Nor does it stop: there is no
    boiling, so a body given enough power goes on past the liquidus for ever.
    """

    ID = "phase_change.enthalpy"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"specific_heat": BODY, "density": BODY, "melting_point": 1700.0}
    CAPABILITY, METHOD = "phase_change", "enthalpy"
    PROVIDES = ("melt_fraction",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("melt_fraction", "melted_mass")
    LATE = True

    def _range(self, region):
        melting = float(self.p("melting_point", 0.0)) or \
            self.material(region, "melting_point", None)
        width = max(float(self.p("mushy_width", 1.0)), 0.1)
        solidus = float(self.p("solidus", 0.0)) or melting - 0.5 * width
        liquidus = float(self.p("liquidus", 0.0)) or melting + 0.5 * width
        return solidus, max(liquidus, solidus + 0.1)

    def fraction(self, model, y, region):
        solidus, liquidus = self._range(region)
        temperature = model.temperature(y, region.name)
        return min(max((temperature - solidus) / (liquidus - solidus),
                       0.0), 1.0)

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            model.contribute("melt_fraction", region.name,
                             self.fraction(model, y, region))

    def derivatives(self, model, t, y, dy, u):
        latent = float(self.p("latent_heat", 3.0e5))        # J/kg
        for region in self.regions(model):
            heat = model.find("temperature", region.name)
            if heat is None:
                continue
            solidus, liquidus = self._range(region)
            temperature = y[heat]
            if temperature < solidus or temperature > liquidus:
                continue                    # nothing is changing phase here
            capacity = region.heat_capacity(temperature)
            mass = region.mass_kg()
            if capacity <= 0 or mass <= 0:
                continue
            specific = capacity / mass
            apparent = specific + latent / (liquidus - solidus)
            # dT/dt as the other domains left it, slowed by the latent heat.
            dy[heat] += dy[heat] * (specific / apparent - 1.0)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            melted = self.fraction(model, y, region)
            out[port_name("melt_fraction", region.name)] = melted
            out[port_name("melted_mass", region.name)] = \
                melted * region.mass_kg()


class PhaseTransformJMAK(Domain):
    """
    A diffusional transformation, by Johnson-Mehl-Avrami-Kolmogorov.

        X(t) = 1 - exp(-(k t)^n)
        dX/dt = n k (1 - X) [-ln(1 - X)]^((n-1)/n)
        k = k0 exp(-Q / R T)

    Written as the rate rather than the closed form on purpose: the closed form
    needs a single isothermal clock, and nothing in a real component is
    isothermal. In rate form a varying temperature is handled correctly, which
    is the whole reason this is in the state vector next to the heat balance.

    Tempering, precipitation, recrystallisation, the alpha-beta change in a
    titanium weld: same equation, different constants.

    Not trustworthy where: the transformation is displacive. Martensite forms
    without diffusion at a rate set by cooling *through* a temperature rather
    than time *at* one, and JMAK cannot express that - use a Koistinen-
    Marburger form instead. Additivity across a varying temperature is also an
    assumption, and it fails where nucleation and growth have different
    activation energies.
    """

    ID = "phase_transformation.jmak"
    CAPABILITY, METHOD = "phase_transformation", "jmak"
    PROVIDES = ("phase_fraction",)
    REQUIRES = ("temperature",)
    PUBLISHES = ("transformation_rate",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "phase_fraction", region.name, ["X"],
                        [float(self.p("X0", 0.0))])

    def rate(self, model, y, region):
        slot = model.find("phase_fraction", region.name)
        if slot is None:
            return 0.0
        temperature = max(model.temperature(y, region.name), 1.0)
        start = float(self.p("start_temperature", 0.0))
        if start and temperature < start:
            return 0.0
        stop = float(self.p("stop_temperature", 0.0))
        if stop and temperature > stop:
            return 0.0
        k0 = float(self.p("k0", 1e6))
        q = float(self.p("Q", 150e3))
        n = max(float(self.p("n", 2.0)), 0.1)
        try:
            k = k0 * math.exp(-q / (GAS_CONSTANT * temperature))
        except (OverflowError, ValueError):
            return 0.0
        x = min(max(y[slot], 0.0), 1.0 - 1e-12)
        remaining = 1.0 - x
        if remaining <= 1e-12:
            return 0.0
        inner = -math.log(remaining)
        if inner <= 0:
            # X = 0 exactly: the closed form's derivative is zero there and the
            # transformation would never start, so it is seeded at the rate the
            # first instant would give.
            inner = 1e-12
        return n * k * remaining * inner ** ((n - 1.0) / n)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("phase_fraction", region.name)
            if slot is not None:
                dy[slot] += self.rate(model, y, region)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("phase_fraction", region.name) is not None:
                out[port_name("transformation_rate", region.name)] = \
                    self.rate(model, y, region)


class GrainGrowthPowerLaw(Domain):
    """
    Grains coarsening while something is hot.

        d^n - d0^n = k t      ->      dd/dt = k / (n d^(n-1))
        k = k0 exp(-Q / R T)

    Grain size is not a curiosity: strength goes as one over its square root
    (Hall-Petch), creep rate goes up with it, and a weld heat-affected zone
    fails where the grains grew. n is 2 for ideal growth and 3 or more where
    particles pin the boundaries, which is what a real alloy is designed to do.

    Not trustworthy where: growth is abnormal. A few grains running away while
    the rest stay put is a different mechanism and this reports the mean, which
    for that case is the one number that does not matter. Nor does it stop:
    real growth stalls at a limiting size set by the pinning particles, which
    is `d_limit` if you set it and unbounded if you do not.
    """

    ID = "grain_growth.power_law"
    CAPABILITY, METHOD = "grain_growth", "power_law"
    PROVIDES = ("grain_size",)
    REQUIRES = ("temperature",)

    def claim(self, model):
        d0 = float(self.p("d0", 20e-6))
        for region in self.regions(model):
            model.claim(self, "grain_size", region.name, ["d"], [d0])

    def derivatives(self, model, t, y, dy, u):
        k0 = float(self.p("k0", 1e-4))
        q = float(self.p("Q", 250e3))
        n = max(float(self.p("n", 2.0)), 1.0)
        limit = float(self.p("d_limit", 0.0))
        for region in self.regions(model):
            slot = model.find("grain_size", region.name)
            if slot is None:
                continue
            size = max(y[slot], 1e-9)
            if limit > 0 and size >= limit:
                continue
            temperature = max(model.temperature(y, region.name), 1.0)
            try:
                k = k0 * math.exp(-q / (GAS_CONSTANT * temperature))
            except (OverflowError, ValueError):
                continue
            dy[slot] += k / (n * size ** (n - 1.0))


# ===========================================================================
# Gas out of a solid
# ===========================================================================

class GasReleaseBooth(Domain):
    """
    Gas made inside a solid, and the part of it that gets out.

        dG/dt = production                         generated, mol
        dR/dt = (pi^2 D / a^2) * (G - R)           released, first diffusion mode
        D = D0 exp(-Q / R T)

    Booth's equivalent sphere: the real grain structure is replaced by spheres
    of radius `a`, and the gas diffuses out of them. Keeping only the first
    term of the series makes it one ODE instead of a sum, which is the standard
    engineering simplification and is accurate once the release is under way.

    Fission gas out of a fuel pellet, tritium out of a breeder, helium out of
    an irradiated steel: the same equation, and in every case what matters is
    the pressure it raises in the space it escapes into, which is reported.

    Not trustworthy where: the early transient decides the answer. The first
    term underestimates release at short times, when the higher modes still
    carry most of it. It has no bubbles, no grain boundary saturation and no
    burst release on a temperature ramp - all three are real and all three make
    the actual release jump in a way a smooth diffusion law cannot.
    """

    ID = "gas_release.booth"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"density": BODY}
    CAPABILITY, METHOD = "gas_release", "booth"
    PROVIDES = ("gas_produced", "pressure")
    REQUIRES = ("dpa", "temperature")
    PUBLISHES = ("release_fraction", "gas_pressure", "pressure")

    def publishes(self, model, region):
        if float(self.p("free_volume", 0.0)) > 0:
            return self.PUBLISHES
        return ("release_fraction",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "gas_produced", region.name,
                        ["generated", "released"], [0.0, 0.0])

    def check(self, model):
        """A gas made per displacement needs displacements: where the body's
        dpa is withheld - a liquid, a gas (stage 7b, M0b) - one computed from
        `appm_per_dpa` is refused by name; a stated `production_rate` reads
        no dpa and stands."""
        from g4system import NeedsInput
        if float(self.p("production_rate", 0.0)) or float(self.p("appm_per_dpa", 0.0)) <= 0:
            return
        damage = model.domain_of("dpa")
        displaces = getattr(damage, "displaces", None)
        for region in self.regions(model):
            if displaces is not None and not displaces(region):
                raise NeedsInput(
                    f"{self.ID} in {region.name}: it makes its gas per displacement "
                    f"(appm_per_dpa), and {region.name}'s dpa is withheld - "
                    f"{damage.withheld_signal(model, region, 'dpa')}. State the "
                    f"gas's production_rate instead.", region=region.name)

    def production(self, model, y, region, u):
        """mol/s of gas made in this body."""
        stated = float(self.p("production_rate", 0.0))
        if stated:
            return stated
        # Per displacement, which is how helium from an (n,alpha) reaction is
        # usually quoted: appm He per dpa.
        per_dpa = float(self.p("appm_per_dpa", 0.0))
        if per_dpa <= 0:
            return 0.0
        damage = model.domain_of("dpa")
        rate = damage.rate(model, region, u) if damage else 0.0
        molar = region.mean_molar_mass()
        if molar <= 0:
            return 0.0
        moles_of_atoms = region.mass_kg() * 1000.0 / molar
        return per_dpa * 1e-6 * rate * moles_of_atoms

    def escape(self, model, y, region):
        """1/s, the first-mode release rate constant."""
        temperature = max(model.temperature(y, region.name), 1.0)
        d0 = float(self.p("D0", 1e-8))
        q = float(self.p("Q", 300e3))
        radius = max(float(self.p("grain_radius", 5e-6)), 1e-9)
        size = model.find("grain_size", region.name)
        if size is not None:
            radius = max(0.5 * model.last_state[size], 1e-9) \
                if model.last_state is not None else radius
        try:
            diffusivity = d0 * math.exp(-q / (GAS_CONSTANT * temperature))
        except (OverflowError, ValueError):
            return 0.0
        return math.pi ** 2 * diffusivity / radius ** 2

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            base = model.find("gas_produced", region.name)
            if base is None:
                continue
            made = self.production(model, y, region, u)
            dy[base] += made
            retained = max(y[base] - y[base + 1], 0.0)
            dy[base + 1] += self.escape(model, y, region) * retained

    def publish(self, model, t, y, u, out):
        volume = float(self.p("free_volume", 0.0))          # m3 it escapes into
        temperature_of_gas = float(self.p("gas_temperature", 0.0))
        for region in self.regions(model):
            base = model.find("gas_produced", region.name)
            if base is None:
                continue
            made, released = y[base], y[base + 1]
            out[port_name("release_fraction", region.name)] = \
                (released / made) if made > 0 else 0.0
            if volume > 0:
                temperature = temperature_of_gas or \
                    model.temperature(y, region.name)
                pressure = released * GAS_CONSTANT * temperature / volume
                out[port_name("gas_pressure", region.name)] = pressure
                out[port_name("pressure", region.name)] = pressure


# ===========================================================================
# Ablation
# ===========================================================================

class AblationSEB(Domain):
    """
    A heat shield that survives by leaving.

        q_net = q_in - eps sigma T^4 - q_into_the_solid
        ds/dt = q_net / (rho * H_ablation)      once T reaches T_ablation

    A surface energy balance, which is the whole idea of an ablator: the
    incoming heat is spent turning material into gas instead of into
    temperature, so the surface sits near a plateau and the structure behind it
    stays cold. The recession is the price, and how much is left at the end is
    the design question.

    Blowing is included as a simple blockage factor: mass leaving the surface
    thickens the boundary layer and reduces the convective heating that caused
    it, which is a real and large effect - it is why an ablator outperforms the
    same mass of heat sink.

    Not trustworthy where: chemistry decides. Real ablation is pyrolysis,
    charring, surface oxidation and mechanical spallation, each with its own
    threshold, and this lumps all of them into one effective heat of ablation.
    That number is a fit to arc-jet tests, not a property. There is also no
    in-depth gradient here: a lumped body cannot have a char layer, so run it
    against a layered stack if the back-face temperature is the answer.
    """

    ID = "ablation.surface_energy_balance"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"density": BODY, "emissivity": 0.85}
    CAPABILITY, METHOD = "ablation", "surface_energy_balance"
    PROVIDES = ("wall_loss",)
    REQUIRES = ("temperature", "heat_source")
    PUBLISHES = ("recession_rate", "remaining_thickness")
    FEEDTHROUGH = ("recession_rate",)

    def claim(self, model):
        # What this domain took out of the heat balance in the current sources
        # pass, per body. It has to be added back before reading the applied
        # flux - see `_flux`.
        self._removed = {}
        for region in self.regions(model):
            model.claim(self, "wall_loss", region.name, ["s"], [0.0])

    def _flux(self, model, y, region, u):
        """Applied and re-radiated heating of the surface, both W/m2."""
        area = float(self.p("area", 0.0)) or outer_area(region)
        if area <= 0:
            return 0.0, 0.0
        incoming = float(self.p("heat_flux", 0.0))
        if incoming <= 0:
            total = max(model.input(u, "heat_source", region.name), 0.0)
            # Ablation subtracts its own heat sink from the same `heat_source`
            # it is reading. In the sources pass that has not happened yet, but
            # by the derivatives pass it has - and reading the net back in makes
            # the surface look nearly adiabatic, cuts the recession by two
            # orders of magnitude, and leaves the published value disagreeing
            # with the integrated one. So it is added back.
            total += getattr(self, "_removed", {}).get(region.name, 0.0)
            incoming = total / area
        temperature = max(model.temperature(y, region.name), 1.0)
        emissivity = float(self.p("emissivity", 0.0)) or \
            self.material(region, "emissivity", temperature)
        radiated = emissivity * STEFAN_BOLTZMANN * temperature ** 4
        return incoming, radiated

    def recession(self, model, y, region, u):
        onset = float(self.p("ablation_temperature", 2000.0))
        # Smoothed over a band rather than switched at a point. A hard step
        # here is a discontinuity in the derivative that an implicit solver
        # chases forever - the reentry case would not finish - and it is also
        # wrong physically: pyrolysis and oxidation come on over a range, not
        # at a temperature.
        width = max(float(self.p("onset_width", 50.0)), 1.0)
        temperature = model.temperature(y, region.name)
        exponent = (onset - temperature) / width
        if exponent > 40.0:
            return 0.0
        onset_fraction = 1.0 / (1.0 + math.exp(exponent))

        incoming, radiated = self._flux(model, y, region, u)
        net = (incoming - radiated) * onset_fraction
        if net <= 0:
            return 0.0
        density = max(region.density() * 1000.0, 1.0)
        enthalpy = max(float(self.p("heat_of_ablation", 1.5e7)), 1.0)
        rate = net / (density * enthalpy)
        blowing = float(self.p("blowing_coefficient", 0.0))
        if blowing > 0:
            # Blockage: the mass leaving reduces the flux that drove it. Solved
            # implicitly enough by one step of substitution, which is all the
            # accuracy the rest of this model deserves.
            rate = rate / (1.0 + blowing * rate * density / max(incoming, 1.0))
        return rate

    def sources(self, model, t, y, u):
        """Heat spent on ablating is heat that does not raise the temperature."""
        self._removed = {}
        for region in self.regions(model):
            if model.find("wall_loss", region.name) is None:
                continue
            rate = self.recession(model, y, region, u)
            if rate <= 0:
                continue
            area = float(self.p("area", 0.0)) or outer_area(region)
            density = region.density() * 1000.0
            enthalpy = float(self.p("heat_of_ablation", 1.5e7))
            removed = rate * area * density * enthalpy
            self._removed[region.name] = removed
            model.contribute("heat_source", region.name, -removed)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("wall_loss", region.name)
            if slot is not None:
                dy[slot] += self.recession(model, y, region, u)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("wall_loss", region.name)
            if slot is None:
                continue
            thickness = float(self.p("thickness", 0.0)) or \
                2.0 * characteristic_length(region)
            out[port_name("recession_rate", region.name)] = \
                self.recession(model, y, region, u)
            out[port_name("remaining_thickness", region.name)] = \
                max(thickness - y[slot], 0.0)


DOMAINS = [CorrosionParabolic, CorrosionElectrochemical, CombustionGlobal,
           PhaseChangeEnthalpy, PhaseTransformJMAK, GrainGrowthPowerLaw,
           GasReleaseBooth, AblationSEB]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
