"""
Every study file the app ships, refined until it says what its answer is worth.

    python tests/check_qualified_studies.py
    python tests/check_qualified_studies.py 3 14      only those
    python tests/check_qualified_studies.py --no-solvers   the files that name
                                                     no external solver
    python tests/check_qualified_studies.py --solvers      only those that do

`check_qualified.py` establishes that the machinery works, against closed forms
and on the coupled workflow. This is the other half of what stage 7 asks for:
running it over the *advertised* workflows rather than over the ones chosen
because they can be checked by hand. Twenty-seven study files ship with the
app, each a system somebody would actually ask about, and until now not one of
them could say how much of its answer was the mesh.

For each file this opens it the way the app does, shortens its clock so the
sweep is affordable, finds the discretisation settings it actually has, and
runs a `converge` study over them. What comes back per file is: the observed
order on each knob, the band around the extrapolated goal, which knob is
costing the accuracy, and the worst conservation residual any of the runs left
open.

Three things this is not. It is not physics validation - nothing here compares
a study against an experiment, and a converged wrong model is still wrong. It
is not the study's own answer - the clock is cut to a dozen macro steps, so
these are the numbers for a short run of each system and not for the hundred
thousand years the repository file asks for. And a knob reported as resolved
is resolved *for this goal at this length of run*; a slower phenomenon further
down the same clock can need a finer step than its opening minutes do.

What it is: evidence that every advertised workflow can be asked the question,
and a record of which of them are resolved at the settings they ship with.
That is a thing the app could not say about a single one of them before.

And one thing a band cannot say by itself: whether there was anything in space
to refine. Most of these files solve every body as one value, so the only
ladder they have is the time step, and the band that comes back - often a
millionth of a per cent - is time-step error on a lumped model. The plate's
band is a mesh. Printed in one column they read as the same claim, so each row
says which it is, and a lumped file is reported as resting on the lumped-body
assumption, which no refinement here can measure.

Each row is the file's FIRST goal's estimate (`estimates[0]`): its band, its
balances, its restart difference and its space word. A file's other goals are
neither printed nor judged here - study 29's heat_source on Fuel, a Monte
Carlo answer, among them (stage B5, R-725 (2); every goal judged, a Monte
Carlo goal's band against its own error, is a later item).
"""

import math
import os
import sys
import textwrap
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE, os.path.join(ROOT, "scenarios")):
    if path not in sys.path:
        sys.path.insert(0, path)

import g4blocks           # noqa: F401  (registers the block types)
import g4qualify
import g4study
import g4studytypes

STUDIES = os.path.join(ROOT, "studies")

# How much of each study's own clock to run. Twelve macro steps is enough for a
# timestep ladder to have something to measure and short enough that the whole
# sweep finishes: the coarsest rung takes three steps, which is the fewest that
# can show a trend.
STEPS = 12

# The settings worth refining, and how to build a ladder around whatever the
# file already sets. Each ladder has to contain the study's own value, because
# that is what the correction is measured from.
# How much coarser the coarsest rung of an engine's mesh is. A time step can be
# made four times longer and still be a time step; a tetrahedron four times
# larger than a pin's 1.5 mm is wider than its radius, and a ladder whose
# coarsest level is not a mesh of the body measures nothing.
MESH_SPREAD = 2.0


