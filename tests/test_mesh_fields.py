"""
Values on a mesh, and a wire that will not carry them between meshes unasked.

    python tests/test_mesh_fields.py

Roadmap stage 3. A profile is cells along one line through a body; what a
finite-element or Monte Carlo code computes is values at places in the body,
on a mesh of its own. A port now carries that as a third rank, and what is
pinned here needs no solver and no preCICE - where values have to be carried
between two meshes a nearest-point stand-in does it, because what is under
test is the bus. `tests/check_mesh_exchange.py` puts the real mapper between
two real solvers.

1. **A mesh field is a value that knows its mesh.** It says what geometry it
   discretises, in which frame, how much body each cell holds and whether its
   values are amounts or values at places, and refuses to be used when any of
   that is missing or contradicts the coordinates.
2. **A wire between two meshes of one body names its mapping.** Values arrive
   whole on the mesh they left. Where the reader holds a different mesh they
   are carried onto it only by the mapping the wire names, only under a
   constraint that fits their kind, only between two meshes of one object in
   one frame - and what the carry left open lands on the result's balances.
3. **The machinery treats a mesh field as a value.** It survives a restart
   record, is recorded as a field, is required when it is required, is checked
   before it is reduced, and an iterate on another mesh is refused.
4. **Engines publish and take values on a mesh.** An engine that meshes a body
   for itself says which mesh, is sent the values on exactly that mesh, and is
   refused if it answers on another; the compiler refuses two engines with a
   mesh at each end and no mapping named.
"""

import json
import math
import os
import pathlib
import subprocess
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks  # noqa: F401  (registers the block types)
import g4catalog
import g4compile
import g4engine
import g4mapping
import g4meshfield
import g4system
from g4meshfield import Mesh, MeshField, MeshFieldError
from g4system import Block, Port, mesh_port_name

SIZE = 0.01
# A unit cube in six tetrahedra that share its long diagonal; corner c has
# bit 0 for x, bit 1 for y and bit 2 for z.
KUHN = ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7),
        (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7))


def cube(n, geometry="Box", frame="body"):
    """A 1 cm cube cut into n x n x n small cubes of six tetrahedra each."""
    step = SIZE / n
    index, points = {}, []
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                index[(i, j, k)] = len(points)
                points.append((i * step - SIZE / 2, j * step - SIZE / 2,
                               k * step - SIZE / 2))
    cells = []
    for k in range(n):
        for j in range(n):
            for i in range(n):
                corner = [index[(i + (c & 1), j + (c >> 1 & 1), k + (c >> 2 & 1))]
                          for c in range(8)]
                cells.extend([corner[a] for a in tet] for tet in KUHN)
    return Mesh(geometry, frame, points, "tetra", cells, name=f"{n}^3 cubes")


COARSE, FINE = cube(1), cube(2)


def watts_on(mesh, total=100.0):
    """An uneven heat source: more towards +x, summing to `total`."""
    raw = [1.0 + 50.0 * (p[0] + SIZE / 2) for p in mesh.points]
    scale = total / math.fsum(raw)
    return MeshField(mesh, [r * scale for r in raw], "total", "point", body="Box")


def kelvin_on(mesh):
    return MeshField(mesh, [300.0 + 1e4 * p[0] for p in mesh.points], "local",
                     "point", body="Box")


# ---------------------------------------------------------------------------
# A stand-in mapper, for the bus alone
# ---------------------------------------------------------------------------

def _d2(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))


class NearestPoint:
    """Nearest point and nothing more. Not a mapper anyone should use."""

    def __init__(self):
        self.opened = []
        self.services = []

    def open(self, spec):
        self.opened.append(spec)
        service = NearestService(spec)
        self.services.append(service)
        return service


class NearestService:
    def __init__(self, spec):
        source = spec["source"]["points"]
        target = spec["target"]["points"]
        self.constraint = spec["constraint"]
        self.size = len(target)
        self.for_target = [min(range(len(source)), key=lambda i: _d2(source[i], t))
                           for t in target]
        self.for_source = [min(range(len(target)), key=lambda j: _d2(s, target[j]))
                           for s in source]
        self.calls = 0
        self.closed = False

    def map(self, columns):
        self.calls += 1
        out = []
        for column in columns:
            if self.constraint == "conservative":
                carried = [0.0] * self.size
                for i, value in enumerate(column):
                    carried[self.for_source[i]] += value
            else:
                carried = [column[i] for i in self.for_target]
            out.append(carried)
        return out

    def describe(self):
        return "nearest point (a test stand-in)"

    def close(self):
        self.closed = True


# ---------------------------------------------------------------------------
# Small blocks
# ---------------------------------------------------------------------------

class Heater(Block):
    """Publishes a heat source on a mesh of its own - the same object each time."""
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("heat", "heat_source", "W", rank="mesh_field",
                    support="body", frame="body"),)
    value = None

    def outputs(self, t, y, u):
        return {"heat": self.value}


