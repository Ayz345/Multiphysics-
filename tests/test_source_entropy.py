"""
Stage 9, M1-3e (Gate's rulings GATE_M1_3_READING_WORD_MSG.txt (j) and GATE_M1_3E_READING_WORD_MSG.txt, (A)-(F)): each
OpenMC call SAYS its source's convergence. A connection stating entropy_mesh has OpenMC score the Shannon entropy of
the fission source on that mesh. The call says each inactive batch's entropy, and by a stated rule whether the source
had flattened by its last inactive batch: each of the last W = 5 inactive batches' entropies within m_a +/- 3 s_a of
the call's OWN active batches (the edge inside). It also says the active batches' halves and the source sites per
occupied mesh cell. Said, never stopping a call. Degenerate cases are refused or said by name. No transport runs here:
models are BUILT with OpenMC's Python (.venv-engines), and a statepoint is stood in for with h5py.

- E1: the stated mesh is on the built model, as numbers.
- E2: the inactive entropies are said, from a statepoint, beside the rule's line, the halves and the sites.
- E3: the rule on stated series - flattened; NOT flattened, naming the batch; the edge at exactly 3 s_a inside. W and
  the 3 are named constants.
- E3b: the active batches' halves, said and not judged, apart in units of s_a.
- E4: entropy_mesh refused by name in check: not three numbers each; upper not above lower; a dimension not a whole
  number of at least 1.
- E4b: fewer inactive batches than W refused in check (the connection's inactive, and its restart.inactive); fewer than
  2 active batches refused; s_a = 0 said "the band is a point" and judged on exact equality.
- E4c: entropy_mesh beside a depletion refused by name in check - a depletion call returns before the entropy is
  said, and silence under a stated key would be a silent pass (Gate's ruling of 11:05); a depletion alone passes.
- E5 (a pin): no entropy_mesh, so no mesh on the model and no entropy words.
- E6: the source sites per occupied cell, on a stood-in bank; under 20 said, not refused; sites outside the mesh
  counted.

    python tests/test_source_entropy.py
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4engine  # noqa: E402
import g4native  # noqa: E402

W, SIGMAS, GUIDE = 5, 3.0, 20                         # the statement's own copies of the rule's numbers (Gate's (D))
MESH = {"lower_left": [-9.0, -9.0, -9.0], "upper_right": [9.0, 9.0, 9.0], "dimension": [10, 10, 10]}
ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"
CORE = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": 8.7407}}
REGIONS = {"Core": {"material_id": 1, "nuclides": {"U234": 0.0102, "U235": 0.9371, "U238": 0.0527},
                    "tallies": {"neutron_flux": 1, "heat_source": 2, "power_density": 2}}}
CONNECTION = {"geometry": "app", "regions": REGIONS, "where": ["Core"], "source_rate": 1.0, "batches": 60,
              "inactive": 20, "particles": 1000}


def series(inactive_values, active_values):
    return list(inactive_values) + list(active_values)


ACTIVE = [6.10, 6.14, 6.12, 6.08, 6.11, 6.13, 6.09, 6.12, 6.10, 6.11] * 4      # 40 active batches
M_A, S_A = statistics.fmean(ACTIVE), statistics.stdev(ACTIVE)
LOW, HIGH = M_A - SIGMAS * S_A, M_A + SIGMAS * S_A
RISING = [4.0 + 0.1 * i for i in range(15)]                                     # the first 15 inactive, settling


def adapter(**stated):
    options = dict({"geometry": "app", "regions": {"Fuel": {"material_id": 1}}, "source_rate": 1.0, "seed": 1729,
                    "batches": 60, "inactive": 20, "workdir": tempfile.mkdtemp(prefix="test_source_entropy_")},
                   **stated)
    options = {k: v for k, v in options.items() if v is not None}
    return g4engine.make_adapter("openmc", "k-check", options)


def refused(**stated):
    the_adapter = adapter(**stated)
    return the_adapter.check(the_adapter.options(), None)


class TheRule(unittest.TestCase):

    def test_e3_the_named_constants(self):
        self.assertEqual((g4native.ENTROPY_WINDOW, g4native.ENTROPY_SIGMAS, g4native.ENTROPY_SITES_GUIDE),
                         (W, SIGMAS, GUIDE))

    def test_e3_flattened(self):
        last = [6.11, 6.09, 6.13, 6.10, 6.12]
        rule = g4native.entropy_rule(series(RISING + last, ACTIVE), 20)
        self.assertTrue(rule["flattened"])
        self.assertEqual(rule["window"], [(16 + i, h) for i, h in enumerate(last)])
        self.assertEqual((rule["m_a"], rule["s_a"], rule["low"], rule["high"], rule["active"]),
                         (M_A, S_A, LOW, HIGH, 40))
        line = rule["said"][0]
        self.assertIn("flattened by its last inactive batch", line)
        self.assertNotIn("NOT", line)
        for batch, h in rule["window"]:
            self.assertIn(f"{batch}: {h!r}", line)
        self.assertIn(f"[{LOW!r}, {HIGH!r}]", line)
        self.assertIn("the last 5 of 20 inactive batches", line)

    def test_e3_not_flattened_names_the_batch(self):
        last = [6.11, 6.09, 5.20, 6.10, 6.12]
        rule = g4native.entropy_rule(series(RISING + last, ACTIVE), 20)
        self.assertFalse(rule["flattened"])
        self.assertEqual(rule["outside"], [(18, 5.20)])
        self.assertIn(f"NOT flattened by its last inactive batch: batch 18 at {5.20!r}, outside m_a +/- 3 s_a",
                      rule["said"][0])

    def test_e3_the_edge_is_inside(self):
        for edge in (LOW, HIGH):
            with self.subTest(edge=edge):
                rule = g4native.entropy_rule(series(RISING + [6.11, 6.09, edge, 6.10, 6.12], ACTIVE), 20)
                self.assertTrue(rule["flattened"], rule["said"])

    def test_e3b_the_halves_said_not_judged(self):
        active = [6.10] * 20 + [6.14] * 20
        m, s = statistics.fmean(active), statistics.stdev(active)
        rule = g4native.entropy_rule(series(RISING + [6.12] * 5, active), 20)
        first, second = statistics.fmean(active[:20]), statistics.fmean(active[20:])
        self.assertEqual(rule["halves"], {"first": first, "second": second, "apart": (second - first) / s})
        halves = rule["said"][1]
        self.assertIn("said, not judged", halves)
        self.assertIn(f"the first 20 batches' mean {first!r}, the last 20's {second!r}", halves)
        self.assertIn(f"{(second - first) / s:+.3f} s_a apart", halves)
        self.assertEqual(m, rule["m_a"])

    def test_e3b_an_odd_count_puts_the_extra_batch_in_the_second_half(self):
        active = ACTIVE + [6.11]
        rule = g4native.entropy_rule(series(RISING + [6.11] * 5, active), 20)
        self.assertEqual(rule["halves"]["first"], statistics.fmean(active[:20]))
        self.assertEqual(rule["halves"]["second"], statistics.fmean(active[20:]))


class TheDegenerateCases(unittest.TestCase):

    def test_e4b_fewer_inactive_than_the_window_refused(self):
        with self.assertRaises(ValueError) as caught:
            g4native.entropy_rule(series([6.1] * 4, ACTIVE), 4)
        self.assertIn("fewer inactive batches (4) than the window (5)", str(caught.exception))

    def test_e4b_fewer_than_two_active_refused(self):
        with self.assertRaises(ValueError) as caught:
            g4native.entropy_rule(series(RISING + [6.1] * 5, [6.1]), 20)
        self.assertIn("fewer than 2 active batches", str(caught.exception))

    def test_e4b_a_band_that_is_a_point_is_judged_on_exact_equality(self):
        flat = g4native.entropy_rule(series(RISING + [6.25] * 5, [6.25] * 10), 20)
        self.assertTrue(flat["flattened"])
        self.assertIn("the active entropies do not vary; the band is a point", flat["said"][0])
        self.assertEqual(flat["halves"]["apart"], 0.0)
        off = g4native.entropy_rule(series(RISING + [6.25, 6.25, 6.25, 6.25, 6.2500000001], [6.25] * 10), 20)
        self.assertFalse(off["flattened"])
        self.assertEqual(off["outside"], [(20, 6.2500000001)])

    def test_e4b_too_few_inactive_refused_in_check(self):
        for stated, word in (({"entropy_mesh": MESH, "inactive": 4}, "the connection's inactive is 4"),
                             ({"entropy_mesh": MESH, "restart": {"inactive": 3}}, "the connection's restart.inactive is 3")):
            with self.subTest(stated=stated):
                ok, why = refused(**stated)
                self.assertFalse(ok)
                self.assertIn("entropy_mesh needs at least 5 inactive batches a call", why)
                self.assertIn(word, why)

    def test_e4_a_bad_mesh_refused_by_name(self):
        for mesh, word in (({"lower_left": [0, 0], "upper_right": [1, 1, 1], "dimension": [2, 2, 2]},
                            "three numbers each"),
                           ({"lower_left": [0, 0, 0], "upper_right": [1, 1, 1]}, "three numbers each"),
                           ({"lower_left": [0, 0, "a"], "upper_right": [1, 1, 1], "dimension": [2, 2, 2]},
                            "three numbers each"),
                           ({"lower_left": [0, 0, 0], "upper_right": [1, 0, 1], "dimension": [2, 2, 2]},
                            "above its lower_left on every axis"),
                           ({"lower_left": [0, 0, 0], "upper_right": [1, 1, 1], "dimension": [2, 0, 2]},
                            "three whole numbers of at least 1"),
                           ({"lower_left": [0, 0, 0], "upper_right": [1, 1, 1], "dimension": [2, 2.5, 2]},
                            "three whole numbers of at least 1")):
            with self.subTest(mesh=mesh):
                ok, why = refused(entropy_mesh=mesh)
                self.assertFalse(ok)
                self.assertIn("entropy_mesh", why)
                self.assertIn(word, why)

    def test_e4c_a_mesh_beside_a_depletion_refused_by_name(self):
        depletion = {"power_from": "heat_source", "timesteps": [86400.0]}
        ok, why = refused(entropy_mesh=MESH, depletion=depletion)
        self.assertFalse(ok)
        self.assertIn("entropy_mesh beside a depletion", why)
        self.assertEqual(refused(depletion=depletion), (True, ""))

    def test_e5_a_good_mesh_and_none_both_pass_check(self):
        for stated in ({"entropy_mesh": MESH}, {}):
            with self.subTest(stated=stated):
                self.assertEqual(refused(**stated), (True, ""))


class TheSitesPerOccupiedCell(unittest.TestCase):

    def test_e6_sites_a_occupied_cell_counted_not_assumed(self):
        mesh = {"lower_left": [0.0, 0.0, 0.0], "upper_right": [2.0, 2.0, 2.0], "dimension": [2, 2, 2]}
        sites = [(0.5, 0.5, 0.5)] * 30 + [(1.5, 1.5, 1.5)] * 50 + [(2.0, 2.0, 2.0)] * 4 + [(2.5, 0.5, 0.5)] * 2
        out = g4native.sites_per_occupied_cell(sites, mesh)
        self.assertEqual((out["sites"], out["occupied"], out["cells"], out["outside"]), (86, 2, 8, 2))
        self.assertEqual(out["per_cell"], 84 / 2)
        self.assertIn("86 sites, in 2 of 8 cells", out["said"])
        self.assertIn(f"{84 / 2:.4g} an occupied cell (read against 20 or more)", out["said"])
        self.assertIn("2 outside the mesh", out["said"])
        self.assertNotIn("under 20", out["said"])

    def test_e6_under_twenty_said_not_refused(self):
        mesh = {"lower_left": [0.0, 0.0, 0.0], "upper_right": [2.0, 2.0, 2.0], "dimension": [2, 2, 2]}
        out = g4native.sites_per_occupied_cell([(0.5, 0.5, 0.5)] * 10 + [(1.5, 0.5, 0.5)] * 20, mesh)
        self.assertEqual((out["occupied"], out["per_cell"], out["outside"]), (2, 15.0, 0))
        self.assertIn("under 20, the entropy is mostly noise", out["said"])
        self.assertIn("0 outside the mesh", out["said"])


def engines_have_openmc():
    if not ENGINES.exists():
        return False
    return subprocess.run([str(ENGINES), "-I", "-B", "-c", "import openmc, h5py"], capture_output=True).returncode == 0


HAVE = engines_have_openmc()

# Run in the engines' python: the model built through openmc_model, or a statepoint stood in for and its words read
# back through the worker's own reader - one JSON line out.
CASES = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import h5py, numpy, openmc
import g4native
job = json.loads(open(sys.argv[2]).read())
case, folder, options = job["case"], Path(job["folder"]), job["options"]
if case == "built":
    request = {"geometry": {"volumes": [job["core"]]}, "t0": 0.0, "t1": 5.0, "state": None,
               "regions": [{"name": "Core", "density": 18.74, "temperature": 293.6, "mass_kg": 1.0, "volume_m3": 1.0}],
               "wants": [{"quantity": "k_eff", "region": None}]}
    model = g4native.openmc_model(request, options, folder / "run")
    mesh = model.settings.entropy_mesh
    print(json.dumps(None if mesh is None else {
        "type": type(mesh).__name__, "lower_left": [float(v) for v in mesh.lower_left],
        "upper_right": [float(v) for v in mesh.upper_right], "dimension": [int(v) for v in mesh.dimension]}))
elif case == "said":
    point = folder / "statepoint.60.h5"
    bank = numpy.zeros(len(job["sites"]), dtype=[("r", [("x", "<f8"), ("y", "<f8"), ("z", "<f8")]),
                                                 ("u", [("x", "<f8"), ("y", "<f8"), ("z", "<f8")]),
                                                 ("E", "<f8"), ("time", "<f8"), ("wgt", "<f8"),
                                                 ("delayed_group", "<i4"), ("surf_id", "<i4"), ("particle", "<i4")])
    for i, (x, y, z) in enumerate(job["sites"]):
        bank[i]["r"] = (x, y, z)
    with h5py.File(point, "w") as f:
        f.attrs["filetype"] = numpy.bytes_(b"statepoint")
        f.create_dataset("source_bank", data=bank)
        f.create_dataset("k_generation", data=numpy.array([1.02] * 60, dtype=float))
        if job["entropy"] is not None:
            f.create_dataset("entropy", data=numpy.array(job["entropy"], dtype=float))
    print(json.dumps(g4native.openmc_entropy_said(point, {"t0": 0.0, "t1": 5.0, "state": None}, options)))
"""


