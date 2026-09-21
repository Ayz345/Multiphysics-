"""
repro_stage6b_review2.py - probes for round 2 on stage 6b, milestone 1
(commit b7cc4f6, the resolution of problems_stage6b.md; parent 8029392).
Prints what the code does; a refusal is an outcome; nothing asserts. No
solver, no display.

    python tests/repro_stage6b_review2.py            every probe
    python tests/repro_stage6b_review2.py Q1 Q2      only those

Round 1's own probes, tests/repro_stage6b.py, are the acceptance; these look
where the fixes did not have to go. Q4 reads the model step's refusals by the
object the error carries rather than by their words (round 1's N4 labels read
words that begin "SystemError: <method>", and the resolution's begin
"NeedsInput:" or "Unfit:"). Findings: problems_stage6b_review2.md.
"""

import os
import re
import sys
import time
import traceback
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (ROOT, HERE):
    if folder not in sys.path:
        sys.path.insert(0, folder)
os.chdir(ROOT)

import g4catalog            # noqa: E402
import g4compile            # noqa: E402
import g4domain             # noqa: E402
import g4study              # noqa: E402
import g4system             # noqa: E402
import repro_stage6b as r1  # noqa: E402

say, short, opened, goal, path_of = r1.say, r1.short, r1.opened, r1.goal, r1.path_of


def step(study, spec):
    """The compile's model step, read by object: None, or (kind, words,
    the study's record the refusing domain was built from, or None)."""
    made = []
    try:
        try:
            built, _missing = g4compile._domains_for(study, made)
        except TypeError:
            built, _missing = g4compile._domains_for(study)
        if not built and study.engine_uses:
            built = [g4domain.SpeciesInventory()]
        if not built:
            return ("nothing", "nothing in it can be computed", None)
        system = g4system.System("probe")
        coupled = g4domain.CoupledModel("model", spec, built)
        system.add(coupled)
        coupled.configure()
    except Exception as error:
        domain = getattr(error, "domain", None)
        record = next((entry for obj, entry in made if obj is domain), None)
        return (type(error).__name__, str(error), record)
    return None


def said(result):
    if result is None:
        return "the model step takes it"
    kind, words, record = result
    whose = ("" if record is None else
             f" [{record.capability}.{record.method}{list(record.where)}"
             f"{' kept' if record.kept() else ''}]")
    return f"{kind}{whose}: {short(words, 150)}"


def touching(view, body):
    """The bodies that share a face with `body`, as the system states them -
    `SystemView.interfaces`, (a, b, area, distance), read as
    `ContactElastic1D.pairs` reads the model's: a face of some area."""
    out = set()
    for a, b, area, _distance in getattr(view, "interfaces", None) or []:
        if area > 0 and body in (a, b):
            out.add(b if a == body else a)
    return sorted(out)


# ---------------------------------------------------------------------------
def give(study, view, body, words):
    """Give the input a NeedsInput refusal asks for, the way a person would -
    an edit on the review page, which makes what they edited theirs
    (`pinned`). Returns what was given, or None where these words are not
    one of the four kinds this probe knows."""
    if "name both bodies here" in words:
        contact = next((d for d in study.domains if d.capability == "contact"),
                       None)
        partners = touching(view, body)
        if contact is None or not partners:
            return None
        contact.where = [body] + partners
        contact.pinned = True
        return f"its partner named ({', '.join(partners)})"
    if "Set cooled_face" in words:
        stack = next((d for d in study.domains if d.capability == "heat"
                      and d.method == "stack_1d"
                      and (not d.where or body in d.where)), None)
        if stack is None:
            return None
        stack.params["cooled_face"] = "front"
        stack.pinned = True
        return "cooled_face = front on the body's stack"
    if "list at least one nuclide" in words:
        chain = next((d for d in study.domains
                      if d.capability == "depletion"), None)
        if chain is None:
            return None
        chain.params["nuclides"] = "Cs137 = 30.08 y"
        chain.params["initial"] = "Cs137 = 1e12"
        chain.pinned = True
        return "a nuclide listed"
    if "State conductor_length" in words:
        joule = next((d for d in study.domains
                      if d.capability == "joule_heating"), None)
        if joule is None:
            return None
        joule.params["conductor_length"] = 0.1
        joule.pinned = True
        return "conductor_length = 0.1 m"
    return None


