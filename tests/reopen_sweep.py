"""
What the app gives back of every shipped study and engine example.

Stage 5c found the app re-deriving what a file had stated - 14 of the 16
engine examples reopened as a different study - and, at its end, three shipped
studies that compile as saved and are refused after one re-resolve. Stage 5d
states the rule underneath: resolving a study that is already resolved changes
nothing, and what a file states is kept unless the user changes what it
depends on, and then what is dropped is named. This sweep measures that rule,
and with `--enforce` it judges it. It needs no solver and runs to the end
whatever it finds.

For every `studies/*.json` and `examples/engines/*study*.json`, against the
file as saved - compiled (Study.load, then compile: what the snapshot runs),
and as the document it is:

  open       the app's Open study: the same plan, and the same statement
  resolve    open, one re-resolve - what any later choice on the review page
             does: the same plan, and the same statement
  twice      open, resolve, resolve: the study, and the resolver's notes, are
             what they were after one
  kept       open, resolve, save: every value the file states is in the saved
             file and equal, and nothing is added but the resolver's account -
             couplings, and questions still open. An answered question is its
             author's statement. A file that already holds an account - it
             was exported resolved - comes back with the same one. A pin mark
             is content: it decides what the next resolve does
  fixed      open that saved file, resolve, save again: the same bytes
  reopen     that saved file, opened, and opened and resolved: both compile
             to what the original does
  api        Study.load, resolve - the door scripts and tests use, with no app
             in it: the same plan, and the same statement
  fresh      the file's questions with none of its answers' physics - goals,
             loads, stated inputs, answered questions - resolved once and
             twice: idempotence where nothing is kept. It compares the study
             with itself, not with the file
  made       a file the app itself would write: that study made from its
             questions, resolved and saved; then Study.load, resolve, save -
             the same bytes, and the same plan. The shipped files hold almost
             no open questions; a study made here does - "what is heating it?
             provisionally, a heat load" - and they are its author's record
             that a default was assumed

and an edit tier, driven through the app's own handlers with their dialogs
answered for them (`SystemFlow._add_goal`, `_change_method`,
`_add_phenomenon`, `_remove_goal`), each followed by the one re-resolve the
app makes:

  +goal      a goal on a quantity nothing in the file owns, in one body: after
             the re-resolve it has an owner or a question still open - never
             neither, and an answer nobody gave is not a question
  method     one domain switched to another built method
  +phen      a phenomenon added in one body
  -goal      the last goal removed
  method<>   a method switched and switched back
  +-goal     a goal added and removed again
  +deficit   a goal on a body's mesh_deficit (stage 6b): owned where one
             engine meshes the body, refused naming both where two do, a gap
             question where none does - each of the three shown somewhere
             in the corpus, and a built wall two engines mesh is the third
  +field     a goal on the largest value of what the file already answers in
             a body (stage 7): wired where it is a field there, mended where
             the go-back takes the resolver's own producer back, asked where
             the producer is the study's own choice or nothing adoptable is a
             field - a field question that blocks, that the compile names,
             and that a save, a reopen and two resolves give back as it was;
             each of the three shown somewhere in the corpus

each of the first four `same` when the edit took effect; every record the file stated and
the edit did not touch - domain, engine use, load, stated input, goal, answer,
pin mark - is as it was, one for one; and whatever went or changed is named by
a note of a resolve the edit caused: a note that begins with the thing's name
and says it went or what it was stated as. Whether the edited study still
compiles is reported beside it, and judged only where the choice was the
resolver's: a user may choose a method the rest of the study refuses, but
where a goal made the resolver pick one - or the compiler's model step says
the domain that refused is one the resolver adopted, in any column - a
refusal has to be one of the known ones (`D3_REFUSED`), and a known one has
to be refused still, by the same name. Stage 5d measured that defect and
handed it on; stage 6b mended all fifteen cases - the resolver now asks the
compiler and goes back - so the list is empty, and a case that comes back is
a failure. The refusals that are the user's own answers are listed too
(`USER_REFUSED`), each by the words it is refused with, so that "they stay
refused, each named" is judged and not counted.

The last two are `same` when an edit undone is undone: the stated records, the
questions still open and what is held as left unfed are what they were before
the edit. What is held is decided by the study as it stands, not by the path
taken to it; `twice` cannot see that, because the state that differed rode in
the questions.

A plan is `same` when it is wired and what it would run is the saved file's:
the same domains in the coupled model, each on the same bodies with the same
parameters; the same blocks, each built from the same numbers - an engine's
usage and settings, a constant's value; the same connections; the same
solver settings. Counted, not collected into sets: one of two identical
things gone is a difference. Most shipped studies have no connections at all -
their physics is all inside the coupled model - so connections alone would
call a study that now runs other physics the same. "Wired" is asked, not
"ready", so a machine without the solvers measures the same thing as one with
them.

A file with a top-level key this sweep does not know fails every column: a new
kind of record in a study has to be classed here, stated or derived, in the
commit that adds it.

Stage 6's records - a CAD part as a body, and the names on its faces - are
inside `model`, which is stated and compared all the way down, so they are
kept or the file is `different`; `bracket_study.json` and
`tube_part_study.json` are in the corpus so that there is one to keep, and the
self-test drops a named face on the way to the file and needs that caught. One
thing about a part is compared as what it means and not as it is spelled: its
path. A study writes it relative to itself where the part is beside it, and
this sweep saves into other folders, where the same file is written where it
is. Every document is read here with its parts' paths resolved against its own
folder, so `same` means the same file. That a study saved beside its part is
the same bytes is `tests/test_cad_parts.py`'s.

Stage 6b's one new record is a connection's `volume_tolerance`: the most a
description of a body may differ from its geometry before a run is refused. It
lives in an engine use's params, which are stated and compared with them;
`bracket_study.json` states one so there is one to keep, and the self-test
drops it on the way to the file and needs that caught.

Its milestone 3b adds a body's `rotation`, {"axis": [x, y, z], "angle":
degrees}, beside its `pos`: inside `model`, stated and compared all the way
down like the rest of a body. `wall_placed_study.json` states one - its upper
slab, from a file of its own, turned and placed onto the lower - so there is
one to keep, and the self-test drops it on the way to the file and needs that
caught.

Its milestone 3c adds a body's `repeat`, the rule that places it more than
once: inside `model`, stated and compared like the rest of a body.
`tube_bank_study.json` states one - its tube, written once and placed 3 x 3 -
so there is one to keep, and the self-test breaks it on the way to the file
two ways and needs both caught: the rule dropped, and the rule written out as
the bodies it places, which would make a file's size depend on the count.

Stage 7b's milestone M1a adds a record kind beside the study: a saved run
(`g4runfile`), a folder of run.json and fields.vtkhdf. It is classed here
from its first commit (Gate's C2(d)): a table of its own, one row per run
saved - study 27 into a folder chosen for it, and the slab, whose fields are
on a mesh, into the app's runs folder (pointed into a temporary folder):

  saved      the run is written where it was asked, outside the repository,
             and where is said
  reopen     `g4runfile.load` gives back every written attribute and every
             field sample bit for bit, and says nothing
  record     the record's schema and version, the study and its digest, the
             fields file's sha256, and every body with matter listed

and the self-test breaks a saved slab two ways and needs each refused by
name: its fields file changed after it was written, and its description
edited to name another file beside it.

    python tests/reopen_sweep.py              the table
    python tests/reopen_sweep.py --json out   and every difference, as JSON
    python tests/reopen_sweep.py --enforce    exit 1 on anything not `same`
    python tests/reopen_sweep.py --selftest   break the resolver and the app's
                                              open, and check the sweep says so
    python tests/reopen_sweep.py 08 19        only files whose name has 08 or 19
"""

import glob
import copy
import json
import os
import re
import shutil
import sys
import tempfile
from collections import Counter
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4cad            # noqa: E402
import g4catalog        # noqa: E402
import g4compile        # noqa: E402
import g4engine         # noqa: E402
import g4interview      # noqa: E402
import g4runfile        # noqa: E402
import g4study          # noqa: E402

# What a study file holds, by who says it. STATED is the author's: the keep
# rule covers it and a re-resolve may not add to it. DERIVED is the
# resolver's account of the rest, rebuilt from it - but an answered question
# in `open` is the author's too (`answers`). FIXED is the envelope.
STATED = ("title", "study", "goals", "have", "loads", "domains", "engines",
          "vary", "schedule", "outputs", "model")
DERIVED = ("couplings", "open")
FIXED = ("format", "version")

ADDRESS = re.compile(r" at 0x[0-9A-Fa-f]+")
COLUMNS = ("saved", "open", "resolve", "twice", "kept", "fixed", "reopen",
           "api", "fresh", "made")
NO_APP = ("api", "fresh", "made")       # columns that never open the app
EDITS = ("+goal", "method", "+phen", "-goal", "method<>", "+-goal", "+deficit",
         "+field")

# Goals a hold on what a file left unfed once swallowed (problems_stage5d_start
# section 4, F2): asked of these files beside the one picked by rule.
NAMED_GOALS = {"09_": ("temperature", "T1"), "05_": ("dpa", "Fuel"),
               "03_": ("neutron_flux", "Waste"),
               # The built rod's point: a stress asked of its lumped cladding,
               # beside the gradient its file states in the fuel (`built_cases`).
               "rod_split_study": ("stress_vm", "Clad")}
# Stage 5c's second refusal: 08 with fatigue added, which adopts a stress
# method the kept heat model refuses.
NAMED_PHENOMENA = {"08_": ("fatigue", "Stack")}
# Asked first where nothing owns them: what a person adds to a study far more
# often than the catalogue's first name in the alphabet.
PREFERRED = ["temperature", "stress_vm", "fatigue_usage"]
# How the resolver says a thing went, or was changed (`Study._went`,
# `Study._say_unfed`). A note that only mentions a thing does not name its
# going.
NAMING = ("went with it", "was stated")

