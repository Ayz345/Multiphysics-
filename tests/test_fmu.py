"""
A network model from another tool, adopted through FMI 2.0 Model Exchange (stage 7b, M3; Gate's rulings 18-20).

    python tests/test_fmu.py

Runs in the app's own Python, which has no FMPy: every FMU here is held by the persistent worker under .venv-engines
(g4fmu_worker.py), as the app holds it. Skipped, said, where that venv or its FMPy is absent. The FMUs under
tests/fmu/ are small ones made for one refusal each (their .mo and provenance beside them); the loop is
examples/engines/natural_loop/. The physics of the loop - its circulation rate against the closed form, rollback,
in-process against worker - is checked by tests/check_natural_loop.py in the solver tier.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples" / "engines"))

import g4compile  # noqa: E402
import g4study  # noqa: E402

FMUS = HERE / "fmu"
LOOP = ROOT / "examples" / "engines" / "natural_loop" / "natural_loop.fmu"
WATER = ROOT / "examples" / "engines" / "natural_loop" / "natural_loop_water.fmu"
ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"


def engines_have_fmpy():
    if not ENGINES.exists():
        return False
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", "import fmpy"], capture_output=True)
    return done.returncode == 0


HAVE = engines_have_fmpy()
WHY = f"the FMU worker needs FMPy in {ENGINES}, which is not there"


def workers():
    """The FMU workers alive on this machine, by process id."""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and "
         "$_.CommandLine -like '*g4fmu_worker.py serve*' } | Select-Object -ExpandProperty ProcessId"],
        capture_output=True, text=True).stdout
    return sorted(line.strip() for line in out.split() if line.strip())


def loop_study(t_end=None, **params):
    import make_studies
    name, study, spec = make_studies.natural_loop()
    for domain in study.domains:
        if domain.method == "fmu":
            domain.params.update(params)
    if t_end is not None:
        study.schedule.update(t_end=t_end)
    path = os.path.join(tempfile.mkdtemp(prefix="test_fmu_"), name)
    study.save(path, spec)
    return g4study.Study.load(path)


CONNECTION = {"heat_input": "Q_heat", "mass_flow_output": "m_flow", "heat_in_output": "Q_in",
              "heat_out_output": "Q_out", "stored_output": "U", "boundary_output": "H_ref"}

# The trip heater's refusal, whatever it declares of its FMU state (review 29, AG1).
EVENTS_REFUSED = ("the test FMU has events this importer does not handle: 1 event indicator(s) and 2 discrete "
                  "variable(s) (tooHot.y, power.u); their switches would never fire under the app's integrator, so "
                  "its answer would be wrong - only an FMU of continuous states is read (declaring "
                  "canGetAndSetFMUstate does not change that)")


def flag_true_copy(fmu, folder):
    """The FMU with its modelDescription.xml declaring canGetAndSetFMUstate="true" - nothing else changed, as
    Dymola and other exporters declare it for such a model (review 29's repro makes the same copy)."""
    out = os.path.join(folder, Path(fmu).stem + "_flag_true.fmu")
    with zipfile.ZipFile(fmu) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "modelDescription.xml":
                assert data.count(b'canGetAndSetFMUstate="false"') == 1
                data = data.replace(b'canGetAndSetFMUstate="false"', b'canGetAndSetFMUstate="true"')
            zout.writestr(item, data)
    return out


def in_engines(script, *args):
    """Run `script` under .venv-engines' Python, where FMPy is and g4fmu_worker.Core runs in-process."""
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", script, str(ROOT), *map(str, args)],
                          capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


# Core in this process, the FMU's refusal printed: the worker path's words are these words (one `Core`).
CORE_REFUSAL = """
import sys
sys.path.insert(0, sys.argv[1])
import g4fmu_worker
try:
    g4fmu_worker.Core(sys.argv[2], "the test FMU").close()
    print("ADMITTED")
except g4fmu_worker.FMUError as error:
    print(error)
"""

# The same, with the FMU's event iteration answering that a time event is scheduled at 7 s: no FMU exported here
# schedules one alone (OpenModelica counts a Step as an event indicator), so the answer is put in FMPy's place.
CORE_TIME_EVENT = """
import sys
sys.path.insert(0, sys.argv[1])
from fmpy.fmi2 import FMU2Model
real = FMU2Model.newDiscreteStates
def timed(self):
    needed, stop, nominals, values, _, _ = real(self)
    return needed, stop, nominals, values, True, 7.0
FMU2Model.newDiscreteStates = timed
import g4fmu_worker
try:
    g4fmu_worker.Core(sys.argv[2], "the test FMU").close()
    print("ADMITTED")
except g4fmu_worker.FMUError as error:
    print(error)
"""


@unittest.skipUnless(HAVE, WHY)
class AGoalOnTheLoopsFlowReachesIt(unittest.TestCase):
    """Section 1 of M3's plan, the stage notes' first question: a goal asking mass_flow at the loop's body is wired to the
    FMU's flow with no change to how a goal reaches a method."""

    def test_the_goal_on_mass_flow_is_reached(self):
        study = loop_study()
        plan = g4compile.compile_study(study, study.spec())
        self.assertEqual(plan.problems, [])
        self.assertTrue(plan.ready())
        self.assertTrue(plan.goals_reached)


@unittest.skipUnless(HAVE, WHY)
class WhatIsRefusedByName(unittest.TestCase):
    """Each refusal on an FMU made for it; nothing of a refused FMU runs."""

    def open(self, path, connection=None, **options):
        import g4fmu
        backend = g4fmu.open_fmu(path, "the test FMU", dict({"where": "worker"}, **options))
        try:
            return g4fmu.admit(backend, "the test FMU", connection or {})
        finally:
            backend.close()

    def refused(self, path, connection=None, **options):
        import g4fmu
        with self.assertRaises(g4fmu.FMURefused) as caught:
            self.open(path, connection, **options)
        return str(caught.exception)

    def test_a_derivative_that_depends_on_its_history(self):
        # The loop's first export (P4): a torn nonlinear system of 120 in der(T) started from its last solution.
        words = self.refused(FMUS / "history_me.fmu", {"mass_flow_output": "m_flow"})
        self.assertIn("the test FMU's derivative depends on its history:", words)
        self.assertIn("after a detour, past 1e-10", words)

    def test_events_without_an_fmu_state(self):
        words = self.refused(FMUS / "trip_heater_me.fmu")
        self.assertEqual(words, EVENTS_REFUSED)

    def test_events_with_a_declared_fmu_state(self):
        # Review 29, AG1: the trip heater declaring canGetAndSetFMUstate="true", nothing else changed, was admitted
        # and its heater never tripped - 342.2 K at 400 s where its own model holds 303-313 K. Nothing here handles
        # events, so declaring an FMU state is no reason to carry one.
        folder = tempfile.mkdtemp(prefix="test_fmu_")
        self.addCleanup(shutil.rmtree, folder, True)
        words = self.refused(flag_true_copy(FMUS / "trip_heater_me.fmu", folder))
        self.assertEqual(words, EVENTS_REFUSED)

    def test_events_with_a_declared_fmu_state_in_process(self):
        # The same copy held by Core in .venv-engines' own process, as the app holds it where its Python has FMPy.
        folder = tempfile.mkdtemp(prefix="test_fmu_")
        self.addCleanup(shutil.rmtree, folder, True)
        code, out, err = in_engines(CORE_REFUSAL, flag_true_copy(FMUS / "trip_heater_me.fmu", folder))
        self.assertEqual(code, 0, err)
        self.assertEqual(out, EVENTS_REFUSED)

    def test_a_heater_stepped_on_at_a_time(self):
        # Review 29's TimeStepHeater.mo (the library's Step at 100 s), exported here: OpenModelica 1.27.1 makes the
        # step an event indicator, so it is refused by its count - no export here reaches the time-event branch.
        words = self.refused(FMUS / "time_step_heater_me.fmu")
        self.assertEqual(words, "the test FMU has events this importer does not handle: 1 event indicator(s) and 0 "
                                "discrete variable(s); their switches would never fire under the app's integrator, "
                                "so its answer would be wrong - only an FMU of continuous states is read (declaring "
                                "canGetAndSetFMUstate does not change that)")

    def test_a_time_event_scheduled(self):
        # The loop itself, its event iteration made to answer a time event at 7 s: refused, not run past.
        code, out, err = in_engines(CORE_TIME_EVENT, LOOP)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "the test FMU schedules a time event at 7 s, which this importer does not handle; it "
                              "would run past it as if it were not there - only an FMU of continuous states is read")

    def test_the_water_case_with_its_phase_variables(self):
        # Gate's ruling 19 (3): the IF97 water loop is put through the same admission, and refused, not forced.
        words = self.refused(WATER)
        self.assertIn("has events this importer does not handle: 41 event indicator(s) and 218 discrete "
                      "variable(s)", words)

    def test_co_simulation_without_get_and_set_state(self):
        words = self.refused(FMUS / "trip_heater_cs.fmu")
        self.assertEqual(words, "the test FMU is a co-simulation FMU without get/set FMU state, so a rejected step "
                                "cannot be rolled back; export it for Model Exchange")

    def test_a_file_that_is_not_an_fmu(self):
        path = Path(tempfile.mkdtemp(prefix="test_fmu_")) / "not.fmu"
        path.write_text("not a zip", encoding="utf-8")
        self.assertIn("the test FMU is not a file FMPy can read as an FMU", self.refused(path))

    def test_an_output_the_fmu_lacks(self):
        words = self.refused(LOOP, dict(CONNECTION, mass_flow_output="flow"))
        self.assertIn("the test FMU has no output 'flow' (its outputs: H_ref, Q_in, Q_out, T_cold, T_hot, U, m_flow)",
                      words)

    def test_an_output_in_another_unit(self):
        words = self.refused(LOOP, dict(CONNECTION, mass_flow_output="T_hot"))
        self.assertEqual(words, "the test FMU's output 'T_hot' is in K, and the connection reads it as kg/s")

    def test_the_loop_itself_is_admitted(self):
        measured = self.open(LOOP, CONNECTION)
        self.assertLessEqual(measured["derivative_miss"], 1e-10)
        self.assertLessEqual(measured["output_miss"], 1e-10)

    def test_a_worker_that_does_not_answer_in_time(self):
        import g4fmu
        with self.assertRaises(g4system_error()) as caught:
            g4fmu.open_fmu(LOOP, "the test FMU", {"where": "worker", "timeout": 0.001})
        self.assertIn("the FMU worker for the test FMU did not answer within 0.001 s", str(caught.exception))

    def test_a_worker_that_stopped(self):
        import g4fmu
        backend = g4fmu.open_fmu(LOOP, "the test FMU", {"where": "worker"})
        backend.proc.kill()
        backend.proc.wait(timeout=15)
        with self.assertRaises(g4system_error()) as caught:
            backend.evaluate(0.0, backend.info["x0"], {"Q_heat": 0.0}, ["m_flow"])
        self.assertRegex(str(caught.exception), "the FMU worker for the test FMU (stopped|stopped taking input)")


