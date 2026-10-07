"""
g4nuc.py - decay heat, dose at a distance, and sources that follow a schedule.

Three gaps that all showed up the same way: something the app could obviously
be asked and had no way to answer.

Decay heat is the one that makes a spent fuel problem a problem at all. An
inventory that is 6% of full power the instant the reactor trips, and still
hundreds of watts a decade later, is what every cask, pond and repository is
sized by - and until now the app could hold the inventory and could not turn it
into watts.

Dose at a distance is the other end of the same chain: an activity in a body is
not a dose to a person standing outside, and the criterion `dose_worker` was
written against a quantity nothing produced.

The schedule is more basic than either. Every stated source in the app was a
constant, so a pulse, a ramp, a duty cycle or a shutdown could not be
expressed - and a cosmic ray that never stops arriving is not a cosmic ray.
"""

import math

from g4domain import BODY, Domain, characteristic_length, outer_area, port_name


# ===========================================================================
# Sources with a shape in time
# ===========================================================================

class ProfileSource(Domain):
    """
    A stated source that changes as the clock runs.

        constant   value
        pulse      value between `start` and `start + width`, else `baseline`
        train      the same pulse repeated every `period`
        ramp       baseline to value, linearly, over `width` from `start`
        step       baseline until `start`, value after
        exp        value * exp(-(t - start) / tau) after start
        table      linear interpolation through stated (t, value) pairs

    A stated number is a legitimate way to drive a model - it is where a duty
    cycle, a beam schedule or a measured operating log comes in. What was
    missing was any way for that number to depend on time, which quietly ruled
    out every transient whose whole character is that the source stops: a
    single particle hit, a beam-off decay, a pump trip, a fractionated dose.

    Not trustworthy where: nothing. This is arithmetic on a number you supplied
    and it makes no claim about anything. What it will not do is check that the
    number is right. Known schedule boundaries are exposed to the integrator,
    including the edges of pulses narrower than the ordinary solver step.
    """

    ID = "heat_load.profile"
    CAPABILITY, METHOD = "heat_load", "profile"
    QUANTITY = "heat_source"
    PROVIDES = ("heat_source",)
    PUBLISHES = ("heat_source",)
    REQUIRES = ()

    def value(self, t):
        shape = str(self.p("shape", "pulse")).lower()
        amplitude = float(self.p("value", 0.0))
        baseline = float(self.p("baseline", 0.0))
        start = float(self.p("start", 0.0))
        width = max(float(self.p("width", 1.0)), 1e-12)

        # A schedule that ends. Without it a pulse train runs to the end of the
        # clock, and the thing you usually want to see - what it looks like
        # once the source stops - is the one thing you cannot get. Zero, which
        # every door that seeds the catalogue writes, runs to the end: read as
        # a time, it stopped every such source at the first instant.
        stop = self.stated_or("stop", None)
        if stop is not None and t >= stop:
            return baseline

        if shape == "constant":
            return amplitude
        if shape == "table":
            return self._table(t, baseline)
        if shape == "step":
            return amplitude if t >= start else baseline
        if shape == "exp":
            if t < start:
                return baseline
            tau = max(float(self.p("tau", 1.0)), 1e-12)
            return baseline + amplitude * math.exp(-(t - start) / tau)
        if shape == "ramp":
            if t <= start:
                return baseline
            if t >= start + width:
                return amplitude
            return baseline + (amplitude - baseline) * (t - start) / width
        if shape == "train":
            period = max(float(self.p("period", 1.0)), 1e-12)
            if t < start:
                return baseline
            # Compare absolute edges, as used by next_discontinuity, instead
            # of modulo: cancellation can otherwise put an exact rising edge
            # on the previous pulse's falling side.
            cycle = math.floor((t - start) / period)
            if t < start + cycle * period:
                cycle -= 1
            elif t >= start + (cycle + 1) * period:
                cycle += 1
            return amplitude if t < start + cycle * period + width else baseline
        # pulse
        return amplitude if start <= t < start + width else baseline

    def next_discontinuity(self, model, t, t_end):
        """Find the next edge lazily; a long train never allocates all pulses."""
        shape = str(self.p("shape", "pulse")).lower()
        start = float(self.p("start", 0.0))
        width = max(float(self.p("width", 1.0)), 1e-12)
        stop = self.stated_or("stop", None)
        if stop is not None and t >= stop:
            return None
        candidates = [] if stop is None else [stop]
        if shape == "table":
            candidates.extend(float(point[0]) for point in self.p("points", []) or [])
        elif shape in ("step", "exp"):
            candidates.append(start)
        elif shape == "train":
            period = max(float(self.p("period", 1.0)), 1e-12)
            if t < start:
                candidates.append(start)
            elif width < period:
                cycle = max(0, math.floor((t - start) / period))
                for index in (max(0, cycle - 1), cycle, cycle + 1, cycle + 2):
                    edge = start + index * period
                    candidates.extend((edge, edge + width))
        elif shape != "constant":
            candidates.extend((start, start + width))
        return min((edge for edge in candidates
                    if t < edge <= t_end and (stop is None or edge <= stop)),
                   default=None)

    def _table(self, t, baseline):
        points = self.p("points") or []
        if not points:
            return baseline
        pairs = sorted((float(a), float(b)) for a, b in points)
        if t <= pairs[0][0]:
            return pairs[0][1]
        if t >= pairs[-1][0]:
            return pairs[-1][1]
        for (t0, v0), (t1, v1) in zip(pairs, pairs[1:]):
            if t0 <= t <= t1:
                span = t1 - t0
                return v0 if span <= 0 else v0 + (v1 - v0) * (t - t0) / span
        return baseline

    def sources(self, model, t, y, u):
        value = self.value(t)
        if value == 0.0:
            return
        for region in self.regions(model):
            model.contribute(self.QUANTITY, region.name, value)

    def publish(self, model, t, y, u, out):
        value = self.value(t)
        for region in self.regions(model):
            out[port_name(self.QUANTITY, region.name)] = value