class Solid(Block):
    """Takes heat on the mesh it holds, and says how much arrived."""
    INPUTS = (Port("heat", "heat_source", "W", rank="mesh_field",
                   support="body", frame="body", required=True),)
    OUTPUTS = (Port("received", "heat_source", "W"),)
    holds = None
    seen = None

    def input_mesh(self, name):
        return self.holds if name == "heat" else None

    def outputs(self, t, y, u):
        self.seen = u["heat"]
        return {"received": -1.0 if self.seen is None else self.seen.reduce()}


class Total(Block):
    INPUTS = (Port("heat", "heat_source", "W"),)
    OUTPUTS = (Port("out", "heat_source", "W"),)

    def outputs(self, t, y, u):
        return {"out": u["heat"]}


def heated(value, holds=None, **wire):
    model = g4system.System("mesh")
    heater, solid = Heater("heater"), Solid("solid")
    heater.value, solid.holds = value, holds
    model.add(heater)
    model.add(solid)
    model.connect("heater", "heat", "solid", "heat", **wire)
    return model, solid


# ---------------------------------------------------------------------------
# 1. A mesh field is a value that knows its mesh
# ---------------------------------------------------------------------------

class AMeshFieldIsAValue(unittest.TestCase):

    def test_a_sound_mesh_measures_itself(self):
        self.assertEqual(FINE.problems(), [])
        self.assertAlmostEqual(FINE.total_measure(), SIZE ** 3, delta=1e-18)
        self.assertAlmostEqual(math.fsum(FINE.point_measures()), SIZE ** 3,
                               delta=1e-18)

    def test_an_amount_sums_and_a_value_averages_by_measure(self):
        self.assertAlmostEqual(watts_on(FINE).reduce(), 100.0, places=12)
        # A temperature linear in x averages to its value at the centre.
        self.assertAlmostEqual(kelvin_on(FINE).reduce(), 300.0, places=9)
        with self.assertRaises(MeshFieldError):
            kelvin_on(FINE).reduced("sum")
        with self.assertRaises(MeshFieldError):
            watts_on(FINE).reduced("max")

    def test_what_is_missing_or_contradictory_is_refused_by_name(self):
        n = len(FINE.points)
        cases = {
            "do not fit": MeshField(FINE, [1.0] * 3, "total", "point"),
            "'total' or 'local'": MeshField(FINE, [1.0] * n, "amount", "point"),
            "name the geometry": MeshField(Mesh("", "body", FINE.points, "tetra",
                                                FINE.cells), [1.0] * n,
                                           "total", "point"),
            "name its frame": MeshField(Mesh("Box", "", FINE.points, "tetra",
                                             FINE.cells), [1.0] * n,
                                        "total", "point"),
            "describe different cells": MeshField(
                Mesh("Box", "body", COARSE.points, "tetra", COARSE.cells[:1],
                     measures=[1.0]), [1.0], "total", "cell"),
            "state each cell's measure": MeshField(
                Mesh("Box", "body", [(0, 0, 0)], "vertex"), [1.0], "total", "cell"),
            "every value must be finite": MeshField(FINE, [float("nan")] * n,
                                                    "total", "point"),
            "fill a volume": MeshField(Mesh("Box", "body", COARSE.points, "tetra",
                                            COARSE.cells, support="face"),
                                       [1.0] * 8, "total", "point"),
        }
        for words, field in cases.items():
            with self.subTest(words):
                trouble = field.problems()
                self.assertTrue(trouble, words)
                self.assertIn(words, "; ".join(trouble))

    def test_a_mesh_is_known_by_what_it_is_not_what_it_is_called(self):
        again = cube(2)
        self.assertTrue(FINE.same(again))
        self.assertFalse(FINE.same(COARSE))
        self.assertFalse(FINE.same(cube(2, frame="world")))
        back = MeshField.from_dict(json.loads(json.dumps(watts_on(FINE).to_dict())))
        self.assertTrue(back.mesh.same(FINE))
        self.assertEqual(back.values, watts_on(FINE).values)

    def test_a_cloud_is_a_mesh_of_places_with_stated_measures(self):
        cloud = Mesh("Box", "body", [(0, 0, 0), (0.001, 0, 0)], "vertex",
                     measures=[2e-9, 6e-9])
        value = MeshField(cloud, [300.0, 700.0], "local", "cell", body="Box")
        self.assertAlmostEqual(value.reduce(), 600.0, places=9)

    def test_a_map_says_its_constraint_and_its_method(self):
        self.assertEqual(g4meshfield.parse_map("scaled-consistent:rbf"),
                         ("scaled-consistent", "rbf"))
        for bad in ("rbf", "consistent", "consistent:linear", "exact:rbf", 3):
            with self.subTest(bad), self.assertRaises(MeshFieldError):
                g4meshfield.parse_map(bad)
        with self.assertRaises(g4system.SystemError):
            g4system.Connection("a", "b", "c", "d", map="rbf")


