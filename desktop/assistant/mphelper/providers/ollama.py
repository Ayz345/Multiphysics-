"""The local path: one step of the loop through a model server on this computer (Ollama).

Only started when the person picked this path in settings. Nothing leaves the
computer on it, and this file holds that line itself, whatever
the shell already checked:

    - the address is http to 127.0.0.1 or ::1 only ("localhost" is read as
      127.0.0.1, never looked up); no user, no path, no query;
    - plain http.client: no proxy from the environment or the registry, no
      redirect followed (any 3xx is refused), no Authorization header;
    - the model is asked about first (/api/show): a model the server only
      relays to somewhere else (remote_host / remote_model, a "cloud" name) is
      refused.

Two ways to take a step, picked from what the server says the model can do:
    tools     the model has native tool calls: the same mapping as the hosted
              path, through /api/chat's `tools` (no `format` with it: the two
              do not mix on this server);
    envelope  it has not: one JSON object per step, constrained by `format`
              to {"calls": [{"name": <enum>, "input": {...}}], "stop": bool}.
Either way every call's input is checked against its tool's own schema here;
a broken call is answered with `provider.schema`, never repaired.

Nothing is kept beyond the turn and nothing is written: no prompt, no answer.
An error leaves this file as its type only.
"""

import http.client
import ipaddress
import json
from urllib.parse import urlsplit

from .. import schema
from .base import Provider, Step, ToolCall

TIMEOUT_S = 300.0           # one step, read whole
NUM_CTX = 16384             # set every time: the server's own default (2-4k) would cut the rules off silently
NUM_PREDICT = 4096          # one step's answer at most: a model that runs on is cut (done_reason "length"), not waited for
# tools a local model is not given (building a 3-D part is the Claude API path's, until a local
# model is measured on it): the person is asked instead, or brings in a STEP file
NOT_LOCAL = ("part.add_combined", "part.step_add", "part.step_set", "part.step_remove")
CTX_MARGIN = 512          # a prompt this close to num_ctx may have been cut: the step is not trusted
SELF_REPAIR_ROUNDS = 3
ENVELOPE_MAX_CALLS = 2


class NotThisComputer(Exception):
    """The address is not this computer, or the model is relayed elsewhere."""


class ServerUnavailable(Exception):
    """No model server answered at the address, or it answered with an error."""


class ModelMissing(Exception):
    """The server does not have the model the settings name."""


class ContextFull(Exception):
    """The prompt filled the model's window: the rules may have been cut, so the step is not used."""


class StepCutOff(Exception):
    """The answer ran out of room; a cut-off call is never run."""


class NoValidCall(Exception):
    """Every call broke its tool's schema, several steps in a row."""


def wire_name(name):
    return name.replace(".", "__")


def local_address(endpoint):
    """(host, port) of an address on this computer, or NotThisComputer."""
    parts = urlsplit(endpoint or "")
    if parts.scheme != "http" or parts.username or parts.password or parts.query or parts.fragment \
            or parts.path not in ("", "/"):
        raise NotThisComputer()
    host = parts.hostname or ""
    if host == "localhost":
        host = "127.0.0.1"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise NotThisComputer() from None
    if not ip.is_loopback or str(ip) not in ("127.0.0.1", "::1"):
        raise NotThisComputer()
    try:
        port = parts.port or 11434
    except ValueError:
        raise NotThisComputer() from None
    return str(ip), port


