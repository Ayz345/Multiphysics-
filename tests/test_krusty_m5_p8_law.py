"""
Stage 9, M5 P-8 (GATE_M5_P8_PLAN_RULING; m5/p8/M5_P8_PLAN.md with M5_P8_PLAN_ERRATA.md): a loss stated by its LAW,
G(T) = A (T^4 - Ta^4) + B (T - Ta), beside the scalar film. Each face's h = B / S + (A / S) (T_f^2 + Ta^2)(T_f + Ta),
S the loss faces' area on the mesh, T_f the face's area-weighted mean at the step's start (lagged one step).
A and B are R60_LAW's, CALIBRATION (R-16), by repr from m5/p8/p8_ab_out.txt l.31.

- T2 a body uniform at T loses G(T): 30 W at 473.15 K and 100 W at 673.15 K within 1e-12 relative.
- T3 a start that is not uniform: each face's T_f is its own area-weighted mean (z+ at its one temperature; x- at
  the middle of a field linear in z); a field quadratic in x, NOT symmetric across a face, against the weighted mean
  made here; a solve with a stated non-uniform carried start, its logged T_f against the mean made here on its mesh
  (R5_M5_P8_CODE FLAG-1: the node order and the weighting).
- T4 refusals in words: watts or at beside a law; a law without A or B; A or B negative; no start; a face under a
  film and a law; a face twice; a face the mesh has not.
- T5 loss_by_body reads a law as one body's; a by-body map of laws; one body's law on two bodies refused in the
  worker and in check(), in its law words; the interface note names a law's face as exchanging; a solve's log line.
- T6 the driver: R60_PATH's composed connection byte-equal to the one its run of record wrote at ab2e6b1 (sha256
  from its launch log); R60_LAW's the same but its loss, which is the law on the shipped faces; CALIBRATION said.
- T7 the reader: Faces.law_h equals the worker's largest face h on a start that is not uniform, and the largest h
  made here on the quadratic field; main() on the
  smoke's folder (m5/p8/smoke_R60_LAW_TREE, made from the tree, read only): no
  KeyError, J4's loss row said, PASS.

    .venv-engines/Scripts/python.exe -B tests/test_krusty_m5_p8_law.py   (from the worktree)
"""
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.chdir(ROOT)

import numpy as np  # noqa: E402

import g4engine  # noqa: E402
import g4fem  # noqa: E402
import g4native  # noqa: E402
import read_krusty_free_run as reader  # noqa: E402
import run_krusty_free_run as driver  # noqa: E402
import test_meshfem_transient as tmt  # noqa: E402
from test_fem_backend import box  # noqa: E402

LAW = {"A": 3.402384211083989e-10, "B": 0.08595892088885802}
TA = 293.25
FACES = ["z+", "x-"]
SMOKE = Path("C:/dev/stage9_measurements/m5/p8/smoke_R60_LAW_TREE")
R60_PATH_CONNECTION_SHA256 = "2161eb4a835221c5c74501fc9a5a827897c1197b235695d87ed0c71fd9b7a2d5"  # its launch log


def law_loss(**extra):
    return dict({"law": dict(LAW), "surroundings": TA, "faces": list(FACES)}, **extra)


def g_of(t):
    return LAW["A"] * (t ** 4 - TA ** 4) + LAW["B"] * (t - TA)


def slab():
    mesh = box(3, 3, 3, 0.04, 0.04, 0.01)
    return mesh, g4fem.Solid(mesh)


def face_area(solid, faces):
    return sum(float(np.sum(solid.face(f)[1][solid.face(f)[0]])) for f in faces)


def quadratic(mesh):
    """A start NOT symmetric across a face (R5_M5_P8_CODE FLAG-1): 400 K at x = 0 to 600 K at x = 0.04, in x^2."""
    x = np.asarray(mesh.points, dtype=float)[:, 0]
    return 400.0 + 200.0 * (x / 0.04) ** 2


def weighted_mean(solid, face, start):
    """A face's area-weighted mean of `start`, made here from the solid's own face nodes and areas."""
    nodes, areas, _ = solid.face(face)
    weights = np.asarray(areas, dtype=float)[nodes]
    return float(np.sum(weights * np.asarray(start, dtype=float)[nodes]) / np.sum(weights))


def plain_mean(solid, face, start):
    nodes, _areas, _ = solid.face(face)
    return float(np.mean(np.asarray(start, dtype=float)[nodes]))


