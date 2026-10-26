"""
Stage 9, M1-4b (C:/dev/stage9_measurements/m1/m1_4/MSG_M1_4B_READING.txt; Gate's word GATE_M1_4B_READING_WORD_MSG.txt,
its conditions (A)-(I)): the run of record in SEGMENTS. The driver runs a RECORD_RUNS run's clock as segments of
SEGMENT_SECONDS, each a fresh compile resumed from the last segment's restart record read back from JSON, each written
whole; --resume continues a crashed run in a new process from the last whole segment; the reader stitches the segments
into one run. LAYER 1 of the red: no transport, nothing random - the free run's kind of chain on a box, with stand-ins
for its three engines, through the real compile and the real resume:

- a meshfem stand-in, every step: carries its steps and its temperature, and expands at g4native.expands_at(steps, 5);
- an OpenMC shape stand-in, every 12 steps, lagged on the temperature: restarts from the bank its carried digest names,
  found through the REAL g4native.restart_banks(call) (Gate's (G)), and leaves its own bank there by digest;
- an OpenMC k stand-in at named times, lagged on the temperature: its seed by its t0's position among the use's at.

Judged against the UNINTERRUPTED run AS DOUBLES (the run is the same arithmetic in either):

- S0 (read on the code as it stands, and STATED - Gate's point 3):
  - a compile on a segment's own clock refuses the at times past that segment's end, so a segment is compiled on the
    whole run's clock and its end set on its model;
  - the boundary sample is REPEATED: the earlier segment's last sample and the later one's first are both at the
    boundary. The state is equal in both. An engine's ports are equal in both where that engine is not called at the
    boundary; where it is, the earlier sample holds its answer from before the boundary's call and the later one holds
    the boundary's call, which is the uninterrupted run's sample. The stitch takes the later segment's.
- S1 the driver: SEGMENT_SECONDS 600, a whole number of the shape's every 12 steps at R01's dt (5 s); a RECORD_RUNS run
  alone is segmented, R01 and its bounds keep one sitting; a segment_seconds whose segments do not end on the dt grid
  is REFUSED at compile, before any engine runs, every off segment named, never rounded (Gate's (T2), its (M1)).
- S2 (i)-(vii): the segmented run's calls (the cadence's t0s, the expand phase, the lagged values handed, the bank
  digests found, the seeds, the carried state) and the reader's stitched t, series (answered_at with them) and log
  lines equal the uninterrupted run's, as doubles; the call at each boundary happens EXACTLY ONCE (Gate's (D)) - the
  shape's and meshfem's at both, the k check's at 120 (Gate's (1b)).
- S3 one work folder (Gate's (A)): every segment's calls under the one work; a segment whose engines are handed another
  workdir cannot find its bank, by the bank's own words, and is not whole.
- S4 whole records (Gate's (B)): each segment's two files' sha256 in driver.json, no temporary left; a record whose
  bytes are not its line's is not whole, to --resume and to the reader, which FAILs it by name and stitches none of it
  (Gate's (1a)).
- S5 the reader reads only the calls the records name (Gate's (C)) and says how many it left unread; its stitch judges
  the boundary by S0's one rule, and a boundary whose state differs is a FAIL by name.
- S6 the crash path (Gate's (F)): the process ends inside segment 2; --resume in a NEW process continues from segment
  1's record, the finished run equal to the uninterrupted one as doubles; driver.json says the crash, the resume, the
  segment lost and its wall; the lost segment's calls are on disk and left unread, its re-run with the same seeds
  (Gate's (E)); a second loss of the same segment STOPS the next --resume, by name.
- S7 the lost sitting's workers (W2, Gate's ruling of 26 Oct 19:31, R1-R4): taskkill /F /T ends a sitting's wsl.exe and
  not the Linux processes behind it. --resume lists the processes inside WSL BEFORE it composes or calls anything and
  REFUSES, ending nothing, while one works on the run's own work - matched by path (a word of its command line, or its
  folder), never by name, so a worker on another path is not the run's (W3); a listing that cannot be had is a
  refusal. The one end of a sitting's WSL side (--end-sitting): TERM, a stated wait, KILL, listed again. A lost call
  that answered after its sitting ended, and a bank newer than driver.json's last write (the lost segment's start),
  are NAMED and still lost.
- S8 the reactivity at a boundary (step B try 4's S3 finding, Gate's ruling of 26 Oct 22:05, R-a..R-e): a segment's
  end sample holds the published values from before the calls at its end time, and the point kinetics' reactivity is
  published (ext + the block's terms at the temperature handed), not integrated. The stitch takes the later reactivity
  when the engine handing its temperature is called at the boundary, judges the dropped one by J5's own rule at its own
  sample's temperature, and says both reactivities and both temperatures. Every other model name, and the reactivity
  when that engine is not called there, stays judged equal as doubles.

    python tests/test_segmented_run.py
"""
import contextlib
import hashlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4engine  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4native  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402
import read_krusty_free_run as reader  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402

DT, T_END, SEGMENT = 5.0, 360.0, 120.0           # three segments of 24 steps; the shape's calls every 60 s
EVERY, EXPAND_EVERY, SEED = 12, 5, 1729
AT = [0.0, 120.0, 175.0, 250.0]                  # one at the first boundary, one in each later segment
BOUNDARIES = [120.0, 240.0]
CRASH_AT = 150.0                                 # a meshfem step inside segment 2
CRASH = "SEGMENTED_RUN_CRASH_AT"


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "box", "mother": "World", "unit": "cm",
                          "params": {"half_x": 1, "half_y": 1, "half_z": 1}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.8)
    return spec


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def kept(call, request, response, **more):
    """A call's folder holds what it was asked and answered, as a bridge's does."""
    (call / "call.json").write_text(json.dumps(dict(
        {"t0": request.t0, "t1": request.t1, "inputs": request.inputs, "state": request.state,
         "values": [[list(key), value] for key, value in sorted(response.values.items(), key=str)],
         "state_out": response.state}, **more)), encoding="utf-8")


