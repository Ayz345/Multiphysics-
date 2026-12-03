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
         touch
  R-206  a mesh that may touch a sibling refused by name where a method that
         conducts or diffuses across found contacts holds both; 0 elsewhere
  R-207  heat.stack_1d refuses a contact across a tube's end, contact_face
         stated or not: a tube's profile runs from its bore to its rim

GATE_CORE_F7_STOP_RULING:

  R-212  ONE predicate, g4regions.ends_met (a tube a found contact meets
         across its END), read by R-207's refusal, by the catalog's offer of
         heat.stack_1d and contact.elastic_1d, and by contact.elastic_1d's own
         refusal (its thickness for a tube is the radial profile's)
  R-213  where OpenCASCADE cannot be asked, find_interfaces gives the pair no
         area and marks it, with the cause; the model step refuses it by name
         only where a contact reader holds both

GATE_CORE_F7_NOTES_RULING:

  R-215  R-206's and R-213's refusals fire wherever the model would carry
         something across the pair - one heat domain or two - each contact
         reader by its own `carries`, which its own wiring reads too
  R-216  ends_met counts a CAD partner by where OpenCASCADE's shared faces lie
         in the tube's own frame: an end plane an end, the outer cylinder only
         a side, anything else an end
  R-217  N-4: a child inside its mother meets no end of it (siblings only)

GATE_CORE_F7_BORE_RULING:

  R-220  a CAD face is placed END, OUTER or BORE in the tube's frame; ends_met
         counts an end, two places or a face it cannot place, and the refusal
         names which; a BORE or OUTER contact alone is radial, carried by
         heat.stack_1d at its front or back
  R-221  a stated contact_face on a tube held by heat.stack_1d must be where
         its radial contact lies (BORE front, OUTER back), a CAD partner's or
         R-203's shells', or it is refused by name; unstated as before
  R-222  a row that kills the membrane wiring's read of carries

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
import g4cad  # noqa: E402
import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4domain  # noqa: E402
import g4gen  # noqa: E402
import g4life  # noqa: E402
import g4mech  # noqa: E402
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


def spec_of(volumes, temps):
    """A system holding `volumes`, the named ones at their temperatures in UO2."""
    config = g4gen.default_config()
    config["volumes"] = copy.deepcopy(volumes)
    spec = g4regions.SystemSpec.from_config(config)
    for name, t in temps.items():
        spec.regions[name].mixture = g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)], density=10.4)
        spec.regions[name].temperature = t
    return spec


def compiled(volumes, temps, method, params=None, where=None, more=()):
    """A study holding `volumes`, the named ones at their temperatures in UO2, one heat domain (and `more`)."""
    spec = spec_of(volumes, temps)
    study = g4study.Study("f7")
    study.goals = [g4study.Goal(quantity="temperature", where=[n]) for n in temps]
    study.domains.append(g4study.Domain(capability="heat", method=method,
                                        where=list(where if where is not None else temps),
                                        params=dict(params or {}), why="asked for"))
    study.domains.extend(more)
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

    def test_where_opencascade_cannot_be_asked_the_pair_is_marked(self):
        """R-213: no area, as any pair it cannot measure, and marked with the cause - not raised."""
        a, b = CAD_ROWS[0][1:]
        marked = []
        with mock.patch.object(g4volmesh, "_gmsh", side_effect=g4volmesh.MeshError("gmsh is not installed")):
            found = g4regions.find_interfaces([copy.deepcopy(a), copy.deepcopy(b)], unmeasured=marked)
            self.assertEqual(area(a, b), 0.0)
        print()
        print("  marked: %s" % (marked,))
        self.assertEqual(found, [])
        self.assertEqual([(x, y) for x, y, _why in marked], [("Lower", "Upper")])
        for part in ("OpenCASCADE", "gmsh is not installed"):
            self.assertIn(part, marked[0][2])

    def test_where_opencascade_cannot_be_asked_a_reader_of_both_refuses(self):
        """R-213: refused at the model step by name, the cause in the words, where a contact reader holds both."""
        a, b = CAD_ROWS[0][1:]
        temps = {"Lower": 400.0, "Upper": 300.0}
        with mock.patch.object(g4volmesh, "_gmsh", side_effect=g4volmesh.MeshError("gmsh is not installed")):
            plan, _model = compiled([a, b], temps, "lumped")
            alone, _m = compiled([a, b], temps, "lumped", where=["Lower"])
        words = said(plan)
        print()
        print("  refused: %s" % words)
        self.assertFalse(plan.wired())
        for part in ("Lower / Upper", "heat.lumped", "OpenCASCADE", "gmsh is not installed", "meshfem"):
            self.assertIn(part, words)
        self.assertNotIn("..", words)
        self.assertTrue(alone.wired(), said(alone))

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


