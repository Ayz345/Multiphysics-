"""gmsh.initialize and this process's PATH (core finding F-4, R-163).

On Windows gmsh.initialize replaces the process's own PATH by a string cut to
its first 259 characters, at its first call and again at every later one, and
leaves os.environ as it was. A child started without env= is born with the cut
PATH and a bare program name is looked for in it. `g4cad.start_gmsh` is the one
place the app starts gmsh, and it puts os.environ's current PATH back.
"""

import ast
import ctypes
import glob
import os
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import g4cad                                               # noqa: E402
import g4volmesh                                           # noqa: E402

try:
    import gmsh
except ImportError:
    gmsh = None

WINDOWS = os.name == "nt"
WALL = os.path.join(ROOT, "examples", "engines", "wall.step")


def process_path():
    """This process's own PATH, the one a child inherits - not os.environ's."""
    if not WINDOWS:
        return os.environ.get("PATH")
    get = ctypes.windll.kernel32.GetEnvironmentVariableW
    get.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    buffer = ctypes.create_unicode_buffer(65536)
    return buffer[:get("PATH", buffer, 65536)]


def long_path():
    """os.environ's PATH, lengthened past 259 characters."""
    return os.pathsep.join([os.environ["PATH"], *("C:\\core_f_%03d" % n for n in range(60))])


class StartsInOnePlace(unittest.TestCase):

    def calls(self):
        """(file, function, line) of every initialize and every start_gmsh call in the app's own modules."""
        initialize, through = [], []
        for path in sorted(glob.glob(os.path.join(ROOT, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            name = os.path.basename(path)

            def walk(node, where):
                for child in ast.iter_child_nodes(node):
                    inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else where
                    if isinstance(child, ast.Attribute) and child.attr == "initialize" \
                            and isinstance(child.value, ast.Name) and child.value.id == "gmsh":
                        initialize.append((name, inner, child.lineno))
                    if isinstance(child, ast.ImportFrom) and child.module == "gmsh" \
                            and any(a.name == "initialize" for a in child.names):
                        initialize.append((name, inner, child.lineno))
                    if isinstance(child, ast.Call):
                        called = child.func
                        called = called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")
                        if called == "start_gmsh":
                            through.append((name, inner, child.lineno))
                    walk(child, inner)

            walk(tree, "<module>")
        return initialize, through

    def test_no_initialize_stands_outside_the_helper(self):
        initialize, through = self.calls()
        self.assertEqual([(name, where) for name, where, _line in initialize], [("g4cad.py", "start_gmsh")])
        self.assertEqual(sorted({(name, where) for name, where, _line in through}), [
            ("g4cad.py", "describe"), ("g4cad.py", "describe_all"), ("g4cad.py", "describe_boolean"),
            ("g4cad.py", "describe_edges"), ("g4cad.py", "describe_placed"), ("g4cad.py", "describe_profile"),
            ("g4cad.py", "meeting_names"), ("g4cad.py", "surface"),
            ("g4volmesh.py", "_mesh_placed"), ("g4volmesh.py", "mesh"), ("g4volmesh.py", "mesh_together"),
            ("g4volmesh.py", "meshed_family"), ("g4volmesh.py", "touching"), ("g4volmesh.py", "what_they_share")])
        self.assertEqual(len(through), 14)


class FakeGmsh:
    """initialize as gmsh's does it: the process PATH cut behind os.environ's back, then an error if told."""

    def __init__(self, fails=False):
        self.fails = fails
        self.started = 0

    def initialize(self):
        self.started += 1
        if WINDOWS:
            put = ctypes.windll.kernel32.SetEnvironmentVariableW
            put.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
            put("PATH", "C:\\cut")
        if self.fails:
            raise RuntimeError("gmsh did not start")


class ThePathIsPutBack(unittest.TestCase):

    def setUp(self):
        self.kept = os.environ["PATH"]

    def tearDown(self):
        os.environ["PATH"] = self.kept

    def test_the_stand_in_cuts_where_nothing_puts_it_back(self):
        # what the tests below would read without the helper
        FakeGmsh().initialize()
        if WINDOWS:
            self.assertEqual(process_path(), "C:\\cut")
        self.assertEqual(os.environ["PATH"], self.kept)

    def test_it_is_put_back_and_gmsh_was_started(self):
        fake = FakeGmsh()
        g4cad.start_gmsh(fake)
        self.assertEqual(fake.started, 1)
        self.assertEqual(process_path(), self.kept)

    def test_a_path_the_app_set_since_is_the_one_put_back(self):
        g4cad.start_gmsh(FakeGmsh())
        since = long_path()
        os.environ["PATH"] = since
        g4cad.start_gmsh(FakeGmsh())
        self.assertEqual(os.environ["PATH"], since)
        self.assertEqual(process_path(), since)

    def test_put_back_where_gmsh_failed_to_start(self):
        with self.assertRaisesRegex(RuntimeError, "did not start"):
            g4cad.start_gmsh(FakeGmsh(fails=True))
        self.assertEqual(process_path(), self.kept)

    def test_harmless_with_no_path_at_all(self):
        with mock.patch.dict(os.environ, clear=True):
            g4cad.start_gmsh(FakeGmsh())
            self.assertNotIn("PATH", os.environ)


@unittest.skipIf(gmsh is None, "gmsh is not installed")
class TheRealGmsh(unittest.TestCase):

    def setUp(self):
        self.kept = os.environ["PATH"]
        os.environ["PATH"] = long_path()

    def tearDown(self):
        os.environ["PATH"] = self.kept

    def test_its_own_initialize_cuts_it_on_windows(self):
        if not WINDOWS:
            self.skipTest("the cut is Windows'")
        gmsh.initialize()
        gmsh.finalize()
        self.assertNotEqual(process_path(), os.environ["PATH"])
        os.environ["PATH"] = os.environ["PATH"]
        self.assertEqual(process_path(), os.environ["PATH"])

    def test_started_by_the_helper_once_and_again(self):
        for _ in range(2):
            g4cad.start_gmsh(gmsh)
            gmsh.finalize()
            self.assertEqual(process_path(), os.environ["PATH"])

    def test_a_part_read_and_surfaced_and_a_box_meshed_leave_it(self):
        g4cad.describe_all(WALL)
        self.assertEqual(process_path(), os.environ["PATH"])
        bodies, _shared = g4cad.describe_all(WALL)
        g4cad.surface(bodies[0][1], "wall")
        self.assertEqual(process_path(), os.environ["PATH"])
        box = {"name": "Box", "shape": "box", "mother": "World", "unit": "m", "pos_unit": "m",
               "params": {"half_x": 0.005, "half_y": 0.005, "half_z": 0.005}, "pos": {"x": 0, "y": 0, "z": 0}}
        g4volmesh.Body.from_volume(box).mesh(size=0.005)
        self.assertEqual(process_path(), os.environ["PATH"])

    def test_a_child_with_no_env_sees_the_whole_path(self):
        g4cad.start_gmsh(gmsh)
        gmsh.finalize()
        done = subprocess.run([sys.executable, "-I", "-B", "-c", "import os; print(os.environ['PATH'])"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.strip(), os.environ["PATH"].strip())


if __name__ == "__main__":
    unittest.main(verbosity=2)
