"""
g4life.py - living tissue as another kind of matter.

Three capabilities the catalog did not have, because the catalog was written
around engineering materials and living systems were simply out of scope. They
are here because the app's own machinery turns out to fit them without being
bent: a cell population is an inventory with a growth term, a dose response is
an accumulator with an exponential read off it, and an action potential is two
coupled states with a diffusive term across the bodies that touch - which is
the same shape as heat conduction, on a different quantity.

The pattern that makes this work is the same one everywhere else in the model:
what a molecule does to a channel, what a channel does to a cell, and what a
cell does to the tissue beside it are three time scales in one state vector,
and the integrator is what stitches them together.

None of this is a clinical tool and none of it should be used as one. Each
class says what it is for and what it will get wrong.
"""

import math

from g4domain import Domain, GAS_CONSTANT, port_name


def _species_index(model, name):
    try:
        return model.species.index(name)
    except (ValueError, AttributeError):
        return None


class LinearQuadratic(Domain):
    """
    Cell survival under radiation, by the linear-quadratic model with repair.

        dD/dt = dose_rate
        dW/dt = dose_rate - mu W                 sublethal damage still open
        dE/dt = alpha*dose_rate + 2*beta*dose_rate*W
        S     = exp(-E)                          surviving fraction
        TCP   = exp(-N0 * S)                     tumour control probability

    The third line is the Lea-Catcheside form written as a rate, which is what
    makes protraction come out right without anybody choosing a G factor. Give
    the same total dose slowly and W stays small, the quadratic term nearly
    vanishes, and the survival rises - which is the entire reason a treatment
    is fractionated, and the reason a dose rate matters and not only a dose.

    Alpha and beta are tissue constants, and their ratio is the number
    radiotherapy is actually planned on: about 10 Gy for a tumour, 3 Gy or less
    for late-responding normal tissue. That difference is the therapeutic
    window, and it is the whole argument for fractionating.

    Not trustworthy where: it is used for anything real. This is the textbook
    model with textbook constants, it has no hypoxia, no repopulation between
    fractions, no cell cycle, no bystander effect and no linear energy transfer
    dependence - a proton's alpha near the Bragg peak is not the alpha of a
    photon. It is here so that a dose the model computed can be carried through
    to a biological endpoint, not so that anybody plans a treatment with it.
    """

    ID = "biological_response.linear_quadratic"
    CAPABILITY, METHOD = "biological_response", "linear_quadratic"
    PROVIDES = ("dose", "survival_fraction")
    REQUIRES = ("dose_rate",)
    PUBLISHES = ("survival_fraction", "tcp", "bed", "ntcp")

    def assumptions(self, model):
        """What a survival fraction out of here rests on, in the user's words.

        The limits above are written for whoever is editing this file. A
        survival fraction is a number somebody reads and acts on, and every
        one of these decides whether it means anything - so they travel with
        the answer rather than staying in the source.
        """
        said = []
        for region in self.regions(model):
            alpha = float(self.p("alpha", 0.0) or 0.0)
            beta = float(self.p("beta", 0.0) or 0.0)
            ratio = (f"an alpha/beta of {alpha / beta:.3g} Gy"
                     if beta > 0 else "a purely linear response")
            said.append(
                f"{region.name}'s survival is the textbook linear-quadratic "
                f"model with {ratio}, and sublethal damage repairing at "
                f"tau = {float(self.p('repair_hours', 1.0) or 1.0):g} h. There "
                f"is no hypoxia in it, no repopulation between fractions, no "
                f"cell cycle and no dependence on linear energy transfer - a "
                f"proton's alpha near the Bragg peak is not a photon's. It "
                f"carries a computed dose through to a biological endpoint; "
                f"it does not plan a treatment.")
        return said

    def publishes(self, model, region):
        # No stated tolerance, no complication probability - and no port for
        # one, rather than a port that reads NaN.
        if float(self.p("ntcp_d50", 0.0)) > 0:
            return self.PUBLISHES
        return tuple(q for q in self.PUBLISHES if q != "ntcp")

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "dose", region.name, ["D", "W", "E"],
                        [0.0, 0.0, 0.0])

    def derivatives(self, model, t, y, dy, u):
        alpha = float(self.p("alpha", 0.3))             # 1/Gy
        beta = float(self.p("beta", 0.03))              # 1/Gy2
        half_life = max(float(self.p("repair_half_life", 1800.0)), 1e-6)
        mu = math.log(2.0) / half_life
        for region in self.regions(model):
            base = model.find("dose", region.name)
            if base is None:
                continue
            rate = max(model.input(u, "dose_rate", region.name), 0.0)
            dy[base] += rate
            dy[base + 1] += rate - mu * max(y[base + 1], 0.0)
            dy[base + 2] += alpha * rate + 2.0 * beta * rate * max(y[base + 1],
                                                                   0.0)

    def publish(self, model, t, y, u, out):
        alpha = float(self.p("alpha", 0.3))
        clonogens = float(self.p("clonogens", 1e7))
        d50 = float(self.p("ntcp_d50", 0.0))
        gamma = float(self.p("ntcp_gamma", 2.0))
        for region in self.regions(model):
            base = model.find("dose", region.name)
            if base is None:
                continue
            dose, effect = y[base], max(y[base + 2], 0.0)
            survival = math.exp(-min(effect, 700.0))
            out[port_name("survival_fraction", region.name)] = survival
            out[port_name("tcp", region.name)] = \
                math.exp(-clonogens * survival)
            out[port_name("bed", region.name)] = effect / alpha if alpha else 0.0
            if d50 > 0:
                # Normal tissue complication, as a plain sigmoid - but in the
                # biologically effective dose rather than the physical one.
                # That is the point of computing BED at all: two schedules
                # delivering the same grays do not carry the same risk, and a
                # sigmoid in physical dose would report them as identical,
                # which is the one thing a fractionation study must not do.
                #
                # d50 is therefore a BED, not a prescription dose.
                effective = effect / alpha if alpha else dose
                out[port_name("ntcp", region.name)] = \
                    1.0 / (1.0 + (d50 / max(effective, 1e-9)) ** (4.0 * gamma))


