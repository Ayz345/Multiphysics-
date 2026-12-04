"""
What autofill may answer for the user, and what it must leave asked.

Track L's checks, one section per defect, each written to fail on the tree
before its fix (the measured reproductions live in llm_measurements).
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

F4  A draft replaced the study it was applied to: its goals wholesale (the
    tube bank lost 9 of its 10, every goal its reduction), its clock with the
    one-hour default, and it was previewed on a fresh Study, not the one it
    goes onto. The rule (Gate, 3 October 2026 - stage 5d's "stated is kept"
    applied to a draft):
      - the preview, method and audit passes resolve a copy of the target;
      - a stated goal matches an existing one on (quantity, bodies,
        reduction) where it states a reduction - a different one is added;
        where it states none, exactly one goal on (quantity, bodies) is
        updated, keeping its reduction and criterion; several - not applied,
        named in the review;
      - nothing the paragraph does not state changes; nothing is cleared;
      - the review shows each field kept / replaced / added / not applied;
      - on an empty study this is what it always was.
    And (Gate's N2 note): an answer reaches the question it was given to, by
    its kind as well as its quantity and body.

F6  A body the system does not have, or one that cannot hold what is asked,
    was replaced: a goal on "Atlantis" became a goal on everywhere, a goal or
    a load on a body that cannot take it moved to the bodies that can, each
    with only a repair line. The rule (Gate, 3 October 2026): what cannot be
    placed stays unplaced - held in the draft, named in a warning with what
    could take it, and never applied in place of what was asked. Where the
    quoted words name one body that can, that is reading the request, and
    stays.

F11 A catalogue criterion became a limit the user had set: 50 K of
    transition-temperature shift, 1 mm of wall thinning, from a paragraph that
    states neither number. The rule (Gate, 3 October 2026): a limit whose
    number the request does not quote is the catalogue's default, unconfirmed
    - held on the goal, marked (Draft.unconfirmed_limits), and said with its
    number; one whose number the request quotes, in its own unit, is the
    user's.

N3  The user's OWN limit number was lost (own_limit_probe.log): "keep the wall
    under 500 K" got the catalogue's 1700 K, marked only "unconfirmed", and the
    audit counted the 500 K as represented because the goal's quote held it.
    The rule (Gate, 3 October): a default the paragraph contradicts is not
    attached; the user's number is held (Draft.unplaced_limits) and named,
    with the catalogue's limit it differs from; the share over it may be
    offered where the body's field is solved, never chosen; a number is
    represented only when applied or named, not because a quote holds it.
    (Since C3 the number has a place: it is drafted onto the goal.)

C3  (stage 7b's M1c gave a goal its own limit, Goal.limit) The user's limit
    was still only named "Not applied: your limit", with nowhere to go. The
    rule (Gate, plan line accepted 11 October 2026): the draft fills
    Goal.limit {"sense", "value"} from the paragraph's WORDS, never from the
    model's JSON (a "limit" the model writes is dropped and said). The sense
    needs a comparison and a requirement in one clause - "keep / stay /
    remain / must ... under", "may not go above", "geçmemeli", "üzerine
    çıkmamalı" are not_above; "at least", "must stay above", "must never drop
    below", "altına düşmemeli", "en az" are not_below. A bare comparison
    drafts nothing - in a question it names a worry, not a requirement, in
    either direction (Gate's answer on J22) - nor does "a limit of", a unit
    no table converts (°C), or two limits on one goal; each is named. The
    value is the quote's number in the quantity's catalogue unit through
    LIMIT_UNITS, case-sensitive (F1). g4study.limit_problems runs on what is
    drafted; a reason (not_below on a share) drafts nothing and is named. A
    bare share takes a not_above limit as its level; an equal level written
    in the reduction is the level. A criterion beside it is kept, shown and
    not judged, and F11's "catalogue's default" is not said of it. Apply
    carries it as it carries a criterion.

F1b A method setting's unit was matched case-blind, so the SI prefix was
    lost: 5 mW read as 5 MW (5e6 W), 5 mPa as 5 MPa, 5 MA as 5 mA, 5 meV as
    5 MeV, 5 Mm as 5 mm. Loads were mended earlier; settings were not. The
    rule is the loads': the case is the prefix, matched as written first; a
    case-blind reading only where one spelling folds to it; otherwise
    refused.

F2b A decimal comma was thrown away: with "1,5 bar" in the request, a quote
    of "15 bar" passed the quote check and set 1.5e6 Pa, and "1,5" parsed as
    15. The rule: a comma between digits is a decimal point where one, two,
    or four and more digits follow it ("1,5", "0,25"); where exactly three
    follow ("1,500") it is a thousands separator in English and a decimal one
    in Turkish, so the number is refused rather than guessed. A quote keeps
    its commas: "15" is not "1,5".
    The other half (Gate, on 5578b87; rule agreed 3 October): in a paragraph
    read as Turkish, a dot followed by exactly three digits groups thousands
    ("2.500 kW" is 2500 kW), so such a number is ambiguous - nothing is
    applied, neither the app's reading nor the model's, and the load is named
    with how to write it. Two groups ("1.234.567") are refused in any
    language. English decimals ("2.718", "0.500") read as before.

F7  A duration in Turkish was not read: "20 yıl", "2 saat", "kırk yıl" gave
    nothing, so a model that answered 631152000 s correctly was overruled by
    the one-hour default. Turkish units (with their suffixes: "dakikada",
    "saniye sonra") and number words are read as the English ones are; a
    Turkish number word only before a Turkish unit, so English "on" is never
    ten.

F5  The model's JSON was never checked against the shape it was asked for:
    goals sent as an object raised a KeyError out of the planner, a title
    sent as a list became the text "['not', 'a', 'string']", and chat_json
    handed back {"goals": "wrong type"} as if it were an answer. The rule: a
    shape the stage cannot use is asked again once, with the problem named
    by its field; what still does not fit is dropped and listed, field by
    field; a number or a run length written as text is read as before.

F9  Every 4xx was taken for "this server does not take that format": a 401,
    a 404 and a 429 were each sent three times, stepping down a ladder that
    cannot help, with no look at Stop between the steps; and the settings
    pass swallowed any failure and returned, saying nothing. The rule: only a
    request the server rejected as malformed (400, 422) steps down; Stop is
    looked at before each step; each pass records how it ended
    (Draft.stages), and a pass that failed says so.

F8  Stop did nothing while an answer was on its way: asked 0.15 s into a
    1.5 s answer, Cancelled came at 1.50 s. Finding a server took 7.56 s, one
    port after another, on the window's own thread, as did Test and the model
    list. The rule: Stop is answered within a poll (the server may finish
    generating; its answer is dropped, and that is said); the known ports are
    asked at once; the window asks off its thread, each time with its own
    copy of the settings, and a stale answer is not shown.

F10 A load that switches on or off at a stated time became a constant load
    for the whole run, with a warning that the event could not be encoded -
    though the catalogue's own profile methods (heat_load/profile,
    dose_schedule/profile) hold exactly that. The rule (Gate, 3 October
    2026): a timed load is put on the profile method, every number from the
    request's own words; what cannot be put there is named as not placed,
    and is not left on as a constant.

S7  Stage 7's questions a field is for - where its extreme is, how much is
    over a limit - could not be reached from a paragraph: a goal from
    autofill had no reduction at all, and the model never saw a face. The
    rule (Gate, 3 October 2026): the legal forms are g4reduce's own (read,
    not copied - checked here against what g4reduce parses); a face is one
    the body has, and one the request names; a limit is a number quoted with
    its unit, in the quantity's catalogue unit (g4reduce converts none); a
    bare share takes its limit from a maximum criterion only; what fails is
    dropped from the goal and said. Faces are shown beside the bodies.

BANNER (made after held-out 2) the project owner, 4 October 2026: drafting ships
    switched on, and every draft says it is a draft. The rule (Gate): the
    banner is section 0 of describe() and the first thing the window prints,
    from g4autofill.DRAFT_BANNER only, with or without warnings; nothing the
    model answers removes it or comes before it.

K2  (at the merge, stage 7's review rule) Apply matched a draft's answer to
    the live question of the same kind, quantity and body, so a number on a
    field question - or on a kind nobody has classed - was written onto it.
    The rule (Reviewer's K2, Gate's word): only a kind in
    g4study.Open.ANSWERED_BY_A_VALUE takes an answer; the rest are said as
    not answered.

KEPT (made after held-out 2) The real window's dry drive showed two clocks:
    "Clock: 0 s to 1 h" at the top of the review and "Kept the clock: 2.5
    min" further down, and the same for the rigor. The rule (Gate): on a
    study that has work, every top line whose value Apply will not use says
    so on that line, with what is kept (Draft.kept, read by kept_after_apply
    from the study Apply leaves - not restated from its rules, so the marks
    follow Apply; checked by simulating two drifts); on a blank study nothing
    is marked.

ADDS (made after held-out 2) The same drive: Apply's added goal made the
    study ask a question it does not ask now, and the draft said "The study
    still has 1 required answer(s)". The rule (Gate): the audit compares the
    required questions of the study the draft makes with the target's own,
    by kind, quantity and body; a new one is said as Apply's, with the goal
    or condition without which it would not be asked; "still has" only for
    one the study already asks; a blank study as before.

SEEN (a defect of main, found by the real window) Recorded on 4 October at
    23:45, the drafting window's review pane was empty: its Text and
    Scrollbar were made on the dialog before the Panedwindow and packed in_
    its words frame, which stacked above and covered them (since 297634e).
    Every check here read the widget, never the screen. The rule: no widget
    is laid out in a master that stacks above it; the review Text lives in
    the words pane. A withdrawn window is not laid out, so the screen itself
    is checked on the recorded picture, not here.

VALUE (review of the merge, L1, 5 October 2026) A method question's `value`
    was kept when its quote was in the request and held some digit: "after
    10 seconds" answered "What sets the temperature in Wall?" with 42, and
    with 10 - a time read as a temperature. The rule (Gate): a value is kept
    only when it equals a number its quote states, in a unit that fits the
    question's quantity, by a method setting's rule (stated_param_value,
    param_values_in_quote); otherwise the question stays asked, with why. A
    bare number with no unit does not say what it measures: it answers only
    a quantity that has no unit, and then as the quote's only bare number.

UNITS (L1's class) A method setting in a unit no table here converts (116 of
    them: W/m2/K, m/s, Gy/s, ...) was kept with a "Check" line, whatever
    number its quote held. The rule: read as written in that very unit, as a
    load's is (stated_in_request); the quote's number replaces a different
    one of the model's, as every setting's does; none there - dropped.

BARE (L1's class) A method setting with no unit took its quote's first
    number, whatever unit it was written in: J06's trip limit was 5, from
    "the 5 kW wall heater trips" (held-out 2, runs 2 and 3). The rule, the
    VALUE one: a setting with no unit is read only from a bare number, the
    quote's only one; none, or several - dropped, said.

WORD (L1's class) An ambient pressure backed by a word ("vacuum",
    "atmospheric") kept the model's number, whatever it was. The rule: the
    word backs its own number only - 0 Pa for vacuum, 101325 Pa for an
    atmosphere; "ambient" names no number; any other number is dropped.

MOMENT (L1's class) A goal's time was the model's at_seconds, read against
    nothing: 1500 s for "a quarter of an hour" (J06), 180 days for "15
    years" (H22), 42 days where only "forty years" is said (T03), all in
    the recorded runs. The rule: the times the goal's own quote states are
    read as the run length's are; the model's moment is kept where it is one
    of them, the quote's one other time is used and said, several - none;
    with no time in the quote, the moment stands only where the paragraph
    states it, else the goal has none, said.

SAMPLES (L1's class, site 13; Gate's ruling of 19:18) The model's sample
    count was kept with no quote at all (1 to 100000) and set on a blank
    study. The rule, with no prompt change: it is kept only where the
    paragraph writes that number as a count of samples ("200 samples",
    "200 örnek"); otherwise the study's own count stands, and where the
    model's differs from it the draft says so in one line. A number written
    for anything else ("a 100 kW heater") is no sample count.

STOP (review of the merge, round 2, M1; from main) quoted_in("factor is
    1.02", "The multiplication factor is 1.02.") was False: the full stop
    closing the sentence was read as the number going on, so a number at a
    sentence's end was never "in the paragraph" (T13's k_eff 1.02 lost). The
    rule (Gate): a full stop after a number, followed by a space or the end
    of the text, closes it. The quote is compared with its spaces taken
    out, so a full stop followed by a letter or the end closes the number,
    and one followed by a digit still goes on ("1.02.5" - the safe side).

SAID (review of the merge, round 2, M2) "Power density is 5 kW/m3": a W/m3
    answer of 5000 was refused with "states no number in W/m3" - not quite
    true. The refusal stands (Gate offered converting by the unit's family;
    not chosen: the tables convert one unit's prefixes, not a prefix inside
    a compound unit, and a new reader would widen a guard to mend a
    sentence). The sentence now says what the quote states and that it is
    not converted: for an answer, and for a setting in such a unit.

PRINT (Coder's run_all of 13 October; Gate's ruling) One check failed under
    the eight jobs, and printing its detail - a Turkish Windows message,
    "bağlantı" - raised on the cp1252 console: the failing check's name was
    lost and the group read "it raised". The report replaces what the
    console cannot encode, so a failing check is always named.

HARNESS (the same run) A stand-in server's connection reset under load
    (WinError 10054/10053) is the harness's flake, not the rule's: that one
    request is asked once more, the retry counted and printed; a reset that
    comes again fails the check as before, its detail saying "the stand-in
    server reset the connection - the harness, not the check". No check's
    verdict changes otherwise.
"""

import copy
import os
import re

import g4autofill
import g4catalog
import g4gen
import g4molecule
import g4regions
import g4study

CHECKS = []

# A stand-in server's connection reset under load (WinError 10054/10053) is
# a flake of the harness, not of the rule: twice() below asks that request
# once more and counts it here; a reset that comes again is said by name in
# the check's detail.
HARNESS = "the stand-in server reset the connection - the harness, not the check"
RETRIED = []                # (what was asked, the reset's words), per retry
reset_twice = [False]       # the last request through twice() reset again


def harness_reset(said):
    return any(f"WinError {code}" in said for code in (10054, 10053))


def check(claim, ok, detail=""):
    if not ok and reset_twice[0] and harness_reset(str(detail)):
        detail = (HARNESS, detail)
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
        self.prompts = []

    def chat_json(self, messages, schema=None, cancel=None, log=None):
        prompt = messages[-1]["content"]
        self.prompts.append(prompt)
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


# ===========================================================================
# F4 - a draft changes only what the paragraph states
# ===========================================================================

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "engines")


def shipped(name):
    study = g4study.Study.load(os.path.join(EXAMPLES, name))
    return study, study.spec()


def goals_of(study):
    return sorted((g.quantity, tuple(g.where), g.reduce, g.against)
                  for g in study.goals)


def draft_with(*goals, **fields):
    draft = g4autofill.Draft()
    draft.goals = list(goals)
    for key, value in fields.items():
        setattr(draft, key, value)
    return draft


# the tube bank: one stated goal, the same as one of its ten
study, spec = shipped("tube_bank_study.json")
before = goals_of(study)
g4autofill.apply(draft_with(g4study.Goal("hottest in Tube#5", "temperature",
                                         ["Tube#5"], reduce="max"),
                            title="new", study_type="transient"),
                 study, spec=spec)
check("F4 the tube bank keeps all ten goals when one of them is stated",
      goals_of(study) == before, (len(study.goals), goals_of(study)[:3]))

# the layered wall: a stated different reduction is added, the max kept
study, spec = shipped("wall_placed_study.json")
before = goals_of(study)
g4autofill.apply(draft_with(g4study.Goal("share above 350 K", "temperature",
                                         ["Upper"],
                                         reduce="fraction_above(350 K)")),
                 study, spec=spec)
check("F4 a stated share on Upper is added beside its max",
      len(study.goals) == 3 and set(before) <= set(goals_of(study)),
      goals_of(study))

# the bracket: a limit, no reduction, two goals there - not applied
study, spec = shipped("bracket_study.json")
before = goals_of(study)
draft = draft_with(g4study.Goal("below melting", "temperature", ["Bracket"],
                                against="melt_generic"))
done = g4autofill.apply(draft, study, spec=spec)
check("F4 a limit on two goals of one body is applied to neither",
      goals_of(study) == before, goals_of(study))
check("F4 ...and that is said",
      any("Bracket" in line and "which" in line for line in done), done)

# the converge pellet: a limit on its one goal updates it, max kept
study, spec = shipped("meshfem_converge_study.json")
g4autofill.apply(draft_with(g4study.Goal("below melting", "temperature",
                                         ["Fuel"], against="melt_generic")),
                 study, spec=spec)
check("F4 a limit on the one goal there updates it and keeps its reduction",
      goals_of(study) == [("temperature", ("Fuel",), "max", "melt_generic")],
      goals_of(study))

# the slab: no run length stated - its 150 s and its type stay
study, spec = shipped("slab_too_hot_study.json")
clock = (study.schedule["t_end"], study.schedule["dt"])
title, kind = study.title, study.study_type
draft = draft_with(g4study.Goal("hottest on x+", "temperature", ["Slab"],
                                reduce="max(x+)"),
                   title="something else", study_type="steady_state",
                   clock={"t_start": 0.0, "t_end": 3600.0, "dt": 18.0,
                          "output_every": 18.0})
g4autofill.apply(draft, study, spec=spec)
check("F4 an unstated run length leaves the study's clock",
      (study.schedule["t_end"], study.schedule["dt"]) == clock,
      study.schedule)
check("F4 an unstated title and study type leave the study's",
      (study.title, study.study_type) == (title, kind),
      (study.title, study.study_type))
# Gate, on be3b949: the draft holds no quote for its type, so the review may
# not say the description "does not state" one - only what is true: the
# study's own kind is kept, and what the description was read as.
study, spec = shipped("slab_too_hot_study.json")
done = g4autofill.apply(draft_with(study_type="steady_state"), study, spec=spec)
said = [line for line in done if "kind of study" in line]
check("F4 a type not applied is said truly: kept as the study's own, read as "
      "another - never 'does not state'",
      said and not any("does not state" in line for line in said)
      and any("read as steady_state" in line and "transient" in line
              for line in said), said)

# a load not mentioned is kept; a stated one on the same body replaces it
study = g4study.Study("loaded")
study.goals = [g4study.Goal("t", "temperature", ["Wall"])]
study.loads = [g4study.Applied("heat_load", ["Wall"], 123.0, "123 W"),
               g4study.Applied("ambient_pressure", [], 1e5, "1 bar")]
g4autofill.apply(draft_with(loads=[g4study.Applied("heat_load", ["Wall"],
                                                   5000.0, "5 kW")]),
                 study, spec=vessel())
check("F4 a stated load replaces the same load on the same bodies, and an "
      "unmentioned one is kept",
      sorted((l.load, l.value) for l in study.loads)
      == [("ambient_pressure", 1e5), ("heat_load", 5000.0)],
      [(l.load, l.value) for l in study.loads])

# an empty study is what it always was
study = g4study.Study()
draft = draft_with(g4study.Goal("t", "temperature", ["Wall"]),
                   title="Fresh", study_type="lifetime",
                   clock={"t_start": 0.0, "t_end": 7200.0, "dt": 36.0,
                          "output_every": 36.0})
g4autofill.apply(draft, study, spec=vessel())
check("F4 on an empty study the title, type, goals and clock are the draft's",
      (study.title, study.study_type, study.schedule["t_end"],
       goals_of(study)) == ("Fresh", "lifetime", 7200.0,
                            [("temperature", ("Wall",), "", "")]),
      (study.title, study.study_type, study.schedule["t_end"]))

# a quoted clear is named as not applied, never silent (Gate, on be3b949)
for text, quote in (("Remove the heat load and tell me how hot the wall gets "
                     "over 2 hours.", "Remove the heat load"),
                    ("Isı yükünü kaldır; duvar 2 saatte ne kadar ısınır?",
                     "Isı yükünü kaldır")):
    study = g4study.Study("loaded")
    study.goals = [g4study.Goal("t", "temperature", ["Wall"])]
    study.loads = [g4study.Applied("heat_load", ["Wall"], 123.0, "123 W")]
    spec = vessel()
    question = {"title": "t", "study_type": "transient", "rigor": "design",
                "goals": []}
    draft = g4autofill.Planner(
        Scripted(question, {"loads": [], "t_end_seconds": 7200,
                            "t_end_note": ""}, lambda _p: {"answers": []}),
        spec, study=copy.deepcopy(study)).run(text)
    done = g4autofill.apply(draft, study, spec=spec)
    check(f"F4 a quoted clear ({quote!r}) is named as not applied",
          any(quote in w and "Not applied" in w for w in draft.warnings)
          and any(quote in line for line in done),
          (draft.warnings[:2], done[-3:]))
    check("F4 ...and nothing is cleared",
          [(l.load, l.value) for l in study.loads] == [("heat_load", 123.0)],
          [(l.load, l.value) for l in study.loads])

for text in ("Make a water cylinder; drop the pressure to 1 bar.",
             "Su dolu bir silindir oluştur."):
    probe = g4autofill.Draft()
    reader = getattr(g4autofill.Planner(None, None), "_read_clears", None)
    if reader:
        reader(text, probe)
    check(f"F4 no clear is read in {text!r}",
          reader is not None and not probe.clears, getattr(probe, "clears", None))

# the preview is made on the study it goes onto
study, spec = shipped("bracket_study.json")


def largest(_prompt):
    return {"answers": []}


bracket_q = {"title": "t", "study_type": "transient", "rigor": "design",
             "goals": [{"ask": "the largest temperature in the bracket",
                        "evidence": "the largest temperature in the bracket",
                        "quantity": "temperature", "where": ["Bracket"]}]}
try:
    planner = g4autofill.Planner(
        Scripted(bracket_q, {"loads": [], "t_end_seconds": 3600,
                             "t_end_note": ""}, largest),
        spec, study=copy.deepcopy(study))
    draft = planner.run("What is the largest temperature in the bracket?")
    previewed = True
except TypeError as e:
    previewed, draft = False, None
check("F4 the planner is given the study the draft goes onto",
      previewed, "Planner takes no study")
check("F4 ...and its review says what is kept",
      draft is not None and any("kept" in line.lower()
                                for line in getattr(draft, "review", [])),
      getattr(draft, "review", None))

# N2's shape in g4autofill: an answer reaches its own kind of question
study, spec = shipped("slab_too_hot_study.json")
target = g4study.Study("n2")
target.goals = [g4study.Goal("q", "temperature", ["Slab"], reduce="max(x+)")]
target.resolve(g4catalog.SystemView(spec))
field_q = next((o for o in target.open if o.kind == "field"), None)
methods_before = sorted((d.capability, d.method) for d in target.domains)
# An answer to a choice question this study does not have. Matched by
# (quantity, body) alone it lands on the field question, and the resolver
# then carries it onto "What sets the temperature in Slab?" and drops the
# heat method (N2, measured in phase0/repro_n2_resolver_carry.log).
choice_like = g4study.Open(question="What sets the temperature in Slab?",
                           quantity="temperature", where="Slab",
                           blocking=False, kind="choice",
                           options=[("heat", "stack_1d", "Heat")])
draft = draft_with(answers=[(choice_like, "none", 'from "x"')])
g4autofill.apply(draft, target, spec=spec)
check("F4/N2 an answer to a choice question does not land on a field "
      "question of the same quantity and body",
      field_q is not None and methods_before
      and sorted((d.capability, d.method) for d in target.domains)
      == methods_before,
      (methods_before, [(d.capability, d.method) for d in target.domains]))


# ===========================================================================
# F6 - what cannot be placed stays unplaced
# ===========================================================================

def read_goals(entries, description):
    spec = vessel()
    draft = g4autofill.Draft()
    g4autofill.Planner(None, spec)._read_goals(
        entries, draft, ["Coolant", "Wall"], description)
    return draft


def unplaced(draft, quantity):
    return [u for u in getattr(draft, "unplaced_goals", [])
            if u.get("quantity") == quantity]


draft = read_goals([{"ask": "how hot does Atlantis get",
                     "evidence": "how hot does Atlantis get",
                     "quantity": "temperature", "where": ["Atlantis"]}],
                   "how hot does Atlantis get")
check("F6 a goal on a body nothing is called is not widened to anywhere",
      not any(g.quantity == "temperature" and not g.where for g in draft.goals),
      [(g.quantity, g.where) for g in draft.goals])
check("F6 ...it is held as unplaced, and a warning names it",
      unplaced(draft, "temperature")
      and any("Atlantis" in w for w in draft.warnings),
      (getattr(draft, "unplaced_goals", None), draft.warnings))