# ---------------------------------------------------------------------------
# 2. A wire between two meshes of one body names its mapping
# ---------------------------------------------------------------------------

class AWireBetweenTwoMeshesNamesItsMapping(unittest.TestCase):

    def test_on_the_same_mesh_it_arrives_whole(self):
        field = watts_on(FINE)
        model, solid = heated(field, holds=FINE)
        result = model.run(t_end=1, dt=1)
        self.assertIs(solid.seen, field)
        self.assertEqual(result.final("solid.received"), field.reduce())
        self.assertEqual(result.balances, {})

    def test_to_a_reader_without_a_mesh_it_arrives_whole(self):
        field = watts_on(COARSE)
        model, solid = heated(field, holds=None)
        model.run(t_end=1, dt=1)
        self.assertIs(solid.seen, field)

    def test_onto_a_different_mesh_with_no_mapping_named_it_is_refused(self):
        model, _solid = heated(watts_on(COARSE), holds=FINE)
        with g4mapping.use_backend(NearestPoint()):
            with self.assertRaises(g4system.SystemError) as caught:
                model.run(t_end=1, dt=1)
        self.assertIn("map=", str(caught.exception))

    def test_a_named_mapping_carries_it_and_the_ledger_keeps_the_residual(self):
        field = watts_on(COARSE)
        model, solid = heated(field, holds=FINE, map="conservative:nearest-neighbor")
        backend = NearestPoint()
        with g4mapping.use_backend(backend):
            result = model.run(t_end=3, dt=1)
        self.assertEqual(len(backend.services), 1)
        # Arrived on the reader's own mesh, at its points, the sum unchanged.
        self.assertTrue(solid.seen.mesh.same(FINE))
        self.assertEqual(solid.seen.location, "point")
        self.assertAlmostEqual(result.final("solid.received"), 100.0, places=12)
        transfer = solid.seen.transfer
        self.assertEqual(transfer["constraint"], "conservative")
        self.assertEqual(transfer["backend"], "nearest point (a test stand-in)")
        # The same value on the same wire is carried once, not once per look.
        self.assertEqual(backend.services[0].calls, 1)
        name = "solid.heat.transfer_balance"
        self.assertIn(name, result.balances)
        self.assertLess(result.balances[name], 1e-15)
        self.assertIn("mapping", result.provenance)
        # And the service went when the run did.
        self.assertTrue(backend.services[0].closed)

    def test_a_density_is_scaled_so_its_integral_holds(self):
        field = watts_on(COARSE)
        model, solid = heated(field, holds=FINE,
                              map="scaled-consistent:nearest-neighbor")
        with g4mapping.use_backend(NearestPoint()):
            result = model.run(t_end=1, dt=1)
        self.assertAlmostEqual(result.final("solid.received"), 100.0, places=11)
        self.assertIsNotNone(solid.seen.transfer["scale"])
        self.assertNotEqual(solid.seen.transfer["scale"], 1.0)

    def test_the_constraint_has_to_fit_what_the_values_are(self):
        for value, spec, words in (
                (watts_on(COARSE), "consistent:nearest-neighbor", "amounts"),
                (kelvin_on(COARSE), "conservative:nearest-neighbor", "sum of"),
                (watts_on(COARSE), "consistent:linear-cell-interpolation",
                 "amounts")):
            with self.subTest(spec):
                model, _solid = heated(value, holds=FINE, map=spec)
                with g4mapping.use_backend(NearestPoint()):
                    with self.assertRaises(g4system.SystemError) as caught:
                        model.run(t_end=1, dt=1)
                self.assertIn(words, str(caught.exception))

    def test_two_meshes_of_two_objects_are_not_mapped_into_each_other(self):
        for other, words in ((cube(2, geometry="Lid"), "geometry"),
                             (cube(2, frame="world"), "frame")):
            with self.subTest(words):
                model, _solid = heated(watts_on(COARSE), holds=other,
                                       map="conservative:nearest-neighbor")
                with g4mapping.use_backend(NearestPoint()):
                    with self.assertRaises(g4system.SystemError) as caught:
                        model.run(t_end=1, dt=1)
                self.assertIn(words, str(caught.exception))

    def test_a_field_in_another_frame_than_its_port_is_refused(self):
        model, _solid = heated(watts_on(cube(1, frame="world")), holds=None)
        with self.assertRaises(g4system.SystemError) as caught:
            model.run(t_end=1, dt=1)
        self.assertIn("frame", str(caught.exception))

    def test_wires_that_would_have_to_invent_a_rule_are_refused(self):
        model = g4system.System("wires")
        model.add(Heater("heater"))
        model.add(Total("total"))
        model.connect("heater", "heat", "total", "heat")
        self.assertTrue(any("reduce=" in e for e in model.errors()))
        model.disconnect("total", "heat")
        model.connect("heater", "heat", "total", "heat", map="conservative:rbf")
        self.assertTrue(any("names map=" in e for e in model.errors()))

        class Shaped(Block):
            INPUTS = (Port("heat", "heat_source", "W", rank="profile"),)
        model = g4system.System("profile")
        model.add(Heater("heater"))
        model.add(Shaped("shaped"))
        model.connect("heater", "heat", "shaped", "heat")
        self.assertTrue(any("projection" in e for e in model.errors()))

    def test_a_named_reduction_makes_one_number_of_it(self):
        heater = Heater("heater")
        heater.value = watts_on(FINE)
        model = g4system.System("reduced")
        model.add(heater)
        model.add(Total("total"))
        model.connect("heater", "heat", "total", "heat", reduce="sum")
        self.assertEqual(model.errors(), [])
        result = model.run(t_end=1, dt=1)
        self.assertAlmostEqual(result.final("total.out"), 100.0, places=12)

    def test_with_no_mapper_here_it_is_unavailable_not_wrong(self):
        model, _solid = heated(watts_on(COARSE), holds=FINE,
                               map="conservative:rbf")
        before = g4mapping._precice
        g4mapping.close_all()
        g4mapping._precice = g4mapping.PreciceBackend(
            config=pathlib.Path(HERE) / "no_such_precice.json")
        try:
            with self.assertRaises(g4system.Unavailable):
                model.run(t_end=1, dt=1)
        finally:
            g4mapping._precice = before


