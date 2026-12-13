"""The eleventh batch: runs kept on this computer by default, C3's reasons
and sources by key, plainer B2 and C4 words, and a many-run study's range
over all its runs.

Everything is written below the system temp folder (mpservice_tests)."""

import os
import unittest

import support
import test_runs

ROOT = os.path.join(support.TMP, "runs_batch11")


class RunsRoot(unittest.TestCase):
    def test_default_is_local_and_not_made_until_a_run(self):
        from mpservice import core, folders
        default = core.default_runs_root()
        self.assertTrue(default.endswith(os.path.join("Multiphysics", "runs")))
        self.assertTrue(default.startswith(folders.local_data_root()))
        self.assertFalse(folders.syncs(default))
        self.assertNotEqual(os.path.normcase(default), os.path.normcase(core.legacy_runs_root()))
        # the order: the env the tests set wins over the default
        c = support.Client()
        got = c.call("service.settings")
        self.assertEqual(got["settings"]["runs_root_from"], "env")
        self.assertTrue(got["runs_root_proposal"]["applied"])
        # with nothing set, the default and its note
        saved = dict(core.SETTINGS)
        try:
            env = os.environ.pop(core.ENV_RUNS)
            try:
                core.load_settings()
                self.assertEqual(core.SETTINGS["runs_root"], os.path.abspath(default))
                self.assertEqual(core.SETTINGS["runs_root_from"], "default")
                note = folders.runs_root_note()
                self.assertEqual(note["key"], "settings.runs_root_note.local")
                self.assertFalse(note["syncs"])
            finally:
                os.environ[core.ENV_RUNS] = env
        finally:
            core.SETTINGS.clear()
            core.SETTINGS.update(saved)

    def test_list_reports_the_old_folder(self):
        c = support.Client()
        listed = c.call("run.list")
        legacy = listed["legacy_root"]
        self.assertEqual(set(legacy), {"path", "exists", "runs"})
        self.assertTrue(legacy["path"].endswith(os.path.join("Documents", "Multiphysics", "runs")))
        self.assertNotIn("legacy_root", c.call("run.list", root=os.path.join(support.TMP, "runs")))


class Words(unittest.TestCase):
    def test_c3_reasons_and_sources_by_key(self):
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B5.heat_loss", value={
            "choice": "own", "surroundings": {"value": 20, "unit": "C"}, "h": {"value": 10, "unit": "W/m2/K"}})
        c.call("model.resolve")
        summary = c.call("model.summary")
        loss = next(d for d in summary["domains"] if d["capability"] == "convection")
        self.assertEqual((loss["reason"]["key"], loss["reason_id"]), ("C3.reason.heat_loss", "heat_loss"))
        c2 = support.Client()
        c2.call("study.open_copy", path=os.path.join(support.CORE, "studies", "17_pressure_vessel.json"))
        got = c2.call("model.summary")
        couplings = got["couplings"] or got["couplings_derived"]["couplings"]
        names = [x["from_name"] for x in couplings]
        self.assertTrue(all(n["key"].startswith("C3.source.") for n in names))
        methods = [n for n in names if n["key"] == "C3.source.method"]
        if methods:
            self.assertIn("capability_id", methods[0]["args"])
            self.assertIn("method_id", methods[0]["args"])

    def test_plainer_b2_and_c4(self):
        from mpservice import texts
        self.assertNotIn("number", texts.TEXTS["B2.quantity.prompt"])
        self.assertIn("asked next", texts.TEXTS["B2.quantity.why"])
        five = texts.app("C4.runs", count=5, slowest="seconds")
        self.assertEqual(five["text"], "5 runs; the slowest part of each takes seconds. "
                                       "That adds up - check it before starting.")
        self.assertEqual(texts.app("C4.runs", count=1, slowest="seconds")["text"],
                         "One run; its slowest part takes seconds.")


class RangeAll(unittest.TestCase):
    def test_one_scale_for_every_run(self):
        os.makedirs(ROOT, exist_ok=True)
        c = support.Client()
        test_runs.simplest(c)
        c.call("flow.answer", card="B1.type", value="map")
        c.call("model.resolve")
        c.call("flow.answer", card="C2.vary",
               value=[{"target": "loads.heat_load", "kind": "list", "values": [50.0, 150.0]}])
        started = c.call("run.start", root=ROOT)
        test_runs.wait(c, started["folder"])
        first = c.call("result.scene", folder=started["folder"], quantity="temperature", run=0)
        last = c.call("result.scene", folder=started["folder"], quantity="temperature", run=1)
        self.assertEqual(first["range_all"], last["range_all"])
        self.assertEqual(first["range_all"]["unit"], "K")
        self.assertEqual(first["range_all"]["max"], last["range"]["max"])
        self.assertEqual(first["range_all"]["min"], min(first["range"]["min"], last["range"]["min"]))
        self.assertEqual(first["range_all"]["runs"], 2)


if __name__ == "__main__":
    unittest.main()