class Solid(g4engine.Adapter):
    """meshfem, stood in: every step, its steps and temperature carried, expanding as meshfem's expand phase does."""
    ID, LABEL = "segmented_meshfem", "meshfem, stood in"
    PRODUCES, NEEDS = ("temperature",), ("heat_source",)

    def carries_state(self):
        return True

    def recoverable(self):
        return True

    def advances_composition(self):
        return False

    def evaluate(self, request, ctx=None):
        crash = os.environ.get(CRASH)
        if crash is not None and abs(float(crash) - request.t0) < 1e-9:
            os._exit(3)                                   # the process ends, as a memory trip ends it
        state = dict(request.state) or {"steps": 0, "T": 300.0, "dims": 1.0}
        steps, T = int(state["steps"]) + 1, float(state["T"])
        expands = g4native.expands_at(steps, EXPAND_EVERY)
        dims = 1.0 + 1e-5 * (T - 300.0) if expands else float(state["dims"])
        q = float(request.inputs["heat_source"]["Core"])
        T = T + (request.t1 - request.t0) * (q - 0.5 * (T - 300.0)) / 50.0
        response = g4engine.Response(values={("temperature", "Core"): T}, state={"steps": steps, "T": T, "dims": dims})
        kept(Path(tempfile.mkdtemp(prefix="meshfem_", dir=self.params["workdir"])), request, response, expands=expands)
        return response


class OpenMC(g4engine.Adapter):
    """OpenMC, stood in: the shape use (every 12, its bank by digest through restart_banks) or the k use (at named
    times, its seed by position), as the use's at says."""
    ID, LABEL = "segmented_openmc", "OpenMC, stood in"
    PRODUCES, NEEDS = ("heat_source", "k_live", "k_live_sigma"), ("temperature",)

    def carries_state(self):
        return not self.params.get("at")

    def recoverable(self):
        return True

    def advances_composition(self):
        return False

    def evaluate(self, request, ctx=None):
        call = Path(tempfile.mkdtemp(prefix="openmc_", dir=self.params["workdir"]))
        T = float(request.inputs["temperature"]["Core"])
        if self.params.get("at"):
            index = g4engine.named_time_index(self.params["at"], request.t0)
            seed = SEED + index
            k = 1.0 + ((seed * 7919) % 97) / 97e3 - 1e-5 * (T - 300.0)
            response = g4engine.Response(values={("k_live", None): k, ("k_live_sigma", None): 1e-4 * (1 + index)},
                                         provenance={"seed": str(seed)})
            kept(call, request, response, seed=seed)
            return response
        banks = g4native.restart_banks(call)               # THE rule, both ways (Gate's (G))
        source, found = (request.state or {}).get("source"), None
        previous = 1.0
        if source is not None:
            found = g4native._digest_hex(source["sha256"])
            bank = banks / f"{found}.bank"
            if not bank.is_file() or sha256(bank) != found:
                raise ValueError(f"the restart bank {found[:16]} the last call left is not in {banks}")
            previous = float(bank.read_text(encoding="utf-8"))
        new = 0.5 * previous + 0.001 * T + 1e-4 * request.t0
        point = call / "source.bank"
        point.write_text(repr(new), encoding="utf-8")
        digest = sha256(point)
        banks.mkdir(exist_ok=True)
        shutil.copyfile(point, banks / f"{digest}.bank")
        response = g4engine.Response(values={("heat_source", "Core"): 100.0 + 10.0 * new},
                                     state={"source": {"sha256": g4native._digest_ints(digest), "t0": request.t0}})
        kept(call, request, response, found=found, wrote=digest)
        return response


STANDINS = {"meshfem": Solid, "openmc": OpenMC}


def a_study(work, t_end=T_END, kwork=None):
    """The chain: meshfem's temperature from the shape's heat_source; the shape and the k check each handed the
    temperature one step late, as the free run's live uses are."""
    kwork = Path(kwork) if kwork is not None else Path(work) / "kcheck"
    kwork.mkdir(parents=True, exist_ok=True)
    study = g4study.Study("segmented")
    study.goals = [g4study.Goal(quantity="temperature", where=["Core"])]
    study.engine_uses = [
        g4study.EngineUse("meshfem", usage="per_step", produces=["temperature"],
                          params={"workdir": str(work), "where": ["Core"]}),
        g4study.EngineUse("openmc", usage="per_step", produces=["heat_source"],
                          params={"workdir": str(work), "every": EVERY, "where": ["Core"],
                                  "lag": {"temperature": 1}}),
        g4study.EngineUse("openmc", usage="per_step", produces=["k_live", "k_live_sigma"],
                          params={"workdir": str(kwork), "at": AT, "where": ["Core"], "lag": {"temperature": 1}})]
    for use in study.engine_uses:
        use.pinned = True
    study.schedule.update(t_end=t_end, dt=DT)
    return study


def compiled(work, t_end=T_END, kwork=None):
    with mock.patch.dict(g4native.NATIVE, STANDINS):
        return g4compile.compile_study(a_study(work, t_end, kwork), one_box())


def ran(plan, resume=None):
    with mock.patch.dict(g4native.NATIVE, STANDINS):
        return plan.run(resume=resume)


def recorded(result):
    """The names the driver keeps of a run (main()'s rule): the model's and the engines'."""
    return [n for n in result.data if n.startswith("model") or n.startswith("engine")]


