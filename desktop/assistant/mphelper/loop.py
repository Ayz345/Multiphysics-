"""The model loop: provider-neutral, one turn at a time.

    turn.start -> build the view -> provider.step -> each tool call to the host
    -> its digest or refusal back into the view -> ... -> no more calls,
    the turn limit, or turn.cancel -> say (built from structure) -> turn.end

The loop never talks to the service: the host executes every call. What it
enforces itself:
- every call's input is checked against its tool's schema first (`loop.schema`);
- a refused edit is never sent again (same tool, same input: `loop.same_guess`),
  whatever tool it is;
- after `refusal_limit` refusals of one field (a new row's fields counted under
  `<kind>:new/<key>` as well, so a renamed retry is the same attempt) the loop
  stops sending writes of it: it asks the person for an existing row's field,
  and for a new row's it tells the model what to do instead;
- the model's own words reach the person only through `ask_person` and
  `redirect`, and those pass a gate: no claim word, and no number in a
  question that the person did not write.
"""

import json
import queue
import re
import threading
import time

from . import fields, rules, schema, wire
from .log import Log
from .providers.base import ToolCall, View

ASK_AFTER_REFUSAL = {"en": "This was not in your words; please give it.",
                     "tr": "Bu sözlerinizde yoktu; lütfen siz verin."}
NEW_ROW_ADVICE = ("Refused {n} times. Do not send this field again: add the {kind} without it (it then waits on "
                  "its card), then ask the person for it with ask_person.")

# helper-side tools added to the service's list (the service's own ask_person is kept as it comes)
REDIRECT_TOOL = {
    "name": "redirect",
    "description": "Something the person asked for that the cards cannot do: say the limit and what you offer "
                   "instead. Nothing is written to the study.",
    "input_schema": {"type": "object", "additionalProperties": False, "required": ["request", "limit", "offer"],
                     "properties": {"request": {"type": "string"}, "limit": {"type": "string"},
                                    "offer": {"type": "string"}}}}
QUOTES_PROPERTY = {"type": "object", "additionalProperties": {"type": "string"},
                   "description": "for every field you mark stated: the person's exact words it comes from, by "
                                  "field id (\"size\", \"power\", \"material\", ...)"}
# a number as a person writes one; a digit glued to a letter is part of a name or a unit (m2, cm3, UO2, B4C)
NUMBER = re.compile(r"(?<![^\W\d_])\d+(?:[.,]\d+)*")


PART_NAME = {"type": "string", "description": "a part's name as the System card shows it"}


def _part_names(tools):
    """The study's part names as the service listed them when the turn began (the enum of a `part` field)."""
    for t in tools:
        props = ((t.get("input_schema") or {}).get("properties") or {}) if isinstance(t, dict) else {}
        enum = (props.get("part") or {}).get("enum") if isinstance(props.get("part"), dict) else None
        if isinstance(enum, list) and enum:
            return set(enum)
    return set()


def _loosen_names(schema, names):
    """A list of part names is frozen at the turn's start, so a part added in this turn would break it.
    Such an enum becomes a plain string: the service checks that the part exists, on every call."""
    if isinstance(schema, dict):
        enum = schema.get("enum")
        if names and isinstance(enum, list) and enum and set(enum) == names:
            return dict(PART_NAME)
        return {k: _loosen_names(v, names) for k, v in schema.items()}
    if isinstance(schema, list):
        return [_loosen_names(v, names) for v in schema]
    return schema


def model_tools(service_tools):
    """The tools the model sees: the service's list less `study.set_sentence` (the person's own words), each
    edit given a `quotes` property (the app checks stated values against them), part names as plain strings
    (see _loosen_names), plus `redirect`."""
    out = []
    names = _part_names(service_tools or [])
    for t in service_tools or []:
        if not isinstance(t, dict) or t.get("name") == "study.set_sentence":
            continue
        t = json.loads(json.dumps(t))
        if names and "input_schema" in t:
            t["input_schema"] = _loosen_names(t["input_schema"], names)
        if t.get("name") in fields.EDIT_TOOLS:
            t.setdefault("input_schema", {}).setdefault("properties", {})["quotes"] = QUOTES_PROPERTY
        out.append(t)
    if not any(t.get("name") == "ask_person" for t in out):
        out.append({"name": "ask_person", "description": "Ask the person what they did not say.",
                    "input_schema": {"type": "object", "required": ["questions"],
                                     "properties": {"questions": {"type": "array"}}}})
    out.append(REDIRECT_TOOL)
    return out


