"""A body described once and placed by a rule (stage 6b, milestone 3c).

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

    def test_the_geometrys_list_does_not_grow_with_the_count(self):
        # the geometry's list of bodies, which is all this holds: what is
        # stated of each body - matter, a held value, an answer - is stated
        # per instance (review 8, B10)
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
        self.assertIn("rules place 125 bodies", said)
        self.assertIn("Tube 125", said)
        self.assertIn(str(g4placement.MOST), said)

    def test_the_ceiling_is_the_measured_one_and_says_its_measurement(self):
        # Gate's Q4: set from the tube bank against study 28's own run, and
        # the two measurements are in the refusal's reason
        self.assertEqual(g4placement.MOST, 49)
        said = self.refusal(kind="grid", counts=[8, 8, 1], pitch=[1.0, 1.0, 0.0])
        self.assertIn("rules place 64 bodies", said)
        self.assertIn("49 of them ran in 84 s", said)
        self.assertIn("study 28, ran in 100 s", said)
        self.assertIn("100 took 328 s", said)

    def test_the_ceiling_bounds_what_rules_place_and_only_that(self):
        # review 8, B6 (Gate's placement): bodies written by hand are their
        # writer's own doing, rule or none; what rules place is bounded, and
        # the refusal never offers writing them out as a way round
        written = [{"name": f"B{i}", "pos": {"x": 10.0 * i}} for i in range(60)]

        def rule(count):
            return {"name": "R", "pos": {"y": 100.0},
                    "repeat": {"kind": "grid", "counts": [count, 1, 1],
                               "pitch": [10.0, 0.0, 0.0]}}
        for label, volumes, placed in (
                ("60 written, no rule", written, 60),
                ("the 60 and a rule placing 1", written + [rule(1)], 61),
                ("48 written and a rule placing 2", written[:48] + [rule(2)], 50),
                ("60 written and a rule placing 49", written + [rule(49)], 109)):
            with self.subTest(label):
                self.assertEqual(len(g4placement.volumes({"volumes": volumes})),
                                 placed)
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes({"volumes": written + [rule(50)]})
        said = str(caught.exception)
        self.assertIn("this geometry's rules place 50 bodies (R 50), and 49 is "
                      "the most the rules of one study may place", said)
        self.assertTrue(said.endswith("Place fewer."), said)
        self.assertNotIn("own bodies", said)
        self.assertNotIn("write", said.lower())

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
        self.assertIn("rules place 50 bodies", said)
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

    def test_a_body_made_of_others(self):
        # review 9, D3: a recipe takes each operand once, where its pos puts
        # it - a repeated cell cut out of a plate had left one hole of three
        if not has_gmsh():
            self.skipTest("gmsh is not installed in this interpreter")
        import g4cad
        plate = {"name": "Plate", "shape": "box", "unit": "mm", "pos_unit": "mm",
                 "params": {"half_x": 60.0, "half_y": 20.0, "half_z": 5.0},
                 "pos": {"x": 0.0, "y": 0.0, "z": 0.0}}
        cell = {"name": "Cell", "shape": "box", "unit": "mm", "pos_unit": "mm",
                "params": {"half_x": 5.0, "half_y": 5.0, "half_z": 10.0},
                "pos": {"x": -20.0, "y": 0.0, "z": 0.0},
                "repeat": {"kind": "grid", "counts": [3, 1, 1],
                           "pitch": [20.0, 0.0, 0.0]}}
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.describe_boolean({"op": "cut", "of": plate, "with": [cell]},
                                   "Holed")
        self.assertIn("Holed: Cell (grid) is repeated by a rule, and a body "
                      "made of others takes each operand once",
                      str(caught.exception))
        cell.pop("repeat")
        record, _faces = g4cad.describe_boolean(
            {"op": "cut", "of": plate, "with": [cell]}, "Holed")
        self.assertAlmostEqual(record["volume_m3"] * 1e6, 48.0 - 1.0, delta=1e-9)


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


def bars_solved(size, backend="g4fem"):
    """Three bars of `bar_part.step` in a row at their own width, the two end
    bars' bottoms held at 400 K and 300 K, solved as one by the meshfem
    bridge's own solve, in process (review 8's V9/V10). (answer, geometry)."""
    import shutil
    import tempfile
    from pathlib import Path
    import g4cad
    import g4engine
    import g4native
    record, faces = g4cad.describe(os.path.join(ROOT, "examples", "engines",
                                                "bar_part.step"))
    record["faces"] = {"bottom": [sig for _t, sig in faces
                                  if sig["type"] == "Plane"
                                  and abs(sig["centre"][2]) < 1e-12]}
    volume = {"name": "Bar", "shape": "cad", "unit": "m", "mother": "World",
              "params": record, "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
              "pos_unit": "mm", "material": "G4_Fe",
              "repeat": {"kind": "grid", "counts": [3, 1, 1],
                         "pitch": [10.0, 0.0, 0.0]}}
    placed = g4placement.volumes({"volumes": [volume]})
    geometry = {"volumes": [volume], "interfaces": stated(placed)}
    options = {"backend": backend, "mesh_size": size, "conductivity": 15.0,
               "axis": "x", "cells": 3,
               "executable": os.path.join(ROOT, "tools", "solvers", "calculix",
                                          "ccx_static.exe"),
               "boundary": {"Bar#1": {"bottom": 400.0}, "Bar#2": {},
                            "Bar#3": {"bottom": 300.0}}}
    adapter = g4engine.make_adapter("meshfem", "probe", options)
    bodies = ("Bar#1", "Bar#2", "Bar#3")
    request = g4engine.Request([(q, b) for b in bodies
                                for q in ("temperature", "energy_balance")], [],
                               geometry=geometry).to_dict()
    request["inputs"] = {"heat_source": {b: 0.0 for b in bodies},
                         "temperature": {b: 300.0 for b in bodies}}
    folder = tempfile.mkdtemp(prefix="bars_")
    try:
        return g4native.solve_meshfem(request, adapter.options(), Path(folder))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@unittest.skipUnless(has_gmsh(), "gmsh is not installed in this interpreter")
class ABodysOwnAccountIsByItsOwnElements(unittest.TestCase):
    """Review 8, B3 - Gate's decision (a). Among bodies solved as one, a body's
    `energy_balance` takes what leaves its held faces from its OWN elements, K
    T of its own tetrahedra at their nodes, as it takes what crosses its shared
    faces; the whole's stays the one operator's reactions, exact by
    construction. Three bars in a row, the end bars' bottoms held: Bar#1's
    held bottom meets the face it shares with Bar#2, and the whole's reaction
    there had credited Bar#2's elements' draw on that edge to Bar#1 - 86 % of
    its 0.447 at 2 mm. What is left is the one-sided gradient's own miss."""

    @classmethod
    def setUpClass(cls):
        cls.answer = bars_solved(0.002)

    def held_and_across(self, answer, body):
        """(W out through its held bottom, W out across its shared face), as
        its note gives them - both by its own elements."""
        (said,) = [line for line in answer["log"] if line.startswith(f"{body}:")
                   and "own elements" in line]
        held = float(said.split("out through its held faces bottom ")[1]
                     .split(" W")[0])
        across = float(said.split("across Bar#1|Bar#2 ")[1].split(" W")[0])
        return held, across

    def test_the_held_face_is_counted_by_its_own_elements_alone(self):
        # counted again from Bar#1's own mesh and nothing else - its own part
        # of the one mesh, K T of its tetrahedra at its bottom's nodes, the
        # nodes it shares with Bar#2 left to the face they share: taking every
        # other body's conductivity out of the one operator is that and no more
        import numpy
        import g4fem
        from g4meshfield import MeshField
        field = MeshField.from_dict(
            self.answer["mesh_fields"]["temperature"]["Bar#1"])
        solid = g4fem.Solid(field.mesh, label="Bar#1")
        operator = solid.operator(held=("bottom",))
        number = numpy.empty(len(field.mesh.points), dtype=int)
        number[numpy.array(operator.places, dtype=int)] = numpy.arange(
            len(operator.places))
        values = [field.values[i] for i in operator.places[:operator.states]]
        shared = number[numpy.array(solid.face("Bar#1|Bar#2")[0], dtype=int)]
        alone = -operator.face_flows(15.0, values, held={"bottom": 400.0},
                                     leave_out=shared)["bottom"]
        held, _across = self.held_and_across(self.answer, "Bar#1")
        self.assertAlmostEqual(held, alone, delta=1e-5 * abs(alone))
        # and the edge is where the whole's reaction had differed from it
        everything = -operator.face_flows(15.0, values,
                                          held={"bottom": 400.0})["bottom"]
        self.assertGreater(abs(everything - alone), 0.1 * abs(alone))

    def test_what_is_left_is_the_gradients_miss_alone(self):
        import g4native
        held, across = self.held_and_across(self.answer, "Bar#1")
        published = self.answer["values"]["energy_balance"]["Bar#1"]
        want, _scale = g4native.energy_balance(0.0, [-held, -across])
        self.assertAlmostEqual(published, want, delta=1e-5 * abs(want))
        # Gate's condition, on Reviewer's numbers: (6.278 - 5.652) / 6.278 =
        # 0.0997 at 2 mm, where the whole's reactions had made it 0.447
        self.assertAlmostEqual(published, 0.0997, delta=5e-4)

    def test_the_whole_is_still_exact_by_construction(self):
        (said,) = [line for line in self.answer["log"] if "by construction" in line]
        self.assertLess(abs(float(said.split("a balance of ")[1].split(" ")[0])),
                        1e-12)

    def test_both_backends_count_it_alike(self):
        path = os.path.join(ROOT, "tools", "solvers", "calculix", "ccx_static.exe")
        if not os.path.isfile(path):
            self.skipTest("CalculiX is not installed in this tree")
        theirs = bars_solved(0.002, backend="calculix")
        for body in ("Bar#1", "Bar#2", "Bar#3"):
            with self.subTest(body=body):
                self.assertAlmostEqual(
                    theirs["values"]["energy_balance"][body],
                    self.answer["values"]["energy_balance"][body], delta=1e-4)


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
        # Piece 2, M1: the body panel took Edit shape's place. Old -> new:
        #   the dialog was handed Cell -> the panel edits Cell (its _target);
        #   the log said "editing Cell, which places them all" -> the panel says
        #   Cell#2 is one of the 3 bodies Cell's rule places and a change here
        #   changes them all; the rename and every instance's matter: as before.
        workspace = self.workspace()
        matter = {n: r.mixture for n, r in workspace.spec.regions.items()}
        self.pick(workspace, "Cell#2")
        workspace.body_panel.show("Cell#2")
        _index, volume, placed = workspace.body_panel._target()
        self.assertEqual((volume["name"], placed), ("Cell", "Cell#2"))
        self.assertIn("repeat", volume)
        self.assertNotIn("instance_turn", volume)
        said = " ".join(w.cget("text") for w in workspace.body_panel.inner.winfo_children()
                        if w.winfo_class() == "TLabel")
        self.assertIn("Cell#2 is one of the 3 bodies Cell's rule places", said)
        self.assertIn("a change here changes them all", said)
        self.assertTrue(workspace.body_panel.commit("name", "Box"))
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

    def test_the_drawing_ghosts_only_an_instance_without_matter(self):
        # review 9, D4: it had ghosted a repeat only where none of its bodies
        # held matter
        from unittest.mock import patch
        workspace = self.workspace()
        shown = []
        with patch.object(workspace.geo_preview, "show",
                          side_effect=lambda config, colours=None:
                          shown.append((config, colours))):
            workspace._draw_geometry()
            workspace.spec.regions["Cell#2"].mixture = None
            workspace._draw_geometry()
        (held, none), (one_empty, ghosted) = shown
        self.assertEqual(none, {})
        self.assertEqual(ghosted, {"Cell#2": "0.30 0.34 0.40 0.18"})
        for config in (held, one_empty):
            self.assertNotIn("color", g4placement.described(config)[0])

    def test_the_combine_door_leaves_a_repeated_body_out_and_says_so(self):
        # review 9, D3: the door offered the description as one operand
        from unittest.mock import patch
        workspace = self.workspace()
        with patch("g4spatialpage.messagebox.showinfo") as said, \
                patch("g4cadui.CombineDialog",
                      side_effect=AssertionError("offered a repeated body")):
            workspace._combine()
        words = said.call_args[0][1]
        self.assertIn("Combining takes two bodies", words)
        self.assertIn("Cell (grid) is repeated by a rule, and a body made of "
                      "others takes each operand once", words)
        self.assertTrue([line for line in self.root.logged
                         if line.startswith("Combine: Cell (grid)")])