def calls_of(work, named=None):
    """Each call as its folder holds it, without the folder's own name: (its kind, then what it was asked and gave),
    in the order made. `named` reads only those folders, relative to work."""
    work = Path(work)
    folders = ([work / n for n in named] if named is not None else
               [p.parent for p in work.rglob("call.json") if "restart_banks" not in p.parts])
    out = []
    for folder in folders:
        call = json.loads((folder / "call.json").read_text(encoding="utf-8"))
        kind = ("k" if "seed" in call else "shape") if folder.name.startswith("openmc_") else "meshfem"
        out.append((kind, call["t0"], json.dumps({k: v for k, v in call.items() if k != "t0"}, sort_keys=True)))
    return sorted(out, key=lambda c: (c[1], c[0]))


def segmented(out, work, resume=False, kwork=None):
    """driver.run_segments on the stand-in chain, in this process: (its exit, what it said)."""
    said = io.StringIO()
    with mock.patch.dict(g4native.NATIVE, STANDINS), contextlib.redirect_stdout(said):
        code = driver.run_segments(lambda: g4compile.compile_study(a_study(work, kwork=kwork), one_box()),
                                   Path(out), Path(work), segment_seconds=SEGMENT, resume=resume)
    return code, said.getvalue()


def child(*args, crash=None):
    """This file as a NEW process running the segmented driver (--child <out> <work> [--resume])."""
    env = dict(os.environ)
    env.pop(CRASH, None)
    if crash is not None:
        env[CRASH] = repr(crash)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child", *map(str, args)], cwd=ROOT,
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)


class Uninterrupted:
    """The run in one sitting, once, as the reference every segmented run is judged against."""
    _done = None

    @classmethod
    def get(cls):
        if cls._done is None:
            work = Path(tempfile.mkdtemp(prefix="segmented_whole_")) / "work"
            plan = compiled(work)
            result = ran(plan)
            cls._done = {"work": work, "plan": plan, "result": result, "t": list(result.t),
                         "series": {n: list(result.series(n)) for n in recorded(result)},
                         "log_lines": {b.name: list(b.log_lines) for b in plan.engines.values()},
                         "calls": calls_of(work)}
        return cls._done


class S0TheResumeAsItStands(unittest.TestCase):
    """Read on the code as it stands, and stated: what the driver's segments and the reader's stitch are written for."""

    def test_s0_a_compile_on_a_segments_own_clock_refuses_the_later_named_times(self):
        work = Path(tempfile.mkdtemp(prefix="segmented_s0_")) / "work"
        said = " ".join(compiled(work, t_end=SEGMENT).problems)
        self.assertIn("lies outside the clock", said)
        self.assertIn("175", said)
        self.assertEqual(compiled(work).problems, [])

    def test_s0_the_boundary_sample_is_repeated_and_the_later_one_is_the_runs(self):
        whole = Uninterrupted.get()
        work = Path(tempfile.mkdtemp(prefix="segmented_s0_")) / "work"
        results, record = [], None
        for end in BOUNDARIES + [T_END]:
            plan = compiled(work)
            plan.model.solver["t_end"] = end
            results.append(ran(plan, resume=record))
            record = json.loads(json.dumps(results[-1].restart))
        for boundary, before, after in zip(BOUNDARIES, results, results[1:]):
            self.assertEqual((before.t[-1], after.t[0]), (boundary, boundary))      # REPEATED
            at = whole["t"].index(boundary)
            for name in recorded(whole["result"]):
                end, start, run = before.series(name)[-1], after.series(name)[0], whole["series"][name][at]
                self.assertEqual(start, run, (boundary, name))                       # the later one is the run's
                engine = name.split(".")[0]
                called = (not name.startswith("model") and
                          (f"{engine}.answered_at" not in whole["series"]
                           or after.series(f"{engine}.answered_at")[0] == boundary))
                if called:
                    self.assertNotEqual(end, start, (boundary, name))                # the answer before the call
                else:
                    self.assertEqual(end, start, (boundary, name))
        stitched_t = [t for r in results[:-1] for t in r.t[:-1]] + list(results[-1].t)
        self.assertEqual(stitched_t, whole["t"])


