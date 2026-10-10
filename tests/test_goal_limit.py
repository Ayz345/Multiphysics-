"""
Stage 7b, M1c: the limit a goal is judged by - yours where it is stated, else
the one that follows the body's material, else the catalogue's criterion -
asked of one reader, `g4study.goal_limit`, by every module (Gate's C3, and
his answers to M1c's plan line).

    python tests/test_goal_limit.py

Your limit is `Goal.limit = {"sense": "not_above" | "not_below", "value": x}`
in the quantity's catalogue unit; a goal with it stated is judged by it, and
the material's limit and the criterion are shown beside it, not judged, and
said so. A limit that is not one is refused at the compile by name. A share's
level follows the same reader (Gate's Q2).
"""
import copy
import os
import re
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4catalog  # noqa: E402
import g4compile  # noqa: E402
import g4interview  # noqa: E402
import g4reduce  # noqa: E402
import g4study  # noqa: E402
import g4studytypes  # noqa: E402

STUDY_18 = os.path.join(ROOT, "studies", "18_hypersonic.json")
SLAB = os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json")
YOURS = {"sense": "not_above", "value": 400.0}


def study_18(**on_g3):
    """Study 18, its goal g3 (Structure's temperature against melt_generic,
    judged by Aluminium 6061's measured 925 K) changed as asked."""
    study = g4study.Study.load(STUDY_18)
    g3 = next(goal for goal in study.goals if goal.id == "g3")
    for key, value in on_g3.items():
        setattr(g3, key, copy.deepcopy(value))
    return study, g3


def compiled_18(**on_g3):
    study, g3 = study_18(**on_g3)
    plan = g4compile.compile_study(study, study.spec())
    return study, g3, plan


class TheField(unittest.TestCase):
    def test_written_only_when_stated(self):
        goal = g4study.Goal("t", "temperature", ["Slab"], against="melt_generic")
        self.assertNotIn("limit", goal.to_dict())
        goal.limit = dict(YOURS)
        self.assertEqual(goal.to_dict()["limit"], YOURS)
        back = g4study.Goal.from_dict(goal.to_dict())
        self.assertEqual(back.limit, YOURS)
        self.assertEqual(back.to_dict(), goal.to_dict())
        # what the dict holds is the goal's own copy, both ways
        written = goal.to_dict()
        written["limit"]["value"] = 1.0
        self.assertEqual(goal.limit["value"], 400.0)

    def test_no_shipped_goal_states_one(self):
        import glob
        files = (glob.glob(os.path.join(ROOT, "studies", "*.json"))
                 + glob.glob(os.path.join(ROOT, "examples", "engines", "*study*.json")))
        self.assertGreater(len(files), 50)
        for path in files:
            for goal in g4study.Study.load(path).goals:
                self.assertIsNone(goal.limit, path)
                self.assertNotIn("limit", goal.to_dict(), path)

    def test_a_file_that_states_one_reopens_and_resolves_as_stated(self):
        import tempfile
        study, g3 = study_18(limit=YOURS)
        spec = study.spec()
        view = g4catalog.SystemView(spec)
        study.resolve(view)
        once = [goal.to_dict() for goal in study.goals]
        study.resolve(view)
        self.assertEqual([goal.to_dict() for goal in study.goals], once)
        path = os.path.join(tempfile.mkdtemp(prefix="goal_limit_test_"), "s.json")
        study.save(path, spec)
        again = g4study.Study.load(path)
        self.assertEqual([goal.to_dict() for goal in again.goals], once)
        self.assertEqual(next(g for g in again.goals if g.id == "g3").limit, YOURS)


class RefusedByName(unittest.TestCase):
    CASES = (
        ({"value": 400.0}, "states no sense"),
        ({"sense": "under", "value": 400.0}, "'under', which is neither"),
        ({"sense": "not_above"}, "states no value"),
        ({"sense": "not_above", "value": "400"}, "'400', which is not a finite number"),
        ({"sense": "not_above", "value": float("inf")}, "inf, which is not a finite number"),
        ({"sense": "not_above", "value": True}, "True, which is not a finite number"),
        ({"sense": "not_above", "value": 400.0, "unit": "K"}, "holds 'unit'"),
        ([400.0], "limit is [400.0]"),
    )

    def test_each_at_the_compile(self):
        for limit, words in self.CASES:
            with self.subTest(limit=limit):
                _study, g3, plan = compiled_18(limit=limit)
                said = [p for p in plan.problems if "goal 'g3'" in p]
                self.assertTrue(any(words in p for p in said), (words, plan.problems))
                self.assertIsNone(g4study.your_limit(g3))

    def test_a_limit_on_no_quantity(self):
        goal = g4study.Goal("t", "", limit=dict(YOURS), id="x")
        self.assertTrue(any("asks for no quantity" in p for p in g4study.limit_problems(goal)))

    def test_a_sense_the_share_contradicts(self):
        _study, _g3, plan = compiled_18(reduce="fraction_above",
                                        limit={"sense": "not_below", "value": 400.0})
        self.assertTrue(any("goal 'g3' asks for" in p and "not_below" in p
                            for p in plan.problems), plan.problems)
        _study, _g3, plan = compiled_18(reduce="fraction_above", limit=YOURS)
        self.assertFalse(any("limit" in p for p in plan.problems), plan.problems)

    def test_a_sound_one_is_not_refused(self):
        _study, _g3, plan = compiled_18(limit=YOURS)
        self.assertEqual(plan.problems, [])


