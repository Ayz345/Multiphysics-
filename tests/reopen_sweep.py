"""
What the app gives back of every shipped study and engine example.

Stage 5c found the app re-deriving what a file had stated - 14 of the 16
engine examples reopened as a different study - and, at its end, three shipped
studies that compile as saved and are refused after one re-resolve. Stage 5d
states the rule underneath: resolving a study that is already resolved changes
nothing. This probe is its starting measurement. It needs no solver, runs to
the end whatever it finds, and exits 0: it measures, it does not judge.

For every `studies/*.json` and `examples/engines/*study*.json`, against the
file compiled as saved (Study.load, then compile - what the snapshot runs):

  open       the app's Open study, then compile
  resolve    open, one re-resolve - what any later choice on the review page
             does - then compile
  twice      open, resolve, resolve: is the study the same as after one?
  save       open, resolve, save: is the file the file that was opened?

A compile is `same` when it is wired and what it would run is the saved
file's: the same domains in the coupled model, each on the same bodies with
the same parameters; the same engines and blocks; and the same connections. It
is `different` when any of that differs, with what differs, and `refused` with
the first reason. Most shipped studies have no connections at all - their
physics is all inside the coupled model - so connections alone would call a
study that now runs other physics the same. "Wired" is asked, not "ready", so
a machine without the solvers measures the same thing as one with them.

    python tests/reopen_sweep.py              the table
    python tests/reopen_sweep.py --json out   and every detail, as JSON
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

import g4compile        # noqa: E402
import g4interview      # noqa: E402
import g4study          # noqa: E402

# Recorded by opening, and nothing else: the pin that keeps a file's choices,
# and which domain brought an engine in. Reported apart from content.
BOOKKEEPING = ("pinned", "adopted_by")
ADDRESS = re.compile(r" at 0x[0-9A-Fa-f]+")


def plain(value):
    """JSON-safe, with object addresses taken out."""
    return json.loads(ADDRESS.sub("", json.dumps(value, sort_keys=True,
                                                   default=repr)))


def opened(path):
    """The study, opened the way the app's Open study does it."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    flow._render = lambda: None
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=os.path.abspath(path)):
        flow._open_study()
    return flow


def compiled(study, spec):
    try:
        plan = g4compile.compile_study(study, spec)
    except Exception as error:          # the probe runs to the end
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


def split(diffs):
    kept = [d for d in diffs
            if not any(d.split(":")[0].endswith("/" + k) for k in BOOKKEEPING)]
    return kept, len(diffs) - len(kept)


def measure(path):
    row = {}
    study = g4study.Study.load(path)
    reference = compiled(study, study.spec())
    row["saved"] = ("same" if reference.get("wired") else "refused",
                    "" if reference.get("wired")
                    else (reference.get("problems") or [reference.get("error", "")])[0])

    flow = opened(path)
    row["open"] = outcome(reference, compiled(flow.study, flow.spec()))

    flow.study.resolve(flow.view())
    once = flow.study.to_dict()
    row["resolve"] = outcome(reference, compiled(flow.study, flow.spec()))

    flow.study.resolve(flow.view())
    content, marks = split(differences(once, flow.study.to_dict()))
    row["twice"] = (("same" if not content else "different"),
                    "; ".join(content[:4]) + (f" (+{marks} pin marks)" if marks else ""))

    out = os.path.join(tempfile.mkdtemp(), os.path.basename(path))
    fresh = opened(path)
    fresh.study.resolve(fresh.view())
    fresh.study.save(out, fresh.spec())
    with open(path, encoding="utf-8") as handle:
        original = json.load(handle)
    with open(out, encoding="utf-8") as handle:
        saved = json.load(handle)
    content, marks = split(differences(original, saved))
    row["save"] = (("same" if not content else "different"),
                   "; ".join(content[:4]) + (f" (+{marks} pin marks)" if marks else ""))
    return row


def main(argv):
    files = (sorted(glob.glob(os.path.join(ROOT, "studies", "*.json")))
             + sorted(glob.glob(os.path.join(ROOT, "examples", "engines", "*study*.json"))))
    columns = ("saved", "open", "resolve", "twice", "save")
    table, notes = {}, []
    print(f"{'file':44s}" + "".join(f"{c:11s}" for c in columns))
    for path in files:
        name = os.path.relpath(path, ROOT).replace("\\", "/")
        try:
            row = measure(path)
        except Exception as error:      # the probe runs to the end
            row = {c: ("error", f"{type(error).__name__}: {error}") for c in columns}
        table[name] = row
        print(f"{name:44s}" + "".join(f"{row[c][0]:11s}" for c in columns))
        notes += [f"  {name} / {c}: {row[c][1]}" for c in columns if row[c][1]]
    print()
    counts = {c: sum(1 for r in table.values() if r[c][0] == "same") for c in columns}
    print("same, of " + str(len(table)) + ": "
          + ", ".join(f"{c} {counts[c]}" for c in columns))
    if notes:
        print("\nwhat differs, and why refused:")
        print("\n".join(notes))
    if len(argv) >= 2 and argv[0] == "--json":
        with open(argv[1], "w", encoding="utf-8") as handle:
            json.dump(table, handle, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