def _numbers(text):
    """The numbers a text holds, a decimal comma read as a point and a grouping mark dropped."""
    out = set()
    for n in NUMBER.findall(str(text or "")):
        out.add(n.replace(",", "."))
        out.add(n.replace(",", "").replace(".", ""))
        try:
            out.add(repr(float(n.replace(",", "."))))
        except ValueError:
            pass
    return out


def _foreign_number(text, allowed):
    """A number in `text` that is not one of the person's (compared after normalising , and .)."""
    for n in NUMBER.findall(str(text or "")):
        forms = {n.replace(",", "."), n.replace(",", "").replace(".", "")}
        try:
            forms.add(repr(float(n.replace(",", "."))))
        except ValueError:
            pass
        if not forms & allowed:
            return True
    return False


def _same(input_a, input_b):
    def strip(d):
        return {k: v for k, v in (d or {}).items() if k not in ("quotes", "open")} if isinstance(d, dict) else d
    return json.dumps(strip(input_a), sort_keys=True) == json.dumps(strip(input_b), sort_keys=True)


class Cancelled(Exception):
    pass


class Turn:
    def __init__(self, start, tools):
        self.id = start["turn"]
        self.text = start["text"]
        self.language = start.get("language") or "en"
        self.digests = dict(start.get("digests") or {})
        self.tools = {t.get("name"): t for t in tools}
        self.allowed_numbers = _numbers(self.text)   # the person's own numbers this turn (answers added)
        self.refused_calls = []          # (tool, input) refused before: never sent again
        self.refusals = {}               # field path -> count
        self.asked_fields = set()
        self.rows = []                   # the phrase -> card rows, from structure
        self.counts = {"steps": 0, "calls": 0, "accepted": 0, "refused": 0, "proposed": 0, "asked": 0,
                       "asked_by_loop": 0, "redirects": 0, "blocked": 0, "dropped_text": 0, "prompt_dropped": 0}


