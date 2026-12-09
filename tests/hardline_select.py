"""
Which of the heavy suites a change reaches - the floor of the hard line's
selection (stage 7; Gate's ruling G1 on the stage's plan).

    python tests/hardline_select.py <base>        what the tree's changes since
                                                  the commit <base> reach
    python tests/hardline_select.py --selftest    planted readers of every form
    ... --map <coverage.json>                     run_all's groups chosen by the
                                                  functions a change touches (B)

No run is fixed to every commit. The reopen sweep and its self-test are the
run_all group reopen_sweep, and each shipped study is held to what its
scenario builds by test_study_files (by description, not bytes); each runs
where a change reaches it or the whole tier runs. The snapshots
(tests/study_snapshot.py, tests/domain_snapshot.py) and a byte comparison of
the exports and the makers are tools a stage runs by hand when it says so,
not part of the hard line (Gate's R-812, R-892). Every milestone commit
and the close run everything. Between them, `tests/run_all.py`,
`scenarios/run_all.py` and `tests/run_engines.py` run only the entries a
change reaches, read from the import graph - and said, with this tool's
output, in the hard line.

Measured at the stage's start: the core imports itself in a ring, so a change
to any of 35 of the 53 g4 modules reaches all 64 groups, 22 scenarios and 31
solver checks. What this floor spares is a change to the pages and the
pictures - g4viz, g4vtk, g4report reach 18, 0 and 2. It can only add: a doubt
selects.
A group that tests a leaf module, one that imports no module of the tree,
is reached by no core change: it is stated by name in OUTSIDE_THE_RING,
beside the selftest's whole check.

An edge from a file to a module of the tree is any of: `import M`,
`from M import ...`, `from P import M`; or any string in the file equal to
"M" or ending in "M.py" - importlib.import_module("M"), __import__("M"), a
subprocess started on "M.py" or "-m M", a worker's script path - which
over-approximates and never misses a literal. The entries are read the way
each runner reads them: its own list, by loading the runner.

A changed path that is not a module: a `.md` file selects the entries whose
reach holds a string - not a docstring - naming it; anything else (a study, a
part, a data file, a runner's own list) selects every entry of every runner.
"""

import ast
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FOLDERS = ("", "tests", "scenarios", os.path.join("examples", "engines"))
RUNNERS = {"run_all": os.path.join("tests", "run_all.py"),
           "scenarios": os.path.join("scenarios", "run_all.py"),
           "engines": os.path.join("tests", "run_engines.py")}


def _normal(overlay):
    return {os.path.normpath(k): v for k, v in (overlay or {}).items()}


def _source(root, relative, overlay):
    overlay = _normal(overlay)
    relative = os.path.normpath(relative)
    if relative in overlay:
        return overlay[relative]
    with open(os.path.join(root, relative), encoding="utf-8",
              errors="replace") as handle:
        return handle.read()


def modules(root, overlay=None):
    """module name -> the path it is read from, relative to `root`."""
    found = {}
    for folder in FOLDERS:
        here = os.path.join(root, folder)
        names = sorted(os.listdir(here)) if os.path.isdir(here) else []
        names += sorted(os.path.basename(p) for p in _normal(overlay)
                        if os.path.dirname(p) == os.path.normpath(folder).strip("."))
        for name in names:
            if name.endswith((".py", ".pyw")):
                found.setdefault(os.path.splitext(name)[0],
                                 os.path.join(folder, name))
    return found


