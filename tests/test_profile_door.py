"""A cad body drawn as a profile, pulled or turned (core door P, GATE_CORE_P_CODE_WORD R-172 to R-179).

A profile is read and checked before OpenCASCADE is asked (R-173, R-176), asked in a model of its own whether its curves
split, merge or touch and whether its holes lie inside (R-174), drawn counter-clockwise (R-175), made into one solid read
from the model with nothing else left beside it (R-177), and held to its own closed form (R-178). The bodies and the bad
profiles are P-0's (stage9_measurements/core_p) and the Reviewer's rows. Volumes are checked against closed forms worked
here by hand, not by the door's own integrals.
"""

import math
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import g4cad                                               # noqa: E402
import g4preview                                           # noqa: E402
import g4volmesh                                           # noqa: E402

mm = 1e-3


def P(x, y):
    return [x * mm, y * mm]


def poly(*corners):
    pts = [P(*c) for c in corners]
    return [{"line": [pts[i], pts[(i + 1) % len(pts)]]} for i in range(len(pts))]


def rect(x0, y0, x1, y1, ccw=True):
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return poly(*(corners if ccw else corners[::-1]))


def circle(x, y, r):
    return [{"circle": [P(x, y), r * mm]}]


def slot(offset=None):
    """40 x 16 mm with round ends: two quarter arcs a side, or with offset one arc a side whose centre sits offset mm
    inside the end."""
    if offset is None:
        return [{"line": [P(-20, -8), P(20, -8)]}, {"arc": [P(20, -8), P(20, 0), P(28, 0)]},
                {"arc": [P(28, 0), P(20, 0), P(20, 8)]}, {"line": [P(20, 8), P(-20, 8)]},
                {"arc": [P(-20, 8), P(-20, 0), P(-28, 0)]}, {"arc": [P(-28, 0), P(-20, 0), P(-20, -8)]}]
    return [{"line": [P(-20, -8), P(20, -8)]}, {"arc": [P(20, -8), P(20 - offset, 0), P(20, 8)]},
            {"line": [P(20, 8), P(-20, 8)]}, {"arc": [P(-20, 8), P(-20 + offset, 0), P(-20, -8)]}]


def shifted(curves, dx):
    out = []
    for c in curves:
        (kind, value), = c.items()
        out.append({kind: [[p[0] + dx * mm, p[1]] for p in value]})
    return out


def pulled(outline, holes=(), length=10):
    return {"outline": outline, "holes": list(holes), "pull": {"length": length * mm}}


def turned(outline, holes=(), angle=360, point=(0, 0), direction=(0, 1)):
    return {"outline": outline, "holes": list(holes),
            "turn": {"axis": {"point": P(*point), "direction": list(direction)}, "angle": angle}}


SLOT_AREA = 40 * 16 + math.pi * 64                         # mm2
THETA = math.radians(179.9)
R179 = 8 / math.sin(THETA / 2)
OFFSET179 = 8 / math.tan(THETA / 2)
SLOT179_AREA = 40 * 16 + 2 * R179 ** 2 / 2 * (THETA - math.sin(THETA))

GOOD = [
    ("L pulled 20", pulled(poly((0, 0), (60, 0), (60, 10), (10, 10), (10, 40), (0, 40)), length=20), 900 * 20),
    ("slot with a hole r5, pulled 10", pulled(slot(), [circle(0, 0, 5)]), (SLOT_AREA - math.pi * 25) * 10),
    ("slot pulled 10", pulled(slot()), SLOT_AREA * 10),
    ("ring turned 360", turned(rect(10, 0, 20, 30)), math.pi * (400 - 100) * 30),
    ("ring turned 90", turned(rect(10, 0, 20, 30), angle=90), math.pi * (400 - 100) * 30 / 4),
    ("cylinder: a side on the axis, 360", turned(rect(0, 0, 10, 30)), math.pi * 100 * 30),
    ("quarter cylinder: a side on the axis, 90", turned(rect(0, 0, 10, 30), angle=90), math.pi * 100 * 30 / 4),
    ("slot of 179.9 degree arcs, pulled 10", pulled(slot(OFFSET179)), SLOT179_AREA * 10),
    ("slot with a hole at x 30, turned 90", turned(shifted(slot(), 30), [circle(30, 0, 5)], angle=90),
     (SLOT_AREA - math.pi * 25) * 2 * math.pi * 30 / 4),
    ("ring about the x axis", turned(rect(0, 10, 30, 20), direction=(1, 0)), math.pi * (400 - 100) * 30),
    ("ring about an axis at x 5", turned(rect(15, 0, 25, 30), point=(5, 0)), math.pi * (400 - 100) * 30),
    ("outline clockwise", pulled(rect(-20, -10, 20, 10, ccw=False)), 800 * 10),
]


