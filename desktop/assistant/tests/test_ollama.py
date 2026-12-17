"""The local path's provider against a made-up server: no model, and the only
socket opened is a tiny server of this test's own on 127.0.0.1."""

import http.server
import json
import threading
import unittest

import support
from mphelper.providers.base import View
from mphelper.providers.ollama import (ContextFull, ModelMissing, NoValidCall, NotThisComputer, Ollama, Server,
                                       StepCutOff, local_address)

assert support.ASSISTANT     # the import sets the path

TOOLS = [
    {"name": "part.add", "description": "Add a part.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["name"],
                      "properties": {"name": {"type": "string"},
                                     "shape": {"type": "string", "enum": ["box", "tube"]}}}},
    {"name": "ask_person", "input_schema": {"type": "object", "required": ["questions"],
                                            "properties": {"questions": {"type": "array"}}}},
]


class FakeServer:
    """call(method, path, body) playing a script of /api/chat answers; /api/show from `shown`."""

    def __init__(self, script, shown=None):
        self.script = list(script)
        self.shown = {"capabilities": ["completion", "tools"]} if shown is None else shown
        self.requests = []

    def call(self, method, path, body=None):
        self.requests.append((method, path, json.loads(json.dumps(body))))
        if path == "/api/show":
            if isinstance(self.shown, Exception):
                raise self.shown
            return self.shown
        return self.script.pop(0)


def chat(content="", calls=None, done="stop", prompt=1000):
    message = {"role": "assistant", "content": content}
    if calls is not None:
        message["tool_calls"] = [{"function": {"name": n, "arguments": a}} for n, a in calls]
    return {"message": message, "done": True, "done_reason": done, "prompt_eval_count": prompt}


def view():
    return View(system="RULES", tools=TOOLS, messages=[{"role": "person", "text": "10 cm bakir kutu"}],
                language="tr", digests={"system": {"rows": []}}, turn="t1")


def chats(fake):
    return [body for _m, path, body in fake.requests if path == "/api/chat"]


class Address(unittest.TestCase):
    def test_this_computer_only(self):
        self.assertEqual(local_address("http://127.0.0.1:11434"), ("127.0.0.1", 11434))
        self.assertEqual(local_address("http://localhost:11434/"), ("127.0.0.1", 11434))
        self.assertEqual(local_address("http://[::1]:8080"), ("::1", 8080))
        self.assertEqual(local_address("http://127.0.0.1"), ("127.0.0.1", 11434))
        for bad in ("https://127.0.0.1:11434", "http://0.0.0.0:11434", "http://192.168.1.5:11434",
                    "http://example.com:11434", "http://127.0.0.2:11434", "http://u:p@127.0.0.1:11434",
                    "http://127.0.0.1:11434/api", "http://127.0.0.1:11434/?x=1", "ftp://127.0.0.1",
                    "", "127.0.0.1:11434", "http://127.0.0.1:99999"):
            with self.assertRaises(NotThisComputer, msg=bad):
                local_address(bad)


class TheModel(unittest.TestCase):
    def test_a_cloud_name_is_refused_before_asking(self):
        fake = FakeServer([])
        with self.assertRaises(NotThisComputer):
            Ollama("qwen3-coder:480b-cloud", None, server=fake)
        self.assertEqual(fake.requests, [])

    def test_a_relayed_model_is_refused(self):
        for shown in ({"remote_host": "https://ollama.com", "capabilities": ["tools"]},
                      {"remote_model": "x", "capabilities": ["tools"]}):
            with self.assertRaises(NotThisComputer):
                Ollama("qwen3:8b", None, server=FakeServer([], shown))

    def test_a_missing_model_is_said(self):
        with self.assertRaises(ModelMissing):
            Ollama("nope:1b", None, server=FakeServer([], ModelMissing()))

    def test_the_mode_follows_what_the_model_can_do(self):
        self.assertEqual(Ollama("m", None, server=FakeServer([])).mode, "tools")
        self.assertEqual(Ollama("m", None, server=FakeServer([], {"capabilities": ["completion"]})).mode, "envelope")


