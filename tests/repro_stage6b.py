"""
repro_stage6b.py - probes for stage 6b, milestone 1 (commit 8029392, "the
resolver goes back on what the compiler refuses"; parent 989bfa3). Prints what
the code does; a refusal is an outcome; nothing asserts. No solver, no display.

    python tests/repro_stage6b.py              every probe
    python tests/repro_stage6b.py N1 N4        only those
    python tests/repro_stage6b.py N4 --json=<file>   and N4's rows, as JSON

N1-N5 are the findings in problems_stage6b.md; O1-O5 the observations. It runs
on the parent as well, where there is no go-back, so that each case can be
read against the code before; what the parent has not got is said and the
probe goes on. N1 runs study 27 three times with the app's own integrator
(about 20 s); N4 resolves every goal a person could add to a shipped file,
one at a time (about a minute).
"""

import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog    # noqa: E402
import g4compile    # noqa: E402
import g4domain     # noqa: E402
import g4study      # noqa: E402
import g4system     # noqa: E402

WORK = tempfile.mkdtemp(prefix="repro_stage6b_")
GO_BACK = hasattr(g4study.Study, "_go_back")
ADDRESS = re.compile(r" at 0x[0-9A-Fa-f]+")


def say(*parts):
    print(*parts, flush=True)


def short(text, width=160):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3] + "..."


def path_of(name):
    folder = "studies" if name[:2].isdigit() else os.path.join("examples",
                                                                "engines")
    return os.path.join(ROOT, folder, name + ".json")


def every_file():
    """The sweep's corpus: every shipped study and engine example."""
    return sorted(glob.glob(os.path.join(ROOT, "studies", "*.json"))) + sorted(
        glob.glob(os.path.join(ROOT, "examples", "engines", "*study*.json")))


def opened(path):
    """The scripts' door: Study.load, and the study's own system."""
    study = g4study.Study.load(path)
    spec = study.spec()
    return study, spec, g4catalog.SystemView(spec)


def goal(study, quantity, where):
    study.goals.append(g4study.Goal(ask=f"{quantity} in {where}",
                                    quantity=quantity, where=[where]))


def answer(study, quantity, where, choice):
    """A question the user answered in the chooser: `choice` is cap/method."""
    study.open.append(g4study.Open(
        question=f"What produces {quantity} in {where}?", quantity=quantity,
        where=where, blocking=False, why="goal", kind="choice",
        answer=choice))


def cleared(study):
    """The file's questions with none of its answers' physics - the sweep's
    `fresh`, built the way Coder's own probe builds it."""
    for key in ("domains", "engine_uses", "couplings", "open"):
        setattr(study, key, [])
    return study


def domains(study, capability=None):
    return [f"{d.capability}.{d.method}{list(d.where)}"
            + (" kept" if d.kept() else "")
            for d in study.domains
            if capability is None or d.capability == capability]


def went_back(study):
    return [n for n in study.notes
            if "set aside" in n or "go-back" in n or "going back" in n]


def compiled(study, spec):
    try:
        plan = g4compile.compile_study(study, spec)
    except Exception as error:
        return f"refused, raised - {type(error).__name__}: {short(error)}"
    if plan.ready():
        return "wired and ready"
    if plan.wired():
        return (f"wired; not on this machine: "
                f"{short('; '.join(plan.unavailable))}")
    return f"refused - {short('; '.join(plan.problems) or 'not wired')}"


def model_step(study, spec):
    """The compile's first step - every domain claimed and asked its check, no
    engine built, nothing meshed - written out as the parent's `_build` runs it
    inline and this commit's `_model_step` runs it, so that it is the same
    question on both: None, or what refused."""
    try:
        built, _missing = g4compile._domains_for(study)
        if not built and study.engine_uses:
            built = [g4domain.SpeciesInventory()]
        if not built:
            return "nothing in it can be computed"
        system = g4system.System("probe")
        coupled = g4domain.CoupledModel("model", spec, built)
        system.add(coupled)
        coupled.configure()
    except Exception as error:
        return f"{type(error).__name__}: {short(error, 300)}"
    return None


