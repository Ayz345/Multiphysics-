"""A stated interface that a one-temperature or profile heat method would not cross is refused (core finding F-3, R-162).

heat.lumped and heat.stack_1d conduct across the contacts found in the shapes, and the shapes find none between two CAD parts.
The face a file states they share was then not a contact and nothing said so. Refused at compile, by name; what serves is the
finite-element solve. Nothing here meshes or solves.

Since core finding F-7 (R-205) the shapes do find the face wall's two parts share: OpenCASCADE's 4e-4 m2. F-3 (b)'s refusal is
kept where the stated face is one the shapes do not share - the parts moved apart, the stated record unchanged - and what the
two parts now do is held beside it (GATE_CORE_F7_STOP_RULING, R-210).
"""

import copy
import importlib.util
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import g4blocks                                            # noqa: E402,F401
import g4catalog                                           # noqa: E402
import g4compile                                           # noqa: E402
import g4domain                                            # noqa: E402
import g4gen                                               # noqa: E402
import g4molecule                                          # noqa: E402
import g4native                                            # noqa: E402
import g4regions                                           # noqa: E402
import g4study                                             # noqa: E402

EXAMPLES = os.path.join(ROOT, "examples", "engines")
with open(os.path.join(EXAMPLES, "wall_study.json"), encoding="utf-8") as handle:
    GEOMETRY = json.load(handle)["model"]["geometry"]
STATED = GEOMETRY["interfaces"]
PARTS = [dict(volume, params=dict(volume["params"], file=os.path.join(EXAMPLES, "wall.step")))
         for volume in GEOMETRY["volumes"]]
# Upper lifted 1 cm off Lower: the stated face is one the shapes do not share (F-7 R-210)
APART = [dict(volume, pos=dict(volume["pos"], z=0.01)) if volume["name"] == "Upper" else volume for volume in PARTS]
HAVE_GMSH = importlib.util.find_spec("gmsh") is not None
BOX = {"shape": "box", "mother": "World", "unit": "cm", "pos_unit": "cm", "material": "G4_Fe", "sensitive": True}
BOXES = [dict(BOX, name="Lower", params={"half_x": 1, "half_y": 1, "half_z": 0.25}, pos={"x": 1, "y": 1, "z": 0.25}),
         dict(BOX, name="Upper", params={"half_x": 1, "half_y": 1, "half_z": 0.5}, pos={"x": 1, "y": 1, "z": 1.0})]


def compiled(volumes=APART, stated=STATED, methods=(("lumped", ("Lower", "Upper")),), held=(), conduction=True):
    config = g4gen.default_config()
    config["volumes"] = copy.deepcopy(list(volumes))
    if stated:
        config["interfaces"] = copy.deepcopy(stated)
    spec = g4regions.SystemSpec.from_config(config)
    spec.conduction = conduction
    for name, kelvin in (("Lower", 400.0), ("Upper", 300.0)):
        spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)], density=10.4)
        spec.regions[name].temperature = kelvin
        spec.regions[name].fixed_temperature = name in held
    study = g4study.Study("stated")
    study.goals = [g4study.Goal(quantity="temperature", where=["Lower"])]
    for method, where in methods:
        study.domains.append(g4study.Domain(capability="heat", method=method, where=list(where), params={}, why="asked for"))
    study.schedule.update(t_end=10.0, dt=1.0)
    return g4compile.compile_study(study, spec)


def model_of(plan):
    return next(b for b in plan.model.blocks.values() if isinstance(b, g4domain.CoupledModel))


class TwoPartsWithAStatedFace(unittest.TestCase):

    def refused(self, plan):
        self.assertFalse(plan.wired())
        self.assertEqual(len(plan.problems), 1, plan.problems)
        return plan.problems[0]

    def test_both_lumped(self):
        said = self.refused(compiled())
        for words in ("Lower|Upper", "Lower and Upper share this face", "heat.lumped", "found in the shapes", "meshfem"):
            self.assertIn(words, said)

    def test_both_profiles(self):
        said = self.refused(compiled(methods=(("stack_1d", ("Lower", "Upper")),)))
        self.assertIn("heat.stack_1d conducts only", said)

    def test_one_of_each_names_both_methods(self):
        said = self.refused(compiled(methods=(("stack_1d", ("Lower",)), ("lumped", ("Upper",)))))
        self.assertIn("heat.stack_1d and heat.lumped conduct only across", said)

    def test_two_lumped_domains_name_the_method_once(self):
        said = self.refused(compiled(methods=(("lumped", ("Lower",)), ("lumped", ("Upper",)))))
        self.assertIn("and heat.lumped conducts only", said)
        self.assertEqual(said.count("heat.lumped"), 1)

    def test_a_non_conformal_one_is_refused_the_same(self):
        stated = [dict(STATED[0], conformal=False)]
        self.assertIn("Lower|Upper", self.refused(compiled(stated=stated)))

    def test_held_at_one_of_them_is_still_refused(self):
        self.assertIn("Lower|Upper", self.refused(compiled(held=("Lower",))))

    def test_both_held_is_not(self):
        self.assertTrue(compiled(held=("Lower", "Upper")).wired())

    def test_conduction_off_is_not(self):
        self.assertTrue(compiled(conduction=False).wired())

    def test_a_body_no_heat_method_holds_is_not(self):
        self.assertTrue(compiled(methods=(("lumped", ("Lower",)),)).wired())

    def test_no_stated_face_is_not(self):
        self.assertTrue(compiled(stated=None).wired())

    def test_what_the_resolver_picks_for_the_two_is_refused_too(self):
        """A temperature goal on each and no method chosen: the resolver's own pick is refused at compile by the same
        words (a plain refusal, so it is not set aside for the next method, which would meet the same)."""
        plan = compiled(methods=())
        study, spec = plan.study, plan.spec
        study.goals.append(g4study.Goal(quantity="temperature", where=["Upper"]))
        study.resolve(g4catalog.SystemView(spec))
        self.assertLessEqual({d.method for d in study.domains if d.capability == "heat"}, {"lumped", "stack_1d"})
        said = self.refused(g4compile.compile_study(study, spec))
        self.assertIn("Lower|Upper", said)