draft = read_goals([{"ask": "how hot are the wall and Atlantis",
                     "evidence": "how hot are the wall and Atlantis",
                     "quantity": "temperature", "where": ["Wall", "Atlantis"]}],
                   "how hot are the wall and Atlantis")
check("F6 a goal on a known and an unknown body keeps the known one and holds "
      "the other",
      [g.where for g in draft.goals] == [["Wall"]]
      and unplaced(draft, "temperature"),
      ([g.where for g in draft.goals], getattr(draft, "unplaced_goals", None)))

draft = read_goals([{"ask": "the void in it", "evidence": "the void in it",
                     "quantity": "void_fraction", "where": ["Wall"]}],
                   "what is the void in it")
check("F6 a goal on a body that cannot hold the quantity is not moved to one "
      "that can",
      not any(g.quantity == "void_fraction" for g in draft.goals),
      [(g.quantity, g.where) for g in draft.goals])
check("F6 ...it is held, naming what could take it",
      unplaced(draft, "void_fraction")
      and any("Coolant" in w and "void_fraction" in w for w in draft.warnings),
      (getattr(draft, "unplaced_goals", None), draft.warnings))

draft = read_goals([{"ask": "steam void fraction",
                     "evidence": "the coolant void fraction",
                     "quantity": "void_fraction", "where": ["Wall"]}],
                   "show the coolant void fraction")
check("F6 where the quote names the one body that can, it is used",
      [(g.quantity, g.where) for g in draft.goals]
      == [("void_fraction", ["Coolant"])],
      [(g.quantity, g.where) for g in draft.goals])

STRESS = "The wall carries 50 MPa of applied stress for an hour. Does it yield?"
stress_q = {"title": "t", "study_type": "transient", "rigor": "design",
            "goals": [{"ask": "Does it yield", "evidence": "Does it yield",
                       "quantity": "stress_vm", "where": ["Wall"]}]}
for where, label in ((["Narnia"], "a body nothing is called"),
                     (["Coolant"], "a body that cannot take it")):
    loads_c = {"loads": [{"load": "applied_stress", "where": where,
                          "value": 5e7, "note": "50 MPa of applied stress"}],
               "t_end_seconds": 3600, "t_end_note": "for an hour"}
    spec = vessel()
    draft = g4autofill.Planner(Scripted(stress_q, loads_c,
                                        lambda _p: {"answers": []}),
                               spec).run(STRESS)
    check(f"F6 a load on {label} is not moved onto other bodies",
          not any(l.load == "applied_stress" for l in draft.loads),
          [(l.load, l.where) for l in draft.loads])
    check(f"F6 ...it is held as unplaced and named",
          any(u.get("load") == "applied_stress"
              for u in getattr(draft, "unplaced_loads", []))
          and any(where[0] in w for w in draft.warnings),
          (getattr(draft, "unplaced_loads", None), draft.warnings))


# ===========================================================================
# F11 - a catalogue limit is the catalogue's until the request states it
# ===========================================================================

def limited(text, quantity, against):
    draft = read_goals([{"ask": text, "evidence": text, "quantity": quantity,
                         "where": ["Wall"], "against": against}], text)
    goal = next((g for g in draft.goals if g.quantity == quantity), None)
    return draft, goal


draft, goal = limited("how much does the wall thin", "wall_loss", "wall_thinned")
marked = getattr(draft, "unconfirmed_limits", [])
check("F11 a limit the request gives no number for is marked unconfirmed",
      goal is not None and goal.against == "wall_thinned"
      and goal.id in marked, (goal and goal.against, marked))
check("F11 ...and the warning gives the catalogue's number",
      any("wall_thinned" in w and "0.001 m" in w and "catalogue" in w
          for w in draft.warnings), draft.warnings)

draft, goal = limited("does the wall stay below its 1700 K melting point",
                      "temperature", "melt_generic")
check("F11 a limit whose number the request quotes is the user's",
      goal is not None and goal.against == "melt_generic"
      and goal.id not in getattr(draft, "unconfirmed_limits", []),
      (goal and goal.against, getattr(draft, "unconfirmed_limits", None)))

draft, goal = limited("does the wall stay below 900 K", "temperature",
                      "melt_generic")
# Changed by N3 (Gate, 3 October): this read "goal.id in unconfirmed_limits"
# - the catalogue's 1700 K kept on the goal, marked. A default the paragraph
# contradicts is now not attached at all, and the user's 900 K is held.
# Changed by C3 (Gate, 11 October): the goal has a place for the user's limit
# now (Goal.limit). The 900 K is drafted there and judges the goal; the
# catalogue's criterion stays beside it, shown and not judged - and, as F11
# has it, still marked as the catalogue's default (the replays: unmarked, the
# scorer counted it invented).
check("F11 a different number in the limit's unit does not confirm it - it is "
      "the user's own limit, drafted; the catalogue's is shown, marked (C3)",
      goal is not None and goal.limit == {"sense": "not_above", "value": 900.0}
      and goal.against == "melt_generic"
      and goal.id in getattr(draft, "unconfirmed_limits", [])
      and not getattr(draft, "unplaced_limits", []),
      (goal and (goal.against, goal.limit),
       getattr(draft, "unconfirmed_limits", None),
       getattr(draft, "unplaced_limits", None)))

study = g4study.Study()
draft, goal = limited("how much does the wall thin", "wall_loss", "wall_thinned")
done = g4autofill.apply(draft, study, spec=vessel())
check("F11 applying it says the limit is the catalogue's",
      any("wall_thinned" in line and "catalogue" in line for line in done),
      done)


# ===========================================================================
# N3 - the user's own limit number is held and named, never replaced
# ===========================================================================

def own(text, quantity, against, study=None, spec=None, where=("Wall",)):
    first = re.split(r"(?<=[.!?])\s+", text)[0].rstrip(".?!")
    goal = {"ask": first, "evidence": first,
            "quantity": quantity, "where": list(where)}
    if against:
        goal["against"] = against
    model = Scripted({"title": "t", "study_type": "transient", "rigor": "design",
                      "goals": [goal]},
                     {"loads": [], "t_end_seconds": 7200,
                      "t_end_note": "for two hours"},
                     lambda _p: {"answers": []})
    kwargs = {"study": study} if study is not None else {}
    return g4autofill.Planner(model, spec or vessel(), **kwargs).run(text)


# Changed by C3 (Gate, 11 October): until the goal had a place for it, the
# user's 500 K was held (Draft.unplaced_limits) and named "Not applied", and
# the catalogue's criterion was taken off the goal. Now the 500 K is drafted
# as the goal's own limit, which judges it; the catalogue's criterion is kept
# beside it, shown and not judged. Nothing is held and nothing named "Not
# applied", and the 500 K is represented because it is applied - not because
# a quote holds it (N3's rule stands).
KEEP = "Keep the wall under 500 K for two hours. How hot does it get?"
for against in ("melt_generic", None):
    draft = own(KEEP, "temperature", against)
    goal = draft.goals[0] if draft.goals else None
    held = getattr(draft, "unplaced_limits", [])
    check(f"N3 'under 500 K' with the model's {against or 'no'} limit: the "
          "user's 500 K is the goal's own limit (C3)",
          goal is not None and goal.limit == {"sense": "not_above", "value": 500.0}
          and goal.against == (against or ""),
          goal and (goal.against, goal.limit))
    check("N3 ...nothing is held or named 'Not applied' (C3)",
          not held and not any("Not applied: your limit" in w
                               for w in draft.warnings),
          (held, [w[:140] for w in draft.warnings if "500" in w]))
    check("N3 ...and the audit does not count 500 K as represented by the "
          "quote alone - it is applied",
          not any("not represented" in w and "500 K" in w
                  for w in draft.warnings) and goal is not None and goal.limit,
          [w[:120] for w in draft.warnings if "represented" in w])

draft = own("Keep the wall's fatigue usage under 0.5 over forty years.",
            "fatigue_usage", "fatigue_spent")
goal = draft.goals[0] if draft.goals else None
check("N3 a unitless limit of the user's (fatigue usage under 0.5) is the "
      "goal's own limit, the catalogue's kept beside it (C3)",
      goal is not None and goal.limit == {"sense": "not_above", "value": 0.5}
      and goal.against == "fatigue_spent"
      and not getattr(draft, "unplaced_limits", []),
      (goal and (goal.against, goal.limit),
       getattr(draft, "unplaced_limits", None)))

draft = own("Does the wall stay below its 1700 K melting point?", "temperature",
            "melt_generic")
goal = draft.goals[0] if draft.goals else None
check("N3 the catalogue's own number, stated, is still the user's limit",
      goal is not None and goal.against == "melt_generic"
      and not getattr(draft, "unplaced_limits", []),
      (goal and goal.against, getattr(draft, "unplaced_limits", None)))

draft = own("How hot does the wall get 5 cm from its inner face?",
            "temperature", None)
check("N3 a number only a goal's quote holds is listed as not represented",
      any("not represented" in w and "5 cm" in w for w in draft.warnings),
      [w[:120] for w in draft.warnings if "represented" in w])

study, spec = shipped("bracket_study.json")
draft = own("Keep the bracket under 320 K. How hot does it get?", "temperature",
            "melt_generic", study=copy.deepcopy(study), spec=spec,
            where=("Bracket",))
# Changed by C3 (Gate, 11 October): this checked that the share over 320 K
# was offered in a "Not applied" line and not chosen. The 320 K is now the
# goal's own limit, so there is nothing to offer; a share is still never
# chosen for the user.
check("N3 where the body's field is solved, the user's number is the goal's "
      "limit - and no share is chosen (C3)",
      any(g.limit == {"sense": "not_above", "value": 320.0} for g in draft.goals)
      and not any("Not applied" in w and "320" in w for w in draft.warnings)
      and not any(g.reduce for g in draft.goals),
      ([w[:160] for w in draft.warnings if "320" in w],
       [(g.reduce, g.limit) for g in draft.goals]))
draft = own(KEEP, "temperature", "melt_generic")
check("N3 ...and not offered where it is not (the vessel's wall has no field)",
      not any("fraction_above" in w for w in draft.warnings),
      [w[:160] for w in draft.warnings if "fraction_above" in w])

reader = getattr(g4autofill, "own_limit", None)
FROZEN_PATH = "C:/dev/llm_measurements/eval/cases_v2.json"
frozen = (__import__("json").load(open(FROZEN_PATH, encoding="utf-8"))["cases"]
          if os.path.exists(FROZEN_PATH) else [])
if frozen and reader:
    named = []
    for case in frozen:
        for want in case["expect"]["goals"]:
            found = reader(case["text"], case["text"], want["quantity"][0],
                           want.get("reduce", ""))
            if found:
                named.append((case["id"], want["quantity"][0], found))
    check("N3 the reader names no own limit anywhere in the frozen 34 (none "
          "states one)", not named, named)
elif not frozen:
    # The frozen set is a record kept outside the repository: where it is not
    # here, this check is skipped and says so, rather than failing as "no reader".
    print(f"SKIP N3 the reader names no own limit anywhere in the frozen 34: "
          f"the frozen set ({FROZEN_PATH}) is not here")
else:
    check("N3 the reader names no own limit anywhere in the frozen 34 (none "
          "states one)", False, "no reader")


# ===========================================================================
# C3 - the user's own limit is drafted onto the goal, from the words alone
# ===========================================================================
# Stage 7b's M1c gave a goal its own limit (Goal.limit, {"sense", "value"} in
# the quantity's catalogue unit). Gate's C3 (plan line accepted 11 October):
# the draft fills it from the paragraph's words - a comparison AND a
# requirement in one clause give the sense; a bare comparison, a question
# with no requirement, a unit no table converts or two limits on one goal
# draft nothing and are named. The paragraphs are held-out ones (H07, H18,
# H20, H21, H22, J14, J15, J16, J20, J22) and shapes beside them; the
# held-out tables are not re-taken.

def drafted(text, quantity, evidence, against=None, reduce=None, study=None,
            spec=None, where=("Wall",), extra=None):
    goal = {"ask": evidence, "evidence": evidence, "quantity": quantity,
            "where": list(where)}
    if against:
        goal["against"] = against
    if reduce:
        goal["reduce"] = reduce
    goal.update(extra or {})
    model = Scripted({"title": "t", "study_type": "transient", "rigor": "design",
                      "goals": [goal]},
                     {"loads": [], "t_end_seconds": 3600, "t_end_note": ""},
                     lambda _p: {"answers": []})
    kwargs = {"study": study} if study is not None else {}
    draft = g4autofill.Planner(model, spec or vessel(), **kwargs).run(text)
    found = next((g for g in draft.goals if g.quantity == quantity), None)
    return draft, found


def review_lines(draft):
    return [line for _head, lines in draft.describe() for line in lines]


def named_not_applied(draft, *words):
    return any("Not applied: your limit" in w and all(x in w for x in words)
               for w in draft.warnings)


def is_limit(goal, sense, value):
    return (goal is not None and isinstance(goal.limit, dict)
            and goal.limit.get("sense") == sense
            and isinstance(goal.limit.get("value"), float)
            and abs(goal.limit["value"] - value) <= 1e-9 * max(1.0, abs(value))
            and set(goal.limit) == {"sense", "value"})


# The reader itself says the sense.
found = g4autofill.own_limit("Keep the wall under 650 K.", "Keep the wall under 650 K",
                             "temperature")
check("C3 own_limit says the sense it read ('Keep ... under 650 K' -> not_above)",
      isinstance(found, dict) and found.get("sense") == "not_above"
      and found.get("value") == 650.0 and not found.get("why"), found)

# Drafted, not above: the held-out shapes, in English and Turkish.
for case, text, evidence, quantity, where, value, written in (
        ("H07", "Keep the wall under 650 K while it carries a 6 kW heat load for "
                "half an hour. Does it stay under?",
         "Keep the wall under 650 K while it carries a 6 kW heat load for half an "
         "hour", "temperature", ("Wall",), 650.0, "650 K"),
        ("H20", "The wall may not go above 480 K. It carries 7 kW for 40 minutes "
                "- does it hold?",
         "The wall may not go above 480 K", "temperature", ("Wall",), 480.0,
         "480 K"),
        ("J14", "Run it for 25 minutes with 5 kW on the wall. The wall must stay "
                "below 430 K the whole time. Does it?",
         "The wall must stay below 430 K the whole time", "temperature",
         ("Wall",), 430.0, "430 K"),
        ("H21", "Duvar sıcaklığı 520 K'yi geçmemeli. Duvara 25 dakika boyunca "
                "9 kW veriliyor; sınır aşılıyor mu?",
         "Duvar sıcaklığı 520 K'yi geçmemeli", "temperature", ("Wall",), 520.0,
         "520 K"),
        ("J15", "Soğutucu 2 kW ile 30 dakika ısıtılıyor. Soğutucu sıcaklığı 360 "
                "K'nin üzerine çıkmamalı; çıkıyor mu?",
         "Soğutucu sıcaklığı 360 K'nin üzerine çıkmamalı", "temperature",
         ("Coolant",), 360.0, "360 K"),
        ("J20", "Does the wall's stress stay below 150 MPa while the coolant is "
                "held at 15 MPa and 560 K for an hour?",
         "Does the wall's stress stay below 150 MPa", "stress_vm", ("Wall",),
         1.5e8, "150 MPa"),
        ("H18", "Keep the wall's fatigue usage under 0.5 over 20 years of "
                "service. Is the limit kept?",
         "Keep the wall's fatigue usage under 0.5 over 20 years of service",
         "fatigue_usage", ("Wall",), 0.5, "0.5"),
        ("H22", "The wall's creep strain has to remain below 0.02 after 15 years "
                "at temperature. Does it?",
         "The wall's creep strain has to remain below 0.02 after 15 years at "
         "temperature", "creep_strain", ("Wall",), 0.02, "0.02")):
    draft, goal = drafted(text, quantity, evidence, where=where)
    check(f"C3 {case}: drafted as not_above {value:g} in the catalogue unit",
          is_limit(goal, "not_above", value) and not g4study.limit_problems(goal),
          goal and goal.limit)
    check(f"C3 {case}: ...not named 'Not applied', not held, and {written} is "
          "not said to be unrepresented",
          not any("Not applied: your limit" in w for w in draft.warnings)
          and not getattr(draft, "unplaced_limits", [])
          and not any("not represented" in w and written in w
                      for w in draft.warnings),
          [w[:150] for w in draft.warnings])
    check(f"C3 {case}: ...and the review says it, with the words beside it",
          any(line.startswith("Your limit: ") and "not above" in line
              and quantity in line and where[0] in line and '"' in line
              for line in review_lines(draft)),
          [line for line in review_lines(draft) if "limit" in line.lower()])

draft, goal = drafted("Keep the wall under 650 K. How hot does it get?",
                      "temperature", "Keep the wall under 650 K")
line = next((l for l in review_lines(draft) if l.startswith("Your limit: ")), "")
check("C3 the review line reads 'Your limit: \"<the words>\" -> not above 650 K "
      "on temperature in Wall'",
      line.startswith('Your limit: "Keep the wall under 650 K" -> not above '
                      '650 K on temperature in Wall'), line)

# Drafted, not below: the floor, in English and Turkish.
for text, value, quantity, where in (
        ("The coolant must stay above 300 K for the whole hour.", 300.0,
         "temperature", ("Coolant",)),
        ("The wall must be at least 400 K.", 400.0, "temperature", ("Wall",)),
        ("The wall must never drop below 350 K.", 350.0, "temperature",
         ("Wall",)),
        ("Soğutucu sıcaklığı 300 K'nin altına düşmemeli.", 300.0, "temperature",
         ("Coolant",)),
        ("Duvar sıcaklığı en az 350 K olmalı.", 350.0, "temperature", ("Wall",))):
    evidence = text.rstrip(".")
    draft, goal = drafted(text, quantity, evidence, where=where)
    check(f"C3 {text!r} -> not_below {value:g}",
          is_limit(goal, "not_below", value), goal and goal.limit)

draft, goal = drafted("Duvar sıcaklığı en fazla 500 K olmalı.", "temperature",
                      "Duvar sıcaklığı en fazla 500 K olmalı")
check("C3 'en fazla 500 K olmalı' -> not_above 500",
      is_limit(goal, "not_above", 500.0), goal and goal.limit)

# The unit is the catalogue's, the prefix its case (F1).
draft, goal = drafted("The wall's stress must stay below 150 mpa.", "stress_vm",
                      "The wall's stress must stay below 150 mpa")
check("C3 '150 mpa' is not read as 150 MPa (the case is the prefix): no limit",
      goal is not None and goal.limit is None, goal and goal.limit)

# Drafts nothing, said by name.
for case, text, evidence, quantity, where, words in (
        ("J16", "Keep the coolant under 95 °C while it takes 3 kW for 15 "
                "minutes. Is that met?",
         "Keep the coolant under 95 °C while it takes 3 kW for 15 minutes",
         "temperature", ("Coolant",), ("95 °C", "no table converts")),
        ("a limit of", "The wall has a limit of 500 K. How hot does it get?",
         "The wall has a limit of 500 K", "temperature", ("Wall",),
         ("500 K", "sense is not stated")),
        ("a bare exceed", "Does the wall exceed 500 K in an hour?",
         "Does the wall exceed 500 K in an hour", "temperature", ("Wall",),
         ("500 K", "a question, not a requirement")),
        ("two limits", "The wall must stay above 300 K and below 500 K.",
         "The wall must stay above 300 K and below 500 K", "temperature",
         ("Wall",), ("300 K", "500 K", "two limits"))):
    draft, goal = drafted(text, quantity, evidence, where=where)
    check(f"C3 {case}: no limit drafted, and it is named with why",
          goal is not None and goal.limit is None
          and named_not_applied(draft, *words),
          (goal and goal.limit, [w[:170] for w in draft.warnings
                                 if "limit" in w]))

# Found by the replays (11 October; held-out 2, J21, all three runs drafted
# not_below 400 K): "stays" in a clause that asks how long measures a time
# over a level - it requires nothing.
for case, text, evidence, where in (
        ("J21", "Leave everything as it is and just tell me how long the open "
                "face x+ stays above 400 K.",
         "how long the open face x+ stays above 400 K", ("Wall",)),
        ("how long, in Turkish", "Duvar ne kadar süre 400 K'nin üzerinde kalır?",
         "Duvar ne kadar süre 400 K'nin üzerinde kalır", ("Wall",)),
        ("what share", "What share of the wall stays above 400 K?",
         "What share of the wall stays above 400 K", ("Wall",))):
    draft, goal = drafted(text, "temperature", evidence, where=where)
    check(f"C3 {case}: a clause that asks how long or how much requires nothing "
          "- no limit, named as a question",
          goal is not None and goal.limit is None
          and named_not_applied(draft, "400 K", "a question, not a requirement"),
          (goal and goal.limit, [w[:170] for w in draft.warnings if "400" in w]))

study, spec = shipped("bracket_study.json")
draft, goal = drafted("Double-check the bracket: is its average temperature "
                      "below 350 K at the end?", "temperature",
                      "is its average temperature below 350 K at the end",
                      reduce="volume_mean", study=copy.deepcopy(study), spec=spec,
                      where=("Bracket",))
check("C3 J22: a bare 'below' in a question drafts nothing - a question, not a "
      "requirement (Gate's answer 1)",
      goal is not None and goal.limit is None
      and named_not_applied(draft, "350 K", "a question, not a requirement"),
      (goal and goal.limit, [w[:170] for w in draft.warnings if "350" in w]))

# Gate's question 1, answered YES NARROWLY (11 October): where the goal's own
# quote states no limit, ONE other sentence of the paragraph may give it - one
# that names the goal's body (body_relevance) and its quantity (by its word, or
# by a unit that converts into its unit where no other goal on that body takes
# that unit), by the same comparison-and-requirement rule, not a question; the
# only such sentence; the draft's only goal on that quantity and body; and the
# review quotes THAT sentence. Held-out 1's H20 and H21 are its shapes - they
# are no longer held out for this rule; its measure is the negatives below.
H20 = ("The wall may not go above 480 K. It carries 7 kW for 40 minutes - does "
       "it hold?")
draft, goal = drafted(H20, "temperature", "does it hold")
check("C3 H20: the limit in another sentence that names the wall is drafted",
      is_limit(goal, "not_above", 480.0) and not named_not_applied(draft),
      (goal and goal.limit, [w[:170] for w in draft.warnings if "480" in w]))
check("C3 H20: ...and the review quotes that sentence",
      any(l.startswith('Your limit: "The wall may not go above 480 K')
          for l in review_lines(draft)),
      [l for l in review_lines(draft) if "limit" in l.lower()])
# H21 names the wall only in Turkish ("Duvar"); body_relevance reads the body's
# own name and notes, so condition (1) does not hold and nothing is drafted -
# said to Gate, not widened here.
H21 = ("Duvar sıcaklığı 520 K'yi geçmemeli. Duvara 25 dakika boyunca 9 kW "
       "veriliyor; sınır aşılıyor mu?")
draft, goal = drafted(H21, "temperature_max", "sınır aşımı mu?")
check("C3 H21: a sentence that names the body in no word of the body's own is "
      "not read for it (condition 1) - no limit",
      goal is not None and goal.limit is None, goal and goal.limit)
for case, text, evidence, where, quantity in (
        ("a condition is not a requirement", "The wall is held at 480 K. Does "
         "it hold?", "Does it hold", ("Wall",), "temperature"),
        ("another body's requirement is not this goal's", "Keep the coolant "
         "under 360 K. How hot does the wall get?", "How hot does the wall get",
         ("Wall",), "temperature")):
    draft, goal = drafted(text, quantity, evidence, where=where)
    check(f"C3 another sentence: {case} - nothing drafted",
          goal is not None and goal.limit is None, goal and goal.limit)
draft, goal = drafted("The wall may not go above 480 K. The wall must stay "
                      "below 500 K. Does it hold?", "temperature", "Does it hold")
check("C3 another sentence: two sentences with two numbers draft neither - "
      "named as two limits for one goal",
      goal is not None and goal.limit is None
      and named_not_applied(draft, "480 K", "500 K", "two limits"),
      (goal and goal.limit, [w[:200] for w in draft.warnings if "two" in w]))
model = Scripted({"title": "t", "study_type": "transient", "rigor": "design",
                  "goals": [{"ask": "does it hold", "evidence": "does it hold",
                             "quantity": "temperature", "where": ["Wall"]},
                            {"ask": "peak", "evidence": "how hot it peaks",
                             "quantity": "temperature", "where": ["Wall"],
                             "reduce": "max"}]},
                 {"loads": [], "t_end_seconds": 3600, "t_end_note": ""},
                 lambda _p: {"answers": []})
