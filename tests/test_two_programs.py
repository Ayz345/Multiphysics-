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


class MultiphysicsLeavesRadiationToolsOut(unittest.TestCase):

    def test_none_of_radiation_tools_is_imported(self):
        self.assertEqual(sorted(loaded(["multiphysics"]) & RADIATION), [])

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
        got = loaded(["multiphysics"], started=("multiphysics", "MultiphysicsApp"))
        self.assertEqual(sorted(got & RADIATION), [])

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

    def test_a_planted_system_import_is_reported_for_radiation_tools(self):
        folder = self.plant("import g4interview\n")
        got = loaded(["app", "planted"], extra_path=folder)
        self.assertIn("g4interview", got - RADIATION - SHARED)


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
