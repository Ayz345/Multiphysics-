"""The Run and Answer stations: a real, tiny run through a detached worker,
read back through result.*, and held to what the core computes directly
from the same saved run. Cancel, a dead worker, decimation.

Everything is written below the system temp folder (mpservice_tests)."""

import math
import os
import signal
import time
import unittest

import support
from mpservice import core, results, runs

ROOT = os.path.join(support.TMP, "runs")
FINAL = ("done", "failed", "cancelled", "interrupted")


def simplest(client, limit=373.15):
    """The simplest new study, with a limit: one 316 steel box, 100 W in."""
    client.call("geometry.add_body", shape="box", size={"x": 10, "y": 10, "z": 10})
    client.call("flow.answer", card="A1.sentence", value="How hot does it get?")
    client.call("flow.answer", card="A3.matter:Body 1", value={"source": "library", "name": "316 stainless steel"})
    client.call("flow.answer", card="B2.quantity:new", value="temperature")
    client.call("flow.answer", card="B3.limit:g1", value={"choice": "yours", "sense": "not_above", "value": limit})
    client.call("flow.answer", card="B5.loads", value=[{"load": "ambient_pressure", "value": 101325.0},
                                                       {"load": "heat_load", "value": 100.0}])
    return client.call("flow.answer", card="B7.rigor", value="design")["flow"]


