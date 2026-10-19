"""
Stage 8, M1c (Gate's ruling 3, M1-7): a body's dimensions following its displacement field - the rule for every
dimension of a box, a tube and a sphere, exact for a uniform dilatation, blind to a rigid translation and to a turn
about the body's centre, and what is refused by name. On point sets made here; the solve and the transport are the
solver tier's `follow` (tests/check_follow.py).

    python tests/test_follow.py
"""
import math
import os
import sys
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4follow  # noqa: E402
import g4regions  # noqa: E402

EPS = 1e-3


def field(points, faces, displace):
    values = [c for p in points for c in displace(p)]
    return SimpleNamespace(mesh=SimpleNamespace(points=points, faces=faces), values=values, components=3,
                           location="point")


def box_points(hx, hy, hz, n=5):
    points, faces = [], {k: [] for k in ("x-", "x+", "y-", "y+", "z-", "z+")}
    grid = [i / (n - 1) * 2 - 1 for i in range(n)]
    for a in grid:
        for b in grid:
            for c in grid:
                p = (a * hx, b * hy, c * hz)
                i = len(points)
                points.append(p)
                for key, on in (("x-", a == -1), ("x+", a == 1), ("y-", b == -1), ("y+", b == 1),
                                ("z-", c == -1), ("z+", c == 1)):
                    if on:
                        faces[key].append(i)
    return points, faces


def ring_points(r, half_z, n=24, levels=5, sphere=False):
    points, faces = [], {"side": [], "surface": [], "z-": [], "z+": []}
    if sphere:
        for i in range(n):
            for j in range(1, n // 2):
                th, ph = 2 * math.pi * i / n, math.pi * j / (n // 2)
                points.append((r * math.sin(ph) * math.cos(th), r * math.sin(ph) * math.sin(th), r * math.cos(ph)))
                faces["surface"].append(len(points) - 1)
        for z in (r, -r):
            points.append((0.0, 0.0, z))
            faces["surface"].append(len(points) - 1)
        return points, faces
    for k in range(levels):
        z = -half_z + 2 * half_z * k / (levels - 1)
        for i in range(n):
            th = 2 * math.pi * i / n
            points.append((r * math.cos(th), r * math.sin(th), z))
            faces["side"].append(len(points) - 1)
            if k == 0:
                faces["z-"].append(len(points) - 1)
            if k == levels - 1:
                faces["z+"].append(len(points) - 1)
    return points, faces


def dilate(about):
    return lambda p: [EPS * (p[k] - about[k]) for k in range(3)]


class ExactForAUniformDilatation(unittest.TestCase):

    def test_a_box_every_half_length(self):
        volume = {"name": "Can", "shape": "box", "unit": "cm", "params": {"half_x": 1.0, "half_y": 2.0, "half_z": 3.0}}
        points, faces = box_points(0.01, 0.02, 0.03)
        followed, record = g4follow.follow(volume, field(points, faces, dilate((-0.01, 0.0, 0.03))))
        for key, half in (("half_x", 1.0), ("half_y", 2.0), ("half_z", 3.0)):
            self.assertAlmostEqual(followed["params"][key], half * (1 + EPS), places=12)
            self.assertEqual(record[key]["faces"], [key[-1] + "-", key[-1] + "+"])
        self.assertIn("not followed in M1", record["centre"])

    def test_a_solid_tube_radius_and_length(self):
        volume = {"name": "Pin", "shape": "tube", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.004, "half_z": 0.01}}
        points, faces = ring_points(0.004, 0.01)
        followed, record = g4follow.follow(volume, field(points, faces, dilate((0.004, 0.0, -0.01))))
        self.assertAlmostEqual(followed["params"]["rmax"], 0.004 * (1 + EPS), places=15)
        self.assertAlmostEqual(followed["params"]["half_z"], 0.01 * (1 + EPS), places=15)
        self.assertEqual(record["rmax"]["faces"], ["side"])

    def test_a_sphere_radius(self):
        volume = {"name": "Core", "shape": "sphere", "unit": "cm", "params": {"rmin": 0.0, "rmax": 8.7407}}
        points, faces = ring_points(0.087407, 0.0, sphere=True)
        followed, record = g4follow.follow(volume, field(points, faces, dilate((0.0, 0.0, -0.087407))))
        self.assertAlmostEqual(followed["params"]["rmax"], 8.7407 * (1 + EPS), places=10)
        self.assertEqual(record["rmax"]["nodes"], [len(faces["surface"])])


class BlindToWhereTheNodesCrowd(unittest.TestCase):
    """M1c's first check run (m1/m1c/check_run1_mean_bias.txt): a gmsh sphere's nodes crowd to one side, so the body's
    mean displacement is not the translation at its centre, and the radius came out 1.8e-3 short of the dilatation's.
    The translation is fitted out with the radius, not taken as a mean."""

    def test_a_sphere_whose_nodes_crowd_keeps_the_dilatation_exact(self):
        volume = {"name": "Core", "shape": "sphere", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.05}}
        points, faces = ring_points(0.05, 0.0, sphere=True)
        # Interior nodes crowded near one pole, and the dilatation about the other: the node centroid is far off centre.
        for k in range(200):
            points.append((0.0, 0.0, 0.04 - 1e-5 * k))
        # And the surface's own nodes crowded near the top: their mean direction is no longer zero.
        for i in range(60):
            th, ph = 2 * math.pi * i / 60, 0.3
            points.append((0.05 * math.sin(ph) * math.cos(th), 0.05 * math.sin(ph) * math.sin(th), 0.05 * math.cos(ph)))
            faces["surface"].append(len(points) - 1)
        followed, _ = g4follow.follow(volume, field(points, faces, dilate((0.0, 0.0, -0.05))))
        self.assertAlmostEqual(followed["params"]["rmax"] / 0.05, 1 + EPS, places=12)

    def test_a_tube_whose_nodes_crowd_keeps_the_dilatation_exact(self):
        volume = {"name": "Pin", "shape": "tube", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.004, "half_z": 0.01}}
        points, faces = ring_points(0.004, 0.01)
        for k in range(200):
            points.append((0.003 - 1e-6 * k, 0.0, 0.0))
        for i in range(40):
            th = 0.2 * i / 40
            points.append((0.004 * math.cos(th), 0.004 * math.sin(th), 0.0))
            faces["side"].append(len(points) - 1)
        followed, _ = g4follow.follow(volume, field(points, faces, dilate((-0.004, 0.0, -0.01))))
        self.assertAlmostEqual(followed["params"]["rmax"] / 0.004, 1 + EPS, places=12)


