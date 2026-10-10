"""
Stage 7b, M1b: a mesh's verdict kept by its content, in one process (Gate's
C1 and its answers to M1b's plan line).

    python tests/test_mesh_verdict.py

The key is everything the check reads and nothing it does not; a hit is the
check - the same words and the same measures object - within this process
only; the table is bounded and never written; and a mesh whose points are not
three coordinates each is refused on the wire by name, where stage 7's wire
read it as another mesh.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
os.chdir(ROOT)

import g4engine             # noqa: E402
import g4meshfield          # noqa: E402
import g4wire               # noqa: E402
from g4meshfield import Mesh, MeshField  # noqa: E402
from test_mesh_fields import cube  # noqa: E402

CHECKS = []
_FIND = Mesh._find_problems


def _counted(self):
    CHECKS.append(len(self.points))
    return _FIND(self)


def base():
    """A sound tetra mesh as the wire carries it: a 1 cm cube in six tetrahedra."""
    return cube(1).to_dict()


def edited(**changes):
    data = base()
    data.update(changes)
    return data


class Case(unittest.TestCase):
    def setUp(self):
        g4meshfield._verdicts.clear()
        CHECKS.clear()
        self.folder = tempfile.mkdtemp(prefix="mesh_verdict_test_")
        patcher = patch.object(Mesh, "_find_problems", _counted)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(g4meshfield._verdicts.clear)

    def sent(self, data, name="m"):
        """(the payload as written, its keys), for one mesh in `meshes`."""
        keys = {}
        path = os.path.join(self.folder, f"{len(os.listdir(self.folder))}.vtkhdf")
        wire = g4wire.dehydrate({"meshes": {name: data}}, path, keys)
        return wire, keys[("meshes", name)]

    def key_of(self, data):
        return self.sent(data)[1]

    def read(self, wire):
        return Mesh.from_dict(g4wire.hydrate(wire, self.folder)["meshes"]["m"])


class TheKeyIsWhatTheCheckReads(Case):

    def test_each_input_changed_gives_a_new_key(self):
        sound = base()
        moved = [list(p) for p in sound["points"]]
        moved[3][2] += 1e-9
        cells = [list(c) for c in sound["cells"]]
        changed_cell = [list(c) for c in cells]
        changed_cell[0][0], changed_cell[0][1] = changed_cell[0][1], changed_cell[0][0]
        reordered_cells = [cells[1], cells[0]] + cells[2:]
        variants = {
            "as sent": sound,
            "geometry": edited(geometry="Box2"),
            "frame": edited(frame="world"),
            "support": edited(support="face"),
            "cell type": edited(cell_type="hexahedron"),
            "one coordinate": edited(points=moved),
            "a cell": edited(cells=changed_cell),
            "the cells' order": edited(cells=reordered_cells),
            "measures empty": edited(measures=[]),
            "measures stated": edited(measures=[1e-6 / 6] * 6),
            "a face": edited(faces={"x-": [0, 2, 4, 6]}),
            "a face's id": edited(faces={"x-": [0, 2, 4, 7]}),
            "two faces": edited(faces={"x-": [0, 2, 4, 6], "x+": [1, 3, 5, 7]}),
            "two faces reordered": edited(faces={"x+": [1, 3, 5, 7], "x-": [0, 2, 4, 6]}),
            "a face's triangles": edited(faces={"x-": [0, 2, 4, 6]},
                                         face_cells={"x-": [[0, 2, 4], [2, 4, 6]]}),
            "a triangle changed": edited(faces={"x-": [0, 2, 4, 6]},
                                         face_cells={"x-": [[0, 2, 4], [2, 6, 4]]}),
        }
        keys = {what: self.key_of(data) for what, data in variants.items()}
        self.assertNotIn(None, keys.values())
        self.assertEqual(len(set(keys.values())), len(keys), keys)

    def test_measures_absent_empty_and_stated_are_three_keys(self):
        # g4wire's block digest takes an absent measure as an empty one; the
        # verdicts differ (computed against "0 measures for 6 cells").
        absent, empty = base(), edited(measures=[])
        self.assertNotEqual(self.key_of(absent), self.key_of(empty))
        self.assertNotEqual(Mesh.from_dict(absent).problems(),
                            Mesh.from_dict(empty).problems())

    def test_none_and_the_word_none_are_two_keys(self):
        # Gate's gap 2: the fingerprint writes both as None.
        for word in ("geometry", "frame"):
            with self.subTest(word=word):
                nothing, said = edited(**{word: None}), edited(**{word: "None"})
                self.assertNotEqual(self.key_of(nothing), self.key_of(said))
                self.assertTrue(Mesh.from_dict(nothing).problems())
                self.assertEqual(Mesh.from_dict(said).problems(), [])

    def test_faces_reordered_and_a_face_changed_are_new_keys(self):
        # Gate's gap 3: the fingerprint takes the faces as sets. A refusal
        # names the first bad face it meets, so the order is in the verdict.
        both_bad = edited(faces={"a": [0, 98], "b": [0, 99]})
        reordered = edited(faces={"b": [0, 99], "a": [0, 98]})
        changed = edited(faces={"b": [0, 99], "a": [0, 97]})
        keys = {self.key_of(both_bad), self.key_of(reordered), self.key_of(changed)}
        self.assertEqual(len(keys), 3)
        self.assertNotEqual(Mesh.from_dict(both_bad).problems(),
                            Mesh.from_dict(reordered).problems())

    def test_a_point_not_three_coordinates_is_refused_on_the_wire(self):
        # Gate's gap 1, and stage 7's defect found for M1b: three points of two
        # coordinates went out and came back as two points of three.
        for points in ([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]],
                       [[0.0, 0.0, 0.0, 1.0], [1.0, 0.0, 0.0, 1.0], [0.0, 1.0, 0.0, 1.0]],
                       [[0.0, 0.0, 0.0], [1.0, 0.0], [0.0, 1.0, 0.0]]):
            with self.subTest(points=points):
                mesh = {"geometry": "g", "frame": "f", "cell_type": "vertex",
                        "support": "body", "points": points}
                with self.assertRaises(g4wire.WireError) as caught:
                    g4wire.dehydrate({"meshes": {"m": mesh}},
                                     os.path.join(self.folder, "x.vtkhdf"))
                self.assertIn("three coordinates each", str(caught.exception))
                self.assertIn("before stage 7b", str(caught.exception))

    def test_a_point_not_finite_has_no_key(self):
        points = [list(p) for p in base()["points"]]
        points[0][0] = float("inf")
        wire, key = self.sent(edited(points=points))
        self.assertIsNone(key)
        read = self.read(wire)
        self.assertIsNone(read._key)
        self.assertTrue(read.problems())
        self.assertEqual(len(CHECKS), 1)

    def test_face_areas_alone_leave_the_verdict_and_the_key(self):
        # Gate's Q2: face_areas is out of the key because the check does not
        # read it - shown here; were this to fail, it would go in.
        one = edited(faces={"x-": [0, 2, 4, 6]}, face_areas={"x-": 1e-4})
        two = edited(faces={"x-": [0, 2, 4, 6]}, face_areas={"x-": 7.0})
        first, second = Mesh.from_dict(one), Mesh.from_dict(two)
        self.assertEqual(first.problems(), second.problems())
        self.assertEqual(first.measures, second.measures)
        self.assertEqual(self.key_of(one), self.key_of(two))

    def test_the_name_is_not_in_the_key(self):
        self.assertEqual(self.key_of(edited(name="one")), self.key_of(edited(name="two")))

    def test_two_meshes_the_dedup_folded_read_back_as_sent(self):
        # M1b's review, U2: the block digest folded a measure absent with one
        # stated empty, cells of another shape, faces in another order - the
        # second mesh came back as the first.
        first = base()
        cells = [c for cell in first["cells"] for c in cell]
        for what, second in (
                ("measures stated empty", edited(measures=[])),
                ("cells of another shape", edited(cells=[cells[i:i + 2]
                                                         for i in range(0, len(cells), 2)])),
                ("faces in another order", edited(faces={"b": [1, 3], "a": [0, 2]}))):
            with self.subTest(second=what):
                one = dict(first, faces={"a": [0, 2], "b": [1, 3]}) \
                    if what == "faces in another order" else first
                wire = g4wire.dehydrate({"meshes": {"one": one, "two": second}},
                                        os.path.join(self.folder, f"{what}.vtkhdf"))
                back = g4wire.hydrate(wire, self.folder)["meshes"]
                self.assertEqual(json.dumps(back["two"], sort_keys=True),
                                 json.dumps(second, sort_keys=True))
                self.assertEqual(list(back["two"].get("faces") or {}),
                                 list(second.get("faces") or {}))

    def test_a_mesh_read_back_is_the_dict_it_was(self):
        # The key rides beside the dict, never in it: the payload compares and
        # is written as it always was (test_wire's round trips), and a plain
        # copy of it has no key.
        wire, key = self.sent(base())
        back = g4wire.hydrate(wire, self.folder)["meshes"]["m"]
        self.assertEqual(back, base())
        self.assertEqual(json.dumps(back, sort_keys=True), json.dumps(base(), sort_keys=True))
        self.assertEqual(back.verdict_key, key)
        self.assertIsNone(Mesh.from_dict(dict(back))._key)


def refusals():
    """A mesh for each refusal the check makes that the wire can carry."""
    sound = base()
    points = [list(p) for p in sound["points"]]
    cells = [list(c) for c in sound["cells"]]
    return {
        "sound": sound,
        "no geometry": edited(geometry=None),
        "no frame": edited(frame=""),
        "support": edited(support="face"),
        "cell type": edited(cell_type="pyramid"),
        "no points": edited(points=[], cells=[[0, 1, 2, 3]]),
        "no cells": edited(cells=[]),
        "arity": edited(cells=[c[:3] for c in cells]),
        "a point not there": edited(cells=[[0, 1, 2, 99]] + cells[1:]),
        "measures counted": edited(measures=[1.0]),
        "a measure not positive": edited(measures=[0.0] + [1e-6 / 6] * 5),
        "measures disagree": edited(measures=[1.0] * 6),
        "a flat cell": edited(cells=[[0, 0, 1, 2]] + cells[1:]),
        "a face's point not there": edited(faces={"f": [0, 99]}),
        "triangles of no face": edited(face_cells={"g": [[0, 1, 2]]}),
        "a facet of two": edited(faces={"f": [0, 1, 2, 3]}, face_cells={"f": [[0, 1]]}),
        "a facet off its face": edited(faces={"f": [0, 1, 2]}, face_cells={"f": [[0, 1, 3]]}),
        "a flat facet": edited(faces={"f": [0, 1, 2]}, face_cells={"f": [[0, 0, 1]]}),
        "a spare point": edited(points=points + [[1.0, 1.0, 1.0]]),
    }


class AHitIsTheCheck(Case):

    def test_a_hit_hands_back_the_checks_words_and_measures(self):
        seen = set()
        for what, data in refusals().items():
            with self.subTest(mesh=what):
                g4meshfield._verdicts.clear()
                sent = Mesh.from_dict(data)
                words = sent.problems("m")
                seen.add(bool(words))
                wire, key = self.sent(data)
                self.assertTrue(g4meshfield.remember_verdict(key, sent))
                before = len(CHECKS)
                read = self.read(wire)
                self.assertEqual(read.problems("m"), words)
                self.assertEqual(len(CHECKS), before, "a hit runs no check")
                self.assertIs(read._problems, sent._problems)
                self.assertIs(read._measures, sent._measures)
                # and it is what a fresh check of the same content says
                self.assertEqual(Mesh.from_dict(data).problems("m"), words)
        self.assertEqual(seen, {True, False}, "sound and refused meshes both")

    def test_a_miss_stores_its_verdict(self):
        # Gate's Q4: a keyed mesh checked whole on its read keeps its verdict,
        # whatever the sending side did.
        wire, _key = self.sent(base())
        first = self.read(wire)
        self.assertEqual(first.problems(), [])
        self.assertEqual(len(CHECKS), 1)
        second = self.read(wire)
        self.assertEqual(second.problems(), [])
        self.assertEqual(len(CHECKS), 1)
        self.assertIs(second._measures, first._measures)

    def test_the_wire_changing_a_mesh_changes_its_key(self):
        # Gate's addition (c): the same content keys alike both ways, and an
        # answer the other side changed does not find the sent mesh's verdict.
        sent_mesh = Mesh.from_dict(base())
        sent_mesh.problems()
        wire, key = self.sent(base())
        g4meshfield.remember_verdict(key, sent_mesh)
        self.assertEqual(self.read(wire)._key, key)
        answered = [list(p) for p in base()["points"]]
        answered[5][0] += 1e-3
        changed_wire, changed_key = self.sent(edited(points=answered))
        changed = self.read(changed_wire)
        self.assertEqual(changed._key, changed_key)
        self.assertNotEqual(changed_key, key)
        before = len(CHECKS)
        changed.problems()
        self.assertEqual(len(CHECKS), before + 1)

    def test_a_key_read_from_a_file_is_not_taken(self):
        sent_mesh = Mesh.from_dict(base())
        sent_mesh.problems()
        wire, key = self.sent(base())
        g4meshfield.remember_verdict(key, sent_mesh)
        written = json.loads(json.dumps(g4wire.hydrate(wire, self.folder)["meshes"]["m"]))
        named = dict(base(), verdict_key=str(key))
        for what, data in (("written and read", written), ("an item naming it", named)):
            with self.subTest(what=what):
                mesh = Mesh.from_dict(data)
                self.assertIsNone(mesh._key)
                before = len(CHECKS)
                mesh.problems()
                self.assertEqual(len(CHECKS), before + 1)

    def test_a_mesh_not_checked_is_not_kept(self):
        mesh = Mesh.from_dict(base())
        _wire, key = self.sent(base())
        self.assertFalse(g4meshfield.remember_verdict(key, mesh))
        self.assertIsNone(mesh._problems, "keeping a verdict checks nothing")
        self.assertEqual(g4meshfield._verdicts, {})

    def test_the_table_is_bounded_and_the_last_used_stays(self):
        with patch.object(g4meshfield, "VERDICT_LIMIT", 3):
            keys, alive = [], []        # the table holds its meshes weakly
            for index in range(5):
                mesh = Mesh.from_dict(edited(name=str(index)))
                mesh.problems()
                alive.append(mesh)
                key = g4meshfield.VerdictKey(f"k{index}")
                g4meshfield.remember_verdict(key, mesh)
                keys.append(key)
                if index == 2:
                    g4meshfield._kept_verdict(keys[0])       # k0 used again
            self.assertEqual(len(g4meshfield._verdicts), 3)
            self.assertEqual(list(g4meshfield._verdicts), ["k0", "k3", "k4"])

    def test_the_table_is_safe_across_threads(self):
        # M1b's review, U1: four threads at a forced switch interval raised
        # RuntimeError and KeyError out of Mesh.problems().
        import threading
        payloads = []
        for index in range(20):
            points = [list(p) for p in base()["points"]]
            points[7][0] += 1e-6 * (index + 1)
            payloads.append(self.sent(edited(points=points))[0])
        meshes = [g4wire.hydrate(wire, self.folder)["meshes"]["m"] for wire in payloads]
        errors = []

        def work():
            try:
                for _round in range(40):
                    for data in meshes:
                        Mesh.from_dict(data).problems()
            except Exception as error:      # what this test is for
                errors.append(f"{type(error).__name__}: {error}")

        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            threads = [threading.Thread(target=work) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        finally:
            sys.setswitchinterval(interval)
        self.assertEqual(errors, [])
        self.assertLessEqual(len(g4meshfield._verdicts), g4meshfield.VERDICT_LIMIT)

    def test_the_table_does_not_outlive_its_meshes(self):
        # Gate's G2: an entry held its measures - 184.8 MB at a million points
        # - after their mesh was gone. Now it holds the words, and the mesh
        # that owns the measures weakly; where that mesh is gone, a miss.
        import gc
        import weakref
        sent_mesh = Mesh.from_dict(base())
        sent_mesh.problems()
        wire, key = self.sent(base())
        g4meshfield.remember_verdict(key, sent_mesh)
        self.assertIsInstance(g4meshfield._verdicts[key][1], weakref.ref)
        gone = weakref.ref(sent_mesh)
        del sent_mesh
        gc.collect()
        self.assertIsNone(gone(), "the table keeps no mesh alive")
        before = len(CHECKS)
        read = self.read(wire)
        self.assertEqual(read.problems(), [])
        self.assertEqual(len(CHECKS), before + 1, "its owner gone, a miss")
        self.assertIs(g4meshfield._verdicts[key][1](), read, "the miss keeps its own")

    def test_a_mesh_that_hit_owns_the_entry(self):
        # M1b's review 15, V1: a hit did not become the entry's owner, so the
        # first owner's death made the next read check whole while a mesh
        # that had hit still held the measures. The latest holder owns it.
        import gc
        wire, key = self.sent(base())
        first = self.read(wire)
        first.problems()                            # a miss: checked whole
        second = self.read(wire)
        second.problems()                           # a hit
        self.assertIs(second.measures, first.measures)
        self.assertIs(g4meshfield._verdicts[key][1](), second)
        del first
        gc.collect()
        third = self.read(wire)
        third.problems()                            # a hit on what second holds
        self.assertEqual(len(CHECKS), 1)
        self.assertIs(third.measures, second.measures)
        del second, third
        gc.collect()
        self.read(wire).problems()                  # every holder gone: a miss
        self.assertEqual(len(CHECKS), 2)

    def test_a_refused_mesh_keeps_only_its_words(self):
        refused = Mesh.from_dict(edited(measures=[1.0]))
        self.assertTrue(refused.problems())
        wire, key = self.sent(edited(measures=[1.0]))
        g4meshfield.remember_verdict(key, refused)
        self.assertIsNone(g4meshfield._verdicts[key][1])
        del refused
        self.assertEqual(self.read(wire).problems("m"),
                         Mesh.from_dict(edited(measures=[1.0])).problems("m"))

    def test_a_mesh_read_back_and_changed_loses_its_key(self):
        # M1b's review, the observation: a changed ReadMesh kept the key of
        # the mesh read, and a hit handed back the old content's measures.
        wire, key = self.sent(base())
        for change in (lambda m: m.__setitem__("points", [list(p) for p in m["points"]]),
                       lambda m: m.update(cells=m["cells"][:5]),
                       lambda m: m.pop("faces", None),
                       lambda m: m.setdefault("measures", [1.0] * 6)):
            back = g4wire.hydrate(wire, self.folder)["meshes"]["m"]
            self.assertEqual(back.verdict_key, key)
            change(back)
            self.assertIsNone(back.verdict_key)
            self.assertIsNone(Mesh.from_dict(back)._key)

    def test_a_point_moved_in_a_mesh_read_back_is_checked_whole(self):
        # Gate's rule on the observation: a mesh read back with a point moved
        # is checked whole, not handed the verdict kept for the mesh as read.
        wire, key = self.sent(base())
        first = self.read(wire)
        self.assertEqual(first.problems(), [])
        self.assertEqual(len(CHECKS), 1)             # a miss, kept under the key
        back = g4wire.hydrate(wire, self.folder)["meshes"]["m"]
        points = [list(p) for p in back["points"]]
        points[0] = [points[0][0] - 0.001, points[0][1], points[0][2]]  # 1 mm out
        back["points"] = points
        moved = Mesh.from_dict(back)
        self.assertEqual(moved.problems(), [])
        self.assertEqual(len(CHECKS), 2)             # checked whole
        self.assertNotEqual(moved.measures, first.measures)

    def test_nothing_is_written(self):
        wire, key = self.sent(base())
        self.assertNotIn(key, json.dumps(wire))
        self.assertEqual(sorted(os.listdir(self.folder)), ["0.vtkhdf"])
        # a mesh read back and sent on carries no key into what is written
        back = g4wire.hydrate(wire, self.folder)
        again = g4wire.dehydrate(back, os.path.join(self.folder, "again.vtkhdf"))
        self.assertNotIn(key, json.dumps(again))
        self.assertEqual(json.dumps(again), json.dumps(wire).replace("0.vtkhdf",
                                                                     "again.vtkhdf")
                         .replace(wire["sidecar"]["sha256"], again["sidecar"]["sha256"]))

    def test_another_process_checks_whole(self):
        sent_mesh = Mesh.from_dict(base())
        sent_mesh.problems()
        wire, key = self.sent(base())
        g4meshfield.remember_verdict(key, sent_mesh)
        script = (
            "import json, sys\n"
            f"sys.path.insert(0, {ROOT!r})\n"
            "import g4meshfield, g4wire\n"
            "calls = []\n"
            "find = g4meshfield.Mesh._find_problems\n"
            "g4meshfield.Mesh._find_problems = lambda self: calls.append(1) or find(self)\n"
            f"wire = json.loads({json.dumps(json.dumps(wire))})\n"
            f"back = g4wire.hydrate(wire, {self.folder!r})\n"
            "g4meshfield.Mesh.from_dict(back['meshes']['m']).problems()\n"
            "print(len(calls))\n")
        done = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True,
                              text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "1")
        self.assertEqual(self.read(wire).problems(), [])
        self.assertEqual(CHECKS, [8], "this process: one check, when the mesh was sent")


class TheSendersKeep(Case):

    def request(self, checked=True):
        mesh = Mesh.from_dict(base())
        if checked:
            mesh.problems()
        heat = MeshField(mesh, [1.0] * len(mesh.points), "total", "point", body="Box")
        return mesh, g4engine.Request(wants=[("temperature", "Box")], regions=[],
                                      mesh_fields={"heat_source": {"Box": heat}},
                                      meshes={"Box": mesh}, t0=0.0, t1=1.0)

    def test_a_request_keeps_what_it_sends_checked(self):
        for checked in (True, False):
            with self.subTest(checked=checked):
                g4meshfield._verdicts.clear()
                mesh, request = self.request(checked)
                keys = {}
                g4wire.dehydrate(request.to_dict(),
                                 os.path.join(self.folder, f"r{checked}.vtkhdf"), keys)
                request.remember_verdicts(keys)
                self.assertEqual(keys[("meshes", "Box")],
                                 keys[("mesh_fields", "heat_source", "Box")])
                self.assertEqual(len(g4meshfield._verdicts), 1 if checked else 0)

    def test_the_command_adapter_keeps_and_finds(self):
        # No shipped study names the command adapter (M1b's step 0), so its
        # path is this test's: a command that answers on the mesh it was sent.
        script = os.path.join(self.folder, "answer.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(
                "import json, os, sys\n"
                f"sys.path.insert(0, {ROOT!r})\n"
                "import g4wire\n"
                "sent = json.loads(sys.stdin.read())\n"
                "folder = os.path.dirname(sent['sidecar']['file'])\n"
                "request = g4wire.hydrate(sent, folder, 'the request')\n"
                "field = request['mesh_fields']['heat_source']['Box']\n"
                "answer = {'values': {'temperature': {'Box': 300.0}},\n"
                "          'mesh_fields': {'temperature': {'Box': dict(field, values=[300.0] * "
                "len(field['values']), kind='local')}}}\n"
                "print(json.dumps(g4wire.dehydrate(answer, os.path.join(folder, "
                "'response.vtkhdf'))))\n")
        mesh, request = self.request(checked=True)
        adapter = g4engine.CommandAdapter(
            "c", params={"command": f'"{sys.executable}" -B "{script}"',
                         "workdir": self.folder})
        before = len(CHECKS)
        response = adapter.evaluate(request)
        self.assertEqual(response.errors, [])
        read = response.mesh_fields[("temperature", "Box")].mesh
        self.assertIs(read._problems, mesh._problems)
        self.assertIs(read._measures, mesh._measures)
        self.assertEqual(len(CHECKS), before, "the answer's mesh is a hit")


if __name__ == "__main__":
    print("A MESH'S VERDICT, KEPT BY ITS CONTENT IN ONE PROCESS")
    unittest.main(verbosity=1)
