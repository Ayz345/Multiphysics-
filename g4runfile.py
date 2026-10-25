"""
A run written to disk, and read back as the run it was (roadmap stage 7b,
milestone M1a; Gate's C2 and the six conditions on M1's plan line).

A saved run is a folder of two files:

  run.json        the record: what kind of file it is (`SCHEMA`, `VERSION`),
                  the app's commit, the study as it was run and its digest,
                  every attribute of the `Result` that answers a question,
                  each field's samples, what the run ran on ("materials") and
                  the plan's whole account, verbatim
  fields.vtkhdf   the arrays of every field recorded on a mesh, through
                  g4wire's one writer (each mesh once); absent, and said
                  absent, where no field is on a mesh

`save(plan, result, folder=None)` writes one; `load(folder, study=None)` reads
it back as a `SavedRun`, which IS a `g4system.Result`: the results page, the
report and stage 7's field questions read it as they read a live run, every
value bit for bit. What is wrong is refused by name and never read around - no
record, a record that is not JSON, a schema or version this reader does not
know, a key it does not class, a fields file that is missing, changed (its
sha256), or not the one a saved run names, a result whose names, series and
times do not fit each other.

A value is written as what it is (condition 1): a NaN or an infinity as a
named string, a tuple, a set and a dict whose keys are not plain strings as
named kinds - and anything else is refused on writing, by where it is. The
reader refuses a kind it does not know, a set's element or a dict's pair of
the wrong shape, and the bare NaN some JSON writers put down.

What is not written: `restart`. A saved run keeps what the run gave, not
where it got to, so it cannot be resumed, the record says so, and a resume
from one is refused by name (`RunPlan.run`).

What it ran on (Gate's ask after M0c, and his 07:50 ruling): every body that
holds matter - its mixture as written, with what was measured and what was
stated, its density, its temperature at the start, the phase it was read as
and by what (its label, or its largest part) - and one row per property a
method of the study reads of it (`g4study.properties_used`), with the value at
the body's starting temperature, its tier and the one word a person is shown,
its source, whether a temperature curve gave it, and each use. A body nothing
reads is said to be read by nothing. On reopen the saved rows stand; where
today's library answers a row differently, the difference is said beside it
with both numbers (condition 4), and a study whose digest is not the run's is
said by name (condition 3).

The study as it was run (Reviewer's I1 on M1a): the study's own dict with
the system the run ran on written measured (`study_as_run`) - not the model
the study was loaded with, which an edit to what fills a body, a stated value
or a starting temperature does not reach until the study is saved. Its digest
is taken over that, a study open on reopen is digested the same way, and where
the two differ is named both ways. A record whose study is not its digest's is
refused.

The limit each goal was judged by (stage 7b, M1c; N3 from M0b's review, Gate's
answers to M1c's plan line): `limits`, one entry per goal of the study as run,
is what `g4study.goal_limit` returned when the run was saved - the limit that
judged it, its source (yours, the body's material, the catalogue) and what was
shown beside it. A goal of a saved run is judged by that, never by a limit
derived today; where the study open now would judge it by another, both are
said. Version 2 of the record; a version-1 record is read, and its goals are
said as not judged (`g4study.NOT_RECORDED`).

A coupled solve's own windows (stage 7b, M2): an engine that runs two
participants preCICE couples answers with one entry per coupling window - its
time, the iterations it took, whether it converged, the convergence measure at
each iteration, the heat each side computed across the interface - and every
so many windows each side's interface values at its places. The result's
`windows` keeps them by engine. Version 3 of the record; a version-1 or -2
record is read with none, as no engine ran such a solve before it.

Two runs compared (C4, `compare`): one quantity in one body, the finals or a
time both recorded, on one mesh - the second's values minus the first's, place
by place, as a field on that mesh, which stage 7's questions are asked of. Two
meshes are refused: carrying a field between meshes is stage 9's mapping.
Fields on a mesh only; profiles and scalar signals are not compared here.

Where it is written (C2(f), condition 5): a folder the person chose, or a new
folder in the runs folder - by default "Geant4app runs" in the home folder,
outside the repository, or the one `GEANT4APP_RUNS` names, which is the
person's choice and said as theirs, and said as inside the app's repository
where it is. Which of these is said. A chosen folder that already holds
something is not written over; in the runs folder a name already taken (two
saves in one second) gets a number.
"""

import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess
from collections import namedtuple

import g4engine
import g4meshfield
import g4props
import g4system

SCHEMA = "geant4app.saved_run"
VERSION = 4
# What each version this reader reads holds beyond the first's (version 2:
# `limits`, stage 7b's M1c; version 3: the result's `windows`, a coupled
# solve's own windows, stage 7b's M2; version 4: `within`, where the run sits
# in a study of several runs, M1d's review 1).
VERSIONS = (1, 2, 3, 4)
RUN_FILE = "run.json"
FIELDS_FILE = "fields.vtkhdf"
RUNS_VARIABLE = "GEANT4APP_RUNS"
ROOT = os.path.dirname(os.path.abspath(__file__))

# Every attribute of a Result that answers a question, written and read back
# as it was. `fields` is written beside them, each sample in its own kind.
WRITTEN = ("names", "t", "data", "messages", "wall_time", "steps", "rejected",
           "cancelled", "stiff_warning", "invalid_signals", "waiting",
           "withheld", "held", "read_from", "solver_settings", "provenance",
           "noise", "balances", "coupling", "sweep_balances", "jacobian",
           "windows")
# What a record of each version holds in its result section. Before version 3
# no engine ran a coupled solve of its own, so a run read from one had none:
# its `windows` is read as {} - what the run held, not a guess.
WRITTEN_OF = {1: WRITTEN[:-1], 2: WRITTEN[:-1], 3: WRITTEN, 4: WRITTEN}
NOT_WRITTEN = {"restart": "where the run got to, which a saved run does not keep"}
RESUME_REFUSED = ("this is a saved run, and a saved run cannot be resumed: it "
                  "keeps what the run gave, not where it got to - the state "
                  "vector, the engines' held answers, the carried inventories. "
                  "Run the study again to carry on from its start")
# The record's keys; a key outside these is refused, as the sweep refuses a
# study's (a new kind of record is classed in the commit that adds it).
KEYS = ("schema", "version", "app", "saved_at", "study", "study_digest",
        "fields_file", "result", "fields", "materials", "account", "resume",
        "limits", "within")
KEYS_OF = {1: KEYS[:-2], 2: KEYS[:-1], 3: KEYS[:-1], 4: KEYS}
# A run of a study of several runs (a map, a sample, a fit's try) ran on its
# own copy of the study: its record's study is that copy, and `within` says
# where it sat - its label, what was set and to what, and the digest of the
# study it was varied from (Gate's ruling on M1d's review 1, AA1). A single
# run's is null; a record before version 4 holds none.
WITHIN_KEYS = ("label", "assignments", "base_study_digest")
WITHIN_NOT_RECORDED = "a single run, or saved before version 4 - not recorded"

Saved = namedtuple("Saved", "folder said")


class SavedRunError(ValueError):
    """A saved run that cannot be written or read as it is, and why."""


# ---------------------------------------------------------------------------
# A value as what it is
# ---------------------------------------------------------------------------

