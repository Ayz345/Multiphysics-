"""
What autofill may answer for the user, and what it must leave asked.

Track L's checks, one section per defect, each written to fail on the tree
before its fix (the measured reproductions live in C:/dev/llm_measurements).
Scripted models only: nothing here needs a real one.

N1  A "none" was taken from the model, with no quote, for any question - the
    blocking ones included. Answered "none", stage 7's "What moves Wall?" left
    the draft reporting no required answer and the goal with nothing to
    compute it. The rule (Gate, 3 October 2026):
      - a question the resolver marks as a decision (how a body moves, what
        controls it) or a field question is never answered for the user;
      - a blocking question is never answered "none";
      - "none" anywhere else only with a quote from the request;
      - a draft never reports no required answer while one is open.
"""

import copy
import re

import g4autofill
import g4catalog
import g4gen
import g4molecule
import g4regions
import g4study

CHECKS = []


def check(claim, ok, detail=""):
    CHECKS.append((claim, bool(ok), detail))
    return ok


def vessel():
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Coolant", "shape": "tube",
         "params": {"rmax": 150.0, "rmin": 0.0, "half_z": 200.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"},
        {"name": "Wall", "shape": "tube",
         "params": {"rmax": 170.0, "rmin": 150.0, "half_z": 200.0},
         "unit": "cm", "material": "G4_STAINLESS-STEEL", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"},
    ]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Coolant"].mixture = g4molecule.Mixture([("Water", 1.0)])
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [("Iron", 0.70), ("Chromium", 0.18), ("Nickel", 0.12)], basis="mass")
    return spec


class Scripted:
    """One answer per stage; the method stage is a function of its prompt."""

    def __init__(self, question, conditions, methods):
        self.question, self.conditions, self.methods = question, conditions, methods
        self.method_prompts = []

    def chat_json(self, messages, schema=None, cancel=None, log=None):
        prompt = messages[-1]["content"]
        if "THE CURRENT MODEL" in prompt and "operations" in prompt:
            return {"operations": []}
        if prompt.startswith("Work out what this request is actually asking"):
            return copy.deepcopy(self.question)
        if prompt.startswith("Work out what is being done"):
            return copy.deepcopy(self.conditions)
        if "raised these questions" in prompt:
            self.method_prompts.append(prompt)
            return self.methods(prompt)
        return {"methods": []}


def questions(prompt):
    """[(index, question text, [choice ids])] as the method prompt lists them."""
    out, current = [], None
    for line in prompt.splitlines():
        found = re.match(r"QUESTION (\d+): (.*)", line)
        if found:
            current = (int(found.group(1)), found.group(2), [])
            out.append(current)
        elif current is not None:
            choice = re.match(r'\s*choice "([^"]+)"', line)
            if choice and choice.group(1) != "none":
                current[2].append(choice.group(1))
    return out


def answer_all(choice_of, evidence=""):
    def methods(prompt):
        return {"answers": [{"question": index,
                             "choice": choice_of(text, choices),
                             "evidence": evidence, "why": "scripted"}
                            for index, text, choices in questions(prompt)]}
    return methods


MOVES = "Where is the wall after 10 seconds? A PID controller moves the Wall."
moves_q = {"title": "t", "study_type": "transient", "rigor": "design",
           "goals": [{"ask": "Where is the wall", "evidence": "Where is the wall",
                      "quantity": "position", "where": ["Wall"]}]}
moves_c = {"loads": [], "t_end_seconds": 10, "t_end_note": "after 10 seconds"}


def run(methods, request=MOVES, question=moves_q, conditions=moves_c):
    spec = vessel()
    model = Scripted(question, conditions, methods)
    draft = g4autofill.Planner(model, spec).run(request)
    study = g4study.Study()
    g4autofill.apply(draft, study, spec=spec)
    study.resolve(g4catalog.SystemView(spec))
    return draft, study, model


def decision_open(study):
    return [o for o in study.open if o.quantity in g4study.Study.MOVED_BY_GOAL
            and o.blocking and not o.answered()]


def reported_required(draft):
    listed = getattr(draft, "required", None)
    if listed is not None:
        return len(listed)
    return sum(int(x) for x in re.findall(r"has (\d+) required answer",
                                          " ".join(draft.warnings)))


