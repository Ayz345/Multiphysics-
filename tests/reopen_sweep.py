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
file compiled as saved (Study.load, then compile - what the snapshot runs):

  open       the app's Open study, then compile
  resolve    open, one re-resolve - what any later choice on the review page
             does - then compile
  twice      open, resolve, resolve: the study, and the resolver's notes, are
             what they were after one
  kept       open, resolve, save: every value the file states is in the saved
             file and equal, and nothing is added but derived records
             (`DERIVED`). A file that already holds derived records - it was
             exported resolved - is allowed no additions at all. A pin mark is
             content: it decides what the next resolve does
  fixed      open that saved file, resolve, save again: the same bytes
  reopen     that saved file, opened, and opened and resolved: both compile
             to what the original does
  api        Study.load, resolve, compile - the door scripts and tests use,
             with no app in it
  fresh      the file's questions with none of its answers' physics - goals,
             loads, stated inputs, answered questions - resolved once and
             twice: idempotence where nothing is kept. It compares the study
             with itself, not with the file

and an edit tier, driven through the app's own handlers with their dialogs
answered for them (`SystemFlow._add_goal`, `_change_method`,
`_add_phenomenon`, `_remove_goal`):

  +goal      a goal on a quantity nothing in the file owns, in one body: after
             the re-resolve it has an owner or a question - never neither
  method     one domain switched to another built method
  +phen      a phenomenon added in one body
  -goal      the last goal removed

each one `same` when the edit took effect, every domain and engine use the
file stated and the edit did not touch is as it was, and whatever went is
named in the resolver's notes. Whether the edited study still compiles is
reported beside it and not judged: a user may choose a method the rest of the
study refuses.

A compile is `same` when it is wired and what it would run is the saved
file's: the same domains in the coupled model, each on the same bodies with
the same parameters; the same engines and blocks; and the same connections.
Most shipped studies have no connections at all - their physics is all inside
the coupled model - so connections alone would call a study that now runs
other physics the same. "Wired" is asked, not "ready", so a machine without
the solvers measures the same thing as one with them.

A file with a top-level key this sweep does not know fails every column: a new
kind of record in a study has to be classed here, stated or derived, in the
commit that adds it.

    python tests/reopen_sweep.py              the table
    python tests/reopen_sweep.py --json out   and every detail, as JSON
    python tests/reopen_sweep.py --enforce    exit 1 on anything not `same`
    python tests/reopen_sweep.py --selftest   break the resolver four ways and
                                              check the sweep says so
    python tests/reopen_sweep.py 08 19        only files whose name has 08 or 19
"""

import glob
import json
import os
import re
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import g4catalog        # noqa: E402
import g4compile        # noqa: E402
import g4interview      # noqa: E402
import g4study          # noqa: E402

# What a study file holds, by who says it. STATED is the author's: the keep
# rule covers it and a re-resolve may not add to it. DERIVED is the
# resolver's account of the rest, rebuilt from it. FIXED is the envelope.
STATED = ("title", "study", "goals", "have", "loads", "domains", "engines",
          "vary", "schedule", "outputs", "model")
DERIVED = ("couplings", "open")
FIXED = ("format", "version")

ADDRESS = re.compile(r" at 0x[0-9A-Fa-f]+")
COLUMNS = ("saved", "open", "resolve", "twice", "kept", "fixed", "reopen",
           "api", "fresh")
EDITS = ("+goal", "method", "+phen", "-goal")

# Goals a hold on what a file left unfed once swallowed (problems_stage5d_start
# section 4, F2): asked of these files beside the one picked by rule.
NAMED_GOALS = {"09_": ("temperature", "T1"), "05_": ("dpa", "Fuel"),
               "03_": ("neutron_flux", "Waste")}
# Stage 5c's second refusal: 08 with fatigue added, which adopts a stress
# method the kept heat model refuses.
NAMED_PHENOMENA = {"08_": ("fatigue", "Stack")}
# Asked first where nothing owns them: what a person adds to a study far more
# often than the catalogue's first name in the alphabet.
PREFERRED = ["temperature", "stress_vm", "fatigue_usage"]


# The self-test's way in: called on every study the app opens.
AFTER_OPEN = None


def plain(value):
    """JSON-safe, with object addresses taken out."""
    return json.loads(ADDRESS.sub("", json.dumps(value, sort_keys=True,
                                                   default=repr)))


def opened(path):
    """The study, opened the way the app's Open study does it."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None,
                          wait_window=lambda dialog: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    for name in ("_render", "_refresh_goals", "_refresh_review",
                 "_advance_after_choice"):
        setattr(flow, name, lambda *a, **k: None)
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=os.path.abspath(path)):
        flow._open_study()
    if AFTER_OPEN is not None:
        AFTER_OPEN(flow.study, flow.view())
    return flow