class NotOfferedWhereItIsRefused(unittest.TestCase):
    """R-212: one answer, g4regions.ends_met - a tube a found contact meets across its END - read by heat.stack_1d's
    refusal, by the catalog's offer of heat.stack_1d and contact.elastic_1d, and by contact.elastic_1d's refusal."""

    ROWS = [("tube/tube end to end", [tube("A", 0, 1, 1), tube("B", 0, 1, 1, z=2.0)], {"A": ["B"], "B": ["A"]}),
            ("a box on a tube's end", [tube("A", 0, 1, 1), box("B", 0.5, 0.5, 0.5, z=1.5)], {"A": ["B"]}),
            ("a tube on a box", [box("A", 2, 2, 2), tube("B", 0, 1, 1, z=3.0)], {"B": ["A"]}),
            ("a tube on a box, offset", [box("A", 2, 2, 2), tube("B", 0.3, 1, 1, x=1.5, z=3.0)], {"B": ["A"]}),
            ("shells radius to radius", [tube("A", 0, 1, 1), tube("B", 1, 2, 1)], {}),
            ("shells, centres apart in z", [tube("A", 0, 1, 1), tube("B", 1, 1.5, 0.5, z=0.8)], {}),
            ("a tube's side on a box face", [box("A", 0.5, 1, 1), tube("B", 0, 0.5, 0.5, x=1.0)], {}),
            ("tubes apart, end planes met", [tube("A", 0, 1, 1), tube("B", 0, 1, 1, x=3.0, z=2.0)], {})]
    TEMPS = {"A": 400.0, "B": 300.0}

    def offered(self, view, capability, name):
        return [m.id for m in g4catalog.capability(capability).applicable_methods(view.region(name), view)]

    def test_the_answer(self):
        print()
        for title, volumes, expected in self.ROWS:
            found = g4regions.ends_met(volumes, g4regions.find_interfaces(copy.deepcopy(volumes)))
            print("  %-30s %s" % (title, found))
            with self.subTest(title):
                self.assertEqual(found, expected)

    def test_the_offer_reads_it(self):
        print()
        for title, volumes, expected in self.ROWS:
            view = g4catalog.SystemView(spec_of(volumes, self.TEMPS))
            for name in ("A", "B"):
                heat, contact = self.offered(view, "heat", name), self.offered(view, "contact", name)
                print("  %-30s %s heat %s contact %s" % (title, name, heat, contact))
                with self.subTest(title, body=name):
                    self.assertEqual(view.region(name).ends_met, expected.get(name, []))
                    self.assertEqual("stack_1d" in heat, name not in expected)
                    self.assertIn("lumped", heat)
                    if view.region(name).touches:
                        self.assertEqual("elastic_1d" in contact, name not in expected)

    def test_the_resolver_does_not_pick_what_the_compile_refuses(self):
        print()
        for title, volumes, expected in self.ROWS:
            spec = spec_of(volumes, self.TEMPS)
            study = g4study.Study("f7")
            study.goals = [g4study.Goal(quantity="temperature", where=[n]) for n in self.TEMPS]
            study.schedule.update(t_end=100.0, dt=1.0)
            study.resolve(g4catalog.SystemView(spec))
            stack = {n for d in study.domains if (d.capability, d.method) == ("heat", "stack_1d") for n in d.where}
            with redirect_stdout(io.StringIO()):
                plan = g4compile.compile_study(study, spec)
                found = g4compile.refusal(study, spec)
            print("  %-30s stack_1d on %s, wired %s%s" % (title, sorted(stack), plan.wired(),
                                                          "" if found is None else ", " + found.kind))
            with self.subTest(title):
                self.assertFalse(stack & set(expected))
                self.assertNotIn("no cell at its end", said(plan))
                self.assertTrue(plan.wired() or found.kind == "input", said(plan))

    def test_a_pick_for_the_whole_system_reads_it_too(self):
        """A method picked for every body (a quantity of global scope, krusty_study's flux and criticality) acts in
        each, so it is offered only where each body takes it."""
        print()
        for title, volumes, expected in self.ROWS:
            view = g4catalog.SystemView(spec_of(volumes, self.TEMPS))
            everywhere = [m.id for c, m in g4study.Study("f7")._candidates("temperature", g4study.GLOBAL, view)
                          if c.id == "heat"]
            print("  %-30s heat everywhere %s" % (title, everywhere))
            with self.subTest(title):
                self.assertIn("lumped", everywhere)
                self.assertEqual("stack_1d" in everywhere, not expected)

    def test_contact_elastic_1d_refuses_across_a_tube_end(self):
        """Stated, not offered: its thickness for a tube is the profile from the bore to the rim."""
        contact = g4study.Domain(capability="contact", method="elastic_1d", where=["A", "B"], params={}, why="asked for")
        for title, volumes, _expected in self.ROWS[:3]:
            with self.subTest(title):
                plan, _model = compiled(volumes, self.TEMPS, "stack_1d", {"contact_face": "front"}, more=[contact])
                words = said(plan)
                print("  %-30s %s" % (title, words))
                self.assertFalse(plan.wired())
                for part in ("contact.elastic_1d", "across", "no face there to press on"):
                    self.assertIn(part, words)

    def test_one_answer_for_the_offer_and_the_refusals(self):
        """Where ends_met says otherwise, the offer and the stack's refusal both follow it."""
        ends, shells = self.ROWS[0][1], self.ROWS[4][1]
        with mock.patch.object(g4regions, "ends_met", return_value={}):
            view = g4catalog.SystemView(spec_of(ends, self.TEMPS))
            self.assertIn("stack_1d", self.offered(view, "heat", "A"))
            plan, _model = compiled(ends, self.TEMPS, "stack_1d")
            self.assertNotIn("no cell at its end", said(plan))
        with mock.patch.object(g4regions, "ends_met", return_value={"A": ["B"]}):
            view = g4catalog.SystemView(spec_of(shells, self.TEMPS))
            self.assertNotIn("stack_1d", self.offered(view, "heat", "A"))
            self.assertNotIn("elastic_1d", self.offered(view, "contact", "A"))
            plan, _model = compiled(shells, self.TEMPS, "stack_1d")
            self.assertIn("no cell at its end", said(plan))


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


