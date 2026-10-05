"""
Reviewer's probes for side track L's merge (ea30c62), round 1.

    python tests/repro_trackL.py

Prints, never asserts; a refusal is printed, not raised. No real model and no
window: the model is a one-answer object, as tests/test_autofill_checks.py
drives one batch. See problems_trackL.md.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4autofill  # noqa: E402
import g4catalog  # noqa: E402
import g4gen  # noqa: E402
import g4regions  # noqa: E402
import g4study  # noqa: E402

MOVES = "Where is the wall after 10 seconds? A PID controller moves the Wall."
config = g4gen.default_config()
config["volumes"] = [{"name": "Wall", "shape": "box",
                      "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
                      "unit": "cm", "material": "G4_Fe", "mother": "World",
                      "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}]
spec = g4regions.SystemSpec.from_config(config)
view = g4catalog.SystemView(spec)
planner = g4autofill.Planner(None, spec)


def one(value, evidence):
    class One:
        def chat_json(self, *_a, **_k):
            return {"answers": [{"question": 0, "value": value,
                                 "evidence": evidence, "why": "scripted"}]}
    return One()


print("=" * 72)
print("L1  A method question's `value`, and the quote it cites")
print("=" * 72)
print("request:", repr(MOVES), "- its only number is 10 (seconds)")
study = g4study.Study("probe")
study.goals = [g4study.Goal("temperature", "temperature", ["Wall"], id="g1")]
study.resolve(view)
asked = [o for o in study.open if o.kind in g4study.Open.ANSWERED_BY_A_VALUE
         and not o.answered()]
print("the resolver asks:", [(o.kind, o.blocking, o.question[:60]) for o in asked])
for hole in asked:
    for value, evidence in ((42.0, "after 10 seconds"), (10.0, "after 10 seconds"),
                            (42.0, "A PID controller moves the Wall")):
        draft = g4autofill.Draft()
        planner.client = one(value, evidence)
        try:
            planner._answer_method_batch(MOVES, draft, [hole])
            kept = [a for _h, a, _w in draft.answers]
            line = f"  value {value:g}, quote {evidence!r}: draft keeps {kept}"
            if kept:
                planner._audit(draft, MOVES)
                target = g4study.Study.from_dict(study.to_dict())
                done = g4autofill._apply_in_place(draft, target, spec=spec)
                target.resolve(view)
                held = [(o.question[:40], o.answer) for o in target.open if o.answer is not None]
                line += (f"; after the audit {[a for _h, a, _w in draft.answers]}; "
                         f"Apply says {[d for d in done if 'nswer' in d]}; the study holds {held}")
                if 42.0 in [a for _q, a in held]:
                    line += "   <-- a number not in its quote reached the study"
            else:
                line += f"; said {[w[:80] for w in draft.warnings]}"
            print(line)
        except Exception as e:  # a refusal is an outcome
            print(f"  value {value:g}, quote {evidence!r}: RAISED {type(e).__name__}: {e}")

print()
print("the eval's scorer (tests/eval_autofill.py, 'invented'): an answer is")
print("counted only when it is guarded and has no quote in the paragraph; a")
print("quote present is enough, whatever number it holds.")
src = open(os.path.join(ROOT, "tests", "eval_autofill.py"), encoding="utf-8").read()
print("  scorer compares an answer's value with its quote's numbers:",
      "stated_numbers" in src.split("for hole, answer, why in draft.answers")[-1][:800])

print()
print("=" * 72)
print("K2  (Gate's ask 1) an answer reaches only a question a value answers")
print("=" * 72)
field = g4study.Study("k2")
field.goals = [g4study.Goal("hottest", "temperature", ["Wall"], reduce="max", id="g1")]
field.resolve(view)
for o in field.open:
    live, why_not = g4autofill._live_question(field, o)
    print(f"  {o.kind} question {o.question[:50]!r}: goes to "
          f"{(live.kind, live.question[:40]) if live else None}; {why_not[:90]}")
