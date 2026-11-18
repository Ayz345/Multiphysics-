"""
Stage 9, M3, HP-4 piece 6 (plan P4-6; the HP-5 statement draft v2 063ad2ef, sec. 2, with errata E-1..E-6; Gate's word
GATE_M3_PIECE4_COMMIT_WORD, 7 a-f): the KRUSTY driver's SC-2 entries - SC2, SC2_FP, SC2_FM, SC2_SR and the rehearsal
SC2_SMOKE - composed, never run (no transport here).

- S1: the entries are runs of record of their own (RECORD_RUNS), never one of R01's bounds; LIVE's entry as it was.
- S2: SC2's inputs, each by number against the draft's sec. 2: t0 1093.15 K (the uniform start, the expansion's
  reference, the block's re-referenced zero); reactivity_external 0; rated_power 2750 W; conductivity 37.5 (one
  number); h14's shipped shape, not live; dt 5 s, t_end 10910 s (1440 + 742 steps); the sink before the step (a draw of
  265 W on each converter face, cut:HeatPipe2 and cut:HeatPipe6, and 240 W on each of the other six; a loss of 35 /
  50 W on each pipe face, one face a loss, and 400 W through the MLI's outer, z-, z+), every "at" t0 and every
  surroundings at - at/4; the change at 7200 s ("draw": {} and the losses 75 / 130 / 400 W); the free run's loss at
  surroundings t0 not applied; the sums 2740 W before and 1330 W after (sec. 2.4).
- S3: SC2_FP / SC2_FM: the block's four slopes each at value + / - sigma, the sigmas kept; SC2_SR: every surroundings
  293.15 K; nothing else differs from SC2's composed inputs.
- S4: SC2_SMOKE: mesh 0.01 m, a uniform shape, 60 s, the switch at 30 s, segments of 10 s; the rest SC2's.
- S5: the segments: SC2's 600 s segments end on whole steps, 7200 s among them; SC2_SMOKE's 10 s ones, 30 s among them.
- S6: the composed block at +step of each range is TAKEN (piece 1's W-2), beyond it refused; at the start every term
  is zero.
- S7: R05's block is still the free run's, re-referenced as before: the SC-2 branch reaches no existing run.
- S8 (Gate's F-1 ruling): the driver records the worker's argv to its script, argv[:3], at both records; the free
  run's J7 reads that script past the -B, and argv[:2] would hold none.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_sc2_run.py
"""
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import g4domain  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402

KINETICS = ROOT / "examples/engines/krusty/kinetics_groups.json"
SHIPPED = ROOT / "examples/engines/krusty/meshfem_free_run.json"
SC2_BLOCK = ROOT / "examples/engines/krusty/reactivity_feedback_sc2.json"
FREE_BLOCK = ROOT / "examples/engines/krusty/reactivity_feedback_free_run.json"
T0 = 1093.15
PIPES = [f"HeatPipe{i}" for i in range(8)]
CONVERTERS = {"HeatPipe2", "HeatPipe6"}
DIMENSIONS = ("rmax", "rmin", "half_z")
SLOPES = DIMENSIONS + ("temperature",)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def composed(run_id):
    out = Path(tempfile.mkdtemp(prefix=f"test_krusty_sc2_run_{run_id}_")) / "run"
    study, spec, facts = driver.compose(run_id, out, KINETICS)
    return {"out": out, "study": study, "spec": spec, "facts": facts,
            "connection": read_json(facts["connection"]), "block": read_json(facts["block"])}


RUNS = {}


def run(run_id):
    if run_id not in RUNS:
        RUNS[run_id] = composed(run_id)
    return RUNS[run_id]


def losses(connection_or_after):
    """{face tuple: (watts, at, surroundings)} of a stated loss list."""
    return {tuple(loss["faces"]): (loss["watts"], loss["at"], loss["surroundings"]) for loss in connection_or_after["loss"]}


