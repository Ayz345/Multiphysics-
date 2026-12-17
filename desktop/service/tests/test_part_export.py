"""The part screen's solid written as a file of its own (part.export), the study untouched. STEP is read
back through the core's own import and held to the closed form; STL is held to the closed form to its faceting."""

import math
import os
import struct
import unittest

import support
from test_part_sketch import BASE, FRONT, HOLE, HUB, SLOT, SLOT_MM2, TOP, sketch

from mpservice import cadpart


def read_step(path):
    with cadpart._gmsh_call():
        return cadpart._g4cad().describe(path)[0]


def read_stl(path):
    """(triangles, enclosed volume in mm3, box in mm) of a binary STL."""
    with open(path, "rb") as stream:
        data = stream.read()
    n = struct.unpack_from("<I", data, 80)[0]
    assert len(data) == 84 + 50 * n, (len(data), n)
    volume, points = 0.0, []
    for i in range(n):
        v = struct.unpack_from("<12f", data, 84 + 50 * i)
        p, q, r = v[3:6], v[6:9], v[9:12]
        points += [p, q, r]
        volume += (p[0] * (q[1] * r[2] - q[2] * r[1]) - p[1] * (q[0] * r[2] - q[2] * r[0])
                   + p[2] * (q[0] * r[1] - q[1] * r[0])) / 6
    box = [min(p[i] for p in points) for i in range(3)] + [max(p[i] for p in points) for i in range(3)]
    return n, volume, box