class BlindToRigidMotion(unittest.TestCase):

    def test_a_translation_and_a_turn_move_no_dimension(self):
        volume = {"name": "Can", "shape": "box", "unit": "m", "params": {"half_x": 0.1, "half_y": 0.2, "half_z": 0.3}}
        points, faces = box_points(0.1, 0.2, 0.3)
        w = 1e-4      # a small turn about z, about the centre, and a translation
        followed, _ = g4follow.follow(volume, field(points, faces, lambda p: [5e-3 - w * p[1], -2e-3 + w * p[0], 7e-3]))
        for key, half in (("half_x", 0.1), ("half_y", 0.2), ("half_z", 0.3)):
            self.assertAlmostEqual(followed["params"][key], half, places=14)

    def test_a_sphere_translated_keeps_its_radius(self):
        volume = {"name": "Core", "shape": "sphere", "unit": "m", "params": {"rmin": 0.0, "rmax": 0.05}}
        points, faces = ring_points(0.05, 0.0, sphere=True)
        followed, _ = g4follow.follow(volume, field(points, faces, lambda p: [1e-3, -4e-4, 2e-3]))
        self.assertAlmostEqual(followed["params"]["rmax"], 0.05, places=14)


class TheRefusals(unittest.TestCase):

    def test_a_part_or_a_mesh_is_refused_by_name(self):
        for shape in ("cad", "mesh"):
            with self.assertRaises(g4follow.FollowError) as caught:
                g4follow.follow({"name": "Part", "shape": shape, "params": {}}, field([], {}, lambda p: [0, 0, 0]))
            self.assertIn(f"Part is a {shape}", str(caught.exception))

    def test_a_face_the_mesh_does_not_name_is_refused(self):
        volume = {"name": "Can", "shape": "box", "unit": "m", "params": {"half_x": 0.1, "half_y": 0.2, "half_z": 0.3}}
        points, faces = box_points(0.1, 0.2, 0.3)
        faces.pop("y+")
        with self.assertRaises(g4follow.FollowError) as caught:
            g4follow.follow(volume, field(points, faces, dilate((0, 0, 0))))
        self.assertIn("names no face 'y+'", str(caught.exception))

    def test_a_scalar_field_is_refused(self):
        bad = SimpleNamespace(mesh=SimpleNamespace(points=[], faces={}), values=[], components=1, location="point")
        with self.assertRaises(g4follow.FollowError):
            g4follow.follow({"name": "Core", "shape": "sphere", "unit": "m", "params": {"rmax": 1.0}}, bad)


