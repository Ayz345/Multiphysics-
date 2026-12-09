"""
Stage 9, M1-2b (stage9_measurements/m1/m1_2/m1_2b/M1_2B_READING.md; Gate's ruling GATE_M1_2B_WORD_MSG.txt): an
OpenMC call restarted from the previous call's converged source - the bank kept by its own digest in restart_banks/, and
carried as numbers alone, its sha256 as eight 32-bit integers and t0 (Gate's ruling (A)) - with the connection's restart
inactive; the source a starting guess, never an answer. No transport runs here: the models are
BUILT with OpenMC's Python (.venv-engines) and read back; a statepoint is stood in for with h5py.

- R1: a first call (no source carried) keeps the model's source and the connection's own inactive, and says so.
- R2: a later call takes the bank its digest names, copied into ITS OWN folder, named to OpenMC by its ABSOLUTE path (M1-0
  attempt 1's lesson), with restart.inactive inactive and the active count unchanged, and says from where.
- R3: a bank that is gone, or whose bytes are not its name's, is refused by name - never used silently.
- R4: carry_state on a transport-only OpenMC connection with no restart is refused by name, at the compile.
- R5: a call's new state is its own final statepoint's digest (eight integers) and t0, the bank kept under that
  digest beside the call folders, and its record says the k of
  each inactive batch (Gate's (f)); a statepoint with no source bank is refused by name.
- R6: a restart connection is recoverable (Gate's (c): the state is the path and digest, and is put back whole) and,
  carrying state, not repeatable.
- R7: a bank written from a call's folder is found by that call's warm run, its model a folder deeper (Gate's mend 2:
  one rule names the banks' folder, both ways).
- R6b: a block checkpointed, advanced, rewound and advanced again builds its second call's model from the SAME
  source file and digest both times.

    python tests/test_openmc_restart.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4engine  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402

ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": 8.7407}}
REGIONS = {"Core": {"material_id": 1, "nuclides": {"U234": 0.0102, "U235": 0.9371, "U238": 0.0527},
                    "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2}}}
CONNECTION = {"geometry": "app", "regions": REGIONS, "where": ["Core"], "source_rate": 1.0, "batches": 60,
              "inactive": 20, "particles": 1000, "carry_state": True, "restart": {"inactive": 5}}
K_INACTIVE = [1.03156, 1.01917, 1.02681, 1.03318, 1.02354]       # M1-0's five restarted batches, for the stand-in


def engines_have_openmc():
    if not ENGINES.exists():
        return False
    return subprocess.run([str(ENGINES), "-I", "-B", "-c", "import openmc, h5py"], capture_output=True).returncode == 0


HAVE = engines_have_openmc()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# Run in the engines' python: a statepoint stood in for, the model built through openmc_model, the restart's state
# read back - each case one JSON line out.
CASES = r"""
import hashlib, json, shutil, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import h5py, numpy, openmc
import g4engine, g4native
job = json.loads(open(sys.argv[2]).read())
case, folder = job["case"], Path(job["folder"])


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ints(hex64):
    return [int(hex64[i:i + 8], 16) for i in range(0, 64, 8)]


def banked(point):
    # the statepoint moved to folder/restart_banks/<its sha256>.h5, where a call built in folder/run finds it
    banks = folder / "restart_banks"
    banks.mkdir(parents=True, exist_ok=True)
    bank = banks / f"{sha(point)}.h5"
    shutil.move(str(point), str(bank))
    return bank


def statepoint(path, sites=4, bank=True, k=None):
    with h5py.File(path, "w") as f:
        f.attrs["filetype"] = numpy.bytes_(b"statepoint")
        if bank:
            f.create_dataset("source_bank", data=numpy.arange(sites * 3, dtype=float).reshape(sites, 3))
        f.create_dataset("k_generation", data=numpy.array(k or job["k"], dtype=float))
    return path


def built(state):
    request = {"geometry": {"volumes": [job["core"]]}, "t0": job.get("t0", 0.0), "t1": job.get("t0", 0.0) + 5.0,
               "regions": [{"name": "Core", "density": 18.74, "temperature": 293.6, "mass_kg": 1.0, "volume_m3": 1.0}],
               "wants": [{"quantity": "k_eff", "region": None}], "state": state}
    try:
        model = g4native.openmc_model(request, job["options"], folder / "run")
    except ValueError as error:
        return {"refused": str(error)}
    source = model.settings.source[0] if isinstance(model.settings.source, list) else model.settings.source
    out = {"inactive": model.settings.inactive, "batches": model.settings.batches,
           "source": type(source).__name__, "notes": list(g4native._model_notes)}
    if isinstance(source, openmc.FileSource):
        out["path"] = str(source.path)
        out["path_sha256"] = sha(source.path) if Path(source.path).exists() else None
    return out


