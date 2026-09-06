"""
21. One system, asked eight different kinds of question.

Every other scenario here runs a system forward and looks at what happened.
That is one of fourteen things the app can be asked, and for a long time it was
the only one any of them did - twenty worked systems, twenty transients, and
the other thirteen study types exercised nowhere but against a single box of
water. Breadth that is only ever described is not breadth.

So this one takes a system that already exists - the wind farm from scenario 9,
because a farm is several bodies and the interesting machine is not the first
one - and puts the same model through the question types in turn. What is
checked is not the physics, which scenario 9 already covers, but that each kind
of question comes back with an answer of the right shape, about the right body.

The right body is the point. A goal here names five turbines, and for a long
time every study type that reduced one to a single number answered with
whichever had been typed first: T1, while T2 was the one taking the damage.
"""

import common as c
import g4catalog
import g4studytypes

D = 120.0                       # rotor diameter, m
YEAR = 3.156e7
ROWS = 5


def build(kind="transient", years=20.0, wind=9.0, spacing_D=5.0):
    """The farm from scenario 9, posed as whichever kind of question."""
    spacing_cm = spacing_D * D * 100.0
    volumes = [c.box("T%d" % (i + 1), (200.0, 200.0, 200.0),
                     pos=(i * spacing_cm, 0, 0), material="G4_Fe",
                     color="0.7 0.75 0.8 0.6") for i in range(ROWS)]
    spec = c.system(volumes, world_half=spacing_cm * ROWS + 2000.0)
    for i in range(ROWS):
        c.fill(spec, "T%d" % (i + 1), "316 stainless steel",
               temperature=283.15, chemistry=False)

    s = c.study("Wind farm asked as %s" % kind, kind=kind,
                t_end=years * YEAR, dt=YEAR / 4.0)
    s.schedule["rtol"] = 1e-5
    every = ["T%d" % (i + 1) for i in range(ROWS)]
    c.goal(s, "How much fatigue does each blade root take?", "fatigue_usage",
           every, against="fatigue_spent")

    c.use(s, "wake_field", "jensen",
          why="one machine standing in another's wake is the whole question",
          wind_speed=wind, rotor_diameter=D, Ct=0.75, Cp=0.45,
          wake_decay=0.04, air_density=1.225, rated_power=6.0e6,
          wind_axis="x", turbulence_intensity=0.08)
    c.use(s, "thermal_stress", "free_expansion",
          why="the thrust has to become a stress before it can fatigue anything",
          section_area=0.004)
    c.use(s, "fatigue", "miner",
          why="a blade is a fatigue design, not a strength design",
          cycles_per_second=0.6, amplitude_from="turbulence", gust_factor=3.0,
          sigma_f=3.0e8, b=-0.10)
    return s, spec


def usage_by_turbine(result):
    return {"T%d" % (i + 1): (c.final(result, "fatigue_usage", "T%d" % (i + 1))
                              or 0.0) for i in range(ROWS)}


def for_export(kind):
    """
    A complete study of one kind, ready to be opened and run.

    The scenario builds each of these inside `main` where the checks can see
    them; this hands back the same thing with whatever the kind needs already
    filled in, so a study file of that type is openable rather than a shell
    that says "nothing to vary".
    """
    years = 400.0 if kind in ("event", "lifetime") else 20.0
    s, spec = build(kind, years=years)
    if kind in ("map",):
        c.vary(s, "domains.wake_field.params.wind_speed", low=7.0, high=12.0,
               steps=5)
    elif kind in ("sensitivity", "bound"):
        c.vary(s, "domains.wake_field.params.wind_speed", low=7.0, high=12.0)
        c.vary(s, "domains.fatigue.params.gust_factor", low=2.0, high=4.0)
    elif kind == "uncertainty":
        s.samples = 40
        c.vary(s, "domains.wake_field.params.wind_speed", kind="uniform",
               low=8.0, high=10.0)
        c.vary(s, "domains.fatigue.params.gust_factor", kind="normal",
               mean=3.0, sd=0.4)
    elif kind == "optimise":
        c.vary(s, "domains.fatigue.params.gust_factor", low=2.0, high=4.0)
    return s, spec


