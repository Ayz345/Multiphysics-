"""The machine screen keeps three things apart - found on
this computer by file lookups, this study's connection, and a check the person pressed - and offers a connection's
machine keys without filling them in. Nothing here starts a program: the WSL check runs against a stand-in for
the starts it would make."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import support

from mpservice import core, machinefind


def empty_machine(test):
    """A computer with nothing on it, as the lookups see it."""
    folder = tempfile.mkdtemp(prefix="machine_empty_", dir=support.TMP)
    test.addCleanup(shutil.rmtree, folder, True)
    for target, value in (("engines_python", lambda: None), ("solvers_folder", lambda: folder),
                          ("_site_dirs", lambda python: [])):
        p = mock.patch.object(machinefind, target, value)
        p.start()
        test.addCleanup(p.stop)
    p = mock.patch.object(machinefind.shutil, "which", lambda *a, **k: None)
    p.start()
    test.addCleanup(p.stop)
    core.boot()
    import g4build
    p = mock.patch.object(g4build, "find_geant4_cmake_dir", lambda *a, **k: None)
    p.start()
    test.addCleanup(p.stop)
    return folder


def with_solver_here(test):
    """A computer with a CalculiX program file in the solvers folder (never run: an empty file)."""
    folder = empty_machine(test)
    os.makedirs(os.path.join(folder, "calculix"))
    ccx = os.path.join(folder, "calculix", "ccx_static.exe")
    open(ccx, "wb").close()
    return ccx


def add_use(c, engine, usage, produces, params):
    import g4study
    session = c.service.session
    use = g4study.EngineUse(engine=engine, usage=usage, produces=produces, params=params)
    session.study.engine_uses.append(use)
    session.study.name_engines()
    session.changed()
    return use


def engine(listing, id_):
    return next(e for e in listing["engines"] if e["id"] == id_)


def saved(c, name):
    path = os.path.join(support.TMP, name)
    c.call("study.save", path=path)
    with open(path, encoding="utf-8") as f:
        return path, json.load(f)


class Found(unittest.TestCase):
    """(a): file lookups only, and listing starts nothing."""

    def test_a_computer_with_nothing_found(self):
        empty_machine(self)
        c = support.Client()
        c.call("study.new")
        mark = len(core.PROBES)
        listing = c.call("machine.engines")
        self.assertEqual(core.probes_since(mark), [])
        for e in listing["engines"]:
            here = e["here"]
            self.assertEqual(here["items"], [], e["id"])
            # an engine with no Windows build here is said to run in WSL, not checked; every other is not found
            self.assertIn(here["state"], ("not_found", "elsewhere", "not_looked_up"), e["id"])
            self.assertEqual(e["found_state"], here["state"])
            self.assertFalse(e["found"])
            self.assertNotEqual(here["state"], "found")
        self.assertEqual(engine(listing, "fem")["here"]["state"], "not_found")
        self.assertEqual(engine(listing, "openmc")["here"]["words"]["key"], "machine.find.elsewhere")

    def test_a_program_in_the_solvers_folder_is_found_and_not_said_to_work(self):
        ccx = with_solver_here(self)
        c = support.Client()
        c.call("study.new")
        fem = engine(c.call("machine.engines"), "fem")
        programs = [i for i in fem["here"]["items"] if i["what"] == "program"]
        self.assertEqual([os.path.normcase(p["path"]) for p in programs], [os.path.normcase(ccx)])
        self.assertEqual(programs[0]["from"], "tools_solvers")
        self.assertIsNone(programs[0]["version"])
        # the bridge also needs h5py in its Python (a mesh on its wire), and no Python here has it
        self.assertEqual(fem["here"]["state"], "partly")
        self.assertEqual(fem["here"]["missing"], [{"what": "package", "name": "h5py"}])
        self.assertFalse(fem["found"])


class Connection(unittest.TestCase):
    """(b): the study's connection, apart from the machine."""

    def test_no_study_use_is_not_a_fault_of_the_machine(self):
        c = support.Client()
        c.call("study.new")
        for e in c.call("machine.engines")["engines"]:
            self.assertEqual(e["connection"]["state"], "not_used", e["id"])
            self.assertEqual(e["connection"]["words"]["key"], "machine.conn.not_used")
            self.assertNotIn(e["found_state"], ("unusable", "not_checked"))

    def test_a_missing_key_is_said_in_the_cores_words_and_starts_nothing(self):
        with_solver_here(self)
        c = support.Client()
        c.call("study.new")
        add_use(c, "fem", "per_step", ["stress_vm"], {})
        mark = len(core.PROBES)
        conn = engine(c.call("machine.engines"), "fem")["connection"]
        self.assertEqual(core.probes_since(mark), [])
        self.assertEqual(conn["state"], "missing")
        use = conn["uses"][0]
        self.assertEqual(use["missing"], ["case", "outputs"])
        self.assertEqual(use["said"]["source"], "core")
        self.assertEqual(use["said"]["text"], "calculix connection is missing case")


