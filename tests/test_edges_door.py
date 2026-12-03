"""Chosen edges of one body, rounded or bevelled (core door E, GATE_CORE_E_CODE_WORD R-187 to R-194, R-196, R-196a).

params {"edges": {"op": "round" | "bevel", "of": <operand>, "which": [edge signatures], "size": m}}. The edges are
found by the one matching rule faces are found by (R-188); a seam, a pole and an edge whose faces meet smoothly are
refused before OpenCASCADE is asked (R-189); outer and inner edges are told apart by a measured test and never mixed,
and the made solid must lie inside `of` (outer) or hold it (inner), asked in a model of its own (R-196). The bodies are
P-0's (stage9_measurements/core_p: P-0a, P-0c, P-0e). Volumes are held to closed forms worked here by hand: a cube of
side a with all 12 edges rounded at R is (a-2R)^3 + 6R(a-2R)^2 + 3 pi R^2 (a-2R) + 4/3 pi R^3; bevelled at d it is
a^3 - 6ad^2 + 16/3 d^3, OpenCASCADE closing each corner with a flat triangle (the plane x + y + z = 2d at a corner at
the origin: d^3/6 of the corner's d^3 kept); one corner's three edges rounded at R, a^3 - 3(1 - pi/4)R^2(a - R)
- R^3(1 - pi/6). CAD files are written by g4cad.write_part into a temporary folder.
"""

import math
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import g4cad                                               # noqa: E402
import g4preview                                           # noqa: E402
import g4volmesh                                           # noqa: E402

mm = 1e-3
A = 40 * mm
SIZES = (1, 5, 10, 19, 20, 21, 25)


def box(name, half, centre_mm=(0, 0, 0)):
    """A box primitive, its half sides in metres, centred at `centre_mm` (pos is in cm)."""
    return {"name": name, "shape": "box", "unit": "m",
            "params": {"half_x": half[0], "half_y": half[1], "half_z": half[2]},
            "pos": {"x": centre_mm[0] / 10, "y": centre_mm[1] / 10, "z": centre_mm[2] / 10}}


CUBE = box("Cube", (A / 2, A / 2, A / 2))
CORNER_CUBE = box("Cube", (A / 2, A / 2, A / 2), (20, 20, 20))        # P-0e's cube, 0 to 40 mm


def fused(name, first, second):
    return {"name": name, "shape": "cad", "params": {"boolean": {"op": "fuse", "of": first, "with": [second]}}}


FIN = fused("Sink", box("Base", (50 * mm, 30 * mm, 4 * mm)),
            box("Fin", (5 * mm, 30 * mm, 20 * mm), (0, 0, 24)))           # P-0a's fin on its base
ELL = fused("Ell", box("Long", (20 * mm, 5 * mm, 5 * mm), (20, 5, 5)),
            box("Up", (5 * mm, 20 * mm, 5 * mm), (5, 20, 5)))             # an L: inner edge at x = y = 10 mm


def edged(name, op, of, which, size):
    return {"name": name, "shape": "cad", "params": {"edges": {"op": op, "of": of, "which": which, "size": size}}}


def session(build):
    """build(gmsh) in a fresh gmsh session; what it returns."""
    gmsh = g4cad._gmsh()
    g4cad.start_gmsh(gmsh)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("test")
        return build(gmsh)
    finally:
        gmsh.finalize()


def sigs(of):
    """The edge signatures of an operand as the door builds and places it, in a fresh session."""
    return session(lambda g: [g4cad.edge_signature(g, t)
                              for t in g4cad.edges_of(g, g4cad._operand(g, of, "test"))])


def where(found, test):
    """The signatures among `found` whose box (mm) passes `test`."""
    return [s for s in found if test([c / mm for c in s["box"]])]


def near(a, b):
    """Two lengths in mm the same, to 1e-3 mm: an edge's box is padded 1e-7 m each side (P-0c)."""
    return abs(a - b) < 1e-3


def rounded_all(a, r):
    c = a - 2 * r
    return c ** 3 + 6 * r * c ** 2 + 3 * math.pi * r ** 2 * c + 4 * math.pi * r ** 3 / 3


def bevelled_all(a, d):
    return a ** 3 - 6 * a * d ** 2 + 16 * d ** 3 / 3


def corner_round(a, r):
    return a ** 3 - 3 * (1 - math.pi / 4) * r ** 2 * (a - r) - r ** 3 * (1 - math.pi / 6)


# -- P-0c's five bodies, as CAD files ----------------------------------------------------------------------------