def compiled(study, spec):
    try:
        plan = g4compile.compile_study(study, spec)
    except Exception as error:          # the sweep runs to the end
        return {"error": f"{type(error).__name__}: {error}"}
    domains = sorted(
        (json.dumps([type(d).__name__, sorted(getattr(d, "where", []) or []),
                     plain(getattr(d, "params", {}))], sort_keys=True)
         for d in (plan.coupled.domains if plan.coupled is not None else [])))
    return {"wired": plan.wired(), "problems": list(plan.problems),
            "wiring": sorted((c.src, c.src_port, c.dst, c.dst_port, str(c.map))
                             for c in plan.model.connections),
            "domains": domains,
            "blocks": sorted(f"{name}:{type(block).__name__}"
                             for name, block in plan.model.blocks.items())}


def outcome(reference, got):
    """same, different (with what), or refused (with why)."""
    if "error" in got:
        return "refused", got["error"]
    if not got["wired"]:
        return "refused", (got["problems"] or ["not wired"])[0]
    said = []
    for key, name in (("domains", "domain"), ("blocks", "block"),
                      ("wiring", "connection")):
        before = set(map(str, reference.get(key, [])))
        after = set(map(str, got[key]))
        gone, new = sorted(before - after), sorted(after - before)
        if gone or new:
            said.append(f"{len(gone)} {name}(s) gone, {len(new)} new")
            said += [f"- {short(item)}" for item in gone[:2]]
            said += [f"+ {short(item)}" for item in new[:2]]
    return ("same", "") if not said else ("different", "; ".join(said))


def short(item):
    item = str(item)
    return item if len(item) <= 110 else item[:107] + "..."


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
    return [] if a == b else [f"{path}: {a!r} -> {b!r}"[:200]]


def verdict(diffs, limit=4):
    more = f" (+{len(diffs) - limit} more)" if len(diffs) > limit else ""
    return (("same", "") if not diffs
            else ("different", "; ".join(diffs[:limit]) + more))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def unknown_keys(document):
    return sorted(set(document) - set(STATED) - set(DERIVED) - set(FIXED))


def kept(original, saved):
    """The STATED KEPT clause: what differs between a file and its re-save."""
    said = []
    resolved_export = any(original.get(key) for key in DERIVED)
    for key in sorted(set(original) | set(saved)):
        diffs = differences(original.get(key), saved.get(key), f"/{key}")
        if key in DERIVED and not resolved_export:
            # Exported unresolved: the first resolve writes its account of the
            # study. Listed by class on the row, and not a difference.
            continue
        said += diffs
    return said


def derived_added(original, saved):
    return {key: len(saved.get(key) or []) - len(original.get(key) or [])
            for key in DERIVED
            if len(saved.get(key) or []) != len(original.get(key) or [])}


def stripped(path):
    """The file's questions without its physics: what an interview would hold
    before the first resolve."""
    study = g4study.Study.load(path)
    study.domains, study.engine_uses, study.couplings = [], [], []
    study.open = [o for o in study.open if o.answered()]
    return study


