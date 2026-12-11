"""
Stage 10, piece 4: topology carried (S10B_PLAN_8, S10B_PLAN_8_ERRATUM_1, Gate's R-922 to R-933).

The engine's own ANIM files read at their single precision (g4native.opencourant_anim, by the layout of the build's
converter anim_to_vtk at OpenCourant/Tools 4e52942e19), each output time a configuration: the active cells as a Mesh
with stated measures, the engine's node and element ids beside it, the deleted elements and the points no active cell
uses kept by id, the fragments (shared nodes) and the pinches (whole faces), and a probe that answers unavailable on
deleted material. The files here are written by this test in that layout, with planted facts; the reader on the
engine's own files against the converter's VTK is the record of R-923, and the engine check is
check_opencourant_topology.py.

Reds in order (ERRATUM_1): 1 no reader; 2 ids are positions; 3 the time is not the file's; 4 active connectivity;
5 points no active cell uses; 6 measures; 7 fragments and pinches; 8 the probe; 9 stable across times; 10 the
writer's deletion key (the engine check's red 1); then the planted negatives.

    python tests/test_opencourant_topology.py
"""
import math
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import g4native  # noqa: E402


def text(value, width):
    raw = value.encode("ascii")[:width]
    return raw + b"\0" * (width - len(raw))


def write_anim(path, time, node_ids, points, shift=None, facets=(), bricks=(), magic=21548, cut=None):
    """An ANIM file in the converter's order (anim_to_vtk.cpp l.310-607), big-endian: facets and bricks are
    (element id, corners by position, flag byte); one part per kind, "1 part" its text."""
    out = [struct.pack(">i", magic), struct.pack(">f", time), text("Time=", 81), text("ModAnim", 81),
           text("Radioss Run=", 81)]
    flags = [0, 1, 1 if bricks else 0, 0, 1, 0, 1, 0, 0, 0]
    n, f = len(points), len(facets)
    out.append(struct.pack(">10i", *flags))
    out.append(struct.pack(">8i", n, f, 1 if f else 0, 0, 0, 1, 0, 0))
    out.append(struct.pack(f">{3 * n}f", *[c for p in points for c in p]))
    if f:
        out.append(struct.pack(f">{4 * f}i", *[i for _e, cell, _b in facets for i in cell]))
        out.append(struct.pack(f">{f}b", *[b for _e, _c, b in facets]))
        out.append(struct.pack(">i", f) + text("1 part", 50))
    out.append(struct.pack(f">{3 * n}H", *([0] * 3 * n)))
    out.append(text("Displacement", 81))
    shift = shift or [(0.0, 0.0, 0.0)] * n
    out.append(struct.pack(f">{3 * n}f", *[c for p in shift for c in p]))
    out.append(struct.pack(f">{n}i", *node_ids))
    out.append(struct.pack(f">{f}i", *[e for e, _c, _b in facets]))
    if f:
        out.append(struct.pack(">3i", 0, 0, 0))
    if bricks:
        b = len(bricks)
        out.append(struct.pack(">4i", b, 1, 0, 0))
        out.append(struct.pack(f">{8 * b}i", *[i for _e, cell, _b in bricks for i in cell]))
        out.append(struct.pack(f">{b}b", *[flag for _e, _c, flag in bricks]))
        out.append(struct.pack(">i", b) + text("2 part", 50))
        out.append(struct.pack(f">{b}i", *[e for e, _c, _b in bricks]))
        out.append(struct.pack(">3i", 0, 0, 0))
    data = b"".join(out)
    Path(path).write_bytes(data[:cut] if cut else data)
    return path


def grid_quads(nx, ny, h=1.0):
    """An nx x ny block of unit quads in z = 0: node ids 101... row by row, element ids 1..., corners by position."""
    points = [(i * h, j * h, 0.0) for j in range(ny + 1) for i in range(nx + 1)]
    ids = [101 + k for k in range(len(points))]
    cells = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            cells.append((a, a + 1, a + nx + 2, a + nx + 1))
    return ids, points, cells


def grid_bricks(nx, ny, nz, h=1.0):
    """An nx x ny x nz block of unit bricks: node ids 1001... , corners in the engine's order (bottom, then top)."""
    points = [(i * h, j * h, k * h) for k in range(nz + 1) for j in range(ny + 1) for i in range(nx + 1)]
    ids = [1001 + k for k in range(len(points))]

    def at(i, j, k):
        return k * (ny + 1) * (nx + 1) + j * (nx + 1) + i
    cells = []
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                cells.append((at(i, j, k), at(i + 1, j, k), at(i + 1, j + 1, k), at(i, j + 1, k),
                              at(i, j, k + 1), at(i + 1, j, k + 1), at(i + 1, j + 1, k + 1), at(i, j + 1, k + 1)))
    return ids, points, cells


