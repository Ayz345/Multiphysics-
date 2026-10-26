"""
Stage 9, M1-F5 (C:/dev/stage9_measurements/m1/m1_2/m1_2f/M1_F5_READING.md and M1_F5_S4_READ.md; Gate's rulings
GATE_M1_F5_WORD_MSG.txt and GATE_M1_F5_FORM_WORD_MSG.txt): the followed fuel against the bodies it rests on. M1-2c grew
a followed body about its fixed centre, so KRUSTY's fuel grew into the MLI discs it rests on face to face (M1-2f's
second smoke: "Fuel and LowerMLI share space"). S4, the sensitivities the free run's feedback is built from, held the
fuel's bottom and moved what rests on its top (S4's builder, m2/model/make_krusty.py as FROZEN_S4 holds it, f9a18e34).
The connection's `follow` now states that rule, and followed_config applies it in ABSOLUTE terms:

    {"Fuel": {"held": "z-", "carries": [...], "stretches": [...]}}

- the followed body: its held face fixed, half_z the handed one;
- carries: translated by the growth of its length (lift = 2 x the growth of half_z), its own dimensions unchanged;
- stretches: the held side fixed, the far face moved by lift;
- every other body keeps its absolute place, a child's pos rewritten in its mother's frame so that it does.

- K1: the free run's geometry, followed by half_z + d (d = 1e-7 and 0.075 cm), builds with no "share space".
- K2: every body's absolute z-extent and radii: the fuel's bottom held and its top up by 2d, the carried moved by 2d, the
  stretched tops up by 2d with their bottoms held, every other body unchanged - each to 1e-12 cm, the rounding of the
  frames' arithmetic (cm through absolute_centre's metres), far inside bodies()' 1e-9 cm.
- K3 (a pin): the list form ["Fuel"] holds the centre (M1-2c's own rule).
- K4: refused by name - a carried or stretched name not in the geometry; held neither z- nor z+; a stretched body that
  is not a tube or box.
- K4b: the same maps refused at the user's door, g4compile.compile_study, each by name in the plan's problems; the
  rule itself compiles with no follow problem (stage 9, M1-F6: the refusal a user meets is the compile's).
- K5 (a pin): at d = 0 the rule moves nothing.
- K6: like for like, proved (Gate's ruling): S4's frozen builder, run by its own entry point in the engines venv into a
  scratch folder, at d = 0 makes the free run's placed geometry exactly (a pin), and at d = 0.075 cm its every body's
  z-extent equals the rule's within S4's own 1e-6 cm rounding of the handed dimensions (its line 183). Skipped, said,
  where the frozen builder or the engines venv is not on this machine.

    python tests/test_openmc_followed_stack.py
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import g4compile  # noqa: E402
import g4follow  # noqa: E402
import g4openmc_app  # noqa: E402
import g4placement  # noqa: E402
import g4study  # noqa: E402

STUDY = ROOT / "examples/engines/krusty_free_run_study.json"
GEOMETRY = json.loads(STUDY.read_text(encoding="utf-8"))["model"]["geometry"]
CARRIES = ["UpperMLI", "UpperReflector", "Plug1", "Plug2", "Plug3"]
STRETCHES = ["RadialMLI"] + [f"HeatPipe{i}" for i in range(8)] + [f"Vapour{i}" for i in range(8)]
RULE = {"Fuel": {"held": "z-", "carries": CARRIES, "stretches": STRETCHES}}
TOL = 1e-12                                                     # cm
BUILDER = Path("C:/dev/stage8_measurements/m2/s4mend/make_krusty.py")
BUILDER_SHA = "f9a18e34ee4367d4862a5161bf6cf1e8555f6129b7c57945f1a415cb6f271350"
ENGINES = ROOT / ".venv-engines" / "Scripts" / "python.exe"
UNIT = {"mm": 0.1, "cm": 1.0, "m": 100.0}


def handed(d):
    return {"followed_dimensions": {"Fuel": {"rmax": 5.5, "rmin": 2.0, "half_z": 12.5 + d}}}


def extents(config):
    """{body: (z_lo, z_hi, rmax, rmin)} in cm, absolute."""
    volumes = list(g4placement.volumes(config))
    by = {v["name"]: v for v in volumes}
    out = {}
    for v in volumes:
        s = UNIT[v.get("unit", "cm")]
        z = 100.0 * g4placement.absolute_centre(v, by)[2]
        p = v.get("params") or {}
        h = (float(p["half_z"]) if "half_z" in p else float(p.get("rmax", 0.0))) * s
        out[v["name"]] = (z - h, z + h, float(p.get("rmax", p.get("half_x", 0.0))) * s, float(p.get("rmin", 0.0)) * s)
    return out


def followed(d, follow=None):
    return g4follow.followed_config(GEOMETRY, handed(d), RULE if follow is None else follow)[0]


class TheFollowedStackBuilds(unittest.TestCase):

    def test_k1_it_builds_with_no_share_space(self):
        for d in (1e-7, 0.075):
            with self.subTest(d=d):
                g4openmc_app.bodies(followed(d))                 # refuses an overlap by name

    def test_k2_every_body_where_s4s_rule_puts_it(self):
        placed = extents(GEOMETRY)
        for d in (1e-7, 0.075):
            now = extents(followed(d))
            for name, (lo, hi, rmax, rmin) in placed.items():
                with self.subTest(d=d, body=name):
                    if name == "Fuel":
                        want = (lo, lo + 2 * (12.5 + d), 5.5, 2.0)
                    elif name in CARRIES:
                        want = (lo + 2 * d, hi + 2 * d, rmax, rmin)
                    elif name in STRETCHES:
                        want = (lo, hi + 2 * d, rmax, rmin)
                    else:
                        want = (lo, hi, rmax, rmin)
                    got = now[name]
                    self.assertTrue(all(abs(g - w) <= TOL for g, w in zip(got, want)), f"{got} against {want}")


class WhatStaysAsItWas(unittest.TestCase):

    def test_k3_the_list_form_holds_the_centre(self):
        out = extents(followed(0.075, ["Fuel"]))
        self.assertEqual(out["Fuel"], (-12.575, 12.575, 5.5, 2.0))

    def test_k5_no_growth_moves_nothing(self):
        self.assertEqual(extents(followed(0.0)), extents(GEOMETRY))


class WhatIsNotARuleIsRefused(unittest.TestCase):

    def refused(self, rule, geometry=None, word=None):
        with self.assertRaises(Exception) as caught:
            g4follow.followed_config(geometry or GEOMETRY, handed(0.075), rule)
        if word:
            self.assertIn(word, str(caught.exception))

    def test_k4_refused_by_name(self):
        self.refused({"Fuel": {"held": "z-", "carries": ["NoSuchBody"]}}, word="NoSuchBody")
        self.refused({"Fuel": {"held": "z-", "stretches": ["NoSuchBody"]}}, word="NoSuchBody")
        self.refused({"Fuel": {"held": "x+", "carries": CARRIES}}, word="held")
        ball = copy.deepcopy(GEOMETRY)
        ball["volumes"].append({"name": "Ball", "shape": "sphere", "unit": "cm", "mother": "World",
                                "params": {"rmin": 0.0, "rmax": 1.0}, "pos": {"x": 0.0, "y": 0.0, "z": 60.0},
                                "pos_unit": "cm"})
        self.refused({"Fuel": {"held": "z-", "stretches": ["Ball"]}}, geometry=ball, word="Ball")


def compiled_with(follow):
    """The plan of the free run's study with a live OpenMC per_step use whose connection states `follow`."""
    folder = Path(tempfile.mkdtemp(prefix="test_openmc_followed_stack_compile_"))
    connection = json.loads((ROOT / "examples/engines/krusty.json").read_text(encoding="utf-8"))
    connection.update({"follow": follow, "where": ["Fuel"]})
    path = folder / "openmc_followed.json"
    path.write_text(json.dumps(connection, indent=1), encoding="utf-8")
    study = g4study.Study.load(str(STUDY))
    use = g4study.EngineUse("openmc", usage="per_step", produces=["heat_source"],
                            params={"config": str(path), "every": 12, "where": ["Fuel"]})
    use.pinned = True
    study.engine_uses.append(use)
    return g4compile.compile_study(study, study.spec())