def cube_stl(folder):
    """A 1 x 2 x 2 cm cube as an ASCII STL in `folder`, the mesh rows' body."""
    path = os.path.join(folder, "cube.stl")
    corners = [(x, y, z) for x in (-5, 5) for y in (-10, 10) for z in (-10, 10)]
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    with open(path, "w", encoding="ascii") as fh:
        fh.write("solid cube\n")
        for q in quads:
            for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                fh.write(" facet normal 0 0 0\n  outer loop\n")
                for i in tri:
                    fh.write("   vertex %g %g %g\n" % corners[i])
                fh.write("  endloop\n endfacet\n")
        fh.write("endsolid cube\n")
    return path


def heat(method, where, params=None):
    return g4study.Domain(capability="heat", method=method, where=list(where), params=dict(params or {}),
                          why="asked for")


class Stub:
    """A model as a contact reader's `carries` reads it: slots by (quantity, body), diffusivities, an owner."""

    def __init__(self, slots, diffusivity=(1e-9,), owner=None, conduction=True, names=("A", "B")):
        self.slots, self.diff, self.owner, self.conduction = dict(slots), list(diffusivity), owner, conduction
        self.regions = [type("R", (), {"name": n, "volume_litres": lambda self: 1.0})() for n in names]
        self.interfaces = [("A", "B", 1e-4, 1e-2)]

    def find(self, quantity, name):
        return self.slots.get((quantity, name))

    def diffusivity_indexed(self):
        return self.diff

    def contact_owner(self, _a, _b):
        return self.owner

    def region(self, name):
        return next(r for r in self.regions if r.name == name)


