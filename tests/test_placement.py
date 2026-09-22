"""
The bodies a geometry holds, as written and as placed (roadmap stage 6b,
milestone 3a).

A study's geometry lists its volumes once. Editors read that list as written
(`g4placement.described`); everything that meshes, draws or solves reads the
bodies as placed (`g4placement.volumes`). Today the two are one list. They are
kept apart before anything can be repeated, so that when a body can be placed
by a rule no reader has to be found again - and this file reads the source for
any reader that goes around them.

What is not the geometry's volume list is named below, with why: a body's own
cells carry a list called "volumes" too.
"""

import ast
import glob
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import g4placement          # noqa: E402

# A body's own cells - the stack geometry a domain lays over one body - keep
# their cell volumes under the key "volumes". That list is not the study's, and
# these read it. Each must still be found where it is named, so the list
# cannot go stale.
NOT_THE_GEOMETRY = {
    ("g4domain.py", "ChemistryLocal._shares"),
    ("g4domain.py", "SpeciesCells.check"),
    ("g4domain.py", "HeatStack1D.mean_temperature"),
    ("g4domain.py", "CoupledModel.cell_volumes"),
    ("g4elec.py", "JouleSpatial.circuit"),
    ("g4mech.py", "ThermalStressGradient._stress_cells"),
    ("g4mech.py", "ThermalStressGradient._profile"),
    ("g4mech.py", "ThermalStressGradient._publish_fields"),
}


def production_files():
    """Every module the app runs, and the scripts that write its studies.
    examples/engines/dagmc/ is a record of stage 6b's DAGMC measurement, kept
    as it was run, and is not read here."""
    return (sorted(glob.glob(os.path.join(ROOT, "g4*.py")))
            + [os.path.join(ROOT, "app.py")]
            + sorted(glob.glob(os.path.join(ROOT, "scenarios", "*.py")))
            + sorted(glob.glob(os.path.join(ROOT, "examples", "engines", "*.py"))))


def direct_reads(source, filename="<source>"):
    """[(line, enclosing function)] for every read of a "volumes" key that
    does not go through g4placement: `x["volumes"]` loaded, or
    `x.get("volumes", ...)`. Writing the key - `x["volumes"] = ...`,
    `x.setdefault("volumes", [])`, a dict literal - is a writer's, not a read."""
    found, stack = [], []

    class Walk(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef
        visit_ClassDef = visit_FunctionDef

        def visit_Subscript(self, node):
            key = node.slice
            if (isinstance(key, ast.Constant) and key.value == "volumes"
                    and isinstance(node.ctx, ast.Load)):
                found.append((node.lineno, ".".join(stack)))
            self.generic_visit(node)

        def visit_Call(self, node):
            call = node.func
            if (isinstance(call, ast.Attribute) and call.attr == "get"
                    and node.args and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "volumes"):
                found.append((node.lineno, ".".join(stack)))
            self.generic_visit(node)

    Walk().visit(ast.parse(source, filename))
    return found


MUTATORS = {"append", "extend", "insert", "remove", "pop", "clear", "update",
            "setdefault", "sort", "reverse"}


def writes_through_placed(source, filename="<source>"):
    """[(line, enclosing function)] where what `g4placement.volumes` handed
    back is changed: the list itself, or an entry of it through a name bound by
    iterating it or by a dict or list built from it. Today the placed bodies
    are the written ones, so such a write would still land; once the placed
    bodies are built from a rule it would be lost without a word. Code that
    writes into entries reads `described` - of a copy, if it must not touch
    the study's own."""
    def placed(node):
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "g4placement"
                and node.func.attr == "volumes")

    def from_placed(node):
        return any(placed(n) for n in ast.walk(node))

    def base(node):
        while isinstance(node, (ast.Subscript, ast.Attribute)):
            node = node.value
        return node.id if isinstance(node, ast.Name) else None

    found = []
    tree = ast.parse(source, filename)
    for func in [n for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        bound = set()
        for node in ast.walk(func):
            if isinstance(node, (ast.For, ast.comprehension)) and from_placed(node.iter):
                bound |= {n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)}
            if isinstance(node, ast.Assign) and from_placed(node.value):
                bound |= {n.id for t in node.targets for n in ast.walk(t)
                          if isinstance(n, ast.Name)}
        for node in ast.walk(func):
            targets = (node.targets if isinstance(node, (ast.Assign, ast.Delete))
                       else [node.target] if isinstance(node, ast.AugAssign) else [])
            for target in targets:
                if isinstance(target, ast.Subscript) and (
                        placed(target.value) or base(target.value) in bound):
                    found.append((node.lineno, func.name))
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in MUTATORS
                    and (placed(node.func.value) or base(node.func.value) in bound)):
                found.append((node.lineno, func.name))
    return sorted(set(found))


