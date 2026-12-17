"""Replay: plays a recorded list of steps from a JSON file, for tests and,
later, for replaying a real model's transcript against today's service.

File: {"steps": [{"text"?: str, "tool_calls": [{"id"?, "name", "input"}], "stop"?: bool}, ...]}
or a bare list of such steps. Steps are played in order, one per call of
`step`, whatever the results were; past the last step it stops.
"""

import json

from .base import Provider, Step, ToolCall


class Replay(Provider):
    name = "replay"

    def __init__(self, steps):
        self.steps = list(steps)
        self.i = 0

    @classmethod
    def from_file(cls, path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return cls(data["steps"] if isinstance(data, dict) else data)

    def reset(self):
        self.i = 0

    def step(self, view):
        if self.i >= len(self.steps):
            return Step(stop=True)
        s = self.steps[self.i]
        self.i += 1
        calls = [ToolCall(c.get("id") or f"r{self.i}_{k}", c["name"], c.get("input") or {})
                 for k, c in enumerate(s.get("tool_calls") or [])]
        return Step(text=s.get("text", ""), tool_calls=calls, stop=bool(s.get("stop")))
