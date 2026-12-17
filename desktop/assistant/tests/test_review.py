"""A review's nine items: one test or more per item."""

import json
import os
import unittest

import support
from mphelper import fields, loop, rules, wire
from mphelper.host.driver import HelperProcess
from mphelper.host.service_tools import RpcError, ServiceTools, numeric_leaves
from mphelper.providers.translate import plan_for

OPEN = {"type": "object", "properties": {}}
TOOLS = [{"name": n, "input_schema": OPEN} for n in
         ("question.answer", "effect.remove", "part.add", "effect.set", "effect.add", "goal.add")] + [
    {"name": "ask_person", "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["questions"],
        "properties": {"questions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["fields", "prompt"],
            "properties": {"fields": {"type": "array", "items": {"type": "string"}}, "prompt": {"type": "string"},
                           "why": {"type": "string"}}}}}}},
    {"name": "part.edit", "input_schema": {"type": "object", "required": ["part"],
                                           "properties": {"part": {"type": "string"},
                                                          "changes": {"type": "object"}}}}]


def refuse(field=None):
    def f(tool, inp):
        r = {"code": "thought.refused", "text": "no"}
        if field:
            r["field"] = field(inp) if callable(field) else field
        return {"ok": False, "refused": r}
    return f


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = support.fresh("review")

    def run_steps(self, steps, execute, answer=None, *extra, text="words with 25 and 1,5 in them"):
        path = support.write_steps(os.path.join(self.dir, "steps.json"), steps)
        asked = []

        def ans(ask_id, questions):
            asked.append(questions)
            return answer(questions) if answer else {"answers": [
                {"question": "q", "fields": q["fields"], "status": "left"} for q in questions]}
        h = HelperProcess(["--provider", "replay", "--replay", path] + list(extra), timeout=30)
        try:
            rec = h.turn("t", text, "en", TOOLS, {}, execute, ans)
        finally:
            h.close()
        return rec, asked


class Item1EveryEdit(Base):
    def test_refused_question_answer_is_not_resent(self):
        qa = {"name": "question.answer", "input": {"row": "question:level", "value": "stack_1d", "source": "stated"}}
        rec, _ = self.run_steps([{"tool_calls": [qa]}] * 4, refuse())
        self.assertEqual(len(rec["calls"]), 1)
        self.assertEqual(rec["summary"]["blocked"], 3)
        self.assertEqual(rec["summary"]["refused"], 1)

    def test_refused_removal_is_not_resent_and_is_mapped(self):
        rm = {"name": "effect.remove", "input": {"effect": "e2"}}
        rec, _ = self.run_steps([{"tool_calls": [rm]}] * 3, refuse())
        self.assertEqual(len(rec["calls"]), 1)
        rows = [r for s in rec["says"] for r in s.get("rows") or []]
        self.assertEqual([r["to"] for r in rows if r["status"] == "refused"], ["effect:e2/remove"])

    def test_every_edit_names_a_field(self):
        for tool in fields.EDIT_TOOLS:
            self.assertTrue(fields.written(tool, {}), tool)
        self.assertEqual(fields.written("effect.add", {"kind": "heating"}), [("call:effect.add", None)])
        self.assertIn(("goal:new/quantity", "temperature"), fields.written("goal.add", {"quantity": "temperature"}))
        self.assertIn("solver:new/path", [p for p, _ in fields.written("solver.add", {"path": "x"})])


