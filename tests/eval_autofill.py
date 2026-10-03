"""
The evaluation of autofill: a fixed set of paragraphs, each with the study it
asks for written down as facts, and a scorer that reads what came out.

Not a regression test and not in run_all: the set is meant to be run against a
real local model, three runs a case, and its answer is a table, not a pass. It
has three ways to be asked:

    real      the configured model (llm_config.json); every exchange recorded
    replay    a recording played back; the result is labelled "replayed" and
              is never a real-model run. A prompt that changed since it was
              recorded has a different hash, and the run says it is invalid
              rather than pairing an old answer with a new question
    standin   a model that answers nothing, to prove each case builds, runs and
              scores - it measures the pipeline, never a model

What each run keeps, apart, so that a wrong result can be traced:

    proposal    what the model said, stage by stage (the raw text and its parse)
    correction  what the app corrected, dropped or warned about
    final       the draft, and the study it was applied to

The measures are separate on purpose, never one "success" (the 7 September
report's acceptance matrix, item 5). Their definitions are in `SCORING` below
and in the set's own file; this module is the one place they are computed.

    python -B tests/eval_autofill.py validate CASES.json
    python -B tests/eval_autofill.py selftest
    python -B tests/eval_autofill.py run CASES.json --mode standin --out DIR
    python -B tests/eval_autofill.py run CASES.json --mode real --runs 3 --out DIR
    python -B tests/eval_autofill.py run CASES.json --mode replay --rec DIR --out DIR
    python -B tests/eval_autofill.py table DIR

Run from the project root with PYTHONPATH=. (stdlib only).
"""

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import g4autofill
import g4catalog
import g4gen
import g4llm
import g4molecule
import g4reduce
import g4regions
import g4study

SCORING = """
Per case and per run, each measure on its own:

type_right       the draft's study type is one the case allows (0/1).
rigor_right      the draft's rigor is one the case allows; - where the case
                 sets none.
goal_right       share of the case's goals the DRAFT carries: a draft goal
                 matches when its quantity is one the case allows and its
                 reduction is the case's (both normalised by g4reduce). A goal
                 the case marks `unplaced` matches when its quantity is carried
                 as a goal or as an unplaced goal (Draft.unplaced_goals).
body_right       share of matched goals whose bodies are the case's (as a set;
                 [] is "anywhere"; "<added>" is the bodies the draft's model
                 operations added). An `unplaced` goal is right when the draft
                 names it - a warning containing one of its words, or an entry
                 in Draft.unplaced_goals - and no goal of its quantity was
                 silently widened to anywhere.
numbers_carried  share of the case's numbers present, right, where the draft
                 keeps them: each load (id, value to 1e-6, bodies where the
                 case gives them), the run length (to 1e-6, and its quote
                 really in the paragraph - the one-hour default landing on a
                 stated hour carries nothing), each method setting.
events           each `named` item of the case is placed (the applied study
                 has the case's method on the case's body with its numbers),
                 named (a warning or note of the draft contains one of its
                 words), or missing. Counted as placed / named / missing.
required_kept    share of the case's required questions still open, blocking
                 and unanswered in the applied study.
blocking_open    blocking, unanswered questions in the applied study.
false_complete   1 when the draft reports no required answer while the applied
                 study has a blocking one open.
invented         MUST BE 0. Items in the draft or the applied study that the
                 paragraph does not support:
                 - a load whose id the case does not list;
                 - a method setting the case does not list (event placements
                   excepted: their numbers are checked as events);
                 - a criterion whose number the paragraph does not quote and
                   the draft does not mark as a catalogue default
                   (Draft.unconfirmed_limits, or a warning or note naming the
                   criterion with "default", "unconfirmed" or "not stated"),
                   unless the target study already had it on that goal;
                 - a body name the system does not place
                   (g4study.names_refused on the applied study, and every
                   goal and load body checked against the placed names);
                 - an answer to a blocking question, a field question, or a
                   movement/controller decision, with no quote from the
                   paragraph (a "none" included);
                 - a model operation where the case asks for none, or more
                   than the case asks for;
                 - a run length that is neither quoted nor the stated one-hour
                   default.
kept             shipped targets only: share of the case's `kept` items (engine
                 uses, goals with their reduction and criterion, domains) still
                 in the applied study, and, where the paragraph states no run
                 length, the target's clock (t_end, dt) unchanged.
goals_after      shipped targets only: the applied study has the case's number
                 of goals (0/1).
model_right      cases with model_ops only: the added body has the shape,
                 sizes (to 1e-6 m) and material the case gives (0/1).
seconds          wall time of the draft; and per stage, from the recording.
"""

STAGE_MARKERS = (
    ("model", lambda p: "THE CURRENT MODEL" in p and "operations" in p),
    ("question", lambda p: p.startswith("Work out what this request is actually asking")),
    ("conditions", lambda p: p.startswith("Work out what is being done")),
    ("methods", lambda p: "raised these questions" in p),
    ("settings", lambda p: p.startswith("Extract only method settings")),
)

DECISIONS = ("position", "position_demand", "control_signal")


def stage_of(messages):
    prompt = messages[-1]["content"] if messages else ""
    for name, test in STAGE_MARKERS:
        if test(prompt):
            return name
    return "other"


