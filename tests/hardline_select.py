"""
Which of the heavy suites a change reaches - the floor of the hard line's
selection (roadmap stage 7; Gate's ruling G1 on the stage's plan).

    python tests/hardline_select.py <base>        what the tree's changes since
                                                  the commit <base> reach
    python tests/hardline_select.py --selftest    planted readers of every form

Every commit still runs the snapshots, the byte-identity of the exports and
the makers, and the reopen sweep with its self-test; every milestone commit
and the close run everything. Between them, `tests/run_all.py`,
`scenarios/run_all.py` and `tests/run_engines.py` run only the entries a
change reaches, read from the import graph - and said, with this tool's
output, in the hard line.

Measured at the stage's start: the core imports itself in a ring, so a change
to any of 35 of the 53 g4 modules reaches all 64 groups, 22 scenarios and 31
solver checks. What this floor spares is a change to the pages and the
pictures - g4viz, g4vtk, g4report reach 18, 0 and 2. It can only add: a doubt
selects.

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
        ok = len(every) == own and len(picked) == len(every)
        print(f"{'whole ' if ok else 'SHORT '} {suite:10s} {len(every)} read of "
              f"{own}; a core change selects {len(picked)}")
        if not ok:
            failed.append((suite, "whole"))
    # a record read by nobody selects nothing; a study selects everything
    none = select(["ROADMAP.md"], root)[0]
    every = select([os.path.join("studies", "28_coupled_pin.json")], root)[0]
    ok = (not any(p for p, _e in none.values())
          and all(len(p) == len(e) for p, e in every.values()))
    print(f"{'right ' if ok else 'WRONG '} records select nothing; a study "
          f"selects everything")
    if not ok:
        failed.append(("paths", "records"))
    print("\nSELF-TEST " + ("FAILED: " + repr(failed) if failed else "PASSED"))
    return 1 if failed else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if not argv:
        print(__doc__.strip().split("\n\n")[1])
        return 2
    changed = changed_since(argv[0])
    picked, why = select(changed)
    print(f"changed since {argv[0]}: {len(changed)} paths: " + ", ".join(changed))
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