def meshed(points, cells, displace):
    values = [c for p in points for c in displace(p)]
    return SimpleNamespace(mesh=SimpleNamespace(points=points, faces={}, cells=cells), values=values, components=3,
                           location="point")


def cube_mesh(h, n=4):
    """A cube of side 2h on an n x n x n grid of nodes, each small cube split into six tetrahedra."""
    grid = [i / (n - 1) * 2 * h - h for i in range(n)]
    index = {}
    points = []
    for a in grid:
        for b in grid:
            for c in grid:
                index[(a, b, c)] = len(points)
                points.append((a, b, c))
    cells = []
    step = grid[1] - grid[0]
    for i in range(n - 1):
        for j in range(n - 1):
            for k in range(n - 1):
                x, y, z = grid[i], grid[j], grid[k]
                v = [index[(grid[i + di], grid[j + dj], grid[k + dk])] for di in (0, 1) for dj in (0, 1) for dk in (0, 1)]
                cells += [[v[0], v[1], v[3], v[7]], [v[0], v[1], v[5], v[7]], [v[0], v[2], v[3], v[7]],
                          [v[0], v[2], v[6], v[7]], [v[0], v[4], v[5], v[7]], [v[0], v[4], v[6], v[7]]]
    return points, cells, step


class TheSmallStrainNumberWithoutRigidMotion(unittest.TestCase):
    """The M1 word's carry to M2 (Gate, 18 Oct 05:06): M1c's 0.213 counted the holding's rigid motion (a sphere held
    at a pole moves its far pole by 2 dr). The number is the largest |u - u_rigid| over the smallest element edge, with
    u_rigid the translation and small rotation fitted to the field by least squares."""

    def test_a_rigid_motion_alone_gives_nothing(self):
        points, cells, _step = cube_mesh(0.05)
        w = (2e-4, -1e-4, 3e-4)
        moved = meshed(points, cells, lambda p: [1e-3 + w[1] * p[2] - w[2] * p[1], -2e-3 + w[2] * p[0] - w[0] * p[2],
                                                 5e-4 + w[0] * p[1] - w[1] * p[0]])
        record = g4follow.small_strain(moved)
        self.assertLess(record["number"], 1e-12)

    def test_a_dilatation_about_a_corner_counts_its_strain_not_its_shift(self):
        points, cells, step = cube_mesh(0.05)
        eps = 1e-3
        held_at_corner = meshed(points, cells, lambda p: [eps * (p[k] + 0.05) for k in range(3)])
        record = g4follow.small_strain(held_at_corner)
        # what is left after the rigid part: eps (x - centre); its largest is at a corner, eps * sqrt(3) * 0.05
        self.assertAlmostEqual(record["largest_m"], eps * math.sqrt(3) * 0.05, places=12)
        self.assertAlmostEqual(record["edge_m"], step, places=12)
        self.assertAlmostEqual(record["number"], eps * math.sqrt(3) * 0.05 / step, places=9)
        # with the rigid shift left in, the far corner moves eps * sqrt(3) * 0.1: twice as much
        self.assertAlmostEqual(record["largest_with_rigid_m"], eps * math.sqrt(3) * 0.1, places=12)

    def test_a_scalar_field_is_refused(self):
        bad = SimpleNamespace(mesh=SimpleNamespace(points=[], faces={}, cells=[]), values=[], components=1,
                              location="point")
        with self.assertRaises(g4follow.FollowError):
            g4follow.small_strain(bad)


class TheVolumeIsTheAppsFormula(unittest.TestCase):

    def test_box_tube_sphere(self):
        for volume in ({"name": "a", "shape": "box", "unit": "cm", "params": {"half_x": 1, "half_y": 2, "half_z": 3}},
                       {"name": "b", "shape": "tube", "unit": "mm", "params": {"rmin": 1, "rmax": 4, "half_z": 9}},
                       {"name": "c", "shape": "sphere", "unit": "m", "params": {"rmin": 0.1, "rmax": 0.3}}):
            self.assertAlmostEqual(g4follow.volume_of(volume) / g4regions.shape_volume(volume), 1.0, places=14)


if __name__ == "__main__":
    print("A BODY'S DIMENSIONS FOLLOW ITS DISPLACEMENT, AND A RIGID MOTION MOVES NONE")
    unittest.main(verbosity=1)
