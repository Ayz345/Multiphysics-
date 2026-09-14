"""
Every shipped study's numbers, taken from one tree and compared with another's.

    python tests/study_snapshot.py take <tree> <out.json> [study.json ...]
    python tests/study_snapshot.py compare <before.json> <after.json>

Several roadmap stages end with "all 27 shipped studies produce the same numbers
they do today", and this is how that is measured rather than asserted. `take`
opens each study file from `<tree>` the way the app does, compiles and runs it,
and records every final signal value, the last snapshot of every recorded field,
the sample count and the accepted and rejected step counts. `compare` reports
which studies are identical in all of those, exactly - not to a tolerance - and
names every number that moved, every signal or field that disappeared and every
one that is new.

The baseline has to come from the code before the change, not from memory of
it. Export the last commit into a folder of its own and take it there:

    git archive HEAD -o base.tar
    mkdir base && tar -xf base.tar -C base
    python tests/study_snapshot.py take base before.json
    python tests/study_snapshot.py take . after.json
    python tests/study_snapshot.py compare before.json after.json

A tree is imported in a process of its own, so the two cannot mix. All 27 take
about six minutes. Wall time is recorded but never compared: it moves with how
hot the machine is.
"""

import glob
import json
import math
import os
import subprocess
import sys
import time


def take(root, out_path, only=()):
    """Run every study in `root` and write what each produced to `out_path`."""
    root = os.path.abspath(root)
    sys.path.insert(0, root)
    os.chdir(root)
    import g4blocks           # noqa: F401  (registers the block types)
    import g4compile
    import g4study
    record = {}
    for path in sorted(glob.glob(os.path.join(root, "studies", "*.json"))):
        name = os.path.basename(path)
        if only and name not in only:
            continue
        started = time.time()
        try:
            study = g4study.Study.load(path)
            result = g4compile.compile_study(study, study.spec()).run()
            finals = {}
            for signal, series in result.data.items():
                if series:
                    value = series[-1]
                    finals[signal] = (value if isinstance(value, float)
                                      and math.isfinite(value) else repr(value))
            fields = {signal: snapshots[-1][1].values
                      for signal, snapshots in result.fields.items() if snapshots}
            record[name] = {"finals": finals, "fields": fields,
                            "samples": len(result.t), "steps": result.steps,
                            "rejected": result.rejected,
                            "wall": time.time() - started}
            said = (f"{len(finals)} signals, {len(fields)} fields, "
                    f"{record[name]['wall']:.1f} s")
        except Exception as error:
            record[name] = {"error": f"{type(error).__name__}: {error}"}
            said = record[name]["error"]
        print(f"{name:<30} {said}", flush=True)
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=1)
    return record


def compare(before, after):
    """Lines saying how `after` differs from `before`; identical count first."""
    identical, lines = 0, []
    for study in sorted(before):
        b, a = before[study], after.get(study)
        if a is None:
            lines.append(f"MISSING  {study}: not in the second snapshot")
            continue
        if "error" in b or "error" in a:
            if b.get("error") != a.get("error"):
                lines.append(f"CHANGED  {study}: error {b.get('error')!r} -> "
                             f"{a.get('error')!r}")
            else:
                identical += 1
            continue
        moved = []
        for signal, value in b["finals"].items():
            if signal not in a["finals"]:
                lines.append(f"LOST     {study}: signal {signal}")
            elif a["finals"][signal] != value:
                moved.append(f"{signal} {value!r} -> {a['finals'][signal]!r}")
        for signal, values in b["fields"].items():
            if signal not in a["fields"]:
                lines.append(f"LOST     {study}: field {signal}")
            elif a["fields"][signal] != values:
                moved.append(f"field {signal} differs")
        for key in ("samples", "steps", "rejected"):
            if b[key] != a[key]:
                moved.append(f"{key} {b[key]} -> {a[key]}")
        for signal in sorted(set(a["finals"]) - set(b["finals"])):
            lines.append(f"NEW      {study}: signal {signal}")
        for signal in sorted(set(a["fields"]) - set(b["fields"])):
            lines.append(f"NEW      {study}: field {signal}")
        if moved:
            lines.append(f"CHANGED  {study}: " + "; ".join(moved[:4])
                         + (f"; and {len(moved) - 4} more" if len(moved) > 4 else ""))
        else:
            identical += 1
    for study in sorted(set(after) - set(before)):
        lines.append(f"NEW      {study}: not in the first snapshot")
    head = (f"{identical} of {len(before)} studies identical in every final "
            f"number, recorded field, sample count and step count")
    return [head] + lines


def main(argv):
    if len(argv) >= 3 and argv[0] == "take":
        # A fresh interpreter per tree, so a module imported from one tree can
        # never answer for the other.
        if os.environ.get("STUDY_SNAPSHOT_CHILD") != "1":
            env = dict(os.environ, STUDY_SNAPSHOT_CHILD="1",
                       PYTHONIOENCODING="utf-8")
            env.pop("PYTHONPATH", None)
            return subprocess.call([sys.executable, os.path.abspath(__file__)]
                                   + [argv[0], os.path.abspath(argv[1]),
                                      os.path.abspath(argv[2])] + argv[3:],
                                   env=env)
        take(argv[1], argv[2], set(argv[3:]))
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        with open(argv[1], encoding="utf-8") as handle:
            before = json.load(handle)
        with open(argv[2], encoding="utf-8") as handle:
            after = json.load(handle)
        lines = compare(before, after)
        print("\n".join(lines))
        return 0 if len(lines) == 1 else 1
    print(__doc__.strip().split("\n\n")[1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
