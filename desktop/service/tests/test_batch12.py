"""The twelfth batch: a part coloured by its own profile (and the direction
the model solved it in), a small curve for a run list's row, and example
checks kept between starts.

Everything is written below the system temp folder (mpservice_tests)."""

import json
import os
import unittest

import support
import test_runs

ROOT = os.path.join(support.TMP, "runs_batch12")


def run(client):
    os.makedirs(ROOT, exist_ok=True)
    started = client.call("run.start", root=ROOT)
    return started, test_runs.wait(client, started["folder"])


class Profiles(unittest.TestCase):
    def test_box_profile_has_no_direction_in_the_model(self):
        c = support.Client()
        test_runs.simplest(c)
        started, state = run(c)
        self.assertEqual(state["state"], "done")
        shown = c.call("result.scene", folder=started["folder"], quantity="temperature")
        profile = shown["scene"]["bodies"][0]["tint"]["profile"]
        self.assertEqual(profile["axis_said"], "depth")
        self.assertIsNone(profile["along"], "an equivalent slab has no orientation in the model")
        self.assertEqual((profile["from"], profile["unit"], profile["resampled"]), ("near_face", "K", False))
        self.assertAlmostEqual(sum(profile["widths"]), 1.0)
        self.assertEqual(len(profile["values"]), len(profile["widths"]))
        self.assertLessEqual(shown["range"]["min"], min(profile["values"]))
        self.assertGreaterEqual(shown["range"]["max"], max(profile["values"]))
        # 2: the run list's small curve
        row = next(r for r in c.call("run.list", root=ROOT)["runs"] if r["folder"] == started["folder"])
        spark = row["spark"]
        self.assertLessEqual(len(spark["t"]), 24)
        self.assertEqual(len(spark["t"]), len(spark["v"]))
        self.assertEqual((spark["unit"], spark["limit"]), ("K", 373.15))
        self.assertEqual(spark["v"][-1], row["headline"]["value"])

    def test_tube_profile_runs_radially_from_the_centre(self):
        c = support.Client()
        c.call("geometry.add_body", shape="tube", name="Rod", size={"outer_diameter": 2, "length": 10})
        c.call("flow.answer", card="A3.matter:Rod", value={"source": "library", "name": "316 stainless steel"})
        c.call("flow.answer", card="B2.quantity:new", value="temperature")
        c.call("flow.answer", card="B5.loads", value=[{"load": "heat_load", "value": 50.0}])
        c.call("model.resolve")
        started, _state = run(c)
        profile = c.call("result.scene", folder=started["folder"], quantity="temperature")[
            "scene"]["bodies"][0]["tint"]["profile"]
        self.assertEqual((profile["axis_said"], profile["along"], profile["from"]), ("r", "radial_cyl", "centre"))
        self.assertEqual(len(profile["values"]), profile["cells"])

    def test_resampling_keeps_the_mean(self):
        support.Client()
        from mpservice import results
        widths = [1.0 / 100] * 100
        values = [float(i) for i in range(100)]
        w, v, resampled = results._resample(widths, values, "local", 64)
        self.assertTrue(resampled)
        self.assertEqual(len(v), 64)
        self.assertAlmostEqual(sum(w), 1.0)
        self.assertAlmostEqual(sum(a * b for a, b in zip(w, v)), sum(a * b for a, b in zip(widths, values)))
        _w, totals, _r = results._resample(widths, values, "total", 64)
        self.assertAlmostEqual(sum(totals), sum(values))


class ChecksKept(unittest.TestCase):
    def test_example_checks_survive_a_restart(self):
        from mpservice import catalog_api
        path = catalog_api._check_cache_file()
        self.assertTrue(path.startswith(os.path.join(support.TMP, "cache")), "the tests' own folder")
        c = support.Client()
        study = os.path.join(support.CORE, "studies", "17_pressure_vessel.json")
        c.call("catalog.example_check", path=study)
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertIn(os.path.normpath(study), data["checks"])
        # a fresh start: the module's memory emptied, the file read back
        catalog_api._RUNS_HERE.clear()
        catalog_api._RUNS_HERE_LOADED[0] = False
        row = next(r for r in c.call("catalog.examples", scenes=False)["examples"]
                   if r["file"] == "17_pressure_vessel.json")
        self.assertIs(row["runs_here"], True)
        first = c.call("catalog.examples", scenes=False, check_first=1)["examples"][0]
        self.assertIsNotNone(first["runs_here"])


if __name__ == "__main__":
    unittest.main()
