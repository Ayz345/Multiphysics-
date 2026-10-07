"""
g4flow.py - things moving, and things carried.

Four capabilities that all come down to a velocity somebody else needs: a
coolant flow that sets a heat transfer coefficient, a boiling margin that says
whether that coefficient collapses, a plume that turns an inventory into a dose
somewhere downwind, and a wake that turns one machine's extraction into its
neighbour's shortfall.

None of this is computational fluid dynamics and none of it pretends to be.
These are the network and correlation forms an engineer uses to size a loop
before anybody meshes anything - one number per body, algebraic where it can be
and integrated where it must. `convection.cfd` is where a real solve belongs,
and it is an engine.
"""

import math

from g4domain import (BODY, Domain, GAS_CONSTANT, characteristic_length,
                      outer_area, port_name)
import g4regions


def _fluid_density(domain, region):
    """
    What is flowing, not what it is flowing past.

    The body a flow domain is attached to is usually the thing being cooled -
    a concrete overpack, a fuel channel, a heated wall - and taking its density
    for the coolant's is wrong by three orders of magnitude when the coolant is
    air. State `density` for anything but a body made of its own coolant.
    """
    stated = domain.stated_or("density", None)
    if stated is not None:
        return max(stated, 1e-6)
    try:
        return max(region.density() * 1000.0, 1e-3)
    except Exception:
        return 1.0


def _position(region, axis="z"):
    """Where a body's centre is, in metres."""
    volume = getattr(region, "volume", None) or {}
    pos = volume.get("pos", {}) or {}
    unit = g4regions.UNIT_M.get(volume.get("pos_unit",
                                           volume.get("unit", "cm")), 1e-2)
    try:
        return float(pos.get(axis, 0.0)) * unit
    except (TypeError, ValueError):
        return 0.0


# ===========================================================================
# Flow
# ===========================================================================

class FlowResistance(Domain):
    """
    A flow driven by a stated pressure difference against a stated resistance.

        dp = K * m_dot^2 / (2 rho A^2)     ->   m_dot = A sqrt(2 rho dp / K)

    The whole hydraulic network reduced to one loop: a pump or a head supplies
    dp, everything in the path adds to K, and what comes out is the flow every
    convective correlation in the model then needs. It is algebraic, published
    as a source, so the heat balance sees it at the same substep.

    Not trustworthy where: the network branches. One loop cannot express
    parallel channels sharing a header, and the interesting failure of a
    parallel array - one channel starving while its neighbours carry more - is
    exactly what a single resistance hides. It is also incompressible and
    single phase; above about 10% quality the two-phase multiplier dominates K
    and this is out by more than a factor of two.
    """

    ID = "flow_network.resistance"
    CAPABILITY, METHOD = "flow_network", "resistance"
    PROVIDES = ("mass_flow", "pressure")
    REQUIRES = ()
    PUBLISHES = ("mass_flow", "velocity")

    def flow(self, model, y, region):
        # Zero, which every door that seeds the catalogue writes, is no
        # override: read as a flow it stopped a pumped loop whatever its head.
        # A stopped pump is a pressure rise of zero.
        stated = self.stated_or("mass_flow", None)
        if stated is not None:
            return stated
        head = float(self.p("pressure_rise", 0.0))          # Pa
        loss = max(float(self.p("K", 10.0)), 1e-9)
        area = float(self.p("flow_area", 0.0)) or \
            max(outer_area(region) * 0.05, 1e-6)
        density = _fluid_density(self, region)
        if head <= 0:
            return 0.0
        return area * math.sqrt(2.0 * density * head / loss)

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            model.contribute("mass_flow", region.name,
                             self.flow(model, y, region))

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            flow = self.flow(model, y, region)
            area = float(self.p("flow_area", 0.0)) or \
                max(outer_area(region) * 0.05, 1e-6)
            density = _fluid_density(self, region)
            out[port_name("mass_flow", region.name)] = flow
            out[port_name("velocity", region.name)] = flow / (density * area)


