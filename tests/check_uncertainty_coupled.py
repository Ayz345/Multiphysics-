"""
An uncertainty study through two solvers in a loop: study 28's fuel pin with its power and its conductivity
uncertain, every trial OpenMC's heating and meshfem's temperature iterated until they agree.

Stage B5, P-7 (Gate's rulings of 7 December 2026, R-676 to R-692). The study ships:

    studies/29_uncertainty_pin.json

It is 28's pin and engines - OpenMC through pin_loop.json, meshfem / g4fem through pin_loop_meshfem.json, a picard
loop to 0.02 - as an uncertainty study of 32 trials over two inputs:

    engines.openmc.params.source_rate     normal, 2.7e14 neutrons/s, sd 5 %     (the pin's power)
    engines.meshfem.params.conductivity   uniform, 2.5 to 3.5 W/(m K)

It asks a fourth question beside 28's three temperatures: the watts OpenMC deposits in the fuel. Every trial runs
at OpenMC's one seed, 1729, as shipped. So the Monte Carlo scatter is not sampled into the spread; the engine's own
error is shown beside it. That error is an upper bound here, the eight axial cells' deviations summed
(g4native.py l.3456-3462), because the connection names no tally over the whole fuel.

No closed form holds for a coupled case. What is checked (ROADMAP.md, stage B5, Done when (5)):

  A1  reopenable   the shipped file opened, saved, reopened and compiled through the System workspace's own code;
                   the reopened study's type, samples, inputs and goals are the file's
  A2  complete     every trial valid for every goal, and every trial's loop closed under its tolerance
  A3  the column   the heating's engine error read in every trial, per body, and its largest equal to the largest
                   the trials recorded; the three temperatures read none, and the study says so in words
  A4  beside       the heating's sample standard deviation over three times that largest engine error
  A5  first run    each trial's FIRST transport run (t = 0, sweep 1) deposits watts per source neutron within
                   4 of the two runs' engine errors combined of the reference run's:
                       abs(h_i / S_i - h_ref / S_ref) x S_i <= 4 x sqrt(e_i^2 + e_ref^2)
                   and A5 has the power to tell: a source rate that never reached OpenMC (h_i = h_ref) would fail
                   that bound in at least 8 of the 32 trials

A5's premises, from code and from the records:
  (i)   The heating is the tally times source_rate x 1.602176634e-19 (g4native.py l.3402-3403), summed over the
        bins (l.3428-3436). It is linear in source_rate and in nothing else that is varied.
  (ii)  The first transport run's cells take the means of a temperature field meshfem solved first, before any
        heat arrived: a zero-heat solve at the trial's own conductivity, with 900 K held on the side. So the cells
        are at 900 K to the solver's rounding, and that rounding is the conductivity's. The farthest any trial's
        cells sit from 900 K is printed beside A5.
  (iii) pin_loop.json states no restart (g4native.py l.2226, l.3488), so no bank carries one trial's source into
        another trial's first run.
  (iv)  The reference is study 28 as shipped: the same particles, batches, inactive cycles and seed.
  (v)   Each e is OpenMC's own error on the run's watts, as its response gives it. Here that is an upper bound, the
        bins' deviations summed (g4native.py l.3456-3462), so the bound is conservative.
WHY A5 IS NOT EXACT, from a diagnostic run and the 32 first runs (stage B5, P-7, R-698 to R-700). Study 28 was run
twice as shipped, and once at one trial's source rate and conductivity. The models OpenMC was handed for its first
call differed only in six cells' temperatures, by at most 6e-13 K; the seed, the settings and every other line
were the same. The two runs at equal temperatures agreed to 4e-16 relative. The run at the trial's temperatures
moved by 1.6e-3 per source neutron, inside OpenMC's own error on it (2.5e-3, an upper bound). Over the 32 trials,
2 first runs came back equal to the reference's (to 2.2e-16) and 30 did not. The 30 fell on six values, from
6.2e-5 to 1.6e-3, most of them repeated, and the two equal ones had cells farther from 900 K than the
reference's. So OpenMC reads the cells' temperatures through something coarser than their 17 digits (not read
here: its source is not in this tree), and a temperature that moves at its thirteenth digit may or may not give
another Monte Carlo run. Equality across trials is held against OpenMC's own error, never against a float
tolerance.
A5 reads the first run's watts and their error from the response OpenMC answered, under the key ("heat_source",
"Fuel"), and its cells from that run's own model.xml. A value missing there fails A5; it is never skipped. Every
trial's first run is printed, with how many agree with the reference's to 1e-9 relative (bit-near).

Shown, not asserted:
  - each trial's watts per source neutron after the loop, against the reference's (the solved temperatures move
    the cross-sections);
  - each temperature rise over 900 K, against rise_ref x (heat / heat_ref) x (k_ref / k). Linear conduction makes
    that exact only for a heat of one shape, and the feedback and the noise move the shape.

The studies and connections are found from this file's own place. Every run is given its connections by absolute
path and writes into a temporary folder of its own, outside the tree. Needs preCICE, gmsh, scikit-fem and OpenMC
through WSL; without them the check says it is not runnable here. It takes about 43 minutes.

    python tests/check_uncertainty_coupled.py
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# The app opens a study from its own folder (A1). Every run below is given its connections by absolute path.
os.chdir(ROOT)

import g4interview                                       # noqa: E402
import g4mapping                                          # noqa: E402
import g4native                                           # noqa: E402
import g4study                                            # noqa: E402
import g4studytypes                                       # noqa: E402

SHIPPED = ROOT / "studies" / "29_uncertainty_pin.json"
REFERENCE = ROOT / "studies" / "28_coupled_pin.json"
CONNECTIONS = {"openmc": ROOT / "examples" / "engines" / "pin_loop.json",
               "meshfem": ROOT / "examples" / "engines" / "pin_loop_meshfem.json"}
POWER = "engines.openmc.params.source_rate"
CONDUCTIVITY = "engines.meshfem.params.conductivity"
HEAT = ("heat_source", "Fuel")          # the key OpenMC's response keeps the fuel's watts under
NOISE = "heat_source@Fuel"              # and the name the run's record keeps their error under
BOUND = 4.0             # A5: a first run's miss, in the two runs' engine errors combined (R-693)
POWER_FLOOR = 8         # A5's power: of the study's 32, the trials a rate that never reached OpenMC must fail (R-694)
NEAR = 1e-9             # a first run this close to the reference's, relative, is counted bit-near (printed only)
KEEP = None             # a folder each first run's response.json is copied into, or None


class Recorder:
    """Every evaluate each bridge was handed, in order, with the adapter that made it."""

    def __init__(self):
        self.calls = []

    def wrap(self, cls):
        original = cls.evaluate
        calls = self.calls

        def evaluate(adapter, request, ctx=None):
            response = original(adapter, request, ctx)
            calls.append(SimpleNamespace(engine=cls.ID, adapter=adapter, response=response))
            return response
        return patch.object(cls, "evaluate", evaluate)

    def transport_runs(self):
        """OpenMC's runs grouped by the adapter that made them: each trial compiles a plan of its own
        (g4studytypes.py, Runner.trial), so one group is one trial's, in order."""
        groups = []
        for call in self.calls:
            if call.engine != "openmc":
                continue
            if groups and groups[-1][0].adapter is call.adapter:
                groups[-1].append(call)
            else:
                groups.append([call])
        return groups


