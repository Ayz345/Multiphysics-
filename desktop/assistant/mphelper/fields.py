"""Which card fields a tool call writes, as the service's field paths
(`<row id>/<field id>`, protocol_assistant.md "Source marks"). The loop
counts refusals per field with these; the host's lock names the field it
refused with the same function, so both sides speak of one field one way.

Every edit tool writes at least one path: a call that names no field of its
own (`effect.add` with no parts, a removal) is `call:<tool>`, so a refused
call of any edit is counted and never resent. Nothing here raises on a value
of the wrong type: a model may send anything, and the loop must survive it.
"""

EDIT_TOOLS = ("part.add", "part.step_add", "part.step_set", "part.step_remove", "part.edit", "part.add_layer", "part.remove", "part.material", "part.property",
              "contact.set", "effect.add", "effect.set", "effect.remove", "study.set_sentence", "study.set_kind",
              "goal.add", "goal.set", "goal.drop", "question.answer", "model.rigor", "phenomenon.add",
              "phenomenon.set", "phenomenon.remove", "solver.add", "solver.set", "solver.remove", "link.set")
READ_TOOLS = ("thought.digest", "study.checkup", "catalog.search", "assistant.check_stated",
              "assistant.check_material")
HELPER_TOOLS = ("ask_person", "redirect")
EFFECT_TIME = ("start", "lasts", "every", "outside", "until", "tau", "points")
STUDY_KEYS = {"type": "kind", "duration": "duration", "vary": "vary", "tries": "tries", "have": "have"}
PART_KEYS = ("size", "material", "temperature", "position", "mother", "place", "layers", "shape")
SOLVER_KEYS = ("kind", "engine", "usage", "produces", "needs", "formulas", "path", "parts", "params")
# a new row's fields are counted under its own name AND under `<kind>:new`, so a renamed retry is the same field
STEP_KEYS = ("size", "position", "place", "pattern", "op", "through", "name")
NEW_ROWS = {"part.add": "part", "part.step_add": "step", "effect.add": "effect", "goal.add": "goal", "solver.add": "solver",
            "phenomenon.add": "phenomenon"}


def _d(value):
    return value if isinstance(value, dict) else {}


def _l(value):
    return value if isinstance(value, list) else []


def _s(value):
    return value if isinstance(value, str) else ("?" if value is None else str(value)[:40])


def _strip(eid, prefix):
    eid = _s(eid)
    return eid[len(prefix):] if eid.startswith(prefix) else eid


