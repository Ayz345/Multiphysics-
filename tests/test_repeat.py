"""A body described once and placed by a rule (roadmap stage 6b, milestone 3c).

    python tests/test_repeat.py

The `repeat` rule - grid, ring, list - and what it places: instances with
their own names (`Tube#1` ..), looked up and never parsed, placed by the one
reading of where a body is (`g4cad.placement`, the body's own turn first,
then the rule's) and within a ceiling per study. Gate's answer to the M3c plan
is in these tests clause by clause: the ring written down (C13), one rule for
a name a study states (C11), the editors handed what somebody wrote (C12),
instances that touch each other (C14) or touch along a line (case b), one mesh
moved to every place (C5, C16), and every reader that cannot place a repeat
refusing it by the rule's name (C3). Reviewer's review 7 (A1-A3) too.
The solver runs - the tube bank against nine closed forms, three tubes in a
plate under both backends - are `tests/check_tube_bank.py`.
"""
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g4placement


def one(**rule):
    return {"volumes": [{"name": "Tube", "shape": "cad", "pos_unit": "cm",
                         "pos": {"x": 1.0, "y": 2.0, "z": 0.0},
                         "repeat": rule}]}


class ABodyWrittenOnceIsUntouched(unittest.TestCase):

    def test_a_geometry_with_no_rule_is_the_very_list_written(self):
        config = {"volumes": [{"name": "A"}, {"name": "B"}]}
        self.assertIs(g4placement.volumes(config), config["volumes"])

    def test_a_body_beside_a_repeated_one_is_the_very_entry_written(self):
        config = one(kind="grid", counts=[2, 1, 1], pitch=[3.0, 0.0, 0.0])
        plate = {"name": "Plate"}
        config["volumes"].append(plate)
        placed = g4placement.volumes(config)
        self.assertEqual([v["name"] for v in placed],
                         ["Tube#1", "Tube#2", "Plate"])
        self.assertIs(placed[-1], plate)

    def test_the_description_itself_is_not_placed(self):
        placed = g4placement.volumes(one(kind="grid", counts=[2, 1, 1],
                                         pitch=[3.0, 0.0, 0.0]))
        self.assertNotIn("Tube", [v["name"] for v in placed])
        self.assertTrue(all("repeat" not in v for v in placed))

    def test_the_written_list_still_reads_as_written(self):
        config = one(kind="grid", counts=[3, 3, 1], pitch=[3.0, 3.0, 0.0])
        written = g4placement.described(config)
        self.assertIs(written, config["volumes"])
        self.assertEqual([v["name"] for v in written], ["Tube"])
        self.assertIn("repeat", written[0])


class AGridGrowsFromTheBodyWritten(unittest.TestCase):

    def test_the_first_instance_stands_where_the_description_does(self):
        placed = g4placement.volumes(one(kind="grid", counts=[3, 3, 1],
                                         pitch=[3.0, 3.0, 0.0]))
        self.assertEqual(len(placed), 9)
        self.assertEqual(placed[0]["pos"], {"x": 1.0, "y": 2.0, "z": 0.0})

    def test_it_is_numbered_x_fastest_then_y_then_z(self):
        placed = g4placement.volumes(one(kind="grid", counts=[2, 2, 1],
                                         pitch=[10.0, 100.0, 0.0]))
        self.assertEqual([(v["name"], v["pos"]["x"], v["pos"]["y"])
                          for v in placed],
                         [("Tube#1", 1.0, 2.0), ("Tube#2", 11.0, 2.0),
                          ("Tube#3", 1.0, 102.0), ("Tube#4", 11.0, 102.0)])

    def test_the_file_does_not_grow_with_the_count(self):
        import json
        small = json.dumps(one(kind="grid", counts=[3, 3, 1],
                               pitch=[3.0, 3.0, 0.0]))
        large = json.dumps(one(kind="grid", counts=[7, 7, 1],
                               pitch=[3.0, 3.0, 0.0]))
        self.assertEqual(len(small), len(large))
        self.assertEqual(len(g4placement.volumes(json.loads(large))), 49)

    def test_an_offset_is_in_the_bodys_own_pos_unit(self):
        config = one(kind="grid", counts=[2, 1, 1], pitch=[5.0, 0.0, 0.0])
        config["volumes"][0]["pos_unit"] = "mm"
        placed = g4placement.volumes(config)
        by_name = {v["name"]: v for v in placed}
        self.assertEqual(g4placement.absolute_centre(placed[1], by_name)[0],
                         (1.0 + 5.0) * 1e-3)


class ARingGoesRoundAnAxis(unittest.TestCase):

    def test_four_bodies_land_at_the_four_quarters(self):
        config = one(kind="ring", count=4, radius=10.0, axis="z")
        config["volumes"][0]["pos"] = {"x": 0.0, "y": 0.0, "z": 0.0}
        placed = g4placement.volumes(config)
        got = [(round(v["pos"]["x"], 9), round(v["pos"]["y"], 9))
               for v in placed]
        self.assertEqual(got, [(10.0, 0.0), (0.0, 10.0),
                               (-10.0, 0.0), (-0.0, -10.0)])

    def test_facing_outward_turns_each_body_with_the_ring(self):
        config = one(kind="ring", count=4, radius=10.0, axis="z",
                     face_outward=True)
        placed = g4placement.volumes(config)
        self.assertEqual([v["instance_turn"]["angle"] for v in placed],
                         [0.0, 90.0, 180.0, 270.0])
        self.assertEqual(placed[1]["instance_turn"]["axis"], [0.0, 0.0, 1.0])

    def test_a_ring_that_does_not_face_outward_carries_no_turn(self):
        placed = g4placement.volumes(one(kind="ring", count=3, radius=1.0,
                                         axis="z"))
        self.assertTrue(all("instance_turn" not in v for v in placed))
        self.assertFalse(any(g4placement.turned(v) for v in placed))

    def test_a_turned_instance_reads_as_turned(self):
        placed = g4placement.volumes(one(kind="ring", count=4, radius=1.0,
                                         axis="z", face_outward=True))
        self.assertFalse(g4placement.turned(placed[0]))   # a stated 0 angle
        self.assertTrue(g4placement.turned(placed[1]))

    def test_an_axis_may_be_said_the_way_a_rotation_says_it(self):
        letter = g4placement.volumes(one(kind="ring", count=4, radius=10.0,
                                         axis="z"))
        numbers = g4placement.volumes(one(kind="ring", count=4, radius=10.0,
                                          axis=[0, 0, 1]))
        self.assertEqual([v["pos"] for v in letter], [v["pos"] for v in numbers])

    def test_the_other_way_round_the_axis_goes_the_other_way_round(self):
        placed = g4placement.volumes(one(kind="ring", count=4, radius=10.0,
                                         axis=[0, 0, -1]))
        config = one(kind="ring", count=4, radius=10.0, axis="z")
        forward = g4placement.volumes(config)
        self.assertEqual(round(placed[1]["pos"]["y"], 9),
                         round(2 * 2.0 - forward[1]["pos"]["y"], 9))

    def test_a_ring_about_any_other_axis_is_refused_by_name(self):
        for axis in ([1, 1, 0], [0, 0, 0], "w", None, [1, 2]):
            with self.subTest(axis=axis):
                with self.assertRaises(g4placement.PlacementError) as caught:
                    g4placement.volumes(one(kind="ring", count=3, radius=1.0,
                                            axis=axis))
                self.assertIn("a ring in 6b goes about", str(caught.exception))


class AListSaysEachPlaceItself(unittest.TestCase):

    def test_each_place_is_its_own_body(self):
        placed = g4placement.volumes(one(kind="list", places=[
            {"pos": [0.0, 0.0, 0.0]},
            {"pos": [5.0, 0.0, 0.0], "rotation": {"axis": [0, 0, 1],
                                                  "angle": 45.0}}]))
        self.assertEqual([v["name"] for v in placed], ["Tube#1", "Tube#2"])
        self.assertEqual(placed[1]["pos"]["x"], 6.0)
        self.assertEqual(placed[1]["instance_turn"]["angle"], 45.0)