class TheUsersDoorRefusesTheSame(unittest.TestCase):

    def test_k4b_refused_by_name_at_the_compile(self):
        for rule, word in (({"Fuel": {"held": "z-", "carries": ["NoSuchBody"]}}, "NoSuchBody"),
                           ({"Fuel": {"held": "z-", "stretches": ["NoSuchBody"]}}, "NoSuchBody"),
                           ({"Fuel": {"held": "x+", "carries": CARRIES}}, "held")):
            with self.subTest(rule=rule):
                said = [p for p in compiled_with(rule).problems if "follow" in p and word in p]
                self.assertEqual(len(said), 1, compiled_with(rule).problems)

    def test_k4b_the_rule_itself_compiles_with_no_follow_problem(self):
        self.assertEqual([p for p in compiled_with(RULE).problems if "follow" in p], [])


def builder_here():
    return (BUILDER.is_file() and ENGINES.exists()
            and hashlib.sha256(BUILDER.read_bytes()).hexdigest() == BUILDER_SHA)


@unittest.skipUnless(builder_here(), f"S4's frozen builder ({BUILDER}, {BUILDER_SHA[:8]}) or {ENGINES} is not here")
class LikeForLikeWithS4(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="test_openmc_followed_stack_"))
        dims = cls.folder / "dims.json"
        dims.write_text(json.dumps({"followed_cm": {"rmin": 2.0, "rmax": 5.5, "half_z": 12.575}}), encoding="utf-8")
        cls.made = {}
        for label, extra in (("d0", []), ("d075", ["--fuel-dims", str(dims)])):
            out = cls.folder / label
            done = subprocess.run([str(ENGINES), "-I", str(BUILDER), "--out", str(out)] + extra, capture_output=True,
                                  text=True, timeout=300)
            if done.returncode:
                raise AssertionError(done.stderr[-1500:])
            cls.made[label] = extents(json.loads((out / "krusty_volumes.json").read_text(encoding="utf-8")))

    def test_k6_at_no_growth_the_study_is_s4s_model(self):
        self.assertEqual(self.made["d0"], extents(GEOMETRY))

    def test_k6_at_0075_the_rule_is_s4s_within_its_rounding(self):
        rule, s4 = extents(followed(0.075)), self.made["d075"]
        self.assertEqual(set(rule), set(s4))
        worst = max(abs(a - b) for name in rule for a, b in zip(rule[name], s4[name]))
        self.assertLessEqual(worst, 1e-6, f"the largest difference {worst!r} cm")


if __name__ == "__main__":
    print("THE FOLLOWED FUEL GROWS AS S4 BUILT IT: ITS BOTTOM HELD, WHAT RESTS ON ITS TOP CARRIED OR STRETCHED")
    unittest.main(verbosity=1)
