"""
What an answer out of this app is worth, measured rather than asserted.

    python tests/check_qualified.py

Stage 7 is about qualification: an advertised workflow needs documented
assumptions, benchmark evidence, numerical convergence and reproducible
results, and until now the app produced answers with none of that attached.
The `converge` study type is the first piece of it, and this is the check that
says the piece works - on two bodies whose right answer is known in closed
form, so the extrapolation has something to be right about that is not itself.

Five things are demonstrated, in order:

  1. The arithmetic recovers an order and a limit it was never told, from
     three samples of a sequence built to have them.
  2. A cooled plate: the study as written sits a fraction of a kelvin from the
     hand solve, the refinement says how far, and the extrapolation closes it.
  3. A fuel pellet solved as radial shells: the same, in a geometry where
     equal cells hold wildly unequal amounts of material.
  4. The band is honest. Run the same study at four different baselines and
     the band each one quotes has to contain that baseline's real error -
     every time, not on average. A band that is usually right is a band that
     will be believed on the occasion it is not.
  5. And then the whole thing on the advertised workflow rather than on a
     body chosen because it has a closed form: the heated, cooled, reacting,
     transporting, deforming wall that stage 6 built, refined three ways at
     once, its conservation residuals collected, and stopped halfway and
     continued to see whether it comes back the same.

None of this makes either body a validation benchmark against an experiment.
It establishes that when the app says a number is converged to within a band,
the number is, the band is the right size, and the accounting behind it
closed.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import g4blocks           # noqa: F401  (registers the block types)
import g4gen
import g4molecule
import g4qualify
import g4regions
import g4study
import g4studytypes

FAILURES = []


def report(ok, message):
    print(f"{'PASS' if ok else 'FAIL'}: {message}")
    if not ok:
        FAILURES.append(message)


def heading(text):
    print()
    print(text)
    print("=" * 76)


def use(study, capability, method, where=(), **params):
    study.domains.append(g4study.Domain(
        capability=capability, method=method, where=list(where),
        params=params, why="asked for"))


# ---------------------------------------------------------------------------
# 1. The arithmetic, on a sequence whose answer is known by construction
# ---------------------------------------------------------------------------

def manufactured():
    heading("1. Recovering an order and a limit that were never supplied")
    print("""   Three samples of f(h) = 1 + h^p. Nothing is told what p is or
   what the limit is; both come out of the differences alone. The
   uneven ladders are the ones that matter - a real refinement rarely
   doubles cleanly, because a node count is an integer and a step has
   to divide the schedule.
