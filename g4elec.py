"""
g4elec.py - current, charge, and whether the thing is still working.

Three capabilities that share a habit: each one turns an electrical or a
mechanical history into a number somebody has to act on. Joule heating turns a
current into watts the thermal model has to remove. Battery ageing turns a duty
cycle into the capacity that is left. Reliability turns accumulated damage into
a probability the item is still in service - which is the only one of the three
that is not physics, and is usually the one being asked about.

Reliability is here rather than in a spreadsheet for one reason: a hazard rate
that depends on how far the fatigue and the corrosion have got is a hazard rate
that has to be integrated alongside them, and once the model already knows the
damage, asking it for the survival costs one more state.
"""

import math

from g4domain import Domain, GAS_CONSTANT, characteristic_length, \
    material_value, outer_area, port_name


class JouleHeating(Domain):
    """
    Resistive dissipation, and the runaway it can start.

        R = rho(T) * L / A
        P = I^2 R

    Small and worth having explicitly because resistivity rises with
    temperature in a metal: more heat, more resistance, more heat. That loop is
    why a busbar with poor cooling has a stable and an unstable branch, and it
    is invisible unless R is recomputed as the model runs, which is what being
    a domain buys.

    Not trustworthy where: the current distribution matters. One resistance per
    body means uniform current density, so it cannot see a hot spot at a
    constriction, a contact resistance, or skin effect at frequency - and a
    joule heating failure is nearly always local.
    """

    ID = "joule_heating.resistive"
    CAPABILITY, METHOD = "joule_heating", "resistive"
    PROVIDES = ("heat_source",)
    REQUIRES = ("current", "temperature")
    PUBLISHES = ("resistance", "voltage")
    FEEDTHROUGH = ("voltage",)

    def resistance(self, model, y, region):
        temperature = model.temperature(y, region.name)
        base = float(self.p("resistivity", 0.0)) or \
            material_value(region, "resistivity", temperature, 1e-7)
        # Linear temperature coefficient, which is what a metal does over any
        # range where it is still a metal.
        alpha = float(self.p("alpha_resistivity", 0.0))
        if alpha:
            base *= 1.0 + alpha * (temperature -
                                   float(self.p("reference_temperature", 293.15)))
        length = float(self.p("length", 0.0)) or \
            max(2.0 * characteristic_length(region), 1e-6)
        area = float(self.p("section_area", 0.0)) or \
            max(region.volume_m3() / max(length, 1e-9), 1e-12)
        return base * length / area

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            current = model.input(u, "current", region.name)
            if not current:
                continue
            model.contribute("heat_source", region.name,
                             current ** 2 * self.resistance(model, y, region))

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            resistance = self.resistance(model, y, region)
            current = model.input(u, "current", region.name)
            out[port_name("resistance", region.name)] = resistance
            out[port_name("voltage", region.name)] = current * resistance


