"""Independent stage-2 review probes. Prints observed behaviour, not a pass gate.

Written for the review in problems.md, which reproduced four defects with it.
Since the fixes, each probe is expected to print a refusal or a nonzero change
where it used to print a silently accepted value; the regression tests that
assert that are in tests/test_typed_ports.py, sections F1 to F4.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g4system import Block, Port, System, RANKS, SystemError
from g4engine import Field

class Source(Block):
    FEEDTHROUGH = "none"
    OUTPUTS = (Port("out", "temperature", "K", rank="profile", frame="depth"),)
    value = None
    def outputs(self, t, y, u):
        return {"out": self.value}

class Sink(Block):
    INPUTS = (Port("in", "temperature", "K", rank="profile", frame="depth", required=True),)
    OUTPUTS = (Port("out", "temperature", "K"),)
    seen = None
    def outputs(self, t, y, u):
        self.seen = u["in"]
        return {"out": -999.0 if self.seen is None else self.seen.reduce()}

def run(value):
    model = System("review")
    source, sink = Source("source"), Sink("sink")
    source.value = value
    model.add(source)
    model.add(sink)
    model.connect("source", "out", "sink", "in")
    try:
        result = model.run(t_end=1, dt=1)
    except SystemError as refused:
        return model, sink, None, f"refused: {refused}"
    return model, sink, result, "accepted"

def attempt(probe):
    try:
        return probe()
    except SystemError as refused:
        return f"refused: {refused}"

if __name__ == "__main__":
    model, sink, result, outcome = run(Field([0, .5, 1], [300, 600], "local", axis="r"))
    print("F1 declared depth, actual axis r:", outcome, "| reader saw:", sink.seen, "| errors:", model.errors())
    model, sink, result, outcome = run(None)
    print("F2 required connected profile sent None:", outcome, "| errors:", model.errors())
    old = Field([0, .5, 1], [300, 600], "local", measures=[1, 1], axis="depth", body="Wall")
    new = Field([0, .5, 1], [300, 600], "local", measures=[1, 9], axis="depth", body="Wall")
    print("F3 changed weighted mean:", old.reduce(), new.reduce(), "reported change:",
          attempt(lambda: RANKS["profile"].change(old, new)))
    changed_axis = Field([0, .5, 1], [300, 600], "local", axis="r", body="Other")
    print("F3 incompatible axis/body change:", attempt(lambda: RANKS["profile"].change(old, changed_axis)))
    source = Source("source")
    source.value = Field([0, 1, .5], [300, 600], "local", axis="depth")
    class ScalarSink(Block):
        INPUTS = (Port("in", "temperature", "K"),)
        OUTPUTS = (Port("out", "temperature", "K"),)
        def outputs(self, t, y, u):
            return {"out": u["in"]}
    model = System("bad reduction")
    model.add(source)
    model.add(ScalarSink("sink"))
    model.connect("source", "out", "sink", "in", reduce="max")
    print("F4 invalid field:", source.value.problems(), "reduction:",
          attempt(lambda: model.run(t_end=1, dt=1).final("sink.out")))