FLOATS = {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf")}
TAGS = ("$float", "$tuple", "$set", "$dict")


def encode(value, path="value"):
    """The value as plain JSON, each kind JSON has no word for named."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if type(value) is int:
        return value
    if type(value) is float:
        if math.isnan(value):
            return {"$float": "nan"}
        if math.isinf(value):
            return {"$float": "inf" if value > 0 else "-inf"}
        return value
    if type(value) is list:
        return [encode(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if type(value) is tuple:
        return {"$tuple": [encode(v, f"{path}[{i}]") for i, v in enumerate(value)]}
    if type(value) in (set, frozenset):
        items = sorted(value, key=lambda v: (type(v).__name__, repr(v)))
        return {"$set": [encode(v, f"{path}{{{v!r}}}") for v in items]}
    if type(value) is dict:
        if all(type(k) is str and not k.startswith("$") for k in value):
            return {k: encode(v, f"{path}[{k!r}]") for k, v in value.items()}
        return {"$dict": [[encode(k, f"{path} key {k!r}"), encode(v, f"{path}[{k!r}]")]
                          for k, v in value.items()]}
    raise SavedRunError(
        f"{path} is a {type(value).__module__}.{type(value).__name__}, which a "
        f"saved run does not write: it carries None, true/false, whole numbers, "
        f"floats (NaN and the infinities by name), strings, lists, tuples, sets "
        f"and dicts")


def decode(value, path="value"):
    """`encode`'s output back as the value it was; a kind it does not name is
    refused."""
    if isinstance(value, list):
        return [decode(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if not isinstance(value, dict):
        return value
    tags = [k for k in value if k.startswith("$")]
    if not tags:
        return {k: decode(v, f"{path}[{k!r}]") for k, v in value.items()}
    if len(value) != 1 or tags[0] not in TAGS:
        raise SavedRunError(f"{path} is written as {sorted(value)[:3]}, a kind this "
                            f"reader does not know (it knows {', '.join(TAGS)})")
    tag, inner = tags[0], value[tags[0]]
    if tag == "$float":
        if inner not in FLOATS:
            raise SavedRunError(f"{path} is the float {inner!r}, which is none of "
                                f"{', '.join(FLOATS)}")
        return FLOATS[inner]
    if not isinstance(inner, list):
        raise SavedRunError(f"{path}'s {tag} holds no list")
    if tag == "$tuple":
        return tuple(decode(v, f"{path}[{i}]") for i, v in enumerate(inner))
    if tag == "$set":
        return {_hashable(decode(v, f"{path}{{{i}}}"), f"{path}'s $set element {i}")
                for i, v in enumerate(inner)}
    out = {}
    for i, pair in enumerate(inner):
        if not isinstance(pair, list) or len(pair) != 2:
            raise SavedRunError(f"{path}'s $dict item {i} is {_absent(pair)}, and each "
                                f"item of a $dict is a [key, value] pair")
        key = _hashable(decode(pair[0], f"{path} key {i}"), f"{path}'s $dict key {i}")
        out[key] = decode(pair[1], f"{path}[{key!r}]")
    return out


def _hashable(value, where):
    """`value`, where it can be a set's element or a dict's key; else refused
    by where it is (Reviewer's I4 on M1a)."""
    try:
        hash(value)
    except TypeError:
        raise SavedRunError(f"{where} is {_absent(value)}, a {type(value).__name__}, "
                            f"which cannot be a set's element or a dict's key: a "
                            f"saved run writes those as $tuple") from None
    return value


def _bare(constant):
    raise SavedRunError(f"the record holds a bare {constant}, which a saved run "
                        f"never writes (a NaN or an infinity is written by name)")


def loads(text):
    """A record's text as JSON, refusing NaN and Infinity written bare."""
    return json.loads(text, parse_constant=_bare)


# ---------------------------------------------------------------------------
# Where it comes from, and where it goes
# ---------------------------------------------------------------------------

def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def study_as_run(study, spec=None):
    """
    The study as a run of it ran: `Study.to_dict`, with the system the run
    ran on written as that system writes itself, measured values included
    (`SystemSpec.to_dict(measured=True)`) in place of the model the study was
    loaded or last saved with - so what fills a body, a stated value and a
    starting temperature edited before the run are in it (Reviewer's I1 on
    M1a). Without `spec`, the study's own model is read back and written the
    same way, so a study open now and a run's record are digested alike.
    """
    data = study.to_dict()
    if spec is None:
        spec = study.spec()
    if spec is not None:
        data["model"] = spec.to_dict(measured=True)
    return data


def _digest(data):
    text = json.dumps(encode(data, "study"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def study_digest(study, spec=None):
    """sha256 of `study_as_run(study, spec)`, keys sorted."""
    return _digest(study_as_run(study, spec))


_ABSENT = object()


def _absent(value):
    if value is _ABSENT:
        return "absent"
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def _part(path):
    """The part of a study a place in it belongs to: a body by its name, else
    the study's own key."""
    if len(path) > 2 and path[:2] == ("model", "regions"):
        return str(path[2])
    return str(path[0]) if path else "the study"


def _where(path):
    """A place in a study's dict, as a person reads it: a body's own first."""
    if len(path) > 2 and path[:2] == ("model", "regions"):
        return f"{path[2]}'s " + (".".join(str(p) for p in path[3:]) or "body")
    return ".".join(str(p) for p in path) or "the study"


def study_differences(ran, now, path=()):
    """
    Where two studies as run differ, each place said both ways - what the
    run's study holds there and what the other holds: [(path, in the run, in
    the other)], a value absent on one side as `_ABSENT`.
    """
    if isinstance(ran, dict) and isinstance(now, dict):
        out = []
        for key in list(ran) + [k for k in now if k not in ran]:
            out += study_differences(ran.get(key, _ABSENT), now.get(key, _ABSENT),
                                     path + (key,))
        return out
    if (isinstance(ran, list) and isinstance(now, list) and len(ran) == len(now)):
        out = []
        for index, (a, b) in enumerate(zip(ran, now)):
            out += study_differences(a, b, path + (index,))
        return out
    if ran is not _ABSENT and now is not _ABSENT and type(ran) is type(now) and (
            ran == now or (isinstance(ran, float) and math.isnan(ran) and math.isnan(now))):
        return []
    return [(path, ran, now)]


SAID_PER_PART = 3


def _label_at(study, body):
    try:
        return study["model"]["regions"][body]["mixture"].get("label")
    except (KeyError, TypeError, AttributeError):
        return None


def _library_moved(path, ran, now):
    """Whether a differing place is a ready-made material's measured value
    that moved in the library since the run: under a body's
    `mixture.properties`, the body carrying the same material's name on both
    sides (Reviewer's K1 on M1a; it bites once the shipped files carry their
    materials' names, stage 7b, M0b)."""
    if len(path) < 6 or path[:2] != ("model", "regions") or path[3:5] != ("mixture", "properties"):
        return False
    label = _label_at(ran, path[2])
    return bool(label) and label == _label_at(now, path[2])


def _run_read(materials, body, prop):
    """What the run computed on for `prop` in `body`, from its own record's
    rows: the value with its unit, and whether a curve gave it; None where no
    method of the run read it."""
    entry = (materials or {}).get("bodies", {}).get(body) or {}
    for row in entry.get("rows", ()):
        if row.get("property") == prop and row.get("how") == READ_BY_A_METHOD \
                and row.get("value") is not None:
            said = f"{row['value']:.6g} {row.get('unit', '')}".rstrip()
            if row.get("curve"):
                said += ", read from a temperature curve at the body's starting temperature"
            return said
    return None


def _library_said(moved, ran, materials=None):
    """One sentence per (body, property) whose measured value moved in the
    library: the material and the property named, then and now, and what the
    run computed on - said only where every difference is the library's
    (M0b's review N6)."""
    import g4props
    said, seen = [], {}
    for path, a, b in moved:
        body, prop = path[2], path[5]
        if len(path) > 6 and path[6] != "value":
            continue
        seen.setdefault((body, prop), (a, b))
    for (body, prop), (a, b) in seen.items():
        known = g4props.PROPERTIES.get(prop)
        unit = f" {known.unit}" if known is not None and known.unit else ""
        then = "none" if a is _ABSENT else f"{_absent(a)}{unit}"
        today = "none" if b is _ABSENT else f"{_absent(b)}{unit}"
        # Of this value only, never of the whole file; and what the run read
        # is its record's (`materials`), which may be a curve's value (M0b's
        # review N6).
        read = _run_read(materials, body, prop)
        said.append(f"{body}'s {_label_at(ran, body)} {prop.replace('_', ' ')} moved in "
                    f"the library since this run: {then} then, {today} now - this "
                    f"value is the library's, not the file's; "
                    + (f"the run computed on the value it read then, {read}"
                       if read is not None else "no method of the run read it"))
    return said


def _said_differences(ran, now, other, found=None):
    """Where a run's study and `other` differ, every part that differs named
    (a body, or the study's own key) and up to SAID_PER_PART places in each."""
    parts = {}
    for path, a, b in (study_differences(ran, now) if found is None else found):
        parts.setdefault(_part(path), []).append(
            f"{_where(path)}: {_absent(a)} in the run, {_absent(b)} in {other}")
    lines = []
    for part, places in parts.items():
        lines += places[:SAID_PER_PART]
        if len(places) > SAID_PER_PART:
            lines.append(f"and {len(places) - SAID_PER_PART} more in {part}")
    return "; ".join(lines)


def app_commit():
    """The app's commit, and whether its tracked files differ from it."""
    try:
        head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=20)
        changed = subprocess.run(["git", "-C", ROOT, "status", "--porcelain",
                                  "--untracked-files=no"],
                                 capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        return {"commit": "unknown", "changed": None,
                "said": f"the app's commit is not known here: {error}"}
    commit = head.stdout.strip()
    if head.returncode or len(commit) != 40:
        return {"commit": "unknown", "changed": None,
                "said": "the app's commit is not known here: it is not a git "
                        "repository, or git could not read it"}
    if changed.returncode:
        return {"commit": commit, "changed": None,
                "said": "whether the app's files differ from that commit is not known"}
    if changed.stdout.strip():
        return {"commit": commit, "changed": True,
                "said": "the app's tracked files differed from that commit when this "
                        "run was made"}
    return {"commit": commit, "changed": False, "said": ""}


def runs_folder():
    """The app's runs folder: the one GEANT4APP_RUNS names, else "Geant4app
    runs" in the home folder."""
    return os.environ.get(RUNS_VARIABLE) or os.path.join(
        os.path.expanduser("~"), "Geant4app runs")


def runs_folder_said(base):
    """Where the runs folder `base` comes from, as a person is told it: the
    variable's choice or the app's default, and inside the app's repository
    where it is (Reviewer's I3 on M1a: the variable is the person's choice,
    and nothing checks it is outside)."""
    if os.environ.get(RUNS_VARIABLE):
        said = f"the runs folder {RUNS_VARIABLE} names, {base}"
    else:
        said = f"the app's runs folder {base} (set {RUNS_VARIABLE} to choose another)"
    if _inside(base, ROOT):
        said += (", which is inside the app's repository: git status will show "
                 "what is saved there")
    return said


def _inside(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _folder_name(study):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H%M%S")
    title = "".join(c if c.isalnum() or c in " -_" else "_"
                    for c in (getattr(study, "title", "") or "study"))[:60].strip()
    return f"{stamp} {title or 'study'}"


def _new_folder(base, name):
    """A new folder in `base` named `name`, or `name (2)`, `name (3)`, ...
    where that is taken (Reviewer's I2 on M1a: two runs saved in one second
    are both kept). Made here, so two saves never take the same one."""
    os.makedirs(base, exist_ok=True)
    for number in range(1, 10000):
        folder = os.path.join(base, name if number == 1 else f"{name} ({number})")
        try:
            os.mkdir(folder)
        except FileExistsError:
            continue
        return os.path.abspath(folder)
    raise SavedRunError(f"{base} already holds 9999 runs named {name!r}: choose a folder")


# ---------------------------------------------------------------------------
# What a run ran on
# ---------------------------------------------------------------------------

READ_BY_A_METHOD = "read by a method"
# A property a method reads as the body's own, and the mixture's attribute a
# file states it in (Region.conductivity, heat_capacity).
BODY_WRITTEN = {"conductivity": "conductivity", "specific_heat": "specific_heat"}


def g4domain_body():
    import g4domain
    return g4domain.BODY


def _kelvin(temperature):
    return "no stated temperature" if temperature is None else f"{temperature:g} K"


def _as_read(mixture, prop, temperature):
    """One property of a mixture as a method reads it, at `temperature`: the
    value, its tier and word, its source, and whether a curve gave it. Density
    is the body's own (Mixture.effective_density): as written, or worked out
    from its parts."""
    if prop == "density":
        stated = mixture.density is not None and float(mixture.density) > 0
        value = mixture.effective_density()
        word = "AS WRITTEN" if stated else "ESTIMATE"
        source = ("the mixture's density as the file writes it" if stated else
                  "worked out from its parts' densities, mixed without a change "
                  "of volume")
        return {"at": temperature, "value": float(value), "unit": "g/cm3",
                "tier": "stated" if stated else "estimated", "word": word,
                "source": source, "note": "", "curve": False,
                "said": f"density {value:.6g} g/cm3, {word}, {source}"}
    before = g4props.curve_reads()
    found = mixture.property(prop, temperature)
    curve = g4props.curve_reads() != before
    word = g4props.tier_word(found)
    known = found is not None and found.known()
    value = float(found.value) if known else None
    unit = found.unit if found is not None else ""
    source = found.source if found is not None else ""
    if known:
        said = (f"{prop} {value:.6g} {unit}".rstrip()
                + f" at {_kelvin(temperature)}, {word}, {source or 'no source given'}")
        if curve:
            said += " - read from a temperature curve at the body's starting temperature"
    else:
        said = f"{prop}: NOT KNOWN for this material at {_kelvin(temperature)}"
    return {"at": temperature, "value": value, "unit": unit,
            "tier": found.tier if found is not None else None, "word": word,
            "source": source, "note": found.note if found is not None else "",
            "curve": curve, "said": said}


def _phase_by(mixture):
    """What the phase a body was read as came from: stated (stage 7b, M0b),
    its label, or its largest part."""
    stated = getattr(mixture, "stated_phase", None)
    if stated:
        return f"stated: {stated[1]}"
    label = getattr(mixture, "label", None)
    return f"its label, {label}" if label and mixture.phase else "its largest part"


def body_entry(name, mixture, temperature, uses, engine_rows):
    """
    One body's record: its mixture as written, the phase it was read as and
    by what, and a row per property its methods read (`uses`: [(property,
    [PropertyUse])]), then `engine_rows`.
    """
    rows = []
    for prop, property_uses in uses:
        row = _as_read(mixture, prop, temperature)
        row.update(property=prop, how=READ_BY_A_METHOD,
                   uses=[list(use) for use in property_uses])
        written = BODY_WRITTEN.get(prop)
        if written and getattr(mixture, written, None) is not None and any(
                use[1] == g4domain_body() for use in property_uses):
            # A method reading the body's own value takes what the file
            # states for the mixture before the library (Mixture.
            # thermal_conductivity, heat_capacity).
            row["body_value"] = float(getattr(mixture, written))
            row["said"] += (f"; the body's own {prop} as the file writes it, "
                            f"{row['body_value']:.6g}, is what a method reading the "
                            f"body takes")
        rows.append(row)
    rows.extend(engine_rows)
    readers = sorted({use[0] for _prop, property_uses in uses for use in property_uses}
                     | {row["by"] for row in engine_rows if row.get("by")})
    label = getattr(mixture, "label", None)
    return {"mixture": mixture.to_dict(measured=True),
            "density": mixture.density,
            "temperature": temperature,
            "phase": mixture.dominant_phase(),
            "phase_by": _phase_by(mixture),
            "rows": rows,
            "read_by": readers or "nothing"}


def _stated(options, option, body):
    """The value a connection states for `option`, for `body` where it is
    kept by body; None where it cannot be read plainly."""
    value = options or {}
    for part in option.split(",")[0].split(" ")[0].split("."):
        value = value.get(body if part == "<body>" else part) if isinstance(value, dict) else None
    if isinstance(value, dict):
        value = value.get(body)
    return value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else None


def engine_rows(plan):
    """{body: [row]} - what each engine use of the plan reads of a body, what
    its connection names, states in its place, and checks unchanged (the
    adapter's own tables: BODY_READS, named_body_reads, STATES,
    checks_unchanged; Gate's 07:50 ruling)."""
    out = {}
    for block in plan.engines.values():
        adapter, use = block.adapter, block.name
        try:
            options = adapter.options() if hasattr(adapter, "options") else None
        except Exception as error:
            options, trouble = None, f"its connection could not be read: {error}"
        else:
            trouble = ""
        try:
            named = adapter.named_body_reads(options)
        except Exception as error:
            named, trouble = [], f"what its connection names could not be read: {error}"
        for body in block.regions:
            region = plan.spec.regions.get(body)
            if region is None or not region.mixture:
                continue
            snapshot = g4engine.RegionSnapshot.from_region(region)
            rows = out.setdefault(body, [])
            for key, why in adapter.BODY_READS.items():
                rows.append({"property": key, "how": f"read by {use}", "by": use,
                             "value": getattr(snapshot, key, None),
                             "said": f"{key}: {why}"})
            for key, named_body, why in named:
                if named_body not in (None, body):
                    continue
                rows.append({"property": key, "how": f"read by {use}", "by": use,
                             "named": True, "value": getattr(snapshot, key, None),
                             "said": f"{key}: {why}"})
            for prop, option in adapter.states(options).items():
                rows.append({"property": prop, "how": f"stated on {use}", "by": use,
                             "option": option, "value": _stated(options, option, body),
                             "said": f"{prop} stated on {use} by {option}, not "
                                     f"taken from the body"})
            unchanged = list(adapter.checks_unchanged())
            if unchanged:
                rows.append({"property": ", ".join(unchanged),
                             "how": f"checked unchanged by {use}", "by": use,
                             "keys": unchanged,
                             "said": f"{use} refuses to go on if the body's "
                                     f"{', '.join(unchanged)} change between its calls"})
            if trouble:
                rows.append({"property": None, "how": f"read by {use}", "by": use,
                             "said": trouble})
    return out


def materials_of(plan):
    """Every body of the plan's study that holds matter, with what it ran on."""
    import g4study
    study, spec = plan.study, plan.spec
    used = g4study.properties_used(study, spec)
    engines = engine_rows(plan)
    bodies = {}
    for name, region in spec.regions.items():
        if not region.mixture:
            continue
        bodies[name] = body_entry(name, region.mixture, region.temperature,
                                  list(used.get(name, {}).items()), engines.get(name, []))
    return {"bodies": bodies}


def _today(materials):
    """What today's library says differently from the saved rows - said,
    never put in their place."""
    import g4molecule
    said = []
    for body, entry in materials.get("bodies", {}).items():
        try:
            mixture = g4molecule.Mixture.from_dict(entry["mixture"])
        except Exception as error:
            said.append(f"{body}'s mixture as saved cannot be read by today's "
                        f"library ({type(error).__name__}: {error}); the saved rows "
                        f"stand as what the run ran on")
            continue
        for row in entry["rows"]:
            if row.get("how") != READ_BY_A_METHOD or row.get("value") is None:
                continue
            now = _as_read(mixture, row["property"], row["at"])
            if now["value"] == row["value"] and now["tier"] == row["tier"]:
                continue
            then = (f"{row['value']:.6g} {row['unit']}".rstrip()
                    + f" ({row['word']}, {row['source'] or 'no source given'})")
            today = ((f"{now['value']:.6g} {now['unit']}".rstrip()
                      + f" ({now['word']}, {now['source'] or 'no source given'})")
                     if now["value"] is not None else "no value (NOT KNOWN)")
            said.append(f"{body}'s {row['property']} at {_kelvin(row['at'])} was {then} "
                        f"when this run was saved; today's library gives {today}. The "
                        f"run's numbers were computed on the first")
    return said


# ---------------------------------------------------------------------------
# The limit each goal was judged by (stage 7b, M1c; N3)
# ---------------------------------------------------------------------------

# A criterion as a record holds it: every attribute g4catalog.Criterion has.
CRITERION_KEYS = ("id", "label", "quantity", "compare", "value", "unit",
                  "applies_to", "source", "validity", "note")
LIMIT_ENTRY_KEYS = ("goal", "judged", "source", "shown", "said")


def g4study_not_recorded():
    import g4study
    return g4study.NOT_RECORDED


def _criterion_out(crit):
    return {key: getattr(crit, key) for key in CRITERION_KEYS}


def _criterion_in(data):
    import g4catalog
    return g4catalog.Criterion(**{key: data[key] for key in CRITERION_KEYS})


def limits_of(study):
    """
    [entry] - for each goal of `study`, in order, what `g4study.goal_limit`
    returns for it now: the goal as written, the limit that judges it (None
    where none does) and its source, what is shown beside it, and the
    account's sentence (Gate's (b) on M1c: what goal_limit returned at save,
    source included). Called at save, on the compiled plan's study, where the
    limit that follows the material is set.
    """
    import g4study
    out = []
    for goal in study.goals:
        found = g4study.goal_limit(goal)
        out.append({"goal": goal.to_dict(),
                    "judged": None if found.judged is None else _criterion_out(found.judged),
                    "source": found.source,
                    "shown": [{"source": source, "criterion": _criterion_out(crit)}
                              for source, crit in found.shown],
                    "said": found.said})
    return out


def _check_limit_entry(entry, where):
    """One entry of a record's `limits` of the shape `limits_of` writes, else
    refused by where it is."""
    import g4study
    if not isinstance(entry, dict) or sorted(entry) != sorted(LIMIT_ENTRY_KEYS):
        found = sorted(entry) if isinstance(entry, dict) else type(entry).__name__
        raise SavedRunError(f"{where} holds {_absent(found)}, and a saved run writes "
                            f"each goal's limit as {', '.join(LIMIT_ENTRY_KEYS)}")
    if not isinstance(entry["goal"], dict):
        raise SavedRunError(f"{where}'s goal is not a goal as written")
    if entry["source"] not in g4study.LIMIT_SOURCES + (None,):
        raise SavedRunError(f"{where}'s source is {entry['source']!r}, which is none of "
                            f"{', '.join(g4study.LIMIT_SOURCES)}")
    if (entry["judged"] is None) != (entry["source"] is None):
        raise SavedRunError(f"{where} records a limit without its source, or a "
                            f"source without its limit")
    criteria = ([entry["judged"]] if entry["judged"] is not None else []) + [
        shown.get("criterion") if isinstance(shown, dict) else shown
        for shown in (entry["shown"] if isinstance(entry["shown"], list) else [None])]
    for crit in criteria:
        if not isinstance(crit, dict) or sorted(crit) != sorted(CRITERION_KEYS):
            raise SavedRunError(f"{where} holds a limit written as {_absent(crit)}, "
                                f"and a saved run writes one as {', '.join(CRITERION_KEYS)}")
        value = crit["value"]
        if crit["compare"] not in ("max", "min") or isinstance(value, bool) \
                or not isinstance(value, (int, float)):
            raise SavedRunError(f"{where} holds a limit compared as {crit['compare']!r} "
                                f"with the value {_absent(value)}: a limit is a "
                                f"number, kept as a maximum or a minimum")
        _record_number(value, f"{where}'s limit value")
    if not isinstance(entry["said"], str):
        raise SavedRunError(f"{where}'s said is not a sentence")


def recorded_limit(recorded, goal):
    """
    The `g4study.GoalLimit` a saved run recorded for `goal` - found by the goal
    as written, the first of the run's goals equal to it. A run saved before
    M1c recorded none (`recorded` None), and a goal that is not one of the
    run's is not judged by it; each is said.
    """
    import g4study
    if recorded is None:
        return g4study.GoalLimit(None, "not recorded", (), g4study.NOT_RECORDED)
    written = goal.to_dict()
    for entry in recorded:
        if entry["goal"] == written:
            return g4study.GoalLimit(
                None if entry["judged"] is None else _criterion_in(entry["judged"]),
                entry["source"],
                tuple((shown["source"], _criterion_in(shown["criterion"]))
                      for shown in entry["shown"]),
                entry["said"])
    return g4study.GoalLimit(None, "not recorded", (),
                             "this goal is not one of the run's as it was saved, so the "
                             "run recorded no limit for it")


def recorded_level(recorded, goal, region):
    """
    The level the run's own goal of `goal`'s bare share in `region` was made
    at, as the record holds it (`limits`, a version-2 record or later): from
    the first entry whose goal is of the same quantity, the same share (the
    operator alone) and names the body - the level its reduction writes where
    it writes one ("fraction_above(1500 K)": its signal was made at 1500 K,
    whatever criterion judged it; M1d's review 1, AA2), else the criterion it
    was judged at - or None where the record holds no limits (version 1) or
    no such goal. For a goal read against the run that is not one of the
    run's: its number is the run's share over this level, said as the run's
    own (M1c's review 2, X1).
    """
    if not recorded:
        return None
    import g4catalog
    import g4reduce
    try:
        how = g4reduce.parse(goal.reduce) if goal.reduce else None
    except g4reduce.ReductionError:
        return None
    if how is None or how.operator not in g4reduce.OVER or how.limit is not None:
        return None
    for entry in recorded:
        written = entry["goal"]
        if written.get("quantity") != goal.quantity:
            continue
        try:
            theirs = g4reduce.parse(written.get("reduce") or "")
        except g4reduce.ReductionError:
            continue
        if theirs.operator != how.operator:
            continue
        where = written.get("where") or []
        if where and region not in where:
            continue
        if theirs.limit is not None:
            return g4catalog.Criterion("written", "the level its reduction writes",
                                       goal.quantity, "max", theirs.limit, theirs.unit)
        if entry["judged"] is None:
            continue
        return _criterion_in(entry["judged"])
    return None


def _limit_words(limit):
    if limit.judged is None:
        return "no limit"
    return f"{g4study_source_words(limit.source)}, {limit.judged.describe()}"


def g4study_source_words(source):
    import g4study
    return g4study.SOURCE_WORDS.get(source, str(source))


def _same_limit(a, b):
    if (a.judged is None) != (b.judged is None):
        return False
    if a.judged is None:
        return True
    return a.source == b.source and all(
        getattr(a.judged, key) == getattr(b.judged, key)
        for key in ("quantity", "compare", "value", "unit"))


def _limits_today(recorded, study, spec=None):
    """Where the study open now would judge one of the run's goals by another
    limit than the run recorded, both said - the run's verdicts are by the
    one it recorded (N3). The limit that follows the material is worked out
    on copies of the open study's goals; the study is not changed."""
    if recorded is None:
        return []
    import copy
    import types
    import g4compile
    import g4study
    goals = [copy.copy(goal) for goal in getattr(study, "goals", ())]
    if spec is None:
        spec = study.spec()
    if spec is not None:
        g4compile.follow_material_limits(types.SimpleNamespace(goals=goals), spec)
    said = []
    for goal in goals:
        then = recorded_limit(recorded, goal)
        if then.source == "not recorded":
            continue
        now = g4study.goal_limit(goal)
        if not _same_limit(then, now):
            who = f"goal {goal.id}" if goal.id else f"the goal on {goal.quantity}"
            said.append(f"{who} was judged by {_limit_words(then)} when this run was "
                        f"saved; the study open now would judge it by "
                        f"{_limit_words(now)}. The run's verdicts are by the first")
    return said


# ---------------------------------------------------------------------------
# Two runs compared (stage 7b, M1c; C4)
# ---------------------------------------------------------------------------

Comparison = namedtuple("Comparison", "difference first second names t_first t_second said")
TWO_MESHES = ("two meshes - carrying a field between two meshes is stage 9's "
              "mapping, and is not done here")
TIMES_SAID = 6


def mesh_fields_of(result, quantity, body):
    """The names of `result`'s fields on a mesh that answer `quantity` in
    `body`: a field named for it (`<block>.<quantity>.mesh@<body>`, as a run
    records one), whose samples are on a mesh."""
    out = []
    for name, samples in getattr(result, "fields", {}).items():
        head, _, where = name.rpartition("@")
        if where != body or quantity not in head.split("."):
            continue
        if samples and all(isinstance(f, g4meshfield.MeshField) for _t, f in samples):
            out.append(name)
    return out


def comparable(first, second):
    """[(quantity, body, name)] - the fields on a mesh both runs hold, by
    name: what `compare` can be asked of the two."""
    out = []
    for name, samples in getattr(first, "fields", {}).items():
        theirs = getattr(second, "fields", {}).get(name)
        if not theirs or not samples:
            continue
        if not all(isinstance(f, g4meshfield.MeshField) for _t, f in samples + theirs):
            continue
        head, _, body = name.rpartition("@")
        parts = head.split(".")
        if len(parts) >= 3 and parts[-1] == "mesh":
            out.append((parts[-2], body, name))
    return out


def _times(samples):
    times = [t for t, _f in samples]
    said = ", ".join(f"{t:g}" for t in times[:TIMES_SAID])
    if len(times) > TIMES_SAID:
        said += f" and {len(times) - TIMES_SAID} more"
    return said


def _one(result, which, quantity, body):
    names = mesh_fields_of(result, quantity, body)
    if not names:
        held = sorted({f"{q} in {b}" for q, b, _n in comparable(result, result)})
        raise SavedRunError(f"the {which} run holds no field of {quantity} on a mesh "
                            f"in {body}" + (f"; it holds {', '.join(held)}" if held
                                            else "; it holds no field on a mesh"))
    if len(names) > 1:
        raise SavedRunError(f"the {which} run holds {len(names)} fields of {quantity} "
                            f"on a mesh in {body} - {', '.join(names)} - and which "
                            f"one is meant is not said")
    return names[0], result.fields[names[0]]


def compare(first, second, quantity, body, when="final"):
    """
    The second run's `quantity` in `body` minus the first's, at the place
    each value is at, on the one mesh both are on: a `Comparison` whose
    `difference` is a MeshField on that mesh (kind, location and components
    kept), so stage 7's questions - `g4meshfield.extreme`, `over` - are asked
    of it as of any field. `when` is "final" (each run's last sample, the
    times said) or a time both runs recorded exactly; a time one does not
    hold is refused, naming the times each holds. Arithmetic on the values
    given, at the mesh's own places: no interpolation, and no field carried
    between two meshes - those are refused (TWO_MESHES).
    """
    name_a, series_a = _one(first, "first", quantity, body)
    name_b, series_b = _one(second, "second", quantity, body)
    if when == "final":
        (t_a, a), (t_b, b) = series_a[-1], series_b[-1]
    else:
        if isinstance(when, bool) or not isinstance(when, (int, float)):
            raise SavedRunError(f"when is {when!r}: \"final\", or a time both runs "
                                f"recorded")
        held_a = [(t, f) for t, f in series_a if t == when]
        held_b = [(t, f) for t, f in series_b if t == when]
        if not held_a or not held_b:
            raise SavedRunError(
                f"t = {when:g} s is not a time both runs recorded {quantity} in {body} "
                f"at: the first holds {_times(series_a)} s, the second {_times(series_b)} "
                f"s - a time between two samples is not compared")
        (t_a, a), (t_b, b) = held_a[-1], held_b[-1]
    if a.mesh.fingerprint() != b.mesh.fingerprint():
        raise SavedRunError(f"{quantity} in {body} is on {a.mesh.fingerprint()[:12]}... in "
                            f"the first run and on {b.mesh.fingerprint()[:12]}... in the "
                            f"second: {TWO_MESHES}")
    for what in ("kind", "location", "components"):
        if getattr(a, what) != getattr(b, what):
            raise SavedRunError(f"{quantity} in {body} is {what} {getattr(a, what)!r} in "
                                f"the first run and {getattr(b, what)!r} in the second, "
                                f"and only fields alike place by place are compared")
    difference = g4meshfield.MeshField(
        a.mesh, [y - x for x, y in zip(a.values, b.values)], a.kind, a.location,
        a.components, a.body)
    times = (f"the finals, t = {t_a:g} s in the first and t = {t_b:g} s in the second"
             if when == "final" else f"t = {t_a:g} s in both")
    said = (f"{quantity} in {body}, the second run's minus the first's, at "
            f"{times}, on one mesh ({a.mesh.locations(a.location)} {a.location}s; "
            f"{name_a}" + ("" if name_b == name_a else f" and {name_b}") + ")")
    return Comparison(difference, a, b, (name_a, name_b), t_a, t_b, said)


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def within_of(label, assignments, base_plan):
    """Where a run sits in a study of several runs, as a record's `within`
    holds it: its label, what was set and to what, and the digest of the
    study it was varied from (`base_plan`'s - the plan the study was run
    from)."""
    return {"label": label, "assignments": dict(assignments),
            "base_study_digest": study_digest(base_plan.study, base_plan.spec)}


def save(plan, result, folder=None, within=None):
    """
    Write `result`, a run of `plan`, to `folder` - or to a new folder in the
    app's runs folder - and say where. Returns Saved(folder, said).

    `plan` is the plan the run ran - for a run of a study of several runs,
    that run's own (`Run.plan`), never the study it was varied from - and
    `within` says where it sat (`within_of`); None for a single run.

    A result a study's run made knows that run (`g4studytypes.run_of`); one
    handed with a plan that is not its run's is refused, nothing written
    (Gate's ruling on M1d's review 1). A result no run marked is saved under
    the plan handed.
    """
    _check_plan_is_the_runs(plan, result)
    chosen = folder is not None
    if chosen:
        folder = os.path.abspath(folder)
        if os.path.exists(folder) and (not os.path.isdir(folder) or os.listdir(folder)):
            raise SavedRunError(f"{folder} already holds something, and a saved run is "
                                f"not written over anything: choose an empty folder")
        made = not os.path.exists(folder)
        os.makedirs(folder, exist_ok=True)
    else:
        base = os.path.abspath(runs_folder())
        folder, made = _new_folder(base, _folder_name(plan.study)), True
    try:
        _write(plan, result, folder, within)
    except BaseException:
        if made:
            shutil.rmtree(folder, ignore_errors=True)
        else:
            for name in (RUN_FILE, FIELDS_FILE, RUN_FILE + ".part"):
                if os.path.exists(os.path.join(folder, name)):
                    os.remove(os.path.join(folder, name))
        raise
    if chosen:
        said = f"Saved in {folder}, the folder you chose."
    else:
        said = f"Saved in {folder}, in {runs_folder_said(base)}."
    return Saved(folder, said)


def _check_plan_is_the_runs(plan, result):
    import g4studytypes
    run = g4studytypes.run_of(result)
    if run is None:
        return
    try:
        ran = run.plan
    except g4studytypes.RunPlanError as error:
        raise SavedRunError(str(error)) from None
    if ran is None:
        return
    own, handed = study_digest(ran.study, ran.spec), study_digest(plan.study, plan.spec)
    if own != handed:
        raise SavedRunError(f"this result was made by run {run.label} on its own copy of the "
                            f"study (digest {own[:12]}...), and the plan handed with it is "
                            f"another study's ({handed[:12]}...): a saved run is recorded as "
                            f"the run it was, so it is not saved under another's")


def _write(plan, result, folder, within=None):
    import g4wire
    ran = study_as_run(plan.study, plan.spec)
    series, mesh_fields, meshes = {}, {}, {}
    # One dict a mesh, not one a sample: a run's samples share their mesh, and
    # a dict for each was every mesh of the run in memory at once (R01's end,
    # about 8 GB; stage 9, M1-1). The wire still writes one block a content.
    mesh_dicts = {}             # id(mesh) -> (mesh, its dict); the mesh kept so its id stays its own
    for name, samples in result.fields.items():
        entries = []
        for index, (t, field) in enumerate(samples):
            where = f"fields[{name!r}][{index}]"
            if isinstance(field, g4meshfield.MeshField):
                made = mesh_dicts.get(id(field.mesh))
                if made is None:
                    made = mesh_dicts[id(field.mesh)] = (field.mesh, field.mesh.to_dict())
                mesh_fields.setdefault(name, {})[str(index)] = field.to_dict(mesh=made[1])
                meshes[("mesh_fields", name, str(index))] = field.mesh
                transfer = (None if field.transfer is None
                            else g4meshfield._thawed(field.transfer))
                entries.append({"t": encode(t, where), "mesh": str(index),
                                "transfer": encode(transfer, where + ".transfer")})
            elif isinstance(field, g4engine.Field):
                entries.append({"t": encode(t, where),
                                "profile": encode(field.to_dict(), where)})
            else:
                raise SavedRunError(f"{where} is a {type(field).__name__}, which is "
                                    f"neither a profile nor a field on a mesh")
        series[name] = entries
    wire, sidecar = None, None
    if mesh_fields:
        keys = {}
        wired = g4wire.dehydrate({"mesh_fields": mesh_fields},
                                 os.path.join(folder, FIELDS_FILE), keys)
        # A run reopened in the process that saved it finds its meshes'
        # verdicts kept; one reopened anywhere else checks them whole (M1b).
        for where, mesh in meshes.items():
            g4meshfield.remember_verdict(keys.get(where), mesh)
        sidecar = wired["sidecar"]
        wire = encode(wired["mesh_fields"], "fields' description")
    record = {
        "schema": SCHEMA, "version": VERSION, "app": app_commit(),
        "saved_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "study": encode(ran, "study"),
        "study_digest": _digest(ran),
        "fields_file": sidecar,
        "result": {name: encode(getattr(result, name), name) for name in WRITTEN},
        "fields": {"series": series, "wire": wire},
        "materials": encode(materials_of(plan), "materials"),
        "account": {"notes": list(plan.notes), "problems": list(plan.problems),
                    "unavailable": list(plan.unavailable)},
        "resume": RESUME_REFUSED,
        "limits": encode(limits_of(plan.study), "limits"),
        "within": None if within is None else encode(within, "within"),
    }
    text = json.dumps(record, allow_nan=False, indent=1)
    part = os.path.join(folder, RUN_FILE + ".part")
    with open(part, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(part, os.path.join(folder, RUN_FILE))


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

class SavedRun(g4system.Result):
    """
    A run read back from disk: a `Result`, every written attribute and field
    as the run gave it, and `restart` None. Beside it: `record` (schema,
    version, the app's commit, when, the study's digest, where), `study`
    (the study as it was run, `study_as_run`), `materials`,
    `account` and `said` - what is different now (another study, a library
    that has moved), each a sentence.
    """

    RESUME_REFUSED = RESUME_REFUSED


def read_record(folder):
    """The record of the saved run in `folder`, checked and decoded."""
    if not os.path.isdir(folder):
        raise SavedRunError(f"there is no saved run at {folder}: there is no such folder")
    path = os.path.join(folder, RUN_FILE)
    if not os.path.exists(path):
        raise SavedRunError(f"{folder} holds no {RUN_FILE}, so it is no saved run")
    try:
        with open(path, encoding="utf-8") as handle:
            raw = loads(handle.read())
    except SavedRunError:
        raise
    except (OSError, ValueError) as error:
        raise SavedRunError(f"{path} cannot be read as a saved run's {RUN_FILE}: "
                            f"{type(error).__name__}: {error}") from None
    if not isinstance(raw, dict):
        raise SavedRunError(f"{path} is not a saved run's record: it is no JSON object")
    if raw.get("schema") != SCHEMA:
        raise SavedRunError(f"{path} says it is {raw.get('schema')!r}, and this reader "
                            f"reads {SCHEMA!r}")
    version = raw.get("version")
    if type(version) is not int or version not in VERSIONS:
        raise SavedRunError(f"{path} is {SCHEMA} version {version!r}, and "
                            f"this reader knows versions "
                            f"{', '.join(map(str, VERSIONS))}")
    keys = KEYS_OF[version]
    unknown = sorted(set(raw) - set(keys))
    if unknown:
        raise SavedRunError(f"{path} holds {', '.join(unknown)}, which a {SCHEMA} "
                            f"version {version} record does not have")
    missing = [k for k in keys if k not in raw]
    if missing:
        raise SavedRunError(f"{path} has no {', '.join(missing)}")
    record = {k: decode(v, k) for k, v in raw.items()}
    _check_sections(record, path)
    return record


# Each section of a record and the shape a run writes it in (Reviewer's K2 on
# M1a: I4's check stopped at the result section). The result section is read
# against itself by `_check_result`.
SECTIONS = {"schema": str, "version": int, "app": dict, "saved_at": str,
            "study": dict, "study_digest": str, "fields_file": (dict, type(None)),
            "result": dict, "fields": dict, "materials": dict, "account": dict,
            "resume": str, "limits": list, "within": (dict, type(None))}
SECTION_KEYS = {"fields": {"series": dict, "wire": (dict, type(None))},
                "materials": {"bodies": dict},
                "account": {"notes": list, "problems": list, "unavailable": list}}


def _kind(kinds):
    kinds = kinds if isinstance(kinds, tuple) else (kinds,)
    return " or ".join("null" if k is type(None) else k.__name__ for k in kinds)


def _check_sections(record, path):
    """Every section of the shape a run writes it in, else refused by its
    name."""
    for key, kinds in SECTIONS.items():
        if key not in record:
            continue                    # a version-1 record has no limits
        value = record[key]
        if not isinstance(value, kinds) or isinstance(value, bool):
            raise SavedRunError(f"{path}'s {key} is of kind {type(value).__name__}, and "
                                f"a saved run writes it as {_kind(kinds)}")
    for key, parts in SECTION_KEYS.items():
        for part, kinds in parts.items():
            if part not in record[key] or not isinstance(record[key][part], kinds):
                found = (f"of kind {type(record[key][part]).__name__}"
                         if part in record[key] else "missing")
                raise SavedRunError(f"{path}'s {key}.{part} is {found}, and a saved "
                                    f"run writes it as {_kind(kinds)}")
    if len(record["study_digest"]) != 64:
        raise SavedRunError(f"{path}'s study_digest is not a sha256 (64 hex digits)")
    for index, entry in enumerate(record.get("limits", ())):
        _check_limit_entry(entry, f"{path}'s limits[{index}]")
    if record.get("within") is not None:
        _check_within(record["within"], f"{path}'s within")


def _check_within(within, where):
    """A record's `within` of the shape `within_of` writes, else refused by
    where it is."""
    if sorted(within) != sorted(WITHIN_KEYS):
        raise SavedRunError(f"{where} holds {', '.join(sorted(within)) or 'nothing'}, "
                            f"and a saved run writes {', '.join(WITHIN_KEYS)}")
    if not isinstance(within["label"], str) or not within["label"]:
        raise SavedRunError(f"{where}'s label is not the run's label, a sentence")
    if not isinstance(within["assignments"], dict):
        raise SavedRunError(f"{where}'s assignments are not what was set, by where")
    for target, value in within["assignments"].items():
        if type(value) in (int, float):
            _record_number(value, f"{where}'s assignments[{target!r}]")
    digest = within["base_study_digest"]
    if not isinstance(digest, str) or len(digest) != 64:
        raise SavedRunError(f"{where}'s base_study_digest is not a sha256 (64 hex digits)")


def _record_number(value, where, finite=True):
    """
    A number a record holds, held to the rule a window's numbers are
    (`g4engine._window_number`): an int or a float that a float holds, and
    finite - else refused by where it is (M2's review 2, AB1; review 24, AC1
    and AC2: a 400-digit integer raised a bare OverflowError out of `load`,
    or was read as it is). `finite` False is a result's series, where a NaN
    or an infinity the run gave is written by name and read as it was.
    """
    try:
        if finite:
            return g4engine._window_number(value, where)
        return float(value)
    except OverflowError:
        raise SavedRunError(f"{where} holds an integer of {len(str(abs(value)))} "
                            f"digits, too large for a number") from None
    except ValueError as error:
        raise SavedRunError(str(error)) from None


def _check_result(stored, folder, version=VERSION):
    """
    The result section read against itself, as a run writes it (Reviewer's
    I4 on M1a): every attribute its version writes there and no other (a
    version-3 run's `windows` too, each window as `g4engine` reads it off
    the wire); `names` distinct
    strings; `t` numbers; `data` one series per name, in the names' order,
    each as long as `t`. A record that cannot be the run it claims is refused
    by what is wrong; a hand-edited value of the right shape is not caught -
    `run.json` has no digest of its own.
    """
    where = f"{folder}'s {RUN_FILE}"
    if not isinstance(stored, dict):
        raise SavedRunError(f"{where} holds no result section")
    wrong = sorted(set(stored) ^ set(WRITTEN_OF[version]))
    if wrong:
        raise SavedRunError(f"{where}'s result section does not hold the attributes "
                            f"a version-{version} run writes: {', '.join(wrong)} differ")
    windows = stored.get("windows", {})
    if not isinstance(windows, dict):
        raise SavedRunError(f"{where}'s result windows are not keyed by engine")
    for name, rows in windows.items():
        try:
            g4engine._windows_from(rows)
        except (TypeError, ValueError, KeyError, OverflowError) as error:
            raise SavedRunError(f"{where}'s result windows[{name!r}]: {error}") from None
    names, t, data = stored["names"], stored["t"], stored["data"]
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise SavedRunError(f"{where}'s result names are not a list of signal names")
    if len(set(names)) != len(names):
        raise SavedRunError(f"{where}'s result names "
                            f"{sorted({n for n in names if names.count(n) > 1})} "
                            f"more than once")
    if not isinstance(t, list) or not all(
            type(x) in (int, float) for x in t):
        raise SavedRunError(f"{where}'s result t is not a list of times")
    for index, x in enumerate(t):
        _record_number(x, f"{where}'s result t[{index}]")
    for name in ("wall_time", "steps", "rejected"):
        if type(stored[name]) in (int, float):
            _record_number(stored[name], f"{where}'s result {name}")
    if not isinstance(data, dict) or list(data) != names:
        found = sorted(data) if isinstance(data, dict) else type(data).__name__
        raise SavedRunError(f"{where}'s result data holds {_absent(found)}, and its "
                            f"names are {_absent(names)}: a run records one series "
                            f"per name, in that order")
    for name, series in data.items():
        if not isinstance(series, list) or len(series) != len(t):
            raise SavedRunError(f"{where}'s result data[{name!r}] holds "
                                f"{len(series) if isinstance(series, list) else type(series).__name__}"
                                f" samples, and t holds {len(t)}")
        for index, x in enumerate(series):
            if type(x) in (int, float):
                _record_number(x, f"{where}'s result data[{name!r}][{index}]",
                               finite=False)


def load(folder, study=None, spec=None):
    """
    The saved run in `folder` as a `SavedRun`. With `study` (and `spec`, the
    system open with it where that is not yet saved in it), a study whose
    digest is not the run's is said, with where the two differ named both
    ways: what the run's study holds there and what the open one holds.
    """
    import g4wire
    folder = os.path.abspath(folder)
    record = read_record(folder)
    sidecar, wire = record["fields_file"], record["fields"].get("wire")
    meshed = {}
    if sidecar is None:
        if wire:
            raise SavedRunError(f"{folder}'s {RUN_FILE} records fields on a mesh and "
                                f"names no {FIELDS_FILE} to read them from")
    else:
        if not wire:
            raise SavedRunError(f"{folder}'s {RUN_FILE} names a fields file "
                                f"({sidecar.get('file')}) and records no field on a "
                                f"mesh to read from it")
        if sidecar.get("file") != FIELDS_FILE:
            raise SavedRunError(f"{folder}'s {RUN_FILE} names its fields file "
                                f"{sidecar.get('file')!r}, and a saved run's is "
                                f"{FIELDS_FILE}: it is not read")
        try:
            meshed = g4wire.hydrate({"mesh_fields": wire, "sidecar": sidecar}, folder,
                                    f"the saved run at {folder}")["mesh_fields"]
        except g4wire.WireError as error:
            raise SavedRunError(str(error)) from None
    if _digest(record["study"]) != record["study_digest"]:
        raise SavedRunError(f"{folder}'s {RUN_FILE} records a study whose digest is "
                            f"not the one it records ({record['study_digest'][:12]}...): "
                            f"the record was changed after it was written")
    stored = record["result"]
    _check_result(stored, folder, record["version"])
    saved = SavedRun(stored["names"])
    for name in WRITTEN:
        setattr(saved, name, stored[name] if name in stored else {})
    saved.restart = None
    for name, entries in record["fields"]["series"].items():
        samples = []
        for entry in entries:
            if "profile" in entry:
                field = g4engine.Field.from_dict(entry["profile"])
            else:
                data = meshed.get(name, {}).get(entry["mesh"])
                if data is None:
                    raise SavedRunError(f"{folder}'s field {name!r} names sample "
                                        f"{entry['mesh']} on a mesh, which "
                                        f"{FIELDS_FILE} does not hold")
                field = g4meshfield.MeshField.from_dict(data)
                if entry.get("transfer") is not None:
                    field = g4meshfield.MeshField(
                        field.mesh, field.values, field.kind, field.location,
                        field.components, field.body, transfer=entry["transfer"])
            samples.append((entry["t"], field))
        saved.fields[name] = samples
    saved.record = {k: record[k] for k in ("schema", "version", "app", "saved_at",
                                           "study_digest", "fields_file")}
    saved.record["folder"] = folder
    saved.study = record["study"]
    saved.materials = record["materials"]
    saved.account = record["account"]
    # What judged each goal when the run was saved: None for a version-1
    # record, whose goals are then said as not judged (stage 7b, M1c).
    saved.recorded_limits = record.get("limits")
    # Where the run sat in a study of several runs: None for a single run and
    # for a record before version 4, which did not say (M1d's review 1, AA1).
    saved.within = record.get("within")
    saved.said = []
    if saved.recorded_limits is None:
        saved.said.append(f"this run was saved as version {record['version']} of "
                          f"the record: {g4study_not_recorded()}, so its goals are "
                          f"not judged here")
    now = None
    if study is not None:
        open_now = study_as_run(study, spec)
        now = _digest(open_now)
        if now != record["study_digest"]:
            found = study_differences(record["study"], open_now)
            moved = [d for d in found if _library_moved(d[0], record["study"], open_now)]
            if len(moved) == len(found):
                # Every difference is the library's: said as the library's.
                saved.said.extend(_library_said(moved, record["study"], record["materials"]))
            else:
                # Anything else differs too: one sentence, every place in it,
                # the library's among them (M0b's review N6).
                saved.said.append(
                    f"this run was made from a study with digest "
                    f"{record['study_digest'][:12]}..., and the study open now has "
                    f"digest {now[:12]}...: they are not the same study, and the "
                    f"run's numbers are the saved study's - "
                    + _said_differences(record["study"], open_now, "the study open now",
                                        found))
        saved.said.extend(_limits_today(saved.recorded_limits, study, spec))
    if saved.within is not None:
        saved.said.append(within_said(saved.within, now))
    saved.said.extend(_today(saved.materials))
    return saved


def within_none(version):
    """What a record with no `within` says of where its run sat: a version-4
    record writes null for a single run; one before version 4 did not say."""
    if type(version) is int and version >= 4:
        return "a single run, not one of a study of several runs"
    return WITHIN_NOT_RECORDED


def within_said(within, now=None):
    """Where a run sat in its study of several runs, in one sentence - said,
    never applied: its label, what was set, and the study it was varied from,
    with whether that is the study open now (digest `now`) where one is."""
    import g4reduce
    sets = "; ".join(
        f"{target} = {g4reduce._number(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else _absent(value)}"
        for target, value in within["assignments"].items()) or "nothing set"
    base = within["base_study_digest"]
    said = (f"this run is {within['label']} of a study of several runs ({sets}), each "
            f"run on its own copy of the study it was varied from, digest {base[:12]}...")
    if now is not None:
        said += (" - the study open now" if now == base else
                 " - not the study open now")
    return said