class BatteryFade(Domain):
    """
    A cell losing capacity, by the two mechanisms that actually do it.

        calendar   f_cal = B sqrt(t)      ->   df/dt = B^2 / (2 f)
                   B = B0 exp(-Ea / R T) * SOC^z
        cycling    f_cyc grows with charge throughput
        dSOC/dt = -I / (3600 * Q_nom * (1 - f))

    Two mechanisms because they answer different questions. Calendar fade is
    the SEI thickening on its own, it goes as the square root of time - the
    same self-limiting law as a parabolic oxide, and for the same reason - and
    it is what kills a cell that sits hot and full. Cycling fade goes with
    throughput and is what kills a cell that works. A pack sized on one of them
    is sized wrong.

    The Arrhenius term is the point of running it inside a thermal model: ten
    degrees is roughly a factor of two, so a pack whose cooling degrades ages
    faster, and the fade cannot be tabulated in advance against a duty cycle.

    Not trustworthy where: you need the voltage. There is no equivalent circuit
    here, so no terminal voltage, no impedance rise, no power fade - only
    capacity. It also has no lithium plating threshold, which is the mechanism
    that ends a cell charged cold, and no path to thermal runaway; that is
    `combustion.global_rate` on the decomposition chemistry.
    """

    ID = "battery_ageing.empirical_fade"
    CAPABILITY, METHOD = "battery_ageing", "empirical_fade"
    PROVIDES = ("state_of_charge", "capacity_fade")
    REQUIRES = ("temperature", "current")
    PUBLISHES = ("capacity_remaining", "equivalent_cycles")

    def claim(self, model):
        soc = float(self.p("initial_soc", 0.8))
        for region in self.regions(model):
            model.claim(self, "state_of_charge", region.name, ["soc"], [soc])
            # A new cell has lost nothing. The square-root law's infinite
            # rate at zero is handled where it arises, in the derivative,
            # rather than by starting the cell slightly worn.
            model.claim(self, "capacity_fade", region.name,
                        ["fade", "throughput"], [0.0, 0.0])

    def derivatives(self, model, t, y, dy, u):
        capacity = max(float(self.p("capacity_Ah", 50.0)), 1e-6)
        for region in self.regions(model):
            soc = model.find("state_of_charge", region.name)
            fade = model.find("capacity_fade", region.name)
            if soc is None or fade is None:
                continue
            temperature = max(model.temperature(y, region.name), 1.0)
            current = model.input(u, "current", region.name)
            usable = capacity * max(1.0 - y[fade], 0.05)

            level = min(max(y[soc], 0.0), 1.0)
            if (current > 0 and level < 1.0) or (current < 0 and level > 0.0):
                dy[soc] -= current / (3600.0 * usable)

            b0 = float(self.p("calendar_B0", 0.02))         # fraction / sqrt(day)
            ea = float(self.p("Ea", 50e3))
            z = float(self.p("soc_exponent", 1.0))
            b = b0 * math.exp(-ea / GAS_CONSTANT * (1.0 / temperature
                                                    - 1.0 / 298.15))
            b *= max(level, 0.0) ** z
            b /= math.sqrt(86400.0)                          # per sqrt(second)
            # Same shape as a parabolic oxide, and the same singularity at zero
            # - df/dt is infinite the instant the cell is new. A first-hour
            # rate in series with it is finite there and invisible afterwards,
            # and without it the solver's step collapses at t = 0.
            first_hour = max(float(self.p("initial_rate", 1e-7)), 1e-30)
            dy[fade] += b * b / (2.0 * max(y[fade], 0.0) + b * b / first_hour)

            # Throughput from the current where there is one, or stated
            # directly where there is not. A lifetime run cannot resolve the
            # duty cycle that produces it: eight years of ninety-minute orbits
            # is forty thousand charge and discharge pulses, and asking an
            # integrator to step through every one of them to arrive at a
            # number of equivalent full cycles is the wrong trade. State the
            # cycles; resolve the current only when the current is the answer.
            throughput = abs(current) / (3600.0 * capacity)  # cycles/s
            if not current:
                throughput = max(float(self.p("cycles_per_second", 0.0)), 0.0)
            dy[fade + 1] += throughput
            dy[fade] += float(self.p("cycle_fade_per_cycle", 2e-4)) * throughput
            # A cell cannot lose more than all of its capacity. Without this
            # the fade runs past 1 and reports a battery with negative
            # capacity, which is arithmetic rather than physics.
            if y[fade] >= 1.0 and dy[fade] > 0.0:
                dy[fade] = 0.0

    def publish(self, model, t, y, u, out):
        capacity = float(self.p("capacity_Ah", 50.0))
        for region in self.regions(model):
            fade = model.find("capacity_fade", region.name)
            if fade is None:
                continue
            out[port_name("capacity_remaining", region.name)] = \
                capacity * max(1.0 - y[fade], 0.0)
            out[port_name("equivalent_cycles", region.name)] = y[fade + 1]


