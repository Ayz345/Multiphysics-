"""
Probes for the extra round on J1 (stage 5d, commit 5a9c0d8): a question a file
records is kept as stated content (`Study._keep_questions`), `self.open` comes
back in the file's order, and what the mixture supplies is listed as `system`
for every body a domain reads it in.

Prints, never asserts, keeps running when something refuses. No solver.

    python tests/repro_stage5d_review5.py
"""

import os
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for folder in (ROOT, os.path.join(ROOT, "tests")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import reopen_sweep as sweep        # noqa: E402
import g4catalog                    # noqa: E402
import g4study                      # noqa: E402


def say(*parts):
    print(*parts, flush=True)


def base(path):
    return os.path.basename(path)


def made_and_reloaded(path):
    """A study made from its questions, saved, and read back."""
    made = sweep.stripped(path)
    made.resolve(g4catalog.SystemView(made.spec()))
    target = os.path.join(tempfile.mkdtemp(), base(path))
    made.save(target, made.spec())
    back = g4study.Study.load(target)
    return back, g4catalog.SystemView(back.spec())


def unanswered(study):
    return [o for o in study.open if not o.answered()]


def add_domain(study, capability, method, where):
    spec = g4catalog.capability(capability).method(method)
    study.domains.append(g4study.Domain(
        capability=capability, method=method, where=where,
        params={p.name: p.default for p in spec.params},
        why="you asked for it", pinned=True))


# ---------------------------------------------------------------------------
# T1  A question that goes is named - once
# ---------------------------------------------------------------------------
def t1_named_once(files):
    """The file's question records a provisional choice (heat_load for
    heat_source, say). The user replaces that choice: the provisional domain is
    removed and another producer of the quantity is put in the body. The
    question should go, named in that resolve, and not again in the next."""
    say("T1  the choice a question records is replaced by another producer: named once?")
    shown = 0
    for path in files:
        try:
            back, view = made_and_reloaded(path)
            back.resolve(view)
            target = None
            for hole in unanswered(back):
                if not hole.provisional or hole.where in ("", g4study.GLOBAL):
                    continue
                chosen_cap = hole.provisional.split("/")[0]
                others = [(c.id, m.id) for c in g4catalog.CAPABILITIES for m in c.methods
                          if c.id != chosen_cap and m.ready() and not m.engine
                          and hole.quantity in list(m.provides or c.provides)
                          and back.domain(c.id) is None]
                if others:
                    target = (hole, chosen_cap, others[0])
                    break
            if target is None:
                continue
            hole, chosen_cap, (cap_id, method_id) = target
            back.domains = [d for d in back.domains if d.capability != chosen_cap]
            add_domain(back, cap_id, method_id, [hole.where])
            back.resolve(view)
            first = [n for n in back.notes if n.startswith(f"{hole.quantity} in {hole.where} was a question")]
            still = any(o.quantity == hole.quantity and o.where == hole.where for o in unanswered(back))
            back.resolve(view)
            second = [n for n in back.notes if n.startswith(f"{hole.quantity} in {hole.where} was a question")]
            say(f"  {base(path):24s} {hole.quantity}@{hole.where}: {chosen_cap} replaced by {cap_id}/{method_id}: "
                f"question still there: {still}; named in that resolve: {len(first)}; in the next: {len(second)}")
            shown += 1
            if shown >= 6:
                break
        except Exception as error:
            say(f"  {base(path):24s} raised {type(error).__name__}: {error}")
    if not shown:
        say("  no file has a provisional question whose quantity another built method produces")


# ---------------------------------------------------------------------------
# T2  The provisional domain's method is switched (Coder's question 1)
# ---------------------------------------------------------------------------
def t2_method_switched(files):
    say("\nT2  the domain a question is provisional for is switched to another method")
    shown = 0
    for path in files:
        try:
            back, view = made_and_reloaded(path)
            back.resolve(view)
            for hole in unanswered(back):
                if not hole.provisional:
                    continue
                cap_id, _, method_id = hole.provisional.partition("/")
                domain = back.domain(cap_id)
                cap = g4catalog.capability(cap_id)
                others = [m for m in (cap.methods if cap else []) if m.id != method_id and m.ready()
                          and hole.quantity in list(m.provides or cap.provides)]
                if domain is None or not others:
                    continue
                domain.method, domain.pinned = others[0].id, True
                back.resolve(view)
                kept = [o for o in unanswered(back)
                        if (o.quantity, o.where) == (hole.quantity, hole.where)]
                say(f"  {base(path):24s} {hole.quantity}@{hole.where}: {cap_id} {method_id} -> {others[0].id}; "
                    f"question kept: {bool(kept)}; it still says provisional = "
                    f"{kept[0].provisional if kept else '-'!r}; offers: "
                    f"{[f'{c}/{m}' for c, m, _l in (kept[0].options if kept else [])][:3]}")
                shown += 1
                break
            if shown >= 4:
                break
        except Exception as error:
            say(f"  {base(path):24s} raised {type(error).__name__}: {error}")
    if not shown:
        say("  no provisional domain here has a second built method producing the quantity")


# ---------------------------------------------------------------------------
# T3  A quantity the mixture supplies AND a domain produces
# ---------------------------------------------------------------------------
def t3_mixture_or_domain(files):
    """`material_state/local_mixture` provides conductivity; heat reads it. The
    account of where heat's conductivity comes from, with that domain stated."""
    say("\nT3  conductivity, with a domain in the study that produces it: who the account names")
    path = next((p for p in files if base(p).startswith("17_")), files[0])
    try:
        cap = g4catalog.capability("material_state")
        method = cap.method("local_mixture") if cap else None
        if method is None or not method.ready():
            say("  material_state/local_mixture is not built here")
            return
        study = g4study.Study.load(path)
        view = g4catalog.SystemView(study.spec())
        heat = study.domain("heat")
        bodies = heat.where or [r.name for r in view.filled()]
        add_domain(study, "material_state", "local_mixture", bodies[:1])
        study.resolve(view)
        rows = [(c.quantity, c.source, c.target, c.where) for c in study.couplings
                if c.quantity == "conductivity"]
        say(f"  {base(path)}: material_state on {bodies[:1]}; couplings for conductivity: {rows[:4]}")
        got = sweep.compiled(study, study.spec())
        say(f"  compiles: {got.get('wired', got.get('error'))}")
    except Exception as error:
        say(f"  raised {type(error).__name__}: {error}")
        traceback.print_exc()


# ---------------------------------------------------------------------------
# T4  The order of `open`, and an answered record beside unanswered ones
# ---------------------------------------------------------------------------
def t4_order_and_answers(files):
    say("\nT4  one question answered with a number, saved, loaded, resolved, saved: same bytes?")
    same = differ = none = 0
    for path in files:
        try:
            back, view = made_and_reloaded(path)
            back.resolve(view)
            holes = [o for o in unanswered(back) if o.kind != "choice"] or unanswered(back)
            if not holes:
                none += 1
                continue
            hole = holes[-1]                      # the last one: order is what is probed
            hole.answer = "none" if hole.kind == "choice" else 2.5
            back.resolve(view)
            first = os.path.join(tempfile.mkdtemp(), base(path))
            back.save(first, back.spec())
            again = g4study.Study.load(first)
            again.resolve(g4catalog.SystemView(again.spec()))
            second = os.path.join(tempfile.mkdtemp(), base(path))
            again.save(second, again.spec())
            with open(first, "rb") as a, open(second, "rb") as b:
                identical = a.read() == b.read()
            same += identical
            differ += not identical
            if not identical and differ <= 4:
                diffs = sweep.differences(sweep.read(first), sweep.read(second))
                say(f"  {base(path):24s} {hole.quantity}@{hole.where} <- {hole.answer}: "
                    f"{sweep.short('; '.join(map(str, diffs[:3])))}")
        except Exception as error:
            differ += 1
            say(f"  {base(path):24s} raised {type(error).__name__}: {error}")
    say(f"  the same file: {same}; differ: {differ}; no question to answer: {none}")


def main(argv):
    studies = os.path.join(ROOT, "studies")
    engines = os.path.join(ROOT, "examples", "engines")
    files = ([os.path.join(studies, n) for n in sorted(os.listdir(studies)) if n.endswith(".json")]
             + [os.path.join(engines, n) for n in sorted(os.listdir(engines))
                if "study" in n and n.endswith(".json")])
    for probe in (t1_named_once, t2_method_switched, t3_mixture_or_domain, t4_order_and_answers):
        try:
            probe(files)
        except Exception as error:
            say(f"stopped: {type(error).__name__}: {error}")
            traceback.print_exc()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