class S1TheDriverSegmentsARunOfRecord(unittest.TestCase):

    def test_s1_six_hundred_seconds_a_whole_number_of_the_shapes_calls(self):
        self.assertEqual(driver.SEGMENT_SECONDS, 600.0)
        self.assertEqual(driver.LIVE_SHAPE["every"], 12)
        self.assertEqual(driver.SEGMENT_SECONDS % (driver.LIVE_SHAPE["every"] * 5.0), 0.0)     # R01's dt, 5 s

    def test_s1_a_record_run_alone_is_segmented(self):
        self.assertEqual(driver.RECORD_RUNS["LIVE"].get("segments"), driver.SEGMENT_SECONDS)
        self.assertEqual([name for name, change in driver.VARIANTS.items() if "segments" in change], [])

    def test_s1_t2_segments_off_the_dt_grid_are_refused_before_any_engine_runs(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s1_t2_"))
        out, work = base / "run", base / "run" / "work"
        said = io.StringIO()
        with mock.patch.dict(g4native.NATIVE, STANDINS), contextlib.redirect_stdout(said):
            code = driver.run_segments(lambda: g4compile.compile_study(a_study(work), one_box()), out, work,
                                       segment_seconds=117.0)          # ends 117, 234, 351 off the 5 s grid; 360 on it
        said = said.getvalue()
        self.assertEqual(code, 2, said)
        stopped = [line for line in said.splitlines() if line.strip().startswith("STOPPED")]
        self.assertEqual(len(stopped), 1, said)
        for k, end in [(1, 117.0), (2, 234.0), (3, 351.0)]:
            self.assertIn(f"segment {k} would end at t {end!r} s", stopped[0])
        self.assertNotIn("segment 4 ", stopped[0])
        self.assertFalse((out / "driver.json").exists())
        self.assertEqual([p for p in work.rglob("*") if p.is_dir() and p.name.startswith(("meshfem_", "openmc_"))],
                         [])
        self.assertEqual(list(work.rglob("call.json")), [])


class S2TheSegmentedRunIsTheRun(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.whole = Uninterrupted.get()
        base = Path(tempfile.mkdtemp(prefix="segmented_s2_"))
        cls.out, cls.work = base / "run", base / "run" / "work"
        cls.code, cls.said = segmented(cls.out, cls.work)
        cls.read = reader.read_segments(cls.out)

    def test_s2_it_ran_in_three_segments_each_said(self):
        self.assertEqual(self.code, 0, self.said)
        driven = json.loads((self.out / "driver.json").read_text(encoding="utf-8"))
        self.assertEqual([s["t"] for s in driven["segments"]], [[0.0, 120.0], [120.0, 240.0], [240.0, 360.0]])
        for k in (1, 2, 3):
            self.assertIn(f"segment {k} of 3", self.said)

    def test_s2_i_to_vi_the_calls_are_the_uninterrupted_runs_as_doubles(self):
        calls = calls_of(self.work, self.read["calls"])
        self.assertEqual(calls, self.whole["calls"])
        shape = [t0 for kind, t0, _c in calls if kind == "shape"]
        self.assertEqual(shape, [60.0 * n for n in range(6)])                       # (i) every 12 steps
        self.assertEqual([t0 for kind, t0, _c in calls if kind == "k"], AT)          # (v) its calls, seeds with them

    def test_s2_d_the_call_at_each_boundary_happens_exactly_once(self):
        calls = calls_of(self.work, self.read["calls"])
        for boundary in BOUNDARIES:
            self.assertEqual(len([1 for kind, t0, _c in calls if kind == "shape" and t0 == boundary]), 1, boundary)
            self.assertEqual(len([1 for kind, t0, _c in calls if kind == "meshfem" and t0 == boundary]), 1, boundary)
        self.assertEqual(len([1 for kind, t0, _c in calls if kind == "k" and t0 == BOUNDARIES[0]]), 1)   # by name

    def test_s2_vii_the_stitched_series_and_log_lines_are_the_runs(self):
        self.assertEqual(self.read["t"], self.whole["t"])
        self.assertEqual(sorted(self.read["series"]), sorted(self.whole["series"]))
        for name, values in self.whole["series"].items():
            self.assertEqual(self.read["series"][name], values, name)
        self.assertEqual(self.read["log_lines"], self.whole["log_lines"])

    def test_s2_the_readers_stitch_judges_it_one_run(self):
        self.assertTrue(self.read["checks"], "the reader judged nothing")
        failed = [c for c in self.read["checks"] if not c[2]]
        self.assertEqual(failed, [])
        self.assertEqual(self.read["unread"], [])


class S3OneWorkFolder(unittest.TestCase):

    def test_s3_every_segments_calls_lie_under_the_one_work(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s3_"))
        out, work = base / "run", base / "run" / "work"
        code, said = segmented(out, work)
        self.assertEqual(code, 0, said)
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(driven["work"]), work)
        for segment in driven["segments"]:
            for name in segment["calls"]:
                self.assertTrue((work / name).resolve().is_relative_to(work.resolve()), name)

    def test_s3_a_segment_handed_another_workdir_cannot_find_its_bank(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s3_moved_"))
        out, work = base / "run", base / "run" / "work"
        made = []

        def moved():
            folder = work if not made else base / f"elsewhere_{len(made)}"
            made.append(folder)
            folder.mkdir(parents=True, exist_ok=True)
            return g4compile.compile_study(a_study(folder, kwork=work / "kcheck"), one_box())

        said = io.StringIO()
        with mock.patch.dict(g4native.NATIVE, STANDINS), contextlib.redirect_stdout(said):
            code = driver.run_segments(moved, out, work, segment_seconds=SEGMENT)
        self.assertNotEqual(code, 0)
        self.assertIn("restart bank", said.getvalue())
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        self.assertEqual([s["k"] for s in driven["segments"]], [1])


class S4WholeRecords(unittest.TestCase):

    def test_s4_each_record_is_its_lines_and_no_temporary_is_left(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s4_"))
        out, work = base / "run", base / "run" / "work"
        code, said = segmented(out, work)
        self.assertEqual(code, 0, said)
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        for segment in driven["segments"]:
            for key in ("restart", "record"):
                self.assertEqual(sha256(out / segment[key]), segment[f"{key}_sha256"], (segment["k"], key))
        self.assertEqual([p.name for p in out.rglob("*") if p.suffix in (".tmp", ".part")], [])

    def test_s4_a_record_whose_bytes_are_not_its_line_is_not_whole(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s4_changed_"))
        out, work = base / "run", base / "run" / "work"
        first = child(out, work, crash=250.0)                              # ends in segment 3
        self.assertEqual(first.returncode, 3, first.stdout + first.stderr)
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        second = out / next(s["restart"] for s in driven["segments"] if s["k"] == 2)
        second.write_bytes(second.read_bytes() + b" ")                    # still JSON; its bytes not its line's
        again = child(out, work, "--resume")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertIn("segment 2", again.stdout)
        self.assertIn("not whole", again.stdout)
        whole = Uninterrupted.get()
        read = reader.read_segments(out)
        self.assertEqual((read["t"], read["series"]), (whole["t"], whole["series"]))

    def test_s4_the_reader_judges_a_record_whose_bytes_are_not_its_line_not_whole(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s4_reader_"))
        out, work = base / "run", base / "run" / "work"
        code, said = segmented(out, work)
        self.assertEqual(code, 0, said)
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        second = out / next(s["record"] for s in driven["segments"] if s["k"] == 2)
        second.write_bytes(second.read_bytes() + b" ")                    # still JSON; its line's sha256 kept
        read = reader.read_segments(out)
        failed = [c for c in read["checks"] if not c[2]]
        named = [c for c in failed if "not whole" in f"{c[1]} {c[3]}" and "segment 2" in f"{c[1]} {c[3]}"]
        self.assertTrue(named, read["checks"])                             # by the segment and "not whole"
        self.assertNotEqual(read["t"], Uninterrupted.get()["t"])           # not stitched silently


class S5TheReaderReadsTheNamedCalls(unittest.TestCase):

    def test_s5_a_boundary_whose_state_differs_is_a_fail_by_name(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s5_"))
        out, work = base / "run", base / "run" / "work"
        code, said = segmented(out, work)
        self.assertEqual(code, 0, said)
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        first = next(s for s in driven["segments"] if s["k"] == 1)
        path = out / first["record"]
        record = json.loads(path.read_text(encoding="utf-8"))
        name = next(n for n in record["series"] if n.startswith("model"))
        record["series"][name][-1] *= 1.0 + 1e-12
        path.write_text(json.dumps(record), encoding="utf-8")
        first["record_sha256"] = sha256(path)              # whole again, as its line says: the stitch alone judges it
        (out / "driver.json").write_text(json.dumps(driven), encoding="utf-8")
        failed = [c for c in reader.read_segments(out)["checks"] if not c[2]]
        self.assertTrue(failed, "a boundary whose state differs was accepted")
        self.assertIn("120", " ".join(str(part) for c in failed for part in c))
        self.assertIn(name, " ".join(str(part) for c in failed for part in c))


class S6TheCrashPath(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.whole = Uninterrupted.get()
        base = Path(tempfile.mkdtemp(prefix="segmented_s6_"))
        cls.out, cls.work = base / "run", base / "run" / "work"
        cls.crashed = child(cls.out, cls.work, crash=CRASH_AT)
        cls.resumed = child(cls.out, cls.work, "--resume")
        cls.read = reader.read_segments(cls.out)

    def test_s6_the_first_process_ended_inside_segment_2(self):
        self.assertEqual(self.crashed.returncode, 3, self.crashed.stdout + self.crashed.stderr)
        self.assertIn("segment 1 of 3", self.crashed.stdout)
        self.assertNotIn("segment 2 of 3", self.crashed.stdout)

    def test_s6_resumed_in_a_new_process_it_is_the_uninterrupted_run_as_doubles(self):
        self.assertEqual(self.resumed.returncode, 0, self.resumed.stdout + self.resumed.stderr)
        self.assertEqual(self.read["t"], self.whole["t"])
        self.assertEqual(self.read["series"], self.whole["series"])
        self.assertEqual(self.read["log_lines"], self.whole["log_lines"])
        self.assertEqual(calls_of(self.work, self.read["calls"]), self.whole["calls"])

    def test_s6_the_record_says_the_crash_the_resume_the_segment_lost_and_its_wall(self):
        driven = json.loads((self.out / "driver.json").read_text(encoding="utf-8"))
        self.assertEqual([s["k"] for s in driven["segments"]], [1, 2, 3])
        lost = driven["lost"]
        self.assertEqual([entry["segment"] for entry in lost], [2])
        for key in ("started", "resumed", "wall"):
            self.assertIn(key, lost[0])
        self.assertGreaterEqual(lost[0]["wall"], 0.0)
        self.assertIn("segment 2", self.resumed.stdout)
        self.assertIn("lost", self.resumed.stdout)

    def test_s6_c_the_lost_segments_calls_are_left_unread_and_counted(self):
        unread = calls_of(self.work, self.read["unread"])
        # made before the process ended at t 150 s: the shape's and the k check's calls at 120, meshfem's 120-145
        self.assertEqual(sorted((kind, t0) for kind, t0, _c in unread),
                         sorted([("k", 120.0), ("shape", 120.0)] + [("meshfem", 120.0 + 5.0 * n) for n in range(6)]))
        said = [c for c in self.read["checks"] if "unread" in f"{c[1]} {c[3]}"]          # [code, label, ok, said]
        self.assertTrue(any(str(len(unread)) in str(c[3]) for c in said), self.read["checks"])

    def test_s6_e_the_lost_segment_reruns_with_the_same_seeds(self):
        lost = {(kind, t0): c for kind, t0, c in calls_of(self.work, self.read["unread"])}
        kept_ = {(kind, t0): c for kind, t0, c in calls_of(self.work, self.read["calls"])}
        self.assertEqual(json.loads(lost[("k", 120.0)])["seed"], json.loads(kept_[("k", 120.0)])["seed"])
        for key, call in lost.items():
            self.assertEqual(call, kept_[key], key)                       # nothing random: the same calls again

    def test_s6_a_second_loss_of_the_same_segment_stops_the_next_resume_by_name(self):
        base = Path(tempfile.mkdtemp(prefix="segmented_s6_twice_"))
        out, work = base / "run", base / "run" / "work"
        self.assertEqual(child(out, work, crash=CRASH_AT).returncode, 3)
        self.assertEqual(child(out, work, "--resume", crash=CRASH_AT).returncode, 3)
        before = sorted(p for p in work.rglob("*"))
        third = child(out, work, "--resume")
        self.assertNotEqual(third.returncode, 0, third.stdout)
        self.assertIn("STOPPED", third.stdout)
        self.assertIn("segment 2", third.stdout)
        self.assertIn("twice", third.stdout)
        self.assertEqual(sorted(p for p in work.rglob("*")), before)          # it ran nothing


class WSL:
    """wsl.exe, stood in for subprocess.run (stage 9, M1-4b W2): a listing prints ps's lines, then each process's folder
    (/proc/<pid>/cwd), then its end mark, as the driver's WSL_LISTING does; a kill is recorded and ends its pids unless
    the processes ignore that signal. `failing`: the listing exits 9 with nothing on stdout, as a ps that cannot run."""

    def __init__(self, processes, failing=False, ignores=()):
        self.processes, self.failing, self.ignores = list(processes), failing, set(ignores)
        self.calls, self.signals = [], []

    def __call__(self, argv, **kwargs):
        self.calls.append([str(a) for a in argv])
        if "kill" in argv:
            at = list(argv).index("-s")
            signal, pids = argv[at + 1], [int(p) for p in argv[at + 2:]]
            self.signals.append((signal, pids))
            if signal not in self.ignores:
                self.processes = [p for p in self.processes if p[0] not in pids]
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        if self.failing:
            return subprocess.CompletedProcess(argv, 9, b"", b"sh: 1: ps: not found\n")
        text = ("    PID COMMAND\n" + "".join(f"{pid:>7} {args}\n" for pid, args, _ in self.processes) + "== cwd\n"
                + "".join(f"/proc/{pid} {cwd}\n" for pid, _, cwd in self.processes) + "== end\n")
        return subprocess.CompletedProcess(argv, 0, text.encode("utf-8"), b"")


def lost_sitting(work):
    """Step B's two orphans (layer2/LAYER2_RECORD.txt): the k check's worker on its request.json, and its openmc, whose
    command line names no path and whose folder is the call's - with a process of nobody's."""
    root = g4native.wsl_path(work)
    return [(1443, f"/opt/conda/envs/omc/bin/python /mnt/c/x/g4native.py {root}/kcheck/openmc_j7fa1c9a/request.json",
             "/home/u"),
            (1479, "/opt/conda/envs/omc/bin/openmc", f"{root}/kcheck/openmc_j7fa1c9a"),
            (1, "/init", "/")]


class S7TheLostSittingsWorkers(unittest.TestCase):
    """W2 (Gate's ruling of 26 Oct 19:31, R1-R4): taskkill /F /T on a sitting's Windows tree ends its wsl.exe, not the
    Linux processes behind it; at layer 2's step B the k check's worker and its openmc answered 8.9 s after the kill."""

    def a_run(self):
        out = Path(tempfile.mkdtemp(prefix="segmented_s7_")) / "run"
        (out / "inputs").mkdir(parents=True)
        (out / "inputs" / "meshfem_connection.json").write_text("{}", encoding="utf-8")
        (out / "work").mkdir()
        (out / "driver.json").write_text(json.dumps({"work": str(out / "work"), "segments": [], "lost": [],
                                                     "not_whole": [], "failed": [], "sittings": [],
                                                     "running": {"segment": 2, "t": [120.0, 240.0],
                                                                 "started": 0.0}}), encoding="utf-8")
        return out

    def resumed(self, out, wsl):
        said, compose = io.StringIO(), mock.Mock(return_value=None)
        with mock.patch("subprocess.run", wsl), mock.patch.object(driver, "compose", compose), \
                contextlib.redirect_stdout(said):
            code = driver.main_segmented("LIVE", out, "table", True)
        return code, said.getvalue(), compose

    def test_s7_r1_a_live_worker_on_the_work_refuses_the_resume_before_it_composes_or_calls(self):
        out = self.a_run()
        before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
        wsl = WSL(lost_sitting(out / "work"))
        code, said, compose = self.resumed(out, wsl)
        root = g4native.wsl_path(out / "work")
        self.assertNotEqual(code, 0, said)
        self.assertIn("STOPPED: a worker of the lost sitting is still running: pid 1443 on "
                      f"{root}/kcheck/openmc_j7fa1c9a/request.json", said)
        self.assertIn(f"pid 1479 on {root}/kcheck/openmc_j7fa1c9a", said)        # matched by its folder, not its name
        self.assertNotIn("pid 1 on", said)
        compose.assert_not_called()
        self.assertEqual(wsl.signals, [])                                         # it ends nothing
        self.assertEqual({p: p.read_bytes() for p in out.rglob("*") if p.is_file()}, before)

    def test_s7_r1_w3_a_worker_on_another_path_is_not_the_runs(self):
        out = self.a_run()
        root = g4native.wsl_path(out / "work")
        wsl = WSL([(2001, f"/opt/conda/envs/omc/bin/python /mnt/c/x/g4native.py {root}2/kcheck/openmc_a/request.json",
                    "/home/u"),
                   (2002, "/opt/conda/envs/omc/bin/openmc", "/mnt/c/another/run/work/kcheck/openmc_b")])
        code, said, compose = self.resumed(out, wsl)
        self.assertNotIn("still running", said)
        self.assertIn("(R1)", said)
        compose.assert_called_once()                                              # past the guard
        self.assertEqual(wsl.signals, [])

    def test_s7_r1_a_listing_that_cannot_be_had_refuses_the_resume(self):
        out = self.a_run()
        before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
        code, said, compose = self.resumed(out, WSL([], failing=True))
        self.assertNotEqual(code, 0, said)
        self.assertIn("STOPPED", said)
        self.assertIn("cannot list", said)
        compose.assert_not_called()
        self.assertEqual({p: p.read_bytes() for p in out.rglob("*") if p.is_file()}, before)

    def test_s7_r2_the_one_end_terms_then_kills_its_own_and_checks_again(self):
        out = self.a_run()
        other = (2002, "/opt/conda/envs/omc/bin/openmc", "/mnt/c/another/run/work/kcheck/openmc_b")
        wsl = WSL(lost_sitting(out / "work") + [other], ignores={"TERM"})
        said = io.StringIO()
        with mock.patch("subprocess.run", wsl), contextlib.redirect_stdout(said):
            code = driver.end_sitting(out / "work", wait=0.0)
        self.assertEqual(code, 0, said.getvalue())
        self.assertEqual(wsl.signals, [("TERM", [1443, 1479]), ("KILL", [1443, 1479])])
        self.assertEqual([p[0] for p in wsl.processes], [1, 2002])               # another run's is never touched
        # the CLI's door, as a host calls it after its taskkill: processes that end on TERM are not killed
        wsl, said = WSL(lost_sitting(out / "work")), io.StringIO()
        with mock.patch("subprocess.run", wsl), mock.patch.object(driver, "END_WAIT", 0.0), \
                mock.patch.object(sys, "argv", ["run_krusty_free_run.py", "LIVE", str(out), "--end-sitting"]), \
                contextlib.redirect_stdout(said):
            self.assertEqual(driver.main(), 0, said.getvalue())
        self.assertEqual(wsl.signals, [("TERM", [1443, 1479])])
        # the worker before its openmc, whatever the listing's order: an openmc ended first lets its worker write the
        # error as a response.json (g4native.main)
        worker, openmc, nobody = lost_sitting(out / "work")
        wsl = WSL([(1400,) + openmc[1:], worker, nobody])
        with mock.patch("subprocess.run", wsl), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(driver.end_sitting(out / "work", wait=0.0), 0)
        self.assertEqual(wsl.signals, [("TERM", [1443, 1400])])

    def test_s7_r2_processes_that_outlive_the_kill_are_named_and_the_end_fails(self):
        out = self.a_run()
        said = io.StringIO()
        with mock.patch("subprocess.run", WSL(lost_sitting(out / "work"), ignores={"TERM", "KILL"})), \
                contextlib.redirect_stdout(said):
            code = driver.end_sitting(out / "work", wait=0.0)
        self.assertNotEqual(code, 0)
        self.assertIn("pid 1443", said.getvalue().splitlines()[-1])
        with mock.patch("subprocess.run", WSL([], failing=True)), contextlib.redirect_stdout(io.StringIO()):
            self.assertNotEqual(driver.end_sitting(out / "work", wait=0.0), 0)

    def test_s7_r3_a_lost_call_that_answered_and_a_newer_bank_are_named_and_still_lost(self):
        whole = Uninterrupted.get()
        base = Path(tempfile.mkdtemp(prefix="segmented_s7_r3_"))
        out, work = base / "run", base / "run" / "work"
        self.assertEqual(child(out, work, crash=CRASH_AT).returncode, 3)
        driven = json.loads((out / "driver.json").read_text(encoding="utf-8"))
        named = {c for line in driven["segments"] for c in line["calls"]}
        stray = sorted(f for f in driver.call_folders(work) - named if f.startswith("kcheck/"))[0]
        (work / stray / "response.json").write_text("{}", encoding="utf-8")         # as the orphan answered
        bank = work / "kcheck" / "restart_banks" / ("f" * 64 + ".bank")
        bank.parent.mkdir(exist_ok=True)
        bank.write_text("1.0", encoding="utf-8")
        later = (out / "driver.json").stat().st_mtime + 5.0
        os.utime(bank, (later, later))
        resumed = child(out, work, "--resume")
        self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)
        self.assertIn(stray, resumed.stdout)
        self.assertIn("f" * 64 + ".bank", resumed.stdout)
        lost = json.loads((out / "driver.json").read_text(encoding="utf-8"))["lost"][0]
        self.assertIn(stray, lost["answered"])
        self.assertIn("kcheck/restart_banks/" + "f" * 64 + ".bank", lost["banks_after"])
        read = reader.read_segments(out)
        self.assertIn(stray, read["unread"])                                      # still lost: no record names it
        self.assertEqual(read["series"], whole["series"])


class S8TheReactivityAtABoundary(unittest.TestCase):
    """Step B try 4's S3 finding (Gate's ruling GATE_M1_4B_STEP_B4_S3_WORD_MSG.txt, R-a..R-e): a segment's END sample
    holds the published values from BEFORE the calls at its end time. The point kinetics' reactivity is PUBLISHED, not
    integrated (g4domain's PUBLISHES and FEEDTHROUGH): ext + the block's terms at the temperature handed, so it moves
    with the engine that hands the temperature when that engine is called at the boundary. A run built by hand: two
    segments, t 0-10 and 10-15 s, the boundary at 10 s; meshfem every step, its calls handing the dimensions."""
    EXT = 0.0012
    BLOCK = {"start": {"rmax": 1.0, "rmin": 0.5, "half_z": 2.0, "temperature": 300.0},
             "sensitivities": {"rmax": [-1.1e-3], "rmin": [2.3e-4], "half_z": [-4.7e-4], "temperature": [-2.9e-5]}}
    DIMS = {"meshfem_a": {"rmax": 1.0004, "rmin": 0.5001, "half_z": 2.0007}, "meshfem_b": None,
            "meshfem_c": {"rmax": 1.0009, "rmin": 0.5003, "half_z": 2.0015}}

    def rho(self, dims, temperature):
        """J5's rule, by hand: (ext + the block's terms) x 1e5."""
        start, sense = self.BLOCK["start"], self.BLOCK["sensitivities"]
        terms = [sense[k][0] * (dims[k] - start[k]) for k in ("rmax", "rmin", "half_z")]
        terms.append(sense["temperature"][0] * (temperature - start["temperature"]))
        return (self.EXT + math.fsum(terms)) * 1e5

    def a_run(self, change=None):
        """The run on disk, as the driver leaves it, with the boundary's two samples; `change(earlier, later)` edits
        the two records' series first. Returns the reader's read_segments of it."""
        out = Path(tempfile.mkdtemp(prefix="segmented_s8_")) / "run"
        work = out / "work"
        for n, t0 in zip(self.DIMS, (0.0, 5.0, 10.0)):
            dims = self.DIMS[n]
            (work / n).mkdir(parents=True)
            (work / n / "request.json").write_text(json.dumps({"options": {}, "request": {"t0": t0, "t1": t0 + 5.0}}),
                                                   encoding="utf-8")
            answer = {"coefficients": {"followed_dimensions": {"Fuel": dims}}} if dims else {}
            (work / n / "response.json").write_text(json.dumps(answer), encoding="utf-8")
        (out / "inputs").mkdir()
        (out / "inputs" / "block.json").write_text(json.dumps(self.BLOCK), encoding="utf-8")
        temp, da, dc = "engine_meshfem_per_step.temperature@Fuel", self.DIMS["meshfem_a"], self.DIMS["meshfem_c"]
        earlier = {temp: [300.0, 300.25, 300.25],                   # the end sample repeats the one before it
                   "model.reactivity@Fuel": [self.rho(da, 300.0)] + [self.rho(da, 300.25)] * 2,
                   "model:Fuel:n": [1.0, 1.0001, 1.0002], "model:Fuel:C1": [3.0, 3.0001, 3.0002]}
        later = {temp: [300.5, 300.75], "model.reactivity@Fuel": [self.rho(dc, 300.5), self.rho(dc, 300.75)],
                 "model:Fuel:n": [1.0002, 1.0003], "model:Fuel:C1": [3.0002, 3.0003]}
        if change is not None:
            change(earlier, later)
        lines = []
        for k, own, t, series, calls in ((1, [0.0, 10.0], [0.0, 5.0, 10.0], earlier, ["meshfem_a", "meshfem_b"]),
                                         (2, [10.0, 15.0], [10.0, 15.0], later, ["meshfem_c"])):
            (out / "segments").mkdir(exist_ok=True)
            record = out / "segments" / f"record_{k}.json"
            record.write_text(json.dumps({"k": k, "clock": {"whole": [0.0, 15.0], "segment": own}, "t": t,
                                          "series": series, "log_lines": {}, "calls": calls}), encoding="utf-8")
            restart = out / "segments" / f"restart_{k}.json"
            restart.write_text("{}", encoding="utf-8")
            lines.append({"k": k, "t": own, "calls": calls, "record": f"segments/record_{k}.json",
                          "record_sha256": sha256(record), "restart": f"segments/restart_{k}.json",
                          "restart_sha256": sha256(restart)})
        (out / "driver.json").write_text(json.dumps({
            "work": str(work), "block": str(out / "inputs" / "block.json"), "reactivity_external": self.EXT,
            "clock": [0.0, 15.0], "ends": [10.0, 15.0], "segments": lines, "lost": [], "not_whole": [], "failed": [],
            "running": None}), encoding="utf-8")
        return reader.read_segments(out)

    @staticmethod
    def failed(read):
        return " ".join(str(part) for c in read["checks"] if not c[2] for part in c)

    def test_s8_1_the_reactivity_moves_with_the_called_temperature_the_later_taken_and_both_said(self):
        read = self.a_run()
        self.assertEqual(self.failed(read), "")
        da, dc = self.DIMS["meshfem_a"], self.DIMS["meshfem_c"]
        said = " ".join(check[3] for check in read["checks"] if check[0] == "S3")
        for value in (self.rho(da, 300.25), self.rho(dc, 300.5), 300.25, 300.5):     # R-d: both of each, as doubles
            self.assertIn(repr(value), said)
        self.assertEqual(read["series"]["model.reactivity@Fuel"][2], self.rho(dc, 300.5))

    def test_s8_2_the_integrated_state_still_judged_equal(self):
        def change(earlier, later):
            later["model:Fuel:C1"][0] *= 1.0 + 1e-12
        said = self.failed(self.a_run(change))
        self.assertIn("model:Fuel:C1", said)
        self.assertIn("10", said)

    def test_s8_3_the_temperatures_engine_not_called_there_the_reactivity_judged_equal(self):
        def change(earlier, later):
            earlier["engine_meshfem_per_step.answered_at"] = [0.0, 5.0, 5.0]
            later["engine_meshfem_per_step.answered_at"] = [5.0, 15.0]
            temp = "engine_meshfem_per_step.temperature@Fuel"
            later[temp][0] = earlier[temp][-1]                     # not called: its port equal, as S3 judges it
        said = self.failed(self.a_run(change))
        self.assertIn("model.reactivity@Fuel", said)
        self.assertIn("10", said)

    def test_s8_4_a_dropped_reactivity_not_its_own_temperatures_is_a_fail(self):
        def change(earlier, later):
            earlier["model.reactivity@Fuel"][-1] += 1e-6
        said = self.failed(self.a_run(change))
        self.assertIn("model.reactivity@Fuel", said)
        self.assertIn("10", said)


def child_main(argv):
    out, work = Path(argv[0]), Path(argv[1])
    with mock.patch.dict(g4native.NATIVE, STANDINS):
        return driver.run_segments(lambda: g4compile.compile_study(a_study(work), one_box()), out, work,
                                   segment_seconds=SEGMENT, resume="--resume" in argv[2:])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        sys.exit(child_main(sys.argv[2:]))
    print("THE RUN OF RECORD IN SEGMENTS: EACH RESUMED FROM THE LAST, STITCHED INTO THE ONE RUN")
    unittest.main(verbosity=1)