class ReliabilityConstant(Domain):
    """
    Survival at a constant hazard rate.

        dS/dt = -lambda S       ->      S(t) = exp(-lambda t)

    The flat part of the bathtub, which is what a handbook failure rate means.
    Contributions to `failure_rate` add, so several mechanisms on one body give
    the sum of their hazards without anybody arranging that.

    Set `activation_energy` and it stops being constant in the useful way: the
    hazard becomes Arrhenius in whatever temperature the model has reached,
    normalised at `reference_temperature`. Nearly every semiconductor and
    metallisation wear-out mechanism is quoted that way - electromigration,
    time-dependent dielectric breakdown, bias temperature instability - and a
    hazard computed from a temperature the model is solving for is the point of
    having it inside the model rather than beside it. A duty cycle that runs
    hot for an hour a day is not the same as one that runs warm all day, and a
    rate taken from an average temperature cannot tell them apart.

    Not trustworthy where: the item wears out mechanically. An Arrhenius rate
    still says the item is as good as new for as long as it survives, which is
    false for anything with a fatigue life or a corrosion allowance - that is
    what `degradation_linked` is for.
    """

    ID = "reliability.constant_rate"
    CAPABILITY, METHOD = "reliability", "constant_rate"
    PROVIDES = ("survival", "failure_rate")
    REQUIRES = ("temperature",)
    PUBLISHES = ("survival", "availability", "failure_rate")

    BOLTZMANN_EV = 8.617333262e-5

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "survival", region.name, ["S"], [1.0])

    def hazard(self, model, y, region, u):
        base = max(float(self.p("failure_rate", 1e-8)), 0.0)
        activation = float(self.p("activation_energy", 0.0))     # eV
        if activation <= 0 or base <= 0:
            return base
        reference = float(self.p("reference_temperature", 358.15))
        temperature = max(model.temperature(y, region.name), 1.0)
        try:
            return base * math.exp(-activation / self.BOLTZMANN_EV
                                   * (1.0 / temperature - 1.0 / reference))
        except (OverflowError, ValueError):
            return base

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("survival", region.name)
            if slot is None:
                continue
            dy[slot] -= self.hazard(model, y, region, u) * max(y[slot], 0.0)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("survival", region.name)
            if slot is None:
                continue
            # Clamped on the way out. A probability that has decayed to 1e-33
            # can land a hair below zero through solver error, and a negative
            # probability handed to a reader is worse than a rounded one.
            alive = max(y[slot], 0.0)
            out[port_name("survival", region.name)] = alive
            out[port_name("availability", region.name)] = alive
            out[port_name("failure_rate", region.name)] = \
                self.hazard(model, y, region, u)


class ReliabilityDegradation(ReliabilityConstant):
    """
    A hazard rate that rises as the damage the model computed accumulates.

        lambda = lambda0 * (1 + a*fatigue + b*wall_loss/allowance + c*creep_life)

    The point of putting reliability in a physics model rather than beside it.
    A component whose fatigue usage is at 0.8 is not as likely to fail as one at
    0.1, and a constant rate cannot say so. Because the damage terms come from
    the same state vector the mechanics is integrating, a duty cycle that
    accelerates the fatigue also bends the survival curve, with nothing wired
    by hand between them.

    Not trustworthy where: the multipliers are guessed. `a`, `b` and `c` say how
    much a unit of each kind of damage multiplies the hazard, and nothing
    derives them - they come from field data on that population or they are an
    opinion. The form is also memoryless in the sense that only the current
    damage matters, not the path that got there.
    """

    ID = "reliability.degradation_linked"
    CAPABILITY, METHOD = "reliability", "degradation_linked"
    PROVIDES = ("survival", "failure_rate")
    REQUIRES = ("fatigue_usage", "wall_loss", "temperature")
    PUBLISHES = ("survival", "availability", "failure_rate")

    # Inherited rather than borrowed method by method. It used to copy three
    # functions off `ReliabilityConstant` without inheriting from it, which
    # worked until one of them reached for a class constant that had not been
    # copied - and only when `activation_energy` was set, so nothing noticed.
    def hazard(self, model, y, region, u):
        # The Arrhenius base rate, then multiplied by the damage.
        base = super().hazard(model, y, region, u)
        factor = 1.0
        fatigue = model.find("fatigue_usage", region.name)
        if fatigue is not None:
            factor += float(self.p("a_fatigue", 10.0)) * max(y[fatigue], 0.0)
        loss = model.find("wall_loss", region.name)
        if loss is not None:
            allowance = float(self.p("corrosion_allowance", 0.0)) or \
                max(characteristic_length(region), 1e-6)
            factor += float(self.p("b_corrosion", 10.0)) * \
                max(y[loss], 0.0) / allowance
        creep = model.find("creep_life_fraction", region.name)
        if creep is not None:
            factor += float(self.p("c_creep", 10.0)) * max(y[creep], 0.0)
        return base * factor


DOMAINS = [JouleHeating, BatteryFade, ReliabilityConstant,
           ReliabilityDegradation]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