def written(tool, params):
    """[(field path, the value written)] for one call; empty for a read; `call:<tool>` for an edit that
    names no field."""
    p = _d(params)
    out = []
    if tool == "part.add":
        row = f"part:{_s(p.get('name'))}"
        for key in PART_KEYS:
            if key in p:
                out.append((f"{row}/{key}", p[key]))
    elif tool in ("part.step_add", "part.step_set"):
        row = f"step:{_s(p.get('name') if tool == 'part.step_add' else p.get('step'))}"
        for key in STEP_KEYS:
            if key in p:
                out.append((f"{row}/{key}", p[key]))
    elif tool == "part.step_remove":
        out.append((f"step:{_s(p.get('step'))}/remove", True))
    elif tool == "part.edit":
        row = f"part:{_s(p.get('part'))}"
        for key, value in _d(p.get("changes")).items():
            out.append((f"{row}/{_s(key)}", value))
        if "place" in p:
            out.append((f"{row}/place", p["place"]))
    elif tool == "part.add_layer":
        out.append((f"part:{_s(p.get('part'))}/thickness", p.get("thickness")))
    elif tool == "part.material":
        for part in _l(p.get("parts")):
            out.append((f"part:{_s(part)}/material", p.get("choice")))
    elif tool == "part.property":
        out.append((f"part:{_s(p.get('part'))}/property:{_s(p.get('name'))}", p.get("value")))
    elif tool == "contact.set":
        between = "|".join(_s(x) for x in _l(p.get("between")))
        out.append((f"contacts/contact:{between}", p.get("resistance")))
    elif tool == "effect.set":
        row = f"effect:{_strip(p.get('effect'), 'effect:')}"
        for key, value in _d(p.get("amounts")).items():
            out.append((f"{row}/{_s(key)}", value))
        time = _d(p.get("time"))
        if "shape" in time:
            out.append((f"{row}/shape", time["shape"]))
        for key in EFFECT_TIME:
            if key in time:
                out.append((f"{row}/{key}", time[key]))
        if "where" in p:
            out.append((f"{row}/where", p["where"]))
    elif tool == "effect.add":
        if p.get("parts"):
            out.append(("effect:new/parts", p["parts"]))
        if p.get("sub"):
            out.append(("effect:new/sub", p["sub"]))
    elif tool == "study.set_kind":
        for key, fid in STUDY_KEYS.items():
            if key in p:
                out.append((f"study/{fid}", p[key]))
    elif tool == "goal.add":
        if "quantity" in p:
            out.append(("goal:new/quantity", p["quantity"]))
    elif tool == "goal.set":
        row = f"goal:{_strip(p.get('goal'), 'goal:')}"
        for key in ("quantity", "where", "which", "when", "limit", "forms"):
            if key in p:
                out.append((f"{row}/{key}", p[key]))
    elif tool == "question.answer":
        out.append((f"{_s(p.get('row'))}/value", p.get("value")))
    elif tool in ("phenomenon.add", "phenomenon.set"):
        row = (f"phenomenon:{_s(p.get('capability'))}" if tool == "phenomenon.add" else _s(p.get("row")))
        for key, value in _d(p.get("params")).items():
            out.append((f"{row}/{_s(key)}", value))
        for key in ("method", "parts", "level"):
            if p.get(key) is not None:
                out.append((f"{row}/{key}", p[key]))
    elif tool == "solver.add":
        for key in SOLVER_KEYS:
            if key in p:
                out.append((f"solver:new/{key}", p[key]))
    elif tool == "solver.set":
        for key, value in _d(p.get("params")).items():
            out.append((f"{_s(p.get('row'))}/{_s(key)}", value))
    elif tool == "link.set":
        for key in ("coupling", "iters", "tol", "relax"):
            if key in p:
                out.append((f"links/{key}", p[key]))
    elif tool == "model.rigor":
        out.append(("model/rigor", p.get("rigor")))
    elif tool == "study.set_sentence":
        out.append(("sentence/text", p.get("text")))
    elif tool == "part.remove":
        out.append((f"part:{_s(p.get('part'))}/remove", True))
    elif tool == "effect.remove":
        out.append((f"effect:{_strip(p.get('effect'), 'effect:')}/remove", True))
    elif tool == "goal.drop":
        out.append((f"goal:{_strip(p.get('goal'), 'goal:')}/remove", True))
    elif tool in ("phenomenon.remove", "solver.remove"):
        out.append((f"{_s(p.get('row'))}/remove", True))
    if not out and tool in EDIT_TOOLS:
        out.append((f"call:{tool}", None))
    return out


def counted(tool, params):
    """The paths a refusal of this call counts against: its own, plus `<kind>:new/<key>` for a new row (a
    renamed part.add is the same attempt)."""
    paths = [path for path, _v in written(tool, params)]
    kind = NEW_ROWS.get(tool)
    if kind:
        for path in list(paths):
            if not path.startswith(f"{kind}:new/") and "/" in path and not path.startswith("call:"):
                paths.append(f"{kind}:new/{path.rsplit('/', 1)[1]}")
    return paths


def is_new(path):
    return path.split("/", 1)[0].endswith(":new") or path.startswith("call:")


def source_of(params, path):
    """The source one field of a call carries: `sources` by field id, else `source`, else None."""
    p = _d(params)
    fid = path.rsplit("/", 1)[-1]
    sources = _d(p.get("sources"))
    for key in (fid, fid.split(":", 1)[-1]):
        if key in sources:
            return sources[key]
    return p.get("source")


def quote_of(params, path):
    """The person's words a stated field is quoted from (`quotes` by field id or by the whole path)."""
    quotes = _d(_d(params).get("quotes"))
    fid = path.rsplit("/", 1)[-1]
    for key in (path, fid, fid.split(":", 1)[-1]):
        if isinstance(quotes.get(key), str):
            return quotes[key]
    return quotes.get("*") if isinstance(quotes.get("*"), str) else None