def refused(test, profile, words):
    with test.assertRaises(g4cad.CadError) as caught:
        g4cad.describe_profile(profile, "Drawn")
    test.assertIn(words, str(caught.exception))
    return str(caught.exception)


class GoodBodiesAreTheirClosedForms(unittest.TestCase):
    def test_each_good_body(self):
        for name, profile, want_mm3 in GOOD:
            with self.subTest(name):
                record, faces = g4cad.describe_profile(profile, name)
                want = want_mm3 * 1e-9
                self.assertLessEqual(abs(record["volume_m3"] - want), 1e-12 * want)
                self.assertTrue(faces)
                self.assertEqual(record["faces"], {})
                self.assertEqual(record["profile"], profile)


# the step whose words a refusal carries
JOINS = "are given in order round it"
NO_LENGTH = "a line of no length"
TWO_ARCS = "draw it as two arcs"
ALONE = "is a loop alone"
ONE_POINT = "the mesher cannot fill"
BOTH_SIDES = "lies on both sides of the axis"
FRAGMENT = "cross, overlap or run along"
TOUCHES = "touches itself"
INSIDE = "do not all lie inside its outline"
OCC = "OpenCASCADE could not read its profile"
NET = "makes something other than it draws"

RECT = rect(-20, -10, 20, 10)
BAD = [
    # frontend's seven (P-0a)
    ("bow tie", pulled(poly((0, 0), (40, 40), (40, 0), (0, 40))), FRAGMENT),
    ("vertex on another line", pulled(poly((0, 0), (40, 0), (40, 20), (20, 0), (0, 20))), FRAGMENT),
    ("hole outside", pulled(RECT, [circle(40, 0, 5)]), INSIDE),
    ("hole across", pulled(RECT, [circle(20, 0, 5)]), FRAGMENT),
    ("hole touching the outline", pulled(RECT, [circle(0, 0, 10)]), FRAGMENT),
    ("two holes overlapping", pulled(RECT, [circle(-2, 0, 4), circle(2, 0, 4)]), FRAGMENT),
    ("a hole in a hole, concentric", pulled(RECT, [circle(0, 0, 6), circle(0, 0, 3)]), INSIDE),
    # P-0f's
    ("spike out and back", pulled(poly((-20, -10), (20, -10), (20, 10), (5, 10), (5, 20), (5, 10), (-20, 10))),
     FRAGMENT),
    ("duplicated vertex", pulled(poly((-20, -10), (20, -10), (20, 10), (20, 10), (-20, 10))), NO_LENGTH),
    ("hole whose curve is the outline's", pulled(circle(0, 0, 10), [circle(0, 0, 10)]), FRAGMENT),
    ("hole in a hole, off centre", pulled(RECT, [circle(0, 0, 6), circle(1, 0, 3)]), INSIDE),
    ("two holes touching at a point", pulled(RECT, [circle(-4, 0, 4), circle(4, 0, 4)]), FRAGMENT),
    ("arcs of exactly 180", pulled(slot(0.0)), TWO_ARCS),
    ("a circle in a loop with other curves", pulled([RECT[0], {"circle": [P(0, 0), 5 * mm]}]), ALONE),
    ("a 1e-9 m line", pulled(poly((-20, -10), (20, -10), (20, 10), (20 - 1e-6, 10), (-20, 10))), OCC),
    ("figure eight", pulled(poly((-20, -10), (-20, 10), (0, 0), (20, 10), (20, -10), (0, 0))), TOUCHES),
    ("a 1 mm gap", pulled([RECT[0], {"line": [P(20, -9), P(20, 10)]}, RECT[2], RECT[3]]), JOINS),
    ("curves out of order", pulled([RECT[0], RECT[2], RECT[1], RECT[3]]), JOINS),
    ("one line given backwards", pulled([RECT[0], {"line": [P(20, 10), P(20, -10)]}, RECT[2], RECT[3]]), JOINS),
    # the Reviewer's (R5_CORE_P_DIAG, my_p0f.py)
    ("R: spike", pulled(poly((-20, -10), (20, -10), (20, 0), (30, 0), (20, 0), (20, 10), (-20, 10))), FRAGMENT),
    ("R: hole = the outline, a rectangle", pulled(RECT, [RECT]), FRAGMENT),
    ("R: hole in hole, off centre", pulled(RECT, [circle(0, 0, 6), circle(1, 0, 2)]), INSIDE),
    ("R: D, arc 180.0", pulled([{"arc": [P(0, -10), P(0, 0), P(0, 10)]}, {"line": [P(0, 10), P(0, -10)]}]), TWO_ARCS),
    ("R: circle in a loop with lines", pulled(RECT + circle(0, 0, 5)), ALONE),
    ("R: a 1e-9 m line, upright", pulled(poly((-20, -10), (20, -10), (20, -10 + 1e-6), (20, 10), (-20, 10))), OCC),
    ("R: figure eight", pulled(poly((0, 0), (20, 10), (40, 0), (40, 20), (20, 10), (0, 20))), TOUCHES),
    ("R: a 1 mm gap", pulled(RECT[:3] + [{"line": [P(-20, 9), P(-20, -10)]}]), JOINS),
    ("R: outline of two closed loops", pulled(poly((-20, -10), (0, -10), (0, 10), (-20, 10))
                                              + poly((5, -10), (20, -10), (20, 10), (5, 10))), JOINS),
]


