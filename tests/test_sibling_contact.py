"""
Sibling bodies whose faces touch share an area (core finding F-7).

Two bodies under one mother were given an area only as concentric shells or
two unturned boxes face to face; every other meeting was 0.0 with nothing said,
so heat.lumped and heat.stack_1d carried nothing across a face that exists
(MSG_CORE_F7_DIAG, D-7a: 38 of 53 placements). GATE_CORE_F7_CODE_WORD:

  R-203  the app's own shapes by closed forms - tube ends meeting (two annuli),
         a tube's end and a box face either way, shells on one axis whose
         centres differ along it - each against OpenCASCADE's shared area
  R-204  a turned box or tube refused in every pair a form serves
  R-205  a CAD part beside anything: OpenCASCADE's area where the two may
         touch, or a refusal by name where it cannot be asked
  R-206  a mesh that may touch a sibling refused by name where a method that
         conducts or diffuses across found contacts holds both; 0 elsewhere
  R-207  heat.stack_1d refuses a contact across a tube's end, contact_face
         stated or not: a tube's profile runs from its bore to its rim

Every number here is printed beside the one it is held to.
"""

import copy
import importlib.util
import io
import json
import math
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4blocks  # noqa: E402,F401
import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4gen  # noqa: E402
import g4molecule  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402
import g4volmesh  # noqa: E402

HAVE_GMSH = importlib.util.find_spec("gmsh") is not None

ENGINES = os.path.join(ROOT, "examples", "engines")
BODY = {"mother": "World", "unit": "cm", "pos_unit": "cm", "material": "G4_Fe", "sensitive": True}


def box(name, hx, hy, hz, x=0.0, y=0.0, z=0.0, turn=None):
    v = dict(BODY, name=name, shape="box", params={"half_x": hx, "half_y": hy, "half_z": hz},
             pos={"x": x, "y": y, "z": z})
    if turn:
        v["rotation"] = {"axis": turn[0], "angle": turn[1]}
    return v


def tube(name, rmin, rmax, hz, x=0.0, y=0.0, z=0.0, turn=None):
    v = dict(BODY, name=name, shape="tube", params={"rmin": rmin, "rmax": rmax, "half_z": hz},
             pos={"x": x, "y": y, "z": z})
    if turn:
        v["rotation"] = {"axis": turn[0], "angle": turn[1]}
    return v


def sphere(name, rmin, rmax, x=0.0):
    return dict(BODY, name=name, shape="sphere", params={"rmin": rmin, "rmax": rmax}, pos={"x": x, "y": 0, "z": 0})


def _wall():
    with open(os.path.join(ENGINES, "wall_study.json"), encoding="utf-8") as fh:
        volumes = {v["name"]: v for v in json.load(fh)["model"]["geometry"]["volumes"]}
    for v in volumes.values():
        v["params"]["file"] = os.path.join(ENGINES, "wall.step")
    return volumes


WALL = _wall()


def cad(name, which="Lower", pos=(0.0, 0.0, 0.0)):
    v = copy.deepcopy(WALL[which])
    v["name"] = name
    v["pos"] = {"x": pos[0], "y": pos[1], "z": pos[2]}
    return v


def area(*bodies):
    return math.fsum(x[2] for x in g4regions.find_interfaces([copy.deepcopy(v) for v in bodies]))


def occ(a, b):
    return g4volmesh.what_they_share(copy.deepcopy(a), copy.deepcopy(b), {a["name"]: a, b["name"]: b})