class ProfileDose(ProfileSource):
    """A dose rate that follows a schedule. See `ProfileSource`."""

    ID = "dose_schedule.profile"
    CAPABILITY, METHOD = "dose_schedule", "profile"
    QUANTITY = "dose_rate"
    PROVIDES = ("dose_rate",)
    PUBLISHES = ("dose_rate",)


class ProfileFlux(ProfileSource):
    """A neutron flux that follows a schedule. See `ProfileSource`."""

    ID = "flux_schedule.profile"
    CAPABILITY, METHOD = "flux_schedule", "profile"
    QUANTITY = "neutron_flux"
    PROVIDES = ("neutron_flux",)
    PUBLISHES = ("neutron_flux",)


class ProfileCurrent(ProfileSource):
    """A current that follows a schedule - a charge and discharge cycle."""

    ID = "electrical_load.profile"
    CAPABILITY, METHOD = "electrical_load", "profile"
    QUANTITY = "current"
    PROVIDES = ("current",)
    PUBLISHES = ("current",)


class ProfileFlow(ProfileSource):
    """
    A coolant flow that follows a schedule.

    The one that makes load-following expressible. A reactor with strong
    temperature feedback does not change power because the rod moved - the rod
    sets the temperature and the *load* sets the power. Throttle the secondary
    flow and the core cools less, the fuel warms, the feedback takes the
    reactivity down and the power follows the demand on its own, with nothing
    driving it but the heat balance.

    Without a way to say "the pump is on a duty cycle" the only way to move the
    power was to move the rod, which models the wrong reactor.
    """

    ID = "flow_schedule.profile"
    CAPABILITY, METHOD = "flow_schedule", "profile"
    QUANTITY = "mass_flow"
    PROVIDES = ("mass_flow",)
    PUBLISHES = ("mass_flow",)


# ===========================================================================
# Decay heat
# ===========================================================================

class DecayHeatStandardCurve(Domain):
    """
    Decay heat from an operating history, by the Way-Wigner form.

        P(t) / P0 = 0.0622 * [ (t - t0)^-0.2 - (t + T)^-0.2 ]

    with T the irradiation time and t the time since shutdown, both in seconds.
    Six per cent of full power the moment the chain reaction stops, one per
    cent after an hour, and still a thousandth of it a year later - which is
    why a shut-down reactor still needs cooling and why fuel goes to a pond
    before it goes anywhere else.

    The two terms are what make it a *history*: how long it ran matters as much
    as how long ago it stopped, because the long-lived part of the inventory
    only builds up if there was time to build it.

    Not trustworthy where: precision is needed. Way-Wigner is a fit from 1948,
    good to perhaps 20% over the first day and worse later; a licensing case
    uses ANS-5.1 with its own uncertainty band, or an inventory calculation.
    It also assumes uniform irradiation at constant power and knows nothing
    about actinides, which dominate after a few years.
    """

    ID = "decay_heat.standard_curve"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"density": BODY}
    CAPABILITY, METHOD = "decay_heat", "standard_curve"
    PROVIDES = ("decay_heat", "heat_source")
    REQUIRES = ()
    PUBLISHES = ("decay_heat",)

    def power(self, t):
        rated = float(self.p("rated_power", 0.0))
        if rated <= 0:
            return 0.0
        irradiation = max(float(self.p("irradiation_time", 3.156e7)), 1.0)
        cooled = max(float(self.p("cooling_time", 0.0)) + t, 1.0)
        try:
            fraction = 0.0622 * (cooled ** -0.2
                                 - (cooled + irradiation) ** -0.2)
        except (OverflowError, ValueError):
            return 0.0
        return rated * max(fraction, 0.0)

    def sources(self, model, t, y, u):
        regions = self.regions(model)
        if not regions:
            return
        total = self.power(t)
        # Split by mass, which is the right split for fuel divided between
        # several bodies and the wrong one for anything else - name the fuel
        # bodies in `where` rather than letting it spread over a whole cask.
        masses = [max(r.mass_kg(), 1e-12) for r in regions]
        weight = sum(masses)
        for region, mass in zip(regions, masses):
            share = total * mass / weight
            model.contribute("heat_source", region.name, share)
            model.contribute("decay_heat", region.name, share)

    def publish(self, model, t, y, u, out):
        regions = self.regions(model)
        masses = [max(r.mass_kg(), 1e-12) for r in regions]
        weight = sum(masses) or 1.0
        total = self.power(t)
        for region, mass in zip(regions, masses):
            out[port_name("decay_heat", region.name)] = total * mass / weight


