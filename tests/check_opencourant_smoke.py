"""Stage 10, piece 1: the pinned OpenCourant build runs the solver's own smoke test, judged by the solver's own QA rule.

    OPENCOURANT_PATH=<the unpacked release's OpenCourant folder> OPENCOURANT_QA=<a folder holding data/> \
        python tests/check_opencourant_smoke.py
    python tests/check_opencourant_smoke.py --self-test       the QA rule alone, no solver

What is pinned (S10B_PLAN_5, Gate's R-777 to R-781 and R-789):
  - the release: OpenCourant latest-20261011, built from commit cb760c206e346eff12161a2268b134ef9d48a4ef; its
    Windows zip's sha256 is ZIP_SHA256 below, and every file under OPENCOURANT_PATH must equal its member in that zip
    (the zip is looked for at OPENCOURANT_ZIP, else two folders above OPENCOURANT_PATH, where the release unpacks);
  - the deck: qa-tests/miniqa/SMOKE_TEST at that commit (TWISBEAM, "Model with Batoz shell elements"). No file of the
    solver's repository is held in this tree: only each QA file's sha256 (QA_FILES) and the reference numbers of its
    ref.extract (REFERENCE), each with its line. The files are read from the build's own qa-tests folder if the zip
    carried one (this release's does not), else from OPENCOURANT_QA;
  - the rule: or_qa_script's within_tolerance (qa-tests/scripts/or_qa_script l.5030-5300 at that commit) with the
    double-precision values of or_QA.constants (TOLERANCES), coded in the script's own branch order (`within`). The
    energy branch's scale factor is held at 0.02 as or_QA.constants l.69 states it; the script's per-test reset at
    l.5525 reads it from a bare word, which for this deck changes nothing (every reference energy is at or above
    0.02 Emax), and is not copied here.

The extract is made from the engine's listing as or_radioss.pl's extract_engine does (l.1430-1595 at that commit):
the last cycle line with 11 fields whose 6th holds "%" (13 with "TOTAL MASS  MASS ADDED" dropped), each field printed
in the extract's own format before it is compared, because the QA compares the extract's text.

What it prints: red 1 alone may carry run_engines' not-here words (its NOT_HERE, imported, not copied), so a machine
without the build reports a SKIP in the engines tier and exits 1 when run by hand. Every other message is a fixed
sentence with numbers, passed through `say`, which refuses a not-here word; nothing the solver writes is printed
(its output stays in solver.log in the run folder, and its banner lines in banner.txt there). Any exception inside the
check prints one line, "FAIL 0:" and the exception's type name, and exits 1.
"""
import glob
import hashlib
import math
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (str(ROOT), str(HERE)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import run_engines  # noqa: E402

NOT_HERE = tuple(run_engines.NOT_HERE)

RELEASE = "latest-20261011"
COMMIT = "cb760c206e346eff12161a2268b134ef9d48a4ef"
ZIP_NAME = "OpenCourant_win64.zip"
ZIP_SHA256 = "6d0ea8b43b68aa12f0a2787b339384a554978cbb65a5d3dbaf1e40598f02e7e6"
ZIP_TOP = "OpenCourant/"
STARTER = "exec/starter_win64.exe"       # double precision (INSTALL.md l.115 at the commit); no "_sp" binary is used
ENGINE = "exec/engine_win64.exe"         # INSTALL.md l.116
LIBRARY_PATHS = ("extlib/hm_reader/win64", "extlib/h3d/lib/win64", "extlib/intelOneAPI_runtime/win64")
SECONDS = 540.0                          # the starter and the engine together; Gate's R-795: under run_engines' limit,
#                                          max(600, minutes x 180) s (its l.365), 600 s for this row's 1 minute

QA_DATA = "qa-tests/miniqa/SMOKE_TEST/data"
QA_FILES = (                             # (name, bytes, sha256) at the commit
    ("TWISBEAM_0000.rad", 10237, "744aedcce64eb815a24b104640911c551cd61d95effc718c37b4736ac95e1c2a"),
    ("TWISBEAM_0001.rad", 516, "38b5e84fa8127dac953ec94cd10ccda3c3615f85bae619d0abdc77b58f838f3d"),
    ("TWISBEAMD0B", 24998, "989a8c0e30b50fab199b83320a4ec8b601e29e75dc79f289b79bc064f3d15462"),
    ("ref.extract", 361, "4ebddccc58ba6efdb0cfcb0d24761c3745420aea2656721d316c27fc6f0c2b5a"),
)
DECK = ("TWISBEAM_0000.rad", "TWISBEAM_0001.rad", "TWISBEAMD0B")

# ref.extract at the commit, line by line (l.1 "Start 0" and l.13 "Stop 0" are constant markers).
LABELS = ("CYCLE", "TIME", "TSTEP", "ELEMENT", "ELTID", "ERROR",
          "IENERGY", "KENERGYT", "KENERGYR", "EXTWORK", "MASERR")
REFERENCE = {
    "CYCLE": "16750",          # l.2
    "TIME": "1.9960e-02",      # l.3
    "TSTEP": "1.1910e-06",     # l.4
    "ELEMENT": "0",            # l.5
    "ELTID": "65",             # l.6
    "ERROR": "-0.0",           # l.7
    "IENERGY": "4.3760e-03",   # l.8
    "KENERGYT": "1.2400e-03",  # l.9
    "KENERGYR": "1.1970e-04",  # l.10
    "EXTWORK": "5.7370e-03",   # l.11
    "MASERR": "0.000",         # l.12
}
EMAX = 5.7370e-03              # the second column of l.8-11: the largest of the four energies
ENERGIES = ("IENERGY", "KENERGYT", "KENERGYR", "EXTWORK")

# or_QA.constants at the commit, double precision.
DIFF_TOLERANCE = 0.00066                 # l.97
RELATIVE_INT_TOLERANCE = 0.0001          # l.98
ZERO_TOLERANCE = 5.0e-8                  # l.99
INT_TOLERANCE = {"ELTID": 5000000000}    # l.100 ("global ELTID Int_Tolerance"); 0 for every other line (l.7722)
SCALE_FACTOR_EMAX = 0.02                 # l.69
SCALE_FACTOR_DELTA_VS_EMAX = 0.03        # l.71
BIGGEST_INT = 1000000                    # or_qa_script l.411

RED = {
    2: "FAIL 2: file {k} of {n} is missing or does not match its sha256",
    3: "FAIL 3: the starter exited {code}, or wrote no restart file",
    4: "FAIL 4: the engine exited {code}, or wrote no animation or time-history file",
    5: "FAIL 5: extract line {label} outside the QA rule: run {run}, reference {reference}, allowed {allowed}",
    50: "FAIL 5: the engine listing holds no final cycle line",
}


class Red(Exception):
    """A red with its fixed message already formatted."""


def say(message):
    """Print a message that must not read as 'not here' to run_engines (Gate's R-778)."""
    if any(word in message for word in NOT_HERE):
        raise ValueError("a message would carry a not-here word")
    print(message, flush=True)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# -- the QA rule ----------------------------------------------------------------------------------------------------
def within(label, old_text, new_text, reference=None):
    """(passes, allowed, branch) for one extract line, as or_qa_script's within_tolerance decides it.

    `reference` is the line's reference value for the energy test of l.5079; it is the line's own reference unless a
    self-test supplies another."""
    has_float = re.search(r"[eEdD.]", old_text + new_text) is not None
    old, new = float(old_text), float(new_text)
    diff = abs(old - new)                                    # l.5050
    old, new = abs(old), abs(new)                            # l.5052-5053
    if label in ENERGIES:                                    # l.5070
        ref = float(REFERENCE[label] if reference is None else reference)
        if SCALE_FACTOR_EMAX and ref < EMAX * SCALE_FACTOR_EMAX:          # l.5079
            if SCALE_FACTOR_DELTA_VS_EMAX:                                 # l.5082
                if diff < EMAX * SCALE_FACTOR_DELTA_VS_EMAX:               # l.5086
                    return True, EMAX * SCALE_FACTOR_DELTA_VS_EMAX, "Delta/Emax<"
            else:                                                          # l.5097-5103
                old = max(old, EMAX)
    if not has_float and old < BIGGEST_INT and new < BIGGEST_INT and old == int(old) and new == int(new):
        absolute = INT_TOLERANCE.get(label, 0)               # l.5164-5209
        relative = RELATIVE_INT_TOLERANCE * max(new, old)
        allowed = max(absolute, relative)
        if diff == 0 or diff <= absolute:
            return True, allowed, "integer"
        if RELATIVE_INT_TOLERANCE <= 0 and absolute <= 0:
            return False, 0.0, "integer"
        return diff <= relative, allowed, "integer"
    if old <= ZERO_TOLERANCE:                                # l.5231-5249
        return new <= 2 * ZERO_TOLERANCE, 2 * ZERO_TOLERANCE, "zero"
    if ZERO_TOLERANCE / old <= DIFF_TOLERANCE:               # l.5262-5277
        return diff / old <= DIFF_TOLERANCE, DIFF_TOLERANCE * old, "relative"
    return diff <= ZERO_TOLERANCE, ZERO_TOLERANCE, "absolute"  # l.5281-5300


def extract(listing_text):
    """{label: text} from the engine listing, in the extract's own formats (or_radioss.pl l.1430-1595)."""
    remove_fields, last = False, None
    for line in listing_text.splitlines():
        if not line.strip():
            continue
        if not remove_fields and re.match(r"^\s+CYCLE\s+TIME\s+.*TOTAL MASS\s+MASS ADDED", line):
            remove_fields = True
            continue
        fields = line.split()
        if len(fields) > 5 and "%" in fields[5] and (len(fields) == (13 if remove_fields else 11)):
            last = fields[:11]
    if last is None:
        return None
    out = {}
    for label, field in zip(LABELS, last):
        if label in ("CYCLE", "ELTID"):
            out[label] = "%10d" % int(field)
        elif label in ("TIME", "TSTEP") or label in ENERGIES:
            out[label] = "%11.4e" % float(field)
        elif label == "ELEMENT":
            out[label] = "0"
        elif label == "ERROR":
            out[label] = "%5.1f" % float(field.replace("%", ""))
        else:
            out[label] = field
    return {label: text.strip() for label, text in out.items()}


# -- the self-test --------------------------------------------------------------------------------------------------
def self_test():
    """Each branch passes at 0.99 of its bound and fails at 1.01 (Gate's R-789 B); 1 when any case is wrong."""
    cases = []
    for label in ("TIME",) + ENERGIES:                       # relative, against the line's own reference
        ref = float(REFERENCE[label])
        cases.append((label, REFERENCE[label], ref + 0.99 * DIFF_TOLERANCE * ref, True, "relative", None))
        cases.append((label, REFERENCE[label], ref + 1.01 * DIFF_TOLERANCE * ref, False, "relative", None))
    ref = float(REFERENCE["TSTEP"])                          # absolute: Zero_Tolerance / ref above Diff_Tolerance
    cases.append(("TSTEP", REFERENCE["TSTEP"], ref + 0.99 * ZERO_TOLERANCE, True, "absolute", None))
    cases.append(("TSTEP", REFERENCE["TSTEP"], ref + 1.01 * ZERO_TOLERANCE, False, "absolute", None))
    for label in ("ERROR", "MASERR"):                        # zero
        cases.append((label, REFERENCE[label], 0.99 * 2 * ZERO_TOLERANCE, True, "zero", None))
        cases.append((label, REFERENCE[label], 1.01 * 2 * ZERO_TOLERANCE, False, "zero", None))
    bound = RELATIVE_INT_TOLERANCE * int(REFERENCE["CYCLE"])  # integer: the nearest whole cycles inside and outside
    cases.append(("CYCLE", REFERENCE["CYCLE"], int(REFERENCE["CYCLE"]) + math.floor(0.99 * bound), True, "integer", None))
    cases.append(("CYCLE", REFERENCE["CYCLE"], int(REFERENCE["CYCLE"]) + math.ceil(1.01 * bound), False, "integer", None))
    cases.append(("ELTID", REFERENCE["ELTID"], BIGGEST_INT - 1, True, "integer", None))   # ELTID's tolerance: any id
    small = 1.0e-4                                           # an energy below 0.02 Emax: the Delta/Emax branch, and
    #                                                          past its bound the relative test (5e-8 / 1e-4 <= 6.6e-4)
    cases.append(("KENERGYR", "%.4e" % small, small + 0.99 * SCALE_FACTOR_DELTA_VS_EMAX * EMAX, True, "Delta/Emax<",
                  small))
    cases.append(("KENERGYR", "%.4e" % small, small + 1.01 * SCALE_FACTOR_DELTA_VS_EMAX * EMAX, False, "relative",
                  small))
    wrong = 0
    for label, old, new, expected, branch, reference in cases:
        new_text = str(new) if isinstance(new, int) else repr(float(new))
        passed, _, taken = within(label, old, new_text, reference)
        if passed != expected or taken != branch:
            wrong += 1
            say(f"FAIL self-test: {label} {old} against {new_text}: passed {passed}, branch {taken}; "
                f"expected {expected}, {branch}")
    for key, template in RED.items():                        # no fixed message may read as not here
        if any(word in template for word in NOT_HERE):
            wrong += 1
            say(f"FAIL self-test: red {key}'s message holds a not-here word")
    try:
        say("a line holding " + NOT_HERE[0])
        wrong += 1
        print("FAIL self-test: the guard let a not-here word through", flush=True)
    except ValueError:
        pass
    if wrong:
        return 1
    say(f"PASS: self-test, {len(cases)} cases over the QA rule's branches (relative, absolute, zero, integer, "
        f"Delta/Emax), each passing at 0.99 of its bound and failing at 1.01; the guard holds")
    return 0


# -- the run --------------------------------------------------------------------------------------------------------
def check_build(build):
    """Red 2: the zip is the release's, and every file under the build is its member."""
    zip_path = os.environ.get("OPENCOURANT_ZIP") or os.path.join(build, os.pardir, os.pardir, ZIP_NAME)
    if not os.path.isfile(zip_path) or sha256(zip_path) != ZIP_SHA256:
        raise Red(RED[2].format(k=1, n=1))
    with zipfile.ZipFile(zip_path) as archive:
        members = [i for i in archive.infolist() if not i.is_dir() and i.filename.startswith(ZIP_TOP)]
        wanted = {}
        for info in members:
            digest = hashlib.sha256()
            with archive.open(info) as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(chunk)
            wanted[info.filename[len(ZIP_TOP):]] = digest.hexdigest()
    names = sorted(wanted)
    for k, name in enumerate(names, start=1):
        path = os.path.join(build, *name.split("/"))
        if not os.path.isfile(path) or sha256(path) != wanted[name]:
            raise Red(RED[2].format(k=k, n=len(names)))
    present = {os.path.relpath(p, build).replace("\\", "/")
               for p in glob.glob(os.path.join(build, "**", "*"), recursive=True) if os.path.isfile(p)}
    if present - set(wanted):
        raise Red(RED[2].format(k=len(names) + 1, n=len(names)))
    return len(names)


def qa_folder(build):
    inside = os.path.join(build, *QA_DATA.split("/"))
    if os.path.isdir(inside):
        return inside
    outside = os.environ.get("OPENCOURANT_QA")
    return os.path.join(outside, "data") if outside else ""


def check_qa(folder):
    for k, (name, size, digest) in enumerate(QA_FILES, start=1):
        path = os.path.join(folder, name) if folder else ""
        if not path or not os.path.isfile(path) or os.path.getsize(path) != size or sha256(path) != digest:
            raise Red(RED[2].format(k=k, n=len(QA_FILES)))


def exit_code(error):
    found = re.search(r" exited (-?\d+):", str(error))
    return int(found.group(1)) if found else -1


def run(build):
    import g4native
    files = check_build(build)
    source = qa_folder(build)
    check_qa(source)
    folder = tempfile.mkdtemp(prefix="opencourant_smoke_")
    for name in DECK:
        shutil.copyfile(os.path.join(source, name), os.path.join(folder, name))
    env = dict(os.environ)                                   # the child's alone (Gate's R-791)
    env["PATH"] = os.pathsep.join([os.path.join(build, *p.split("/")) for p in LIBRARY_PATHS] + [env.get("PATH", "")])
    env["RAD_CFG_PATH"] = os.path.join(build, "hm_cfg_files")
    env["KMP_STACKSIZE"] = "400m"
    deadline = time.monotonic() + SECONDS
    starter = os.path.join(build, *STARTER.split("/"))
    engine = os.path.join(build, *ENGINE.split("/"))
    try:
        g4native.run_command([starter, "-i", "TWISBEAM_0000.rad", "-np", "1"], folder,
                             max(1.0, deadline - time.monotonic()), env)
    except Exception as error:
        raise Red(RED[3].format(code=exit_code(error)))
    if not glob.glob(os.path.join(folder, "*.rst")):
        raise Red(RED[3].format(code=0))
    try:
        g4native.run_command([engine, "-i", "TWISBEAM_0001.rad"], folder, max(1.0, deadline - time.monotonic()), env)
    except Exception as error:
        raise Red(RED[4].format(code=exit_code(error)))
    if not glob.glob(os.path.join(folder, "TWISBEAMA[0-9][0-9][0-9]*")) or not glob.glob(
            os.path.join(folder, "TWISBEAMT01*")):
        raise Red(RED[4].format(code=0))
    banners = []
    for name in ("TWISBEAM_0000.out", "TWISBEAM_0001.out"):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as handle:
                banners.append(f"== {name}\n" + "".join(handle.readlines()[:22]))
    with open(os.path.join(folder, "banner.txt"), "x", encoding="utf-8") as handle:
        handle.write("\n".join(banners))
    listing = os.path.join(folder, "TWISBEAM_0001.out")
    got = extract(open(listing, encoding="utf-8", errors="replace").read()) if os.path.isfile(listing) else None
    if got is None:
        raise Red(RED[50])
    rows, failed, worst = [], [], (0.0, "", 0.0, 0.0)
    for label in LABELS:
        passed, allowed, branch = within(label, REFERENCE[label], got[label])
        observed = abs(float(REFERENCE[label]) - float(got[label]))
        rows.append(f"  {label} run {got[label]} reference {REFERENCE[label]} allowed {allowed:.4g} "
                    f"({branch}) {'ok' if passed else 'OUTSIDE'}")
        if not passed:
            failed.append(RED[5].format(label=label, run=got[label], reference=REFERENCE[label],
                                        allowed=f"{allowed:.4g}"))
        elif allowed and observed / allowed >= worst[0]:
            worst = (observed / allowed, label, observed, allowed)
    with open(os.path.join(folder, "extract.txt"), "x", encoding="utf-8") as handle:
        handle.write("\n".join(rows) + "\n")
    for row in rows:
        say(row)
    if failed:
        for line in failed:
            say(line)
        return 1
    say(f"PASS: OpenCourant {RELEASE} ({COMMIT[:7]}), zip sha256 {ZIP_SHA256[:8]}..., {files} files as the zip; "
        f"SMOKE_TEST TWISBEAM: {len(LABELS)} extract lines within the QA rule, double precision; worst {worst[1]} "
        f"{worst[2]:.4g} of {worst[3]:.4g}; run folder {folder}")
    return 0


def main(argv):
    if "--self-test" in argv:
        try:
            return self_test()
        except Exception as error:
            print(f"FAIL 0: {type(error).__name__}", flush=True)
            return 1
    build = (argv[0] if argv and not argv[0].startswith("-") else "") or os.environ.get("OPENCOURANT_PATH", "")
    if not build or not os.path.isdir(build):
        # Red 1, the one message that may read as not here (Gate's R-778, R-780), outside the guard.
        print(f"FAIL 1: OpenCourant is not runnable here: no build folder at {build or '<OPENCOURANT_PATH unset>'}",
              flush=True)
        return 1
    try:
        return run(os.path.abspath(build))
    except Red as red:
        try:
            say(str(red))
        except Exception as error:
            print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1
    except Exception as error:
        print(f"FAIL 0: {type(error).__name__}", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