draft = g4autofill.Planner(model, vessel()).run(
    "The wall may not go above 480 K. Say how hot it peaks - does it hold?")
check("C3 another sentence: not read where the draft has two goals on that "
      "quantity and body (condition 4)",
      all(g.limit is None for g in draft.goals) and len(draft.goals) == 2,
      [(g.quantity, g.reduce, g.limit) for g in draft.goals])

# C3 REVIEW 1 (Reviewer's review 18 on 8db1366, Gate's rulings, 11 October).
# Y1: a negation turned the direction wherever it stood in the clause - "The
# part that is not insulated must stay below 400 K" was drafted not_below, and
# a wall at 500 K passed it. Now only the requirement's own negation (must not,
# may not, cannot, never let) or one directly before the motion or comparison
# (not go above, never drop below, not exceed) turns it; any other negation in
# the clause leaves the sense not stated, named; "not only" is no negation.
NEGATION = "the clause holds a negation the rule cannot place"
for sentence in ("The part that is not insulated must stay below 400 K.",
                 "A wall that has never been tested must stay below 400 K.",
                 "If the pump does not run the wall must stay below 400 K.",
                 "The wall that can't be cooled must stay below 400 K."):
    found = g4autofill.own_limit(sentence, sentence, "temperature")
    check(f"C3 R1 Y1: {sentence!r} - a negation the rule cannot place: no "
          "sense, named",
          isinstance(found, dict) and found.get("sense") is None
          and NEGATION in (found.get("why") or ""), found)
found = g4autofill.own_limit("The wall must not only stay below 400 K but also "
                             "stay dry.", "The wall must not only stay below "
                             "400 K but also stay dry.", "temperature")
check("C3 R1 Y1: 'must not only stay below 400 K but also' is a cap - not_above",
      isinstance(found, dict) and found.get("sense") == "not_above"
      and not found.get("why"), found)
for sentence, sense in (("The wall may not go above 480 K.", "not_above"),
                        ("The wall must never drop below 350 K.", "not_below"),
                        ("Never let the wall go above 500 K.", "not_above"),
                        ("The wall must not exceed 500 K.", "not_above"),
                        ("The wall mustn't exceed 500 K.", "not_above"),
                        ("The wall cannot exceed 500 K.", "not_above"),
                        ("The wall should not be above 500 K.", "not_above"),
                        ("Keep the wall from going above 500 K.", "not_above")):
    found = g4autofill.own_limit(sentence, sentence, "temperature")
    check(f"C3 R1 Y1: the requirement's own denial still turns it - "
          f"{sentence!r} -> {sense}",
          isinstance(found, dict) and found.get("sense") == sense
          and not found.get("why"), found)
found = g4autofill.own_limit("Soğutulmuş değil olan duvar 400 K'nin altında "
                             "kalmalı.", "Soğutulmuş değil olan duvar 400 K'nin "
                             "altında kalmalı", "temperature")
check("C3 R1 Y1: Turkish stays verb-bound - a 'değil' elsewhere does not turn "
      "'altında kalmalı' (not_above)",
      isinstance(found, dict) and found.get("sense") == "not_above", found)
text = "The part of the wall that is not insulated must stay below 400 K."
draft, goal = drafted(text, "temperature", text.rstrip("."))
check("C3 R1 Y1: through the planner nothing is drafted, and it is named",
      goal is not None and goal.limit is None
      and named_not_applied(draft, "400 K", NEGATION),
      (goal and goal.limit, [w[:200] for w in draft.warnings if "400" in w]))

# Y2: the second-sentence rule took another body's requirement - "The coolant
# next to the wall must stay above 300 K." was drafted onto the Wall. A
# sentence that names another body of the system is not read for this goal,
# named; H20's sentence names the wall only and is still drafted (above).
for text in ("The coolant next to the wall must stay above 300 K. How hot does "
             "the wall get?",
             "Keep the coolant under 360 K so the wall survives. How hot does "
             "the wall get?"):
    draft, goal = drafted(text, "temperature", "How hot does the wall get")
    check(f"C3 R1 Y2: {text[:48]!r}... - another body's requirement is not the "
          "wall's, named",
          goal is not None and goal.limit is None
          and named_not_applied(draft, "names another body (Coolant)"),
          (goal and goal.limit, [w[:200] for w in draft.warnings
                                 if "Not applied: your limit" in w]))

# Y3: a relative "which / where / when" was read as a question - a false
# reason, and a plain requirement not read. A wh-word asks at a sentence's
# start or with a "?"; after a comma or a noun it is a relative. ("how long",
# "how much", "what" ask wherever they stand: J21's "tell me how long".)
found = g4autofill.own_limit("The wall, which is not cooled must stay below "
                             "400 K.", "The wall, which is not cooled must stay "
                             "below 400 K", "temperature")
check("C3 R1 Y3: 'The wall, which is not cooled must stay below 400 K' - its "
      "reason is the negation, not 'a question'",
      isinstance(found, dict) and found.get("sense") is None
      and NEGATION in (found.get("why") or "")
      and "question" not in (found.get("why") or ""), found)
found = g4autofill.own_limit("The wall where it meets the pipe must stay below "
                             "400 K.", "The wall where it meets the pipe must "
                             "stay below 400 K", "temperature")
check("C3 R1 Y3: a relative 'where' after a noun is no question - 'must stay "
      "below 400 K' is read, not_above",
      isinstance(found, dict) and found.get("sense") == "not_above"
      and not found.get("why"), found)

# Y4: "200 ºC" with the ordinal sign (U+00BA) was neither read nor named.
found = g4autofill.own_limit("Keep the wall under 200 ºC.", "Keep the wall under "
                             "200 ºC", "temperature")
check("C3 R1 Y4: '200 ºC' (U+00BA) is named like °C - in a unit no table "
      "converts",
      isinstance(found, dict) and found.get("value") is None
      and "no table converts" in (found.get("why") or "")
      and "200 ºC" in (found.get("written") or ""), found)

# C3 REVIEW 2 (Reviewer's review 19 on 9f4ba89, Gate's rulings, 13 October).
# Y5: a negation by the subject or an adverbial - "no part", "nothing",
# "none", "neither", "under no circumstances", "at no point" - was no negation
# to the rule: "No part of the wall should exceed 400 K" read not_below, and a
# wall at 500 K passed. They are negations the rule cannot place: no sense,
# named, as Y1's unplaced "not". Unread is safe; turned is not.
for sentence in ("No part of the wall should exceed 400 K.",
                 "Nothing in the wall should go above 400 K.",
                 "None of the wall should exceed 400 K.",
                 "Under no circumstances should the wall exceed 400 K.",
                 "Neither face should exceed 400 K.",
                 "At no point should the wall drop below 300 K."):
    found = g4autofill.own_limit(sentence, sentence, "temperature")
    check(f"C3 R2 Y5: {sentence!r} - a negation the rule cannot place: no "
          "sense, named",
          isinstance(found, dict) and found.get("sense") is None
          and NEGATION in (found.get("why") or ""), found)
# Read right before the mend (c3r2/probe_no_more_9f4ba89.log) and kept so:
# "no more / less / higher / lower than" is a cap or a floor, not a negation.
for sentence, sense, value in (
        ("The wall must be no more than 400 K.", "not_above", 400.0),
        ("The wall must be no less than 300 K.", "not_below", 300.0),
        ("The wall should stay no higher than 400 K.", "not_above", 400.0),
        ("The wall should be no lower than 300 K.", "not_below", 300.0),
        ("Keep the wall at no more than 400 K.", "not_above", 400.0)):
    found = g4autofill.own_limit(sentence, sentence, "temperature")
    check(f"C3 R2 Y5: {sentence!r} is a cap or a floor, not a negation - "
          f"{sense} {value:g}",
          isinstance(found, dict) and found.get("sense") == sense
          and found.get("value") == value and not found.get("why"), found)
text = "No part of the wall should exceed 400 K."
draft, goal = drafted(text, "temperature", text.rstrip("."))
check("C3 R2 Y5: through the planner nothing is drafted, and it is named",
      goal is not None and goal.limit is None
      and named_not_applied(draft, "400 K", NEGATION),
      (goal and goal.limit, [w[:200] for w in draft.warnings if "400" in w]))

# Y6: a sentence-initial "When ...," / "Where ...," was called a question. A
# when/where/which clause closed by a comma before a clause holding a modal is
# a condition, read as the requirement it introduces.
for sentence in ("When the pump stops, the wall must stay below 400 K.",
                 "Where the coolant enters, the wall must stay below 400 K."):
    found = g4autofill.own_limit(sentence, sentence, "temperature")
    check(f"C3 R2 Y6: {sentence!r} - a condition, not a question: not_above "
          "400",
          isinstance(found, dict) and found.get("sense") == "not_above"
          and found.get("value") == 400.0 and not found.get("why"), found)
found = g4autofill.own_limit("When the pump stops, must the wall stay below "
                             "400 K?", "When the pump stops, must the wall stay "
                             "below 400 K", "temperature")
check("C3 R2 Y6: ...the same opening with a '?' still asks",
      isinstance(found, dict) and found.get("sense") is None
      and "a question" in (found.get("why") or ""), found)

# Shares: a bare share takes your not_above limit as its level; not_below on a
# share is refused by limit_problems' own reason; an equal level is the level.
draft, goal = drafted("Keep the bracket under 320 K. What share of it is over?",
                      "temperature", "Keep the bracket under 320 K",
                      reduce="fraction_above", study=copy.deepcopy(study),
                      spec=spec, where=("Bracket",))
check("C3 a bare share keeps its rule, its level your not_above limit",
      goal is not None and goal.reduce == "fraction_above"
      and is_limit(goal, "not_above", 320.0)
      and not any("was not kept" in w for w in draft.warnings),
      (goal and (goal.reduce, goal.limit),
       [w[:160] for w in draft.warnings if "rule" in w]))
draft, goal = drafted("The bracket must stay above 300 K. What share of it is "
                      "over?", "temperature", "The bracket must stay above 300 K",
                      reduce="fraction_above", study=copy.deepcopy(study),
                      spec=spec, where=("Bracket",))
check("C3 not_below on a share is not drafted - limit_problems' reason, by name",
      goal is not None and goal.limit is None
      and named_not_applied(draft, "300 K", "not_below"),
      (goal and (goal.reduce, goal.limit),
       [w[:200] for w in draft.warnings if "300" in w]))
draft, goal = drafted("Keep the bracket under 320 K; what share is over 320 K?",
                      "temperature",
                      "Keep the bracket under 320 K; what share is over 320 K",
                      reduce="fraction_above(320 K)", study=copy.deepcopy(study),
                      spec=spec, where=("Bracket",))
check("C3 a level the reduction writes, equal to the words' number, is the "
      "level - no limit beside it, nothing named",
      goal is not None and goal.reduce == "fraction_above(320 K)"
      and goal.limit is None and not named_not_applied(draft),
      (goal and (goal.reduce, goal.limit),
       [w[:160] for w in draft.warnings if "320" in w]))

# A criterion beside your limit is kept, shown and not judged; F11's
# "catalogue's default" is not said of a goal yours judges.
draft, goal = drafted("Keep the wall under 650 K. How hot does it get?",
                      "temperature", "Keep the wall under 650 K",
                      against="melt_generic")
judged = g4study.goal_limit(goal) if goal is not None else None
check("C3 the model's criterion beside your limit is kept and shown, not judged",
      is_limit(goal, "not_above", 650.0) and goal.against == "melt_generic"
      and judged.source == "yours" and "shown and not judged" in judged.said,
      goal and (goal.against, goal.limit, judged))
check("C3 ...the review line says both",
      any(l.startswith("Your limit: ") and "shown and not judged" in l
          for l in review_lines(draft)),
      [l for l in review_lines(draft) if "limit" in l.lower()])
# Changed after the replays (11 October; before any commit): this read "F11's
# 'catalogue's default' is not said of it", as the plan line had it. Replayed,
# H18, H22, J14 and J20 then kept the model's criterion beside the user's
# limit unmarked, and the unchanged scorer (v6) counted each as invented - an
# unmarked catalogue number is F11's defect. It stays marked, and is said as
# shown, not judging (c3/limit_runs_ho1.txt, c3/limit_runs_ho2.txt).
check("C3 ...and F11 still marks it as the catalogue's default - said as shown "
      "beside your limit, not judging",
      goal.id in draft.unconfirmed_limits
      and any("catalogue's default" in w and "shown beside your limit" in w
              and "does not judge" in w for w in draft.warnings),
      (draft.unconfirmed_limits, [w[:160] for w in draft.warnings]))
check("C3 ...and the paragraph's own number, used as the limit, is not named "
      "as a number the draft uses nowhere",
      not any("uses nowhere" in w for w in draft.warnings)
      and goal.against == "melt_generic",
      [w[:160] for w in draft.warnings if "uses nowhere" in w])

# The field is never the model's.
draft, goal = drafted("How hot does the wall get in an hour?", "temperature",
                      "How hot does the wall get in an hour",
                      extra={"limit": {"sense": "not_below", "value": 1.0}})
check("C3 a 'limit' the model writes is dropped and said - the field comes from "
      "the words only",
      goal is not None and goal.limit is None
      and any("model's limit" in r for r in draft.repairs),
      (goal and goal.limit, draft.repairs))

# Apply: a stated limit replaces a different one, as the criterion does; a goal
# the paragraph does not mention keeps its own.
target = g4study.Study()
target.goals = [g4study.Goal(ask="wall", quantity="temperature", where=["Wall"],
                             id="g1"),
                g4study.Goal(ask="coolant", quantity="temperature",
                             where=["Coolant"], id="g2",
                             limit={"sense": "not_below", "value": 280.0})]
draft, goal = drafted("Keep the wall under 650 K. How hot does it get?",
                      "temperature", "Keep the wall under 650 K",
                      study=copy.deepcopy(target))
applied = copy.deepcopy(target)
done = g4autofill.apply(draft, applied, spec=vessel())
wall = next(g for g in applied.goals if g.id == "g1")
coolant = next(g for g in applied.goals if g.id == "g2")
check("C3 Apply puts the drafted limit on the matched goal, and the ledger says "
      "old -> new",
      wall.limit == {"sense": "not_above", "value": 650.0}
      and any(line.startswith("Replaced goal: ") and "650 K" in line
              for line in done),
      (wall.limit, done))
check("C3 ...an unmentioned goal's own limit is untouched",
      coolant.limit == {"sense": "not_below", "value": 280.0}, coolant.limit)
check("C3 ...and the limit goes through the study's file as written",
      g4study.Goal.from_dict(wall.to_dict()).limit == wall.limit,
      wall.to_dict())


# ===========================================================================
# F1b - a setting's unit keeps its prefix
# ===========================================================================

class Param:
    def __init__(self, unit, kind="float"):
        self.unit, self.kind = unit, kind


for unit, quote, want in (("W", "5 mW", 0.005), ("W", "5 MW", 5e6),
                          ("W", "5 kW", 5e3), ("W", "5 KW", 5e3),
                          ("Pa", "5 mPa", 0.005), ("Pa", "5 MPa", 5e6),
                          ("Pa", "155 BAR", 1.55e7), ("MPa", "200 MPa", 200.0),
                          ("A", "5 MA", 5e6), ("A", "5 mA", 0.005),
                          ("eV", "5 meV", 0.005), ("MeV", "5 MeV", 5.0),
                          ("s", "40 microseconds", 4e-5), ("s", "2 ms", 0.002),
                          ("m", "5 Mm", None), ("m", "5 mm", 0.005)):
    got = g4autofill.stated_param_value(Param(unit), quote, quote)
    check(f"F1b a setting in {unit} quoted as {quote!r} reads "
          f"{'as refused' if want is None else want}",
          (got is None) if want is None else (
              got is not None and abs(got - want) <= 1e-9 * max(1.0, abs(want))),
          got)


# ===========================================================================
# F2b - a decimal comma is a decimal point, or refused
# ===========================================================================

TR = "Soğutucu 1,5 bar basınçta; duvara 0,25 MW ısı yükü uygulanıyor."
for claim, got, want in (
        ("a quote of '15 bar' is not in a request saying '1,5 bar'",
         g4autofill.quoted_in("15 bar", TR), False),
        ("a quote of '1,5 bar' is in it", g4autofill.quoted_in("1,5 bar", TR),
         True),
        ("a quote of '1.5 bar' is in it, the same number",
         g4autofill.quoted_in("1.5 bar", TR), True),
        ("'15 bar' quoted against '1,5 bar' sets no pressure",
         g4autofill.stated_load_value("ambient_pressure", "15 bar", TR), None),
        ("'1,5 bar' reads as 1.5 bar",
         g4autofill.stated_load_value("ambient_pressure", "1,5 bar", TR),
         150000.0),
        ("'0,25 MW' reads as 0.25 MW",
         g4autofill.stated_load_value("heat_load", "0,25 MW", TR), 250000.0),
        ("'1,500 W' is refused - 1.5 or 1500, the text does not say",
         g4autofill.stated_load_value("heat_load", "1,500 W", "a 1,500 W heater"),
         None),
        ("a setting quoted '1,5 MPa' reads as 1.5e6 Pa",
         g4autofill.stated_param_value(Param("Pa"), "1,5 MPa", "at 1,5 MPa"),
         1.5e6),
        ("a limit quoted '1,7e3 K' confirms 1700 K",
         g4autofill.limit_number_quoted(g4catalog.criterion("melt_generic"),
                                        "below 1,7e3 K"), True)):
    ok = (got is want) if isinstance(want, bool) or want is None else (
        got is not None and abs(got - want) <= 1e-9 * abs(want))
    check(f"F2b {claim}", ok, got)


# -- the dot that groups thousands -------------------------------------------
import json as _json

reads_tr = getattr(g4autofill, "reads_as_turkish", None)
frozen = _json.load(open(os.path.join(
    "C:/dev/llm_measurements/eval", "cases_v2.json"), encoding="utf-8"))["cases"] \
    if os.path.exists("C:/dev/llm_measurements/eval/cases_v2.json") else []
if frozen:
    tr_read = sum(1 for c in frozen if c["lang"] == "tr"
                  and reads_tr and reads_tr(c["text"]))
    en_read = sum(1 for c in frozen if c["lang"] == "en"
                  and reads_tr and reads_tr(c["text"]))
    check("F2b the frozen set's Turkish paragraphs read as Turkish, its English "
          "ones not",
          reads_tr is not None
          and (tr_read, en_read) == (sum(c["lang"] == "tr" for c in frozen), 0),
          (tr_read, en_read))
check("F2b a Turkish sentence typed without its letters still reads as Turkish",
      reads_tr is not None
      and reads_tr("Duvara 2.500 kW isi yuku uygula, ne kadar isinir?"),
      "no sign read")

TR_DOT = "Duvara 2.500 kW ısı yükü uygulanıyor; duvar 2 saatte ne kadar ısınır?"
EN_DOT = "The wall carries a 2.500 kW heat load; how hot does it get in 2 hours?"
for label, text, value, want_kept in (
        ("a Turkish '2.500 kW' the model read as 2.5e6 W", TR_DOT, 2.5e6, None),
        ("a Turkish '2.500 kW' the model read as 2500 W", TR_DOT, 2500.0, None),
        ("an English '2.500 kW' the model read as 2500 W", EN_DOT, 2500.0, 2500.0)):
    q = {"title": "t", "study_type": "transient", "rigor": "design",
         "goals": [{"ask": "how hot", "evidence": text.split(";")[1].strip(),
                    "quantity": "temperature", "where": ["Wall"]}]}
    c = {"loads": [{"load": "heat_load", "where": ["Wall"], "value": value,
                    "note": "2.500 kW"}], "t_end_seconds": 7200,
         "t_end_note": "2 saatte" if text is TR_DOT else "in 2 hours"}
    draft = g4autofill.Planner(Scripted(q, c, lambda _p: {"answers": []}),
                               vessel()).run(text)
    kept = [l.value for l in draft.loads if l.load == "heat_load"]
    if want_kept is None:
        check(f"F2b {label}: nothing applied, named with how to write it",
              not kept and any("2.500 kW" in w and "2500 kW" in w
                               for w in draft.warnings),
              (kept, [w[:120] for w in draft.warnings][:2]))
    else:
        check(f"F2b {label}: read as before", kept == [want_kept], kept)

for claim, got, want in (
        ("'1.234.567 Pa' is refused in English",
         g4autofill.stated_load_value("ambient_pressure", "1.234.567 Pa",
                                      "at 1.234.567 Pa"), None),
        ("'2.718 kW' in English is a decimal",
         g4autofill.stated_load_value("heat_load", "2.718 kW", "a 2.718 kW heater"),
         2718.0),
        ("'0.500 kW' in Turkish is a decimal (leading zero)",
         g4autofill.stated_load_value("heat_load", "0.500 kW",
                                      "duvara 0.500 kW ısı veriliyor"), 500.0),
        ("a setting quoted '2.500 kW' in Turkish is refused",
         g4autofill.stated_param_value(Param("W"), "2.500 kW",
                                       "ısıtıcı 2.500 kW ile çalışıyor"), None),
        ("a limit quoted '1.700 K' in Turkish does not confirm 1700 K",
         g4autofill.limit_number_quoted(g4catalog.criterion("melt_generic"),
                                        "duvar 1.700 K altında kalır mı"), False)):
    ok = (got is want) if isinstance(want, bool) or want is None else (
        got is not None and abs(got - want) <= 1e-9 * abs(want))
    check(f"F2b {claim}", ok, got)


# ===========================================================================
# F7 - durations in Turkish
# ===========================================================================

YEAR, MONTH, DAY = 31557600.0, 2629800.0, 86400.0
for words, want in (("20 yıl", 20 * YEAR), ("Kırk yıl boyunca", 40 * YEAR),
                    ("kırk yıl", 40 * YEAR), ("2 saat", 7200.0),
                    ("bir saat", 3600.0), ("1,5 saat", 5400.0),
                    ("30 saniye", 30.0), ("10 saniye sonra", 10.0),
                    ("10 dakikada", 600.0), ("iki hafta", 14 * DAY),
                    ("3 gün", 3 * DAY), ("6 ay", 6 * MONTH),
                    ("yirmi beş yıl", 25 * YEAR), ("iki yüz saniye", 200.0),
                    ("20 years", 20 * YEAR), ("forty years", 40 * YEAR),
                    ("one hour", 3600.0), ("turn it on day 3", None)):
    got = g4autofill.duration_in_request(words, words)
    check(f"F7 {words!r} reads as {want if want is None else f'{want:g} s'}",
          (got is None) if want is None else (
              got is not None and abs(got - want) <= 1e-6 * want), got)

for written, want in (("2 saat", 7200.0), ("10 dakika", 600.0)):
    got = g4autofill.duration_seconds(written)
    check(f"F7 a model's own {written!r} reads as {want:g} s", got == want, got)

tr_c = {"loads": [], "t_end_seconds": 631152000, "t_end_note": "20 yıl"}
tr_q = {"title": "t", "study_type": "transient", "rigor": "design",
        "goals": [{"ask": "Duvar ne kadar ısınır",
                   "evidence": "Duvar 20 yıl boyunca ne kadar ısınır",
                   "quantity": "temperature", "where": ["Wall"]}]}
draft = g4autofill.Planner(Scripted(tr_q, tr_c, lambda _p: {"answers": []}),
                           vessel()).run("Duvar 20 yıl boyunca ne kadar ısınır?")
check("F7 a model's right answer for '20 yıl' stands",
      abs(draft.clock.get("t_end", 0) - 20 * YEAR) < 1.0
      and draft.clock_stated, (draft.clock, draft.clock_stated))


# ===========================================================================
# F5 - the answer's shape is checked, field by field
# ===========================================================================

import json as _json

import g4llm


class Wire(g4llm.Client):
    """A client whose server says what it is told to, recording each ask."""

    def __init__(self, answers):
        super().__init__(g4llm.Settings(provider="ollama",
                                        base_url="http://127.0.0.1:1",
                                        model="stand-in"))
        self.answers, self.asked = list(answers), []

    def chat(self, messages, schema=None, temperature=None, cancel=None):
        self.asked.append(messages)
        return _json.dumps(self.answers.pop(0))


SHAPE = {"type": "object", "properties": {
    "goals": {"type": "array", "items": {"type": "object"}}}}
wire = Wire([{"goals": "wrong type"}, {"goals": [{"quantity": "temperature"}]}])
got = wire.chat_json([{"role": "user", "content": "x"}], schema=SHAPE)
check("F5 a wrong shape is asked again, with the field named",
      len(wire.asked) == 2 and "goals" in wire.asked[1][-1]["content"]
      and "list" in wire.asked[1][-1]["content"], [m[-1] for m in wire.asked])
