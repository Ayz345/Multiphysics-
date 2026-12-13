"""
A serial tests/run_all.py and a parallel one (--jobs=N), group by group: the
same groups, the same verdict, and the same output once each run's times and
the random names of its temporary folders are taken out.

    python tests/compare_run_all.py <serial.log> <parallel.log>
    python tests/compare_run_all.py --selftest

Stage 7 (Gate's G1-C): the parallel run was adopted after one serial
run and one parallel run of the same code matched in all 65 groups, and every
group run alone showed no path two of them write. The serial run stays the
reference - re-run beside the parallel one at every milestone commit, so the
match is measured, not assumed. The hard line's first compare read "DIFFER 5":
the fault was this comparer's - gmsh prints each STEP file's random temporary
folder, and the parallel log's closing summary was read as part of its last
group - and on the same logs, fixed, it read 0.

The mask is a stated list and nothing else (MASKS, below), each item a run's
own clock or a name no two runs share. Its first form masked every number
with a unit of time after it, anywhere in a group's output, so a physics value
printed in s or ms (an onset, a run length read from a sentence) could move on
one side and still read alike; stage 10 narrowed it to the runner's and
unittest's clock lines, the temporary folders' names and the stand-in servers'
reports of a dropped connection. A line it leaves is compared: a group that
prints a wall time of its own differs, and is read by name.

Counts what it read against each log's own total.
"""

import re
import sys

HEAD = re.compile(r"^={72}\n(\w+) - .*?\n={72}\n", re.M)
# The runner's own line on a group's clock (run_all.py prints it whole).
CLOCK = re.compile(r"^started \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d, "
                   r"ended \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d \(\d+ s\)$", re.M)
# unittest's own line on a group's clock: its time only, the count of tests stays.
RAN = re.compile(r"^(Ran \d+ tests? in )\d+\.\d+s$", re.M)
# A temporary folder's random name (tempfile.mkdtemp), which no two runs share.
TEMP = re.compile(r"(\\Temp\\|/tmp/)([A-Za-z0-9]+_)?[a-z0-9_]{8}\b")
# A stand-in server's report of a request whose client dropped the connection:
# socketserver prints one for each, and how many drop differs from run to run.
# The whole report, and only one that ends in a reset or an aborted connection.
DROPPED = re.compile(r"^-{40}\nException occurred during processing of request from "
                     r"\('127\.0\.0\.1', \d+\)\nTraceback \(most recent call last\):\n"
                     r"(?:  [^\n]*\n)*?Connection(?:Reset|Aborted)Error: [^\n]*\n-{40}(?:\n|\Z)", re.M)
# What is masked, in this order, and nothing else: (what it is, the pattern, put in its place).
MASKS = (("the runner's started and ended line", CLOCK, "started <clock>"),
         ("unittest's time on its Ran line", RAN, r"\1<t>"),
         ("a temporary folder's name", TEMP, r"\1\2<tmp>"),
         ("a stand-in server's report of a dropped connection", DROPPED, ""))
# The runner's closing summary, after the last group.
FOOTER = re.compile(r"\n={72}\n(all \d+ checks passed|FAILED[^\n]*)(\n[^\n]*)*\s*$")


def plain(text):
    """The output with what MASKS names taken out, and nothing else."""
    for _what, pattern, put in MASKS:
        text = pattern.sub(put, text)
    return text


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
             "masked, and nothing else: " + "; ".join(what for what, _p, _put in MASKS),
             f"identical {len(same)}; identical but for the masked lines "
             f"{len(alike)}; DIFFER {len(differ)}"]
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


def _dropped(port, error):
    """A stand-in server's report, in socketserver's form."""
    return ("-" * 40 + f"\nException occurred during processing of request from ('127.0.0.1', {port})\n"
            "Traceback (most recent call last):\n"
            '  File "socketserver.py", line 697, in process_request_thread\n'
            "    self.finish_request(request, client_address)\n"
            f"{error}\n" + "-" * 40 + "\n")