# Edits after which the resolver's own choice leaves a study the compiler
# refuses (D3): {(column, file prefix): what the refusal names}. Stage 5d
# measured it and handed it on. There were sixteen: a gradient stress
# recommended beside one temperature, fourteen times after a goal and once
# after 08's added fatigue; and 11's one-dimensional stack recommended between
# touching boxes, which stage 6 mended (two boxes that meet face to face say
# which face themselves). Stage 6b mended the fifteen: the resolver asks the
# compiler's model step of what it adopted and goes back on what it refuses
# (`Study._go_back`). A case back on this list is a defect back, and has to be
# refused by the words written here.
GRADIENT = "thermal_stress.gradient_1d"
D3_REFUSED = {}
# Edits after which the resolver chose nothing and left the choice asked, and
# the compiler refuses the study for that open question, not for anything the
# resolver adopted: {(column, file prefix): the refusal's words}, judged as
# D3_REFUSED's are - refused by exactly these words, or the row fails. The
# cantera gas's activation, every candidate set aside, ran "compile: wired"
# until stage B5's later item G-10 (R-639, R-737).
OPEN_CHOICE_REFUSED = {
    ("+goal", "cantera_study"): (
        "an open question of this study: nothing is chosen to produce "
        "activation in Gas"),
}
# Columns in which the physics after the edit is the resolver's choice. In
# `method` and `+phen` it is the user's, and a refusal there is an answer -
# unless the compiler says the domain that refused is one the resolver
# adopted (`Compiled.resolvers`), as 08's stress under the fatigue a user adds.
RESOLVERS_CHOICE = ("+goal", "-goal")
# The refusals that are answers - the user's own choice, refused - measured on
# 21 September 2026 and each held to the words it is refused with, so that
# "they stay refused, each named" is a judgement and not a count: heat added
# on a body an engine already heats (+phen), and a method switched to one that
# needs a contact face nothing states, or a cell inventory the body has not
# got (method).
WRITTEN_BY = "would be written by 'Temperature - One temperature per body"
USER_REFUSED = {
    ("+phen", "28_"): f"temperature in Fuel {WRITTEN_BY}",
    ("+phen", "bracket_study"): f"temperature in Bracket {WRITTEN_BY}",
    ("+phen", "coupled_study"): f"temperature in Fuel {WRITTEN_BY}",
    ("+phen", "gradient_study"): f"temperature in Fuel {WRITTEN_BY}",
    ("+phen", "meshfem_fem_study"): f"temperature in Fuel {WRITTEN_BY}",
    ("+phen", "meshfem_study"): f"temperature in Fuel {WRITTEN_BY}",
    ("+phen", "tube_part_study"): f"temperature in Tube {WRITTEN_BY}",
    ("+phen", "wall_study"): f"temperature in Lower {WRITTEN_BY}",
    ("method", "08_"): "Contact Coolant / Stack: nothing says which face of Coolant",
    ("method", "10_"): "Contact Coating / Blade: nothing says which face of Coating",
    ("method", "12_"): "Contact Bone / Stem: nothing says which face of Bone",
    ("method", "15_"): "Contact Heatsink / Lid: nothing says which face of Heatsink",
    ("method", "16_"): "chemistry.local_kinetics in Substrate",
    ("method", "19_"): "Contact Bus / Avionics: nothing says which face of Bus",
    # The built rod (`built_cases`): its fuel switched to one temperature,
    # under the gradient stress its file states there.
    ("method", "rod_split_study"): "thermal_stress.gradient_1d in Fuel",
}
# Rows whose study the compiler refuses by design: {file name: (why, the words
# it is refused with)}. Judged in every column - none is excused: each column
# that compiles has to read refused by exactly these words, the same before
# and after, so the row fails where the refusal goes away or becomes another
# (stage 7, milestone 3; N2, Gate's ruling (C)). The summary line counts them,
# so a new entry is a change a reviewer sees. The words are the refusal's
# first 96 characters: the sweep cuts a compile line at 110 (`short`), so
# longer words would never be found in it.
REFUSED_BY_DESIGN = {
    "field_answer_study.json": (
        "a field question still asked, holding an answer its file states: the "
        "goal is an open question, and a study with one is refused",
        "the goal asks for the largest value on face x+ of temperature in "
        "Slab, which is an open question"),
    # The three ways a study's materials table or a body's name is not read
    # (stage 7b, M5a; Gate's condition 3 on M5's plan, planted here).
    "material_and_mixture_study.json": (
        "a body naming a material of the study's table and holding a mixture of "
        "its own beside it",
        "Slab names the material 'Slab steel' and holds a mixture of its own beside it"),
    "material_not_in_table_study.json": (
        "a body naming a material the study's table does not hold",
        "Slab names the material 'Copper', which the study's materials table does not hold"),
    "material_entry_shape_study.json": (
        "a table entry not of an entry's shape (its colour dropped)",
        "the study's material 'Slab steel' holds changed, digest, made, mixture, molecules, name"),
}
# The columns that compile the study.
COMPILING = ("saved", "open", "resolve", "reopen", "api")

# The self-test's way in: called on every study the app opens.
AFTER_OPEN = None


def plain(value):
    """JSON-safe, with object addresses taken out."""
    return json.loads(ADDRESS.sub("", json.dumps(value, sort_keys=True,
                                                   default=repr)))


class RefusedOnOpen(Exception):
    """The app's Open study refused the file, in the app's own words - an
    outcome to report, never a crash of the sweep's stand-in app (stage 6b,
    review 9, D6: the refusal is a dialog, which the stand-in cannot parent)."""


def opened(path):
    """The study, opened the way the app's Open study does it; where the app
    refuses to open the file, `RefusedOnOpen` with its words."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None,
                          wait_window=lambda dialog: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    for name in ("_render", "_refresh_goals", "_refresh_review",
                 "_advance_after_choice"):
        setattr(flow, name, lambda *a, **k: None)
    refusals = []
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=os.path.abspath(path)), \
            patch.object(g4interview.messagebox, "showerror",
                         lambda title, message, **k: refusals.append(str(message))):
        flow._open_study()
    if refusals:
        raise RefusedOnOpen(refusals[-1])
    if AFTER_OPEN is not None:
        AFTER_OPEN(flow.study, flow.view())
    return flow


def built_from(block):
    """The numbers a block was built from: its own plain settings, and for an
    engine the adapter's. A plan that names the same blocks and builds them
    from other numbers is another plan - stage 5c's defect was exactly an
    engine's stated numbers lost at a re-resolve."""
    out = {}
    for key, value in sorted(vars(block).items()):
        if key.startswith("_") or callable(value):
            continue
        if isinstance(value, (bool, int, float, str, type(None),
                              list, tuple, dict)):
            try:
                out[key] = plain(value)
            except (TypeError, ValueError):
                continue
    adapter = getattr(block, "adapter", None)
    if adapter is not None:
        out["adapter"] = [type(adapter).__name__,
                          plain(getattr(adapter, "params", {}))]
        # And the bodies it is given, as the geometry describes them, with the
        # faces they share: an engine that meshes a body is built from that
        # body. Without it a saved file that had lost the face two bodies
        # share compiled "to the same plan" - one solve of two bodies had
        # become two solves of one (stage 6: found by this sweep's self-test
        # not catching its own breakage).
        geometry_at = getattr(block, "geometry_at", None)
        if geometry_at:
            geometry = geometry_at(0.0) or {}
            mine = set(getattr(block, "regions", None) or ())
            out["bodies"] = plain(
                [[v.get("name"), v.get("shape"), v.get("unit"), v.get("params")]
                 for v in geometry.get("volumes") or []
                 if v.get("name") in mine])
            out["shared"] = plain(
                [i for i in geometry.get("interfaces") or []
                 if mine & set(i.get("between") or ())])
    return out


def compiled(study, spec):
    try:
        plan = g4compile.compile_study(study, spec)
    except Exception as error:          # the sweep runs to the end
        return {"error": f"{type(error).__name__}: {error}"}
    domains = sorted(
        (json.dumps([type(d).__name__, sorted(getattr(d, "where", []) or []),
                     plain(getattr(d, "params", {}))], sort_keys=True)
         for d in (plan.coupled.domains if plan.coupled is not None else [])))
    blocks = {} if plan.model is None else plan.model.blocks
    return {"wired": plan.wired(), "problems": list(plan.problems),
            "wiring": sorted(str((c.src, c.src_port, c.dst, c.dst_port, str(c.map)))
                             for c in (plan.model.connections
                                       if plan.model is not None else [])),
            "domains": domains,
            "blocks": sorted(f"{name}:{type(block).__name__} "
                             + json.dumps(built_from(block), sort_keys=True)
                             for name, block in blocks.items()
                             if block is not plan.coupled),
            "solver": [json.dumps(plain(plan.model.solver), sort_keys=True)]
            if plan.model is not None else []}


def outcome(reference, got, original=None, document=None):
    """same, different (with what), or refused (with why). With a document,
    the statement is compared beside the plan: what a file states that no
    block is built from - a goal, a stated input - is part of the study too."""
    if "error" in got:
        return "refused", [got["error"]]
    if not got["wired"]:
        return "refused", [(got["problems"] or ["not wired"])[0]]
    said = []
    for key, name in (("domains", "domain"), ("blocks", "block"),
                      ("wiring", "connection"), ("solver", "solver setting")):
        before = Counter(map(str, reference.get(key, [])))
        after = Counter(map(str, got.get(key, [])))
        gone = sorted((before - after).elements())
        new = sorted((after - before).elements())
        if gone or new:
            said.append(f"{len(gone)} {name}(s) gone, {len(new)} new")
            said += [f"- {item}" for item in gone]
            said += [f"+ {item}" for item in new]
    if original is not None:
        said += [f"statement {d}" for d in kept(original, document)]
    return ("same", []) if not said else ("different", said)


def short(item, width=110):
    item = str(item)
    return item if len(item) <= width else item[:width - 3] + "..."


class Said(str):
    """A verdict's differences as one line, cut to fit - what the table and
    the review's probes read - with every one of them on `.all` for the JSON."""

    def __new__(cls, details, limit=4):
        details = [str(d) for d in details]
        more = f" (+{len(details) - limit} more)" if len(details) > limit else ""
        text = super().__new__(
            cls, "; ".join(short(d, 200) for d in details[:limit]) + more)
        text.all = details
        return text


def said(row):
    """A row's verdicts as (state, Said): a line to print, all of it to keep."""
    return {column: ((value[0], Said(value[1]))
                     if isinstance(value, tuple) and not isinstance(value[1], str)
                     else value)
            for column, value in row.items()}


def differences(a, b, path=""):
    """Every JSON path at which two documents differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for key in sorted(set(a) | set(b)):
            if key not in a:
                out.append(f"{path}/{key}: added")
            elif key not in b:
                out.append(f"{path}/{key}: removed")
            else:
                out += differences(a[key], b[key], f"{path}/{key}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: {len(a)} items -> {len(b)}"]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += differences(x, y, f"{path}[{i}]")
        return out
    return [] if a == b else [f"{path}: {a!r} -> {b!r}"]


def verdict(diffs):
    return ("same", []) if not diffs else ("different", list(diffs))


def read(path):
    """The document, with each CAD part's path as the file it means - which is
    what `Study.load` holds, and what two saves in two folders have in common."""
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    g4cad.resolved(document.get("model"),
                   os.path.dirname(os.path.abspath(path)))
    return document


def unknown_keys(document):
    return sorted(set(document) - set(STATED) - set(DERIVED) - set(FIXED))


def answers(document):
    """The questions a file answers. An answer is its author's statement, in
    the record it was given in; a question still open is the resolver's."""
    return [o for o in document.get("open") or [] if o.get("answer") is not None]


def account(document):
    """The derived records of a file: couplings, and questions still open."""
    return {"couplings": document.get("couplings") or [],
            "open": [o for o in document.get("open") or []
                     if o.get("answer") is None]}


def kept(original, saved):
    """The STATED KEPT clause: what differs between a file and its re-save."""
    said = []
    for key in sorted((set(original) | set(saved)) - set(DERIVED)):
        said += differences(original.get(key), saved.get(key), f"/{key}")
    said += differences(answers(original), answers(saved), "/open(answered)")
    if any(account(original).values()):
        # Exported resolved: it holds the resolver's account already, and the
        # account it comes back with is the same one. A file exported
        # unresolved has its account written by the first resolve - listed by
        # class on the row, and not a difference.
        said += differences(account(original), account(saved), "/account")
    return said


def derived_added(original, saved):
    before, after = account(original), account(saved)
    return {key: len(after[key]) - len(before[key]) for key in DERIVED
            if len(after[key]) != len(before[key])}


def stripped(path):
    """The file's questions without its physics: what an interview would hold
    before the first resolve."""
    study = g4study.Study.load(path)
    study.domains, study.engine_uses, study.couplings = [], [], []
    study.open = [o for o in study.open if o.answered()]
    return study


def by_design(row, name):
    """A row whose study is refused by design, its compiling columns judged:
    `same` only where refused by exactly the words it is refused with."""
    design = REFUSED_BY_DESIGN.get(os.path.basename(name))
    if design is None:
        return row
    reason, words = design
    for column in COMPILING:
        if column not in row:
            continue
        state, why = row[column]
        text = " ".join(str(w) for w in why)
        if state == "refused" and words in text:
            row[column] = ("same", [f"refused by design, by its own words: {words}"])
        elif state == "refused":
            row[column] = ("different", [f"refused, and not by its own words "
                                         f"({words!r}): {text}"])
        else:
            row[column] = ("different", [f"{state}: refused by design ({reason}), "
                                         f"and no longer is"])
    return row