# -- N1: "none" with no quote, on the decision question ----------------------
raised = g4study.Study()
raised.goals = [g4study.Goal("where", "position", ["Wall"])]
raised.resolve(g4catalog.SystemView(vessel()))
check("N1 a position goal on Wall raises 'What moves Wall?' (precondition)",
      decision_open(raised), "nothing to test: the resolver asks no decision")
draft, study, model = run(answer_all(lambda _t, _c: "none"))
check("N1 a 'none' with no quote does not answer 'What moves Wall?'",
      not any(h.quantity in g4study.Study.MOVED_BY_GOAL
              for h, _a, _w in draft.answers),
      [(h.question[:50], a) for h, a, _w in draft.answers])
check("N1 ...so the applied study still asks it, blocking",
      decision_open(study), [(o.question[:50], o.blocking, o.answer)
                             for o in study.open])
check("N1 the draft never reports no required answer while one is open",
      reported_required(draft) >= len(decision_open(study)) > 0,
      (reported_required(draft), draft.warnings))

# -- N1: a legal method with a quote naming the body - still the user's ------
quote = "A PID controller moves the Wall"
draft, study, _model = run(answer_all(lambda _t, c: c[0] if c else "none",
                                      evidence=quote))
check("N1 a decision is never answered for the user, even with a quote",
      not any(h.quantity in g4study.Study.MOVED_BY_GOAL
              or h.quantity == g4study.Study.CONTROLLER
              for h, _a, _w in draft.answers),
      [(h.question[:50], a) for h, a, _w in draft.answers])

# -- N1: a field question is never answered -----------------------------------
spec = vessel()
planner = g4autofill.Planner(None, spec)
field = g4study.Open(question="The goal asks the largest value ...",
                     quantity="temperature", where="Wall", blocking=True,
                     kind="field", options=[])
for given in ({"choice": "none", "evidence": "the wall"},
              {"value": 500.0, "evidence": "Where is the wall after 10 seconds"}):
    probe = g4autofill.Draft()

    class One:
        def chat_json(self, *_a, **_k):
            return {"answers": [dict(given, question=0)]}

    planner.client = One()
    planner._answer_method_batch(MOVES, probe, [field])
    check(f"N1 a field question is not answered by {given}",
          not probe.answers, [(h.question[:40], a) for h, a, _w in probe.answers])

# -- N1: "none" on any blocking question is refused, quote or not ------------
blocking = g4study.Open(question="What sets the temperature in Wall?",
                        quantity="temperature", where="Wall", blocking=True,
                        kind="choice",
                        options=[("heat", "stack_1d", "Heat - a profile")])
probe = g4autofill.Draft()


class NoneQuoted:
    def chat_json(self, *_a, **_k):
        return {"answers": [{"question": 0, "choice": "none",
                             "evidence": "Where is the wall"}]}


planner.client = NoneQuoted()
planner._answer_method_batch(MOVES, probe, [blocking])
check("N1 a blocking question is never answered 'none', even quoted",
      not probe.answers, [(h.question[:40], a) for h, a, _w in probe.answers])

# -- N1: "none" on an optional question only with a quote --------------------
optional = g4study.Open(question="What is heating it in Wall?",
                        quantity="heat_source", where="Wall", blocking=False,
                        kind="choice",
                        options=[("heat_load", "stated", "A heating power")])
for evidence, taken in (("", False), ("Where is the wall", True)):
    probe = g4autofill.Draft()

    class NoneOptional:
        def chat_json(self, *_a, **_k):
            return {"answers": [{"question": 0, "choice": "none",
                                 "evidence": evidence}]}

    planner.client = NoneOptional()
    planner._answer_method_batch(MOVES, probe, [optional])
    check(f"N1 an optional 'none' {'with' if evidence else 'without'} a quote "
          f"is {'taken' if taken else 'not taken'}",
          bool(probe.answers) == taken,
          [(h.question[:40], a) for h, a, _w in probe.answers])


if __name__ == "__main__":
    width = max(len(c) for c, _o, _d in CHECKS)
    for claim, ok, detail in CHECKS:
        print(f"{'OK  ' if ok else 'FAIL'} {claim.ljust(width)}"
              + ("" if ok else f"\n     {detail}"))
    failed = sum(1 for _c, ok, _d in CHECKS if not ok)
    print(f"\n{len(CHECKS)} checks, {failed} failed")
    raise SystemExit(1 if failed else 0)
