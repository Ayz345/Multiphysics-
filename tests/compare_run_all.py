"""
A serial tests/run_all.py and a parallel one (--jobs=N), group by group: the
same groups, the same verdict, and the same output once each run's times and
the random names of its temporary folders are taken out.

    python tests/compare_run_all.py <serial.log> <parallel.log>
    python tests/compare_run_all.py --selftest

Roadmap stage 7 (Gate's G1-C): the parallel run was adopted after one serial
run and one parallel run of the same code matched in all 65 groups, and every
group run alone showed no path two of them write. The serial run stays the
reference - re-run beside the parallel one at every milestone commit, so the
match is measured, not assumed. The hard line's first compare read "DIFFER 5":
the fault was this comparer's - gmsh prints each STEP file's random temporary
folder, and the parallel log's closing summary was read as part of its last
group - and on the same logs, fixed, it read 0.

Counts what it read against each log's own total.
"""

import re
import sys

HEAD = re.compile(r"^={72}\n(\w+) - .*?\n={72}\n", re.M)
# A time: digits, a unit of time after them ("0.61s", "12 s", "3.2 ms", "1.5e-3 s").
TIME = re.compile(r"\d+(?:\.\d+)?(?:e-?\d+)?\s?(?:ms|s|sec|seconds|min)\b")
# A temporary folder's random name (tempfile.mkdtemp), which no two runs share.
TEMP = re.compile(r"(\\Temp\\|/tmp/)([A-Za-z0-9]+_)?[a-z0-9_]{8}\b")
# The runner's closing summary, after the last group.
FOOTER = re.compile(r"\n={72}\n(all \d+ checks passed|FAILED[^\n]*)(\n[^\n]*)*\s*$")


def plain(text):
    """The output with its times and temporary folders' names taken out -
    the names first: a random name can end in what reads as a time
    (`a7lip12s`), and taken as one it is no longer a name to take out
    (stage 7, milestone 2's hard line: two groups read "DIFFER" so)."""
    return TIME.sub("<t>", TEMP.sub(r"\1\2<tmp>", text))


def groups(text):
    """({group: its output}, the runner's own count of passed, [failed])."""
    footer = FOOTER.search(text)
    summary = footer.group(0) if footer else ""
    if footer:
        text = text[:footer.start()] + "\n"
    marks = list(HEAD.finditer(text))
    out = {}
    for mark, after in zip(marks, marks[1:] + [None]):
        out[mark.group(1)] = text[mark.end(): after.start() if after else len(text)]
    total = re.search(r"all (\d+) checks passed", summary)
    failed = re.findall(r"^FAILED\s+(\w+)", summary, re.M)
    return out, (int(total.group(1)) if total else None), failed


def compare(serial_text, parallel_text):
    """(lines to print, the groups that differ)."""
    serial, s_total, s_failed = groups(serial_text)
    parallel, p_total, p_failed = groups(parallel_text)
    same = [g for g in serial if g in parallel and serial[g] == parallel[g]]
    alike = [g for g in serial if g in parallel and g not in same
             and plain(serial[g]) == plain(parallel[g])]
    differ = [g for g in serial if g in parallel and g not in same and g not in alike]
    differ += sorted(set(serial) ^ set(parallel))
    if s_failed != p_failed:
        differ.append("the runners' verdicts")
    lines = [f"groups read: serial {len(serial)} (its total {s_total}, failed "
             f"{s_failed}), parallel {len(parallel)} (its total {p_total}, "
             f"failed {p_failed})",
             f"identical {len(same)}; identical but for times and temporary "
             f"folders {len(alike)}; DIFFER {len(differ)}"]
    for group in differ:
        if group not in serial or group not in parallel:
            lines.append(f"DIFFER {group}: in one run only")
            continue
        if group == "the runners' verdicts":
            lines.append(f"DIFFER {group}: failed {s_failed} against {p_failed}")
            continue
        a, b = plain(serial[group]).splitlines(), plain(parallel[group]).splitlines()
        lines.append(f"DIFFER {group}:")
        shown = 0
        for i in range(max(len(a), len(b))):
            x = a[i] if i < len(a) else "<none>"
            y = b[i] if i < len(b) else "<none>"
            if x != y:
                lines.append(f"   serial:   {x[:200]}\n   parallel: {y[:200]}")
                shown += 1
                if shown >= 4:
                    break
    return lines, differ


def _log(groups_out, footer=""):
    text = ""
    for name, body in groups_out:
        text += "=" * 72 + f"\n{name} - a group\n" + "=" * 72 + "\n" + body + "\n\n"
    return text + footer


def selftest():
    """What a difference is, and what is not one, read the way the runner
    writes its log."""
    failed = []
    temp_a = "Step File Name : C:\\Users\\x\\AppData\\Local\\Temp\\g4cad_cb5vz5g2\\a.step"
    temp_b = "Step File Name : C:\\Users\\x\\AppData\\Local\\Temp\\g4cad_ihpxx5k1\\a.step"
    base = [("one", "Ran 3 tests in 0.512s\n\nOK"), ("two", temp_a + "\nOK")]
    other = [("one", "Ran 3 tests in 2.004s\n\nOK"), ("two", temp_b + "\nOK")]
    footer = "=" * 72 + "\nall 2 checks passed\n"
    cases = (
        ("times and temporary folders only", _log(base), _log(other, footer), 0),
        ("a planted verdict", _log(base), _log([("one", "Ran 3 tests in 0.5s\n\nFAILED (failures=1)"),
                                                  ("two", temp_b + "\nOK")], footer), 1),
        ("a planted number", _log(base), _log([("one", "Ran 3 tests in 0.5s\n\nOK"),
                                                 ("two", temp_b + "\nOK 1.25e-3")], footer), 1),
        ("a group run in one only", _log(base), _log(other[:1], footer), 1),
        ("a temporary name that ends in what reads as a time", _log(base),
         _log([("one", "Ran 3 tests in 2.004s\n\nOK"),
               ("two", temp_a.replace("cb5vz5g2", "a7lip12s") + "\nOK")], footer), 0))
    for label, serial, parallel, wanted in cases:
        _lines, differ = compare(serial, parallel)
        ok = len(differ) == wanted
        print(f"{'right ' if ok else 'WRONG '} {label}: {len(differ)} differ, {wanted} wanted")
        if not ok:
            failed.append(label)
    print("\nSELF-TEST " + ("FAILED: " + repr(failed) if failed else "PASSED"))
    return 1 if failed else 0


def main(argv):
    if argv[:1] == ["--selftest"]:
        return selftest()
    if len(argv) != 2:
        print(__doc__.strip().split("\n\n")[1])
        return 2
    texts = [open(path, encoding="utf-8", errors="replace").read() for path in argv]
    lines, differ = compare(*texts)
    print("\n".join(lines))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