class TheModelStepAsksWhatTheModelCarries(unittest.TestCase):
    """R-215: R-206's and R-213's refusals fire wherever the model would carry something across the pair, one heat
    domain holding both or two; a pair nothing carries across stays wired; the wiring reads the same answer."""

    TEMPS = {"A": 400.0, "B": 300.0}

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="f7_split_")
        cls.stl = cube_stl(cls.folder)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def mesh(self, name, x=0.0):
        return dict(BODY, name=name, shape="mesh", params={"file": self.stl, "unit": "mm"}, pos={"x": x, "y": 0, "z": 0})

    def test_the_reviewers_three_splits_are_refused_by_name(self):
        print()
        rows = [("a mesh, heat.lumped in each", [self.mesh("A"), box("B", 0.5, 1, 1, x=1.0)], [heat("lumped", ["B"])],
                 ("A / B", "imported surface mesh", "heat.lumped")),
                ("a mesh, A lumped and B stack_1d", [self.mesh("A"), box("B", 0.5, 1, 1, x=1.0)],
                 [heat("stack_1d", ["B"])], ("A / B", "imported surface mesh", "heat.stack_1d"))]
        for title, volumes, more, parts in rows:
            with self.subTest(title):
                plan, _model = compiled(volumes, self.TEMPS, "lumped", where=["A"], more=more)
                words = said(plan)
                print("  %-34s %s" % (title, words[:150]))
                self.assertFalse(plan.wired())
                for part in parts:
                    self.assertIn(part, words)
        if not HAVE_GMSH:
            return
        g4regions._OCC_CONTACTS.clear()
        with mock.patch.object(g4volmesh, "_gmsh", side_effect=g4volmesh.MeshError("gmsh is not installed")):
            plan, _model = compiled([cad("Lower"), cad("Upper", "Upper")], {"Lower": 400.0, "Upper": 300.0}, "lumped",
                                    where=["Lower"], more=[heat("lumped", ["Upper"])])
        words = said(plan)
        print("  %-34s %s" % ("a CAD pair, heat.lumped in each", words[:150]))
        self.assertFalse(plan.wired())
        for part in ("Lower / Upper", "heat.lumped", "OpenCASCADE", "gmsh is not installed"):
            self.assertIn(part, words)

    def test_a_pair_nothing_carries_across_stays_wired(self):
        for title, where in (("heat in the mesh alone", ["A"]), ("heat in the box alone", ["B"])):
            with self.subTest(title):
                plan, model = compiled([self.mesh("A"), box("B", 0.5, 1, 1, x=1.0)], self.TEMPS, "lumped", where=where)
                self.assertTrue(plan.wired(), said(plan))
                self.assertEqual(model._contact_readers("A", "B"), [])

    def test_the_wiring_reads_the_same_answer(self):
        """Two boxes face to face, heat.lumped in each: conducted, and the split mesh refused; with heat's `carries`
        saying no, nothing crosses and nothing is refused - the wiring and the refusal read one answer."""
        boxes = [box("A", 0.5, 1, 1), box("B", 0.5, 1, 1, x=1.0)]
        split = [self.mesh("A"), box("B", 0.5, 1, 1, x=1.0)]
        flows = []
        for says in (None, False):
            patch = (mock.patch.object(g4domain.HeatLumped, "carries", lambda self, model, a, b: False)
                     if says is False else mock.patch.object(g4domain.HeatLumped, "carries", g4domain._conducts))
            with patch:
                plan, model = compiled(boxes, self.TEMPS, "lumped", where=["A"], more=[heat("lumped", ["B"])])
                self.assertTrue(plan.wired(), said(plan))
                y = list(model.initial_state())
                model.last_state = y
                model._external_inputs = {}
                dy = model.derivatives(0.0, y, {})
                power = g4domain.contact_power(model, y, "B")
                refused, _m = compiled(split, self.TEMPS, "lumped", where=["A"], more=[heat("lumped", ["B"])])
            flows.append((power, dy[model.find("temperature", "B")], refused.wired()))
        print()
        print("  carries as coded: %.9g W into B, dT/dt %.6g K/s, the split wired %s" % flows[0])
        print("  carries says no:  %.9g W into B, dT/dt %.6g K/s, the split wired %s" % flows[1])
        self.assertGreater(flows[0][0], 0.0)
        self.assertGreater(flows[0][1], 0.0)
        self.assertFalse(flows[0][2])
        self.assertEqual(flows[1][:2], (0.0, 0.0))
        self.assertTrue(flows[1][2])

    def test_each_reader_says_its_own_rule(self):
        lumped = g4domain.HeatLumped()
        heat_rows = [("one owner, both hold a temperature", Stub({("temperature", "A"): 0, ("temperature", "B"): 1},
                                                                  owner=lumped), True),
                     ("another domain owns it", Stub({("temperature", "A"): 0, ("temperature", "B"): 1},
                                                     owner=g4domain.HeatLumped()), False),
                     ("B holds no temperature", Stub({("temperature", "A"): 0}, owner=lumped), False),
                     ("the model does not conduct", Stub({("temperature", "A"): 0, ("temperature", "B"): 1},
                                                         owner=lumped, conduction=False), False)]
        for title, stub, expected in heat_rows:
            with self.subTest("heat: " + title):
                self.assertEqual(lumped.carries(stub, "A", "B"), expected)
        species = g4domain.SpeciesInterface()
        both = {("moles", "A"): 0, ("moles", "B"): 1}
        for title, stub, expected in (("both hold moles, one diffuses", Stub(both), True),
                                      ("nothing diffuses", Stub(both, diffusivity=(0.0,)), False),
                                      ("B holds none", Stub({("moles", "A"): 0}), False)):
            with self.subTest("species: " + title):
                self.assertEqual(bool(species.carries(stub, "A", "B")), expected)
        potentials = {("membrane_potential", "A"): 0, ("membrane_potential", "B"): 2}
        for title, conductance, slots, expected in (("a gap conducts", 0.5, potentials, True),
                                                    ("no gap", 0.0, potentials, False),
                                                    ("B holds none", 0.5, {("membrane_potential", "A"): 0}, False)):
            with self.subTest("membrane: " + title):
                heart = g4life.MitchellSchaeffer(params={"gap_conductance": conductance})
                self.assertEqual(heart.carries(Stub(slots), "A", "B"), expected)
        for where, expected in ((["A", "B"], True), (["A"], False)):
            with self.subTest("contact", where=where):
                contact = g4mech.ContactElastic1D(where=where)
                self.assertEqual(contact.carries(Stub({}), "A", "B"), expected)
                self.assertEqual(contact.pairs(Stub({})), [("A", "B")] if expected else [])

    def test_the_membrane_wiring_reads_it(self):
        """R-222: the gap's current between two cells moves with carries yes and not with no."""
        heart = g4life.MitchellSchaeffer(where=["Z"], params={"gap_conductance": 0.5})
        stub = Stub({("membrane_potential", "A"): 0, ("membrane_potential", "B"): 2})
        moved = []
        for says in (True, False):
            dy = [0.0] * 4
            with mock.patch.object(g4life.MitchellSchaeffer, "carries", lambda self, model, a, b, s=says: s):
                heart.derivatives(stub, 0.0, [1.0, 1.0, 0.2, 1.0], dy, {})
            moved.append(dy)
        print()
        print("  carries yes: dy %s; carries no: dy %s" % tuple(moved))
        self.assertLess(moved[0][0], 0.0)
        self.assertGreater(moved[0][2], 0.0)
        self.assertEqual(moved[1], [0.0] * 4)

    def test_the_species_wiring_reads_it(self):
        species = g4domain.SpeciesInterface()
        stub = Stub({("moles", "A"): 0, ("moles", "B"): 1})
        moved = []
        for says in (True, False):
            dy = [0.0, 0.0]
            with mock.patch.object(g4domain.SpeciesInterface, "carries", lambda self, model, a, b, s=says: s):
                species.derivatives(stub, 0.0, [2.0, 1.0], dy, {})
            moved.append(dy)
        print()
        print("  carries yes: dy %s; carries no: dy %s" % tuple(moved))
        self.assertLess(moved[0][0], 0.0)
        self.assertEqual(moved[1], [0.0, 0.0])