class S1TheEntriesAreRunsOfRecordOfTheirOwn(unittest.TestCase):

    def test_five_entries_in_record_runs_none_in_variants(self):
        names = ["SC2", "SC2_FP", "SC2_FM", "SC2_SR", "SC2_SMOKE"]
        for name in names:
            self.assertIn(name, driver.RECORD_RUNS)
            self.assertNotIn(name, driver.VARIANTS)
            self.assertTrue(driver.RECORD_RUNS[name]["sc2"])
        self.assertEqual(sorted(driver.RECORD_RUNS), sorted(["LIVE"] + names))
        self.assertEqual(driver.RECORD_RUNS["LIVE"], {"live": True, "segments": 600.0})

    def test_each_side_entry_is_sc2_but_its_one_thing(self):
        sc2 = driver.RECORD_RUNS["SC2"]
        for name, extra in (("SC2_FP", {"slopes": 1.0}), ("SC2_FM", {"slopes": -1.0}),
                            ("SC2_SR", {"surroundings": 293.15}),
                            ("SC2_SMOKE", {"mesh_size": 0.01, "shape": "uniform", "t_end": 60.0, "switch": 30.0,
                                           "segments": 10.0})):
            self.assertEqual(driver.RECORD_RUNS[name], dict(sc2, **extra), name)