def _slot(occ):
    p = lambda x, y: occ.addPoint(x * mm, y * mm, 0)                                      # noqa: E731
    a, b, c, d = p(-20, -8), p(20, -8), p(20, 8), p(-20, 8)
    right, left, e, f = p(20, 0), p(-20, 0), p(28, 0), p(-28, 0)
    loop = occ.addCurveLoop([occ.addLine(a, b), occ.addCircleArc(b, right, e), occ.addCircleArc(e, right, c),
                             occ.addLine(c, d), occ.addCircleArc(d, left, f), occ.addCircleArc(f, left, a)])
    occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, 0, 10 * mm)


def _turn360(occ):
    p = [occ.addPoint(x * mm, y * mm, 0) for x, y in [(10, 0), (20, 0), (20, 30), (10, 30)]]
    loop = occ.addCurveLoop([occ.addLine(p[i], p[(i + 1) % 4]) for i in range(4)])
    occ.revolve([(2, occ.addPlaneSurface([loop]))], 0, 0, 0, 0, 1, 0, 2 * math.pi)


BODIES = [
    ("box", lambda occ: occ.addBox(0, 0, 0, 60 * mm, 40 * mm, 8 * mm), (30, 20, -1, 0, 0, 10, 6), 12),
    ("cylinder", lambda occ: occ.addCylinder(0, 0, 0, 0, 0, 30 * mm, 10 * mm), (0, -15, 15, 0, 30, 0, 3), 3),
    ("sphere", lambda occ: occ.addSphere(0, 0, 0, 10 * mm), (0, -15, 0, 0, 30, 0, 3), 3),
    ("slot", _slot, (0, 0, -1, 0, 0, 12, 5), 18),
    ("turn360", _turn360, (0, 15, -25, 0, 0, 50, 3), 6),
]