def opened(path, folder):
    """A study file, its connections named from this tree and its files sent to `folder`."""
    study = g4study.Study.load(str(path))
    for use in study.engine_uses:
        use.params["config"] = str(CONNECTIONS[use.engine])
        use.params["workdir"] = folder
    return study


def through_the_app(path, folder):
    """Open, save, reopen and compile: the System workspace's own code, headless (check_coupled_study.py)."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    flow._render = lambda: None
    flow.title_var = SimpleNamespace(value="", set=lambda v: None, get=lambda: flow.study.title)
    with patch.object(g4interview.filedialog, "askopenfilename", return_value=str(path)):
        flow._open_study()
    assert flow.current == "review" and flow._resolved, flow.current
    saved = Path(folder) / "saved_29.json"
    with patch.object(g4interview.filedialog, "asksaveasfilename", return_value=str(saved)), \
            patch.object(g4interview.messagebox, "showinfo"):
        flow._save_study()
    with patch.object(g4interview.filedialog, "askopenfilename", return_value=str(saved)):
        flow._open_study()
    return flow, flow.plan(rebuild=True)    # what the Run button compiles


def first_run(group, cells, surface, name):
    """A trial's first transport run: its watts and OpenMC's error on them, the source rate it ran at, and its
    cells' worst distance from the held surface temperature, read from the model.xml OpenMC ran in that run's own
    folder. Where KEEP names a folder, the run's response.json is copied there as NAME_response.json."""
    call = group[0]
    heat = (getattr(call.response, "values", None) or {}).get(HEAT)
    spread = ((getattr(call.response, "coefficients", None) or {}).get("monte_carlo_std_dev") or {})
    error = (spread.get(HEAT[0]) or {}).get(HEAT[1])
    rate = call.adapter.options().get("source_rate")
    folder = Path([line for line in call.response.log if "artifacts:" in line][-1].split("artifacts:")[1].strip())
    root = ElementTree.parse(folder / "model.xml").getroot()
    temperatures = {int(cell.get("id")): float(cell.get("temperature").split()[0])
                    for cell in root.iter("cell") if cell.get("temperature")}
    distance = max(abs(temperatures[cell] - surface) for cell in cells)
    if KEEP is not None:
        kept = Path(KEEP) / f"{name}_response.json"
        assert not kept.exists(), kept
        shutil.copyfile(folder / "response.json", kept)
    return SimpleNamespace(heat=heat, error=error, rate=rate, distance=distance, folder=folder)