# ---------------------------------------------------------------------------
# 3. The machinery treats a mesh field as a value
# ---------------------------------------------------------------------------

class AMeshFieldMovesThroughTheMachinery(unittest.TestCase):

    def test_it_survives_a_restart_record(self):
        field = watts_on(FINE)
        packed = json.loads(json.dumps(g4system._packed({"held": field})))
        back = g4system._unpacked(packed)["held"]
        self.assertIsInstance(back, MeshField)
        self.assertTrue(back.mesh.same(FINE))
        self.assertEqual(back.values, field.values)

    def test_it_is_recorded_as_a_field(self):
        field = kelvin_on(FINE)
        heater = Heater("heater")
        heater.value = field
        model = g4system.System("recorded")
        model.add(heater)
        result = model.run(t_end=2, dt=1)
        self.assertIn("heater.heat", result.field_names())
        self.assertIs(result.field_series("heater.heat")[-1][1], field)
        # A volume fraction is a question a mesh field can answer. Until stage
        # 7 it was weighted by each point's lumped share, and read a quarter
        # here where the linear field is over 300 K in exactly half the cube.
        # Now each cell counts whole by the mean of its corners
        # (`g4meshfield.over`, the rule g4viz drew by), and the bracket beside
        # it - cells wholly over, cells partly over - holds the exact half.
        self.assertAlmostEqual(result.fraction_above("heater.heat", 300.0), 0.5,
                               places=12)
        measure, low, high, whole = g4meshfield.over(field, 300.0)
        self.assertLessEqual(low / whole, 0.5)
        self.assertGreaterEqual(high / whole, 0.5)
        # ...and where it is hottest is a place in the body: the +x face,
        # nine points holding 350 K exactly.
        when, place, value = result.hottest("heater.heat")
        self.assertEqual((value, place.ties, place.location), (350.0, 9, "point"))
        self.assertAlmostEqual(place.at[0], 0.005, places=15)
        self.assertEqual(when, result.field_series("heater.heat")[0][0])

    def test_a_required_one_has_to_arrive(self):
        model, _solid = heated(None, holds=FINE)
        with self.assertRaises(g4system.SystemError) as caught:
            model.run(t_end=1, dt=1)
        self.assertIn("required", str(caught.exception))

    def test_a_reduction_checks_the_field_first(self):
        heater = Heater("heater")
        heater.value = MeshField(FINE, [float("nan")] * len(FINE.points), "total",
                                 "point", body="Box")
        model = g4system.System("malformed")
        model.add(heater)
        model.add(Total("total"))
        model.connect("heater", "heat", "total", "heat", reduce="sum")
        with self.assertRaises(g4system.SystemError) as caught:
            model.run(t_end=1, dt=1)
        self.assertIn("finite", str(caught.exception))

    def test_iterates_settle_on_one_mesh_and_are_refused_across_two(self):
        rank = g4system.RANKS["mesh_field"]
        old, new = kelvin_on(FINE), kelvin_on(FINE).scaled(1.01)
        self.assertAlmostEqual(rank.change(old, new), 0.01 / 1.01, places=12)
        blended = rank.relax(old, new, 0.5)
        self.assertAlmostEqual(blended.values[0], old.values[0] * 1.005, places=9)
        for other, words in ((kelvin_on(COARSE), "different mesh"),
                             (watts_on(FINE), "kind")):
            with self.subTest(words), self.assertRaises(g4system.SystemError) as caught:
                rank.change(old, other)
            self.assertIn(words, str(caught.exception))

    def test_the_transfer_residual_is_a_balance_the_catalog_knows(self):
        quantity = g4catalog.QUANTITIES["transfer_balance"]
        self.assertTrue(quantity.balance)

    def test_the_value_types_import_without_numpy(self):
        # A solver worker unpacks mesh fields under the solver's own Python.
        code = (
            "import sys, importlib.abc\n"
            "class Block(importlib.abc.MetaPathFinder):\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name.split('.')[0] in ('numpy', 'scipy'):\n"
            "            raise ImportError('blocked ' + name)\n"
            "sys.meta_path.insert(0, Block())\n"
            f"sys.path.insert(0, {ROOT!r})\n"
            "import g4meshfield, g4mapping, g4engine\n"
            "print('imported')\n")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True,
                              text=True, timeout=120)
        self.assertIn("imported", done.stdout, done.stderr[-800:])


