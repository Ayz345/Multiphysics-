"""
What a person wants to see about a goal (B2.form): one number, its course
over time, how it is spread through the part, or everything the run
computes. The run always keeps everything it computes; this decides what the
answer shows first.

Stored in the study's own `outputs` list as `{"goal": <goal ref>, "show":
[...]}`: every one of the 55 shipped files holds `"outputs": []`, and the
core reads nothing from it - Study.from_dict copies it verbatim
(`list(data.get("outputs", []))`, g4study l.2865) and Study.to_dict writes it
back (l.2843) - so it round-trips, travels in the run's study.json snapshot
and in the saved run's study, and an entry this service did not write is
kept as it is.
"""

from .texts import app

FORMS = ("number", "over_time", "through_part", "everything")
DEFAULT = ["number"]


def _entries(study):
    return [e for e in (study.outputs or []) if isinstance(e, dict) and "goal" in e and "show" in e]


def stated(study, ref):
    return any(e["goal"] == ref for e in _entries(study))


def forms_of(study, ref):
    """The forms chosen for goal `ref`; ["number"] where none is stated."""
    for entry in _entries(study):
        if entry["goal"] == ref:
            show = [f for f in entry["show"] if f in FORMS] if isinstance(entry["show"], list) else []
            return show or list(DEFAULT)
    return list(DEFAULT)


def set_forms(study, ref, show):
    kept = [e for e in (study.outputs or []) if not (isinstance(e, dict) and e.get("goal") == ref)]
    study.outputs = kept + [{"goal": ref, "show": list(show)}]


def drop(study, ref):
    study.outputs = [e for e in (study.outputs or []) if not (isinstance(e, dict) and e.get("goal") == ref)]


def options(global_quantity=False):
    out = []
    for form in FORMS:
        entry = {"id": form, "label": app(f"B2.form.{form}"), "help": app(f"B2.form.{form}.help")}
        if form == "through_part" and global_quantity:
            entry["available"] = False
            entry["why_not"] = app("B2.form.through_part.global")
        out.append(entry)
    return out


def labels(show):
    return [app(f"B2.form.{f}.short") for f in show]


def field_outputs(plan):
    """(quantity, body) -> the signals the compiled model publishes that are
    more than one number for a body (a profile or values on a mesh): each
    block's output ports whose rank is not scalar - what
    g4system.SystemModel records as fields (`_profile_outputs`, l.3258-3268)."""
    import g4viz
    out = {}
    model = getattr(plan, "model", None)
    for name, block in (getattr(model, "blocks", None) or {}).items():
        try:
            specs = block.output_specs()
        except Exception:
            continue
        for spec in specs:
            if spec.rank == "scalar":
                continue
            signal = f"{name}.{spec.name}"
            _b, quantity, _rank, body = g4viz.read_signal(signal)
            out.setdefault((quantity, body), []).append(signal)
    return out