# The app's shapes as D-7a placed them (cm); a face, a line or a point each.
APP_ROWS = [
    ("box/box face to face", box("A", 0.5, 1, 1), box("B", 0.5, 1, 1, x=1.0)),
    ("box/box apart", box("A", 0.5, 1, 1), box("B", 0.5, 1, 1, x=1.5)),
    ("box/box edge to edge", box("A", 0.5, 1, 1), box("B", 0.5, 1, 1, x=1.0, y=2.0)),
    ("tube/tube shells, one centre", tube("A", 0, 1, 1), tube("B", 1, 2, 1)),
    ("tube/tube end to end", tube("A", 0, 1, 1), tube("B", 0, 1, 1, z=2.0)),
    ("tube/tube end to end, B below", tube("A", 0, 1, 1), tube("B", 0.2, 0.6, 1, x=0.1, z=-2.0)),
    ("tube/tube ends, coaxial annuli", tube("A", 0.5, 1, 1), tube("B", 0.3, 0.8, 1, z=2.0)),
    ("tube/tube ends, offset annulus", tube("A", 0, 1, 1), tube("B", 0.2, 0.4, 1, x=0.3, z=2.0)),
    ("tube/tube ends, over an edge", tube("A", 0.5, 1, 1), tube("B", 0, 0.5, 1, x=1.0, z=2.0)),
    ("tube/tube side by side", tube("A", 0, 1, 1), tube("B", 0, 1, 1, x=2.0)),
    ("tube/tube shells, centres apart in z", tube("A", 0, 1, 1), tube("B", 1, 1.5, 0.5, z=0.8)),
    ("sphere/sphere shells", sphere("A", 0, 1), sphere("B", 1, 2)),
    ("sphere/sphere tangent", sphere("A", 0, 1), sphere("B", 0, 1, x=2.0)),
    ("sphere/box tangent", sphere("A", 0, 1), box("B", 0.5, 1, 1, x=1.5)),
    ("sphere in a tube's bore", sphere("A", 0, 1), tube("B", 1, 2, 2)),
    ("box/tube, the tube on the box", box("A", 2, 2, 2), tube("B", 0, 1, 1, z=3.0)),
    ("box/tube, an annulus centred", box("A", 2, 2, 2), tube("B", 0.5, 1, 1, z=3.0)),
    ("box/tube, a disc offset", box("A", 2, 2, 2), tube("B", 0, 0.5, 1, x=1.0, z=3.0)),
    ("box/tube, over the face's edge", box("A", 2, 2, 2), tube("B", 0.3, 1, 1, x=1.5, z=3.0)),
    ("tube/box, a square on the end", tube("A", 0, 1, 1), box("B", 0.5, 0.5, 0.5, z=1.5)),
    ("tube/box, a square offset", tube("A", 0, 1, 1), box("B", 0.3, 0.3, 0.3, x=0.4, y=0.2, z=1.3)),
    ("tube/box, over the rim and the bore", tube("A", 0.4, 1, 1), box("B", 0.5, 0.5, 0.5, x=0.9, z=1.5)),
    ("box/tube, a tube's side on a face", box("A", 0.5, 1, 1), tube("B", 0, 0.5, 0.5, x=1.0)),
]
CAD_ROWS = [
    ("cad/cad face to face", cad("Lower"), cad("Upper", "Upper")),
    ("cad/cad, Upper moved 5 mm in x", cad("Lower"), cad("Upper", "Upper", (0.005, 0.0, 0.0))),
    ("cad/cad, over an edge", cad("Lower"), cad("Upper", "Upper", (0.005, 0.005, 0.0))),
    ("cad/box on the part", cad("A"), dict(box("B", 1, 1, 0.5, x=1, y=1, z=1.0))),
    ("cad/box over an edge", cad("A"), box("B", 0.5, 0.5, 0.25, x=2.0, y=1.0, z=0.75)),
    ("cad/tube half over an edge", cad("A"), tube("B", 0, 0.5, 0.5, x=1.0, z=1.0)),
    ("cad/tube an annulus", cad("A"), tube("B", 0.2, 0.4, 0.5, x=0.6, y=1.3, z=1.0)),
    ("cad/sphere apart", cad("A"), sphere("B", 0, 0.5, x=3.0)),
]
# The pairs of each krusty study that meet radius to radius with centres apart along their axis (D-7g's 22).
KRUSTY_OFFSET = [("Clamp%d" % i, "RadialMLI") for i in range(6)] + [
    ("LowerMLI", "Can"), ("UpperMLI", "Can"), ("LowerReflector", "Can"), ("UpperReflector", "Can"), ("Plug1", "Can")]


def compiled(volumes, temps, method, params=None, where=None):
    """A study holding `volumes`, the named ones at their temperatures in UO2, one heat domain."""
    config = g4gen.default_config()
    config["volumes"] = copy.deepcopy(volumes)
    spec = g4regions.SystemSpec.from_config(config)
    for name, t in temps.items():
        spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)], density=10.4)
        spec.regions[name].temperature = t
    study = g4study.Study("f7")
    study.goals = [g4study.Goal(quantity="temperature", where=[n]) for n in temps]
    study.domains.append(g4study.Domain(capability="heat", method=method,
                                        where=list(where if where is not None else temps),
                                        params=dict(params or {}), why="asked for"))
    study.schedule.update(t_end=100.0, dt=1.0)
    with redirect_stdout(io.StringIO()):
        plan = g4compile.compile_study(study, spec)
    model = None
    if plan.model is not None:
        model = next((b for b in plan.model.blocks.values() if isinstance(b, g4domain.CoupledModel)), None)
    return plan, model


