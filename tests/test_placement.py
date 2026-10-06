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
import math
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
    # Writers that add a body around g4placement.add_described, in the
    # geometry page: Frontend's piece 2 rebuilds how a body is added and edited
    # there, and takes the door then; until it merges they are named here
    # rather than changed under it (stage 7b's first commit).
    ("g4spatialpage.py", "SpatialWorkspace._add_volume"),
    ("g4spatialpage.py", "SpatialWorkspace._add_layered"),
    ("g4spatialpage.py", "SpatialWorkspace._import_mesh"),
    ("g4spatialpage.py", "SpatialWorkspace._import_part"),
    ("g4spatialpage.py", "SpatialWorkspace._combine"),
    # Writers through the reader's list in Radiation Tools' geometry page,
    # Frontend's ground: named until it takes add_described and
    # replace_described (stage 7b's review 1, B3). Its configuration always
    # holds a volume list, and a list-less one now refuses the write.
    ("g4spatialpage.py", "SpatialWorkspace._edit_shape"),
    ("g4spatialpage.py", "SpatialWorkspace._delete_volume"),
    ("app.py", "App._add_volume"),
    ("app.py", "App._add_layered"),
    ("app.py", "App._edit_volume"),
    ("app.py", "App._delete_volume"),
}


NOT_THE_APP = frozenset()
"""Top-level modules the app does not run. Empty; a name goes in only with the
reason it is not the app's, written beside it."""


def production_files():
    """Every module the app runs, and the scripts that write its studies.

    Everything at the top of the tree that Python runs - every `.py` and the
    `.pyw` the README says to double-click - and then the scenarios and the
    makers. Taken by EXCLUDING what is not the app rather than by naming what
    is: a scan that must not miss a reader cannot be a list of the files
    somebody remembered. It was `g4*.py` plus `app.py`, and so walked past
    Geant4Builder.pyw, theme.py, make_icon.py and make_response.py - none of
    which reads the key today, so nothing was hidden, but the scan would not
    have seen one that did (Reviewer, review 7, A2).

    examples/engines/dagmc/ is a record of stage 6b's DAGMC measurement, kept
    as it was run, and is not the app."""
    top = sorted(glob.glob(os.path.join(ROOT, "*.py"))
                 + glob.glob(os.path.join(ROOT, "*.pyw")))
    return ([f for f in top if os.path.basename(f) not in NOT_THE_APP]
            + sorted(glob.glob(os.path.join(ROOT, "scenarios", "*.py")))
            + sorted(glob.glob(os.path.join(ROOT, "examples", "engines", "*.py"))))