class TheResultsPageTintsEachInstance(unittest.TestCase):
    """Review 9, D4: the results page tinted and ghosted by the written list's
    names, and a repeat's bodies are not written - every tube of the bank was
    drawn ghosted. Each placed body is tinted by its own value and ghosted
    only where it holds no matter itself, through the preview's colours by a
    placed body's name (Gate: no mean)."""

    class Recorded:
        def __init__(self, values):
            self.data = {f"model.temperature@{body}": [(0.0, value)]
                         for body, value in values.items()}

        def at(self, name, time):
            return self.data[name][-1][1]

    def shown(self, spec, quantity, values):
        from types import SimpleNamespace
        import g4catalog
        import g4interview
        drawn, scale = [], []
        page = SimpleNamespace(
            result=self.Recorded(values), _result_time=1.0,
            result_time_label=SimpleNamespace(configure=lambda **k: None),
            result_plot=SimpleNamespace(set_marker=lambda t: None),
            spec=lambda: spec, view=lambda: g4catalog.SystemView(spec),
            field_var=SimpleNamespace(get=lambda: quantity),
            result_preview=SimpleNamespace(
                show=lambda config, colours=None: drawn.append(
                    (config, colours))),
            field_scale=SimpleNamespace(configure=lambda **k: scale.append(
                k.get("text", ""))),
            _move_fields=lambda: None)
        g4interview.SystemFlow._show_moment(page, 1.0)
        config, colours = drawn[-1]
        (written,) = g4placement.described(config)
        self.assertNotIn("color", written)      # nothing written is coloured
        return config, colours, scale[-1]

    def test_tinted_by_a_field_each_body_by_its_own_value(self):
        import g4preview
        import g4sysui
        spec = cells()
        config, colours, scale = self.shown(
            spec, "temperature", {"Cell#1": 300.0, "Cell#2": 310.0,
                                  "Cell#3": 320.0})
        self.assertEqual(colours, {"Cell#1": g4sysui.ramp_colour(0.0),
                                   "Cell#2": g4sysui.ramp_colour(0.5),
                                   "Cell#3": g4sysui.ramp_colour(1.0)})
        self.assertEqual(len(set(colours.values())), 3)
        self.assertTrue(scale.startswith("temperature: 300 to 320 K"), scale)
        self.assertNotIn("mean", scale)
        # and the preview paints each placed body in its own
        drawn = {shape["name"]: shape["color"] for shape in
                 g4preview.compute_scene(config, colours)["shapes"]}
        self.assertEqual(drawn, {name: g4preview.parse_color(colour)
                                 for name, colour in colours.items()})

    def test_a_body_with_no_value_is_ghosted_and_its_neighbours_are_not(self):
        spec = cells()
        _config, colours, _scale = self.shown(
            spec, "temperature", {"Cell#1": 300.0, "Cell#3": 320.0})
        self.assertEqual(colours["Cell#2"], "0.30 0.34 0.40 0.18")
        self.assertNotEqual(colours["Cell#1"], "0.30 0.34 0.40 0.18")

    def test_untinted_only_an_instance_without_matter_is_ghosted(self):
        spec = cells()
        _config, colours, _scale = self.shown(spec, "(nothing)", {})
        self.assertEqual(colours, {})                           # drawn as written
        spec.regions["Cell#1"].mixture = None
        spec.regions["Cell#2"].mixture = None
        _config, colours, _scale = self.shown(spec, "(nothing)", {})
        self.assertEqual(colours, {"Cell#1": "0.30 0.34 0.40 0.18",
                                   "Cell#2": "0.30 0.34 0.40 0.18"})


