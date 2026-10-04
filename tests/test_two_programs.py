"""
Neither program drags the other in.

    python tests/test_two_programs.py

Track S split one window into two programs: Multiphysics (multiphysics.py) and
Radiation Tools (app.py, the Geant4 project builder and the NAA workspace).
They share a short, named list of modules - the theme, the dialogs, the window
shell, and the Geant4 geometry helpers both edit bodies with - and nothing
else. Each program's module is imported in a fresh Python and the project
modules it loaded are read back from sys.modules.

The rule is about what is imported AT MODULE LEVEL, on purpose. Multiphysics
still reaches g4build lazily, as an engine: g4engine imports it inside the
Geant4 adapter (g4engine.py, the find_geant4 check) and g4field and g4live
build the generated project with it. That is Geant4 being one engine of the
system, and it must stay; do not tighten this test into forbidding it.

A planted module that imports a forbidden one is reported, so the reader is
known to see what it is asked to see.
"""

import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PROJECT = {os.path.splitext(os.path.basename(p))[0]
           for p in glob.glob(os.path.join(ROOT, "*.py"))}

# Both programs may import these.
SHARED = {"theme", "g4dialogs", "g4shell", "g4gen", "g4placement", "g4preview"}

# Radiation Tools' own: the window, the Geant4 builder's runner, and NAA.
# Radiation Tools' side is checked against this written list; Multiphysics'
# side against it AND what Radiation Tools is measured to load (below).
RADIATION = {"app", "g4build", "g4activation", "g4spectrum", "g4sweep",
             "g4hpge", "g4nuclide"}


def loaded(modules, extra_path=None, started=None):
    """The project modules a fresh Python holds after importing `modules` -
    and, with `started` = (module, class), after that program's start-up check
    has run and its window has been built, withdrawn, as run() does it."""
    start = ""
    if started:
        module, cls = started
        start = (
            "import g4shell\n"
            f"program = getattr(sys.modules[{module!r}], {cls!r})\n"
            "g4shell.check_module_versions(catalogue=program.CHECKS_CATALOGUE)\n"
            "window = program()\n"
            "window.withdraw()\n"
            "window.update_idletasks()\n")
    code = (
        "import json, sys\n"
        f"sys.path[:0] = {json.dumps([p for p in (extra_path, ROOT) if p])}\n"
        f"for name in {json.dumps(modules)}:\n"
        "    __import__(name)\n"
        + start +
        "print(json.dumps(sorted(sys.modules)))\n")
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT,
                          capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return set(json.loads(done.stdout.strip().splitlines()[-1])) & (PROJECT | {"planted"})


_own = {}


def radiation_tools_own(started=False, extra=(), extra_path=None):
    """What Radiation Tools loads that is not shared - measured, not written:
    a module only Radiation Tools imports, added after RADIATION was written,
    is in this set and in no list (track S, review 1, S6)."""
    key = (started, tuple(extra), extra_path)
    if key not in _own:
        _own[key] = loaded(["app", *extra], extra_path=extra_path,
                           started=("app", "App") if started else None) - SHARED
    return _own[key]


class MultiphysicsLeavesRadiationToolsOut(unittest.TestCase):

    def test_none_of_radiation_tools_is_imported(self):
        own = radiation_tools_own() | RADIATION
        self.assertEqual(sorted(loaded(["multiphysics"]) & own), [])

    def test_the_shared_list_is_what_it_shares(self):
        got = loaded(["multiphysics"])
        self.assertLessEqual({"theme", "g4dialogs", "g4shell"}, got)


class RadiationToolsLeavesTheSystemOut(unittest.TestCase):

    def test_only_its_own_and_the_shared_list(self):
        got = loaded(["app"])
        self.assertEqual(sorted(got - RADIATION - SHARED), [],
                         "Radiation Tools imported a module that is neither its "
                         "own nor on the shared list")
        self.assertNotIn("multiphysics", got)


class NeitherStartsTheOther(unittest.TestCase):
    """Module level was the first rule; started is the one a person meets: the
    start-up check run and the window built. Geant4's g4build still loads in
    Multiphysics when a study uses the engine - on use, not on start."""

    def test_multiphysics_started_holds_none_of_radiation_tools(self):
        # Review 1, S6: against what Radiation Tools is measured to load, as
        # well as the written list (old: got & RADIATION).
        own = radiation_tools_own(started=True) | RADIATION
        got = loaded(["multiphysics"], started=("multiphysics", "MultiphysicsApp"))
        self.assertEqual(sorted(got & own), [])

    def test_radiation_tools_started_holds_only_its_own_and_the_shared_list(self):
        got = loaded(["app"], started=("app", "App"))
        self.assertEqual(sorted(got - RADIATION - SHARED), [],
                         "Radiation Tools loaded, on starting, a module that is "
                         "neither its own nor on the shared list")