""")
    print("   levels                 true p    measured p     limit")
    print("   " + "-" * 68)
    worst_order = worst_limit = 0.0
    for levels, finer, power in (([4.0, 2.0, 1.0], "down", 1.0),
                                 ([4.0, 2.0, 1.0], "down", 2.0),
                                 ([4.0, 2.0, 1.5], "down", 2.0),
                                 ([8.0, 3.0, 1.0], "down", 1.5),
                                 ([100.0, 10.0, 9.0], "down", 2.0),
                                 ([10, 25, 40], "up", 2.0)):
        knob = g4qualify.Knob("x", levels, finer=finer, formal_order=power)
        values = [1 + knob.size(v) ** power for v in knob.ordered()]
        rung = g4qualify.Ladder(knob, values)
        worst_order = max(worst_order, abs(rung.order - power))
        worst_limit = max(worst_limit, abs(rung.extrapolated - 1.0))
        shown = ", ".join(f"{v:g}" for v in knob.ordered())
        print(f"   {shown:<22} {power:<9g} {rung.order:<13.10f} "
              f"{rung.extrapolated:.10f}")
    report(worst_order < 1e-7 and worst_limit < 1e-7,
           f"every order came back within {worst_order:.1e} of the truth and "
           f"every limit within {worst_limit:.1e}, including the ladders whose "
           f"two refinement ratios differ by tenfold")


# ---------------------------------------------------------------------------
# 2. A cooled plate against its hand solve
# ---------------------------------------------------------------------------

PLATE = dict(side=0.10, half=0.01, t_in=300.0, k=15.0, power=4000.0,
             flow=0.02, cp=4182.0, h=3000.0)


def plate_exact():
    """The steady peak, worked out without the model.

    Everything generated ends up in the stream, so its rise is fixed; the
    surface sits above the effective fluid temperature by q/(hA); and the
    insulated face of a slab with uniform generation sits above the surface by
    qL/(2kA), which is the peak of the parabola.
    """
    p = PLATE
    area = p["side"] ** 2
    ntu = p["h"] * area / (p["flow"] * p["cp"])
    effectiveness = 1.0 - math.exp(-ntu)
    surface = p["t_in"] + p["power"] / (p["flow"] * p["cp"] * effectiveness)
    return surface + p["power"] * 2 * p["half"] / (2 * p["k"] * area)


def plate_study(nodes, levels):
    p = PLATE
    area = p["side"] ** 2
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Wall", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": p["side"] * 50, "half_y": p["side"] * 50,
                    "half_z": p["half"] * 100},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_STAINLESS-STEEL", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Fe"), 1)], density=7.9)
    spec.regions["Wall"].temperature = p["t_in"]

    study = g4study.Study("a cooled plate, refined")
    study.study_type = "converge"
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Wall"])]
    use(study, "heat", "stack_1d", ["Wall"], nodes=nodes, geometry="planar",
        k=p["k"], cooled_face="back", length=2 * p["half"], area=area)
    use(study, "convection", "wall_film", ["Wall"], T_in=p["t_in"],
        mass_flow=p["flow"], cp=p["cp"], h=p["h"], area=area)
    study.loads.append(g4study.Applied(load="heat_load", value=p["power"],
                                       where=["Wall"]))
    study.schedule.update(t_end=4000, dt=100)
    study.vary = [g4study.Vary(target="domains.heat.params.nodes",
                               kind="list", values=list(levels))]
    return study, spec


def plate():
    heading("2. A cooled plate, refined onto its own closed form")
    exact = plate_exact()
    study, spec = plate_study(20, [5, 10, 20, 40])
    out = g4studytypes.run_study(study, spec)
    estimate = out.estimates[0]
    rung = estimate.ladders[0]

    print("   cells      peak (K)     error against the closed form (K)")
    print("   " + "-" * 68)
    for level, value in zip(rung.knob.ordered(), rung.values):
        print(f"   {level:<10g} {value:<12.4f} {value - exact:+.4f}")
    print()
    print(f"   closed form                {exact:.6f} K")
    print(f"   the study as written       {rung.values[-2]:.6f} K   "
          f"({rung.values[-2] - exact:+.4f} K)")
    print(f"   extrapolated               {estimate.value:.6f} K   "
          f"({estimate.value - exact:+.4f} K)")
    print(f"   band it quotes            +/-{estimate.discretisation:.6f} K")
    print()
    print(f"   observed order {rung.order:.3f} against the scheme's formal 2 - "
          f"because\n   `temperature_max` is the hottest cell *centre*, and a "
          f"cell centre is\n   half a cell from the face where the peak of an "
          f"insulated slab is.\n   The field is second order; this observable "
          f"cannot be.")

    before = abs(rung.values[-2] - exact)
    after = abs(estimate.value - exact)
    report(after < before / 5,
           f"extrapolation moved the answer from {before:.4f} K off the closed "
           f"form to {after:.4f} K off it, a factor of {before / after:.0f}")
    report(after < estimate.discretisation,
           f"the band of +/-{estimate.discretisation:.4f} K contains the real "
           f"remaining error of {after:.4f} K")


# ---------------------------------------------------------------------------
# 3. A pellet solved as radial shells
# ---------------------------------------------------------------------------

PELLET = dict(radius=0.0041, height=0.0126, k=3.0, power=300.0, surface=560.0)


def pellet_exact():
    """The centreline of a solid cylinder with uniform generation.

    Integrating q''' r / 2k from the surface inward gives a rise of
    q''' R^2 / 4k, and with q''' = P / (pi R^2 H) the radius cancels:
    the centre sits P / (4 pi k H) above a held surface, whatever R is.
    """
    p = PELLET
    return p["surface"] + p["power"] / (4 * math.pi * p["k"] * p["height"])


def pellet_study(nodes, levels):
    p = PELLET
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
         "params": {"rmax": p["radius"] * 100, "half_z": p["height"] * 50},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    spec.regions["Fuel"].temperature = p["surface"]

    study = g4study.Study("a pellet, refined")
    study.study_type = "converge"
    study.goals = [g4study.Goal(quantity="temperature_max", where=["Fuel"])]
    use(study, "heat", "stack_1d", ["Fuel"], nodes=nodes,
        geometry="cylindrical", k_of_T=str(p["k"]),
        right_temperature=p["surface"])
    study.open.append(g4study.Open(quantity="heat_source", where="Fuel",
                                   answer=p["power"]))
    study.schedule.update(t_end=600.0, dt=60.0, rtol=1e-9, atol=1e-5)
    study.vary = [g4study.Vary(target="domains.heat.params.nodes",
                               kind="list", values=list(levels))]
    return study, spec


def pellet():
    heading("3. A pellet as radial shells, where equal cells are not equal bodies")
    exact = pellet_exact()
    study, spec = pellet_study(16, [4, 8, 16, 32])
    out = g4studytypes.run_study(study, spec)
    if not out.estimates or out.estimates[0].value is None:
        report(False, "the pellet study produced no estimate: "
                      + "; ".join(out.describe()))
        return
    estimate = out.estimates[0]
    rung = estimate.ladders[0]

    print("   shells     centre (K)   error against the closed form (K)")
    print("   " + "-" * 68)
    for level, value in zip(rung.knob.ordered(), rung.values):
        print(f"   {level:<10g} {value:<12.4f} {value - exact:+.4f}")
    print()
    print(f"   closed form  P/(4 pi k H) above the surface   {exact:.6f} K")
    print(f"   the study as written                          "
          f"{rung.values[-2]:.6f} K")
    print(f"   extrapolated                                  "
          f"{estimate.value:.6f} K")
    print(f"   band                                         "
          f"+/-{estimate.discretisation:.6f} K")
    print()
    print("   The outer shell of a 32-cell pellet holds sixty times the "
          "material\n   of the centre one, so an answer averaged by depth "
          "rather than by\n   substance would not converge onto this at all.")

    before = abs(rung.values[-2] - exact)
    after = abs(estimate.value - exact)
    report(after <= before,
           f"refining a radial body closes on the closed form: "
           f"{before:.4f} K -> {after:.4f} K")
    report(after < estimate.discretisation,
           f"the band of +/-{estimate.discretisation:.4f} K contains the real "
           f"remaining error of {after:.4f} K")


# ---------------------------------------------------------------------------
# 4. Is the band honest, or only usually right?
# ---------------------------------------------------------------------------

def honesty():
    heading("4. The band has to contain the error every time, not on average")
    exact = plate_exact()
    print("""   The same plate, refined around four different baselines. Each
   ladder quotes a band; each baseline has a real error against the
   closed form. A band that holds three times in four is worse than
   no band at all, because it would be believed on the fourth.
""")
    print("   baseline   ladder                extrapolated error   band      held")
    print("   " + "-" * 74)
    held = 0
    total = 0
    for nodes, levels in ((8, [4, 8, 16]), (10, [5, 10, 20]),
                          (20, [5, 10, 20, 40]), (30, [15, 30, 60])):
        study, spec = plate_study(nodes, levels)
        out = g4studytypes.run_study(study, spec)
        estimate = out.estimates[0]
        if estimate.value is None or estimate.discretisation is None:
            print(f"   {nodes:<10g} no estimate")
            continue
        error = abs(estimate.value - exact)
        inside = error < estimate.discretisation
        total += 1
        held += 1 if inside else 0
        shown = ",".join(f"{v:g}" for v in levels)
        print(f"   {nodes:<10g} {shown:<21} {error:<20.5f} "
              f"{estimate.discretisation:<9.5f} {'yes' if inside else 'NO'}")
    report(total > 0 and held == total,
           f"the quoted band contained the real error at {held} of {total} "
           f"baselines")


# ---------------------------------------------------------------------------
# 5. The advertised workflow, qualified rather than demonstrated
# ---------------------------------------------------------------------------

def workflow():
    heading("5. A heated, cooled, reacting, deforming body - qualified")
    print("""   The stage notes' first thoroughly supported family is a component
   under load with cooling, chemistry and a mechanical response. Stage 6
   built it and checked each piece against what that piece should do.
   This asks the question that comes after: is the number it produces
   resolved, does its accounting close, and does it survive being
   stopped and continued?

   Three ladders, because three settings decide the answer - the cells
   through the wall, the macro step, and how hard the coupling loop is
   made to work - and only refining all three says which of them is the
   one still costing accuracy.
""")
    import test_local_composition as lc

    study, spec = lc.combined_study(t_end=300.0, dt=50.0)
    study.study_type = "converge"
    study.schedule["check_restart"] = True
    study.schedule.setdefault("coupling_tol", 1e-5)
    # The mesh ladder starts at ten rather than five, and that is a result
    # rather than a preference. Run from five it reported an observed order of
    # 3.2 on a scheme that is second order, which no scheme does - the app
    # refused the band and said so, and what it had detected was the five-cell
    # answer being 8.9 K away while ten to twenty moves 1.0 K. A level that far
    # out is not on the curve the extrapolation assumes, and including it makes
    # the other two say something they do not mean.
    study.vary = [
        g4study.Vary(target="domains.heat.params.nodes", kind="list",
                     values=[10, 20, 40]),
        g4study.Vary(target="schedule.dt", kind="list",
                     values=[200.0, 100.0, 50.0]),
        g4study.Vary(target="schedule.coupling_tol", kind="list",
                     values=[1e-4, 1e-5, 1e-6]),
    ]
    out = g4studytypes.run_study(study, spec,
                                 log=lambda m: print("      | " + m))
    print()
    if not out.estimates or out.estimates[0].value is None:
        for line in out.describe():
            print("   " + line)
        report(False, "the coupled workflow produced no estimate")
        return
    estimate = out.estimates[0]
    for line in out.describe():
        print("   " + line)
    print()

    report(math.isfinite(estimate.value),
           f"the coupled body's {estimate.quantity} came back as "
           f"{estimate.value:.6g} with every level of every ladder run")
    report(estimate.resolved(),
           "every ladder was inside its asymptotic range, so the bands are "
           "evidence rather than arithmetic")
    report(estimate.balanced() is True,
           f"the accounting closed: worst conservation residual "
           f"{max(estimate.balances.values()):.3g} over "
           f"{len(estimate.balances)} reported")
    report(estimate.reproducible() is True,
           f"stopped at the halfway macro boundary and continued through a "
           f"restart record, the answer agreed to "
           f"{estimate.restart_difference:.3g}")
    report(bool(estimate.omitted),
           f"{len(estimate.omitted)} assumption(s) travelled out with the "
           f"number, which no amount of refining touches")
    report(estimate.qualified(),
           "resolved, balanced, reproducible and with its assumptions stated "
           "- which is what this app can now say about an answer and could "
           "not before")


def main():
    print(__doc__.strip().split("\n\n")[0])
    manufactured()
    plate()
    pellet()
    honesty()
    workflow()
    print()
    if FAILURES:
        print(f"FAILED {len(FAILURES)} check(s):")
        for line in FAILURES:
            print("  - " + line)
        return 1
    print("An answer out of this app can now say how much of itself is "
          "the model, how much is the mesh, how much is an input nobody "
          "measured, and what it assumed while doing it. Checked against "
          "two closed forms it never sees, and then on the coupled "
          "workflow itself, where the accounting closed and stopping "
          "halfway changed nothing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