def measure(path, app_only=False):
    """One file's row. `app_only` leaves out the two columns that never open
    the file through the app, so the self-test breaks only the path it judges."""
    row = {}
    original = read(path)
    strangers = unknown_keys(original)
    study = g4study.Study.load(path)
    reference = compiled(study, study.spec())
    row["saved"] = ("same" if reference.get("wired") else "refused",
                    "" if reference.get("wired")
                    else (reference.get("problems") or [reference.get("error", "")])[0])

    flow = opened(path)
    row["open"] = outcome(reference, compiled(flow.study, flow.spec()))

    flow.study.resolve(flow.view())
    once = dict(flow.study.to_dict(), notes=list(flow.study.notes))
    row["resolve"] = outcome(reference, compiled(flow.study, flow.spec()))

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
    back = opened(first)
    row_reopen = outcome(reference, compiled(back.study, back.spec()))
    back.study.resolve(back.view())
    resolved_reopen = outcome(reference, compiled(back.study, back.spec()))
    back.study.save(second, back.spec())
    with open(first, "rb") as a, open(second, "rb") as b:
        identical = a.read() == b.read()
    row["fixed"] = (("same", "") if identical else
                    verdict(differences(saved, read(second))
                            or ["the bytes differ and the documents do not"]))
    row["reopen"] = (row_reopen if row_reopen[0] != "same" else resolved_reopen)

    if app_only:
        return row
    api = g4study.Study.load(path)
    spec = api.spec()
    api.resolve(g4catalog.SystemView(spec))
    row["api"] = outcome(reference, compiled(api, spec))

    bare = stripped(path)
    view = g4catalog.SystemView(bare.spec())
    bare.resolve(view)
    once = dict(bare.to_dict(), notes=list(bare.notes))
    bare.resolve(view)
    row["fresh"] = verdict(differences(
        once, dict(bare.to_dict(), notes=list(bare.notes))))

    if strangers:
        said = ("different", "top-level key(s) this sweep does not class as "
                "stated or derived: " + ", ".join(strangers))
        row.update({column: said for column in COLUMNS})
    return row


# ---------------------------------------------------------------------------
# The edit tier
# ---------------------------------------------------------------------------
def stated(study):
    """Every domain and engine use, by what decides it is the same one."""
    out = {}
    for index, domain in enumerate(study.domains):
        out[f"{domain.id}#{index}"] = (domain.label(), plain({
            "capability": domain.capability, "method": domain.method,
            "where": sorted(domain.where), "params": domain.params}))
    for use in study.engine_uses:
        out[use.id] = (use.label(), plain({
            "engine": use.engine, "usage": use.usage,
            "produces": sorted(use.produces), "params": use.params}))
    return out


def untouched(before, after, notes, but=()):
    """What the edit did not touch is as it was, and what went is named."""
    said = []
    now = {json.dumps(value[1], sort_keys=True) for value in after.values()}
    for key, (label, content) in before.items():
        if any(key.startswith(prefix) for prefix in but):
            continue
        if json.dumps(content, sort_keys=True) in now:
            continue
        same_key = after.get(key)
        if same_key is not None:
            said.append(f"{label} changed: "
                        + "; ".join(differences(content, same_key[1])[:2]))
        elif not any(label in note for note in notes):
            said.append(f"{label} went and no note names it")
    return said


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


def after_edit(flow, reference_note=""):
    errors = []
    with patch.object(g4interview.messagebox, "showerror",
                      lambda title, text, **k: errors.append(text)):
        flow._resolve()
    if errors:
        return None, f"the resolver raised: {short(errors[0])}"
    got = compiled(flow.study, flow.spec())
    if "error" in got:
        return got, "compile: refused - " + short(got["error"])
    if not got["wired"]:
        return got, "compile: refused - " + short((got["problems"] or ["not wired"])[0])
    return got, "compile: wired"


