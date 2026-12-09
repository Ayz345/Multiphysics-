"""
Stage 7b, M1a: what each engine reads of a body is declared on its adapter
(BODY_READS, NAMED_READS, STATES - Gate's ruling), and held to the code here
by two nets, each where it sees.

1. The worker's code, read statically. From each native bridge's SOLVE, every
   module-level function of g4native it reaches is scanned. A body is a name
   bound by iterating request["regions"] (or request.get("regions")), one
   assigned from a next(...) over it, or a parameter named `body`; a read is
   body["key"], body.get("key"), or region_value(request, "quantity", ...),
   which reads the body's own key where no input carries the quantity. The
   keys found are BODY_READS's, both ways, bridge by bridge.
2. Geant4's reads, recorded: g4field's transport configuration is handed
   snapshots that record every attribute read of them, and what it read is
   Geant4Adapter.BODY_READS, both ways.

What this test cannot count: a read through a key that is not a string
constant. It sees four places that read so - region_value's own lookup of
the body's key for a quantity (body[aliases[quantity]]), and the three
functions that read a quantity a connection names at run time: render (a
deck's {{quantity:Body}} tokens), _boundary_value (a held face's input) and
depletion_driving (a depletion's power_from). Each of the three is declared as
its bridge's NAMED_READS, the test holds that set to what it sees, and the
saved run lists what each connection names (Adapter.named_body_reads). The
solver tier's last check (tests/check_engine_body_reads.py) replays real
requests through the real solve and fails on any read not declared here.

    python tests/test_engine_reads.py
"""
import ast
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4engine  # noqa: E402
import g4native  # noqa: E402

with open(os.path.join(ROOT, "g4native.py"), encoding="utf-8") as _handle:
    TREE = ast.parse(_handle.read())
FUNCTIONS = {n.name: n for n in TREE.body if isinstance(n, ast.FunctionDef)}
# The places a read goes through a key the scan cannot resolve, by function.
BLIND_BY_DESIGN = {"region_value"}


def iterates_regions(node):
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) \
            and node.slice.value == "regions":
        return True
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get" and node.args
            and isinstance(node.args[0], ast.Constant) and node.args[0].value == "regions")


def body_names(function):
    names = {a.arg for a in function.args.args if a.arg == "body"}
    for node in ast.walk(function):
        if isinstance(node, (ast.For, ast.comprehension)) and iterates_regions(node.iter) \
                and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and \
                isinstance(node.value.func, ast.Name) and node.value.func.id == "next" and \
                any(isinstance(g, ast.GeneratorExp) and any(iterates_regions(c.iter)
                                                            for c in g.generators)
                    for g in node.value.args):
            names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    return names


def scan(function):
    """({key: [where]}, [function names of reads through a key it cannot resolve])."""
    names, reads, blind = body_names(function), {}, []
    for node in ast.walk(function):
        key = None
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) \
                and node.value.id in names:
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                key = node.slice.value
            else:
                blind.append(function.name)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                isinstance(node.func.value, ast.Name) and node.func.value.id in names and \
                node.func.attr == "get":
            if node.args and isinstance(node.args[0], ast.Constant):
                key = node.args[0].value
            else:
                blind.append(function.name)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
                node.func.id == "region_value" and len(node.args) >= 2:
            if isinstance(node.args[1], ast.Constant):
                key = g4native.BODY_KEYS.get(node.args[1].value)
            else:
                blind.append(function.name)
        if key and key != "name":
            reads.setdefault(key, []).append(f"{function.name}:{node.lineno}")
    return reads, blind


def reachable(name):
    seen, todo = set(), [name]
    while todo:
        f = todo.pop()
        if f in seen or f not in FUNCTIONS:
            continue
        seen.add(f)
        for node in ast.walk(FUNCTIONS[f]):
            if isinstance(node, ast.Name) and node.id in FUNCTIONS and node.id != f:
                todo.append(node.id)
    return seen


def bridges():
    return [cls for engine, cls in sorted(g4native.NATIVE.items())
            if cls.ID == engine and cls.SOLVE is not None]


def scanned(cls):
    reads, blind = {}, set()
    for name in reachable(cls.SOLVE.__name__):
        found, unseen = scan(FUNCTIONS[name])
        for key, where in found.items():
            reads.setdefault(key, []).extend(where)
        blind |= set(unseen)
    return reads, blind


