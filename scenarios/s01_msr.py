"""
1. A molten salt reactor on daily load-follow.

Nothing drives the power in this model. The *load* is driven - the secondary
flow follows a daily cycle - and the power follows it on its own, because that
is what a strong negative temperature coefficient does: take less heat out, the
salt warms, the reactivity falls, the power comes down to meet the demand. The
rod does not move at all.

Getting that right was the whole exercise. A first version drove the rod on a
cycle instead, which is how a reactor with weak feedback is manoeuvred, and it
produced a 95% power swing on a 200 pcm rod - the model saying, correctly, that
this is not how you fly this aircraft.

The question is not "how hot does it get". It is: does a daily swing for twenty
years eat the vessel? So what is measured is damage *per cycle* - creep life
consumed, wall lost - and the extrapolation to years is stated rather than run.
"""

import common as c
import g4motion


def build():
    spec = c.system([
        c.tube("Core", 0.0, 60.0, 120.0, material="G4_WATER",
               color="0.9 0.5 0.1 0.6"),
        c.tube("Vessel", 60.0, 63.0, 120.0, material="G4_STAINLESS-STEEL",
               color="0.6 0.6 0.65 0.6"),
        c.tube("Jacket", 63.0, 80.0, 120.0, material="G4_WATER",
               color="0.2 0.5 0.9 0.3"),
        c.tube("Rod", 0.0, 4.0, 100.0, material="G4_B",
               pos=(0, 0, 0), color="0.2 0.2 0.2 0.9"),
    ], world_half=200.0)

    # A fuel salt: FLiBe carrying uranium. The molecules are what the app
    # already knows; the point is that the same numbers become the transport
    # material and the chemistry's starting inventory.
    c.fill(spec, "Core", mixture=c.mixture({
        "Lithium fluoride (Li-7)": 0.66, "Beryllium fluoride": 0.31,
        "Uranium dioxide (4.95% enriched)": 0.03}), temperature=900.0)
    # A molten salt at 900 K. It matches no ready-made material, so nothing
    # else would say it is a liquid: its largest part, LiF, is a solid
    # (stage 7b, M0b, on the project owner's word).
    spec.regions["Core"].mixture.state_phase(
        "liquid", "the scenario: a molten fuel salt at its operating temperature")
    c.fill(spec, "Vessel", "Inconel 718", temperature=880.0)
    c.fill(spec, "Jacket", "Liquid sodium", temperature=800.0, fixed=True,
           chemistry=False)
    c.fill(spec, "Rod", "Boron carbide, 90% B-10", temperature=800.0,
           chemistry=False)

    # The rod sits still, trimmed to hold the design temperature. It is here
    # because a reactor has one and because the model should show it doing
    # nothing while the power moves - which is the point being made.
    spec.regions["Rod"].motions = [g4motion.Motion(
        target="pos.z", expression="20", minimum=0.0, maximum=40.0)]

    day = 86400.0
    s = c.study("MSR on load-follow", kind="transient", t_end=day, dt=300.0)
    # Point kinetics with a 0.4 ms generation time next to a vessel creeping
    # over decades is nine orders of magnitude in one state vector. The default
    # tolerance resolves the prompt mode far more tightly than a daily
    # manoeuvre needs; 1e-5 costs four times less and moves the answers below
    # by less than a kelvin.
    s.schedule["rtol"] = 1e-5

    c.goal(s, "How far does the power swing?", "neutron_power", ["Core"])
    c.goal(s, "How hot does the fuel salt get?", "temperature", ["Core"])
    c.goal(s, "How much creep life does one day cost?",
           "creep_life_fraction", ["Vessel"], against="creep_spent")
    c.goal(s, "How much wall does one day cost?", "wall_loss", ["Vessel"],
           against="wall_thinned")

    c.use(s, "neutronics", "point_kinetics", ["Core"],
          why="the power is the thing being manoeuvred",
          rated_power=250e6,
          # Strongly negative, which is the whole safety case for a liquid fuel:
          # the salt expands, the fuel leaves the core, the power falls.
          alpha_fuel=-4.0e-5, reference_temperature=900.0,
          # About 200 pcm over the rod's full 40 cm travel - a manoeuvring
          # rod, not a shutdown rod. Worth more than that and the daily
          # cycle simply switches the reactor off and on.
          alpha_rod=-5.0e-6, rod_body="Rod", rod_reference=0.0,
          generation_time=4.0e-4)
    c.use(s, "motion", "scheduled", ["Rod"], why="the rod is part of the model")
    c.use(s, "heat", "lumped", why="everything has a temperature")
    # The demand. Full flow overnight, throttled to 60% through the middle of
    # the day, ramped rather than stepped because a step is not a manoeuvre.
    c.use(s, "flow_schedule", "profile", ["Core"],
          why="the load is what is being followed",
          shape="table", points=[(0.0, 1200.0), (21600.0, 1200.0),
                                 (32400.0, 720.0), (61200.0, 720.0),
                                 (72000.0, 1200.0), (86400.0, 1200.0)])
    c.use(s, "convection", "correlation", ["Core"],
          why="the salt carries the heat to the exchanger",
          T_in=830.0, cp=2390.0, h=8000.0, area=450.0)
    c.use(s, "thermal_stress", "constrained_1d", ["Vessel"],
          why="the vessel is held by its own hoop",
          # Stress-free at the design temperature, because a vessel is relieved
          # there. What is left is the swing, which is the load-follow load.
          stress_free_temperature=880.0, constraint=0.18)
    c.use(s, "creep", "larson_miller", ["Vessel"],
          why="the question is the vessel's life",
          lmp_a=29100.0, lmp_b=4000.0, C=20.0)
    c.use(s, "corrosion", "parabolic", ["Vessel"],
          why="the fuel salt is also the corrodant",
          # A fluoride salt does not build a protective scale the way steam
          # does, so this is run as the non-protective case.
          kp0=3.0e-5, Q=150e3, pilling_bedworth=1.0)
    # The steady hoop stress the vessel is under, which is what creep actually
    # acts on. The daily thermal swing rides on top of it.
    c.apply_load(s, "applied_stress", 55e6, ["Vessel"])
    return s, spec