def Q1():
    say("\nQ1  every input the model step asks of the resolver's own choice, "
        "over every goal a person could add (round 1's N4 corpus): the input "
        "given, as a person would give it, and what the same step then says")
    counted = Counter()
    shown = Counter()
    started = time.time()
    for path in r1.every_file():
        name = os.path.basename(path)
        probe, _spec, probe_view = opened(path)
        for body in probe_view.names():
            for quantity in r1.producible(probe, probe_view, body):
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                first = step(study, spec)
                if (first is None or first[0] != "NeedsInput"
                        or first[2] is None or first[2].kept()):
                    continue
                before = said(first)
                given = give(study, view, body, first[1])
                if given is None:
                    counted[("input not given by this probe", "")] += 1
                    continue
                then = step(study, spec)
                what = given.split(" (")[0]
                counted[(what, then[0] if then else "takes it")] += 1
                if shown[what] < 2:
                    shown[what] += 1
                    say(f"  {name} {quantity}@{body}:")
                    say(f"      first: {before}")
                    say(f"      {given}: {said(then)}")
    say(f"  {time.time() - started:.0f} s; (the input given, what the same "
        f"step then says): count")
    for (what, outcome), count in counted.most_common():
        say(f"    {count:5d}  {what} -> {outcome}")


def split_prone(study, view, body):
    """The quantities whose methods round 1's N4 saw set aside - where a
    capability could be split between bodies."""
    for quantity in ("stress_vm", "current_crowding", "species_flux",
                     "reaction_rate", "rate_ratio", "energy_in",
                     "composition_spread", "recession_rate"):
        if g4catalog.quantity(quantity) and study._candidates(quantity, body,
                                                              view):
            yield quantity


def per_body(study, capability_of):
    out = {}
    for domain in study.domains:
        if domain.capability == capability_of:
            for where in domain.where or ["*"]:
                out[where] = domain.method
    return out


def Q2():
    say("\nQ2  one quantity asked of every body at once, in the bodies' order "
        "and in reverse, against each body asked alone: does a body land on "
        "a method it is not recommended when alone, or on another in the "
        "other order?")
    import reopen_sweep
    counted = Counter()
    shown = 0
    started = time.time()
    for path in r1.every_file():
        name = os.path.basename(path)
        probe, _spec, probe_view = opened(path)
        bodies = list(probe_view.names())
        if len(bodies) < 2:
            continue
        quantities = sorted({q for b in bodies
                             for q in split_prone(probe, probe_view, b)})
        for quantity in quantities:
            askable = [b for b in bodies
                       if probe._candidates(quantity, b, probe_view)
                       and not reopen_sweep.owner_of(probe, quantity, b,
                                                     probe_view)]
            if len(askable) < 2:
                continue
            capability = g4catalog.providers_of(quantity)[0][0].id
            got = {}
            for label, order in (("forward", askable),
                                 ("reverse", list(reversed(askable)))):
                study, spec, view = opened(path)
                for body in order:
                    goal(study, quantity, body)
                study.resolve(view)
                got[label] = (per_body(study, capability), step(study, spec),
                              [n for n in study.notes
                               if "computed separately" in n])
            alone = {}
            for body in askable:
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                alone[body] = per_body(study, capability).get(body)
            counted["cases"] += 1
            forward, reverse = got["forward"], got["reverse"]
            if forward[0] != reverse[0]:
                counted["order changes a body's method"] += 1
                if shown < 6:
                    shown += 1
                    say(f"  {name} {quantity} on {askable}: forward "
                        f"{forward[0]} / reverse {reverse[0]}")
            off = {b: (forward[0].get(b), alone[b]) for b in askable
                   if alone[b] and forward[0].get(b) not in (None, alone[b])}
            if off:
                counted["a body not on its method alone"] += 1
                if shown < 12:
                    shown += 1
                    say(f"  {name} {quantity}: {off} (together, alone); "
                        f"step {said(forward[1])}")
            if forward[2]:
                counted["split said"] += 1
            if forward[1] is not None:
                counted[f"refused together: {forward[1][0]}"] += 1
                say(f"  {name} {quantity} on {askable}, together: "
                    f"{said(forward[1])}")
                say(f"      each alone: {alone}; together: {forward[0]}")
    say(f"  {dict(counted)} in {time.time() - started:.0f} s")


def Q3():
    say("\nQ3  a yield margin asked as a goal of a body whose material has no "
        "yield strength (study 07's electrolyte states constrained_1d)")
    for name, body in (("07_solid_state", "Electrolyte"),):
        study, spec, view = opened(path_of(name))
        goal(study, "yield_margin", body)
        study.resolve(view)
        say(f"  {name} yield_margin@{body}: "
            f"{r1.domains(study, 'thermal_stress')}; {r1.compiled(study, spec)}")
        asked = [o for o in study.open if o.quantity == "yield_margin"]
        say(f"      questions on it: "
            f"{[(o.where, o.blocking, o.answered()) for o in asked]}")
        say(f"      notes naming it: "
            f"{[short(n, 160) for n in study.notes if 'yield' in n.lower()]}")
        try:
            print("      runs to:", r1.run_signals(study, body,
                                                   ("yield_margin", "stress_vm")))
        except Exception as error:
            say(f"      run: {type(error).__name__}: {short(error)}")


