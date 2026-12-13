"""The fourth batch: a run's own study and scene, run counts for every study
type, uncertainty's sampling, where an extreme is, this machine's engines,
true worker stages, integrity as data, engine call files, series times,
signal labels and noise, two runs compared.

Everything is written below the system temp folder (mpservice_tests)."""

import copy
import hashlib
import json
import os
import shutil
import types
import unittest

import support
import test_runs
from mpservice import core, results

ROOT = os.path.join(support.TMP, "runs_batch4")


def run(client, root=ROOT, seconds=300):
    started = client.call("run.start", root=root)
    state = test_runs.wait(client, started["folder"], seconds)
    return started, state


class OneRun(unittest.TestCase):
    """One tiny transient run, read every new way."""

    @classmethod
    def setUpClass(cls):
        os.makedirs(ROOT, exist_ok=True)
        cls.client = support.Client()
        test_runs.simplest(cls.client)
        cls.started, cls.state = run(cls.client)
        cls.folder = cls.started["folder"]

    def test_run_study_is_the_snapshot_not_the_current_study(self):
        c = self.client
        c.call("study.set_title", title="Changed after the run")
        before = c.call("study.get")["study"]
        got = c.call("run.study", folder=self.folder)
        self.assertEqual(c.call("study.get")["study"], before, "run.study opens nothing as current")
        self.assertEqual(got["title"], "How hot does it get?")
        self.assertEqual(got["study_type"], "transient")
        self.assertTrue(got["sentence"])
        import g4study
        with core.core_call():
            snap = g4study.Study.load(os.path.join(self.folder, "study.json"))
            self.assertEqual([g["describe"]["text"] for g in got["goals"]],
                             [g.describe() for g in snap.goals])
            self.assertEqual([x["describe"]["text"] for x in got["loads"]],
                             [a.describe() for a in snap.loads])
        self.assertEqual({x["load"]: x["unit"] for x in got["loads"]},
                         {"ambient_pressure": "Pa", "heat_load": "W"})
        self.assertEqual(got["vary"], [])
        c.call("study.set_title", title="How hot does it get?")

    def test_run_scene_tinted_and_untinted(self):
        tinted = self.client.call("run.scene", folder=self.folder)
        self.assertTrue(tinted["tinted"])
        self.assertEqual(tinted["quantity"], "temperature")
        body = tinted["scene"]["bodies"][0]
        self.assertGreater(body["tint"]["value"], 293.0)
        # a folder holding only the snapshot: the bodies, no tint
        bare = support.fresh_dir("batch4_snapshot_only")
        shutil.copy(os.path.join(self.folder, "study.json"), bare)
        plain = self.client.call("run.scene", folder=bare)
        self.assertFalse(plain["tinted"])
        self.assertEqual([b["name"] for b in plain["scene"]["bodies"]],
                         [b["name"] for b in tinted["scene"]["bodies"]])
        refused = self.client.raw("run.study", folder=support.fresh_dir("batch4_empty"))
        self.assertEqual(refused["error"]["data"]["code"], "no_snapshot")

    def test_worker_logs_true_stages(self):
        lines = [line["text"] for line in self.client.call("run.log", folder=self.folder)["lines"]]
        self.assertTrue(any(t.startswith("compiled: ") for t in lines), lines)
        self.assertTrue(any(t.startswith("clock: 0 s to 3600 s") for t in lines), lines)
        self.assertTrue(any(t.startswith("runs: 1 (exact)") for t in lines), lines)
        started = [t for t in lines if t.startswith("trial ") and t.endswith(": started")]
        ended = [t for t in lines if t.startswith("trial ") and t.endswith(": finished")]
        self.assertEqual(len(started), 1)
        self.assertEqual(len(ended), 1)

    def test_extreme_of_a_profile_is_the_cores_hottest(self):
        opened = self.client.call("result.open", folder=self.folder)
        row = opened["goals"][0]["bodies"][0]
        extreme = row["extreme"]
        saved = results.load(self.folder)[0]
        with core.core_call():
            t, where, value = saved.hottest(extreme["field"])
        self.assertEqual((extreme["t"], extreme["along"], extreme["value"]), (t, where, value))
        self.assertEqual(extreme["along_means"]["key"], "result.along")
        self.assertEqual(opened["messages_time"]["key"], "result.no_message_time")
        self.assertTrue(all(m["t_s"] is None for m in opened["messages"]))

    def test_series_times_profile_unit_labels(self):
        c = self.client
        name = "model.temperature@Body 1"
        series = c.call("result.series", folder=self.folder, signals=[name], max_points=10)["series"][0]
        saved = results.load(self.folder)[0]
        values = saved.data[name]
        self.assertEqual(series["max_at_s"], saved.t[values.index(max(values))])
        self.assertEqual(series["min_at_s"], saved.t[values.index(min(values))])
        self.assertIsNone(series["noise"])
        fields = c.call("result.fields", folder=self.folder)["fields"]
        profile = next(f["name"] for f in fields if f.get("on") == "profile")
        self.assertEqual(c.call("result.profile", folder=self.folder, signal=profile, max_steps=3)["unit"], "K")
        listed = {s["name"]: s for s in c.call("result.signals", folder=self.folder)["signals"]}
        temperature = listed[name]
        help_text = c.call("catalog.goal_quantities")
        # the quantity's short name and the body, by key (batch 5, item 7)
        self.assertEqual(temperature["label"]["key"], "signal.label")
        self.assertEqual(temperature["label"]["args"], {"quantity": "temperature", "quantity_id": "temperature", "body": "Body 1"})
        self.assertEqual(temperature["label_parts"]["quantity"]["name_source"], "id")
        self.assertIn("text", temperature["label_signal"])
        load = listed["load_heat_load_Body_1.out"]
        self.assertEqual((load["load"], load["unit"], load["quantity"]), ("heat_load", "W", "heat_source"))
        self.assertEqual(load["label"]["args"]["body"], "Body 1")
        self.assertTrue(help_text)

    def test_integrity_hashes_and_today_pairs(self):
        got = self.client.call("result.integrity", folder=self.folder)
        for label, path in (("run.json", os.path.join(self.folder, "saved", "run.json")),
                            ("study.json", os.path.join(self.folder, "study.json"))):
            with open(path, "rb") as handle:
                self.assertEqual(got["sha256"][label]["sha256"], hashlib.sha256(handle.read()).hexdigest())
        self.assertEqual(got["today_pairs"], [], "today's library reads this run as it was saved")
        # a saved row changed by hand: the pair names both, as g4runfile._today compares them
        import g4runfile
        record = g4runfile.read_record(os.path.join(self.folder, "saved"))
        materials = copy.deepcopy(record["materials"])
        body, entry = next(iter(materials["bodies"].items()))
        row = next(r for r in entry["rows"] if r.get("how") == g4runfile.READ_BY_A_METHOD
                   and r.get("value") is not None)
        was = row["value"]
        row["value"] = was * 2.0
        with core.core_call():
            pairs = results.today_pairs(materials)
            said = g4runfile._today(materials)
        self.assertEqual(len(pairs), len(said))
        pair = next(p for p in pairs if p["property"] == row["property"])
        self.assertEqual(pair["body"], body)
        self.assertEqual(pair["saved"]["value"], was * 2.0)
        self.assertEqual(pair["today"]["value"], was)

    def test_engine_call_files_are_confined(self):
        copy_of = support.fresh_dir("batch4_calls", "run")
        shutil.rmtree(copy_of)
        shutil.copytree(self.folder, copy_of)
        call = os.path.join(copy_of, "work", "fem_abc")
        os.makedirs(call)
        with open(os.path.join(call, "request.json"), "w", encoding="utf-8") as handle:
            json.dump({"engine": "calculix", "request": {"usage": "per_step"}}, handle)
        with open(os.path.join(call, "solver.log"), "w", encoding="utf-8") as handle:
            handle.write("x" * 5000)
        with open(os.path.join(call, "mesh.vtkhdf"), "wb") as handle:
            handle.write(b"\x00\x01")
        c = self.client
        calls = c.call("result.engine_calls", folder=copy_of)["calls"]
        self.assertEqual(len(calls), 1)
        self.assertEqual((calls[0]["engine"], calls[0]["usage"]), ("calculix", "per_step"))
        self.assertEqual(sorted(f["file"] for f in calls[0]["text_files"]), ["request.json", "solver.log"])
        read = c.call("result.engine_call_file", folder=copy_of, call="fem_abc", file="solver.log",
                      max_bytes=100)
        self.assertEqual((read["bytes"], read["returned"], read["truncated"]), (5000, 100, True))
        self.assertEqual(c.call("result.engine_call_file", folder=copy_of, call=call,
                                file="request.json")["truncated"], False)
        for bad in (dict(call="fem_abc", file="../../study.json"), dict(call="fem_abc", file="mesh.vtkhdf"),
                    dict(call=support.CORE, file="g4study.py"), dict(call="..", file="study.json")):
            refused = c.raw("result.engine_call_file", folder=copy_of, **bad)
            self.assertIn(refused["error"]["data"]["code"], ("outside_run", "not_text"), bad)