# ---------------------------------------------------------------------------
# 4. Engines publish and take values on a mesh
# ---------------------------------------------------------------------------

class Tallies(g4engine.Adapter):
    """Heat on a mesh of its own, the way a Monte Carlo mesh tally reports it."""
    ID = "tallies"
    PRODUCES = ("heat_source",)
    answer_on = COARSE
    total = 100.0

    def mesh_outputs(self):
        return ("heat_source",)

    def evaluate(self, request, ctx=None):
        response = g4engine.Response(values={("heat_source", "Box"): self.total})
        response.mesh_fields = {("heat_source", "Box"):
                                watts_on(self.answer_on, self.total)}
        return response


class Conducts(g4engine.Adapter):
    """Takes heat on the mesh it solves on, and keeps what it was sent."""
    ID = "conducts"
    PRODUCES = ("temperature",)
    NEEDS = ("heat_source",)
    solves_on = FINE
    answer_on = None

    def __init__(self, name, params=None):
        super().__init__(name, params)
        self.requests = []

    def mesh_inputs(self):
        return ("heat_source",)

    def mesh_outputs(self):
        return ("temperature",)

    def mesh_for(self, region, geometry):
        return self.solves_on

    def evaluate(self, request, ctx=None):
        self.requests.append(request)
        heat = request.mesh_fields["heat_source"]["Box"]
        response = g4engine.Response(
            values={("temperature", "Box"): 300.0 + heat.reduce()})
        response.mesh_fields = {("temperature", "Box"):
                                kelvin_on(self.answer_on or request.meshes["Box"])}
        return response


def engines(conducts=None, **wire):
    model = g4system.System("engines")
    source = g4engine.EngineBlock("tallies", Tallies("tallies"), regions=["Box"],
                                  wants=[("heat_source", "Box")])
    conducts = conducts or Conducts("conducts")
    sink = g4engine.EngineBlock("conducts", conducts, regions=["Box"],
                                wants=[("temperature", "Box")])
    model.add(source)
    model.add(sink)
    model.connect("tallies", "heat_source@Box", "conducts", "heat_source@Box")
    model.connect("tallies", mesh_port_name("heat_source", "Box"), "conducts",
                  mesh_port_name("heat_source", "Box"), **wire)
    return model, sink, conducts