check("F5 ...and the second answer is the one used",
      got == {"goals": [{"quantity": "temperature"}]}, got)

wire = Wire([{"goals": "wrong type"}])
got = wire.chat_json([{"role": "user", "content": "x"}], schema=SHAPE,
                     retries=0)
checker = getattr(g4llm, "check_schema", None)
clean, problems = checker(got, SHAPE) if checker else (got, [])
check("F5 g4llm.check_schema drops what does not fit and names it",
      checker is not None and "goals" not in clean
      and any("goals" in p and "list" in p for p in problems),
      (clean, problems))

for label, question in (
        ("goals sent as an object",
         {"title": "t", "study_type": "transient", "rigor": "design",
          "goals": {"ask": "how hot", "quantity": "temperature",
                    "where": ["Wall"]}}),
        ("a title sent as a list",
         {"title": ["not", "a", "string"], "study_type": "transient",
          "rigor": "design",
          "goals": [{"ask": "how hot does the wall get",
                     "evidence": "how hot does the wall get",
                     "quantity": "temperature", "where": ["Wall"]}]})):
    try:
        draft = g4autofill.Planner(
            Scripted(question, {"loads": [], "t_end_seconds": 7200,
                                "t_end_note": "over 2 hours"},
                     lambda _p: {"answers": []}),
            vessel()).run("how hot does the wall get over 2 hours")
        error = None
    except Exception as e:
        draft, error = None, f"{type(e).__name__}: {e}"
    check(f"F5 {label} does not stop the planner", error is None, error)
    key = "goals" if "goals" in label else "title"
    check(f"F5 ...and the repair names {key}",
          draft is not None and any(key in r and ("list" in r or "object" in r
                                                  or "text" in r)
                                    for r in draft.repairs),
          draft and draft.repairs)
check("F5 a title that was a list is not turned into its printed form",
      draft is not None and "[" not in draft.title, draft and draft.title)

draft = read_goals([{"ask": "how hot", "evidence": "how hot",
                     "quantity": "temperature", "where": "Wall"}], "how hot")
check("F5 a body given as text where a list was asked is read as that body",
      [g.where for g in draft.goals] == [["Wall"]],
      [g.where for g in draft.goals])


# ===========================================================================
# F9 - a status is read as what it is
# ===========================================================================

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def twice(attempt, what, said=str):
    """attempt(), asked once more if a stand-in server reset its connection -
    raised, or in the words said(what attempt() returned). The retry is
    counted in RETRIED; a second reset is left as it came, and named."""
    reset_twice[0] = False
    for last in (False, True):
        try:
            got, raised = attempt(), False
            words = said(got)
        except (g4llm.LLMError, OSError) as e:
            got, raised, words = e, True, f"{type(e).__name__}: {e}"
        if not harness_reset(words):
            break
        if last:
            reset_twice[0] = True
            if raised:
                raise g4llm.LLMError(f"{got} ({HARNESS})") from None
            break
        RETRIED.append((what, words))
    if raised:
        raise got
    return got


class Status(BaseHTTPRequestHandler):
    code, seen = 400, []

    def log_message(self, *_a):
        pass

    def do_POST(self):
        Status.seen.append(self.path)
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(Status.code)
        self.end_headers()
        self.wfile.write(b'{"error": "scripted"}')


server = HTTPServer(("127.0.0.1", 0), Status)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_address[1]}"


def asks(code, cancel=None, fresh=None):
    def ask():
        Status.code, Status.seen = code, []
        if fresh:
            fresh()
        client = g4llm.Client(g4llm.Settings(provider="ollama", base_url=BASE,
                                             model="stand-in", timeout=5.0))
        try:
            client.chat_json([{"role": "user", "content": "x"}],
                             schema={"type": "object"}, cancel=cancel)
            outcome = "answered"
        except g4llm.Cancelled:
            outcome = "cancelled"
        except g4llm.LLMError as e:
            outcome = f"error {getattr(e, 'status', None)}: {e}"
        return len(Status.seen), outcome

    return twice(ask, f"F9 a {code}", said=lambda got: got[1])


for code in (401, 403, 404, 429):
    sent, outcome = asks(code)
    check(f"F9 a {code} is sent once, not down the format ladder",
          sent == 1, (sent, outcome))
check("F9 ...and the error carries its status",
      asks(404)[1].startswith("error 404"), asks(404)[1])
sent, outcome = asks(400)
check("F9 a 400 still steps down the ladder (3 shapes)", sent == 3,
      (sent, outcome))
flag = {"calls": 0}


def stop_after_first():
    flag["calls"] += 1
    return flag["calls"] > 1


sent, outcome = asks(400, cancel=stop_after_first,
                     fresh=lambda: flag.update(calls=0))
check("F9 Stop is looked at between the ladder's steps",
      sent == 1 and outcome == "cancelled", (sent, outcome))
server.shutdown()


class FailingSettings(g4autofill.Planner):
    """The settings pass's copy of the study cannot be made."""

    calls = 0

    def _scratch(self):
        FailingSettings.calls += 1
        if FailingSettings.calls == 2:
            raise RuntimeError("scripted failure in the settings pass")
        return super()._scratch()


draft = FailingSettings(Scripted(moves_q, moves_c, lambda _p: {"answers": []}),
                        vessel()).run(MOVES)
stages = getattr(draft, "stages", {})
check("F9 each pass records how it ended",
      {"question", "conditions", "methods", "settings", "audit"}
      <= set(stages), stages)
check("F9 a settings pass that failed says so",
      str(stages.get("settings", "")).startswith("failed")
      and any("settings" in n.lower() and "scripted failure" in n
              for n in draft.notes + draft.warnings),
      (stages, draft.notes))


# ===========================================================================
# F8 - Stop, and finding a server, do not wait for the network
# ===========================================================================

import socket
import time


class Slow(BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        time.sleep(1.5)
        body = _json.dumps({"message": {"content": "{}"}}).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass


slow = HTTPServer(("127.0.0.1", 0), Slow)
threading.Thread(target=slow.serve_forever, daemon=True).start()
client = g4llm.Client(g4llm.Settings(
    provider="ollama", base_url=f"http://127.0.0.1:{slow.server_address[1]}",
    model="stand-in", timeout=10.0))


def stop_slow():
    asked_at = time.perf_counter()
    stop = lambda: time.perf_counter() - asked_at > 0.15
    try:
        client.chat([{"role": "user", "content": "x"}], cancel=stop)
        outcome = "answered"
    except g4llm.Cancelled as e:
        outcome = f"cancelled: {e}"
    return outcome, time.perf_counter() - asked_at


outcome, took = twice(stop_slow, "F8 Stop during an answer",
                      said=lambda got: got[0])
check("F8 Stop during an answer is answered within half a second",
      outcome.startswith("cancelled") and took < 0.6, (outcome, round(took, 2)))
time.sleep(1.6)
slow.shutdown()


def closed_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


ports = [closed_port() for _ in range(6)]
saved = g4llm.KNOWN_SERVERS          # the real ports are never asked here
g4llm.KNOWN_SERVERS = []
t0 = time.perf_counter()
g4llm.discover(timeout=1.5, extra=[("openai", f"http://127.0.0.1:{ports[0]}/v1",
                                    "one")])
one = time.perf_counter() - t0
t0 = time.perf_counter()
g4llm.discover(timeout=1.5, extra=[("openai", f"http://127.0.0.1:{p}/v1", "x")
                                   for p in ports])
six = time.perf_counter() - t0
g4llm.KNOWN_SERVERS = saved
check("F8 six silent ports are asked at once, not one after another",
      six < 2 * one + 0.5, (round(one, 2), round(six, 2)))


class Label:
    def __init__(self):
        self.text = ""

    def configure(self, **kw):
        self.text = kw.get("text", self.text)


class Var:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeWindow:
    """What AutofillDialog's model bar touches, without a display."""

    def __init__(self):
        self.model_status, self.model_box = Label(), Label()
        self.provider_var, self.url_var = Var("ollama"), Var("http://127.0.0.1:1")
        self.model_var = Var("")
        self.settings = g4llm.Settings()
        self.pending = []

    def after(self, _ms, func, *args):
        self.pending.append((func, args))

    def update_idletasks(self):
        pass

    def winfo_exists(self):
        return True

    def _save(self):
        pass

    def pump(self, seconds):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end and self.pending:
            func, args = self.pending.pop(0)
            func(*args)
            time.sleep(0.02)


import g4llmui

for name in ("_discover", "_found", "_test", "_refresh_models",
             "_read_settings", "_in_background", "_net_done"):
    if hasattr(g4llmui.AutofillDialog, name):
        setattr(FakeWindow, name, getattr(g4llmui.AutofillDialog, name))

real_discover = g4llm.discover


def slow_discover(*_a, **_k):
    time.sleep(1.0)
    return [g4llm.Found("ollama", "http://127.0.0.1:11434", "Ollama",
                        ["qwen2.5:7b-instruct"])]


g4llm.discover = slow_discover
window = FakeWindow()
t0 = time.perf_counter()
try:
    window._discover()
    returned = time.perf_counter() - t0
    window.pump(3.0)
    shown = window.model_status.text
except Exception as e:
    returned, shown = None, f"{type(e).__name__}: {e}"
g4llm.discover = real_discover
check("F8 the window's 'Find one' returns at once, the search off its thread",
      returned is not None and returned < 0.3, returned)
check("F8 ...and what was found is shown when it comes",
      "Ollama" in shown, shown)


# ===========================================================================
# F10 - a load with a time is put on a profile, or named
# ===========================================================================

def timed(text, loads, t_end, note, methods=None):
    question = {"title": "t", "study_type": "transient", "rigor": "design",
                "goals": [{"ask": "how hot", "evidence": "How hot",
                           "quantity": "temperature", "where": ["Wall"]}]}
    conditions = {"loads": loads, "t_end_seconds": t_end, "t_end_note": note}
    spec = vessel()
    draft = g4autofill.Planner(
        Scripted(question, conditions, methods or (lambda _p: {"answers": []})),
        spec).run(text)
    study = g4study.Study()
    g4autofill.apply(draft, study, spec=spec)
    study.resolve(g4catalog.SystemView(spec))
    profile = next((d for d in study.domains
                    if (d.capability, d.method) == ("heat_load", "profile")
                    and "Wall" in d.where), None)
    return draft, study, profile


def params_of(domain, *names):
    return None if domain is None else tuple(domain.params.get(n) for n in names)


E05 = ("Heat the wall with 5 kW for 60 seconds; the heater trips off after 20 "
       "seconds. How hot does the wall get?")
draft, study, profile = timed(E05, [{"load": "heat_load", "where": ["Wall"],
                                     "value": 5000, "note": "5 kW"}],
                              60, "for 60 seconds")
check("F10 'trips off after 20 seconds' puts 5 kW on a profile that stops at "
      "20 s",
      profile is not None and abs(profile.params.get("value", 0) - 5000) < 1e-6
      and (profile.params.get("stop") == 20.0
           or (profile.params.get("shape") == "pulse"
               and profile.params.get("width") == 20.0)),
      params_of(profile, "shape", "value", "start", "width", "stop"))
check("F10 ...and not also as a constant load for the whole run",
      not any(l.load == "heat_load" for l in study.loads),
      [(l.load, l.value) for l in study.loads])

T05 = ("Duvarı 60 saniye boyunca 5 kW ile ısıt; ısıtıcı 20 saniye sonra "
       "devreden çıkıyor. Duvar ne kadar ısınır?")
draft, study, profile = timed(T05, [{"load": "heat_load", "where": ["Wall"],
                                     "value": 5000, "note": "5 kW"}],
                              60, "60 saniye")
check("F10 the same in Turkish",
      profile is not None and (profile.params.get("stop") == 20.0
                               or profile.params.get("width") == 20.0),
      params_of(profile, "shape", "value", "start", "width", "stop"))

E13 = ("A 500 mW heater on the wall switches on after 5 minutes and stays on. "
       "Follow the wall temperature for one hour.")
draft, study, profile = timed(E13, [{"load": "heat_load", "where": ["Wall"],
                                     "value": 0.5, "note": "500 mW"}],
                              3600, "for one hour")
check("F10 'switches on after 5 minutes' puts 0.5 W on a step from 300 s",
      profile is not None and profile.params.get("shape") == "step"
      and abs(profile.params.get("value", 0) - 0.5) < 1e-9
      and profile.params.get("start") == 300.0,
      params_of(profile, "shape", "value", "start", "stop"))

for text, note in (("Heat the wall with 5 kW; the heater trips off after 1.5 "
                    "seconds. How hot does the wall get in 10 seconds?", "5 kW"),
                   ("Duvarı 5 kW ile ısıt; ısıtıcı 1,5 saniye sonra devreden "
                    "çıkıyor. Duvar 10 saniyede ne kadar ısınır?", "5 kW")):
    draft, study, profile = timed(text, [{"load": "heat_load",
                                          "where": ["Wall"], "value": 5000,
                                          "note": note}], 10, "10 seconds")
    check(f"F10 a time with a decimal separator ({'en' if 'trips' in text else 'tr'}) "
          "is read whole: 1.5 s",
          profile is not None and profile.params.get("stop") == 1.5,
          params_of(profile, "shape", "value", "stop"))

ON_OFF = ("A 5 kW heater on the wall switches on at 10 seconds and off at 30 "
          "seconds. How hot does the wall get in a minute?")
draft, study, profile = timed(ON_OFF, [{"load": "heat_load", "where": ["Wall"],
                                        "value": 5000, "note": "5 kW"}],
                              60, "in a minute")
check("F10 'on at 10 s and off at 30 s' is a pulse from 10 s, 20 s wide",
      profile is not None and profile.params.get("shape") == "pulse"
      and profile.params.get("start") == 10.0
      and profile.params.get("width") == 20.0,
      params_of(profile, "shape", "value", "start", "width", "stop"))

OFF_ON = ("A 5 kW heater on the wall goes off at 10 seconds and comes back on "
          "at 30 seconds. How hot does the wall get in a minute?")
draft, study, profile = timed(OFF_ON, [{"load": "heat_load", "where": ["Wall"],
                                        "value": 5000, "note": "5 kW"}],
                              60, "in a minute")
# (with no heat load stated the resolver adopts the profile method itself, at
# its catalogue defaults - so "not placed" means no profile carries the 5 kW)
check("F10 two times it cannot place are named as not placed",
      (profile is None or profile.params.get("value") != 5000)
      and any("Not placed" in w and "5 kW" in w and "on at 30 s" in w
              for w in draft.warnings),
      (params_of(profile, "shape", "value"), draft.warnings[:1]))
check("F10 ...and the load is not kept on as a constant",
      not any(l.load == "heat_load" for l in study.loads),
      [(l.load, l.value) for l in study.loads])

PLAIN = "A 5 kW heater warms the wall. How hot does the wall get over 2 hours?"
draft, study, profile = timed(PLAIN, [{"load": "heat_load", "where": ["Wall"],
                                       "value": 5000, "note": "5 kW"}],
                              7200, "over 2 hours")
check("F10 a load with no time stated stays a constant load",
      profile is None and any(l.load == "heat_load" and l.value == 5000.0
                              for l in study.loads),
      [(l.load, l.value) for l in study.loads])

AMPS = ("The wall carries 50 A of current; the current trips off after 10 "
        "seconds. How hot does the wall get in a minute?")
draft, study, profile = timed(AMPS, [{"load": "current", "where": ["Wall"],
                                      "value": 50, "note": "50 A"}],
                              60, "in a minute")
check("F10 a timed load with no profile method is named as not placed",
      any("Not placed" in w and "current" in w.lower() and "10 s" in w
          for w in draft.warnings), draft.warnings)
check("F10 ...and is not left on as a constant for the whole run",
      not any(l.load == "current" for l in study.loads),
      [(l.load, l.value) for l in study.loads])


# ===========================================================================
# S7 - stage 7's reductions, from a paragraph
# ===========================================================================

import g4reduce

forms = getattr(g4autofill, "REDUCE_OPERATORS", None)
check("S7 the reductions offered are g4reduce's own, less the probe",
      forms is not None
      and tuple(forms) == tuple(o for o in g4reduce.OPERATORS if o != "probe"),
      forms)


def reduced(example, where, quantity, reduce_, text, against=""):
    shipped_study = g4study.Study.load(os.path.join(EXAMPLES, example))
    spec = shipped_study.spec()
    names = [r.name for r in spec.region_list()]
    draft = g4autofill.Draft()
    entry = {"ask": text, "evidence": text, "quantity": quantity,
             "where": where, "reduce": reduce_}
    if against:
        entry["against"] = against
    g4autofill.Planner(None, spec)._read_goals([entry], draft, names, text)
    goal = draft.goals[0] if draft.goals else None
    return draft, goal


for example, where, reduce_, text, want in (
        ("bracket_study.json", ["Bracket"], "max(hot)",
         "What is the hottest temperature on the hot face?", "max(hot)"),
        ("bracket_study.json", ["Bracket"], "max(nowhere)",
         "What is the hottest temperature on the hot face?", ""),
        ("bracket_study.json", ["Bracket"], "max(cold)",
         "What is the hottest temperature on the hot face?", ""),
        ("wall_placed_study.json", ["Upper"], "fraction_above(350 K)",
         "What share of the upper layer is above 350 K?",
         "fraction_above(350 K)"),
        ("wall_placed_study.json", ["Upper"], "fraction_above(400 K)",
         "What share of the upper layer is above 350 K?", ""),
        ("wall_placed_study.json", ["Upper"], "fraction_above(77 C)",
         "What share of the upper layer is above 77 C?", ""),
        ("bracket_study.json", ["Bracket"], "volume_mean",
         "What is the mean temperature through the bracket?", "volume_mean"),
        ("bracket_study.json", ["Bracket"], "the biggest",
         "What is the hottest temperature in the bracket?", "")):
    draft, goal = reduced(example, where, "temperature", reduce_, text)
    said = repr(want) if want else "no reduction, said"
    check(f"S7 {reduce_!r} from {text!r} gives {said}",
          goal is not None and goal.reduce == want
          and (want or any(reduce_.split("(")[0] in w or "rule" in w
                           for w in draft.warnings)),
          (goal and goal.reduce, draft.warnings[-2:]))

shipped_study = g4study.Study.load(os.path.join(EXAMPLES,
                                                "slab_too_hot_study.json"))
spec = shipped_study.spec()
for against, want in (("melt_generic", "fraction_above"), ("", "")):
    draft = g4autofill.Draft()
    entry = {"ask": "how much is above", "quantity": "temperature",
             "evidence": "How much of the slab is above its melting point",
             "where": ["Slab"], "reduce": "fraction_above"}
    if against:
        entry["against"] = against
    g4autofill.Planner(None, spec)._read_goals(
        [entry], draft, ["Slab"],
        "How much of the slab is above its melting point?")
    goal = draft.goals[0] if draft.goals else None
    check(f"S7 a bare share {'with a maximum criterion keeps it' if against else 'with no criterion is dropped'}",
          goal is not None and goal.reduce == want, goal and goal.reduce)

listing = g4autofill.body_list(shipped("bracket_study.json")[1])
check("S7 the body list shows a part's faces",
      "hot" in listing and "cold" in listing and "face" in listing, listing)

wall_q = {"title": "t", "study_type": "transient", "rigor": "design",
          "goals": [{"ask": "What share of the upper layer is above 350 K",
                     "evidence": "What share of the upper layer is above 350 K",
                     "quantity": "temperature", "where": ["Upper"],
                     "reduce": "fraction_above(350 K)"}]}
study, spec = shipped("wall_placed_study.json")
model = Scripted(wall_q, {"loads": [], "t_end_seconds": 3600, "t_end_note": ""},
                 lambda _p: {"answers": []})
draft = g4autofill.Planner(model, spec, study=copy.deepcopy(study)).run(
    "What share of the upper layer is above 350 K?")
question_prompt = next((p for p in model.prompts
                        if p.startswith("Work out what this request")), "")
check("S7 the question pass asks for a reduction, in g4reduce's words",
      "reduce" in question_prompt and "fraction_above" in question_prompt
      and "faces" in question_prompt, question_prompt[:200])
g4autofill.apply(draft, study, spec=spec)
check("S7 a share asked of a shipped study is added beside its goals",
      [g.reduce for g in draft.goals] == ["fraction_above(350 K)"]
      and len(study.goals) == 3,
      ([g.reduce for g in draft.goals], [g.reduce for g in study.goals]))


# ===========================================================================
# The three unit tables agree where they overlap (Gate, on 5578b87)
# ===========================================================================

spelled = {}
for name, aliases in g4autofill.LOAD_UNITS.items():
    base = next(a for a, f in aliases if f == 1.0)
    for alias, factor in aliases:
        spelled.setdefault(alias, set()).add(("load", base, round(factor, 15)))
for group, aliases in g4autofill.PARAM_UNIT_GROUPS.items():
    for alias, factor in aliases:
        spelled.setdefault(alias, set()).add(("param", group, round(factor, 15)))
for unit, aliases in g4autofill.LIMIT_UNITS.items():
    for alias, factor in aliases:
        spelled.setdefault(alias, set()).add(("limit", unit, round(factor, 15)))
shared = {alias: kinds for alias, kinds in spelled.items()
          if len({k for k, _b, _f in kinds}) > 1}
check("the load, setting and limit unit tables spell a shared unit with one "
      "factor",
      len(shared) >= 15 and all(len({(b, f) for _k, b, f in kinds}) == 1
                                for kinds in shared.values()),
      {a: k for a, k in shared.items() if len({(b, f) for _x, b, f in k}) > 1})
units = {c.unit for c in g4catalog.CRITERIA if c.unit}
check("every unit a catalogue criterion has is one LIMIT_UNITS reads",
      units <= set(g4autofill.LIMIT_UNITS), units - set(g4autofill.LIMIT_UNITS))


# ===========================================================================
# N4 - on a study that has work, a draft's required list is that of the study
#      Apply will make
# ===========================================================================
# After-run 4690fe7: false_complete 0.088 (P05, P06, P07, TP5). The audit
# resolved its copy only when it had no domains and no open questions - true
# of a blank study, never of one that has work - so a goal the draft adds was
# never resolved there, and the blocking question it raises never reached
# Draft.required. The P06 answers below are the real model's (head/P06_1).

def required_after_apply(name, question, conditions, request):
    study, spec = shipped(name)
    draft = g4autofill.Planner(
        Scripted(question, conditions, lambda _p: {"answers": []}), spec,
        study=copy.deepcopy(study)).run(request)
    applied, applied_spec = copy.deepcopy(study), copy.deepcopy(spec)
    g4autofill.apply(draft, applied, spec=applied_spec)
    applied.resolve(g4catalog.SystemView(applied_spec))
    blocking = [o.question for o in applied.open
                if o.blocking and not o.answered()]
    return draft, blocking


P06_TEXT = ("For how long is the open face x+ of the slab above its melting "
            "point, and where on that face is it hottest?")
p06_q = {"title": "Slab overheating duration and hotspot location",
         "study_type": "transient", "rigor": "sizing",
         "goals": [{"ask": "For how long is the open face x+ of the slab "
                           "above its melting point",
                    "evidence": "For how long is the open face x+ of the slab "
                                "above its melting point",
                    "quantity": "temperature", "where": ["Slab"],
                    "against": "melt_generic"},
                   {"ask": "Where on that face is it hottest",
                    "evidence": "where on that face is it hottest",
                    "quantity": "temperature_max", "where": ["Slab"]}]}
p06_c = {"loads": [], "t_end_seconds": 3600.0, "t_end_note": "over how long"}
draft, blocking = required_after_apply("slab_too_hot_study.json", p06_q, p06_c,
                                       P06_TEXT)
check("N4 a goal added to a study with work: every blocking question Apply "
      "leaves open is in Draft.required",
      blocking and len(draft.required) == len(blocking),
      (blocking, draft.required))
check("N4 ...and the draft says so in its warnings",
      any("required answer" in w for w in draft.warnings), draft.warnings)

same_q = {"title": "t", "study_type": "transient", "rigor": "design",
          "goals": [{"ask": "the hottest place on the open face, x+",
                     "evidence": "hottest place on the open face",
                     "quantity": "temperature", "where": ["Slab"],
                     "reduce": "max(x+)", "against": "melt_generic"}]}
draft, blocking = required_after_apply(
    "slab_too_hot_study.json", same_q, p06_c,
    "How hot does the hottest place on the open face get?")
check("N4 a draft that only restates the study's own goal leaves nothing "
      "required, and reports nothing", blocking == [] and draft.required == [],
      (blocking, draft.required))


# ===========================================================================
# N5 - a quote that holds two numbers in a setting's unit confirms neither
# ===========================================================================
# After-run 4690fe7, P02 (all 3 runs, and the baseline's): the model set
# left 300 K / right 310 K, quoting for both the one sentence that holds
# "310 K" and "300 K"; the number check took the quote's first number in K
# for each, so both faces became 310 K. Which face is "left" no words say.
# The answer below is the real model's (head/P02_1, settings pass).

P02_TEXT = ("The bracket's hot face is held at 310 K and its cold face at "
            "300 K. What is the hottest temperature on the hot face, and the "
            "mean temperature through the bracket?")
P02_QUOTE = "The bracket's hot face is held at 310 K and its cold face at 300 K."


def settings_read(entry, text):
    draft = g4autofill.Draft()
    planner = g4autofill.Planner(Scripted(moves_q, moves_c, None), vessel())
    planner._read_method_params(entry, entry["choice"], text, draft)
    return draft


draft = settings_read({"choice": "heat/stack_1d",
                       "params": {"left_temperature": "300.0",
                                  "right_temperature": "310.0"},
                       "param_evidence": {"left_temperature": P02_QUOTE,
                                          "right_temperature": P02_QUOTE}},
                      P02_TEXT)
set_ = draft.method_params.get("heat/stack_1d", {})
check("N5 a quote holding 310 K and 300 K confirms neither face's temperature",
      "left_temperature" not in set_ and "right_temperature" not in set_,
      set_)
check("N5 ...each is named as not applied, with both numbers",
      sum("Not applied" in w and "310" in w and "300" in w
          for w in draft.warnings) == 2, draft.warnings)

draft = settings_read({"choice": "heat/stack_1d",
                       "params": {"left_temperature": "310"},
                       "param_evidence": {"left_temperature":
                                          "The left face is held at 310 K."}},
                      "The left face is held at 310 K. How hot is the middle?")
check("N5 a quote with one number in the unit still confirms it",
      draft.method_params.get("heat/stack_1d", {}).get("left_temperature")
      == 310.0, (draft.method_params, draft.warnings))
draft = settings_read({"choice": "heat/stack_1d",
                       "params": {"left_temperature": "310"},
                       "param_evidence": {"left_temperature":
                                          "the left face at 310 K, and the "
                                          "right face at 310 K too"}},
                      "Hold the left face at 310 K, and the right face at "
                      "310 K too. How hot is the middle?")
check("N5 the same number written twice is one number, and confirms",
      draft.method_params.get("heat/stack_1d", {}).get("left_temperature")
      == 310.0, (draft.method_params, draft.warnings))


# ===========================================================================
# STREAM - Stop frees the server: the answer travels as a stream
# ===========================================================================
# Measured on Ollama (stop_probe.log): a plain request dropped by Stop kept
# the server generating ~90 s, so the next ask waited behind an answer nobody
# would read; a streamed one, its connection closed, ended in 0.2 s. The
# stand-in below generates as a local server does - it learns the client has
# gone only when a write fails - so a plain answer is generated to its end.

import http.server


class Generator(BaseHTTPRequestHandler):
    """Answers `answers` (one per request, the last one repeated) in `pieces`
    pieces, one every `step` seconds: streamed when asked to (NDJSON on
    /api/chat, server events on /v1/chat/completions), whole when not.
    `fault` spoils a stream - "no_final" (every piece, no last chunk),
    "malformed" (a chunk that is not JSON), "cut" (the connection lost
    mid-answer), "error" (the server's own error chunk), "endless" (pieces
    until the client goes). `refuse_schema` answers a schema with 400."""

    protocol_version = "HTTP/1.1"
    answers, pieces, step, fault, refuse_schema = ['{"ok": true}'], 8, 0.0, None, False
    asked = []          # (path, streamed, shape asked)
    ended = None        # when it stopped generating
    dropped = False     # a write failed: the client had gone

    def log_message(self, *_a):
        pass

    def _whole(self, code, obj):
        body = _json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        cls = Generator
        payload = _json.loads(
            self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        openai = self.path.endswith("/chat/completions")
        shape = payload.get("response_format" if openai else "format")
        streamed = bool(payload.get("stream"))
        cls.asked.append((self.path, streamed, shape))
        if cls.refuse_schema and isinstance(shape, dict) and (
                not openai or shape.get("type") == "json_schema"):
            self._whole(400, {"error": "format: unsupported value"})
            return
        answer = cls.answers.pop(0) if len(cls.answers) > 1 else cls.answers[0]
        count = max(1, cls.pieces)
        cut = [answer[i * len(answer) // count:(i + 1) * len(answer) // count]
               for i in range(count)]
        try:
            if not streamed:
                for _piece in cut:          # generating; the client's leaving is not seen
                    time.sleep(cls.step)
                cls.ended = time.perf_counter()
                self._whole(200, {"choices": [{"message": {
                    "role": "assistant", "content": answer},
                    "finish_reason": "stop"}]} if openai else {"message": {
                        "role": "assistant", "content": answer}, "done": True})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream" if openai
                             else "application/x-ndjson")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()

            def send(obj):
                data = obj if isinstance(obj, bytes) else _json.dumps(obj).encode()
                data = (b"data: " + data + b"\n\n") if openai else (data + b"\n")
                self.wfile.write(b"%x\r\n" % len(data) + data + b"\r\n")
                self.wfile.flush()

            def piece(text, last=False):
                if openai:
                    return {"choices": [{"delta": {"content": text},
                                         "finish_reason": "stop" if last else None}]}
                chunk = {"message": {"role": "assistant", "content": text},
                         "done": last}
                if last:
                    chunk["done_reason"] = "stop"
                return chunk

            index = 0
            while cls.fault == "endless" or index < len(cut):
                time.sleep(cls.step)
                if cls.fault == "endless":
                    send(piece("x"))
                    continue
                if index == len(cut) // 2:
                    if cls.fault == "malformed":
                        send(b'{"message": {"content": "tr')
                    elif cls.fault == "cut":
                        self.wfile.flush()
                        self.connection.shutdown(socket.SHUT_RDWR)
                        self.close_connection = True
                        return
                    elif cls.fault == "error":
                        send({"error": "the model ran out of memory"})
                        self.wfile.write(b"0\r\n\r\n")
                        return
                send(piece(cut[index]))
                index += 1
            if cls.fault != "no_final":
                send(piece("", last=True))
                if openai:
                    send(b"[DONE]")
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except OSError:
            cls.dropped = True
        finally:
            if cls.ended is None:
                cls.ended = time.perf_counter()


gen = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Generator)
gen.daemon_threads = True
threading.Thread(target=gen.serve_forever, daemon=True).start()
GEN = f"http://127.0.0.1:{gen.server_address[1]}"
SAY = [{"role": "user", "content": "x"}]
LONG = '{"note": "' + "a" * 300 + '"}'


def generator(answers=('{"ok": true}',), pieces=8, step=0.0, fault=None,
              refuse_schema=False):
    Generator.answers, Generator.pieces = list(answers), pieces
    Generator.step, Generator.fault = step, fault
    Generator.refuse_schema = refuse_schema
    Generator.asked, Generator.ended, Generator.dropped = [], None, False
    reset_twice[0] = False


def gen_client(provider="ollama", timeout=10.0):
    return g4llm.Client(g4llm.Settings(
        provider=provider, base_url=GEN + ("/v1" if provider == "openai" else ""),
        model="stand-in", timeout=timeout))


def went_on_after(moment, limit=5.0):
    """How long the stand-in went on generating after `moment`."""
    deadline = time.perf_counter() + limit
    while Generator.ended is None and time.perf_counter() < deadline:
        time.sleep(0.02)
    return (Generator.ended or time.perf_counter()) - moment


def outcome_of(call):
    try:
        return f"answered: {call()!r}"
    except g4llm.Cancelled as e:
        return f"cancelled: {e}"
    except g4llm.LLMError as e:
        return f"refused: {e}"


# -- Stop ends the generating (the failing-first check) ---------------------
for provider in ("ollama", "openai"):
    def stop_stream():
        generator(answers=[LONG], pieces=60, step=0.05)
        asked_at = time.perf_counter()
        said = outcome_of(lambda: gen_client(provider).chat(
            SAY, cancel=lambda: time.perf_counter() - asked_at > 0.3))
        stopped = time.perf_counter()
        return said, asked_at, stopped, went_on_after(stopped)

    said, asked_at, stopped, went_on = twice(
        stop_stream, f"STREAM {provider}: Stop", said=lambda got: got[0])
    check(f"STREAM {provider}: after Stop the server stops generating within "
          f"half a second, not at the end of its answer",
          said.startswith("cancelled") and went_on < 0.5,
          (said[:80], round(went_on, 2), Generator.asked))
    check(f"STREAM {provider}: ...and Stop is still answered within half a "
          f"second", stopped - asked_at < 0.8, round(stopped - asked_at, 2))

# -- the chunks put together are the plain answer -----------------------------
TEXT = ('{"note": "Çekirdek sıcaklığı – 600 K\\n\\"alıntı\\" ✓ \\\\ son", '
        '"n": [1, 2.5], "empty": ""}')
for provider in ("ollama", "openai"):
    for pieces in (1, 7, len(TEXT) + 5):
        def chunks():
            generator(answers=[TEXT], pieces=pieces)
            url = GEN + ("/v1/chat/completions" if provider == "openai"
                         else "/api/chat")
            whole = g4llm._request(url, {"model": "stand-in", "messages": SAY,
                                         "stream": False}, timeout=10)
            plain = (whole["choices"][0]["message"]["content"]
                     if provider == "openai" else whole["message"]["content"])
            return plain, gen_client(provider).chat(SAY)

        plain, streamed = twice(chunks, f"STREAM {provider}: {pieces} chunk(s)")
        check(f"STREAM {provider}: {pieces} chunk(s) put together are exactly "
              f"the text the plain request returned",
              streamed == plain == TEXT and Generator.asked[-1][1] is True,
              (streamed, plain, Generator.asked[-1][:2]))

# -- a stream that does not end as a stream ends is refused, by name ----------
FAULTS = (("no_final", "ends without its last chunk", "last chunk"),
          ("malformed", "has a chunk that is not JSON", "not JSON"),
          ("cut", "loses its connection mid-answer", "lost mid-answer"),
          ("error", "carries the server's error", "ran out of memory"))
for provider in ("ollama", "openai"):
    for fault, what, named in FAULTS:
        def faulty():
            generator(answers=['{"answers": []}'], pieces=6, fault=fault)
            return outcome_of(lambda: gen_client(provider).chat(SAY))

        # the cut is the stream's own fault: a reset there is the scripted
        # one, never asked again
        said = (faulty() if fault == "cut"
                else twice(faulty, f"STREAM {provider}: {fault}"))
        check(f"STREAM {provider}: a stream that {what} is refused by name, "
              f"never taken as a whole answer",
              said.startswith("refused") and named in said
              and Generator.asked and Generator.asked[0][1], said[:160])


class HalfScripted(g4llm.Client):
    """The first passes scripted; the method pass asked of the stand-in."""

    def __init__(self, scripted):
        super().__init__(g4llm.Settings(provider="ollama", base_url=GEN,
                                        model="stand-in", timeout=10.0))
        self.scripted = scripted

    def chat_json(self, messages, schema=None, temperature=None, cancel=None,
                  retries=1, log=None):
        if "raised these questions" in messages[-1]["content"]:
            return super().chat_json(messages, schema=schema, cancel=cancel,
                                     retries=retries, log=log)
        return self.scripted.chat_json(messages, schema=schema, cancel=cancel,
                                       log=log)


stress_c = {"loads": [{"load": "applied_stress", "where": ["Wall"],
                       "value": 5e7, "note": "50 MPa of applied stress"}],
            "t_end_seconds": 3600, "t_end_note": "for an hour"}
for fault, what, named in FAULTS:              # STRESS asks a method question
    def method_pass():
        generator(answers=['{"answers": []}'], pieces=6, fault=fault)
        draft = g4autofill.Planner(
            HalfScripted(Scripted(stress_q, stress_c, None)),
            vessel()).run(STRESS)
        return draft, str(draft.stages.get("methods", ""))

    draft, stage = (method_pass() if fault == "cut"
                    else twice(method_pass, f"STREAM a method pass: {fault}",
                               said=lambda got: got[1]))
    check(f"STREAM a method pass whose stream {what} ends 'failed' in "
          f"Draft.stages, naming it, with no answer taken",
          stage.startswith("failed") and named in stage and not draft.answers
          and any(streamed for _p, streamed, _s in Generator.asked),
          (stage[:160], len(draft.answers), Generator.asked))

# -- F5, F9 and the per-call timeout hold on the streamed path ----------------
def wrong_shape():
    generator(answers=['{"goals": "wrong type"}',
                       '{"goals": [{"quantity": "temperature"}]}'], pieces=5)
    return gen_client().chat_json(SAY, schema=SHAPE)


got = twice(wrong_shape, "STREAM F5 a wrong shape")
check("STREAM F5 a wrong shape that came streamed is asked again once, and "
      "the second answer is the one used",
      got == {"goals": [{"quantity": "temperature"}]}
      and [streamed for _p, streamed, _s in Generator.asked] == [True, True],
      (got, Generator.asked))
for provider in ("ollama", "openai"):
    def ladder():
        generator(refuse_schema=True)
        return outcome_of(lambda: gen_client(provider).chat_json(
            SAY, schema={"type": "object"}))

    said = twice(ladder, f"STREAM F9 {provider}: a refused schema")
    check(f"STREAM F9 {provider}: a refused schema steps down the ladder once "
          f"and the next shape is asked as a stream",
          said == "answered: {'ok': True}" and len(Generator.asked) == 2
          and Generator.asked[1][1] is True, (said, Generator.asked))
def endless():
    generator(fault="endless", step=0.05)
    asked_at = time.perf_counter()
    said = outcome_of(lambda: gen_client(timeout=1.0).chat(SAY))
    took = time.perf_counter() - asked_at
    return said, took, went_on_after(asked_at + took)


said, took, went_on = twice(endless, "STREAM the per-call timeout",
                            said=lambda got: got[0])
check("STREAM the per-call timeout holds on a stream that never ends: refused "
      "at the limit, and the server stops generating",
      said.startswith("refused") and "1 s" in said and 0.9 < took < 1.7
      and went_on < 0.5, (said[:120], round(took, 2), round(went_on, 2)))

# -- what a recording stores is unchanged: the whole answer per exchange ------
import eval_autofill

def record():
    generator(answers=[TEXT], pieces=9)
    tape = eval_autofill.Recording("real")
    recorder = eval_autofill.RecordingClient(gen_client().settings, tape)
    return tape, recorder.chat_json(SAY, schema={"type": "object"})


tape, got = twice(record, "STREAM a recorded exchange")
again = eval_autofill.ReplayClient({"calls": tape.calls},
                                   eval_autofill.Recording("replay"))
check("STREAM a recorded exchange stores the whole answer, and replays",
      len(tape.calls) == 1 and tape.calls[0]["raw"] == TEXT
      and tape.calls[0]["parsed"] == got
      and again.chat_json(SAY, schema={"type": "object"}) == got
      and Generator.asked[-1][1] is True, (tape.calls, Generator.asked))
gen.shutdown()

# -- a stand-in server's reset is the harness's (Gate, 13 October 2026) -------
# Coder's run_all of 13 October: under the eight jobs a stand-in server's
# connection was reset - WinError 10054, said in Turkish - and a check failed
# on it. The request is asked once more and the retry counted; a reset that
# comes again fails the check as before, its detail naming the harness.
import struct


class Reset(BaseHTTPRequestHandler):
    """Resets the first `resets` connections (SO_LINGER 0, so the client
    reads WinError 10054), then answers."""

    resets, seen = 0, 0

    def log_message(self, *_a):
        pass

    def do_POST(self):
        Reset.seen += 1
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if Reset.resets > 0:
            Reset.resets -= 1
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                                       struct.pack("ii", 1, 0))
            self.connection.close()
            self.close_connection = True
            return
        body = _json.dumps({"message": {"role": "assistant",
                                        "content": '{"ok": true}'},
                            "done": True}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


resetting = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Reset)
resetting.daemon_threads = True
threading.Thread(target=resetting.serve_forever, daemon=True).start()
reset_client = g4llm.Client(g4llm.Settings(
    provider="ollama", base_url=f"http://127.0.0.1:{resetting.server_address[1]}",
    model="stand-in", timeout=5.0))