def connected(study_file, connection, entry=None):
    """The study at `study_file` with its one engine's connection replaced by
    `connection`, written outside the tree, and its study entry's settings
    replaced by `entry` - the connection's paths to the solver's Python and
    executable read as the shipped files read them (review 8, V1's way)."""
    import json
    import tempfile
    import g4study
    connection = dict(connection)
    for key in ("python", "executable"):
        if isinstance(connection.get(key), str) \
                and not os.path.isabs(connection[key]):
            connection[key] = os.path.normpath(os.path.join(
                ROOT, "examples", "engines", connection[key]))
    folder = tempfile.mkdtemp(prefix="review8_")
    path = os.path.join(folder, "connection.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(connection, handle)
    study = g4study.Study.load(os.path.join(ROOT, study_file))
    (use,) = study.engine_uses
    use.params = dict(entry or {}, config=path,
                      workdir=use.params.get("workdir", "tests/meshfem_runs"))
    return study


def shipped(name):
    import json
    with open(os.path.join(ROOT, "examples", "engines", name),
              encoding="utf-8") as handle:
        return json.load(handle)


def problems_of(study):
    import g4compile
    return g4compile.compile_study(study, study.spec()).problems


class AnEngineSettingIsReadAsTheEngineReadsIt(unittest.TestCase):
    """Review 8, B1: the one rule for a name read a `boundary`'s every key as a
    body - so a connection stating one body's faces, the form
    ENGINE_INTEGRATIONS shows, was refused as "no body called side" - and read
    connection settings the study overrides. Each setting is read once, where
    it is in effect, in the form the bridge that runs declares it reads it in;
    a boundary is kept by body or not by the one test its every reader asks."""

    FACES = {"mesh_size": 0.0009, "conductivity": 3.0, "where": ["Fuel"],
             "boundary": {"side": 900.0}, "axis": "r", "cells": 8}

    def test_the_integration_guides_own_example_connection_compiles(self):
        self.assertEqual(problems_of(connected(
            "examples/engines/meshfem_study.json", self.FACES)), [])

    def test_the_same_kept_by_body_compiles_as_it_did(self):
        by_body = dict(self.FACES, boundary={"Fuel": {"side": 900.0}})
        self.assertEqual(problems_of(connected(
            "examples/engines/meshfem_study.json", by_body)), [])

    def test_a_part_whose_connection_states_its_faces_compiles(self):
        tube = dict(shipped("tube_part_meshfem.json"),
                    boundary={"bore": 600.0, "skin": 400.0})
        self.assertEqual(problems_of(connected(
            "examples/engines/tube_part_study.json", tube)), [])

    def test_the_faces_form_names_the_body_its_where_names_and_no_face(self):
        study = connected("examples/engines/meshfem_study.json", self.FACES)
        self.assertEqual([name for _what, name in study.stated_bodies()
                          if _what.startswith("the engine")], ["Fuel"])

    def test_a_study_entry_over_a_faces_form_connection_is_what_is_read(self):
        # what the engine page writes when it is saved: the body-keyed form,
        # in the study's entry, over the connection's own
        study = connected("examples/engines/meshfem_study.json", self.FACES,
                          entry={"boundary": {"Fuel": {"side": 900.0}}})
        self.assertEqual(problems_of(study), [])

    def test_a_connection_setting_the_study_overrides_names_nothing(self):
        # the wall stated in its entry, over a connection written for Fuel
        wall = shipped("wall_meshfem.json")
        entry = {key: wall[key] for key in ("where", "boundary", "conductivity",
                                            "mesh_size", "backend")}
        study = connected("examples/engines/wall_study.json",
                          shipped("meshfem.json"), entry=entry)
        self.assertEqual(problems_of(study), [])
        self.assertNotIn("Fuel", [n for _w, n in study.stated_bodies()])

    def test_a_setting_kept_by_the_repeated_bodys_own_name_is_still_refused(self):
        import g4study
        study = g4study.Study.load(os.path.join(
            ROOT, "examples", "engines", "tube_bank_study.json"))
        study.engine_uses[0].params["boundary"] = {
            "Tube": {"bore": 500.0, "skin": 400.0}}
        (said,) = problems_of(study)
        self.assertIn("the engine engine:meshfem:per_step (its study entry's "
                      "boundary) names Tube, which a rule repeats 9 times", said)
        self.assertIn("Tube#1, Tube#2, Tube#3 .. Tube#9", said)

    def test_a_table_standing_in_for_an_engine_reads_no_boundary(self):
        # the settings are read by the adapter that will run: a table reads a
        # table, and a boundary beside it names nothing it reads
        import g4study
        use = g4study.EngineUse(engine="meshfem", params={
            "path": "x.csv", "boundary": {"Ghost": {"side": 1.0}}})
        self.assertEqual(use.bodies_named(), [])
        use.params.pop("path")
        self.assertEqual(use.bodies_named(), [("boundary", ["Ghost"])])

    def test_every_reader_of_the_key_asks_the_one_test(self):
        # a test reads the source for any copy of the test itself
        import test_placement
        copies = []
        for path in test_placement.production_files():
            with open(path, encoding="utf-8") as handle:
                for number, line in enumerate(handle, start=1):
                    if '{"input", "region"}' in line or "{'input', 'region'}" in line:
                        copies.append(f"{os.path.basename(path)}:{number}")
        self.assertEqual(len(copies), 1, copies)
        self.assertTrue(copies[0].startswith("g4native.py:"), copies)
        import inspect
        import g4native
        self.assertIn('{"input", "region"}',
                      inspect.getsource(g4native.boundary_by_body))

    def test_a_mixed_boundary_is_refused_in_one_wording(self):
        import g4native
        mixed = {"Fuel": {"side": 900.0}, "side": 800.0}
        with self.assertRaises(ValueError) as caught:
            g4native.boundary_by_body(mixed)
        self.assertIn("mixes per-body entries with bare faces",
                      str(caught.exception))
        with self.assertRaises(ValueError):
            g4native._boundary_for(mixed, "Fuel")
        self.assertEqual(g4native._boundary_bodies(mixed), [])


class EveryMapAnEngineKeysByBodyIsHeldToTheOneRule(unittest.TestCase):
    """Review 8, B7: a connection's other per-body maps were outside the one
    rule - `edge_precedence` keyed by a repeated body's own name gave every
    instance none, silently, and `conductivity` so keyed was refused only in
    the worker, at run time. Each bridge declares what it reads by body."""

    def test_the_tube_bank_with_both_maps_kept_by_the_description(self):
        import g4study
        study = g4study.Study.load(os.path.join(
            ROOT, "examples", "engines", "tube_bank_study.json"))
        study.engine_uses[0].params["conductivity"] = {"Tube": 16.0}
        study.engine_uses[0].params["edge_precedence"] = {"Tube": ["bore", "skin"]}
        (said,) = problems_of(study)
        self.assertIn("(its study entry's edge_precedence) and the engine "
                      "engine:meshfem:per_step (its study entry's conductivity) "
                      "name Tube, which a rule repeats 9 times", said)

    def test_each_bridge_declares_what_it_reads_by_body(self):
        import g4engine
        declared = {engine: sorted(g4engine.adapter_class(engine, {}).BY_BODY)
                    for engine in ("meshfem", "openmc", "thermo", "fem", "cfd",
                                   "cantera")}
        self.assertEqual(declared, {
            # a free expansion's four constants, by body as the conductivity
            # is (stage 8, M1a); a transient body's film and loss (M3-6's G3);
            # a stated draw through a face (stage 9 M3 HP-4 piece 2, dc24549)
            # and the one stated change of the sink, after (piece 4, 5b29bb6);
            # an expansion table's zero, by body as the expansion (M5 P-9's
            # expansion_zero, a2fcd4f; declared by the four groups' (2b))
            "meshfem": ["after", "boundary", "conductivity", "draw",
                        "edge_precedence", "expansion", "expansion_reference",
                        "expansion_zero", "film", "loss", "poisson_ratio",
                        "where", "youngs_modulus"],
            "openmc": ["regions", "where"],
            "thermo": ["regions", "where"],
            "fem": ["origin", "outputs", "where"],
            "cfd": ["origin", "outputs", "where"],
            "cantera": ["where"]})

    def test_a_map_that_names_a_stranger_is_refused_by_the_one_rule(self):
        import g4study
        spec = cells()
        for engine, key, value in (
                ("openmc", "regions", {"Ghost": {"material_id": 1}}),
                ("fem", "origin", {"Ghost": [0, 0, 0]}),
                ("fem", "outputs", {"stress_vm": {"Ghost": {"set": "EALL"}}}),
                ("meshfem", "conductivity", {"Cell#1": 15.0, "Ghost": 3.0})):
            with self.subTest(engine=engine, key=key):
                study = g4study.Study("strangers")
                study.engine_uses = [g4study.EngineUse(engine=engine,
                                                       params={key: value})]
                said = g4study.names_refused(study, spec.config)
                self.assertIn(f"(its study entry's {key}) names Ghost, and there "
                              f"is no body called that", said)

    def test_one_statement_for_every_body_names_none(self):
        import g4study
        use = g4study.EngineUse(engine="meshfem", params={
            "conductivity": 15.0, "edge_precedence": ["bore", "skin"],
            "boundary": {"bore": 500.0}})
        self.assertEqual(use.bodies_named(), [])

    # A setting read by a body's name, the ways the bridges' readers read one:
    # indexed by the body, looked up by it, or held in a name that is.
    BODY = r'(?:region|body|r|name|body\["name"\])'
    READS = (r'options\["(\w+)"\](?:\[\w+\])?\[' + BODY + r'\]',
             r'\(options\.get\("(\w+)"\) or \{\}\)\.get\(' + BODY + r'\)',
             r'_boundary_for\(options(?:\["|\.get\(")(\w+)"')

    def read_by_body(self, source):
        """Every setting `source` reads by a body's name, function by function."""
        import re
        found = set()
        for chunk in re.split(r"\n(?=def |class |    def )", source):
            for pattern in self.READS:
                found |= set(re.findall(pattern, chunk))
            for held, key in re.findall(
                    r'(\w+) = options(?:\["|\.get\(")(\w+)"', chunk):
                if re.search(rf'\b{held}(?:\[|\.get\(){self.BODY}[\])]', chunk):
                    found.add(key)
        return found

    def test_every_setting_a_bridge_reads_by_body_is_declared(self):
        # listed from the engines' own readers (Gate, on B7): the scan reads
        # the workers as they read a setting, and whatever it finds must be in
        # some bridge's declaration - so a map read by body cannot be added to
        # a worker without the one rule hearing of it
        import g4native
        with open(g4native.__file__, encoding="utf-8") as handle:
            source = handle.read()
        found = self.read_by_body(source)
        declared = set()
        for bridge in set(g4native.NATIVE.values()):
            declared |= set(bridge.BY_BODY)
        self.assertLessEqual({"boundary", "conductivity", "edge_precedence",
                              "regions", "outputs", "origin"}, found)
        self.assertEqual(sorted(found - declared), [])

    def test_the_scan_finds_a_read_planted_in_it(self):
        # a zero from a scan is vacuous until a planted hit is found
        planted = ("\ndef heat_for(options, region):\n"
                   "    return options[\"heat_map\"][region]\n"
                   "\ndef _other(options, body):\n"
                   "    table = options.get(\"films\") or {}\n"
                   "    return table.get(body)\n")
        self.assertEqual(self.read_by_body(planted), {"heat_map", "films"})


class AFilmAndALossAreHeldToTheOneRule(unittest.TestCase):
    """Stage 8, M3-6's G3: meshfem reads `film` (through `_boundary_for`) and `loss` by a body's name (`films_for`,
    M3-3 and M3-4), and no bridge declared either in BY_BODY - the one table `g4study.EngineUse.bodies_named` reads - so
    a film or a loss kept by a body was held to the one rule by nothing. One stated key, one reading: the rule reads
    each by the test the worker reads it with."""

    LOSS = {"watts": 30.0, "at": 900.0, "surroundings": 300.0}

    def test_a_film_or_a_loss_naming_a_stranger_is_refused(self):
        import g4study
        spec = cells()
        for key, value in (("film", {"Ghost": {"z+": [10.0, 300.0]}}),
                           ("loss", {"Ghost": dict(self.LOSS, faces=["z+"])})):
            with self.subTest(key=key):
                study = g4study.Study("strangers")
                study.engine_uses = [g4study.EngineUse(engine="meshfem", params={key: value})]
                said = g4study.names_refused(study, spec.config)
                self.assertIn(f"(its study entry's {key}) names Ghost, and there "
                              f"is no body called that", said)

    def test_one_bodys_film_and_loss_name_no_body(self):
        # the sealed rows' shape: a film by its faces, a loss by its four keys - the body is the `where`
        import g4study
        use = g4study.EngineUse(engine="meshfem", params={
            "film": {"outer": [10.0, 300.0]},
            "loss": dict(self.LOSS, faces=["z-", "z+"])})
        self.assertEqual(use.bodies_named(), [])

    def test_a_film_or_a_loss_kept_by_the_repeated_bodys_own_name_is_refused(self):
        import g4study
        for key, value in (("film", {"Tube": {"skin": [10.0, 300.0]}}),
                           ("loss", {"Tube": dict(self.LOSS, faces=["skin"])})):
            with self.subTest(key=key):
                study = g4study.Study.load(os.path.join(
                    ROOT, "examples", "engines", "tube_bank_study.json"))
                study.engine_uses[0].params[key] = value
                (said,) = problems_of(study)
                self.assertIn(f"the engine engine:meshfem:per_step (its study entry's "
                              f"{key}) names Tube, which a rule repeats 9 times", said)
                self.assertIn("Tube#1, Tube#2, Tube#3 .. Tube#9", said)

    def test_a_loss_that_mixes_the_two_is_refused_in_its_words(self):
        import g4native
        mixed = dict(self.LOSS, faces=["z+"], Fuel=dict(self.LOSS, faces=["z+"]))
        with self.assertRaises(ValueError) as caught:
            g4native.loss_by_body(mixed)
        self.assertIn("loss mixes per-body entries with one body's watts", str(caught.exception))
        # the worker asks the same test, before it reads a face
        with self.assertRaises(ValueError) as worker:
            g4native.films_for({"loss": mixed}, "Fuel", None)
        self.assertEqual(str(worker.exception), str(caught.exception))
        self.assertTrue(g4native.loss_by_body({"Fuel": dict(self.LOSS, faces=["z+"])}))
        self.assertFalse(g4native.loss_by_body(dict(self.LOSS, faces=["z+"])))


class ANameWrittenWithTheMarkIsRefused(unittest.TestCase):
    """Review 8, B2: `#` was refused only in a repeated body's own name, so a
    written `Tube#2` beside a repeated `Tube` placed two bodies of one name -
    and the motion refusal's advice, and the volume dialog, led there."""

    def test_a_written_tube_2_beside_a_repeated_tube(self):
        config = one(kind="grid", counts=[3, 1, 1], pitch=[3.0, 0.0, 0.0])
        config["volumes"].append({"name": "Tube#2", "pos": {"y": 20.0}})
        for read in (g4placement.volumes, g4placement.names,
                     g4placement.instance_table):
            with self.subTest(reader=read.__name__):
                with self.assertRaises(g4placement.PlacementError) as caught:
                    read(config)
                self.assertTrue(str(caught.exception).startswith(
                    "Tube#2: a body's name may not hold '#'"), caught.exception)

    def test_with_no_rule_anywhere(self):
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes({"volumes": [{"name": "A#1"}]})
        self.assertIn("A#1: a body's name may not hold '#'", str(caught.exception))

    def test_it_is_refused_at_compile_in_its_own_words(self):
        spec = cells()
        study, spec = heated("Cell#1", spec)
        g4placement.described(spec.config).append(
            dict(g4placement.described(spec.config)[0], name="Rod#1",
                 repeat=None))
        import g4compile
        problems = g4compile.compile_study(study, spec).problems
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith(
            "Rod#1: a body's name may not hold '#'"), problems)

    def test_the_generator_says_it_rather_than_raising(self):
        import g4gen
        config = g4gen.default_config()
        config["volumes"] = [{"name": "A#1", "shape": "box", "unit": "cm",
                              "params": {"half_x": 1, "half_y": 1, "half_z": 1},
                              "material": "G4_Fe", "mother": "World"}]
        for writes in (True, False):
            with self.subTest(writes=writes):
                errors = g4gen._validate(config, writes=writes)
                self.assertTrue([e for e in errors if e.startswith(
                    "A#1: a body's name may not hold '#'")], errors)

    def test_the_builders_preview_says_it_rather_than_raising(self):
        # every reader of the placed bodies refuses it now, the Geant4
        # builder's drawing among them: it says so where it would have drawn
        import test_cad_gui
        from unittest.mock import patch
        import g4gen
        import g4preview
        root = test_cad_gui.tk_root()
        if root is None:
            self.skipTest("no display")
        preview = g4preview.GeometryPreview(root, root.fonts)
        self.addCleanup(preview.destroy)
        config = g4gen.default_config()
        config["volumes"] = [{"name": "Det#1", "shape": "box", "unit": "cm",
                              "params": {"half_x": 1, "half_y": 1, "half_z": 1},
                              "material": "G4_Fe", "mother": "World",
                              "pos": {"x": 0, "y": 0, "z": 0}, "pos_unit": "cm"}]
        with patch.object(preview, "winfo_width", return_value=400), \
                patch.object(preview, "winfo_height", return_value=300):
            preview.show(config)
        said = [preview.itemcget(item, "text") for item in preview.find_all()
                if preview.type(item) == "text"]
        self.assertTrue([text for text in said if
                         "Det#1: a body's name may not hold '#'" in text], said)

    def test_the_motion_refusal_asks_for_a_name_of_ones_own(self):
        spec = cells()
        (said,) = spec.motion_refusals([spec.regions["Cell#3"]])
        self.assertIn("write it out as a body of its own, under a name "
                      "without #", said)
        self.assertNotIn("Write Cell#3 out", said)

    def test_the_volume_dialog_refuses_it(self):
        import test_cad_gui
        from unittest.mock import patch
        import app
        root = test_cad_gui.tk_root()
        if root is None:
            self.skipTest("no display")
        dialog = app.VolumeDialog(root, ["Tube"], ["G4_Fe", "G4_Cu"])
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        dialog.name_var.set("Tube#3")
        with patch("app.messagebox.showerror") as said:
            dialog._on_save()
        self.assertIsNone(dialog.result)
        self.assertIn("Tube#3: a body's name may not hold '#'",
                      said.call_args[0][1])
        dialog.name_var.set("Tube_3")
        dialog._on_save()
        self.assertEqual(dialog.result["name"], "Tube_3")

    def test_the_layered_shape_dialog_refuses_a_prefix_that_holds_it(self):
        import test_cad_gui
        from unittest.mock import patch
        import app
        root = test_cad_gui.tk_root()
        if root is None:
            self.skipTest("no display")
        dialog = app.LayeredShapeDialog(root, ["G4_Fe"])
        self.addCleanup(lambda: dialog.winfo_exists() and dialog.destroy())
        dialog.prefix_var.set("Shell#")
        dialog.layers = [{"thickness": 1.0, "material": "G4_Fe",
                          "color": "0.5 0.5 0.5 0.4", "sensitive": False}]
        with patch("app.messagebox.showerror") as said:
            dialog._on_save()
        self.assertIsNone(dialog.result)
        self.assertIn("Shell#_L1: a body's name may not hold '#'",
                      said.call_args[0][1])


