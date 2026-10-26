"""
Stage 9, M1-3d (C:/dev/stage9_measurements/m1/m1_3/M1_3_READING.md (g); Gate's ruling GATE_M1_3_READING_WORD_MSG.txt
(g), and THE WORD for this red in GATE_M1_3C_WORD_MSG.txt): seed_per_call. Every OpenMC call used the connection's
one seed, so k_0 and each k_i shared a random stream, their errors were correlated, and the quadrature sigma of their
difference was not its sigma. A connection stating seed_per_call has each call run at the connection's seed plus its
call index - the position of its t0 in the use's own stated `at`, so a re-ask, a go-back, a fresh adapter, a resume
and a new process all give a step the same seed (Gate's ruling GATE_M1_3D_DRAFT_WORD_MSG.txt, change 1) - and says so
in the call's log. No transport: the worker is stood in for, its request read back.

- S1: three calls at t0 0, 300 and 900 s run at seeds 1729, 1730 and 1731, each said: "seed 1730: the connection's
  1729 + call 1 (seed_per_call)".
- S2: a step re-asked (an iterated sweep) runs at the seed of its first asking.
- S3 (a pin): without seed_per_call every call runs at the connection's seed, and no seed line is said.
- S4: refused by name - seed_per_call with no seed stated; seed_per_call that is not true or false.
- S5: a second adapter of the same connection, asked first at t0 300 s - the split-run study's continuation, a fresh
  plan resumed mid-clock - runs at 1730, its place in `at`, not at 1729.
- S6: refused by name - seed_per_call on a use stating no `at`; a call whose t0 is none of the use's `at`, refused
  rather than given a seed by any count, its worker never run.

    python tests/test_seed_per_call.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4engine  # noqa: E402
import g4native  # noqa: E402


def adapter(**stated):
    options = dict({"geometry": "app", "regions": {"Fuel": {"material_id": 1}}, "source_rate": 1.0, "seed": 1729,
                    "workdir": tempfile.mkdtemp(prefix="test_seed_per_call_")}, **stated)
    options = {k: v for k, v in options.items() if v is not None}
    return g4engine.make_adapter("openmc", "k-check", options)


def request(t0):
    req = g4engine.Request([("k_live", None)], [g4engine.RegionSnapshot("Fuel", 1e-6, 1.0, 10.4, 293.25)],
                           geometry={"volumes": [{"name": "Fuel", "shape": "tube", "unit": "cm",
                                                  "params": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.5}}]})
    req.t0, req.t1 = float(t0), float(t0) + 5.0
    return req


AT = [0.0, 300.0, 900.0]


def called(the_adapter, times):
    """Each call's (the seed its worker was handed, the response's log), the worker stood in for."""
    seen = []

    def worker(argv, **kw):
        folder = Path(argv[-1]).parent if argv[-1].endswith("request.json") else None
        if folder is None:
            folder = next(Path(a).parent for a in argv if str(a).endswith("request.json"))
        payload = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        seen.append(payload["options"].get("seed"))
        (folder / "response.json").write_text(json.dumps({"values": {"k_live": 1.0}, "log": []}), encoding="utf-8")
        return mock.Mock(returncode=0, stdout="", stderr="")

    logs = []
    with mock.patch.object(g4native.subprocess, "run", worker), \
            mock.patch.object(type(the_adapter), "worker_argv",
                              lambda self, options, folder, name=None: (["python", str(Path(folder) / "request.json")],
                                                                        options)):
        for t0 in times:
            response = the_adapter.evaluate(request(t0))
            logs.append(list(response.log))
    return seen, logs


class EachCallItsOwnSeed(unittest.TestCase):

    def test_s1_three_calls_three_seeds_each_said(self):
        seeds, logs = called(adapter(seed_per_call=True, at=AT), (0.0, 300.0, 900.0))
        self.assertEqual(seeds, [1729, 1730, 1731])
        for n, log in enumerate(logs):
            said = [line for line in log if line.startswith(f"seed {1729 + n}:")]
            self.assertEqual(said, [f"seed {1729 + n}: the connection's 1729 + call {n} (seed_per_call)"], log)

    def test_s2_a_step_re_asked_keeps_its_seed(self):
        seeds, _logs = called(adapter(seed_per_call=True, at=AT), (0.0, 300.0, 300.0, 900.0))
        self.assertEqual(seeds, [1729, 1730, 1730, 1731])

    def test_s5_a_fresh_adapter_resumed_mid_clock_keeps_the_steps_seeds(self):
        called(adapter(seed_per_call=True, at=AT), (0.0,))
        seeds, logs = called(adapter(seed_per_call=True, at=AT), (300.0, 900.0))
        self.assertEqual(seeds, [1730, 1731])
        self.assertIn("seed 1730: the connection's 1729 + call 1 (seed_per_call)", logs[0])


class WithoutItAsBefore(unittest.TestCase):

    def test_s3_one_seed_and_no_line(self):
        seeds, logs = called(adapter(), (0.0, 300.0))
        self.assertEqual(seeds, [1729, 1729])
        self.assertFalse([line for log in logs for line in log if line.startswith("seed ")])


class ABadSeedPerCallIsRefused(unittest.TestCase):

    def test_s4_refused_by_name(self):
        for stated, word in (({"seed_per_call": True, "seed": None, "at": AT}, "states no seed"),
                             ({"seed_per_call": "yes", "at": AT}, "seed_per_call is true or false")):
            with self.subTest(stated=stated):
                ok, why = adapter(**stated).check(adapter(**stated).options(), None)
                self.assertFalse(ok)
                self.assertIn(word, why)

    def test_s6_no_at_refused_by_name(self):
        the_adapter = adapter(seed_per_call=True)
        ok, why = the_adapter.check(the_adapter.options(), None)
        self.assertFalse(ok)
        self.assertIn("seed_per_call numbers its calls by the use's at", why)

    def test_s6_a_t0_off_the_at_refused_never_counted(self):
        the_adapter = adapter(seed_per_call=True, at=AT)
        seen = []
        with mock.patch.object(g4native.subprocess, "run", lambda *a, **kw: seen.append(a)):
            response = the_adapter.evaluate(request(600.0))
        self.assertEqual(seen, [])
        self.assertTrue([e for e in response.errors if "t0 600 s is none of the use's at" in e], response.errors)


if __name__ == "__main__":
    print("SEED_PER_CALL: EACH LIVE CALL ITS OWN SEED, SAID, A RE-ASKED STEP KEEPING ITS OWN")
    unittest.main(verbosity=1)