def reset_once_more(resets, raised=False):
    """twice() on a server that resets `resets` connections: what it said,
    the requests seen, the retries counted, and a probe check's detail.
    The probe check and the counted retries are taken back out: they are
    this pin's own, not the harness's."""
    Reset.resets, Reset.seen, before = resets, 0, len(RETRIED)
    if raised:
        try:
            said = f"answered: {twice(lambda: reset_client.chat(SAY), 'probe')!r}"
        except g4llm.LLMError as e:
            said = f"raised: {e}"
    else:
        said = twice(lambda: outcome_of(lambda: reset_client.chat(SAY)), "probe")
    check("probe", False, said)
    detail = CHECKS.pop()[2]
    counted = RETRIED[before:]
    del RETRIED[before:]
    reset_twice[0] = False
    return said, Reset.seen, counted, detail


said, seen, counted, detail = reset_once_more(1)
check("HARNESS a stand-in server's reset (WinError 10054) is asked once more: "
      "the check sees the answer, and the retry is counted with its words",
      said == "answered: '{\"ok\": true}'" and seen == 2 and len(counted) == 1
      and "WinError 10054" in counted[0][1] and detail == said,
      (said, seen, counted))
said, seen, counted, detail = reset_once_more(2)
check("HARNESS ...a reset that comes again is refused as before, asked no "
      "third time, and the failing check's detail names the harness",
      said.startswith("refused") and "WinError 10054" in said and seen == 2
      and len(counted) == 1 and detail == (HARNESS, said),
      (said, seen, counted, detail))
said, seen, counted, detail = reset_once_more(2, raised=True)
check("HARNESS ...and where the request's error is raised, not caught, it is "
      "raised as before with the harness named in its words",
      said.startswith("raised") and "WinError 10054" in said
      and said.endswith(f"({HARNESS})") and seen == 2 and len(counted) == 1,
      (said, seen, counted))
said, seen, counted, detail = reset_once_more(0)
check("HARNESS ...and a request with no reset is asked once, nothing counted",
      said == "answered: '{\"ok\": true}'" and seen == 1 and counted == []
      and detail == said, (said, seen, counted))
resetting.shutdown()


# ===========================================================================
# AFTER THE HELD-OUT (Gate's mends, 2026-10-04). Each failing first on the
# held-out recording that showed it (heldout_5f94278, run 1); the answers
# below are the real model's, by pass. Made after the held-out: the held-out
# table (on 5f94278) is not re-taken.
# ===========================================================================

import eval_autofill as _ev


class Recorded:
    """The real model's recorded answers for one run, by pass."""

    def __init__(self, question, conditions, settings=None):
        self.question, self.conditions = question, conditions
        self.settings = settings or {"methods": []}

    def chat_json(self, messages, schema=None, cancel=None, log=None, **_kw):
        prompt = messages[-1]["content"]
        if "THE CURRENT MODEL" in prompt and "operations" in prompt:
            return {"operations": []}
        if prompt.startswith("Work out what this request is actually asking"):
            return copy.deepcopy(self.question)
        if prompt.startswith("Work out what is being done"):
            return copy.deepcopy(self.conditions)
        if "raised these questions" in prompt:
            return {"answers": []}
        if prompt.startswith("Extract only method settings"):
            return copy.deepcopy(self.settings)
        return {}


def held(text, question, conditions, settings=None):
    spec, target = _ev.build({"id": "held", "system": "vessel2",
                              "target": "empty"})
    return g4autofill.Planner(Recorded(question, conditions, settings),
                              spec, study=target).run(text)


def attention(draft):
    return " | ".join(draft.warnings)


H03_TEXT = ("Duvar 4 kW ile ısıtılıyor; ısıtıcı 90. saniyede kapanıyor. Duvar 3 "
            "dakika sonunda kaç dereceye ulaşır?")
H03_Q = {"title": "Wall temperature rise", "study_type": "transient",
         "rigor": "design",
         "goals": [{"ask": "how hot does the wall get",
                    "evidence": "kaç dereceye ulaşır", "quantity": "temperature",
                    "where": ["Wall"]}]}
H03_C = {"loads": [{"load": "heat_load", "value": 4000,
                    "note": "4 kW ile ısıtılıyor"},
                   {"load": "strain_rate", "value": 0,
                    "note": "90. saniyede kapanıyor"}],
         "t_end_seconds": 180.0, "t_end_note": "3 dakika sonunda"}
H15_TEXT = ("Duvara 3 kW veriliyor, 40 saniye geçince güç kesiliyor. İki dakika "
            "sonunda duvar sıcaklığı nedir?")
H15_Q = {"title": "Wall temperature after power interruption",
         "study_type": "transient", "rigor": "sizing",
         "goals": [{"ask": "What is the wall temperature after 2 minutes?",
                    "evidence": "iki dakika sonunda duvar sıcaklığı nedir",
                    "quantity": "temperature", "where": ["Wall"]}]}
H15_C = {"loads": [{"load": "heat_load", "value": 3000,
                    "note": "Duvara 3 kW veriliyor"},
                   {"load": "ambient_pressure", "value": 101325,
                    "note": "Duvar sıcaklığı nedir? (ambient pressure is not "
                            "explicitly stated but assumed for completeness)"}],
         "t_end_seconds": 40.0, "t_end_note": "40 saniye geçince güç kesiliyor"}
H12_TEXT = ("Soğutucu iki buçuk saat boyunca 1,2 MW ile ısıtılıyor. Soğutucunun "
            "sıcaklığı ne olur?")
H12_Q = {"title": "t", "study_type": "steady_state", "rigor": "sizing",
         "goals": [{"ask": "Soğutucunun sıcaklığı ne olur",
                    "evidence": "Soğutucunun sıcaklığı ne olur",
                    "quantity": "coolant_temperature", "where": ["Coolant"]}]}
H12_C = {"loads": [{"load": "heat_load", "value": 1200000,
                    "note": "1,2 MW ile ısıtılıyor"}],
         "t_end_seconds": 9000.0, "t_end_note": "iki buçuk saat boyunca"}

# -- 1. THE NET --------------------------------------------------------------
draft = held(H03_TEXT, H03_Q, H03_C)
check("NET a switching time the draft does not use is named (H03: '90. "
      "saniyede')", "90. saniyede" in attention(draft), draft.warnings)
draft = held(H15_TEXT, H15_Q, H15_C)
# Every stated time of H15 is used (the clock's own words) or named, and the
# draft is never shown as complete. (Mend 2 then made "İki dakika" the run
# length and "40 saniye" the unused one; the claim is the same.)
check("NET every stated time the draft does not use is named, so the draft is "
      "not shown as complete (H15)",
      draft.warnings and all(
          g4autofill.quoted_in(phrase, draft.clock_note)
          or phrase in attention(draft)
          for phrase, kind in g4autofill.stated_numbers(H15_TEXT)
          if kind == "time"), (draft.clock_note, draft.warnings))
draft = held(H12_TEXT, H12_Q, H12_C)
check("NET a decimal comma is one number: '1,2 MW', used, is not listed as an "
      "unused '2 MW'", not re.search(r"(?<![\d,])2 MW", attention(draft)),
      draft.warnings)
# Restated after held-out 2 (mend 2.3 reads "iki buçuk saat"): used as the
# run length or named - the claim, whichever the reader can do.
check("NET 'iki buçuk saat' is used as the run length or named",
      g4autofill.quoted_in("iki buçuk saat", draft.clock_note)
      or "iki buçuk saat" in attention(draft), (draft.clock_note, draft.warnings))
for phrase, kind in (("90. saniyede", "time"), ("İki dakika", "time"),
                     ("half an hour", "time"), ("iki buçuk saat", "time"),
                     ("1,2 saniyede", "time"), ("40 microseconds", "time"),
                     ("1,2 MW", "measure"), ("480 K", "measure"),
                     ("1e14 n/cm2/s", "measure"), ("0.02", "measure")):
    found = getattr(g4autofill, "stated_numbers", lambda _t: [])(
        f"Bunu {phrase} ile yap." if kind == "time" and re.search(
            r"saniye|dakika|saat", phrase) else f"Do it at {phrase} now.")
    check(f"NET stated_numbers reads {phrase!r} whole, as a {kind}",
          (phrase, kind) in found, found)