class BadProfilesAreRefusedByTheStepThatNamesThem(unittest.TestCase):
    def test_each_bad_profile(self):
        for name, profile, words in BAD:
            with self.subTest(name):
                refused(self, profile, words)

    def test_a_refusal_names_the_loop_and_the_curve(self):
        said = refused(self, pulled([RECT[0], {"line": [P(20, -9), P(20, 10)]}, RECT[2], RECT[3]]), JOINS)
        self.assertIn("its outline, curve 1", said)
        said = refused(self, pulled(RECT, [poly((0, 0), (5, 0), (5, 0), (0, 5))]), NO_LENGTH)
        self.assertIn("its hole 1, curve 2", said)

    def test_the_arc_rules(self):
        refused(self, pulled([{"arc": [P(10, 0), P(0, 0), P(0, 11)]}, {"line": [P(0, 11), P(10, 0)]}]),
                "An arc's ends are on one circle")
        refused(self, pulled([{"arc": [P(10, 0), P(0, 0), P(-10, 1e-9)]}, {"line": [P(-10, 1e-9), P(10, 0)]}]),
                TWO_ARCS)
        refused(self, pulled(circle(0, 0, 0)), ALONE)
        refused(self, pulled(circle(0, 0, -1)), ALONE)

    def test_the_form(self):
        refused(self, {"outline": RECT}, "exactly one of 'pull' and 'turn'")
        refused(self, {"outline": RECT, "pull": {"length": 0.01}, "turn": {}}, "exactly one of 'pull' and 'turn'")
        for length in (0, -0.01, float("inf"), float("nan"), True, "1"):
            refused(self, {"outline": RECT, "pull": {"length": length}}, "a pull is")
        for angle in (0, -90, 360.0001, float("nan")):
            refused(self, turned(rect(10, 0, 20, 30), angle=angle), "a turn is")
        refused(self, turned(rect(10, 0, 20, 30), direction=(0, 0)), "a turn is")
        refused(self, {"outline": RECT, "pull": {"length": 0.01}, "hole": []}, "nothing else, not hole")
        refused(self, {"outline": [], "pull": {"length": 0.01}}, "its outline is a list of curves")
        refused(self, {"outline": [{"line": [[0, 0]]}], "pull": {"length": 0.01}}, "A curve is")
        self.assertEqual(g4cad.describe_profile(pulled(RECT, holes=()), "no holes")[0]["volume_m3"] > 0, True)
        self.assertGreater(g4cad.describe_profile({"outline": RECT, "pull": {"length": 0.01}}, "no key")[0]
                           ["volume_m3"], 0)

    def test_two_recipes_in_one_params(self):
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.recipe_kind({"file": "C:/a.step", "profile": pulled(RECT)}, "Both")
        self.assertIn("'file' and 'profile'", str(caught.exception))
        with self.assertRaises(g4cad.CadError):
            g4cad.source_digest({"boolean": {"op": "cut"}, "profile": pulled(RECT)}, "Both")
        self.assertEqual(g4cad.recipe_kind({"profile": pulled(RECT)}), "profile")
        self.assertEqual(g4cad.recipe_kind({"boolean": {"op": "cut"}}), "boolean")
        self.assertEqual(g4cad.recipe_kind({}), "file")