class ARuleSaysWhichBodyWroteIt(unittest.TestCase):
    """Review 8, B5 (Gate's C13, "refused by name"): six of a rule's seven
    refusals said "its repeat ..." and no name - beside a second rule, a
    person had nothing to go on."""

    BAD = (("a ring with no axis", {"kind": "ring", "count": 4, "radius": 0.1}),
           ("a ring of radius 0", {"kind": "ring", "count": 4, "radius": 0,
                                   "axis": "z"}),
           ("a ring of count 0", {"kind": "ring", "count": 0, "radius": 0.1,
                                  "axis": "z"}),
           ("a grid at a pitch of 0", {"kind": "grid", "counts": [3, 1, 1],
                                       "pitch": [0.0, 0.0, 0.0]}),
           ("a grid of counts [3, 3]", {"kind": "grid", "counts": [3, 3],
                                        "pitch": [0.1, 0.1, 0.1]}),
           ("a list of no places", {"kind": "list", "places": []}),
           ("a list place with no pos", {"kind": "list", "places": [{}]}),
           ("a kind nobody places", {"kind": "spiral"}))

    def test_every_refusal_of_a_rule_names_its_body(self):
        good = {"name": "Rod", "pos": {"x": 50.0},
                "repeat": {"kind": "grid", "counts": [2, 1, 1],
                           "pitch": [10.0, 0.0, 0.0]}}
        for label, rule in self.BAD:
            with self.subTest(rule=label):
                with self.assertRaises(g4placement.PlacementError) as caught:
                    g4placement.volumes({"volumes": [
                        good, {"name": "Pipe", "repeat": rule}]})
                said = str(caught.exception)
                self.assertTrue(said.startswith("Pipe: its repeat"), said)
                self.assertEqual(said.count("Pipe:"), 1, said)

    def test_a_list_place_says_which_place(self):
        with self.assertRaises(g4placement.PlacementError) as caught:
            g4placement.volumes({"volumes": [{"name": "Pipe", "repeat": {
                "kind": "list", "places": [{"pos": [0, 0, 0]}, {"pos": [1]}]}}]})
        self.assertIn("Pipe: its repeat's place 2's pos is [1]",
                      str(caught.exception))