def main():
    c.banner(1, "Molten salt reactor, daily load-follow",
             "load cycle -> power follows by feedback -> vessel creep and corrosion")
    s, spec = build()
    result = c.run(s, spec)
    c.show(result)
    check = c.Check()
    print()

    power = c.series(result, "neutron_power", "Core")
    T = c.series(result, "temperature", "Core")
    life = c.final(result, "creep_life_fraction", "Vessel")
    loss = c.final(result, "wall_loss", "Vessel")
    flow = c.peak(result, "mass_flow", "Core")

    if power:
        swing = (max(power) - min(power)) / max(power)
        print("   power        %.3f to %.3f of rated  (%.0f%% swing)"
              % (min(power), max(power), 100 * swing))
        check.that("the load cycle moves the power by roughly a third, "
                   "with the rod stationary",
                   0.15 < swing < 0.6, "%.0f%%" % (100 * swing))
    if T:
        print("   salt         %.0f to %.0f K" % (min(T), max(T)))
        check.that("the fuel temperature follows the power",
                   max(T) - min(T) > 1.0,
                   "%.1f K of swing" % (max(T) - min(T)))
    print("   secondary flow %.0f kg/s at full load" % (flow or 0.0))
    rho = c.series(result, "reactivity", "Core")
    if rho:
        print("   reactivity swings %.0f to %.0f pcm, all of it feedback"
              % (min(rho), max(rho)))

    print()
    if life:
        years = 1.0 / (life * 365.0) if life > 0 else float("inf")
        print("   creep life used in one day: %.3e" % life)
        print("   -> rupture in about %.0f years at this duty" % years)
        check.that("the vessel lasts longer than a day and less than for ever",
                   0 < life < 1e-3, "%.3e per day" % life)
    if loss:
        mm_per_year = loss * 365.0 * 1000.0
        print("   wall lost in one day:       %.3e m  (%.3f mm/year)"
              % (loss, mm_per_year))
        check.that("corrosion is slow but not nothing",
                   0 < mm_per_year < 10.0, "%.3f mm/year" % mm_per_year)
    stress = c.peak(result, "stress_vm", "Vessel")
    check.value("peak vessel stress", stress, "Pa", low=1e6, high=1e9)

    print()
    print("   What this does not answer: point kinetics assumes the flux shape")
    print("   holds, and in a liquid fuel the precursors drift downstream with")
    print("   the salt - which is a loss of delayed neutrons this model does")
    print("   not have. That is what an engine reporting beta_eff is for.")
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
