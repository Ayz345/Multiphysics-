"""
Probes for the review of stage 5c, milestone 1b (commit 19881ab): study 28,
and engine uses that are pinned when a study is opened (C5).

Each probe prints what the code does and keeps going when the code refuses.
Nothing here asserts, and no solver is needed: studies are compiled and
wired, never run. Run it against the repository or an exported tree:

    python tests/repro_stage5c_review2.py
    python tests/repro_stage5c_review2.py <exported tree>

On a tree from before 19881ab, copy studies/28_coupled_pin.json and
examples/engines/pin_loop* into it first, or the probes that open study 28
say the file is missing.

  1. Study 28 as compiled: who each engine reads, and where the goals read
     from (the path, not only whether it is wired).
  2. A study saved with an engine that a method brought in: after it is
     reopened and the method is changed, the engine stays beside the new
     method, and both write one quantity on one body (F1).
  3. A heat method pinned on the fuel beside the pinned finite-element
     engine: two writers of the fuel's temperature, compiled without a word
     (F2).
  4. Opened, saved and reopened the app's way: what the file gains.
  5. Opened from a folder other than the repository.
  6. Every engine example, re-resolved after opening: extra or changed
     engine uses beyond the ones saved (observation).
  7. An engine's usage and connection set on the review page, then any
     re-resolve (F3). From bfc45ff the edit pins the use, as the app does.

Round 2, against the resolution in bfc45ff:

  8. A method that wants an engine at another usage - depletion by
     `mc_depletion`, OpenMC after the clock - beside study 28's pinned
     OpenMC before the clock (R2-F1).
  9. Two engines that write the fuel's temperature: a second engine named in
     the file, and heat by CalculiX chosen on the review page (R2-F2).

Round 3, against d8fd326:

  10. Two engines heating one body (Geant4 beside study 28's OpenMC): does the
      second engine's heat reach anything (R3-F1)?
  11. A heat load in the model beside study 28's OpenMC heat: compiled or
      refused, and where meshfem reads its heat from (R3-F2).
  12. An adopted engine whose usage is edited on the review page: does the
      study compile (R3-F3)?
  13. An adopted engine pinned by the dialog, then its method switched away:
      does it go (R3-F4)?
"""

import glob
import json
import os
import sys
import tempfile
import traceback
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else \
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
os.chdir(ROOT)

import g4catalog      # noqa: E402
import g4compile      # noqa: E402
import g4interview    # noqa: E402
import g4regions      # noqa: E402
import g4study        # noqa: E402

STUDY = os.path.join(ROOT, "studies", "28_coupled_pin.json")
print(f"tree: {ROOT}")
print(f"EngineUse has `pinned`: {hasattr(g4study.EngineUse(), 'pinned')}")


def attempt(label, fn):
    print(f"\n--- {label}")
    try:
        fn()
    except Exception as e:                         # a refusal is an outcome
        print(f"    REFUSED/RAISED: {type(e).__name__}: {e}")
        if os.environ.get("TRACE"):
            traceback.print_exc()


def opened(path):
    """A study, opened the way the app's Open study does it."""
    app = SimpleNamespace(fonts=None, config_data={}, _log_write=lambda *a: None)
    flow = g4interview.SystemFlow(app, SimpleNamespace(spec=None))
    flow._render = lambda: None
    with patch.object(g4interview.filedialog, "askopenfilename",
                      return_value=str(path)):
        flow._open_study()
    return flow


def engines(study):
    return [(e.id, getattr(e, "pinned", "-"), list(e.produces))
            for e in study.engine_uses]


def wires_into(plan, predicate):
    return [f"{c.src}.{c.src_port} -> {c.dst}.{c.dst_port}"
            + (f"  map={c.map}" if c.map else "")
            for c in plan.model.connections if predicate(c)]


# ---------------------------------------------------------------------------
# 1. Study 28 as compiled
# ---------------------------------------------------------------------------