class EveryLoopIsWoundCounterClockwise(unittest.TestCase):
    """NOTE A: a hole wound against its outline was ADDED by OpenCASCADE. The Reviewer's six windings (my_orient_out.txt):
    a 30 x 30 mm outline with a circle r5 or a 10 x 20 mm hole, each way round, all made right by the door."""

    def test_the_reviewers_windings(self):
        square_hole = {True: rect(-5, -10, 5, 10), False: rect(-5, -10, 5, 10, ccw=False)}
        for outline_ccw in (True, False):
            outline = rect(-15, -15, 15, 15, ccw=outline_ccw)
            cases = [("circle", circle(0, 0, 5), (900 - math.pi * 25) * 10)] + [
                (f"square {'CCW' if ccw else 'CW'}", square_hole[ccw], 700 * 10) for ccw in (True, False)]
            for name, hole, want in cases:
                with self.subTest(outline_ccw=outline_ccw, hole=name):
                    record, _ = g4cad.describe_profile(pulled(outline, [hole]), "Wound")
                    self.assertLessEqual(abs(record["volume_m3"] - want * 1e-9), 1e-12 * want * 1e-9)

    def test_a_circle_is_wound_counter_clockwise_by_opencascade(self):
        gmsh = g4cad._gmsh()
        g4cad.start_gmsh(gmsh)
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("circle")
            occ = gmsh.model.occ
            circle_tag = occ.addCircle(0, 0, 0, 0.005)
            occ.synchronize()
            start = gmsh.model.getValue(1, circle_tag, [gmsh.model.getParametrizationBounds(1, circle_tag)[0][0]])
            low, high = gmsh.model.getParametrizationBounds(1, circle_tag)
            later = gmsh.model.getValue(1, circle_tag, [low[0] + 0.25 * (high[0] - low[0])])
        finally:
            gmsh.finalize()
        cross = start[0] * later[1] - start[1] * later[0]
        self.assertGreater(cross, 0, "a quarter of the way round, the circle has turned counter-clockwise")