def edit_add_goal(path, name):
    flow = opened(path)
    picked = goal_to_add(flow, name)
    if picked is None:
        return "none", "no quantity here is both unowned and producible"
    quantity, where = picked
    before = stated(flow.study)
    goal = g4study.Goal(ask=f"{quantity} in {where}", quantity=quantity,
                        where=[where])
    with patch.object(g4interview, "GoalDialog",
                      lambda *a, **k: SimpleNamespace(result=goal)):
        flow._add_goal()
    _got, compile_said = after_edit(flow)
    said = untouched(before, stated(flow.study), flow.study.notes)
    owner = owner_of(flow.study, quantity, where, flow.view())
    asked = any(o.quantity == quantity and o.where in (where, g4study.GLOBAL)
                for o in flow.study.open)
    if not owner and not asked:
        said.insert(0, f"{quantity}@{where} has no owner and no question")
    what = f"{quantity}@{where} -> {owner or ('asked' if asked else 'nothing')}"
    return (("same" if not said else "different"),
            "; ".join([what] + said + [compile_said]))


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
        return "none", "no domain here has a second built method"
    index, domain = target
    before = stated(flow.study)
    flow.domain_tree = SimpleNamespace(selection=lambda: ["row"],
                                       index=lambda row: index)
    with patch.object(g4interview, "MethodDialog",
                      lambda *a, **k: SimpleNamespace(result=other.id, params={})):
        flow._change_method()
    _got, compile_said = after_edit(flow)
    said = untouched(before, stated(flow.study), flow.study.notes,
                     but=(f"{domain.id}#",))
    now = next((d for d in flow.study.domains
                if d.capability == domain.capability), None)
    if now is None or now.method != other.id:
        said.insert(0, f"{domain.capability} is not on {other.id} after the switch")
    what = f"{domain.capability} -> {other.id}"
    return (("same" if not said else "different"),
            "; ".join([what] + said + [compile_said]))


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
        return "none", "no built phenomenon applies here that the file lacks"
    cap, where = picked
    before = stated(flow.study)
    with patch.object(g4interview, "PhenomenonDialog",
                      lambda *a, **k: SimpleNamespace(result=(cap, [where]))):
        flow._add_phenomenon()
    _got, compile_said = after_edit(flow)
    said = untouched(before, stated(flow.study), flow.study.notes,
                     but=(f"domain:{cap.id}#",))
    now = flow.study.domain(cap.id)
    if now is None or where not in now.where:
        said.insert(0, f"{cap.id} is not in {where} after it was added")
    what = f"{cap.id}@{where}"
    return (("same" if not said else "different"),
            "; ".join([what] + said + [compile_said]))


def edit_remove_goal(path, name):
    flow = opened(path)
    if not flow.study.goals:
        return "none", "the file has no goal"
    goal = flow.study.goals[-1]
    before = stated(flow.study)
    flow._selected_goal = lambda: goal
    flow._remove_goal()
    _got, compile_said = after_edit(flow)
    said = untouched(before, stated(flow.study), flow.study.notes)
    if goal in flow.study.goals:
        said.insert(0, "the goal is still there")
    what = f"without {goal.quantity}@{','.join(goal.where) or 'anywhere'}"
    return (("same" if not said else "different"),
            "; ".join([what] + said + [compile_said]))


EDIT = {"+goal": edit_add_goal, "method": edit_method,
        "+phen": edit_add_phenomenon, "-goal": edit_remove_goal}


def measure_edits(path, name):
    row = {}
    for column in EDITS:
        try:
            row[column] = EDIT[column](path, os.path.basename(name))
        except Exception as error:      # the sweep runs to the end
            row[column] = ("error", f"{type(error).__name__}: {error}")
    return row


# ---------------------------------------------------------------------------
# The sweep can fail: four breakages, each of which it has to name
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


def _broken(kind, did):
    """`Study.resolve`, with one of stage 5d's defect classes put in after it.
    `did` collects a mark each time the breakage found something to break."""
    real = g4study.Study.resolve
    calls = [0]

    def resolve(self, view):
        result = real(self, view)
        calls[0] += 1
        if kind == "narrowed":
            if _narrow(self, view):
                did.append(kind)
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
        elif kind == "swallowed goal":
            goal = self.goals[-1] if self.goals else None
            if goal is not None and goal.ask.endswith(tuple(goal.where or ["\0"])):
                self.open = [o for o in self.open if o.quantity != goal.quantity]
                self.domains = [d for d in self.domains if d.pinned]
                did.append(kind)
        elif kind == "appended note":
            self.notes.append(f"resolved {calls[0]} time(s)")
            self.open.append(g4study.Open(
                question=f"asked again ({calls[0]})", quantity="temperature",
                where=g4study.GLOBAL, blocking=False, why="the self-test"))
            did.append(kind)
        return result
    return resolve


