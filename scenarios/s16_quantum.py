"""
16. A superconducting quantum processor, and the cosmic rays going through it.

A muon or a gamma deposits a few hundred keV in the silicon substrate. That
energy downconverts into phonons, the phonons break Cooper pairs across the
whole chip at once, and the quasiparticles they leave behind decohere every
qubit they touch - which is why the errors are correlated, and why an error
correcting code that assumes independent failures does not save you.

Nothing here is nuclear engineering, and the app does not need to be told that.
The pieces are ones it already has: energy deposited per unit mass, a
production yield per hundred electronvolts, a recombination reaction, and a
body at ten millikelvin. Quasiparticles are another transient species, and a
cosmic ray is a dose that stops.

The last part is what matters. A hit is an *event*: it arrives, it is over in
microseconds, and the whole question is what happens afterwards. Until the
schedule shapes existed the app could only apply a source that never stopped,
and a cosmic ray that keeps arriving is not a cosmic ray.
"""

import common as c
import math

# 2*Delta for aluminium is about 0.36 meV, and phonon downconversion leaves
# roughly 0.57 E/Delta quasiparticles - so about 3e5 of them per 100 eV
# deposited. That is the g value, in exactly the units the app already uses.
DELTA_EV = 1.8e-4
QP_PER_100EV = 0.57 * 100.0 / DELTA_EV
COOPER_PAIRS_PER_CM3 = 4.0e18       # in aluminium, roughly
RECOMBINATION_K = 3.3e14          # L/mol/s
HIT_WIDTH = 2.0e-5               # seconds


def build(deposit_keV=300.0, hit_at=1.0e-3):
    spec = c.system([
        c.box("Stage", 6.0, material="G4_Cu", color="0.8 0.5 0.2 0.3"),
        c.box("Substrate", (2.5, 0.02, 2.5), mother="Stage",
              material="G4_Si", color="0.3 0.3 0.5 0.8"),
    ], world_half=30.0)

    c.fill(spec, "Stage", "Copper", temperature=0.010, fixed=True,
           chemistry=False)
    c.fill(spec, "Substrate", mixture=c.mixture({"Silicon": 1.0}),
           temperature=0.010)

    # Quasiparticles and the pairs they recombine into. Neither is a molecule
    # anybody would put in a bottle, which is what `transients` is for.
    spec.transients = ["QP", "CP"]
    spec.g_values = {"QP": QP_PER_100EV}
    # Recombination is second order in the quasiparticle density, which is the
    # whole reason a burst decays as 1/t rather than exponentially - and why
    # the tail is so much longer than a naive lifetime suggests.
    spec.reactions = f"2 QP -> CP    ; k={RECOMBINATION_K}"

    mass = spec.regions["Substrate"].mass_kg()
    # keV -> J -> Gy, delivered over a 20 us window.
    window = HIT_WIDTH
    dose_rate = deposit_keV * 1e3 * 1.602176634e-19 / mass / window

    s = c.study("Cosmic ray hit", kind="transient", t_end=0.05, dt=2.0e-4)
    s.schedule["rtol"] = 1e-6
    # These inventories are ~1e-16 mol: a 1e-9 mol absolute tolerance cannot
    # resolve them. Keep thermal tolerances separate from quasiparticle ones.
    s.schedule["atol_by_state"] = {
        f"model:{body}:{species}": 1e-24
        for body in ("Stage", "Substrate") for species in ("QP", "CP")}

    # `moles.QP` rather than `moles`: the substrate holds quasiparticles
    # and Cooper pairs, and a goal that does not say which is a goal that
    # reads back as nothing at all.
    c.goal(s, "How many quasiparticles does one hit make?", "moles.QP",
           ["Substrate"])
    c.goal(s, "How long do they last?", "moles.QP", ["Substrate"])

    c.use(s, "chemistry", "kinetics", ["Substrate"],
          why="quasiparticle recombination")
    c.use(s, "radiolysis", "g_values", ["Substrate"],
          why="pair breaking by the deposited energy")
    c.use(s, "dose_schedule", "profile", ["Substrate"],
          why="a cosmic ray is an event, not a field",
          shape="pulse", value=dose_rate, start=hit_at, width=window)
    c.use(s, "heat", "lumped", why="the stage has to take the energy away")
    return s, spec, mass


def density_per_cm3(moles, volume_m3):
    return moles * 6.02214076e23 / (volume_m3 * 1e6)