class Files(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.parts = {}
        for name, build, _hole, _count in BODIES:
            cls.parts[name] = cls.write(name, build)

    @classmethod
    def write(cls, name, build):
        path = os.path.join(cls.folder.name, name + ".brep")

        def made(g):
            build(g.model.occ)
            g.model.occ.synchronize()
            g4cad.write_part(g, path)
        session(made)
        record, _faces = g4cad.describe(path, unit="m")
        return {"name": name.capitalize(), "shape": "cad", "params": record}

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()


# -- R-188 ---------------------------------------------------------------------------------------------------------

class OneMatchingRule(Files):

    def present(self, of, hole=None):
        def build(g):
            solid = g4cad._operand(g, of, "test")
            if hole is not None:
                tool = g.model.occ.addCylinder(*(c * mm for c in hole))
                out, _ = g.model.occ.cut([(3, solid)], [(3, tool)])
                g.model.occ.synchronize()
                solid = [t for d, t in out if d == 3][0]
            return ({t: g4cad.edge_signature(g, t) for t in g4cad.edges_of(g, solid)}, g4cad.size_of(g, solid))
        return session(build)

    def test_p0c_bodies_in_two_sessions_and_across_a_cut(self):
        for name, _build, hole, count in BODIES:
            with self.subTest(body=name):
                first, size = self.present(self.parts[name])
                second, size_two = self.present(self.parts[name])
                cut, size_cut = self.present(self.parts[name], hole)
                self.assertEqual((len(first), size), (count, size_two))
                stated = list(first.values())
                self.assertEqual(sorted(g4cad.matched_edges(second, stated, size)), sorted(second))
                found = g4cad.matched_edges(cut, stated, size_cut)
                self.assertEqual(len(set(found)), count)
                self.assertGreater(len(cut), count)

    def test_none_several_and_twice_are_refused_by_name(self):
        present, size = self.present(self.parts["box"])
        one = dict(next(iter(present.values())))
        moved = dict(one, centre=[one["centre"][0] + 1 * mm] + one["centre"][1:])
        with self.assertRaisesRegex(g4cad.CadError, r"^Box: edge 1 of `which` - a line of [0-9.]+ mm centred at "
                                    r"\(.*\) mm - is not in the part as it is now\. The nearest is a line of "):
            g4cad.matched_edges(present, [moved], size, "Box")
        doubled = dict(present)
        doubled[-1] = one
        with self.assertRaisesRegex(g4cad.CadError, r"is matched by 2 edges of the part as it is now\. Two coincident "
                                    r"edges cannot be told apart by what they are, so it is refused rather than"):
            g4cad.matched_edges(doubled, [one], size, "Box")
        with self.assertRaisesRegex(g4cad.CadError, r"is stated twice in `which` \(edge 1 and edge 2\)"):
            g4cad.matched_edges(present, [one, one], size, "Box")
        for bad in ([], None, [dict(one, length=-1.0)], [dict(one, length=True)], [{"type": "Line"}]):
            with self.assertRaises(g4cad.CadError):
                g4cad.matched_edges(present, bad, size, "Box")

    def test_faces_and_edges_are_judged_by_one_apart(self):
        face = {"type": "Plane", "area": 4e-4, "centre": [0, 0, 0], "box": [0, 0, 0, 0.02, 0.02, 0]}
        other = dict(face, area=4e-4 + 1e-12)
        self.assertAlmostEqual(g4cad.apart(face, other, 0.1), 1e-12 / 0.1 ** 2, delta=1e-5 * 1e-10)
        edge = {"type": "Line", "length": 0.02, "centre": [0, 0, 0], "box": [0, 0, 0, 0.02, 0, 0]}
        longer = dict(edge, length=0.02 + 1e-12)
        self.assertAlmostEqual(g4cad.apart(edge, longer, 0.1, "length"), 1e-12 / 0.1, delta=1e-5 * 1e-11)
        self.assertEqual(g4cad.apart(edge, dict(edge, type="Circle"), 0.1, "length"), math.inf)
        # one core finds both: a face's refusal keeps its own words
        with self.assertRaisesRegex(g4cad.CadError, r"^P: the face named 'top' - a plane of 400 mm2 centred at "
                                    r"\(0, 0, 0\) mm - is not in the part as it is now\. A face whose area or centre "
                                    r"an edit has moved is a different face: name it again on the part as it stands\.$"):
            g4cad.matched({}, {"top": [face]}, 0.1, "P")
        with mock.patch.object(g4cad, "_the_one", side_effect=g4cad.CadError("one core")) as core:
            for call in (lambda: g4cad.matched({1: face}, {"top": [face]}, 0.1),
                         lambda: g4cad.matched_edges({1: edge}, [edge], 0.1)):
                with self.assertRaisesRegex(g4cad.CadError, "one core"):
                    call()
        self.assertEqual([c.args[3] for c in core.call_args_list], ["area", "length"])


# -- R-187 and R-189 -----------------------------------------------------------------------------------------------

class TheFormAndTheRefusals(Files):

    def recipe(self, **change):
        return dict({"op": "round", "of": CUBE, "which": sigs(CUBE)[:1], "size": 1 * mm}, **change)

    def test_the_form(self):
        for change, words in (({"op": "fillet"}, "op is round or bevel, not 'fillet'"),
                              ({"of": None}, "`of` is the one body whose edges it acts on"),
                              ({"which": []}, "`which` lists the edges it acts on"),
                              ({"size": 0}, "more than 0 - not 0"), ({"size": -1e-3}, "more than 0"),
                              ({"size": float("nan")}, "more than 0"), ({"size": True}, "more than 0 - not True"),
                              ({"radius": 1e-3}, "holds 'radius', which nothing reads")):
            with self.subTest(change=change):
                with self.assertRaisesRegex(g4cad.CadError, "^Cube: .*" + words.replace("(", r"\(")):
                    g4cad.describe_edges(self.recipe(**change), "Cube")
        with self.assertRaisesRegex(g4cad.CadError, r"holds 'boolean' and 'edges'"):
            g4cad.recipe_kind({"boolean": {"op": "cut"}, "edges": self.recipe()}, "Cube")
        self.assertEqual(g4cad.recipe_kind({"edges": self.recipe()}), "edges")

    def refused(self, of, pick, words, op="round"):
        """The door's refusal of the edge `pick` chooses, with OpenCASCADE never asked to round or bevel."""
        which = pick(sigs(of))
        self.assertEqual(len(which), 1, which)
        gmsh = g4cad._gmsh()
        with mock.patch.object(gmsh.model.occ, "fillet", side_effect=AssertionError("asked")), \
                mock.patch.object(gmsh.model.occ, "chamfer", side_effect=AssertionError("asked")):
            with self.assertRaisesRegex(g4cad.CadError, words):
                g4cad.describe_edges({"op": op, "of": of, "which": which, "size": 1 * mm}, "It")

    def test_a_seam_a_pole_and_a_smooth_meeting(self):
        seam = r"is a seam - one face on both sides of it, where OpenCASCADE closes a curved face on itself\. "
        self.refused(self.parts["cylinder"], lambda f: [s for s in f if s["type"] == "Line"], seam + "There is nothing to round there")
        self.refused(self.parts["sphere"], lambda f: [s for s in f if s["length"] > 1e-9], seam + "There is nothing to bevel there", "bevel")
        self.refused(self.parts["turn360"], lambda f: [s for s in f if s["type"] == "Line"][:1], seam)
        self.refused(self.parts["sphere"], lambda f: [s for s in f if s["length"] < 1e-12][:1],
                     r"is a point - an edge of no length, such as a sphere's pole\. There is nothing to round there")
        # the slot's straight side meets its arc's side smoothly along a vertical line
        self.refused(self.parts["slot"], lambda f: where(f, lambda b: near(b[0], 20) and near(b[1], -8) and b[5] - b[2] > 9),
                     r"its two faces meet smoothly at a line of 10 mm .* - their normals at its middle are parallel to "
                     r"[0-9.e-]+\. There is nothing to round there")
        # an OpenCASCADE exception after the door's own refusals is a CadError with its words
        with self.assertRaisesRegex(g4cad.CadError, r"^Cube: OpenCASCADE could not round those edges at 20 mm: .*fillet"):
            g4cad.describe_edges({"op": "round", "of": CUBE, "which": sigs(CUBE), "size": 20 * mm}, "Cube")


# -- R-196 (a): outer and inner edges --------------------------------------------------------------------------------

class OuterAndInnerEdges(Files):

    def kinds(self, of, pick=lambda found: found):
        def build(g):
            solid = g4cad._operand(g, of, "test")
            size = g4cad.size_of(g, solid)
            present = {t: g4cad.edge_signature(g, t) for t in g4cad.edges_of(g, solid)}
            tags = g4cad.matched_edges(present, pick(list(present.values())), size)
            return [g4cad._edge_kind(g, solid, t, size, "round", "test") for t in tags]
        return session(build)

    def test_each_body_measured(self):
        self.assertEqual(self.kinds(CUBE), ["convex"] * 12)
        foot = lambda f: where(f, lambda b: near(b[2], 4) and near(abs(b[0]), 5) and b[4] - b[1] > 59)  # noqa: E731
        self.assertEqual(self.kinds(FIN, foot), ["concave"] * 2)
        inner = lambda f: where(f, lambda b: near(b[0], 10) and near(b[1], 10) and near(b[3], 10) and near(b[4], 10))      # noqa: E731
        self.assertEqual(self.kinds(ELL, inner), ["concave"])
        arcs = lambda f: [s for s in f if s["type"] == "Circle" and near(s["box"][2] / mm, 10)]           # noqa: E731
        self.assertEqual(self.kinds(self.parts["slot"], arcs), ["convex"] * 4)
        self.assertEqual(self.kinds(self.parts["slot"], lambda f: where(f, lambda b: near(b[5], 10) and near(b[2], 10)
                                                                       and near(b[1], -8) and near(b[4], -8))), ["convex"])

    def test_outer_and_inner_mixed_are_refused(self):
        found = sigs(ELL)
        inner = where(found, lambda b: near(b[0], 10) and near(b[1], 10) and near(b[3], 10) and near(b[4], 10))
        outer = where(found, lambda b: near(b[0], 40) and near(b[3], 40) and near(b[1], 0) and near(b[4], 0))
        self.assertEqual((len(inner), len(outer)), (1, 1))
        with self.assertRaisesRegex(g4cad.CadError, r"^Ell: 1 of the edges picked are outer edges, where a round takes "
                                    r"material away, and 1 inner ones, where it adds material\. Round the outer and the "
                                    r"inner edges in two steps\.$"):
            g4cad.describe_edges({"op": "round", "of": ELL, "which": inner + outer, "size": 2 * mm}, "Ell")

    def test_an_inner_edge_adds_what_it_should(self):
        inner = where(sigs(ELL), lambda b: near(b[0], 10) and near(b[1], 10) and near(b[3], 10) and near(b[4], 10))
        record, _ = g4cad.describe_edges({"op": "round", "of": ELL, "which": inner, "size": 2 * mm}, "Ell")
        self.assertAlmostEqual(record["volume_m3"], (7000 + (4 - math.pi) * 10) * mm ** 3, delta=1e-9 * 7e-6)
        foot = where(sigs(FIN), lambda b: near(b[2], 4) and near(abs(b[0]), 5) and b[4] - b[1] > 59)
        record, _ = g4cad.describe_edges({"op": "round", "of": FIN, "which": foot, "size": 2 * mm}, "Sink")
        self.assertAlmostEqual(record["volume_m3"], (72000 + 2 * (4 - math.pi) / 4 * 4 * 60) * mm ** 3,
                               delta=1e-12 * 72e-6)                         # P-0a's fin R2, 72.103008882 cm3


# -- R-190, R-196 (b), R-196a: the size ------------------------------------------------------------------------------

class TheSizeSweep(unittest.TestCase):
    """The 40 mm cube: all 12 edges rounded and bevelled, one corner's three edges rounded, at R-190's sizes. The table
    is printed; each row is held to its closed form or its refusal's words."""

    @classmethod
    def setUpClass(cls):
        every = sigs(CUBE)
        corner = sigs(CORNER_CUBE)
        corner = [s for s in corner if sum(1 for k in range(3) if s["box"][k + 3] > A - 1e-6) == 3]
        cls.rows = {}
        for case, op, of, which, form in (("12 round", "round", CUBE, every, rounded_all),
                                          ("12 bevel", "bevel", CUBE, every, bevelled_all),
                                          ("corner round", "round", CORNER_CUBE, corner, corner_round)):
            for size in SIZES:
                want = form(A, size * mm)
                try:
                    record, _faces = g4cad.describe_edges({"op": op, "of": of, "which": which, "size": size * mm}, "Cube")
                    cls.rows[case, size] = ("MADE", record["volume_m3"], want, abs(record["volume_m3"] - want) / want)
                except g4cad.CadError as error:
                    cls.rows[case, size] = ("REFUSED", str(error), want, None)
        print("\nR-190 SWEEP, 40 mm cube: case | size mm | door | volume cm3 or words | closed form cm3 | rel")
        for (case, size), (how, got, want, rel) in cls.rows.items():
            print(f"  {case} | {size} | {how} | " + (f"{got * 1e6:.9f} | {want * 1e6:.9f} | {rel:.1e}" if how == "MADE"
                                                     else f"{got} | {want * 1e6:.9f} | -"))

    def test_below_half_the_side_each_is_its_closed_form(self):
        for case in ("12 round", "12 bevel"):
            for size in (1, 5, 10, 19):
                how, _got, _want, rel = self.rows[case, size]
                self.assertEqual(how, "MADE", (case, size))
                self.assertLessEqual(rel, 1e-9, (case, size))

    def test_at_and_past_half_the_side_each_is_refused(self):
        self.assertRegex(self.rows["12 round", 20][1], r"^Cube: OpenCASCADE could not round those edges at 20 mm: "
                                                        r"Could not compute fillet$")
        for size in (21, 25):
            self.assertRegex(self.rows["12 round", size][1],
                             rf"^Cube: a round of {size} mm of those edges makes a solid of [0-9.]+ cm3, 0 cm3 of it "
                             r"inside the body of 64 cm3 it is made from; a round of outer edges takes material away, "
                             r"so what it makes lies inside the body and is smaller\. At this size the result is not a "
                             r"round of those edges\.$")
        for size in (20, 21, 25):
            self.assertRegex(self.rows["12 bevel", size][1], rf"^Cube: OpenCASCADE could not bevel those edges at "
                                                              rf"{size} mm: Could not compute chamfer$")

    def test_one_corner_is_made_to_25(self):
        for size in SIZES:
            how, _got, _want, rel = self.rows["corner round", size]
            self.assertEqual(how, "MADE", size)
            self.assertLessEqual(rel, 1e-9, size)

    def test_the_bevels_corner_is_a_flat_triangle(self):
        d = 5 * mm
        faces = g4cad.describe_edges({"op": "bevel", "of": CUBE, "which": sigs(CUBE), "size": d}, "Cube")[1]
        triangles = [s for _t, s in faces if s["type"] == "Plane" and abs(s["area"] - math.sqrt(3) / 2 * d * d) <= 1e-15]
        self.assertEqual((len(faces), len(triangles)), (26, 8))

    def test_a_failed_intersection_is_the_containments_own_refusal(self):
        gmsh = g4cad._gmsh()
        failed = Exception("Intersection failed - BOPAlgo_AlertBuilderFailed")
        with mock.patch.object(gmsh.model.occ, "intersect", side_effect=failed):
            with self.assertRaisesRegex(g4cad.CadError, r"^Cube: at this size \(5 mm\) OpenCASCADE cannot tell whether "
                                        r"the result lies inside the body \(its words: Intersection failed - "
                                        r"BOPAlgo_AlertBuilderFailed\), so it is not taken as a round of those edges\.$"):
                g4cad.describe_edges({"op": "round", "of": CUBE, "which": sigs(CUBE), "size": 5 * mm}, "Cube")

    def test_the_question_is_asked_in_a_model_of_its_own(self):
        gmsh = g4cad._gmsh()
        made = []
        real = gmsh.model.add
        which = sigs(CUBE)[:1]
        with mock.patch.object(gmsh.model, "add", side_effect=lambda name: (made.append(name), real(name))[1]):
            g4cad.describe_edges({"op": "round", "of": CUBE, "which": which, "size": 5 * mm}, "Cube")
        self.assertEqual(made, ["rounded", "edges question"])


class TheContainmentTolerance(unittest.TestCase):
    """R-197 (the Reviewer's NOTE A): R-196 (b)'s tolerance, tested as door P's after-net is. The volume of the made
    solid found inside `of` (the intersection's) is moved by a stand-in, in the question's own model only: off by 2e-9 of
    `of`'s volume it is refused, by 5e-10 held - at an outer edge (the cube's) and an inner one (the L's)."""

    @staticmethod
    def moved(off):
        """occ.intersect and occ.getMass, the solids the intersection made reported `off` m3 larger, in the question."""
        gmsh = g4cad._gmsh()
        intersect, mass, common = gmsh.model.occ.intersect, gmsh.model.occ.getMass, set()

        def intersected(*args, **kwargs):
            out = intersect(*args, **kwargs)
            common.update(tag for dim, tag in out[0] if dim == 3)
            return out

        def measured(dim, tag):
            inside = dim == 3 and tag in common and gmsh.model.getCurrent() == "edges question"
            return mass(dim, tag) + (off if inside else 0.0)
        return (mock.patch.object(gmsh.model.occ, "intersect", side_effect=intersected),
                mock.patch.object(gmsh.model.occ, "getMass", side_effect=measured))

    def test_its_tolerance(self):
        outer = sigs(CUBE)[:1]
        inner = where(sigs(ELL), lambda b: near(b[0], 10) and near(b[1], 10) and near(b[3], 10) and near(b[4], 10))
        for edge, of, which, whole in (("outer", CUBE, outer, A ** 3), ("inner", ELL, inner, 7000 * mm ** 3)):
            for share, held in ((2e-9, False), (-2e-9, False), (5e-10, True), (-5e-10, True)):
                with self.subTest(edge=edge, share=share):
                    first, second = self.moved(share * whole)
                    with first, second:
                        recipe = {"op": "round", "of": of, "which": which, "size": 2 * mm}
                        if held:
                            self.assertGreater(g4cad.describe_edges(recipe, "It")[0]["volume_m3"], 0)
                        else:
                            with self.assertRaisesRegex(g4cad.CadError, r"^It: a round of 2 mm of those edges makes a "
                                                        r"solid of .* At this size the result is not a round of those "
                                                        r"edges\.$"):
                                g4cad.describe_edges(recipe, "It")


# -- chained (P-0e) -------------------------------------------------------------------------------------------------

class Chained(unittest.TestCase):
    """P-0e: the cube's vertical edge at x = y = 40 mm rounded R5, then an edge of that round found by its signature."""

    @classmethod
    def setUpClass(cls):
        up = where(sigs(CORNER_CUBE), lambda b: near(b[0], 40) and near(b[1], 40) and b[5] - b[2] > 39)
        cls.first = edged("First", "round", CORNER_CUBE, up, 5 * mm)
        found = sigs(cls.first)
        cls.arc = [s for s in found if s["type"] != "Line" and near(s["box"][2] / mm, 40) and near(s["box"][5] / mm, 40)]
        cls.tangent = where(found, lambda b: near(b[0], 40) and near(b[3], 40) and near(b[1], 35) and b[5] - b[2] > 39)

    def test_a_round_of_a_round_and_a_bevel_of_a_round(self):
        self.assertEqual((len(self.arc), len(self.tangent)), (1, 1))
        for op, want in (("round", 63.719170105), ("bevel", 63.631784595)):
            record, _ = g4cad.describe_edges({"op": op, "of": self.first, "which": self.arc, "size": 2 * mm}, "Second")
            self.assertAlmostEqual(record["volume_m3"] * 1e6, want, delta=5e-10)

    def test_the_rounds_tangent_edge_is_a_smooth_meeting(self):
        with self.assertRaisesRegex(g4cad.CadError, r"^Second: its two faces meet smoothly at a line of 40 mm"):
            g4cad.describe_edges({"op": "round", "of": self.first, "which": self.tangent, "size": 2 * mm}, "Second")


# -- R-191, R-192, R-193, meshing -----------------------------------------------------------------------------------

class ThePlumbing(Files):

    def rounded(self, size=5 * mm, of=CUBE):
        return {"op": "round", "of": of, "which": sigs(of), "size": size}

    def test_the_solid_alone(self):
        recipe = self.rounded()

        def build(g):
            solids = g4cad.bring_in(g, {"edges": recipe}, "Cube")
            return solids, {d: len(g.model.getEntities(d)) for d in range(4)}, len(g4cad.faces_of(g, solids[0]))
        solids, counts, faces = session(build)
        self.assertEqual((len(solids), counts[3], counts[2]), (1, 1, faces))

    def test_what_else_the_operation_made_is_taken_away(self):
        """A stand-in round that also leaves a point and a box beside its solid: both are taken away (R-191). The real
        round leaves nothing beside it and its solid takes `of`'s own tag (probe_survivors_out.txt)."""
        recipe = self.rounded()
        gmsh = g4cad._gmsh()
        real = gmsh.model.occ.fillet

        def fillet(*args, **kwargs):
            out = real(*args, **kwargs)
            gmsh.model.occ.addPoint(0.1, 0.1, 0.1)
            gmsh.model.occ.addBox(0.1, 0.1, 0.1, 0.01, 0.01, 0.01)
            return out

        def build(g):
            solids = g4cad.bring_in(g, {"edges": recipe}, "Cube")
            return len(solids), {d: len(g.model.getEntities(d)) for d in range(4)}
        alone = session(build)
        with mock.patch.object(gmsh.model.occ, "fillet", side_effect=fillet):
            beside = session(build)
        self.assertEqual(alone[0], 1)
        self.assertEqual(beside, alone)

    def test_as_the_of_of_a_boolean_and_with_a_profile_as_its_of(self):
        pin = box("Pin", (2 * mm, 2 * mm, 30 * mm))
        recipe = {"op": "cut", "of": {"name": "Rounded", "shape": "cad", "params": {"edges": self.rounded()}},
                  "with": [pin]}
        record, _ = g4cad.describe_boolean(recipe, "Holed")
        self.assertAlmostEqual(record["volume_m3"], rounded_all(A, 5 * mm) - 16 * mm ** 2 * A, delta=1e-9 * 64e-6)
        plate = {"name": "Plate", "shape": "cad", "unit": "m", "params": {"profile": {
            "outline": [{"line": [[x0 * mm, y0 * mm], [x1 * mm, y1 * mm]]} for (x0, y0), (x1, y1) in
                        (((-20, -10), (20, -10)), ((20, -10), (20, 10)), ((20, 10), (-20, 10)), ((-20, 10), (-20, -10)))],
            "pull": {"length": 0.01}}}}
        upright = where(sigs(plate), lambda b: b[5] - b[2] > 9)
        record, _ = g4cad.describe_edges({"op": "round", "of": plate, "which": upright, "size": 2 * mm}, "Plate")
        self.assertAlmostEqual(record["volume_m3"], (800 - (4 - math.pi) * 4) * 10 * mm ** 3, delta=1e-9 * 8e-6)

    def test_as_the_second_operand(self):
        """The solid is the one the operation made, not every solid in the model: here a block is in it first."""
        small = box("Small", (5 * mm, 5 * mm, 5 * mm))
        rounded = {"name": "Rounded", "shape": "cad", "params": {"edges": self.rounded(1 * mm, small)}}
        record, _ = g4cad.describe_boolean({"op": "cut", "of": box("Block", (30 * mm, 30 * mm, 30 * mm)),
                                            "with": [rounded]}, "Holed")
        self.assertAlmostEqual(record["volume_m3"], (60 * mm) ** 3 - rounded_all(10 * mm, 1 * mm), delta=1e-9 * 216e-6)

    def test_its_digest_refreshed_and_files(self):
        recipe = self.rounded()
        self.assertNotEqual(g4cad.source_digest({"boolean": recipe}), g4cad.source_digest({"edges": recipe}))
        first, _ = g4cad.describe_edges(recipe, "Cube")
        second, _ = g4cad.describe_edges(recipe, "Cube")
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(g4cad.source_digest({"edges": recipe}), first["digest"])
        self.assertFalse(g4cad.changed(first))
        bigger = dict(recipe, of=box("Cube", (21 * mm, 20 * mm, 20 * mm)))
        self.assertNotEqual(g4cad.source_digest({"edges": bigger}), first["digest"])
        self.assertNotEqual(g4cad.source_digest({"edges": dict(recipe, size=4 * mm)}), first["digest"])
        self.assertEqual(sorted(first), ["area_m2", "box_m", "digest", "edges", "faces", "volume_m3"])
        self.assertEqual((first["faces"], g4cad.files_of(first)), ({}, []))
        block = self.parts["box"]
        on_file = {"edges": {"op": "bevel", "of": block, "which": sigs(block)[:1], "size": 1 * mm}}
        self.assertEqual(g4cad.files_of(on_file), [block["params"]])
        holed = {"boolean": {"op": "cut", "of": {"name": "B", "shape": "cad", "params": on_file},
                             "with": [box("Pin", (1 * mm, 1 * mm, 1 * mm))]}}
        self.assertEqual(g4cad.files_of(holed), [block["params"]])
        self.assertEqual(len(g4cad.source_digest(on_file)), 64)
        first["faces"] = {"top": [g4cad.describe_edges(recipe)[1][0][1]]}
        again = g4cad.refreshed(first)
        self.assertEqual((again["digest"], again["volume_m3"], again["faces"]),
                         (first["digest"], first["volume_m3"], first["faces"]))

    def test_surface_has_every_edge_and_flags_seams_and_poles(self):
        record, _ = g4cad.describe_edges(self.rounded(), "Cube")
        drawn = g4cad.surface(record, "Cube")
        count = session(lambda g: len(g4cad.edges_of(g, g4cad.bring_in(g, record, "Cube")[0])))
        # each rounded corner's patch has one edge of no length (P-0e): 8 flagged, all poles
        flagged = [e for e in drawn["edges"] if e["seam"]]
        self.assertEqual((len(drawn["edges"]), len(flagged)), (count, 8))
        self.assertTrue(all(e["signature"]["length"] < 1e-12 and len(e["points"]) == 1 for e in flagged))
        self.assertTrue(drawn["outward"])
        self.assertEqual(sorted(drawn), ["edges", "face", "faces", "meets", "outward", "points", "size", "triangles",
                                         "volume_m3"])
        for line in drawn["edges"]:
            self.assertEqual(sorted(line), ["points", "seam", "signature"])
            if line["seam"]:
                continue
            if line["signature"]["type"] == "Line":
                self.assertEqual(len(line["points"]), 2)
            else:
                self.assertGreaterEqual(len(line["points"]), 9)
        for name, flagged in (("cylinder", 1), ("sphere", 3), ("turn360", 2)):
            drawn = g4cad.surface(self.parts[name]["params"], name)
            self.assertEqual(sum(e["seam"] for e in drawn["edges"]), flagged, name)
        circle = [e for e in g4cad.surface(self.parts["cylinder"]["params"], "c")["edges"] if e["signature"]["type"] == "Circle"]
        self.assertEqual(len(circle), 2)
        for e in circle:
            self.assertTrue(all(abs(math.hypot(x, y) - 10 * mm) <= 1e-9 * 10 * mm for x, y, _z in e["points"]))

    def test_each_made_body_meshes(self):
        foot = where(sigs(FIN), lambda b: near(b[2], 4) and near(abs(b[0]), 5) and b[4] - b[1] > 59)
        for name, recipe, size in (("Rounded", self.rounded(), 3e-3),
                                   ("Bevelled", dict(self.rounded(), op="bevel"), 3e-3),
                                   ("Sink", {"op": "round", "of": FIN, "which": foot, "size": 2 * mm}, 5e-3)):
            with self.subTest(body=name):
                record, _ = g4cad.describe_edges(recipe, name)
                body = g4volmesh.Body.from_volume({"name": name, "shape": "cad", "params": record}).mesh(size)
                self.assertGreater(len(body.elements), 0)
                self.assertEqual(body.notes, [])

    def test_the_old_apps_readers(self):
        import g4spatialpage
        for op in ("round", "bevel"):
            record, _ = g4cad.describe_edges(dict(self.rounded(), op=op), "Cube")
            said = g4spatialpage.SpatialWorkspace._size_text({"shape": "cad", "unit": "m", "params": record})
            self.assertIn(f"made by {op}", said)
            self.assertAlmostEqual(g4preview.part_outline({"params": record})["hx"], 20.0, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