class ToolsMode(unittest.TestCase):
    def test_the_request_and_a_call_and_its_result(self):
        fake = FakeServer([chat(calls=[("part__add", {"name": "kutu", "shape": "box"})]), chat("bitti")],
                          {"capabilities": ["completion", "tools", "thinking"]})
        p = Ollama("qwen3:8b", None, server=fake)
        v = view()
        s1 = p.step(v)
        self.assertEqual([(c.name, c.input) for c in s1.tool_calls], [("part.add", {"name": "kutu", "shape": "box"})])
        r = chats(fake)[0]
        self.assertEqual(r["model"], "qwen3:8b")
        self.assertFalse(r["stream"])
        self.assertIs(r["think"], False)
        self.assertEqual(r["options"], {"temperature": 0.0, "num_ctx": 16384, "num_predict": 4096})
        self.assertNotIn("format", r)
        self.assertEqual([t["function"]["name"] for t in r["tools"]], ["part__add", "ask_person"])
        self.assertEqual(r["tools"][0]["function"]["parameters"], TOOLS[0]["input_schema"])     # as is
        self.assertEqual(r["messages"][0], {"role": "system", "content": "RULES"})
        self.assertIn("10 cm bakir kutu", r["messages"][1]["content"])

        id_ = s1.tool_calls[0].id
        v.messages.append({"role": "assistant", "text": "", "tool_calls": []})
        v.messages.append({"role": "tool", "id": id_, "name": "part.add", "ok": True, "content": {"ok": True, "n": 1}})
        s2 = p.step(v)
        self.assertTrue(s2.stop)
        sent = chats(fake)[1]["messages"]
        self.assertEqual([m["role"] for m in sent], ["system", "user", "assistant", "tool"])
        self.assertEqual(sent[2]["tool_calls"][0]["function"]["name"], "part__add")
        self.assertEqual(sent[3]["tool_name"], "part__add")
        self.assertEqual(json.loads(sent[3]["content"]), {"ok": True, "n": 1})

    def test_building_a_3d_part_is_not_a_local_tool(self):
        # a part made of others is the Claude API path's until a local model is measured on it
        tools = TOOLS + [{"name": "part.add_combined", "input_schema": {"type": "object"}}]
        fake = FakeServer([chat("x")])
        Ollama("m", None, server=fake).step(View(system="RULES", tools=tools, messages=[{"role": "person", "text": "a"}]))
        sent = [t["function"]["name"] for t in chats(fake)[0]["tools"]]
        self.assertNotIn("part__add_combined", sent)
        env = FakeServer([chat(json.dumps({"calls": [], "stop": True}))], {"capabilities": ["completion"]})
        Ollama("m", None, server=env).step(View(system="RULES", tools=tools, messages=[{"role": "person", "text": "a"}]))
        body = chats(env)[0]
        self.assertNotIn("part__add_combined", body["format"]["properties"]["calls"]["items"]["properties"]["name"]["enum"])
        self.assertNotIn("part__add_combined", body["messages"][0]["content"])

    def test_no_think_field_for_a_model_without_thinking(self):
        fake = FakeServer([chat("x")])
        Ollama("m", None, server=fake).step(view())
        self.assertNotIn("think", chats(fake)[0])

    def test_string_arguments_are_read(self):
        fake = FakeServer([chat(calls=[("part__add", json.dumps({"name": "k"}))])])
        s = Ollama("m", None, server=fake).step(view())
        self.assertEqual(s.tool_calls[0].input, {"name": "k"})

    def test_a_broken_call_is_answered_here_and_asked_again(self):
        fake = FakeServer([chat(calls=[("part__add", {"name": "k", "shape": "cone"})]),
                           chat(calls=[("part__add", {"name": "k", "shape": "tube"})])])
        s = Ollama("m", None, server=fake).step(view())
        self.assertEqual(s.tool_calls[0].input["shape"], "tube")
        back = chats(fake)[1]["messages"][-1]
        self.assertEqual(back["role"], "tool")
        refused = json.loads(back["content"])["refused"]
        self.assertEqual(refused["code"], "provider.schema")
        self.assertIn("shape", refused["field"])

    def test_an_unknown_tool_is_answered_here(self):
        fake = FakeServer([chat(calls=[("rm_rf", {})]), chat("ok")])
        self.assertTrue(Ollama("m", None, server=fake).step(view()).stop)
        self.assertEqual(json.loads(chats(fake)[1]["messages"][-1]["content"])["refused"]["code"],
                         "provider.tool.unknown")

    def test_it_gives_up_after_a_few_broken_steps(self):
        fake = FakeServer([chat(calls=[("part__add", {})])] * 3)
        with self.assertRaises(NoValidCall):
            Ollama("m", None, server=fake).step(view())

    def test_a_cut_off_answer_is_never_run(self):
        fake = FakeServer([chat(calls=[("part__add", {"name": "k"})], done="length")])
        with self.assertRaises(StepCutOff):
            Ollama("m", None, server=fake).step(view())

    def test_a_full_window_is_not_trusted(self):
        fake = FakeServer([chat(calls=[("part__add", {"name": "k"})], prompt=16000)])
        with self.assertRaises(ContextFull):
            Ollama("m", None, server=fake).step(view())