def said(plan):
    return " ".join(list(plan.problems) + list(plan.unavailable))


@unittest.skipUnless(HAVE_GMSH, "OpenCASCADE (gmsh) is what the forms are held to")
class TheAppsShapesShareWhatOpenCascadeSays(unittest.TestCase):
    """R-203: each form within 1e-12 of OpenCASCADE's shared area; a line or a point is 0."""

    def test_every_placement(self):
        print()
        for title, a, b in APP_ROWS:
            kind, value = occ(a, b)
            got = area(a, b)
            with self.subTest(title):
                if kind == "face":
                    rel = abs(got - value) / value
                    print("  %-40s %.12g m2 | OCC %.12g m2 | rel %.3g" % (title, got, value, rel))
                    self.assertLessEqual(rel, 1e-12)
                else:
                    print("  %-40s %.12g m2 | OCC %s" % (title, got, kind))
                    self.assertEqual(kind, "line or point")
                    self.assertEqual(got, 0.0)

    def test_one_centre_gives_the_number_it_gave(self):
        a, b = tube("A", 0, 1, 1), tube("B", 1, 2, 1)
        self.assertEqual(area(a, b), 2.0 * math.pi * 0.01 * 2.0 * 0.01)

    def test_the_offset_shells_of_each_krusty_study(self):
        print()
        for name in ("krusty_study.json", "krusty_free_run_study.json"):
            with redirect_stdout(io.StringIO()):
                spec = g4study.Study.load(os.path.join(ENGINES, name)).spec()
            import g4placement
            volumes = [v for v in g4placement.volumes(spec.config) if isinstance(v, dict)]
            by_name = {v["name"]: v for v in volumes}
            found = {frozenset((a, b)): ar for a, b, ar, _d in g4regions.find_interfaces(copy.deepcopy(volumes))}
            for a, b in KRUSTY_OFFSET:
                kind, value = g4volmesh.what_they_share(copy.deepcopy(by_name[a]), copy.deepcopy(by_name[b]), by_name)
                got = found.get(frozenset((a, b)), 0.0)
                rel = abs(got - value) / value
                print("  %-28s %s/%s %.12g m2 | OCC %s %.12g | rel %.3g" % (name, a, b, got, kind, value, rel))
                self.assertEqual(kind, "face")
                self.assertLessEqual(rel, 1e-12)


class ATurnedBodyIsRefusedWhereAFormServes(unittest.TestCase):
    """R-204: mixed box/tube pairs too; a spin that changes nothing is refused as before."""

    ROWS = [
        ("box/tube, the tube turned to lie on the box", box("A", 0.5, 1, 1), tube("B", 0, 0.5, 0.5, x=1.0, turn=([0, 1, 0], 90))),
        ("box/tube, the box turned 45 deg", box("A", 1, 1, 1, turn=([0, 0, 1], 45)), tube("B", 0, 1, 0.5, x=0.8, z=1.5)),
        ("box/tube, the tube spun about its axis", box("A", 2, 2, 2), tube("B", 0.5, 1, 1, z=3.0, turn=([0, 0, 1], 30))),
        ("tube/tube, B spun about its axis", tube("A", 0, 1, 1), tube("B", 0, 1, 1, z=2.0, turn=([0, 0, 1], 30))),
        ("box/box, B spun onto itself", box("A", 0.5, 1, 1), box("B", 0.5, 0.5, 1, x=1.0, turn=([0, 0, 1], 90))),
    ]

    def test_each_is_refused_by_name(self):
        for title, a, b in self.ROWS:
            with self.subTest(title):
                with self.assertRaises(g4regions.SystemError) as caught:
                    area(a, b)
                self.assertIn("is turned", str(caught.exception))
                turned = a["name"] if a.get("rotation") else b["name"]
                self.assertIn(turned, str(caught.exception))

    def test_a_stated_zero_turn_is_no_turn(self):
        a, b = box("A", 2, 2, 2), tube("B", 0, 1, 1, z=3.0, turn=([0, 0, 1], 0))
        self.assertAlmostEqual(area(a, b), math.pi * 1e-4, delta=1e-16)