def direct_reads(source, filename="<source>"):
    """[(line, enclosing function)] for every read of a "volumes" key that
    does not go through g4placement: `x["volumes"]` loaded, or
    `x.get("volumes", ...)` - and every `x.setdefault("volumes", ...)`, which
    hands back the list as written to be changed in place: stage 6b's accessor
    rule covers a write as well as a read (Gate, 5 October 2026), and the door
    for adding a body is `g4placement.add_described`. Writing the whole key -
    `x["volumes"] = ...`, a dict literal - is a writer building a description,
    not a read. And the list `g4placement.described(...)` hands back is read,
    not changed in place: an append, an extend or an item put into it goes
    through `add_described` or `replace_described` (stage 7b's review 1, B3);
    writing INTO an entry it holds is the writer's, and stays."""
    found, stack = [], []

    def described_call(node):
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "g4placement"
                and node.func.attr == "described")

    class Walk(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            stack.append(node.name)
            if not isinstance(node, ast.ClassDef):
                # a name bound to the reader's list, then changed list-level
                bound = {n.id for a in ast.walk(node) if isinstance(a, ast.Assign)
                         and described_call(a.value)
                         for t in a.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
                for inner in ast.walk(node) if bound else ():
                    if (isinstance(inner, ast.Subscript)
                            and isinstance(inner.ctx, (ast.Store, ast.Del))
                            and isinstance(inner.value, ast.Name) and inner.value.id in bound):
                        found.append((inner.lineno, ".".join(stack)))
                    if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                            and inner.func.attr in MUTATORS
                            and isinstance(inner.func.value, ast.Name)
                            and inner.func.value.id in bound):
                        found.append((inner.lineno, ".".join(stack)))
            self.generic_visit(node)
            stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef
        visit_ClassDef = visit_FunctionDef

        def visit_Subscript(self, node):
            key = node.slice
            if (isinstance(key, ast.Constant) and key.value == "volumes"
                    and isinstance(node.ctx, ast.Load)):
                found.append((node.lineno, ".".join(stack)))
            if isinstance(node.ctx, (ast.Store, ast.Del)) and described_call(node.value):
                found.append((node.lineno, ".".join(stack)))
            self.generic_visit(node)

        def visit_Call(self, node):
            call = node.func
            if (isinstance(call, ast.Attribute) and call.attr in ("get", "setdefault")
                    and node.args and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "volumes"):
                found.append((node.lineno, ".".join(stack)))
            if (isinstance(call, ast.Attribute) and call.attr in MUTATORS
                    and described_call(call.value)):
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

    def test_the_scan_walks_every_file_python_runs_here(self):
        # Reviewer, review 7, A2: the scan walked g4*.py and app.py, and so
        # not the launcher the README says to double-click, nor theme.py
        walked = {os.path.basename(path) for path in production_files()}
        for name in ("Geant4Builder.pyw", "theme.py", "make_icon.py",
                     "make_response.py", "app.py", "g4placement.py"):
            with self.subTest(name=name):
                self.assertIn(name, walked)
        top = {os.path.basename(path) for path in
               glob.glob(os.path.join(ROOT, "*.py"))
               + glob.glob(os.path.join(ROOT, "*.pyw"))}
        self.assertEqual(sorted(top - walked - NOT_THE_APP), [])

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
                       'def f(config):\n    config["volumes"].append(1)\n',
                       # a write around it: the list as written, changed in place
                       'def f(config):\n    config.setdefault("volumes", []).append(1)\n',
                       # and through the reader's list (review 1, B3)
                       'def f(config):\n    g4placement.described(config).append(1)\n',
                       'def f(config):\n    g4placement.described(config).extend([1])\n',
                       'def f(config):\n    g4placement.described(config)[0] = 1\n'):
            with self.subTest(source=source):
                self.assertEqual(direct_reads(source), [(2, "f")])
        for source in ('def f(config):\n    vs = g4placement.described(config)\n    vs[0] = 1\n',
                       'def f(config):\n    vs = g4placement.described(config)\n    vs.pop()\n'):
            with self.subTest(through_a_name=source):
                self.assertEqual(direct_reads(source), [(3, "f")])
        for source in ('def f(config):\n    config["volumes"] = []\n',
                       'def f(config):\n    g4placement.add_described(config, 1)\n',
                       'def f(config):\n    g4placement.replace_described(config, "A", 1)\n',
                       'def f(config):\n    g4placement.described(config)[0]["repeat"] = 1\n',
                       'def f():\n    return {"volumes": []}\n'):
            with self.subTest(writer=source):
                self.assertEqual(direct_reads(source), [])


class AWriteIsNeverLost(unittest.TestCase):
    """Stage 7b's review 1, B3: a configuration with no volume list."""

    def test_a_change_to_what_was_read_is_refused_not_lost(self):
        config = {"world": {}}
        for change in (lambda v: v.append({"name": "A"}), lambda v: v.extend([{"name": "A"}]),
                       lambda v: v.insert(0, {"name": "A"}), lambda v: v.__setitem__(0, {})):
            with self.subTest(change=change):
                with self.assertRaises(SystemError) as caught:
                    change(g4placement.described(config))
                self.assertIn("add_described", str(caught.exception))
        self.assertNotIn("volumes", config)
        self.assertEqual(g4placement.described(config), [])

    def test_the_doors_create_the_list_or_refuse_by_name(self):
        config = {"world": {}}
        g4placement.add_described(config, {"name": "A"})
        self.assertEqual(config["volumes"], [{"name": "A"}])
        g4placement.replace_described(config, "A", {"name": "A", "shape": "box"})
        self.assertEqual(config["volumes"], [{"name": "A", "shape": "box"}])
        with self.assertRaises(SystemError) as caught:
            g4placement.replace_described(config, "B", {"name": "B"})
        self.assertIn("'B'", str(caught.exception))
        self.assertEqual(len(config["volumes"]), 1)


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


def has_gmsh():
    try:
        import gmsh             # noqa: F401
        return True
    except ImportError:
        return False