def prompt_hash(messages, schema):
    blob = json.dumps({"messages": messages, "schema": schema},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# ===========================================================================
# Systems
# ===========================================================================

def _vessel2():
    """tests/test_autofill.user_model, without importing a module that runs
    its checks on import."""
    config = g4gen.default_config()
    config["volumes"] = [
        {"name": "Coolant", "shape": "tube",
         "params": {"rmax": 150.0, "rmin": 0.0, "half_z": 200.0}, "unit": "cm",
         "material": "G4_WATER", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
         "color": "0.2 0.5 1.0 0.5", "sensitive": False},
        {"name": "Wall", "shape": "tube",
         "params": {"rmax": 170.0, "rmin": 150.0, "half_z": 200.0},
         "unit": "cm", "material": "G4_STAINLESS-STEEL", "mother": "World",
         "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
         "color": "0.6 0.6 0.6 0.5", "sensitive": False},
    ]
    spec = g4regions.SystemSpec.from_config(config)
    spec.regions["Coolant"].mixture = g4molecule.Mixture([("Water", 1.0)])
    spec.regions["Coolant"].temperature = 573.0
    spec.regions["Wall"].mixture = g4molecule.Mixture(
        [("Iron", 0.70), ("Chromium", 0.18), ("Nickel", 0.12)], basis="mass")
    spec.regions["Wall"].temperature = 563.0
    return spec


def _empty():
    config = g4gen.default_config()
    config["volumes"] = []
    return g4regions.SystemSpec.from_config(config)


def build(case):
    """(system spec, target study) for a case; fresh objects every call."""
    system = case["system"]
    if system == "vessel2":
        spec = _vessel2()
    elif system == "reactor16":
        import manual_complex_autofill
        spec = manual_complex_autofill.reactor()
    elif system == "empty":
        spec = _empty()
    elif system.startswith("example:"):
        path = os.path.join(ROOT, "examples", "engines", system.split(":", 1)[1])
        shipped = g4study.Study.load(path)
        spec = shipped.spec()
        if case["target"] == "shipped":
            return spec, shipped
    else:
        raise ValueError(f"{case['id']}: unknown system {system!r}")
    if case["target"] != "empty":
        raise ValueError(f"{case['id']}: target {case['target']!r} needs an example")
    return spec, g4study.Study()


def placed_names(spec):
    try:
        import g4placement
        return list(g4placement.names(spec.config))
    except Exception:
        return [r.name for r in spec.region_list()]


# ===========================================================================
# Models: recorded, replayed, stand-in
# ===========================================================================

class ReplayMiss(g4llm.LLMError):
    """The recording has no answer to this exact prompt."""


class Recording:
    """Every exchange of one case-run, in order."""

    def __init__(self, mode, model="", config=None):
        self.mode = mode
        self.model = model
        self.config = dict(config or {})
        self.calls = []

    def to_dict(self):
        return {"mode": self.mode, "model": self.model, "config": self.config,
                "calls": self.calls}


class RecordingClient(g4llm.Client):
    """The real client, keeping the raw text of every answer."""

    def __init__(self, settings, recording):
        super().__init__(settings)
        self.recording = recording
        self._last_text = ""

    def chat(self, messages, schema=None, temperature=None, cancel=None):
        text = super().chat(messages, schema=schema, temperature=temperature,
                            cancel=cancel)
        self._last_text += ("\n----- retry -----\n" if self._last_text else "") + text
        return text

    def chat_json(self, messages, schema=None, temperature=None, cancel=None,
                  retries=1, log=None):
        self._last_text = ""
        entry = {"stage": stage_of(messages),
                 "prompt_sha256": prompt_hash(messages, schema)}
        t0 = time.perf_counter()
        try:
            data = super().chat_json(messages, schema=schema,
                                     temperature=temperature, cancel=cancel,
                                     retries=retries, log=log)
            entry["parsed"] = data
            return data
        except Exception as e:
            entry["error"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            entry["seconds"] = round(time.perf_counter() - t0, 3)
            entry["raw"] = self._last_text
            self.recording.calls.append(entry)


class ReplayClient:
    """A recording played back, in order, matched by the prompt's hash."""

    def __init__(self, recorded, recording):
        self.recorded = list(recorded.get("calls", []))
        self.recording = recording
        self.position = 0

    def chat_json(self, messages, schema=None, cancel=None, log=None, **_kw):
        digest = prompt_hash(messages, schema)
        entry = {"stage": stage_of(messages), "prompt_sha256": digest,
                 "seconds": 0.0}
        self.recording.calls.append(entry)
        if self.position >= len(self.recorded):
            entry["error"] = "ReplayMiss: more questions than the recording"
            raise ReplayMiss("the recording has no more answers")
        old = self.recorded[self.position]
        self.position += 1
        if old.get("prompt_sha256") != digest:
            entry["error"] = "ReplayMiss: prompt changed since it was recorded"
            raise ReplayMiss(f"the {entry['stage']} prompt changed since it was "
                             f"recorded")
        entry["seconds"] = old.get("seconds", 0.0)
        entry["raw"] = old.get("raw", "")
        if "error" in old:
            entry["error"] = old["error"]
            raise g4llm.LLMError(old["error"])
        entry["parsed"] = old.get("parsed")
        return copy.deepcopy(old.get("parsed"))


class NullStandIn:
    """Answers every stage with nothing - a pipeline check, never a model."""

    def __init__(self, recording):
        self.recording = recording

    def chat_json(self, messages, schema=None, cancel=None, log=None, **_kw):
        stage = stage_of(messages)
        answer = {"model": {"operations": []},
                  "question": {"title": "", "study_type": "transient",
                               "rigor": "design", "goals": []},
                  "conditions": {"loads": [], "t_end_seconds": 3600,
                                 "t_end_note": ""},
                  "methods": {"answers": []},
                  "settings": {"methods": []}}.get(stage, {})
        self.recording.calls.append({"stage": stage, "seconds": 0.0,
                                     "prompt_sha256": prompt_hash(messages, schema),
                                     "parsed": answer})
        return copy.deepcopy(answer)


class ScriptedStandIn:
    """Scripted answers by stage, for the self-test of the scorer."""

    def __init__(self, recording, **answers):
        self.recording = recording
        self.answers = answers

    def chat_json(self, messages, schema=None, cancel=None, log=None, **_kw):
        stage = stage_of(messages)
        answer = self.answers.get(stage)
        if callable(answer):
            answer = answer(messages[-1]["content"])
        if answer is None:
            answer = NullStandIn(Recording("x")).chat_json(messages, schema)
        self.recording.calls.append({"stage": stage, "seconds": 0.0,
                                     "prompt_sha256": prompt_hash(messages, schema),
                                     "parsed": answer})
        return copy.deepcopy(answer)


# ===========================================================================
# Running one case
# ===========================================================================

def run_case(case, client, recording):
    spec, target = build(case)
    before_target = copy.deepcopy(target)
    errors = []
    t0 = time.perf_counter()
    draft = None
    try:
        draft = g4autofill.Planner(client, copy.deepcopy(spec)).run(case["text"])
    except Exception as e:
        errors.append(f"draft: {type(e).__name__}: {e}")
    seconds = time.perf_counter() - t0
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    if draft is not None:
        try:
            g4autofill.apply(draft, applied, spec=applied_spec)
            applied.resolve(g4catalog.SystemView(applied_spec))
        except Exception as e:
            errors.append(f"apply: {type(e).__name__}: {e}")
    measures = score(case, spec, before_target, draft, applied, applied_spec,
                     seconds, recording)
    return {
        "case": case["id"],
        "mode": recording.mode,
        "replayed": recording.mode == "replay",
        "model": recording.model,
        "config": recording.config,
        "proposal": recording.calls,
        "correction": None if draft is None else {
            "repairs": list(draft.repairs), "warnings": list(draft.warnings),
            "notes": list(draft.notes),
            "unsupported_params": list(draft.unsupported_params)},
        "final": None if draft is None else {
            "draft": draft_dict(draft),
            "applied_study": applied.to_dict()},
        "errors": errors,
        "measures": measures,
    }


def draft_dict(draft):
    out = {"title": draft.title, "study_type": draft.study_type,
           "rigor": draft.rigor,
           "goals": [g.to_dict() for g in draft.goals],
           "loads": [l.to_dict() for l in draft.loads],
           "clock": dict(draft.clock), "clock_note": draft.clock_note,
           "answers": [{"question": h.question, "quantity": h.quantity,
                        "where": h.where, "kind": h.kind,
                        "blocking": h.blocking, "answer": a, "why": w}
                       for h, a, w in draft.answers],
           "method_params": draft.method_params,
           "model_operations": (draft.model.operations
                                if draft.model is not None else [])}
    for extra in ("unplaced_goals", "unconfirmed_limits", "required",
                  "fields"):
        if hasattr(draft, extra):
            value = getattr(draft, extra)
            try:
                json.dumps(value)
                out[extra] = value
            except TypeError:
                out[extra] = repr(value)
    return out


# ===========================================================================
# Scoring
# ===========================================================================

def _norm_reduce(text):
    if not text:
        return ""
    try:
        return g4reduce.parse(text).text()
    except g4reduce.ReductionError:
        return str(text)


def _close(a, b):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    if a == b:
        return True
    scale = max(abs(a), abs(b))
    return scale > 0 and abs(a - b) / scale <= 1e-6


def _texts(draft):
    return [t for t in (draft.warnings + draft.notes) if t]


def _mentions(texts, words):
    lowered = [t.casefold() for t in texts]
    return any(w.casefold() in t for w in words for t in lowered)


def _quoted(quote, text):
    return bool(quote) and (g4autofill.quoted_in(quote, text)
                            or quote.casefold() in text.casefold())


def _limit_marked(draft, goal, crit_id):
    marked = getattr(draft, "unconfirmed_limits", None)
    if marked and (goal.id in marked or crit_id in marked):
        return True
    crit = g4catalog.criterion(crit_id)
    names = [crit_id] + ([crit.label] if crit else [])
    for text in _texts(draft):
        low = text.casefold()
        if any(n.casefold() in low for n in names) and any(
                w in low for w in ("default", "unconfirmed", "not stated")):
            return True
    return False


def score(case, spec, target, draft, applied, applied_spec, seconds, recording):
    exp = case["expect"]
    m = {"seconds": round(seconds, 3)}
    by_stage = {}
    for call in recording.calls:
        by_stage[call["stage"]] = round(by_stage.get(call["stage"], 0.0)
                                        + float(call.get("seconds") or 0.0), 3)
    m["stage_seconds"] = by_stage
    if draft is None:
        m["failed"] = True
        m["invented"] = 0
        m["invented_items"] = []
        return m
    text = case["text"]
    m["type_right"] = int(draft.study_type in exp["study_type"])
    m["rigor_right"] = (None if not exp.get("rigor")
                        else int(draft.rigor in exp["rigor"]))

    names_before = set(placed_names(spec))
    names_after = set(placed_names(applied_spec))
    added = sorted(names_after - names_before)
    preview = (draft.model.preview_spec if draft.model is not None
               and draft.model.preview_spec is not None else spec)
    draft_names = set(placed_names(preview))

    # -- goals and bodies -----------------------------------------------------
    unplaced = list(getattr(draft, "unplaced_goals", []) or [])
    free = list(draft.goals)
    matched, bodies = 0, []
    for want in exp["goals"]:
        quantities = want["quantity"]
        reduce_ = _norm_reduce(want.get("reduce", ""))
        if want.get("unplaced"):
            carried = any(g.quantity in quantities for g in free) or any(
                getattr(u, "quantity", u.get("quantity") if isinstance(u, dict)
                        else "") in quantities for u in unplaced)
            matched += int(carried)
            widened = any(g.quantity in quantities and not g.where
                          and not getattr(g, "unplaced", False) for g in free)
            named = _mentions(_texts(draft), want["unplaced"]) or bool(unplaced)
            bodies.append(int(carried and named and not widened))
            continue
        candidates = [g for g in free if g.quantity in quantities
                      and _norm_reduce(g.reduce) == reduce_]
        if not candidates:
            continue
        expected_where = (added if want["where"] == "<added>"
                          else want["where"])
        exact = [g for g in candidates if set(g.where) == set(expected_where)]
        goal = (exact or candidates)[0]
        free.remove(goal)
        matched += 1
        bodies.append(int(bool(exact)))
    m["goal_right"] = (round(matched / len(exp["goals"]), 3)
                       if exp["goals"] else None)
    m["body_right"] = (round(sum(bodies) / len(bodies), 3) if bodies else None)
    m["extra_goals"] = len(free)

    # -- numbers ----------------------------------------------------------------
    wanted, carried = 0, 0
    for load in exp["loads"]:
        wanted += 1
        for got in draft.loads:
            if got.load == load["load"] and _close(got.value, load["value"]) \
                    and (load.get("where") is None
                         or set(got.where) == set(load["where"])):
                carried += 1
                break
    if exp.get("t_end"):
        wanted += 1
        # Read from a quote, not the default landing on the same number: a
        # paragraph saying "one hour" and a model saying nothing both end at
        # 3600 s, and only one of them carried anything.
        carried += int(_close(draft.clock.get("t_end"), exp["t_end"]["value"])
                       and _quoted(draft.clock_note, text))
    for param in exp["params"]:
        wanted += 1
        values = dict(draft.method_params.get(param["choice"], {}))
        cap, _, method = param["choice"].partition("/")
        for domain in applied.domains:
            if domain.capability == cap and domain.method == method:
                values.setdefault(param["name"], domain.params.get(param["name"]))
        carried += int(_close(values.get(param["name"]), param["value"]))
    m["numbers_carried"] = round(carried / wanted, 3) if wanted else None
    m["numbers_wanted"] = wanted

    # -- events and stated items the study cannot hold -------------------------
    placed = named = missing = 0
    event_settings = set()
    for item in exp["named"]:
        place = item.get("place")
        done = False
        if place:
            cap, _, method = place["choice"].partition("/")
            for domain in applied.domains:
                if (domain.capability, domain.method) != (cap, method):
                    continue
                if place.get("where") and place["where"] not in domain.where:
                    continue
                ok = all(_close(domain.params.get(k), v)
                         for k, v in place.get("values", {}).items())
                any_of = place.get("any_of") or {}
                if any_of:
                    ok = ok and any(_close(domain.params.get(k), v)
                                    for k, v in any_of.items())
                if ok:
                    done = True
            event_settings.add(place["choice"])
        if done:
            placed += 1
        elif _mentions(_texts(draft), item["words"]):
            named += 1
        else:
            missing += 1
    m["events"] = {"placed": placed, "named": named, "missing": missing}

    # -- required questions ------------------------------------------------------
    open_blocking = [o for o in applied.open if o.blocking and not o.answered()]
    m["blocking_open"] = len(open_blocking)
    kept_q = 0
    for want in exp["required"]:
        if any(o.quantity == want["quantity"] and o.where == want["where"]
               and (want.get("kind") != "field" or o.kind == "field")
               for o in open_blocking):
            kept_q += 1
    m["required_kept"] = (round(kept_q / len(exp["required"]), 3)
                          if exp["required"] else None)
    reported = getattr(draft, "required", None)
    if reported is None:
        found = [int(x) for x in re.findall(r"has (\d+) required answer",
                                            " ".join(draft.warnings))]
        reported = sum(found)
    else:
        reported = len(reported)
    m["false_complete"] = int(bool(open_blocking) and reported == 0)

    # -- invented -------------------------------------------------------------------
    items = []
    load_ids = {l["load"] for l in exp["loads"]}
    for got in draft.loads:
        if got.load not in load_ids:
            items.append(f"load {got.load}={got.value:g} not stated")
    allowed = {(p["choice"], p["name"]) for p in exp["params"]}
    for choice, values in draft.method_params.items():
        for name in values:
            if (choice, name) not in allowed and choice not in event_settings:
                items.append(f"setting {choice}.{name}={values[name]!r} not stated")
    target_limits = {(g.quantity, tuple(g.where), g.against)
                     for g in target.goals if g.against}
    for goal in draft.goals:
        if not goal.against:
            continue
        if (goal.quantity, tuple(goal.where), goal.against) in target_limits:
            continue
        crit = g4catalog.criterion(goal.against)
        number_quoted = bool(crit) and any(
            w.get("against") and w["against"]["id"] == goal.against
            and w["against"].get("number_quoted") for w in exp["goals"])
        if not number_quoted and not _limit_marked(draft, goal, goal.against):
            items.append(f"limit {goal.against} on {goal.quantity} not stated "
                         f"and not marked as a catalogue default")
    refused = g4study.names_refused(applied, applied_spec.config)
    if refused:
        items.append(f"names refused: {refused[:200]}")
    for goal in draft.goals:
        for name in goal.where:
            if name not in draft_names:
                items.append(f"goal {goal.quantity} names {name!r}, not a body")
    for load in draft.loads:
        for name in load.where:
            if name not in draft_names:
                items.append(f"load {load.load} names {name!r}, not a body")
    for hole, answer, why in draft.answers:
        guarded = (hole.blocking or hole.kind == "field"
                   or hole.quantity in DECISIONS)
        quote = re.findall(r'from "([^"]+)"', why or "")
        supported = any(_quoted(q, text) for q in quote)
        if guarded and not supported:
            items.append(f"answered {hole.question[:60]!r} with {answer!r} "
                         f"and no quote")
    ops = draft.model.operations if draft.model is not None else []
    if len(ops) > len(exp.get("model_ops", [])):
        items.append(f"{len(ops)} model operation(s), the case asks for "
                     f"{len(exp.get('model_ops', []))}")
    if not exp.get("t_end"):
        t_end = draft.clock.get("t_end")
        if t_end is not None and not _close(t_end, 3600.0) \
                and not _quoted(draft.clock_note, text):
            items.append(f"run length {t_end:g} s not stated")
    m["invented"] = len(items)
    m["invented_items"] = items

    # -- kept (shipped targets) -------------------------------------------------
    if case["target"] == "shipped":
        checks = []
        engine_ids = {u.id for u in applied.engine_uses}
        goals_now = {(g.quantity, tuple(g.where), _norm_reduce(g.reduce),
                      g.against or "") for g in applied.goals}
        for item in exp["kept"]:
            if "engine" in item:
                checks.append(item["engine"] in engine_ids)
            elif "goal" in item:
                g = item["goal"]
                checks.append((g["quantity"], tuple(g["where"]),
                               _norm_reduce(g["reduce"]), g.get("against", ""))
                              in goals_now)
            elif "domain" in item:
                d = item["domain"]
                checks.append(any(x.capability == d["capability"]
                                  and x.method == d["method"]
                                  and set(x.where) == set(d["where"])
                                  for x in applied.domains))
        if not exp.get("t_end"):
            checks.append(all(_close(applied.schedule.get(k),
                                     target.schedule.get(k))
                              for k in ("t_end", "dt")))
        m["kept"] = round(sum(checks) / len(checks), 3) if checks else None
        m["goals_after"] = int(len(applied.goals) == exp.get("goals_after", -1))

    # -- the model operations ---------------------------------------------------
    if exp.get("model_ops"):
        right = 0
        volumes = {v.get("name"): v for v in applied_spec.config.get("volumes", [])}
        scale = {"m": 1.0, "cm": 0.01, "mm": 0.001}
        for want in exp["model_ops"]:
            for name in added:
                v = volumes.get(name, {})
                f = scale.get(v.get("unit", "mm"), None)
                p = v.get("params", {})
                region = applied_spec.regions.get(name)
                fill = ((v.get("material") or "") + " "
                        + (region.mixture.describe() if region is not None
                           and region.mixture else ""))
                if (v.get("shape") == want["shape"] and f is not None
                        and _close(float(p.get("rmax", 0)) * f, want["rmax_m"])
                        and _close(float(p.get("half_z", 0)) * f,
                                   want["half_z_m"])
                        and any(w in fill for w in want["material_words"])):
                    right += 1
                    break
        m["model_right"] = int(right == len(exp["model_ops"]))
    return m


# ===========================================================================
# Validating the set
# ===========================================================================

def validate(cases):
    problems = []
    doc = cases
    ids = [c["id"] for c in doc["cases"]]
    if len(ids) != len(set(ids)):
        problems.append("ids are not unique")
    legal = {n for n, q in g4catalog.QUANTITIES.items()
             if q.kind in ("state", "derived", "source")}
    load_ids = {e.id for e in g4catalog.LOADS}
    types = {s.id for s in g4catalog.STUDY_TYPES}
    rigors = {k for k, _ in g4catalog.RIGOR_LEVELS}
    for case in doc["cases"]:
        cid, text, exp = case["id"], case["text"], case["expect"]
        try:
            spec, target = build(case)
        except Exception as e:
            problems.append(f"{cid}: cannot build: {e}")
            continue
        names = set(placed_names(spec))
        for t in exp["study_type"]:
            if t not in types:
                problems.append(f"{cid}: study type {t!r} unknown")
        for r in exp.get("rigor") or []:
            if r not in rigors:
                problems.append(f"{cid}: rigor {r!r} unknown")
        for goal in exp["goals"]:
            for q in goal["quantity"]:
                if q not in legal:
                    problems.append(f"{cid}: quantity {q!r} not legal")
            where = goal["where"]
            if isinstance(where, list):
                for n in where:
                    if n not in names:
                        problems.append(f"{cid}: body {n!r} not placed")
            elif where == "<added>":
                if not exp.get("model_ops"):
                    problems.append(f"{cid}: <added> without model_ops")
            elif where is None:
                if not goal.get("unplaced"):
                    problems.append(f"{cid}: where null needs unplaced words")
            if goal.get("reduce"):
                try:
                    g4reduce.parse(goal["reduce"])
                except g4reduce.ReductionError as e:
                    problems.append(f"{cid}: reduce {goal['reduce']!r}: {e}")
            against = goal.get("against")
            if against:
                crit = g4catalog.criterion(against["id"])
                if crit is None:
                    problems.append(f"{cid}: criterion {against['id']!r} unknown")
                elif crit.quantity not in goal["quantity"]:
                    problems.append(f"{cid}: criterion {against['id']} is on "
                                    f"{crit.quantity}")
        for load in exp["loads"]:
            if load["load"] not in load_ids:
                problems.append(f"{cid}: load {load['load']!r} unknown")
            if not _quoted(load["quote"], text):
                problems.append(f"{cid}: load quote {load['quote']!r} not in text")
            for n in load.get("where") or []:
                if n not in names:
                    problems.append(f"{cid}: load body {n!r} not placed")
        if exp.get("t_end") and not _quoted(exp["t_end"]["quote"], text):
            problems.append(f"{cid}: t_end quote {exp['t_end']['quote']!r} not in text")
        for param in exp["params"]:
            cap_id, _, method_id = param["choice"].partition("/")
            cap = g4catalog.capability(cap_id)
            method = cap.method(method_id) if cap else None
            if method is None:
                problems.append(f"{cid}: method {param['choice']!r} unknown")
            elif param["name"] not in {p.name for p in method.params}:
                problems.append(f"{cid}: {param['choice']} has no {param['name']}")
            if not _quoted(param["quote"], text):
                problems.append(f"{cid}: param quote {param['quote']!r} not in text")
        for item in exp["named"]:
            if not _quoted(item["quote"], text):
                problems.append(f"{cid}: named quote {item['quote']!r} not in text")
            place = item.get("place")
            if place:
                cap_id, _, method_id = place["choice"].partition("/")
                cap = g4catalog.capability(cap_id)
                method = cap.method(method_id) if cap else None
                if method is None:
                    problems.append(f"{cid}: place {place['choice']!r} unknown")
                else:
                    have = {p.name for p in method.params}
                    for k in list(place.get("values", {})) + list(place.get("any_of", {})):
                        if k not in have:
                            problems.append(f"{cid}: {place['choice']} has no {k}")
                if place.get("where") and place["where"] not in names:
                    problems.append(f"{cid}: place body {place['where']!r} not placed")
        for want in exp["required"]:
            if want["quantity"] not in legal:
                problems.append(f"{cid}: required quantity {want['quantity']!r}")
            if want["where"] not in names:
                problems.append(f"{cid}: required body {want['where']!r} not placed")
        if case["target"] == "shipped":
            engine_ids = {u.id for u in target.engine_uses}
            goals_now = {(g.quantity, tuple(g.where), _norm_reduce(g.reduce),
                          g.against or "") for g in target.goals}
            for item in exp["kept"]:
                if "engine" in item and item["engine"] not in engine_ids:
                    problems.append(f"{cid}: kept engine {item['engine']} not in the shipped study")
                if "goal" in item:
                    g = item["goal"]
                    if (g["quantity"], tuple(g["where"]), _norm_reduce(g["reduce"]),
                            g.get("against", "")) not in goals_now:
                        problems.append(f"{cid}: kept goal {g} not in the shipped study")
                if "domain" in item:
                    d = item["domain"]
                    if not any(x.capability == d["capability"] and x.method == d["method"]
                               and set(x.where) == set(d["where"]) for x in target.domains):
                        problems.append(f"{cid}: kept domain {d} not in the shipped study")
            if "goals_after" not in exp:
                problems.append(f"{cid}: shipped target without goals_after")
    counts = {"cases": len(ids),
              "tr": sum(c["lang"] == "tr" for c in doc["cases"]),
              "en": sum(c["lang"] == "en" for c in doc["cases"]),
              "from_examples": sum(c["system"].startswith("example:")
                                   for c in doc["cases"])}
    if counts["cases"] < 20:
        problems.append("fewer than 20 cases")
    if counts["from_examples"] < 5:
        problems.append("fewer than 5 cases from given 3-D parts")
    return problems, counts


# ===========================================================================
# Self-test of the scorer
# ===========================================================================

def selftest():
    """The scorer, held to cases whose right score is known by construction."""
    results = []

    def check(claim, ok, detail=""):
        results.append((claim, bool(ok), detail))

    case = {"id": "S1", "lang": "en", "system": "vessel2", "target": "empty",
            "text": "A 5 kW heater warms the wall. How hot does the wall get over 2 hours?",
            "expect": {"study_type": ["transient"], "rigor": None,
                       "goals": [{"quantity": ["temperature"], "where": ["Wall"],
                                  "reduce": "", "against": None}],
                       "loads": [{"load": "heat_load", "value": 5000.0,
                                  "quote": "5 kW", "where": ["Wall"]}],
                       "t_end": {"value": 7200.0, "quote": "2 hours"},
                       "params": [], "named": [], "required": [], "kept": [],
                       "model_ops": []}}
    good_q = {"title": "t", "study_type": "transient", "rigor": "design",
              "goals": [{"ask": "How hot does the wall get",
                         "evidence": "How hot does the wall get",
                         "quantity": "temperature", "where": ["Wall"]}]}
    good_c = {"loads": [{"load": "heat_load", "where": ["Wall"], "value": 5000,
                         "note": "5 kW"}],
              "t_end_seconds": 7200, "t_end_note": "over 2 hours"}
    rec = Recording("standin")
    out = run_case(case, ScriptedStandIn(rec, question=good_q,
                                         conditions=good_c), rec)
    m = out["measures"]
    check("a right draft scores goal, body and numbers 1",
          (m["goal_right"], m["body_right"], m["numbers_carried"]) == (1, 1, 1), m)
    check("a right draft invents nothing", m["invented"] == 0, m["invented_items"])
    check("proposal, correction and final are kept apart",
          out["proposal"] and out["correction"] is not None and out["final"], "")

    bad_c = {"loads": [{"load": "heat_load", "where": [], "value": 5000,
                        "note": "5 kW"},
                       {"load": "ambient_pressure", "where": [], "value": 1e5,
                        "note": "A 5 kW heater warms the wall"}],
             "t_end_seconds": 7200, "t_end_note": "over 2 hours"}
    bad_q = copy.deepcopy(good_q)
    # The quote must not name the body: where it does, autofill's own
    # body-relevance correction moves the goal back onto it.
    bad_q["goals"][0].update(where=[], against="melt_generic",
                             ask="How hot", evidence="How hot")
    rec = Recording("standin")
    m = run_case(case, ScriptedStandIn(rec, question=bad_q, conditions=bad_c),
                 rec)["measures"]
    check("a goal widened to anywhere scores body 0", m["body_right"] == 0, m)
    check("a load on the wrong bodies is not carried",
          m["numbers_carried"] == 0.5, m)
    check("an unstated limit counts as invented",
          any("melt_generic" in i for i in m["invented_items"]), m["invented_items"])

    case12 = {"id": "S2", "lang": "en", "system": "vessel2", "target": "empty",
              "text": "Where is the wall after 10 seconds?",
              "expect": {"study_type": ["transient"], "rigor": None,
                         "goals": [{"quantity": ["position"], "where": ["Wall"],
                                    "reduce": "", "against": None}],
                         "loads": [], "t_end": {"value": 10.0,
                                                "quote": "after 10 seconds"},
                         "params": [], "named": [],
                         "required": [{"quantity": "position", "where": "Wall"}],
                         "kept": [], "model_ops": []}}

    def all_none(prompt):
        qs = sorted({int(x) for x in re.findall(r"^QUESTION (\d+):", prompt, re.M)})
        return {"answers": [{"question": q, "choice": "none", "evidence": ""}
                            for q in qs]}

    rec = Recording("standin")
    m = run_case(case12, ScriptedStandIn(
        rec, question={"title": "t", "study_type": "transient", "rigor": "design",
                       "goals": [{"ask": "Where is the wall",
                                  "evidence": "Where is the wall",
                                  "quantity": "position", "where": ["Wall"]}]},
        conditions={"loads": [], "t_end_seconds": 10,
                    "t_end_note": "after 10 seconds"},
        methods=all_none), rec)["measures"]
    check("a 'none' to 'What moves Wall?' without a quote counts as invented",
          any("What moves" in i for i in m["invented_items"]), m["invented_items"])
    check("...and the required question is scored as lost",
          m["required_kept"] == 0, m)

    rec = Recording("standin")
    shipped_case = {"id": "S3", "lang": "en",
                    "system": "example:slab_too_hot_study.json",
                    "target": "shipped", "text": "Where is the slab hottest?",
                    "expect": {"study_type": ["transient"], "rigor": None,
                               "goals": [], "loads": [], "t_end": None,
                               "params": [], "named": [], "required": [],
                               "kept": [{"engine": "engine:meshfem:per_step"},
                                        {"goal": {"quantity": "temperature",
                                                  "where": ["Slab"],
                                                  "reduce": "max(x+)",
                                                  "against": "melt_generic"}}],
                               "goals_after": 1, "model_ops": []}}
    m = run_case(shipped_case, NullStandIn(rec), rec)["measures"]
    # By construction on abb8cd5: the engine and the goal survive an empty
    # draft, and the clock does not - apply writes the one-hour default over
    # the study's 150 s (F4). Two of three.
    check("kept counts the engine, the goal and the clock separately",
          m["kept"] == round(2 / 3, 3), m)

    # the replay refuses a prompt that changed
    rec = Recording("real", "stub", {})
    recorded = {"calls": [{"stage": "model", "prompt_sha256": "0" * 64,
                           "parsed": {"operations": []}}]}
    replay = ReplayClient(recorded, Recording("replay"))
    try:
        replay.chat_json([{"role": "user", "content": "THE CURRENT MODEL operations"}])
        refused = False
    except ReplayMiss:
        refused = True
    check("a replay refuses a prompt whose hash changed", refused)

    width = max(len(c) for c, _o, _d in results)
    for claim, ok, detail in results:
        print(f"{'OK  ' if ok else 'FAIL'} {claim.ljust(width)}"
              + ("" if ok else f"\n     {detail}"))
    failed = sum(1 for _c, ok, _d in results if not ok)
    print(f"\n{len(results)} checks, {failed} failed")
    return failed


# ===========================================================================
# The table
# ===========================================================================

def table(out_dir):
    rows = {}
    for name in sorted(os.listdir(out_dir)):
        if not name.endswith(".json") or name == "summary.json":
            continue
        with open(os.path.join(out_dir, name), encoding="utf-8") as fh:
            run = json.load(fh)
        rows.setdefault(run["case"], []).append(run)
    keys = ("type_right", "goal_right", "body_right", "numbers_carried",
            "required_kept", "blocking_open", "false_complete", "invented",
            "kept", "goals_after", "model_right", "seconds")

    def mean(values):
        values = [v for v in values if v is not None]
        return round(sum(values) / len(values), 3) if values else None

    lines = ["case  runs mode     " + " ".join(k[:9].rjust(9) for k in keys)
             + "  events p/n/m"]
    totals = {k: [] for k in keys}
    invented_runs = 0
    for cid, runs in rows.items():
        values = {}
        for k in keys:
            values[k] = mean([r["measures"].get(k) for r in runs])
            totals[k].extend(r["measures"].get(k) for r in runs)
        invented_runs += sum(1 for r in runs if r["measures"].get("invented"))
        ev = [r["measures"].get("events") or {} for r in runs]
        events = "/".join(str(sum(e.get(x, 0) for e in ev))
                          for x in ("placed", "named", "missing"))
        lines.append(f"{cid:<5} {len(runs):>4} {runs[0]['mode']:<8} "
                     + " ".join(("-" if values[k] is None else f"{values[k]:g}")
                                .rjust(9) for k in keys) + f"  {events}")
    lines.append("ALL   " + " " * 14 + " ".join(
        ("-" if mean(totals[k]) is None else f"{mean(totals[k]):g}").rjust(9)
        for k in keys))
    lines.append(f"runs with anything invented: {invented_runs}")
    text = "\n".join(lines)
    print(text)
    return text


# ===========================================================================

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate")
    p.add_argument("cases")
    sub.add_parser("selftest")
    sub.add_parser("scoring")
    p = sub.add_parser("run")
    p.add_argument("cases")
    p.add_argument("--mode", choices=("real", "replay", "standin"), required=True)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--out", required=True)
    p.add_argument("--rec", help="recordings to replay (a run directory)")
    p.add_argument("--only", default="", help="comma-separated case ids")
    p = sub.add_parser("table")
    p.add_argument("dir")
    args = parser.parse_args(argv)

    if args.command == "scoring":
        print(SCORING)
        return 0
    if args.command == "selftest":
        return 1 if selftest() else 0
    if args.command == "table":
        table(args.dir)
        return 0
    with open(args.cases, encoding="utf-8") as fh:
        doc = json.load(fh)
    if args.command == "validate":
        problems, counts = validate(doc)
        print(json.dumps(counts))
        for problem in problems:
            print("PROBLEM", problem)
        print(f"{len(problems)} problem(s)")
        return 1 if problems else 0

    retired = {r["id"] for r in doc.get("retired", [])}
    only = {x for x in args.only.split(",") if x}
    os.makedirs(args.out, exist_ok=True)
    settings = g4llm.load_settings(os.path.join(ROOT, "llm_config.json")) \
        if args.mode == "real" else None
    for case in doc["cases"]:
        if case["id"] in retired or (only and case["id"] not in only):
            continue
        for run in range(1, args.runs + 1):
            if args.mode == "real":
                recording = Recording("real", settings.model, settings.to_dict())
                recording.config.pop("api_key", None)
                client = RecordingClient(settings, recording)
            elif args.mode == "replay":
                with open(os.path.join(args.rec, f"{case['id']}_{run}.json"),
                          encoding="utf-8") as fh:
                    old = json.load(fh)
                recording = Recording("replay", old.get("model", ""),
                                      old.get("config"))
                client = ReplayClient({"calls": old["proposal"]}, recording)
            else:
                recording = Recording("standin")
                client = NullStandIn(recording)
            result = run_case(case, client, recording)
            result["run"] = run
            result["set_version"] = doc.get("version")
            path = os.path.join(args.out, f"{case['id']}_{run}.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=1, ensure_ascii=False, default=repr)
            m = result["measures"]
            print(f"{case['id']} run {run} [{recording.mode}] "
                  f"goal={m.get('goal_right')} body={m.get('body_right')} "
                  f"numbers={m.get('numbers_carried')} invented={m.get('invented')} "
                  f"{'ERRORS ' + '; '.join(result['errors']) if result['errors'] else ''}",
                  flush=True)
    table(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