def ladders(study, spread=4.0, in_time=True):
    """Three-level ladders for every discretisation setting this study has.

    `spread` is how much coarser the coarsest rung is. Four is the usual
    choice and it is not always right: a cardiac action potential at four
    times its step is nowhere near the range an extrapolation assumes, and the
    app says so by reporting an order no scheme can achieve. The sweep then
    tries again closer in, which is what a person would do with the same
    finding, rather than recording "cannot say" about a study that is
    perfectly resolved at the step it ships with.
    """
    out = []
    dt = float(study.schedule.get("dt", 0.0) or 0.0)
    if dt > 0 and in_time:
        out.append(g4study.Vary(target="schedule.dt", kind="list",
                                values=[spread * dt, math.sqrt(spread) * dt, dt],
                                source="the file's own step, and two coarser"))
    # The mesh an engine solves a body on, where the study states its size,
    # refined by the path any study type can vary (stage 5c).
    engines = [use.engine for use in study.engine_uses]
    for use in study.engine_uses:
        size = use.params.get("mesh_size")
        if (not isinstance(size, (int, float)) or size <= 0
                or engines.count(use.engine) != 1):
            continue
        wide = min(spread, MESH_SPREAD)
        out.append(g4study.Vary(
            target=f"engines.{use.engine}.params.mesh_size", kind="list",
            values=[wide * size, math.sqrt(wide) * size, size],
            source="the file's own mesh size, and two coarser"))
    for domain in study.domains:
        for name in ("nodes", "cells"):
            value = domain.params.get(name)
            if not isinstance(value, (int, float)) or value < 4:
                continue
            coarse, middle = max(2, int(value) // 4), max(3, int(value) // 2)
            if len({coarse, middle, int(value)}) != 3:
                continue
            out.append(g4study.Vary(
                target=f"domains.{domain.capability}.params.{name}",
                kind="list", values=[coarse, middle, int(value)],
                source="the file's own count, and two coarser"))
    return out


def prepared(path, spread=4.0):
    """One study file, cut down to a sweep that can be run in a minute."""
    study = g4study.Study.load(path)
    spec = study.spec()
    if spec is None:
        return None, None, "carries no system"
    if not study.goals:
        return None, None, "has no goal, so there is no number to resolve"
    dt = float(study.schedule.get("dt", 0.0) or 0.0)
    start = float(study.schedule.get("t_start", 0.0) or 0.0)
    if dt <= 0:
        return None, None, "has no macro step to refine"
    study.schedule["t_end"] = min(float(study.schedule.get("t_end", 0.0)),
                                  start + STEPS * dt)
    entries = ladders(study, spread, in_time=advances_in_time(study, spec))
    if not entries:
        return None, None, "has no discretisation setting to refine"
    # Whatever the file was asking - a map, a fit, a worst corner - this run
    # is asking the other question. Its own `vary` entries go, because a
    # hundred samples of an uncertain input is a different study and a far
    # longer one; the parametric term is `check_qualified.py`'s business.
    study.study_type = "converge"
    study.vary = entries
    study.samples = 0
    # Stage 7 asks four things of each workflow and refinement is one. This is
    # the second: run it whole, then again in two halves through a restart
    # record, and compare the goals. It costs two more runs per file and it is
    # the only way "reproducible" is a measurement rather than a hope.
    study.schedule["check_restart"] = True
    return study, spec, None


def advances_in_time(study, spec):
    """Whether anything a goal reads is integrated in time or asked each step.

    A goal read off engines asked once before the clock starts - a steady
    coupled solve - is the same number at every step and every step size, so
    a time-step ladder on it comes back flat by construction: a band of
    nothing printed beside a real one. So each goal's signal is followed back
    along the wires, and time refinement is offered only where that reaches a
    block that carries state or an engine asked every step. A goal that
    cannot be followed counts as reaching one.
    """
    import g4compile
    import g4reduce
    try:
        plan = g4compile.compile_study(study, spec)
    except Exception:
        return True
    model = getattr(plan, "model", None)
    if model is None or not plan.wired():
        return True
    feeders = {}
    for c in model.connections:
        feeders.setdefault(c.dst, set()).add(c.src)
    regions = [r.name for r in spec.region_list()]
    starts = set()
    for goal in study.goals:
        if not goal.reduce:
            # No reduce block is built for it (g4compile._goal_names_no_number):
            # it reads the port its quantity is published on, so it is followed
            # from the block that publishes it - the model's own, or an engine's.
            # Taken as reaching state unfollowed, it gave study 29 a time ladder
            # study 28 does not get (stage B5, NOTE A of R5_S10_P7_MEND, R-725).
            for region in goal.where or regions:
                producer = _publisher(plan, goal.quantity, region)
                if producer is None:
                    return True
                starts.add(producer)
            continue
        for region in goal.where or regions:
            starts.add(g4reduce.block_name(goal.quantity, region, goal.reduce))
    seen, stack = set(), list(starts)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        block = model.blocks.get(name)
        if block is None or block.is_macro() or block.state_names():
            return True
        stack.extend(feeders.get(name, ()))
    return False


def _publisher(plan, quantity, region):
    """The block whose output a goal with no reduce reads, or None."""
    import g4compile
    import g4domain
    import g4system
    port = g4domain.port_name(quantity, region)
    coupled = getattr(plan, "coupled", None)
    if coupled is not None and coupled.output_spec(port) is not None:
        return coupled.name
    return (g4compile._engine_producing(plan, port)
            or g4compile._engine_producing(plan, g4system.mesh_port_name(quantity, region)))


def resolved_how(refined, lumped):
    """The PASS sentence's classes, in words from the lists they count:
    the space-refined rows, how many of them a time ladder also ran on, and
    the lumped rows (refined in time alone). "N in space and time" counted
    the space list only (R-725 (1))."""
    how = []
    if refined:
        timed = sum(1 for _name, estimate, _took in refined
                    if any(rung.knob.target == "schedule.dt" for rung in estimate.ladders))
        how.append(f"{len(refined)} refined in space, {timed} of them in time")
    if lumped:
        how.append(f"{len(lumped)} in time alone, because they divide no body "
                   f"into cells and rest instead on the lumped-body assumption "
                   f"that every body is one value throughout")
    return how


def _too_coarse(result):
    """Whether a ladder reported an order no scheme could have achieved.

    Which is the app's way of saying the coarsest level is not on the curve
    the extrapolation assumes - a finding about the ladder rather than about
    the study, and one worth acting on rather than recording.
    """
    if not result.estimates:
        return False
    for rung in result.estimates[0].ladders:
        formal = rung.knob.formal_order
        if rung.order is not None and formal and rung.order > formal * 1.3:
            return True
    return False


def names_solvers(name):
    """Whether a shipped study file names an external solver."""
    return bool(g4study.Study.load(os.path.join(STUDIES, name)).engine_uses)


def sweep(numbers=(), solvers=None):
    files = sorted(name for name in os.listdir(STUDIES)
                   if name.endswith(".json"))
    if numbers:
        files = [f for f in files if int(f.split("_", 1)[0]) in numbers]
    if solvers is not None:
        files = [f for f in files if names_solvers(f) == solvers]

    print(__doc__.strip().split("\n\n")[0])
    print()
    print(f"{'file':<30} {'goal':<19} {'band':>10} {'space':>9} "
          f"{'balance':>9} {'restart':>9} {'said':>5}  {'s':>5}")
    print("-" * 110)
    print("each row is the file's first goal's estimate (estimates[0]); its other "
          "goals are neither printed nor judged here")

    rows, skipped, broken, untimed = [], [], [], []
    for name in files:
        study, spec, why = prepared(os.path.join(STUDIES, name))
        if why:
            skipped.append((name, why))
            continue
        if not any(v.target == "schedule.dt" for v in study.vary):
            untimed.append(name)
        began = time.time()
        note = ""
        try:
            result = g4studytypes.run_study(study, spec)
            # An order above what the scheme can give means the coarsest rung
            # is outside the range the extrapolation assumes - not that the
            # study is unresolved. Close the ladder up and ask again, once.
            if _too_coarse(result):
                study, spec, _why = prepared(os.path.join(STUDIES, name),
                                             spread=1.6)
                result = g4studytypes.run_study(study, spec)
                note = "  (ladder closed up after the first was too coarse)"
        except Exception as problem:
            broken.append((name, f"{type(problem).__name__}: {problem}"))
            continue
        took = time.time() - began
        if not result.estimates or result.estimates[0].value is None:
            broken.append((name, "; ".join(result.describe())[:150]))
            continue
        estimate = result.estimates[0]
        rows.append((name, estimate, took))

        band = (f"{estimate.discretisation / abs(estimate.value) * 100:.3g}%"
                if estimate.value else "-")
        closed = (f"{max(estimate.balances.values()):.1e}"
                  if estimate.balances else "-")
        again = ("-" if estimate.restart_difference is None
                 else f"{estimate.restart_difference:.1e}")
        where = estimate.space() or "unknown"
        print(f"{name:<30} {estimate.quantity[:19]:<19} {band:>10} "
              f"{where:>9} {closed:>9} {again:>9} {len(estimate.omitted):>5}  "
              f"{took:5.1f}{note}")

    print()
    for name in untimed:
        print(f"   not refined in time: {name} - its goals read only answers "
              f"solved before the clock starts, so a time step has nothing to "
              f"refine and a ladder on it would be flat by construction")
    for name, why in skipped:
        print(f"   not refined: {name} {why}")
    for name, why in broken:
        print(f"   FAILED     : {name} {why}")
    print()
    return rows, skipped, broken


def main(numbers=(), solvers=None):
    rows, skipped, broken = sweep(numbers, solvers)
    if not rows:
        print("FAIL: no study file produced an estimate")
        return 1

    resolved = [r for r in rows if r[1].resolved()]
    unresolved = [r for r in rows if not r[1].resolved()]
    silent = [r for r in rows if not r[1].omitted]
    drifted = [r for r in rows if r[1].reproducible() is False]
    unchecked = [r for r in rows if r[1].reproducible() is None]

    print(f"{len(rows)} of {len(rows) + len(skipped) + len(broken)} study "
          f"files were refined. {len(resolved)} came back with every ladder "
          f"inside its asymptotic range, {len(rows) - len(silent)} carried "
          f"their assumptions out with the number, and "
          f"{len(rows) - len(drifted) - len(unchecked)} gave the same answer "
          f"after being stopped halfway and continued.")

    # Space, which a band cannot speak for on its own.
    refined = [r for r in rows if r[1].space() == "refined"]
    lumped = [r for r in rows if r[1].space() == "lumped"]
    unrefined = [r for r in rows if r[1].space() == "unrefined"]
    unknown = [r for r in rows if r[1].space() is None]
    print()
    print(f"   In space: {len(refined)} refined, {len(lumped)} with nothing to "
          f"refine, {len(unrefined)} divided into cells that no ladder refined, "
          f"{len(unknown)} that could not say.")
    if refined:
        print("      Refined in space: " + ", ".join(r[0] for r in refined))
    if lumped:
        print(textwrap.fill(
            f"Nothing to refine in space: {len(lumped)} file(s) divide no body "
            f"into cells, so their only ladder was the time step and their "
            f"bands are time-step error, however small. What limits those "
            f"answers is the lumped-body assumption - every body one value "
            f"throughout - and no refinement here can measure it.",
            width=78, initial_indent="      ", subsequent_indent="      ",
            break_on_hyphens=False))
    if unresolved:
        print()
        print("   Not resolved, and what each one says about itself:")
        for name, estimate, _took in unresolved:
            reasons = list(estimate.incomplete_ladders)
            for rung in estimate.ladders:
                if rung.asymptotic():
                    continue
                if rung.diverging():
                    reasons.append(f"{rung.knob.label} is not converging")
                elif rung.order is None:
                    reasons.append(f"{rung.knob.label} gave no measurable order")
                else:
                    reasons.append(
                        f"{rung.knob.label} came back at order "
                        f"{rung.order:.2f}, which is above what the scheme can "
                        f"give - the coarsest level is outside the range the "
                        f"extrapolation assumes")
            print(f"      {name}: " + "; ".join(reasons))
    print()

    failures = []
    if unresolved:
        failures.append(f"{len(unresolved)} study file(s) did not resolve: "
                        + ", ".join(r[0] for r in unresolved))
    if skipped:
        failures.append(f"{len(skipped)} requested study file(s) were skipped")
    if broken:
        failures.append(f"{len(broken)} study file(s) could not be refined at all")
    open_balances = [r for r in rows if r[1].balanced() is False]
    if open_balances:
        failures.append(
            f"{len(open_balances)} left a conservation residual open: " +
            ", ".join(r[0] for r in open_balances))
    if silent:
        failures.append(
            f"{len(silent)} produced no stated assumptions, so the number "
            f"arrived without the conditions it holds under: " +
            ", ".join(r[0] for r in silent))
    if drifted:
        failures.append(
            f"{len(drifted)} gave a different answer after being stopped and "
            f"continued: " + ", ".join(r[0] for r in drifted))
    if unchecked:
        failures.append(
            f"{len(unchecked)} could not be checked for reproducibility at "
            f"all: " + ", ".join(r[0] for r in unchecked))
    if unrefined:
        failures.append(
            f"{len(unrefined)} solve a body on cells that no ladder refined, so "
            f"their bands say nothing about the mesh they ran on: " +
            ", ".join(r[0] for r in unrefined))
    if unknown:
        failures.append(
            f"{len(unknown)} could not say whether anything in them is divided "
            f"into cells, so 'resolved' would be claimed without saying of "
            f"what: " + ", ".join(r[0] for r in unknown))
    expected = {name for name in os.listdir(STUDIES)
                if name.endswith(".json")
                and (not numbers or int(name.split("_", 1)[0]) in numbers)
                and (solvers is None or names_solvers(name) == solvers)}
    completed = {row[0] for row in rows}
    if completed != expected or len(completed) != len(rows):
        failures.append("the sweep did not cover each requested study exactly once")

    for line in failures:
        print("FAIL: " + line)
    if failures:
        return 1
    how = resolved_how(refined, lumped)
    said = (f"every requested study file is resolved for the tested shortened "
            f"run ({'; '.join(how)}). Each carries its assumptions out with its "
            f"number, closed every conservation residual it reported, and "
            f"gives the same answer after being stopped halfway and continued. "
            f"That is three of stage 7's four clauses, measured per file. The "
            f"fourth, independent benchmark evidence, needs a reference from "
            f"outside the app and exists for three of these - see "
            f"check_qualified.py.")
    for index, line in enumerate(textwrap.wrap(said, 72, break_on_hyphens=False)):
        print(("PASS: " if index == 0 else "      ") + line)
    return 0


if __name__ == "__main__":
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    chosen = (True if "--solvers" in flags else
              False if "--no-solvers" in flags else None)
    sys.exit(main(tuple(int(a) for a in sys.argv[1:] if not a.startswith("--")),
                  chosen))