class TheWorkersReadsAreDeclared(unittest.TestCase):

    def test_every_bridge_has_a_solver_and_is_scanned(self):
        self.assertEqual(sorted(cls.ID for cls in bridges()),
                         ["calculix", "cantera", "meshfem", "opencourant", "openfoam", "openmc",
                          "thermo"])

    def test_what_the_code_reads_is_what_is_declared_both_ways(self):
        for cls in bridges():
            reads, _blind = scanned(cls)
            self.assertEqual(sorted(reads), sorted(cls.BODY_READS),
                             f"{cls.ID}: read {reads}")

    def test_what_a_connection_names_is_declared_where_it_is_read(self):
        seen = set()
        for cls in bridges():
            _reads, blind = scanned(cls)
            self.assertEqual(sorted(blind - BLIND_BY_DESIGN), sorted(cls.NAMED_READS), cls.ID)
            seen |= blind
        # The docstring's count: the places this test cannot count.
        self.assertEqual(sorted(seen),
                         ["_boundary_value", "depletion_driving", "region_value", "render"])

    def test_a_scan_finds_a_read_planted_in_a_worker(self):
        planted = ast.parse('def solve_x(request, options, folder):\n'
                            '    for body in request["regions"]:\n'
                            '        a = body["density"]\n'
                            '        b = body.get("phase")\n'
                            '        c = region_value(request, "volume", body["name"])\n'
                            '        d = body[options["key"]]\n').body[0]
        reads, blind = scan(planted)
        self.assertEqual(sorted(reads), ["density", "phase", "volume_m3"])
        self.assertEqual(blind, ["solve_x"])

    def test_a_deck_names_its_reads(self):
        self.assertEqual(
            [(key, body) for key, body, _why in g4native.deck_reads(
                ["*TEMP {{temperature:Tube}} {{heat_source:Tube}} {{density:Wall}}"])],
            [("temperature", "Tube"), ("density", "Wall")])
        adapter = g4native.MeshedHeatAdapter.__new__(g4native.MeshedHeatAdapter)
        named = adapter.named_body_reads({"boundary": {"Slab": {"x+": {"input": "temperature",
                                                                       "region": "Coolant"},
                                                                "x-": 300.0}}})
        self.assertEqual([(k, b) for k, b, _w in named], [("temperature", "Coolant")])
        adapter = g4native.OpenMCAdapter.__new__(g4native.OpenMCAdapter)
        self.assertEqual(adapter.named_body_reads({"depletion": {"power_from": "heat_source"}}), [])
        self.assertEqual([k for k, _b, _w in adapter.named_body_reads(
            {"depletion": {"power_from": "mass"}})], ["mass_kg"])

    def test_a_formula_names_its_reads(self):
        adapter = g4engine.AnalyticAdapter("a", formulas={"heat_source": "2 * mass_kg + t"})
        self.assertEqual([k for k, _b, _w in adapter.named_body_reads()], ["mass_kg"])

    def test_the_fingerprint_is_the_one_evaluate_takes(self):
        for cls in bridges():
            adapter = cls.__new__(cls)
            want = (() if not cls.REFERENCE_CASE else
                    ("composition", "elements", "phase")
                    + (() if cls.TRACKS_DENSITY else ("density", "mass_kg")))
            self.assertEqual(adapter.checks_unchanged(), want, cls.ID)


class Geant4sReadsAreRecorded(unittest.TestCase):

    def test_the_transport_configuration_reads_what_is_declared_both_ways(self):
        import test_transport_contract
        field, snapshots = test_transport_contract.setup_field()
        read = set()
        keys = set(vars(snapshots[0]))

        class Recording(g4engine.RegionSnapshot):
            def __getattribute__(self, name):
                if name in keys and name != "name":
                    read.add(name)
                return object.__getattribute__(self, name)

        recording = []
        for snapshot in snapshots:
            copy = Recording.__new__(Recording)
            copy.__dict__.update(vars(snapshot))
            recording.append(copy)
        read.clear()
        field.set_transport_state(field.spec.config, recording)
        field._transport_config()
        self.assertTrue(read)
        self.assertEqual(sorted(read), sorted(g4engine.Geant4Adapter.BODY_READS))


