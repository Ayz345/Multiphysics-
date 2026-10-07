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

# The app's own SystemError, as g4mech takes it. Without it the name below
# is Python's builtin of the same spelling - which the compiler happens to
# catch as well, so every refusal still reached the user, but a caller
# catching the app's exception by name would sail past a thermal runaway.
from g4domain import Domain, GAS_CONSTANT, NeedsInput, SystemError, \
    Unfit, characteristic_length, outer_area, port_name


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
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"resistivity": 1e-7}
    CAPABILITY, METHOD = "joule_heating", "resistive"
    PROVIDES = ("heat_source",)
    REQUIRES = ("current", "temperature")
    PUBLISHES = ("resistance", "voltage")
    FEEDTHROUGH = ("voltage",)

    def resistance(self, model, y, region):
        temperature = model.temperature(y, region.name)
        base = float(self.p("resistivity", 0.0)) or \
            self.material(region, "resistivity", temperature)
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


class JouleSpatial(Domain):
    """
    Current through a body solved as cells, and the heat it leaves where it went.

    `joule_heating.resistive` gives a body one resistance, which means one
    current density, which means the heat is spread evenly through it. Its own
    limits say what that cannot see: a hot spot. And a Joule heating failure is
    nearly always a hot spot - the part of a conductor that got hotter than the
    rest, became more resistive because it was hotter, and so got hotter
    still. That loop only exists where temperature varies inside the body, and
    a body with one temperature has nowhere for it to happen.

    This solves the current on the heat method's own cells, each at its own
    temperature, in the two orientations that differ physically:

      `through`  the current runs along the stack's axis, crossing every cell
                 in turn - a heater element, a fuse, a ceramic conducting
                 through its thickness. The cells are in *series*: the same
                 current in each, and the heat goes where the resistance is,
                 which is where it is hot. For a metal that is runaway waiting
                 to happen.

      `along`    the current runs across the stack, down the length of the
                 conductor, while heat leaves through its thickness - a busbar,
                 a wire cooled at its surface. The cells are in *parallel*: the
                 same voltage across each, and the current goes where the
                 conductance is, which is where it is cold. The hot core of a
                 metal wire carries less than its share.

    and under the two drives that differ in stability:

      `current`  the current is stated - a series circuit, a current source.
                 A metal heating under current drive dissipates more as it
                 warms (P = I^2 R, R rising), and past a critical current
                 there is no steady state at all.
      `voltage`  the voltage is stated. The same metal now dissipates *less*
                 as it warms (P = V^2 / R), and it always settles.

    Resistivity follows the same law `joule_heating.resistive` uses -
    `rho(T) = rho0 (1 + alpha (T - Tref))` - evaluated in every cell at every
    step, so the current redistributes as the body heats.

    The heat goes into the cell that dissipated it, through the heat method's
    own `add_cell_heat`, rather than onto `heat_source` - which is spread by
    volume and would put a wire's heat evenly through a core that is carrying
    less than its share of the current. It also answers `released_power`, so
    `conservation.ledger` can account for heat that never crossed the boundary.

    Not trustworthy where: the current path is not one of these two. A real
    constriction bends the current in two dimensions, and a 1D solve along or
    across the stack cannot represent it. Frequency: this is DC - skin effect
    at AC crowds current to the surface, the opposite of what a hot core does.
    And the linear resistivity law holds for a metal over a moderate range; a
    semiconductor's resistivity falls with temperature, and a phase change is
    not in it at all.
    """

    ID = "joule_heating.spatial_1d"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"resistivity": 1e-7}
    CAPABILITY, METHOD = "joule_heating", "spatial_1d"
    REQUIRES = ("current", "temperature")
    PUBLISHES = ("resistance", "voltage", "joule_heat", "current_crowding")
    FEEDTHROUGH = ("voltage", "resistance", "joule_heat", "current_crowding")

    DIRECTIONS = ("through", "along")
    DRIVES = ("current", "voltage")

    # -- what it needs in order to mean anything -----------------------------
    def check(self, model):
        direction = str(self.p("direction", "along") or "along")
        drive = str(self.p("drive", "current") or "current")
        if direction not in self.DIRECTIONS:
            raise SystemError(
                f"{self.ID}: direction is {' or '.join(self.DIRECTIONS)}, not "
                f"{direction!r}.")
        if drive not in self.DRIVES:
            raise SystemError(
                f"{self.ID}: drive is {' or '.join(self.DRIVES)}, not "
                f"{drive!r}.")
        for region in self.regions(model):
            owner = model._owner.get(("temperature", region.name))
            if not hasattr(owner, "add_cell_heat") or \
                    owner.stack_geometry(region.name) is None:
                raise Unfit(
                    f"{self.ID} in {region.name}: this puts each cell's heat "
                    f"into that cell, so {region.name} has to be solved as "
                    f"cells. Give it heat.stack_1d, or use "
                    f"joule_heating.resistive, which is one resistance for the "
                    f"whole body.", region=region.name)
            shape = owner.stack_geometry(region.name)
            faces = shape["faces"]
            if direction == "through" and shape["shape"] != "planar" \
                    and faces[0] <= 0.0:
                raise SystemError(
                    f"{self.ID} in {region.name}: a current running radially "
                    f"through a solid {shape['shape']} body has to come from a "
                    f"point on its axis, where the current density is "
                    f"infinite. Give the body a bore - an inner radius - for "
                    f"the current to enter through, or run it along the body "
                    f"instead.")
            if direction == "along" and shape["shape"] == "spherical":
                raise Unfit(
                    f"{self.ID} in {region.name}: a sphere has no length for a "
                    f"current to run along. Run it through the shell instead, "
                    f"which needs a bore.", region=region.name)
            if direction == "along" and self._conductor_length(region, shape) <= 0:
                raise NeedsInput(
                    f"{self.ID} in {region.name}: a current running along the "
                    f"body needs to know how far it runs. State "
                    f"conductor_length.", region=region.name)
            if drive == "voltage" and not float(self.p("voltage", 0.0) or 0.0):
                raise NeedsInput(
                    f"{self.ID} in {region.name}: a voltage drive needs a "
                    f"voltage. State it, or drive the body by current.",
                    region=region.name)
        # Assembled here, once: `circuit` runs at every evaluation of the
        # model, and the stack's geometry does not change during a run.
        self._potentials = {}
        if direction == "through":
            for region in self.regions(model):
                self._potentials[region.name] = self._potential(model, region)

    def assumptions(self, model):
        direction = str(self.p("direction", "along") or "along")
        drive = str(self.p("drive", "current") or "current")
        said = []
        for region in self.regions(model):
            how = ("crossing every cell in turn, so the cells are in series and "
                   "the heat goes where the resistance is - where it is hot"
                   if direction == "through" else
                   "running along the body while heat leaves through it, so "
                   "the cells are in parallel and the current goes where the "
                   "conductance is - where it is cold")
            stable = ("Under a stated current a metal dissipates more as it "
                      "warms, and past a critical current there is no steady "
                      "state." if drive == "current" else
                      "Under a stated voltage a metal dissipates less as it "
                      "warms, and it always settles.")
            said.append(
                f"{region.name} carries a DC current {how}. Resistivity is "
                f"linear in temperature, evaluated in every cell. {stable} "
                f"There is no skin effect and no two-dimensional current path, "
                f"so a constriction that bends the current is not in it.")
        return said

    # -- the circuit ---------------------------------------------------------
    def _conductor_length(self, region, shape):
        stated = float(self.p("conductor_length", 0.0) or 0.0)
        if stated > 0:
            return stated
        # Along a cylinder the current runs its length, which the stack knows.
        if shape["shape"] == "cylindrical":
            return float(region.volume_m3()) / max(
                math.pi * (shape["faces"][-1] ** 2 - shape["faces"][0] ** 2),
                1e-30)
        return 0.0

    def _resistivity(self, region, temperature):
        base = float(self.p("resistivity", 0.0) or 0.0) or \
            self.material(region, "resistivity", temperature)
        alpha = float(self.p("alpha_resistivity", 0.0) or 0.0)
        if alpha:
            base *= 1.0 + alpha * (temperature -
                                   float(self.p("reference_temperature", 293.15)))
        if not base > 0 or not math.isfinite(base):
            raise SystemError(
                f"{self.ID} in {region.name}: the resistivity reached "
                f"{base!r} at {temperature:.4g} K. A linear law extrapolated far "
                f"enough goes through zero; this one has been taken past where "
                f"it holds.")
        # And the other end. Under a stated current a metal past its critical
        # current has no steady state: every degree raises the resistance,
        # which raises the heat, which raises the temperature, without bound -
        # and the integrator follows that faithfully to a number like 4e30 K,
        # which is not an answer about copper. Twenty times its reference
        # resistivity is several thousand kelvin past any metal's melting
        # point, so a law that has got there has been extrapolated into a
        # regime where it describes nothing, and the run is stopped with the
        # sentence that is actually true.
        reference = float(self.p("resistivity", 0.0) or 0.0) or             self.material(region, "resistivity",
                           float(self.p("reference_temperature", 293.15)))
        if reference > 0 and base > 20.0 * reference:
            raise SystemError(
                f"{self.ID} in {region.name}: thermal runaway. The resistivity "
                f"has reached {base / reference:.0f} times its reference value "
                f"at {temperature:.4g} K - the body is past its critical "
                f"current, where more heat means more resistance means more "
                f"heat with no steady state, and the linear law it is being "
                f"followed with stopped describing a metal long before this. "
                f"Lower the current, cool it harder, or drive it by voltage, "
                f"which is self-limiting.")
        return base

    def _potential(self, model, region):
        """The finite-element backend's operator for a current through the body.

        The potential lives at the stack's faces, on elements that are its
        cells, each carrying its own conductivity: the left face held at zero
        volts, the current arriving through the right one. On a curved body
        that is the exact resistance of each shell, and on any body the
        dissipation in each cell is what the solved potential says it is.
        """
        owner = model._owner.get(("temperature", region.name))
        stack = getattr(owner, "stack_of", lambda _n: None)(region.name)
        if stack is None:
            return None
        return stack.operator(held=("left",), exchanging=("right",),
                              on="faces")

    def circuit(self, model, y, u, region):
        """Each cell's dissipation, and what the body looks like from outside.

        Returns watts per cell plus the body's resistance, voltage and current,
        and how unevenly the current is shared. Everything that dissipates is
        computed from the same resistances, so the watts in the cells and the
        V times I at the terminals are the same number by construction - and
        `joule_heat` is reported as their sum so that stays checkable.
        """
        owner = model._owner.get(("temperature", region.name))
        shape = owner.stack_geometry(region.name)
        span = model.span("temperature", region.name)
        if shape is None or span is None:
            return None
        base, width = span
        cells = len(shape["volumes"])
        temps = [max(y[base + i], 1.0) for i in range(min(width, cells))]
        rho = [self._resistivity(region, t) for t in temps]
        direction = str(self.p("direction", "along") or "along")
        drive = str(self.p("drive", "current") or "current")
        stated_v = float(self.p("voltage", 0.0) or 0.0)
        stated_i = model.input(u, "current", region.name)

        if direction == "through":
            operator = (getattr(self, "_potentials", {}).get(region.name)
                        or self._potential(model, region))
            if operator is None:
                return None
            conductivity = [1.0 / r for r in rho]
            # One ampere in through the right face. The potential is linear in
            # the current, so the watts each cell turns to heat for one ampere
            # are its resistance, whichever drive is stated.
            area = float(operator.surfaces["right"].areas[0])
            potential = operator.solve(conductivity, held={"left": 0.0},
                                       flux={"right": 1.0 / area})
            parts = [float(w) for w in
                     operator.dissipation(conductivity, potential)]
            total = math.fsum(parts)
            current = stated_i if drive == "current" else stated_v / total
            powers = [current * current * r for r in parts]
            shares = [1.0] * len(parts)          # the same current in every cell
            voltage = current * total
        else:
            length = self._conductor_length(region, shape)
            # A cell is a conductor of length `length` and cross-section
            # volume / length, so its conductance is V / (rho * length^2).
            conductances = [shape["volumes"][i] / (rho[i] * length * length)
                            for i in range(len(temps))]
            total_g = math.fsum(conductances)
            voltage = stated_v if drive == "voltage" else stated_i / total_g
            powers = [g * voltage * voltage for g in conductances]
            currents = [g * voltage for g in conductances]
            current = math.fsum(currents)
            total = 1.0 / total_g
            # How unevenly the current is shared: each cell's current density
            # against the mean, the worst of them. 1 is even.
            areas = [shape["volumes"][i] / length for i in range(len(temps))]
            mean = current / max(math.fsum(areas), 1e-30)
            shares = [(c / a) / mean if a > 0 and mean else 1.0
                      for c, a in zip(currents, areas)]
        return {"powers": powers, "resistance": total, "voltage": voltage,
                "current": current, "crowding": max(shares) if shares else 1.0}

    # -- into the heat balance -----------------------------------------------
    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            found = self.circuit(model, y, u, region)
            if not found:
                continue
            owner = model._owner.get(("temperature", region.name))
            owner.add_cell_heat(model, y, dy, region.name, found["powers"])

    def released_power(self, model, y, u, region):
        """Watts dissipated in this body right now, for the conservation ledger."""
        found = self.circuit(model, y, u, region)
        return math.fsum(found["powers"]) if found else 0.0

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            found = self.circuit(model, y, u, region)
            if not found:
                continue
            name = region.name
            out[port_name("resistance", name)] = found["resistance"]
            out[port_name("voltage", name)] = found["voltage"]
            out[port_name("joule_heat", name)] = math.fsum(found["powers"])
            out[port_name("current_crowding", name)] = found["crowding"]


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


DOMAINS = [JouleHeating, JouleSpatial, BatteryFade, ReliabilityConstant,
           ReliabilityDegradation]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