def measure(path, app_only=False):
    """One file's row. `app_only` leaves out the two columns that never open
    the file through the app, so the self-test breaks only the path it judges."""
    row = {}
    original = read(path)
    strangers = unknown_keys(original)
    study = g4study.Study.load(path)
    reference = compiled(study, study.spec())
    row["saved"] = ("same" if reference.get("wired") else "refused",
                    [] if reference.get("wired")
                    else [(reference.get("problems") or [reference.get("error", "")])[0]])

    try:
        flow = opened(path)
    except RefusedOnOpen as refusal:
        # the file itself will not open: every column that opens it says so
        row.update({column: ("refused on open", [str(refusal)])
                    for column in COLUMNS if column not in ("saved",) + NO_APP})
        return said(row)
    row["open"] = outcome(reference, compiled(flow.study, flow.spec()),
                          original, flow.study.to_dict())

    flow.study.resolve(flow.view())
    once = dict(flow.study.to_dict(), notes=list(flow.study.notes))
    row["resolve"] = outcome(reference, compiled(flow.study, flow.spec()),
                             original, flow.study.to_dict())

    flow.study.resolve(flow.view())
    again = dict(flow.study.to_dict(), notes=list(flow.study.notes))
    row["twice"] = verdict(differences(once, again))

    folder = tempfile.mkdtemp()
    first = os.path.join(folder, os.path.basename(path))
    fresh = opened(path)
    fresh.study.resolve(fresh.view())
    fresh.study.save(first, fresh.spec())
    saved = read(first)
    row["kept"] = verdict(kept(original, saved))
    row["derived added"] = derived_added(original, saved)

    second = os.path.join(tempfile.mkdtemp(), os.path.basename(path))
    try:
        back = opened(first)
    except RefusedOnOpen as refusal:
        # what the app saved, it will not open again: said, and `kept` keeps
        # the verdict it has already reached
        back = None
        row["fixed"] = row["reopen"] = ("refused on open", [str(refusal)])
    if back is not None:
        row_reopen = outcome(reference, compiled(back.study, back.spec()))
        back.study.resolve(back.view())
        resolved_reopen = outcome(reference, compiled(back.study, back.spec()))
        back.study.save(second, back.spec())
        with open(first, "rb") as a, open(second, "rb") as b:
            identical = a.read() == b.read()
        row["fixed"] = (("same", []) if identical else
                        verdict(differences(saved, read(second))
                                or ["the bytes differ and the documents do not"]))
        row["reopen"] = (row_reopen if row_reopen[0] != "same"
                         else resolved_reopen)

    if not app_only:
        api = g4study.Study.load(path)
        spec = api.spec()
        api.resolve(g4catalog.SystemView(spec))
        row["api"] = outcome(reference, compiled(api, spec), original,
                             api.to_dict())

        bare = stripped(path)
        view = g4catalog.SystemView(bare.spec())
        bare.resolve(view)
        once = dict(bare.to_dict(), notes=list(bare.notes))
        bare.resolve(view)
        row["fresh"] = verdict(differences(
            once, dict(bare.to_dict(), notes=list(bare.notes))))

        made = stripped(path)
        spec = made.spec()
        made.resolve(g4catalog.SystemView(spec))
        wrote = os.path.join(tempfile.mkdtemp(), os.path.basename(path))
        made.save(wrote, spec)
        back = g4study.Study.load(wrote)
        back.resolve(g4catalog.SystemView(back.spec()))
        again = os.path.join(tempfile.mkdtemp(), os.path.basename(path))
        back.save(again, back.spec())
        diffs = differences(read(wrote), read(again))
        before, after = compiled(made, spec), compiled(back, back.spec())
        if "error" not in before and before.get("wired"):
            state, plan_said = outcome(before, after)
            diffs += list(plan_said) if state != "same" else []
        row["made"] = verdict(diffs)

    if strangers:
        strange = ("different", ["top-level key(s) this sweep does not class "
                                 "as stated or derived: " + ", ".join(strangers)])
        row.update({column: strange for column in COLUMNS if column in row})
    return said(by_design(row, shown(path)))


# ---------------------------------------------------------------------------
# The edit tier
# ---------------------------------------------------------------------------
def stated(study):
    """Every record a file states, keyed so that two of a kind stay two:
    {key: (name, content)}. The name is what a note has to begin with."""
    out, seen = {}, Counter()

    def put(kind, name, label, content):
        seen[(kind, name)] += 1
        out[f"{kind} {name} #{seen[(kind, name)]}"] = (label, plain(content))

    for domain in study.domains:
        put("domain", domain.id, domain.label(), domain.to_dict())
    for use in study.engine_uses:
        put("engine", use.id, use.label(), use.to_dict())
    for applied in study.loads:
        put("load", applied.id, applied.describe(), applied.to_dict())
    for have in study.have:
        put("have", have.quantity, have.describe(), have.to_dict())
    for goal in study.goals:
        put("goal", goal.id, goal.describe(), goal.to_dict())
    for hole in study.open:
        if hole.answered():
            put("answer", f"{hole.quantity}@{hole.where}",
                f"{hole.quantity} in {hole.where}", hole.to_dict())
        elif hole.kind == "field" and hole.answer is not None:
            # An answer stated on a field question answers nothing, and is the
            # file's statement all the same: kept, under its own label, so an
            # edit that drops it is seen as `answers` sees it (stage 7,
            # milestone 3; N2, Gate's C-e).
            # The answer is the file's; the question's wording is the
            # resolver's, and changes with the methods.
            put("field answer", f"{hole.quantity}@{hole.where}",
                f"{hole.quantity} in {hole.where}",
                {"kind": hole.kind, "quantity": hole.quantity,
                 "where": hole.where, "answer": hole.answer})
    return out


def untouched(before, after, notes, but=()):
    """What the edit did not touch is as it was, one for one, and what went
    or changed is named: a note that begins with its name and says so."""
    said = []
    for key, (label, content) in before.items():
        if key in but:
            continue
        now = after.get(key)
        if now is not None and now[1] == content:
            continue
        named = any(note.startswith((label, now[0] if now else label))
                    and any(word in note for word in NAMING) for note in notes)
        if named:
            continue
        if now is None:
            said.append(f"{key} ({label}) went and no note names it")
        else:
            said.append(f"{key} ({label}) changed and no note names it: "
                        + "; ".join(differences(content, now[1])[:2]))
    return said


def key_of(study, kind, thing):
    """The `stated` key of one record of `study`, found by identity."""
    things = {"domain": study.domains, "goal": study.goals}[kind]
    count = 0
    for other in things:
        if other.id == thing.id:
            count += 1
        if other is thing:
            return f"{kind} {thing.id} #{count}"
    return ""


def owner_of(study, quantity, where, view):
    if quantity in g4study.FROM_MIXTURE:
        return "system"
    for domain in study.domains:
        cap, method = domain.cap(), domain.spec()
        if cap is None:
            continue
        provided = list(method.provides if method and method.provides
                        else cap.provides)
        if quantity in provided and (not domain.where or where in domain.where):
            return domain.id
    for use in study.engine_uses:
        if quantity in use.produces and where in use.regions(view.names()):
            return use.id
    for applied in study.loads:
        if applied.quantity() == quantity and (not applied.where
                                               or where in applied.where):
            return applied.id
    # A number stated on a question owns the quantity only where the question
    # is of a kind a value answers: on a field question it answers nothing
    # (N2's rule; stage 7, milestone 3's review, K2).
    for hole in study.open:
        if ((hole.quantity, hole.where) == (quantity, where)
                and hole.answered()
                and isinstance(hole.answer, (int, float))
                and not isinstance(hole.answer, bool)):
            return f"stated:{quantity}"
    return ""


def goal_to_add(flow, name):
    for prefix, (quantity, where) in NAMED_GOALS.items():
        if name.startswith(prefix):
            return quantity, where
    view = flow.view()
    bodies = [r.name for r in view.filled()] or view.names()
    asked = {g.quantity for g in flow.study.goals}
    for where in bodies[:1]:
        for quantity in PREFERRED + sorted(g4catalog.QUANTITIES):
            spec = g4catalog.quantity(quantity)
            if (spec.scope == "global" or spec.kind == "source"
                    or quantity in asked
                    or owner_of(flow.study, quantity, where, view)):
                continue
            if flow.study._candidates(quantity, where, view):
                return quantity, where
    return None


def edited(flow, action):
    """
    Make one edit the way the app does, and re-resolve once, as the app does.

    `_change_method` and `_add_phenomenon` re-resolve themselves; after
    `_add_goal` and `_remove_goal` the review page does it when it is next
    built. So the re-resolve here is made only if the handler made none, and
    the notes of every resolve the edit caused are collected: what went is
    named by the resolve in which it went. Returns (notes, what the compile
    said), or (None, why) where the resolver raised.
    """
    notes, errors, real = [], [], flow._resolve

    def resolve():
        real()
        notes.extend(flow.study.notes)
        resolve.calls += 1
    resolve.calls = 0
    flow._resolve = resolve
    with patch.object(g4interview.messagebox, "showerror",
                      lambda title, text, **k: errors.append(text)):
        action()
        if not resolve.calls:
            flow._resolve()
    if errors:
        return None, f"the resolver raised: {short(errors[0])}"
    got = compiled(flow.study, flow.spec())
    # Whose choice a refusal was, by the compiler's own model step, which
    # says it by the domain that refused rather than in words (stage 6b).
    found = g4compile.refusal(flow.study, flow.spec())
    resolvers = bool(found is not None and found.record is not None
                     and not found.record.kept())
    if "error" in got:
        return notes, Compiled("compile: refused - " + short(got["error"]),
                               resolvers)
    if not got["wired"]:
        return notes, Compiled("compile: refused - " + short(
            (got["problems"] or ["not wired"])[0]), resolvers)
    return notes, Compiled("compile: wired")


class Compiled(str):
    """What the compile said of an edited study, and whether what refused
    was a domain the resolver adopted: `resolvers`, asked of the compiler's
    model step. A refusal of the resolver's own choice is judged in any
    column; the column only says whose choice the edit was."""

    def __new__(cls, text, resolvers=False):
        made = super().__new__(cls, text)
        made.resolvers = resolvers
        return made


def refused_by_its_design(name, problems):
    """Whether a row refused by design (REFUSED_BY_DESIGN) is refused, after
    an edit, by exactly its own words - the edit columns that classify an
    outcome of their own read it so, and nothing else is excused (stage 7b,
    M5a: the planted material rows)."""
    design = REFUSED_BY_DESIGN.get(name)
    return design is not None and any(p.startswith(design[1]) for p in problems)


def judged(what, said, notes, compile_said, column="", name=""):
    if notes is None:
        return "error", Said([what, compile_said])
    known = next((text for (col, prefix), text in D3_REFUSED.items()
                  if col == column and name.startswith(prefix)), None)
    asked = next((text for (col, prefix), text in OPEN_CHOICE_REFUSED.items()
                  if col == column and name.startswith(prefix)), None)
    theirs = next((text for (col, prefix), text in USER_REFUSED.items()
                   if col == column and name.startswith(prefix)), None)
    refused = compile_said.startswith("compile: refused")
    resolvers = getattr(compile_said, "resolvers", False)
    design = REFUSED_BY_DESIGN.get(name)
    if design is not None:
        if refused and design[1] in compile_said:
            resolvers = False           # refused by design, not by a choice
            column = column if column not in RESOLVERS_CHOICE else ""
        elif not refused and column != "-goal":
            # wired: only removing the field goal itself may undo it
            said = said + [f"refused by design by {design[1]!r} and no longer "
                           f"is: {compile_said}"]
    if asked is not None:
        if not (refused and asked in compile_said):
            said = said + [f"on the open-choice list as refused by {asked!r} and "
                           f"no longer is: {compile_said}"]
    elif known is not None and not (refused and known in compile_said):
        said = said + [f"on the D3 list as refused by {known!r} and no longer "
                       f"is: take it off the list"]
    elif known is None and refused and (column in RESOLVERS_CHOICE or resolvers):
        said = said + ["the resolver's own choice is refused by the compiler, "
                       "and it is not a known case (D3_REFUSED)"]
    if theirs is not None and not (refused and theirs in compile_said):
        said = said + [f"on the list of the user's own refusals as refused by "
                       f"{theirs!r} and no longer is: it was an answer, and "
                       f"has become something else"]
    return (("same" if not said else "different"),
            Said([what] + said + [compile_said]))