class ACountIsAWholeNumber(unittest.TestCase):
    """A count a connection or a study states - OpenMC's particles, batches,
    inactive and seed, the IFP generations, the volume samples, a profile's
    cells, a region's material id - is a whole number or it is refused with
    its key and value; int() ran 1000.7 as 1000 and said nothing (stage B5's
    later item G-12, R-685 and R-721)."""

    def test_a_whole_number_is_taken_and_anything_else_refused_by_name(self):
        import g4native
        self.assertEqual(g4native.whole_setting("particles", 1000), 1000)
        self.assertEqual(g4native.whole_setting("particles", 1000.0), 1000)
        for value in (1000.7, True, "1000", float("nan"), float("inf"), None):
            with self.assertRaises(ValueError) as said:
                g4native.whole_setting("particles", value)
            self.assertIn("particles", str(said.exception))
            self.assertIn(repr(value) if isinstance(value, str) else "", str(said.exception))

    # int() calls the walk below finds reading the options, left by intent:
    # {(function, the call's source): why}. Keyed by function and source, not
    # by line, so an edit above does not move them.
    LEFT = {
        ("openmc_model", "int(model.settings.inactive or 0)"):
            "OpenMC's own setting, set through whole_setting from the options",
        ("openmc_restart", "int(model.settings.inactive or 0)"):
            "OpenMC's own setting, set through whole_setting or read from its model file",
        ("openmc_restart", "int(model.settings.batches)"):
            "OpenMC's own setting, set through whole_setting or read from its model file",
        ("_entropy_mesh", "int(n)"):
            "each dimension refused above unless it is an int of at least 1",
        ("transient_expansion", "int(every)"):
            "expand_every refused above unless it is whole and at least 1",
        ("expands_at", "int(every)"):
            "transient_expansion's every, refused there unless whole and at least 1",
        ("cell_means", "int(c)"):
            "openmc_model's segmented cells, each made whole by whole_setting",
        ("volume_key", "int(c)"):
            "the cells volume_key is handed, each made whole by whole_setting",
    }

    def test_no_option_is_cut_to_an_integer_by_int(self):
        """Every int() whose argument reads a connection's options goes through
        whole_setting, or is in LEFT with why. The walk: in each module-level
        function of g4native.py, names bound from `options` through
        assignments, loops and comprehensions, to a fixed point; and a
        function's parameter wherever a call by name in this module passes it
        such a value, to a fixed point over the module. A call's result reads
        the options only through a dict read on them (.get, .values, .items,
        .keys, .copy) or a container wrapper of one; open(), a file read, re,
        an OpenMC object or any other call is not the options. Its limit, said:
        one module, calls by name; not attributes, other modules or call
        results otherwise (R-746, R-748, walk B); not class methods or functions
        nested in other functions either: g4native.py holds 90 of them (82
        methods, 8 nested) at 7a4935f, and none calls int() (an AST count;
        R-751, R-892). A grep of one spelling,
        "int(options", missed material_id read as entry["material_id"]
        (MUST-1), and a walk inside each function missed two values passed as
        parameters (MUST-2)."""
        import ast
        with open(os.path.join(ROOT, "g4native.py"), encoding="utf-8") as handle:
            source = handle.read()
        passing = {"get", "values", "items", "keys", "copy"}
        # Containers, and the scalar converters a value can pass through on its
        # way to int() - float, str, abs, min, max, round and the module's own
        # finite and positive checks - so int(float(entry[...])) is caught (R-750).
        wrappers = {"list", "tuple", "sorted", "dict", "set", "reversed", "enumerate", "zip",
                    "float", "str", "abs", "min", "max", "round", "finite", "positive"}

        def reads(node, names):
            if isinstance(node, ast.Name):
                return node.id in names
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute) and node.func.attr in passing:
                    return reads(node.func.value, names)
                if isinstance(node.func, ast.Name) and node.func.id in wrappers:
                    return any(reads(a, names) for a in node.args)
                return False
            if isinstance(node, ast.Lambda):
                return False
            return any(reads(child, names) for child in ast.iter_child_nodes(node))

        def whole(node):
            return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "whole_setting")

        def bound(target):
            return [n.id for n in ast.walk(target) if isinstance(n, ast.Name)]

        def closure(fn, seed):
            names = set(seed)
            while True:
                before = len(names)
                for node in ast.walk(fn):
                    if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                        if reads(node.value, names) and not whole(node.value):
                            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                                names.update(bound(target))
                    elif isinstance(node, ast.NamedExpr) and reads(node.value, names):
                        names.update(bound(node.target))
                    elif isinstance(node, (ast.For, ast.comprehension)) and reads(node.iter, names):
                        names.update(bound(node.target))
                if len(names) == before:
                    return names

        functions = {node.name: node for node in ast.parse(source).body
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and node.name != "whole_setting"}
        seeds = {name: {"options"} for name in functions}
        grew = True
        while grew:
            grew = False
            for name, fn in functions.items():
                names = closure(fn, seeds[name])
                for call in ast.walk(fn):
                    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                            and call.func.id in functions):
                        continue
                    callee = functions[call.func.id]
                    params = [a.arg for a in callee.args.posonlyargs + callee.args.args]
                    passed = [(params[i], arg) for i, arg in enumerate(call.args) if i < len(params)]
                    passed += [(k.arg, k.value) for k in call.keywords if k.arg]
                    for param, value in passed:
                        if param not in seeds[callee.name] and not whole(value) and reads(value, names):
                            seeds[callee.name].add(param)
                            grew = True
        found, left = [], set()
        for name, fn in functions.items():
            names = closure(fn, seeds[name])
            for node in ast.walk(fn):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "int"
                        and node.args and reads(node.args[0], names)):
                    key = (name, ast.get_source_segment(source, node))
                    if key in self.LEFT:
                        left.add(key)
                    else:
                        found.append("l.%d %s: %s" % (node.lineno, key[0], key[1]))
        self.assertEqual(found, [], "int() of an option, not through whole_setting")
        self.assertEqual(left, set(self.LEFT), "a LEFT entry the walk no longer finds")


