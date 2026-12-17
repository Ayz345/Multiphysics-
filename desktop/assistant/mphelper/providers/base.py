"""The provider interface: one step of a model, provider-neutral.

    step = provider.step(view)        # View in, Step out

A View is what the loop shows the model (rules, tools, digests, the
conversation so far); a Step is what the model gave back: text (never shown
to the person as such), tool calls, and whether it wants to stop.
"""

from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class Step:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    stop: bool = False


@dataclass
class View:
    """`messages` is the conversation in a neutral form:
    {"role": "person", "text"} - the person's direction (the turn's text)
    {"role": "assistant", "text", "tool_calls": [ToolCall as dict]}
    {"role": "tool", "id", "name", "ok", "content": dict}   - a tool's result (digest or refusal)
    """
    system: str
    tools: list
    messages: list
    language: str = "en"
    digests: dict = field(default_factory=dict)
    turn: str = ""

    def person_text(self):
        for m in self.messages:
            if m.get("role") == "person":
                return m.get("text", "")
        return ""

    def tool_results(self):
        return [m for m in self.messages if m.get("role") == "tool"]


class Provider:
    """What every provider implements. `name` is what the helper reports in
    `ready`. `step` must not block forever: the loop has no timeout of its own
    beyond the turn limit."""

    name = "abstract"

    def step(self, view):
        raise NotImplementedError

    def reset(self):
        """A new turn starts (a scripted provider rewinds; a real one drops nothing it does not keep)."""
