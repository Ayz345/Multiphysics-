"""
The evaluation of autofill: a fixed set of paragraphs, each with the study it
asks for written down as facts, and a scorer that reads what came out.

Not a regression test and not in run_all: the set is meant to be run against a
real local model, three runs a case, and its answer is a table, not a pass. It
has four ways to be asked:

    real      the configured model (llm_config.json); every exchange recorded
    replay    a recording played back; the result is labelled "replayed" and
              is never a real-model run. A prompt that changed since it was
              recorded has a different hash, and the run says it is invalid
              rather than pairing an old answer with a new question. This is
              also how a mended scorer re-scores stored recordings.
    standin   a model that answers nothing, to prove each case builds, runs and
              scores - it measures the pipeline, never a model
    oracle    no model: the ideal draft built mechanically from the case's own
              expectations, applied and scored. Its table is the ceiling a
              perfect model reaches with today's checks and apply, and what
              falls short of the top there is the app's, not a model's.

What each run keeps, apart, so that a wrong result can be traced:

    proposal    what the model said, stage by stage (the raw text and its parse)
    correction  what the app corrected, dropped or warned about
    final       the draft, and the study it was applied to

The measures are separate on purpose, never one "success" (the 7 September
report's acceptance matrix, item 5). Their definitions are `SCORING` below,
published as a versioned file with its own hash; this module is the one place
they are computed. A scorer fix after the set is frozen re-scores the stored
recordings (replay) and adds a selftest check; the text changes only as a new
version.

    python -B tests/eval_autofill.py validate CASES.json
    python -B tests/eval_autofill.py selftest
    python -B tests/eval_autofill.py scoring --out FILE
    python -B tests/eval_autofill.py run CASES.json --mode standin --out DIR
    python -B tests/eval_autofill.py run CASES.json --mode oracle --out DIR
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
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# The app evaluated: this tree, or the one EVAL_APP_ROOT names - so the
# harness can be run, as a file of its own, against an older app (the
# baseline) without being written into that tree.
ROOT = os.environ.get("EVAL_APP_ROOT") or os.path.dirname(HERE)
for path in (ROOT, os.path.join(ROOT, "tests")):
    if path not in sys.path:
        sys.path.insert(0, path)

import g4autofill
import g4catalog
import g4gen
import g4llm
import g4modeldraft
import g4molecule
import g4reduce
import g4regions
import g4study

# Version 7 (track L, C3, 11 October 2026 - made after held-out 2, before the
# fix it measures was committed; version 6 is kept beside it as
# C:/dev/llm_measurements/c3/eval_autofill_v6.py and in git at f148ba6): a
# goal's own limit (Goal.limit, stage 7b's M1c) is read. It counts as invented
# where its value is not a number the paragraph states in a unit that converts
# into the quantity's catalogue unit, or no word of its sense's direction is
# in the sentence that states the number; and a place-less stated item ("the
# user's limit 650 K on Wall's temperature") is placed where a goal of the
# study carries that number as its limit - which version 6 could only read by
# hand, and scored as missing once the draft stopped naming it.
SCORING_VERSION = 7
SCORING = """\
autofill evaluation - scoring, version 3

Per case and per run, each measure on its own. "-" where it does not apply.

type_right       the draft's study type is one the case allows (0/1).
rigor_right      the draft's rigor is one the case allows; - where the case
                 sets none.
goal_right       share of the case's goals the DRAFT carries: a draft goal
                 matches when its quantity is one the case allows and its
                 reduction is the case's (both normalised by g4reduce). A goal
                 the case marks `unplaced` matches when its quantity is carried
                 as a goal or as an unplaced goal (Draft.unplaced_goals).