@unittest.skipUnless(HAVE_GMSH, "OpenCASCADE (gmsh) says where a CAD part's shared faces lie")
class ACadPartMeetsATubesEndWhereItsFacesLie(unittest.TestCase):
    """R-216, R-220: a CAD partner by where OpenCASCADE's shared faces lie in the tube's own frame - an end plane an
    end, the outer cylinder or the bore alone radial, two places or a face it cannot place refused; heat.stack_1d's
    refusal and offer read it as ends_met."""

    @classmethod
    def setUpClass(cls):
        mm = 1e-3

        def p(x, y):
            return [x * mm, y * mm]
        square = [{"line": [p(-20, -20), p(20, -20)]}, {"line": [p(20, -20), p(20, 20)]},
                  {"line": [p(20, 20), p(-20, 20)]}, {"line": [p(-20, 20), p(-20, -20)]}]
        record, _ = g4cad.describe_profile({"outline": square, "holes": [[{"circle": [p(0, 0), 10 * mm]}]],
                                            "pull": {"length": 20 * mm}}, "Block")
        block = dict(BODY, name="A", shape="cad", params=record, pos={"x": 0, "y": 0, "z": 0})
        side = 2 * math.pi * 0.01 * 0.02
        cls.ROWS = [
            ("a tube standing on the part", [cad("A"), tube("T", 0, 0.5, 0.5, x=1.0, y=1.0, z=1.0)], {"T": ["A"]},
             math.pi * 0.005 ** 2),
            ("a tube half over the part's edge", [cad("A"), tube("T", 0, 0.5, 0.5, x=1.0, z=1.0)], {"T": ["A"]},
             math.pi * 0.005 ** 2 / 2),
            ("a tube in a part's bore", [block, tube("T", 0, 1, 1, z=1.0)], {}, side),
            ("an annulus in a part's bore", [block, tube("T", 0.5, 1, 1, z=1.0)], {}, side),
        ]

    def setUp(self):
        g4regions._OCC_CONTACTS.clear()
        g4regions._OCC_FACES.clear()

    def test_the_answer(self):
        print()
        for title, volumes, expected, shared in self.ROWS:
            found = g4regions.find_interfaces(copy.deepcopy(volumes))
            ends = g4regions.ends_met(volumes, found)
            got = math.fsum(x[2] for x in found)
            print("  %-34s %.12g m2 (%.12g) ends %s" % (title, got, shared, ends))
            with self.subTest(title):
                self.assertLessEqual(abs(got - shared), 1e-9 * shared)
                self.assertEqual(ends, expected)

    def test_the_offer_and_the_refusal_read_it(self):
        print()
        temps = {"A": 300.0, "T": 400.0}
        for title, volumes, expected, _shared in self.ROWS:
            view = g4catalog.SystemView(spec_of(volumes, temps))
            offered = [m.id for m in g4catalog.capability("heat").applicable_methods(view.region("T"), view)]
            plan, _model = compiled(volumes, temps, "stack_1d", {"contact_face": "back"}, where=["T"],
                                    more=[heat("lumped", ["A"])])
            words = said(plan)
            print("  %-34s heat offered %s; stack_1d on T: wired %s %s" % (title, offered, plan.wired(), words[:110]))
            with self.subTest(title):
                self.assertEqual("stack_1d" in offered, not expected)
                if expected:
                    self.assertFalse(plan.wired())
                    for part in ("A meets T across T's end", "no cell at its end"):
                        self.assertIn(part, words)
                else:
                    self.assertTrue(plan.wired(), words)

    def test_where_opencascade_cannot_be_asked_it_is_an_end(self):
        a, t = cad("A"), tube("T", 0, 0.5, 0.5, x=1.0, y=1.0, z=1.0)
        with mock.patch.object(g4regions, "_occ_faces", return_value=None):
            self.assertTrue(g4regions.meets_a_tube_end(t, a, {"A": a, "T": t}))
            self.assertEqual(g4regions.how_met(t, a, {"A": a, "T": t}), "on faces T's frame cannot place")

    def test_where_a_face_lies(self):
        """In the tube's own frame: a tube of radii 0.5 and 1 cm, 2 cm long, at (1, 2, 3) cm, turned 90 deg about x."""
        t = tube("T", 0.5, 1, 1, x=1.0, y=2.0, z=3.0, turn=([1, 0, 0], 90))
        rotation, origin = g4cad.placement(t, {"T": t}, "T")

        def placed(points):
            return [tuple(sum(float(rotation[i][j]) * q[j] for j in range(3)) + float(origin[i]) for i in range(3))
                    for q in points]
        ring = [(r * math.cos(a), r * math.sin(a), z) for r in (0.005, 0.0075, 0.012) for a in (0, 2) for z in (0.01,)]
        rows = [("on the top end plane", [ring], {"end"}),
                ("on the bottom end plane", [[(x, y, -0.01) for x, y, _z in ring]], {"end"}),
                ("on the outer cylinder", [[(0.01 * math.cos(a), 0.01 * math.sin(a), z)
                                            for a in (0, 1, 2) for z in (-0.01, 0, 0.01)]], {"outer"}),
                ("on the bore", [[(0.005 * math.cos(a), 0.005 * math.sin(a), z)
                                  for a in (0, 1, 2) for z in (-0.01, 0, 0.01)]], {"bore"}),
                ("a plane through the middle", [[(x, y, 0.0) for x, y, _z in ring]], {"unplaced"}),
                ("one side face and one end face", [[(0.01, 0.0, 0.0), (0.0, 0.01, 0.005)], ring], {"outer", "end"}),
                ("a face of no points", [[]], {"unplaced"})]
        for title, faces, expected in rows:
            with self.subTest(title):
                self.assertEqual(g4regions._faces_on_tube(t, [placed(f) for f in faces], {"T": t}), expected)