class Export(unittest.TestCase):
    def setUp(self):
        self.c = support.Client()
        self.c.call("study.new")
        self.dir = support.fresh_dir("part_export", self._testMethodName)

    def export(self, steps, name):
        return self.c.call("part.export", steps=steps, path=os.path.join(self.dir, name))

    def bodies(self):
        return [b["name"] for b in self.c.call("geometry.scene")["bodies"]]

    def test_one_box_where_it_stands_as_step_in_metres(self):
        before = self.bodies()
        moved = dict(BASE, position={"x": 10, "y": -5, "z": 30})
        out = self.export([moved], "plate.step")
        self.assertEqual(out["format"], "step")
        self.assertAlmostEqual(out["volume_cm3"], 48, places=6)
        with open(out["path"], encoding="utf-8") as stream:
            text = stream.read()
        self.assertEqual(text.count("SI_UNIT($,.METRE.)"), 1)
        self.assertNotIn(".MILLI.", text)
        back = read_step(out["path"])
        self.assertAlmostEqual(back["volume_m3"] * 1e6, 48, places=6)
        self.assertEqual(back.get("declared_unit"), "metre")
        box = [round(c * 1e3, 3) for c in back["box_m"]]
        self.assertEqual(box, [-40, -35, 26, 60, 25, 34])
        # nothing went into the study, and no scratch file stayed beside it
        self.assertEqual(self.bodies(), before)
        self.assertEqual(os.listdir(self.dir), ["plate.step"])

    def test_a_slot_with_a_hole_rounded_as_step(self):
        pulled = sketch("s2", TOP, [SLOT, HOLE], {"kind": "pull", "length": 20})
        seen = self.c.call("part.steps_preview", steps=[BASE, pulled], edges=True)
        upright = [e["signature"] for e in seen["surface"]["edges"]
                   if e["signature"]["type"] == "Line" and abs(e["signature"]["box"][5] - e["signature"]["box"][2]
                                                               - e["signature"]["length"]) < 1e-6
                   and e["signature"]["length"] < 0.009]
        self.assertEqual(len(upright), 4)
        rounded = {"id": "s3", "name": "Round", "shape": "round", "size": {"r": 5}, "edges": upright}
        out = self.export([BASE, pulled, rounded], "bracket.stp")
        want = 48 + (SLOT_MM2 - math.pi * 25) * 20 / 1e3 - 4 * (25 - math.pi * 25 / 4) * 8 / 1e3
        self.assertAlmostEqual(out["volume_cm3"], want, places=6)
        self.assertAlmostEqual(read_step(out["path"])["volume_m3"] * 1e6, want, places=6)

    def test_a_turned_hub_alone_as_step_and_stl(self):
        hub = sketch("s1", FRONT, [HUB], {"kind": "turn", "axis": "v", "angle": 360}, op=None)
        want = 2 * math.pi * (12 * 8 * 12 + 5 * 18 * 8.5)          # mm3
        step = self.export([hub], "hub.step")
        self.assertAlmostEqual(read_step(step["path"])["volume_m3"] * 1e9, want, places=3)
        stl = self.export([hub], "hub.stl")
        n, volume, box = read_stl(stl["path"])
        self.assertEqual(n, stl["triangles"])
        # faceted: inside the true round, within a percent of it
        self.assertLess(volume, want)
        self.assertGreater(volume, 0.99 * want)
        self.assertAlmostEqual(box[5] - box[2], 26, places=3)
        self.assertAlmostEqual(box[3] - box[0], 36, delta=0.05)

    def test_a_box_as_stl_in_millimetres(self):
        out = self.export([BASE], "plate.stl")
        n, volume, box = read_stl(out["path"])
        self.assertGreaterEqual(n, 12)
        self.assertAlmostEqual(volume, 48000, places=1)
        self.assertEqual([round(c, 4) for c in box], [-50, -30, -4, 50, 30, 4])

    def test_nothing_but_answers_on_the_protocol(self):
        """The service as the shell starts it: OpenCASCADE's STEP writer prints its statistics on stdout, which is
        the protocol (seen 3 Dec, in process), so the STEP file is written by a child of its own. Every line the
        service prints, to its exit, is an answer."""
        import json
        import subprocess
        import sys
        target = os.path.join(self.dir, "plate.step")
        requests = [{"jsonrpc": "2.0", "id": 1, "method": "study.new"},
                    {"jsonrpc": "2.0", "id": 2, "method": "part.export", "params": {"steps": [BASE], "path": target}},
                    {"jsonrpc": "2.0", "id": 3, "method": "part.export",
                     "params": {"steps": [BASE], "path": target[:-4] + "stl"}}]
        done = subprocess.run([sys.executable, "-I", "-B", os.path.join(support.SERVICE, "mpservice_main.py")],
                              input=("\n".join(json.dumps(r) for r in requests) + "\n").encode("utf-8"),
                              capture_output=True, timeout=300, cwd=support.TMP)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace")[-2000:])
        lines = [line for line in done.stdout.decode("utf-8").splitlines() if line.strip()]
        out = [json.loads(line) for line in lines]
        self.assertEqual([r.get("id") for r in out], [1, 2, 3])
        self.assertEqual([r["result"]["format"] for r in out[1:]], ["step", "stl"], out)
        self.assertAlmostEqual(read_step(target)["volume_m3"] * 1e6, 48, places=6)

    def test_refusals(self):
        for name, code in (("plate.iges", "bad_export"), (os.path.join("nowhere", "plate.step"), "bad_export")):
            r = self.c.raw("part.export", steps=[BASE], path=os.path.join(self.dir, name))
            self.assertEqual(r["error"]["data"]["code"], code, r)
        r = self.c.raw("part.export", steps=[], path=os.path.join(self.dir, "plate.step"))
        self.assertIn(r["error"]["data"]["code"], ("no_steps", "bad_export"))
        crossing = {"kind": "path", "points": [[-20, -12], [20, 12], [20, -12], [-20, 12]], "closed": True}
        r = self.c.raw("part.export", steps=[BASE, sketch("s2", TOP, [crossing], {"kind": "pull", "length": 5})],
                       path=os.path.join(self.dir, "plate.step"))
        self.assertEqual((r["error"]["data"]["code"], r["error"]["data"]["step"]), ("cad_refused", "s2"))
        self.assertEqual(os.listdir(self.dir), [])


if __name__ == "__main__":
    unittest.main()
