"""Every study file, opened the way the app opens them.

Writing a file is not the same as being able to open it, and a study that
opens is not the same as one that runs. These load each file from disk exactly
as `Open study` does, check that everything the scenario set survived the round
trip, compile it, and run enough of it to see a number move.

What this is really guarding is the join between two formats. A study names
bodies and a model holds them; if either half loses something in the writing -
a mixture, a motion, a constant on a method - the file still opens and the
answer is quietly different. So what is compared is the object that went in
against the object that came out.
"""

import glob
import math
import os

import g4compile
import g4regions
import g4study

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STUDIES = os.path.join(ROOT, "studies")

CHECKS = []


def check(claim, ok, detail=""):
    CHECKS.append((claim, bool(ok), detail))
    return ok


def plain(value):
    """
    A value with its container type forgotten.

    JSON has lists and no tuples, so a schedule written as a list of `(t,
    value)` pairs comes back as a list of two-element lists. The numbers are
    identical and everything downstream unpacks either - so comparing the
    container would be comparing the storage format rather than the study.
    """
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    return value


def finite(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return True                 # not a number to begin with, so no NaN


def describe_domains(study):
    return {(d.capability, d.method): plain(d.params) for d in study.domains}


def describe_engines(study):
    return [(e.engine, e.usage, e.tag, tuple(e.produces), plain(e.params),
             e.pinned) for e in study.engine_uses]


def describe_spec(spec):
    """Everything about a model that a round trip could quietly lose."""
    out = {"reactions": (spec.reactions or "").strip(),
           "transients": sorted(spec.transients or []),
           "g_values": dict(spec.g_values or {}),
           "diffusivity": dict(spec.diffusivity or {}),
           "regions": {}}
    for region in spec.region_list():
        if not region.mixture:
            continue
        out["regions"][region.name] = {
            "temperature": round(region.temperature, 6),
            "fixed": region.fixed_temperature,
            "chemistry": region.chemistry,
            "damage": region.damage,
            "components": sorted(
                (getattr(m, "name", m), round(float(a), 9))
                for m, a in region.mixture.components),
            "motions": [(m.target, m.expression) for m in region.motions],
        }
    return out


files = sorted(glob.glob(os.path.join(STUDIES, "*.json")))
check("the study files are there", len(files) == 29,
      "%d files in studies/" % len(files))

# The run count said before a bound study is the executor's: _bound runs the
# 2^d corners of its inputs' ranges, not `samples` (stage B5's later item
# G-9: study 25 said 100 runs and made 4).
bound = g4study.Study.load(os.path.join(STUDIES, "25_bound_farm.json"))
check("25_bound_farm.json says the runs its corners take",
      bound.run_count() == 2 ** len(bound.vary) == 4,
      "it says %d runs for %d inputs varied" % (bound.run_count(), len(bound.vary)))

# The index's heading counts its table: "<n> systems, and <m> other ways to
# ask", n + m the rows, and the export writes that same heading (stage B5's
# later items, R-692 and R-731: it said 26 while the table held 29).
WORDS = {"twenty": 20, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def counted(word):
    return sum(WORDS.get(part, 0) for part in word.lower().split("-"))


import re  # noqa: E402

with open(os.path.join(STUDIES, "README.md"), encoding="utf-8") as handle:
    index = handle.read().splitlines()
heading = re.match(r"# (\S+) systems, and (\S+) other ways to ask$", index[0])
rows = [line for line in index if re.match(r"\| \d+ \| ", line)]
with open(os.path.join(ROOT, "scenarios", "export_studies.py"), encoding="utf-8") as handle:
    exported = handle.read()
check("the index's heading counts its table's rows",
      heading is not None and counted(heading.group(1)) + counted(heading.group(2)) == len(rows),
      "%r over %d rows" % (index[0], len(rows)))
check("the export writes the index's heading", '"%s",' % index[0] in exported, index[0])
compiled_only = []

rebuilt = 0
for path in files:
    name = os.path.basename(path)

    # -- open it the way the app does -------------------------------------
    try:
        study = g4study.Study.load(path)
        spec = study.spec()
    except Exception as problem:
        check("%s opens" % name, False,
              "%s: %s" % (type(problem).__name__, problem))
        continue

    if not check("%s carries its own system" % name, spec is not None):
        continue

    # -- and everything the scenario set is still there -------------------
    import importlib
    import sys
    if os.path.join(ROOT, "scenarios") not in sys.path:
        sys.path.insert(0, os.path.join(ROOT, "scenarios"))
    number = int(name.split("_", 1)[0])
    module = next(m for m in importlib.import_module("export_studies").SYSTEMS
                  if m[0] == number)
    # Some scenarios hand back a third thing they worked out on the way -
    # a metal temperature, a litre count - which is theirs, not the study's.
    source = importlib.import_module(module[1])
    # A scenario that poses several kinds of question builds its files through
    # `for_export`, and comparing against plain `build` would be comparing the
    # file against something that was never written.
    maker = getattr(source, "for_export", None) or source.build
    made = maker(*module[2])
    original, original_spec = made[0], made[1]

    same_engines = describe_engines(study) == describe_engines(original)
    check("%s keeps the solvers it names and every setting on them" % name,
          same_engines,
          "" if same_engines else "engine uses differ after the round trip")
    same_domains = describe_domains(study) == describe_domains(original)
    same_model = describe_spec(spec) == describe_spec(original_spec)
    check("%s keeps its methods and every constant on them" % name,
          same_domains,
          "" if same_domains else "domains differ after the round trip")
    check("%s keeps its matter, reactions and motions" % name, same_model,
          "" if same_model else "the model differs after the round trip")

    same_goals = ([(g.quantity, tuple(g.where), g.against) for g in study.goals]
                  == [(g.quantity, tuple(g.where), g.against)
                      for g in original.goals])
    same_loads = ([(l.load, tuple(l.where), l.amount()) for l in study.loads]
                  == [(l.load, tuple(l.where), l.amount())
                      for l in original.loads])
    check("%s keeps its goals and loads" % name, same_goals and same_loads)

    # -- and it compiles and runs -----------------------------------------
    # Shortened: what is being checked is that the file is runnable, not the
    # physics - the scenarios do that, over their own full clocks.
    span = float(study.schedule.get("t_end", 3600.0))
    study.schedule["t_end"] = min(span, 20.0 * float(study.schedule.get("dt", 60.0)))
    try:
        plan = g4compile.compile_study(study, spec)
    except Exception as problem:
        check("%s compiles" % name, False,
              "%s: %s" % (type(problem).__name__, problem))
        continue
    # A study that names external solvers is wired here and run by the solver
    # tier, which knows whether they are installed: this tier never needs
    # them. Decided by what the study is, not by its number.
    if study.engine_uses:
        if check("%s is wired" % name, plan.wired(),
                 "; ".join(plan.problems[:2])):
            compiled_only.append(name)
        continue
    if not check("%s compiles" % name, plan.ready(),
                 "; ".join(plan.problems[:2])):
        continue

    try:
        result = plan.run()
    except Exception as problem:
        check("%s runs" % name, False,
              "%s: %s" % (type(problem).__name__, problem))
        continue

    moving = 0
    for signal in result.data:
        series = result.series(signal)
        if series and max(series) - min(series) > 0:
            moving += 1
    check("%s runs and something moves" % name, moving > 0,
          "%d of %d signals move" % (moving, len(result.data)))
    # And every signal is a number in every sample. A port declared and never
    # written reads NaN throughout, which no bounds check sees: study 07
    # recorded its electrolyte's yield margin so, with no yield strength
    # behind it, from when it shipped until stage 6b (M1's second review, R2;
    # Gate's condition that it cannot ship again unnoticed).
    not_numbers = [signal for signal in result.data
                   if not all(finite(v) for v in result.series(signal))]
    check("%s records a number in every sample" % name, not not_numbers,
          "not a number: " + ", ".join(not_numbers[:4]))
    rebuilt += 1


print("every study file, opened the way the app opens them")
print()
bad = 0
for claim, ok, detail in CHECKS:
    if not ok:
        bad += 1
        print("   BAD  %-56s %s" % (claim, detail))
passed = len(CHECKS) - bad
print("   %d checks, %d files opened, compiled and ran" % (passed, rebuilt))
for name in compiled_only:
    print("   %s names external solvers: opened, kept and wired here, and "
          "run by tests/run_engines.py" % name)
print()
print("ALL OPEN AND RUN" if not bad else "%d did not" % bad)
raise SystemExit(1 if bad else 0)