def _docstrings(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef,
                             ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                out.add(id(first.value))
    return out


def read(source, known):
    """(modules the source reaches, the non-docstring strings it holds)."""
    tree = ast.parse(source)
    docs = _docstrings(tree)
    reached, strings = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                head = alias.name.split(".")[0]
                if head in known:
                    reached.add(head)
        elif isinstance(node, ast.ImportFrom) and node.module:
            head = node.module.split(".")[0]
            if head in known:
                reached.add(head)
            for alias in node.names:
                if alias.name in known:
                    reached.add(alias.name)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value.strip()
            base = os.path.basename(text.replace("\\", "/"))
            stem = base[:-3] if base.endswith(".py") else base
            if stem in known and (text == stem or base.endswith(".py")):
                reached.add(stem)
            if id(node) not in docs:
                strings.add(base)
    return reached, strings


def graph(root, overlay=None):
    known = modules(root, overlay)
    links, strings = {}, {}
    for name, relative in known.items():
        links[name], strings[name] = read(_source(root, relative, overlay), known)
    return known, links, strings


def closure(start, links):
    seen, todo = set(), [start]
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(links.get(name, ()))
    return seen


def _runner(root, relative, overlay):
    """The runner's own module, loaded from its source as it would load."""
    source = _source(root, relative, overlay)
    module = type(sys)("_runner_" + os.path.basename(relative)[:-3])
    module.__file__ = os.path.join(root, relative)
    saved = list(sys.path)
    sys.path.insert(0, os.path.dirname(module.__file__))
    try:
        exec(compile(source, module.__file__, "exec"), module.__dict__)
    finally:
        sys.path[:] = saved
    return module


def entries(root, overlay=None):
    """runner -> [(entry, the module it runs)], from each runner's list."""
    run_all = _runner(root, RUNNERS["run_all"], overlay)
    scen = _runner(root, RUNNERS["scenarios"], overlay)
    engines = _runner(root, RUNNERS["engines"], overlay)
    return {"run_all": [(c[0], f"test_{c[0]}") for c in run_all.CHECKS],
            "scenarios": [(s[1], s[1]) for s in scen.SCENARIOS],
            "engines": [(c[0], f"check_{c[0]}") for c in engines.CHECKS]}


def select(changed, root=ROOT, overlay=None):
    """
    {runner: (selected entries, all entries)} for the changed paths, and why
    each non-module path selected what it did.
    """
    known, links, strings = graph(root, overlay)
    suites = entries(root, overlay)
    by_path = {os.path.normpath(p): m for m, p in known.items()}
    changed = [os.path.normpath(p) for p in changed]
    runner_paths = {os.path.normpath(p) for p in RUNNERS.values()}
    modules_changed = {by_path[p] for p in changed
                       if p in by_path and p not in runner_paths}
    everything, docs, why = False, [], []
    for path in changed:
        if path in by_path and path not in runner_paths:
            continue
        if path.endswith(".md"):
            docs.append(os.path.basename(path))
        else:
            everything = True
            why.append(f"{path}: not a module of the tree - every entry")
    out = {}
    for suite, rows in suites.items():
        picked = []
        for label, entry in rows:
            if everything:
                picked.append(label)
                continue
            if entry not in known:
                picked.append(label)            # a doubt selects
                why.append(f"{suite}:{label}: no file {entry}.py - selected")
                continue
            reach = closure(entry, links)
            if reach & modules_changed or any(
                    doc in strings[m] for m in reach for doc in docs):
                picked.append(label)
        out[suite] = (picked, [label for label, _entry in rows])
    return out, why


# ---------------------------------------------------------------------------
# B, by function (Gate's G1-B): which run_all groups ran a function a change
# touches, from a coverage map recorded on the full set (tests/coverage_map.py).
# Measured before its use, at stage 7's milestone 1: a mutation self-test of 30
# functions of the core modules, then 10 narrowly run ones mutated one at a
# time with every group run each time, found no group failing that the map had
# not selected - in all ten, exactly the selected groups failed. Adopted by
# Gate for run_all only, from milestone 2 (the scenarios and the solver tier
# stay on the scan above), on these terms: it selects only where every changed
# line is inside the body of a function the base already had; a new function,
# a changed signature or decorator, a change at module or class level, a new
# or gone file, or any change that is not Python falls back to the scan for
# the whole of run_all. The map is retaken at each milestone and after any
# commit that changes a runner's list, and records the commit it was taken on.

def function_spans(source, headers=False):
    """[(qualified name, first line, last line)] of every function in
    `source`, named as Python names its code (`Class.method`,
    `outer.<locals>.inner`) - with the last line of its header (decorators,
    signature) fourth where `headers` is asked."""
    tree = ast.parse(source)
    spans = []

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                first = min([child.lineno] + [d.lineno for d in child.decorator_list])
                span = (name, first, child.end_lineno)
                spans.append(span + (child.body[0].lineno - 1,) if headers else span)
                walk(child, name + ".<locals>.")
            elif isinstance(child, ast.ClassDef):
                walk(child, prefix + child.name + ".")
            else:
                walk(child, prefix)
    walk(tree, "")
    return spans


def touched(old, new):
    """(the functions a change from text `old` to text `new` touches, and
    why it is not B's to select by function - '' where it is). A removed line
    is placed in the old text, an added one in the new. Not B's: a line
    outside every function, a line of a function's header (a decorator, the
    signature), or a function the old text does not have."""
    import difflib
    old_lines, new_lines = old.splitlines(), new.splitlines()
    old_spans = function_spans(old, headers=True)
    new_spans = function_spans(new, headers=True)
    had = {span[0] for span in old_spans}

    def innermost(spans, line):
        found = [s for s in spans if s[1] <= line <= s[2]]
        return min(found, key=lambda s: s[2] - s[1]) if found else None

    names, why = set(), []
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        places = ([(old_spans, n + 1) for n in range(i1, i2)]
                  + [(new_spans, n + 1) for n in range(j1, j2)])
        if not places:                      # an insertion between two lines
            places = [(new_spans, j1 + 1)]
        for spans, line in places:
            span = innermost(spans, line)
            if span is None:
                why.append(f"line {line} outside every function")
                continue
            name, _first, _last, header_end = span
            if line <= header_end:
                why.append(f"{name}'s header (decorator or signature)")
            elif name not in had:
                why.append(f"{name} is new")
            names.add(name)
    return names, "; ".join(sorted(set(why)))


def load_map(path):
    """{run_all group: {(file, qualified name)}} from a coverage map. Its
    `__map__` entry - the commit it was taken on - is not a group."""
    with open(path, encoding="utf-8") as handle:
        rows = json.load(handle)
    return {group: {(os.path.normpath(f), q) for f, q, _line in row["functions"]}
            for group, row in rows.items() if not group.startswith("__")}


def map_taken(path):
    """What a coverage map says of where it was taken: '<commit> (+n paths
    changed)', or that it does not say."""
    with open(path, encoding="utf-8") as handle:
        rows = json.load(handle)
    taken = rows.get("__map__")
    if not taken:
        return "not recorded in the map"
    dirty = taken.get("dirty", 0)
    return (f"{taken.get('commit', '?')}"
            + (f" + {dirty} uncommitted path(s)" if dirty else "")
            + (f" - {taken['note']}" if taken.get("note") else ""))


def select_by_map(changed, old_text, coverage, root=ROOT, overlay=None):
    """
    As `select`, with run_all's groups chosen by function where the map can
    say: `old_text(path)` is the file at the base (None where it is new).
    Returns (selection, why).
    """
    floor = []
    functions = set()
    why = []
    for path in changed:
        path = os.path.normpath(path)
        before = old_text(path) if path.endswith(".py") else None
        if before is None or not os.path.exists(os.path.join(root, path)):
            floor.append(path)
            why.append(f"{path}: new, not Python, or gone - the scan")
            continue
        names, not_b = touched(before, _source(root, path, overlay))
        if not_b:
            floor.append(path)
            why.append(f"{path}: {not_b} - the scan")
        functions |= {(path, name) for name in names}
    picked, more = select(changed, root, overlay)
    if floor:
        # Not B's to select at all: the scan chooses run_all's groups too.
        return picked, why + more + [
            f"by function: not used - {len(floor)} path(s) the map cannot "
            f"answer for; run_all by the scan"]
    chosen, every = [], picked["run_all"][1]
    for group in every:
        ran = coverage.get(group)
        if ran is None:
            chosen.append(group)
            why.append(f"run_all:{group}: not in the map - selected")
            continue
        hit = any((f, q) in ran or any(r[0] == f and r[1].startswith(q + ".<locals>.")
                                       for r in ran)
                  for f, q in functions)
        if hit:
            chosen.append(group)
    picked = dict(picked, run_all=(chosen, every))
    return picked, why + more + [f"by function: {len(functions)} touched"]


def changed_since(base, root=ROOT):
    def lines(*command):
        done = subprocess.run(["git", "-C", root] + list(command),
                              capture_output=True, text=True, check=True)
        return [line.strip() for line in done.stdout.splitlines() if line.strip()]
    return sorted(set(lines("diff", "--name-only", base))
                  | set(lines("ls-files", "--others", "--exclude-standard")))


# ---------------------------------------------------------------------------
# The self-test: a zero from this scan is vacuous until a planted reader is
# found, read the way its consumer - the runner - reads it.

FORMS = {
    "import": "import {m}\n",
    "from-import": "from {m} import anything\n",
    "importlib": "import importlib\nimportlib.import_module('{m}')\n",
    "__import__": "__import__('{m}')\n",
    "a script run": "import subprocess, sys\nsubprocess.run([sys.executable, '{m}.py'])\n",
    "-m": "import subprocess, sys\nsubprocess.run([sys.executable, '-m', '{m}'])\n",
    "a worker's path": "import os\nWORKER = os.path.join('..', '{m}.py')\n",
    "through another": "import g4report\n",
}
PLANTED = {"run_all": ("tests/test_planted.py", "tests/run_all.py",
                       "\nCHECKS.append(('planted', 'a planted reader', None))\n"),
           "scenarios": ("scenarios/planted.py", "scenarios/run_all.py",
                         "\nSCENARIOS.append((99, 'planted', 'a planted reader'))\n"),
           "engines": ("tests/check_planted.py", "tests/run_engines.py",
                       "\nCHECKS.append(('planted', 'none', 'app', [], [], 1))\n")}


# The groups a core change does not reach, each testing a leaf module: the
# selftest's whole check wants exactly these, by name (R-535).
OUTSIDE_THE_RING = {"run_all": ("mesh_field_finite_once",)}


def selftest(root=ROOT):
    failed = []
    # Reached by few entries, so a planted hit shows; g4report imports it,
    # which is the planted reader "through another".
    target = "g4viz"
    for suite, (planted, runner, line) in PLANTED.items():
        for form, text in FORMS.items():
            overlay = {runner: _source(root, runner, None) + line,
                       planted: text.format(m=target)}
            picked, _why = select([f"{target}.py"], root, overlay)
            ok = "planted" in picked[suite][0]
            print(f"{'found ' if ok else 'MISSED'} {suite:10s} {form}")
            if not ok:
                failed.append((suite, form))
        # and one that reaches nothing changed is not selected for it
        overlay = {runner: _source(root, runner, None) + line,
                   planted: "import g4hpge\n"}
        picked, _why = select([f"{target}.py"], root, overlay)
        spared = "planted" not in picked[suite][0]
        print(f"{'spared' if spared else 'OVER  '} {suite:10s} a reader of nothing changed")
        if not spared:
            failed.append((suite, "spared"))
    # the runners' lists are read whole: each count is the runner's own
    for suite, (picked, every) in select(["g4system.py"], root)[0].items():
        own = len(getattr(_runner(root, RUNNERS[suite], None),
                          "CHECKS" if suite != "scenarios" else "SCENARIOS"))
        outside = sorted(set(every) - set(picked))
        stated = sorted(OUTSIDE_THE_RING.get(suite, ()))
        ok = len(every) == own and outside == stated
        print(f"{'whole ' if ok else 'SHORT '} {suite:10s} {len(every)} read of "
              f"{own}; a core change selects {len(picked)}; not reached: "
              f"{', '.join(outside) or 'none'} (stated: {', '.join(stated) or 'none'})")
        if not ok:
            failed.append((suite, "whole"))
    # a record read by nobody selects nothing; a study selects everything
    none = select(["STAGE_NOTES.md"], root)[0]
    every = select([os.path.join("studies", "28_coupled_pin.json")], root)[0]
    ok = (not any(p for p, _e in none.values())
          and all(len(p) == len(e) for p, e in every.values()))
    print(f"{'right ' if ok else 'WRONG '} records select nothing; a study "
          f"selects everything")
    if not ok:
        failed.append(("paths", "records"))
    print("\nSELF-TEST " + ("FAILED: " + repr(failed) if failed else "PASSED"))
    return 1 if failed else 0


def at_base(base, root=ROOT):
    """The text of a path at commit `base`, or None where it is not there."""
    def text(path):
        done = subprocess.run(["git", "-C", root, "show",
                               f"{base}:{path.replace(os.sep, '/')}"],
                              capture_output=True)
        if done.returncode != 0:
            return None
        return done.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return text


def selftest_map(coverage, root=ROOT):
    """B's planted changes, read the way the selection reads a diff: one
    inside a function the map says some groups ran and others did not - the
    selection is exactly those groups; one at module level - the scan."""
    failed = []
    counts = {}
    for group, functions in coverage.items():
        for key in functions:
            counts.setdefault(key, set()).add(group)
    every = set(coverage)
    target = None
    for (path, name), groups in sorted(counts.items()):
        if (path == "g4reduce.py" and "<" not in name and 1 < len(groups) < len(every)
                and name in {n for n, _f, _l in function_spans(_source(root, path, None))}):
            target = (path, name, groups)
            break
    if target is None:
        print("NOT SHOWN  no function of g4reduce.py that some groups ran and others did not")
        return 1
    path, name, groups = target
    text = _source(root, path, None).replace("\r\n", "\n")
    node = next(n for n in ast.walk(ast.parse(text))
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.name == name.split(".")[-1])
    first = node.body[0]
    lines = text.splitlines(True)
    planted = " " * first.col_offset + "pass  # planted\n"
    inside = lines[:first.lineno - 1] + [planted] + lines[first.lineno - 1:]
    picked, _why = select_by_map([path], lambda p: text, coverage, root,
                                 {path: "".join(inside)})
    chosen = set(picked["run_all"][0])
    extra = {g for g in picked["run_all"][1] if g not in coverage}
    ok = chosen == groups | extra
    print(f"{'found ' if ok else 'WRONG '} a change inside {path}:{name} selects the "
          f"{len(groups)} groups that ran it (selected {len(chosen)})")
    if not ok:
        failed.append("inside")
    floor = select([path], root)[0]["run_all"][0]
    # the signature's last line - the one before the body - gains a parameter
    last = node.body[0].lineno - 2
    cut = lines[last].rfind("):")
    header = (lines[:last] + [lines[last][:cut] + ", planted=None"
                              + lines[last][cut:]] + lines[last + 1:]
              if cut >= 0 else lines)
    planted_new = text + "\n\ndef planted_new():\n    return 1\n"
    for label, changed_text in (
            ("a change at module level", text + "\nPLANTED = 1\n"),
            ("a changed signature", "".join(header)),
            ("a new function", planted_new)):
        if changed_text == text:
            print(f"NOT SHOWN  {label}: nothing planted")
            failed.append(label)
            continue
        picked, _why = select_by_map([path], lambda p: text, coverage, root,
                                     {path: changed_text})
        ok = picked["run_all"][0] == floor
        print(f"{'found ' if ok else 'WRONG '} {label} falls back to the scan "
              f"({len(floor)} groups)")
        if not ok:
            failed.append(label)
    picked, _why = select_by_map([path, "STAGE_NOTES.md"], lambda p: text if p == path else "",
                                 coverage, root, {path: "".join(inside)})
    ok = picked["run_all"][0] == select([path, "STAGE_NOTES.md"], root)[0]["run_all"][0]
    print(f"{'found ' if ok else 'WRONG '} a change beside one that is not Python falls "
          f"back to the scan")
    if not ok:
        failed.append("not Python")
    missing = [label for label in select([], root)[0]["run_all"][1] if label not in coverage]
    print(f"{'whole ' if not missing else 'NEWER '} the map knows {len(coverage)} groups; "
          f"not in it (selected whenever asked): {missing or 'none'}")
    print("\nMAP SELF-TEST " + ("FAILED: " + repr(failed) if failed else "PASSED"))
    return 1 if failed else 0


def main(argv):
    mapped = map_path = None
    if "--map" in argv:
        where = argv.index("--map")
        map_path = argv[where + 1]
        mapped = load_map(map_path)
        argv = argv[:where] + argv[where + 2:]
    if "--selftest" in argv:
        return selftest_map(mapped) if mapped is not None else selftest()
    if not argv:
        print(__doc__.strip().split("\n\n")[1])
        return 2
    changed = changed_since(argv[0])
    picked, why = (select_by_map(changed, at_base(argv[0]), mapped)
                   if mapped is not None else select(changed))
    print(f"changed since {argv[0]}: {len(changed)} paths: " + ", ".join(changed))
    if mapped is not None:
        print(f"run_all by the coverage map {map_path}, taken at "
              f"{map_taken(map_path)}")
    for line in why:
        print(f"  {line}")
    for suite, (chosen, every) in picked.items():
        skipped = [label for label in every if label not in chosen]
        print(f"{suite}: {len(chosen)} of {len(every)} selected")
        print(f"  selected: {', '.join(chosen) or '-'}")
        print(f"  skipped:  {', '.join(skipped) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