class Server:
    """The model server at one local address: JSON in, JSON out, nothing else."""

    def __init__(self, endpoint, timeout=TIMEOUT_S):
        self.host, self.port = local_address(endpoint)
        self.timeout = timeout

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            data = None if body is None else json.dumps(body).encode("utf-8")
            headers = {"Content-Type": "application/json"} if data is not None else {}
            conn.request(method, path, body=data, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
        except (OSError, http.client.HTTPException):
            raise ServerUnavailable() from None
        finally:
            conn.close()
        if 300 <= resp.status < 400:
            raise NotThisComputer()         # never followed: it could point anywhere
        if resp.status == 404 and path == "/api/show":
            raise ModelMissing()
        if resp.status != 200:
            raise ServerUnavailable()
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ServerUnavailable() from None


def _envelope_format(names):
    return {"type": "object", "required": ["calls", "stop"],
            "properties": {
                "calls": {"type": "array", "maxItems": ENVELOPE_MAX_CALLS,
                          "items": {"type": "object", "required": ["name", "input"],
                                    "properties": {"name": {"type": "string", "enum": names},
                                                   "input": {"type": "object"}}}},
                "stop": {"type": "boolean"}}}


class Ollama(Provider):
    name = "local"

    def __init__(self, model, endpoint, server=None):
        if not model:
            raise SystemExit("--model is needed for local (it comes from settings)")
        if not endpoint and server is None:
            raise SystemExit("--endpoint is needed for local (it comes from settings)")
        self.server = server or Server(endpoint)
        self.model = model
        self.mode, self.think = self._look_at_model()
        self.reset()

    def _look_at_model(self):
        if "cloud" in self.model.lower():
            raise NotThisComputer()
        shown = self.server.call("POST", "/api/show", {"model": self.model})
        if shown.get("remote_host") or shown.get("remote_model"):
            raise NotThisComputer()
        caps = shown.get("capabilities") or []
        mode = "tools" if "tools" in caps else "envelope"
        return mode, ("thinking" in caps)

    def reset(self):
        self._messages = []
        self._seen = 0
        self._open = []             # [(id, wire name)] of the last answer's calls, in order
        self._own = {}
        self._names = {}
        self._schemas = {}
        self._step_no = 0

    # -- the request ----------------------------------------------------------
    def _tools(self, view):
        out = []
        for tool in view.tools:
            if tool["name"] in NOT_LOCAL:
                continue
            name = wire_name(tool["name"])
            self._names[name] = tool["name"]
            self._schemas[name] = tool.get("input_schema") or {"type": "object"}
            out.append({"type": "function", "function": {
                "name": name, "description": tool.get("description") or tool["name"],
                "parameters": self._schemas[name]}})
        return out

    def _system(self, view):
        if self.mode == "tools":
            return view.system
        table = [{"name": wire_name(t["name"]), "description": t.get("description") or t["name"],
                  "input_schema": t.get("input_schema") or {"type": "object"}} for t in view.tools
                 if t["name"] not in NOT_LOCAL]
        return (view.system + "\n\nAnswer every step with one JSON object only: "
                '{"calls": [{"name": <a tool name below>, "input": {...}}], "stop": <true when the turn is done>}. '
                f"At most {ENVELOPE_MAX_CALLS} calls a step. Each input must follow its tool's input_schema exactly.\n"
                "Tools:\n" + json.dumps(table, ensure_ascii=False))

    def _first_message(self, view):
        cards = json.dumps(view.digests or {}, ensure_ascii=False, sort_keys=True)
        return {"role": "user", "content": "The cards as they are now (thought.digest of each):\n" + cards
                + "\n\n" + view.person_text()}

    def _result_of(self, id_, given):
        if id_ in self._own:
            return self._own[id_]
        if id_ in given:
            return given[id_].get("content") or {}
        return {"ok": False, "refused": {"code": "provider.not_run", "text": "Not run."}}

    def _results(self, view):
        given = {m.get("id"): m for m in view.messages[self._seen:] if m.get("role") == "tool"}
        if self.mode == "tools":
            return [{"role": "tool", "tool_name": wire, "content": json.dumps(self._result_of(id_, given),
                                                                                ensure_ascii=False, sort_keys=True)}
                    for id_, wire in self._open]
        lines = [{"call": i + 1, "name": wire, "result": self._result_of(id_, given)}
                 for i, (id_, wire) in enumerate(self._open)]
        return [{"role": "user", "content": "Results of your calls, in order:\n"
                 + json.dumps(lines, ensure_ascii=False, sort_keys=True)}]

    def _ask(self, view, tools):
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "system", "content": self._system(view)}] + self._messages,
                "options": {"temperature": 0.0, "num_ctx": NUM_CTX, "num_predict": NUM_PREDICT}}
        if self.think:
            body["think"] = False
        if self.mode == "tools":
            body["tools"] = tools
        else:
            body["format"] = _envelope_format(sorted(self._names))
        answer = self.server.call("POST", "/api/chat", body)
        if int(answer.get("prompt_eval_count") or 0) >= NUM_CTX - CTX_MARGIN:
            raise ContextFull()
        return answer

    # -- reading an answer -------------------------------------------------------
    def _raw_calls(self, message):
        """[(wire name, input or None)] from the answer, in either mode."""
        if self.mode == "tools":
            out = []
            for call in message.get("tool_calls") or []:
                fn = call.get("function") or {}
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = None
                out.append((str(fn.get("name") or ""), args if isinstance(args, dict) else None))
            return out, False
        try:
            env = json.loads(message.get("content") or "")
        except ValueError:
            return [("", None)], False
        if not isinstance(env, dict) or not isinstance(env.get("calls"), list):
            return [("", None)], False
        out = []
        for call in env["calls"][:ENVELOPE_MAX_CALLS]:
            call = call if isinstance(call, dict) else {}
            inp = call.get("input")
            out.append((str(call.get("name") or ""), inp if isinstance(inp, dict) else None))
        return out, bool(env.get("stop"))

    # -- one step ---------------------------------------------------------------
    def step(self, view):
        tools = self._tools(view)
        for _ in range(SELF_REPAIR_ROUNDS):
            if not self._messages:
                self._messages.append(self._first_message(view))
            elif self._open:
                self._messages.extend(self._results(view))
            self._seen = len(view.messages)
            self._open, self._own = [], {}
            self._step_no += 1

            answer = self._ask(view, tools)
            message = answer.get("message") or {}
            raw, said_stop = self._raw_calls(message)
            text = (message.get("content") or "") if self.mode == "tools" else ""
            kept = {"role": "assistant", "content": message.get("content") or ""}
            if self.mode == "tools" and message.get("tool_calls"):
                kept["tool_calls"] = message["tool_calls"]
            self._messages.append(kept)
            if answer.get("done_reason") == "length":
                raise StepCutOff()
            if not raw:
                return Step(text=text, stop=True)

            calls = []
            for idx, (wire, inp) in enumerate(raw):
                id_ = f"ollama-s{self._step_no}-c{idx}"
                self._open.append((id_, wire))
                name = self._names.get(wire)
                if name is None:
                    self._own[id_] = {"ok": False, "refused": {"code": "provider.tool.unknown", "text": "No such tool."}}
                    continue
                if inp is None:
                    self._own[id_] = {"ok": False, "refused": {"code": "provider.schema", "field": "",
                                                               "text": "the input is not a JSON object"}}
                    continue
                fault = schema.first_fault(inp, self._schemas[wire])
                if fault:
                    self._own[id_] = {"ok": False, "refused": {
                        "code": "provider.schema", "field": fault[0], "text": f"{fault[0]}: {fault[1]}"}}
                    continue
                calls.append(ToolCall(id_, name, inp))
            if calls:
                return Step(text=text, tool_calls=calls)
            # every call broke (unparseable, unknown or off its schema): answer them all here, ask again
        raise NoValidCall()
