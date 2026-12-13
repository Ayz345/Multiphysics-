"""The hosted path's provider against a made-up client: no network, no key,
and the SDK is not imported (a client is handed in)."""

import json
import unittest
from types import SimpleNamespace as NS

import support
from mphelper import schema
from mphelper.providers.base import View
from mphelper.providers.claude import Claude, ModelDeclined, NoValidCall, StepCutOff, wire_name

assert support.ASSISTANT     # the import sets the path

TOOLS = [
    {"name": "part.add", "description": "Add a part.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["name"],
                      "properties": {"name": {"type": "string"},
                                     "shape": {"type": "string", "enum": ["box", "tube"]},
                                     "size": {"type": "object", "additionalProperties": False,
                                              "properties": {"x": {"type": "number"}, "unit": {"type": "string"}}},
                                     "quotes": {"type": "object", "additionalProperties": {"type": "string"}}}}},
    {"name": "ask_person", "input_schema": {"type": "object", "required": ["questions"],
                                            "properties": {"questions": {"type": "array"}}}},
]


def use(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


def answer(*blocks, stop="tool_use"):
    return NS(content=list(blocks), stop_reason=stop)


class FakeClient:
    """messages.stream(**request) as a context manager whose get_final_message() plays a script."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.messages = self

    def stream(self, **request):
        self.requests.append(json.loads(json.dumps(request, default=lambda o: getattr(o, "__dict__", str(o)))))
        item = self.script.pop(0)

        class Stream:
            def __enter__(self):
                if isinstance(item, Exception):
                    raise item
                return self

            def __exit__(self, *exc):
                return False

            def get_final_message(self):
                return item

        return Stream()


def view(messages=None):
    return View(system="RULES", tools=TOOLS, messages=messages or [{"role": "person", "text": "10 cm bakir kutu"}],
                language="tr", digests={"system": {"rows": []}}, turn="t1")


class Names(unittest.TestCase):
    def test_a_dot_is_not_sent(self):
        self.assertEqual(wire_name("part.add"), "part__add")
        self.assertEqual(wire_name("ask_person"), "ask_person")


class Request(unittest.TestCase):
    def test_the_first_request(self):
        client = FakeClient([answer(NS(type="text", text="done"), stop="end_turn")])
        step = Claude("some-model", client=client).step(view())
        self.assertTrue(step.stop)
        self.assertEqual(step.tool_calls, [])
        r = client.requests[0]
        self.assertEqual(r["model"], "some-model")
        self.assertEqual(r["thinking"], {"type": "adaptive"})
        self.assertEqual(r["system"][0]["text"], "RULES")
        self.assertEqual(r["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual([t["name"] for t in r["tools"]], ["part__add", "ask_person"])
        self.assertTrue(all("eager_input_streaming" not in t for t in r["tools"]))     # the step is read whole
        self.assertEqual(r["cache_control"], {"type": "ephemeral"})
        self.assertEqual(r["tools"][0]["input_schema"], TOOLS[0]["input_schema"])     # as is, never loosened
        first = r["messages"][0]
        self.assertEqual(first["role"], "user")
        self.assertIn('"system"', first["content"][0]["text"])
        self.assertEqual(first["content"][1]["text"], "10 cm bakir kutu")
        self.assertNotIn("temperature", r)

    def test_a_model_name_is_needed(self):
        with self.assertRaises(SystemExit):
            Claude("", client=FakeClient([]))


class Steps(unittest.TestCase):
    def test_a_call_goes_out_under_its_own_name_and_its_result_goes_back(self):
        thinking = NS(type="thinking", thinking="", signature="sig")
        client = FakeClient([
            answer(thinking, use("tu1", "part__add", {"name": "kutu", "shape": "box"})),
            answer(NS(type="text", text="ok"), stop="end_turn"),
        ])
        p = Claude("m", client=client)
        v = view()
        s1 = p.step(v)
        self.assertEqual([(c.id, c.name, c.input) for c in s1.tool_calls], [("tu1", "part.add", {"name": "kutu", "shape": "box"})])
        v.messages.append({"role": "assistant", "text": "", "tool_calls": []})
        v.messages.append({"role": "tool", "id": "tu1", "name": "part.add", "ok": True, "content": {"ok": True, "digest": {"rows": 1}}})
        s2 = p.step(v)
        self.assertTrue(s2.stop)
        sent = client.requests[1]["messages"]
        self.assertEqual([m["role"] for m in sent], ["user", "assistant", "user"])
        self.assertEqual(sent[1]["content"][0]["type"], "thinking")        # passed back as it came
        self.assertEqual(sent[1]["content"][0]["signature"], "sig")
        result = sent[2]["content"][0]
        self.assertEqual((result["type"], result["tool_use_id"]), ("tool_result", "tu1"))
        self.assertNotIn("is_error", result)
        self.assertEqual(json.loads(result["content"]), {"ok": True, "digest": {"rows": 1}})

    def test_a_refusal_goes_back_as_an_error_result(self):
        client = FakeClient([answer(use("tu1", "part__add", {"name": "kutu"})), answer(stop="end_turn")])
        p, v = Claude("m", client=client), view()
        p.step(v)
        v.messages.append({"role": "tool", "id": "tu1", "name": "part.add", "ok": False,
                           "content": {"ok": False, "refused": {"code": "lock.source.missing", "text": "No source."}}})
        p.step(v)
        result = client.requests[1]["messages"][2]["content"][0]
        self.assertIs(result["is_error"], True)
        self.assertEqual(json.loads(result["content"])["refused"]["code"], "lock.source.missing")

    def test_a_call_that_breaks_its_schema_is_not_passed_on(self):
        client = FakeClient([
            answer(use("bad", "part__add", {"name": "kutu", "colour": "red"}), use("good", "part__add", {"name": "kutu"})),
            answer(stop="end_turn"),
        ])
        p, v = Claude("m", client=client), view()
        s1 = p.step(v)
        self.assertEqual([c.id for c in s1.tool_calls], ["good"])
        v.messages.append({"role": "tool", "id": "good", "name": "part.add", "ok": True, "content": {"ok": True}})
        p.step(v)
        results = client.requests[1]["messages"][2]["content"]
        self.assertEqual([r["tool_use_id"] for r in results], ["bad", "good"])     # every tool_use is answered, in order
        bad = json.loads(results[0]["content"])
        self.assertEqual(bad["refused"]["code"], "provider.schema")
        self.assertEqual(bad["refused"]["field"], "colour")
        self.assertNotIn("red", results[0]["content"])                              # the value is not repeated
        self.assertIs(results[0]["is_error"], True)

    def test_when_every_call_is_broken_the_model_is_asked_again_inside_the_step(self):
        client = FakeClient([
            answer(use("b1", "part__add", {"shape": "sphere"})),
            answer(use("g1", "part__add", {"name": "kutu"})),
        ])
        p = Claude("m", client=client)
        s = p.step(view())
        self.assertEqual([c.id for c in s.tool_calls], ["g1"])
        self.assertEqual(len(client.requests), 2)
        self.assertEqual(json.loads(client.requests[1]["messages"][2]["content"][0]["content"])["refused"]["field"], "name")

    def test_it_gives_up_after_a_few_broken_steps(self):
        client = FakeClient([answer(use(f"b{i}", "part__add", {})) for i in range(3)])
        with self.assertRaises(NoValidCall):
            Claude("m", client=client).step(view())

    def test_an_unknown_tool_is_answered_here(self):
        client = FakeClient([answer(use("u1", "shell__run", {"cmd": "x"}), use("g1", "part__add", {"name": "k"}))])
        s = Claude("m", client=client).step(view())
        self.assertEqual([c.name for c in s.tool_calls], ["part.add"])

    def test_a_cut_off_call_is_never_run(self):
        client = FakeClient([answer(use("t", "part__add", {"name": "ku"}), stop="max_tokens")])
        with self.assertRaises(StepCutOff):
            Claude("m", client=client).step(view())

    def test_running_out_of_room_with_no_call_is_not_a_finished_turn(self):
        # thinking can use up max_tokens and leave no tool call: that is a cut, never "done"
        for reason in ("max_tokens", "model_context_window_exceeded"):
            client = FakeClient([answer(NS(type="thinking", thinking="", signature="s"), stop=reason)])
            with self.assertRaises(StepCutOff):
                Claude("m", client=client).step(view())

    def test_a_paused_turn_is_sent_back_to_go_on(self):
        client = FakeClient([answer(NS(type="text", text=""), stop="pause_turn"),
                             answer(use("t1", "part__add", {"name": "k"}))])
        s = Claude("m", client=client).step(view())
        self.assertEqual([c.id for c in s.tool_calls], ["t1"])
        self.assertEqual([m["role"] for m in client.requests[1]["messages"]], ["user", "assistant"])

    def test_a_declined_request_is_said_by_its_type(self):
        client = FakeClient([answer(stop="refusal")])
        with self.assertRaises(ModelDeclined) as caught:
            Claude("m", client=client).step(view())
        self.assertEqual(str(caught.exception), "")

    def test_unparseable_input_is_asked_for_again_then_given_up(self):
        client = FakeClient([ValueError("x"), answer(stop="end_turn")])
        self.assertTrue(Claude("m", client=client).step(view()).stop)
        client = FakeClient([ValueError("x"), ValueError("x"), ValueError("x")])
        with self.assertRaises(ValueError):
            Claude("m", client=client).step(view())

    def test_reset_drops_the_turn(self):
        client = FakeClient([answer(use("t1", "part__add", {"name": "k"})), answer(stop="end_turn")])
        p = Claude("m", client=client)
        p.step(view())
        p.reset()
        p.step(view())
        self.assertEqual(len(client.requests[1]["messages"]), 1)


class Schema(unittest.TestCase):
    S = TOOLS[0]["input_schema"]

    def test_good(self):
        self.assertIsNone(schema.first_fault({"name": "k", "size": {"x": 0.1, "unit": "m"}, "quotes": {"size": "10 cm"}}, self.S))

    def test_faults(self):
        self.assertEqual(schema.first_fault({}, self.S), ("name", "required"))
        self.assertEqual(schema.first_fault({"name": 3}, self.S), ("name", "type: string"))
        self.assertEqual(schema.first_fault({"name": "k", "shape": "ball"}, self.S), ("shape", "enum"))
        self.assertEqual(schema.first_fault({"name": "k", "size": {"x": "10"}}, self.S), ("size.x", "type: number"))
        self.assertEqual(schema.first_fault({"name": "k", "size": {"q": 1}}, self.S), ("size.q", "additionalProperties"))
        self.assertEqual(schema.first_fault({"name": "k", "quotes": {"size": 5}}, self.S), ("quotes.size", "type: string"))
        self.assertEqual(schema.first_fault({"name": "k", "size": {"x": True}}, self.S), ("size.x", "type: number"))
        self.assertEqual(schema.first_fault({"name": "k", "size": {"x": float("nan")}}, self.S), ("size.x", "type: number"))
        self.assertEqual(schema.first_fault([], self.S), ("(input)", "type: object"))

    def test_the_services_own_tools_are_readable(self):
        with open(support.fixture("assistant_tools.json"), encoding="utf-8") as handle:
            tools = json.load(handle)["result"]["tools"]
        self.assertGreater(len(tools), 20)
        for tool in tools:
            name = wire_name(tool["name"])
            self.assertRegex(name, r"^[a-zA-Z0-9_-]{1,64}$")
            self.assertEqual(schema.first_fault({}, {"type": "object"}), None)
            self.assertIsInstance(tool["input_schema"], dict)


if __name__ == "__main__":
    unittest.main()