def g4system_error():
    import g4system
    return g4system.SystemError


@unittest.skipUnless(HAVE, WHY)
class TheWorkerLivesForARunOnly(unittest.TestCase):
    """A study compiled and never run - the window's Check - holds no process; a run lets its worker go."""

    def test_a_compile_starts_none(self):
        before = workers()
        study = loop_study()
        plan = g4compile.compile_study(study, study.spec())
        self.assertTrue(plan.ready())
        self.assertEqual(workers(), before)

    def test_a_run_lets_its_worker_go(self):
        before = workers()
        study = loop_study(t_end=200.0)
        plan = g4compile.compile_study(study, study.spec())
        result = plan.run()
        self.assertGreater(result.data["model.mass_flow@Loop"][-1], 0.0)
        self.assertEqual(workers(), before)

    def test_a_worker_dropped_unclosed_is_let_go(self):
        # A worker dropped without close(): its finalizer stops it, joins its pumps and closes its pipes, and nothing
        # it does is an exception ignored. Its pumps once held the Worker through their targets, so its last
        # reference could go on a pump thread; the finalizer then joined that thread itself and left the pipes open.
        import gc
        import g4fmu
        ignored = []
        hook = sys.unraisablehook
        sys.unraisablehook = ignored.append
        self.addCleanup(setattr, sys, "unraisablehook", hook)
        backend = g4fmu.open_fmu(LOOP, "the test FMU", {"where": "worker"})
        proc, pumps = backend.proc, backend.pumps
        del backend
        gc.collect()
        if proc.poll() is None:
            proc.kill()
        for pump in pumps:
            pump.join(timeout=15)
        gc.collect()
        self.assertEqual([f"{u.exc_type.__name__}: {u.exc_value}" for u in ignored], [])
        self.assertEqual([pump.is_alive() for pump in pumps], [False, False])
        self.assertEqual([stream.closed for stream in (proc.stdin, proc.stdout, proc.stderr)], [True, True, True])
        self.assertIsNotNone(proc.poll())


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("A NETWORK MODEL FROM ANOTHER TOOL IS ADMITTED, OR REFUSED BY NAME")
    sys.exit(0 if outcome.wasSuccessful() else 1)