class Item2RenamedPart(Base):
    def test_renamed_part_add_reaches_the_limit_and_is_told_what_to_do(self):
        steps = [{"tool_calls": [{"name": "part.add", "input": {
            "shape": "box", "name": n, "size": {"x": 1, "y": 1, "z": 1}, "unit": "cm", "source": "stated"}}]}
            for n in ("box1", "box2", "plate")]
        path = os.path.join(self.dir, "steps.json")
        support.write_steps(path, steps)
        h = HelperProcess(["--provider", "replay", "--replay", path], timeout=30)
        seen = []
        try:
            rec = h.turn("t", "words", "en", TOOLS, {}, refuse(lambda i: f"part:{i['name']}/size"),
                         lambda i, q: seen.append(q) or {"answers": []})
        finally:
            h.close()
        self.assertEqual([c["input"]["name"] for c in rec["calls"]], ["box1", "box2"])
        self.assertEqual(seen, [], "the loop asked a field of a part that does not exist")
        self.assertEqual(rec["summary"]["blocked"], 1)

    def test_the_advice_is_a_refusal_to_the_model(self):
        lp = loop.Loop.__new__(loop.Loop)
        lp.turn = loop.Turn({"turn": "t", "text": "x"}, TOOLS)
        lp.turn.refusals = {"part:new/size": 2}
        out = lp._instead(loop.ToolCall("1", "part.add", {"name": "z", "size": {}}), "loop.refusal_limit",
                          "Refused.", ["part:new/size"])
        self.assertFalse(out["ok"])
        self.assertIn("ask_person", out["refused"]["text"])
        self.assertEqual(out["refused"]["field"], "part:new/size")


class FakeService:
    def __init__(self):
        self.calls = []

    def raw(self, method, params):
        self.calls.append(method)
        if method == "assistant.apply":
            return {"error": {"code": -32601, "message": "method not found"}}
        if method == "assistant.check_stated":
            return {"result": {"quoted": True, "matches": False, "why": "unreadable"}}
        if method == "thought.digest":
            return {"result": {}}
        return {"result": {"card": {}, "refused": None}}


class Item3Adapter(unittest.TestCase):
    def setUp(self):
        self.fake = FakeService()
        self.tools = ServiceTools(self.fake)

    def test_catalogue_size_is_refused(self):
        r = self.tools.apply("part.add", {"shape": "box", "name": "b", "size": {"x": 1, "y": 2, "z": 3},
                                          "unit": "cm", "source": "catalogue"}, "a box")
        self.assertEqual(r["refused"]["code"], "lock.catalogue.none")
        self.assertNotIn("part.add", self.fake.calls)

    def test_catalogue_duration_and_h_refused_method_param_allowed(self):
        r = self.tools.apply("study.set_kind", {"duration": {"value": 1, "unit": "h"}, "source": "catalogue"}, "x")
        self.assertEqual(r["refused"]["code"], "lock.catalogue.none")
        r = self.tools.apply("effect.set", {"effect": "e1", "amounts": {"h": {"value": 9, "unit": "W/m2/K"}},
                                            "source": "catalogue"}, "x")
        self.assertEqual(r["refused"]["code"], "lock.catalogue.none")
        r = self.tools.apply("phenomenon.add", {"capability": "c", "parts": ["b"], "params": {"alpha": 0.3},
                                                "source": "catalogue"}, "x")
        self.assertTrue(r["ok"])

    def test_numbers_inside_lists_are_checked(self):
        leaves = numeric_leaves("layers", {"shape": "sphere", "thicknesses": [0.2, 0.5], "unit": "cm"})
        self.assertEqual([(s, n, u) for s, n, u, _k in leaves], [("thicknesses[0]", 0.2, "cm"),
                                                                 ("thicknesses[1]", 0.5, "cm")])
        self.assertEqual(len(numeric_leaves("points", [[0, 0], [10, 100]])), 4)
        self.assertEqual(len(numeric_leaves("vary", [{"low": 7, "high": 12, "steps": 5}])), 3)
        r = self.tools.apply("part.add", {"shape": "layered", "name": "p", "source": "stated",
                                          "layers": {"shape": "sphere", "thicknesses": [0.2, 0.5], "unit": "cm"}},
                             "a ball")
        self.assertEqual(r["refused"]["code"], "lock.stated.no_quote")
        r = self.tools.apply("study.set_kind", {"vary": [{"low": 7, "high": 12, "steps": 5}]}, "x")
        self.assertEqual(r["refused"]["code"], "lock.source.missing")