def law_h(t_f, area):
    return LAW["B"] / area + (LAW["A"] / area) * (t_f ** 2 + TA ** 2) * (t_f + TA)


class T2AUniformBodyLosesTheLaw(unittest.TestCase):

    def test_30_w_at_473_15_k_and_100_w_at_673_15_k(self):
        mesh, solid = slab()
        for t, watts in ((473.15, 30.0), (673.15, 100.0)):
            films, said = g4native.films_for({"loss": law_loss()}, "Slab", solid, start=np.full(len(mesh.points), t))
            self.assertEqual(sorted(films), ["x-", "z+"])
            op = solid.operator(exchanging=tuple(films))
            lost = -sum(op.face_flows(tmt.K, np.full(op.states, t), film=films).values())
            self.assertLessEqual(abs(lost - watts), 1e-12 * watts, (t, lost))
            self.assertLessEqual(abs(g_of(t) - watts), 1e-12 * watts)
            self.assertIn("a loss stated by its law", said[0])

    def test_h_is_the_law_over_the_area_at_the_face_mean(self):
        mesh, solid = slab()
        s = face_area(solid, FACES)
        films, _said = g4native.films_for({"loss": law_loss()}, "Slab", solid, start=np.full(len(mesh.points), 600.0))
        h = LAW["B"] / s + (LAW["A"] / s) * (600.0 ** 2 + TA ** 2) * (600.0 + TA)
        for face in FACES:
            self.assertAlmostEqual(films[face][0], h, places=12)
            self.assertEqual(films[face][1], TA)


class T3EachFaceAtItsOwnMean(unittest.TestCase):

    def test_a_field_linear_in_z(self):
        mesh, solid = slab()
        z = np.asarray(mesh.points, dtype=float)[:, 2]
        start = 400.0 + (z / 0.01) * 200.0           # 400 K at z = 0, 600 K at z+ (z = 0.01)
        films, said = g4native.films_for({"loss": law_loss()}, "Slab", solid, start=start)
        s = face_area(solid, FACES)
        for face, t_f in (("z+", 600.0), ("x-", 500.0)):
            h = LAW["B"] / s + (LAW["A"] / s) * (t_f ** 2 + TA ** 2) * (t_f + TA)
            self.assertLessEqual(abs(films[face][0] - h), 1e-9 * h, (face, films[face][0], h))
        self.assertIn("z+ at 600 K", said[0])
        self.assertIn("x- at 500 K", said[0])

    def test_a_field_not_symmetric_across_a_face_takes_the_area_weighted_mean(self):
        mesh, solid = slab()
        faces = ["z+", "y-"]
        start = quadratic(mesh)
        films, _said = g4native.films_for({"loss": law_loss(faces=faces)}, "Slab", solid, start=start)
        s = face_area(solid, faces)
        for face in faces:
            t_f = weighted_mean(solid, face, start)
            self.assertGreater(abs(t_f - plain_mean(solid, face, start)), 1.0, face)   # the field tells them apart
            self.assertLessEqual(abs(films[face][0] - law_h(t_f, s)), 1e-12 * law_h(t_f, s), face)

    def test_a_solve_with_a_stated_non_uniform_start_logs_each_faces_weighted_mean(self):
        """A carried start that is not uniform (the mesh's fingerprint with it, as the worker takes it): each face's
        logged T_f is the area-weighted mean made here on the call's own mesh, in the node order of the state."""
        import g4wire
        from g4meshfield import Mesh
        options = tmt.transient_options(loss=law_loss())
        with tempfile.TemporaryDirectory() as first_folder, tempfile.TemporaryDirectory() as second_folder:
            first = g4native.solve_meshfem(tmt.ledger_request(500.0), options, Path(first_folder))
            hydrated = g4wire.hydrate(first, first_folder)
            mesh = Mesh.from_dict(hydrated["mesh_fields"]["temperature"]["Slab"]["mesh"])
            solid = g4fem.Solid(mesh)
            n = len(first["state"]["regions"]["Slab"])
            self.assertEqual(n, len(mesh.points))
            start = [300.0 + 25.0 * ((i * 7919) % 13) for i in range(n)]
            state = json.loads(json.dumps(first["state"]))
            state["regions"]["Slab"] = start
            asked = tmt.ledger_request(500.0, 5.0, 10.0)
            asked["state"] = state
            second = g4native.solve_meshfem(asked, options, Path(second_folder))
        line = [x for x in second["log"] if "a loss stated by its law" in x]
        self.assertEqual(len(line), 1, second["log"])
        told_apart = 0
        for face in FACES:
            logged = float(line[0].split(f"{face} at ")[1].split(" K, h = ")[0])
            t_f = weighted_mean(solid, face, start)
            reversed_mean = weighted_mean(solid, face, start[::-1])
            self.assertLessEqual(abs(logged - t_f), 1e-7 * t_f, (face, logged, t_f))
            told_apart += abs(t_f - plain_mean(solid, face, start)) > 1e-3 and abs(t_f - reversed_mean) > 1e-3
        self.assertEqual(told_apart, len(FACES), "the start does not tell the weighted, plain and reversed apart")