@unittest.skipUnless(HAVE_GMSH, "a CAD part's contact is OpenCASCADE's")
class ACadPartSharesWhatOpenCascadeSays(unittest.TestCase):
    """R-205: OpenCASCADE's area where the two may touch; a refusal by name where it cannot be asked."""

    def setUp(self):
        g4regions._OCC_CONTACTS.clear()

    def test_every_placement(self):
        print()
        for title, a, b in CAD_ROWS:
            kind, value = occ(a, b)
            got = area(a, b)
            print("  %-34s %.12g m2 | OCC %s %s" % (title, got, kind, value))
            with self.subTest(title):
                self.assertEqual(got, value if kind == "face" else 0.0)
        self.assertGreater(area(*CAD_ROWS[0][1:]), 0.0)

    def test_apart_is_not_asked(self):
        a, b = CAD_ROWS[-1][1:]
        self.assertFalse(g4regions.may_touch(a, b, {a["name"]: a, b["name"]: b}))
        with mock.patch.object(g4volmesh, "what_they_share", side_effect=AssertionError("asked")):
            self.assertEqual(area(a, b), 0.0)

    def test_asked_once_per_placement(self):
        a, b = CAD_ROWS[0][1:]
        first = area(a, b)
        with mock.patch.object(g4volmesh, "what_they_share", side_effect=AssertionError("asked again")):
            self.assertEqual(area(a, b), first)
        moved = cad("Upper", "Upper", (0.005, 0.0, 0.0))
        self.assertAlmostEqual(area(a, moved), 3e-4, delta=1e-15)

    def test_where_opencascade_cannot_be_asked_it_says_so(self):
        a, b = CAD_ROWS[0][1:]
        with mock.patch.object(g4volmesh, "_gmsh", side_effect=g4volmesh.MeshError("gmsh is not installed")):
            with self.assertRaises(g4regions.SystemError) as caught:
                area(a, b)
        words = str(caught.exception)
        for part in ("Lower", "Upper", "OpenCASCADE", "gmsh is not installed"):
            self.assertIn(part, words)

    def test_an_overlap_gets_what_it_got(self):
        a, b = cad("A"), box("B", 0.5, 0.5, 0.5, x=1.0, y=1.0, z=0.25)      # the box sits inside the part
        self.assertEqual(occ(a, b)[0], "overlap")
        self.assertEqual(area(a, b), 0.0)

    def test_a_lumped_study_conducts_across_the_parts(self):
        plan, model = compiled([cad("Lower"), cad("Upper", "Upper")], {"Lower": 400.0, "Upper": 300.0}, "lumped")
        self.assertTrue(plan.wired(), said(plan))
        self.assertEqual([(a, b, round(ar, 12)) for a, b, ar, _d in model.interfaces], [("Lower", "Upper", 4e-4)])