def study_28_path():
    data = json.load(open(STUDY, encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    spec = g4regions.SystemSpec.from_dict(data["model"])
    plan = g4compile.compile_study(study, spec)
    print(f"    wired {plan.wired()}; problems {plan.problems}")
    print(f"    blocks: {sorted(plan.model.blocks)}")
    for line in wires_into(plan, lambda c: True):
        print(f"    {line}")
    print(f"    the model's outputs are wired to: "
          f"{wires_into(plan, lambda c: c.src == 'model') or 'nothing'}")


attempt("1. study 28: every wire", study_28_path)


# ---------------------------------------------------------------------------
# 2. An engine a method brought in, reopened, and the method changed
# ---------------------------------------------------------------------------

def adopted_then_replaced():
    data = json.load(open(os.path.join(ROOT, "studies", "01_msr.json"),
                          encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    spec = study.spec()
    for domain in study.domains:
        if domain.capability == "neutronics":
            domain.method, domain.pinned = "monte_carlo", True
    study.resolve(g4catalog.SystemView(spec))
    print(f"    the user picks Monte Carlo for the core: engines {engines(study)}")
    path = os.path.join(tempfile.mkdtemp(), "mine.json")
    study.save(path, spec)

    flow = opened(path)
    print(f"    saved and reopened: engines {engines(flow.study)}")
    for domain in flow.study.domains:
        if domain.capability == "neutronics":
            domain.method = "point_kinetics"
    flow.study.resolve(flow.view())
    neutronics = [(d.id, d.method, d.where) for d in flow.study.domains
                  if d.capability == "neutronics"]
    print(f"    changed to point kinetics and re-resolved:")
    print(f"      neutronics domains {neutronics}")
    print(f"      engines {engines(flow.study)}")
    plan = g4compile.compile_study(flow.study, flow.spec())
    print(f"      wired {plan.wired()}; problems {plan.problems[:3]}")
    both = [e.id for e in flow.study.engine_uses if "k_eff" in e.produces]
    print(f"      k_eff is written by the point-kinetics domain and by: "
          f"{both or 'no engine'}")


attempt("2. an engine a method brought in, after the method is changed",
        adopted_then_replaced)


# ---------------------------------------------------------------------------
# 3. A heat method pinned on the fuel beside the pinned finite-element engine
# ---------------------------------------------------------------------------

def two_writers_of_the_fuel():
    data = json.load(open(STUDY, encoding="utf-8"))
    data["model"]["regions"]["Fuel"]["fixed_temperature"] = False
    study = g4study.Study.from_dict(data)
    study.domains.append(g4study.Domain("heat", "lumped", where=["Fuel"],
                                        pinned=True))
    spec = g4regions.SystemSpec.from_dict(data["model"])
    study.resolve(g4catalog.SystemView(spec))
    print(f"    domains {[(d.id, d.where) for d in study.domains]}")
    print(f"    engines {engines(study)}")
    print(f"    notes {study.notes[:3]}; open {[(o.quantity, o.where) for o in study.open]}")
    plan = g4compile.compile_study(study, spec)
    print(f"    wired {plan.wired()}; problems {plan.problems}")
    for line in wires_into(plan, lambda c: "temperature" in c.dst_port
                           or c.dst.startswith("reduce")):
        print(f"    {line}")


attempt("3. a pinned heat method and the pinned meshfem on one body",
        two_writers_of_the_fuel)


# ---------------------------------------------------------------------------
# 4. Opened, saved and reopened the app's way
# ---------------------------------------------------------------------------

def differences(a, b, path=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append(f"{path}/{k}: added {json.dumps(b[k])[:60]}")
            elif k not in b:
                out.append(f"{path}/{k}: dropped {json.dumps(a[k])[:60]}")
            else:
                out += differences(a[k], b[k], f"{path}/{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += differences(x, y, f"{path}[{i}]")
    elif a != b:
        out.append(f"{path}: {json.dumps(a)[:50]} -> {json.dumps(b)[:50]}")
    return out


def round_trip():
    for path in [STUDY, os.path.join(ROOT, "examples", "engines",
                                     "godiva_study.json")]:
        flow = opened(path)
        out = os.path.join(tempfile.mkdtemp(), "saved.json")
        flow.study.save(out, flow.spec())
        found = differences(json.load(open(path, encoding="utf-8")),
                            json.load(open(out, encoding="utf-8")))
        print(f"    {os.path.basename(path)}: {len(found)} difference(s) "
              f"{found[:4]}")
        again = opened(out)
        print(f"      reopened on page {again.current!r}, engines "
              f"{engines(again.study)}")


attempt("4. open, save, reopen", round_trip)


# ---------------------------------------------------------------------------
# 5. Opened from another folder
# ---------------------------------------------------------------------------

def from_elsewhere():
    here = os.getcwd()
    os.chdir(tempfile.mkdtemp())
    try:
        study = g4study.Study.load(STUDY)
        if hasattr(study.engine_uses[0], "regions"):
            print(f"    bodies each engine claims: "
                  f"{[(e.id, e.regions(['Fuel', 'Clad'])) for e in study.engine_uses]}")
        plan = g4compile.compile_study(study, study.spec())
        print(f"    wired {plan.wired()}; problems {[p[:110] for p in plan.problems]}")
    finally:
        os.chdir(here)


attempt("5. opened with the working directory somewhere else", from_elsewhere)


# ---------------------------------------------------------------------------
# 6. Every engine example, re-resolved
# ---------------------------------------------------------------------------

def every_example():
    for path in sorted(glob.glob(os.path.join(ROOT, "examples", "engines",
                                              "*study*.json"))):
        saved = [(e.id, e.usage, tuple(e.produces))
                 for e in g4study.Study.load(path).engine_uses]
        flow = opened(path)
        flow.study.resolve(flow.view())
        kept = [(e.id, e.usage, tuple(e.produces))
                for e in flow.study.engine_uses]
        extra = kept[len(saved):]
        changed = [(a, b) for a, b in zip(saved, kept) if a != b]
        verdict = "as saved" if kept == saved else \
            f"extra {extra} changed {changed}" if kept[:len(saved)] != saved \
            or extra else "as saved"
        if kept[:len(saved)] != saved:
            verdict = f"LOST OR CHANGED: saved {saved}, now {kept}"
        print(f"    {os.path.basename(path):26s} {verdict}")


attempt("6. every engine example, opened and re-resolved", every_example)


# ---------------------------------------------------------------------------
# 7. An engine's usage set on the review page, then any re-resolve
# ---------------------------------------------------------------------------

def usage_then_resolve():
    data = json.load(open(os.path.join(ROOT, "studies", "01_msr.json"),
                          encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    spec = study.spec()
    for domain in study.domains:
        if domain.capability == "neutronics":
            domain.method, domain.pinned = "monte_carlo", True
    study.resolve(g4catalog.SystemView(spec))
    use = study.engine_uses[0]
    # What `SystemFlow._change_method` does with the usage dialog's answer:
    # before bfc45ff it set usage and params; from bfc45ff it also pins.
    use.usage = "precompute"
    use.params = {"config": "examples/engines/godiva.json"}
    source = open(os.path.join(ROOT, "g4interview.py"), encoding="utf-8").read()
    engine_branch = source.split("def _change_method", 1)[1].split(
        "isinstance(target, g4study.EngineUse):", 1)[1].split("        else:", 1)[0]
    if "pinned = True" in engine_branch:
        use.pinned = True
    shown = [(e.id, e.usage, e.params, getattr(e, "pinned", "-"))
             for e in study.engine_uses]
    print(f"    after the usage dialog:    {shown}")
    study.resolve(g4catalog.SystemView(spec))     # any later change does this
    shown = [(e.id, e.usage, e.params, getattr(e, "pinned", "-"))
             for e in study.engine_uses]
    print(f"    after the next re-resolve: {shown}")


attempt("7. an engine's usage set on the review page, then a re-resolve (F3)",
        usage_then_resolve)


# ---------------------------------------------------------------------------
# Round 2 (against bfc45ff)
# 8. A method that wants an engine at another usage, beside a pinned use
# ---------------------------------------------------------------------------

def depletion_beside_study_28():
    data = json.load(open(STUDY, encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    study.domains.append(g4study.Domain("depletion", "mc_depletion",
                                        where=["Fuel"], pinned=True))
    spec = g4regions.SystemSpec.from_dict(data["model"])
    study.resolve(g4catalog.SystemView(spec))
    print("    study 28 + depletion by mc_depletion (OpenMC, usage 'post'):")
    for use in study.engine_uses:
        print(f"      {use.id:28s} usage {use.usage:10s} produces {use.produces} "
              f"pinned {getattr(use, 'pinned', '-')}")


attempt("8. a post-mode method beside study 28's pinned precompute OpenMC",
        depletion_beside_study_28)


# ---------------------------------------------------------------------------
# 9. Two engines that write one quantity on one body
# ---------------------------------------------------------------------------

def two_engines_one_temperature(how):
    data = json.load(open(STUDY, encoding="utf-8"))
    data["model"]["regions"]["Fuel"]["fixed_temperature"] = False
    if how == "a second engine in the file":
        data["engines"].append({
            "engine": "analytic", "usage": "precompute",
            "produces": ["temperature"], "pinned": True,
            "params": {"formulas": {"temperature": "1000.0"}, "where": ["Fuel"]}})
    study = g4study.Study.from_dict(data)
    if how == "heat by CalculiX (the review page: add heat, change method)":
        study.domains.append(g4study.Domain("heat", "fem", where=["Fuel"],
                                            pinned=True))
    spec = g4regions.SystemSpec.from_dict(data["model"])
    study.resolve(g4catalog.SystemView(spec))
    writers = [e.id for e in study.engine_uses if "temperature" in e.produces]
    print(f"    engines writing temperature: {writers}")
    plan = g4compile.compile_study(study, spec)
    print(f"    wired {plan.wired()}; problems {[p[:120] for p in plan.problems[:2]]}")
    for line in wires_into(plan, lambda c: c.dst.startswith("engine_openmc")
                           and "temperature" in c.dst_port):
        print(f"    {line}")


for how in ("a second engine in the file",
            "heat by CalculiX (the review page: add heat, change method)"):
    attempt(f"9. two writers of the fuel's temperature: {how}",
            lambda h=how: two_engines_one_temperature(h))


# ---------------------------------------------------------------------------
# Round 3 (against d8fd326)
# 10-11. Two writers of an amount - heat - on one body
# ---------------------------------------------------------------------------

def study_28_plus(domain):
    data = json.load(open(STUDY, encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    study.domains.append(domain)
    spec = g4regions.SystemSpec.from_dict(data["model"])
    study.resolve(g4catalog.SystemView(spec))
    plan = g4compile.compile_study(study, spec)
    heat = [(e.id, e.usage) for e in study.engine_uses if "heat_source" in e.produces]
    print(f"    engines producing heat_source: {heat}")
    print(f"    wired {plan.wired()}; problems {[p[:140] for p in plan.problems[:2]]}")
    into_meshfem = wires_into(plan, lambda c: c.dst.startswith("engine_meshfem")
                              and c.dst_port.startswith("heat_source"))
    print("    what meshfem reads its heat from:")
    for line in into_meshfem:
        print(f"      {line}")
    for name, block in plan.model.blocks.items():
        if not name.startswith("engine_") or "meshfem" in name:
            continue
        if block.output_spec("heat_source@Fuel") is None:
            continue
        out = [c for c in plan.model.connections
               if c.src == name and c.src_port.startswith("heat_source")]
        print(f"    {name}'s heat_source goes to: "
              f"{[f'{c.dst}.{c.dst_port}' for c in out] or 'no wire'}")


attempt("10. study 28 + Geant4's heating on the fuel (radiation_field by "
        "geant4_live): two engines heat one body",
        lambda: study_28_plus(g4study.Domain(
            "radiation_field", "geant4_live", where=["Fuel"], pinned=True)))

attempt("11. study 28 + a heat load in the model on the fuel "
        "(heat_load by profile, 1 kW)",
        lambda: study_28_plus(g4study.Domain(
            "heat_load", "profile", where=["Fuel"], pinned=True,
            params={"shape": "constant", "value": 1000.0, "baseline": 1000.0})))


# ---------------------------------------------------------------------------
# 12-13. An engine a method adopted, then edited on the review page
# ---------------------------------------------------------------------------

def edited_then(action):
    data = json.load(open(os.path.join(ROOT, "studies", "01_msr.json"),
                          encoding="utf-8"))
    study = g4study.Study.from_dict(data)
    spec = study.spec()
    neutronics = next(d for d in study.domains if d.capability == "neutronics")
    neutronics.method, neutronics.pinned = "monte_carlo", True
    study.resolve(g4catalog.SystemView(spec))
    use = study.engine_uses[0]
    print(f"    adopted: {use.id} usage {use.usage} adopted_by "
          f"{getattr(use, 'adopted_by', '-')!r}")
    if action == "usage":
        # The usage dialog on the review page: a new usage, and the edit pins.
        use.usage, use.pinned = "precompute", True
        use.params = {"config": "examples/engines/godiva.json"}
    else:
        # The usage dialog answered with nothing changed ("Use this way").
        use.pinned = True
        neutronics.method = "point_kinetics"
    study.resolve(g4catalog.SystemView(spec))
    print(f"    after the {'usage edit' if action == 'usage' else 'switch to point kinetics'}"
          f" and a re-resolve: "
          f"{[(e.id, e.usage, e.pinned, getattr(e, 'adopted_by', '-')) for e in study.engine_uses]}"
          f"; neutronics {neutronics.method}")
    plan = g4compile.compile_study(study, spec)
    print(f"    wired {plan.wired()}; ready {plan.ready()}; problems "
          f"{[p[:160] for p in plan.problems[:2]]}")


attempt("12. a method's own engine, its usage edited on the review page: "
        "does the study still compile?", lambda: edited_then("usage"))
attempt("13. a method's own engine, pinned by the dialog, then the method "
        "switched away: does the engine go?", lambda: edited_then("switch"))

print("\nDONE")