class DecayHeatFromInventory(Domain):
    """
    Decay heat from the inventory the model is actually tracking.

        P = sum_i A_i * Ebar_i

    Where a decay chain is being integrated, the heat is not a correlation -
    it is the activity times the energy each decay releases, and both are
    already in the state vector. This is the honest version of the same
    quantity: it follows whatever the depletion did, including a source term
    that changed, and it keeps working after the correlation's assumptions have
    expired.

    `mean_decay_energy` is in MeV per decay and defaults to a value typical of
    a mixed fission product inventory. Where the nuclide library knows the
    chain, give the energy per nuclide instead.

    Not trustworthy where: the energy is not deposited locally. Neutrinos carry
    off about 5% and are gone; a gamma from a small body deposits somewhere
    else entirely. `local_fraction` is the crude correction and a transport
    calculation is the real one.
    """

    ID = "decay_heat.from_inventory"
    CAPABILITY, METHOD = "decay_heat", "from_inventory"
    PROVIDES = ("decay_heat", "heat_source")
    REQUIRES = ("activity",)
    PUBLISHES = ("decay_heat",)
    FEEDTHROUGH = ("decay_heat",)

    MEV = 1.602176634e-13

    def power(self, model, region, u):
        activity = max(model.input(u, "activity", region.name), 0.0)
        energy = float(self.p("mean_decay_energy", 0.4))        # MeV per decay
        local = min(max(float(self.p("local_fraction", 0.95)), 0.0), 1.0)
        return activity * energy * self.MEV * local

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            watts = self.power(model, region, u)
            if watts:
                model.contribute("heat_source", region.name, watts)
                model.contribute("decay_heat", region.name, watts)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            out[port_name("decay_heat", region.name)] = \
                self.power(model, region, u)


# ===========================================================================
# Dose to somebody standing there
# ===========================================================================

class ShieldingLineOfSight(Domain):
    """
    Dose rate at a distance from an activity, through a shield.

        H = Gamma * A / d^2 * B * exp(-mu x)

    A point kernel: the specific gamma-ray constant turns becquerels into a
    dose rate at a metre, the inverse square carries it out to where the person
    is, and an exponential with a buildup factor takes it through whatever is
    in the way. Buildup matters more than it looks - scattered photons can
    double or treble what a bare exponential predicts through a thick shield,
    and leaving it at 1.0 is the classic way to design a shield that fails its
    survey.

    Shield thickness is taken from a named body if `through` names one, so
    moving a shield or changing what it is made of changes the dose without
    anybody re-entering a number.

    Not trustworthy where: the source is not a point. Close to an extended
    source the inverse square is badly wrong - a line source falls as 1/d and a
    slab does not fall at all until you are well away from it. There is no
    skyshine, no streaming through a penetration, and one energy group, which
    for a mixed spectrum means one photon energy has been chosen to stand for
    all of them.
    """

    ID = "shielding_dose.line_of_sight"
    CAPABILITY, METHOD = "shielding_dose", "line_of_sight"
    PROVIDES = ("ambient_dose",)
    REQUIRES = ("activity",)
    PUBLISHES = ("ambient_dose", "shield_transmission")
    FEEDTHROUGH = ("ambient_dose",)

    def _shield(self, model):
        thickness = float(self.p("shield_thickness", 0.0))
        through = self.p("through", "")
        if through:
            body = model.region(through)
            if body is not None:
                thickness = 2.0 * characteristic_length(body)
        mu = float(self.p("mu", 0.0))                   # 1/m
        if mu <= 0:
            return 1.0, thickness
        buildup = max(float(self.p("buildup", 1.0)), 1.0)
        return min(buildup * math.exp(-mu * thickness), 1.0), thickness

    def dose(self, model, region, u):
        activity = max(model.input(u, "activity", region.name), 0.0)
        if activity <= 0:
            return 0.0, 1.0
        # Sv/h at 1 m per Bq. 1.4e-13 is about right for Co-60 and is the
        # number to replace with the one for your own nuclide.
        gamma = float(self.p("gamma_constant", 1.4e-13))
        distance = max(float(self.p("distance", 1.0)), 1e-3)
        transmission, _x = self._shield(model)
        return gamma * activity / distance ** 2 * transmission, transmission

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            value, _x = self.dose(model, region, u)
            if value:
                model.contribute("ambient_dose", region.name, value)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            value, transmission = self.dose(model, region, u)
            out[port_name("ambient_dose", region.name)] = value
            out[port_name("shield_transmission", region.name)] = transmission


DOMAINS = [ProfileSource, ProfileDose, ProfileFlux, ProfileCurrent,
           ProfileFlow,
           DecayHeatStandardCurve, DecayHeatFromInventory,
           ShieldingLineOfSight]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