class TheAxis(unittest.TestCase):
    """R-173 and R-176, measured in P-0d: a side on the axis makes and meshes; a point on it does not."""

    def test_a_side_on_the_axis_meshes_at_360_and_90(self):
        for angle in (360, 90):
            with self.subTest(angle=angle):
                record, _ = g4cad.describe_profile(turned(rect(0, 0, 10, 30), angle=angle), "Rod")
                body = g4volmesh.Body.from_volume({"name": "Rod", "shape": "cad", "params": record}).mesh(3e-3)
                self.assertGreater(len(body.elements), 0)

    def test_a_point_on_the_axis_is_refused(self):
        refused(self, turned(poly((0, 0), (10, 0), (0, 30))), ONE_POINT)                    # the cone
        refused(self, turned(poly((0, 15), (10, 0), (10, 30))), ONE_POINT)                  # the apex
        refused(self, turned(poly((0, 15), (10, 0), (10, 30)), angle=90), ONE_POINT)
        refused(self, turned([{"arc": [P(10, 0), P(10, 10), P(0, 10)]}, {"line": [P(0, 10), P(20, 10)]},
                              {"line": [P(20, 10), P(20, 0)]}, {"line": [P(20, 0), P(10, 0)]}]), ONE_POINT)

    def test_crossing_the_axis_is_refused(self):
        refused(self, turned(rect(-5, 0, 20, 30)), BOTH_SIDES)
        refused(self, turned(rect(-5, 0, 20, 30), angle=90), BOTH_SIDES)
        refused(self, turned(slot(), direction=(1, 0)), BOTH_SIDES)
        bulge = poly((2, -10), (20, -10), (20, 10), (2, 10))[:3] + [{"arc": [P(2, 10), P(10, 0), P(2, -10)]}]
        refused(self, turned(bulge), BOTH_SIDES)           # only the arc's bulge is past the axis (R-184)

    def test_the_quarter_disc_is_measured(self):
        """A hemisphere: an arc ending on the axis at a right angle. R-176: allowed if g4volmesh meshes it."""
        quarter = [{"line": [P(0, 0), P(10, 0)]}, {"arc": [P(10, 0), P(0, 0), P(0, 10)]}, {"line": [P(0, 10), P(0, 0)]}]
        record, _ = g4cad.describe_profile(turned(quarter), "Dome")
        self.assertLessEqual(abs(record["volume_m3"] - 2 / 3 * math.pi * 1e-6), 1e-12 * 2 / 3 * math.pi * 1e-6)
        body = g4volmesh.Body.from_volume({"name": "Dome", "shape": "cad", "params": record}).mesh(3e-3)
        self.assertGreater(len(body.elements), 0)


class TheSolidAlone(unittest.TestCase):
    """R-177: the solid read from the model, and nothing the door made left beside it."""

    def count(self, profile):
        gmsh = g4cad._gmsh()
        g4cad.start_gmsh(gmsh)
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("alone")
            (solid,) = g4cad.bring_in(gmsh, {"profile": profile}, "Alone")
            faces = g4cad.faces_of(gmsh, solid)
            return (len(gmsh.model.getEntities(3)), len(gmsh.model.getEntities(2)), len(faces),
                    len(gmsh.model.getEntities(0)))
        finally:
            gmsh.finalize()

    def test_a_whole_turn_leaves_no_profile_face(self):
        solids, model_faces, its_faces, _points = self.count(turned(rect(10, 0, 20, 30)))
        self.assertEqual((solids, model_faces), (1, its_faces))
        self.assertEqual(its_faces, 4)

    def test_no_arc_centre_is_left(self):
        solids, model_faces, its_faces, points = self.count(pulled(slot(), [circle(0, 0, 5)]))
        self.assertEqual((solids, model_faces), (1, its_faces))
        self.assertEqual(points, 2 * 6 + 2)              # the slot's corners top and bottom, the hole's seam twice


class TheAfterNet(unittest.TestCase):
    """R-178 with NOTE B: the closed form and the volume more than 0, then within 1e-12 of each other."""

    def test_its_words(self):
        real = g4cad._closed_form
        for factor, held in ((0.0, False), (1 + 2e-12, False), (1 - 2e-12, False), (1 + 5e-13, True)):
            with self.subTest(factor=factor):
                with mock.patch.object(g4cad, "_closed_form", lambda w, m: real(w, m) * factor):
                    if held:
                        self.assertGreater(g4cad.describe_profile(pulled(RECT), "Net")[0]["volume_m3"], 0)
                    else:
                        refused(self, pulled(RECT), NET)

    def test_a_zero_volume_against_a_zero_closed_form(self):
        """NOTE B: 0 against 0 is not a match. Both made zero here: OpenCASCADE's volume of the solid and the closed
        form."""
        gmsh = g4cad._gmsh()
        real = gmsh.model.occ.getMass
        zero = lambda dim, tag: 0.0 if dim == 3 else real(dim, tag)
        with mock.patch.object(gmsh.model.occ, "getMass", zero),                 mock.patch.object(g4cad, "_closed_form", lambda w, m: 0.0):
            refused(self, pulled(RECT), NET)