class Offers(unittest.TestCase):
    """Proposed, never filled in; the study changes only on accepting."""

    def test_an_offer_accepted_changes_only_that_key(self):
        ccx = with_solver_here(self)
        c = support.Client()
        c.call("study.new")
        add_use(c, "fem", "per_step", ["stress_vm"], {})
        _p, before = saved(c, "offer_before.json")
        offers = engine(c.call("machine.engines"), "fem")["connection"]["uses"][0]["offers"]
        self.assertEqual([(o["field"], os.path.normcase(o["value"]), o["from"]) for o in offers],
                         [("executable", os.path.normcase(ccx), "tools_solvers")])
        _p, still = saved(c, "offer_listed.json")
        self.assertEqual(still["engines"], before["engines"])       # listing it filled nothing
        listing = c.call("machine.accept_offer", offer=offers[0]["id"])
        _p, after = saved(c, "offer_after.json")
        self.assertEqual(os.path.normcase(after["engines"][0]["params"]["executable"]), os.path.normcase(ccx))
        self.assertEqual({k: v for k, v in after["engines"][0]["params"].items() if k != "executable"},
                         before["engines"][0]["params"])
        self.assertEqual(engine(listing, "fem")["connection"]["uses"][0]["offers"], [])

    def test_an_offer_declined_leaves_the_study_as_it_was(self):
        with_solver_here(self)
        c = support.Client()
        c.call("study.new")
        add_use(c, "fem", "per_step", ["stress_vm"], {})
        _p, before = saved(c, "decline_before.json")
        self.assertTrue(engine(c.call("machine.engines"), "fem")["connection"]["uses"][0]["offers"])
        _p, after = saved(c, "decline_after.json")      # declining asks the service nothing
        self.assertEqual(after["engines"], before["engines"])

    def test_a_saved_study_with_a_dead_path_is_told_and_not_switched(self):
        ccx = with_solver_here(self)
        dead = os.path.join(support.TMP, "nowhere", "ccx.exe")
        c = support.Client()
        c.call("study.new")
        add_use(c, "fem", "per_step", ["stress_vm"], {"executable": dead})
        path, _s = saved(c, "dead_path.json")
        c.call("study.new")
        c.call("study.open", path=path)
        use = engine(c.call("machine.engines"), "fem")["connection"]["uses"][0]
        self.assertEqual([(d["field"], d["path"]) for d in use["dead"]], [("executable", dead)])
        self.assertEqual([(o["field"], os.path.normcase(o["value"])) for o in use["offers"]],
                         [("executable", os.path.normcase(ccx))])
        _p, reopened = saved(c, "dead_path_after.json")
        self.assertEqual(reopened["engines"][0]["params"]["executable"], dead)

    def test_an_offer_that_no_longer_stands_is_refused(self):
        c = support.Client()
        c.call("study.new")
        reply = c.raw("machine.accept_offer", offer="engine:fem:per_step:executable")
        self.assertEqual(reply["error"]["data"]["code"], "refused")