class Item4CrashGuard(Base):
    def test_wrong_typed_input_does_not_kill_the_helper(self):
        bad = {"name": "part.edit", "input": {"part": "b", "changes": "x=10"}}
        ok = {"name": "goal.add", "input": {"quantity": "temperature", "source": "stated"}}
        rec, _ = self.run_steps([{"tool_calls": [bad]}, {"tool_calls": [ok]}], lambda t, i: {"ok": True})
        self.assertEqual([c["tool"] for c in rec["calls"]], ["goal.add"])
        self.assertIn(rec["summary"]["stop"], ("no_calls", "stopped"))     # the turn ran to its end
        self.assertEqual(rec["errors"], [])

    def test_fields_never_raise(self):
        for tool in fields.EDIT_TOOLS:
            for junk in ({"changes": "x", "amounts": [1], "time": 5, "parts": "a", "params": "p", "quotes": 3},
                         None, [], "x"):
                fields.written(tool, junk)
                fields.counted(tool, junk)
        self.assertIsNone(fields.quote_of({"quotes": "not a dict"}, "part:a/size"))

    def test_rpc_error_keeps_codes_only(self):
        e = RpcError({"code": -32000, "message": "'Hücre A' is not a part", "data": {"code": "not_a_body"}})
        self.assertNotIn("Hücre", str(e))
        self.assertEqual((e.code, e.data_code), (-32000, "not_a_body"))


class Item5Gate(Base):
    def test_claim_word_in_offer_is_refused_limit_exempt(self):
        bad = {"name": "redirect", "input": {"request": "run it", "limit": "no, because OpenMC lives in WSL",
                                             "offer": "it is validated already"}}
        good = {"name": "redirect", "input": {"request": "run it", "limit": "no, because OpenMC lives in WSL",
                                              "offer": "open the shipped copy"}}
        rec, _ = self.run_steps([{"tool_calls": [bad]}, {"tool_calls": [good]}], lambda t, i: {"ok": True})
        said = [s for s in rec["says"] if s["kind"] == "refusal"]
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0]["rows"][0]["offer"], "open the shipped copy")

    def test_suggested_number_in_a_prompt_is_dropped(self):
        ask = {"name": "ask_person", "input": {"questions": [
            {"fields": ["effect:e1/h"], "prompt": "What is h? Still air is typically 8 W/m2K."},
            {"fields": ["part:b/size"], "prompt": "You said 25 and 1,5: which is the width?"}]}}
        rec, asked = self.run_steps([{"tool_calls": [ask]}], lambda t, i: {"ok": True})
        self.assertEqual(asked[0][0]["prompt"], "")                  # a number the person did not write
        self.assertIn("25", asked[0][1]["prompt"])                   # their own numbers stay (1,5 = 1.5)
        self.assertEqual(rec["summary"]["prompt_dropped"], 1)

    def test_fieldless_question_with_a_number_or_claim_is_refused(self):
        ask = {"name": "ask_person", "input": {"questions": [
            {"fields": [], "prompt": "Shall I use 12 W/m2K?"}, {"fields": [], "prompt": "It is verified, ok?"}]}}
        rec, asked = self.run_steps([{"tool_calls": [ask]}], lambda t, i: {"ok": True})
        self.assertEqual(asked, [])


class Item6Words(Base):
    def test_refused_row_carries_the_refused_fields_words(self):
        add = {"name": "part.add", "input": {"shape": "box", "name": "c", "size": {"x": 1, "y": 1, "z": 1},
                                             "unit": "cm", "material": {"source": "library", "name": "Lithium"},
                                             "source": "stated",
                                             "quotes": {"size": "1 cm cube", "material": "lithium cell"}}}
        rec, _ = self.run_steps([{"tool_calls": [add]}], refuse("part:c/material"))
        rows = [r for s in rec["says"] for r in s.get("rows") or [] if r["status"] == "refused"]
        self.assertEqual(rows[0]["words"], "lithium cell")