def number(value, spec):
    """A value formatted, or its repr where there is none: both of judge's messages are built before it judges."""
    return format(value, spec) if value is not None else repr(value)


def comparable(study):
    return (study.study_type, study.samples, [entry.to_dict() for entry in study.vary],
            [goal.to_dict() for goal in study.goals])


def main():
    for module in ("gmsh", "skfem"):
        try:
            __import__(module)
        except ImportError:
            print(f"not runnable here: {module} is not installed in {sys.executable}")
            return 0
    usable, why = g4mapping.available()
    if not usable:
        print(f"not runnable here: preCICE is not reachable: {why}")
        return 0
    meshfem = json.loads(CONNECTIONS["meshfem"].read_text(encoding="utf-8"))
    surface = float(meshfem["boundary"]["Fuel"]["side"])
    k_reference = float(meshfem["conductivity"])
    cells = [int(cell) for cell in
             json.loads(CONNECTIONS["openmc"].read_text(encoding="utf-8"))["regions"]["Fuel"]["cells"]]
    shipped = g4study.Study.load(str(SHIPPED))
    goals = {goal.id: goal for goal in shipped.goals}
    tol = float(shipped.schedule["coupling_tol"])
    iters = int(shipped.schedule["coupling_iters"])
    failures = []

    def judge(ok, passed, failed):
        print(f"PASS: {passed}" if ok else f"FAIL: {failed}")
        if not ok:
            failures.append(failed)

    with tempfile.TemporaryDirectory(prefix="uncertainty_coupled_") as folder:
        assert not Path(folder).resolve().is_relative_to(ROOT), folder

        # -- A1: reopenable ------------------------------------------------------------
        flow, plan = through_the_app(SHIPPED, folder)
        if plan.unavailable:
            print("not runnable here: " + "; ".join(plan.unavailable))
            return 0
        same = comparable(flow.study) == comparable(shipped)
        judge(plan.ready() and same,
              f"A1: {SHIPPED.name} opened, saved, reopened and compiled by the System workspace's own code; the "
              f"reopened study is an {flow.study.study_type} study of {flow.study.samples} trials over "
              f"{', '.join(entry.target for entry in flow.study.vary)}, with goals "
              f"{', '.join(goal.id + ' ' + goal.quantity for goal in flow.study.goals)}, as the file says",
              f"A1: {SHIPPED.name} reopened through the app is not the file: ready {plan.ready()}, the same type, "
              f"samples, inputs and goals {same}; {plan.problems}")

        # -- the reference: study 28 as shipped ----------------------------------------------
        recorder = Recorder()
        reference = opened(REFERENCE, folder)
        started = time.time()
        with recorder.wrap(g4native.OpenMCAdapter), recorder.wrap(g4native.MeshedHeatAdapter):
            outcome = g4studytypes.run_study(reference, reference.spec())
        best = outcome.best()
        assert best is not None, outcome.describe()
        groups = recorder.transport_runs()
        assert len(groups) == 1, len(groups)
        ref_first = first_run(groups[0], cells, surface, "reference")
        assert ref_first.heat is not None, "the reference's first transport run kept no watts"
        ref_goals = {name: g4studytypes.goal_value(best.result, goal) for name, goal in goals.items()}
        # The reference's watts per source neutron, before any feedback: what every trial's first run is held to.
        per_source = ref_first.heat / ref_first.rate
        print(f"the reference, {REFERENCE.name} as shipped, in {time.time() - started:.0f} s: "
              f"{len(groups[0])} transport runs, loop {best.result.coupling_effort()}; first run "
              f"{ref_first.heat:.6f} W at {ref_first.rate:g} neutrons/s ({per_source:.6e} W per neutron/s), its "
              f"cells within {ref_first.distance:.2e} K of {surface:g} K; the goals "
              + ", ".join(f"{name} {value:.4f}" for name, value in ref_goals.items()))

        # -- the ensemble -------------------------------------------------------------------
        recorder.calls.clear()
        study = opened(SHIPPED, folder)
        study.schedule["workers"] = 1
        samples = study.samples
        started = time.time()
        with recorder.wrap(g4native.OpenMCAdapter), recorder.wrap(g4native.MeshedHeatAdapter):
            ensemble = g4studytypes.run_study(study, study.spec())
        wall = time.time() - started
        done = [trial for trial in ensemble.runs if trial.ok()]
        groups = recorder.transport_runs()
        firsts = [first_run(group, cells, surface, trial.label.replace(" ", "_"))
                  for trial, group in zip(ensemble.runs, groups)]
        print(f"the uncertainty study, {samples} trials: {len(done)} of {len(ensemble.runs)} ran, in {wall:.0f} s "
              f"({wall / max(len(ensemble.runs), 1):.1f} s a trial); {len(recorder.calls)} evaluate calls")
        for line in ensemble.describe():
            print("      " + line)
        answer = ensemble.answer or {}

    # -- A2: complete ------------------------------------------------------------------------
    reports = {report["goal"]: report for report in answer.get("goals", [])}
    incomplete = [(name, report["valid"], report["status"]) for name, report in reports.items()
                  if report["valid"] != samples or report["status"] != "complete"]
    loops = [(trial.label,) + tuple(trial.result.coupling_effort()) for trial in done]
    unclosed = [loop for loop in loops if not (loop[2] < tol and loop[1] <= iters)]
    judge(len(done) == samples == len(ensemble.runs) and sorted(reports) == sorted(goals) and not incomplete
          and not unclosed,
          f"A2: {len(done)} of {samples} trials valid for each of {', '.join(sorted(reports))}; every loop closed "
          f"under {tol:g} in {min((loop[1] for loop in loops), default=None)} to "
          f"{max((loop[1] for loop in loops), default=None)} sweeps (worst residual "
          f"{number(max((loop[2] for loop in loops), default=None), '.3g')})",
          f"A2: {len(done)} of {samples} trials ran ({len(ensemble.runs)} returned); goals not complete "
          f"{incomplete}; loops not closed {unclosed[:3]}")

    # -- A3: the engine's own error, read in every trial ----------------------------------------
    heat_report = reports.get("g4") or {}
    noise = heat_report.get("engine_noise")
    recorded = [(getattr(trial.result, "noise", None) or {}).get(NOISE) for trial in done]
    largest = max((value for value in recorded if value is not None), default=None)
    read_every = (noise is not None and noise["trials"] == samples and noise["of"] == samples
                  and noise["read_as"] == ["quantity@body"] and None not in recorded
                  and noise["largest"] == largest)
    temperatures_none = [name for name in ("g1", "g2", "g3")
                         if (reports.get(name) or {}).get("engine_noise") is not None]
    said = "\n".join(ensemble.describe()).count("no trial reported an engine statistical error on it")
    judge(read_every and not temperatures_none and said == 3,
          f"A3: the heating's engine error read in {samples} of {samples} trials, per body, its largest "
          f"{number(largest, '.4f')} W the largest the trials recorded under {NOISE}; the three temperatures read none, and "
          f"the study says so three times",
          f"A3: the column is not as recorded: {noise!r} against the trials' largest {largest!r} ({recorded.count(None)} "
          f"trials recorded none); temperature goals with an error {temperatures_none}; the words said {said} times")

    # -- A4: the spread beside the error -------------------------------------------------------
    statistics = heat_report.get("statistics") or {}
    spread = statistics.get("sample_sd")
    judge(spread is not None and largest is not None and spread > 3 * largest,
          f"A4: the heating's sample standard deviation {number(spread, '.3f')} W is "
          f"{number(spread / largest if spread is not None and largest else None, '.1f')} times the largest engine "
          f"error {number(largest, '.4f')} W (over 3 asked)",
          f"A4: the heating's sample standard deviation {spread!r} W is not over 3 x the largest engine error "
          f"{largest!r} W")

    # -- A5: every trial's first transport run against the reference's ------------------------------
    # Each first run against the reference's, in watts at the trial's own rate: abs(h_i / S_i - h_ref / S_ref) x S_i,
    # held to BOUND x sqrt(e_i^2 + e_ref^2), each e the run's own error as OpenMC's response gives it - an upper
    # bound here (the bins' deviations summed), so the test is conservative. Its power: the same bound on a rate
    # that never reached OpenMC (h_i = h_ref), whose miss would be h_ref x abs(1 - S_i / S_ref).
    print(f"      A5, each trial's first transport run (h W, its error e W, S neutrons/s, k W/(m K), the cells' "
          f"farthest from {surface:g} K, the miss in combined errors, relative):")
    worst, nearest, unread, near, caught = (0.0, None), 0.0, [], 0, 0
    for trial, first in zip(ensemble.runs, firsts):
        rate, k = trial.assignments[POWER], trial.assignments[CONDUCTIVITY]
        nearest = max(nearest, first.distance)
        if first.heat is None or first.error is None or first.rate != rate or ref_first.error is None:
            unread.append((trial.label, first.heat, first.error, first.rate, rate))
            print(f"        {trial.label:<10} UNREAD: h {first.heat!r}, e {first.error!r}, ran at {first.rate!r} "
                  f"for {rate!r}")
            continue
        combined = (first.error ** 2 + ref_first.error ** 2) ** 0.5
        miss = abs(first.heat / rate - per_source) * rate / combined
        relative = abs(first.heat / rate / per_source - 1.0)
        near += relative <= NEAR
        caught += ref_first.heat * abs(1.0 - rate / ref_first.rate) > BOUND * combined
        print(f"        {trial.label:<10} h {first.heat:.6f}  e {first.error:.4f}  S {rate:.6e}  k {k:.6f}  cells "
              f"{first.distance:.2e} K  miss {miss:.3f}  relative {relative:.3e}")
        if miss >= worst[0]:
            worst = (miss, (trial.label, rate, k, first.distance, relative))
    complete = len(groups) == len(firsts) == len(ensemble.runs) == samples and not unread
    judge(complete and worst[0] <= BOUND,
          f"A5: every trial's first transport run deposits the reference's watts per source neutron within "
          f"{BOUND:g} of the two runs' engine errors combined: worst {worst[0]:.3f} (trial, source rate, k, cells "
          f"from {surface:g} K, relative: {worst[1]}); {near} of {len(firsts)} bit-near (within {NEAR:g} "
          f"relative), {len(firsts) - near} not; the cells within {nearest:.2e} K of {surface:g} K",
          f"A5: a trial's first transport run is not the reference's per source neutron within {BOUND:g} combined "
          f"engine errors: worst {worst[0]:.3f} at (trial, source rate, k, cells from {surface:g} K, relative) "
          f"{worst[1]}; {len(firsts)} first runs for {len(ensemble.runs)} trials ({len(groups)} plans); unread or "
          f"at another rate {unread[:3]}")
    judge(complete and caught >= POWER_FLOOR,
          f"A5's power: a source rate that never reached OpenMC would fail the same bound in {caught} of "
          f"{samples} trials (at least {POWER_FLOOR} asked)",
          f"A5's power: a source rate that never reached OpenMC would fail the same bound in only {caught} of "
          f"{samples} trials (at least {POWER_FLOOR} asked), so A5 cannot tell")

    # -- shown, not asserted ---------------------------------------------------------------------
    heat_ref = ref_goals["g4"]
    after, rises = (0.0, None), {name: (0.0, None) for name in ("g1", "g2", "g3")}
    for trial in done:
        rate, k = trial.assignments[POWER], trial.assignments[CONDUCTIVITY]
        heat = g4studytypes.goal_value(trial.result, goals["g4"])
        miss = heat / rate / (heat_ref / ref_first.rate) - 1.0
        if abs(miss) >= abs(after[0]):
            after = (miss, (trial.label, rate, k))
        for name in rises:
            rise = g4studytypes.goal_value(trial.result, goals[name]) - surface
            scaled = (ref_goals[name] - surface) * (heat / heat_ref) * (k_reference / k)
            off = rise / scaled - 1.0
            if abs(off) >= abs(rises[name][0]):
                rises[name] = (off, (trial.label, rate, k))
    print(f"      shown, not asserted - after the loop, the watts per source neutron against the reference's: worst "
          f"{after[0]:+.3e} at (trial, source rate, k) {after[1]}")
    for name, (off, where) in rises.items():
        print(f"      shown, not asserted - {name} ({goals[name].reduce}): the rise over {surface:g} K against "
              f"rise_ref x heat / heat_ref x {k_reference:g} / k: worst {off:+.3e} at {where}")

    if failures:
        print(f"\n{len(failures)} of the checks above failed")
        return 1
    print("\nAn uncertainty study through OpenMC and meshfem in a loop: the shipped file reopens, every trial "
          "closes its loop, the engine's own error is shown beside the spread it does not make, and every first "
          "transport run is the reference's per source neutron.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