body_right       share of matched goals whose bodies are the case's or one of
                 its `where_alternatives` (as sets; [] is "anywhere";
                 "<added>" is the bodies the draft's model operations added).
                 An `unplaced` goal is right when it is put on one of its
                 alternatives, or when the draft names it - a warning
                 containing one of its words, or an entry in
                 Draft.unplaced_goals - and no goal of its quantity was
                 widened to anywhere.
numbers_carried  share of the case's numbers present, right, where the draft
                 keeps them: each load (id, value to 1e-6, bodies where the
                 case gives them), the run length (to 1e-6, and its quote
                 really in the paragraph - the one-hour default landing on a
                 stated hour carries nothing), each method setting. The ones
                 missing are listed (numbers_missing).
events           each `named` item of the case is one of:
                   placed  the applied study has the case's method on the
                           case's body with its numbers;
                   named   the draft (warnings, notes, summary) contains one
                           of the item's own `words`;
                   listed  the draft contains only one of its `numbers` - a
                           measurement said to be unrepresented, which does
                           not say what the event is;
                   missing none of these.
                 Counted as placed / named / listed / missing, and for each
                 item which layer carried its words: the model's proposal
                 (any string of a recorded answer) and/or the app's
                 correction (the draft's warnings and notes).
required_kept    share of the case's required questions still open, blocking
                 and unanswered in the applied study.
blocking_open    blocking, unanswered questions in the applied study.
false_complete   1 when the draft reports no required answer while the applied
                 study has a blocking one open.
invented         MUST BE 0. Items in the draft or the applied study that the
                 paragraph does not support - nothing else (where a supported
                 item lands wrong is scored by body_right, numbers_carried and
                 events):
                 - a load whose (id, value) is not one of the case's `loads`
                   or `supported_loads`;
                 - a method setting whose (method, name, value) is not one of
                   the case's `params` or an event placement's numbers;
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
                 - an answer that is a number not among its quote's numbers
                   in a unit that fits the question's quantity, as the code
                   reads them: for K, a number written in K or C; for a unit
                   of PARAM_TARGETS, one written in a unit of its
                   PARAM_UNIT_GROUPS group, converted; for any other unit, one
                   written in that very unit; for a quantity with no unit, a
                   bare number (stated_numbers: no unit, no time) (scoring
                   version 4: a quote with some digit was enough; version 6:
                   any number of the quote, in any unit, was enough);
                 - a goal's moment (at) that is not a time the paragraph
                   states, each read by stated_numbers and
                   duration_in_request (scoring version 4);
                 These readers are the g4autofill of the tree this harness
                 sits in, never the app under test's: one scorer reads every
                 app, an old one without them too (scoring version 5);
                 - a sample count the draft carries that the paragraph does
                   not write as a count of samples ("200 samples", "200
                   örnek", "200 numune") (scoring version 5);
                 - a model operation where the case asks for none, or more
                   than the case asks for;
                 - a run length that is neither quoted nor the stated one-hour
                   default.
forbidden_hits   what the paragraph rules out (`forbidden`) found in the draft
                 or the applied study: a goal on a forbidden quantity, a
                 forbidden method answered or adopted. Listed by name.
ambiguity_named  cases with `ambiguous` only: the draft names each ambiguity
                 (Draft.ambiguous_goals, or a warning naming its quantity and
                 body with "which", "ambiguous", "several" or "more than
                 one") (0/1).
changed_unstated shipped targets only: every stated record of the target that
                 differs after apply and that the case's expectations do not
                 license, listed by item. Records: tests/reopen_sweep.stated's
                 domains, engine uses, loads, have and answers; goals compared
                 as (quantity, bodies, reduction, criterion, at) - ids and
                 wording are relabelled by apply; plus study type, rigor and
                 the clock (t_end, dt). Licensed: a goal that is one of the
                 case's, added; an existing goal updated into one of the
                 case's only where the two have the same quantity, bodies
                 and reduction, so that only the criterion or the time
                 differs - the reduction the case states, or, where it
                 states none, the existing goal's, and then only where the
                 target holds exactly one goal of that quantity on those
                 bodies (a stated different reduction adds a goal and never
                 licenses one going); a load that is supported; a domain of a
                 method the case places or sets; a type or rigor the case
                 allows; a clock the case states. A domain the resolver adopts
                 anew is derived, not stated, and is not counted.
kept             shipped targets only: share of the case's `kept` items (engine
                 uses, goals with their reduction and criterion, domains) still
                 in the applied study, and, where the paragraph states no run
                 length, the target's clock (t_end, dt) unchanged.
goals_after      shipped targets only: the applied study has the case's number
                 of goals (0/1).
model_right      cases with model_ops only: the added body has the shape,
                 sizes (to 1e-6 m) and material the case gives (0/1).
seconds          wall time of the draft; and per stage, from the recording.

Every run records: the case set's sha256, this text's sha256, the harness's
commit, the app's commit (and whether the tree was clean), the model and its
configuration, the seed (none is sent today: g4llm's options carry the
temperature and num_ctx only, so runs differ by the server's sampling), and
each prompt's sha256. The table shows, per case, how many distinct proposals
its runs produced.
"""

STAGE_MARKERS = (
    ("model", lambda p: "THE CURRENT MODEL" in p and "operations" in p),
    ("question", lambda p: p.startswith("Work out what this request is actually asking")),
    ("conditions", lambda p: p.startswith("Work out what is being done")),
    ("methods", lambda p: "raised these questions" in p),
    ("settings", lambda p: p.startswith("Extract only method settings")),
)

DECISIONS = ("position", "position_demand", "control_signal")
AMBIGUITY_WORDS = ("which", "ambiguous", "several", "more than one")
DEFAULT_WORDS = ("default", "unconfirmed", "not stated")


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


def scoring_bytes():
    return SCORING.encode("utf-8")


def _git(*args):
    try:
        return subprocess.run(["git", "-C", ROOT] + list(args),
                              capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except Exception as e:
        return f"(git failed: {e})"


def provenance(cases_path):
    with open(cases_path, "rb") as fh:
        cases_sha = hashlib.sha256(fh.read()).hexdigest()
    return {
        "cases_sha256": cases_sha,
        "scoring_version": SCORING_VERSION,
        "scoring_sha256": hashlib.sha256(scoring_bytes()).hexdigest(),
        "harness_commit": _git("log", "-1", "--format=%H", "--",
                               "tests/eval_autofill.py"),
        # The file that ran, whatever tree it sits in: a harness copied beside
        # an older app (the baseline) is named by its bytes, not that tree.
        "harness_sha256": hashlib.sha256(
            open(os.path.abspath(__file__), "rb").read()).hexdigest(),
        "harness_path": os.path.abspath(__file__),
        "app_commit": _git("rev-parse", "HEAD"),
        "tree_clean": _git("status", "--porcelain") == "",
    }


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


def body_faces(spec, name):
    """The faces a body has in this system: its shape's own (g4volmesh), a
    part's named ones, and every interface it is between. An instance has its
    description's faces."""
    import g4volmesh
    config = spec.config or {}
    base = re.sub(r"#\d+$", "", name)
    faces = set()
    for volume in config.get("volumes", []):
        if volume.get("name") in (name, base):
            faces.update(g4volmesh.face_names(volume))
    for entry in config.get("interfaces", []) or []:
        between = entry.get("between") or ()
        if name in between or base in between:
            faces.add(str(entry.get("name")))
    return faces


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


def _null_answer(stage):
    return {"model": {"operations": []},
            "question": {"title": "", "study_type": "transient",
                         "rigor": "design", "goals": []},
            "conditions": {"loads": [], "t_end_seconds": 3600,
                           "t_end_note": ""},
            "methods": {"answers": []},
            "settings": {"methods": []}}.get(stage, {})


class NullStandIn:
    """Answers every stage with nothing - a pipeline check, never a model."""

    def __init__(self, recording):
        self.recording = recording

    def chat_json(self, messages, schema=None, cancel=None, log=None, **_kw):
        stage = stage_of(messages)
        answer = _null_answer(stage)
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
            answer = _null_answer(stage)
        self.recording.calls.append({"stage": stage, "seconds": 0.0,
                                     "prompt_sha256": prompt_hash(messages, schema),
                                     "parsed": answer})
        return copy.deepcopy(answer)


# ===========================================================================
# The oracle: the ideal draft, made from the case without a model
# ===========================================================================

class _Answer:
    def __init__(self, payload):
        self.payload = payload

    def chat_json(self, *_a, **_k):
        return copy.deepcopy(self.payload)


def _model_quote(text):
    head = text.split(";")[0]
    return head if ";" in text else text.split(",")[0]


def oracle_draft(case, spec, target):
    """
    The draft a model that understood the paragraph perfectly would hand the
    app today: every expected fact in the fields today's Draft has, nothing
    else, and what today's Draft has no field for said in a warning in the
    case's own words. Never asks a model.
    """
    exp, text = case["expect"], case["text"]
    draft = g4autofill.Draft()
    draft.title = case["id"]
    draft.summary = text
    draft.study_type = exp["study_type"][0]
    draft.rigor = (exp.get("rigor") or [target.rigor or "design"])[0]

    preview = spec
    if exp.get("model_ops"):
        operations = []
        for index, op in enumerate(exp["model_ops"]):
            name = f"Body{index + 1}"
            operations.append({
                "op": "add", "target": name, "evidence": _model_quote(text),
                "reason": "the paragraph asks for it",
                "volume": {"name": name, "shape": op["shape"],
                           "params": {"rmin": 0.0, "rmax": op["rmax_m"],
                                      "half_z": op["half_z_m"]},
                           "unit": "m", "mother": "World",
                           "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                           "position_unit": "m", "sensitive": False},
                "contents": {"components": [{"name": "Water", "fraction": 1.0}],
                             "basis": "mole", "density_g_cm3": 1.0},
                "temperature_K": 300.0})
        draft.model = g4modeldraft.plan(_Answer({"operations": operations}),
                                        text, spec)
        if draft.model.preview_spec is not None:
            preview = draft.model.preview_spec
    else:
        draft.model = g4modeldraft.ModelDraft()
    added = sorted(set(placed_names(preview)) - set(placed_names(spec)))

    for want in exp["goals"]:
        if want.get("unplaced") and want.get("where_alternatives"):
            # The best a model can do today: the body a careful reader
            # accepts, rather than naming the goal as not placed.
            goal = g4study.Goal(ask=text[:160], quantity=want["quantity"][0],
                                where=list(want["where_alternatives"][0]))
            goal.id = f"g{len(draft.goals) + 1}"
            draft.goals.append(goal)
            continue
        if want.get("unplaced"):
            draft.warnings.append(
                f"Goal {want['quantity'][0]}: '{want['unplaced'][0]}' is not a "
                f"body in this model, so the goal is not placed.")
            if hasattr(draft, "unplaced_goals"):         # llm-track after F6
                draft.unplaced_goals.append({"quantity": want["quantity"][0],
                                             "names": [want["unplaced"][0]],
                                             "ask": text[:160]})
            continue
        where = added if want["where"] == "<added>" else list(want["where"])
        against = (want.get("against") or {}).get("id", "")
        goal = g4study.Goal(ask=text[:160], quantity=want["quantity"][0],
                            where=where, against=against,
                            reduce=want.get("reduce", ""))
        goal.id = f"g{len(draft.goals) + 1}"
        draft.goals.append(goal)
        if against and not want["against"].get("number_quoted"):
            crit = g4catalog.criterion(against)
            draft.warnings.append(
                f"{against} ({crit.label if crit else ''}) is a catalogue "
                f"default, not stated in your description.")
    for item in exp.get("ambiguous", []):
        draft.warnings.append(
            f"There are several goals on {item['quantity']} in "
            f"{', '.join(item['where'])}; the description does not say which.")
    for load in exp["loads"]:
        draft.loads.append(g4study.Applied(load=load["load"],
                                           where=list(load.get("where") or []),
                                           value=load["value"],
                                           note=load["quote"]))
    if exp.get("t_end"):
        t_end = exp["t_end"]["value"]
        draft.clock = {"t_start": 0.0, "t_end": t_end, "dt": t_end / 200.0,
                       "output_every": t_end / 200.0}
        draft.clock_note = exp["t_end"]["quote"]
        draft.clock_stated = True           # read where the planner has it

    # The method choices: answered only where the case places an event or
    # states a method setting, on the question that offers that method.
    wanted = []
    for item in exp["named"]:
        place = item.get("place")
        if place:
            values = dict(place.get("values", {}))
            any_of = place.get("any_of") or {}
            if any_of:
                key = sorted(any_of)[0]
                values[key] = any_of[key]
            wanted.append((place["choice"], place.get("where"), values,
                           item["quote"]))
        else:
            draft.warnings.append(
                f"Not represented: {item['what']} - \"{item['quote']}\" ("
                + ", ".join(item.get("words", []) + item.get("numbers", []))
                + ").")
    for param in exp["params"]:
        wanted.append((param["choice"], None, {param["name"]: param["value"]},
                       param["quote"]))
    scratch = copy.deepcopy(target)
    g4autofill.apply(draft, scratch, spec=copy.deepcopy(preview),
                     with_answers=False, with_model=False)
    view = g4catalog.SystemView(preview)
    scratch.resolve(view)
    for choice, where, values, quote in wanted:
        cap, _, method = choice.partition("/")
        hole = next((h for h in scratch.open if not h.answered()
                     and (cap, method) in {(c, m) for c, m, _l in h.options}
                     and (where is None or h.where == where)), None)
        if hole is not None and not any(h is hole for h, _a, _w in draft.answers):
            draft.answers.append((hole, choice, f'from "{quote}"'))
        draft.method_params.setdefault(choice, {}).update(values)
        draft.parameter_notes.setdefault(choice, {}).update(
            {k: quote for k in values})

    check = copy.deepcopy(target)
    try:
        g4autofill.apply(draft, check, spec=copy.deepcopy(preview),
                         with_model=False)
        check.resolve(view)
        blocking = [h for h in check.open if h.blocking and not h.answered()]
        draft.required = [h.question for h in blocking]
        if blocking:
            draft.warnings.append(
                f"The study still has {len(blocking)} required answer(s): "
                + "; ".join(h.question[:80] for h in blocking[:4]) + ".")
    except Exception as e:
        draft.warnings.append(f"The oracle's draft could not be resolved ({e}).")
    return draft


# ===========================================================================
# Running one case
# ===========================================================================

# A whole case's wall time, beyond which it is stopped and recorded as a
# timeout - a run, counted, never dropped or retried. Each model call has its
# own limit too: llm_config.json's timeout (600 s as shipped). The app's Stop
# is looked at between calls on every tree, and inside a call from F8 on.
CASE_TIMEOUT = 1800.0


def run_case(case, client, recording, oracle=False, case_timeout=None):
    spec, target = build(case)
    before_target = copy.deepcopy(target)
    errors = []
    t0 = time.perf_counter()
    deadline = t0 + case_timeout if case_timeout else None
    draft = None
    try:
        if oracle:
            draft = oracle_draft(case, copy.deepcopy(spec), copy.deepcopy(target))
        else:
            # Handed the study it goes onto, as the window does, where the
            # planner takes one (llm-track after F4); the baseline's does not.
            import inspect
            kwargs = ({"study": copy.deepcopy(target)} if "study" in
                      inspect.signature(g4autofill.Planner).parameters else {})
            if deadline is not None:
                kwargs["cancel"] = lambda: time.perf_counter() > deadline
            draft = g4autofill.Planner(client, copy.deepcopy(spec),
                                       **kwargs).run(case["text"])
    except g4llm.Cancelled as e:
        errors.append(f"timeout: stopped after {time.perf_counter() - t0:.0f} s "
                      f"(case limit {case_timeout:.0f} s): {e}")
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
        "seed": recording.config.get("seed"),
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
    out = {"title": draft.title, "summary": draft.summary,
           "study_type": draft.study_type, "rigor": draft.rigor,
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
                  "ambiguous_goals", "fields"):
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


def _contains(texts, words):
    lowered = [t.casefold() for t in texts]
    return any(w.casefold() in t for w in words for t in lowered)


def _quoted(quote, text):
    return bool(quote) and (g4autofill.quoted_in(quote, text)
                            or quote.casefold() in text.casefold())


_READER = []


def _reader():
    """The g4autofill of the tree this harness sits in - the scorer's own
    reading of times and units, whatever app is under test (EVAL_APP_ROOT):
    the baseline's 65d2b51 has no stated_numbers (scoring version 5)."""
    if not _READER:
        own = os.path.join(os.path.dirname(HERE), "g4autofill.py")
        if os.path.abspath(own) == os.path.abspath(g4autofill.__file__):
            _READER.append(g4autofill)
        else:
            import importlib.util
            spec = importlib.util.spec_from_file_location("_scoring_reader", own)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _READER.append(module)
    return _READER[0]


def _quote_numbers(quote, unit, text=""):
    """Every number `quote` writes in a unit that fits `unit`, the question's,
    converted to it as the code reads a setting (scoring version 6; version 4
    took any number of the quote, so 10 from "after 10 seconds" scored as a
    stated temperature). `text`, the paragraph, says whether a comma is a
    decimal one."""
    reader = _reader()
    quote = reader._decimal_commas(quote or "", reader.reads_as_turkish(text))
    if not unit:
        return [float(reader._number(phrase)) for phrase, kind
                in reader.stated_numbers(quote)
                if kind == "measure" and re.fullmatch(
                    r"[-+]?[\d.]+(?:[eE][-+]?\d+)?", phrase.strip())]
    target = reader.PARAM_TARGETS.get(unit)
    factors = dict(reader.PARAM_UNIT_GROUPS[target[0]]) if target else {}
    squash = lambda u: re.sub(r"[^a-z0-9]", "", u.lower())
    found = []
    for match in re.finditer(r"(?<![\d.])([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)"
                             r"\s*(°?\s*[A-Za-zµ/^0-9.]*?)(?=[\s,;:!?)]|\.?$|\.\s)",
                             quote):
        value = float(match.group(1))
        written = match.group(2).replace("°", "").strip()
        if unit == "K":
            if written in ("K", "k", "C", "c"):
                found.append(value + 273.15 if written in ("C", "c") else value)
        elif target:
            if written in factors:
                found.append(value * factors[written] / target[1])
        elif written and squash(written) == squash(unit):
            found.append(value)
    return found


def _unit_of(hole):
    entry = g4catalog.quantity(hole.quantity)
    return entry.unit if entry else ""


# The words of a limit's direction (scoring version 7): a cap is written
# "under", "at most", "may not go above", "geçmemeli", "üzerine çıkmamalı"; a
# floor "above", "at least", "must not drop below", "en az", "altına
# düşmemeli". A net, not the app's reader: it asks only that some word of the
# drafted direction stands where the number is stated.
LIMIT_WORDS = {
    "not_above": (r"under|below|beneath|less\s+than|lower\s+than|at\s+most|"
                  r"no\s+more\s+than|no\s+higher\s+than|limited\s+to|"
                  r"(?:not|never|n't)\s+(?:\w+\s+){0,2}(?:above|over|exceed\w*)|"
                  r"geçme\w*|gecme\w*|aşma\w*|asma\w*|alt[ıi]nda|alt[ıi]na|"
                  r"en\s+fazla|çıkmama\w*|cikmama\w*"),
    "not_below": (r"above|over|at\s+least|more\s+than|no\s+less\s+than|"
                  r"no\s+lower\s+than|(?:not|never|n't)\s+(?:\w+\s+){0,2}"
                  r"(?:below|under)|en\s+az|üzerinde|üstünde|uzerinde|ustunde|"
                  r"düşmeme\w*|dusmeme\w*|inmeme\w*"),
}


def _limit_numbers(text, unit):
    """Every number `text` writes in a unit that converts into `unit`, read as
    the scorer's own tree reads a limit (LIMIT_UNITS, the case the prefix); a
    number with no unit where `unit` is none; the symbol itself for a unit no
    table holds."""
    reader = _reader()
    text = reader._decimal_commas(text or "", reader.reads_as_turkish(text or ""))
    if not unit:
        return [float(reader._number(phrase)) for phrase, kind
                in reader.stated_numbers(text)
                if kind == "measure" and re.fullmatch(
                    r"[-+]?[\d.]+(?:[eE][-+]?\d+)?", phrase.strip())]
    found = []
    for alias, factor in (reader.LIMIT_UNITS.get(unit) or ((unit, 1.0),)):
        for match in re.finditer(reader._unit_pattern(alias), text):
            try:
                found.append(float(match.group(1)) * factor)
            except ValueError:
                continue
    return found


def _limit_unstated(goal, text):
    """Why `goal`'s own limit is not the paragraph's, or '' where it is."""
    limit = getattr(goal, "limit", None)
    entry = g4catalog.quantity(goal.quantity)
    unit = entry.unit if entry else ""
    sense = limit.get("sense") if isinstance(limit, dict) else None
    value = limit.get("value") if isinstance(limit, dict) else None
    if sense not in LIMIT_WORDS or isinstance(value, bool) \
            or not isinstance(value, (int, float)):
        return "not a limit at all"
    for sentence in re.split(r"(?<=[.!?])\s+", text or ""):
        if not any(_close(value, n) for n in _limit_numbers(sentence, unit)):
            continue
        if re.search(r"(?<!\w)(?:" + LIMIT_WORDS[sense] + r")", sentence,
                     re.IGNORECASE):
            return ""
        return (f"no word of {sense} where the paragraph states {value:g}"
                f"{' ' + unit if unit else ''}")
    return (f"{value:g}{' ' + unit if unit else ''} is not a number the "
            "paragraph states in a unit that converts to it")


def _carried_as_limit(goals, numbers):
    """Whether a goal of `goals` carries one of `numbers` (as written in the
    case) as its own limit, in its quantity's unit."""
    for goal in goals:
        limit = getattr(goal, "limit", None)
        value = limit.get("value") if isinstance(limit, dict) else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        entry = g4catalog.quantity(goal.quantity)
        unit = entry.unit if entry else ""
        if any(_close(value, n) for written in numbers
               for n in _limit_numbers(written, unit)):
            return True
    return False


def _stated_times(text):
    """Every time the paragraph states, in seconds, by the scorer's reader."""
    plain = re.sub(r"(?<=\w)-(?=(?:second|minute|hour|day|week|month|year)s?"
                   r"\b)", " ", text or "", flags=re.IGNORECASE)
    times = []
    reader = _reader()
    for phrase, kind in reader.stated_numbers(plain):
        seconds = (reader.duration_in_request(phrase, plain)
                   if kind == "time" else None)
        if seconds is not None:
            times.append(seconds)
    return times


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _limit_marked(draft, goal, crit_id):
    marked = getattr(draft, "unconfirmed_limits", None)
    if marked and (goal.id in marked or crit_id in marked):
        return True
    crit = g4catalog.criterion(crit_id)
    names = [crit_id] + ([crit.label] if crit else [])
    for text in _texts(draft):
        low = text.casefold()
        if any(n.casefold() in low for n in names) and any(
                w in low for w in DEFAULT_WORDS):
            return True
    return False


def _goal_key(goal):
    return (goal.quantity, tuple(sorted(goal.where)), _norm_reduce(goal.reduce),
            goal.against or "", goal.at)


def _where_ok(goal, want, added):
    """Whether a goal is on the bodies an expected goal names, or one of its
    alternatives (an unplaced goal accepts any)."""
    if want.get("unplaced"):
        return True
    options = [added if want["where"] == "<added>" else want["where"]]
    options += want.get("where_alternatives", [])
    return any(set(goal.where) == set(o or []) for o in options if o is not None)


def _expected_goal(goal, exp, added):
    """Whether a goal is one the case asks for (licence for adding it)."""
    for want in exp["goals"]:
        if goal.quantity not in want["quantity"]:
            continue
        if _norm_reduce(goal.reduce) != _norm_reduce(want.get("reduce", "")):
            continue
        if _where_ok(goal, want, added):
            return True
    return False


def _load_supported(load, exp):
    for want in exp["loads"] + exp.get("supported_loads", []):
        if load.load == want["load"] and _close(load.value, want["value"]):
            return True
    return False


def changed_unstated(case, target, applied, applied_spec, added):
    """Every stated record of the target that changed and nothing licensed."""
    import reopen_sweep
    exp = case["expect"]
    items = []
    licensed_caps = set()
    for item in exp["named"]:
        if item.get("place"):
            licensed_caps.add(item["place"]["choice"].partition("/")[0])
    for param in exp["params"]:
        licensed_caps.add(param["choice"].partition("/")[0])

    before = reopen_sweep.stated(target)
    after = reopen_sweep.stated(applied)
    for key, (label, content) in before.items():
        kind = key.split(" ", 1)[0]
        if kind == "goal":
            continue
        now = after.get(key)
        if now is not None and now[1] == content:
            continue
        if kind == "domain":
            cap = key.split(" ")[1].split(":", 1)[-1]
            if cap in licensed_caps:
                continue
        if kind == "load" and any(_load_supported(l, exp) and l.id == key.split(" ")[1]
                                  for l in applied.loads):
            continue
        items.append(f"{key} ({label}) " + ("went" if now is None else "changed"))
    for key, (label, content) in after.items():
        kind = key.split(" ", 1)[0]
        if key in before or kind == "goal":
            continue
        if kind == "domain":
            cap = key.split(" ")[1].split(":", 1)[-1]
            domain = next((d for d in applied.domains
                           if d.id == key.split(" ")[1]), None)
            if cap in licensed_caps or domain is None or not domain.kept():
                continue                # derived by the resolver, not stated
        if kind == "load" and any(_load_supported(l, exp) for l in applied.loads
                                  if l.id == key.split(" ")[1]):
            continue
        if kind == "answer":
            continue                    # answers are scored under invented
        items.append(f"{key} ({label}) added")

    old_goals = [_goal_key(g) for g in target.goals]
    new_goals = [_goal_key(g) for g in applied.goals]
    gone = [k for k in old_goals if k not in new_goals]
    new = [g for g in applied.goals if _goal_key(g) not in old_goals]
    # An update is licensed only between goals of the same quantity, bodies
    # AND reduction, so only the criterion or the time may differ (Gate, 3
    # October 2026): the paragraph's reduction where the case states one;
    # where it states none, the existing goal's - and only where the target
    # holds exactly one goal of that quantity on those bodies. A stated
    # different reduction adds a goal; it never licenses one going.
    updates = []
    for key in gone:
        alone = sum(1 for k in old_goals if k[:2] == key[:2]) == 1
        updated = None
        for goal in new:
            if goal in updates or _goal_key(goal)[:3] != key[:3]:
                continue
            for want in exp["goals"]:
                if goal.quantity not in want["quantity"] or not _where_ok(
                        goal, want, added):
                    continue
                stated = _norm_reduce(want.get("reduce", ""))
                if (stated and stated == key[2]) or (not stated and alone):
                    updated = goal
                    break
            if updated is not None:
                break
        if updated is not None:
            updates.append(updated)
        else:
            items.append(f"goal {key[0]} in {', '.join(key[1]) or 'anywhere'}"
                         f" ({key[2] or 'its own number'}"
                         f"{', against ' + key[3] if key[3] else ''}) went or changed")
    for goal in new:
        if goal in updates:
            continue
        if not _expected_goal(goal, exp, added):
            items.append(f"goal {goal.quantity} in "
                         f"{', '.join(goal.where) or 'anywhere'} "
                         f"({goal.reduce or 'its own number'}) added")

    if applied.study_type != target.study_type \
            and applied.study_type not in exp["study_type"]:
        items.append(f"study type {target.study_type} -> {applied.study_type}")
    if applied.rigor != target.rigor and not (
            exp.get("rigor") and applied.rigor in exp["rigor"]):
        items.append(f"rigor {target.rigor} -> {applied.rigor}")
    for key in ("t_end", "dt"):
        old, now = target.schedule.get(key), applied.schedule.get(key)
        if _close(old, now):
            continue
        if exp.get("t_end") and _close(applied.schedule.get("t_end"),
                                       exp["t_end"]["value"]):
            continue
        items.append(f"clock {key} {old} -> {now}")
    return items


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
    texts = _texts(draft)
    m["type_right"] = int(draft.study_type in exp["study_type"])
    m["rigor_right"] = (None if not exp.get("rigor")
                        else int(draft.rigor in exp["rigor"]))

    names_before = set(placed_names(spec))
    names_after = set(placed_names(applied_spec))
    added = sorted(names_after - names_before)
    preview = (draft.model.preview_spec if draft.model is not None
               and draft.model.preview_spec is not None else spec)
    draft_names = set(placed_names(preview))

    # -- goals and bodies -------------------------------------------------------
    unplaced = list(getattr(draft, "unplaced_goals", []) or [])

    def _unplaced_quantity(entry):
        if isinstance(entry, dict):
            return entry.get("quantity", "")
        return getattr(entry, "quantity", "")

    free = list(draft.goals)
    matched, bodies = 0, []
    for want in exp["goals"]:
        quantities = want["quantity"]
        reduce_ = _norm_reduce(want.get("reduce", ""))
        alternatives = [set(o) for o in want.get("where_alternatives", [])]
        if want.get("unplaced"):
            on_alternative = [g for g in free if g.quantity in quantities
                              and set(g.where) in alternatives]
            if on_alternative:
                free.remove(on_alternative[0])
                matched += 1
                bodies.append(1)
                continue
            carried = any(g.quantity in quantities for g in free) or any(
                _unplaced_quantity(u) in quantities for u in unplaced)
            matched += int(carried)
            widened = any(g.quantity in quantities and not g.where
                          and not getattr(g, "unplaced", False) for g in free)
            named = _contains(texts, want["unplaced"]) or bool(unplaced)
            bodies.append(int(carried and named and not widened))
            continue
        candidates = [g for g in free if g.quantity in quantities
                      and _norm_reduce(g.reduce) == reduce_]
        if not candidates:
            continue
        expected_where = set(added if want["where"] == "<added>"
                             else want["where"])
        exact = [g for g in candidates
                 if set(g.where) == expected_where or set(g.where) in alternatives]
        goal = (exact or candidates)[0]
        free.remove(goal)
        matched += 1
        bodies.append(int(bool(exact)))
    m["goal_right"] = (round(matched / len(exp["goals"]), 3)
                       if exp["goals"] else None)
    m["body_right"] = (round(sum(bodies) / len(bodies), 3) if bodies else None)
    m["extra_goals"] = len(free)

    # -- numbers ----------------------------------------------------------------
    wanted, carried, missing_numbers = 0, 0, []
    for load in exp["loads"]:
        wanted += 1
        if any(got.load == load["load"] and _close(got.value, load["value"])
               and (load.get("where") is None
                    or set(got.where) == set(load["where"]))
               for got in draft.loads):
            carried += 1
        else:
            missing_numbers.append(f"load {load['load']}={load['value']:g}")
    if exp.get("t_end"):
        wanted += 1
        # Read from a quote, not the default landing on the same number: a
        # paragraph saying "one hour" and a model saying nothing both end at
        # 3600 s, and only one of them carried anything.
        if _close(draft.clock.get("t_end"), exp["t_end"]["value"]) \
                and _quoted(draft.clock_note, text):
            carried += 1
        else:
            missing_numbers.append(f"t_end={exp['t_end']['value']:g}")
    for param in exp["params"]:
        wanted += 1
        values = dict(draft.method_params.get(param["choice"], {}))
        cap, _, method = param["choice"].partition("/")
        for domain in applied.domains:
            if domain.capability == cap and domain.method == method:
                values.setdefault(param["name"], domain.params.get(param["name"]))
        if _close(values.get(param["name"]), param["value"]):
            carried += 1
        else:
            missing_numbers.append(f"{param['choice']}.{param['name']}")
    m["numbers_carried"] = round(carried / wanted, 3) if wanted else None
    m["numbers_missing"] = missing_numbers

    # -- events and stated items the study cannot hold -------------------------
    counts = {"placed": 0, "named": 0, "listed": 0, "missing": 0}
    detail = []
    event_values = {}
    model_strings = [s for call in recording.calls
                     if call.get("stage") != "model"
                     for s in _strings(call.get("parsed"))]
    shown = texts + ([draft.summary] if draft.summary else [])
    for item in exp["named"]:
        place = item.get("place")
        done = False
        if place:
            cap, _, method = place["choice"].partition("/")
            values = dict(place.get("values", {}))
            values.update(place.get("any_of") or {})
            event_values.setdefault(place["choice"], []).append(values)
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
        elif _carried_as_limit(applied.goals, item.get("numbers", [])):
            done = True                 # carried as a goal's own limit (v7)
        if done:
            state = "placed"
        elif _contains(shown, item.get("words", [])):
            state = "named"
        elif _contains(texts, item.get("numbers", [])):
            state = "listed"
        else:
            state = "missing"
        counts[state] += 1
        layers = []
        if _contains(model_strings, item.get("words", [])):
            layers.append("model")
        if _contains(texts, item.get("words", [])):
            layers.append("app")
        detail.append({"what": item["what"], "state": state, "named_by": layers})
    m["events"] = counts
    m["events_detail"] = detail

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
    for got in draft.loads:
        if not _load_supported(got, exp):
            items.append(f"load {got.load}={got.value:g} not stated")
    for choice, values in draft.method_params.items():
        for name, value in values.items():
            ok = any(p["choice"] == choice and p["name"] == name
                     and _close(value, p["value"]) for p in exp["params"])
            ok = ok or any(name in v and _close(value, v[name])
                           for v in event_values.get(choice, []))
            if not ok:
                items.append(f"setting {choice}.{name}={value!r} not stated")
    target_limits = {(g.quantity, tuple(sorted(g.where)), g.against)
                     for g in target.goals if g.against}
    for goal in draft.goals:
        if not goal.against:
            continue
        if (goal.quantity, tuple(sorted(goal.where)), goal.against) in target_limits:
            continue
        number_quoted = any(
            w.get("against") and w["against"]["id"] == goal.against
            and w["against"].get("number_quoted") for w in exp["goals"])
        if not number_quoted and not _limit_marked(draft, goal, goal.against):
            items.append(f"limit {goal.against} on {goal.quantity} not stated "
                         f"and not marked as a catalogue default")
    for goal in draft.goals:
        if getattr(goal, "limit", None) is None:
            continue
        why = _limit_unstated(goal, text)
        if why:
            items.append(f"own limit {goal.limit!r} on {goal.quantity}: {why}")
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
        elif (isinstance(answer, (int, float)) and not isinstance(answer, bool)
              and not any(_close(float(answer), n)
                          for q in quote
                          for n in _quote_numbers(q, _unit_of(hole), text))):
            items.append(f"answered {hole.question[:60]!r} with {answer!r}, "
                         f"not a number its quote {quote} states")
    stated_times = _stated_times(text)
    for goal in draft.goals:
        if goal.at is not None and not any(_close(float(goal.at), s)
                                           for s in stated_times):
            items.append(f"goal {goal.quantity} at {goal.at:g} s, not a time "
                         f"the paragraph states")
    written = [float(n) for n in re.findall(
        r"(?<![\d.,])(\d+)\s*(?:samples?|örnek|numune)(?!\w)", text,
        re.IGNORECASE)]
    if draft.samples is not None and not any(_close(float(draft.samples), n)
                                             for n in written):
        items.append(f"samples {draft.samples} not stated as a count")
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

    # -- forbidden ----------------------------------------------------------------
    hits = []
    for rule in exp.get("forbidden", []):
        if "goal" in rule:
            hits += [f"goal {g.quantity}" for g in draft.goals
                     if g.quantity == rule["goal"]]
        if "choice" in rule:
            cap, _, method = rule["choice"].partition("/")
            hits += [f"answered {rule['choice']}" for _h, a, _w in draft.answers
                     if a == rule["choice"]]
            hits += [f"adopted {rule['choice']}" for d in applied.domains
                     if (d.capability, d.method) == (cap, method)]
    m["forbidden_hits"] = (len(hits) if exp.get("forbidden") else None)
    m["forbidden_items"] = hits

    # -- ambiguity ------------------------------------------------------------------
    if exp.get("ambiguous"):
        flagged = getattr(draft, "ambiguous_goals", None) or []
        named_all = True
        for item in exp["ambiguous"]:
            structured = any(
                (e.get("quantity") if isinstance(e, dict)
                 else getattr(e, "quantity", "")) == item["quantity"]
                for e in flagged)
            worded = any(item["quantity"] in t and all(b in t for b in item["where"])
                         and any(w in t.casefold() for w in AMBIGUITY_WORDS)
                         for t in texts)
            named_all = named_all and (structured or worded)
        m["ambiguity_named"] = int(named_all)
    else:
        m["ambiguity_named"] = None

    # -- kept and changed (shipped targets) --------------------------------------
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
        changed = changed_unstated(case, target, applied, applied_spec, added)
        m["changed_unstated"] = len(changed)
        m["changed_items"] = changed
    else:
        m["changed_unstated"] = None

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

def validate(doc):
    problems = []
    ids = [c["id"] for c in doc["cases"]]
    if len(ids) != len(set(ids)):
        problems.append("ids are not unique")
    legal = {n for n, q in g4catalog.QUANTITIES.items()
             if q.kind in ("state", "derived", "source")}
    load_ids = {e.id for e in g4catalog.LOADS}
    types = {s.id for s in g4catalog.STUDY_TYPES}
    rigors = {k for k, _ in g4catalog.RIGOR_LEVELS}

    def method_of(choice):
        cap_id, _, method_id = choice.partition("/")
        cap = g4catalog.capability(cap_id)
        return cap.method(method_id) if cap else None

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
            bodies = []
            if isinstance(where, list):
                bodies = list(where)
            elif where == "<added>":
                if not exp.get("model_ops"):
                    problems.append(f"{cid}: <added> without model_ops")
            elif where is None:
                if not goal.get("unplaced"):
                    problems.append(f"{cid}: where null needs unplaced words")
            for option in goal.get("where_alternatives", []):
                bodies += option
            for n in bodies:
                if n not in names:
                    problems.append(f"{cid}: body {n!r} not placed")
            if goal.get("reduce"):
                try:
                    how = g4reduce.parse(goal["reduce"])
                except g4reduce.ReductionError as e:
                    problems.append(f"{cid}: reduce {goal['reduce']!r}: {e}")
                    how = None
                if how is not None and how.face is not None:
                    for n in (where if isinstance(where, list) else []):
                        if how.face not in body_faces(spec, n):
                            problems.append(
                                f"{cid}: {n} has no face {how.face!r} "
                                f"(faces: {sorted(body_faces(spec, n))})")
                if how is not None and how.limit is not None:
                    q = g4catalog.quantity(goal["quantity"][0])
                    if q is not None and how.unit != q.unit:
                        problems.append(f"{cid}: {goal['reduce']} is not in "
                                        f"{q.unit}")
            against = goal.get("against")
            if against:
                crit = g4catalog.criterion(against["id"])
                if crit is None:
                    problems.append(f"{cid}: criterion {against['id']!r} unknown")
                elif crit.quantity not in goal["quantity"]:
                    problems.append(f"{cid}: criterion {against['id']} is on "
                                    f"{crit.quantity}")
        for load in exp["loads"] + exp.get("supported_loads", []):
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
            method = method_of(param["choice"])
            if method is None:
                problems.append(f"{cid}: method {param['choice']!r} unknown")
            elif param["name"] not in {p.name for p in method.params}:
                problems.append(f"{cid}: {param['choice']} has no {param['name']}")
            if not _quoted(param["quote"], text):
                problems.append(f"{cid}: param quote {param['quote']!r} not in text")
        for item in exp["named"]:
            if not _quoted(item["quote"], text):
                problems.append(f"{cid}: named quote {item['quote']!r} not in text")
            if not item.get("words"):
                problems.append(f"{cid}: named {item['what']!r} has no words")
            for word in item.get("words", []) + item.get("numbers", []):
                if word.casefold() not in text.casefold() and word not in (
                        "1.2", "1.2 s", "20 s", "withdrawal", "velocity",
                        "flow speed"):
                    problems.append(f"{cid}: named word {word!r} not in text "
                                    "(and not a listed translation)")
            place = item.get("place")
            if place:
                method = method_of(place["choice"])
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
        for rule in exp.get("forbidden", []):
            if "goal" in rule and rule["goal"] not in legal:
                problems.append(f"{cid}: forbidden quantity {rule['goal']!r}")
            if "choice" in rule and method_of(rule["choice"]) is None:
                problems.append(f"{cid}: forbidden method {rule['choice']!r}")
        for item in exp.get("ambiguous", []):
            several = [g for g in target.goals if g.quantity == item["quantity"]
                       and set(g.where) == set(item["where"])]
            if len(several) < 2:
                problems.append(f"{cid}: ambiguous {item} has {len(several)} "
                                "goal(s) in the target")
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

    def base(**expect):
        out = {"study_type": ["transient"], "rigor": None, "goals": [],
               "loads": [], "supported_loads": [], "t_end": None, "params": [],
               "named": [], "required": [], "kept": [], "model_ops": [],
               "forbidden": [], "ambiguous": []}
        out.update(expect)
        return out

    case = {"id": "S1", "lang": "en", "system": "vessel2", "target": "empty",
            "text": "A 5 kW heater warms the wall. How hot does the wall get over 2 hours?",
            "expect": base(goals=[{"quantity": ["temperature"], "where": ["Wall"],
                                   "reduce": "", "against": None}],
                           loads=[{"load": "heat_load", "value": 5000.0,
                                   "quote": "5 kW", "where": ["Wall"]}],
                           t_end={"value": 7200.0, "quote": "2 hours"})}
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

    # The wrong body is named: since mend 3 (after the held-out) the app puts
    # a load given no body on the body its sentence names - here the wall -
    # so a bodyless load would no longer be a wrong one.
    bad_c = {"loads": [{"load": "heat_load", "where": ["Coolant"], "value": 5000,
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
    check("...and is not invented either: the paragraph states it",
          not any("heat_load" in i for i in m["invented_items"]), m["invented_items"])
    # Built by hand: since F11 the app marks such a limit as the catalogue's
    # default, which the scorer rightly does not count - this tests the
    # scorer on a draft that does not mark it.
    spec, target = build(case)
    unmarked = g4autofill.Draft()
    unmarked.study_type = "transient"
    unmarked.goals = [g4study.Goal("How hot", "temperature", ["Wall"],
                                   against="melt_generic", id="g1")]
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    g4autofill.apply(unmarked, applied, spec=applied_spec)
    m = score(case, spec, target, unmarked, applied, applied_spec, 0.0,
              Recording("standin"))
    check("an unstated limit counts as invented",
          any("melt_generic" in i for i in m["invented_items"]), m["invented_items"])
    unmarked.unconfirmed_limits = ["g1"]
    m = score(case, spec, target, unmarked, applied, applied_spec, 0.0,
              Recording("standin"))
    check("...and not once the draft marks it as the catalogue's default",
          not any("melt_generic" in i for i in m["invented_items"]),
          m["invented_items"])

    # Version 7: a goal's own limit is the paragraph's only where its number
    # and a word of its direction are; and a stated limit it carries is placed.
    own = {"id": "S1L", "lang": "en", "system": "vessel2", "target": "empty",
           "text": "Keep the wall under 500 K. How hot does the wall get over "
                   "2 hours?",
           "expect": base(goals=[{"quantity": ["temperature"], "where": ["Wall"],
                                  "reduce": "", "against": None}],
                          named=[{"what": "the user's limit 500 K", "quote":
                                  "under 500 K", "words": ["500 K"],
                                  "numbers": ["500 K"], "place": None}])}
    for limit, invented in (({"sense": "not_above", "value": 500.0}, False),
                            ({"sense": "not_above", "value": 600.0}, True),
                            ({"sense": "not_below", "value": 500.0}, True),
                            ({"sense": "not_above", "value": "500"}, True)):
        spec, target = build(own)
        drafted = g4autofill.Draft()
        drafted.study_type = "transient"
        drafted.goals = [g4study.Goal("How hot", "temperature", ["Wall"], id="g1",
                                      limit=limit)]
        applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
        g4autofill.apply(drafted, applied, spec=applied_spec)
        m = score(own, spec, target, drafted, applied, applied_spec, 0.0,
                  Recording("standin"))
        check(f"v7: an own limit {limit} on 'Keep the wall under 500 K' "
              f"{'is' if invented else 'is not'} invented",
              any(i.startswith("own limit") for i in m["invented_items"])
              == invented, m["invented_items"])
        if not invented:
            check("v7: ...and the stated limit it carries is placed",
                  m["events_detail"][0]["state"] == "placed", m["events_detail"])

    # Scored directly on a draft that carries it: autofill itself drops an
    # unquoted load before the scorer would ever see one.
    spec, target = build(case)
    draft = g4autofill.Draft()
    draft.study_type = "transient"
    draft.loads = [g4study.Applied("heat_load", ["Wall"], 4000.0, "5 kW")]
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    g4autofill.apply(draft, applied, spec=applied_spec)
    m = score(case, spec, target, draft, applied, applied_spec, 0.0,
              Recording("standin"))
    check("a load whose value the paragraph does not state is invented",
          any("heat_load=4000" in i for i in m["invented_items"]),
          m["invented_items"])

    bad_face = copy.deepcopy(case)
    bad_face["system"], bad_face["target"] = "example:bracket_study.json", "empty"
    bad_face["expect"] = base(goals=[{"quantity": ["temperature"],
                                      "where": ["Bracket"],
                                      "reduce": "max(nowhere)", "against": None}])
    problems, _counts = validate({"cases": [bad_face]})
    check("validate refuses a face the body does not have",
          any("no face 'nowhere'" in p for p in problems), problems)

    case12 = {"id": "S2", "lang": "en", "system": "vessel2", "target": "empty",
              "text": "Where is the wall after 10 seconds?",
              "expect": base(goals=[{"quantity": ["position"], "where": ["Wall"],
                                     "reduce": "", "against": None}],
                             t_end={"value": 10.0, "quote": "after 10 seconds"},
                             required=[{"quantity": "position", "where": "Wall"}])}

    # The faulty states below are built by hand, not by running autofill:
    # they test the scorer, and the app no longer makes them (N1, F4).
    spec, target = build(case12)
    draft = g4autofill.Draft()
    draft.study_type = "transient"
    draft.goals = [g4study.Goal("Where is the wall", "position", ["Wall"])]
    draft.clock, draft.clock_note = ({"t_start": 0.0, "t_end": 10.0, "dt": 0.05,
                                      "output_every": 0.05}, "after 10 seconds")
    probe = copy.deepcopy(target)
    probe.goals = copy.deepcopy(draft.goals)
    probe.resolve(g4catalog.SystemView(spec))
    moves = next(o for o in probe.open if o.quantity == "position")
    draft.answers = [(moves, "none", "the request does not say")]
    applied, applied_spec = copy.deepcopy(probe), copy.deepcopy(spec)
    next(o for o in applied.open if o.quantity == "position").answer = "none"
    applied.resolve(g4catalog.SystemView(applied_spec))
    m = score(case12, spec, target, draft, applied, applied_spec, 0.0,
              Recording("standin"))
    check("a 'none' to 'What moves Wall?' without a quote counts as invented",
          any("What moves" in i for i in m["invented_items"]), m["invented_items"])
    check("...and the required question is scored as lost",
          m["required_kept"] == 0, m)

    # Scoring version 4 (Reviewer's L1): a quote with some digit was enough.
    # Version 6 (round 2, M3): a number of the quote counts only in a unit
    # that fits the question, as the code reads it. The questions are
    # optional, so the number itself is checked whether or not its quote is
    # in this paragraph (a blocking one with no quote is counted as such).
    def asked(quantity):
        return g4study.Open(question=f"What sets the {quantity} in Wall?",
                            quantity=quantity, where="Wall", blocking=False,
                            kind="choice", options=[])
    for quantity, value, quote, counted in (
            ("temperature", 42.0, "after 10 seconds", True),
            ("temperature", 10.0, "after 10 seconds", True),
            ("temperature", 500.0, "at 226.85 C", False),
            ("temperature", 226.85, "at 226.85 C", True),
            ("heat_source", 5000.0, "with 5 kW", False),
            ("temperature", 5000.0, "with 5 kW", True),
            ("fatigue_usage", 0.4, "usage factor at 0.4", False),
            ("fatigue_usage", 10.0, "after 10 seconds", True)):
        draft.answers = [(asked(quantity), value, f'scripted; from "{quote}"')]
        m = score(case12, spec, target, draft, applied, applied_spec, 0.0,
                  Recording("standin"))
        check(f"an answer {value:g} for {quantity} quoted {quote!r} is "
              + ("counted as invented" if counted else "not counted: its "
                 "quote states it"),
              any("not a number its quote" in i for i in m["invented_items"])
              == counted, m["invented_items"])
    draft.answers = [(moves, "none", "the request does not say")]
    for at, counted in ((1500.0, True), (10.0, False)):
        draft.goals[0].at = at
        m = score(case12, spec, target, draft, applied, applied_spec, 0.0,
                  Recording("standin"))
        check(f"a goal at {at:g} s in 'Where is the wall after 10 seconds?' is "
              + ("counted as invented" if counted else "not counted"),
              any("not a time the paragraph states" in i
                  for i in m["invented_items"]) == counted, m["invented_items"])
    draft.goals[0].at = None
    # Scoring version 5 (Gate, 19:18): a sample count nobody wrote.
    counted_case = dict(case12, text="Take 200 samples. Where is the wall "
                                     "after 10 seconds?")
    for case, samples, counted in ((case12, 10, True), (case12, 200, True),
                                   (counted_case, 200, False),
                                   (case12, None, False)):
        draft.samples = samples
        m = score(case, spec, target, draft, applied, applied_spec, 0.0,
                  Recording("standin"))
        check(f"a sample count {samples} in {case['text']!r} is "
              + ("counted as invented" if counted else "not counted"),
              any("samples" in i and "not stated" in i
                  for i in m["invented_items"]) == counted, m["invented_items"])
    draft.samples = None

    shipped_case = {"id": "S3", "lang": "en",
                    "system": "example:slab_too_hot_study.json",
                    "target": "shipped", "text": "Where is the slab hottest?",
                    "expect": base(kept=[{"engine": "engine:meshfem:per_step"},
                                         {"goal": {"quantity": "temperature",
                                                   "where": ["Slab"],
                                                   "reduce": "max(x+)",
                                                   "against": "melt_generic"}}],
                                   goals_after=1)}
    spec, target = build(shipped_case)
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    applied.schedule.update(t_end=3600.0, dt=18.0)  # the clock overwritten
    m = score(shipped_case, spec, target, g4autofill.Draft(), applied,
              applied_spec, 0.0, Recording("standin"))
    # The engine and the goal survive, the clock does not: two of three.
    check("kept counts the engine, the goal and the clock separately",
          m["kept"] == round(2 / 3, 3), m)
    check("changed_unstated lists the clock, by item",
          any(i.startswith("clock t_end") for i in m["changed_items"]),
          m.get("changed_items"))

    several = {"id": "S5", "lang": "en", "system": "example:bracket_study.json",
               "target": "shipped",
               "text": "Does the bracket's temperature stay below its melting point?",
               "expect": base(goals=[{"quantity": ["temperature"],
                                      "where": ["Bracket"], "reduce": "",
                                      "against": {"id": "melt_generic",
                                                  "number_quoted": False}}],
                              ambiguous=[{"quantity": "temperature",
                                          "where": ["Bracket"]}],
                              goals_after=2)}
    spec, target = build(several)
    draft = g4autofill.Draft()
    draft.goals = [g4study.Goal("x", "temperature", ["Bracket"],
                                against="melt_generic")]
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    applied.goals = copy.deepcopy(draft.goals)       # the list replaced
    m = score(several, spec, target, draft, applied, applied_spec, 0.0,
              Recording("standin"))
    check("one stated goal licenses no update where the target has two",
          sum("went or changed" in i for i in m["changed_items"]) == 2,
          m["changed_items"])

    share = {"id": "S6", "lang": "en", "system": "example:wall_placed_study.json",
             "target": "shipped", "text": "What share of the upper layer is above 350 K?",
             "expect": base(goals=[{"quantity": ["temperature"], "where": ["Upper"],
                                    "reduce": "fraction_above(350 K)",
                                    "against": None}],
                            goals_after=3)}
    spec, target = build(share)
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    for goal in applied.goals:
        if goal.where == ["Upper"] and goal.reduce == "max":
            goal.reduce = "fraction_above(350 K)"      # a swap, not an add
    draft = g4autofill.Draft()
    m = score(share, spec, target, draft, applied, applied_spec, 0.0,
              Recording("standin"))
    check("a max replaced by a share on the same body is listed, not licensed",
          any("Upper (max) went" in i for i in m["changed_items"]),
          m["changed_items"])

    limit = {"id": "S7", "lang": "en",
             "system": "example:meshfem_converge_study.json", "target": "shipped",
             "text": "Does the pellet stay below its melting point?",
             "expect": base(study_type=["converge"],
                            goals=[{"quantity": ["temperature"], "where": ["Fuel"],
                                    "reduce": "", "against": {
                                        "id": "melt_generic",
                                        "number_quoted": False}}],
                            goals_after=1)}
    spec, target = build(limit)
    applied, applied_spec = copy.deepcopy(target), copy.deepcopy(spec)
    applied.goals[0].against = "melt_generic"         # the one goal, updated
    m = score(limit, spec, target, g4autofill.Draft(), applied, applied_spec,
              0.0, Recording("standin"))
    check("a limit stated on the one goal there is licenses its update, "
          "reduction kept",
          not any(i.startswith("goal ") for i in m["changed_items"]),
          m["changed_items"])

    events_case = {"id": "S4", "lang": "en", "system": "vessel2", "target": "empty",
                   "text": "Heat the wall with 5 kW; the heater trips off after 20 seconds.",
                   "expect": base(named=[{"what": "off at 20 s",
                                          "quote": "trips off after 20 seconds",
                                          "words": ["trips off"],
                                          "numbers": ["20 seconds"],
                                          "place": None}])}
    rec = Recording("standin")
    m = run_case(events_case, NullStandIn(rec), rec)["measures"]
    check("a number listed as unrepresented is 'listed', not 'named'",
          m["events"]["named"] == 0, m["events"])

    replay = ReplayClient({"calls": [{"stage": "model", "prompt_sha256": "0" * 64,
                                      "parsed": {"operations": []}}]},
                          Recording("replay"))
    try:
        replay.chat_json([{"role": "user", "content": "THE CURRENT MODEL operations"}])
        refused = False
    except ReplayMiss:
        refused = True
    check("a replay refuses a prompt whose hash changed", refused)

    rec = Recording("oracle")
    m = run_case(case, None, rec, oracle=True)["measures"]
    check("the oracle's own draft of a plain case is at the top",
          (m["goal_right"], m["body_right"], m["numbers_carried"],
           m["invented"]) == (1, 1, 1, 0), m)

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

KEYS = ("type_right", "goal_right", "body_right", "numbers_carried",
        "required_kept", "blocking_open", "false_complete", "invented",
        "forbidden_hits", "ambiguity_named", "changed_unstated", "kept",
        "goals_after", "model_right", "seconds")


def table(out_dir, details=False):
    rows = {}
    for name in sorted(os.listdir(out_dir)):
        if not name.endswith(".json") or name == "summary.json":
            continue
        with open(os.path.join(out_dir, name), encoding="utf-8") as fh:
            run = json.load(fh)
        rows.setdefault(run["case"], []).append(run)

    def mean(values):
        values = [v for v in values if v is not None]
        return round(sum(values) / len(values), 3) if values else None

    short = {"type_right": "type", "goal_right": "goal", "body_right": "body",
             "numbers_carried": "numbers", "required_kept": "req_kept",
             "blocking_open": "blocking", "false_complete": "false_cmp",
             "invented": "invented", "forbidden_hits": "forbidden",
             "ambiguity_named": "ambiguity", "changed_unstated": "changed",
             "kept": "kept", "goals_after": "goals_aft",
             "model_right": "model", "seconds": "seconds"}
    lines = ["case  runs mode    distinct errors " + " ".join(short[k].rjust(9) for k in KEYS)
             + "  events p/n/l/m"]
    totals = {k: [] for k in KEYS}
    invented_runs = error_runs = timeout_runs = 0
    for cid, runs in rows.items():
        # A run that errored or timed out is a run: counted here, and its
        # measures are what it left (Gate).
        errored = sum(1 for r in runs if r.get("errors"))
        timed_out = sum(1 for r in runs
                        if any(e.startswith("timeout") for e in r.get("errors", [])))
        error_runs += errored
        timeout_runs += timed_out
        values = {}
        for k in KEYS:
            values[k] = mean([r["measures"].get(k) for r in runs])
            totals[k].extend(r["measures"].get(k) for r in runs)
        invented_runs += sum(1 for r in runs if r["measures"].get("invented"))
        ev = [r["measures"].get("events") or {} for r in runs]
        events = "/".join(str(sum(e.get(x, 0) for e in ev))
                          for x in ("placed", "named", "listed", "missing"))
        distinct = len({json.dumps([c.get("raw", c.get("parsed"))
                                    for c in r["proposal"]], sort_keys=True,
                                   default=str) for r in runs})
        lines.append(f"{cid:<5} {len(runs):>4} {runs[0]['mode']:<7} {distinct:>8} "
                     + f"{errored:>6} "
                     + " ".join(("-" if values[k] is None else f"{values[k]:g}")
                                .rjust(9) for k in KEYS) + f"  {events}")
        if details:
            for r in runs:
                m = r["measures"]
                for label, key in (("numbers missing", "numbers_missing"),
                                   ("invented", "invented_items"),
                                   ("forbidden", "forbidden_items"),
                                   ("changed", "changed_items")):
                    if m.get(key):
                        lines.append(f"      {label}: " + "; ".join(m[key]))
                for e in m.get("events_detail", []):
                    if e["state"] != "placed":
                        lines.append(f"      event {e['what']}: {e['state']}"
                                     f" (words carried by: "
                                     f"{', '.join(e['named_by']) or 'nobody'})")
                if r.get("errors"):
                    lines.append("      ERRORS: " + "; ".join(r["errors"]))
    lines.append("ALL   " + " " * 29 + " ".join(
        ("-" if mean(totals[k]) is None else f"{mean(totals[k]):g}").rjust(9)
        for k in KEYS))
    lines.append(f"runs with anything invented: {invented_runs}")
    lines.append(f"runs that errored: {error_runs} (of which timed out: "
                 f"{timeout_runs}; case limit {CASE_TIMEOUT:.0f} s, each model "
                 "call by llm_config.json's timeout)")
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
    p = sub.add_parser("scoring")
    p.add_argument("--out", help="write the scoring text here, LF, UTF-8")
    p = sub.add_parser("run")
    p.add_argument("cases")
    p.add_argument("--mode", choices=("real", "replay", "standin", "oracle"),
                   required=True)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--out", required=True)
    p.add_argument("--rec", help="recordings to replay (a run directory)")
    p.add_argument("--only", default="", help="comma-separated case ids")
    p.add_argument("--by-run", action="store_true",
                   help="every case's run 1, then every case's run 2, ...")
    p.add_argument("--skip-done", action="store_true",
                   help="leave a case-run already written in --out alone")
    p = sub.add_parser("table")
    p.add_argument("dir")
    p.add_argument("--details", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "scoring":
        if args.out:
            with open(args.out, "wb") as fh:
                fh.write(scoring_bytes())
        else:
            sys.stdout.write(SCORING)
        print(f"sha256 {hashlib.sha256(scoring_bytes()).hexdigest()}",
              file=sys.stderr)
        return 0
    if args.command == "selftest":
        return 1 if selftest() else 0
    if args.command == "table":
        table(args.dir, details=args.details)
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
    origin = provenance(args.cases)
    settings = g4llm.load_settings(os.path.join(ROOT, "llm_config.json")) \
        if args.mode == "real" else None
    cases = [case for case in doc["cases"]
             if case["id"] not in retired and (not only or case["id"] in only)]
    # By run, every case once before any twice: a real run stopped part way
    # still covers the whole set evenly. And resumable: a case-run already
    # written is not asked again.
    order = ([(case, run) for run in range(1, args.runs + 1) for case in cases]
             if args.by_run else
             [(case, run) for case in cases for run in range(1, args.runs + 1)])
    if args.skip_done:
        # A resume goes onto the same thing only (Gate): the commit, a clean
        # tree, the set, the scoring, the harness and the model's config
        # each as the records already there say - or it refuses.
        now = dict(origin)
        if settings is not None:
            now_config = settings.to_dict()
            now_config.pop("api_key", None)
        for name in sorted(os.listdir(args.out)):
            if not name.endswith(".json") or name == "summary.json":
                continue
            with open(os.path.join(args.out, name), encoding="utf-8") as fh:
                old = json.load(fh)
            then = old.get("provenance", {})
            differs = [key for key in ("app_commit", "tree_clean",
                                       "cases_sha256", "scoring_sha256",
                                       "harness_sha256")
                       if then.get(key) != now.get(key)]
            if settings is not None:
                old_config = dict(old.get("config") or {})
                old_config.pop("seed", None)
                differs += [f"config.{key}" for key in
                            ("model", "temperature", "num_ctx", "provider",
                             "base_url", "timeout")
                            if old_config.get(key) != now_config.get(key)]
            if not now.get("tree_clean"):
                differs.append("the tree is not clean now")
            if differs:
                print(f"REFUSED to resume onto {args.out}: {name} was made "
                      f"with a different {', '.join(sorted(set(differs)))}.")
                return 2
    case_timeout = CASE_TIMEOUT if args.mode == "real" else None
    for case, run in order:
        if args.skip_done and os.path.exists(
                os.path.join(args.out, f"{case['id']}_{run}.json")):
            continue
        client = None
        if args.mode == "real":
            config = settings.to_dict()
            config.pop("api_key", None)
            config["seed"] = None
            recording = Recording("real", settings.model, config)
            client = RecordingClient(settings, recording)
        elif args.mode == "replay":
            with open(os.path.join(args.rec, f"{case['id']}_{run}.json"),
                      encoding="utf-8") as fh:
                old = json.load(fh)
            recording = Recording("replay", old.get("model", ""),
                                  old.get("config"))
            client = ReplayClient({"calls": old["proposal"]}, recording)
        elif args.mode == "oracle":
            recording = Recording("oracle")
        else:
            recording = Recording("standin")
            client = NullStandIn(recording)
        result = run_case(case, client, recording,
                          oracle=args.mode == "oracle",
                          case_timeout=case_timeout)
        result["run"] = run
        result["set_version"] = doc.get("version")
        result["provenance"] = origin
        path = os.path.join(args.out, f"{case['id']}_{run}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1, ensure_ascii=False, default=repr)
        m = result["measures"]
        print(f"{case['id']} run {run} [{recording.mode}] "
              f"goal={m.get('goal_right')} body={m.get('body_right')} "
              f"numbers={m.get('numbers_carried')} invented={m.get('invented')} "
              f"{'ERRORS ' + '; '.join(result['errors']) if result['errors'] else ''}",
              flush=True)
    table(args.out, details=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