class Loop:
    def __init__(self, provider, reader, writer, log=None, max_steps=80, refusal_limit=2):
        self.provider = provider
        self.out = wire.Channel(None, writer, wire.HOST_TO_HELPER)
        self.reader = reader
        self.log = log or Log(None)
        self.max_steps = max_steps
        self.refusal_limit = refusal_limit
        self.inbox = queue.Queue()
        self.n = 0
        self.turn = None

    # -- the stream ---------------------------------------------------------
    def _read(self):
        while True:
            try:
                line = self.reader.readline()
            except Exception as error:         # a broken stream ends the helper, by type only
                self.inbox.put(wire.WireError("bad_line", type(error).__name__))
                self.inbox.put(None)
                return
            if line == "":
                self.inbox.put(None)
                return
            try:
                self.inbox.put(wire.decode(line, wire.HOST_TO_HELPER))
            except wire.WireError as error:
                self.inbox.put(error)

    def send(self, message):
        wire.check(message, wire.HELPER_TO_HOST)
        self.out.send(message)
        self.log.event("send", type=message["type"], tool=message.get("tool"))

    def _next(self, block=True):
        """The next good message; a bad line is answered with `error` and skipped."""
        while True:
            try:
                item = self.inbox.get(block=block)
            except queue.Empty:
                return False
            if isinstance(item, wire.WireError):
                self.send({"type": "error", "code": item.code, "detail": item.detail})
                self.log.event("error", code=item.code)
                continue
            return item

    def serve(self):
        threading.Thread(target=self._read, daemon=True).start()
        self.send({"type": "ready", "version": wire.VERSION, "provider": self.provider.name})
        while True:
            message = self._next()
            if message is None or message["type"] == "bye":
                self.log.event("end")
                return
            try:
                if message["type"] == "turn.start":
                    self.run_turn(message)
                elif message["type"] == "turn.cancel":
                    continue      # nothing running: a late cancel is harmless
                else:
                    self.send({"type": "error", "code": "no_turn", "detail": message["type"]})
            except Exception as error:     # never a traceback: it can hold the person's words
                self.log.event("error", code="internal")
                try:
                    self.send({"type": "error", "code": "internal", "detail": type(error).__name__})
                except Exception:
                    return
                self.turn = None

    # -- one turn -----------------------------------------------------------
    def run_turn(self, start):
        tools = model_tools(start.get("tools"))
        turn = self.turn = Turn(start, tools)
        self.log.event("start", turn_n=self.log.turn_n, n=len(tools))
        self.log.turn_n += 1
        messages = [{"role": "history", "text": h.get("text", ""), "rows": h.get("rows") or []}
                    for h in (start.get("history") or []) if isinstance(h, dict)]
        messages.append({"role": "person", "text": turn.text})
        view = View(system=rules.system_text(turn.language), tools=tools, messages=messages,
                    language=turn.language, digests=turn.digests, turn=turn.id)
        self.provider.reset()
        stop = "no_calls"
        try:
            for _ in range(self.max_steps):
                self._poll_cancel()
                t0 = time.monotonic()
                try:
                    step = self.provider.step(view)
                except Exception as error:     # a provider's fault: its type, never its words
                    self.send({"type": "error", "code": "provider", "turn": turn.id,
                               "detail": type(error).__name__})
                    stop = "provider"
                    break
                turn.counts["steps"] += 1
                if step.text:
                    turn.counts["dropped_text"] += 1      # free prose is not shown (rules.WORDS)
                calls = []
                for c in step.tool_calls or []:
                    if isinstance(c, ToolCall):
                        calls.append(c)
                    elif isinstance(c, dict):
                        calls.append(ToolCall(str(c.get("id") or ""), str(c.get("name") or ""), c.get("input")))
                view.messages.append({"role": "assistant", "text": step.text,
                                      "tool_calls": [c.__dict__ for c in calls]})
                self.log.event("step", n=len(calls), ms=int((time.monotonic() - t0) * 1000))
                if not calls:
                    stop = "no_calls"
                    break
                for call in calls:
                    content = self.execute(call)
                    view.messages.append({"role": "tool", "id": call.id, "name": call.name,
                                          "ok": bool(content.get("ok")), "content": content})
                    if content.get("digests"):
                        view.digests.update(content["digests"])
                if step.stop:
                    stop = "stopped"
                    break
            else:
                stop = "turn_limit"
                self.send({"type": "error", "code": "turn_limit", "turn": turn.id})
        except Cancelled:
            stop = "cancelled"
        except Exception as error:      # a fault of the loop itself: end the turn cleanly, by type only
            stop = "internal"
            self.send({"type": "error", "code": "internal", "turn": turn.id, "detail": type(error).__name__})
        if turn.rows:
            self.send({"type": "say", "kind": "mapping", "rows": turn.rows})
        summary = dict(turn.counts, stop=stop)
        self.send({"type": "turn.end", "turn": turn.id, "summary": summary})
        self.log.event("end", stop=stop, steps=turn.counts["steps"], calls=turn.counts["calls"],
                       refused=turn.counts["refused"], accepted=turn.counts["accepted"],
                       asked=turn.counts["asked"])
        self.turn = None
        return summary

    def _poll_cancel(self):
        """A cancel that came while the provider was thinking; other early messages wait their turn."""
        held = []
        while True:
            item = self._next(block=False)
            if item is False:
                break
            if item is None:
                held.append(None)
                break
            if item["type"] == "turn.cancel":
                for h in held:
                    self.inbox.put(h)
                raise Cancelled()
            held.append(item)
        for h in held:
            self.inbox.put(h)

    def _wait(self, kind, id_):
        """The host's answer to call `id_`; turn.cancel or the end of the stream cancels the turn."""
        while True:
            message = self._next()
            if message is None:
                self.inbox.put(None)
                raise Cancelled()
            if message["type"] == "turn.cancel":
                raise Cancelled()
            if message["type"] == kind and message.get("id") == id_:
                return message
            # a stale answer (a call of a cancelled turn) or something out of place
            self.send({"type": "error", "code": "bad_message", "turn": self.turn.id,
                       "detail": f"unexpected {message['type']}"})

    def _call_id(self):
        self.n += 1
        return f"c{self.n}"

    @staticmethod
    def _refusal(code, text, field=None):
        out = {"ok": False, "refused": {"code": code, "text": text}}
        if field:
            out["refused"]["field"] = field
        return out

    def execute(self, call):
        turn = self.turn
        turn.counts["calls"] += 1
        tool = turn.tools.get(call.name)
        if tool is None:
            self.log.event("call", tool="unknown_tool")
            return self._refusal("loop.tool.unknown", "No such tool.")
        fault = schema.first_fault(call.input, tool.get("input_schema") or {"type": "object"})
        if fault or not isinstance(call.input, dict):
            path, reason = fault or ("(input)", "type: object")
            self.log.event("call", tool=call.name, code="loop.schema")
            return self._refusal("loop.schema", f"{path}: {reason}", path)
        if call.name == "redirect":
            return self._redirect(call)
        if call.name == "ask_person":
            return self._ask(call.input.get("questions") or [], by_loop=False)
        if call.name not in fields.EDIT_TOOLS:
            return self._send(call, None)
        for name, given in turn.refused_calls:
            if name == call.name and _same(given, call.input):
                turn.counts["blocked"] += 1
                self.log.event("call", tool=call.name, code="loop.same_guess")
                return self._instead(call, "loop.same_guess", "The same call was refused before.")
        paths = fields.counted(call.name, call.input)
        over = [p for p in paths if turn.refusals.get(p, 0) >= self.refusal_limit]
        if over:
            turn.counts["blocked"] += 1
            self.log.event("call", tool=call.name, code="loop.refusal_limit")
            return self._instead(call, "loop.refusal_limit", "This field was refused before.", over)
        return self._send(call, fields.written(call.name, call.input))

    def _send(self, call, written):
        id_ = self._call_id()
        self.send({"type": "tool.call", "id": id_, "tool": call.name, "input": call.input})
        result = self._wait("tool.result", id_)
        content = {k: result[k] for k in ("ok", "digest", "refused", "result", "opened", "marks") if k in result}
        self.log.event("result", tool=call.name, ok=result["ok"],
                       code=(result.get("refused") or {}).get("code"))
        if written is not None:
            self._account(call, written, result)
        return content

    def _account(self, call, written, result):
        turn = self.turn
        quotes = call.input.get("quotes") if isinstance(call.input.get("quotes"), dict) else {}
        refused = result.get("refused") if isinstance(result.get("refused"), dict) else None
        if refused or not result["ok"]:
            turn.counts["refused"] += 1
            turn.refused_calls.append((call.name, json.loads(json.dumps(call.input))))
            named = (refused or {}).get("field")
            if named:
                counted = [named]
                kind = fields.NEW_ROWS.get(call.name)
                if kind and "/" in named:
                    counted.append(f"{kind}:new/{named.rsplit('/', 1)[1]}")
            else:
                counted = fields.counted(call.name, call.input)
            for path in counted:
                turn.refusals[path] = turn.refusals.get(path, 0) + 1
            target = named or written[0][0]
            words = fields.quote_of(call.input, target)
            if words is None and len(quotes) == 1:
                words = next(iter(quotes.values()))
            turn.rows.append({"words": words, "to": target, "status": "refused",
                              "code": (refused or {}).get("code"), "text": (refused or {}).get("text")})
            return
        turn.counts["accepted"] += 1
        for path, _v in written:
            if path.startswith("call:"):
                continue
            source = fields.source_of(call.input, path)
            if source == "proposed":
                turn.counts["proposed"] += 1
            turn.rows.append({"words": fields.quote_of(call.input, path), "to": path,
                              "status": "proposed" if source == "proposed" else "went", "source": source})

    def _instead(self, call, code, text, paths=None):
        """What the loop does in place of a refused guess: ask the person for an existing row's field; for a
        new row's field (it does not exist yet) or a call with no field, tell the model what to do instead."""
        paths = paths or fields.counted(call.name, call.input)
        askable = [p for p in paths if not fields.is_new(p) and p not in self.turn.asked_fields
                   and not p.endswith("/remove")]
        new = [p for p in paths if fields.is_new(p)]
        if call.name in fields.NEW_ROWS or (new and not askable):
            # the row does not exist yet: there is no field to ask; say what to do instead
            first = new[0] if new else paths[0]
            kind = fields.NEW_ROWS.get(call.name) or "row"
            return self._refusal(code, text + " " + NEW_ROW_ADVICE.format(
                n=max([self.turn.refusals.get(p, 0) for p in paths] + [1]), kind=kind), first)
        answer = None
        if askable:
            prompt = ASK_AFTER_REFUSAL.get(self.turn.language, ASK_AFTER_REFUSAL["en"])
            answer = self._ask([{"fields": askable, "prompt": prompt}], by_loop=True)
        out = self._refusal(code, text + (" The person is asked." if answer else ""), paths[0])
        out["asked"] = askable if answer else []
        out["answer"] = answer
        return out

    # -- the model's own words: ask_person and redirect, through a gate -------------
    def _ask(self, questions, by_loop):
        turn = self.turn
        clean, refused = [], []
        for i, q in enumerate(questions if isinstance(questions, list) else []):
            if not isinstance(q, dict):
                continue
            paths = [str(p) for p in (q.get("fields") or []) if isinstance(p, (str, int, float))]
            prompt, why = str(q.get("prompt") or ""), str(q.get("why") or "")
            bad = None
            if not by_loop:
                if rules.claim_hits(prompt + " " + why):
                    bad = "loop.claim_phrase"
                elif _foreign_number(prompt + " " + why, turn.allowed_numbers):
                    bad = "loop.prompt.number"
            if bad and not paths:
                refused.append({"question": i, "code": bad})
                continue
            if bad:
                # the field says what it is (the host labels it from the service); the model's words go
                prompt, why = "", ""
                turn.counts["prompt_dropped"] += 1
            clean.append({"fields": paths, "prompt": prompt, **({"why": why} if why else {})})
        if not clean:
            self.log.event("ask", n=0, code=refused[0]["code"] if refused else None)
            out = self._refusal(refused[0]["code"] if refused else "loop.ask.empty",
                                "A question with no card field may not hold a claim or a number the person "
                                "did not write." if refused else "No question to ask.")
            out["refused"]["questions"] = refused
            return out
        flat = [p for q in clean for p in q["fields"]]
        turn.asked_fields.update(flat)
        turn.counts["asked_by_loop" if by_loop else "asked"] += len(clean)
        id_ = self._call_id()
        self.send({"type": "ask", "id": id_, "fields": flat, "questions": clean})
        self.log.event("ask", n=len(clean), fields=len(flat))
        answer = self._wait("person.answer", id_)
        for row in clean:
            turn.rows.append({"words": None, "to": row["fields"], "status": "asked", "by": "loop" if by_loop
                              else "assistant"})
        for a in answer["answers"]:
            if isinstance(a, dict) and a.get("status") == "given":
                turn.allowed_numbers |= _numbers(a.get("value"))     # the person's own answer, in their words
        self.log.event("answer", n=len(answer["answers"]))
        out = {"ok": True, "answers": answer["answers"], "digests": answer.get("digests") or {}}
        if refused:
            out["refused_questions"] = refused
        return out

    def _redirect(self, call):
        turn = self.turn
        i = call.input
        if rules.claim_hits(str(i.get("request") or "") + " " + str(i.get("offer") or "")):
            self.log.event("call", tool="redirect", code="loop.claim_phrase")
            return self._refusal("loop.claim_phrase", "A redirect's request and offer may not claim a result; "
                                                      "say the limit and the offer plainly.")
        turn.counts["redirects"] += 1
        self.send({"type": "say", "kind": "refusal", "key": "assistant.redirect",
                   "rows": [{"request": str(i.get("request") or ""), "limit": str(i.get("limit") or ""),
                             "offer": str(i.get("offer") or "")}]})
        self.log.event("say", type="say", n=1)
        return {"ok": True, "said": True}