class TheReaderSeesWhatIsPlanted(unittest.TestCase):

    def plant(self, body):
        folder = tempfile.mkdtemp(prefix="track_s_planted_")
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        with open(os.path.join(folder, "planted.py"), "w", encoding="utf-8") as fh:
            fh.write(body)
        return folder

    def test_a_planted_radiation_import_is_reported_for_multiphysics(self):
        folder = self.plant("import g4spectrum\n")
        got = loaded(["multiphysics", "planted"], extra_path=folder)
        self.assertEqual(sorted(got & RADIATION), ["g4spectrum"])

    def test_a_module_only_radiation_tools_loads_is_reported_for_multiphysics(self):
        """Review 1, S6: a module the written list does not name, loaded by
        Radiation Tools (planted beside app) and by Multiphysics too."""
        folder = self.plant("import json\n")
        self.assertNotIn("planted", RADIATION, "the written list alone misses it")
        own = radiation_tools_own(started=True, extra=("planted",),
                                  extra_path=folder) | RADIATION
        self.assertIn("planted", own)
        got = loaded(["multiphysics", "planted"], extra_path=folder,
                     started=("multiphysics", "MultiphysicsApp"))
        self.assertEqual(sorted(got & own), ["planted"])

    def test_a_planted_system_import_is_reported_for_radiation_tools(self):
        folder = self.plant("import g4interview\n")
        got = loaded(["app", "planted"], extra_path=folder)
        self.assertIn("g4interview", got - RADIATION - SHARED)


class StartUpNamesItsOwnProgram(unittest.TestCase):
    """Track S, review 1, S5. g4shell.run's stale-module and crash dialogs
    said "app.py" in Multiphysics too, and the launcher's import error named
    g4build.py, which Multiphysics does not load at start."""

    def setUp(self):
        from unittest.mock import patch
        self.patch = patch
        self.said = []
        p = patch("tkinter.messagebox.showerror",
                  side_effect=lambda *a, **k: self.said.append(a))
        p.start()
        self.addCleanup(p.stop)
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)

    def test_the_stale_module_dialog_names_the_program_it_is_in(self):
        import app
        import g4shell
        import multiphysics
        for program, own, other in ((multiphysics.MultiphysicsApp, "multiphysics.py", "app.py"),
                                    (app.App, "app.py", "multiphysics.py")):
            with self.subTest(program=own):
                self.said.clear()
                with self.patch.object(g4shell, "check_module_versions",
                                       return_value=["g4x.py is out of date"]):
                    g4shell.run(program)
                text = self.said[0][1]
                self.assertIn(f"older than {own} expects", text)
                self.assertIn(f"same folder as {own},", text)
                self.assertNotIn(other, text)

    def test_the_crash_dialog_names_the_program_it_is_in(self):
        import tkinter as tk
        import g4shell
        import multiphysics
        from unittest.mock import mock_open

        def crash_then_close(window, n=0):
            window.report_callback_exception(ValueError, ValueError("planted"), None)
            window.destroy()

        with self.patch.object(g4shell, "check_module_versions", return_value=[]), \
                self.patch.object(tk.Wm, "deiconify", lambda self: None), \
                self.patch.object(tk.Misc, "mainloop", crash_then_close), \
                self.patch.object(g4shell, "open", mock_open(), create=True):
            g4shell.run(multiphysics.MultiphysicsApp)
        title, text = self.said[-1][:2]
        self.assertEqual(title, "Something went wrong")
        self.assertIn("error_log.txt next to multiphysics.py.", text)

    def test_the_launchers_import_error_names_no_file_the_program_does_not_load(self):
        import launcher
        with self.patch.object(launcher, "_report") as report:
            self.assertEqual(launcher.launch("no_such_program_planted", "Multiphysics"), 1)
        text = report.call_args[0][0]
        self.assertIn("no_such_program_planted.py and the g4*.py files that come with it", text)
        self.assertNotIn("g4build.py", text)


class TheEngineStillImportsWithoutNumPy(unittest.TestCase):

    def test_g4engine_g4blocks_and_g4system(self):
        code = ("import sys\n"
                "sys.modules['numpy'] = None\n"
                f"sys.path.insert(0, {ROOT!r})\n"
                "import g4engine, g4blocks, g4system\n"
                "print('imported')\n")
        done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT,
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "imported")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if outcome.wasSuccessful():
        print("\nNEITHER PROGRAM DRAGS THE OTHER IN")
    sys.exit(0 if outcome.wasSuccessful() else 1)