class AStatedZeroOnAMotherIsNoTurn(unittest.TestCase):
    """Review 8, B4: A1's one reading, one level up - the mesher's walk up the
    mother chain asked whether a turn was PRESENT, so a child of a mother whose
    turn was stated and zeroed was refused for a turn nobody made."""

    ZEROS = ({"axis": [0, 0, 1], "angle": 0}, {"axis": [0, 0, 0], "angle": 0},
             {"angle": 0})

    def family(self, turn):
        mother = {"name": "M", "shape": "box", "unit": "m", "pos_unit": "m",
                  "params": {"half_x": 0.1, "half_y": 0.1, "half_z": 0.1},
                  "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "rotation": turn}
        child = {"name": "C", "shape": "box", "unit": "m", "pos_unit": "m",
                 "mother": "M", "params": {"half_x": 0.01, "half_y": 0.01,
                                           "half_z": 0.01},
                 "pos": {"x": 0.02, "y": 0.0, "z": 0.0}}
        return mother, child

    def test_the_child_is_placed_where_every_other_reader_says(self):
        import g4cad
        for turn in self.ZEROS:
            with self.subTest(turn=turn):
                mother, child = self.family(turn)
                self.assertFalse(g4placement.turned(mother))
                _r, origin = g4cad.placement(child, {"M": mother, "C": child})
                self.assertEqual(origin, (0.02, 0.0, 0.0))

    def test_a_mother_turned_indeed_is_still_refused(self):
        import g4cad
        mother, child = self.family({"axis": [0, 0, 1], "angle": 90})
        with self.assertRaises(g4cad.CadError) as caught:
            g4cad.placement(child, {"M": mother, "C": child})
        self.assertIn("its mother M is turned", str(caught.exception))

    def test_the_child_meshes(self):
        if not has_gmsh():
            self.skipTest("gmsh is not installed here")
        import g4volmesh
        mother, child = self.family({"axis": [0, 0, 0], "angle": 0})
        body = g4volmesh.meshed_alone(child, [mother, child], [])
        body.mesh(size=0.01)
        self.assertGreater(len(body.nodes), 0)


class TheDoorInWordsIsNotTheGenerator(unittest.TestCase):
    """Review 8, B8: the "describe it in words" door checked a proposal with the
    Geant4 generator's own validator, whose refusal of a repeat - and of a
    turn, and of a CAD part, the generator's too - discarded every change to a
    geometry holding one. The door asks what is wrong with the geometry, and
    says of an instance that it is one of its description's."""

    TEXT = "make the plate 3 cm thick"

    def spec_with(self, other):
        import g4gen
        import g4regions
        config = g4gen.default_config()
        config["volumes"] = [
            {"name": "Plate", "shape": "box", "unit": "m", "pos_unit": "m",
             "params": {"half_x": 0.01, "half_y": 0.01, "half_z": 0.01},
             "pos": {"x": 0.0, "y": 0.0, "z": 0.2}, "material": "G4_Al",
             "mother": "World"}, other]
        return g4regions.SystemSpec.from_config(config)

    def cell(self, **extra):
        return dict({"name": "Cell", "shape": "box", "unit": "m",
                     "pos_unit": "m", "params": {"half_x": 0.01, "half_y": 0.01,
                                                 "half_z": 0.01},
                     "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "material": "G4_Al",
                     "mother": "World"}, **extra)

    def edit(self, spec, target):
        import g4modeldraft
        draft = g4modeldraft.ModelDraft()
        g4modeldraft._apply_operations(spec, [
            {"op": "edit", "target": target, "evidence": self.TEXT,
             "volume": {"params": {"half_z": 0.015}}}], self.TEXT, draft)
        return draft

    def test_an_edit_beside_a_repeat_a_turn_or_a_part_is_kept(self):
        for label, other in (
                ("a repeat", self.cell(repeat={"kind": "grid",
                                               "counts": [3, 1, 1],
                                               "pitch": [0.05, 0.0, 0.0]})),
                ("a turn", self.cell(rotation={"axis": [0, 0, 1],
                                               "angle": 90})),
                ("a part", self.cell(shape="cad", params={"file": "x.step"}))):
            with self.subTest(beside=label):
                draft = self.edit(self.spec_with(other), "Plate")
                self.assertEqual(len(draft.operations), 1,
                                 draft.repairs + draft.warnings)

    def test_an_instance_is_said_to_be_one_of_its_descriptions(self):
        spec = self.spec_with(self.cell(repeat={
            "kind": "grid", "counts": [3, 1, 1], "pitch": [0.05, 0.0, 0.0]}))
        for target, words in (
                ("Cell#2", "it is one of the 3 bodies Cell's rule places"),
                ("Cell", "it is the description a rule repeats 3 times, "
                         "not a body")):
            with self.subTest(target=target):
                draft = self.edit(spec, target)
                self.assertEqual(draft.operations, [])
                (said,) = [r for r in draft.repairs if r.startswith("Dropped")]
                self.assertIn(f"Dropped edit {target}: {words}", said)
                self.assertIn("Change Cell, which places them all, on the "
                              "Geometry page", said)

    def test_a_new_body_may_not_take_a_descriptions_name(self):
        import g4modeldraft
        spec = self.spec_with(self.cell(repeat={
            "kind": "grid", "counts": [3, 1, 1], "pitch": [0.05, 0.0, 0.0]}))
        draft = g4modeldraft.ModelDraft()
        g4modeldraft._apply_operations(spec, [
            {"op": "add", "target": "Cell", "evidence": self.TEXT,
             "volume": {"shape": "box", "params": {"half_x": 0.01,
                                                   "half_y": 0.01,
                                                   "half_z": 0.01}},
             "contents": {"components": [{"name": "H2O", "fraction": 1.0}]}}],
            self.TEXT, draft)
        self.assertEqual(draft.operations, [])
        self.assertIn("Dropped add Cell: that body already exists.",
                      draft.repairs)

    def test_the_generator_still_refuses_all_three_for_itself(self):
        import g4gen
        for label, other, words in (
                ("a repeat", self.cell(repeat={"kind": "grid",
                                               "counts": [3, 1, 1],
                                               "pitch": [0.05, 0.0, 0.0]}),
                 "is repeated by a rule, and the Geant4 generator"),
                ("a turn", self.cell(rotation={"axis": [0, 0, 1], "angle": 90}),
                 "the Geant4 generator places every body unturned"),
                ("a part", self.cell(shape="cad", params={"file": "x.step"}),
                 "has unsupported shape 'cad'")):
            with self.subTest(other=label):
                config = self.spec_with(other).config
                self.assertTrue([e for e in g4gen._validate(config)
                                 if words in e])
                self.assertFalse([e for e in g4gen._validate(config, writes=False)
                                  if words in e])


class AnInstanceTakesItsDescriptionsMatter(unittest.TestCase):
    """Review 8, B10 (Gate's placement): an instance takes the matter its
    description's own entry states - what fills it, the state it starts in,
    which of its processes run (`g4regions.INHERITED`) - unless the file
    states it for the instance by name, which wins key by key (review 9, D2).
    A held temperature and a motion never: a description's entry stating one
    is refused by name, not dropped. A repeat put on a body that has matter
    leaves every instance with it."""

    def model(self, described, own=None):
        """A study's model: Cell repeated 3, its matter stated on `Cell`, and
        on any instance `own` names."""
        import copy
        spec = cells()
        model = spec.to_dict()
        entry = copy.deepcopy(model["regions"]["Cell#1"])
        entry.update(described)
        model["regions"] = {"Cell": entry}
        for name, stated in (own or {}).items():
            mine = copy.deepcopy(model_entry(spec, name))
            mine.update(stated)
            model["regions"][name] = mine
        return model

    def test_each_instance_takes_the_described_matter_and_a_statement_by_name_wins(self):
        import g4regions
        model = self.model({"temperature": 400.0, "damage": True,
                            "displacement_energy": 25.0},
                           own={"Cell#2": {"temperature": 350.0}})
        spec = g4regions.SystemSpec.from_dict(model)
        for name in ("Cell#1", "Cell#3"):
            with self.subTest(instance=name):
                region = spec.regions[name]
                self.assertIsNotNone(region.mixture)
                self.assertEqual(region.mixture.to_dict(),
                                 spec.regions["Cell#1"].mixture.to_dict())
                self.assertEqual((region.temperature, region.damage,
                                  region.displacement_energy), (400.0, True, 25.0))
        mine = spec.regions["Cell#2"]
        self.assertEqual((mine.temperature, mine.damage, mine.displacement_energy),
                         (350.0, False, 40.0))       # each key its entry states
        self.assertIsNotNone(mine.mixture)

    def test_a_held_temperature_and_a_motion_are_never_taken_and_are_refused(self):
        import g4motion
        import g4regions
        import g4study
        for stated, words in (
                ({"fixed_temperature": True}, "a held temperature"),
                ({"motions": [g4motion.Motion(target="pos.z",
                                              expression="t").to_dict()]},
                 "a motion")):
            with self.subTest(words=words):
                model = self.model(dict(stated, temperature=400.0))
                spec = g4regions.SystemSpec.from_dict(model)
                self.assertTrue(all(not region.fixed_temperature
                                    and not region.motions
                                    and region.temperature == 400.0
                                    for region in spec.regions.values()))
                study = g4study.Study("described")
                study.model = model
                said = g4study.names_refused(study, model["geometry"])
                self.assertIn(f"the model's settings ({words}, which no body a "
                              f"rule places takes from it) names Cell, which a "
                              f"rule repeats 3 times", said)

    def test_a_descriptions_matter_is_no_stray_name(self):
        import g4study
        model = self.model({"temperature": 400.0})
        study = g4study.Study("described")
        study.model = model
        self.assertEqual(g4study.names_refused(study, model["geometry"]), "")
        self.assertNotIn("Cell", [name for _what, name in study.stated_bodies()])

    def test_a_repeat_put_on_a_body_that_has_matter_leaves_each_instance_with_it(self):
        import g4molecule
        import g4regions
        spec = cells()
        (written,) = g4placement.described(spec.config)
        rule = written.pop("repeat")
        spec.sync_regions()                     # one plain body, Cell
        steel = g4molecule.Mixture([(g4molecule.lookup("Fe"), 1)], density=7.9)
        spec.regions["Cell"].mixture = steel
        spec.regions["Cell"].temperature = 450.0
        written["repeat"] = rule
        spec.sync_regions()
        self.assertEqual(sorted(spec.regions), ["Cell#1", "Cell#2", "Cell#3"])
        for region in spec.regions.values():
            self.assertEqual(region.temperature, 450.0)
            self.assertEqual(region.mixture.to_dict(), steel.to_dict())
            self.assertIsNot(region.mixture, steel)      # each its own copy
        self.assertEqual(g4regions.INHERITED,
                         ("mixture", "temperature", "chemistry", "damage",
                          "displacement_energy", "cascade_efficiency",
                          "defect_kinetics", "sink_strength"))

    def test_saved_it_says_what_was_stated_and_reads_back_the_same(self):
        # review 9, D1: the description's entry as the file stated it, an
        # instance's own as stated, and nothing for those that take theirs
        import json
        import g4regions
        model = self.model({"temperature": 400.0},
                           own={"Cell#2": {"temperature": 350.0}})
        spec = g4regions.SystemSpec.from_dict(model)
        saved = json.loads(json.dumps(spec.to_dict()))
        self.assertEqual(sorted(saved["regions"]), ["Cell", "Cell#2"])
        self.assertEqual(saved["regions"]["Cell"], model["regions"]["Cell"])
        self.assertEqual(saved["regions"]["Cell#2"], model["regions"]["Cell#2"])
        again = g4regions.SystemSpec.from_dict(saved)
        self.assertEqual({n: r.to_dict() for n, r in again.regions.items()},
                         {n: r.to_dict() for n, r in spec.regions.items()})

    def test_an_instance_stating_only_its_start_keeps_the_described_matter(self):
        # review 9, D2: what its own entry states wins key by key; it had won
        # whole, and a body stating only where it starts had no matter at all
        import g4regions
        model = self.model({"temperature": 400.0, "damage": True})
        model["regions"]["Cell#3"] = {"temperature": 450.0}
        model["regions"]["Cell#2"] = {"fixed_temperature": True}
        spec = g4regions.SystemSpec.from_dict(model)
        started = spec.regions["Cell#3"]
        self.assertIsNotNone(started.mixture)
        self.assertEqual((started.temperature, started.damage), (450.0, True))
        held = spec.regions["Cell#2"]
        self.assertIsNotNone(held.mixture)
        self.assertEqual((held.temperature, held.fixed_temperature, held.damage),
                         (400.0, True, True))

    def test_a_save_writes_back_what_was_stated_and_what_changed(self):
        # review 9, D1: and the next edit of the rule still reads the matter
        # the file states once
        import json
        import g4regions
        model = self.model({"temperature": 400.0})
        model["regions"]["Cell#3"] = {"temperature": 450.0}
        spec = g4regions.SystemSpec.from_dict(model)
        saved = json.loads(json.dumps(spec.to_dict()))
        self.assertEqual(saved["regions"], {"Cell": model["regions"]["Cell"],
                                            "Cell#3": {"temperature": 450.0}})
        spec.regions["Cell#1"].temperature = 500.0
        saved = json.loads(json.dumps(spec.to_dict()))
        self.assertEqual(saved["regions"]["Cell#1"], {"temperature": 500.0})
        saved["geometry"]["volumes"][0]["repeat"]["counts"] = [4, 1, 1]
        wider = g4regions.SystemSpec.from_dict(saved)
        self.assertEqual(sorted(wider.regions),
                         ["Cell#1", "Cell#2", "Cell#3", "Cell#4"])
        self.assertIsNotNone(wider.regions["Cell#4"].mixture)
        self.assertEqual([wider.regions[f"Cell#{k}"].temperature
                          for k in (1, 2, 3, 4)], [500.0, 400.0, 450.0, 400.0])

    def test_every_region_key_is_in_one_list_or_the_other(self):
        # Gate's guard: what describes the matter inherits, what is done to a
        # body - or is its own - never; a key in neither list would fall
        # through one way or the other without a word
        import glob
        import json
        import g4regions
        self.assertFalse(set(g4regions.INHERITED) & set(g4regions.NOT_INHERITED))
        documents = []
        for path in sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))
                           + glob.glob(os.path.join(ROOT, "examples", "**",
                                                    "*.json"), recursive=True)):
            with open(path, encoding="utf-8") as handle:
                documents.append(json.load(handle))
        found = region_keys(documents)
        self.assertGreaterEqual(len(found), 12)         # the corpus has them all
        self.assertEqual(unlisted(found), [])
        # and what the app itself writes of a region
        self.assertEqual(unlisted(g4regions.Region("A", {"shape": "box"})
                                  .to_dict()), [])

    def test_a_key_in_neither_list_is_caught(self):
        planted = [{"format": "g4study", "model": {"regions": {
            "Cell": {"mixture": None, "temperature": 300.0,
                     "emissivity_override": 0.5}}}},
                   {"format": "g4system-spatial", "regions": {
                       "Cell#2": {"notes": "", "coating": "black"}}}]
        self.assertEqual(unlisted(region_keys(planted)),
                         ["coating", "emissivity_override"])