class AMeshIsRefusedWhereItWouldBeRead(unittest.TestCase):
    """R-206: refused by name where a contact reader holds both and the two may touch; 0 and nothing said elsewhere."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="f7_mesh_")
        cls.stl = os.path.join(cls.folder, "cube.stl")
        corners = [(x, y, z) for x in (-5, 5) for y in (-10, 10) for z in (-10, 10)]
        quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        with open(cls.stl, "w", encoding="ascii") as fh:
            fh.write("solid cube\n")
            for q in quads:
                for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                    fh.write(" facet normal 0 0 0\n  outer loop\n")
                    for i in tri:
                        fh.write("   vertex %g %g %g\n" % corners[i])
                    fh.write("  endloop\n endfacet\n")
            fh.write("endsolid cube\n")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def mesh(self, name, x=0.0):
        return dict(BODY, name=name, shape="mesh", params={"file": self.stl, "unit": "mm"}, pos={"x": x, "y": 0, "z": 0})

    def test_no_area_is_guessed(self):
        self.assertEqual(area(self.mesh("A"), box("B", 0.5, 1, 1, x=1.0)), 0.0)
        self.assertEqual(area(self.mesh("A"), self.mesh("B", 1.0)), 0.0)

    def test_refused_where_heat_holds_both(self):
        for method in ("lumped", "stack_1d"):
            for other in (box("B", 0.5, 1, 1, x=1.0), self.mesh("B", 1.0)):
                with self.subTest(method=method, other=other["shape"]):
                    plan, _model = compiled([self.mesh("A"), other], {"A": 400.0, "B": 300.0}, method)
                    self.assertFalse(plan.wired())
                    words = said(plan)
                    for part in ("A / B", "imported surface mesh", "heat." + method, "meshfem"):
                        self.assertIn(part, words)

    def test_not_refused_where_nothing_holds_both(self):
        plan, model = compiled([self.mesh("A"), box("B", 0.5, 1, 1, x=1.0)], {"A": 400.0, "B": 300.0}, "lumped",
                               where=["B"])
        self.assertTrue(plan.wired(), said(plan))
        self.assertEqual(model.interfaces, [])

    def test_not_refused_where_the_two_are_apart(self):
        plan, _model = compiled([self.mesh("A"), box("B", 0.5, 1, 1, x=3.0)], {"A": 400.0, "B": 300.0}, "lumped")
        self.assertTrue(plan.wired(), said(plan))


class AStackHasNoCellAtATubesEnd(unittest.TestCase):
    """R-207: heat.stack_1d refuses a contact across a tube's end, contact_face stated or not."""

    def test_refused_stated_or_not(self):
        pairs = [("tube/tube end to end", [tube("A", 0, 1, 1), tube("B", 0, 1, 1, z=2.0)]),
                 ("a box on a tube's end", [tube("A", 0, 1, 1), box("B", 0.5, 0.5, 0.5, z=1.5)]),
                 ("a tube on a box", [box("A", 2, 2, 2), tube("B", 0, 1, 1, z=3.0)])]
        for title, volumes in pairs:
            for params in ({}, {"contact_face": "front"}, {"contact_face": "back"}):
                with self.subTest(title, params=params):
                    plan, _model = compiled(volumes, {"A": 400.0, "B": 300.0}, "stack_1d", params)
                    self.assertFalse(plan.wired())
                    self.assertIn("no cell at its end", said(plan))

    def test_shells_radius_to_radius_stand(self):
        plan, model = compiled([tube("A", 0, 1, 1), tube("B", 1, 2, 1)], {"A": 400.0, "B": 300.0}, "stack_1d")
        self.assertTrue(plan.wired(), said(plan))
        self.assertEqual(len(model.interfaces), 1)


class LumpedHeatCrossesTubeEnds(unittest.TestCase):
    """The fault itself: two tubes end to end now exchange heat, and what one loses the other gains."""

    def test_the_flow(self):
        plan, model = compiled([tube("A", 0, 1, 1), tube("B", 0, 1, 1, z=2.0)], {"A": 400.0, "B": 300.0}, "lumped")
        self.assertTrue(plan.wired(), said(plan))
        self.assertEqual(len(model.interfaces), 1)
        a, b, ar, distance = model.interfaces[0]
        y = list(model.initial_state())
        model.last_state = y
        model._external_inputs = {}
        dy = model.derivatives(0.0, y, {})
        lumped = next(d for d in model.domains if isinstance(d, g4domain.HeatLumped))
        flow, (sa, ca, _fa), (sb, cb, _fb) = lumped.contact_flow(model, y, a, b, ar, distance)
        ka = model.region(a).conductivity(model.at_temperature(y, a))
        kb = model.region(b).conductivity(model.at_temperature(y, b))
        expected = ar / (0.5 * distance / ka + 0.5 * distance / kb) * (y[sa] - y[sb])
        balance = ca * dy[sa] + cb * dy[sb]
        print()
        print("  area %.12g m2 (pi r2 %.12g), distance %.9g m, k %.9g / %.9g W/m/K" % (ar, math.pi * 1e-4, distance, ka, kb))
        print("  flow %.12g W, area x k / distance x dT %.12g W; C dT/dt summed %.3g W" % (flow, expected, balance))
        self.assertAlmostEqual(ar, math.pi * 1e-4, delta=1e-16)
        self.assertGreater(flow, 0.0)
        self.assertLessEqual(abs(flow - expected), 1e-12 * abs(expected))
        self.assertLessEqual(abs(balance), 1e-9 * abs(flow))
        self.assertLessEqual(abs(ca * dy[sa] + flow), 1e-9 * abs(flow))


if __name__ == "__main__":
    unittest.main(verbosity=1)