def wait(client, folder, seconds=120):
    deadline = time.time() + seconds
    while True:
        state = client.call("run.status", folder=folder)
        if state["state"] in FINAL or time.time() > deadline:
            return state
        time.sleep(0.25)


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(ROOT, exist_ok=True)
        cls.client = support.Client()
        simplest(cls.client)
        started = cls.client.call("run.start", root=ROOT)
        cls.folder = started["folder"]
        cls.started = started
        cls.state = wait(cls.client, cls.folder)

    def test_finished(self):
        self.assertEqual(self.state["state"], "done", self.state.get("error"))
        self.assertTrue(self.started["folder"].startswith(ROOT))
        self.assertIsNotNone(self.started["disk"]["free_bytes"])
        self.assertIsNotNone(self.state["disk"]["free_bytes"])
        self.assertEqual((self.state["runs_done"], self.state["runs_total"]), (1, 1))
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "saved", "run.json")))
        listed = self.client.call("run.list", root=ROOT)["runs"]
        self.assertIn(self.folder, [r["folder"] for r in listed])
        log = self.client.call("run.log", folder=self.folder)
        self.assertTrue(log["lines"])
        self.assertTrue(all("time" in line and "text" in line for line in log["lines"]))
        tail = self.client.call("run.log", folder=self.folder, after=log["next"])
        self.assertEqual(tail["lines"], [])

    def test_the_answer_is_the_cores(self):
        import g4runfile
        import g4study
        import g4studytypes
        opened = self.client.call("result.open", folder=self.folder)
        goal = opened["goals"][0]
        with core.core_call():
            saved = g4runfile.load(os.path.join(self.folder, "saved"))
            study = g4study.Study.from_dict(saved.study)
            spec = study.spec()
            bodies = [r.name for r in spec.region_list() if r.mixture]
            core_goal = study.goals[0]
            value = g4studytypes.goal_value(saved, core_goal, bodies)
            judged = g4study.goal_limit(core_goal, saved)
            name = g4studytypes.goal_signal(saved, core_goal, "Body 1")
            highest = saved.maximum(name)
            beyond = g4studytypes.time_beyond(saved, name, judged.judged)
            crossed = g4studytypes.crossing(saved, core_goal, judged.judged, bodies)
            account = g4studytypes.goal_account(saved, core_goal, "Body 1")
        self.assertEqual(goal["value"], value)
        self.assertEqual(goal["limit"]["source"], "yours")
        self.assertEqual(goal["limit"]["judged"]["value"], 373.15)
        row = goal["bodies"][0]
        self.assertEqual(row["max"], highest)
        self.assertEqual(row["verdict"]["passed"], highest <= 373.15)
        self.assertAlmostEqual(row["verdict"]["margin"], abs(373.15 - highest))
        self.assertEqual(row["time_beyond_s"], beyond)
        self.assertEqual(goal["crossing"]["at_s"], crossed[0])
        self.assertEqual([a["said"]["text"] for a in row["account"]], [s for _w, s in account])
        self.assertEqual(goal["passed"], highest <= 373.15)
        trust = opened["trust"]
        self.assertIn(trust["state"], ("fine", "look", "bad"))
        balances = next(i for i in trust["items"] if i["id"] == "balances")
        self.assertEqual(balances["flagged_by"], "g4report._balance_verdict")
        self.assertEqual(opened["study_result"]["study_type"], "transient")
        self.assertEqual(opened["live_series"]["key"], "result.no_live")

    def test_signals_series_profile_fields(self):
        listed = self.client.call("result.signals", folder=self.folder)["signals"]
        names = [s["name"] for s in listed]
        self.assertIn("model.temperature@Body 1", names)
        series = self.client.call("result.series", folder=self.folder,
                                  signals=["model.temperature@Body 1"], max_points=10)["series"][0]
        self.assertLessEqual(series["points"], 12)
        self.assertEqual(series["v"][0], series["min"])
        self.assertEqual(max(series["v"]), series["max"])
        fields = self.client.call("result.fields", folder=self.folder)["fields"]
        profiles = [f["name"] for f in fields if f.get("on") == "profile"]
        self.assertTrue(profiles)
        shape = self.client.call("result.profile", folder=self.folder, signal=profiles[0], max_steps=5)
        self.assertLessEqual(len(shape["steps"]), 5)
        step = shape["steps"][0]
        self.assertEqual(len(step["widths"]), len(step["values"]))
        self.assertAlmostEqual(sum(step["widths"]), 1.0)
        self.assertEqual(len(shape["carpet"]["values"]), len(shape["steps"]))
        provenance = self.client.call("result.provenance", folder=self.folder)
        self.assertIn("Body 1", provenance["materials"]["bodies"])
        integrity = self.client.call("result.integrity", folder=self.folder)
        self.assertTrue(integrity["readable"])
        self.assertEqual(len(integrity["app"]["commit"]), 40)
        self.assertEqual(integrity["mismatches"], [])
        self.assertEqual(self.client.call("result.engine_calls", folder=self.folder)["calls"], [])
        tinted = self.client.call("result.scene", folder=self.folder, quantity="temperature", time=1800.0)
        body = tinted["scene"]["bodies"][0]
        self.assertEqual(body["name"], "Body 1")
        self.assertGreater(body["tint"]["value"], 293.0)
        self.assertLessEqual(tinted["range"]["min"], body["tint"]["value"])

    def test_exports(self):
        out = support.fresh_dir("exports")
        written = self.client.call("result.export", folder=self.folder, out=out, what="all")["written"]
        self.assertTrue(any(p.endswith("report.html") for p in written))
        self.assertTrue(any(p.endswith("signals.csv") for p in written))
        for path in written:
            self.assertTrue(os.path.abspath(path).startswith(os.path.abspath(support.TMP)), path)


class ManyRuns(unittest.TestCase):
    def test_a_two_point_map(self):
        client = support.Client()
        simplest(client)
        client.call("flow.answer", card="B1.type", value="map")
        client.call("model.resolve")
        client.call("flow.answer", card="C2.vary",
                    value=[{"target": "loads.heat_load", "kind": "list", "values": [50.0, 100.0]}])
        started = client.call("run.start", root=ROOT)
        self.assertEqual(started["runs_total"], 2)
        state = wait(client, started["folder"])
        self.assertEqual(state["state"], "done", state.get("error"))
        self.assertEqual(state["runs_done"], 2)
        opened = client.call("result.open", folder=started["folder"])
        level = opened["study_result"]
        self.assertEqual(level["study_type"], "map")
        self.assertIn("2 runs over heat_load.", [s["text"] for s in level["summary"]])
        points = level["figure"]["points"]
        self.assertEqual([p["assignments"] for p in points],
                         [{"loads.heat_load": 50.0}, {"loads.heat_load": 100.0}])
        self.assertLess(points[0]["values"]["g1"], points[1]["values"]["g1"])
        self.assertIsNotNone(opened["within"], "a run of several is saved with where it sat")