class AContainedChildMeetsNoEnd(unittest.TestCase):
    """R-217 (N-4, the Reviewer's RV4): ends_met counts siblings; a tube inside its mother, its ends flush with the
    mother's faces, meets no end of it, and heat.stack_1d is offered to it."""

    def test_the_child(self):
        mother = box("M", 2, 2, 1)
        child = dict(tube("C", 0, 0.5, 1), mother="M")
        volumes = [mother, child]
        found = g4regions.find_interfaces(copy.deepcopy(volumes))
        view = g4catalog.SystemView(spec_of(volumes, {"M": 300.0, "C": 400.0}))
        offered = [m.id for m in g4catalog.capability("heat").applicable_methods(view.region("C"), view)]
        print()
        print("  found %s; ends %s; heat offered to C %s" % (found, g4regions.ends_met(volumes, found), offered))
        self.assertEqual(g4regions.ends_met(volumes, found), {})
        self.assertIn("stack_1d", offered)


class AStatedFaceMustBeTheFace(unittest.TestCase):
    """R-221 on R-203's shells radius to radius: A (radii 0 and 1 cm) inside B (1 and 2 cm), each its own heat.stack_1d.
    A's outer side is its back, B's bore its front; stated against that, refused by name; unstated, as before."""

    VOLUMES = [tube("A", 0, 1, 1), tube("B", 1, 2, 1)]
    TEMPS = {"A": 400.0, "B": 300.0}

    def stacks(self, face_a, face_b):
        params_a = {} if face_a is None else {"contact_face": face_a}
        params_b = {} if face_b is None else {"contact_face": face_b}
        return compiled(self.VOLUMES, self.TEMPS, "stack_1d", params_a, where=["A"],
                        more=[heat("stack_1d", ["B"], params_b)])

    def test_each_way(self):
        print()
        rows = [("A back, B front", "back", "front", None),
                ("unstated", None, None, None),
                ("A front, B front", "front", "front", ("B meets A at A's outer side", "the back of A's profile",
                                                        "'front'")),
                ("A back, B back", "back", "back", ("A meets B at B's bore", "the front of B's profile", "'back'"))]
        for title, face_a, face_b, refused in rows:
            with self.subTest(title):
                plan, model = self.stacks(face_a, face_b)
                words = said(plan)
                print("  %-18s wired %s %s" % (title, plan.wired(), words[:170]))
                if refused is None:
                    self.assertTrue(plan.wired(), words)
                    self.assertEqual(model.face_of("B", "A"), 0)
                    self.assertGreater(model.face_of("A", "B"), 0)
                else:
                    self.assertFalse(plan.wired())
                    for part in refused:
                        self.assertIn(part, words)