class TheWayBackIsLookedUpNeverParsed(unittest.TestCase):

    def test_every_instance_names_what_describes_it(self):
        config = one(kind="grid", counts=[2, 2, 1], pitch=[3.0, 3.0, 0.0])
        table = g4placement.instance_table(config)
        self.assertEqual(sorted(table), ["Tube#1", "Tube#2", "Tube#3", "Tube#4"])
        description, number = table["Tube#3"]
        self.assertIs(description, config["volumes"][0])
        self.assertEqual(number, 3)

    def test_a_body_written_once_is_not_in_the_table(self):
        self.assertEqual(g4placement.instance_table({"volumes": [{"name": "A"}]}),
                         {})

    def test_a_stated_name_may_not_hold_the_mark(self):
        config = one(kind="grid", counts=[2, 1, 1], pitch=[1.0, 0.0, 0.0])
        config["volumes"][0]["name"] = "Tube#2"
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes(config)
        self.assertIn("may not hold", str(caught.exception))

    def test_the_mark_is_neither_the_signal_nor_the_body_separator(self):
        self.assertNotIn(g4placement.MARK, ".@")


class ARuleNobodyCanReadIsRefusedByName(unittest.TestCase):

    def refusal(self, **rule):
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes(one(**rule))
        return str(caught.exception)

    def test_a_kind_nobody_places(self):
        self.assertIn("one of grid, list, ring", self.refusal(kind="spiral"))

    def test_counts_that_are_not_three_whole_numbers(self):
        for counts in ([3, 3], [3, 3, 0], [3, 3, 1.5], "3x3", None):
            with self.subTest(counts=counts):
                self.assertIn("three whole numbers",
                              self.refusal(kind="grid", counts=counts,
                                           pitch=[1.0, 1.0, 1.0]))

    def test_a_pitch_that_is_not_three_numbers(self):
        self.assertIn("three numbers",
                      self.refusal(kind="grid", counts=[2, 1, 1], pitch=[1.0]))

    def test_a_count_that_is_not_a_whole_number_of_bodies(self):
        for count in (0, -1, 2.5, True, None):
            with self.subTest(count=count):
                self.assertIn("a whole number of bodies",
                              self.refusal(kind="ring", count=count, radius=1.0))

    def test_a_repeat_that_is_not_a_rule(self):
        config = {"volumes": [{"name": "Tube", "repeat": 9}]}
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes(config)
        self.assertIn("a repeat is a rule", str(caught.exception))

    def test_more_bodies_than_a_study_may_place(self):
        said = self.refusal(kind="grid", counts=[5, 5, 5], pitch=[1.0, 1.0, 1.0])
        self.assertIn("places 125 bodies", said)
        self.assertIn("Tube 125", said)
        self.assertIn(str(g4placement.MOST), said)

    def test_the_ceiling_is_the_measured_one_and_says_its_measurement(self):
        # Gate's Q4: set from the tube bank against study 28's own run, and
        # the two measurements are in the refusal's reason
        self.assertEqual(g4placement.MOST, 49)
        said = self.refusal(kind="grid", counts=[8, 8, 1], pitch=[1.0, 1.0, 0.0])
        self.assertIn("places 64 bodies", said)
        self.assertIn("49 of them ran in 84 s", said)
        self.assertIn("study 28, ran in 100 s", said)
        self.assertIn("100 took 328 s", said)

    def test_the_most_it_may_place_is_placed(self):
        placed = g4placement.volumes(one(kind="grid", counts=[7, 7, 1],
                                         pitch=[1.0, 1.0, 0.0]))
        self.assertEqual(len(placed), g4placement.MOST)

    def test_the_count_is_the_studys_not_one_rules(self):
        # two rules under the ceiling on their own, over it together
        config = one(kind="grid", counts=[5, 5, 1], pitch=[1.0, 1.0, 0.0])
        second = dict(config["volumes"][0])
        second["name"] = "Rod"
        config["volumes"].append(second)
        self.assertEqual(len(g4placement.volumes(
            {"volumes": [config["volumes"][0]]})), 25)
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes(config)
        said = str(caught.exception)
        self.assertIn("places 50 bodies", said)
        self.assertIn("Tube 25", said)
        self.assertIn("Rod 25", said)

    def test_a_ring_of_no_radius_is_refused(self):
        for radius in (0, -1.0, None, "10"):
            with self.subTest(radius=radius):
                self.assertIn("a ring of no radius",
                              self.refusal(kind="ring", count=3,
                                           radius=radius).lower())


class AReaderThatCannotRepeatSaysTheRuleNotTheInstances(unittest.TestCase):

    def test_it_names_the_rule_somebody_wrote_once(self):
        written = g4placement.described(
            one(kind="grid", counts=[3, 3, 1], pitch=[3.0, 3.0, 0.0]))
        said = g4placement.refuse_repeated(
            written, "the Geant4 generator", "writes each body once")
        self.assertIn("Tube (grid)", said)
        self.assertNotIn("Tube#1", said)
        self.assertIn("the Geant4 generator writes each body once", said)

    def test_nothing_is_said_where_nobody_repeats(self):
        self.assertEqual(
            g4placement.refuse_repeated([{"name": "A"}], "whoever", "cannot"),
            "")

    def test_a_rule_nobody_can_read_is_still_named(self):
        said = g4placement.refuse_repeated([{"name": "Tube", "repeat": 9}],
                                           "whoever", "cannot")
        self.assertIn("Tube", said)


class ARepeatedBodyIsNobodysMother(unittest.TestCase):
    """Gate's Q2: refused by name in 6b, from both sides."""

    def config(self):
        config = one(kind="grid", counts=[3, 1, 1], pitch=[3.0, 0.0, 0.0])
        config["volumes"].append({"name": "Fin", "mother": "Tube"})
        return config

    def test_a_body_whose_mother_repeats_is_refused_by_name(self):
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes(self.config())
        said = str(caught.exception)
        self.assertIn("Tube is the mother of Fin", said)
        self.assertIn("nobody's mother", said)

    def test_it_says_why_and_what_to_do(self):
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes(self.config())
        said = str(caught.exception)
        self.assertIn("naming rule for their children", said)
        self.assertIn("Take the repeat off", said)

    def test_a_mother_that_does_not_repeat_is_left_alone(self):
        config = self.config()
        config["volumes"][0].pop("repeat")
        self.assertEqual([v["name"] for v in g4placement.volumes(config)],
                         ["Tube", "Fin"])