class Fenced(unittest.TestCase):
    def test_an_engine_study_fails_cleanly_as_fenced(self):
        client = support.Client()
        client.call("study.open", path=os.path.join(support.CORE, "examples", "engines", "godiva_study.json"))
        started = client.call("run.start", root=ROOT)
        state = wait(client, started["folder"])
        self.assertEqual(state["state"], "failed")
        self.assertTrue(state["fenced"])
        self.assertEqual(state["error"]["key"], "C4.sound_but_missing")
        self.assertTrue(state["reasons"])
        self.assertTrue(all(r["source"] == "core" for r in state["reasons"]))
        self.assertTrue(any("wsl" in os.path.basename(p["argv"][0]).lower() for p in state["refused_starts"]))
        self.assertFalse(os.path.exists(os.path.join(started["folder"], "saved")))


class CancelAndDeath(unittest.TestCase):
    def _slow_study(self, client):
        simplest(client)
        # a long clock with a fine record: enough steps to be stopped mid-way
        client.call("flow.answer", card="B4.duration", value={"value": 30, "unit": "day"})
        client.call("model.resolve")

    def tearDown(self):
        # never leave a worker behind
        for folder in getattr(self, "folders", []):
            state = runs.read_json(os.path.join(folder, runs.STATUS)) or {}
            pid = state.get("pid")
            if pid and runs.pid_alive(pid):
                os.kill(pid, signal.SIGTERM)

    def test_cancel(self):
        client = support.Client()
        self._slow_study(client)
        started = client.call("run.start", root=ROOT)
        self.folders = [started["folder"]]
        client.call("run.cancel", folder=started["folder"])
        state = wait(client, started["folder"])
        self.assertEqual(state["state"], "cancelled", state)
        for _ in range(40):
            if not runs.pid_alive(state["pid"]):
                break
            time.sleep(0.25)
        self.assertFalse(runs.pid_alive(state["pid"]), "the worker exits")

    def test_dead_worker_reads_interrupted(self):
        client = support.Client()
        self._slow_study(client)
        started = client.call("run.start", root=ROOT)
        self.folders = [started["folder"]]
        os.kill(started["pid"], signal.SIGTERM)
        for _ in range(40):
            if not runs.pid_alive(started["pid"]):
                break
            time.sleep(0.1)
        state = client.call("run.status", folder=started["folder"])
        self.assertEqual(state["state"], "interrupted", state)
        self.assertIn(state["state_written"], ("starting", "compiling", "running", "saving"))


class Decimation(unittest.TestCase):
    def test_extremes_and_ends_are_kept(self):
        times = [float(i) for i in range(10000)]
        values = [math.sin(i / 37.0) * (1 + i / 5000.0) for i in range(10000)]
        values[4321] = 99.0
        values[777] = -99.0
        values[5000] = float("nan")
        t, v, kept = results.decimate(times, values, 200)
        self.assertLessEqual(len(t), 210)
        self.assertEqual((t[0], t[-1]), (0.0, 9999.0))
        self.assertIn(99.0, v)
        self.assertIn(-99.0, v)
        self.assertIn(None, v, "a non-finite sample stays a break")
        for time_, value, index in zip(t, v, kept):
            self.assertEqual(time_, times[index])
            if value is not None:
                self.assertEqual(value, values[index], "nothing interpolated")
        self.assertEqual(kept, sorted(kept))

    def test_short_series_untouched(self):
        t, v, _kept = results.decimate([0.0, 1.0, 2.0], [3.0, 1.0, 2.0], 100)
        self.assertEqual((t, v), ([0.0, 1.0, 2.0], [3.0, 1.0, 2.0]))


if __name__ == "__main__":
    unittest.main()