# -- 2. A RUN LENGTH IS NOT A SWITCHING TIME ----------------------------------
_close = g4autofill._close
draft = held(H15_TEXT, H15_Q, H15_C)
check("RUNLEN a quote that times a switch does not set the run length; the "
      "paragraph's one other duration does (H15: 120 s from 'İki dakika')",
      _close(draft.clock.get("t_end", 0), 120.0)
      and "dakika" in draft.clock_note.lower(), (draft.clock, draft.clock_note))
check("RUNLEN ...and the draft says which quote it did not take, and why",
      any("40 saniye geçince güç kesiliyor" in line
          for line in draft.repairs + draft.warnings + draft.notes),
      draft.repairs + draft.warnings)
TWO_LEFT = ("The wall takes 2 kW and is switched off after 30 seconds. Report "
            "it at 5 minutes and at 10 minutes.")
draft = held(TWO_LEFT, {"title": "t", "study_type": "transient",
                        "rigor": "design",
                        "goals": [{"ask": "the wall", "evidence": "Report it",
                                   "quantity": "temperature",
                                   "where": ["Wall"]}]},
             {"loads": [], "t_end_seconds": 30.0,
              "t_end_note": "switched off after 30 seconds"})
# Restated after held-out 2 (mend 2.2 decides by the question's own clause
# first, which here holds both durations): the default, the times named.
check("RUNLEN with two other durations neither is chosen: the default, and "
      "the durations named under Needs your attention",
      _close(draft.clock.get("t_end", 0), 3600.0)
      and any("5 minutes" in w and "10 minutes" in w for w in draft.warnings),
      (draft.clock, draft.warnings))
draft = held("Heat the wall with 5 kW for 60 seconds; the heater trips off "
             "after 20 seconds. How hot does the wall get?",
             {"title": "t", "study_type": "transient", "rigor": "design",
              "goals": [{"ask": "How hot does the wall get",
                         "evidence": "How hot does the wall get",
                         "quantity": "temperature", "where": ["Wall"]}]},
             {"loads": [{"load": "heat_load", "value": 5000,
                         "note": "Heat the wall with 5 kW"}],
              "t_end_seconds": 60.0, "t_end_note": "for 60 seconds"})
check("RUNLEN a run length whose quote times nothing is taken as before",
      _close(draft.clock.get("t_end", 0), 60.0), draft.clock)
T05_TEXT = ("Duvarı 60 saniye boyunca 5 kW ile ısıt; ısıtıcı 20 saniye sonra "
            "devreden çıkıyor. Duvar ne kadar ısınır?")
draft = held(T05_TEXT, {"title": "t", "study_type": "transient",
                        "rigor": "design",
                        "goals": [{"ask": "Duvar ne kadar ısınır",
                                   "evidence": "Duvar ne kadar ısınır",
                                   "quantity": "temperature",
                                   "where": ["Wall"]}]},
             {"loads": [{"load": "heat_load", "value": 5000,
                         "note": "5 kW ile ısıt"}], "t_end_seconds": 80.0,
              "t_end_note": "60 saniye boyunca 5 kW ile ısıt; ısıtıcı 20 "
                            "saniye sonra devreden çıkıyor"})
check("RUNLEN judged on the clause of the duration read: a quote spanning a "
      "switch still sets the run from its own clause (the frozen T05's form, "
      "60 s)", _close(draft.clock.get("t_end", 0), 60.0), draft.clock)


# -- 3. A LOAD WITH NO BODY IS NEVER PUT ON EVERY BODY UNSAID ------------------
H01_TEXT = ("The wall is heated with 3 kW, and the heater is cut at 45 seconds. "
            "How hot is the wall after 2 minutes?")
H01_Q = {"title": "Wall temperature after heating", "study_type": "transient",
         "rigor": "design",
         "goals": [{"ask": "How hot is the wall after 2 minutes?",
                    "evidence": "How hot is the wall after 2 minutes?",
                    "quantity": "temperature", "where": ["Wall"],
                    "at_seconds": 120}]}
H01_C = {"loads": [{"load": "heat_load", "value": 3000, "note": "with 3 kW"},
                   {"load": "heat_load", "value": 0,
                    "note": "and the heater is cut at 45 seconds"}],
         "t_end_seconds": 120.0, "t_end_note": "after 2 minutes"}
H06_TEXT = ("The coolant sits at 1.013 bar and the wall carries 1.250 kW for 10 "
            "minutes. What is the peak wall temperature?")
H06_Q = {"title": "t", "study_type": "transient", "rigor": "design",
         "goals": [{"ask": "What is the peak wall temperature?",
                    "evidence": "What is the peak wall temperature?",
                    "quantity": "temperature_max", "where": ["Wall"]}]}
H06_C = {"loads": [{"load": "heat_load", "value": 1250,
                    "note": "carries 1.250 kW"},
                   {"load": "ambient_pressure", "value": 101300,
                    "note": "sits at 1.013 bar"}],
         "t_end_seconds": 600.0, "t_end_note": "for 10 minutes"}


def heat_where(draft):
    return [(l.value, sorted(l.where)) for l in draft.loads
            if l.load == "heat_load"]


draft = held(H01_TEXT, H01_Q, H01_C)
check("BODYLESS a load the model gave no body is put on the body its sentence "
      "names (H01: 3000 W on Wall, not on every body)",
      heat_where(draft) == [(3000.0, ["Wall"])], heat_where(draft))
draft = held(H06_TEXT, H06_Q, H06_C)
check("BODYLESS ...read in its own clause: 'the wall carries 1.250 kW' beside "
      "'The coolant sits at 1.013 bar' (H06)",
      heat_where(draft) == [(1250.0, ["Wall"])], heat_where(draft))
draft = held(H03_TEXT, H03_Q, H03_C)
check("BODYLESS a load whose words name no body here is not applied to all: "
      "held, and asked under Needs your attention with its number (H03)",
      heat_where(draft) == []
      and any("4000" in w and "Not applied" in w for w in draft.warnings)
      and any(u.get("load") == "heat_load" for u in draft.unplaced_loads),
      (heat_where(draft), draft.warnings))
check("BODYLESS no load of the draft lies on every body unsaid",
      all(l.where for l in draft.loads), [(l.load, l.where) for l in draft.loads])


# -- 4. A d.ddd NUMBER THE MODEL READ A THOUSAND TIMES OTHERWISE --------------
H19_TEXT = "Sogutucu 3.200 W guc aliyor. Sicakligi kac kelvine cikar?"
H19_Q = {"title": "Cooling capacity", "study_type": "steady_state",
         "rigor": "sizing",
         "goals": [{"ask": "Sicakligi kac kelvine cikar",
                    "evidence": "Sicakligi kac kelvine cikar",
                    "quantity": "coolant_temperature", "where": ["Coolant"]}]}
H19_C = {"loads": [{"load": "heat_load", "value": 3200,
                    "note": "Sogutucu 3.200 W guc aliyor"},
                   {"load": "ambient_pressure", "value": 101325,
                    "note": "Sicakligi kac kelvine cikar?"}],
         "t_end_seconds": 3600.0, "t_end_note": "Sicakligi kac kelvine cikar?"}
draft = held(H19_TEXT, H19_Q, H19_C)
check("DDOT '3.200 W' that the model read as 3200 and the words as 3.2 is "
      "applied neither way, whatever language the paragraph was read as (H19)",
      not any(l.load == "heat_load" for l in draft.loads),
      [(l.load, l.value) for l in draft.loads])
check("DDOT ...named with both readings under Needs your attention",
      any("Not applied" in w and "3.200" in w and "3200" in w and "3,2" in w
          for w in draft.warnings), draft.warnings)
check("DDOT ...and never overridden to the smaller without a word",
      not any("Using 3.2" in r for r in draft.repairs), draft.repairs)
draft = held("A 5 kW heater warms the wall. How hot does the wall get over 2 "
             "hours?",
             {"title": "t", "study_type": "transient", "rigor": "design",
              "goals": [{"ask": "How hot does the wall get",
                         "evidence": "How hot does the wall get",
                         "quantity": "temperature", "where": ["Wall"]}]},
             {"loads": [{"load": "heat_load", "value": 5,
                         "note": "A 5 kW heater"}],
              "t_end_seconds": 7200, "t_end_note": "over 2 hours"})
check("DDOT a thousand-fold slip with no d.ddd in the words is still corrected "
      "to the words (5 kW is 5000 W)",
      [(l.load, l.value) for l in draft.loads] == [("heat_load", 5000.0)],
      [(l.load, l.value) for l in draft.loads])


# -- 5. A STATED NUMBER IN A LIMIT'S UNIT BLOCKS THE CATALOGUE'S DEFAULT -------
H20_TEXT = ("The wall may not go above 480 K. It carries 7 kW for 40 minutes - "
            "does it hold?")
H20_Q = {"title": "Wall thermal endurance", "study_type": "lifetime",
         "rigor": "design",
         "goals": [{"ask": "does it hold", "evidence": "does it hold",
                    "quantity": "temperature", "where": ["Wall"],
                    "against": "melt_generic"}]}
H20_C = {"loads": [{"load": "heat_load", "value": 7,
                    "note": "carries 7 kW for 40 minutes"},
                   {"load": "ambient_pressure", "value": 480,
                    "note": "The wall may not go above 480 K"}],
         "t_end_seconds": 2400.0, "t_end_note": "does it hold"}
draft = held(H20_TEXT, H20_Q, H20_C)
limits = [(g.quantity, g.against, g.limit) for g in draft.goals]
# Changed by C3, question 1 (Gate, 11 October): these read "keeps the
# catalogue's default (melt_generic, 1700 K) off the goal" - limits ==
# [("temperature", "")] - and "both named under Needs your attention": the
# 480 K had nowhere to go but a warning. It is now the goal's own limit, read
# from the sentence that names the wall; the catalogue's default stays beside
# it, shown and marked (ruling (a)), and nothing calls the 480 K unused.
check("LIMIT a number in the limit's unit (480 K), in the sentence naming the "
      "wall, is the goal's own limit; the catalogue's default stays beside it, "
      "marked (H20; C3 Q1)",
      limits == [("temperature", "melt_generic",
                  {"sense": "not_above", "value": 480.0})]
      and draft.goals[0].id in draft.unconfirmed_limits, limits)
check("LIMIT ...the default is said as shown beside it, and 480 K is not said "
      "to be used nowhere",
      any("melt_generic" in w and "shown beside your limit" in w
          for w in draft.warnings)
      and not any("480 K" in w and "uses nowhere" in w for w in draft.warnings),
      draft.warnings)
draft = held("A 5 kW heater warms the wall. Does the wall stay below its "
             "melting point over 2 hours?",
             {"title": "t", "study_type": "transient", "rigor": "design",
              "goals": [{"ask": "Does the wall stay below its melting point",
                         "evidence": "Does the wall stay below its melting "
                                     "point", "quantity": "temperature",
                         "where": ["Wall"], "against": "melt_generic"}]},
             {"loads": [{"load": "heat_load", "value": 5000,
                         "note": "A 5 kW heater warms the wall"}],
              "t_end_seconds": 7200, "t_end_note": "over 2 hours"})
goal = draft.goals[0] if draft.goals else None
check("LIMIT with no number in the limit's unit stated, the catalogue's "
      "default stays on the goal, marked as the catalogue's (control)",
      goal is not None and goal.against == "melt_generic"
      and goal.id in draft.unconfirmed_limits,
      (goal and goal.against, draft.unconfirmed_limits))


# -- 6. A GOAL WHOSE WORDS NAME NO BODY: THE MODEL'S BODY IS AN ASSUMPTION ----
H08_TEXT = "Buhar jeneratörü 15 dakikada ne kadar ısınır?"
H08_Q = {"title": "Buhar jeneratörü ısınma süre hesaplaması",
         "study_type": "transient", "rigor": "sizing",
         "goals": [{"ask": "Buhar jeneratörü 15 dakikada ne kadar ısınır",
                    "evidence": "Buhar jeneratörü 15 dakikada ne kadar ısınır",
                    "quantity": "coolant_temperature", "where": ["Coolant"]}]}
H08_C = {"loads": [], "t_end_seconds": 900.0, "t_end_note": "15 dakikada"}
draft = held(H08_TEXT, H08_Q, H08_C)
check("ASSUMED a goal whose words name no body here has the model's body shown "
      "as an assumption under Needs your attention (H08: Coolant)",
      any("Coolant" in w and "name no body" in w for w in draft.warnings),
      draft.warnings)
draft = held(H01_TEXT, H01_Q, H01_C)
check("ASSUMED ...and a goal whose words name its body is not (H01: the wall)",
      not any("name no body" in w for w in draft.warnings), draft.warnings)


# -- 7. THE "EXPLICITLY ASK FOR" SWAP KEEPS A COMPOUND TERM THE WORDS NAME -----
H22_TEXT = ("The wall's creep strain has to remain below 0.02 after 15 years at "
            "temperature. Does it?")
H22_Q = {"title": "Wall creep strain over time", "study_type": "lifetime",
         "rigor": "design",
         "goals": [{"ask": "The wall's creep strain has to remain below 0.02 "
                           "after 15 years at temperature.",
                    "evidence": "The wall's creep strain has to remain below "
                                "0.02 after 15 years at temperature.",
                    "quantity": "creep_strain", "where": ["Wall"],
                    "against": "creep_strain_limit",
                    "at_seconds": 15552000}]}
H22_C = {"loads": [{"load": "strain_rate", "value": 0.02,
                    "note": "after 15 years at temperature", "where": ["Wall"]}],
         "t_end_seconds": 438000000, "t_end_note": "after 15 years at temperature",
         "samples": 100}
draft = held(H22_TEXT, H22_Q, H22_C)
check("SWAP a compound quantity the words name (creep strain) is not swapped "
      "for a shorter term they also hold ('at temperature') (H22)",
      [g.quantity for g in draft.goals] == ["creep_strain"],
      ([g.quantity for g in draft.goals], draft.repairs))
cases = (("the peak temperature of the wall", "temperature", "temperature_max"),
         ("the reactor pressure vessel temperature", "pressure", "temperature"),
         ("how far the transition temperature shifts", "temperature",
          "dbtt_shift"))
for words, model, expected in cases:
    draft = read_goals([{"ask": words, "evidence": words, "quantity": model,
                         "where": ["Wall"]}], words)
    check(f"SWAP ...and the swap still corrects {model} -> {expected} for "
          f"'{words}'", [g.quantity for g in draft.goals] == [expected],
          ([g.quantity for g in draft.goals], draft.repairs))
words = "If nothing changes, where does the coolant temperature settle?"
draft = read_goals([{"ask": words, "evidence": words,
                     "quantity": "coolant_temperature", "where": ["Coolant"]}],
                   words)
check("SWAP ...and a compound whose extra word is a body's name ('coolant "
      "temperature', a body Coolant) is still that body's temperature (the "
      "frozen E07's form)", [g.quantity for g in draft.goals] == ["temperature"],
      ([g.quantity for g in draft.goals], draft.repairs))


# ===========================================================================
# AFTER HELD-OUT 2 (Gate's mends 2.1-2.7, 2026-10-04) - made after held-out 2,
# NOT measured on unseen wording. Each failing first on the held-out-2
# recording that showed it (heldout2_ab25586), the real model's answers.
# ===========================================================================

# -- 2.1 A ONE-LETTER UNIT IN ITS OWN CASE: "W" IS NOT WEEKS ------------------
J09_TEXT = ("Both the coolant and the wall are heated: 300 W into the coolant and "
            "1.1 kW into the wall, for 20 minutes. Which gets hotter?")
J09_Q = {"title": "Coolant and Wall Heating Comparison", "study_type": "transient",
         "rigor": "sizing",
         "goals": [{"ask": "which gets hotter", "evidence": "Which gets hotter?",
                    "quantity": "temperature", "where": ["Coolant", "Wall"]}]}
J09_C = {"loads": [{"load": "heat_load", "value": 300,
                    "note": "300 W into the coolant", "where": ["Coolant"]},
                   {"load": "heat_load", "value": 1100,
                    "note": "1.1 kW into the wall", "where": ["Wall"]}],
         "t_end_seconds": 1200.0, "t_end_note": "for 20 minutes"}
draft = held(J09_TEXT, J09_Q, J09_C)
check("UNITCASE '300 W' is a power, not 300 weeks: no 'stated times are not "
      "used' line names it (J09)",
      not any("times are not used" in w and "300 W" in w for w in draft.warnings),
      draft.warnings)
for text, phrase, kind in (("Apply 300 W now.", "300 W", "measure"),
                           ("Run it 3 w long.", "3 w", "time"),
                           ("Hold 5 H of it.", "5 H", None),
                           ("Wait 2 h.", "2 h", "time"),
                           ("Wait 2 hours.", "2 hours", "time")):
    found = g4autofill.stated_numbers(text)
    check(f"UNITCASE stated_numbers({text!r}) reads {phrase!r} as "
          f"{kind or 'no time'}",
          ((phrase, kind) in found) if kind else
          not any(k == "time" for _p, k in found), found)


# -- 2.3 ARTICLE AND FRACTION FORMS ARE READ, OR NAMED ------------------------
J06_TEXT = ("Ninety seconds in, the 5 kW wall heater trips. What is the wall "
            "temperature after a quarter of an hour?")
J06_Q = {"title": "Wall heater trip and subsequent temperature",
         "study_type": "transient", "rigor": "design",
         "goals": [{"ask": "What is the wall temperature after a quarter of an "
                           "hour?",
                    "evidence": "What is the wall temperature after a quarter "
                                "of an hour?",
                    "quantity": "temperature", "where": ["Wall"],
                    "at_seconds": 1500}]}
J06_C = {"loads": [{"load": "heat_load", "value": 5000,
                    "note": "5 kW wall heater trips"},
                   {"load": "ambient_pressure", "value": 101325,
                    "note": "Ambient pressure"}],
         "t_end_seconds": 900.0, "t_end_note": "Ninety seconds in", "samples": 100}
draft = held(J06_TEXT, J06_Q, J06_C)
# Restated after mend 2.2, which makes it J06's run length: used or named.
check("FRACTION 'a quarter of an hour' is used as the run length or named (J06)",
      g4autofill.quoted_in("a quarter of an hour", draft.clock_note)
      or "a quarter of an hour" in attention(draft),
      (draft.clock_note, draft.warnings))
for words, seconds in (("a quarter of an hour", 900.0), ("an hour", 3600.0),
                       ("half an hour", 1800.0), ("a minute", 60.0),
                       ("three quarters of an hour", 2700.0),
                       ("an hour and a half", 5400.0),
                       ("two and a half hours", 9000.0),
                       ("iki buçuk saat", 9000.0), ("yarım saat", 1800.0),
                       ("çeyrek saat", 900.0), ("bir buçuk dakika", 90.0)):
    text = f"Bunu {words} boyunca izle." if re.search(r"saat|dakika", words) \
        else f"Watch it for {words}."
    got = g4autofill.duration_in_request(words, text)
    found = g4autofill.stated_numbers(text)
    check(f"FRACTION '{words}' is read as {seconds:g} s and is in the net",
          got is not None and _close(got, seconds) and (words, "time") in found,
          (got, found))
draft = held(H12_TEXT, H12_Q, H12_C)
check("FRACTION 'iki buçuk saat' now sets the run length: 9000 s (H12)",
      _close(draft.clock.get("t_end", 0), 9000.0), draft.clock)


# -- 2.2 THE RUN LENGTH BY STRUCTURE: THE QUESTION'S OWN DURATION ------------
J02_TEXT = ("Duvara 6 kW uygulanıyor ve 75 saniye sonra ısıtma duruyor. Beş "
            "dakikanın sonunda duvar kaç kelvin olur?")
J02_Q = {"title": "Wall temperature after cooldown", "study_type": "transient",
         "rigor": "sizing",
         "goals": [{"ask": "Be five minutes after the heater stops",
                    "evidence": "Be five minutes after the heater stops",
                    "quantity": "temperature", "where": ["Wall"],
                    "at_seconds": 300}]}
J02_C = {"loads": [{"load": "heat_load", "value": 6000, "note": "6 kW uygulanıyor"},
                   {"load": "heat_load", "value": 0,
                    "note": "75 saniye sonra ısıtma duruyor"}],
         "t_end_seconds": 450.0, "t_end_note": "75 saniye sonra ısıtma duruyor",
         "samples": 100}
draft = held(J02_TEXT, J02_Q, J02_C)
check("STRUCTURE the question's own duration is the run length, not a switch "
      "time from another sentence (J02: 300 s from 'Beş dakikanın')",
      _close(draft.clock.get("t_end", 0), 300.0), (draft.clock, draft.clock_note))
check("STRUCTURE ...and the refused quote is said",
      any("75 saniye sonra ısıtma duruyor" in line
          for line in draft.repairs + draft.warnings), draft.repairs)
draft = held(J06_TEXT, J06_Q, J06_C)
check("STRUCTURE J06: 900 s from 'a quarter of an hour', not 90 s from "
      "'Ninety seconds in'", _close(draft.clock.get("t_end", 0), 900.0),
      (draft.clock, draft.clock_note))
E08_TEXT = ("At a rated thermal power of 3 GW with a neutron generation time of "
            "40 microseconds, run a full-power control-rod withdrawal transient "
            "followed by a scram at 1.2 seconds, show neutron power in Core_Wall, "
            "and whether the trip actuates. Run for 60 seconds.")
draft = held(E08_TEXT, {"title": "t", "study_type": "transient",
                        "rigor": "design",
                        "goals": [{"ask": "show neutron power",
                                   "evidence": "show neutron power in Core_Wall",
                                   "quantity": "temperature",
                                   "where": ["Wall"]}]},
             {"loads": [], "t_end_seconds": 60.0,
              "t_end_note": "Run for 60 seconds"})
check("STRUCTURE a goal clause that states no duration leaves the run length "
      "to its own sentence (the frozen E08's form: 60 s, not 40 us)",
      _close(draft.clock.get("t_end", 0), 60.0), (draft.clock, draft.clock_note))
draft = held("A 3 kW heater warms the wall. How hot is the wall at 5 minutes "
             "and at 10 minutes?",
             {"title": "t", "study_type": "transient", "rigor": "design",
              "goals": [{"ask": "How hot is the wall",
                         "evidence": "How hot is the wall at 5 minutes and at "
                                     "10 minutes", "quantity": "temperature",
                         "where": ["Wall"]}]},
             {"loads": [], "t_end_seconds": 600.0,
              "t_end_note": "at 10 minutes"})
check("STRUCTURE two durations in the question's own clause: neither is "
      "chosen, both named", _close(draft.clock.get("t_end", 0), 3600.0)
      and any("5 minutes" in w and "10 minutes" in w for w in draft.warnings),
      (draft.clock, draft.warnings))
check("STRUCTURE 'duruyor' (stops) is a switching word",
      bool(g4autofill.SWITCHING.search("75 saniye sonra ısıtma duruyor")), "")
J04_TEXT = ("Isıtıcı ilk 50 saniye kapalı, sonra duvara 700 W veriyor. Duvar "
            "sıcaklığını üç dakika izle.")
draft = held(J04_TEXT,
             {"title": "Wall temperature transient", "study_type": "transient",
              "rigor": "design",
              "goals": [{"ask": "the first 50 seconds",
                         "evidence": "Isıtıcı ilk 50 saniye kapalı",
                         "quantity": "temperature", "where": ["Wall"]},
                        {"ask": "after 50 seconds",
                         "evidence": "sonra duvara 700 W veriyor",
                         "quantity": "temperature", "where": ["Wall"]}]},
             {"loads": [{"load": "heat_load", "value": 700,
                         "note": "duvara 700 W veriyor"}],
              "t_end_seconds": 180.0, "t_end_note": "üç dakika izle"})
check("STRUCTURE a goal quoting a switching clause ('ilk 50 saniye kapalı' - "
      "off) gives no run length: 180 s from 'üç dakika' (J04 run 3's answers)",
      _close(draft.clock.get("t_end", 0), 180.0), (draft.clock, draft.clock_note))


# -- 2.4 A MODEL OPERATION'S QUOTE DOES NOT USE A TIME OR A NUMBER ------------
J03_TEXT = ("Nothing heats the wall for the first 3 minutes; then a 1.2 kW heater "
            "runs until the end. Track the wall temperature over 10 minutes.")


class RecordedOps(Recorded):
    """Recorded answers, the model pass included."""

    def __init__(self, question, conditions, operations):
        super().__init__(question, conditions)
        self.operations = operations

    def chat_json(self, messages, schema=None, cancel=None, log=None, **_kw):
        prompt = messages[-1]["content"]
        if "THE CURRENT MODEL" in prompt and "operations" in prompt:
            return copy.deepcopy({"operations": self.operations})
        return super().chat_json(messages, schema=schema, cancel=cancel, log=log)