def run_case(case, options, **more):
    folder = Path(tempfile.mkdtemp(prefix=f"test_source_entropy_{case}_"))
    job = folder / "job.json"
    job.write_text(json.dumps(dict({"case": case, "folder": str(folder), "core": CORE, "options": options}, **more)))
    done = subprocess.run([str(ENGINES), "-I", "-B", "-c", CASES, str(ROOT), str(job)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode:
        raise AssertionError(done.stderr[-1500:])
    return json.loads(done.stdout.strip().splitlines()[-1])


@unittest.skipUnless(HAVE, f"OpenMC's Python API is not in {ENGINES}")
class TheWorkerSaysIt(unittest.TestCase):

    def test_e1_the_stated_mesh_on_the_built_model(self):
        self.assertEqual(run_case("built", dict(CONNECTION, entropy_mesh=MESH)),
                         {"type": "RegularMesh", "lower_left": MESH["lower_left"],
                          "upper_right": MESH["upper_right"], "dimension": MESH["dimension"]})

    def test_e5_no_mesh_stated_none_built(self):
        self.assertIsNone(run_case("built", CONNECTION))

    def test_e2_the_inactive_entropies_said_beside_the_rule_the_halves_and_the_sites(self):
        entropy = RISING + [6.11, 6.09, 6.13, 6.10, 6.12] + ACTIVE
        sites = [(0.5, 0.5, 0.5)] * 30 + [(-0.5, 0.5, 0.5)] * 30
        said = run_case("said", dict(CONNECTION, entropy_mesh=MESH), entropy=entropy, sites=sites)
        rule = g4native.entropy_rule(entropy, 20)
        self.assertEqual(said[0], "this call's 20 inactive batches' entropy: "
                         + ", ".join(repr(h) for h in entropy[:20]))
        self.assertEqual(said[1:3], rule["said"])
        self.assertEqual(said[3], g4native.sites_per_occupied_cell(sites, MESH)["said"])
        self.assertEqual(len(said), 4)

    def test_e5_no_mesh_stated_no_words(self):
        self.assertEqual(run_case("said", CONNECTION, entropy=None, sites=[(0.0, 0.0, 0.0)]), [])


if __name__ == "__main__":
    print("SOURCE_ENTROPY: EACH CALL SAYS ITS SOURCE'S CONVERGENCE, BY A STATED RULE, AND ITS SAMPLING")
    unittest.main(verbosity=1)
