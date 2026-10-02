"""
A bridge hands back the field, and the study names which number of it.

    python tests/test_reductions.py

Roadmap stage 4. A solver's field holds more than one answer to "the stress in
this part" - the largest, the mean over a face, the value at the bolt hole -
and until this stage each bridge chose one on the way out, where nothing could
see it. Now the field comes back whole and a study names the number. What is
pinned here needs no solver: CalculiX's output is fake and labelled so, and a
probe is carried by the nearest-point stand-in `test_mesh_fields` uses.
`tests/check_calculix_field.py` does it with the real solver and the real mapper.

1. **A reduction is a named rule, held to what the field holds.** An amount has
   one number, its sum; a value has its largest, its smallest, its mean by
   volume or over a face, and its value at a place - which is a consistent
   carry onto one point, and refused outside the body.
2. **A goal names its number, and the compiler builds it where it is read.**
   The goal's answer comes from the block made for that number and from
   nothing else, and a goal on a value an engine answers on a mesh that names
   no number is refused.
3. **A tensor is values at places and nothing else.** No scalar port and no
   profile; a response may answer it without a number, and several fields
   share one mesh.
4. **CalculiX's fields are read as it wrote them.** The deck's mesh, its sets
   and faces, the .frd by column, a brick's volume from CalculiX, and a
   connection that still names a reduction told where the choice went.
5. **A mesh says what covers its faces**, and that is part of what it is.
"""

import math
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import g4blocks
import g4catalog
import g4compile
import g4engine
import g4gen
import g4mapping
import g4molecule
import g4native
import g4reduce
import g4regions
import g4study
import g4studytypes
import g4system
from g4meshfield import Mesh, MeshField, MeshFieldError
from g4system import Block, Port, mesh_port_name
from test_mesh_fields import FINE, NearestPoint, SIZE, kelvin_on, watts_on

Refused = (ValueError, g4system.SystemError)


# ---------------------------------------------------------------------------
# 1. A reduction is a named rule, held to what the field holds
# ---------------------------------------------------------------------------

def triangle_face():
    """A tetrahedron with a fifth point on its base, so the base's triangles differ in size.

    Cut into three tetrahedra that meet at that point, so every point is one a
    cell uses - a mesh refuses a point no cell does (second review of stage 5,
    F3) - and the base is covered by the same three triangles.
    """
    points = [(0, 0, 0), (2, 0, 0), (0, 1, 0), (0, 0, 1), (0.1, 0.1, 0)]
    return Mesh("Wedge", "body", points, "tetra",
                [[0, 1, 4, 3], [1, 2, 4, 3], [2, 0, 4, 3]],
                faces={"base": [0, 1, 2, 4]},
                face_cells={"base": [[0, 1, 4], [1, 2, 4], [2, 0, 4]]})


class AReductionIsANamedRule(unittest.TestCase):

    def test_every_rule_reads_one_way_whatever_way_it_was_typed(self):
        self.assertEqual(g4reduce.parse(" max ").text(), "max")
        self.assertEqual(g4reduce.parse("probe(1,2, 3)").text(),
                         "probe(1, 2, 3):linear-cell-interpolation")
        self.assertEqual(g4reduce.parse("surface_mean( inner )").text(),
                         "surface_mean(inner)")
        self.assertEqual(g4reduce.block_name("stress_vm", "Body", "probe(1,2,3)"),
                         g4reduce.block_name("stress_vm", "Body",
                                             "probe(1.0, 2.0, 3.0):linear-cell-interpolation"))

    def test_two_places_that_spell_alike_are_two_blocks(self):
        """Stripping punctuation alone would make these one name."""
        self.assertNotEqual(g4reduce.block_name("t", "B", "probe(1.5, 2, 3)"),
                            g4reduce.block_name("t", "B", "probe(1, 5.2, 3)"))

    def test_a_malformed_rule_is_refused_by_name(self):
        # "max(3)" was here until stage 7 made max(face) a rule: a face may be
        # named anything, so two faces in one bracket is what is malformed.
        for spec in ("median", "max(a, b)", "probe(1, 2)", "probe(1, 2, nan)",
                     "probe(1, 2, 3):spline", "mean:rbf", "surface_mean(a, b)",
                     "", None, 3):
            with self.subTest(spec=spec), self.assertRaises(g4reduce.ReductionError):
                g4reduce.parse(spec)

    def test_a_value_has_its_extremes_and_its_mean(self):
        field = kelvin_on(FINE)
        self.assertEqual(g4reduce.reduce(field, "max"), max(field.values))
        self.assertEqual(g4reduce.reduce(field, "min"), min(field.values))
        self.assertEqual(g4reduce.reduce(field, "volume_mean"), field.reduce())
        self.assertEqual(g4reduce.reduce(field, "mean"), field.reduce())

    def test_an_amount_has_only_its_sum(self):
        watts = watts_on(FINE)
        self.assertAlmostEqual(g4reduce.reduce(watts, "sum"), 100.0, places=9)
        for spec in ("max", "min", "mean", "volume_mean", "probe(0, 0, 0)",
                     "surface_mean(z+)"):
            with self.subTest(spec=spec), self.assertRaises(Refused):
                g4reduce.reduce(watts, spec)
        with self.assertRaises(Refused):
            g4reduce.reduce(kelvin_on(FINE), "sum")

    def test_a_tensor_is_not_made_one_number(self):
        mesh = FINE
        tensor = MeshField(mesh, [1.0] * (6 * len(mesh.points)), "local", "point", 6)
        with self.assertRaises(g4reduce.ReductionError) as caught:
            g4reduce.reduce(tensor, "volume_mean")
        self.assertIn("6 components", str(caught.exception))

    def test_a_mean_over_a_face_weighs_each_point_by_its_area(self):
        mesh = triangle_face()
        field = MeshField(mesh, [10.0, 20.0, 30.0, 999.0, 40.0], "local", "point")
        weights = mesh.facet_weights("base")
        self.assertAlmostEqual(math.fsum(weights.values()), 1.0, places=12)
        by_area = (10 * weights[0] + 20 * weights[1] + 30 * weights[2]
                   + 40 * weights[4]) / 1.0
        self.assertAlmostEqual(g4reduce.reduce(field, "surface_mean(base)"), by_area,
                               places=12)
        self.assertNotAlmostEqual(by_area, 25.0, places=3)   # counting points is not it

    def test_a_mean_over_a_face_needs_the_face_and_its_triangles(self):
        mesh = triangle_face()
        field = MeshField(mesh, [10.0, 20.0, 30.0, 999.0, 40.0], "local", "point")
        for spec, why in (("surface_mean", "Say which of its faces"),
                          ("surface_mean(top)", "does not give the facets")):
            with self.subTest(spec=spec), self.assertRaises(g4reduce.ReductionError) as caught:
                g4reduce.reduce(field, spec)
            self.assertIn(why, str(caught.exception))
        bare = Mesh("Wedge", "body", mesh.points, "tetra", [[0, 1, 2, 3]],
                    faces={"base": [0, 1, 2, 4]})
        with self.assertRaises(g4reduce.ReductionError):
            g4reduce.reduce(MeshField(bare, field.values, "local", "point"),
                            "surface_mean(base)")
        inside = MeshField(mesh, [5.0], "local", "cell")
        with self.assertRaises(g4reduce.ReductionError):
            g4reduce.reduce(inside, "surface_mean(base)")

    def test_a_surface_field_is_averaged_over_its_own_area(self):
        cloud = Mesh("Wall", "body", [(0, 0, 0), (1, 0, 0)], "vertex",
                     measures=[1.0, 3.0], support="face")
        field = MeshField(cloud, [100.0, 200.0], "local", "cell")
        self.assertEqual(g4reduce.reduce(field, "surface_mean"), 175.0)
        with self.assertRaises(g4reduce.ReductionError):
            g4reduce.reduce(field, "volume_mean")

    def test_a_probe_is_a_consistent_carry_onto_one_point(self):
        field = kelvin_on(FINE)
        corner = FINE.points[5]
        backend = NearestPoint()
        with g4mapping.use_backend(backend):
            value = g4reduce.reduce(field, f"probe({corner[0]}, {corner[1]}, {corner[2]})")
            again = g4reduce.reduce(field, f"probe({corner[0]}, {corner[1]}, {corner[2]})")
            self.assertEqual(len(backend.opened), 1, "the same probe opened twice")
            g4reduce.reduce(field, f"probe(0, 0, 0):rbf")
        self.assertEqual(value, field.values[5])
        self.assertEqual(again, value)
        asked = backend.opened[0]
        self.assertEqual(asked["target"]["points"], [list(corner)])
        self.assertEqual((asked["constraint"], asked["method"]),
                         ("consistent", "linear-cell-interpolation"))
        self.assertEqual(backend.opened[1]["method"], "rbf")

    def test_a_probe_outside_the_body_is_refused_before_anything_is_carried(self):
        backend = NearestPoint()
        with g4mapping.use_backend(backend):
            with self.assertRaises(g4reduce.ReductionError) as caught:
                g4reduce.reduce(kelvin_on(FINE), f"probe({SIZE * 5}, 0, 0)")
        self.assertIn("not in the body", str(caught.exception))
        self.assertEqual(backend.opened, [])

    def test_a_profile_keeps_its_words_and_has_no_places(self):
        with_measures = g4engine.Field([0, .5, 1], [300.0, 500.0], "local",
                                       measures=[1.0, 3.0])
        self.assertEqual(g4reduce.reduce(with_measures, "max"), 500.0)
        self.assertEqual(g4reduce.reduce(with_measures, "volume_mean"), 450.0)
        bare = g4engine.Field([0, .5, 1], [300.0, 500.0], "local")
        with self.assertRaises(g4reduce.ReductionError):
            g4reduce.reduce(bare, "volume_mean")
        for spec in ("probe(0, 0, 0)", "surface_mean(x+)"):
            with self.subTest(spec=spec), self.assertRaises(g4reduce.ReductionError):
                g4reduce.reduce(with_measures, spec)