class MitchellSchaeffer(Domain):
    """
    A cardiac action potential, and a drug that changes it.

        du/dt = h u^2 (1 - u) / tau_in - u / tau_out + stimulus + coupling
        dh/dt = (1 - h) / tau_open      below the gate
              = -h / tau_close          above it

    The Mitchell-Schaeffer model: two variables, four time constants, and every
    one of them means something. tau_in is the fast inward current that makes
    the upstroke, tau_out the repolarising current, tau_open and tau_close the
    recovery of the gate - which is what sets the refractory period and
    therefore whether a second beat arriving early propagates or blocks.

    The coupling term is gap-junction conduction between bodies that touch,
    using the same contact areas the heat balance uses. That makes a row of
    bodies a cable: excite one and the wave travels, at a speed set by the
    conductance and the upstroke. Slow the upstroke and the wave slows, which
    is how a sodium channel blocker becomes a conduction velocity.

    And that is the point of running it here. A drug is a species in the
    inventory, its occupancy of the channel is Langmuir binding on its
    concentration, and the occupancy scales tau_in. Molecule to channel to
    cell to tissue, in one state vector, with the same integrator.

    Not trustworthy where: any real question about a heart. Two variables
    cannot be a real ionic model - no calcium, no potassium, no alternans
    mechanism, no restitution beyond what these four constants happen to give,
    and a phenomenological u that is not a voltage in millivolts. It cannot
    predict proarrhythmia and must not be used to. What it can do honestly is
    show a conduction block appear as a binding constant changes.
    """

    ID = "electrophysiology.mitchell_schaeffer"
    CAPABILITY, METHOD = "electrophysiology", "mitchell_schaeffer"
    PROVIDES = ("membrane_potential",)
    REQUIRES = ("moles",)
    PUBLISHES = ("activation", "block_fraction", "conduction_velocity")

    def assumptions(self, model):
        """Two variables are not an ionic model, and the answer should say so.

        Especially here: a conduction velocity in metres per second and a
        block fraction read like clinical quantities, and somebody reading
        them has no way to know from the number that `u` is phenomenological
        and there is no calcium anywhere in it.
        """
        said = []
        for region in self.regions(model):
            said.append(
                f"{region.name}'s action potential is Mitchell-Schaeffer: two "
                f"variables and four time constants. `membrane_potential` is a "
                f"dimensionless u and not millivolts. There is no calcium, no "
                f"potassium, no alternans mechanism and no restitution beyond "
                f"what those four constants happen to give, so this cannot "
                f"predict proarrhythmia and must not be used to. What it shows "
                f"honestly is a conduction block appearing as a binding "
                f"constant changes.")
        return said

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "membrane_potential", region.name, ["u", "h"],
                        [0.0, 1.0])

    def occupancy(self, model, y, region):
        """How much of the channel the drug is sitting on, 0 to 1."""
        drug = self.p("drug", "")
        if not drug:
            return 0.0
        index = _species_index(model, drug)
        base = model.find("moles", region.name)
        if index is None or base is None:
            return 0.0
        litres = region.volume_litres()
        if litres <= 0:
            return 0.0
        concentration = max(y[base + index], 0.0) / litres      # mol/L
        kd = max(float(self.p("Kd", 1e-6)), 1e-30)
        return concentration / (kd + concentration)

    def stimulus(self, model, t, region):
        if region.name not in [n.strip() for n in
                               str(self.p("pace", "")).split(",") if n.strip()]:
            return 0.0
        period = float(self.p("period", 1.0))
        width = float(self.p("stimulus_width", 0.005))
        strength = float(self.p("stimulus", 0.3))
        start = float(self.p("first_beat", 0.01))
        beats = float(self.p("beats", 0.0))
        if t < start:
            return 0.0
        elapsed = t - start
        if beats > 0 and elapsed > beats * period:
            return 0.0
        return strength / width if (elapsed % period) < width else 0.0

    def derivatives(self, model, t, y, dy, u):
        tau_out = float(self.p("tau_out", 0.10))
        tau_open = float(self.p("tau_open", 0.13))
        tau_close = float(self.p("tau_close", 0.15))
        gate = float(self.p("u_gate", 0.13))
        width = max(float(self.p("gate_width", 0.01)), 1e-6)
        base_tau_in = float(self.p("tau_in", 0.003))
        effect = float(self.p("block_effect", 3.0))

        for region in self.regions(model):
            slot = model.find("membrane_potential", region.name)
            if slot is None:
                continue
            v, h = y[slot], min(max(y[slot + 1], 0.0), 1.0)
            block = self.occupancy(model, y, region)
            # A blocker slows the inward current, which is what makes the
            # upstroke shallower and the wave slower.
            tau_in = base_tau_in * (1.0 + effect * block)
            inward = h * v * v * (1.0 - v) / tau_in
            dy[slot] += inward - v / tau_out + self.stimulus(model, t, region)
            # Smoothed gate: the sharp switch in the published model is a
            # discontinuity an implicit integrator has to step over, and the
            # width below is small next to every other time constant here.
            over = 1.0 / (1.0 + math.exp(-(v - gate) / width))
            dy[slot + 1] += (1.0 - h) / tau_open * (1.0 - over) \
                - h / tau_close * over

        conductance = float(self.p("gap_conductance", 0.0))
        if conductance <= 0:
            return
        for name_a, name_b, area, distance in model.interfaces:
            if not self.carries(model, name_a, name_b) or distance <= 0:
                continue
            a = model.find("membrane_potential", name_a)
            b = model.find("membrane_potential", name_b)
            flow = conductance * area / distance * (y[a] - y[b])
            dy[a] -= flow
            dy[b] += flow

    def carries(self, model, name_a, name_b):
        """A gap conducts current where its conductance is above 0 and both
        bodies hold a membrane potential (F-7 R-215; the wiring above)."""
        return (float(self.p("gap_conductance", 0.0)) > 0
                and model.find("membrane_potential", name_a) is not None
                and model.find("membrane_potential", name_b) is not None)

    def sources(self, model, t, y, u):
        """Active tension, as a stand-in a mechanics model can read."""
        tension = float(self.p("peak_tension", 0.0))
        if tension <= 0:
            return
        for region in self.regions(model):
            slot = model.find("membrane_potential", region.name)
            if slot is not None:
                model.contribute("applied_stress", region.name,
                                 tension * max(y[slot], 0.0))

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("membrane_potential", region.name)
            if slot is None:
                continue
            block = self.occupancy(model, y, region)
            out[port_name("activation", region.name)] = \
                1.0 if y[slot] > float(self.p("u_gate", 0.13)) else 0.0
            out[port_name("block_fraction", region.name)] = block
            # Conduction velocity goes roughly as the square root of the
            # upstroke rate in a cable, so a blocked channel slows it as the
            # square root of the same factor.
            out[port_name("conduction_velocity", region.name)] = \
                float(self.p("reference_velocity", 0.5)) / \
                math.sqrt(1.0 + float(self.p("block_effect", 3.0)) * block)