def standing(flow, excuse=""):
    """What an edit undone has to give back: every stated record - the edited
    domain by its method and bodies only, since the dialog seeds constants and
    marks it chosen, which is the user's doing - the questions still open, and
    what is held as left unfed."""
    records = stated(flow.study)
    if excuse in records:
        label, content = records[excuse]
        records[excuse] = (label, {k: content[k] for k in
                                   ("capability", "method", "where")})
    return {"stated": {key: value[1] for key, value in records.items()},
            "questions": sorted((o.quantity, o.where) for o in flow.study.open
                                if not o.answered()),
            "held": [(d.capability, q, p)
                     for d, q, p in flow.study.left_unfed(flow.view())]}


def edit_add_goal(path, name):
    flow = opened(path)
    picked = goal_to_add(flow, name)
    if picked is None:
        return "none", Said(["no quantity here is both unowned and producible"])
    quantity, where = picked
    before = stated(flow.study)
    goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity,
                        where=[where])

    def action():
        with patch.object(g4interview, "GoalDialog",
                          lambda *a, **k: SimpleNamespace(result=goal)):
            flow._add_goal()
    notes, compile_said = edited(flow, action)
    said = untouched(before, stated(flow.study), notes or [])
    owner = owner_of(flow.study, quantity, where, flow.view())
    # A question still open. One answered `none` with no owner behind it is
    # how a hold written as an answer swallows the goal.
    asked = any((o.quantity, o.where) == (quantity, where) and not o.answered()
                for o in flow.study.open)
    if not owner and not asked:
        said.insert(0, f"{quantity}@{where} has no owner and no question")
    what = f"{quantity}@{where} -> {owner or ('asked' if asked else 'nothing')}"
    return judged(what, said, notes, compile_said, "+goal", name)


# Stage 6b (Gate on M2, A2): what a goal on a body's mesh_deficit comes to,
# by how many engines mesh the body - asserted file by file, and each of the
# three has to be shown somewhere in the corpus (`main`).
DEFICIT_DUE = {0: "asked", 1: "owned"}
DEFICIT_SHOWN = {"owned": [], "refused": [], "asked": []}


def meshing_count(study, body, view):
    """How many of the study's engine uses solve `body` on a mesh of the
    app's geometry - the catalogue's `meshes` flag, which is the bridge's."""
    count = 0
    for use in study.engine_uses:
        engine = g4catalog.engine(use.engine)
        if engine is not None and engine.meshes and body in use.regions(view.names()):
            count += 1
    return count


def edit_add_deficit_goal(path, name):
    """
    A goal on a body's `mesh_deficit`, added the way `+goal` adds one: on the
    body the most engines mesh, or the first body where none does. Owned
    where one engine meshes it, refused naming both where two do, a gap
    question where none does - and it is `different` if it comes to anything
    else. Where it is owned, nothing else in the study moves.
    """
    flow = opened(path)
    view = flow.view()
    bodies = view.names()
    if not bodies:
        return "none", Said(["no body to ask it of"])
    body = max(bodies, key=lambda b: meshing_count(flow.study, b, view))
    count = meshing_count(flow.study, body, view)
    due = DEFICIT_DUE.get(count, "refused")
    before = stated(flow.study)
    goal = g4study.Goal(ask=f"mesh_deficit in {body}", quantity="mesh_deficit",
                        where=[body])

    def action():
        with patch.object(g4interview, "GoalDialog",
                          lambda *a, **k: SimpleNamespace(result=goal)):
            flow._add_goal()
    notes, compile_said = edited(flow, action)
    said = untouched(before, stated(flow.study), notes or [])
    # The resolver's own claim: an engine owns a body's mesh_deficit beside
    # what it produces, never in it - so `owner_of`, which reads what each
    # use produces, cannot see it.
    claimed = getattr(flow.study, "_owners", {}).get(("mesh_deficit", body))
    asked = any((o.quantity, o.where) == ("mesh_deficit", body)
                and not o.answered() for o in flow.study.open)
    # Read whole: the compile's line above is shortened for the table.
    problems = [] if asked else g4compile.compile_study(
        flow.study, flow.spec()).problems
    both = [p for p in problems if f"each mesh {body} on a mesh of its own" in p]
    if asked:
        came = "asked"
    elif both:
        came = "refused"
    elif claimed and compile_said == "compile: wired":
        came = "owned"
    elif refused_by_its_design(name, problems):
        came = "refused by design"
    else:
        came = f"nothing it should be ({compile_said})"
    if came == "refused by design":
        pass
    elif came != due:
        said.insert(0, f"mesh_deficit@{body} came to {came}, where {count} "
                       f"engine(s) mesh {body}: {due} was due")
    else:
        DEFICIT_SHOWN[came].append(name)
    what = f"mesh_deficit@{body} ({count} meshing) -> {came}"
    return judged(what, said, notes, compile_said, "+deficit", name)


# Stage 7: a goal's number of a field - its largest value - asked of what the
# file already answers in a body. It comes to one of three, each of which has
# to be shown somewhere in the corpus (`main`): wired as it stands and ready
# to run, mended by the go-back at the wiring step and ready, or asked - a
# field question on the goal that blocks, that the compile's refusal names,
# and that a save, a reopen and two resolves give back as it was. A fourth,
# `unavailable`, is a study wired and not ready, what the machine lacks said
# beside it: it depends on the machine, and nothing requires it shown.
FIELD_SHOWN = {"wired": [], "mended": [], "asked": []}
# Where the outcome is known, and due. The one mend the go-back can make: a
# screening study's one temperature a body, adopted for a goal on T1's, set
# aside for the profile of the next method (`built_cases`). 03's neutron flux, which a flux schedule
# answers as one number and only a transport with a connection that tallies
# it as a field: asked - the transport adopted with no model was the mend
# review 1 refused (F2). And decay_study's activity, which its depletion
# answers as one number a body however it is connected: asked, where an
# engine's port that no call fills was counted wired (F1).
NAMED_FIELD_GOALS = {"03_": ("neutron_flux", "Waste", "asked"),
                     "sizing_study": ("temperature", "T1", "mended"),
                     "decay_study": ("activity", "Sample", "asked")}


def field_goal_to_add(flow, name):
    """A value at a place that something in the file already answers in a
    body - temperature first - on the first body with matter; and the outcome
    due, where a file is named for one."""
    for prefix, picked in NAMED_FIELD_GOALS.items():
        if name.startswith(prefix):
            return picked
    view = flow.view()
    for body in [r.name for r in view.filled()] or view.names():
        for quantity in ("temperature",) + tuple(sorted(g4catalog.QUANTITIES)):
            spec = g4catalog.quantity(quantity)
            if (spec is None or spec.scope == "global" or spec.kind == "source"
                    or spec.extensive):
                continue
            owner = owner_of(flow.study, quantity, body, view)
            if owner and owner != "system":
                return quantity, body, None
    return None


def field_question_kept(study, quantity, where):
    """What a save, a reopen and two resolves do to a study's field question
    on `quantity` in `where`: [] when it comes back as it was, the file's."""
    said = []
    path = os.path.join(tempfile.mkdtemp(), "field.json")
    study.save(path)
    again = g4study.Study.load(path)
    view = g4catalog.SystemView(again.spec())
    read = [o.to_dict() for o in again.open]
    again.resolve(view)
    once = [o.to_dict() for o in again.open]
    again.resolve(view)
    twice = [o.to_dict() for o in again.open]
    said += differences(read, once, "/open(reopened and resolved)")
    said += differences(once, twice, "/open(resolved twice)")
    held = [o for o in again.open if o.kind == "field"
            and (o.quantity, o.where) == (quantity, where)]
    if not held:
        said.append(f"the field question on {quantity}@{where} is not in the "
                    f"reopened study")
    elif not held[0].stated:
        said.append(f"the field question on {quantity}@{where} is not kept as "
                    f"the file's")
    return said


def edit_add_field_goal(path, name):
    """
    A goal on the largest value of something the file already answers in a
    body, added the way `+goal` adds one. Nothing the file stated moves;
    the outcome is one of `FIELD_SHOWN`'s, by what the study is: `wired`
    where something publishes it there as a field, `mended` where the
    go-back set the resolver's own producer aside and a field now answers,
    `asked` where the producer is the study's own choice or nothing the
    resolver may adopt answers it as a field - a field question, asked once,
    blocking, named by the compile, kept by a save and a reopen. Wired and
    mended are judged by a compile that is ready to run here; one that is
    wired and not ready is `unavailable`, with what the machine lacks (stage
    7, review 1, F5).
    """
    flow = opened(path)
    picked = field_goal_to_add(flow, name)
    if picked is None:
        return "none", Said(["nothing here answers a value at a place in a body"])
    quantity, where, due = picked
    before = stated(flow.study)
    goal = g4study.Goal(ask=f"the largest {quantity} in {where}",
                        quantity=quantity, where=[where], reduce="max")

    def action():
        with patch.object(g4interview, "GoalDialog",
                          lambda *a, **k: SimpleNamespace(result=goal)):
            flow._add_goal()
    notes, compile_said = edited(flow, action)
    if notes is None:
        return judged(f"max {quantity}@{where}", [], notes, compile_said,
                      "+field", name)
    said = untouched(before, stated(flow.study), notes)
    asked = [o for o in flow.study.open if o.kind == "field"
             and (o.quantity, o.where) == (quantity, where)]
    went_back = any("was set aside" in n and "as a field" in n for n in notes)
    wired = str(compile_said) == "compile: wired"
    lacking = []
    if wired and not asked:
        # Sound is not answered: what the machine lacks stands between the
        # two, and says which it is.
        lacking = g4compile.compile_study(flow.study, flow.spec()).unavailable
    if len(asked) > 1:
        said.insert(0, f"the field question on {quantity}@{where} is asked "
                       f"{len(asked)} times")
    if asked:
        came = "asked"
        if not asked[0].blocking:
            said.insert(0, "the field question does not block")
        problems = g4compile.compile_study(flow.study, flow.spec()).problems
        if not any("which is an open question of this study" in p
                   for p in problems):
            said.insert(0, "the compile does not name the field question: "
                           + short((problems or ["it wired"])[0], 160))
        said += field_question_kept(flow.study, quantity, where)
        # Its refusal is its question, whoever answered the quantity.
        compile_said = Compiled(str(compile_said))
    elif wired and lacking:
        came = "unavailable"
        said_lacking = f"not ready here: {short(lacking[0], 160)}"
        compile_said = Compiled(f"{compile_said}; {said_lacking}")
    elif wired and went_back:
        came = "mended"
    elif wired:
        came = "wired"
    elif refused_by_its_design(name, g4compile.compile_study(flow.study,
                                                             flow.spec()).problems):
        came = "refused by design"
    else:
        came = f"nothing it should be ({short(str(compile_said), 120)})"
        said.insert(0, f"max {quantity}@{where} is neither wired, mended, "
                       f"unavailable nor asked")
    if due is not None and came != due and came != "refused by design":
        said.insert(0, f"max {quantity}@{where} came to {came}, where {due} "
                       f"was due")
    if came in FIELD_SHOWN and not said:
        FIELD_SHOWN[came].append(name)
    return judged(f"max {quantity}@{where} -> {came}", said, notes,
                  compile_said, "+field", name)