def main():
    c.banner(21, "One system, eight kinds of question",
             "the same wind farm, asked the way each study type asks")
    check = c.Check()
    print()

    # -- what the system actually does, so the rest has something to be right
    #    about ---------------------------------------------------------------
    s, spec = build("transient")
    study_result = c.run(s, spec)
    baseline = study_result.runs[0].result
    usage = usage_by_turbine(study_result)
    worst = max(usage, key=usage.get)
    print("   fatigue used in 20 years, by machine")
    print("      " + "   ".join("%s %.4f" % (k, v) for k, v in usage.items()))
    print("      worst is %s at %.4f, front machine is T1 at %.4f"
          % (worst, usage[worst], usage["T1"]))
    print()
    check.that("the worst machine is not the first one listed", worst != "T1",
               "%s carries the damage" % worst)

    # A goal naming five bodies has to come back as one number, and which one
    # decided it cannot be the order they were typed in.
    goal = s.goals[0]
    reported = g4studytypes.goal_value(baseline, goal, list(usage))
    named = g4studytypes.goal_body(baseline, goal, list(usage))
    check.that("a goal over five bodies reports the worst of them, not the "
               "first", abs(reported - usage[worst]) < 1e-12,
               "reported %.4f, %s has %.4f, T1 has %.4f"
               % (reported, worst, usage[worst], usage["T1"]))
    check.that("and says which machine it was", named == worst, named or "none")

    # -- steady state ------------------------------------------------------
    s, spec = build("steady_state", years=20.0)
    print("   asked as: where does it settle")
    settled = g4studytypes.run_study(s, spec)
    for line in settled.describe():
        print("      " + line)
    check.that("steady state answers", bool(settled.summary))

    # -- event and lifetime: fatigue run long enough to actually spend --------
    s, spec = build("event", years=400.0)
    print()
    print("   asked as: when does it cross")
    crossed = g4studytypes.run_study(s, spec)
    for line in crossed.describe():
        print("      " + line)
    run = crossed.best()
    if run and run.ok():
        crit = g4catalog.criterion("fatigue_spent")
        found = g4studytypes.crossing(run.result, s.goals[0], crit)
        firsts = {}
        for name in usage:
            series = run.result.series(
                g4studytypes.series_for(run.result, "fatigue_usage", name))
            for i, v in enumerate(series):
                if v > crit.value:
                    firsts[name] = run.result.t[i]
                    break
        if firsts and found is not None:
            earliest = min(firsts, key=firsts.get)
            check.that("the crossing is reported for the machine that gets "
                       "there first", found[1] == earliest,
                       "%s at %.4g years, and T1 %s"
                       % (found[1], found[0] / YEAR,
                          ("at %.4g years" % (firsts["T1"] / YEAR))
                          if "T1" in firsts else "never gets there"))
            check.that("and the time is between the samples that straddle the "
                       "limit, not the sample after it",
                       found[0] <= firsts[earliest] + 1e-6,
                       "interpolated %.6g years against a sample at %.6g"
                       % (found[0] / YEAR, firsts[earliest] / YEAR))
        else:
            check.that("nothing crossed in 400 years, so there is no lifetime "
                       "to check", found is None)

    # -- map, over the wind the farm sees ------------------------------------
    s, spec = build("map")
    c.vary(s, "domains.wake_field.params.wind_speed", low=7.0, high=12.0,
           steps=5)
    print()
    print("   asked as: map a range")
    mapped = g4studytypes.run_study(s, spec)
    for line in mapped.describe():
        print("      " + line)
    ok_runs = [r for r in mapped.runs if r.ok()]
    check.that("the map ran every point on its grid", len(ok_runs) == 5,
               "%d of 5" % len(ok_runs))
    values = [g4studytypes.goal_value(r.result, s.goals[0], list(usage))
              for r in ok_runs]
    check.that("and more wind means more fatigue, monotonically",
               all(a < b for a, b in zip(values, values[1:])),
               "%.4f at 7 m/s to %.4f at 12 m/s" % (values[0], values[-1]))

    # -- sensitivity, which must look both ways ------------------------------
    s, spec = build("sensitivity")
    c.vary(s, "domains.wake_field.params.wind_speed", low=7.0, high=12.0)
    c.vary(s, "domains.fatigue.params.gust_factor", low=2.0, high=4.0)
    print()
    print("   asked as: what matters")
    ranked = g4studytypes.run_study(s, spec)
    for line in ranked.describe():
        print("      " + line)
    both_ends = [l for l in ranked.summary
                 if "at the bottom" in l and "at the top" in l]
    check.that("every input was taken to both ends of its range, not just the "
               "top", len(both_ends) == 2, "%d of 2 reported both ways"
               % len(both_ends))

    # -- uncertainty, drawn as a hypercube -----------------------------------
    s, spec = build("uncertainty")
    s.samples = 12
    c.vary(s, "domains.wake_field.params.wind_speed", kind="uniform",
           low=8.0, high=10.0)
    print()
    print("   asked as: how sure are we")
    spread = g4studytypes.run_study(s, spec)
    for line in spread.describe():
        print("      " + line)
    drawn = sorted(r.assignments["domains.wake_field.params.wind_speed"]
                   for r in spread.runs if r.ok())
    slices = len({min(int((v - 8.0) / 2.0 * len(drawn)), len(drawn) - 1)
                  for v in drawn})
    check.that("the samples cover every slice of the range rather than "
               "clumping", slices == len(drawn),
               "%d of %d slices got a draw" % (slices, len(drawn)))

    # -- bound, the corners --------------------------------------------------
    s, spec = build("bound")
    c.vary(s, "domains.wake_field.params.wind_speed", low=7.0, high=12.0)
    print()
    print("   asked as: the worst it could be")
    bounded = g4studytypes.run_study(s, spec)
    for line in bounded.describe():
        print("      " + line)
    check.that("the bound is the worse corner, not the first one",
               any("12" in l for l in bounded.summary),
               "; ".join(bounded.summary[1:2]))

    # -- optimise, which has to be able to refine ----------------------------
    s, spec = build("optimise")
    c.vary(s, "domains.fatigue.params.gust_factor", low=2.0, high=4.0)
    print()
    print("   asked as: the best one")
    best = g4studytypes.run_study(s, spec)
    for line in best.describe():
        print("      " + line)
    tried = sorted({r.assignments.get("domains.fatigue.params.gust_factor")
                    for r in best.runs
                    if r.assignments.get("domains.fatigue.params.gust_factor")
                    is not None})
    finest = min((b - a for a, b in zip(tried, tried[1:])), default=0.0)
    check.that("the search refines below a quarter of the range instead of "
               "stopping on it", finest < (4.0 - 2.0) / 4.0,
               "finest step %.4g over a range of 2, %d values tried"
               % (finest, len(tried)))

    print()
    return check.report()


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