class EnginesPublishAndTakeMeshes(unittest.TestCase):

    def test_ports_exist_only_where_an_adapter_can_fill_them(self):
        block = g4engine.EngineBlock("plain", g4engine.Adapter("plain"),
                                     regions=["Box"], wants=[("temperature", "Box")])
        self.assertFalse(any(p.rank == "mesh_field" for p in block.output_specs()))
        _model, sink, _c = engines(map="conservative:nearest-neighbor")
        ranks = {p.name: p.rank for p in sink.input_specs() + sink.output_specs()}
        self.assertEqual(ranks[mesh_port_name("heat_source", "Box")], "mesh_field")
        self.assertEqual(ranks[mesh_port_name("temperature", "Box")], "mesh_field")

    def test_an_engine_is_sent_the_values_on_the_mesh_it_said_it_solves_on(self):
        model, sink, conducts = engines(map="conservative:nearest-neighbor")
        with g4mapping.use_backend(NearestPoint()):
            result = model.run(t_end=1, dt=1)
        request = conducts.requests[-1]
        sent = request.meshes["Box"]
        self.assertTrue(sent.same(FINE))
        heat = request.mesh_fields["heat_source"]["Box"]
        self.assertTrue(heat.mesh.same(sent))
        self.assertAlmostEqual(heat.reduce(), 100.0, places=12)
        # What went over the wire as JSON is what a worker would read back.
        wire = json.loads(json.dumps(request.to_dict()))
        self.assertTrue(Mesh.from_dict(wire["meshes"]["Box"]).same(FINE))
        # And its own answer on that mesh is published and recorded.
        port = f"conducts.{mesh_port_name('temperature', 'Box')}"
        self.assertTrue(result.field_series(port)[-1][1].mesh.same(FINE))
        self.assertIn("conducts.heat_source.mesh@Box.transfer_balance",
                      result.balances)

    def test_an_engine_that_answers_on_another_mesh_is_refused(self):
        conducts = Conducts("conducts")
        conducts.answer_on = COARSE
        model, _sink, _c = engines(conducts=conducts,
                                   map="conservative:nearest-neighbor")
        with g4mapping.use_backend(NearestPoint()):
            with self.assertRaises(g4system.SystemError) as caught:
                model.run(t_end=1, dt=1)
        self.assertIn("different one", str(caught.exception))

    def test_an_amount_that_disagrees_with_its_number_is_refused(self):
        response = g4engine.Response(values={("heat_source", "Box"): 90.0})
        response.mesh_fields = {("heat_source", "Box"): watts_on(COARSE, 100.0)}
        problems = response.validate([("heat_source", "Box")])
        self.assertTrue(any("sums to" in p for p in problems), problems)

    def test_a_response_carries_mesh_fields_as_json(self):
        data = {"values": {"heat_source": {"Box": 100.0}},
                "mesh_fields": {"heat_source": {"Box": watts_on(COARSE).to_dict()}}}
        response = g4engine.Response.from_dict(json.loads(json.dumps(data)))
        self.assertEqual(response.errors, [])
        self.assertTrue(response.mesh_fields[("heat_source", "Box")].mesh.same(COARSE))

    def test_the_compiler_refuses_two_meshes_and_no_mapping(self):
        def plan_with(params):
            model = g4system.System("compiled")
            source = g4engine.EngineBlock("tallies", Tallies("tallies"),
                                          regions=["Box"],
                                          wants=[("heat_source", "Box")])
            sink = g4engine.EngineBlock(g4compile._ident("engine:conducts"),
                                        Conducts("conducts"), regions=["Box"],
                                        wants=[("temperature", "Box")])
            model.add(source)
            model.add(sink)
            use = types.SimpleNamespace(id="engine:conducts", params=params)
            plan = types.SimpleNamespace(
                model=model, engines={"engine:tallies": source,
                                      "engine:conducts": sink},
                study=types.SimpleNamespace(engine_uses=[use]), problems=[])
            spec = sink.input_spec(mesh_port_name("heat_source", "Box"))
            g4compile._wire_mesh_input(plan, sink, spec)
            return plan, sink
        plan, sink = plan_with({})
        self.assertTrue(any("map" in p for p in plan.problems), plan.problems)
        self.assertIsNone(plan.model.connection_into(
            sink.name, mesh_port_name("heat_source", "Box")))
        plan, sink = plan_with({"map": {"heat_source": "scaled-consistent:rbf"}})
        self.assertEqual(plan.problems, [])
        wire = plan.model.connection_into(sink.name,
                                          mesh_port_name("heat_source", "Box"))
        self.assertEqual(wire.map, "scaled-consistent:rbf")


# ---------------------------------------------------------------------------
# 5. What the stage 3 review found (problems_stage3.md, 15 September 2026)
# ---------------------------------------------------------------------------

SPEC = "conservative:nearest-neighbor"


def cloud(measures, points=((0.0, 0.0, 0.0), (0.001, 0.0, 0.0))):
    return Mesh("Box", "body", points, "vertex", measures=measures)


NEAR_THE_SECOND = ((0.0008, 0.0, 0.0), (0.0009, 0.0, 0.0))
BETWEEN = ((0.0001, 0.0, 0.0), (0.0009, 0.0, 0.0))