# ---------------------------------------------------------------------------
# 2. A goal names its number, and the compiler builds it where it is read
# ---------------------------------------------------------------------------

class Thermometer(Block):
    """A value on a mesh, the same object each time unless told otherwise."""
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("t", "temperature", "K", rank="mesh_field", support="body",
                    frame="body"),)
    value = None

    def outputs(self, t, y, u):
        return {"t": self.value}


class Reads(Block):
    INPUTS = (Port("t", "temperature", "K"),)
    OUTPUTS = (Port("out", "temperature", "K"),)

    def outputs(self, t, y, u):
        return {"out": u["t"]}


def wall(goals):
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Wall", "shape": "box", "mother": "World", "unit": "m",
        "params": {"half_x": 0.05, "half_y": 0.25, "half_z": 0.25},
        "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "m",
        "material": "G4_Fe", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("Fe"), 1)], density=7.85)
    spec.regions["Wall"].temperature = 300.0
    study = g4study.Study("Heated wall")
    study.domains.append(g4study.Domain("heat", "stack_1d", where=["Wall"],
                                        params={"right_temperature": 300.0}))
    study.goals = goals
    study.open.append(g4study.Open(quantity="heat_source", where="Wall",
                                   answer=5000.0))
    study.schedule.update(t_end=2000.0, dt=500.0, integrator="ros2")
    return study, spec


def pellet_on_a_mesh(goal):
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": "Fuel", "shape": "tube", "mother": "World", "unit": "cm",
        "params": {"rmax": 0.41, "half_z": 0.63}, "pos": {"x": 0, "y": 0, "z": 0},
        "pos_unit": "cm", "material": "G4_WATER", "sensitive": True}]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Fuel"].mixture = g4molecule.Mixture(
        [(g4molecule.lookup("UO2"), 1)], density=10.4)
    study = g4study.Study("pellet")
    study.goals = [goal]
    study.open = [g4study.Open(quantity="heat_source", where="Fuel", answer=250.0)]
    study.engine_uses = [g4study.EngineUse(
        "meshfem", usage="per_step", produces=["temperature"],
        params={"config": "examples/engines/meshfem.json",
                "workdir": "tests/meshfem_runs"})]
    study.schedule.update(t_end=1, dt=1)
    return g4compile.compile_study(study, spec)