class NaturalCirculation(FlowResistance):
    """
    Flow that exists only because something is hot.

        m_dot = A sqrt( 2 rho^2 g beta (T_hot - T_cold) H / K )

    The buoyancy head against the loop resistance. This is the flow a reactor
    has after the pumps stop, the flow a dry cask has always had, and the flow
    a solar chimney runs on - and it is a feedback loop rather than a boundary
    condition, because the temperature difference driving it is the one it is
    removing.

    That feedback is why it is a domain: the flow is recomputed at every
    substep from the temperatures the heat balance has reached, so a loss of
    forced flow settles onto its own natural-circulation equilibrium rather
    than being told what that equilibrium is.

    Not trustworthy where: the loop boils, stalls or reverses. Two-phase
    natural circulation can carry far more heat and can also flow-oscillate,
    neither of which is here. Below a few kelvin of driving temperature the
    square root makes the flow small and the correlation constants stop
    meaning anything.
    """

    ID = "flow_network.natural_circulation"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"expansion": 2e-4}
    STATED_BY = {"expansion": "beta"}
    CAPABILITY, METHOD = "flow_network", "natural_circulation"
    REQUIRES = ("temperature",)

    def flow(self, model, y, region):
        # Blank is this body, as the catalogue says - not its starting
        # temperature, which is what an empty name read as a name gave.
        hot = self.p("hot") or region.name
        cold = self.p("cold", "")
        t_hot = model.temperature(y, hot) if hot else region.temperature
        if cold:
            t_cold = model.temperature(y, cold)
        else:
            t_cold = float(self.p("cold_temperature", 293.15))
        delta = t_hot - t_cold
        if delta <= 0:
            return 0.0
        beta = float(self.p("beta", 0.0)) or \
            3.0 * self.material(region, "expansion", t_hot)
        height = max(float(self.p("height", 0.0)) or
                     4.0 * characteristic_length(region), 1e-3)
        loss = max(float(self.p("K", 10.0)), 1e-9)
        area = float(self.p("flow_area", 0.0)) or \
            max(outer_area(region) * 0.05, 1e-6)
        density = _fluid_density(self, region)
        return area * math.sqrt(2.0 * density ** 2 * 9.80665 * beta * delta
                                * height / loss)


class TwoPhaseCorrelation(Domain):
    """
    Boiling: how much vapour there is, and how close the surface is to burning
    out.

        x     = (h - h_f) / h_fg                        thermal equilibrium quality
        alpha = x / (x + (1 - x) (rho_g/rho_f) S)       slip, Zuber-Findlay form
        q_chf = 0.131 h_fg sqrt(rho_g) [sigma g (rho_f - rho_g)]^0.25   Zuber
        chf_ratio = q_chf / q_applied

    The margin to critical heat flux is one of the few numbers in thermal
    hydraulics that is a genuine cliff: below it the wall is wet and cool,
    above it the wall dries out and the temperature jumps by hundreds of
    kelvin in under a second. Reporting the ratio rather than the flux is
    deliberate - the criterion `chf_margin` is written against the ratio, and a
    ratio is what a limit is set on.

    Not trustworthy where: the flow matters. Zuber's correlation is for pool
    boiling, so it has no mass flux, no quality dependence and no channel
    geometry, all three of which move real CHF by factors. A licensing case
    uses a look-up table (Groeneveld) or a subchannel code; this is for finding
    out whether you are anywhere near the cliff at all.
    """

    ID = "two_phase.correlation"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"specific_heat": BODY, "density": BODY}
    CAPABILITY, METHOD = "two_phase", "correlation"
    PROVIDES = ("void_fraction", "chf_ratio")
    REQUIRES = ("heat_source", "mass_flow", "temperature")
    PUBLISHES = ("void_fraction", "chf_ratio", "quality")
    # the applied heat flux comes in from outside
    FEEDTHROUGH = ("chf_ratio",)

    def _numbers(self, model, y, region, u):
        temperature = model.temperature(y, region.name)
        saturation = float(self.p("saturation_temperature", 373.15))
        latent = float(self.p("latent_heat", 2.257e6))          # J/kg
        rho_f = float(self.p("liquid_density", 0.0)) or \
            max(region.density() * 1000.0, 1.0)
        rho_g = float(self.p("vapour_density", 0.6))
        surface = float(self.p("surface_tension", 0.0589))      # N/m
        slip = float(self.p("slip_ratio", 1.0))

        capacity = region.heat_capacity(temperature)
        mass = max(region.mass_kg(), 1e-12)
        specific = capacity / mass
        # Equilibrium quality from how far past saturation the enthalpy is.
        quality = (temperature - saturation) * specific / latent
        quality = min(max(quality, 0.0), 1.0)
        if quality <= 0:
            void = 0.0
        else:
            void = quality / (quality + (1.0 - quality) * (rho_g / rho_f) * slip)

        area = float(self.p("heated_area", 0.0)) or outer_area(region)
        power = max(model.input(u, "heat_source", region.name), 0.0)
        applied = power / area if area > 0 else 0.0
        chf = 0.131 * latent * math.sqrt(rho_g) * \
            (surface * 9.80665 * max(rho_f - rho_g, 1.0)) ** 0.25
        ratio = chf / applied if applied > 0 else 1e6
        return quality, void, min(ratio, 1e6)

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            _q, void, ratio = self._numbers(model, y, region, u)
            model.contribute("void_fraction", region.name, void)
            model.contribute("chf_ratio", region.name, ratio)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            quality, void, ratio = self._numbers(model, y, region, u)
            out[port_name("quality", region.name)] = quality
            out[port_name("void_fraction", region.name)] = void
            out[port_name("chf_ratio", region.name)] = ratio