PARTS = os.path.join(ROOT, "examples", "engines")


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class AnImportAnswersForItself(unittest.TestCase):
    """A part brought into a model that holds other solids answers with its own
    and fragments only its own (stage 6b, milestone 3b). Both were defects of
    stage 6's import, which assumed an empty model: a body made of others
    brings every operand into one."""

    def tube(self):
        path = os.path.join(PARTS, "tube_part.step")
        import g4cad
        return {"file": path, "digest": g4cad.digest(path)}

    def test_a_box_cut_by_a_part_is_the_box_less_the_groove(self):
        # The tube (bore 10 mm, skin 20 mm, z -20..20 in its file) lifted
        # 10 mm into a 60 x 60 x 40 mm box: an annular groove 30 mm deep, one
        # solid. On stage 6's import: "Tube is 3 solids, and an operand is one"
        # - the box fragmented against the part.
        import g4cad
        box = {"name": "Plate", "shape": "box", "unit": "mm",
               "params": {"half_x": 30.0, "half_y": 30.0, "half_z": 20.0},
               "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "mm"}
        part = {"name": "Tube", "shape": "cad", "unit": "m", "params": self.tube(),
                "pos": {"x": 0.0, "y": 0.0, "z": 10.0}, "pos_unit": "mm"}
        record, _faces = g4cad.describe_boolean(
            {"op": "cut", "of": box, "with": [part]}, "Grooved")
        groove = math.pi * (0.010 ** 2 - 0.005 ** 2) * 0.030
        self.assertAlmostEqual(record["volume_m3"], 0.06 * 0.06 * 0.04 - groove,
                               delta=1e-12 * record["volume_m3"])

    def test_a_file_brought_in_beside_a_solid_leaves_it_alone(self):
        import gmsh
        import g4cad
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("beside")
            # a block where the tube will be: fragmenting the two would split it
            there = gmsh.model.occ.addBox(-0.015, -0.015, -0.005, 0.03, 0.03, 0.01)
            gmsh.model.occ.synchronize()
            before = (gmsh.model.occ.getMass(3, there),
                      len(g4cad.faces_of(gmsh, there)))
            brought = g4cad.bring_in(gmsh, self.tube(), "Tube")
            self.assertEqual(len(brought), 1)
            self.assertNotIn(there, brought)
            self.assertEqual(sorted(t for _d, t in gmsh.model.getEntities(3)),
                             sorted([there] + brought))
            self.assertEqual((gmsh.model.occ.getMass(3, there),
                              len(g4cad.faces_of(gmsh, there))), before)
        finally:
            gmsh.finalize()


class WhereABodyIs(unittest.TestCase):
    """One reading of a body's place: its pos up the mother chain, as
    g4regions.absolute_centre reads it, and its stated rotation, as SciPy
    turns an axis and an angle into a matrix (Gate's ruling 1 and C8)."""

    def test_the_origin_is_the_pos_up_the_mother_chain(self):
        import g4cad
        import g4regions
        outer = {"name": "Outer", "mother": "World", "pos_unit": "cm",
                 "pos": {"x": 1.0, "y": 2.0, "z": 3.0}}
        inner = {"name": "Inner", "mother": "Outer", "pos_unit": "mm",
                 "pos": {"x": 5.0, "y": 0.0, "z": -5.0}}
        by_name = {"Outer": outer, "Inner": inner}
        rotation, origin = g4cad.placement(inner, by_name)
        self.assertEqual(origin, tuple(g4regions.absolute_centre(inner, by_name)))
        self.assertEqual(rotation.tolist(), [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                                             [0.0, 0.0, 1.0]])

    def test_a_turn_is_an_axis_and_an_angle_and_the_axis_need_not_be_unit(self):
        import numpy
        import g4cad
        rotation, _origin = g4cad.placement(
            {"name": "A", "rotation": {"axis": [0, 0, 7], "angle": 90}})
        self.assertLess(float(numpy.abs(rotation - numpy.array(
            [[0, -1, 0], [1, 0, 0], [0, 0, 1]])).max()), 1e-15)
        self.assertAlmostEqual(float(numpy.linalg.det(rotation)), 1.0, delta=1e-15)

    def test_a_stated_zero_angle_is_kept_as_no_turn(self):
        import numpy
        import g4cad
        volume = {"name": "A", "rotation": {"axis": [1, 0, 0], "angle": 0}}
        rotation, _origin = g4cad.placement(volume)
        self.assertEqual(rotation.tolist(), numpy.eye(3).tolist())
        self.assertEqual(volume["rotation"], {"axis": [1, 0, 0], "angle": 0})

    def test_a_turn_about_no_axis_is_refused_by_name(self):
        import g4cad
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.placement({"name": "Fin", "rotation": {"axis": [0, 0, 0],
                                                         "angle": 30}})
        self.assertIn("Fin: a rotation about the axis [0, 0, 0]", str(caught.exception))
        for wrong in ({"axis": [0, 1], "angle": 3}, {"axis": [0, 0, 1]},
                      {"angle": 30}, [0, 0, 1, 30],
                      {"axis": [0, 0, float("nan")], "angle": 1}):
            with self.subTest(wrong=wrong):
                with self.assertRaises(g4cad.CadError):
                    g4cad.placement({"name": "Fin", "rotation": wrong})

    def test_a_body_in_a_turned_mother_is_refused_by_name(self):
        import g4cad
        by_name = {"Plate": {"name": "Plate", "mother": "World",
                             "rotation": {"axis": [0, 0, 1], "angle": 10}},
                   "Bolt": {"name": "Bolt", "mother": "Plate"}}
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.placement(by_name["Bolt"], by_name)
        self.assertIn("Bolt: its mother Plate is turned", str(caught.exception))

    @unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
    def test_a_mirror_or_a_stretch_handed_to_the_placement_is_refused(self):
        import gmsh
        import g4cad
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("mirror")
            box = gmsh.model.occ.addBox(0, 0, 0, 1, 1, 1)
            gmsh.model.occ.synchronize()
            for matrix, said in (([[-1, 0, 0], [0, 1, 0], [0, 0, 1]], "mirror image"),
                                 ([[2, 0, 0], [0, 1, 0], [0, 0, 1]], "misses the identity"),
                                 ([[1, 0], [0, 1]], "3 x 3 matrix")):
                with self.subTest(said=said):
                    with self.assertRaises(g4cad.CadError) as caught:
                        g4cad.place(gmsh, [(3, box)], matrix, (0, 0, 0), "Bracket")
                    self.assertIn("Bracket", str(caught.exception))
                    self.assertIn(said, str(caught.exception))
            self.assertAlmostEqual(gmsh.model.occ.getMass(3, box), 1.0, delta=1e-12)
            # untouched: where it was (OpenCASCADE pads a box by 1e-7, a
            # centre of mass it does not)
            self.assertEqual([round(c, 12) for c in
                              gmsh.model.occ.getCenterOfMass(3, box)], [0.5, 0.5, 0.5])
        finally:
            gmsh.finalize()


def slab_file(folder, name, x, y, z):
    """A slab x by y by z millimetres, its corner at the origin, as a STEP file
    written the one way one is written here (g4cad.write_part)."""
    import gmsh
    import g4cad
    path = os.path.join(folder, name)
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.add(name)
        gmsh.model.occ.addBox(0, 0, 0, x, y, z)
        gmsh.model.occ.synchronize()
        g4cad.write_part(gmsh, path)
    finally:
        gmsh.finalize()
    return path


def part(name, path, faces_at, pos, turn=None):
    """A cad body of one file: named on the part alone, in its own frame, by
    the plane face whose centre sits at each height given (metres)."""
    import g4cad
    record, faces = g4cad.describe(path)
    record["faces"] = {
        label: [max((sig for _t, sig in faces if sig["type"] == "Plane"
                     and abs(sig["centre"][2] - height) < 1e-12),
                    key=lambda sig: sig["area"])]
        for label, height in faces_at.items()}
    volume = {"name": name, "shape": "cad", "unit": "m", "mother": "World",
              "params": record, "pos": dict(zip("xyz", pos)), "pos_unit": "mm"}
    if turn is not None:
        volume["rotation"] = {"axis": [0, 0, 1], "angle": turn}
    return volume


def stated(volumes):
    import g4cad
    return [{"name": g4cad.interface_name(*entry["between"]),
             "between": list(entry["between"]), "faces": entry["faces"],
             "conformal": True} for entry in g4cad.describe_placed(volumes)]


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class PartsOfSeparateFilesPlacedToTouch(unittest.TestCase):
    """Two files, each part placed, fragmented together and meshed as one
    (stage 6b, milestone 3b; Gate's ruling 3, C9 and C10)."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.folder = tempfile.mkdtemp(prefix="g4place_")
        cls.lower = slab_file(cls.folder, "lower.step", 20, 20, 5)
        cls.upper = slab_file(cls.folder, "upper.step", 20, 20, 10)
        cls.small = slab_file(cls.folder, "small.step", 10, 10, 10)

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.folder, ignore_errors=True)

    def wall(self, turned=False, lower_top=False):
        faces = {"under": 0.0}
        if lower_top:
            faces["lower_top"] = 0.005
        lower = part("Lower", self.lower, faces, (0, 0, 0))
        upper = (part("Upper", self.upper, {"top": 0.010}, (20, 0, 5), turn=90)
                 if turned else part("Upper", self.upper, {"top": 0.010}, (0, 0, 5)))
        return [lower, upper]

    def test_the_two_files_share_the_one_file_walls_face(self):
        import g4cad
        _bodies, shared = g4cad.describe_all(os.path.join(PARTS, "wall.step"))
        for turned in (False, True):
            with self.subTest(turned=turned):
                (entry,) = g4cad.describe_placed(self.wall(turned))
                self.assertEqual(entry["between"], ("Lower", "Upper"))
                self.assertLess(g4cad.apart(shared[0]["faces"][0], entry["faces"][0],
                                            0.03), 1e-15)

    def test_the_face_they_share_is_one_face_with_both_names(self):
        import g4volmesh
        for turned in (False, True):
            with self.subTest(turned=turned):
                volumes = self.wall(turned)
                bodies = g4volmesh.mesh_together(volumes, stated(volumes), 0.003)
                union = g4volmesh.joined(bodies)
                self.assertEqual(union.shared, ["Lower|Upper"])
                # the path: the fragment made one face, and both bodies' own
                # nodes on it are gmsh's same nodes
                sides = [sorted(bodies[b].mesher_tags[n]
                                for n in bodies[b].face_nodes["Lower|Upper"])
                         for b in ("Lower", "Upper")]
                self.assertTrue(sides[0])
                self.assertEqual(sides[0], sides[1])
                for node in bodies["Upper"].face_nodes["top"]:
                    self.assertAlmostEqual(bodies["Upper"].nodes[node][2], 0.015,
                                           delta=1e-12)

    def test_a_face_a_neighbour_splits_keeps_its_name_on_the_rest(self):
        import g4volmesh
        lower = part("Lower", self.lower, {"under": 0.0, "lower_top": 0.005},
                     (0, 0, 0))
        small = part("Small", self.small, {"small_top": 0.010}, (5, 5, 5))
        for turned in (None, 30):
            with self.subTest(turned=turned):
                if turned:
                    lower = dict(lower, rotation={"axis": [0, 0, 1], "angle": 30})
                    small = dict(small, rotation={"axis": [0, 0, 1], "angle": 30},
                                 pos=self.turned_pos())
                volumes = [lower, small]
                bodies = g4volmesh.mesh_together(volumes, stated(volumes), 0.002)
                self.assertAlmostEqual(bodies["Lower"].face_area["lower_top"], 3e-4,
                                       delta=1e-12)
                self.assertIn("Lower: lower_top: 300 of 400 mm2 kept; 100 mm2 is "
                              "the interface with Small.", bodies["Lower"].notes)

    @staticmethod
    def turned_pos():
        # both slabs turn about their own corners; the small one's corner goes
        # where the same turn takes (5, 5) mm, so it sits on the lower one's
        # top as it did unturned
        import math as m
        c, s = m.cos(m.radians(30)), m.sin(m.radians(30))
        return {"x": 5 * c - 5 * s, "y": 5 * s + 5 * c, "z": 5.0}

    def test_a_face_two_neighbours_split_keeps_its_name_on_what_is_left(self):
        # Gate's note 3: three children, two of them shared
        import g4volmesh
        post = slab_file(self.folder, "post.step", 5, 5, 10)
        volumes = [part("Lower", self.lower, {"under": 0.0, "lower_top": 0.005},
                        (0, 0, 0)),
                   part("PostA", post, {"a_top": 0.010}, (2, 2, 5)),
                   part("PostB", post, {"b_top": 0.010}, (12, 12, 5))]
        bodies = g4volmesh.mesh_together(volumes, stated(volumes), 0.002)
        self.assertAlmostEqual(bodies["Lower"].face_area["lower_top"], 3.5e-4,
                               delta=1e-12)
        self.assertIn("Lower: lower_top: 350 of 400 mm2 kept; 50 mm2 is the "
                      "interface with PostA, PostB.", bodies["Lower"].notes)

    def test_what_the_out_map_says_only_counts_for_a_face_that_was_split(self):
        # OpenCASCADE's out-map of a face the fragment leaves alone is empty,
        # or names another face, or itself - it varies with what else is
        # passed (stage 6b, measured) - so a face is found by what it is
        # first, and the out-map is asked only of one that was split, and
        # refused if it is not all of the face. Given no out-map, and a wrong
        # one, the untouched face keeps its name whole; the split one is
        # refused, never guessed.
        import gmsh
        import g4cad
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("out-map")
            brought = {}
            for label, path in (("Lower", self.lower), ("Small", self.small)):
                (brought[label],) = g4cad.bring_in(
                    gmsh, {"file": path, "digest": g4cad.digest(path)}, label)
            gmsh.model.occ.translate([(3, brought["Small"])], 0.005, 0.005, 0.005)
            gmsh.model.occ.synchronize()
            faces = {round(g4cad.signature(gmsh, t)["centre"][2], 9): t
                     for t in g4cad.faces_of(gmsh, brought["Lower"])
                     if g4cad.signature(gmsh, t)["type"] == "Plane"
                     and g4cad.signature(gmsh, t)["area"] > 3.9e-4}
            placed = {"under": [g4cad.signature(gmsh, faces[0.0])],
                      "lower_top": [g4cad.signature(gmsh, faces[0.005])]}
            _made, lineage = gmsh.model.occ.fragment(
                [(3, brought["Lower"]), (3, brought["Small"])], [])
            gmsh.model.occ.synchronize()
            lower, small = lineage[0][0][1], lineage[1][0][1]
            owners = {lower: "Lower", small: "Small"}
            wrong = [t for t in g4cad.faces_of(gmsh, small)][:1]
            for given in ({}, {("under", 0): wrong}):
                with self.subTest(out_map=given):
                    named, said = g4cad.after_fragment(
                        gmsh, lower, {"under": placed["under"]}, given, owners, "Lower")
                    self.assertEqual(len(named["under"]), 1)
                    self.assertAlmostEqual(gmsh.model.occ.getMass(2, named["under"][0]),
                                           4e-4, delta=1e-15)
                    self.assertEqual(said, [])
                    with self.assertRaises(g4cad.CadError) as caught:
                        g4cad.after_fragment(gmsh, lower,
                                             {"lower_top": placed["lower_top"]},
                                             {("lower_top", 0): given.get(("under", 0), [])},
                                             owners, "Lower")
                    self.assertIn("what OpenCASCADE says it became is not all of it",
                                  str(caught.exception))
        finally:
            gmsh.finalize()

    def test_a_named_face_all_of_which_is_shared_is_refused_by_name(self):
        import g4volmesh
        volumes = self.wall(lower_top=True)
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together(volumes, stated(volumes), 0.003)
        self.assertIn("Lower: the face named 'lower_top' is, all of it, the face "
                      "it shares with Upper", str(caught.exception))

    def test_parts_that_overlap_are_refused_by_name(self):
        import g4cad
        volumes = self.wall()
        volumes[1]["pos"] = {"x": 0, "y": 0, "z": 3}
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe_placed(volumes)
        self.assertIn("overlaps another body", str(caught.exception))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ABodyIsSolvedWhereItIsDrawn(unittest.TestCase):
    """Gate's ruling 1: a stated pos and rotation are where a body is solved,
    an imported part and a primitive alike. Meshed in its own frame and the
    mesh then moved by gmsh, so a turn and a move change no temperature and no
    mesh_deficit - to rounding - and a probe reads the placed coordinates."""

    PLACE = {"pos": {"x": 120.0, "y": -40.0, "z": 25.0}, "pos_unit": "mm",
             "rotation": {"axis": [1, 2, 3], "angle": 37}}

    def bodies(self):
        import json
        path = os.path.join(PARTS, "tube_part.step")
        # the tube part as its example study states it, its faces named
        with open(os.path.join(PARTS, "tube_part_study.json"), encoding="utf-8") as handle:
            shipped = json.load(handle)["model"]["geometry"]["volumes"][0]
        part = {"name": "Tube", "shape": "cad", "unit": "m", "mother": "World",
                "params": dict(shipped["params"], file=path),
                "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m"}
        tube = {"name": "Pipe", "shape": "tube", "unit": "mm", "mother": "World",
                "params": {"rmin": 5.0, "rmax": 10.0, "half_z": 20.0},
                "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "mm"}
        return ((part, {"bore": 600.0, "skin": 400.0}),
                (tube, {"inner": 600.0, "outer": 400.0}))

    def solve(self, volume, boundary):
        import shutil
        import tempfile
        from pathlib import Path
        import g4engine
        import g4native
        name = volume["name"]
        adapter = g4engine.make_adapter("meshfem", "probe", {
            "backend": "g4fem", "mesh_size": 0.0024, "conductivity": 15.0,
            "where": [name], "boundary": {name: boundary}, "axis": "r", "cells": 6})
        request = g4engine.Request([("temperature", name), ("energy_balance", name)],
                                   [], geometry={"volumes": [volume]}).to_dict()
        request["inputs"] = {"heat_source": {name: 0.0}}
        folder = tempfile.mkdtemp(prefix="g4placed_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        return g4native.solve_meshfem(request, adapter.options(), Path(folder))

    def test_a_turn_and_a_move_change_no_temperature(self):
        import numpy
        import g4cad
        from g4meshfield import MeshField
        for volume, boundary in self.bodies():
            with self.subTest(body=volume["name"]):
                name = volume["name"]
                here = self.solve(volume, boundary)
                placed = dict(volume, **self.PLACE)
                there = self.solve(placed, boundary)
                a = MeshField.from_dict(here["mesh_fields"]["temperature"][name])
                b = MeshField.from_dict(there["mesh_fields"]["temperature"][name])
                rotation, origin = g4cad.placement(placed)
                moved = numpy.asarray(a.mesh.points) @ rotation.T + numpy.asarray(origin)
                self.assertEqual(len(a.mesh.points), len(b.mesh.points))
                self.assertLess(float(numpy.abs(moved - numpy.asarray(b.mesh.points)).max()),
                                1e-15)
                self.assertLess(float(numpy.abs(numpy.asarray(a.values)
                                                - numpy.asarray(b.values)).max()), 1e-9)
                self.assertNotEqual(a.mesh.fingerprint(), b.mesh.fingerprint())
                deficits = [answer.get("mesh_deficits", {}).get(name) for answer in (here, there)]
                self.assertIsNotNone(deficits[0])
                self.assertAlmostEqual(deficits[0]["deficit"], deficits[1]["deficit"],
                                       delta=1e-14)
                said = there["provenance"][f"place of {name}"]
                self.assertTrue(said.startswith("placed mesh: its origin at (0.12, -0.04, 0.025) m, "
                                                "turned 37 degrees about [1, 2, 3]"), said)

    def test_a_probe_reads_where_the_body_is_placed(self):
        from unittest import mock
        import g4mapping
        import g4reduce
        from g4meshfield import MeshField
        volume, boundary = self.bodies()[1]
        placed = dict(volume, pos={"x": 120.0, "y": 0.0, "z": 0.0}, pos_unit="mm")
        answer = self.solve(placed, boundary)
        field = MeshField.from_dict(answer["mesh_fields"]["temperature"]["Pipe"])
        # at 7.5 mm from the axis, mid-length, in the pipe's own frame: not in
        # the body once it stands 120 mm along x
        with self.assertRaises(g4reduce.ReductionError) as caught:
            g4reduce.reduce(field, "probe(0.0075, 0, 0)", "Pipe")
        self.assertIn("not in the body", str(caught.exception))
        asked = []

        def carried(source, target, how, label=None):
            asked.append(tuple(target.points[0]))
            return mock.Mock(values=[0.0])
        with mock.patch.object(g4mapping, "map_field", carried):
            g4reduce.reduce(field, "probe(0.1275, 0, 0)", "Pipe")
        self.assertEqual(asked, [(0.1275, 0.0, 0.0)])


def box(name, x, turn=None):
    volume = {"name": name, "shape": "box", "unit": "cm", "mother": "World",
              "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
              "pos": {"x": x, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
              "material": "G4_Fe"}
    if turn is not None:
        volume["rotation"] = {"axis": [0, 0, 1], "angle": turn}
    return volume


class ATurnIsRefusedWhereItCannotBeHonoured(unittest.TestCase):
    """Every reader that cannot place a body turned refuses a turn by name
    (Gate's C3); the preview, which only draws, says it draws it unturned."""

    def test_the_contact_between_two_boxes_or_two_tubes(self):
        import g4regions
        from g4system import SystemError
        face = 0.02 * 0.02          # two 2 cm cubes, face to face
        self.assertAlmostEqual(g4regions.find_interfaces(
            [box("A", 0.0), box("B", 2.0)])[0][2], face, delta=1e-15)
        # a stated zero is no turn, and kept
        self.assertAlmostEqual(g4regions.find_interfaces(
            [box("A", 0.0), box("B", 2.0, turn=0)])[0][2], face, delta=1e-15)
        with self.assertRaises(SystemError) as caught:
            g4regions.find_interfaces([box("A", 0.0), box("B", 2.0, turn=30)])
        self.assertIn("B is turned", str(caught.exception))
        by_name = {"A": box("A", 0.0), "B": box("B", 2.0, turn=30)}
        with self.assertRaises(SystemError):
            g4regions.touching_faces(by_name["A"], by_name["B"], by_name)
        tubes = [dict(box("In", 0.0), shape="tube",
                      params={"rmin": 0.0, "rmax": 1.0, "half_z": 1.0}),
                 dict(box("Out", 0.0, turn=90), shape="tube",
                      params={"rmin": 1.0, "rmax": 2.0, "half_z": 1.0})]
        with self.assertRaises(SystemError) as caught:
            g4regions.find_interfaces(tubes)
        self.assertIn("Out is turned", str(caught.exception))

    def test_the_geant4_generator(self):
        import g4gen
        config = g4gen.default_config()
        config["volumes"] = [box("A", 0.0), box("B", 5.0, turn=15)]
        errors = g4gen._validate(config)
        said = [e for e in errors if "turned" in e]
        self.assertEqual(len(said), 1, errors)
        self.assertIn("B is turned", said[0])
        self.assertIn("Geant4 generator", said[0])

    def test_openmc(self):
        # Gate's Q2: turned, or moved - up the mother chain too
        import g4engine
        adapter = g4engine.make_adapter("openmc", "probe", {})
        water = dict(box("Water", 0.0), params={"half_x": 5.0, "half_y": 5.0,
                                                "half_z": 5.0})
        geometry = {"volumes": [box("Fuel", 0.0, turn=10), water,
                                dict(box("Clad", 0.0), mother="Water",
                                     pos={"x": 0.0, "y": 0.0, "z": 0.0}),
                                dict(box("Rod", 0.0), mother="Moved"),
                                dict(box("Moved", 3.0), mother="World")]}
        said = adapter.refuses(["Fuel", "Water", "Clad"], geometry)
        self.assertIn("Fuel (its origin at (0, 0, 0) m, turned)", said)
        self.assertIn("OpenMC", said)
        self.assertNotIn("Water", said)
        self.assertEqual(adapter.refuses(["Water", "Clad"], geometry), "")
        self.assertIn("Rod (its origin at (0.03, 0, 0) m)",
                      adapter.refuses(["Rod"], geometry))

    def test_study_28_with_its_pin_moved_is_refused_at_compile(self):
        import json
        import tempfile
        import g4compile
        import g4study
        path = os.path.join(ROOT, "studies", "28_coupled_pin.json")
        shipped = g4study.Study.load(path)
        plan = g4compile.compile_study(shipped, shipped.spec())
        self.assertFalse([p for p in plan.problems if "placed away" in p])
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        for volume in data["model"]["geometry"]["volumes"]:
            if volume["name"] == "Fuel":
                volume["pos"] = {"x": 1.0, "y": 0.0, "z": 0.0}
        with tempfile.TemporaryDirectory() as folder:
            moved_path = os.path.join(folder, "28_moved.json")
            with open(moved_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            moved = g4study.Study.load(moved_path)
            plan = g4compile.compile_study(moved, moved.spec())
        said = [p for p in plan.problems if "placed away" in p]
        self.assertTrue(said, plan.problems)
        self.assertIn("Fuel (its origin at (0.01, 0, 0) m)", said[0])
        self.assertIn("OpenMC", said[0])

    def test_the_dagmc_surface_script(self):
        import json
        import tempfile
        with open(os.path.join(ROOT, "studies", "28_coupled_pin.json"),
                  encoding="utf-8") as handle:
            study = json.load(handle)
        for volume in study["model"]["geometry"]["volumes"]:
            if volume["name"] == "Fuel":
                volume["rotation"] = {"axis": [1, 0, 0], "angle": 90}
        with tempfile.TemporaryDirectory() as tree:
            os.makedirs(os.path.join(tree, "studies"))
            with open(os.path.join(tree, "studies", "28_coupled_pin.json"), "w",
                      encoding="utf-8") as handle:
                json.dump(study, handle)
            env = dict(os.environ, PYTHONPATH=ROOT)
            done = subprocess.run(
                [sys.executable, os.path.join(ROOT, "examples", "engines", "dagmc",
                                              "pin_surface.py"), tree,
                 os.path.join(tree, "out")],
                capture_output=True, text=True, env=env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("Fuel (its origin at (0, 0, 0) m, turned)", done.stderr)

    def test_the_preview_draws_it_and_says_so(self):
        import g4gen
        import g4preview
        config = g4gen.default_config()
        config["volumes"] = [box("A", 0.0), box("B", 5.0, turn=15)]
        scene = g4preview.compute_scene(config)
        self.assertEqual([s["name"] for s in scene["shapes"]], ["A", "B"])
        self.assertIn("B is turned; it is drawn here unturned, at its place",
                      scene["warnings"])


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nEVERY READER READS THE BODIES AS WRITTEN OR AS PLACED")
    sys.exit(0 if program.result.wasSuccessful() else 1)