class AnIsolatedPythonWritesNoBytecode(unittest.TestCase):
    """Stage B5's later item G-14 (Gate's R-892): -I makes a Python ignore its
    PYTHON* environment, PYTHONDONTWRITEBYTECODE among them, which the hard
    line sets for every child; so a Python started with -I and no -B writes
    .pyc files into the tree. Every list or tuple literal in the tree's tracked
    .py files that holds "-I", however it is split over lines, holds "-B" too.
    Its limit: literals only; an argument list built from variables, or a
    command line joined into one string, is not read."""

    @staticmethod
    def launches(source, name):
        """(line, holds -B) for every list or tuple literal holding "-I"."""
        found = []
        for node in ast.walk(ast.parse(source, filename=name)):
            if isinstance(node, (ast.List, ast.Tuple)):
                words = {e.value for e in node.elts
                         if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                if "-I" in words:
                    found.append((node.lineno, "-B" in words))
        return found

    def test_a_launch_split_over_lines_is_found(self):
        planted = ('import subprocess\n'
                   'subprocess.run([python,\n'
                   '                "-I",\n'
                   '                "-c", "pass"])\n')
        self.assertEqual(self.launches(planted, "planted.py"), [(2, False)])
        self.assertEqual(self.launches(planted.replace('"-I",', '"-I", "-B",'), "planted.py"),
                         [(2, True)])

    def test_every_isolated_python_launch_writes_no_bytecode(self):
        listed = subprocess.run(["git", "--no-optional-locks", "-C", ROOT, "ls-files", "*.py"],
                                capture_output=True, text=True)
        self.assertEqual(listed.returncode, 0, "git could not list the tracked files: " + listed.stderr)
        names = listed.stdout.split()
        self.assertTrue(names, "git listed no tracked .py files")
        bare, seen = [], 0
        for name in names:
            with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                found = self.launches(handle.read(), name)
            seen += len(found)
            bare += ["%s:%d" % (name, line) for line, has_b in found if not has_b]
        self.assertEqual(bare, [], "a Python started with -I and no -B")
        self.assertTrue(seen, "no -I launch found at all: the walk reads nothing")


if __name__ == "__main__":
    print("WHAT AN ENGINE READS OF A BODY IS DECLARED WHERE IT READS IT")
    unittest.main(verbosity=1)