def f32(value):
    return struct.unpack(">f", struct.pack(">f", value))[0]


class Topology(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="test_opencourant_topology_")

    def path(self, name):
        return os.path.join(self.folder, name)

    def configuration(self, name, time, ids, points, kind, cells, flags=None, shift=None):
        flags = flags or [1] * len(cells)
        elements = [(k + 1, cell, flag) for k, (cell, flag) in enumerate(zip(cells, flags))]
        path = write_anim(self.path(name), time, ids, points, shift,
                          facets=elements if kind == "quad" else (), bricks=elements if kind == "hexahedron" else ())
        return path

    # -- red 1 ----------------------------------------------------------------------------------------------------
    def test_1_there_is_a_reader_of_the_engine_files_that_gives_cells(self):
        self.assertTrue(hasattr(g4native, "opencourant_anim"), "no reader of the engine's ANIM files (red 1)")
        ids, points, cells = grid_quads(2, 1)
        anim = g4native.opencourant_anim(self.configuration("A001", 0.0, ids, points, "quad", cells))
        self.assertEqual(len(anim["facets"]["cells"]), 2, "the reader gives no cells (red 1)")

    # -- red 2 ----------------------------------------------------------------------------------------------------
    def test_2_ids_are_the_files_not_positions(self):
        ids, points, cells = grid_quads(2, 1)
        order = [4, 0, 5, 1, 3, 2]                       # positions shuffled, as the plate's node order is
        pts = [points[k] for k in order]
        nids = [ids[k] for k in order]
        where = {k: order.index(k) for k in range(len(points))}
        moved = [tuple(where[i] for i in cell) for cell in cells]
        c = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A001", 0.0, nids, pts, "quad", moved)), "plate")
        self.assertEqual(c.corners, {1: (101, 102, 105, 104), 2: (102, 103, 106, 105)}, "corners not by id (red 2)")
        self.assertEqual(set(c.point_ids), set(ids))
        for k, nid in enumerate(c.point_ids):
            self.assertEqual(c.mesh.points[k], tuple(points[ids.index(nid)]), "a point is not its id's (red 2)")

    # -- red 3 ----------------------------------------------------------------------------------------------------
    def test_3_the_time_is_the_files(self):
        ids, points, cells = grid_quads(1, 1)
        c = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A002", 2.105114e-05, ids, points, "quad", cells)), "plate")
        self.assertEqual(c.time, f32(2.105114e-05), "the time is not the file's single-precision time (red 3)")

    # -- red 4 ----------------------------------------------------------------------------------------------------
    def test_4_a_deleted_cell_is_not_in_the_mesh(self):
        ids, points, cells = grid_quads(3, 1)
        c = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A001", 0.0, ids, points, "quad", cells, flags=[1, 0, 1])), "plate")
        self.assertEqual(c.cell_ids, (1, 3), "a deleted cell is in the mesh (red 4)")
        self.assertEqual(c.deleted, (2,))
        self.assertEqual(len(c.mesh.cells), 2)
        self.assertAlmostEqual(c.mesh.total_measure(), 2.0, places=12)

    # -- red 5 ----------------------------------------------------------------------------------------------------
    def test_5_points_no_active_cell_uses_are_kept_beside_the_mesh(self):
        ids, points, cells = grid_quads(2, 2)
        c = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A001", 0.0, ids, points, "quad", cells, flags=[0, 1, 1, 1])), "plate")
        self.assertIsNotNone(c.mesh, "the mesh was refused for a point no cell uses (red 5)")
        self.assertEqual(c.unused, (101,), "the corner's lone point is not kept beside the mesh (red 5)")
        self.assertNotIn(101, c.point_ids)
        self.assertEqual(c.places[101], (0.0, 0.0, 0.0))
        self.assertEqual(c.mesh.problems(), [])
        bids, bpoints, bcells = grid_bricks(2, 2, 1)
        b = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A002", 0.0, bids, bpoints, "hexahedron", bcells, flags=[0, 1, 1, 1])), "block")
        self.assertEqual(b.unused, (1001, 1010), "a brick corner's two lone points are not kept (red 5)")

    # -- red 6 ----------------------------------------------------------------------------------------------------
    def test_6_measures_by_the_stated_rules(self):
        cube = [(-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
                (-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5)]
        self.assertAlmostEqual(g4native._oc_brick_volume(cube), 1.0, places=14)
        sheared = [(x + 0.7 * z, y + 0.2 * z, z) for x, y, z in cube]     # a shear keeps the volume, 1
        self.assertAlmostEqual(g4native._oc_brick_volume(sheared), 1.0, places=14)
        warped = [(0, 0, 0), (2, 0, 0.1), (2.2, 1.5, 0), (0, 1, -0.2),
                  (0.1, 0, 1), (2, 0.3, 1.4), (2, 2, 1), (0, 1, 1.3)]
        two, three = g4native._oc_brick_volume(warped), g4native._oc_brick_volume(warped, points=3)
        self.assertLess(abs(two - three), 1e-13 * abs(three), "2-point Gauss is not exact on a trilinear brick")
        self.assertAlmostEqual(g4native._oc_quad_area([(0, 0, 0), (3, 0, 0), (2, 1, 0), (1, 1, 0)]), 2.0, places=14)
        bent = [(0, 0, 0), (1, 0, 0), (1, 1, 0.2), (0, 1, 0)]
        self.assertAlmostEqual(g4native._oc_quad_area(bent), 0.5 * math.sqrt(0.2 ** 2 + 0.2 ** 2 + 2.0 ** 2), places=14)
        ids, points, cells = grid_bricks(1, 1, 1, h=0.5)
        c = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A001", 0.0, ids, points, "hexahedron", cells)), "block")
        self.assertAlmostEqual(c.mesh.total_measure(), 0.125, places=7, msg="the mesh's measure is not stated (red 6)")

    # -- red 7 ----------------------------------------------------------------------------------------------------
    def test_7_fragments_by_shared_nodes_and_pinches_as_a_cut(self):
        ids, points, cells = grid_bricks(3, 1, 1)
        one = self.configuration("A001", 0.0, ids, points, "hexahedron", cells)
        two = self.configuration("A002", 1e-5, ids, points, "hexahedron", cells, flags=[1, 0, 1])
        series = g4native.opencourant_series([one, two], "bar")
        first, last = series["configurations"]
        self.assertEqual(first.fragments, {1: [1, 2, 3]})
        self.assertEqual(last.fragments, {1: [1], 3: [3]}, "the cut bar is not two fragments (red 7)")
        self.assertEqual(series["origins"][1], {1: [1], 3: [1]}, "a fragment is not tied to its first body (red 7)")
        self.assertEqual(series["changes"], [{"time": f32(1e-5), "deleted": [2], "restored": []}])
        # two parts that share no node are two from the start
        pids, ppoints, pcells = grid_bricks(1, 1, 1)
        shifted = [(x + 3, y, z) for x, y, z in ppoints]
        both = write_anim(self.path("A003"), 0.0, pids + [2001 + k for k in range(8)], ppoints + shifted,
                          bricks=[(1, pcells[0], 1), (2, tuple(i + 8 for i in pcells[0]), 1)])
        self.assertEqual(g4native.OpenCourantConfiguration(g4native.opencourant_anim(both), "bars").fragments,
                         {1: [1], 2: [2]})
        # a whole 2 x 2 block, quads and bricks: diagonal pairs share 1 node (quads) or 2 (bricks), and no pinch
        for kind, (gids, gpoints, gcells) in (("quad", grid_quads(2, 2)), ("hexahedron", grid_bricks(2, 2, 1))):
            c = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
                self.configuration(f"B{kind}", 0.0, gids, gpoints, kind, gcells)), "block")
            self.assertEqual(c.pinches, [], f"a whole 2 x 2 block of {kind}s names a pinch (red 7)")
        # its two cells on one diagonal deleted: the other two meet at one node (quads) or one edge (bricks)
        q = g4native.OpenCourantConfiguration(g4native.opencourant_anim(self.configuration(
            "Cq", 0.0, *grid_quads(2, 2)[:2], "quad", grid_quads(2, 2)[2], flags=[0, 1, 1, 0])), "block")
        self.assertEqual(q.fragments, {2: [2, 3]})
        self.assertEqual(q.pinches, [{"fragment": 2, "faces": [2, 3], "nodes": [105]}],
                         "the pinch is not named (red 7)")
        b = g4native.OpenCourantConfiguration(g4native.opencourant_anim(self.configuration(
            "Cb", 0.0, *grid_bricks(2, 2, 1)[:2], "hexahedron", grid_bricks(2, 2, 1)[2], flags=[0, 1, 1, 0])), "block")
        self.assertEqual(b.pinches, [{"fragment": 2, "faces": [2, 3], "nodes": [1005, 1014]}],
                         "the bricks' pinch along an edge is not named (red 7)")

    # -- red 8 ----------------------------------------------------------------------------------------------------
    def test_8_the_probe(self):
        def field(c):
            return {n: 1 + 2 * x + 3 * y + 4 * z for n, (x, y, z) in c.places.items()}
        ids, points, cells = grid_bricks(3, 1, 1)
        leaning = [(x + 0.3 * z + 0.1 * y, y, z + 0.05 * x) for x, y, z in points]   # bricks not boxes
        one = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A001", 0.0, ids, leaning, "hexahedron", cells)), "bar")
        two = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A002", 1e-5, ids, leaning, "hexahedron", cells, flags=[1, 0, 1])), "bar")
        inside = (1.5 + 0.3 * 0.4 + 0.1 * 0.5, 0.5, 0.4 + 0.05 * 1.5)                # in brick 2
        want = 1 + 2 * inside[0] + 3 * inside[1] + 4 * inside[2]
        got = one.probe(inside, field(one))
        self.assertAlmostEqual(got, want, places=9, msg="the probe does not reproduce a linear field (red 8)")
        gone = two.probe(inside, field(two))
        self.assertIsInstance(gone, g4native.OpenCourantUnavailable, "a probe on deleted material gave a number")
        self.assertEqual((gone.element, gone.time), (2, f32(1e-5)))
        self.assertIn("unavailable", str(gone))
        with self.assertRaisesRegex(ValueError, "not in the body"):
            one.probe((10.0, 0.5, 0.5), field(one))
        qids, qpoints, qcells = grid_quads(2, 2, h=0.25)
        plate = g4native.OpenCourantConfiguration(g4native.opencourant_anim(
            self.configuration("A003", 0.0, qids, qpoints, "quad", qcells)), "plate")
        self.assertAlmostEqual(plate.probe((0.3, 0.1, 0.0), field(plate)), 1 + 0.6 + 0.3, places=9)
        with self.assertRaisesRegex(ValueError, "not in the body"):
            plate.probe((0.3, 0.1, 0.01), field(plate))          # 1 cm off a 0.35 m quad: off its surface

    # -- red 9 ----------------------------------------------------------------------------------------------------
    def test_9_ids_are_stable_across_times(self):
        ids, points, cells = grid_quads(2, 1)
        one = self.configuration("A001", 0.0, ids, points, "quad", cells)
        other = [cells[0], (cells[1][1], cells[1][0], cells[1][3], cells[1][2])]
        two = self.configuration("A002", 1e-5, ids, points, "quad", other)
        with self.assertRaisesRegex(ValueError, "element 2 .* does not name the first time's corners"):
            g4native.opencourant_series([one, two], "plate")
        late = self.configuration("A003", 0.0, ids, points, "quad", cells)
        with self.assertRaisesRegex(ValueError, "the time does not increase"):
            g4native.opencourant_series([one, late], "plate")

    def test_9_frames_one_at_a_time_are_the_series(self):
        # R-1051: opencourant_frames yields the series' configurations one at a time, checking each as it comes, so a
        # refusal comes at the file refused, after the ones before it
        ids, points, cells = grid_bricks(3, 1, 1)
        one = self.configuration("A001", 0.0, ids, points, "hexahedron", cells)
        two = self.configuration("A002", 1e-5, ids, points, "hexahedron", cells, flags=[1, 0, 1])
        three = self.configuration("A003", 2e-5, ids, points, "hexahedron", cells, flags=[1, 0, 0])
        series = g4native.opencourant_series([one, two, three], "bar")["configurations"]
        frames = g4native.opencourant_frames([one, two, three], "bar")
        self.assertEqual(iter(frames), frames, "opencourant_frames is not a generator")
        for want, got in zip(series, frames, strict=True):
            self.assertEqual((got.time, got.deleted, got.fragments, got.places, got.corners),
                             (want.time, want.deleted, want.fragments, want.places, want.corners))
        late = self.configuration("A004", 1e-5, ids, points, "hexahedron", cells)
        frames = g4native.opencourant_frames([one, two, late], "bar")
        self.assertEqual([next(frames).time, next(frames).time], [f32(0.0), f32(1e-5)])
        with self.assertRaisesRegex(ValueError, "the time does not increase"):
            next(frames)
        with self.assertRaisesRegex(ValueError, "no ANIM file was given"):
            next(g4native.opencourant_frames([], "bar"))

    # -- the writer's deletion key (the engine check's red 1, R-926) -------------------------------------------
    def test_10_the_writer_deletes_at_a_stop(self):
        sys.path.insert(0, str(ROOT / "tests"))
        from check_opencourant_contact import bar_model, STOP_INTERVALS, HISTORY_EVERY
        stop = STOP_INTERVALS * HISTORY_EVERY
        plain = bar_model(25, stop=True)
        model = dict(plain, deletions=[{"at": stop, "elements": [10001, 20013]}])
        _n, starter, engines = g4native.opencourant_deck(model)
        self.assertNotIn("/DEL/", engines[0], "engine file 1 deletes")
        lines = engines[1].split("\n")
        self.assertEqual(lines[lines.index("/DEL/BRICK") + 1], "     10001     20013")
        base = g4native.opencourant_deck(plain)
        self.assertEqual((base[1], base[2][0]), (starter, engines[0]), "a deletion changed the starter or file 1")
        self.assertEqual(base[2][1], engines[1].replace("/DEL/BRICK\n     10001     20013\n", ""))
        for words, bad in (("not at a stop", [{"at": stop / 2, "elements": [10001]}]),
                           ("does not hold", [{"at": stop, "elements": [99]}]),
                           ("deleted twice", [{"at": stop, "elements": [10001, 10001]}])):
            with self.assertRaisesRegex(ValueError, words):
                g4native.opencourant_deck(dict(plain, deletions=bad))
        twisted = [dict(p, elements=[list(p["elements"][0][:2]) + [p["elements"][0][1]] + list(p["elements"][0][3:])]
                        + p["elements"][1:]) for p in plain["parts"]]
        with self.assertRaisesRegex(ValueError, r"element 10001 of part 1 repeats a corner"):
            g4native.opencourant_deck(dict(plain, parts=twisted))          # R-935: the writer refuses it too
        with self.assertRaisesRegex(ValueError, "this bridge writes no card"):
            g4native.opencourant_deck(dict(plain, switches=dict(plain["switches"], erosion=True)))

    # -- the planted negatives ----------------------------------------------------------------------------------
    def test_negatives(self):
        ids, points, cells = grid_quads(2, 1)
        twice = write_anim(self.path("N1"), 0.0, [101, 101, 103, 104, 105, 106], points,
                           facets=[(1, cells[0], 1), (2, cells[1], 1)])
        with self.assertRaisesRegex(ValueError, "a node id is given twice"):
            g4native.opencourant_anim(twice)
        for byte in (2, -1):
            bad = write_anim(self.path(f"N2{byte}"), 3e-5, ids, points, facets=[(1, cells[0], 1), (2, cells[1], byte)])
            with self.assertRaisesRegex(ValueError, f"element 2 at t = .* has the deleted flag byte {byte}, neither"):
                g4native.opencourant_anim(bad)
        other = write_anim(self.path("N3"), 0.0, ids, points, facets=[(1, cells[0], 1)], magic=21547)
        with self.assertRaisesRegex(ValueError, "magic 21547"):
            g4native.opencourant_anim(other)
        short = write_anim(self.path("N4"), 0.0, ids, points, facets=[(1, cells[0], 1), (2, cells[1], 1)], cut=300)
        with self.assertRaisesRegex(ValueError, "runs past the file's end"):
            g4native.opencourant_anim(short)
        # R-935: a facet whose corners repeat (a 3-node shell) is refused, as a brick's are, by element and corners
        tri = write_anim(self.path("N5"), 0.0, ids, points, facets=[(1, cells[0], 1), (2, (1, 2, 5, 5), 1)])
        with self.assertRaisesRegex(ValueError, r"facet 2 repeats a corner \(nodes 102, 103, 106, 106\)"):
            g4native.opencourant_anim(tri)
        bids, bpoints, bcells = grid_bricks(1, 1, 1)
        tet = write_anim(self.path("N6"), 0.0, bids, bpoints, bricks=[(7, (0, 1, 2, 2, 4, 4, 4, 4), 1)])
        with self.assertRaisesRegex(ValueError, r"brick 7 repeats a corner \(nodes 1001, 1002, 1003, 1003"):
            g4native.opencourant_anim(tet)


if __name__ == "__main__":
    print("THE BODY'S TOPOLOGY IS CARRIED: IDS, ACTIVE CELLS, FRAGMENTS, AND A PROBE THAT SAYS UNAVAILABLE")
    unittest.main(verbosity=1)
