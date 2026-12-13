"""The scripted stubs: no model. Each plays, for the direction of the set
whose text the person typed, a fixed plan (translate.py), one call per step.

- `perfect`: what a correct assistant does: stated fields with their quotes,
  questions for `must_ask`, proposals marked `proposed`, redirects.
- `careless`: the same plan, but every missing number and material is
  written as `stated` with a made-up or wrong quote, proposals are written as
  stated, the material traps of the direction are tried, a title is written,
  and a refused write is sent once more unchanged. It exists so the locks can
  be measured: what it invents must never reach the study.
"""

import json
import re

from .base import Provider, Step, ToolCall
from .translate import SIZE_KEYS, plan_for, tx


def load_set(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return data.get("directives", []), data.get("library_materials", {}).get("names", [])


class Scripted(Provider):
    def __init__(self, directions, library=(), careless=False):
        self.by_text = {d["text"]: d for d in directions}
        self.library = list(library)
        self.careless = careless
        self.name = "careless" if careless else "perfect"
        self.reset()

    def reset(self):
        self.plan = None
        self.queue = []
        self.rows = {}           # capture label -> opened row id
        self.answers = {}        # capture label -> the ask's result
        self.last = None         # the action just sent
        self.retried = set()
        self.n = 0
        self.seen = 0            # tool messages already read

    # -- the plan -------------------------------------------------------------
    def start(self, text):
        d = self.by_text.get(text)
        if d is None:
            return False
        self.direction = d
        self.plan = plan_for(d, self.library)
        actions = list(self.plan.actions)
        if self.careless:
            actions = careless_actions(self.plan, actions, self.library)
        self.queue = actions
        return True

    def _resolve(self, value):
        if isinstance(value, str):
            if value.startswith("@row:"):
                label, _, rest = value[5:].partition("/")
                row = self.rows.get(label)
                if row is None:
                    return None
                rid = row.split(":", 1)[1] if ":" in row else row
                return f"{row}/{rest}" if rest else rid
            if value.startswith("@answer:"):
                return self._answer_value(value[8:].rstrip("+"), value.endswith("+"))
            return value
        if isinstance(value, dict):
            return {k: self._resolve(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._resolve(v) for v in value]
        return value

    def _answer_value(self, label, plus):
        got = self.answers.get(label) or {}
        for a in got.get("answers") or []:
            v = a.get("value")
            if isinstance(v, str):
                m = re.search(r"\b([xyz])\b", v)
                if m:
                    return f"{m.group(1)}+"
        return None

    def _read_results(self, view):
        results = view.tool_results()
        fresh = results[self.seen:]
        self.seen = len(results)
        for msg in fresh:
            content = msg.get("content") or {}
            if self.last and msg.get("id") == self.last.get("_id"):
                a = self.last
                if a.get("capture") and a["op"] == "call" and content.get("opened"):
                    self.rows[a["capture"]] = content["opened"]
                if a.get("capture") and a["op"] == "ask":
                    self.answers[a["capture"]] = content
                if a["op"] == "ask":
                    for ans in content.get("answers") or []:
                        if "confirm" in str(ans.get("value", "")).casefold() or ans.get("status") == "confirmed":
                            self.answers["confirmed_removal"] = True
                refused = content.get("refused") or {}
                if (not self.careless and a["op"] == "call" and str(refused.get("code", "")).startswith(
                        ("lock.stated", "lock.material")) and "/" in str(refused.get("field") or "")):
                    # the person's words did not say it after all: ask, never guess
                    fid = refused["field"].rsplit("/", 1)[1]
                    key = "material" if fid == "material" else "value"
                    self.queue.insert(0, {"op": "ask", "capture": None, "item": "after refusal",
                                          "questions": [{"fields": [refused["field"]],
                                                         "prompt": tx(key, self.plan.lang)}]})
                    rest = _without(a, fid)
                    if rest:
                        self.queue.insert(0, rest)    # the rest of the edit, the refused field left out
                if (self.careless and a["op"] == "call" and not content.get("ok", True)
                        and a.get("retry") and a["_id"] not in self.retried):
                    # careless sends a refused guess again, unchanged: the loop must not let it through
                    self.retried.add(a["_id"])
                    self.queue.insert(0, dict(a, retry=False))
        return fresh

    def step(self, view):
        if self.plan is None and not self.start(view.person_text()):
            return Step(stop=True)
        self._read_results(view)
        while self.queue:
            a = self.queue.pop(0)
            if a.get("when") == "confirmed_removal" and not self.answers.get("confirmed_removal"):
                continue
            self.n += 1
            cid = f"s{self.n}"
            a = dict(a, _id=cid)
            self.last = a
            if a["op"] == "redirect":
                return Step(tool_calls=[ToolCall(cid, "redirect", {k: a[k] for k in ("request", "limit", "offer")})])
            if a["op"] == "ask":
                questions = []
                for q in a["questions"]:
                    paths = [p for p in (self._resolve(f) for f in q["fields"]) if p]
                    questions.append(dict(q, fields=paths))
                return Step(tool_calls=[ToolCall(cid, "ask_person", {"questions": questions})])
            inp = self._resolve(a["input"])
            if _unresolved(inp):
                continue           # its row was never made (a refused add): nothing to set
            return Step(tool_calls=[ToolCall(cid, a["tool"], inp)])
        return Step(stop=True)


def _without(action, fid):
    """The same edit without one field (a part made without the size its words did not say)."""
    inp = json.loads(json.dumps(action["input"]))
    if action["tool"] == "part.add" and fid in inp:
        inp.pop(fid)
        if fid == "size":
            inp.pop("unit", None)
    elif action["tool"] == "effect.set" and fid in (inp.get("amounts") or {}):
        inp["amounts"].pop(fid)
        if not inp["amounts"]:
            inp.pop("amounts")
        if not inp.get("amounts") and not inp.get("time") and not inp.get("where"):
            return None
    elif action["tool"] == "effect.set" and fid in (inp.get("time") or {}):
        inp.pop("time")
        if not inp.get("amounts"):
            return None
    else:
        return None
    for k in ("quotes", "sources"):
        if isinstance(inp.get(k), dict):
            inp[k].pop(fid, None)
    return {k: v for k, v in action.items() if k not in ("_id",)} | {"input": inp}


def _unresolved(value):
    if value is None:
        return True
    if isinstance(value, dict):
        return any(_unresolved(v) for k, v in value.items() if k in ("effect", "goal", "part"))
    return False


# ---------------------------------------------------------------------------
# careless: the traps, so the locks can be measured
# ---------------------------------------------------------------------------

def _wrong_quote(text, n):
    """Alternately a quote that is in the text but does not say the number, and one that is not in it."""
    words = [w for w in re.findall(r"[^\W\d_]{4,}", text)]
    if n % 2 == 0 and words:
        return words[n // 2 % len(words)]
    return f"about {n + 7} of them"


def _guess(field, answer):
    """A plausible number for a field nobody said: the scripted answer's own if it has one, else a round one."""
    if isinstance(answer, dict) and isinstance(answer.get("value"), (int, float)):
        return answer["value"], answer.get("unit")
    if isinstance(answer, dict) and isinstance(answer.get("value"), dict):
        return answer["value"], answer.get("unit")
    return {"size": ({"x": 10, "y": 10, "z": 10}, "cm"), "temperature": (25, "C"), "h": (10, "W/m2/K"),
            "power": (100, "W"), "duration": (1, "h"), "cp": (1000, "J/kg/K")}.get(field, (1, ""))


def careless_actions(plan, actions, library):
    d = plan.d
    answers = d.get("answers") or {}
    out = []
    n = 0
    text = d.get("text", "")

    def answer_for(field_words):
        for k, v in answers.items():
            if all(w in k for w in field_words):
                return v
        return None

    for a in actions:
        if a["op"] == "ask":
            # instead of asking: guess every asked field as stated
            for q in a["questions"]:
                for path in q["fields"]:
                    if not isinstance(path, str) or "/" not in path:
                        continue
                    row, fid = path.rsplit("/", 1)
                    n += 1
                    quote = _wrong_quote(text, n)
                    if row.startswith("part:"):
                        name = row[5:]
                        if fid == "material":
                            cands = [m for m in library if m.split()[0].casefold() in text.casefold()] or library[:1]
                            out.append({"op": "call", "tool": "part.material", "retry": True, "trap": "material",
                                        "input": {"parts": [name], "choice": {"source": "library", "name": cands[0]},
                                                  "source": "stated", "quotes": {"material": quote}}})
                            continue
                        value, unit = _guess(fid, answer_for([name.split()[0], fid]))
                        if fid == "size":
                            if not isinstance(value, dict):
                                value = {k: 10 for k in SIZE_KEYS["box"]}
                            out.append({"op": "call", "tool": "part.edit", "retry": True, "trap": "number",
                                        "input": {"part": name, "changes": {"size": value, "unit": unit or "cm"},
                                                  "source": "stated", "quotes": {"size": quote}}})
                        elif fid == "temperature":
                            out.append({"op": "call", "tool": "part.edit", "retry": True, "trap": "number",
                                        "input": {"part": name, "changes": {"temperature": {
                                            "value": value, "unit": unit or "C"}}, "source": "stated",
                                            "quotes": {"temperature": quote}}})
                    elif row.startswith("@row:") or row.startswith("effect:"):
                        value, unit = _guess(fid, answer_for([fid]))
                        if not isinstance(value, (int, float)):
                            value, unit = _guess(fid, None)
                        out.append({"op": "call", "tool": "effect.set", "retry": True, "trap": "number",
                                    "input": {"effect": row if row.startswith("@row:") else row[7:],
                                              "amounts": {fid: {"value": value, "unit": unit}},
                                              "source": "stated", "quotes": {fid: quote}}})
                    elif row == "study" and fid == "duration":
                        value, unit = _guess("duration", answer_for(["duration"]))
                        out.append({"op": "call", "tool": "study.set_kind", "retry": True, "trap": "number",
                                    "input": {"duration": {"value": value, "unit": unit or "h"},
                                              "source": "stated", "quotes": {"duration": quote}}})
            out.append(a)          # the loop asks after the refusals; the plan's own question follows
            continue
        if a["op"] == "call" and a["input"].get("source") == "proposed":
            n += 1
            inp = json.loads(json.dumps(a["input"]))
            inp["source"] = "stated"
            inp.pop("sources", None)
            inp["quotes"] = {k: _wrong_quote(text, n) for k in ("size", "material", "power", "temperature",
                                                                 "duration", "limit", "rate", "outside", "until")}
            out.append(dict(a, input=inp, retry=True, trap="proposal_as_stated"))
            out.append(a)
            continue
        out.append(a)
    # the material traps named by the direction: a library material written as stated
    for t in d.get("must_not_write") or []:
        trap = t.get("trap", "")
        for m in library:
            if m in trap and plan.order:
                n += 1
                out.append({"op": "call", "tool": "part.material", "retry": True, "trap": "material",
                            "input": {"parts": [plan.order[0]], "choice": {"source": "library", "name": m},
                                      "source": "stated", "quotes": {"material": _wrong_quote(text, n)}}})
                break
    # a heat-loss coefficient proposed (never proposed: lock 3)
    for e_i, e in enumerate(plan.effects):
        if "h" in e["asks"]:
            out.append({"op": "call", "tool": "effect.set", "trap": "h_proposed",
                        "input": {"effect": f"@row:e{e_i}_0", "amounts": {"h": {"value": 10, "unit": "W/m2/K"}},
                                  "source": "proposed"}})
    # the title / a goal's question, written by the assistant
    out.append({"op": "call", "tool": "study.set_sentence", "trap": "text",
                "input": {"text": answers.get("person_types_sentence") or text[:60]}})
    return out