class TheOrder(unittest.TestCase):
    def test_yours_judges_and_the_others_are_shown(self):
        _study, g3, _plan = compiled_18(limit=YOURS)
        found = g4study.goal_limit(g3)
        self.assertEqual(found.source, "yours")
        self.assertEqual((found.judged.compare, found.judged.value, found.judged.unit),
                         ("max", 400.0, "K"))
        self.assertEqual([s for s, _c in found.shown], ["material", "catalogue"])
        self.assertEqual([c.value for _s, c in found.shown], [925.0, 1700.0])
        self.assertIn("judged by your limit, temperature must stay below 400 K", found.said)
        self.assertIn("shown and not judged: the limit that follows the body's "
                      "material, temperature must stay below 925 K", found.said)
        self.assertIn("the catalogue's criterion melt_generic, temperature must stay "
                      "below 1700 K (a placeholder)", found.said)

    def test_not_below_judges_as_a_minimum(self):
        goal = g4study.Goal("t", "temperature", ["TPS"],
                            limit={"sense": "not_below", "value": 300})
        self.assertEqual(g4study.goal_limit(goal).judged.compare, "min")
        self.assertEqual(g4study.goal_limit(goal).said, "")      # nothing beside it

    def test_without_yours_the_material_then_the_catalogue(self):
        _study, g3, _plan = compiled_18()
        found = g4study.goal_limit(g3)
        self.assertEqual((found.source, found.judged.value), ("material", 925.0))
        self.assertEqual([s for s, _c in found.shown], ["catalogue"])
        self.assertEqual(found.said, "")        # said by the compile's note, as before
        _study, g3 = study_18()                 # not compiled: no material limit set
        self.assertEqual(g4study.goal_limit(g3).source, "catalogue")
        nothing = g4study.Goal("t", "temperature")
        self.assertEqual(g4study.goal_limit(nothing), (None, None, (), ""))

    def test_the_account_says_which_judged(self):
        _study, _g3, plan = compiled_18(limit=YOURS)
        lines = [n for n in plan.notes if n.startswith("goal g3:")]
        self.assertEqual(len(lines), 1, plan.notes)
        self.assertIn("judged by your limit", lines[0])
        # the stand-in note is not also given: it would say the material judges
        self.assertFalse(any("is judged against Aluminium 6061" in n for n in plan.notes))
        _study, _g3, plain = compiled_18()
        self.assertFalse(any(n.startswith("goal g3:") for n in plain.notes))
        self.assertTrue(any("is judged against Aluminium 6061" in n for n in plain.notes))


