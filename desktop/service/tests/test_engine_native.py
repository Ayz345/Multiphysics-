"""One real engine run, native only: the fence lifted to 'native' for this
test alone, a small shipped CalculiX study opened as a copy, run end to end
through the detached worker - and every engine file inside the run folder,
none in the physics core's folder.

Skipped while a measurement run (run_krusty_free_run) is live, and where the
CalculiX executable is not there."""

import os
import subprocess
import time
import unittest

import support

ROOT = os.path.join(support.TMP, "runs_native")
CCX = os.path.join(support.CORE, "tools", "solvers", "calculix", "ccx_static.exe")


def measurement_run_live():
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*run_krusty_free_run*' "
         "-and $_.CommandLine -notlike '*Get-CimInstance*' }).Count"],
        capture_output=True, text=True, timeout=60)
    try:
        return int((done.stdout or "0").strip() or 0) > 0
    except ValueError:
        return True             # cannot tell: treat as live


def listing(folder):
    if not os.path.isdir(folder):
        return None
    return sorted((name, os.stat(os.path.join(folder, name)).st_mtime_ns) for name in os.listdir(folder))


def git_status():
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")      # a status that takes no lock in the core's repository
    done = subprocess.run(["git", "-C", support.CORE, "status", "--short"], capture_output=True,
                          text=True, timeout=120, env=env)
    return done.stdout


class NativeEngine(unittest.TestCase):
    def test_calculix_runs_inside_the_run_folder(self):
        if not os.path.isfile(CCX):
            self.skipTest("no CalculiX executable in the core's tools/solvers")
        if measurement_run_live():
            self.skipTest("a measurement run (run_krusty_free_run) is live")
        watched = {name: os.path.join(support.CORE, *name.split("/"))
                   for name in ("engine_runs", "tests/calculix_validation")}
        before = {name: listing(path) for name, path in watched.items()}
        status_before = git_status()
        git_time = os.stat(os.path.join(support.CORE, ".git")).st_mtime_ns
        os.makedirs(ROOT, exist_ok=True)
        client = support.Client()
        client.call("service.set_settings", fence="native")
        try:
            opened = client.call("study.open_copy",
                                 path=os.path.join(support.CORE, "examples", "engines", "calculix_study.json"))
            self.assertIsNone(opened["path"])
            started = client.call("run.start", root=ROOT)
            folder = started["folder"]
            deadline = time.time() + 300
            while True:
                state = client.call("run.status", folder=folder)
                if state["state"] in ("done", "failed", "cancelled", "interrupted") or time.time() > deadline:
                    break
                time.sleep(0.5)
        finally:
            client.call("service.set_settings", fence="all")
        print("\nnative engine run:", state["state"], state.get("error"), state.get("reasons"))
        self.assertEqual(state["fence_mode"], "native")
        self.assertEqual(state["state"], "done", state.get("reasons") or state.get("error"))
        self.assertEqual(state["workdir_overrides"][0]["was"], "tests/calculix_validation")
        work = os.path.join(folder, "work")
        calls = [n for n in os.listdir(work) if os.path.isdir(os.path.join(work, n))]
        self.assertTrue(calls, "the engine's call folder is in <run>/work")
        opened = client.call("result.open", folder=folder)
        self.assertIsNotNone(opened["goals"][0]["value"])
        extreme = opened["goals"][0]["bodies"][0]["extreme"]
        self.assertEqual(len(extreme["at_m"]), 3, "a max reduction says where it was")
        listed = client.call("result.engine_calls", folder=folder)["calls"]
        self.assertEqual(sorted(c["name"] for c in listed), sorted(calls))
        self.assertEqual(listed[0]["engine"], "calculix")
        texts = {f["file"] for f in listed[0]["text_files"]}
        self.assertIn("request.json", texts)
        read = client.call("result.engine_call_file", folder=folder, call=listed[0]["name"],
                           file="request.json", max_bytes=200)
        self.assertEqual(read["returned"], min(200, read["bytes"]))
        after = {name: listing(path) for name, path in watched.items()}
        self.assertEqual(after, before, "nothing new under engine_runs or the study's own workdir")
        self.assertEqual(git_status(), status_before)
        self.assertEqual(os.stat(os.path.join(support.CORE, ".git")).st_mtime_ns, git_time)


if __name__ == "__main__":
    unittest.main()