class WslCheck(unittest.TestCase):
    """WSL is started only by the check the person pressed, in one bounded sequence, never shut down.
    Every start here goes to a stand-in: nothing is run."""

    PARAMS = {"runtime": "wsl", "executable": "/opt/conda/envs/omc/bin/openmc",
              "cross_sections": "/opt/nucdata/hdf5/cross_sections.xml", "model": "/opt/case/model.xml",
              "regions": {"Body": {"material_id": 1}}, "source_rate": 1.0}

    def setUp(self):
        self.calls = []

        def fake(argv, *a, **k):
            self.calls.append({"argv": [str(x) for x in argv], "timeout": k.get("timeout")})
            if "-l" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="Ubuntu\n".encode("utf-16-le"), stderr=b"")
            if "--version" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="OpenMC version 0.15.2\n", stderr="")
            return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")

        def no_popen(*a, **k):
            raise AssertionError("no process may be started in this test")

        for target, value in ((core, "_real_run"), (subprocess, "run")):
            p = mock.patch.object(target, value, fake)
            p.start()
            self.addCleanup(p.stop)
        for target, value in ((core, "_real_popen"), (subprocess, "Popen")):
            p = mock.patch.object(target, value, no_popen)
            p.start()
            self.addCleanup(p.stop)
        import g4native
        p = mock.patch.object(g4native.shutil, "which", lambda name, *a, **k: "C:/Windows/System32/wsl.exe")
        p.start()
        self.addCleanup(p.stop)
        self.c = support.Client()
        self.c.call("study.new")
        self.use = add_use(self.c, "openmc", "precompute", ["neutron_flux"], dict(self.PARAMS))

    def test_listing_and_the_plain_check_start_nothing(self):
        engine(self.c.call("machine.engines"), "openmc")
        r = self.c.call("machine.check", engine="openmc", use=self.use.id)
        self.assertFalse(r["checked"])
        self.assertEqual(r["runs_where"], "wsl")
        self.assertEqual(self.calls, [])

    def test_the_pressed_check_runs_one_bounded_sequence_and_never_shuts_wsl_down(self):
        r = self.c.call("machine.check", engine="openmc", use=self.use.id, start_wsl=True)
        self.assertTrue(r["checked"])
        self.assertTrue(r["usable"], r)
        self.assertIn("at", r)
        # the program's version, then each file the connection names on the Linux side (model, cross sections)
        self.assertEqual([s["step"] for s in r["steps"]], ["wsl", "version", "file", "file"])
        self.assertEqual([s["path"] for s in r["steps"][2:]], [self.PARAMS["model"], self.PARAMS["cross_sections"]])
        self.assertEqual(r["steps"][1]["said"]["text"], "OpenMC version 0.15.2")
        self.assertEqual(len(self.calls), 4)
        for call in self.calls:
            self.assertEqual(os.path.splitext(os.path.basename(call["argv"][0]))[0].lower(), "wsl")
            self.assertIsNotNone(call["timeout"])
            self.assertFalse({"--shutdown", "--terminate", "-t", "--unregister"} & set(call["argv"][1:]))
        self.assertEqual(self.calls[1]["argv"][-2:], [self.PARAMS["executable"], "--version"])
        self.assertEqual(self.calls[3]["argv"][-3:], ["test", "-e", self.PARAMS["cross_sections"]])

    def test_a_file_that_is_not_there_is_said(self):
        def missing(argv, *a, **k):
            self.calls.append({"argv": [str(x) for x in argv], "timeout": k.get("timeout")})
            if "-l" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="Ubuntu\n".encode("utf-16-le"), stderr=b"")
            if "--version" in argv:
                return subprocess.CompletedProcess(argv, 0, stdout="OpenMC version 0.15.2\n", stderr="")
            return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"")
        with mock.patch.object(core, "_real_run", missing), mock.patch.object(subprocess, "run", missing):
            r = self.c.call("machine.check", engine="openmc", use=self.use.id, start_wsl=True)
        self.assertFalse(r["usable"])
        self.assertEqual([s["ok"] for s in r["steps"]], [True, True, False, False])
        self.assertEqual(r["said"]["key"], "machine.wsl.not_ready")

    def test_the_fence_lets_only_wsl_through_while_the_check_runs(self):
        with core.allow_starts(lambda argv: argv[:1] == ["wsl"], "test"):
            self.assertEqual(core._decide(["wsl", "-l", "-q"]), (True, "test"))
            self.assertFalse(core._decide(["ccx", "case"])[0] and core.fence_mode() == "all")
        self.assertEqual(core._ALLOWED, [])
        self.assertFalse(core._decide(["wsl", "-l", "-q"])[0])


if __name__ == "__main__":
    unittest.main()