class ABodyAnEngineNamesHoldsMatter(unittest.TestCase):
    """Review 9, D2 (Gate's placement): a body an engine names - in `where`,
    or in a setting it reads by body - that nothing gives matter is refused by
    name where every compile starts, written or placed by a rule. An engine is
    handed only the bodies that hold matter; measured on 989bfa3, the stage's
    start, such a body written once was compiled, run and left out of the
    solve where the per-body boundary named it and `where` did not, and was
    refused in words saying it was not a body where `where` named it."""

    WALL = os.path.join(ROOT, "examples", "engines", "wall_study.json")
    BANK = os.path.join(ROOT, "examples", "engines", "tube_bank_study.json")

    def emptied(self, path, body, **params):
        """The shipped study with `body`'s matter taken away, `params` over its
        engine's entry, and no goal naming the body - so nothing but the
        engine could say it is gone."""
        import g4study
        study = g4study.Study.load(path)
        study.engine_uses[0].params.update(params)
        study.goals = [g for g in study.goals if body not in g.where]
        spec = study.spec()
        spec.regions[body].mixture = None
        return study, spec

    def refused(self, study, spec):
        import g4compile
        plan = g4compile.compile_study(study, spec)
        self.assertFalse(plan.wired())
        return plan.problems

    def test_a_written_body_the_boundary_names_is_refused_not_left_out(self):
        # on 989bfa3 this compiled, ran, and solved Lower alone
        study, spec = self.emptied(self.WALL, "Upper", where=None)
        self.assertEqual(self.refused(study, spec), [
            "Upper is in engine:meshfem:per_step's boundary and conductivity, "
            "and nothing gives it matter. An engine solves only a body that "
            "holds some, so Upper would be left out of that solve without a "
            "word. Give it a mixture - on the Regions page - or take it out of "
            "boundary and conductivity."])

    def test_a_written_body_where_names_is_refused_saying_why(self):
        # which had been "engine where must list existing region names"
        study, spec = self.emptied(self.WALL, "Upper")
        problems = self.refused(study, spec)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(
            "Upper is in engine:meshfem:per_step's where, boundary and "
            "conductivity, and nothing gives it matter."), problems[0])

    def test_an_instance_with_no_matter_is_refused_pointing_at_its_description(self):
        study, spec = self.emptied(self.BANK, "Tube#3")
        self.assertEqual(self.refused(study, spec), [
            "Tube#3 is in engine:meshfem:per_step's boundary, and nothing gives "
            "it matter. An engine solves only a body that holds some, so Tube#3 "
            "would be left out of that solve without a word. Give it a mixture "
            "- its own, or Tube's, the body the rule repeats, which each of its "
            "instances takes - or take it out of boundary."])

    def test_the_resolver_never_goes_back_on_it(self):
        import g4compile
        study, spec = self.emptied(self.BANK, "Tube#3")
        found = g4compile.refusal(study, spec)
        self.assertEqual(found.kind, "input")
        self.assertIn("Tube#3 is in engine:meshfem:per_step's boundary", found.words)

    def test_a_body_that_holds_matter_passes_and_so_does_one_no_engine_names(self):
        import g4study
        for path in (self.WALL, self.BANK):
            with self.subTest(study=os.path.basename(path)):
                study = g4study.Study.load(path)
                self.assertEqual(g4study.engine_bodies_without_matter(
                    study, study.spec()), "")
        # Upper with no matter, and the engine naming Lower alone
        study, spec = self.emptied(self.WALL, "Upper", where=["Lower"],
                                   boundary={"under": 300.0}, conductivity=15.0)
        self.assertEqual(g4study.engine_bodies_without_matter(study, spec), "")


def region_keys(documents):
    """Every key any region entry holds, in study files and spatial models."""
    found = set()
    for data in documents:
        if not isinstance(data, dict):
            continue
        if data.get("format") == "g4study":
            regions = (data.get("model") or {}).get("regions")
        elif data.get("format") == "g4system-spatial":
            regions = data.get("regions")
        else:
            continue
        for entry in (regions or {}).values() if isinstance(regions, dict) else ():
            if isinstance(entry, dict):
                found |= set(entry)
    return found


def unlisted(keys):
    import g4regions
    return sorted(set(keys) - set(g4regions.INHERITED)
                  - set(g4regions.NOT_INHERITED))


def model_entry(spec, name):
    return spec.to_dict()["regions"][name]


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