SELFTEST = (("narrowed on open", ("open",)),
            ("narrowed", ("resolve",)),
            ("dropped input", ("resolve", "kept")),
            ("swallowed goal", ("+goal",)),
            ("appended note", ("twice", "fixed")))


def selftest(files):
    """Each breakage turns a column that was `same` into one that is not, on
    a file the sweep names. A sweep that stays green under any of them cannot
    be trusted when it is green.

    A breakage is shown only on a file whose column was `same` and in which it
    found something to break. Where no such file exists the line says NOT
    SHOWN and why, and the self-test does not pass on it silently: while
    every study with a domain on several bodies is already `different` after a
    re-resolve, narrowing can be shown on the open column alone.
    """
    global AFTER_OPEN
    clean = {}

    def unbroken(path, name, column):
        key = (name, column in EDITS)
        if key not in clean:
            clean[key] = (measure_edits(path, name) if column in EDITS
                          else measure(path, app_only=True))
        return clean[key][column]

    failed = False
    for kind, columns in SELFTEST:
        for column in columns:
            caught, broke_something = None, False
            for path in files:
                name = os.path.relpath(path, ROOT).replace("\\", "/")
                if unbroken(path, name, column)[0] != "same":
                    continue            # it has to go from same to not same
                did = []
                if kind == "narrowed on open":
                    AFTER_OPEN = lambda study, view: (
                        _narrow(study, view) and did.append(kind))
                    resolver = g4study.Study.resolve
                else:
                    resolver = _broken(kind, did)
                with patch.object(g4study.Study, "resolve", resolver):
                    try:
                        broken = (measure_edits(path, name) if column in EDITS
                                  else measure(path, app_only=True))
                    except Exception as error:
                        broken = {column: ("error", str(error))}
                    finally:
                        AFTER_OPEN = None
                if not did:
                    continue            # nothing in this file to break
                broke_something = True
                if broken[column][0] != "same":
                    caught = (name, broken[column])
                    break
            if caught is None and broke_something:
                failed = True
                print(f"NOT CAUGHT  {kind:16s} {column:8s} a file that was `same` "
                      f"was broken and is still `same`")
            elif caught is None:
                print(f"NOT SHOWN   {kind:16s} {column:8s} no file that is `same` "
                      f"in this column has anything for it to break")
            else:
                print(f"caught      {kind:16s} {column:8s} {caught[0]}: "
                      f"{caught[1][0]} - {short(caught[1][1])}")
    print("\nSELF-TEST " + ("FAILED" if failed else "PASSED"))
    return 1 if failed else 0


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    rest = [a for a in argv if not a.startswith("--")]
    out = None
    if "--json" in flags:
        out = rest.pop(0)
    files = (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
             + sorted(glob.glob(os.path.join(ROOT, "examples", "engines", "*study*.json"))))
    if rest:
        files = [f for f in files if any(r in os.path.basename(f) for r in rest)]
    if "--selftest" in flags:
        return selftest(files)

    columns = COLUMNS + EDITS
    table, notes = {}, []
    print(f"{'file':38s}" + "".join(f"{c:10s}" for c in columns))
    for path in files:
        name = os.path.relpath(path, ROOT).replace("\\", "/")
        try:
            row = measure(path)
        except Exception as error:      # the sweep runs to the end
            row = {c: ("error", f"{type(error).__name__}: {error}") for c in COLUMNS}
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
    if out:
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(table, handle, indent=1)
    if "--enforce" in flags:
        bad = [(name, c, row[c]) for name, row in table.items() for c in columns
               if row[c][0] not in ("same", "none")]
        for name, column, (state, why) in bad:
            print(f"FAIL {name} / {column}: {state} - {short(why)}")
        print(f"\n{'HELD' if not bad else 'NOT HELD'}: {len(bad)} of "
              f"{sum(asked.values())} checks are not `same`")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