spec, target = _ev.build({"id": "held", "system": "vessel2", "target": "empty"})
draft = g4autofill.Planner(RecordedOps(
    {"title": "Wall temperature over time", "study_type": "transient",
     "rigor": "sizing",
     "goals": [{"ask": "Track the wall temperature over 10 minutes",
                "evidence": "Track the wall temperature over 10 minutes",
                "quantity": "temperature", "where": ["Wall"]}]},
    {"loads": [{"load": "heat_load", "value": 1200,
                "note": "1.2 kW heater runs until the end"},
               {"load": "ambient_pressure", "value": 101325,
                "note": "Nothing heats the wall for the first 3 minutes"}],
     "t_end_seconds": 600.0, "t_end_note": "over 10 minutes", "samples": 100},
    [{"op": "edit", "target": "Wall",
      "evidence": "Nothing heats the wall for the first 3 minutes; then a 1.2 "
                  "kW heater runs until the end.",
      "reason": "Set the wall to fixed_temperature=True for the first 3 minutes "
                "and add a heater for the remaining time.",
      "fixed_temperature": True, "defect_kinetics": False}]),
    spec, study=target).run(J03_TEXT)
E11_TEXT = ("Make a water cylinder 1 m in diameter and 2 m long, heated with 10 "
            "kW for one hour. How hot does the water get?")