class TheTwoTurnsCompose(unittest.TestCase):
    """Gate's Q1: the body's own turn first, then the rule's - R_rule @ R_body,
    made where matrices are made and asserted against SciPy's own product."""

    def matrices(self):
        import numpy
        from scipy.spatial.transform import Rotation
        import g4cad
        body = {"name": "Tube", "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
                "rotation": {"axis": [1, 0, 0], "angle": 30.0},
                "instance_turn": {"axis": [0, 0, 1], "angle": 90.0}}
        got, _t = g4cad.placement(body, {})
        own = Rotation.from_rotvec(numpy.array([1.0, 0.0, 0.0])
                                   * numpy.radians(30.0)).as_matrix()
        rule = Rotation.from_rotvec(numpy.array([0.0, 0.0, 1.0])
                                    * numpy.radians(90.0)).as_matrix()
        return numpy, got, rule @ own, own @ rule

    def test_the_rules_turn_is_applied_after_the_bodys_own(self):
        numpy, got, want, _other = self.matrices()
        self.assertTrue(numpy.allclose(got, want))

    def test_the_other_order_would_be_a_different_body(self):
        # the two turns do not commute, so the order is a fact and not a taste
        numpy, got, want, other = self.matrices()
        self.assertFalse(numpy.allclose(want, other))
        self.assertFalse(numpy.allclose(got, other))

    def test_the_composed_matrix_is_still_a_rotation(self):
        numpy, got, _want, _other = self.matrices()
        self.assertAlmostEqual(float(numpy.linalg.det(got)), 1.0, places=12)
        self.assertTrue(numpy.allclose(got @ got.T, numpy.eye(3), atol=1e-12))

    def test_a_rule_turn_nobody_can_read_is_refused_by_name(self):
        import g4cad
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.placement({"name": "Tube",
                             "instance_turn": {"axis": [0, 0, 0],
                                               "angle": 90.0}}, {})
        self.assertIn("turns about nothing", str(caught.exception))

    def test_a_mother_turned_by_its_own_rule_is_refused_like_any_other(self):
        import g4cad
        mother = {"name": "Ring", "instance_turn": {"axis": [0, 0, 1],
                                                    "angle": 45.0}}
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.placement({"name": "Fin", "mother": "Ring"}, {"Ring": mother})
        self.assertIn("its mother Ring is turned", str(caught.exception))


class OneStatedKeyHasOneReading(unittest.TestCase):
    """Reviewer's A1 (review 7). Everything that refuses a turn it cannot
    honour asks g4placement.turned; g4cad.placement makes the matrix. If the
    two disagree, a body sails past the contact finder, the Geant4 generator,
    the OpenMC refusal and the preview, and then fails in the mesher."""

    FORMS = [
        None,
        {"axis": [0, 0, 1], "angle": 0},
        {"axis": [0, 0, 0], "angle": 0},
        {"angle": 0},
        {"axis": [0, 0, 1], "angle": 0.0},
        {"axis": "z", "angle": 0},
        {"axis": [0, 0, 1], "angle": 90},
        {"axis": [0, 0, 0], "angle": 90},
        {"angle": 90},
        {"axis": [0, 0, 1]},
        "a quarter turn",
        {},
    ]

    def test_what_turned_calls_no_turn_the_placement_makes_the_identity(self):
        import numpy
        import g4cad
        for form in self.FORMS:
            for key in ("rotation", "instance_turn"):
                with self.subTest(form=form, key=key):
                    volume = {"name": "Body"}
                    if form is not None:
                        volume[key] = form
                    if g4placement.turned(volume):
                        continue
                    matrix, _t = g4cad.placement(volume, {})
                    self.assertTrue(numpy.allclose(matrix, numpy.eye(3)),
                                    f"{form!r} is no turn to turned() but "
                                    f"placement made {matrix!r}")

    def test_what_turned_calls_turned_the_placement_turns_or_refuses(self):
        import numpy
        import g4cad
        for form in self.FORMS:
            with self.subTest(form=form):
                volume = {"name": "Body", "rotation": form}
                if form is None or not g4placement.turned(volume):
                    continue
                try:
                    matrix, _t = g4cad.placement(volume, {})
                except g4cad.CadError:
                    continue            # refused by name: the readers refuse too
                self.assertFalse(numpy.allclose(matrix, numpy.eye(3)),
                                 f"{form!r} is turned to turned() but the "
                                 f"placement made the identity")

    def test_the_two_forms_reviewer_found_are_no_longer_a_refusal(self):
        import numpy
        import g4cad
        for form in ({"axis": [0, 0, 0], "angle": 0}, {"angle": 0}):
            with self.subTest(form=form):
                volume = {"name": "Slab", "rotation": form}
                self.assertFalse(g4placement.turned(volume))
                matrix, _t = g4cad.placement(volume, {})
                self.assertTrue(numpy.allclose(matrix, numpy.eye(3)))

    def test_a_turn_of_any_other_angle_still_says_which_way(self):
        import g4cad
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.placement({"name": "Slab",
                             "rotation": {"axis": [0, 0, 0], "angle": 90}}, {})
        self.assertIn("turns about nothing", str(caught.exception))


class OneAnswerToWhetherAnameIsABody(unittest.TestCase):
    """Gate's C11. A repeated body's own name is not a body for ANY stated
    thing; the refusal points at the instances rather than saying 'no such
    body', because whoever wrote it meant something."""

    def config(self):
        config = one(kind="grid", counts=[3, 3, 1], pitch=[3.0, 3.0, 0.0])
        config["volumes"].append({"name": "Plate"})
        return config

    def test_an_instance_is_a_body_and_so_is_an_unrepeated_one(self):
        config = self.config()
        for name in ("Tube#1", "Tube#9", "Plate"):
            with self.subTest(name=name):
                self.assertEqual(
                    g4placement.refuse_a_name_that_is_not_a_body(name, config),
                    "")

    def test_the_description_is_refused_pointing_at_its_instances(self):
        said = g4placement.refuse_a_name_that_is_not_a_body(
            "Tube", self.config(), "the interface")
        self.assertIn("the interface names Tube", said)
        self.assertIn("a rule repeats 9 times", said)
        self.assertIn("Tube#1", said)
        self.assertIn("Tube#9", said)
        self.assertIn("name one of the bodies it places", said)
        self.assertNotIn("there is no body called", said)

    def test_a_name_that_is_nothing_says_what_there_is(self):
        said = g4placement.refuse_a_name_that_is_not_a_body(
            "Rod", self.config(), "the goal")
        self.assertIn("there is no body called that", said)
        self.assertIn("Tube#1", said)
        self.assertIn("Plate", said)

    def test_the_names_are_the_bodies_placed_not_the_ones_written(self):
        config = self.config()
        self.assertEqual(g4placement.names(config),
                         [f"Tube#{n}" for n in range(1, 10)] + ["Plate"])
        self.assertEqual([v["name"] for v in g4placement.described(config)],
                         ["Tube", "Plate"])

    def test_a_geometry_with_no_rule_answers_as_it_always_did(self):
        config = {"volumes": [{"name": "A"}, {"name": "B"}]}
        self.assertEqual(g4placement.names(config), ["A", "B"])
        self.assertEqual(
            g4placement.refuse_a_name_that_is_not_a_body("A", config), "")
        self.assertIn("there is no body called that",
                      g4placement.refuse_a_name_that_is_not_a_body("C", config))


def ring(**rule):
    """A ring round a description that stands at (1, 2, 0) cm inside a mother
    at (10, 0, 0) cm: its centre is (0.11, 0.02, 0) m, not the World's."""
    config = one(kind="ring", **rule)
    config["volumes"][0]["mother"] = "Box"
    config["volumes"].insert(0, {"name": "Box", "pos_unit": "cm",
                                 "pos": {"x": 10.0, "y": 0.0, "z": 0.0}})
    return config


def placed_at(config):
    """Each instance's absolute centre in metres, as every reader reads it."""
    written = {v["name"]: v for v in g4placement.described(config)}
    return [g4placement.absolute_centre(v, written)
            for v in g4placement.volumes(config) if "#" in v["name"]]