def selftest():
    """What a difference is, and what is not one, read the way the runner
    writes its log."""
    failed = []
    temp_a = "Step File Name : C:\\Users\\x\\AppData\\Local\\Temp\\g4cad_cb5vz5g2\\a.step"
    temp_b = "Step File Name : C:\\Users\\x\\AppData\\Local\\Temp\\g4cad_ihpxx5k1\\a.step"
    base = [("one", "Ran 3 tests in 0.512s\n\nOK"), ("two", temp_a + "\nOK")]
    other = [("one", "Ran 3 tests in 2.004s\n\nOK"), ("two", temp_b + "\nOK")]
    footer = "=" * 72 + "\nall 2 checks passed\n"
    reset = "ConnectionResetError: [WinError 10054] reset"
    aborted = "ConnectionAbortedError: [WinError 10053] aborted"
    fifteen = "".join(_dropped(50000 + i, (reset, aborted)[i % 2]) for i in range(15))
    sixteen = "".join(_dropped(51000 + i, (aborted, reset)[i % 2]) for i in range(16))
    clock_a = "started 2026-12-13T10:00:00, ended 2026-12-13T10:00:05 (5 s)\n"
    clock_b = "started 2026-12-13T11:20:41, ended 2026-12-13T11:21:59 (78 s)\n"
    finalizer = ("Exception ignored in: <finalize object at 0x2466b139de0; dead>\n"
                 "Traceback (most recent call last):\n"
                 "RuntimeError: cannot join current thread\n")
    cases = (
        ("times and temporary folders only", _log(base), _log(other, footer), 0),
        ("a planted verdict", _log(base), _log([("one", "Ran 3 tests in 0.5s\n\nFAILED (failures=1)"),
                                                  ("two", temp_b + "\nOK")], footer), 1),
        ("a planted number", _log(base), _log([("one", "Ran 3 tests in 0.5s\n\nOK"),
                                                 ("two", temp_b + "\nOK 1.25e-3")], footer), 1),
        ("a group run in one only", _log(base), _log(other[:1], footer), 1),
        ("a temporary name that ends in what reads as a time", _log(base),
         _log([("one", "Ran 3 tests in 2.004s\n\nOK"),
               ("two", temp_a.replace("cb5vz5g2", "a7lip12s") + "\nOK")], footer), 0),
        ("the runner's started and ended line", _log([("one", clock_a + "OK")]),
         _log([("one", clock_b + "OK")], footer), 0),
        ("a physics time that moved, in s", _log([("one", "'two weeks' reads as 1.2096e+06 s\nOK")]),
         _log([("one", "'two weeks' reads as 1.3e+06 s\nOK")], footer), 1),
        ("a physics time that moved, in ms", _log([("one", "onset at 12 ms\nOK")]),
         _log([("one", "onset at 13 ms\nOK")], footer), 1),
        ("a wall time a group prints itself", _log([("one", "20 s simulated: 2.36 s wall\nOK")]),
         _log([("one", "20 s simulated: 2.91 s wall\nOK")], footer), 1),
        ("a test count on unittest's Ran line", _log([("one", "Ran 3 tests in 0.5s\n\nOK")]),
         _log([("one", "Ran 4 tests in 0.5s\n\nOK")], footer), 1),
        ("stand-in servers' dropped connections, 15 against 16",
         _log([("one", "OK all asked\n" + fifteen)]),
         _log([("one", "OK all asked\n" + sixteen)], footer), 0),
        ("a stand-in server's report that ends in another error", _log([("one", "OK all asked\n")]),
         _log([("one", "OK all asked\n" + _dropped(52000, "ValueError: not a request"))], footer), 1),
        ("another traceback (a finalizer's)", _log([("one", "........\nOK")]),
         _log([("one", "........" + finalizer + "\nOK")], footer), 1))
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