def analytic_inventory(deposit_keV, volume_litres, elapsed):
    """Exact well-mixed constant-production pulse followed by recombination."""
    total = QP_PER_100EV * deposit_keV * 1000 / 100 / 6.02214076e23
    source = total / HIT_WIDTH
    loss = 2 * RECOMBINATION_K / volume_litres
    pulse_time = min(max(elapsed, 0), HIT_WIDTH)
    end = math.sqrt(source / loss) * math.tanh(math.sqrt(source * loss) * pulse_time)
    return end / (1 + loss * end * max(elapsed - HIT_WIDTH, 0))


def main():
    c.banner(16, "Superconducting quantum computer",
             "one cosmic ray, and the correlated errors it leaves behind")
    check = c.Check()
    print()

    volume = None
    print("   deposit   peak x_qp     x_qp at 1 ms   x_qp at 10 ms   "
          "recovery")
    rows = []
    for keV in (100.0, 300.0, 1000.0, 3000.0):
        s, spec, mass = build(deposit_keV=keV)
        volume = spec.regions["Substrate"].volume_m3()
        r = c.run(s, spec)
        moles = c.series(r, "moles.QP", "Substrate")
        clock = c.times(r)
        peak = max(moles) if moles else 0.0

        def at(when):
            return r.runs[0].result.at("model.moles.QP@Substrate", when)

        x_peak = density_per_cm3(peak, volume) / COOPER_PAIRS_PER_CM3
        x_1ms = density_per_cm3(at(2.0e-3), volume) / COOPER_PAIRS_PER_CM3
        x_10ms = density_per_cm3(at(1.1e-2), volume) / COOPER_PAIRS_PER_CM3
        rows.append((keV, x_peak, x_1ms, x_10ms))
        reference = analytic_inventory(keV, spec.regions["Substrate"].volume_litres(), .010)
        relative_error = abs(at(.011) / reference - 1)
        check.that(f"{keV:g} keV tail agrees with analytical recombination",
                   relative_error < 2e-5, f"relative error {relative_error:.3g}")
        print("   %6.0f keV  %.3e     %.3e      %.3e      %.0f%% gone"
              % (keV, x_peak, x_1ms, x_10ms,
                 100 * (1 - x_10ms / max(x_peak, 1e-30))))

    check.that("a bigger deposit makes more quasiparticles",
               all(a[1] < b[1] for a, b in zip(rows, rows[1:])),
               "%.2e to %.2e" % (rows[0][1], rows[-1][1]))
    check.that("the burst decays away once the particle has gone",
               all(row[3] < 0.5 * row[1] for row in rows),
               "%.0f%% recovered by 10 ms at the largest deposit"
               % (100 * (1 - rows[-1][3] / max(rows[-1][1], 1e-30))))
    check.value("peak quasiparticle fraction for a 300 keV hit", rows[1][1],
                "", low=1e-12, high=1e-2)

    # Second-order recombination has a signature, and it is not the one you
    # would guess. dn/dt = -2kn^2 goes to 1/(2kt) whatever it started from, so
    # after a few milliseconds every hit is on the same curve.
    late = [row[3] for row in rows]
    check.that("the tails converge - after 10 ms the chip has forgotten how "
               "big the hit was",
               max(late) / max(min(late), 1e-30) < 1.3,
               "%.2e to %.2e across a thirtyfold range of deposit"
               % (min(late), max(late)))

    print()
    print("   That convergence is the whole character of the problem. Thirty")
    print("   times the deposited energy gives a much larger peak, but the")
    print("   tail densities are much closer ten milliseconds later. They")
    print("   approach the common 1/t recombination limit at late times.")
    print("   So the tail is set by the recombination constant rather than by")
    print("   the particle - and the tail is what matters, because a surface")
    print("   code cycle is microseconds and this density persists for")
    print("   milliseconds. Thousands of cycles run on a chip that is not in")
    print("   its ground state, and they fail together.")

    print()
    print("   Two honest limits. The heat capacities here are the app's")
    print("   room-temperature values; at 10 mK a metal's specific heat is")
    print("   smaller by orders of magnitude, so any temperature rise above is")
    print("   a floor rather than an estimate. And the quasiparticles are")
    print("   spread uniformly over the substrate - a real hit is local and")
    print("   diffuses outward, which is what makes the errors correlated in")
    print("   *space* as well as in time. That needs the geometry resolved.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