# ===========================================================================
# What gets out, and where it goes
# ===========================================================================

class GaussianPlume(Domain):
    """
    A release, carried downwind.

        C(x) = Q / (2 pi u sy sz) * exp(-h^2 / 2 sz^2)      at ground level
        sy, sz from Pasquill-Gifford, by stability class

    The screening model every environmental assessment starts with, and the one
    a regulator recognises. It turns a radioactive inventory into a
    concentration at a fence line, which is the number a limit is written
    against - an activity in a building is not a dose to anybody.

    Release is a fraction of the inventory per second, so a leak that grows as
    the inventory decays does the right thing on its own.

    Not trustworthy where: the terrain or the weather do anything. Flat ground,
    steady wind, one stability class, no building wake, no rain washing it out,
    no plume rise from a hot release. Each of those is worth a factor of a few,
    and in a valley at night the model is not conservative - it is wrong.
    """

    ID = "dispersion.gaussian_plume"
    CAPABILITY, METHOD = "dispersion", "gaussian_plume"
    PROVIDES = ("air_concentration",)
    REQUIRES = ("activity",)
    PUBLISHES = ("air_concentration", "release_rate")
    FEEDTHROUGH = ("air_concentration", "release_rate")

    # Briggs open-country coefficients: sigma = a x (1 + b x)^c
    STABILITY = {
        "A": (0.22, 1e-4, -0.5, 0.20, 0.0, 1.0),
        "B": (0.16, 1e-4, -0.5, 0.12, 0.0, 1.0),
        "C": (0.11, 1e-4, -0.5, 0.08, 2e-4, -0.5),
        "D": (0.08, 1e-4, -0.5, 0.06, 1.5e-3, -0.5),
        "E": (0.06, 1e-4, -0.5, 0.03, 3e-4, -1.0),
        "F": (0.04, 1e-4, -0.5, 0.016, 3e-4, -1.0),
    }

    def sigmas(self, distance):
        klass = str(self.p("stability", "D")).upper()[:1]
        ay, by, cy, az, bz, cz = self.STABILITY.get(klass, self.STABILITY["D"])
        x = max(distance, 1.0)
        sy = ay * x * (1.0 + by * x) ** cy
        sz = az * x * (1.0 + bz * x) ** cz
        return max(sy, 1e-3), max(sz, 1e-3)

    def concentration(self, model, y, region, u):
        activity = model.input(u, "activity", region.name)
        fraction = float(self.p("release_fraction_per_second", 0.0))
        release = float(self.p("release_rate", 0.0)) or activity * fraction
        if release <= 0:
            return 0.0, 0.0
        speed = max(float(self.p("wind_speed", 3.0)), 0.1)
        distance = max(float(self.p("distance", 1000.0)), 1.0)
        height = float(self.p("release_height", 10.0))
        sy, sz = self.sigmas(distance)
        value = release / (2.0 * math.pi * speed * sy * sz) \
            * math.exp(-0.5 * (height / sz) ** 2)
        return value, release

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            value, _release = self.concentration(model, y, region, u)
            model.contribute("air_concentration", region.name, value)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            value, release = self.concentration(model, y, region, u)
            out[port_name("air_concentration", region.name)] = value
            out[port_name("release_rate", region.name)] = release