if case == "first":
    print(json.dumps(built(None)))
elif case in ("later", "gone", "changed"):
    (folder / "previous").mkdir(parents=True)
    bank = banked(statepoint(folder / "previous" / "statepoint.45.h5"))
    carried = bank.stem
    state = {"source": {"sha256": ints(carried), "t0": 60.0}}
    if case == "gone":
        bank.unlink()
    if case == "changed":
        statepoint(bank, sites=5)
    out = built(state)
    out["carried_sha256"] = carried
    out["run_folder"] = str((folder / "run").resolve())
    print(json.dumps(out))
elif case in ("state", "no bank"):
    (folder / "call").mkdir(parents=True)
    point = statepoint(folder / "call" / "statepoint.45.h5", bank=(case == "state"))
    request = {"t0": 60.0, "t1": 65.0}
    try:
        state, said = g4native.openmc_restart_state(point, request, job["options"], folder / "call")
    except ValueError as error:
        print(json.dumps({"refused": str(error)}))
        raise SystemExit
    bank = folder / "restart_banks" / f"{sha(point)}.h5"
    print(json.dumps({"state": state, "said": said, "sha256": sha(point), "ints": ints(sha(point)),
                      "bank": bank.is_file() and sha(bank) == sha(point)}))
elif case == "warm":
    # R7: a bank written from a call's own folder is found by that call's WARM run, whose model sits a folder deeper
    # (doppler_coefficient's <call>/warm) - one rule for the banks' folder, both ways (Gate's mend 2).
    call = folder / "call"
    call.mkdir(parents=True)
    point = statepoint(call / "statepoint.45.h5")
    state, _said = g4native.openmc_restart_state(point, {"t0": 60.0}, job["options"], call)
    request = {"geometry": {"volumes": [job["core"]]}, "t0": 65.0, "t1": 70.0,
               "regions": [{"name": "Core", "density": 18.74, "temperature": 293.6, "mass_kg": 1.0, "volume_m3": 1.0}],
               "wants": [{"quantity": "k_eff", "region": None}], "state": state}
    try:
        model = g4native.openmc_model(request, job["options"], call / "warm", warm=5.0)
    except ValueError as error:
        print(json.dumps({"refused": str(error)}))
        raise SystemExit
    source = model.settings.source[0] if isinstance(model.settings.source, list) else model.settings.source
    print(json.dumps({"source": type(source).__name__, "path": str(getattr(source, "path", "")),
                      "path_sha256": sha(source.path) if isinstance(source, openmc.FileSource) else None,
                      "sha256": sha(point), "warm": str((call / "warm").resolve())}))
elif case == "rewind":
    # R6b: the block's own checkpoint and rewind; a stand-in bridge builds each call's model through openmc_model
    # and hands back a statepoint of its own folder as the next state - as the worker would.
    built_from = []

    class StandIn(g4engine.Adapter):
        ID, LABEL = "omc_standin", "OpenMC's restart, stood in"
        PRODUCES = ("k_eff",)

        def carries_state(self):
            return True

        def recoverable(self):
            return True

        def evaluate(self, request, ctx=None):
            call = folder / f"call{len(built_from)}"
            out = built(request.state or None)
            built_from.append({"path_sha256": out.get("path_sha256"),
                               "carried": (request.state or {}).get("source")})
            call.mkdir(parents=True)
            point = statepoint(call / "statepoint.45.h5")
            state, _said = g4native.openmc_restart_state(point, {"t0": request.t0}, job["options"], call)
            return g4engine.Response(values={("k_eff", None): 1.0}, state=state)

    block = g4engine.EngineBlock("omc", StandIn("omc"), "per_step", regions=[], wants=[("k_eff", None)])
    block._held = {"k_eff": 0.0}
    block.advance(0.0, 5.0, {}, None)
    kept = block.checkpoint()
    block.advance(5.0, 10.0, {}, None)
    block.rewind(kept)
    block.advance(5.0, 10.0, {}, None)
    print(json.dumps(built_from))
