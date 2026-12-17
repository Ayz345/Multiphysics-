"""The hosted path: one step of the loop through the Claude API.

Only started when the person picked this path in settings. The person's words
and the cards' content leave this computer on it; the panel says so before the
first turn. The key is in this process's environment (the shell put it there
from the Windows Credential Manager); the model's name comes from settings.

Nothing is kept beyond the turn and nothing is written anywhere: no prompt,
no answer, no key. An error leaves this file as its type only.

The official SDK (`anthropic`) is imported when the provider is made, so the
rest of the helper stays standard library only.
"""

import json
import os

from .. import schema
from .base import Provider, Step, ToolCall

MAX_TOKENS = 16000
TIMEOUT_S = 300.0           # one step's request, streamed; the SDK's own retries stay as they are
CUT_OFF = ("max_tokens", "model_context_window_exceeded")
SELF_REPAIR_ROUNDS = 3      # steps in which every call broke its schema, before the turn is given up
UNPARSEABLE_RETRIES = 2     # a step whose tool input was not JSON at all is asked for again


class ModelDeclined(Exception):
    """The model declined the request (stop_reason: refusal)."""


class StepCutOff(Exception):
    """The answer ran out of room in the middle of a tool call; a cut-off call is never run."""


class NoValidCall(Exception):
    """Every call broke its tool's schema, several steps in a row."""


def wire_name(name):
    """The API takes letters, digits, `_` and `-` in a tool's name; the cards' edits have a dot."""
    return name.replace(".", "__")


class Claude(Provider):
    name = "claude"

    def __init__(self, model, client=None, max_tokens=MAX_TOKENS):
        if not model:
            raise SystemExit("--model is needed for claude (it comes from settings)")
        if client is None:
            import anthropic    # the one third-party import of the helper, on this path only
            client = anthropic.Anthropic(timeout=TIMEOUT_S)     # the key: ANTHROPIC_API_KEY of this process
            os.environ.pop("ANTHROPIC_API_KEY", None)           # the client holds it; nothing started later inherits it
        self.client = client
        self.model = model
        self.max_tokens = max_tokens
        self.reset()

    def reset(self):
        self._messages = []         # the turn in the API's own form (thinking blocks are passed back as they came)
        self._seen = 0              # how many of the view's messages were already sent
        self._open = []             # tool_use ids of the last answer, in order
        self._own = {}              # id -> this provider's own refusal for a call it did not pass on
        self._names = {}            # wire name -> the tool's own name
        self._schemas = {}

    # -- the request ----------------------------------------------------------
    def _tools(self, view):
        out = []
        for tool in view.tools:
            name = wire_name(tool["name"])
            self._names[name] = tool["name"]
            self._schemas[name] = tool.get("input_schema") or {"type": "object"}
            # no eager_input_streaming: the step is read whole, so it would only switch off the API's own JSON check
            out.append({"name": name, "description": tool.get("description") or tool["name"],
                        "input_schema": self._schemas[name]})
        return out

    def _first_message(self, view):
        cards = json.dumps(view.digests or {}, ensure_ascii=False, sort_keys=True)
        return {"role": "user", "content": [
            {"type": "text", "text": "The cards as they are now (thought.digest of each):\n" + cards},
            {"type": "text", "text": view.person_text()},
        ]}

    def _results_message(self, view):
        """One tool_result for every tool_use of the last answer: the host's, or this provider's own refusal."""
        given = {m.get("id"): m for m in view.messages[self._seen:] if m.get("role") == "tool"}
        blocks = []
        for id_ in self._open:
            if id_ in self._own:
                content, ok = self._own[id_], False
            elif id_ in given:
                content, ok = given[id_].get("content") or {}, bool(given[id_].get("ok"))
            else:       # the loop did not run it (the turn was cut): say so rather than leave it unanswered
                content, ok = {"ok": False, "refused": {"code": "provider.not_run", "text": "Not run."}}, False
            block = {"type": "tool_result", "tool_use_id": id_,
                     "content": json.dumps(content, ensure_ascii=False, sort_keys=True)}
            if not ok:
                block["is_error"] = True
            blocks.append(block)
        return {"role": "user", "content": blocks}

    def _ask(self, view, tools):
        last = None
        for _ in range(UNPARSEABLE_RETRIES + 1):
            try:
                with self.client.messages.stream(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    thinking={"type": "adaptive"},
                    system=[{"type": "text", "text": view.system, "cache_control": {"type": "ephemeral"}}],
                    tools=tools,
                    messages=self._messages,
                    cache_control={"type": "ephemeral"},    # the turn so far is the next step's prefix
                ) as stream:
                    return stream.get_final_message()
            except ValueError as error:     # a tool input the SDK could not parse at all: ask for the step again
                last = error
        raise last

    # -- one step ---------------------------------------------------------------
    def step(self, view):
        tools = self._tools(view)
        for _ in range(SELF_REPAIR_ROUNDS):
            if not self._messages:
                self._messages.append(self._first_message(view))
            elif self._open:
                self._messages.append(self._results_message(view))
            self._seen = len(view.messages)
            self._open, self._own = [], {}

            message = self._ask(view, tools)
            self._messages.append({"role": "assistant", "content": message.content})
            uses = [b for b in message.content if getattr(b, "type", None) == "tool_use"]
            text = "".join(getattr(b, "text", "") or "" for b in message.content if getattr(b, "type", None) == "text")
            reason = getattr(message, "stop_reason", None)
            if reason == "refusal":
                raise ModelDeclined()
            if reason in CUT_OFF:       # before the no-call check: thinking can use up the room and leave no call
                raise StepCutOff()
            if reason == "pause_turn":  # the API paused its own turn: send the turn back as it is, to go on
                continue
            if not uses:
                return Step(text=text, stop=True)

            calls = []
            for block in uses:
                self._open.append(block.id)
                name = self._names.get(block.name)
                if name is None:
                    self._own[block.id] = {"ok": False, "refused": {"code": "provider.tool.unknown", "text": "No such tool."}}
                    continue
                fault = schema.first_fault(block.input, self._schemas[block.name])
                if fault:       # not passed on and not repaired: the model is told which key, and corrects or asks
                    self._own[block.id] = {"ok": False, "refused": {
                        "code": "provider.schema", "field": fault[0], "text": f"{fault[0]}: {fault[1]}"}}
                    continue
                calls.append(ToolCall(block.id, name, block.input))
            if calls:
                return Step(text=text, tool_calls=calls)
            # every call broke its schema: answer them all here and let the model try again
        raise NoValidCall()