class JensenWake(Domain):
    """
    One machine standing in another's wake.

        deficit = (1 - sqrt(1 - Ct)) / (1 + 2 k x / D)^2
        u       = u_free * (1 - deficit)
        P       = 0.5 rho A Cp u^3
        thrust  = 0.5 rho A Ct u^2

    The Jensen (Park) model: a linearly expanding wake with the momentum
    deficit spread uniformly across it. It is forty years old, it is what wind
    farm layout software still uses for a first pass, and its virtue is that
    the cube in the power law turns a 10% velocity deficit into a 27% energy
    loss - which is why turbine spacing is an economic decision rather than an
    aerodynamic one.

    Thrust is published as a force, so the same wake that costs energy also
    drives the blade root stress. But the mean thrust is not what fatigues a
    blade - turbulence is, and Jensen on its own has none. So the Frandsen
    added-turbulence model rides alongside it:

        I_add = 0.9 / (1.5 + 0.3 (x/D) sqrt(u))
        I_eff = sqrt(I_ambient^2 + I_add^2)          worst upstream wake

    which is the form IEC 61400-1 uses for exactly this purpose. Without it the
    model reports *less* fatigue inside a wake, because the waked machine sees
    a lower mean thrust - an answer with the wrong sign, and the kind that is
    worse than no answer at all. With it, a waked machine makes less power and
    sees a rougher load, which is what the spacing decision is actually about.

    Not trustworthy where: the array is deep or the wind turns. Wake meandering
    and partial waking are absent, superposition of several wakes is the simple
    sum of squares, and this is one wind speed from one direction down an
    aligned row - which is the worst case rather than the annual average.
    """

    ID = "wake_field.jensen"
    CAPABILITY, METHOD = "wake_field", "jensen"
    PROVIDES = ("velocity", "power_output", "force", "turbulence")
    REQUIRES = ()
    PUBLISHES = ("velocity", "power_output", "wake_deficit", "turbulence")

    def _speed(self, model, region):
        """(wind speed, total deficit, effective turbulence intensity)."""
        free = float(self.p("wind_speed", 9.0))
        diameter = max(float(self.p("rotor_diameter", 120.0)), 1.0)
        thrust_coefficient = min(max(float(self.p("Ct", 0.75)), 0.0), 0.99)
        decay = float(self.p("wake_decay", 0.05))
        ambient = float(self.p("turbulence_intensity", 0.08))
        axis = str(self.p("wind_axis", "x"))
        here = _position(region, axis)

        squared, added = 0.0, 0.0
        for other in model.regions:
            if other.name == region.name:
                continue
            upstream = here - _position(other, axis)
            if upstream <= 0.1 * diameter:
                continue                    # beside it or in front of it
            deficit = (1.0 - math.sqrt(1.0 - thrust_coefficient)) / \
                (1.0 + 2.0 * decay * upstream / diameter) ** 2
            squared += deficit ** 2
            # Frandsen: the nearest wake is the one that sets the added
            # turbulence, so it is a maximum rather than a sum.
            spacing = upstream / diameter
            added = max(added, 0.9 / (1.5 + 0.3 * spacing * math.sqrt(free)))
        total = min(math.sqrt(squared), 0.95)
        return (free * (1.0 - total), total,
                math.sqrt(ambient ** 2 + added ** 2))

    def _numbers(self, model, region):
        speed, deficit, turbulence = self._speed(model, region)
        diameter = max(float(self.p("rotor_diameter", 120.0)), 1.0)
        area = 0.25 * math.pi * diameter ** 2
        density = float(self.p("air_density", 1.225))
        cp = float(self.p("Cp", 0.45))
        rated = float(self.p("rated_power", 0.0))
        power = 0.5 * density * area * cp * speed ** 3
        if rated > 0:
            power = min(power, rated)
        thrust = 0.5 * density * area * float(self.p("Ct", 0.75)) * speed ** 2
        return speed, deficit, power, thrust, turbulence

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            speed, _d, power, thrust, turbulence = self._numbers(model, region)
            model.contribute("velocity", region.name, speed)
            model.contribute("power_output", region.name, power)
            model.contribute("force", region.name, thrust)
            model.contribute("turbulence", region.name, turbulence)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            speed, deficit, power, _thrust, turbulence = \
                self._numbers(model, region)
            out[port_name("velocity", region.name)] = speed
            out[port_name("power_output", region.name)] = power
            out[port_name("wake_deficit", region.name)] = deficit
            out[port_name("turbulence", region.name)] = turbulence


DOMAINS = [FlowResistance, NaturalCirculation, TwoPhaseCorrelation,
           GaussianPlume, JensenWake]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