class AMeshIsEverythingAValueOnItDependsOn(unittest.TestCase):
    """F1. Two clouds at the same places, holding different amounts of body."""

    def test_stated_measures_are_part_of_what_a_mesh_is(self):
        a, b = cloud([1e-9, 1e-9]), cloud([1e-9, 9e-9])
        self.assertFalse(a.same(b))
        self.assertTrue(a.same(cloud([1e-9, 1e-9])))
        self.assertNotEqual(repr(a), repr(b))

    def test_so_are_its_named_faces_and_their_areas(self):
        faces = {"x-": [0, 2, 4, 6], "x+": [1, 3, 5, 7]}
        plain = Mesh("Box", "body", COARSE.points, "tetra", COARSE.cells)
        named = Mesh("Box", "body", COARSE.points, "tetra", COARSE.cells,
                     faces=faces)
        self.assertTrue(plain.same(COARSE))
        self.assertFalse(plain.same(named))
        self.assertFalse(named.same(Mesh("Box", "body", COARSE.points, "tetra",
                                         COARSE.cells,
                                         faces={"x-": [0, 2, 4], "x+": [1, 3, 5, 7]})))
        self.assertFalse(named.same(Mesh("Box", "body", COARSE.points, "tetra",
                                         COARSE.cells, faces=faces,
                                         face_areas={"x-": 1e-4})))
        # The same sets in another order, under another label, are the same mesh.
        self.assertTrue(named.same(Mesh("Box", "body", COARSE.points, "tetra",
                                        COARSE.cells,
                                        faces={"x+": [7, 5, 3, 1], "x-": [6, 4, 2, 0]},
                                        name="another label")))

    def test_a_stated_measure_counts_even_inside_the_tolerance(self):
        nudged = [m * (1 + 1e-9) for m in COARSE.measures]
        other = Mesh("Box", "body", COARSE.points, "tetra", COARSE.cells,
                     measures=nudged)
        self.assertEqual(other.problems(), [])
        self.assertFalse(other.same(COARSE))

    def test_an_iterate_whose_measures_moved_is_not_reported_as_settled(self):
        old = MeshField(cloud([1e-9, 1e-9]), [300.0, 600.0], "local", "cell")
        new = MeshField(cloud([1e-9, 9e-9]), [300.0, 600.0], "local", "cell")
        self.assertNotEqual(old.reduce(), new.reduce())
        with self.assertRaises(g4system.SystemError) as caught:
            g4system.RANKS["mesh_field"].change(old, new)
        self.assertIn("different mesh", str(caught.exception))

    def test_a_reader_holding_the_other_cloud_is_not_handed_the_first(self):
        field = MeshField(cloud([1e-9, 1e-9]), [10.0, 20.0], "total", "point",
                          body="Box")
        held = cloud([1e-9, 9e-9])
        model, _solid = heated(field, holds=held)
        with g4mapping.use_backend(NearestPoint()):
            with self.assertRaises(g4system.SystemError) as caught:
                model.run(t_end=1, dt=1)
        self.assertIn("map=", str(caught.exception))
        model, solid = heated(field, holds=held, map=SPEC)
        with g4mapping.use_backend(NearestPoint()):
            model.run(t_end=1, dt=1)
        self.assertTrue(solid.seen.mesh.same(held))
        self.assertEqual(solid.seen.mesh.measures, (1e-9, 9e-9))
        self.assertAlmostEqual(solid.seen.reduce(), 30.0, places=12)


class ACarryIsOfTheValuesNotOfTheObject(unittest.TestCase):
    """F2. A field whose numbers change under the same object."""

    def setUp(self):
        self.source = cloud([1e-9, 1e-9])
        self.target = cloud([1e-9, 1e-9], BETWEEN)

    def watts(self, values):
        return MeshField(self.source, values, "total", "point", body="Box")

    def test_a_field_and_its_mesh_cannot_be_changed_in_place(self):
        field = self.watts([10.0, 20.0])
        named = Mesh("Box", "body", COARSE.points, "tetra", COARSE.cells,
                     faces={"x-": [0]}, face_areas={"x-": 1e-4})
        with self.assertRaises(TypeError):
            field.values[0] = 100.0
        for owner, name, value in ((field, "values", [100.0, 200.0]),
                                   (field, "kind", "local"),
                                   (field, "transfer", {}),
                                   (self.source, "points", ()),
                                   (self.source, "_stated", (1.0, 1.0))):
            with self.subTest(name), self.assertRaises(AttributeError):
                setattr(owner, name, value)
        with self.assertRaises(TypeError):
            self.source.points[0] = (1.0, 0.0, 0.0)
        with self.assertRaises(TypeError):
            named.faces["x-"] = (1,)
        with self.assertRaises(TypeError):
            named.face_areas["x-"] = 1.0

    def test_new_values_on_the_same_wire_are_carried_again(self):
        backend = NearestPoint()
        with g4mapping.use_backend(backend):
            first = g4mapping.map_field(self.watts([10.0, 20.0]), self.target,
                                        SPEC, label="wire")
            second = g4mapping.map_field(self.watts([100.0, 200.0]), self.target,
                                         SPEC, label="wire")
            self.assertEqual(backend.services[0].calls, 2)
        self.assertIsNot(first, second)
        self.assertAlmostEqual(first.reduce(), 30.0, places=12)
        self.assertAlmostEqual(second.reduce(), 300.0, places=12)
        self.assertEqual(second.transfer["left"], 300.0)
        self.assertEqual(second.transfer["arrived"], 300.0)

    def test_even_numbers_changed_behind_the_class_are_noticed(self):
        field = self.watts([10.0, 20.0])
        with g4mapping.use_backend(NearestPoint()):
            first = g4mapping.map_field(field, self.target, SPEC, label="wire")
            object.__setattr__(field, "values", (100.0, 200.0))
            second = g4mapping.map_field(field, self.target, SPEC, label="wire")
        self.assertAlmostEqual(first.reduce(), 30.0, places=12)
        self.assertAlmostEqual(second.reduce(), 300.0, places=12)
        self.assertEqual(second.transfer["arrived"], 300.0)

    def test_the_same_values_are_carried_once(self):
        backend = NearestPoint()
        with g4mapping.use_backend(backend):
            first = g4mapping.map_field(self.watts([10.0, 20.0]), self.target,
                                        SPEC, label="wire")
            again = g4mapping.map_field(self.watts([10.0, 20.0]), self.target,
                                        SPEC, label="wire")
            self.assertEqual(backend.services[0].calls, 1)
        self.assertIs(first, again)

    def test_what_comes_back_cannot_be_changed_either(self):
        with g4mapping.use_backend(NearestPoint()):
            mapped = g4mapping.map_field(self.watts([10.0, 20.0]), self.target,
                                         SPEC, label="wire")
        with self.assertRaises(TypeError):
            mapped.values[0] = 0.0
        with self.assertRaises(TypeError):
            mapped.transfer["residual"] = 1.0

    def test_a_value_copies_as_itself_and_pickles_as_what_it_is(self):
        import copy
        import pickle
        with g4mapping.use_backend(NearestPoint()):
            mapped = g4mapping.map_field(self.watts([10.0, 20.0]), self.target,
                                         SPEC, label="wire")
        self.assertIs(copy.deepcopy(mapped), mapped)
        back = pickle.loads(pickle.dumps(mapped))
        self.assertEqual(back.digest(), mapped.digest())
        self.assertEqual(back.transfer["arrived"], mapped.transfer["arrived"])