def edit_method(path, name):
    flow = opened(path)
    target = None
    for index, domain in enumerate(flow.study.domains):
        cap = domain.cap()
        others = [m for m in (cap.methods if cap else [])
                  if m.id != domain.method and m.ready()]
        if others:
            target, other = (index, domain), others[0]
            break
    if target is None:
        return "none", Said(["no domain here has a second built method"])
    index, domain = target
    before = stated(flow.study)
    mine = key_of(flow.study, "domain", domain)
    flow.domain_tree = SimpleNamespace(selection=lambda: ["row"],
                                       index=lambda row: index)

    def action():
        with patch.object(g4interview, "MethodDialog",
                          lambda *a, **k: SimpleNamespace(result=other.id,
                                                          params={})):
            flow._change_method()
    notes, compile_said = edited(flow, action)
    said = untouched(before, stated(flow.study), notes or [], but=(mine,))
    if domain not in flow.study.domains or domain.method != other.id:
        said.insert(0, f"{domain.capability} is not on {other.id} after the switch")
    return judged(f"{domain.capability} -> {other.id}", said, notes,
                  compile_said, "method", name)


def phenomenon_to_add(flow, name):
    for prefix, (cap_id, where) in NAMED_PHENOMENA.items():
        if name.startswith(prefix):
            return g4catalog.capability(cap_id), where
    view = flow.view()
    bodies = [r.name for r in view.filled()] or view.names()
    have = {d.capability for d in flow.study.domains}
    for where in bodies[:1]:
        region = view.region(where)
        for cap in g4catalog.CAPABILITIES:
            if cap.id in have or not any(m.ready() for m in cap.methods):
                continue
            method = next(m for m in cap.methods if m.ready())
            if method.engine:
                continue
            if g4catalog.applies(cap.applies_when, region, view) and (
                    not method.applies_when
                    or g4catalog.applies(method.applies_when, region, view)):
                return cap, where
    return None


def edit_add_phenomenon(path, name):
    flow = opened(path)
    picked = phenomenon_to_add(flow, name)
    if picked is None:
        return "none", Said(["no built phenomenon applies here that the file lacks"])
    cap, where = picked
    before = stated(flow.study)

    def action():
        with patch.object(g4interview, "PhenomenonDialog",
                          lambda *a, **k: SimpleNamespace(result=(cap, [where]))):
            flow._add_phenomenon()
    notes, compile_said = edited(flow, action)
    said = untouched(before, stated(flow.study), notes or [])
    now = flow.study.domain(cap.id)
    if now is None or where not in now.where:
        said.insert(0, f"{cap.id} is not in {where} after it was added")
    return judged(f"{cap.id}@{where}", said, notes, compile_said, "+phen", name)


def edit_remove_goal(path, name):
    flow = opened(path)
    if not flow.study.goals:
        return "none", Said(["the file has no goal"])
    goal = flow.study.goals[-1]
    before = stated(flow.study)
    mine = key_of(flow.study, "goal", goal)
    flow._selected_goal = lambda: goal
    notes, compile_said = edited(flow, flow._remove_goal)
    said = untouched(before, stated(flow.study), notes or [], but=(mine,))
    if goal in flow.study.goals:
        said.insert(0, "the goal is still there")
    what = f"without {goal.quantity}@{','.join(goal.where) or 'anywhere'}"
    return judged(what, said, notes, compile_said, "-goal", name)


def edit_method_and_back(path, name):
    flow = opened(path)
    target = None
    for index, domain in enumerate(flow.study.domains):
        cap = domain.cap()
        others = [m for m in (cap.methods if cap else [])
                  if m.id != domain.method and m.ready()]
        if others:
            target, other = (index, domain), others[0]
            break
    if target is None:
        return "none", Said(["no domain here has a second built method"])
    index, domain = target
    first, mine = domain.method, key_of(flow.study, "domain", domain)
    edited(flow, lambda: None)
    before = standing(flow, mine)

    def switch(method):
        def action():
            flow.domain_tree = SimpleNamespace(
                selection=lambda: ["row"],
                index=lambda row: flow.study.domains.index(domain))
            with patch.object(g4interview, "MethodDialog",
                              lambda *a, **k: SimpleNamespace(result=method,
                                                              params={})):
                flow._change_method()
        return action
    notes, _said = edited(flow, switch(other.id))
    if notes is not None:
        notes, _said = edited(flow, switch(first))
    if notes is None:
        return "error", Said([_said])
    said = differences(plain(before), plain(standing(flow, mine)))
    return (("same" if not said else "different"),
            Said([f"{domain.capability}: {first} -> {other.id} -> {first}"] + said))


def edit_goal_and_back(path, name):
    flow = opened(path)
    picked = goal_to_add(flow, name)
    if picked is None:
        return "none", Said(["no quantity here is both unowned and producible"])
    quantity, where = picked
    edited(flow, lambda: None)
    before = standing(flow)
    goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity,
                        where=[where])

    def add():
        with patch.object(g4interview, "GoalDialog",
                          lambda *a, **k: SimpleNamespace(result=goal)):
            flow._add_goal()
    notes, _said = edited(flow, add)
    if notes is not None:
        flow._selected_goal = lambda: goal
        notes, _said = edited(flow, flow._remove_goal)
    if notes is None:
        return "error", Said([_said])
    said = differences(plain(before), plain(standing(flow)))
    return (("same" if not said else "different"),
            Said([f"{quantity}@{where} asked, then not"] + said))


EDIT = {"+goal": edit_add_goal, "method": edit_method,
        "+phen": edit_add_phenomenon, "-goal": edit_remove_goal,
        "method<>": edit_method_and_back, "+-goal": edit_goal_and_back,
        "+deficit": edit_add_deficit_goal, "+field": edit_add_field_goal}


def measure_edits(path, name):
    row = {}
    for column in EDITS:
        try:
            row[column] = EDIT[column](path, os.path.basename(name))
        except Exception as error:      # the sweep runs to the end
            row[column] = ("error", [f"{type(error).__name__}: {error}"])
    return said(row)


# ---------------------------------------------------------------------------
# The sweep can fail: breakages, each of which it has to name - and one
# resolver that keeps the rule, which it has to pass
# ---------------------------------------------------------------------------
def _narrow(study, view):
    """Put one domain on the first of its bodies. Says whether it could."""
    bodies = view.names()
    for domain in study.domains:
        if not domain.where and len(bodies) > 1:
            domain.where = bodies[:1]
            return True
        if len(domain.where) > 1:
            domain.where = domain.where[:1]
            return True
    return False


def _swallowed(study):
    """The goal the edit tier added, if this study holds one: its domains."""
    goal = study.goals[-1] if study.goals else None
    if goal is None or not goal.where or goal.ask != f"{goal.quantity} in {goal.where[0]}":
        return None, []
    theirs = [d for d in study.domains if not d.kept()]
    return goal, theirs


def _broken(kind, did):
    """`Study.resolve`, with one of stage 5d's defect classes put in after it.
    `did` collects a mark each time the breakage found something to break."""
    real = g4study.Study.resolve
    calls, studies = [0], []

    def resolve(self, view):
        result = real(self, view)
        calls[0] += 1
        if kind == "narrowed":
            if _narrow(self, view):
                did.append(kind)
        elif kind == "engine number":
            for use in self.engine_uses:
                numbers = [k for k, v in sorted(use.params.items())
                           if isinstance(v, (int, float)) and not isinstance(v, bool)]
                if numbers:
                    use.params[numbers[0]] = use.params[numbers[0]] * 3 + 1
                    did.append(kind)
                    break
        elif kind == "load value":
            for applied in self.loads:
                applied.value = applied.amount() * 3 + 1
                did.append(kind)
                break
        elif kind == "dropped input":
            for thing in list(self.domains) + list(self.engine_uses):
                if thing.params:
                    thing.params.pop(sorted(thing.params)[0])
                    did.append(kind)
                    break
            else:
                if self.loads:
                    self.loads.pop()
                    did.append(kind)
        elif kind in ("swallowed goal", "swallowed goal, answered none"):
            goal, theirs = _swallowed(self)
            if goal is not None:
                self.open = [o for o in self.open if o.quantity != goal.quantity]
                self.domains = [d for d in self.domains if d not in theirs]
                if kind.endswith("none"):
                    # The serialized hold's shape: the swallow leaves an
                    # answer nobody gave where the question would have been.
                    self.open.append(g4study.Open(
                        question="", quantity=goal.quantity, where=goal.where[0],
                        blocking=False, why="held", answer="none", kind="choice"))
                did.append(kind)
        elif kind in ("dropped unnamed", "dropped and named",
                      "dropped and only mentioned"):
            # One stated record the edit did not touch goes, the first time
            # each study is resolved: a load, else the last domain the file
            # stated. Named, the rule is kept.
            if not any(self is seen for seen in studies):
                studies.append(self)
                gone = None
                if self.loads:
                    gone = self.loads.pop()
                    label = gone.describe()
                else:
                    kept_domains = [d for d in self.domains if d.stated is not None
                                    and not d.pinned]
                    if len(kept_domains) > 1:
                        gone = kept_domains[-1]
                        self.domains.remove(gone)
                        label = gone.label()
                if gone is not None:
                    did.append(kind)
                    if kind == "dropped and named":
                        self.notes.append(f"{label} was stated and went with it.")
                    elif kind == "dropped and only mentioned":
                        self.notes.append(f"Something reads what {label} made.")
        elif kind == "sticky question":
            # The second review's G1: whatever a resolve asked stays asked,
            # and answers itself with a domain, whatever the study now says.
            sticky = getattr(self, "_sticky", None)
            if sticky is None:
                sticky = self._sticky = []
            for hole in self.open:
                if not hole.answered() and (hole.quantity, hole.where) not in sticky:
                    sticky.append((hole.quantity, hole.where))
            for quantity, where in sticky:
                if not any((o.quantity, o.where) == (quantity, where)
                           for o in self.open):
                    self.open.append(g4study.Open(
                        question="still asked", quantity=quantity, where=where,
                        blocking=False, why="asked once"))
                    did.append(kind)
        elif kind == "stays extended":
            # G3: a domain a goal extended stays extended when the goal goes.
            for domain in self.domains:
                if domain.extended:
                    domain._stuck = list(domain.where)
                stuck = getattr(domain, "_stuck", None)
                if stuck and domain.where != stuck:
                    domain.where = list(stuck)
                    did.append(kind)
        elif kind == "question dropped":
            # The fourth review's J1: a question the file records goes once
            # the default it records has become a statement.
            for hole in list(self.open):
                if hole.stated and not hole.answered():
                    self.open.remove(hole)
                    did.append(kind)
                    break
        elif kind == "field answer moved":
            # N2 (stage 7, milestone 3): an answer stated on a field question
            # matched by its key alone, and moved onto a choice of what
            # produces the quantity - the resolver of abb8cd5.
            for hole in list(self.open):
                if hole.kind == "field" and hole.answer is not None:
                    self.open.append(g4study.Open(
                        question=f"What sets the {hole.quantity}?",
                        quantity=hole.quantity, where=hole.where,
                        blocking=False, kind="choice", answer=hole.answer))
                    hole.answer = None
                    did.append(kind)
                    break
        elif kind == "field answer dropped":
            # N2, the other way: the answer a file states on a field question
            # lost at resolve.
            for hole in self.open:
                if hole.kind == "field" and hole.answer is not None:
                    hole.answer = None
                    did.append(kind)
                    break
        elif kind == "cleared pins":
            for thing in list(self.domains) + list(self.engine_uses):
                if thing.pinned:
                    thing.pinned = False
                    did.append(kind)
        elif kind == "appended note":
            self.notes.append(f"resolved {calls[0]} time(s)")
            self.open.append(g4study.Open(
                question=f"asked again ({calls[0]})", quantity="temperature",
                where=g4study.GLOBAL, blocking=False, why="the self-test"))
            did.append(kind)
        elif kind in ("limit sense dropped", "limit value a string"):
            # Stage 7b, M1c: a goal's own limit lost its sense, or its value
            # written as words, on the way to the file.
            for goal in self.goals:
                limit = getattr(goal, "limit", None)
                if not isinstance(limit, dict):
                    continue
                if kind == "limit sense dropped" and "sense" in limit:
                    limit.pop("sense")
                    did.append(kind)
                elif kind == "limit value a string" and isinstance(
                        limit.get("value"), (int, float)):
                    limit["value"] = f"{limit['value']:g}"
                    did.append(kind)
        return result
    return resolve