class TheTwoReadings(unittest.TestCase):

    def test_as_written_is_the_list_itself_so_an_edit_is_the_files(self):
        config = {"volumes": [{"name": "A"}]}
        written = g4placement.described(config)
        self.assertIs(written, config["volumes"])
        written.append({"name": "B"})
        self.assertEqual([v["name"] for v in config["volumes"]], ["A", "B"])

    def test_no_list_reads_as_empty_to_both(self):
        for config in ({}, {"volumes": None}, None):
            with self.subTest(config=config):
                self.assertEqual(g4placement.described(config), [])
                self.assertEqual(g4placement.volumes(config), [])

    def test_until_a_body_is_placed_twice_the_placed_bodies_are_the_written(self):
        config = {"volumes": [{"name": "A"}, {"name": "B"}]}
        self.assertIs(g4placement.volumes(config), config["volumes"])

    def test_it_imports_on_a_worker_with_no_numpy(self):
        code = ("import sys; sys.modules['numpy'] = None; "
                "import g4placement; "
                "print(g4placement.volumes({'volumes': [1]}))")
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "[1]")


class NobodyReadsAroundThem(unittest.TestCase):

    def reads_by_file(self):
        found = {}
        for path in production_files():
            name = os.path.relpath(path, ROOT).replace(os.sep, "/")
            if name == "g4placement.py":
                continue
            with open(path, encoding="utf-8") as handle:
                reads = direct_reads(handle.read(), path)
            if reads:
                found[name] = reads
        return found

    def test_every_reader_goes_through_g4placement(self):
        stray = [f"{name}:{line} in {where or 'the module'}"
                 for name, reads in sorted(self.reads_by_file().items())
                 for line, where in reads
                 if (name, where) not in NOT_THE_GEOMETRY]
        self.assertEqual(stray, [], "read the volume list through "
                         "g4placement.described (as written) or .volumes "
                         "(as placed)")

    def test_what_is_not_the_geometry_is_still_where_it_is_named(self):
        seen = {(name, where) for name, reads in self.reads_by_file().items()
                for _line, where in reads}
        self.assertEqual(sorted(NOT_THE_GEOMETRY - seen), [])

    def test_the_scan_catches_a_reader_put_back(self):
        # the breakage: a reader that goes around, each way it could be written
        for source in ('def f(config):\n    return config["volumes"]\n',
                       'def f(config):\n    return config.get("volumes", [])\n',
                       'def f(spec):\n    return (spec.config.get("volumes") or [])\n',
                       'def f(config):\n    config["volumes"].append(1)\n'):
            with self.subTest(source=source):
                self.assertEqual(direct_reads(source), [(2, "f")])
        for source in ('def f(config):\n    config["volumes"] = []\n',
                       'def f(config):\n    config.setdefault("volumes", []).append(1)\n',
                       'def f():\n    return {"volumes": []}\n'):
            with self.subTest(writer=source):
                self.assertEqual(direct_reads(source), [])


class WhatIsPlacedIsNotWritten(unittest.TestCase):
    """What is placed is read; what is written is edited (Gate, C2)."""

    def test_no_reader_of_the_placed_bodies_writes_into_them(self):
        found = []
        for path in production_files():
            with open(path, encoding="utf-8") as handle:
                found += [f"{os.path.relpath(path, ROOT)}:{line} in {where}"
                          for line, where in writes_through_placed(handle.read(), path)]
        self.assertEqual(found, [])

    def test_the_scan_catches_a_write_through_the_placed_bodies(self):
        for source in (
                'def f(c):\n    for v in g4placement.volumes(c):\n        v["color"] = 1\n',
                'def f(c):\n    by = {v["name"]: v for v in g4placement.volumes(c)}\n'
                '    by["A"]["material"] = "x"\n',
                'def f(c):\n    g4placement.volumes(c).append(1)\n',
                'def f(c):\n    del g4placement.volumes(c)[0]\n'):
            with self.subTest(source=source):
                self.assertNotEqual(writes_through_placed(source), [])
        self.assertEqual(writes_through_placed(
            'def f(c):\n    for v in g4placement.described(c):\n        v["color"] = 1\n'),
            [])

    def test_a_transport_run_gives_materials_to_its_own_copy_only(self):
        # The one writer the scan above found reading the placed bodies:
        # g4field's transport configuration gives each region its material in
        # the entries of a copy - its own json copy, as it always was (measured
        # the same on 2a82afb). It reads that copy as written now, so the day
        # the placed bodies are built from a rule the write still lands; and
        # the live entries an editor holds - the spec's, a request's - keep
        # their own.
        import copy
        import test_transport_contract
        field, _snapshots = test_transport_contract.setup_field()
        live = [config for config in (field.runtime_config,
                                      field.spec.config if field.spec else None,
                                      field._request_geometry) if config]
        self.assertTrue(live)
        before = [copy.deepcopy(config.get("volumes")) for config in live]
        config = field._transport_config()
        self.assertEqual([v["material"] for v in config["volumes"]], ["mix_Body"])
        self.assertEqual([config.get("volumes") for config in live], before)


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nEVERY READER READS THE BODIES AS WRITTEN OR AS PLACED")
    sys.exit(0 if program.result.wasSuccessful() else 1)