class Compare(unittest.TestCase):
    def test_two_runs_differences_both_ways(self):
        client = support.Client()
        test_runs.simplest(client)
        one, _s = run(client)
        client.call("flow.answer", card="B1.type", value="map")
        client.call("model.resolve")
        client.call("flow.answer", card="C2.vary",
                    value=[{"target": "loads.heat_load", "kind": "list", "values": [50.0, 100.0]}])
        two, _s = run(client)
        got = client.call("result.compare", a=one["folder"], b=two["folder"])
        paths = {r["path"]: r for r in got["rows"]}
        self.assertEqual((paths["study.type"]["a"], paths["study.type"]["b"]), ("transient", "map"))
        self.assertEqual(paths["study.type"]["section"], "study")
        self.assertEqual(paths["vary"]["section"], "vary")
        import g4runfile
        with open(os.path.join(one["folder"], "study.json"), encoding="utf-8") as h:
            a = json.load(h)
        with open(os.path.join(two["folder"], "study.json"), encoding="utf-8") as h:
            b = json.load(h)
        self.assertEqual(len(got["rows"]), len(g4runfile.study_differences(a, b)))
        self.assertEqual(client.call("result.compare", a=one["folder"], b=one["folder"])["rows"], [])
        self.assertIsNotNone(got["assignments"]["b"])