class TheRingIsWrittenClauseByClause(unittest.TestCase):
    """Gate's C13: the ring's meaning is written in `_ring`'s docstring clause by
    clause, and each clause is held here by a test of its own."""

    def test_centre_is_the_descriptions_own_place_up_the_mother_chain(self):
        at = placed_at(ring(count=4, radius=3.0, axis="z"))
        centre = [sum(p[i] for p in at) / len(at) for i in range(3)]
        for got, want in zip(centre, (0.11, 0.02, 0.0)):
            self.assertAlmostEqual(got, want, delta=1e-15)
        for point in at:
            self.assertAlmostEqual(math.dist(point, (0.11, 0.02, 0.0)), 0.03,
                                   delta=1e-15)

    def test_plane_is_normal_to_the_axis_through_the_centre(self):
        for axis, index in (("x", 0), ("y", 1), ("z", 2), ([0, -1, 0], 1)):
            with self.subTest(axis=axis):
                at = placed_at(ring(count=5, radius=3.0, axis=axis))
                along = {round(p[index], 15) for p in at}
                self.assertEqual(along, {round((0.11, 0.02, 0.0)[index], 15)})

    def test_plane_the_axis_is_the_mothers_not_the_bodys_turned_one(self):
        plain = ring(count=6, radius=3.0, axis="z")
        turned = ring(count=6, radius=3.0, axis="z")
        g4placement.described(turned)[1]["rotation"] = {"axis": [1, 0, 0],
                                                        "angle": 90.0}
        self.assertEqual(placed_at(turned), placed_at(plain))

    def test_angle_is_start_plus_an_even_share_from_the_zero_radius(self):
        for axis, zero, quarter in (("z", 0, 1), ("x", 1, 2), ("y", 2, 0)):
            with self.subTest(axis=axis):
                config = ring(count=3, radius=3.0, axis=axis, start_angle=30.0)
                centre = (0.11, 0.02, 0.0)
                for number, point in enumerate(placed_at(config)):
                    angle = math.degrees(math.atan2(point[quarter] - centre[quarter],
                                                    point[zero] - centre[zero]))
                    want = 30.0 + 120.0 * number
                    self.assertAlmostEqual((angle - want + 180.0) % 360.0 - 180.0,
                                           0.0, delta=1e-12)

    def test_angle_no_start_puts_the_first_on_the_zero_radius(self):
        first = placed_at(ring(count=7, radius=3.0, axis="y"))[0]
        self.assertAlmostEqual(first[2], 0.03, delta=1e-15)   # +z about y
        self.assertAlmostEqual(first[0], 0.11, delta=1e-15)

    def test_angle_a_negative_axis_goes_the_other_way_round(self):
        forward = placed_at(ring(count=4, radius=3.0, axis="z"))
        backward = placed_at(ring(count=4, radius=3.0, axis=[0, 0, -1]))
        self.assertAlmostEqual(forward[1][1] - 0.02, 0.03, delta=1e-15)
        self.assertAlmostEqual(backward[1][1] - 0.02, -0.03, delta=1e-15)

    def test_facing_what_pointed_along_the_zero_radius_points_outward(self):
        import numpy
        import g4cad
        config = ring(count=5, radius=3.0, axis="z", face_outward=True,
                      start_angle=10.0)
        g4placement.described(config)[1]["rotation"] = {"axis": [1, 1, 0],
                                                        "angle": 70.0}
        written = {v["name"]: v for v in g4placement.described(config)}
        own, _t = g4cad.placement(written["Tube"], written)
        pointed = own.T @ numpy.array([1.0, 0.0, 0.0])   # the body's own x
        for volume in g4placement.volumes(config)[1:]:
            rotation, origin = g4cad.placement(volume, written)
            radial = numpy.array(origin) - numpy.array([0.11, 0.02, 0.0])
            radial /= numpy.linalg.norm(radial)
            self.assertLess(float(numpy.abs(rotation @ pointed - radial).max()),
                            1e-12)

    def test_facing_without_it_every_instance_faces_as_the_description(self):
        import numpy
        import g4cad
        config = ring(count=5, radius=3.0, axis="z")
        g4placement.described(config)[1]["rotation"] = {"axis": [1, 1, 0],
                                                        "angle": 70.0}
        written = {v["name"]: v for v in g4placement.described(config)}
        own, _t = g4cad.placement(written["Tube"], written)
        for volume in g4placement.volumes(config)[1:]:
            rotation, _origin = g4cad.placement(volume, written)
            self.assertEqual(rotation.tolist(), own.tolist())
            self.assertTrue(numpy.array_equal(rotation, own))

    def test_refused_a_count_radius_or_axis_nobody_gave(self):
        for missing, said in (("count", "its repeat's count is None"),
                              ("radius", "its repeat's radius is None"),
                              ("axis", "states no axis")):
            with self.subTest(missing=missing):
                rule = {"count": 4, "radius": 3.0, "axis": "z"}
                del rule[missing]
                with self.assertRaises(g4placement.PlacementError) as caught:
                    g4placement.volumes(ring(**rule))
                self.assertIn(said, str(caught.exception))

    def test_refused_a_count_radius_or_axis_of_zero(self):
        for key, zero, said in (("count", 0, "its repeat's count is 0"),
                                ("radius", 0, "its repeat's radius is 0"),
                                ("axis", [0, 0, 0], "goes about [0, 0, 0]")):
            with self.subTest(key=key):
                rule = {"count": 4, "radius": 3.0, "axis": "z", key: zero}
                with self.assertRaises(g4placement.PlacementError) as caught:
                    g4placement.volumes(ring(**rule))
                self.assertIn(said, str(caught.exception))


def has_gmsh():
    try:
        import gmsh             # noqa: F401
        return True
    except ImportError:
        return False


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ANamedFaceLandsWhereBothTurnsPutIt(unittest.TestCase):
    """Gate's Q1: a body turned by its own rotation AND by a ring - each of the
    nine instances' named face, placed by OpenCASCADE on the one placement
    path, lands where SciPy's composition of the two turns puts it."""

    def test_nine_places(self):
        import gmsh
        import numpy
        from scipy.spatial.transform import Rotation
        import g4cad
        path = os.path.join(ROOT, "examples", "engines", "tube_part.step")
        description = {"name": "Tube", "shape": "cad", "unit": "m",
                       "params": {"file": path}, "pos_unit": "mm",
                       "pos": {"x": 5.0, "y": -3.0, "z": 2.0},
                       "rotation": {"axis": [1, 0, 0], "angle": 90.0},
                       "repeat": {"kind": "ring", "count": 9, "radius": 60.0,
                                  "axis": "z", "face_outward": True}}
        config = {"volumes": [description]}
        own = Rotation.from_rotvec([math.radians(90.0), 0.0, 0.0])
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            for number, instance in enumerate(g4placement.volumes(config)):
                with self.subTest(instance=instance["name"]):
                    gmsh.model.add(instance["name"])
                    (solid,) = g4cad.bring_in(gmsh, instance["params"],
                                              instance["name"])
                    # the named face: the tube's end at z = +20 mm, own frame
                    (end,) = [tag for tag in g4cad.faces_of(gmsh, solid)
                              if abs(g4cad.signature(gmsh, tag)["centre"][2]
                                     - 0.020) < 1e-12]
                    before = numpy.array(g4cad.signature(gmsh, end)["centre"])
                    rotation, origin = g4cad.placement(instance, {})
                    g4cad.place(gmsh, [(3, solid)], rotation, origin,
                                instance["name"])
                    got = numpy.array(g4cad.signature(gmsh, end)["centre"])
                    angle = math.radians(40.0 * number)
                    rule = Rotation.from_rotvec([0.0, 0.0, angle])
                    where = 1e-3 * numpy.array([5.0 + 60.0 * math.cos(angle),
                                                -3.0 + 60.0 * math.sin(angle),
                                                2.0])
                    want = (rule * own).apply(before) + where
                    self.assertLess(float(numpy.abs(got - want).max()), 1e-12)
                    # and not where the other order would put it
                    other = (own * rule).apply(before) + where
                    if number:
                        self.assertGreater(float(numpy.abs(got - other).max()),
                                           1e-3)
                    gmsh.model.remove()
        finally:
            gmsh.finalize()


def cells(pitch=5.0):
    """Three 2 cm iron boxes by a grid rule along x, each instance its own
    region with its own matter, as the app's System page would leave them."""
    import g4gen
    import g4molecule
    import g4regions
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Cell", "shape": "box", "mother": "World", "unit": "cm",
         "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
         "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm",
         "material": "G4_Fe",
         "repeat": {"kind": "grid", "counts": [3, 1, 1],
                    "pitch": [pitch, 0.0, 0.0]}}]
    spec = g4regions.SystemSpec.from_config(config)
    for region in spec.regions.values():
        region.mixture = g4molecule.Mixture(
            [(g4molecule.lookup("Fe"), 1)], density=7.9)
        region.temperature = 300.0
    return spec