@unittest.skipUnless(HAVE_GMSH, "OpenCASCADE (gmsh) places a CAD part's shared faces")
class ABoreIsARadialContact(unittest.TestCase):
    """R-220, R-221: a CAD rod (radius 0.5 cm, 2 cm long, door P) in the bore of a tube of radii 0.5 and 1 cm is a
    radial contact at the tube's bore - offered heat.stack_1d and carried at its front; back stated, refused; a tube in a
    CAD part's hole is one at its outer side - front stated, refused; faces on its bore and its end refused naming
    both."""

    TEMPS = {"A": 300.0, "T": 400.0}

    @classmethod
    def setUpClass(cls):
        mm = 1e-3

        def p(x, y):
            return [x * mm, y * mm]
        rod, _ = g4cad.describe_profile({"outline": [{"circle": [p(0, 0), 5 * mm]}], "holes": [],
                                         "pull": {"length": 20 * mm}}, "Rod")
        square = [{"line": [p(-20, -20), p(20, -20)]}, {"line": [p(20, -20), p(20, 20)]},
                  {"line": [p(20, 20), p(-20, 20)]}, {"line": [p(-20, 20), p(-20, -20)]}]
        block, _ = g4cad.describe_profile({"outline": square, "holes": [[{"circle": [p(0, 0), 10 * mm]}]],
                                           "pull": {"length": 20 * mm}}, "Block")
        cls.ROD = [dict(BODY, name="A", shape="cad", params=rod, pos={"x": 0, "y": 0, "z": 0}),
                   tube("T", 0.5, 1, 1, z=1.0)]
        cls.HOLE = [dict(BODY, name="A", shape="cad", params=block, pos={"x": 0, "y": 0, "z": 0}),
                    tube("T", 0, 1, 1, z=1.0)]

    def setUp(self):
        g4regions._OCC_CONTACTS.clear()
        g4regions._OCC_FACES.clear()

    def stack(self, volumes, face):
        params = {} if face is None else {"contact_face": face}
        return compiled(volumes, self.TEMPS, "stack_1d", params, where=["T"], more=[heat("lumped", ["A"])])

    def test_the_rod_in_the_bore(self):
        volumes = self.ROD
        by_name = {v["name"]: v for v in volumes}
        found = g4regions.find_interfaces(copy.deepcopy(volumes))
        shared = math.fsum(x[2] for x in found)
        places = g4regions.places_met(by_name["T"], by_name["A"], by_name)
        view = g4catalog.SystemView(spec_of(volumes, self.TEMPS))
        offered = [m.id for m in g4catalog.capability("heat").applicable_methods(view.region("T"), view)]
        front, model = self.stack(volumes, "front")
        back, _m = self.stack(volumes, "back")
        unstated, _m = self.stack(volumes, None)
        print()
        print("  OCC %.12g m2 (2 pi r h %.12g); places %s; ends %s; heat offered %s" % (
            shared, 2 * math.pi * 0.005 * 0.02, places, g4regions.ends_met(volumes, found), offered))
        print("  front: wired %s, face %s; back: %s; unstated: %s" % (
            front.wired(), model.face_of("T", "A") if model else None, said(back)[:190], said(unstated)[:110]))
        self.assertLessEqual(abs(shared - 2 * math.pi * 0.005 * 0.02), 1e-9 * shared)
        self.assertEqual(places, {"bore"})
        self.assertEqual(g4regions.ends_met(volumes, found), {})
        self.assertIn("stack_1d", offered)
        self.assertTrue(front.wired(), said(front))
        self.assertEqual(model.face_of("T", "A"), 0)
        self.assertFalse(back.wired())
        for part in ("Contact T / A", "A meets T at T's bore", "the front of T's profile", "'back'"):
            self.assertIn(part, said(back))
        self.assertFalse(unstated.wired())
        self.assertIn("nothing says which face of T", said(unstated))

    def test_an_outer_contact_with_front_stated(self):
        back, model = self.stack(self.HOLE, "back")
        front, _m = self.stack(self.HOLE, "front")
        print()
        print("  back: wired %s, face %s; front: %s" % (back.wired(), model.face_of("T", "A") if model else None,
                                                        said(front)[:190]))
        self.assertTrue(back.wired(), said(back))
        self.assertGreater(model.face_of("T", "A"), 0)
        self.assertFalse(front.wired())
        for part in ("Contact T / A", "A meets T at T's outer side", "the back of T's profile", "'front'"):
            self.assertIn(part, said(front))

    def test_faces_on_two_places_are_refused_naming_both(self):
        """The rod's bore face as OpenCASCADE gives it, and a ring on the tube's top end beside it: placed on two."""
        volumes = self.ROD
        by_name = {v["name"]: v for v in volumes}
        bore = g4regions._occ_faces(by_name["T"], by_name["A"], by_name)
        ring = [(r * math.cos(a), r * math.sin(a), 0.02) for r in (0.006, 0.008) for a in (0, 1, 2)]
        with mock.patch.object(g4regions, "_occ_faces", return_value=list(bore) + [ring]):
            places = g4regions.places_met(by_name["T"], by_name["A"], by_name)
            plan, _model = self.stack(volumes, "front")
            view = g4catalog.SystemView(spec_of(volumes, self.TEMPS))
            offered = [m.id for m in g4catalog.capability("heat").applicable_methods(view.region("T"), view)]
        words = said(plan)
        print()
        print("  places %s; heat offered %s; %s" % (places, offered, words[:220]))
        self.assertEqual(places, {"bore", "end"})
        self.assertNotIn("stack_1d", offered)
        self.assertFalse(plan.wired())
        for part in ("A meets T at T's bore and across T's end", "none at its end"):
            self.assertIn(part, words)


if __name__ == "__main__":
    unittest.main(verbosity=1)