def whose(study, spec):
    """This commit's own account of a refusal: which record, and its marks."""
    if not hasattr(g4compile, "refusal"):
        return "(the parent has no g4compile.refusal)"
    found = g4compile.refusal(study, spec)
    if found is None:
        return "None"
    record = found.record
    if record is None:
        return f"{found!r}, no record"
    return (f"{found!r}; record {record.capability}.{record.method}"
            f"{list(record.where)} kept={record.kept()} "
            f"extended={list(getattr(record, 'extended', []))}")


def state(value, depth=0, seen=frozenset()):
    """Everything an object holds, as plain data, to compare before and after."""
    if isinstance(value, (str, int, float, bool, type(None))):
        return ADDRESS.sub("", value) if isinstance(value, str) else value
    if depth > 9:
        return "..."
    if id(value) in seen:
        return "<seen>"
    seen = seen | {id(value)}
    if isinstance(value, dict):
        return {str(k): state(v, depth + 1, seen)
                for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [state(v, depth + 1, seen) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted((state(v, depth + 1, seen) for v in value), key=repr)
    if hasattr(value, "__dict__") and not callable(value):
        out = {"<class>": type(value).__name__}
        for key, item in sorted(vars(value).items()):
            if not callable(item):
                out[key] = state(item, depth + 1, seen)
        return out
    return ADDRESS.sub("", repr(value))


def differences(a, b, where="", out=None, limit=6):
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if type(a) is not type(b):
        out.append(f"{where}: {short(a, 80)} -> {short(b, 80)}")
    elif isinstance(a, dict):
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                out.append(f"{where}.{key}: "
                           f"{'added' if key not in a else 'gone'}")
            else:
                differences(a[key], b[key], f"{where}.{key}", out, limit)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(f"{where}: {len(a)} items -> {len(b)}")
        for index, (x, y) in enumerate(zip(a, b)):
            differences(x, y, f"{where}[{index}]", out, limit)
    elif a != b:
        out.append(f"{where}: {short(a, 80)} -> {short(b, 80)}")
    return out


def written(name, change):
    """A shipped file with `change(data)` applied, saved under WORK: a file
    somebody saved, opened by the scripts' door."""
    source = name if os.path.isabs(name) else path_of(name)
    with open(source, encoding="utf-8") as handle:
        data = json.load(handle)
    change(data)
    path = os.path.join(WORK, os.path.basename(source).replace(
        ".json", f"_{len(os.listdir(WORK))}.json"))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    return path


def stated_domain(capability, method, where, params=None):
    return {"capability": capability, "method": method, "where": list(where),
            "params": dict(params or {}), "why": "stated by the probe",
            "pinned": False}


def rod_file(stress=()):
    """`fuelrod_study.json` with its cladding solved as one temperature
    (heat.lumped) and the fuel still a profile (heat.stack_1d), and `stress` -
    [(method, bodies)] - stated as the file's own. The structure is what the
    probes need; this rod has no way for its heat to leave (the stack's cooled
    face was the cladding's), so what it computes is not a number to quote."""
    def change(data):
        for entry in data["domains"]:
            if entry.get("capability") == "heat" and entry.get("where") == ["Clad"]:
                entry["method"] = "lumped"
                entry["params"] = {}
        for method, bodies in stress:
            data["domains"].append(stated_domain("thermal_stress", method, bodies))
    return written("fuelrod_study", change)


def run_signals(study, body, words):
    """Run a study with the app's own integrator; the last value of each
    signal of `body` whose name has one of `words`."""
    plan = g4compile.compile_study(study, study.spec())
    if not plan.ready():
        return f"not ready - {short('; '.join(plan.problems + plan.unavailable))}"
    result = plan.run()
    out = {}
    for name in sorted(result.names):
        if body in name and any(w in name for w in words):
            series = result.data[name]
            if series and isinstance(series[-1], (int, float)):
                out[name.split(".", 1)[-1]] = f"{series[-1]:.6g}"
    return out


# ---------------------------------------------------------------------------
def N1():
    say("\nN1  a stress method the resolver adopts, or a user answers in the "
        "chooser, on study 27's wall (solved as a profile, no engine): what "
        "its params hold and what it computes, against the same method stated "
        "with no numbers")
    words = ("stress_vm", "thermal_strain", "yield_margin", "temperature_max")
    cases = []
    adopted, _spec, view = opened(path_of("27_converge_plate"))
    goal(adopted, "stress_vm", "Wall")
    adopted.resolve(view)
    cases.append(("gradient_1d, the resolver's pick", adopted))
    for method in ("gradient_1d", "free_expansion", "constrained_1d"):
        path = written("27_converge_plate", lambda data, m=method: data[
            "domains"].append(stated_domain("thermal_stress", m, ["Wall"])))
        cases.append((f"{method}, stated with no numbers",
                      g4study.Study.load(path)))
        if method != "gradient_1d":
            answered, _spec, view = opened(path_of("27_converge_plate"))
            goal(answered, "stress_vm", "Wall")
            answer(answered, "stress_vm", "Wall", f"thermal_stress/{method}")
            answered.resolve(view)
            cases.append((f"{method}, answered in the chooser", answered))
    for label, study in cases:
        stress = [d for d in study.domains if d.capability == "thermal_stress"]
        say(f"  {label}: {[(d.method, d.params) for d in stress]}")
        try:
            say(f"      runs to: {run_signals(study, 'Wall', words)}")
        except Exception as error:
            say(f"      run raised {type(error).__name__}: {short(error)}")


def N2():
    say("\nN2  the resolver extends a domain that is the file's, or the "
        "user's answer, to a body where the compiler refuses it: a rod whose "
        "fuel is a profile and whose cladding is one temperature")
    stated = rod_file(stress=[("gradient_1d", ["Fuel"])])
    study, spec, view = opened(stated)
    say(f"  the file states: {domains(study, 'heat') + domains(study, 'thermal_stress')}"
        f" - compile: {compiled(study, spec)}")
    goal(study, "stress_vm", "Clad")
    study.resolve(view)
    say(f"  + a stress goal on Clad, resolved: {domains(study, 'thermal_stress')}")
    say(f"      notes on going back: {went_back(study) or 'none'}")
    say(f"      compile: {compiled(study, spec)}")
    say(f"      whose: {whose(study, spec)}")
    pair = rod_file(stress=[("gradient_1d", ["Fuel"]), ("constrained_1d", ["Clad"])])
    study, spec, _view = opened(pair)
    say(f"  what compiles instead - gradient_1d in Fuel, constrained_1d in Clad: "
        f"{compiled(study, spec)}")
    for order in (("Fuel", "Clad"), ("Clad", "Fuel")):
        study, spec, view = opened(rod_file())
        for body in order:
            goal(study, "stress_vm", body)
        answer(study, "stress_vm", "Fuel", "thermal_stress/gradient_1d")
        study.resolve(view)
        say(f"  the user answers Fuel's stress with the gradient, goals on "
            f"{' then '.join(order)}: {domains(study, 'thermal_stress')}")
        say(f"      notes on going back: {went_back(study) or 'none'}")
        say(f"      compile: {compiled(study, spec)}")
        say(f"      whose: {whose(study, spec)}")


def N3():
    say("\nN3  set aside in every body its domain covers: the same rod, stress "
        "asked of the fuel alone, then of both bodies")
    path = rod_file()
    for order in (("Fuel",), ("Fuel", "Clad"), ("Clad", "Fuel")):
        study, spec, view = opened(path)
        for body in order:
            goal(study, "stress_vm", body)
        study.resolve(view)
        say(f"  goals on {' then '.join(order)}: {domains(study, 'thermal_stress')}"
            f" - {compiled(study, spec)}")
        for note in went_back(study):
            say(f"      note: {short(note, 300)}")
    study, spec, _view = opened(rod_file(stress=[("gradient_1d", ["Fuel"]),
                                                 ("constrained_1d", ["Clad"])]))
    say(f"  stated by hand, gradient_1d in Fuel and constrained_1d in Clad: "
        f"{compiled(study, spec)}")
    say("  and built from their goals alone (the sweep's `fresh`) - where the "
        "other body refuses a stack of its own too, so these are not instances:")
    for name, keep in (("10_gas_turbine", "Blade"), ("19_satellite", "Battery")):
        study, spec, view = opened(path_of(name))
        cleared(study)
        study.resolve(view)
        for note in went_back(study):
            if note.startswith("heat.stack_1d"):
                say(f"    {name}: {short(note, 200)}")
        heat = [d for d in study.domains if d.capability == "heat"]
        bodies = sorted({w for d in heat for w in (d.where or view.names())})
        for d in heat:
            study.domains.remove(d)
        study.domains[:0] = [
            g4study.Domain(capability="heat", method="stack_1d", where=[keep],
                           pinned=True),
            g4study.Domain(capability="heat", method="lumped",
                           where=[b for b in bodies if b != keep], pinned=True)]
        say(f"      by hand, stack_1d in {keep} alone: {compiled(study, spec)}")


# The words a refusal asks for an input with, as the refusals here say it.
ASKS = ("Set cooled_face", "set contact_face", "State conductor_length",
        "Add the contact on", "list at least one nuclide")


def producible(study, view, body):
    import reopen_sweep
    asked = {g.quantity for g in study.goals}
    for quantity in sorted(g4catalog.QUANTITIES):
        spec = g4catalog.quantity(quantity)
        if (spec.scope == "global" or spec.kind == "source"
                or quantity in asked
                or reopen_sweep.owner_of(study, quantity, body, view)):
            continue
        if study._candidates(quantity, body, view):
            yield quantity


def resolvers_named(study, words):
    """Whether the words name a domain the resolver adopted in this study -
    by its id at their start, or its class among them."""
    for domain in study.domains:
        if domain.kept():
            continue
        ident = f"{domain.capability}.{domain.method}"
        cls = g4domain.DOMAINS.get(ident)
        if words.startswith(f"SystemError: {ident}") or (
                cls is not None and cls.__name__ in words):
            return ident
    return ""


def kind(text):
    return re.sub(r"\b[A-Z][A-Za-z0-9_]*\b", "X", text or "")[:110]


def N4(out_path=None):
    say("\nN4  every goal a person could add to a shipped file, one at a time, "
        "on every body: what the go-back set aside, by the refusal's words, "
        "and what the model step still refuses of the resolver's own choice")
    rows, started = {}, time.time()
    for path in every_file():
        name = os.path.basename(path)
        probe, _spec, probe_view = opened(path)
        for body in probe_view.names():
            for quantity in producible(probe, probe_view, body):
                study, spec, view = opened(path)
                goal(study, quantity, body)
                try:
                    study.resolve(view)
                except Exception as error:
                    rows[f"{name} {quantity}@{body}"] = {
                        "raised": f"{type(error).__name__}: {short(error)}"}
                    continue
                step = model_step(study, spec)
                rows[f"{name} {quantity}@{body}"] = {
                    "step": step,
                    "resolvers": resolvers_named(study, step) if step else "",
                    "set aside": went_back(study),
                    "domains": domains(study)}
    refused = [r for r in rows.values() if r.get("step")]
    say(f"  {len(rows)} goals, {time.time() - started:.0f} s; the model step "
        f"refuses {len(refused)}; resolving raised in "
        f"{sum('raised' in r for r in rows.values())}")
    aside = Counter()
    example = {}
    for key, row in rows.items():
        for note in row.get("set aside", []):
            head = note.split(" was set aside")[0]
            why = note.split("because the compiler refuses it: ", 1)[-1]
            asks = next((a for a in ASKS if a in why), "")
            group = (head, asks or "-", kind(why)[:70])
            aside[group] += 1
            example.setdefault(group, key)
    say("  set aside (every one in the model's check phase), by the words - "
        "and the input they ask for, if they ask for one:")
    for (head, asks, why), count in aside.most_common():
        say(f"    {count:5d}  {head}  asks: {asks}  | {why}")
        say(f"           e.g. {example[(head, asks, why)]}")
    still = Counter()
    example = {}
    for key, row in rows.items():
        if row.get("step"):
            group = (row["resolvers"] or "not a resolver's domain by its words",
                     kind(row["step"])[:90])
            still[group] += 1
            example.setdefault(group, key)
    say("  still refused by the model step, by the domain the words name:")
    for (who, why), count in still.most_common():
        say(f"    {count:5d}  [{who}] {why}")
        say(f"           e.g. {example[(who, why)]}")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, indent=1, sort_keys=True)
        say(f"  written to {out_path}")


BLOCKED = r'''
import os, sys
root, blocked = sys.argv[1], [m for m in sys.argv[2].split(",") if m]
for name in blocked:
    sys.modules[name] = None
sys.path.insert(0, root)
os.chdir(root)
import g4catalog, g4study
study = g4study.Study.load(os.path.join("studies", "06_battery_runaway.json"))
study.goals.append(g4study.Goal(ask="stress", quantity="stress_vm",
                                where=["CellA"]))
study.resolve(g4catalog.SystemView(study.spec()))
print("    stress:", [(d.method, list(d.where)) for d in study.domains
                      if d.capability == "thermal_stress"])
print("    notes on the go-back:", [n[:120] for n in study.notes
                                    if "go-back" in n or "set aside" in n])
'''


def N5():
    say("\nN5  a resolve handed a view with no system in it; and the resolve "
        "without NumPy or scikit-fem, handed the study's own system")
    study, spec, _view = opened(path_of("06_battery_runaway"))
    goal(study, "stress_vm", "CellA")
    study.resolve(g4catalog.SystemView(None))
    say(f"  SystemView(None): {domains(study, 'thermal_stress')}; notes on the "
        f"go-back: {went_back(study) or 'none'}")
    say(f"      compiled with the study's own system: {compiled(study, spec)}")
    for blocked in ("numpy", "skfem"):
        done = subprocess.run([sys.executable, "-c", BLOCKED, ROOT, blocked],
                              capture_output=True, text=True, cwd=ROOT,
                              timeout=600)
        say(f"  {blocked} blocked, a real view: exit {done.returncode}")
        for line in done.stdout.strip().splitlines():
            say(line)
        if done.returncode and done.stderr.strip():
            say("    " + short(done.stderr.strip().splitlines()[-1], 300))


# ---------------------------------------------------------------------------
def first_stress_goal(study, view):
    import reopen_sweep
    for body in [r.name for r in view.filled()] or view.names():
        if (study._candidates("stress_vm", body, view)
                and not reopen_sweep.owner_of(study, "stress_vm", body, view)):
            return body
    return None


def variants(path):
    for label in ("as saved", "+stress", "fresh"):
        study, spec, view = opened(path)
        if label == "+stress":
            body = first_stress_goal(study, view)
            if body is None:
                continue
            goal(study, "stress_vm", body)
            label = f"+stress_vm@{body}"
        elif label == "fresh":
            cleared(study)
        yield label, study, spec, view


def O1():
    say("\nO1  what the tries leave behind: the real study and its system "
        "before and after `_go_back`, and the real walk against an untried "
        "copy's walk with the same set-asides")
    if not GO_BACK:
        say("  the parent has no tries - nothing to measure here")
        return
    counted = Counter()
    for path in every_file():
        name = os.path.basename(path)
        twins = {label: (study, view)
                 for label, study, _spec, view in variants(path)}
        for label, study, spec, view in variants(path):
            counted["cases"] += 1
            before, spec_before = state(study), state(spec)
            aside, said = study._go_back(view)
            counted["tried"] += bool(aside)
            moved = differences(before, state(study))
            if moved:
                counted["study"] += 1
                say(f"  {name} {label}: the real study changed: {moved}")
            moved = differences(spec_before, state(spec))
            if moved:
                counted["system"] += 1
                say(f"  {name} {label}: the system changed: {moved}")
            study._walk(view, aside)
            study.notes.extend(study._went_back(said))
            twin, twin_view = twins[label]
            twin._walk(twin_view, aside)
            twin.notes.extend(twin._went_back(said))
            if (json.dumps(study.to_dict(), sort_keys=True, default=repr),
                    study.notes) != (json.dumps(twin.to_dict(), sort_keys=True,
                                                default=repr), twin.notes):
                counted["walk"] += 1
                say(f"  {name} {label}: the real walk differs from an untried "
                    f"copy's")
    say(f"  {counted['cases']} cases, {counted['tried']} with something set "
        f"aside; the real study changed in {counted['study']}, its system in "
        f"{counted['system']}; the real walk differed from an untried copy's "
        f"in {counted['walk']}")


FIFTEEN = [("+goal", p) for p in (
    "06_", "15_", "16_", "18_", "19_", "20_", "28_", "coupled_study",
    "gradient_study", "meshfem_fem_study", "meshfem_study", "bracket_study",
    "tube_part_study", "wall_study")] + [("+phen", "08_")]
FOURTEEN = [("+phen", p) for p in (
    "28_", "bracket_study", "coupled_study", "gradient_study",
    "meshfem_fem_study", "meshfem_study", "tube_part_study", "wall_study")] + [
    ("method", p) for p in ("08_", "10_", "12_", "15_", "16_", "19_")]


def O2():
    say("\nO2  the fifteen cases and the fourteen user's refusals, by the "
        "sweep's own edits (the app's handlers): the goal it adds, who owns "
        "it, and what the compile says")
    import reopen_sweep
    act = {"+goal": reopen_sweep.edit_add_goal,
           "+phen": reopen_sweep.edit_add_phenomenon,
           "method": reopen_sweep.edit_method}
    files = every_file()
    for group, cases in (("the fifteen", FIFTEEN), ("the fourteen", FOURTEEN)):
        say(f"  {group}:")
        for column, prefix in cases:
            path = next(p for p in files
                        if os.path.basename(p).startswith(prefix))
            name = os.path.basename(path)
            try:
                verdict, said = act[column](path, name)
            except Exception as error:
                say(f"    {column} {name}: raised {type(error).__name__}: "
                    f"{short(error)}")
                continue
            parts = getattr(said, "all", [str(said)])
            say(f"    {column} {name}: {verdict} | {short(parts[0], 90)} | "
                f"{short(parts[-1], 150)}")


def O3():
    say("\nO3  the fourteen +goal cases through the scripts' door: twice is "
        "once, and saved, reopened, resolved and saved is the same file")
    import reopen_sweep
    files = every_file()
    for column, prefix in FIFTEEN:
        if column != "+goal":
            continue
        path = next(p for p in files if os.path.basename(p).startswith(prefix))
        name = os.path.basename(path)
        picked = reopen_sweep.goal_to_add(reopen_sweep.opened(path), name)
        if picked is None:
            say(f"  {name}: no goal to add")
            continue
        quantity, where = picked
        study, spec, view = opened(path)
        goal(study, quantity, where)
        study.resolve(view)
        first = (json.dumps(study.to_dict(), sort_keys=True), list(study.notes))
        study.resolve(view)
        twice = (json.dumps(study.to_dict(), sort_keys=True), list(study.notes))
        target = os.path.join(WORK, "o3_" + name)
        study.save(target, spec)
        with open(target, encoding="utf-8") as handle:
            saved = handle.read()
        again = g4study.Study.load(target)
        again.resolve(g4catalog.SystemView(again.spec()))
        again.save(target, spec)
        with open(target, encoding="utf-8") as handle:
            resaved = handle.read()
        say(f"  {name} {quantity}@{where}: {domains(study, 'thermal_stress')}; "
            f"twice is once: {first == twice}; saved again the same: "
            f"{saved == resaved}; {short(compiled(study, spec), 70)}")


def O4():
    say("\nO4  every shipped file built from its goals alone: what is set "
        "aside, and what the compile then says")
    refused = 0
    for path in every_file():
        name = os.path.basename(path)
        study, spec, view = opened(path)
        cleared(study)
        study.resolve(view)
        result = compiled(study, spec)
        refused += not result.startswith("wired")
        if went_back(study) or not result.startswith("wired"):
            say(f"  {name}: {short(result, 110)}")
            for note in went_back(study):
                say(f"      note: {short(note, 170)}")
    say(f"  {refused} of {len(every_file())} refused")


def O5():
    say("\nO5  what it costs: the model step over every file as saved, and a "
        "resolve of each (this machine, whatever else is running)")
    step, walk = [], []
    for path in every_file():
        study, spec, view = opened(path)
        started = time.perf_counter()
        model_step(study, spec)
        step.append((time.perf_counter() - started, os.path.basename(path)))
        study, spec, view = opened(path)
        started = time.perf_counter()
        study.resolve(view)
        walk.append((time.perf_counter() - started, os.path.basename(path)))
    for label, times in (("model step", step), ("resolve", walk)):
        times.sort(reverse=True)
        say(f"  {label}: {sum(t for t, _ in times) * 1000:.1f} ms over "
            f"{len(times)} files; the slowest {times[0][1]} "
            f"{times[0][0] * 1000:.1f} ms")


PROBES = {"N1": N1, "N2": N2, "N3": N3, "N4": N4, "N5": N5,
          "O1": O1, "O2": O2, "O3": O3, "O4": O4, "O5": O5}


def main(argv):
    say(f"repro_stage6b on {ROOT}; the go-back is "
        f"{'here' if GO_BACK else 'not here (the parent)'}")
    asked = [a for a in argv if a in PROBES] or list(PROBES)
    out = next((a.split("=", 1)[1] for a in argv if a.startswith("--json=")),
               None)
    for name in asked:
        try:
            if name == "N4":
                N4(out)
            else:
                PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