def heated(where, spec=None):
    """A study asking a temperature where `where` says, heated there."""
    import g4catalog
    import g4study
    spec = spec or cells()
    study = g4study.Study("cells")
    study.goals = [g4study.Goal(quantity="temperature", where=[where], id="g1")]
    study.loads.append(g4study.Applied(load="heat_load", value=10.0,
                                       where=[where]))
    study.schedule.update(t_end=100.0, dt=10.0)
    study.resolve(g4catalog.SystemView(spec))
    return study, spec


class EveryNameAStudyStatesIsHeldToTheOneRule(unittest.TestCase):
    """Gate's C11: a name the study states is a body the geometry places, or it
    is refused - the description of a repeated body pointing at its instances.
    One list of what a study names (`Study.stated_bodies`), one wording
    (`g4placement.refuse_a_name_that_is_not_a_body`), asked where every compile
    and the resolver's go-back start."""

    def test_the_study_lists_every_body_it_names(self):
        import g4study
        study = g4study.Study("all of it")
        study.goals = [g4study.Goal(quantity="temperature", where=["A"], id="g1")]
        study.have = [g4study.Have(kind="measurement", quantity="temperature",
                                   where="B")]
        study.loads = [g4study.Applied(load="heat_load", where=["C"])]
        study.domains = [g4study.Domain(capability="heat", method="lumped",
                                        where=["D"], pinned=True)]
        study.open = [g4study.Open(quantity="heat_source", where="E", answer=1.0)]
        study.engine_uses = [g4study.EngineUse(
            engine="meshfem", params={"where": ["F"], "boundary": {"G": {}}})]
        study.model = {"regions": {"H": {}},
                       "geometry": {"interfaces": [{"name": "I|J",
                                                    "between": ["I", "J"]}]}}
        self.assertEqual([name for _what, name in study.stated_bodies()],
                         list("ABCDEFGHIJ"))
        # every body at once is not a name
        study.goals[0].where = []
        study.open[0].where = g4study.GLOBAL
        self.assertNotIn("A", [n for _w, n in study.stated_bodies()])
        self.assertNotIn("E", [n for _w, n in study.stated_bodies()])

    def test_an_instance_is_resolved_compiled_run_and_read_back(self):
        import g4compile
        import g4studytypes
        study, spec = heated("Cell#2")
        self.assertEqual([d.where for d in study.domains], [["Cell#2"]])
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        result = plan.run()
        self.assertEqual(g4studytypes.series_for(result, "temperature", "Cell#2"),
                         "model.temperature@Cell#2")
        self.assertGreater(result.data["model.temperature@Cell#2"][-1], 300.0)

    def test_the_description_is_refused_pointing_at_its_instances(self):
        import g4compile
        study, spec = heated("Cell")
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        self.assertEqual(plan.problems, [
            "goal g1 and the load heat_load name Cell, which a rule repeats 3 "
            "times. Cell is the description, not a body: name one of the bodies "
            "it places - Cell#1, Cell#2, Cell#3."])

    def test_a_name_that_is_no_body_says_what_bodies_there_are(self):
        import g4compile
        study, spec = heated("Rod")
        self.assertEqual(g4compile.compile_study(study, spec).problems, [
            "goal g1 and the load heat_load name Rod, and there is no body called "
            "that. The bodies this geometry places are: Cell#1, Cell#2, Cell#3."])

    def test_the_resolver_never_goes_back_on_a_name(self):
        # the refusal is the user's to answer: an input, not an unfit method
        import g4compile
        study, spec = heated("Cell")
        found = g4compile.refusal(study, spec)
        self.assertEqual(found.kind, "input")
        self.assertIn("Cell is the description", found.words)
        self.assertEqual(study.goals[0].where, ["Cell"])      # kept as written

    def test_it_is_asked_before_the_one_mesher_check(self):
        # which had its own words for a name that is no body, and the wrong ones
        import g4compile
        import g4study
        spec = cells()
        study = g4study.Study("deficit")
        study.goals = [g4study.Goal(quantity="mesh_deficit", where=["Cell"],
                                    id="g1")]
        study.domains = [g4study.Domain(capability="heat", method="lumped",
                                        where=["Cell#1"], pinned=True)]
        problems = g4compile.compile_study(study, spec).problems
        self.assertIn("goal g1 names Cell, which a rule repeats 3 times", problems[0])
        self.assertFalse([p for p in problems if "on a mesh of its geometry" in p])

    def test_a_held_value_keyed_by_an_instance_lands_on_that_instance(self):
        import g4compile
        import g4study
        study, spec = heated("Cell#3")
        study.loads = []            # a load would feed the port first
        study.open.append(g4study.Open(quantity="heat_source", where="Cell#3",
                                       answer=7.0))
        plan = g4compile.compile_study(study, spec)
        self.assertTrue(plan.wired(), plan.problems)
        self.assertEqual(plan.constants.get("heat_source@Cell#3"), 7.0)
        study.open[-1].where = "Cell"
        self.assertIn("the value stated for heat_source names Cell, which a rule "
                      "repeats 3 times",
                      " ".join(g4compile.compile_study(study, spec).problems))

    def test_an_interface_stated_on_the_description_is_refused(self):
        import g4study
        spec = cells(pitch=2.0)
        spec.config["interfaces"] = [{"name": "Cell|Cell#2",
                                      "between": ["Cell", "Cell#2"]}]
        said = g4study.names_refused(g4study.Study("faces"), spec.config)
        self.assertIn("the interface Cell|Cell#2 names Cell, which a rule "
                      "repeats 3 times", said)
        spec.config["interfaces"] = [{"name": "Cell#1|Cell#2",
                                      "between": ["Cell#1", "Cell#2"]}]
        self.assertEqual(g4study.names_refused(g4study.Study("faces"),
                                               spec.config), "")

    def test_series_for_tells_instance_1_from_instance_10(self):
        import g4studytypes

        class Result:
            data = {"model.temperature@Tube#10": [1.0],
                    "model.temperature@Tube#1": [2.0],
                    "engine_x.mesh_deficit@Tube#10": [3.0],
                    "engine_x.mesh_deficit@Tube#1": [4.0]}
        for quantity, body, want in (
                ("temperature", "Tube#1", "model.temperature@Tube#1"),
                ("temperature", "Tube#10", "model.temperature@Tube#10"),
                ("mesh_deficit", "Tube#1", "engine_x.mesh_deficit@Tube#1"),
                ("mesh_deficit", "Tube#10", "engine_x.mesh_deficit@Tube#10")):
            with self.subTest(body=body, quantity=quantity):
                self.assertEqual(g4studytypes.series_for(Result, quantity, body),
                                 want)
        self.assertIsNone(g4studytypes.series_for(Result, "temperature", "Tube"))


