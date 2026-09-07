"""Every engine example, held to the standard a person opening it expects.

The `check_*.py` scripts drive an adapter directly. That proves a bridge works
and proves nothing about whether the same case can be opened in the app and
run, which is the only way anybody actually uses it. The gap is real: a study
can compile with a body whose radius is spelled with a name the geometry does
not know, because nothing has asked the body how big it is yet.

So this opens every saved study under examples/engines the way `Open study`
does and asks four things of it:

  it compiles                its wiring resolves, every engine input is supplied
  its bodies have a size     the shape parameters are ones the geometry knows
  it agrees with its solver  the body and the connection describe one object
  it says where it stands    runnable here, or unavailable with a reason

The fourth is reported, never asserted. Whether OpenMC is installed is a fact
about this machine; whether the study is wired correctly is a fact about the
repository, and a test that conflates them fails for the wrong reason on a
laptop with no Linux runtime.

Nothing here runs a solver. `examples/engines/make_studies.py` writes these
files; this is the check that they stay honest.
"""

import glob
import json
import os

import g4compile
import g4study

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXAMPLES = os.path.join(ROOT, "examples", "engines")

CHECKS = []
STANDING = []


def check(claim, ok, detail=""):
    CHECKS.append((claim, bool(ok), detail))
    return ok


def connection_for(use):
    """The solver connection a use names, as a dict, or None."""
    config = (use.params or {}).get("config")
    if not config:
        return None, ""
    path = os.path.join(ROOT, config)
    if not os.path.exists(path):
        return None, config
    with open(path, encoding="utf-8") as fh:
        return json.load(fh), config


files = sorted(glob.glob(os.path.join(EXAMPLES, "*_study.json")))
check("there are engine example studies to check", files,
      "%d found" % len(files))

for path in files:
    name = os.path.basename(path)
    try:
        study = g4study.Study.load(path)
        spec = study.spec()
    except Exception as problem:
        check("%s opens" % name, False,
              "%s: %s" % (type(problem).__name__, problem))
        continue
    check("%s opens" % name, True)

    try:
        plan = g4compile.compile_study(study, spec)
    except Exception as problem:
        check("%s compiles" % name, False,
              "%s: %s" % (type(problem).__name__, problem))
        continue
    # `wired`, not `ready`: whether OpenMC is installed is a fact about this
    # machine, and a suite that asserts it fails for the wrong reason on a
    # laptop with no Linux runtime.
    check("%s is wired" % name, plan.wired(), "; ".join(plan.problems))
    if not plan.wired():
        continue
    # The compiler has already asked, and asking an adapter again can cost
    # another subprocess probe.
    if plan.unavailable:
        for missing in plan.unavailable:
            STANDING.append((name, "", False, missing))
    else:
        engines = ", ".join(sorted(b.adapter.ID for b in plan.engines.values()))
        STANDING.append((name, engines or "no engine", True, ""))

    # A body whose shape parameters the geometry does not recognise survives
    # compilation untouched. Asking for its size is what makes that a failure.
    for region_name, region in spec.regions.items():
        try:
            volume, mass = region.volume_m3(), region.mass_kg()
        except Exception as problem:
            check("%s: %s has a size" % (name, region_name), False,
                  "%s: %s" % (type(problem).__name__, problem))
            continue
        check("%s: %s has a size" % (name, region_name),
              volume > 0 and mass > 0,
              "%.6g m3, %.6g kg" % (volume, mass))

    # An engine that normalises over a volume it is told separately can be
    # wrong by exactly that factor without anything complaining.
    for use in study.engine_uses:
        connection, config = connection_for(use)
        if not config:
            continue        # a formula-backed engine has no case to point at
        if connection is None:
            check("%s: connection %s exists" % (name, config), False,
                  "no file at that path")
            continue
        check("%s: connection %s exists" % (name, os.path.basename(config)), True)
        stated = (connection.get("depletion") or {}).get("volume_cm3")
        if stated is None:
            continue
        for region_name in connection.get("where") or []:
            region = spec.regions.get(region_name)
            if region is None:
                continue
            ours = region.volume_m3() * 1e6
            check("%s: %s matches the depleted volume" % (name, region_name),
                  abs(ours - stated) / stated <= 1e-3,
                  "body %.6g cm3, connection %.6g cm3" % (ours, stated))


print("every engine example, opened the way the app opens it")
print()
bad = 0
for claim, ok, detail in CHECKS:
    if not ok:
        bad += 1
        print("   BAD  %-58s %s" % (claim, detail))
print("   %d checks across %d example studies" % (len(CHECKS) - bad, len(files)))
print()
print("   where each one stands on this machine:")
for name, engine, usable, why in STANDING:
    state = "runnable here" if usable else "not runnable here: " + why
    print("   %-30s %-9s %s" % (name, engine, state[:70]))
print()
print("ALL WIRED" if not bad else "%d did not" % bad)
raise SystemExit(1 if bad else 0)