class S2SC2sInputsByNumber(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.r = run("SC2")
        cls.c = cls.r["connection"]

    def test_the_constants(self):
        params = self.r["study"].domains[0].params
        self.assertEqual(params["rated_power"], 2750.0)
        self.assertEqual(params["reactivity_external"], 0.0)
        self.assertEqual(self.r["study"].schedule["dt"], 5.0)
        self.assertEqual(self.r["study"].schedule["t_end"], 10910.0)
        self.assertEqual(round(10910.0 / 5.0), 1440 + 742)
        self.assertEqual(driver.RECORD_RUNS["SC2"]["switch"] / 5.0, 1440.0)
        self.assertEqual(self.r["facts"]["t0"], T0)
        self.assertEqual(self.r["spec"].regions["Fuel"].temperature, T0)          # the uniform start
        self.assertEqual(self.c["expansion_reference"], T0)
        self.assertEqual(self.c["conductivity"], 37.5)

    def test_not_live_the_shipped_shape_and_mesh(self):
        shipped = read_json(SHIPPED)
        self.assertEqual(self.c["heat_shape"], shipped["heat_shape"])
        self.assertEqual(self.c["mesh_size"], shipped["mesh_size"])
        self.assertIsNone(self.r["facts"]["live"])
        uses = self.r["study"].engine_uses
        self.assertEqual(sorted((u.engine, u.usage) for u in uses), [("meshfem", "per_step"), ("openmc", "precompute")])
        self.assertNotIn("map", next(u for u in uses if u.engine == "meshfem").params)

    def test_every_other_key_is_the_shipped_connections(self):
        shipped = read_json(SHIPPED)
        changed = {"expansion_reference", "conductivity", "loss", "draw", "after", "executable", "python"}
        self.assertEqual(set(self.c) - set(shipped), {"draw", "after"})
        for key in set(shipped) - changed:
            self.assertEqual(self.c[key], shipped[key], key)

    def test_the_draw_before(self):
        self.assertEqual(self.c["draw"], {f"cut:{p}": 265.0 if p in CONVERTERS else 240.0 for p in PIPES})

    def test_the_losses_before_one_face_each_and_the_mli(self):
        around = T0 - T0 / 4
        self.assertLess(abs(around - 819.8625), 1e-9)
        expected = {(f"cut:{p}",): (35.0 if p in CONVERTERS else 50.0, T0, around) for p in PIPES}
        expected[("outer", "z-", "z+")] = (400.0, T0, around)
        self.assertEqual(len(self.c["loss"]), 9)
        self.assertEqual(losses(self.c), expected)

    def test_the_change_at_7200_s(self):
        after = self.c["after"]
        self.assertEqual(set(after), {"t", "draw", "loss"})
        self.assertEqual(after["t"], 7200.0)
        self.assertEqual(after["draw"], {})
        around = T0 - T0 / 4
        expected = {(f"cut:{p}",): (75.0 if p in CONVERTERS else 130.0, T0, around) for p in PIPES}
        expected[("outer", "z-", "z+")] = (400.0, T0, around)
        self.assertEqual(len(after["loss"]), 9)
        self.assertEqual(losses(after), expected)

    def test_the_free_runs_loss_at_surroundings_t0_is_not_applied(self):
        for loss in self.c["loss"] + self.c["after"]["loss"]:
            self.assertNotEqual(loss["surroundings"], T0)
        self.assertIsInstance(self.c["loss"], list)

    def test_the_sums_of_the_draft(self):
        before = math.fsum(self.c["draw"].values()) + math.fsum(x["watts"] for x in self.c["loss"])
        after = math.fsum(x["watts"] for x in self.c["after"]["loss"])
        self.assertEqual(math.fsum(self.c["draw"].values()), 1970.0)
        self.assertEqual(math.fsum(x["watts"] for x in self.c["loss"]), 770.0)
        self.assertEqual(before, 2740.0)
        self.assertEqual(after, 1330.0)

    def test_the_block_re_referenced_and_nothing_else(self):
        parent, block = read_json(SC2_BLOCK), self.r["block"]
        self.assertEqual(block["start"], dict(parent["start"], temperature=T0))
        for key in ("body", "unit", "sensitivities", "range", "units", "source"):
            self.assertEqual(block[key], parent[key], key)
        self.assertEqual(set(block), set(parent))
        self.assertIn(driver.sha256(SC2_BLOCK), block["said"])
        self.assertTrue(block["said"].endswith(parent["said"]))
        self.assertEqual(driver.sha256(SC2_BLOCK)[:8], "2327a095")                 # the tree's file, untouched
        stated = self.r["study"].domains[0].params["reactivity_feedback"]
        self.assertEqual(Path(stated["path"]), self.r["out"] / "inputs" / "reactivity_feedback.json")
        self.assertEqual(stated["sha256"], driver.sha256(stated["path"]))


class S3TheSideRunsDifferInTheirOneThing(unittest.TestCase):

    def test_fp_and_fm_the_four_slopes_at_value_plus_minus_sigma(self):
        sc2 = run("SC2")
        for name, sign in (("SC2_FP", 1.0), ("SC2_FM", -1.0)):
            side = run(name)
            self.assertEqual(side["connection"], sc2["connection"], name)
            parent = read_json(SC2_BLOCK)["sensitivities"]
            self.assertEqual(sorted(side["block"]["sensitivities"]), sorted(SLOPES))
            for key, (value, sigma) in parent.items():
                self.assertEqual(side["block"]["sensitivities"][key], [value + sign * sigma, sigma], (name, key))
            for key in set(sc2["block"]) - {"sensitivities", "said"}:
                self.assertEqual(side["block"][key], sc2["block"][key], (name, key))
            self.assertIn(f"value {'+' if sign > 0 else '-'} sigma, the sigmas kept", side["block"]["said"])

    def test_sr_every_surroundings_293_15_and_nothing_else(self):
        sc2, side = run("SC2"), run("SC2_SR")
        self.assertEqual(side["block"], dict(sc2["block"], said=side["block"]["said"]))
        for loss in side["connection"]["loss"] + side["connection"]["after"]["loss"]:
            self.assertEqual(loss["surroundings"], 293.15)
        moved = json.loads(json.dumps(side["connection"]))
        for loss in moved["loss"] + moved["after"]["loss"]:
            loss["surroundings"] = T0 - T0 / 4
        self.assertEqual(moved, sc2["connection"])


class S4TheRehearsal(unittest.TestCase):

    def test_sc2_smoke_is_sc2_on_the_smoke_mesh_with_the_switch_at_30_s(self):
        sc2, smoke = run("SC2"), run("SC2_SMOKE")
        c = smoke["connection"]
        self.assertEqual(c["mesh_size"], 0.01)
        self.assertEqual(c["after"]["t"], 30.0)
        self.assertEqual(smoke["study"].schedule["t_end"], 60.0)
        shape = Path(c["heat_shape"]["path"])
        self.assertEqual(shape, smoke["out"] / "inputs" / "uniform_shape.json")
        self.assertEqual(c["heat_shape"]["sha256"], driver.sha256(shape))
        moved = dict(c, mesh_size=sc2["connection"]["mesh_size"], heat_shape=sc2["connection"]["heat_shape"],
                     after=dict(c["after"], t=7200.0))
        self.assertEqual(moved, sc2["connection"])
        self.assertEqual(smoke["block"], dict(sc2["block"], said=smoke["block"]["said"]))


class S5TheSegments(unittest.TestCase):

    def test_sc2s_segments_end_on_whole_steps_7200_among_them(self):
        ends, off = driver.segment_ends([0.0, 10910.0], 5.0, driver.RECORD_RUNS["SC2"]["segments"])
        self.assertEqual(off, [])
        self.assertEqual(len(ends), 19)
        self.assertIn(7200.0, ends)
        self.assertEqual(ends[-2:], [10800.0, 10910.0])

    def test_the_smokes_segments_30_among_them(self):
        ends, off = driver.segment_ends([0.0, 60.0], 5.0, driver.RECORD_RUNS["SC2_SMOKE"]["segments"])
        self.assertEqual(off, [])
        self.assertEqual(ends, [10.0, 20.0, 30.0, 40.0, 50.0, 60.0])


class S6TheComposedBlockAtItsSteps(unittest.TestCase):

    def test_at_the_start_every_term_is_zero(self):
        block = run("SC2")["block"]
        terms, sigma = g4domain.feedback_at(block, dict(block["start"]))
        self.assertEqual(terms, {key: 0.0 for key in SLOPES})
        self.assertEqual(sigma, 0.0)

    def test_plus_step_is_taken_and_beyond_it_refused(self):
        for name in ("SC2", "SC2_FP", "SC2_FM"):
            block = run(name)["block"]
            start = block["start"]
            for key in DIMENSIONS:
                high = block["range"][key][1]
                terms, _sigma = g4domain.feedback_at(block, dict(start, **{key: start[key] + high}))
                self.assertAlmostEqual(terms[key], block["sensitivities"][key][0] * high, delta=1e-15,
                                       msg=(name, key))
                with self.assertRaisesRegex(Exception, key):
                    g4domain.feedback_at(block, dict(start, **{key: start[key] + high + abs(high) * 1e-6}))
            top = block["range"]["temperature"][1]
            terms, _sigma = g4domain.feedback_at(block, dict(start, temperature=top))
            self.assertAlmostEqual(terms["temperature"], block["sensitivities"]["temperature"][0] * (top - T0),
                                   delta=1e-15, msg=name)
            with self.assertRaisesRegex(Exception, "temperature"):
                g4domain.feedback_at(block, dict(start, temperature=top + 0.1))


class S7NoExistingRunReachesTheSC2Branch(unittest.TestCase):

    def test_r05s_block_is_the_free_runs_re_referenced_as_before(self):
        r05 = run("R05")
        parent = read_json(FREE_BLOCK)
        self.assertEqual(r05["block"]["start"], dict(parent["start"], temperature=288.25))
        self.assertEqual(r05["block"]["sensitivities"], parent["sensitivities"])
        self.assertTrue(r05["block"]["said"].startswith(f"M3-7 R05: the free run's block (sha256 "
                                                        f"{driver.sha256(FREE_BLOCK)})"))
        self.assertNotIn("draw", r05["connection"])
        self.assertNotIn("after", r05["connection"])
        self.assertEqual(r05["connection"]["loss"]["surroundings"], 288.25)


class S8TheRecordedWorkerNamesItsScript(unittest.TestCase):

    def test_argv_to_the_script_reads_j7_true_and_argv_2_has_no_script(self):
        # Gate's F-1 ruling: the driver records argv[:3] (the worker's python, -B, its script); the free run's J7
        # reads the script past the option
        import g4native
        import read_krusty_free_run as reader
        argv = [str(a) for a in run("SC2")["facts"]["argv"]]
        here = str(Path(g4native.__file__).resolve())
        self.assertEqual(argv[1], "-B")
        self.assertEqual(Path(argv[2]).resolve(), Path(here))
        self.assertTrue(reader.worker_ran_the_tree({"argv": argv[:3], "g4native": here}, reader.WORKTREE))
        self.assertIsNone(reader.worker_script(argv[:2]))
        self.assertFalse(reader.worker_ran_the_tree({"argv": argv[:2], "g4native": here}, reader.WORKTREE))
        text = Path(driver.__file__).read_text(encoding="utf-8")
        self.assertEqual(text.count('[str(a) for a in argv[:3]]'), 2)
        self.assertEqual(text.count('[str(a) for a in argv[:2]]'), 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