def _without_go_back(did, kind):
    """
    `Study.resolve` with its go-back switched off (stage 6b): nothing is set
    aside, so the walk keeps whatever it recommended - the resolver as it was
    before. `did` gets a mark whenever the real go-back would have set aside a
    domain the resolver adopted, which is when there is something here for
    the breakage to break. Switched off where it answers, `Study._go_back`:
    since stage 7's review 1 it reads the whole of the compile's wiring plan
    (`g4compile.wiring`), which the field question reads too, so the step it
    asks cannot be the switch.
    """
    real_resolve = g4study.Study.resolve
    real_go_back = g4study.Study._go_back

    def go_back(self, view):
        aside, _said = real_go_back(self, view)
        if aside:
            did.append(kind)
        return [], []

    def resolve(self, view):
        with patch.object(g4study.Study, "_go_back", go_back):
            return real_resolve(self, view)
    return resolve


def _drops_a_name(did, kind):
    """`g4cad.written`, losing one name off a part's faces on the way to the
    file - stage 6's record, broken where a model is turned into what a file
    holds, which is the newest code on that path."""
    real = g4cad.written

    def written(model, folder):
        out = real(model, folder)
        for volume in (out.get("geometry") or {}).get("volumes") or []:
            faces = (volume.get("params") or {}).get("faces")
            if volume.get("shape") == "cad" and faces:
                # A new mapping: the one in hand is the live model's.
                volume["params"]["faces"] = {
                    name: faces[name] for name in sorted(faces)[1:]}
                did.append(kind)
                break
        return out
    return written


def _deficit_unclaimed(did, kind):
    """The resolver not claiming a body's mesh_deficit for the engine that
    meshes it (stage 6b): a goal on it becomes a gap question where one
    engine does. `did` gets a mark where the claim would have been made."""
    real = g4study.Study._asks

    def asks(self, quantity):
        found = real(self, quantity)
        if quantity == "mesh_deficit" and found and any(
                getattr(g4catalog.engine(u.engine), "meshes", False)
                for u in self.engine_uses):
            did.append(kind)
            return False
        return found
    return [patch.object(g4study.Study, "_asks", asks)]


def _either_mesh_answers(did, kind):
    """The compiler letting a goal on mesh_deficit through where two engines
    mesh the body - to be answered by whichever the record lists first
    (stage 6b). `did` gets a mark where it would have refused."""
    real = g4compile._check_one_mesh_answers

    def check(plan):
        before = len(plan.problems)
        real(plan)
        both = [p for p in plan.problems[before:] if "on a mesh of its own" in p]
        if both:
            did.append(kind)
            plan.problems[before:] = [p for p in plan.problems[before:]
                                      if p not in both]
    return [patch.object(g4compile, "_check_one_mesh_answers", check)]


def _drops_a_tolerance(did, kind):
    """`Study.to_dict`, losing a connection's `volume_tolerance` (stage 6b) on
    the way to the file: the study in memory keeps it, the file does not - a
    stated bound gone without a word, after which a mesh short of its part
    runs where it was refused."""
    real = g4study.Study.to_dict

    def to_dict(self):
        out = real(self)
        for entry in out.get("engines") or []:
            params = entry.get("params") or {}
            if "volume_tolerance" in params:
                entry["params"] = {k: v for k, v in params.items()
                                   if k != "volume_tolerance"}
                did.append(kind)
        return out
    return to_dict


def _drops_a_field_question(did, kind):
    """`Study.to_dict`, losing a goal's field question (stage 7) on the way to
    the file: asked in memory, gone from the file - reopened, the study asks
    it again as a question of this session, not the file's."""
    real = g4study.Study.to_dict

    def to_dict(self):
        out = real(self)
        kept = [o for o in out.get("open") or [] if o.get("kind") != "field"]
        if len(kept) != len(out.get("open") or []):
            out["open"] = kept
            did.append(kind)
        return out
    return to_dict


def _asks_a_field_twice(did, kind):
    """`Study._ask_fields`, asking each field question twice (stage 7)."""
    real = g4study.Study._ask_fields

    def ask_fields(self, view, held=(), on_fields=None):
        real(self, view, held, on_fields)
        twice = [o for o in self.open if o.kind == "field"]
        if twice:
            self.open.extend(copy.deepcopy(twice))
            did.append(kind)
    return [patch.object(g4study.Study, "_ask_fields", ask_fields)]


def _any_port_a_field(did, kind):
    """`EngineBlock.sends_field`, saying yes of every port: an engine's
    profile port that no call fills taken for a field, as the compile did
    before stage 7's review 1 (F1) - a goal's number read from it was 0.0."""
    real = g4engine.EngineBlock.sends_field

    def sends_field(self, quantity, region, rank):
        if not real(self, quantity, region, rank):
            did.append(kind)
        return True
    return [patch.object(g4engine.EngineBlock, "sends_field", sends_field)]


def _drops_a_rotation(did, kind):
    """`Study.to_dict`, losing a body's `rotation` (stage 6b) on the way to the
    file: the study in memory keeps it, the file does not - a part stated
    turned, solved where it was drawn, reopened unturned without a word."""
    real = g4study.Study.to_dict

    def to_dict(self):
        out = real(self)
        geometry = ((out.get("model") or {}).get("geometry") or {})
        for volume in geometry.get("volumes") or []:
            if isinstance(volume, dict) and "rotation" in volume:
                del volume["rotation"]
                did.append(kind)
        return out
    return to_dict


def _drops_a_repeat(did, kind):
    """`Study.to_dict`, losing a body's `repeat` (stage 6b, M3c) on the way to
    the file: nine tubes in memory, one in the file - reopened, the study
    names nine bodies there are none of."""
    real = g4study.Study.to_dict

    def to_dict(self):
        out = real(self)
        geometry = ((out.get("model") or {}).get("geometry") or {})
        for volume in geometry.get("volumes") or []:
            if isinstance(volume, dict) and "repeat" in volume:
                del volume["repeat"]
                did.append(kind)
        return out
    return to_dict


def _expands_a_repeat(did, kind):
    """`Study.to_dict`, writing a `repeat` out as the bodies it places (stage
    6b, M3c): the same bodies in memory, and a file that grows with the count
    and has lost the rule somebody wrote."""
    real = g4study.Study.to_dict

    def to_dict(self):
        import g4placement
        out = real(self)
        geometry = ((out.get("model") or {}).get("geometry") or {})
        if any(isinstance(v, dict) and "repeat" in v
               for v in geometry.get("volumes") or []):
            geometry["volumes"] = [dict(v) for v in g4placement.volumes(geometry)]
            did.append(kind)
        return out
    return to_dict


def _drops_an_interface(did, kind):
    """`g4cad.written`, losing the face two bodies share on the way to the
    file: stated once, in the geometry, and both bodies' solve stands on it."""
    real = g4cad.written

    def written(model, folder):
        out = real(model, folder)
        geometry = out.get("geometry") or {}
        if geometry.get("interfaces"):
            out["geometry"] = dict(geometry, interfaces=geometry["interfaces"][1:])
            did.append(kind)
        return out
    return written


# Studies the sweep builds rather than finds, by where it built them: {path:
# the name it shows}. Written under the temporary folder, never the tree.
BUILT = {}