class ThePlumbing(unittest.TestCase):
    """R-179: a profile nests as an operand, is digested as a recipe, refreshed, drawn and meshed."""

    PLATE = pulled(RECT)

    def plate(self):
        return {"name": "Plate", "shape": "cad", "unit": "m", "params": {"profile": self.PLATE}}

    def test_an_operand_of_a_boolean(self):
        pin = {"name": "Pin", "shape": "box", "unit": "m",
               "params": {"half_x": 0.002, "half_y": 0.002, "half_z": 0.02}}
        recipe = {"op": "cut", "of": self.plate(), "with": [pin]}
        first, _ = g4cad.describe_boolean(recipe)
        second, _ = g4cad.describe_boolean(recipe)
        self.assertAlmostEqual(first["volume_m3"], 8e-6 - 0.004 * 0.004 * 0.01, delta=1e-18)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(g4cad.source_digest({"boolean": recipe}), first["digest"])
        self.assertFalse(g4cad.changed(first))

    def test_a_profile_as_the_second_operand(self):
        """The solid is read from what the door made, not from every solid in the model: here a box is in it first."""
        block = {"name": "Block", "shape": "box", "unit": "m",
                 "params": {"half_x": 0.03, "half_y": 0.03, "half_z": 0.005}}
        recipe = {"op": "cut", "of": block, "with": [self.plate()]}
        record, _ = g4cad.describe_boolean(recipe)
        self.assertAlmostEqual(record["volume_m3"], 0.06 * 0.06 * 0.01 - 800e-6 * 0.005, delta=1e-18)

    def test_its_digest_refreshed_and_files(self):
        record, _ = g4cad.describe_profile(self.PLATE, "Plate")
        self.assertEqual(g4cad.source_digest(record), record["digest"])
        self.assertEqual(g4cad.source_digest({"profile": self.PLATE}), record["digest"])
        self.assertNotEqual(g4cad.source_digest({"profile": pulled(RECT, length=11)}), record["digest"])
        self.assertFalse(g4cad.changed(record))
        self.assertEqual(g4cad.files_of(record), [])
        self.assertEqual(g4cad.files_of({"boolean": {"op": "cut", "of": self.plate(), "with": [self.plate()]}}), [])
        record["faces"] = {"top": [g4cad.describe_profile(self.PLATE)[1][0][1]]}
        again = g4cad.refreshed(record)
        self.assertEqual((again["digest"], again["volume_m3"], again["faces"]),
                         (record["digest"], record["volume_m3"], record["faces"]))

    def test_surface_and_mesh(self):
        record, _ = g4cad.describe_profile(turned(rect(10, 0, 20, 30), angle=90), "Quarter")
        drawn = g4cad.surface(record, "Quarter")
        self.assertTrue(drawn["outward"])
        self.assertAlmostEqual(drawn["volume_m3"], record["volume_m3"], delta=1e-18)
        body = g4volmesh.Body.from_volume({"name": "Quarter", "shape": "cad", "params": record}).mesh(3e-3)
        self.assertGreater(len(body.elements), 0)
        self.assertEqual(body.notes, [])

    def test_the_old_apps_readers(self):
        record, _ = g4cad.describe_profile(self.PLATE, "Plate")
        outline = g4preview.part_outline({"params": record})
        self.assertAlmostEqual(outline["hx"], 20.0, delta=1e-3)
        import g4spatialpage
        said = g4spatialpage.SpatialWorkspace._size_text({"shape": "cad", "unit": "m", "params": record})
        self.assertIn("made by pull", said)
        turn, _ = g4cad.describe_profile(turned(rect(10, 0, 20, 30), angle=90), "Quarter")
        said = g4spatialpage.SpatialWorkspace._size_text({"shape": "cad", "unit": "m", "params": turn})
        self.assertIn("made by turn", said)


if __name__ == "__main__":
    unittest.main()