def Q4():
    say("\nQ4  round 1's N4, read by object: every goal a person could add, "
        "one at a time, on every body; what the model step still refuses, by "
        "its kind and whose record it is")
    rows, started = {}, time.time()
    for path in r1.every_file():
        name = os.path.basename(path)
        probe, _spec, probe_view = opened(path)
        for body in probe_view.names():
            for quantity in r1.producible(probe, probe_view, body):
                study, spec, view = opened(path)
                goal(study, quantity, body)
                study.resolve(view)
                rows[f"{name} {quantity}@{body}"] = step(study, spec)
    refused = {k: v for k, v in rows.items() if v is not None}
    say(f"  {len(rows)} goals in {time.time() - started:.0f} s; the model step "
        f"refuses {len(refused)}")
    groups = Counter()
    example = {}
    for key, (kind, words, record) in refused.items():
        whose = ("nobody's" if record is None else
                 "the file's or the user's" if record.kept() else
                 "the resolver's")
        group = (kind, whose, re.sub(r"\b[A-Z][A-Za-z0-9_]*\b", "X",
                                     words)[:80])
        groups[group] += 1
        example.setdefault(group, key)
    for (kind, whose, words), count in groups.most_common():
        say(f"    {count:5d}  {kind:11s} [{whose}] {words}")
        say(f"           e.g. {example[(kind, whose, words)]}")


def Q5():
    say("\nQ5  a split over five bodies: study 06's cells and barriers, the "
        "gradient's check made to refuse (Unfit) in CellB and BarrierAB only, "
        "stress asked of all five in three orders, then resolved twice and "
        "saved, reopened, resolved and saved")
    import json
    import tempfile
    from unittest.mock import patch
    import g4mech
    refused_in = {"CellB", "BarrierAB"}

    def check(self, model):
        for region in self.regions(model):
            if region.name in refused_in:
                raise g4system.Unfit(f"{self.ID} in {region.name}: refused by "
                                     f"the probe", region=region.name)
    bodies = ["CellA", "CellB", "CellC", "BarrierAB", "BarrierBC"]
    orders = {"forward": bodies, "reverse": list(reversed(bodies)),
              "refused first": ["BarrierAB", "CellB", "CellC", "CellA",
                                "BarrierBC"]}
    folder = tempfile.mkdtemp(prefix="repro_stage6b_r2_")
    with patch.object(g4mech.ThermalStressGradient, "check", check):
        for label, order in orders.items():
            study, spec, view = opened(path_of("06_battery_runaway"))
            for body in order:
                goal(study, "stress_vm", body)
            study.resolve(view)
            stress = [(d.method, list(d.where)) for d in study.domains
                      if d.capability == "thermal_stress"]
            splits = [n for n in study.notes if "computed separately" in n]
            first = (json.dumps(study.to_dict(), sort_keys=True),
                     list(study.notes))
            study.resolve(view)
            twice = (json.dumps(study.to_dict(), sort_keys=True),
                     list(study.notes))
            target = os.path.join(folder, f"q5_{label.replace(' ', '_')}.json")
            study.save(target, spec)
            with open(target, encoding="utf-8") as handle:
                saved = handle.read()
            again = g4study.Study.load(target)
            again.resolve(g4catalog.SystemView(again.spec()))
            again.save(target, spec)
            with open(target, encoding="utf-8") as handle:
                resaved = handle.read()
            say(f"  {label}: {stress}")
            say(f"      step: {said(step(study, spec))}; split notes "
                f"{len(splits)}; twice is once {first == twice}; saved again "
                f"the same {saved == resaved}")
            for note in splits[:2]:
                say(f"      note: {short(note, 170)}")


PROBES = {"Q1": Q1, "Q2": Q2, "Q3": Q3, "Q4": Q4, "Q5": Q5}


def main(argv):
    say(f"repro_stage6b_review2 on {ROOT}")
    for name in [a for a in argv if a in PROBES] or list(PROBES):
        try:
            PROBES[name]()
        except Exception:
            say(f"  {name} stopped:\n" + traceback.format_exc())


if __name__ == "__main__":
    main(sys.argv[1:])