class AScaledCarryNeedsAnIntegralToScaleBy(unittest.TestCase):
    """F3. A signed field whose parts cancel."""

    SCALED = "scaled-consistent:nearest-neighbor"

    def carry(self, values, components=1, kind="total", spec=None,
              target=NEAR_THE_SECOND):
        field = MeshField(cloud([1e-9, 1e-9]), values, kind, "point",
                          components=components, body="Box")
        with g4mapping.use_backend(NearestPoint()):
            return g4mapping.map_field(field, cloud([1e-9, 1e-9], target),
                                       spec or self.SCALED, label="signed")

    def refused(self, *args, **kwargs):
        with self.assertRaises(g4mapping.MappingError) as caught:
            self.carry(*args, **kwargs)
        return str(caught.exception)

    def test_a_zero_net_integral_is_refused_not_divided_by(self):
        self.assertIn("cancel", self.refused([-1.0, 1.0]))

    def test_so_is_a_net_integral_that_almost_cancels(self):
        self.assertIn("cancel", self.refused([-1.0, 1.001]))

    def test_a_scale_that_would_turn_it_inside_out_is_refused(self):
        # Net positive where it left; negative everywhere the interpolation
        # put it, because both target points are nearest the negative one.
        self.assertIn("inside out", self.refused([3.0, -1.0]))

    def test_a_vector_is_judged_one_component_at_a_time(self):
        message = self.refused([1.0, -1.0, 2.0, 1.0, 1.0, 2.0], components=3)
        self.assertIn("component y", message)

    def test_a_distribution_of_one_sign_is_still_scaled_exactly(self):
        mapped = self.carry([1.0, 3.0])
        self.assertAlmostEqual(mapped.reduce(), 4.0, places=12)
        self.assertNotEqual(mapped.transfer["scale"], 1.0)

    def test_a_field_of_zeros_carries_zeros(self):
        mapped = self.carry([0.0, 0.0])
        self.assertEqual(mapped.values, (0.0, 0.0))
        self.assertEqual(mapped.transfer["scale"], 1.0)
        self.assertIn("+0.000 %", g4mapping._said(mapped.transfer))

    def test_the_other_constraints_carry_a_signed_field(self):
        summed = self.carry([-1.0, 1.0], spec=SPEC, target=BETWEEN)
        self.assertEqual(summed.values, (-1.0, 1.0))
        self.assertEqual(summed.transfer["residual"], 0.0)
        valued = self.carry([-5.0, 5.0], kind="local",
                            spec="consistent:nearest-neighbor")
        self.assertEqual(valued.values, (5.0, 5.0))

    def test_a_scale_of_zero_never_reaches_the_diagnostics(self):
        said = g4mapping._said({"constraint": "scaled-consistent",
                                "method": "rbf", "backend": "test",
                                "residual": 0.0, "scale": 0.0})
        self.assertIn("undefined", said)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=1).result
    if result.wasSuccessful():
        print("\nMESH FIELDS CARRY THE WATT")
    sys.exit(0 if result.wasSuccessful() else 1)