class T4Refusals(unittest.TestCase):

    def test_each_in_words(self):
        mesh, solid = slab()
        start = np.full(len(mesh.points), 500.0)
        bad = ((law_loss(watts=30.0), "not both"), (law_loss(at=473.15), "not both"),
               (law_loss(law={"A": LAW["A"]}), "law is"), (law_loss(law={"B": LAW["B"]}), "law is"),
               (law_loss(law={"A": -1e-10, "B": LAW["B"]}), "zero or more"),
               (law_loss(law={"A": LAW["A"], "B": -0.01}), "zero or more"),
               (law_loss(faces=["z+", "z+"]), "twice"), (law_loss(faces=["nowhere"]), "nowhere"),
               (law_loss(faces=[]), "names the faces"))
        for loss, words in bad:
            with self.assertRaisesRegex(ValueError, words, msg=repr(loss)):
                g4native.films_for({"loss": loss}, "Slab", solid, start=start)
        with self.assertRaisesRegex(ValueError, "step's start"):
            g4native.films_for({"loss": law_loss()}, "Slab", solid)
        with self.assertRaisesRegex(ValueError, "z\\+ is under a stated film and a stated loss"):
            g4native.films_for({"loss": law_loss(), "film": {"z+": [5.0, TA]}}, "Slab", solid, start=start)


class T5OneBodysLaw(unittest.TestCase):

    def test_loss_by_body_reads_a_law_as_one_bodys(self):
        self.assertFalse(g4native.loss_by_body(law_loss()))
        self.assertTrue(g4native.loss_by_body({"Slab": law_loss(), "Lid": law_loss()}))
        self.assertEqual(g4native._loss_bodies({"Slab": law_loss(), "Lid": law_loss()}), ["Slab", "Lid"])
        self.assertEqual(g4native._loss_bodies(law_loss()), [])
        mesh, solid = slab()
        films, _said = g4native.films_for({"loss": {"Slab": law_loss()}}, "Slab", solid,
                                          start=np.full(len(mesh.points), 500.0))
        self.assertEqual(sorted(films), ["x-", "z+"])

    def test_one_bodys_law_on_two_bodies_is_refused_in_its_words(self):
        mesh, solid = slab()
        with self.assertRaises(ValueError) as refused:
            g4native.films_for({"loss": law_loss(), "where": ["A", "B"]}, "A", solid,
                               start=np.full(len(mesh.points), 500.0))
        for word in ("law", "A, B", "by body", repr(LAW["A"])):
            self.assertIn(word, str(refused.exception))
        self.assertNotIn("None W", str(refused.exception))
        options = tmt.transient_options(where=["A", "B"], loss=law_loss())
        ok, why = g4engine.make_adapter("meshfem", "two bodies", options).check(options, None)
        self.assertFalse(ok)
        self.assertIn("law", why)
        self.assertNotIn("None W", why)

    def test_the_interface_note_names_a_laws_face_as_exchanging(self):
        note = tmt.AnInterfaceFaceUnderADrawOrALossIsSaidSo("test_drawn_lost_and_bare")
        lost = note.solve(loss=law_loss(faces=["z+"]))
        self.assertTrue(lost and all("exchanges through its stated film or loss" in line for line in lost), lost)

    def test_a_solve_says_the_law_and_each_face(self):
        options = tmt.transient_options(loss=law_loss())
        with tempfile.TemporaryDirectory() as folder:
            answer = g4native.solve_meshfem(tmt.ledger_request(500.0), options, Path(folder))
        lines = [line for line in answer["log"] if "a loss stated by its law" in line]
        self.assertEqual(len(lines), 1, answer["log"])
        area = float(lines[0].split(" m2 on this mesh")[0].rsplit(", ", 1)[1])
        h = LAW["B"] / area + 4 * (LAW["A"] / area) * TA ** 3       # every node at Ta at the first step
        for face in FACES:
            shown = float(lines[0].split(f"{face} at ")[1].split("h = ")[1].split(" W/m2/K")[0])
            self.assertLessEqual(abs(shown - h), 1e-8 * h, (face, shown, h))