class Item7Conversation(Base):
    def test_history_and_the_persons_words_accumulate(self):
        ask = {"name": "ask_person", "input": {"questions": [{"fields": [], "prompt": "Which axis?"}]}}
        path = support.write_steps(os.path.join(self.dir, "steps.json"), [{"tool_calls": [ask]}])
        h = HelperProcess(["--provider", "replay", "--replay", path], timeout=30)
        try:
            h.turn("t1", "three cells side by side", "en", TOOLS, {}, lambda t, i: {"ok": True},
                   lambda i, q: {"answers": [{"question": "q1", "fields": [], "status": "given", "value": "along x"}]})
            self.assertIn("along x", h.said())
            self.assertEqual(h.history[0]["text"], "three cells side by side")
            h.turn("t2", "make the barrier twice as thick", "en", TOOLS, {}, lambda t, i: {"ok": True},
                   lambda i, q: {"answers": []})
            self.assertEqual(h.said().splitlines(), ["three cells side by side", "along x",
                                                     "make the barrier twice as thick"])
            h.forget()
            self.assertEqual((h.said(), h.history), ("", []))
        finally:
            h.close()

    def test_history_on_the_wire(self):
        m = {"type": "turn.start", "turn": "t", "text": "x", "history": [{"text": "earlier", "rows": []}]}
        self.assertEqual(wire.decode(wire.encode(m), wire.HOST_TO_HELPER), m)
        with self.assertRaises(wire.WireError):
            wire.decode(json.dumps(dict(m, history="earlier")), wire.HOST_TO_HELPER)


class Item8Rules(unittest.TestCase):
    def test_sentence_tool_is_not_shown(self):
        names = [t["name"] for t in loop.model_tools([{"name": "study.set_sentence", "input_schema": OPEN},
                                                       {"name": "part.add", "input_schema": OPEN}])]
        self.assertNotIn("study.set_sentence", names)
        self.assertIn("part.add", names)

    def test_texts(self):
        text = rules.system_text("tr")
        self.assertIn("proposed", rules.NEVER_SET[1][0])
        self.assertIn("surface or centre temperature", text)
        self.assertIn("thermal runaway", text)
        self.assertIn("model's view", text)

    def test_turkish_inflections(self):
        for said in ("Hücre ISIL KAÇAĞA GİRER", "ısıl kaçak başlar", "modeli koşturduk", "sonucu hesapladım",
                     "Sonuç doğrulandı"):
            self.assertTrue(rules.claim_hits(said), said)
        self.assertEqual(rules.claim_hits("Hücrelerin ölçüleri nedir?"), [])


class Item9Translator(unittest.TestCase):
    D, LIB = support.directions()

    def plan(self, did):
        return plan_for(self.D[did], self.LIB)

    def test_v3_open_points(self):
        e02 = self.plan("E02")
        self.assertFalse([g for g in e02.gaps if g["field"] == "time.outside"])
        t08 = [a for a in self.plan("T08").actions if a.get("tool") == "phenomenon.add"
               and a["input"]["capability"] == "combustion"]
        self.assertEqual(t08[0]["input"]["params"]["fuel"], "Ethanol")
        e09 = [a for a in self.plan("E09").actions if a.get("tool") == "phenomenon.add"][0]["input"]
        self.assertAlmostEqual(e09["params"]["a0"], 0.003)
        self.assertEqual(e09["sources"]["a0"], "proposed")             # converted from mm: no longer their words
        e13 = [a for a in self.plan("E13").actions if a.get("tool") == "part.property"][0]["input"]
        self.assertEqual(e13["value"], 10.4)


if __name__ == "__main__":
    unittest.main()