class EnvelopeMode(unittest.TestCase):
    SHOWN = {"capabilities": ["completion"]}

    def test_the_request_and_a_call(self):
        env = {"calls": [{"name": "part__add", "input": {"name": "kutu"}}], "stop": False}
        fake = FakeServer([chat(json.dumps(env))], self.SHOWN)
        s = Ollama("m", None, server=fake).step(view())
        self.assertEqual([(c.name, c.input) for c in s.tool_calls], [("part.add", {"name": "kutu"})])
        r = chats(fake)[0]
        self.assertNotIn("tools", r)
        self.assertEqual(r["format"]["properties"]["calls"]["items"]["properties"]["name"]["enum"],
                         ["ask_person", "part__add"])
        self.assertEqual(r["format"]["properties"]["calls"]["maxItems"], 2)
        self.assertIn("part__add", r["messages"][0]["content"])      # the tool table rides in the rules

    def test_unparseable_is_refused_then_asked_again(self):
        good = {"calls": [], "stop": True}
        fake = FakeServer([chat("not json"), chat(json.dumps(good))], self.SHOWN)
        self.assertTrue(Ollama("m", None, server=fake).step(view()).stop)
        back = chats(fake)[1]["messages"][-1]
        self.assertEqual(back["role"], "user")
        self.assertIn("provider.tool.unknown", back["content"])

    def test_more_calls_than_allowed_are_cut_to_two(self):
        env = {"calls": [{"name": "part__add", "input": {"name": str(i)}} for i in range(5)], "stop": False}
        fake = FakeServer([chat(json.dumps(env))], self.SHOWN)
        self.assertEqual(len(Ollama("m", None, server=fake).step(view()).tool_calls), 2)


class Redirect(http.server.BaseHTTPRequestHandler):
    def do_POST(self):     # noqa: N802
        # read the body first: closing with it unread makes Windows reset the socket before the answer is read
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(307)
        self.send_header("Location", "http://example.com/api/chat")
        self.end_headers()

    def log_message(self, *a):
        pass


class RealSocket(unittest.TestCase):
    def test_a_redirect_is_refused_not_followed(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), Redirect)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with self.assertRaises(NotThisComputer):
                Server(f"http://127.0.0.1:{srv.server_address[1]}", timeout=5).call("POST", "/api/chat", {})
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