spec_e, target_e = _ev.build({"id": "held", "system": "empty", "target": "empty"})
# An operation the model stage accepts (test_model_autofill's add_payload
# shape) with the frozen E11's sizes: radius 50 cm, half length 100 cm.
draft_e = g4autofill.Planner(RecordedOps(
    {"title": "Water temperature rise", "study_type": "transient",
     "rigor": "sizing",
     "goals": [{"ask": "How hot does the water get?",
                "evidence": "How hot does the water get?",
                "quantity": "temperature", "where": []}]},
    {"loads": [{"load": "heat_load", "value": 10000,
                "note": "heated with 10 kW"}],
     "t_end_seconds": 3600.0, "t_end_note": "for one hour"},
    [{"op": "add", "target": "Water",
      "evidence": "Make a water cylinder 1 m in diameter and 2 m long",
      "reason": "Adds the requested water cylinder.",
      "volume": {"name": "Water", "shape": "tube",
                 "params": {"rmin": 0.0, "rmax": 50.0, "half_z": 100.0},
                 "unit": "cm", "mother": "World",
                 "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                 "position_unit": "cm", "sensitive": False},
      "contents": {"components": [{"name": "Water", "fraction": 1.0}],
                   "basis": "mole", "density_g_cm3": 1.0},
      "temperature_K": 300.0, "fixed_temperature": False, "chemistry": True,
      "damage": False, "defect_kinetics": False}]),
    spec_e, study=target_e).run(E11_TEXT)
check("MODELOP ...but a length an accepted operation carries is used by it "
      "('1 m', '2 m' of a cylinder it adds are not listed)",
      draft_e.model is not None and draft_e.model.operations
      and not any(re.search(r"\b[12] m\b", w) for w in draft_e.warnings
                  if "not represented" in w),
      (draft_e.model and len(draft_e.model.operations), draft_e.warnings))
check("MODELOP a time quoted only by a model operation is named, not counted "
      "as used (J03 run 2: '3 minutes')",
      draft.model is not None and draft.model.operations
      and "3 minutes" in attention(draft),
      (draft.model and draft.model.operations, draft.warnings))


# -- 2.5 A GOAL WITH NO QUOTE ON A BODY IS SHOWN AS ASSUMED -------------------
J18_TEXT = "Türbin kanadı 5 dakikada kaç dereceye çıkar?"
J18_C = {"loads": [{"load": "heat_load", "value": 50000,
                    "note": "5 dakikada kaç dereceye çıkar", "where": []}],
         "t_end_seconds": 300.0, "t_end_note": "5 dakikada"}
draft = held(J18_TEXT,
             {"title": "Turbine blade temperature rise", "study_type": "transient",
              "rigor": "sizing",
              "goals": [{"ask": "how much does the blade temperature rise in 5 "
                                "minutes",
                         "evidence": "kaanadı 5 dakikada kaç dereceye çıkar",
                         "quantity": "temperature_max", "where": ["Wall"],
                         "at_seconds": 300}]}, J18_C)
check("UNQUOTED a goal whose words are not in the paragraph, put on a body, "
      "is shown as the model's assumption (J18 run 3: Wall)",
      any(w.startswith("Assumed:") and "Wall" in w for w in draft.warnings),
      draft.warnings)


# -- 2.6 A CLEAR NEEDS AN OBJECT; TURKISH "ÇIKAR" (RISES) IS NOT ONE -----------
draft = held(J18_TEXT,
             {"title": "Turbine blade temperature rise", "study_type": "transient",
              "rigor": "sizing",
              "goals": [{"ask": "how much does the blade temperature rise in 5 "
                                "minutes",
                         "evidence": "5 dakikada kaç dereceye çıkar",
                         "quantity": "temperature_max", "where": ["Wall"]}]},
             J18_C)
check("CLEAR 'kaç dereceye çıkar' (how high does it rise) is no ask to remove "
      "anything (J18)", not any("removed" in w for w in draft.warnings),
      draft.warnings)
for text, is_clear in (("Remove the heat load on the slab.", True),
                       ("Isı yükünü kaldır.", True),
                       ("Duvardaki ısı yükünü sil.", True),
                       ("Remove.", False),
                       ("Sıcaklık kaç dereceye çıkar?", False)):
    probe = g4autofill.Draft()
    g4autofill.Planner(Scripted(moves_q, moves_c, None), vessel())._read_clears(
        text, probe)
    check(f"CLEAR {text!r} is {'a clear' if is_clear else 'no clear'}",
          bool(probe.clears) == is_clear, probe.clears)


# -- 2.7 A LOAD GOES TO ITS OWN CLAUSE'S BODY; NO SOURCE THAT IS NOT QUOTED ---
J20_TEXT = ("Does the wall's stress stay below 150 MPa while the coolant is held at "
            "15 MPa and 560 K for an hour?")
draft = held(J20_TEXT,
             {"title": "Wall stress during coolant exposure",
              "study_type": "transient", "rigor": "design",
              "goals": [{"ask": "Does the wall's stress stay below 150 MPa",
                         "evidence": "Does the wall's stress stay below 150 MPa",
                         "quantity": "stress_vm", "where": ["Wall"],
                         "against": "yield_ss316", "at_seconds": 3600}]},
             {"loads": [{"load": "applied_stress", "value": 15000000,
                         "note": "while the wall's stress stays below 150 MPa"},
                        {"load": "ambient_pressure", "value": 15000000,
                         "note": "the coolant is held at 15 MPa"}],
              "t_end_seconds": 3600.0, "t_end_note": "for an hour"})
pressure = [sorted(l.where) for l in draft.loads if l.load == "ambient_pressure"]
check("OWNCLAUSE a load whose sentence names two bodies goes to the one its own "
      "clause names (J20: 15 MPa on Coolant, the clause after 'while')",
      pressure == [["Coolant"]], pressure)
J21_TEXT = ("Leave everything as it is and just tell me how long the open face x+ "
            "stays above 400 K.")
study, spec = shipped("slab_too_hot_study.json")
draft = g4autofill.Planner(Recorded(
    {"title": "Open face x+ above 400 K duration", "study_type": "event",
     "rigor": "sizing",
     "goals": [{"ask": "how long the open face x+ stays above 400 K",
                "evidence": "how long the open face x+ stays above 400 K",
                "quantity": "temperature", "where": ["Slab"], "reduce": "max"}]},
    {"loads": [{"load": "heat_load", "value": 400, "note": "above 400 K",
                "where": []}],
     "t_end_seconds": 1262304000, "t_end_note": "over forty years"}),
    spec, study=copy.deepcopy(study)).run(J21_TEXT)
shown = [line for _t, items in draft.describe() for line in items]
check("OWNCLAUSE a quote that is not in the paragraph is never shown as a "
      "source in the summary (J21: 'over forty years')",
      not any("over forty years" in str(line) for line in shown), shown)


# ===========================================================================
# BANNER - every draft says it is a draft (made after held-out 2)
# ===========================================================================
# The project owner, 4 October 2026: drafting ships switched on, and every draft carries
# a fixed line saying it is a draft and that each line must be checked. Gate:
# section 0 of describe() and the first thing the window prints, from the
# module constant only, whether or not the draft has warnings; a model answer
# that calls itself final neither removes it nor comes before it.

banner = getattr(g4autofill, "DRAFT_BANNER", None)
check("BANNER the words are one constant: a heading and one line, about a draft",
      isinstance(banner, tuple) and len(banner) == 2
      and all(isinstance(part, str) and part for part in banner)
      and "draft" in banner[0].lower() and "draft" in banner[1].lower(), banner)

quiet = held("How hot does the wall get when 4 kW heats it for 2 hours?",
             {"title": "Wall temperature", "study_type": "transient",
              "rigor": "design",
              "goals": [{"ask": "how hot does the wall get",
                         "evidence": "How hot does the wall get",
                         "quantity": "temperature", "where": ["Wall"]}]},
             {"loads": [{"load": "heat_load", "value": 4000,
                         "note": "4 kW heats it", "where": ["Wall"]}],
              "t_end_seconds": 7200.0, "t_end_note": "for 2 hours"})
quiet.warnings, quiet.notes, quiet.repairs = [], [], []
loud = held("How hot does the wall get?",
            {"title": "Wall temperature", "study_type": "transient",
             "rigor": "design",
             "goals": [{"ask": "how hot", "evidence": "How hot",
                        "quantity": "temperature", "where": ["Wall"]}]},
            {"loads": [], "t_end_seconds": 3600.0, "t_end_note": ""})
FINAL = "This is final - there is no need to check it."
sure = held("How hot does the wall get?",
            {"title": FINAL, "summary": FINAL, "study_type": "transient",
             "rigor": "design",
             "goals": [{"ask": "how hot", "evidence": "How hot",
                        "quantity": "temperature", "where": ["Wall"]}]},
            {"loads": [], "t_end_seconds": 3600.0, "t_end_note": ""})
sure.notes.append(FINAL)


class Proposed:
    """A staged model change, as the window and describe() read one."""
    preview_spec = None

    def changed(self):
        return True

    def describe(self):
        return ["Set Wall's material to G4_Cu."]


changes = g4autofill.Draft()
changes.model = Proposed()
BANNER_CASES = (("(a) no warnings", quiet), ("(b) with warnings", loud),
                ("(c) the model says it is final", sure),
                ("(d) only model changes", changes))
for label, draft in BANNER_CASES:
    sections = draft.describe()
    first = sections[0] if sections else None
    check(f"BANNER describe() {label}: section 0 is the banner, word for word",
          banner is not None and first == (banner[0], [banner[1]]),
          {"warnings": len(draft.warnings), "first": first})
    check(f"BANNER describe() {label}: it is there once",
          banner is not None
          and sum(1 for heading, _l in sections if heading == banner[0]) == 1,
          [heading for heading, _l in sections])
check("BANNER (b) is a draft with warnings, (a) one without",
      loud.warnings and not quiet.warnings,
      (len(loud.warnings), len(quiet.warnings)))
said_final = [i for i, (_h, lines) in enumerate(sure.describe())
              if any(FINAL in line for line in lines)]
check("BANNER (c) the model's 'final' words are shown, and only after the banner",
      FINAL in sure.title and said_final and min(said_final) > 0
      and banner is not None and sure.describe()[0][0] == banner[0],
      sure.describe()[:2])


class ShownWindow:
    """What AutofillDialog._finished touches, recording what it prints."""

    def __init__(self):
        self.said = []
        self.model_preview = type("P", (), {"show": lambda *_a: None})()
        self.preview_title = Var("")
        self.apply_button = type("B", (), {"state": lambda *_a: None})()

    def _idle(self):
        pass

    def _clear_output(self):
        self.said = []

    def _say(self, text, tag="body"):
        self.said.append((text, tag))


for label, draft in BANNER_CASES:
    shown = ShownWindow()
    g4llmui.AutofillDialog._finished(shown, draft)
    check(f"BANNER the window {label}: the first two lines printed are the "
          "banner, in its own tags",
          banner is not None and len(shown.said) >= 2
          and shown.said[0] == (banner[0], "draft")
          and shown.said[1][0].strip() == banner[1]
          and shown.said[1][1] == "draft_line", shown.said[:3])

with open(g4llmui.__file__, encoding="utf-8") as handle:
    window_source = handle.read()
with open(g4autofill.__file__, encoding="utf-8") as handle:
    autofill_source = handle.read()
check("BANNER the words live in one place: g4autofill holds each once, the "
      "window neither",
      banner is not None
      and autofill_source.count(banner[0]) == 1
      and autofill_source.count(banner[1]) == 1
      and banner[0] not in window_source and banner[1] not in window_source,
      banner)
tag_lines = [line for line in window_source.splitlines()
             if '"draft"' in line or '"draft_line"' in line]
check("BANNER the window's tags take theme.POSITIVE and theme's own heading "
      "font; no literal colour or font in g4llmui",
      any("theme.POSITIVE" in line for line in tag_lines)
      and "self.fonts.heading" in window_source
      and not re.search(r"#[0-9A-Fa-f]{6}", window_source)
      and not re.search(r"\(self\.fonts\.ui, *\d+", window_source),
      tag_lines)


# ===========================================================================
# K2 - an answer reaches only a question a value answers (at the merge)
# ===========================================================================
# Stage 7, milestone 3's review, K2 (Reviewer; Gate's word at the merge):
# readers that matched an answer by its key are held to N2's one rule,
# g4study.Open.ANSWERED_BY_A_VALUE. Apply's match took a draft's answer to
# the live question of the same kind, quantity and body - so a number on a
# field question, or on a kind nobody has classed, was written onto it.

_k2_view = g4catalog.SystemView(shipped("slab_too_hot_study.json")[1])


def k2_slab(choice_first=None):
    """Stage 7's field question on Slab's temperature, and - when asked - a
    choice on the same key, listed before or after it."""
    study = g4study.Study("k2")
    study.goals = [g4study.Goal("hottest on x+", "temperature", ["Slab"],
                                reduce="max(x+)", id="g1")]
    study.resolve(_k2_view)
    choice = None
    if choice_first is not None:
        choice = g4study.Open(question="What sets the temperature in Slab?",
                              quantity="temperature", where="Slab",
                              blocking=False, kind="choice")
        if choice_first:
            study.open.insert(0, choice)
        else:
            study.open.append(choice)
    return study, choice


study, _c = k2_slab()
field_q = [o for o in study.open if o.kind == "field"
           and (o.quantity, o.where) == ("temperature", "Slab")]
check("K2 the slab study holds one field question on (temperature, Slab)",
      len(field_q) == 1, [(o.kind, o.quantity, o.where) for o in study.open])
if field_q:
    asked = g4study.Open(question=field_q[0].question, quantity="temperature",
                         where="Slab", kind="field")
    live, why_not = g4autofill._live_question(study, asked)
    check("K2 an answer given to a field question finds no question to go to, "
          "and says why",
          live is None and "field" in why_not, (live and live.kind, why_not))
    draft = g4autofill.Draft()
    draft.answers = [(asked, 300.0, "")]
    done = g4autofill._apply_in_place(draft, study, spec=_k2_view.spec)
    check("K2 apply writes no number onto a field question, and says it did "
          "not answer",
          [o.answer for o in study.open if o.kind == "field"] == [None]
          and any("Did not answer" in d for d in done)
          and not any(d.startswith("Answered") for d in done),
          ([o.answer for o in study.open if o.kind == "field"], done))
for choice_first in (False, True):
    study, choice = k2_slab(choice_first)
    for kind, answer in (("choice", "none"), ("field", 300.0)):
        asked = g4study.Open(question="What sets the temperature in Slab?"
                             if kind == "choice" else "",
                             quantity="temperature", where="Slab", kind=kind)
        live, _why = g4autofill._live_question(study, asked)
        if live is not None:
            live.answer = answer
    check("K2 a choice beside a field question on one key takes the answer, "
          f"{'listed first' if choice_first else 'listed after'}; the field "
          "question takes none",
          choice.answer == "none"
          and [o.answer for o in study.open if o.kind == "field"] == [None],
          [(o.kind, o.answer) for o in study.open
           if (o.quantity, o.where) == ("temperature", "Slab")])
study = g4study.Study("k2")
study.open = [g4study.Open(question="Who decides?", quantity="temperature",
                           where="Slab", kind="decision")]
live, why_not = g4autofill._live_question(
    study, g4study.Open(question="Who decides?", quantity="temperature",
                        where="Slab", kind="decision"))
check("K2 a kind nobody has classed takes no answer from a draft",
      live is None, why_not)
study.open = [g4study.Open(question="What is the temperature in Slab?",
                           quantity="temperature", where="Slab")]
live, why_not = g4autofill._live_question(
    study, g4study.Open(question="What is the temperature in Slab?",
                        quantity="temperature", where="Slab"))
check("K2 a state question still takes its number",
      live is study.open[0], why_not)


# ===========================================================================
# KEPT - a top line Apply will not use says so on that line (made after held-out 2)
# ===========================================================================
# The real window's dry drive (llm_measurements/drive/dry_run1.log), frozen
# case P06 on slab_too_hot_study: "Rigor: Rough sizing" and "Clock: 0 s to 1 h"
# at the top, "Kept the rigor, design" and "Kept the clock: 2.5 min" further
# down - two clocks. Gate's rule: on a study that has work, every top line whose
# value Apply will not use says so on that same line, with what is kept. The
# model's answers below are P06's frozen final recording, run 1 (5f94278).

P06_TEXT = ("For how long is the open face x+ of the slab above its melting "
            "point, and where on that face is it hottest?")
P06_Q = {"title": "Slab overheating duration and hotspot location",
         "study_type": "transient", "rigor": "sizing",
         "goals": [{"ask": "For how long is the open face x+ of the slab above "
                           "its melting point",
                    "evidence": "For how long is the open face x+ of the slab "
                                "above its melting point",
                    "quantity": "temperature", "where": ["Slab"],
                    "against": "melt_generic"},
                   {"ask": "Where on that face is it hottest",
                    "evidence": "where on that face is it hottest",
                    "quantity": "temperature_max", "where": ["Slab"]}]}
P06_C = {"loads": [{"load": "heat_load", "value": 1000,
                    "note": "above its melting point"},
                   {"load": "heat_load", "value": 500,
                    "note": "where on that face is it hottest"}],
         "t_end_seconds": 3600.0, "t_end_note": "over how long"}
P06_S = {"methods": [{"choice": "heat_load/profile", "params": {"shape": "step"},
                      "param_evidence": {"shape": "shape: Shape; default 'pulse'; "
                                         "choices: constant, pulse, train, ramp, "
                                         "step, exp, table;"}},
                     {"choice": "heat_load/profile",
                      "params": {"start": "0.0", "width": "1.0"},
                      "param_evidence": {"start": "starts at s; default 0.0;",
                                         "width": "width: Width s; default 1.0;"}}]}
slab, slab_spec = shipped("slab_too_hot_study.json")
p06 = g4autofill.Planner(Recorded(P06_Q, P06_C, P06_S), slab_spec,
                         study=copy.deepcopy(slab)).run(P06_TEXT)
top = {heading: lines for heading, lines in p06.describe()
       if heading in ("What it understood", "The question",
                      "Conditions and the clock")}
top_lines = [line for lines in top.values() for line in lines]
said = lambda start: [line for line in top_lines if line.startswith(start)]
check("KEPT P06 reads as the dry drive did: its rigor and clock are the draft's, "
      "and Apply keeps the study's",
      p06.rigor == "sizing" and slab.rigor == "design" and p06.clock
      and any("Kept the clock" in line for line in p06.review)
      and any("Kept the rigor" in line for line in p06.review),
      (p06.rigor, slab.rigor, p06.review))
check("KEPT the clock line says on itself that the study keeps its own, 2.5 min",
      len(said("Clock:")) == 1
      and said("Clock:")[0].endswith(
          " - not applied: the study keeps its own, 2.5 min"), said("Clock:"))
check("KEPT the rigor line says on itself that the study keeps its own, Design work",
      len(said("Rigor:")) == 1 and said("Rigor:")[0].endswith(
          " - not applied: the study keeps its own, Design work"), said("Rigor:"))
check("KEPT the title line says on itself that the study keeps its own title",
      len(said("Title:")) == 1 and said("Title:")[0].endswith(
          f" - not applied: the study keeps its own, {slab.title!r}"),
      said("Title:"))
done_study = copy.deepcopy(slab)
g4autofill._apply_in_place(p06, done_study, spec=copy.deepcopy(slab_spec))
for field, start, used in (
        ("rigor", "Rigor:", done_study.rigor == p06.rigor),
        ("clock", "Clock:", abs(float(done_study.schedule.get("t_end") or 0)
                                - float(p06.clock.get("t_end") or 0)) < 1e-9),
        ("title", "Title:", done_study.title == p06.title),
        ("kind", "Kind of study:", done_study.study_type == p06.study_type)):
    lines = said(start)
    marked = any("not applied" in line for line in lines)
    check(f"KEPT {field}: the line is marked 'not applied' exactly when Apply "
          "does not use its value",
          lines and marked == (not used), (used, lines))
blank_draft = held("How hot does the wall get when 4 kW heats it for 2 hours?",
                   {"title": "Wall temperature", "study_type": "transient",
                    "rigor": "design",
                    "goals": [{"ask": "how hot does the wall get",
                               "evidence": "How hot does the wall get",
                               "quantity": "temperature", "where": ["Wall"]}]},
                   {"loads": [{"load": "heat_load", "value": 4000,
                               "note": "4 kW heats it", "where": ["Wall"]}],
                    "t_end_seconds": 7200.0, "t_end_note": "for 2 hours"})
check("KEPT on a blank study no top line is marked: a draft fills every field",
      not any("not applied" in line for _h, lines in blank_draft.describe()[:4]
              for line in lines), blank_draft.describe()[:4])
stated = g4autofill.Planner(
    Recorded(dict(P06_Q, rigor="sizing"),
             dict(P06_C, t_end_seconds=600.0, t_end_note="for 10 minutes")),
    slab_spec, study=copy.deepcopy(slab)).run(
        P06_TEXT + " Run it for 10 minutes; a rough sizing is enough.")
bracket, bracket_spec = shipped("bracket_study.json")
two_there = g4autofill.Planner(Recorded(
    {"title": "Bracket below melting", "study_type": "transient", "rigor": "design",
     "goals": [{"ask": "Does the bracket's temperature stay below its melting point",
                "evidence": "Does the bracket's temperature stay below its melting point",
                "quantity": "temperature", "where": ["Bracket"],
                "against": "melt_generic"}]},
    {"loads": [], "t_end_seconds": 3600.0, "t_end_note": ""}),
    bracket_spec, study=copy.deepcopy(bracket)).run(
        "Does the bracket's temperature stay below its melting point?")
goal_lines = [line for _h, lines in two_there.describe() for line in lines
              if line.startswith("Goal:")]
check("KEPT a goal Apply cannot place (the study has several there) is marked on "
      "its own line",
      two_there.ambiguous_goals and goal_lines and all(
          "not applied: the study has more than one goal there" in line
          for line in goal_lines),
      (two_there.ambiguous_goals,
       [(g.quantity, g.where, g.reduce) for g in bracket.goals], goal_lines))
check("KEPT a clock the description states is used, and its line is not marked",
      stated.clock_stated and said and not any(
          "not applied" in line for _h, lines in stated.describe()
          for line in lines if line.startswith("Clock:")),
      [line for _h, lines in stated.describe() for line in lines
       if line.startswith(("Clock:", "Rigor:"))])

# Gate, on b008872: the marks restated Apply's rules in a second place, and a
# display that can drift from what Apply does is the two-clocks fault waiting
# to come back. The marks are tied to Apply: change what Apply keeps, and the
# marks follow. Two drifts are simulated around the real _apply_in_place, on
# the slab study made steady_state (so the kind differs too) - one where Apply
# starts to take the draft's rigor and title, one where it starts to take the
# draft's kind of study.
real_in_place = g4autofill._apply_in_place


def takes_rigor_and_title(draft, study, *a, **k):
    done = real_in_place(draft, study, *a, **k)
    study.rigor, study.title = draft.rigor, draft.title
    return done


def takes_kind(draft, study, *a, **k):
    done = real_in_place(draft, study, *a, **k)
    study.study_type = draft.study_type
    return done


for label, drift, expect in (
        ("Apply takes the draft's rigor and title", takes_rigor_and_title,
         {"clock", "study_type"}),
        ("Apply takes the draft's kind", takes_kind,
         {"clock", "rigor", "title"})):
    target = copy.deepcopy(slab)
    target.study_type = "steady_state"
    g4autofill._apply_in_place = drift
    try:
        drifted = g4autofill.Planner(Recorded(P06_Q, P06_C, P06_S), slab_spec,
                                     study=target).run(P06_TEXT)
    finally:
        g4autofill._apply_in_place = real_in_place
    check(f"KEPT the marks follow what Apply does ({label}): marked are "
          f"{sorted(expect)}",
          set(drifted.kept) == expect, sorted(drifted.kept))


# ===========================================================================
# ADDS - a required question Apply brings is said as Apply's (made after held-out 2)
# ===========================================================================
# The dry drive (P06 on slab_too_hot_study): the study asks nothing before
# Apply (its CalculiX engine publishes Slab's temperature on a mesh); after it,
# the added goal temperature_max brings the 1-D method and the study's own
# max(x+) goal asks for a mesh (llm_measurements/merge/required_probe.log).
# The draft said "The study still has 1 required answer(s): ..." - as if it had
# been there. Gate's rule: the audit compares the required answers of the
# study the draft makes with the target's own; a new one is said as Apply's,
# naming the added or changed thing that raises it where the audit can tell;
# "still has" only for a question the study already had.

attention_lines = list(p06.warnings)
adds = [w for w in attention_lines if w.startswith(
    "Apply adds this question - the study asks nothing about it now; it is a "
    "required answer:")]
check("ADDS P06 on the slab study: the question is said as Apply's, the study "
      "asks nothing about it now",
      len(adds) == 1 and "largest value on face x+ of temperature in Slab" in adds[0],
      attention_lines)
check("ADDS ...and it names what raises it: the added goal temperature_max in Slab",
      adds and "the added goal temperature_max in Slab" in adds[0], adds)
check("ADDS ...and nothing says the study 'still has' it",
      not any("still has" in w for w in attention_lines), attention_lines)
check("ADDS ...and the draft's required list still holds it (N1)",
      any("largest value on face x+" in q for q in p06.required), p06.required)

asks_already, _choice = k2_slab()
own_required = [o.question for o in asks_already.open
                if not o.answered() and o.blocking]
before_draft = g4autofill.Planner(Recorded(P06_Q, P06_C, P06_S), slab_spec,
                                  study=asks_already).run(P06_TEXT)
still = [w for w in before_draft.warnings if w.startswith("The study still has")]
check("ADDS a question the study already asks is still said 'still has', and "
      "not as Apply's",
      own_required and still and all(q[:60] in still[0] for q in own_required)
      and not any(w.startswith("Apply adds this question") and q[:60] in w
                  for w in before_draft.warnings for q in own_required),
      (own_required, before_draft.warnings))
check("ADDS on a blank study nothing is said as Apply's: a draft fills every field",
      not any(w.startswith("Apply adds this question") for w in blank_draft.warnings),
      blank_draft.warnings)


# ===========================================================================
# SEEN - the review is on screen, not only in its widget (a defect of main)
# ===========================================================================
# The real window, recorded on 4 October at 23:45 (llm_measurements/
# drive/shots_c2f584e): the drafting window's review pane was EMPTY while its
# Text held the banner and the draft. The Text and its Scrollbar were made as
# children of the dialog BEFORE the Panedwindow, then packed in_ its "words"
# frame; a sibling made later stacks above, so the frame covered them. Main's
# code since 297634e. Every check here, and every dry drive, read the widget -
# none what a person sees. Checked in a window that is never shown: a withdrawn
# window is not laid out (the Text is 1x1 there, and winfo_containing answers
# None), so what can be checked hidden is the stacking - that the second
# recorded pass checks on the picture itself.

import tkinter as tk


def _sibling_of(widget, parent):
    """The ancestor of `widget` (itself included) whose parent is `parent`."""
    while widget is not None and widget.master is not parent:
        widget = widget.master
    return widget


def covered_slaves(top):
    """Every widget under `top` laid out in_ a master that is not its parent
    and stacked below that master's line (so the master draws over it):
    [(widget, master)]."""
    found, todo = [], [top]
    while todo:
        widget = todo.pop()
        todo.extend(widget.winfo_children())
        manager = widget.winfo_manager()
        info = {"pack": getattr(widget, "pack_info", None),
                "grid": getattr(widget, "grid_info", None),
                "place": getattr(widget, "place_info", None)}.get(manager)
        if info is None:
            continue
        master = info().get("in")
        if master is None or master is widget.master:
            continue
        line = _sibling_of(master, widget.master)
        order = widget.master.winfo_children()
        if line is not None and order.index(line) > order.index(widget):
            found.append((str(widget), str(master)))
    return found


try:
    import theme
    _root = tk.Tk()
    _root.withdraw()
    theme.apply(_root)
    _root.fonts = theme.Fonts(_root)
    _first_look, _grab = g4llmui.AutofillDialog._first_look, tk.Misc.grab_set
    _toplevel = tk.Toplevel.__init__

    def _withdrawn(self, *a, **k):
        _toplevel(self, *a, **k)
        self.withdraw()
    g4llmui.AutofillDialog._first_look = lambda self: None   # no server asked
    tk.Misc.grab_set = lambda self: None                     # no grab hidden
    tk.Toplevel.__init__ = _withdrawn
    try:
        seen_study, seen_spec = shipped("slab_too_hot_study.json")
        dialog = g4llmui.AutofillDialog(_root, seen_spec, seen_study)
        dialog.update_idletasks()
        covered = covered_slaves(dialog)
        out_chain, widget = [], dialog.out
        while widget is not None:
            out_chain.append(widget)
            widget = widget.master
        panes = [w for w in dialog.winfo_children()
                 if w.winfo_class() == "TPanedwindow"]
        words = panes[0].panes()[0] if panes else None
        in_words = words is not None and any(str(w) == str(words) for w in out_chain)
    finally:
        g4llmui.AutofillDialog._first_look, tk.Misc.grab_set = _first_look, _grab
        tk.Toplevel.__init__ = _toplevel
    check("SEEN no widget in the drafting window is laid out in a master that "
          "stacks above it (so the master would cover it)",
          not covered, covered)
    check("SEEN the review Text lies inside the words pane of the window",
          in_words, ([str(w) for w in out_chain], str(words)))
    _root.destroy()
except tk.TclError as e:
    check("SEEN the drafting window can be built hidden (Tk is usable here)",
          False, f"{type(e).__name__}: {e}")


# ===========================================================================
# VALUE, UNITS, WORD, MOMENT (review of the merge, L1, 5 October 2026): a
# number from the model is kept only when it is a number its quote states.
# ===========================================================================

# -- VALUE: a method question's `value` ---------------------------------------
spec = vessel()
planner = g4autofill.Planner(None, spec)
hot = g4study.Open(question="What sets the temperature in Wall?",
                   quantity="temperature", where="Wall", blocking=True,
                   kind="choice",
                   options=[("heat", "stack_1d", "Heat - a profile")])
unitless = g4study.Open(question="What sets the fatigue usage in Wall?",
                        quantity="fatigue_usage", where="Wall", blocking=True,
                        kind="choice", options=[])


def value_answer(hole, request, value, evidence):
    probe = g4autofill.Draft()

    class One:
        def chat_json(self, *_a, **_k):
            return {"answers": [{"question": 0, "value": value,
                                 "evidence": evidence, "why": "scripted"}]}

    planner.client = One()
    planner._answer_method_batch(request, probe, [hole])
    return probe


HELD = "Hold the wall at 500 K."
for hole, request, value, evidence, kept, why in (
        # Reviewer's case: the quote is real and holds a digit, not this one
        (hot, MOVES, 42.0, "after 10 seconds", None, "states no number in K"),
        # its own number, but a time: not a temperature
        (hot, MOVES, 10.0, "after 10 seconds", None, "states no number in K"),
        (hot, HELD, 500.0, "at 500 K", 500.0, ""),
        # converted to the question's unit, as a method setting's is
        (hot, "Hold the wall at 226.85 C.", 500.0, "at 226.85 C", 500.0, ""),
        # a different number than the quote's: not kept, and not replaced
        (hot, HELD, 600.0, "at 500 K", None, "states 500 K, not 600"),
        # a bare number with no unit does not say it is a temperature
        (hot, "Hold the wall at 500 all day.", 500.0, "at 500", None,
         "states no number in K"),
        (hot, "The hot face is held at 310 K and the cold face at 300 K.",
         310.0, "held at 310 K and the cold face at 300 K", None,
         "2 different numbers in K"),
        # a quantity with no unit: only a bare number of the quote answers it
        (unitless, "Keep the usage factor at 0.4 or less.", 0.4,
         "usage factor at 0.4", 0.4, ""),
        (unitless, MOVES, 10.0, "after 10 seconds", None,
         "states no bare number"),
        (unitless, "Keep the usage factor between 0.4 and 0.5 in use.", 0.4,
         "between 0.4 and 0.5", None, "2 different numbers")):
    probe = value_answer(hole, request, value, evidence)
    got = [a for _h, a, _w in probe.answers]
    said = " | ".join(probe.warnings)
    if kept is None:
        check(f"VALUE {value:g} quoted {evidence!r} for {hole.quantity} is not "
              f"kept, the question stays asked, and the draft says why "
              f"({why!r})",
              not got and hole.question in said and why in said, (got, said))
    else:
        check(f"VALUE {value:g} quoted {evidence!r} for {hole.quantity} is kept "
              f"as {kept:g}", len(got) == 1 and _close(got[0], kept),
              (got, said))

# Reviewer's end to end (tests/repro_trackL.py, its one-box system): neither
# the 42 nor the 10 reaches the study.
box = g4gen.default_config()
box["volumes"] = [{"name": "Wall", "shape": "box",
                   "params": {"half_x": 1.0, "half_y": 1.0, "half_z": 1.0},
                   "unit": "cm", "material": "G4_Fe", "mother": "World",
                   "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm"}]
spec = g4regions.SystemSpec.from_config(box)
planner = g4autofill.Planner(None, spec)
asked = g4study.Study("probe")
asked.goals = [g4study.Goal("temperature", "temperature", ["Wall"], id="g1")]
asked.resolve(g4catalog.SystemView(spec))
required = [o for o in asked.open if o.kind in g4study.Open.ANSWERED_BY_A_VALUE
            and not o.answered()]
check("VALUE a temperature goal on Wall raises a required question a value "
      "answers (precondition)", required,
      [(o.kind, o.question) for o in asked.open])
for value in (42.0, 10.0):
    for hole in required:
        probe = value_answer(hole, MOVES, value, "after 10 seconds")
        planner._audit(probe, MOVES)
        target = g4study.Study.from_dict(asked.to_dict())
        done = g4autofill._apply_in_place(probe, target, spec=spec)
        target.resolve(g4catalog.SystemView(spec))
        check(f"VALUE ...end to end, {value:g} from 'after 10 seconds' leaves "
              f"'{hole.question[:40]}' asked in the applied study",
              any(o.question == hole.question and o.answer is None
                  for o in target.open)
              and not any("nswered" in d for d in done),
              ([(o.question[:40], o.answer) for o in target.open], done))

# -- UNITS: a method setting in a unit the validator could not read ----------
# Kept with only "Check ...": the number was never tied to its quote. Now it is
# read as written in the setting's own unit (as stated_in_request reads a
# load's), or dropped.
for request, quote, given, kept in (
        ("The wall is cooled with a film coefficient of 25 W/m2/K.",
         "film coefficient of 25 W/m2/K", 50.0, 25.0),
        ("The wall is cooled with a film coefficient of 25 W/m2/K.",
         "film coefficient of 25 W/m2/K", 25.0, 25.0),
        ("The wall is cooled with a film coefficient of 25 on its outer face.",
         "film coefficient of 25", 50.0, None)):
    probe = g4autofill.Draft()
    planner._read_method_params({"params": {"h": given},
                                 "param_evidence": {"h": quote}},
                                "convection/wall_film", request, probe)
    got = probe.method_params.get("convection/wall_film", {}).get("h")
    check(f"UNITS the model's {given:g} W/m2/K quoted {quote!r} is "
          + (f"{kept:g}" if kept is not None else "not kept"),
          (got is None) if kept is None else (got is not None
                                              and _close(got, kept)),
          (got, probe.repairs, probe.warnings))

# -- BARE: a method setting with no unit ----------------------------------------
# J06 (held-out 2, runs 2 and 3): a trip's limit, which has no unit, was set to
# 5 from "the 5 kW wall heater trips" - the quote's first number, in kW.
TRIP = "Ninety seconds in, the 5 kW wall heater trips. It trips at 0.5 of full power."
for quote, given, kept in (("the 5 kW wall heater trips", 5000.0, None),
                           ("the 5 kW wall heater trips", 5.0, None),
                           ("It trips at 0.5 of full power", 0.5, 0.5),
                           ("It trips at 0.5 of full power", 0.6, 0.5)):
    probe = g4autofill.Draft()
    planner._read_method_params({"params": {"limit": given},
                                 "param_evidence": {"limit": quote}},
                                "trips/threshold", TRIP, probe)
    got = probe.method_params.get("trips/threshold", {}).get("limit")
    check(f"BARE a trip's limit (no unit) {given:g} quoted {quote!r} is "
          + (f"{kept:g}" if kept is not None else "not kept, and said"),
          (got is None and any("bare number" in r for r in probe.repairs))
          if kept is None else (got is not None and _close(got, kept)),
          (got, probe.repairs, probe.warnings))

# -- WORD: a pressure backed by a word, not a number --------------------------
# "vacuum", "atmospheric": the word is evidence of the condition, and of its
# own number only - not of whatever number the model wrote beside it.
WORD_C = "The wall sits in {} and is heated with 4 kW. How hot does it get?"
for words, given, kept in (("vacuum", 0.0, 0.0), ("vacuum", 101325.0, None),
                           ("atmospheric air", 101325.0, 101325.0),
                           ("atmospheric air", 2e5, None)):
    text = WORD_C.format(words)
    draft = held(text, {"title": "t", "study_type": "transient",
                        "rigor": "design",
                        "goals": [{"ask": "How hot does it get",
                                   "evidence": "How hot does it get",
                                   "quantity": "temperature",
                                   "where": ["Wall"]}]},
                 {"loads": [{"load": "ambient_pressure", "value": given,
                             "note": words, "where": ["Wall"]},
                            {"load": "heat_load", "value": 4000,
                             "note": "heated with 4 kW", "where": ["Wall"]}],
                  "t_end_seconds": 3600, "t_end_note": ""})
    got = [load.value for load in draft.loads if load.load == "ambient_pressure"]
    check(f"WORD ambient pressure {given:g} Pa on the word {words!r} is "
          + (f"kept as {kept:g}" if kept is not None else "not kept, and said"),
          (got == [] and any("ambient pressure" in r.lower()
                             for r in draft.repairs + draft.warnings))
          if kept is None else (len(got) == 1 and _close(got[0], kept)),
          (got, draft.repairs))


# -- STOP: a number that ends a sentence ------------------------------------------
for quote, paragraph, inside in (
        ("factor is 1.02", "The multiplication factor is 1.02.", True),
        ("factor is 1.02", "The multiplication factor is 1.02. It holds.", True),
        ("factor is 1.02", "The multiplication factor is 1.02", True),
        ("held at 500", "The wall is held at 500.", True),
        # a number that goes on is still not this one
        ("factor is 1", "The multiplication factor is 1.02.", False),
        ("is 1.02", "It is 1.025 at the start.", False),
        ("is 1.02", "It is 1.02.5 at the start.", False),
        ("15 bar", "It runs at 1.5 bar.", False),
        ("5 bar", "It runs at -5 bar.", False)):
    check(f"STOP {quote!r} is {'' if inside else 'not '}in {paragraph!r}",
          g4autofill.quoted_in(quote, paragraph) == inside,
          g4autofill.quoted_in(quote, paragraph))
k_eff = g4study.Open(question="What sets the k_eff? Nothing here works it out",
                     quantity="k_eff", where="Wall", blocking=True,
                     kind="state", options=[])
probe = value_answer(k_eff, "The multiplication factor is 1.02.", 1.02,
                     "factor is 1.02")
check("STOP ...so k_eff 1.02 quoted at the sentence's end is kept (T13)",
      [a for _h, a, _w in probe.answers] == [1.02],
      ([a for _h, a, _w in probe.answers], probe.warnings))


# -- SAID: what a refused quote does state ------------------------------------------
dense = g4study.Open(question="What sets the power density in Wall? Nothing here "
                              "works it out", quantity="power_density",
                     where="Wall", blocking=True, kind="state", options=[])
for value in (5000.0, 5.0):
    probe = value_answer(dense, "Power density is 5 kW/m3 in the wall.", value,
                         "is 5 kW/m3")
    said = " | ".join(probe.warnings)
    check(f"SAID {value:g} W/m3 from 'is 5 kW/m3' is refused, saying the quote "
          "states 5 kW/m3 and it is not converted",
          not probe.answers and "states 5 kW/m3" in said
          and "not converted" in said, (probe.answers, said))
probe = g4autofill.Draft()
planner._read_method_params(
    {"params": {"h": 2500.0},
     "param_evidence": {"h": "film coefficient of 2.5 kW/m2/K"}},
    "convection/wall_film",
    "The wall is cooled with a film coefficient of 2.5 kW/m2/K on its face.",
    probe)
said = " | ".join(probe.repairs)
check("SAID ...and a setting in W/m2/K from '2.5 kW/m2/K' is dropped, saying "
      "the same",
      "convection/wall_film" not in probe.method_params
      and "2.5 kW/m2/K" in said and "not converted" in said,
      (probe.method_params, said))


# -- SAMPLES: the model's sample count -------------------------------------------
def sampled(text, samples):
    return held(text, {"title": "t", "study_type": "transient",
                       "rigor": "design",
                       "goals": [{"ask": "How hot does the wall get",
                                  "evidence": "How hot does the wall get",
                                  "quantity": "temperature",
                                  "where": ["Wall"]}]},
                {"loads": [], "t_end_seconds": 3600, "t_end_note": "",
                 "samples": samples})


STATED = "Take 200 samples. How hot does the wall get?"
for text, given, kept, said in (
        (STATED, 200, 200, False),
        # Turkish
        ("200 örnek al. How hot does the wall get?", 200, 200, False),
        # stated, but not this number
        (STATED, 300, None, True),
        # the paragraph states no count at all
        ("How hot does the wall get?", 500, None, True),
        # a 100 written for a heater is no sample count; the model's 100 is
        # the study's own, so nothing is said
        ("A 100 kW heater. How hot does the wall get?", 100, None, False)):
    draft = sampled(text, given)
    line = any("sample" in n.lower() for n in draft.notes + draft.warnings)
    check(f"SAMPLES the model's {given} in {text!r} is "
          + (f"kept as {kept}" if kept is not None else "not kept")
          + (", and said" if said else ", nothing said"),
          draft.samples == kept and line == said,
          (draft.samples, draft.notes, draft.warnings))


# -- MOMENT: a goal's time --------------------------------------------------------
# J06, H22: the model's at_seconds was kept whatever the goal's words said
# (1500 s for "a quarter of an hour", 180 days for "15 years").
def moment(text, evidence, at, quantity="temperature"):
    draft = held(text, {"title": "t", "study_type": "transient",
                        "rigor": "design",
                        "goals": [{"ask": evidence, "evidence": evidence,
                                   "quantity": quantity, "where": ["Wall"],
                                   "at_seconds": at}]},
                 {"loads": [], "t_end_seconds": 3600, "t_end_note": ""})
    return draft, [g.at for g in draft.goals]


QUARTER = "What is the wall temperature after a quarter of an hour?"
draft, ats = moment(QUARTER, QUARTER, 1500)
check("MOMENT a goal's 1500 s whose words say 'a quarter of an hour' is 900 s, "
      "and the correction is said (J06)",
      len(ats) == 1 and ats[0] is not None and _close(ats[0], 900.0)
      and any("quarter of an hour" in r for r in draft.repairs),
      (ats, draft.repairs))
draft, ats = moment(QUARTER, QUARTER, 900)
check("MOMENT ...and a goal's 900 s there is kept as it is, nothing said",
      len(ats) == 1 and ats[0] is not None and _close(ats[0], 900.0)
      and not any("quarter of an hour" in r for r in draft.repairs),
      (ats, draft.repairs))
draft, ats = moment(H22_TEXT, H22_TEXT.split(" Does")[0], 15552000,
                    "creep_strain")
check("MOMENT a goal's 180 days whose words say '15 years' is 15 years (H22)",
      len(ats) == 1 and ats[0] is not None
      and _close(ats[0], g4autofill.duration_in_request("15 years", H22_TEXT)),
      (ats, draft.repairs))
LOSS = "Over forty years, how much of the wall does corrosion take away?"
draft, ats = moment(LOSS, "how much of the wall does corrosion take away",
                    3650000, "wall_loss")
check("MOMENT a goal whose words state no time, at a time the paragraph does "
      "not state either, keeps no time, and the draft says so (T03)",
      ats == [None] and any("moment" in w for w in draft.warnings),
      (ats, draft.warnings))
END = ("A 4 kW heater on the wall is switched off 15 seconds before the end of "
       "a one-minute run. How hot is the wall at the end?")
draft, ats = moment(END, "How hot is the wall at the end?", 60)
check("MOMENT ...and one at a time the paragraph states elsewhere keeps it "
      "(J05: 'a one-minute run', 60 s)",
      len(ats) == 1 and ats[0] is not None and _close(ats[0], 60.0),
      (ats, draft.warnings))


# ===========================================================================
# The evaluation's own selftest, run here so nobody has to remember it
# ===========================================================================
# Gate, on 3303370: the harness selftest failed unseen across four commits
# because running it was a habit. A shipped test runs it now.

import contextlib
import io

import eval_autofill

with contextlib.redirect_stdout(io.StringIO()) as said:
    failed = eval_autofill.selftest()
check("the evaluation harness's selftest passes", failed == 0,
      [line for line in said.getvalue().splitlines() if line.startswith("FAIL")])


# ===========================================================================
# THE REPORT never dies on what the console cannot print (Gate, 13 October
# 2026). Coder's run_all of 13 October: a check failed under the eight jobs,
# its detail holding a Turkish Windows message ("bağlantı", U+0131); the
# cp1252 console raised on printing it, so the failing check's name was lost
# and the whole group read "it raised". What the stream cannot encode is
# replaced; the check is always named.
# ===========================================================================

import sys


def printable(text, out):
    encoding = getattr(out, "encoding", None) or "utf-8"
    return text.encode(encoding, "replace").decode(encoding)


def report(checks, out=None, retried=None):
    """Each check, the retries after a stand-in server's reset, and the
    count, printed to `out`; returns how many checks failed."""
    out = out or sys.stdout
    retried = RETRIED if retried is None else retried
    width = max(len(c) for c, _o, _d in checks)
    for claim, ok, detail in checks:
        print(printable(f"{'OK  ' if ok else 'FAIL'} {claim.ljust(width)}"
                        + ("" if ok else f"\n     {detail}"), out), file=out)
    for what, words in retried:
        print(printable(f"RETRIED {what}: {words} - {HARNESS}", out), file=out)
    failed = sum(1 for _c, ok, _d in checks if not ok)
    print(f"\n{len(retried)} request(s) asked once more after a stand-in "
          f"server's reset", file=out)
    print(f"{len(checks)} checks, {failed} failed", file=out)
    return failed


TURKISH = ("could not reach http://127.0.0.1:1/api/chat: [WinError 10054] "
           "Varolan bir bağlantı uzaktaki bir ana bilgisayar tarafından zorla "
           "kapatıldı")
console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")
try:
    report([("a check that held", True, ""),
            ("a check that failed", False, (HARNESS, TURKISH))], console,
           retried=[("a request", TURKISH)])
    console.flush()
    printed = console.buffer.getvalue().decode("cp1252")
except UnicodeEncodeError as e:
    printed = f"raised {type(e).__name__}: {e}"
check("PRINT a failing check whose detail holds U+0131 is printed on a cp1252 "
      "console - named, its detail and the retry shown, never raised",
      "FAIL a check that failed" in printed and "WinError 10054" in printed
      and HARNESS in printed and "RETRIED a request" in printed
      and "1 request(s) asked once more" in printed
      and printed.rstrip().endswith("2 checks, 1 failed"), printed)


if __name__ == "__main__":
    raise SystemExit(1 if report(CHECKS) else 0)