class ARepeatIsRefusedWhereItCannotBeHonoured(unittest.TestCase):
    """Gate's C3, for `repeat`: every reader that writes each body once refuses
    a repeat by the name of the rule somebody wrote; what reads the bodies as
    placed - the contact finder, the preview - reads every instance."""

    def config(self, pitch=5.0):
        return cells(pitch).config

    def test_the_geant4_generator(self):
        import g4gen
        errors = g4gen._validate(self.config())
        said = [e for e in errors if "repeated" in e]
        self.assertEqual(len(said), 1, errors)
        self.assertIn("Cell (grid) is repeated by a rule, and the Geant4 "
                      "generator writes each body once", said[0])

    def test_the_geant4_transport_run(self):
        import test_transport_contract
        from g4system import SystemError
        field, _snapshots = test_transport_contract.setup_field()
        field._request_geometry = {"volumes": [dict(
            g4placement.described(field.spec.config)[0],
            repeat={"kind": "grid", "counts": [2, 1, 1], "pitch": [9.0, 0, 0]})]}
        with self.assertRaises(SystemError) as caught:
            field._transport_config()
        self.assertIn("is repeated by a rule, and the Geant4 transport run",
                      str(caught.exception))

    def test_openmc_even_for_the_instance_at_the_descriptions_own_origin(self):
        import g4engine
        adapter = g4engine.make_adapter("openmc", "probe", {})
        said = adapter.refuses(["Cell#1"], self.config())
        self.assertIn("Cell (grid) is repeated by a rule, and OpenMC", said)
        self.assertNotIn("Cell#1", said)
        both = adapter.refuses(["Cell#1", "Cell#2", "Cell#3"], self.config())
        self.assertEqual(both.count("Cell (grid)"), 1)

    def test_the_dagmc_surface_script(self):
        import json
        import subprocess
        import tempfile
        with open(os.path.join(ROOT, "studies", "28_coupled_pin.json"),
                  encoding="utf-8") as handle:
            study = json.load(handle)
        for volume in study["model"]["geometry"]["volumes"]:
            if volume["name"] == "Fuel":
                volume["repeat"] = {"kind": "grid", "counts": [2, 1, 1],
                                    "pitch": [3.0, 0.0, 0.0]}
        with tempfile.TemporaryDirectory() as tree:
            os.makedirs(os.path.join(tree, "studies"))
            with open(os.path.join(tree, "studies", "28_coupled_pin.json"), "w",
                      encoding="utf-8") as handle:
                json.dump(study, handle)
            env = dict(os.environ, PYTHONPATH=ROOT)
            done = subprocess.run(
                [sys.executable, os.path.join(ROOT, "examples", "engines",
                                              "dagmc", "pin_surface.py"),
                 tree, os.path.join(tree, "out")],
                capture_output=True, text=True, env=env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("Fuel (grid) is repeated by a rule, and this DAGMC surface",
                      done.stderr)

    def test_the_contact_finder_reads_every_instance_where_it_stands(self):
        import g4regions
        face = 0.02 * 0.02
        touching = g4regions.find_interfaces(
            g4placement.volumes(self.config(pitch=2.0)))
        self.assertEqual([(a, b) for a, b, _area, _gap in touching],
                         [("Cell#1", "Cell#2"), ("Cell#2", "Cell#3")])
        for _a, _b, area, _gap in touching:
            self.assertAlmostEqual(area, face, delta=1e-15)
        self.assertEqual(g4regions.find_interfaces(
            g4placement.volumes(self.config(pitch=5.0))), [])

    def test_the_preview_draws_every_instance(self):
        import g4preview
        scene = g4preview.compute_scene(self.config())
        self.assertEqual([s["name"] for s in scene["shapes"]],
                         ["Cell#1", "Cell#2", "Cell#3"])


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class OneMeshForEveryInstance(unittest.TestCase):
    """Gate's C5 and C16: nine instances are nine bodies and ONE mesh - gmsh
    meshes the description once and moves it to each place; each instance's
    nodes are the description's under its own (R, t), and its record the
    description's: nodes, volume, worst element, mesh_deficit."""

    @classmethod
    def setUpClass(cls):
        import gmsh
        import g4volmesh
        config = {"volumes": [{
            "name": "Pipe", "shape": "tube", "unit": "cm", "pos_unit": "cm",
            "params": {"rmin": 0.5, "rmax": 1.0, "half_z": 2.0},
            "pos": {"x": 1.0, "y": -2.0, "z": 0.5},
            "rotation": {"axis": [1, 0, 0], "angle": 20.0},
            "repeat": {"kind": "ring", "count": 9, "radius": 6.0, "axis": "z",
                       "face_outward": True}}]}
        cls.placed = g4placement.volumes(config)
        calls = []
        real = gmsh.model.mesh.generate

        def counted(*args, **kwargs):
            calls.append(args)
            return real(*args, **kwargs)
        gmsh.model.mesh.generate = counted
        try:
            cls.bodies = g4volmesh.meshed_family(cls.placed, cls.placed, [],
                                                 size=0.004, label="Pipe")
        finally:
            gmsh.model.mesh.generate = real
        cls.calls = calls

    def test_one_mesh_call_for_nine_instances(self):
        self.assertEqual(len(self.bodies), 9)
        self.assertEqual(len(self.calls), 1)

    def test_each_instances_nodes_are_the_one_mesh_under_its_own_place(self):
        import numpy
        import g4cad
        first = self.bodies[0]
        ids = sorted(first.nodes)
        rotation, origin = g4cad.placement(self.placed[0], {})
        own = (numpy.array([first.nodes[i] for i in ids])
               - numpy.asarray(origin)) @ numpy.asarray(rotation)
        for volume, body in zip(self.placed, self.bodies):
            with self.subTest(body=body.name):
                self.assertEqual(sorted(body.nodes), ids)
                rotation, origin = g4cad.placement(volume, {})
                want = own @ numpy.asarray(rotation).T + numpy.asarray(origin)
                got = numpy.array([body.nodes[i] for i in ids])
                self.assertLess(float(numpy.abs(got - want).max()), 1e-15)
                self.assertEqual(body.elements, first.elements)

    def test_each_record_is_the_descriptions(self):
        records = [body.record() for body in self.bodies]
        for record in records:
            self.assertEqual(record["nodes"], records[0]["nodes"])
            self.assertEqual(record["quality"]["worst"],
                             records[0]["quality"]["worst"])
            self.assertAlmostEqual(record["deficit"], records[0]["deficit"],
                                   delta=1e-12)
            self.assertEqual(record["placed"]["how"], "placed mesh")
            self.assertEqual(sorted(record["faces"]), sorted(records[0]["faces"]))
            for face, entry in record["faces"].items():
                self.assertEqual(entry["area_m2"],
                                 records[0]["faces"][face]["area_m2"])
        # nine places, nine meshes as placed: nine fingerprints
        self.assertEqual(len({record["mesh"] for record in records}), 9)

    def test_each_worst_element_is_where_that_instance_has_it(self):
        # one report each - not one dict the last instance wrote into
        wheres = {tuple(round(c, 9) for c in body.quality_report["worst_at"])
                  for body in self.bodies}
        self.assertEqual(len(wheres), 9)

    def test_the_record_says_the_path_once(self):
        said = [note for body in self.bodies for note in body.notes
                if "meshed once" in note]
        self.assertEqual(said, ["Pipe: meshed once, and that mesh moved to each "
                                "of the 9 places its rule gives - Pipe#1, "
                                "Pipe#2 .. Pipe#9 - by gmsh's own affine "
                                "transform."])


def part_repeated(file, name, **rule):
    """A CAD part of examples/engines, with its record, placed by a rule."""
    import g4cad
    record, _faces = g4cad.describe(os.path.join(ROOT, "examples", "engines", file))
    return {"name": name, "shape": "cad", "unit": "m", "mother": "World",
            "params": record, "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
            "pos_unit": "mm", "repeat": rule}


def stated(volumes):
    import g4cad
    return [{"name": g4cad.interface_name(*entry["between"]),
             "between": list(entry["between"]), "faces": entry["faces"],
             "conformal": True} for entry in g4cad.describe_placed(volumes)]


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class InstancesThatTouchEachOther(unittest.TestCase):
    """Gate's C14: a grid whose pitch is the bar's own width, so its instances
    meet face to face - never silently free-standing. Unstated, each is refused
    naming its neighbour; stated, they are placed, fragmented and meshed as
    one, the face each pair shares carrying both names."""

    def bars(self, pitch=10.0):
        return g4placement.volumes({"volumes": [part_repeated(
            "bar_part.step", "Bar", kind="grid", counts=[3, 1, 1],
            pitch=[pitch, 0.0, 0.0])]})

    def test_unstated_each_is_refused_naming_the_pair(self):
        import g4volmesh
        placed = self.bars()
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.meshed_family(placed, placed, [], 0.004)
        said = str(caught.exception)
        self.assertIn("Bar#1: where it is placed it touches Bar#2 (0 m apart, "
                      "within 1e-07 m, across a face of 400 mm2)", said)
        self.assertIn("no interface between them is stated", said)
        self.assertIn("state the face they share", said)

    def test_stated_they_are_fragmented_and_meshed_as_one(self):
        import g4volmesh
        placed = self.bars()
        interfaces = stated(placed)
        self.assertEqual([i["name"] for i in interfaces],
                         ["Bar#1|Bar#2", "Bar#2|Bar#3"])
        for interface in interfaces:
            (face,) = interface["faces"]
            self.assertEqual(face["type"], "Plane")
            self.assertAlmostEqual(face["area"], 0.010 * 0.040, delta=1e-15)
        bodies = g4volmesh.mesh_together(placed, interfaces, 0.004)
        self.assertEqual(g4volmesh.joined(bodies).shared,
                         ["Bar#1|Bar#2", "Bar#2|Bar#3"])
        # the path: the fragment made one face each pair owns, and both
        # bodies' nodes on it are gmsh's same nodes
        for face, pair in (("Bar#1|Bar#2", ("Bar#1", "Bar#2")),
                           ("Bar#2|Bar#3", ("Bar#2", "Bar#3"))):
            sides = [sorted(bodies[b].mesher_tags[n]
                            for n in bodies[b].face_nodes[face]) for b in pair]
            self.assertTrue(sides[0])
            self.assertEqual(sides[0], sides[1])
        self.assertEqual(bodies["Bar#2"].placed_how, "meshed with Bar#1, Bar#3")

    def test_a_pitch_under_the_width_is_an_overlap_refused_by_name(self):
        import g4cad
        import g4volmesh
        placed = self.bars(pitch=8.0)
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe_placed(placed)
        self.assertIn("overlaps another body", str(caught.exception))
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together(placed, [], 0.004)
        self.assertIn("overlaps another body", str(caught.exception))

    def test_a_pitch_of_nothing_is_refused_before_anything_is_built(self):
        with self.assertRaises(g4placement.PlacementError) as caught:
            self.bars(pitch=0.0)
        self.assertIn("3 bodies along x at a pitch of 0", str(caught.exception))

    def test_two_placed_in_the_very_same_space_are_refused(self):
        # which the fragment's piece count alone does not see
        import g4cad
        import g4volmesh
        placed = g4placement.volumes({"volumes": [part_repeated(
            "bar_part.step", "Bar", kind="list",
            places=[{"pos": [0.0, 0.0, 0.0]}, {"pos": [0.0, 0.0, 0.0]}])]})
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe_placed(placed)
        self.assertIn("Bar#2: where it is placed it fills the very space Bar#1 "
                      "fills", str(caught.exception))
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.mesh_together(placed, [], 0.004)
        self.assertIn("fills the very space Bar#1 fills", str(caught.exception))


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TangentTubesTouchAlongALineAndShareNoFace(unittest.TestCase):
    """Case (b): two tubes whose pitch is their diameter meet along one line.
    OpenCASCADE says they touch and that they share no face - nothing to state
    and nothing to find - and the refusal says so in A3's words."""

    def tubes(self):
        return g4placement.volumes({"volumes": [part_repeated(
            "tube_part.step", "Tube", kind="grid", counts=[2, 1, 1],
            pitch=[20.0, 0.0, 0.0])]})

    def test_occ_says_they_touch(self):
        import g4volmesh
        placed = self.tubes()
        ((other, distance),) = g4volmesh.touching(placed[0], placed)
        self.assertEqual(other, "Tube#2")
        self.assertLessEqual(distance, g4volmesh.TOUCH_TOLERANCE)

    def test_and_that_the_face_they_share_has_no_area(self):
        import gmsh
        import g4cad
        placed = self.tubes()
        self.assertEqual(g4cad.describe_placed(placed), [])
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.add("tangent")
            solids = []
            for volume in placed:
                (solid,) = g4cad.bring_in(gmsh, volume["params"], volume["name"])
                g4cad.place(gmsh, [(3, solid)], *g4cad.placement(volume, {}),
                            volume["name"])
                solids.append(solid)
            _made, lineage = gmsh.model.occ.fragment(
                [(3, tag) for tag in solids], [])
            gmsh.model.occ.synchronize()
            after = [lineage[i][0][1] for i in range(2)]
            self.assertEqual(g4cad.shared_faces(gmsh, after), {})
            common = gmsh.model.occ.intersect([(3, after[0])], [(3, after[1])],
                                              removeObject=False,
                                              removeTool=False)[0]
            gmsh.model.occ.synchronize()
            self.assertEqual(sum(gmsh.model.occ.getMass(d, t) for d, t in common
                                 if d == 3), 0.0)
        finally:
            gmsh.finalize()

    def test_the_refusal_is_a3s_words(self):
        import g4volmesh
        placed = self.tubes()
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.meshed_family(placed, placed, [], 0.004)
        said = str(caught.exception)
        self.assertIn("Tube#1: where it is placed it touches Tube#2", said)
        self.assertIn("along a line or at a point: no face)", said)
        self.assertIn("Bodies that meet along a line or at a point share no "
                      "face: there is nothing to state and nothing to find, so "
                      "move one apart.", said)
        self.assertNotIn("state the face they share", said)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ARecordSaysATurnOnlyWhereThereIsOne(unittest.TestCase):
    """Reviewer's A1, its last clause: a stated zero is no turn, so the record
    of a placed mesh does not say "turned 0 degrees about [0, 0, 1]"; a turn -
    the body's own or its repeat's - is said, and which."""

    def said(self, **keys):
        import g4volmesh
        slab = {"name": "Slab", "shape": "box", "unit": "cm", "mother": "World",
                "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 0.5},
                "pos": {"x": 0.0, "y": 0.0, "z": 3.0}, "pos_unit": "cm", **keys}
        return g4volmesh.meshed_alone(slab, [slab], []).placed_said

    def test_a_stated_zero_in_any_spelling_is_not_said(self):
        for turn in ({"axis": [0, 0, 1], "angle": 0}, {"axis": [0, 0, 0], "angle": 0},
                     {"angle": 0}):
            with self.subTest(turn=turn):
                self.assertEqual(self.said(rotation=turn),
                                 "its origin at (0, 0, 0.03) m")

    def test_a_turn_is_said_and_whose(self):
        self.assertEqual(self.said(rotation={"axis": [0, 0, 1], "angle": 30}),
                         "its origin at (0, 0, 0.03) m, turned 30 degrees "
                         "about [0, 0, 1]")
        self.assertEqual(self.said(instance_turn={"axis": [0, 0, 1],
                                                  "angle": 90.0}),
                         "its origin at (0, 0, 0.03) m, turned 90.0 degrees "
                         "about [0, 0, 1] by its repeat")


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class TheTouchRefusalSaysWhatTheyShare(unittest.TestCase):
    """Reviewer's A3 (review 7): two 2 cm boxes, one meshed alone beside the
    other, no interface stated - refused in every case, and in words that ask
    for a face only where OpenCASCADE says they share one (Z3's cases)."""

    def refusal(self, x, y, z):
        import g4volmesh
        a = {"name": "A", "shape": "box", "unit": "cm", "mother": "World",
             "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
             "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}
        b = dict(a, name="B", pos={"x": x, "y": y, "z": z})
        with self.assertRaises(g4volmesh.MeshError) as caught:
            g4volmesh.meshed_alone(a, [a, b], [])
        return str(caught.exception)

    def test_face_to_face_asks_for_the_face(self):
        said = self.refusal(2.0, 0.0, 0.0)
        self.assertIn("B (0 m apart, within 1e-07 m, across a face of 400 mm2)",
                      said)
        self.assertIn("state the face they share", said)

    def test_edge_to_edge_and_corner_to_corner_do_not(self):
        for where in ((2.0, 2.0, 0.0), (2.0, 2.0, 2.0)):
            with self.subTest(where=where):
                said = self.refusal(*where)
                self.assertIn("along a line or at a point: no face)", said)
                self.assertIn("there is nothing to state and nothing to find, "
                              "so move one apart", said)
                self.assertNotIn("state the face", said)

    def test_overlapping_says_they_overlap(self):
        said = self.refusal(1.0, 0.0, 0.0)
        self.assertIn("they overlap: the fragment makes", said)
        self.assertIn("Bodies do not share volume", said)
        self.assertNotIn("state the face", said)

    def test_apart_by_more_than_the_tolerance_is_meshed_alone(self):
        import g4volmesh
        a = {"name": "A", "shape": "box", "unit": "cm", "mother": "World",
             "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
             "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}
        b = dict(a, name="B", pos={"x": 2.0001, "y": 0.0, "z": 0.0})
        self.assertEqual(g4volmesh.meshed_alone(a, [a, b], []).name, "A")


class ThePageNeverHandsAnInstanceToAnEditor(unittest.TestCase):
    """Gate's C12: the Geometry page lists the bodies placed, and a pick on one
    a rule placed opens what somebody wrote - its description - or is refused
    by name; never a derived dict. Driven through the page's own buttons."""

    def setUp(self):
        import test_cad_gui
        self.root = test_cad_gui.tk_root()
        if self.root is None:
            self.skipTest("no display")

    def workspace(self, answer=None):
        import tkinter as tk
        import g4molecule
        import g4spatialpage
        root = self.root
        root.config_data = cells().config
        root.logged = []
        root._log_write = lambda text, tag=None: root.logged.append(text)
        root._materials = lambda: ["G4_Fe", "G4_Cu"]
        root.wait_window = answer or (lambda dialog: None)
        self.addCleanup(lambda: root.__dict__.pop("wait_window", None))
        workspace = g4spatialpage.SpatialWorkspace(root)
        workspace.build_geometry(tk.Frame(root), with_files=False)
        for region in workspace.spec.regions.values():
            region.mixture = g4molecule.Mixture(
                [(g4molecule.lookup("Fe"), 1)], density=7.9)
        return workspace

    def pick(self, workspace, name):
        tree = workspace.geo_tree
        (item,) = [i for i in tree.get_children() if tree.item(i, "text") == name]
        tree.selection_set(item)

    def test_the_table_lists_the_bodies_placed(self):
        workspace = self.workspace()
        tree = workspace.geo_tree
        self.assertEqual([tree.item(i, "text") for i in tree.get_children()],
                         ["Cell#1", "Cell#2", "Cell#3"])

    def test_edit_opens_the_description_and_a_rename_keeps_every_instances_matter(self):
        import copy
        from unittest.mock import patch
        import app
        handed = []

        class Watching(app.VolumeDialog):
            def __init__(self, parent, names, materials, volume=None):
                handed.append(copy.deepcopy(volume))
                super().__init__(parent, names, materials, volume=volume)

        def answer(dialog):
            dialog.name_var.set("Box")
            dialog._on_save()

        workspace = self.workspace(answer)
        matter = {n: r.mixture for n, r in workspace.spec.regions.items()}
        self.pick(workspace, "Cell#2")
        with patch.object(app, "VolumeDialog", Watching):
            workspace._edit_shape()
        (volume,) = handed
        self.assertEqual(volume["name"], "Cell")
        self.assertIn("repeat", volume)
        self.assertNotIn("instance_turn", volume)
        self.assertIn("Cell#2 is one of the 3 bodies Cell's rule places: editing "
                      "Cell, which places them all.", self.root.logged)
        (written,) = g4placement.described(workspace.spec.config)
        self.assertEqual(written["name"], "Box")
        self.assertEqual(written["repeat"], volume["repeat"])
        self.assertEqual({n: r.mixture for n, r in workspace.spec.regions.items()},
                         {f"Box#{k}": matter[f"Cell#{k}"] for k in (1, 2, 3)})

    def test_name_faces_asks_of_the_description(self):
        from unittest.mock import patch
        workspace = self.workspace()
        self.pick(workspace, "Cell#3")
        with patch("g4spatialpage.messagebox.showinfo") as said:
            workspace._name_faces()
        self.assertIn("Cell is a box", said.call_args[0][1])

    def test_delete_says_it_deletes_them_all_and_asks(self):
        from unittest.mock import patch
        workspace = self.workspace()
        self.pick(workspace, "Cell#2")
        with patch("g4spatialpage.messagebox.askyesno", return_value=False) as asked:
            workspace._delete_volume()
        self.assertIn("Cell#2 is one of the 3 bodies Cell's rule places. Delete "
                      "Cell, and all 3 of them?", asked.call_args[0][1])
        self.assertEqual(len(g4placement.described(workspace.spec.config)), 1)
        self.pick(workspace, "Cell#2")
        with patch("g4spatialpage.messagebox.askyesno", return_value=True):
            workspace._delete_volume()
        self.assertEqual(g4placement.described(workspace.spec.config), [])
        self.assertEqual(workspace.spec.regions, {})

    def test_a_motion_is_not_given_to_an_instance(self):
        from unittest.mock import patch
        workspace = self.workspace()
        self.pick(workspace, "Cell#2")
        with patch("g4spatialpage.messagebox.showinfo") as said, \
                patch("g4spatialpage.MotionDialog",
                      side_effect=AssertionError("handed a placed body")):
            workspace._edit_motion()
        self.assertIn("Cell#2 is one of the bodies Cell's rule places, and a body "
                      "a rule places does not move on its own", said.call_args[0][1])

    def test_a_motion_on_an_instance_in_a_file_is_refused_at_compile(self):
        import g4compile
        import g4motion
        spec = cells()
        spec.regions["Cell#2"].motions = [g4motion.Motion(target="pos.z",
                                                          expression="t")]
        study, spec = heated("Cell#2", spec)
        problems = g4compile.compile_study(study, spec).problems
        self.assertTrue([p for p in problems if p.startswith(
            "Cell#2 is one of the bodies Cell's rule places")], problems)

    def test_the_drawing_ghosts_a_repeat_only_where_none_of_it_holds_matter(self):
        from unittest.mock import patch
        workspace = self.workspace()
        shown = []
        with patch.object(workspace.geo_preview, "show", side_effect=shown.append):
            workspace._draw_geometry()
            for region in workspace.spec.regions.values():
                region.mixture = None
            workspace._draw_geometry()
        held, empty = (g4placement.described(config)[0] for config in shown)
        self.assertNotIn("color", held)
        self.assertEqual(empty["color"], "0.30 0.34 0.40 0.18")


class ItStillRunsWhereASolverRuns(unittest.TestCase):

    def test_it_imports_and_expands_with_no_numpy(self):
        import json
        import subprocess
        code = ("import sys; sys.modules['numpy'] = None; "
                "import g4placement, json; "
                "print(len(g4placement.volumes(json.loads(sys.argv[1]))))")
        config = json.dumps(one(kind="ring", count=6, radius=2.0, axis="z",
                                face_outward=True))
        done = subprocess.run([sys.executable, "-c", code, config], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "6")


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=1)
    if program.result.wasSuccessful():
        print("\nA BODY DESCRIBED ONCE IS PLACED BY ITS RULE AND NAMED BY ITS "
              "INSTANCES")
    sys.exit(0 if program.result.wasSuccessful() else 1)