def built_cases():
    """
    Shapes no shipped file has that a rule still needs checked, built from a
    shipped file each time the sweep runs.

    The fuel rod with its cladding solved as one temperature and a gradient
    stress stated in its fuel: a stress goal on the cladding (the `+goal`
    edit's pick) has the resolver give the cladding a stress domain of its
    own beside the file's - the one way stage 6b's go-back splits a
    capability between bodies (stage 6b; Gate's condition on review
    N2 and N3). No shipped file states a gradient stress, so without this row
    nothing in the sweep would split, and nothing would show a split undone.
    """
    folder = tempfile.mkdtemp(prefix="reopen_sweep_built_")
    with open(os.path.join(ROOT, "examples", "engines", "fuelrod_study.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    for entry in data["domains"]:
        if entry.get("capability") == "heat" and entry.get("where") == ["Clad"]:
            entry["method"], entry["params"] = "lumped", {}
    data["domains"].append({"capability": "thermal_stress",
                            "method": "gradient_1d", "where": ["Fuel"],
                            "params": {}, "why": "stated by the sweep",
                            "pinned": False})
    path = os.path.join(folder, "built_rod_split_study.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    BUILT[path] = "built/rod_split_study.json"
    # And a wall two engines mesh (stage 6b, Gate on M2): stage 6's wall with
    # a second meshing engine stated beside the first, before the clock. No
    # shipped file has two, and a goal on a body's mesh_deficit is refused
    # there naming both - which is `+deficit`'s third outcome to show.
    with open(os.path.join(ROOT, "examples", "engines", "wall_study.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    first = data["engines"][0]
    data["engines"].append({"engine": "meshfem", "usage": "precompute",
                            "produces": ["energy_balance"],
                            "params": dict(first["params"]),
                            "why": "stated by the sweep: a second mesh of "
                                   "the wall", "pinned": True})
    second = os.path.join(folder, "built_two_meshes_study.json")
    with open(second, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    # With its part beside it, as the wall's is, so that it is a study that
    # can run here, and `+field` judges what it answers (stage 7, review 1).
    shutil.copy2(os.path.join(ROOT, "examples", "engines", "wall.step"), folder)
    BUILT[second] = "built/two_meshes_study.json"
    # And a study sized at screening (stage 7, review 1): 24's farm, which
    # answers no temperature, asked for sizing. A goal on the largest
    # temperature in T1 brings heat the resolver adopts in that resolve - one
    # temperature a body, at screening - and the go-back at the wiring step
    # sets it aside for the profile of the next method: the one case it
    # mends, so `+field` shows `mended` on a study that runs. (A saved file's
    # domains are its own - stage 5d - so a shipped file's goal on a
    # quantity it already answers cannot show it.)
    with open(os.path.join(ROOT, "studies", "24_uncertainty_farm.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("study", {})["rigor"] = "sizing"
    third = os.path.join(folder, "built_sizing_study.json")
    with open(third, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    BUILT[third] = "built/sizing_study.json"
    # And a saved file with an answer on a field question (stage 7, milestone
    # 3; N2, found by the LLM session): the slab's system, a goal on the
    # hottest place on its face x+, and "none" stated on the field question
    # that goal raises. The page offers no answer there; a file or a script
    # can state one, and it is kept on the question it was stated on.
    # A study of its own on the slab's system - the shipped study's engine
    # publishes the temperature as a field, so it raises no field question.
    spec = g4study.Study.load(os.path.join(ROOT, "examples", "engines",
                                           "slab_too_hot_study.json")).spec()
    view = g4catalog.SystemView(spec)
    slab = g4study.Study("A field question with an answer stated on it")
    slab.goals = [g4study.Goal("hottest on x+", "temperature", ["Slab"],
                               reduce="max(x+)", id="hot")]
    slab.resolve(view)
    fields = [hole for hole in slab.open if hole.kind == "field"]
    assert fields, "the built study raises no field question to answer"
    fields[0].answer = "none"
    slab.resolve(view)
    fourth = os.path.join(folder, "built_field_answer_study.json")
    slab.save(fourth, spec)
    BUILT[fourth] = "built/field_answer_study.json"
    # And the slab with its goal's own limit stated beside its criterion
    # (stage 7b, M1c; Gate's C3): no shipped file states one, and a limit
    # must reopen, resolve and save as stated.
    with open(os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json"),
              encoding="utf-8") as handle:
        data = json.load(handle)
    data["goals"][0]["limit"] = {"sense": "not_above", "value": 480.0}
    fifth = os.path.join(folder, "built_your_limit_study.json")
    with open(fifth, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    BUILT[fifth] = "built/your_limit_study.json"
    return [path, second, third, fourth, fifth] + named_material_cases(folder)


def named_material_cases(folder):
    """The slab with its body's matter a material of the study's own table
    (stage 7b, M5a): no shipped file names one, and a named material must
    reopen, resolve and save as named, every column the same. Beside it, the
    three ways a table or a name is not read, each refused by its words
    (REFUSED_BY_DESIGN)."""
    import g4materials
    with open(os.path.join(ROOT, "examples", "engines", "slab_too_hot_study.json"),
              encoding="utf-8") as handle:
        plain = json.load(handle)
    mixture = plain["model"]["regions"]["Slab"]["mixture"]
    entry = g4materials.entry_of("Slab steel", mixture, {},
                                 made="2026-10-14T00:00:00+03:00")
    cases = []
    for shown, change in (
            ("named_material_study.json", None),
            ("material_and_mixture_study.json",
             lambda model: model["regions"]["Slab"]["mixture"].update(density=1.0)),
            ("material_not_in_table_study.json",
             lambda model: model["regions"]["Slab"]["mixture"].update(material="Copper")),
            ("material_entry_shape_study.json",
             lambda model: model["materials"]["Slab steel"].pop("colour"))):
        data = json.loads(json.dumps(plain))
        data["model"]["regions"]["Slab"]["mixture"] = {"material": "Slab steel"}
        data["model"]["materials"] = {"Slab steel": json.loads(json.dumps(entry))}
        if change is not None:
            change(data["model"])
        path = os.path.join(folder, "built_" + shown)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        BUILT[path] = "built/" + shown
        cases.append(path)
    return cases


# ---------------------------------------------------------------------------
# Saved runs (stage 7b, M1a; Gate's C2(d) and condition 5)
# ---------------------------------------------------------------------------

SAVED_RUNS = (("studies/27_converge_plate.json", "chosen"),
              ("examples/engines/slab_too_hot_study.json", "default"),
              # A record of version 1, saved before M1c, with no limits: read,
              # and its goals said as not judged (stage 7b, M1c; Gate's Q3).
              ("examples/engines/slab_too_hot_study.json", "version 1"))
SAVED_COLUMNS = ("saved", "reopen", "record")
RAN = {}


def _ran(path):
    """(study, plan, result) of one file, run once per sweep."""
    if path not in RAN:
        study = g4study.Study.load(os.path.join(ROOT, path))
        plan = g4compile.compile_study(study, study.spec())
        if plan.problems:
            raise RuntimeError("; ".join(plan.problems))
        RAN[path] = (study, plan, plan.run())
    return RAN[path]


def _fields_changed(folder, did, kind):
    with open(os.path.join(folder, g4runfile.FIELDS_FILE), "ab") as handle:
        handle.write(bytes(1))
    did.append(kind)


def _names_another_file(folder, did, kind):
    shutil.copy(os.path.join(folder, g4runfile.FIELDS_FILE),
                os.path.join(folder, "other.vtkhdf"))
    record_path = os.path.join(folder, g4runfile.RUN_FILE)
    with open(record_path, encoding="utf-8") as handle:
        record = json.load(handle)
    record["fields_file"]["file"] = "other.vtkhdf"
    with open(record_path, "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    did.append(kind)


SAVED_BREAKAGES = (("fields file changed", _fields_changed,
                    (g4runfile.FIELDS_FILE, "sha256")),
                   ("description names another file", _names_another_file,
                    ("other.vtkhdf", g4runfile.FIELDS_FILE)))


def _as_version_1(folder):
    """The record in `folder` rewritten as a version-1 record: no limits, no
    coupled solve's windows (version 3's, stage 7b M2), and no `within`
    (version 4's, M1d's review 1)."""
    record_path = os.path.join(folder, g4runfile.RUN_FILE)
    with open(record_path, encoding="utf-8") as handle:
        record = json.load(handle)
    record.pop("limits")
    record["result"].pop("windows")
    record.pop("within")
    record["version"] = 1
    with open(record_path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1)


def _limits_back(study, back, at_save):
    """Where a reopened run's goals are judged otherwise than the run
    recorded (`at_save`, goal_limit's answers when it was saved)."""
    found = []
    for goal, then in zip(study.goals, at_save):
        now = g4study.goal_limit(goal, back)
        same = (now.source == then.source and now.said == then.said
                and [s for s, _c in now.shown] == [s for s, _c in then.shown]
                and (now.judged is None) == (then.judged is None)
                and (now.judged is None or all(
                    getattr(now.judged, k) == getattr(then.judged, k)
                    for k in g4runfile.CRITERION_KEYS)))
        if not same:
            found.append(f"goal {goal.id or goal.quantity}: judged by "
                         f"{now.source} on reopen, {then.source} at save")
    return found


def measure_saved_run(path, where, breakage=None):
    """{column: (state, said)} for one file's run, saved and read back."""
    from test_saved_run import differences, field_as_data
    scratch = tempfile.mkdtemp(prefix="reopen_sweep_run_")
    row = {}
    try:
        study, plan, result = _ran(path)
        at_save = [g4study.goal_limit(goal) for goal in plan.study.goals]
        if where in ("chosen", "version 1"):
            saved = g4runfile.save(plan, result, os.path.join(scratch, "run"))
        else:
            with patch.dict(os.environ, {g4runfile.RUNS_VARIABLE: scratch}):
                saved = g4runfile.save(plan, result)
        folder = os.path.abspath(saved.folder)
        inside = folder.startswith(os.path.abspath(ROOT) + os.sep)
        placed = folder.startswith(os.path.abspath(scratch) + os.sep)
        words = ("the folder you chose" if where in ("chosen", "version 1")
                 else g4runfile.RUNS_VARIABLE)
        trouble = ([f"written inside the repository: {folder}"] if inside else []) + \
            ([f"written at {folder}, not where it was asked"] if not placed else []) + \
            ([f"where is not said as {words!r}: {saved.said}"] if words not in saved.said else [])
        row["saved"] = ("different", trouble) if trouble else ("same", [])
        if where == "version 1":
            _as_version_1(folder)
        if breakage is not None:
            breakage(folder)
        try:
            back = g4runfile.load(folder, study=study)
        except g4runfile.SavedRunError as refused:
            row["reopen"] = ("refused", [str(refused)])
        else:
            found = []
            for name in g4runfile.WRITTEN:
                found += differences(getattr(result, name), getattr(back, name), name)
            for name, series in result.fields.items():
                again = back.fields.get(name, [])
                if len(again) != len(series):
                    found.append(f"{name}: {len(series)} samples, {len(again)} back")
                for (t, field), (t2, field2) in zip(series, again):
                    found += differences((t, field_as_data(field)),
                                         (t2, field_as_data(field2)), name)
            said = list(back.said)
            if where == "version 1":
                # Said as version 1, and its goals not judged - nothing else.
                first = said.pop(0) if said else ""
                if g4study.NOT_RECORDED not in first:
                    found.append(f"a version-1 record is not said as one: {first!r}")
                found += [f"goal {g.id or g.quantity}: judged on reopen of a "
                          f"version-1 record" for g in study.goals
                          if g4study.goal_limit(g, back).source != "not recorded"]
            else:
                found += _limits_back(study, back, at_save)
            found += [f"said on reopen: {s}" for s in said]
            row["reopen"] = ("different", found[:6]) if found else ("same", [])
        try:
            record = g4runfile.read_record(folder)
        except g4runfile.SavedRunError as refused:
            row["record"] = ("refused", [str(refused)])
        else:
            found = []
            if record["study"] != g4runfile.study_as_run(study):
                found.append("the study as run is not the study's own")
            if record["study_digest"] != g4runfile.study_digest(study):
                found.append("the study's digest is not its own")
            sidecar = record["fields_file"]
            if sidecar is not None and sidecar["sha256"] != g4runfile.sha256_of(
                    os.path.join(folder, sidecar["file"])):
                found.append("the fields file's sha256 is not the file's")
            if where == "version 1":
                if record["version"] != 1 or "limits" in record:
                    found.append("the version-1 fixture is not a version-1 record")
            elif record["version"] != g4runfile.VERSION:
                found.append(f"written as version {record['version']}")
            elif record["within"] is not None:
                found.append("a single run records where it sat in a study of "
                             "several runs")
            elif record["limits"] != json.loads(json.dumps(
                    g4runfile.limits_of(plan.study))):
                found.append("the limits recorded are not goal_limit's at save")
            matter = sorted(n for n, r in plan.spec.regions.items() if r.mixture)
            if sorted(record["materials"]["bodies"]) != matter:
                found.append(f"bodies with matter {matter}, recorded "
                             f"{sorted(record['materials']['bodies'])}")
            row["record"] = ("different", found) if found else ("same", [])
    except Exception as error:          # the sweep runs to the end
        for column in SAVED_COLUMNS:
            row.setdefault(column, ("error", [f"{type(error).__name__}: {error}"]))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return {c: (state, Said([str(w) for w in why])) for c, (state, why) in row.items()}


def saved_run_rows(rest=()):
    """The saved runs' table: {shown name: {column: (state, said)}}."""
    rows = {}
    for path, where in SAVED_RUNS:
        if rest and not any(r in os.path.basename(path) for r in rest):
            continue
        rows[f"saved run/{os.path.basename(path)} ({where} folder)"] = \
            measure_saved_run(path, where)
    return rows


def selftest_saved_runs():
    """Each planted breakage of a saved slab refused by name in `reopen`.
    True where one was not."""
    failed = False
    path, where = SAVED_RUNS[1]
    clean = measure_saved_run(path, where)["reopen"]
    if clean[0] != "same":
        print(f"NOT SHOWN   saved run's reopen is not `same` unbroken: {short(clean[1], 150)}")
        return True
    for kind, breaking, words in SAVED_BREAKAGES:
        did = []
        state, why = measure_saved_run(
            path, where, lambda folder: breaking(folder, did, kind))["reopen"]
        line = f"{kind:30s} {'reopen':8s}"
        if not did:
            failed = True
            print(f"NOT SHOWN   {line} the breakage found nothing to break")
        elif state == "error":
            failed = True
            print(f"ERRORED     {line} {short(why, 150)}")
        elif state != "same" and all(w in " ".join(why.all) for w in words):
            print(f"caught      {line} saved run/{os.path.basename(path)}: {state} - "
                  f"{short(why, 150)}")
        else:
            failed = True
            print(f"NOT CAUGHT  {line} {state} - {short(why, 150)} (needs {words})")
    return failed


def shown(path):
    """The name a file goes by in the table."""
    return BUILT.get(path) or os.path.relpath(path, ROOT).replace("\\", "/")


def _without_split(did, kind):
    """
    `Study.resolve` with `_adopt` as it was before stage 6b split a
    capability between bodies: whatever the go-back set aside, a body joins
    the domain of its capability already there - so the method refused in it
    comes back to it, and the go-back stops with the study refused. `did`
    gets a mark whenever a split would have been made.
    """
    real_resolve = g4study.Study.resolve
    real_adopt = g4study.Study._adopt

    def adopt(self, cap, method, where, why, view, asked=False):
        aside = getattr(self, "_aside", [])
        if any(c == cap.id for c, _m, _b in aside) and any(
                d.capability == cap.id and d.where and where not in d.where
                for d in self.domains):
            did.append(kind)
        self._aside = []
        try:
            return real_adopt(self, cap, method, where, why, view, asked)
        finally:
            self._aside = aside

    def resolve(self, view):
        with patch.object(g4study.Study, "_adopt", adopt):
            return real_resolve(self, view)
    return resolve


# (breakage, the columns that have to stop being `same`). The last entry is
# the other way round: a resolver that keeps the rule has to stay `same`.
SELFTEST = (("narrowed on open", ("open",)),
            ("narrowed", ("resolve", "reopen", "api")),
            ("engine number", ("resolve", "api", "twice")),
            ("load value", ("resolve", "api")),
            ("dropped input", ("resolve", "kept", "api")),
            ("swallowed goal", ("+goal",)),
            ("swallowed goal, answered none", ("+goal",)),
            ("dropped unnamed", EDITS[:4]),
            ("dropped and only mentioned", EDITS[:4]),
            ("cleared pins", ("kept",)),
            ("question dropped", ("made",)),
            ("sticky question", ("method<>",)),
            ("stays extended", ("+-goal",)),
            ("appended note", ("twice", "fixed", "fresh")),
            ("named face dropped", ("kept", "made")),
            # Not `made`: a file with one shared face has none left to lose
            # by its second save, so the two saves are the same file.
            ("interface dropped", ("kept", "reopen")),
            # Stage 6b: a resolver that no longer asks the compiler is the
            # recommender of before - in a goal's column and in 08's, where
            # the stress under a user's fatigue is the resolver's pick.
            ("go-back off", ("+goal", "+phen", "+field")),
            # Stage 7: a goal's field question is the file's record - a save
            # that loses it, a resolve that asks it twice.
            ("field question dropped", ("+field",)),
            ("field question asked twice", ("+field",)),
            # Milestone 3 (N2): an answer a file states on a field question
            # moved to another question of the same key, or dropped - seen by
            # what a file states (`kept`, the record `stated()` keeps) and by
            # a second resolve. The compiling columns read the study's open
            # field question as refused, before and after.
            ("field answer moved", ("twice", "kept", "fixed")),
            ("field answer dropped", ("twice", "kept")),
            # Review 1: an engine's port that no call fills taken for a field
            # - decay_study's activity counted wired, answering 0.0 (F1, F5).
            ("any port a field", ("+field",)),
            # And where the go-back splits a capability between bodies, the
            # split undone: the refused method comes back to the body.
            ("split off", ("+goal",)),
            # Stage 6b: a connection's `volume_tolerance` is stated, inside an
            # engine use's params, and lost on the way to the file.
            ("volume tolerance dropped", ("kept", "reopen")),
            # And a goal on a body's mesh_deficit: not claimed where one
            # engine meshes it, or let through where two do.
            ("deficit unclaimed", ("+deficit",)),
            ("either mesh answers", ("+deficit",)),
            # Stage 6b, milestone 3b: a body's `rotation` is stated, inside the
            # geometry's volume, and lost on the way to the file. Only `kept`:
            # what a reopen compiles is the wiring, and where a body stands is
            # read when its mesh is made, which no column here does.
            ("rotation dropped", ("kept",)),
            # Stage 6b, milestone 3c: a body's `repeat` is stated, inside the
            # geometry's volume, and lost on the way to the file - dropped, or
            # written out as the bodies it places.
            ("repeat dropped", ("kept",)),
            ("repeat expanded", ("kept",)),
            # Stage 7b, M1c: a goal's own limit, stated in the file, loses its
            # sense or has its value made a string on the way to it.
            ("limit sense dropped", ("kept",)),
            ("limit value a string", ("kept",)))
KEEPS_THE_RULE = (("dropped and named", EDITS[:4]),)


def selftest(files):
    """
    Each breakage turns a column that was `same` into one that is not, on a
    file the sweep names; and a resolver that keeps the rule - drops a thing
    and names it - stays `same`. A sweep that stays green under a breakage
    cannot be trusted when it is green, and one that cannot go green for a
    correct resolver steers the resolver wrong.

    A breakage is shown only on a file whose column was `same` and in which it
    found something to break. Where no such file exists the line says NOT
    SHOWN, and the self-test fails: a class nothing can show is a class
    nothing checks.
    """
    global AFTER_OPEN
    clean = {}

    def columns_of(path, name, column, resolver=None, after_open=None,
                   written=None, to_dict=None, also=()):
        global AFTER_OPEN
        AFTER_OPEN = after_open
        try:
            with patch.object(g4study.Study, "resolve",
                              resolver or g4study.Study.resolve), \
                    patch.object(g4cad, "written", written or g4cad.written), \
                    patch.object(g4study.Study, "to_dict",
                                 to_dict or g4study.Study.to_dict), \
                    ExitStack() as more:
                for each in also:
                    more.enter_context(each)
                if column in EDITS:
                    return measure_edits(path, name)
                return measure(path, app_only=column not in NO_APP)
        except Exception as error:
            return said({column: ("error", [str(error)])})
        finally:
            AFTER_OPEN = None

    def unbroken(path, name, column):
        key = (name, column in EDITS, column in NO_APP)
        if key not in clean:
            clean[key] = columns_of(path, name, column)
        return clean[key][column]

    failed = False
    for kind, columns in SELFTEST + KEEPS_THE_RULE:
        must_break = (kind, columns) in SELFTEST
        for column in columns:
            shown_on, stayed, broke_something = None, None, False
            errored = None
            for path in files:
                name = shown(path)
                if unbroken(path, name, column)[0] != "same":
                    continue            # it has to start from same
                did = []
                if kind == "narrowed on open":
                    broken = columns_of(path, name, column, after_open=lambda s, v: (
                        _narrow(s, v) and did.append(kind)))
                elif kind == "named face dropped":
                    broken = columns_of(path, name, column,
                                        written=_drops_a_name(did, kind))
                elif kind == "interface dropped":
                    broken = columns_of(path, name, column,
                                        written=_drops_an_interface(did, kind))
                elif kind == "go-back off":
                    broken = columns_of(path, name, column,
                                        _without_go_back(did, kind))
                elif kind == "split off":
                    broken = columns_of(path, name, column,
                                        _without_split(did, kind))
                elif kind == "volume tolerance dropped":
                    broken = columns_of(path, name, column,
                                        to_dict=_drops_a_tolerance(did, kind))
                elif kind == "rotation dropped":
                    broken = columns_of(path, name, column,
                                        to_dict=_drops_a_rotation(did, kind))
                elif kind == "field question dropped":
                    broken = columns_of(path, name, column,
                                        to_dict=_drops_a_field_question(did, kind))
                elif kind == "field question asked twice":
                    broken = columns_of(path, name, column,
                                        also=_asks_a_field_twice(did, kind))
                elif kind == "any port a field":
                    broken = columns_of(path, name, column,
                                        also=_any_port_a_field(did, kind))
                elif kind == "repeat dropped":
                    broken = columns_of(path, name, column,
                                        to_dict=_drops_a_repeat(did, kind))
                elif kind == "repeat expanded":
                    broken = columns_of(path, name, column,
                                        to_dict=_expands_a_repeat(did, kind))
                elif kind == "deficit unclaimed":
                    broken = columns_of(path, name, column,
                                        also=_deficit_unclaimed(did, kind))
                elif kind == "either mesh answers":
                    broken = columns_of(path, name, column,
                                        also=_either_mesh_answers(did, kind))
                else:
                    broken = columns_of(path, name, column, _broken(kind, did))
                if broken[column][0] == "error":
                    # A breakage that errors - before it broke anything or
                    # after - has broken the sweep, not the study: it is never
                    # counted as caught, nor passed over as having nothing to
                    # break (stage 7, M3: one that patched an old signature
                    # errored instead, and read NOT SHOWN).
                    errored = (name, broken[column])
                    break
                if not did:
                    continue            # nothing in this file to break
                broke_something = True
                if broken[column][0] != "same":
                    shown_on = (name, broken[column])
                    break
                stayed = name
                if not must_break:
                    break
            line = f"{kind:30s} {column:8s}"
            if errored is not None:
                failed = True
                print(f"ERRORED     {line} {errored[0]}: the breakage raised - "
                      f"{short(errored[1][1], 150)}")
            elif not broke_something:
                failed = True
                print(f"NOT SHOWN   {line} no file that is `same` in this "
                      f"column has anything for it to break")
            elif must_break and shown_on is None:
                failed = True
                print(f"NOT CAUGHT  {line} {stayed} was broken and is still `same`")
            elif must_break:
                print(f"caught      {line} {shown_on[0]}: {shown_on[1][0]} - "
                      f"{short(shown_on[1][1], 150)}")
            elif shown_on is not None:
                failed = True
                print(f"WRONGLY RED {line} {shown_on[0]}: {shown_on[1][0]} - "
                      f"{short(shown_on[1][1], 150)}")
            else:
                print(f"stays same  {line} {stayed}")
    failed = selftest_saved_runs() or failed
    print("\nSELF-TEST " + ("FAILED" if failed else "PASSED"))
    return 1 if failed else 0


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    rest = [a for a in argv if not a.startswith("--")]
    out = None
    if "--json" in flags:
        out = rest.pop(0)
    files = (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
             + sorted(glob.glob(os.path.join(ROOT, "examples", "engines", "*study*.json")))
             + built_cases())
    if rest:
        files = [f for f in files if any(r in os.path.basename(f) for r in rest)]
    if not files:
        print("no study file matches: nothing was measured, so nothing held")
        return 2
    if "--selftest" in flags:
        return selftest(files)

    columns = COLUMNS + EDITS
    table, notes = {}, []
    print(f"{'file':38s}" + "".join(f"{c:10s}" for c in columns))
    for path in files:
        name = shown(path)
        try:
            row = measure(path)
        except Exception as error:      # the sweep runs to the end
            row = said({c: ("error", [f"{type(error).__name__}: {error}"])
                        for c in COLUMNS})
        row.update(measure_edits(path, name))
        table[name] = row
        print(f"{name[-37:]:38s}" + "".join(f"{row[c][0]:10s}" for c in columns))
        notes += [f"  {name} / {c}: {row[c][1]}" for c in columns if row[c][1]]
        if row.get("derived added"):
            notes.append(f"  {name} / derived records the first resolve wrote: "
                         f"{row['derived added']}")
    print()
    counts = {c: sum(1 for r in table.values() if r[c][0] == "same") for c in columns}
    asked = {c: sum(1 for r in table.values() if r[c][0] != "none") for c in columns}
    print("same, of those asked: "
          + ", ".join(f"{c} {counts[c]}/{asked[c]}" for c in columns))
    if notes:
        print("\nwhat was done, what differs, and why refused:")
        print("\n".join(notes))
    saved_rows = saved_run_rows(rest)
    if saved_rows:
        print(f"\n{'saved run':52s}" + "".join(f"{c:10s}" for c in SAVED_COLUMNS))
        for name, row in saved_rows.items():
            print(f"{name[-51:]:52s}" + "".join(f"{row[c][0]:10s}" for c in SAVED_COLUMNS))
            for c in SAVED_COLUMNS:
                if row[c][1]:
                    print(f"  {name} / {c}: {row[c][1]}")
    asked["saved run"] = sum(len(row) for row in saved_rows.values())
    if out:
        with open(out, "w", encoding="utf-8") as handle:
            json.dump({name: {c: ({"state": v[0], "said": v[1].all}
                                      if isinstance(v, tuple) else v)
                                  for c, v in row.items()}
                       for name, row in list(table.items()) + list(saved_rows.items())},
                      handle, indent=1)
    # Each of `+deficit`'s outcomes has to be shown somewhere, over the whole
    # corpus: an outcome no file comes to is one nothing checks.
    unshown = ([(column, f"{column}: no file came to {o}")
                for column, shown in (("+deficit", DEFICIT_SHOWN),
                                      ("+field", FIELD_SHOWN))
                for o, where in shown.items() if not where]
               if not rest else [])
    for _column, line in unshown:
        print(f"NOT SHOWN {line}")
    if "--enforce" in flags:
        bad = [(name, c, row[c]) for name, row in table.items() for c in columns
               if row[c][0] not in ("same", "none")]
        bad += [(name, c, row[c]) for name, row in saved_rows.items()
                for c in SAVED_COLUMNS if row[c][0] != "same"]
        bad += [("corpus", column, ("not shown", line))
                for column, line in unshown]
        for name, column, (state, why) in bad:
            print(f"FAIL {name} / {column}: {state} - {short(why, 200)}")
        designed = [name for name in table
                    if os.path.basename(name) in REFUSED_BY_DESIGN]
        print(f"\n{'HELD' if not bad else 'NOT HELD'}: {len(bad)} of "
              f"{sum(asked.values())} checks are not `same`; "
              f"{len(designed)} row(s) refused by design, judged by their own "
              f"words in every column: {', '.join(designed) or 'none'}")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