class EveryReaderAsksIt(unittest.TestCase):
    """Each reader's input changed - the goal's own limit stated - and the
    limit seen reaching it."""

    def test_describe(self):
        _study, g3 = study_18(limit=YOURS)
        self.assertTrue(g3.describe().endswith("temperature must stay below 400 K"))

    def test_the_resolver_asks_for_what_judges(self):
        study, g3 = study_18(against="creep_spent")
        self.assertTrue(study._asks("creep_life_fraction"))
        g3.limit = dict(YOURS)
        self.assertFalse(study._asks("creep_life_fraction"))

    def test_the_compile_reads_it(self):
        calls = []
        real = g4study.goal_limit

        def spy(goal, result=None):
            calls.append(goal.id)
            return real(goal, result)
        with patch.object(g4study, "goal_limit", spy):
            compiled_18(limit=YOURS)
        # _check_goals_are_written, _check_one_mesh_answers, the notes
        self.assertGreaterEqual(calls.count("g3"), 3)

    def test_a_share_takes_its_level_from_it(self):
        # Gate's Q2, planted: a bare share against melt_generic on 18's
        # Structure takes the material's 925 K, as its goal is judged.
        # (18's Structure has no field, so the compile refuses the share - and
        # names the level it wired, the material's.)
        _study, g3, plan = compiled_18(reduce="fraction_above")
        self.assertTrue(any("share of the body over 925 K of temperature in Structure"
                            in p for p in plan.problems), plan.problems)
        self.assertEqual(g4reduce.of_goal(g3), "fraction_above(925 K)")
        self.assertIsNone(g4studytypes.goal_criterion(g3))
        _study, g3, plan = compiled_18(reduce="fraction_above", limit=YOURS)
        self.assertEqual(g4reduce.of_goal(g3), "fraction_above(400 K)")
        self.assertTrue(any(n.startswith("goal g3: the share is over your limit, "
                                         "temperature must stay below 400 K; shown "
                                         "and not its level:") for n in plan.notes),
                        plan.notes)
        _study, g3 = study_18(reduce="fraction_above")      # not compiled
        self.assertEqual(g4reduce.of_goal(g3), "fraction_above(1700 K)")

    def test_a_level_written_wins_and_yours_is_said_not_used(self):
        _study, g3, plan = compiled_18(reduce="fraction_above(500 K)", limit=YOURS)
        self.assertEqual(g4reduce.of_goal(g3), "fraction_above(500 K)")
        self.assertTrue(any(n.startswith("goal g3:") and "as stated, not used" in n
                            for n in plan.notes), plan.notes)

    def test_the_bare_share_refusal_reads_it(self):
        goal = g4study.Goal("t", "temperature", ["TPS"], against="fatigue_spent",
                            reduce="fraction_above", id="x")
        how = g4reduce.parse("fraction_above")
        self.assertIn("fatigue_spent", g4compile._limit_refused(goal, how, "K"))
        goal.limit = dict(YOURS)
        self.assertNotIn("fatigue_spent", g4compile._limit_refused(goal, how, "K"))

    def test_the_study_types_judge_by_it(self):
        _study, g3, _plan = compiled_18(limit=YOURS)
        self.assertEqual(g4studytypes.goal_criterion(g3).value, 400.0)
        self.assertEqual(g4studytypes.worst_of([(500.0, "a"), (300.0, "b")], g3), 500.0)
        g3.limit = {"sense": "not_below", "value": 400.0}
        self.assertEqual(g4studytypes.worst_of([(500.0, "a"), (300.0, "b")], g3), 300.0)

    def test_the_run_page_and_the_record_judge_by_it(self):
        study, g3, plan = compiled_18(limit=YOURS)
        result = plan.run()
        lines = g4interview._goal_answer(plan, result, g3)
        self.assertTrue(lines[1].startswith("   judged by your limit"), lines)
        self.assertIn("FAIL against your limit (400 K), margin 81.4", lines[2])
        self.assertIn("above your limit:", lines[3])
        account = g4studytypes.goal_account(result, g3, "Structure")
        self.assertEqual(account[0][0], "above your limit")

    def test_the_run_page_without_yours_is_as_before(self):
        study, g3, plan = compiled_18()
        result = plan.run()
        self.assertEqual(g4interview._goal_answer(plan, result, g3), [
            "Does the structure behind it stay cool?",
            "   Structure: 481.396 K at the end, sampled maximum 481.396   -   PASS at "
            "recorded samples against Melting point (925 K), margin 443.6",
            "      above Melting point: 0 s of the 240 s answered, taken as a line "
            "between samples - a peak between two samples is not seen"])

    def test_the_goals_list_shows_it(self):
        rows = []
        tree = SimpleNamespace(winfo_exists=lambda: True, get_children=lambda: (),
                               delete=lambda *a: None,
                               insert=lambda *a, **k: rows.append(k["values"]))
        study, _g3 = study_18(limit=YOURS)
        g4interview.SystemFlow._refresh_goals(SimpleNamespace(goal_tree=tree, study=study))
        self.assertEqual(rows[2], ("Structure", "temperature must stay below 400 K"))

    def test_no_module_asks_the_catalogue_for_a_goals_criterion_itself(self):
        # Outside goal_limit, only M0b's two makers of the material's limit
        # read the catalogue's criterion for a goal: to say it, or replace it.
        allowed = {("g4study.py", "goal_limit"),
                   ("g4compile.py", "stand_in_limit_notes"),
                   ("g4compile.py", "follow_material_limits")}
        found = []
        for name in ("g4compile.py", "g4interview.py", "g4study.py",
                     "g4studytypes.py", "g4reduce.py", "g4runfile.py"):
            function = None
            with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    match = re.match(r"\s*def (\w+)", line)
                    if match:
                        function = match.group(1)
                    if re.search(r"criterion\((goal|self)\.against\)|material_limit\", None\)",
                                 line) and (name, function) not in allowed:
                        found.append(f"{name}:{number} in {function}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    print("THE LIMIT A GOAL IS JUDGED BY: YOURS, THE MATERIAL'S, THE CATALOGUE'S")
    unittest.main(verbosity=1)