class AGoalNamesItsNumber(unittest.TestCase):

    def test_the_number_is_kept_with_the_goal_and_said_in_words(self):
        goal = g4study.Goal(quantity="stress_vm", where=["Body"], reduce="max")
        data = goal.to_dict()
        self.assertEqual(data["reduce"], "max")
        self.assertEqual(g4study.Goal.from_dict(data).reduce, "max")
        self.assertIn("largest value", goal.describe())
        # A goal that names none is the JSON it always was.
        self.assertNotIn("reduce", g4study.Goal(quantity="temperature").to_dict())

    def test_a_wire_takes_the_same_rules(self):
        self.assertEqual(g4system.Connection("a", "b", "c", "d",
                                             reduce="probe(0, 0, 0)").reduce,
                         "probe(0, 0, 0)")
        with self.assertRaises(g4system.SystemError):
            g4system.Connection("a", "b", "c", "d", reduce="median")
        model = g4system.System("wire")
        source, sink = Thermometer("source"), Reads("sink")
        source.value = kelvin_on(FINE)
        model.add(source)
        model.add(sink)
        model.connect("source", "t", "sink", "t", reduce="max")
        model.solver.update(t_end=1, dt=1)
        self.assertEqual(model.run().final("sink.out"), max(source.value.values))

    def test_a_reduction_block_makes_its_number_after_the_field(self):
        model = g4system.System("block")
        source = Thermometer("source")
        source.value = kelvin_on(FINE)
        model.add(source)
        model.add(g4blocks.Reduction("peak", {"how": "min", "rank": "mesh_field",
                                              "quantity": "temperature"}))
        model.connect("source", "t", "peak", "in")
        model.solver.update(t_end=1, dt=1)
        self.assertEqual(model.validate(), [])
        self.assertEqual(model.run().final("peak.out"), min(source.value.values))

    def test_a_block_reads_nothing_until_a_field_arrives(self):
        block = g4blocks.Reduction("r", {"how": "max"})
        block.configure()
        # And what it publishes beside its number since stage 7 - where the
        # largest value is - reads nothing either.
        self.assertEqual(block.outputs(0.0, [], {"in": None}),
                         {"out": 0.0, "at_x": 0.0, "at_y": 0.0, "at_z": 0.0,
                          "ties": 0.0})
        mean = g4blocks.Reduction("m", {"how": "volume_mean"})
        mean.configure()
        self.assertEqual(mean.outputs(0.0, [], {"in": None}), {"out": 0.0})
        with self.assertRaises(g4system.SystemError):
            g4blocks.Reduction("bad", {"how": "median"}).configure()

    def test_a_number_is_remembered_by_what_the_field_holds_not_by_the_block(self):
        block = g4blocks.Reduction("r", {"how": "max", "rank": "mesh_field",
                                         "quantity": "temperature"})
        block.configure()
        # What reduces a mesh field is `_on_a_mesh` since stage 7 (it answers
        # where the extreme is too); `_reduce` was, before.
        calls, real = [], g4reduce._on_a_mesh

        def counting(value, how, label):
            calls.append(how.text())
            return real(value, how, label)

        # Values no other test uses, so nothing another test remembered answers.
        field = MeshField(FINE, [312.25 + 1e4 * p[0] for p in FINE.points], "local",
                          "point")
        carried = dict(vars(block))
        with patch.object(g4reduce, "_on_a_mesh", counting):
            first = block.outputs(0, [], {"in": field})["out"]
            self.assertEqual(block.outputs(0, [], {"in": field})["out"], first)
            self.assertEqual(len(calls), 1, "the same values were reduced twice")
            warmer = field.with_values([v + 5.0 for v in field.values])
            self.assertEqual(block.outputs(0, [], {"in": warmer})["out"], first + 5.0)
            twin = MeshField(FINE, list(warmer.values), "local", "point")
            self.assertEqual(block.outputs(0, [], {"in": twin})["out"], first + 5.0)
            self.assertEqual(len(calls), 2, "the same numbers in another object "
                                            "are the same number")
            # Numbers changed behind the class are new numbers too.
            object.__setattr__(field, "values", tuple(v + 10.0 for v in field.values))
            self.assertEqual(block.outputs(0, [], {"in": field})["out"], first + 10.0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(vars(block), carried, "the block kept something between calls")

    def test_the_compiler_builds_the_number_a_goal_names(self):
        study, spec = wall([
            g4study.Goal(quantity="temperature", where=["Wall"], reduce="max"),
            g4study.Goal(quantity="temperature", where=["Wall"])])
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        name = g4reduce.block_name("temperature", "Wall", "max")
        self.assertEqual(plan.reductions, {("temperature", "Wall", "max"): name})
        wire = plan.model.connection_into(name, "in")
        self.assertEqual((wire.src, wire.src_port), ("model", "temperature.profile@Wall"))
        result = plan.run()
        nodes = [result.final(f"model:Wall:T{i}") for i in range(1, 11)]
        self.assertAlmostEqual(g4studytypes.goal_value(result, study.goals[0]),
                               max(nodes), places=9)
        self.assertAlmostEqual(g4studytypes.goal_value(result, study.goals[1]),
                               sum(nodes) / len(nodes), places=6)
        self.assertEqual(g4studytypes.series_for(result, "temperature", "Wall", "max"),
                         name + ".out")

    def test_a_named_number_is_never_read_from_another_signal(self):
        result = types.SimpleNamespace(data={"engine.temperature@Fuel": [1.0]})
        self.assertIsNone(g4studytypes.series_for(result, "temperature", "Fuel", "max"))
        self.assertEqual(g4studytypes.series_for(result, "temperature", "Fuel"),
                         "engine.temperature@Fuel")

    def test_a_value_on_a_mesh_must_be_asked_for_by_number(self):
        silent = pellet_on_a_mesh(g4study.Goal(quantity="temperature", where=["Fuel"]))
        self.assertTrue(any("does not say which number" in p for p in silent.problems),
                        silent.problems)
        named = pellet_on_a_mesh(g4study.Goal(quantity="temperature", where=["Fuel"],
                                              reduce="volume_mean"))
        self.assertTrue(named.wired(), named.problems)
        block = g4reduce.block_name("temperature", "Fuel", "volume_mean")
        wire = named.model.connection_into(block, "in")
        self.assertEqual(wire.src_port, mesh_port_name("temperature", "Fuel"))

    def test_an_amount_on_a_mesh_has_one_number_and_is_not_asked(self):
        published = {mesh_port_name("heat_source", "Body"),
                     mesh_port_name("temperature", "Body")}
        engine = types.SimpleNamespace(
            name="solver",
            output_spec=lambda name: Port(name, rank="mesh_field") if name in published else None)
        for quantity, refused in (("heat_source", False), ("temperature", True)):
            plan = types.SimpleNamespace(coupled=None, engines={"e": engine}, problems=[])
            g4compile._goal_names_no_number(
                plan, g4study.Goal(quantity=quantity, where=["Body"]), ["Body"])
            self.assertEqual(bool(plan.problems), refused, (quantity, plan.problems))

    def test_a_number_of_nothing_is_refused(self):
        study, spec = wall([g4study.Goal(quantity="stress_vm", where=["Wall"],
                                         reduce="max")])
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(any("nothing in this study publishes" in p
                            for p in plan.problems), plan.problems)
        study, spec = wall([g4study.Goal(quantity="temperature", where=["Wall"],
                                         reduce="median")])
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(any("not a reduction" in p for p in plan.problems), plan.problems)


# ---------------------------------------------------------------------------
# 3. A tensor is values at places and nothing else
# ---------------------------------------------------------------------------

class Stresses(g4engine.Adapter):
    ID, PRODUCES = "stresses", ("stress", "stress_vm")
    answer = None

    def mesh_outputs(self):
        return self.PRODUCES

    def evaluate(self, request, ctx=None):
        return self.answer


def tensor_response(mesh_key="m"):
    mesh = FINE.to_dict()
    count = len(FINE.points)
    return {"protocol": "g4exchange/1", "values": {}, "meshes": {"m": mesh},
            "mesh_fields": {
                "stress": {"Body": {"mesh": mesh_key, "values": [1.0] * (6 * count),
                                    "kind": "local", "location": "point",
                                    "components": 6, "body": "Body"}},
                "stress_vm": {"Body": {"mesh": mesh_key, "values": [2.0] * count,
                                       "kind": "local", "location": "point",
                                       "body": "Body"}}}}


class ATensorIsValuesAtPlaces(unittest.TestCase):

    def test_the_catalogue_says_how_many_numbers_a_value_is(self):
        self.assertEqual(g4catalog.quantity("stress").components, 6)
        self.assertEqual(g4catalog.quantity("stress_vm").components, 1)

    def test_an_engine_has_no_number_and_no_profile_for_a_tensor(self):
        block = g4engine.EngineBlock("solver", Stresses("s"), regions=["Body"],
                                     wants=[("stress", "Body"), ("stress_vm", "Body")])
        names = {p.name for p in block.output_specs()}
        self.assertEqual(names, {"stress.mesh@Body", "stress_vm@Body",
                                 "stress_vm.profile@Body", "stress_vm.mesh@Body"})

    def test_a_response_answers_a_tensor_on_a_shared_mesh(self):
        response = g4engine.Response.from_dict(tensor_response())
        self.assertFalse(response.errors, response.errors)
        stress = response.mesh_fields[("stress", "Body")]
        von_mises = response.mesh_fields[("stress_vm", "Body")]
        self.assertIs(stress.mesh, von_mises.mesh, "one mesh sent once is one Mesh")
        self.assertEqual(response.validate([("stress", "Body"), ("stress_vm", "Body")]), [])
        self.assertNotIn(("stress", "Body"), response.values)
        self.assertAlmostEqual(response.values[("stress_vm", "Body")], 2.0)
        broken = g4engine.Response.from_dict(tensor_response("elsewhere"))
        self.assertTrue(any("does not carry" in e for e in broken.errors), broken.errors)

    def test_the_engine_publishes_the_tensor_after_a_call(self):
        adapter = Stresses("s")
        adapter.answer = g4engine.Response.from_dict(tensor_response())
        block = g4engine.EngineBlock("solver", adapter, regions=["Body"],
                                     wants=[("stress", "Body"), ("stress_vm", "Body")])
        block.configure()
        out = block.advance(0.0, 1.0, {}, None)
        self.assertEqual(out["stress.mesh@Body"].components, 6)
        self.assertNotIn("stress@Body", out)
        self.assertAlmostEqual(out["stress_vm@Body"], 2.0)


# ---------------------------------------------------------------------------
# 4. CalculiX's fields are read as it wrote them
# ---------------------------------------------------------------------------

def frd_block(name, rows, width=10):
    lines = [f"  100CL  101 1.000000000           4                     0    1           {1 if width == 10 else 0}",
             f" -4  {name:<8}{len(next(iter(rows.values()))):>4}    1"]
    lines += [" -1" + f"{node:{width}d}" + "".join(f"{v:12.5E}" for v in values)
              for node, values in rows.items()]
    return "\n".join(lines + [" -3"])


# Fake CalculiX output, labelled as such.
TET_DECK = """** one tetrahedron, and a second set built from the first
*NODE, NSET=NALL
1, 1.0, 1.0, 1.0
2, 3.0, 1.0, 1.0
3, 1.0, 2.0, 1.0
4, 1.0, 1.0, 2.0
*ELEMENT, TYPE=C3D4, ELSET=SOLID
7, 1, 2, 3, 4
*ELSET, ELSET=ALSO
SOLID
*NSET, NSET=RANGE, GENERATE
1, 4, 1
*SURFACE, NAME=BASE, TYPE=ELEMENT
7, S1
*MATERIAL, NAME=STEEL
*ELASTIC
2e11, 0.3
*SOLID SECTION, ELSET=SOLID, MATERIAL=STEEL
*STEP
*STATIC
*CLOAD
4, 3, {{pressure:Body}}
*END STEP
"""

BRICK_DECK = """*NODE
1, 0, 0, 0
2, 10, 0, 0
3, 10, 10, 0
4, 0, 10, 0
5, 0, 0, 10
6, 10, 0, 10
7, 10, 10, 10
8, 0, 10, 10
*ELEMENT, TYPE=C3D8, ELSET=BRICK
1, 1, 2, 3, 4, 5, 6, 7,
8
*STEP
*STATIC
*END STEP
"""


def tet_request(wants):
    return g4engine.Request(wants, [g4engine.RegionSnapshot("Body", 1, 1, 1, 300)],
                            inputs={"pressure": {"Body": 5.0}}).to_dict()


class CalculiXFieldsAreReadAsWritten(unittest.TestCase):

    def test_the_frd_is_read_by_column_and_the_last_block_kept(self):
        text = "\n".join([
            "    2C                             4                                     1",
            " -1         1-1.00000E+00 2.00000E+00 3.00000E+00", " -3",
            frd_block("STRESS", {1: [9.0] * 6}),
            frd_block("STRESS", {1: [-1.5, -2.5, 3.0, 0.0, -4.0, 5.0], 12: [1.0] * 6}),
            frd_block("NDTEMP", {3: [300.0]}, width=5)])
        blocks = g4native.read_frd(text)
        self.assertEqual(blocks["STRESS"][1], [-1.5, -2.5, 3.0, 0.0, -4.0, 5.0])
        self.assertEqual(sorted(blocks["STRESS"]), [1, 12])
        self.assertEqual(blocks["NDTEMP"], {3: [300.0]})

    def test_the_deck_gives_its_sets_its_faces_and_refuses_generation(self):
        model = g4native.read_deck(TET_DECK)
        self.assertEqual(model["elsets"]["ALSO"], [7])
        self.assertEqual(model["nsets"]["RANGE"], [1, 2, 3, 4])
        self.assertEqual(model["surfaces"]["BASE"], [(7, 1)])
        self.assertEqual(g4native.read_deck(BRICK_DECK)["elements"][1],
                         ("C3D8", [1, 2, 3, 4, 5, 6, 7, 8]))
        with self.assertRaises(ValueError):
            g4native.read_deck("*NODE\n1, 0, 0, 0\n*NGEN, NSET=A\n1, 5\n")

    def test_the_bridge_asks_for_the_fields_and_answers_on_the_deck_mesh(self):
        rows = {1: [100.0, 0, 0, 0, 0, 0], 2: [0, 0, 0, 10.0, 0, 0],
                3: [50.0, 50.0, 50.0, 0, 0, 0], 4: [0.0] * 6}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            case = folder / "case.inp"
            case.write_text(TET_DECK)
            options = {"case": str(case), "origin": {"Body": [1.0, 1.0, 1.0]},
                       "length_unit": 0.5,
                       "outputs": {q: {"Body": {"set": "SOLID"}}
                                   for q in ("stress_vm", "stress", "displacement")}}

            def fake(argv, cwd, timeout):
                (cwd / "job.frd").write_text("\n".join([
                    frd_block("DISP", {n: [0.0, 3.0, 4.0] for n in rows}),
                    frd_block("STRESS", rows)]))
                return "CalculiX Version 2.23, fake"

            with patch.object(g4native, "run_command", fake):
                out = g4native.solve_calculix(
                    tet_request([("stress_vm", "Body"), ("stress", "Body"),
                                 ("displacement", "Body")]), options, folder)
            ran = (folder / "job.inp").read_text()
        self.assertIn("4, 3, 5\n", ran)
        self.assertIn("*NODE FILE\nU\n*EL FILE\nS\n*END STEP", ran)
        self.assertEqual(out["values"], {})
        answer = g4engine.Response.from_dict(dict(out, protocol="g4exchange/1"))
        self.assertFalse(answer.errors, answer.errors)
        von_mises = answer.mesh_fields[("stress_vm", "Body")]
        mesh = von_mises.mesh
        self.assertEqual(mesh.points[1], (1.0, 0.0, 0.0), "moved to the body's centre, in metres")
        self.assertAlmostEqual(mesh.measures[0], (2 * 1 * 1 / 6) * 0.125)
        self.assertEqual(sorted(mesh.faces), ["BASE"])
        self.assertEqual(mesh.face_cells["BASE"], ((0, 1, 2),))
        self.assertAlmostEqual(mesh.face_areas["BASE"], 0.5 * 1.0 * 0.5)
        for got, want in zip(von_mises.values, [100.0, 10 * 3 ** 0.5, 0.0, 0.0]):
            self.assertAlmostEqual(got, want, places=12)
        self.assertEqual(answer.mesh_fields[("stress", "Body")].values[:6],
                         (100.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertEqual(set(answer.mesh_fields[("displacement", "Body")].values), {5.0})
        self.assertAlmostEqual(answer.values[("stress_vm", "Body")],
                               (100.0 + 10 * 3 ** 0.5) / 4)

    def test_a_brick_holds_the_volume_calculix_printed(self):
        model = g4native.read_deck(BRICK_DECK)
        mesh, used = g4native.ccx_mesh(model, "BRICK", "Body", [5, 5, 5], 0.001,
                                       {1: 1000.0})
        self.assertEqual(mesh.cell_type, "hexahedron")
        self.assertAlmostEqual(mesh.measures[0], 1e-6)
        self.assertEqual(mesh.points[0], (-0.005, -0.005, -0.005))
        with self.assertRaises(ValueError):
            g4native.ccx_mesh(model, "BRICK", "Body", [0, 0, 0], 1.0, {})

    def test_a_quadratic_element_is_refused(self):
        deck = TET_DECK.replace("TYPE=C3D4", "TYPE=C3D10")
        with self.assertRaises(ValueError) as caught:
            g4native.ccx_mesh(g4native.read_deck(deck), "SOLID", "Body", [0, 0, 0], 1, {})
        self.assertIn("mid-side", str(caught.exception))

    def test_a_connection_that_reduces_is_told_where_the_choice_went(self):
        adapter = g4native.CalculixAdapter("ccx")
        usable, why = adapter.check({
            "origin": {"Body": [0, 0, 0]},
            "outputs": {"stress_vm": {"Body": {"set": "BODY", "reduction": "max"}}}}, False)
        self.assertFalse(usable)
        self.assertIn('"reduce": "max"', why)
        usable, why = adapter.check(
            {"outputs": {"stress_vm": {"Body": {"set": "BODY"}}}}, False)
        self.assertFalse(usable)
        self.assertIn("origin", why)
        self.assertEqual(adapter.mesh_outputs(), g4native.CalculixAdapter.PRODUCES)


def foam_case(root, end="2", p_on_walls="type zeroGradient;", binary=False):
    """Two hexahedral cells in a row, written the way OpenFOAM writes a case."""
    def write(relative, klass, body):
        path = Path(root, relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        fmt = "binary" if binary else "ascii"
        path.write_text("/* banner */\nFoamFile\n{\n    format      %s;\n    class       %s;\n}\n"
                        "// * * //\n%s\n" % (fmt, klass, body), encoding="utf-8")

    points = [(x, y, z) for z in (0, 1) for y in (0, 1) for x in (0, 1, 2)]
    p = lambda x, y, z: x + 3 * y + 6 * z                          # noqa: E731
    faces = [[p(1, 0, 0), p(1, 1, 0), p(1, 1, 1), p(1, 0, 1)],     # internal
             [p(2, 0, 0), p(2, 1, 0), p(2, 1, 1), p(2, 0, 1)],     # outlet
             [p(0, 0, 0), p(0, 0, 1), p(0, 1, 1), p(0, 1, 0)],     # inlet
             [0, 1, 7, 6], [1, 2, 8, 7], [3, 9, 10, 4], [4, 10, 11, 5],
             [0, 3, 4, 1], [1, 4, 5, 2], [6, 7, 10, 9], [7, 8, 11, 10]]
    owner = [0, 1, 0, 0, 1, 0, 1, 0, 1, 0, 1]
    write("constant/polyMesh/points", "vectorField", "%d\n(\n%s\n)" % (
        len(points), "\n".join("(%g %g %g)" % q for q in points)))
    write("constant/polyMesh/faces", "faceList", "%d\n(\n%s\n)" % (
        len(faces), "\n".join("4(%s)" % " ".join(map(str, f)) for f in faces)))
    write("constant/polyMesh/owner", "labelList", "%d\n(\n%s\n)" % (
        len(owner), "\n".join(map(str, owner))))
    write("constant/polyMesh/boundary", "polyBoundaryMesh",
          "3\n(\n outlet\n {\n  type patch;\n  inGroups 1(patch);\n  nFaces 1;\n  startFace 1;\n }\n"
          " inlet\n {\n  type patch;\n  nFaces 1;\n  startFace 2;\n }\n"
          " walls\n {\n  type wall;\n  nFaces 8;\n  startFace 3;\n }\n)")
    write(f"{end}/p", "volScalarField",
          "dimensions [0 2 -2 0 0 0 0];\ninternalField nonuniform List<scalar> \n2\n(\n10\n30\n)\n;\n"
          "boundaryField\n{\n outlet { type zeroGradient; }\n inlet { type fixedValue; value uniform 5; }\n"
          " walls { %s }\n}" % p_on_walls)
    write(f"{end}/phi", "surfaceScalarField",
          "internalField nonuniform List<scalar> 1(2.5);\nboundaryField\n{\n"
          " outlet { type calculated; value nonuniform List<scalar> 1(0.004); }\n"
          " inlet { type calculated; value uniform -0.004; }\n"
          " walls { type calculated; value nonuniform List<scalar> 8(0 0 0 0 0 0 0 0); }\n}")
    write(f"{end}/U", "volVectorField",
          "internalField uniform (1 0 -2);\nboundaryField\n{\n outlet { type zeroGradient; }\n"
          " inlet { type fixedValue; value uniform (3 4 0); }\n walls { type noSlip; }\n}")


class OpenFOAMPatchesAreReadAsWritten(unittest.TestCase):
    """Fake OpenFOAM output, labelled as such."""

    def test_the_case_mesh_and_a_face_are_read(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            foam = g4native.read_foam_mesh(root)
        self.assertEqual((len(foam["points"]), len(foam["faces"]), len(foam["owner"])),
                         (12, 11, 11))
        self.assertEqual(foam["patches"], {"outlet": (1, 1), "inlet": (2, 1), "walls": (3, 8)})
        centre, area = g4native.face_geometry(foam["points"], foam["faces"][1])
        self.assertEqual((centre, area), ([2.0, 0.5, 0.5], 1.0))

    def test_a_patch_value_where_written_and_its_cells_value_where_zero_gradient(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            foam = g4native.read_foam_mesh(root)
            self.assertEqual(g4native.read_foam_patch(root, "2", "p", "walls", foam),
                             [10.0, 30.0] * 4)
            self.assertEqual(g4native.read_foam_patch(root, "2", "p", "inlet", foam), [5.0])
            self.assertEqual(g4native.read_foam_patch(root, "2", "phi", "outlet", foam), [0.004])
            self.assertEqual(g4native.read_foam_patch(root, "2", "U", "outlet", foam),
                             [(1.0, 0.0, -2.0)])
            with self.assertRaises(ValueError) as caught:
                g4native.read_foam_patch(root, "2", "U", "walls", foam)
            self.assertIn("noSlip", str(caught.exception))

    def test_the_bridge_answers_on_the_patch_and_the_app_makes_the_number(self):
        with tempfile.TemporaryDirectory() as root:
            source, run = Path(root, "case"), Path(root, "run")
            for name in ("0", "constant", "system"):
                (source / name).mkdir(parents=True)
            run.mkdir()
            options = {"case": str(source), "end_time": 2, "commands": [["icoFoam"]],
                       "origin": {"Body": [1.0, 0.5, 0.5]},
                       "outputs": {
                           "mass_flow": {"Body": {"field": "phi", "patch": "outlet",
                                                  "kind": "total", "scale": 1000}},
                           "pressure": {"Body": {"field": "p", "patch": "walls",
                                                 "kind": "local"}}}}

            def fake(argv, cwd, timeout):
                foam_case(cwd)

            request = g4engine.Request([("mass_flow", "Body"), ("pressure", "Body")],
                                       [g4engine.RegionSnapshot("Body", 1, 1, 1, 300)]).to_dict()
            with patch.object(g4native, "run_command", fake):
                out = g4native.solve_openfoam(request, options, run)
        self.assertEqual(out["values"], {})
        answer = g4engine.Response.from_dict(dict(out, protocol="g4exchange/1"))
        self.assertFalse(answer.errors, answer.errors)
        flow = answer.mesh_fields[("mass_flow", "Body")]
        self.assertEqual((flow.mesh.support, flow.kind, flow.values), ("face", "total", (4.0,)))
        self.assertEqual(flow.mesh.points[0], (1.0, 0.0, 0.0))
        self.assertEqual(answer.values[("mass_flow", "Body")], 4.0)
        self.assertAlmostEqual(answer.values[("pressure", "Body")], 20.0)

    def test_a_case_that_did_not_reach_its_end_or_is_binary_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root, end="1")
            with self.assertRaises(ValueError) as caught:
                g4native._final_time(root, 2.0)
            self.assertIn("before the configured final solver time", str(caught.exception))
        with tempfile.TemporaryDirectory() as root:
            foam_case(root, binary=True)
            with self.assertRaises(ValueError) as caught:
                g4native.read_foam_mesh(root)
            self.assertIn("writeFormat ascii", str(caught.exception))

    def test_a_patch_output_says_what_its_faces_hold_and_where_the_body_is(self):
        adapter = g4native.OpenFOAMAdapter("foam")
        base = {"commands": [["icoFoam"]]}
        usable, why = adapter.check(dict(base, origin={"Body": [0, 0, 0]}, outputs={
            "mass_flow": {"Body": {"field": "phi", "patch": "outlet"}}}), True)
        self.assertFalse(usable)
        self.assertIn("never guessed", why)
        usable, why = adapter.check(dict(base, outputs={
            "mass_flow": {"Body": {"field": "phi", "patch": "outlet", "kind": "total"}}}), True)
        self.assertFalse(usable)
        self.assertIn("origin", why)
        self.assertEqual(adapter.mesh_support("mass_flow"), "face")


class FakeCell:
    def __init__(self, ident):
        self.id = ident


class TwoSlabs:
    """A geometry of two cells split at z = 0.5 cm, the way OpenMC answers `find`."""

    def find(self, point):
        if not 0.0 <= point[2] <= 1.0:
            return [object()]
        return [object(), FakeCell(100 if point[2] < 0.5 else 101)]


class Cells(g4engine.Adapter):
    ID, NEEDS, PRODUCES = "cells", ("temperature",), ("k_eff",)

    def mesh_inputs(self):
        return ("temperature",)

    def mesh_as_given(self):
        return ("temperature",)


class AFieldReachesCellsWhereItIs(unittest.TestCase):
    """A reader that holds cells rather than a mesh takes the field as it arrives."""

    fake_openmc = types.SimpleNamespace(Cell=FakeCell)

    def test_each_cell_takes_the_mean_by_volume_of_the_mesh_inside_it(self):
        field = MeshField(FINE, [300.0 + 1e4 * p[2] for p in FINE.points], "local",
                          "point", body="Box")
        model = types.SimpleNamespace(geometry=TwoSlabs())
        means, outside = g4native.cell_means(self.fake_openmc, model, field.to_dict(),
                                             [100, 101], [0.0, 0.0, 0.5], "t")
        expected = {100: [0.0, 0.0], 101: [0.0, 0.0]}
        for index, cell in enumerate(FINE.cells):
            z = sum(FINE.points[i][2] for i in cell) / 4 * 100 + 0.5
            slot = expected[100 if z < 0.5 else 101]
            slot[0] += sum(field.values[i] for i in cell) / 4 * FINE.measures[index]
            slot[1] += FINE.measures[index]
        self.assertEqual(outside, 0.0)
        for got, cell in zip(means, (100, 101)):
            self.assertAlmostEqual(got, expected[cell][0] / expected[cell][1], places=9)
        self.assertLess(means[0], 300.0)
        self.assertGreater(means[1], 300.0)

    def test_a_cell_with_nothing_in_it_or_an_amount_is_refused(self):
        model = types.SimpleNamespace(geometry=TwoSlabs())
        field = kelvin_on(FINE)
        with self.assertRaises(ValueError) as caught:
            g4native.cell_means(self.fake_openmc, model, field.to_dict(),
                                [100, 101, 102], [0.0, 0.0, 0.5], "t")
        self.assertIn("[102]", str(caught.exception))
        with self.assertRaises(ValueError):
            g4native.cell_means(self.fake_openmc, model, watts_on(FINE).to_dict(),
                                [100, 101], [0.0, 0.0, 0.5], "t")
        _means, outside = g4native.cell_means(self.fake_openmc, model, field.to_dict(),
                                              [100, 101], [0.0, 0.0, 0.8], "t")
        self.assertGreater(outside, 0.0)

    def test_openmc_takes_a_temperature_on_a_mesh_only_where_it_names_cells(self):
        with_cells = g4native.OpenMCAdapter("x", {"regions": {"Fuel": {"cells": [1, 2]}}})
        self.assertEqual(with_cells.mesh_as_given(), ("temperature",))
        without = g4native.OpenMCAdapter("x", {"regions": {"Fuel": {"material_id": 1}}})
        self.assertEqual(without.mesh_inputs(), ())
        self.assertEqual((with_cells.mesh_kind("heat_source"),
                          with_cells.mesh_kind("neutron_flux")), ("total", "local"))

    def test_an_engine_that_takes_a_field_as_given_holds_no_mesh(self):
        block = g4engine.EngineBlock("engine_cells_per_step", Cells("c"), regions=["Body"])
        port = mesh_port_name("temperature", "Body")
        self.assertIn(port, {p.name for p in block.input_specs()})
        self.assertIsNone(block.input_mesh(port))

    def test_a_map_into_a_reader_that_holds_no_mesh_is_refused(self):
        port = mesh_port_name("temperature", "Body")
        producer = types.SimpleNamespace(
            name="solver", output_specs=lambda: [Port(port, "temperature", rank="mesh_field")])
        consumer = g4engine.EngineBlock("engine_cells_per_step", Cells("c"), regions=["Body"])
        for params, refused in (({"map": {"temperature": "consistent:rbf"}}, True), ({}, False)):
            connected = []
            use = g4study.EngineUse("cells", params=params)
            plan = types.SimpleNamespace(
                engines={"a": producer, "b": consumer}, problems=[],
                study=types.SimpleNamespace(engine_uses=[use]),
                model=types.SimpleNamespace(connect=lambda *a, **k: connected.append(k)))
            g4compile._wire_mesh_input(plan, consumer, consumer.input_spec(port))
            self.assertEqual(bool(plan.problems), refused, plan.problems)
            self.assertEqual(connected, [] if refused else [{"map": None}])


# ---------------------------------------------------------------------------
# 5. A mesh says what covers its faces
# ---------------------------------------------------------------------------

class AMeshSaysWhatCoversItsFaces(unittest.TestCase):

    def test_the_triangles_of_a_face_are_part_of_what_the_mesh_is(self):
        covered = triangle_face()
        bare = Mesh("Wedge", "body", covered.points, "tetra", [[0, 1, 2, 3]],
                    faces={"base": [0, 1, 2, 4]})
        self.assertFalse(covered.same(bare))
        again = Mesh.from_dict(covered.to_dict())
        self.assertTrue(again.same(covered))
        self.assertEqual(again.face_cells, covered.face_cells)

    def test_a_triangle_off_its_face_is_refused(self):
        wrong = Mesh("Wedge", "body", triangle_face().points, "tetra", [[0, 1, 2, 3]],
                     faces={"base": [0, 1, 2]}, face_cells={"base": [[0, 1, 3]]})
        self.assertTrue(any("not on that face" in p for p in wrong.problems()))
        orphan = Mesh("Wedge", "body", triangle_face().points, "tetra", [[0, 1, 2, 3]],
                      face_cells={"top": [[0, 1, 3]]})
        self.assertTrue(orphan.problems())

    def test_a_meshed_body_carries_the_triangles_of_each_face(self):
        try:
            import gmsh  # noqa: F401
        except ImportError:
            self.skipTest("gmsh is not installed here")
        import g4volmesh
        body = g4volmesh.Body.from_volume({"name": "Pin", "shape": "tube", "unit": "cm",
                                           "params": {"rmax": 0.4, "half_z": 0.6}})
        body.mesh(size=0.0015)
        mesh = body.to_mesh()
        self.assertEqual(sorted(mesh.face_cells), sorted(mesh.faces))
        side = math.fsum(mesh.facet_weights("side").values())
        self.assertAlmostEqual(side / mesh.face_areas["side"], 1.0, delta=0.02)
        self.assertTrue(g4volmesh.Body.from_mesh(mesh).to_mesh().same(mesh))


# ---------------------------------------------------------------------------
# 6. What the stage 4 review found (problems_stage4.md), pinned
# ---------------------------------------------------------------------------

ALIKE = ("Body-A", "Body_A")


class TwoBodiesAlike(Block):
    """Two bodies whose names differ only in punctuation, at 300 K and 900 K."""
    FEEDTHROUGH = "none"
    OUTPUTS = tuple(Port(mesh_port_name("temperature", body), "temperature", "K",
                         rank="mesh_field") for body in ALIKE)

    def outputs(self, t, y, u):
        return {mesh_port_name("temperature", body): MeshField(
            Mesh(body, "body", [(0, 0, 0)], "vertex", measures=[1]), [value], "local")
            for body, value in zip(ALIKE, (300.0, 900.0))}


def alike_plan(goals):
    model = g4system.System("two bodies spelled alike")
    producer = TwoBodiesAlike("solver")
    model.add(producer)
    plan = types.SimpleNamespace(model=model, coupled=None, engines={"e": producer},
                                 study=types.SimpleNamespace(goals=goals),
                                 problems=[], reductions={})
    g4compile._wire_goal_reductions(plan)
    return plan


def two_walls():
    config = g4gen.default_config()
    config["volumes"] = [{
        "name": name, "shape": "box", "mother": "World", "unit": "m",
        "params": {"half_x": 0.05, "half_y": 0.25, "half_z": 0.25},
        "pos": {"x": x, "y": 0, "z": 0}, "pos_unit": "m",
        "material": "G4_Fe", "sensitive": True}
        for name, x in (("Wall-A", -1.0), ("Wall_A", 1.0))]
    spec = g4regions.SystemSpec.from_config(config)
    for name in ("Wall-A", "Wall_A"):
        spec.regions[name].mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.85)
        spec.regions[name].temperature = 300.0
    study = g4study.Study("Two walls spelled alike")
    study.domains.append(g4study.Domain("heat", "stack_1d", where=["Wall-A", "Wall_A"],
                                        params={"right_temperature": 300.0}))
    study.goals = [g4study.Goal(quantity="temperature", where=[name], reduce="max")
                   for name in ("Wall-A", "Wall_A")]
    study.goals.append(g4study.Goal(quantity="temperature", where=["Wall-A", "Wall_A"],
                                    reduce="max"))
    study.open += [g4study.Open(quantity="heat_source", where="Wall-A", answer=2000.0),
                   g4study.Open(quantity="heat_source", where="Wall_A", answer=20000.0)]
    study.schedule.update(t_end=2000.0, dt=500.0, integrator="ros2")
    return study, spec


class TwoBodiesSpelledAlikeAreTwoNumbers(unittest.TestCase):
    """F1: a name made safe for a block must not be what decides two numbers are one."""

    def test_each_body_reads_its_own_number(self):
        goals = [g4study.Goal(quantity="temperature", where=[body], reduce="max")
                 for body in ALIKE]
        plan = alike_plan(goals)
        self.assertEqual(plan.problems, [])
        self.assertEqual(len(plan.reductions), 2, plan.reductions)
        self.assertEqual(len(set(plan.reductions.values())), 2)
        result = plan.model.run(t_end=1, dt=1)
        self.assertEqual([g4studytypes.goal_value(result, goal) for goal in goals],
                         [300.0, 900.0])
        spanning = g4study.Goal(quantity="temperature", where=list(ALIKE), reduce="max")
        self.assertEqual(g4studytypes.goal_value(result, spanning), 900.0)

    def test_the_same_number_asked_twice_is_one_block(self):
        goals = [g4study.Goal(quantity="temperature", where=["Body-A"], reduce="max"),
                 g4study.Goal(quantity="temperature", where=["Body-A"], reduce=" max ")]
        plan = alike_plan(goals)
        self.assertEqual(plan.problems, [])
        blocks = [n for n in plan.model.blocks if n.startswith("reduce_")]
        self.assertEqual(len(blocks), 1, blocks)

    def test_a_name_that_holds_another_number_is_refused_not_shared(self):
        goals = [g4study.Goal(quantity="temperature", where=[body], reduce="max")
                 for body in ALIKE]
        with patch.object(g4reduce, "block_name",
                          lambda quantity, region, spec: "reduce_one_name"):
            plan = alike_plan(goals)
        self.assertTrue(any("already holds a different number" in p
                            for p in plan.problems), plan.problems)

    def test_a_stated_number_reaches_the_body_it_was_stated_for(self):
        """Found writing the acceptance test below: constants collided the same way."""
        model = g4system.System("constants")
        first = g4compile._constant_named(model, "stated_heat_source_Wall_A", 2000.0)
        second = g4compile._constant_named(model, "stated_heat_source_Wall_A", 20000.0)
        again = g4compile._constant_named(model, "stated_heat_source_Wall_A", 20000.0)
        self.assertEqual(first, "stated_heat_source_Wall_A")
        self.assertNotEqual(second, first)
        self.assertEqual(again, second)
        self.assertEqual([model.blocks[n].p("value") for n in (first, second)],
                         [2000.0, 20000.0])

    def test_identity_is_the_names_as_written(self):
        self.assertNotEqual(g4reduce.identity("temperature", "Body-A", "max"),
                            g4reduce.identity("temperature", "Body_A", "max"))
        self.assertNotEqual(g4reduce.block_name("temperature", "Body-A", "max"),
                            g4reduce.block_name("temperature", "Body_A", "max"))
        self.assertEqual(g4reduce.identity("t", "B", "probe(1,2,3)"),
                         g4reduce.identity("t", "B", "probe(1.0, 2, 3):linear-cell-interpolation"))

    def test_a_saved_study_reopened_reads_each_wall_its_own(self):
        study, spec = two_walls()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "walls.json")
            study.save(path, spec)
            opened = g4study.Study.load(path)
        plan = g4compile.compile_study(opened, opened.spec())
        self.assertTrue(plan.wired(), plan.problems)
        self.assertEqual(len(set(plan.reductions.values())), 2, plan.reductions)
        result = plan.run()
        hottest = {name: max(result.final(f"model:{name}:T{i}") for i in range(1, 11))
                   for name in ("Wall-A", "Wall_A")}
        self.assertGreater(hottest["Wall_A"], hottest["Wall-A"] + 1.0)
        for goal, name in zip(opened.goals, ("Wall-A", "Wall_A")):
            self.assertAlmostEqual(g4studytypes.goal_value(result, goal), hottest[name],
                                   places=9)
        self.assertAlmostEqual(g4studytypes.goal_value(result, opened.goals[2]),
                               hottest["Wall_A"], places=9)


def moved(root, time, name, shift=0.0, rename=None):
    """Write polyMesh/`name` into a time directory, changed from constant's."""
    source = Path(root, "constant", "polyMesh", name).read_text(encoding="utf-8")
    if shift:
        source = source.replace("\n(", "\n@", 1)
        source = re.sub(g4native._FOAM_TRIPLE,
                        lambda m: "(%r %s %s)" % (float(m[1]) + shift, m[2], m[3]), source)
        source = source.replace("\n@", "\n(", 1)
    if rename:
        source = source.replace(*rename)
    target = Path(root, time, "polyMesh", name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")


class AFieldIsOnTheMeshOfItsOwnTime(unittest.TestCase):
    """F2: fields at the final time sit on the mesh as it stood then. Fake output."""

    def outlet_centre(self, root, time):
        foam = g4native.read_foam_mesh(root, time)
        start, _size = foam["patches"]["outlet"]
        return g4native.face_geometry(foam["points"], foam["faces"][start])[0], foam

    def test_a_static_mesh_is_constants(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            centre, foam = self.outlet_centre(root, "2")
        self.assertEqual(centre, [2.0, 0.5, 0.5])
        self.assertEqual(foam["instance"], {"points": "constant", "faces": "constant"})

    def test_points_moved_at_the_final_time_are_used(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            moved(root, "2", "points", shift=10.0)
            centre, foam = self.outlet_centre(root, "2")
        self.assertEqual(centre, [12.0, 0.5, 0.5])
        self.assertEqual(foam["instance"]["points"], "2")

    def test_an_earlier_move_holds_and_a_later_one_does_not(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            moved(root, "1", "points", shift=10.0)
            moved(root, "3", "points", shift=100.0)
            centre, foam = self.outlet_centre(root, "2")
        self.assertEqual(centre, [12.0, 0.5, 0.5])
        self.assertEqual(foam["instance"]["points"], "1")

    def test_a_topology_change_brings_its_own_faces_and_patches(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            for name in ("faces", "owner"):
                moved(root, "1", name)
            moved(root, "1", "boundary", rename=(" outlet\n", " exit\n"))
            foam = g4native.read_foam_mesh(root, "2")
            before = g4native.read_foam_mesh(root, "0.5")
        self.assertIn("exit", foam["patches"])
        self.assertNotIn("outlet", foam["patches"])
        self.assertEqual(foam["instance"]["faces"], "1")
        self.assertIn("outlet", before["patches"])

    def test_a_compressed_mesh_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            foam_case(root)
            Path(root, "2", "polyMesh").mkdir(parents=True)
            Path(root, "2", "polyMesh", "points.gz").write_bytes(b"\x1f\x8b")
            with self.assertRaises(ValueError) as caught:
                g4native.read_foam_mesh(root, "2")
        self.assertIn("writeCompression", str(caught.exception))

    def test_the_bridge_answers_where_the_final_mesh_is(self):
        with tempfile.TemporaryDirectory() as root:
            source, run = Path(root, "case"), Path(root, "run")
            for name in ("0", "constant", "system"):
                (source / name).mkdir(parents=True)
            run.mkdir()

            def fake(argv, cwd, timeout):
                foam_case(cwd)
                moved(cwd, "2", "points", shift=10.0)

            options = {"case": str(source), "end_time": 2, "commands": [["mockSolver"]],
                       "origin": {"Body": [0, 0, 0]},
                       "outputs": {"pressure": {"Body": {"field": "p", "patch": "outlet",
                                                         "kind": "local"}}}}
            request = g4engine.Request([("pressure", "Body")],
                                       [g4engine.RegionSnapshot("Body", 1, 1, 1, 300)]).to_dict()
            with patch.object(g4native, "run_command", fake):
                out = g4native.solve_openfoam(request, options, run)
        answer = g4engine.Response.from_dict(dict(out, protocol="g4exchange/1"))
        self.assertFalse(answer.errors, answer.errors)
        self.assertEqual(answer.mesh_fields[("pressure", "Body")].mesh.points[0],
                         (12.0, 0.5, 0.5))
        self.assertTrue(any("points from 2/polyMesh" in line for line in answer.log),
                        answer.log)


if __name__ == "__main__":
    loaded = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=1).run(loaded)
    if outcome.wasSuccessful():
        print("\nONE NUMBER, NAMED")
    sys.exit(0 if outcome.wasSuccessful() else 1)