class T6TheDriver(unittest.TestCase):

    def compose(self, run_id):
        folder = Path(tempfile.mkdtemp(prefix="test_krusty_m5_p8_law_"))
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            composed = driver.compose(run_id, folder, "examples/engines/krusty/kinetics_groups.json")
        self.assertIsNotNone(composed, printed.getvalue()[-2000:])
        return folder, printed.getvalue()

    def test_r60_path_is_byte_equal_and_r60_law_differs_only_in_its_loss(self):
        path_folder, _ = self.compose("R60_PATH")
        law_folder, said = self.compose("R60_LAW")
        path_bytes = (path_folder / "inputs" / "meshfem_connection.json").read_bytes()
        self.assertEqual(hashlib.sha256(path_bytes).hexdigest(), R60_PATH_CONNECTION_SHA256)
        before = json.loads(path_bytes.decode("utf-8"))
        after = json.loads((law_folder / "inputs" / "meshfem_connection.json").read_text(encoding="utf-8"))
        self.assertEqual(after["loss"], {"law": LAW, "surroundings": TA, "faces": ["outer", "z-", "z+"]})
        self.assertEqual({k: v for k, v in after.items() if k != "loss"},
                         {k: v for k, v in before.items() if k != "loss"})
        self.assertIn("CALIBRATION", said)
        self.assertEqual(driver.M5_P8_RUNS["R60_LAW"]["reactivity_external_path"],
                         driver.M5_P6_RUNS["R60_PATH"]["reactivity_external_path"])


class T7TheReader(unittest.TestCase):

    def test_faces_law_h_is_the_workers_largest_face_h(self):
        mesh, solid = slab()
        z = np.asarray(mesh.points, dtype=float)[:, 2]
        start = 400.0 + (z / 0.01) * 200.0
        films, _said = g4native.films_for({"loss": law_loss()}, "Slab", solid, start=start)
        faces = reader.Faces(mesh, solid, law_loss())
        self.assertIsNone(faces.h)
        got = faces.law_h(law_loss(), start)
        want = max(h for h, _out in films.values())
        self.assertLessEqual(abs(got - want), 1e-12 * want, (got, want))

    def test_faces_law_h_on_a_field_not_symmetric_is_made_here(self):
        mesh, solid = slab()
        faces = ["z+", "y-"]
        start = quadratic(mesh)
        s = face_area(solid, faces)
        want = max(law_h(weighted_mean(solid, face, start), s) for face in faces)
        plain = max(law_h(plain_mean(solid, face, start), s) for face in faces)
        self.assertGreater(abs(want - plain), 1e-6 * want)                  # the field tells them apart
        got = reader.Faces(mesh, solid, law_loss(faces=faces)).law_h(law_loss(faces=faces), start)
        self.assertLessEqual(abs(got - want), 1e-12 * want, (got, want))

    @unittest.skipUnless(SMOKE.is_dir(), f"the record {SMOKE} is not on this machine")
    def test_main_on_the_smokes_folder(self):
        reader.failures.clear()
        reader.verdicts.clear()
        printed = io.StringIO()
        with mock.patch.object(sys, "argv", ["read_krusty_free_run.py", str(SMOKE)]), \
                contextlib.redirect_stdout(printed):
            code = reader.main()
        lines = printed.getvalue().split("\n")
        self.assertEqual(code, 0, "\n".join(x for x in lines if x.startswith("  FAIL"))[:3000])
        self.assertEqual([x for x in lines if x][-1], "PASS R60_LAW_SMOKE")
        said = [x for x in lines if x.startswith("     said: A ")]
        self.assertEqual(len(said), 1, said)
        self.assertIn("h by the law, per call and face, lagged one step", said[0])
        self.assertIn("the loss's second reader said in this run", said[0])


if __name__ == "__main__":
    print(f"the modules: g4native {g4native.__file__}; driver {driver.__file__}; reader {reader.__file__}",
          flush=True)
    unittest.main()
