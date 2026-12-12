"""
Stage 10, piece 5: plasticity and failure in the OpenCourant writer (S10B_PLAN_9 and its ERRATUM_1).
No solver: the cards' bytes against the build's own keyword definitions (hm_cfg_files/config/CFG, read as
data), the switches, the refusals, and the decks pieces 2 to 4 write left byte for byte as they were.

Reds in order: 1 the writer writes no plastic law; 2 LAW131's card in a 2612 deck (radioss2612/MAT/
matl131_elasto_plastic.cfg l.104-114, matl131_elasto_plastic_support.cfg l.610-615, l.672-675, l.759-766, l.822-827,
l.830-835, l.852-857); 3 LAW128's card whole in a 2026 deck (radioss2026/MAT/Law128_hill_visc_plast.cfg l.222-244);
4 /FAIL/COCKCROFT (radioss2025/FAIL/fail_cockcroft.cfg l.53-55); 5 the switches; 6 a deck without LAW131 is the
bytes c952fcc's writer gave; 7 the brick test's constant-rate velocity table, its /IMPVEL
(radioss120/LOADS/impvel.cfg l.222-242) and /TH/BRIC (radioss2025/OUTPUTBLOCK/th_bric.cfg l.270-278); 8 piece 5's
plate (S10B_PLAN_11): a pressure on listed brick faces as /SURF/SEG/1 (radioss110/SETS/surf.cfg l.26-33,
l.147-151) under /PLOAD/1, and /ANIM/MASS (the engine's anim_dcod_key_0.F l.3025-3026 at cb760c2); then the planted
refusals.

    python tests/test_opencourant_failure.py
"""
import hashlib
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (str(ROOT), str(ROOT / "tests")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import g4native  # noqa: E402
from check_opencourant_failure import (brick_model, isolid_option, material, nonlocal_misses,  # noqa: E402
                                       nonlocal_option, variant_tag, RHO, E, NU)


def f20(value):
    """A 20-wide field as the CFG's %20lg reads it, by the writer's stated rule: 17 significant digits, or 13 in
    exponent form where those do not fit in 20 (g4native._oc_number)."""
    text = format(float(value), ".17g")
    return (text if len(text) <= 20 else format(float(value), ".12e")).rjust(20)


def deck(**changes):
    model = brick_model()
    model.update(changes)
    return g4native.opencourant_deck(model)


def card(lines, head, count):
    k = lines.index(head)
    return lines[k:k + count]


def elastic_brick():
    """The brick as pieces 2 to 4 could write it: elastic, no failure, no velocity, a node history."""
    model = brick_model()
    del model["velocities"]
    # the times the pin below was made with by c952fcc's writer (dafe89d's brick; a later change moved the brick's END)
    model["times"] = {"end": 0.009, "history_every": 1e-5, "fields_every": 0.009 / 10}
    model["material"] = {"law": "elastic", "density": RHO, "E": E, "nu": NU}
    model["history"] = {"sets": ["top"], "vars": ["DZ"]}
    model["switches"] = dict(model["switches"], failure=False, plasticity=False)
    return model


LAW128 = {"law": "hill_voce", "density": RHO, "E": E, "nu": NU, "SIGY": 115e6, "QR1": 97.5e6, "CR1": 24.9,
          "QR2": 240.9e6, "CR2": 2.0, "EPSP0": 5e-4, "CP": 0.0,
          "failure": {"kind": "cockcroft", "C0": 199e6, "ALPHA": 1.0, "FAILIP": 1}}


class Failure(unittest.TestCase):

    def test_1_the_writer_writes_a_plastic_law(self):
        name, starter, engines = deck()
        self.assertIn("/MAT/LAW131/1", starter.split("\n"))

    def test_2_law131_card_in_a_2612_deck(self):
        lines = deck()[1].split("\n")
        self.assertEqual(lines[4], "      2612")          # /BEGIN's version line
        self.assertEqual(card(lines, "/MAT/LAW131/1", 17), [
            "/MAT/LAW131/1", "elasto_plastic", f20(2700.0),
            "ELAS_ISOTROPIC      ", f20(70e9) + f20(0.3),
            "CRIT_VONMISES       ",
            "HARD_VOCE           ", f20(115e6) + f20(97.5e6) + f20(24.9) + f20(240.9e6) + f20(2.0), "",
            "SRATE_NLINEAR       ", f20(0.001) + f20(5e-4),
            "THERM_JOHNSONCOOK   ", f20(293.0) + f20(923.0) + f20(1.0),
            "HEAT_TAYLOR         ", f20(293.0) + f20(0.9) + f20(910.0),
            "/FAIL/COCKCROFT/1", f20(199e6) + f20(1.0) + "1".rjust(10)])
        for line in card(lines, "/MAT/LAW131/1", 15)[3:]:
            self.assertLessEqual(len(line), 100)

    def test_3_law128_card_whole_in_a_2026_deck(self):
        lines = deck(material=LAW128)[1].split("\n")
        self.assertEqual(lines[4], "      2026")
        self.assertEqual(card(lines, "/MAT/LAW128/1", 13), [
            "/MAT/LAW128/1", "hill_voce", f20(2700.0),
            f20(70e9) + f20(0.3) + f20(115e6),          # E, NU, SIGY; CHARD blank (l.224-225)
            "",                                          # tab_ID, Fscale, Xscale blank (l.227-228)
            f20(97.5e6) + f20(24.9) + f20(240.9e6) + f20(2.0),
            "",                                          # QX1 to CX2 blank (l.232-233)
            f20(5e-4) + f20(0.0),           # EPSP0, CP (l.235-236)
            "",                                          # R00, R45, R90 blank (l.238-239): the Hill F to N are taken
            f20(0.5) * 3, f20(1.5) * 3,                  # F, G, H; L, M, N: von Mises for bricks
            "/FAIL/COCKCROFT/1", f20(199e6) + f20(1.0) + "1".rjust(10)])

    def test_4_cockcroft_card(self):
        lines = deck()[1].split("\n")
        k = lines.index("/FAIL/COCKCROFT/1")
        self.assertEqual(lines[k + 1][:20], f20(199e6))        # C0, %20lg
        self.assertEqual(lines[k + 1][20:40], f20(1.0))        # ALPHA, %20lg
        self.assertEqual(lines[k + 1][40:], "         1")      # FAILIP, %10d
        self.assertEqual(lines.count("/FAIL/COCKCROFT/1"), 1)

    def test_5_switches(self):
        self.assertEqual(g4native.OPENCOURANT_NO_CARD, ("erosion",))
        model = brick_model()
        with self.assertRaisesRegex(ValueError, "plasticity switch is on exactly"):
            g4native.opencourant_deck(dict(model, switches=dict(model["switches"], plasticity=False)))
        with self.assertRaisesRegex(ValueError, "failure switch is on exactly"):
            g4native.opencourant_deck(dict(model, switches=dict(model["switches"], failure=False)))
        with self.assertRaisesRegex(ValueError, "switch 'erosion' is on, and this bridge writes no card"):
            g4native.opencourant_deck(dict(model, switches=dict(model["switches"], erosion=True)))
        plain = dict(model, material={k: v for k, v in material().items() if k != "failure"},
                     switches=dict(model["switches"], failure=False))
        self.assertNotIn("/FAIL/COCKCROFT/1", g4native.opencourant_deck(plain)[1])

    def test_6_a_deck_without_law131_is_the_bytes_c952fcc_gave(self):
        # sha256 of the starter and of the engine file by c952fcc's writer on this model (10 Dec, before the change)
        _name, starter, engines = g4native.opencourant_deck(elastic_brick())
        self.assertEqual(len(engines), 1)
        self.assertEqual(hashlib.sha256(starter.encode()).hexdigest(),
                         "672bab8a82d3559fbcc551426d3ed147c9f4a912f5f3e827647a7d0289b56785")
        self.assertEqual(hashlib.sha256(engines[0].encode()).hexdigest(),
                         "471fc001c887769272766706c7fd557329cbee3e7f7e3f959cfb40a5c9e71413")

    def test_7_the_brick_tests_velocity_and_history_cards(self):
        lines = deck()[1].split("\n")
        # v(t) = RATE H exp(RATE t), 681 samples every 1e-5 s from 0 to END 6.8e-3 s
        table = card(lines, "/FUNCT/401", 2 + 681)
        self.assertEqual(table[:2], ["/FUNCT/401", "velocity table 1"])
        self.assertTrue(all(len(line) == 40 for line in table[2:]))
        for k, line in enumerate(table[2:]):
            t, v = float(line[:20]), float(line[20:40])
            self.assertLess(abs(t - k * 1e-5), 1e-15)
            self.assertLess(abs(v - 0.05 * math.exp(100 * k * 1e-5)) / v, 1e-14)
        self.assertEqual(lines[lines.index("/FUNCT/401") + 2 + 681], "/IMPVEL/1")
        self.assertEqual(card(lines, "/IMPVEL/1", 4), [
            "/IMPVEL/1", "velocity top",
            "       401" + "         Z" + " " * 10 + "         0" + "       101",   # top is node set 101 (sorted)
            f20(1.0) + f20(1.0)])
        self.assertEqual(card(lines, "/TH/BRIC/4", 5), [
            "/TH/BRIC/4", "bricks", "OFF       SX        SY        SZ        SXY       SYZ       SXZ       PLAS      "
            "TEMP      PLSR      ", "         1", "/END"])

    def test_8_a_load_on_faces_and_the_anim_mass(self):
        model = brick_model()
        model["load"] = {"kind": "pressure", "faces": [[1, 2, 4, 3]], "table": [[0.0, 1e5], [1.0, 1e5]]}
        model["times"] = dict(model["times"], anim_mass=True)
        _name, starter, engines = g4native.opencourant_deck(model)
        lines = starter.split("\n")
        self.assertEqual(card(lines, "/SURF/SEG/1", 4), [
            "/SURF/SEG/1", "loaded faces", "         1         1         2         4         3", "/FUNCT/1"])
        self.assertNotIn("/SURF/PART/1", lines)
        self.assertEqual(card(lines, "/PLOAD/1", 3)[2][:20], "         1         1")
        engine = engines[0].split("\n")
        self.assertEqual(engine[engine.index("/ANIM/VECT/DISP") + 1], "/ANIM/MASS")
        self.assertNotIn("/ANIM/MASS", deck()[2][0].split("\n"))
        planted = [
            ("not a face of one of the model's bricks", [[1, 2, 8, 7]]),
            ("not a face of one of the model's bricks in its cyclic order", [[1, 4, 2, 3]]),
            ("names node 99", [[1, 2, 4, 99]]),
            ("4 distinct nodes", [[1, 2, 4]]),
            ("at least one face", []),
        ]
        for taken in ([[3, 4, 2, 1]], [[2, 4, 3, 1]], [[4, 3, 1, 2]]):
            with self.subTest(taken=taken):
                g4native.opencourant_deck(dict(model, load=dict(model["load"], faces=taken)))
        for words, faces in planted:
            with self.subTest(words=words):
                with self.assertRaisesRegex(ValueError, words):
                    g4native.opencourant_deck(dict(model, load=dict(model["load"], faces=faces)))
        with self.assertRaisesRegex(ValueError, "on a part or on faces, not both"):
            g4native.opencourant_deck(dict(model, load=dict(model["load"], on="brick")))
        with self.assertRaisesRegex(ValueError, "anim_mass is true or false"):
            g4native.opencourant_deck(dict(model, times=dict(model["times"], anim_mass="yes")))

    def test_negatives(self):
        model = brick_model()
        law = material()
        planted = [
            ("a third Voce term", dict(law, voce=law["voce"] + [1e6, 1.0])),
            ("C0 is positive", dict(law, failure=dict(law["failure"], C0=-199e6))),
            ("FAILIP", dict(law, failure=dict(law["failure"], FAILIP=0))),
            ("ALPHA", dict(law, failure=dict(law["failure"], ALPHA=0.0))),
            ("thermal and heating are given together", {k: v for k, v in law.items() if k != "heating"}),
            ("eta", dict(law, heating=dict(law["heating"], eta=1.5))),
            ("Tmelt is above Tref", dict(law, thermal=dict(law["thermal"], Tmelt=200.0))),
            ("keys with no card", dict(law, Q3=1e6)),
            ("elastic law", dict(law, law="plastic")),
        ]
        for words, bad in planted:
            with self.subTest(words=words):
                with self.assertRaisesRegex(ValueError, words):
                    g4native.opencourant_deck(dict(model, material=bad))
        elastic = elastic_brick()
        with self.assertRaisesRegex(ValueError, "a failure needs a plastic law"):
            g4native.opencourant_deck(dict(elastic, material=dict(elastic["material"], failure=law["failure"]),
                                           switches=dict(elastic["switches"], failure=True)))
        with self.assertRaisesRegex(ValueError, "history names brick 9"):
            g4native.opencourant_deck(dict(model, history={"bricks": [9], "brick_vars": ["SZ"]}))
        with self.assertRaisesRegex(ValueError, "an imposed velocity is"):
            g4native.opencourant_deck(dict(model, velocities=[dict(model["velocities"][0], dir="w")]))
        with self.assertRaisesRegex(ValueError, "starts at t = 0"):
            g4native.opencourant_deck(dict(model, velocities=[dict(model["velocities"][0],
                                                                    table=[[1e-5, 0.0], [1e-4, 0.05]])]))

    def test_9_the_brick_formulation_option(self):
        # S10B_PLAN_12's method E: Isolid 24 by default, 1 or 18 by --isolid, Ismstr written 0 at each
        for isolid in (24, 1, 18):
            with self.subTest(isolid=isolid):
                lines = g4native.opencourant_deck(brick_model(isolid))[1].split("\n")
                self.assertEqual(card(lines, "/PROP/SOLID/1", 3)[2], str(isolid).rjust(10) + "0".rjust(10))
        self.assertEqual(brick_model(), brick_model(24))
        self.assertEqual(isolid_option(["0.5"]), (24, ["0.5"]))
        self.assertEqual(isolid_option(["0.5", "--isolid", "18", "x"]), (18, ["0.5", "x"]))
        self.assertEqual(isolid_option(["--isolid", "1"]), (1, []))
        for bad in (["--isolid"], ["--isolid", "14"], ["--isolid", "24 "], ["--isolid", "1", "--isolid", "1"],
                    ["--isolid=18"], ["0.5", "--isolid=1"], ["--isolid18"], ["--isolids", "18"]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "--isolid takes one of 24, 1, 18, once"):
                    isolid_option(bad)

    def test_10_the_nonlocal_option(self):
        # S10B_PLAN_12's method C: /NONLOCAL/MAT/1 after the material's cards, LENGTH blank and LE_MAX in metres
        # (radioss2022/MAT/mat_NONLOCAL.cfg l.48-50); none by default; LAW131 only
        lines = g4native.opencourant_deck(brick_model(le_max=0.0015))[1].split("\n")
        self.assertEqual(lines[4], "      2612")
        self.assertEqual(card(lines, "/FAIL/COCKCROFT/1", 4), [
            "/FAIL/COCKCROFT/1", f20(199e6) + f20(1.0) + "1".rjust(10), "/NONLOCAL/MAT/1", " " * 20 + f20(0.0015)])
        self.assertEqual(lines.count("/NONLOCAL/MAT/1"), 1)
        self.assertEqual(brick_model(), brick_model(24, None))
        self.assertNotIn("nonlocal", material())
        self.assertNotIn("/NONLOCAL", g4native.opencourant_deck(brick_model())[1])
        self.assertEqual(brick_model(18, 0.0015)["parts"][0]["property"], {"Isolid": 18, "Ismstr": 0})
        law = material(0.0015)
        model = brick_model()
        for words, bad in (("'elasto_plastic' \\(LAW131\\) only", {**LAW128, "nonlocal": law["nonlocal"]}),
                           ("material nonlocal is", {**law, "nonlocal": {"LE_MAX": 0.0015, "LENGTH": 0.001}}),
                           ("material nonlocal is", {**law, "nonlocal": 0.0015}),
                           ("expected a positive", {**law, "nonlocal": {"LE_MAX": 0.0}})):
            with self.subTest(words=words, bad=bad["nonlocal"]):
                with self.assertRaisesRegex(ValueError, words):
                    g4native.opencourant_deck(dict(model, material=bad))
        self.assertEqual(nonlocal_option(["0.5"]), (None, ["0.5"]))
        self.assertEqual(nonlocal_option(["0.75", "--nonlocal", "1.5", "x"]), (0.0015, ["0.75", "x"]))
        self.assertEqual(isolid_option(nonlocal_option(["--isolid", "18", "--nonlocal", "1.5"])[1]), (18, []))
        for bad in (["--nonlocal"], ["--nonlocal", "0.5"], ["--nonlocal", "1.50"], ["--nonlocal", "1.5", "--nonlocal",
                    "1.5"], ["--nonlocal=1.5"], ["0.75", "--nonlocal1.5"], ["--nonlocals", "1.5"]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "--nonlocal takes LE_MAX in mm, one of 1.5, once"):
                    nonlocal_option(bad)
        self.assertEqual([variant_tag(*v) for v in ((24, None), (1, None), (24, 0.0015), (18, 0.0015))],
                         ["", "isolid1_", "nonlocal1.5mm_", "isolid18_nonlocal1.5mm_"])
        # the starter's echo as hm_read_nonlocal.F l.184-190 prints it
        echo = ["         NON-LOCAL REGULARIZATION  ", "         ------------------------  ",
                "     MATERIAL NUMBER . . . . . . . . . . . . . . . =         1",
                "     MATERIAL LAW  . . . . . . . . . . . . . . . . =       131",
                "     NON-LOCAL INTERNAL LENGTH . . . . . . . . . . ="
                + format(3 * 0.0015 / math.sqrt(math.pi), ".12E").rjust(20),
                "     MAXIMAL ELEMENT LENGTH TARGET . . . . . . . . =" + format(0.0015, ".12E").rjust(20)]
        self.assertEqual(nonlocal_misses(echo, 0.0015), [])
        self.assertEqual(len(nonlocal_misses(echo, 0.001)), 1)
        self.assertEqual(len(nonlocal_misses(echo[2:], 0.0015)), 1)
        self.assertEqual(len(nonlocal_misses(echo + echo, 0.0015)), 2)
        self.assertEqual(len(nonlocal_misses([], 0.0015)), 2)


if __name__ == "__main__":
    print("PLASTICITY AND FAILURE ARE WRITTEN AS THE BUILD READS THEM, AND THE OLD DECKS DO NOT MOVE")
    unittest.main(verbosity=1)