class Counts(unittest.TestCase):
    """runs_total, model.executor_runs and the worker's own count agree for
    every study type this service can run here (exact), or the count stays
    within the bound (at most)."""

    def test_every_type(self):
        root = support.fresh_dir("batch4_counts")
        client = support.Client()
        test_runs.simplest(client)
        client.call("model.resolve")
        base = os.path.join(root, "base.study.json")
        client.call("study.save", path=base)
        with open(base, encoding="utf-8") as handle:
            data = json.load(handle)
        # a baseline for regression, written by the core's own writer from a saved run
        first, _s = run(client, root)
        import g4studytypes
        baseline = os.path.join(root, "baseline.json")
        measured = os.path.join(root, "measured.csv")
        with open(measured, "w", encoding="utf-8") as handle:
            handle.write("time,temperature\n0,293.15\n1800,330\n3600,360\n")
        with core.core_call():
            g4studytypes._write_baseline(baseline, results.load(first["folder"])[0])
        rng = {"target": "loads.heat_load", "kind": "range", "low": 50.0, "high": 100.0, "steps": 2}
        free = {"target": "loads.heat_load", "kind": "free", "low": 50.0, "high": 150.0}
        cases = {
            "transient": ([], {}), "steady_state": ([], {}), "event": ([], {}), "lifetime": ([], {}),
            "map": ([{"target": "loads.heat_load", "kind": "list", "values": [50.0, 100.0]}], {}),
            "sensitivity": ([rng], {}), "compare": ([rng], {}), "bound": ([rng], {}),
            "uncertainty": ([{"target": "loads.heat_load", "kind": "normal", "mean": 100.0, "sd": 5.0}],
                            {"samples": 3}),
            "screen": ([], {}),
            "converge": ([{"target": "schedule.dt", "kind": "list", "values": [240.0, 120.0, 60.0]}],
                         {"check_restart": True}),
            "regression": ([], {"have": [{"kind": "baseline", "path": baseline}]}),
            "design_point": ([free], {}),
            "optimise": ([dict(rng, high=150.0, steps=3)], {"samples": 20}),
            "calibrate": ([free], {"have": [{"kind": "measurement", "quantity": "temperature",
                                             "where": "Body 1", "path": measured}]}),
        }
        seen = {}
        for kind, (vary, extra) in cases.items():
            d = copy.deepcopy(data)
            d["study"]["type"] = kind
            d["vary"] = vary
            if "samples" in extra:
                d["study"]["samples"] = extra["samples"]
            if extra.get("check_restart"):
                d["schedule"]["check_restart"] = True
            if "have" in extra:
                d["have"] = extra["have"]
            path = os.path.join(root, f"{kind}.study.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(d, handle, indent=1)
            client.call("study.open", path=path)
            expected = client.call("model.executor_runs")
            contract = client.call("model.contract")
            started, state = run(client, root)
            seen[kind] = (expected["total"], expected["total_is"], state["state"], state["runs_done"])
            with self.subTest(kind=kind):
                self.assertNotEqual(state["state"], "interrupted")
                self.assertEqual(started["runs_total"], expected["total"])
                self.assertEqual(state["runs_total"], expected["total"])
                self.assertEqual(contract["cost"]["runs_executor"], expected["total"])
                if state["state"] == "done":
                    if expected["total_is"] == "exact":
                        self.assertEqual(state["runs_done"], expected["total"])
                    else:
                        self.assertLessEqual(state["runs_done"], expected["total"])
                if kind == "converge":
                    lines = [x["text"] for x in client.call("run.log", folder=started["folder"])["lines"]]
                    self.assertEqual(sum(1 for t in lines if t.startswith("a model run outside a trial")), 2)
                if kind == "uncertainty" and state["state"] == "done":
                    level = client.call("result.open", folder=started["folder"])["study_result"]
                    sampling = level["sampling"]
                    with open(os.path.join(started["folder"], "study_result.json"), encoding="utf-8") as h:
                        answer = json.load(h)["answer"]
                    self.assertEqual([g["valid"] for g in sampling["goals"]],
                                     [g["valid"] for g in answer["goals"]])
                    self.assertTrue(all(g["few_for_tails"] for g in sampling["goals"]))
                    self.assertEqual(sampling["threshold"]["tails"], 100)
                    self.assertEqual(sampling["not_computed"]["key"], "result.no_standard_error")
        print("\nrun counts:", json.dumps(seen))
        done = [k for k, v in seen.items() if v[2] == "done"]
        self.assertGreaterEqual(len(done), 12, seen)


class Machine(unittest.TestCase):
    def test_engines_keep_their_entries_and_check_only_native(self):
        client = support.Client()
        engines = client.call("machine.engines")["engines"]
        for entry in engines:
            for key in ("id", "label", "modes", "needs", "check"):          # as before
                self.assertIn(key, entry)
            for key in ("found", "version", "version_note", "uses", "check_here"):   # added
                self.assertIn(key, entry)
        geant4 = next(e for e in engines if e["id"] == "geant4")
        self.assertIn(geant4["found"], (True, False))
        self.assertEqual(client.raw("machine.check", engine="nothing")["result"]["checked"], False)
        client.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "godiva_study.json"))
        mark = len(core.PROBES)
        got = client.call("machine.check", engine="openmc")
        self.assertFalse(got["checked"])
        self.assertEqual(got["runs_where"], "wsl")
        self.assertEqual(got["why"]["key"], "machine.not_checked_container")
        self.assertFalse([p for p in core.probes_since(mark) if p["allowed"]], "nothing was started")
        self.assertEqual(core.SETTINGS["fence_mode"], "all")

    def test_native_check(self):
        import test_engine_native
        if test_engine_native.measurement_run_live():
            self.skipTest("a measurement run (run_krusty_free_run) is live")
        client = support.Client()
        client.call("study.open_copy", path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
        got = client.call("machine.check", engine="fem")
        self.assertTrue(got["checked"])
        self.assertEqual(got["runs_where"], "native")
        self.assertIn(got["usable"], (True, False))
        self.assertEqual(got["said"]["source"], "core")
        self.assertEqual(core.SETTINGS["fence_mode"], "all", "the fence is back as it was")
        self.assertFalse([p for p in got["starts"] if "wsl" in p["argv"][0].lower()
                          or "docker" in p["argv"][0].lower()])
        fem = next(e for e in client.call("machine.engines")["engines"] if e["id"] == "fem")
        # the check's answer is kept apart from what the file lookups found
        self.assertEqual(fem["check_here"]["last"]["usable"], got["usable"])
        self.assertEqual(fem["found"], fem["here"]["state"] == "found")


class Synthetic(unittest.TestCase):
    """The pieces that read signals, on a hand-made record."""

    def setUp(self):
        support.Client()          # the core on the path

    def test_place_of_a_reduction_and_noise(self):
        base = "reduce_temperature_max_Fuel"
        saved = types.SimpleNamespace(
            t=[0.0, 10.0, 20.0],
            data={f"{base}.out": [1.0, 3.0, 2.0], f"{base}.at_x": [0.0, 0.1, 0.2],
                  f"{base}.at_y": [0.0, 0.0, 0.0], f"{base}.at_z": [0.5, 0.6, 0.7],
                  f"{base}.ties": [1.0, 2.0, 1.0]},
            noise={("temperature", "Fuel"): 0.25})
        place = results._place_at(saved, f"{base}.out", 15.0)
        self.assertEqual((place["at_m"], place["ties"], place["t"]), ([0.1, 0.0, 0.6], 2, 10.0))
        self.assertIsNone(results._place_at(saved, "model.temperature@Fuel", 10.0))
        self.assertEqual(results._noise(saved, "temperature", "Fuel")["sd"], 0.25)
        self.assertIsNone(results._noise(saved, "temperature", "Clad"))

    def test_sampling_withheld(self):
        got = results.sampling({"status": "incomplete", "requested": 10, "goals": [
            {"goal": "g1", "quantity": "temperature", "requested": 10, "valid": 4, "invalid": [1],
             "status": "incomplete", "statistics": None}]})
        goal = got["goals"][0]
        self.assertTrue(goal["withheld"])
        self.assertTrue(goal["few_for_tails"])
        self.assertEqual(goal["invalid"], 1)


if __name__ == "__main__":
    unittest.main()