@unittest.skipUnless(HAVE_GMSH, "OpenCASCADE (gmsh) measures what the two parts share")
class TheWallPartsShareTheirFaceNow(unittest.TestCase):
    """R-210: wall's two parts as shipped, the stated face found in the shapes by OpenCASCADE (F-7 R-205)."""

    def test_the_stated_face_is_the_found_face_and_not_refused(self):
        self.assertEqual([(a, b, round(area, 12)) for a, b, area, _d in g4regions.find_interfaces(copy.deepcopy(PARTS))],
                         [("Lower", "Upper", 0.0004)])

    def test_lumped_conducts_across_it(self):
        plan = compiled(volumes=PARTS)
        self.assertTrue(plan.wired(), plan.problems)
        model = model_of(plan)
        self.assertEqual([(a, b, round(area, 12)) for a, b, area, _d in model.interfaces], [("Lower", "Upper", 0.0004)])
        a, b, area, distance = model.interfaces[0]
        model._external_inputs = {}
        y = list(model.initial_state())
        model.last_state = y
        dy = model.derivatives(0.0, y, {})
        lumped = next(d for d in model.domains if isinstance(d, g4domain.HeatLumped))
        flow, (sa, ca, _fa), (sb, cb, _fb) = lumped.contact_flow(model, y, a, b, area, distance)
        ka = model.region(a).conductivity(model.at_temperature(y, a))
        kb = model.region(b).conductivity(model.at_temperature(y, b))
        expected = area / (0.5 * distance / ka + 0.5 * distance / kb) * (y[sa] - y[sb])
        print()
        print("  area %.12g m2, distance %.9g m, k %.9g / %.9g W/m/K" % (area, distance, ka, kb))
        print("  flow %.12g W, area x k / distance x dT %.12g W; C dT/dt summed %.3g W"
              % (flow, expected, ca * dy[sa] + cb * dy[sb]))
        self.assertGreater(flow, 0.0)
        self.assertLessEqual(abs(flow - expected), 1e-12 * abs(expected))
        self.assertLessEqual(abs(ca * dy[sa] + cb * dy[sb]), 1e-9 * abs(flow))

    def test_profiles_ask_which_face_as_today(self):
        plan = compiled(volumes=PARTS, methods=(("stack_1d", ("Lower", "Upper")),))
        self.assertFalse(plan.wired())
        found = g4compile.refusal(plan.study, plan.spec)
        print()
        print("  %s: %s" % (found.kind, found.words))
        self.assertEqual(found.kind, "input")
        self.assertIn("nothing says which face of Lower it touches", found.words)
        self.assertIn("set contact_face on Lower's heat method", found.words)


class WhereTheShapesFindTheContact(unittest.TestCase):

    def test_boxes_conduct_and_a_stated_face_between_them_is_not_refused(self):
        for stated in (None, STATED):
            plan = compiled(volumes=BOXES, stated=stated)
            self.assertTrue(plan.wired(), plan.problems)
            self.assertEqual([(a, b, round(area, 12)) for a, b, area, _d in model_of(plan).interfaces],
                             [("Lower", "Upper", 0.0004)])
            model = model_of(plan)
            model._external_inputs = {}
            y = list(model.initial_state())
            model.last_state = y
            dy = model.derivatives(0.0, y, {})
            self.assertLess(dy[model.find("temperature", "Lower")], 0.0)
            self.assertGreater(dy[model.find("temperature", "Upper")], 0.0)


class TheShippedStudiesThatStateOne(unittest.TestCase):

    def test_they_compile_as_they_did(self):
        # What stands on this machine is not asked: the wiring is the question here.
        here = os.getcwd()
        os.chdir(ROOT)
        try:
            with mock.patch.object(g4native.NativeAdapter, "available", lambda self: (True, "")):
                self.compile_them()
        finally:
            os.chdir(here)

    def compile_them(self):
        for name in ("wall_study", "wall_placed_study", "krusty_free_run_study"):
            with self.subTest(study=name):
                study = g4study.Study.load(os.path.join(EXAMPLES, name + ".json"))
                plan = g4compile.compile_study(study, study.spec())
                self.assertTrue(plan.wired(), plan.problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