class PopulationMonod(Domain):
    """
    A growing population eating a substrate.

        mu    = mu_max * S / (Ks + S) * exp(-Ea/R (1/T - 1/T_ref))
        dX/dt = (mu - kd) X
        dS/dt = -mu X / Y

    Monod kinetics: growth saturates when there is plenty and goes linear when
    there is not, which is the shape every batch fermentation has. Biomass and
    substrate are ordinary species in the inventory, so anything else in the
    model - a reaction consuming the product, diffusion between compartments,
    a temperature the heat balance is solving for - acts on them without a
    special case.

    Growth is exothermic, and at high cell density that heat is what sizes the
    cooling. It is published as a source in the same pass everything else uses,
    so the jacket sees it at the substep the growth happened in - which matters,
    because the peak lasts about one doubling time in a run of twenty.

    Not trustworthy where: the culture is not simple. No product inhibition, no
    lag phase, no diauxie, no maintenance metabolism, no oxygen limitation, and
    no distinction between viable and total biomass. A real bioreactor is
    usually limited by mixing or by dissolved oxygen, neither of which is in a
    single Monod term.
    """

    ID = "population_dynamics.monod"
    CAPABILITY, METHOD = "population_dynamics", "monod"
    PROVIDES = ("moles", "heat_source")
    REQUIRES = ("moles", "temperature")
    PUBLISHES = ("growth_rate", "metabolic_heat")

    def publishes(self, model, region):
        # Nothing to report where the biomass and substrate this was pointed
        # at are not species the model carries.
        if self.rate(model, model.initial_state(), region)[1] is None:
            return ()
        if float(self.p("heat_per_mol", 0.0)) > 0:
            return self.PUBLISHES
        return ("growth_rate",)

    def _yield(self):
        # `yield` is a Python keyword, so it cannot be passed as a keyword
        # argument from a study written in Python. Both spellings are accepted.
        value = self.p("yield_coefficient", self.p("yield", 0.4))
        return max(float(value), 1e-9)

    def rate(self, model, y, region):
        base = model.find("moles", region.name)
        biomass = _species_index(model, self.p("biomass", "Biomass"))
        substrate = _species_index(model, self.p("substrate", "Substrate"))
        if base is None or biomass is None or substrate is None:
            return 0.0, None, None, None
        litres = region.volume_litres()
        if litres <= 0:
            return 0.0, None, None, None
        s = max(y[base + substrate], 0.0) / litres
        ks = max(float(self.p("Ks", 0.05)), 1e-12)
        mu_max = float(self.p("mu_max", 3e-4))          # 1/s, ~ 1/h
        temperature = max(model.temperature(y, region.name), 1.0)
        ea = float(self.p("Ea", 0.0))
        if ea:
            reference = float(self.p("reference_temperature", 310.15))
            mu_max *= math.exp(-ea / GAS_CONSTANT * (1.0 / temperature
                                                     - 1.0 / reference))
        mu = mu_max * s / (ks + s)
        return mu, base, biomass, substrate

    def derivatives(self, model, t, y, dy, u):
        death = float(self.p("death_rate", 0.0))
        yield_coefficient = self._yield()
        for region in self.regions(model):
            mu, base, biomass, substrate = self.rate(model, y, region)
            if base is None:
                continue
            x = max(y[base + biomass], 0.0)
            dy[base + biomass] += (mu - death) * x
            dy[base + substrate] -= mu * x / yield_coefficient

    def sources(self, model, t, y, u):
        """Metabolic heat, which is what a jacket is sized against."""
        heat = float(self.p("heat_per_mol", 0.0))       # J per mol of substrate
        if heat <= 0:
            return
        yield_coefficient = self._yield()
        for region in self.regions(model):
            mu, base, biomass, _substrate = self.rate(model, y, region)
            if base is None:
                continue
            consumed = mu * max(y[base + biomass], 0.0) / yield_coefficient
            if consumed > 0:
                model.contribute("heat_source", region.name, consumed * heat)

    def publish(self, model, t, y, u, out):
        heat = float(self.p("heat_per_mol", 0.0))
        yield_coefficient = self._yield()
        for region in self.regions(model):
            mu, base, biomass, _s = self.rate(model, y, region)
            if base is None:
                continue
            out[port_name("growth_rate", region.name)] = mu
            # Reported on its own port as well as contributed, because the
            # peak cooling duty is what a jacket is sized on and it is not
            # readable off a temperature that the jacket is holding down.
            out[port_name("metabolic_heat", region.name)] =                 mu * max(y[base + biomass], 0.0) / yield_coefficient * heat


DOMAINS = [LinearQuadratic, MitchellSchaeffer, PopulationMonod]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