"""


def run_case(case, **more):
    folder = Path(tempfile.mkdtemp(prefix=f"test_openmc_restart_{case.replace(' ', '_')}_"))
    job = folder / "job.json"
    job.write_text(json.dumps(dict({"case": case, "folder": str(folder), "core": CORE, "options": CONNECTION,
                                    "k": K_INACTIVE + [1.026] * 40}, **more)))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", CASES, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1500:])
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheSourceIsRestartedFromTheLastCallsBank(unittest.TestCase):

    def test_r1_a_first_call_keeps_the_models_source_and_its_own_inactive(self):
        out = run_case("first")
        self.assertNotIn("refused", out, out)
        self.assertEqual((out["inactive"], out["batches"]), (20, 60))
        self.assertNotEqual(out["source"], "FileSource")
        self.assertTrue(any("the model's source, 20 inactive" in n for n in out["notes"]), out["notes"])

    def test_r2_a_later_call_takes_the_carried_bank_by_absolute_path_in_its_own_folder(self):
        out = run_case("later")
        self.assertNotIn("refused", out, out)
        self.assertEqual(out["source"], "FileSource")
        self.assertTrue(Path(out["path"]).is_absolute(), out["path"])
        self.assertEqual(Path(out["path"]).parent, Path(out["run_folder"]))
        self.assertEqual(out["path_sha256"], out["carried_sha256"])
        self.assertEqual((out["inactive"], out["batches"]), (5, 45))           # 5 inactive + the 40 active kept
        said = [n for n in out["notes"] if "restarted from" in n]
        self.assertEqual(len(said), 1, out["notes"])
        self.assertIn("t0 60 s", said[0])
        self.assertIn(out["carried_sha256"][:16], said[0])

    def test_r3_a_carried_file_gone_or_changed_is_refused_by_name(self):
        for case, words in (("gone", "is gone"), ("changed", "not the bank the last call left")):
            with self.subTest(case=case):
                out = run_case(case)
                self.assertIn("refused", out, out)
                self.assertIn("restart", out["refused"])
                self.assertIn(words, out["refused"])

    def test_r5_the_new_state_names_its_own_statepoint_and_says_the_inactive_k(self):
        out = run_case("state")
        self.assertNotIn("refused", out, out)
        self.assertEqual(out["state"], {"source": {"sha256": out["ints"], "t0": 60.0}})
        self.assertTrue(all(isinstance(v, int) and 0 <= v < 2 ** 32 for v in out["ints"]), out["ints"])
        self.assertTrue(out["bank"], "the bank is not kept under its digest beside the call folder")
        for k in K_INACTIVE:
            self.assertIn(f"{k:.5f}", out["said"])

    def test_r5_a_statepoint_with_no_source_bank_is_refused_by_name(self):
        out = run_case("no bank")
        self.assertIn("refused", out, out)
        self.assertIn("source bank", out["refused"])

    def test_r7_a_warm_run_finds_the_bank_its_call_wrote(self):
        out = run_case("warm")
        self.assertNotIn("refused", out, out)
        self.assertEqual(out["source"], "FileSource")
        self.assertEqual(out["path_sha256"], out["sha256"])
        self.assertEqual(Path(out["path"]).parent, Path(out["warm"]))

    def test_r6b_a_rewound_call_builds_from_the_same_source_both_times(self):
        calls = run_case("rewind")
        self.assertEqual(len(calls), 3, calls)
        self.assertIsNone(calls[0]["carried"])                       # the first: the model's own source
        self.assertIsNotNone(calls[1]["path_sha256"])
        self.assertEqual(calls[1]["carried"], calls[2]["carried"])   # the same path, sha256 and t0
        self.assertEqual(calls[1]["path_sha256"], calls[2]["path_sha256"])


def one_box():
    config = g4gen.default_config()
    config["volumes"] = [{"name": "Core", "shape": "sphere", "mother": "World", "unit": "cm",
                          "params": {"rmin": 0.0, "rmax": 8.7407}, "pos": {"x": 0, "y": 0, "z": 0},
                          "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Core"].mixture = g4molecule.Mixture([(g4molecule.lookup("U"), 1)], density=18.74)
    return spec


def connection(**changes):
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_restart_conn_"))
    path = folder / "openmc_restart.json"
    stated = dict(CONNECTION, **changes)
    path.write_text(json.dumps({k: v for k, v in stated.items() if v is not None}))
    return path


class TheConnectionSaysItRestarts(unittest.TestCase):

    def test_r4_carry_state_without_restart_is_refused_by_name_at_the_compile(self):
        study = g4study.Study("restart")
        study.engine_uses = [g4study.EngineUse("openmc", usage="per_step", produces=["k_eff"],
                                               params={"config": str(connection(restart=None))})]
        study.engine_uses[0].pinned = True
        said = " ".join(g4compile.compile_study(study, one_box()).problems)
        self.assertIn("carry_state", said)
        self.assertIn("restart", said)

    def test_r6_a_restart_connection_is_recoverable_and_not_repeatable(self):
        adapter = g4engine.make_adapter("openmc", "omc", {"config": str(connection())})
        self.assertTrue(adapter.carries_state())
        self.assertTrue(adapter.recoverable())
        self.assertFalse(adapter.repeatable())


if __name__ == "__main__":
    print("AN OPENMC CALL RESTARTS FROM THE LAST CALL'S SOURCE, BY ITS FILE")
    unittest.main(verbosity=1)
