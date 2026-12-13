"""
The assistant's ground: what a
model-free service gives an assistant that uses the cards' own edits.

  - source marks: every field's source (stated, catalogue, proposed,
    confirmed, default, estimate, waiting, file), kept in the interview state
    as the type only; row marks, the flow's pending counts, study.confirm;
  - a turn: study.snapshot / snapshot_summary / restore, in memory only;
  - the check-up: model-free findings, blocking first;
  - the model loop's reads: thought.digest, catalog.search, assistant.ask,
    assistant.tools (generated from EDIT_PARAMS, the same table the RPC checks
    a thought edit's parameter names against);
  - the "stated" checks: assistant.check_stated (the core's own g4autofill
    functions first, then a small closed reader) and assistant.check_material.

No model, no network: nothing here calls out, and nothing the person writes
in a direction is kept or logged (the text of a check is the call's own).
"""

import copy
import json
import re

from . import core, effects as fx, forms, geometry
from .session import ServiceError
from .texts import TEXTS, app
from .words import Num, Word, say, word

SOURCES = ("stated", "catalogue", "proposed", "confirmed", "default", "estimate", "waiting", "file")
EDIT_SOURCES = ("stated", "catalogue", "proposed")
KEPT = ("stated", "catalogue", "proposed", "confirmed", "default", "waiting", "rule")
NEAR_M = 0.5e-3            # neighbours closer than this but not touching are "almost touching"
SNAPSHOTS = 8


def _j(value):
    return json.dumps(value, sort_keys=True, default=str)


# ---------------------------------------------------------------------------
# field paths and their values
# ---------------------------------------------------------------------------

def card_of(row_id):
    head = str(row_id).split(":", 1)[0].split("/", 1)[0]
    return {"part": "system", "contacts": "system", "effect": "effects", "goal": "question", "study": "question",
            "sentence": "question", "solver": "model", "links": "model", "rigor": "model",
            "question": "model"}.get(head, "system")


def field_values(session):
    """{<row id>/<field id>: value as JSON} for every field an edit can write,
    from the session's own data (no card is built)."""
    from . import modelcard
    out = {}
    study = session.study
    for b in geometry.scene(session)["bodies"]:
        r = f"part:{b['name']}"
        matter = b.get("matter") or {}
        out.update({f"{r}/name": b["name"], f"{r}/shape": b.get("shape"),
                    f"{r}/size": {"size": b.get("size"), "unit": b.get("unit")},
                    f"{r}/position": b.get("position"), f"{r}/mother": b.get("mother"),
                    f"{r}/temperature": None if b.get("temperature_K") is None else round(b["temperature_K"], 9),
                    f"{r}/material": (matter.get("named_material") or matter.get("label") or matter.get("components")
                                      if matter else ("empty" if b.get("emptied") else None)),
                    f"{r}/turn": b.get("rotation"), f"{r}/repeat": b.get("repeat")})
        if matter:
            out[f"{r}/density"] = matter.get("density_g_cm3")
        if session.placements.get(b["name"]):
            out[f"{r}/place"] = session.placements[b["name"]]
        if (b.get("part") or {}).get("made"):
            # a part made of others: each piece's size and position is a field of its own
            from . import cadpart
            _i, volume = geometry._description_of(session.spec, b.get("edit_name") or b["name"])
            recipe = cadpart.recipe_of(volume) or {"operands": []}
            out[f"{r}/op"] = recipe.get("op")
            for piece in recipe["operands"]:
                here = "of" if piece["role"] == "of" else f"with.{piece['index'] - 1}"
                out[f"{r}/{here}.size"] = {"size": piece["size"], "unit": piece["unit"], "shape": piece["shape"]}
                out[f"{r}/{here}.position"] = piece["position"]
    for pair, value in (session.contact_resistance or {}).items():
        out[f"contacts/contact:{pair}"] = value
    for e in session.effects or []:
        if e.get("assumed"):
            continue
        r = f"effect:{e['id']}"
        for name, amount in (e.get("amounts") or {}).items():
            out[f"{r}/{name}"] = amount
        out[f"{r}/parts"] = e.get("where")
        if e.get("sub"):
            out[f"{r}/sub"] = e["sub"]
        time = e.get("time") or {}
        for name, value in time.items():
            out[f"{r}/{name}"] = value
    for goal in study.goals:
        ref = session.goal_ref(goal)
        r = f"goal:{ref}"
        out.update({f"{r}/quantity": goal.quantity, f"{r}/where": list(goal.where), f"{r}/which": goal.reduce,
                    f"{r}/when": session.goal_time.get(ref, "peak"),
                    f"{r}/limit": {"limit": goal.limit, "against": goal.against},
                    f"{r}/forms": forms.forms_of(study, ref)})
    out.update({"study/kind": study.study_type, "study/duration": study.schedule.get("t_end"),
                "study/tries": study.samples, "study/vary": [v.to_dict() for v in study.vary],
                "study/have": [h.to_dict() for h in study.have], "rigor/rigor": study.rigor})
    for index, d in modelcard.shown_domains(session):
        r = modelcard.domain_row_id(session, index)
        out[f"{r}/level"] = d.method
        out[f"{r}/parts"] = list(d.where)
        for name, value in (d.params or {}).items():
            out[f"{r}/{name}"] = value
    for use in study.engine_uses:
        for name, value in (use.params or {}).items():
            out[f"solver:{use.id}/{name}"] = value
    for key in ("coupling", "coupling_iters", "coupling_tol", "coupling_relax"):
        if key in study.schedule:
            out[f"links/{key}"] = study.schedule[key]
    return {k: _j(v) for k, v in out.items()}


# what a parameter of an edit writes, by field id
GIVEN = {"place": ("position", "place"), "choice": ("material",), "type": ("kind",), "iters": ("coupling_iters",),
         "tol": ("coupling_tol",), "relax": ("coupling_relax",), "coupling": ("coupling",),
         "layers": ("size",), "thickness": ("size",), "inner": ("size", "inner"), "where": ("parts", "where"),
         "parts": ("parts", "material"), "unit": ("size",), "pos_unit": ("position",), "value": ("value",),
         "rigor": ("rigor",), "level": ("level",), "kind": ("kind",)}
NOT_FIELDS = {"open", "dry_run", "source", "sources", "effect", "goal", "row", "part", "between", "all_instances",
              "capability", "method", "engine", "usage", "text"}


def target_rows(params):
    """The rows an edit addresses by name (a field it names there is marked
    even when its value stays the same: a proposal of the default value)."""
    out = set()
    if params.get("part"):
        out.add(f"part:{params['part']}")
    for p in params.get("parts") or ():
        if isinstance(p, str):
            out.add(f"part:{p}")
    if params.get("effect"):
        out.add(f"effect:{params['effect']}")
    if params.get("goal"):
        out.add(f"goal:{params['goal']}")
    if params.get("row"):
        out.add(str(params["row"]))
    if any(k in params for k in ("type", "duration", "tries", "vary", "have")):
        out.add("study")
    if params.get("rigor"):
        out.add("rigor")
    if any(k in params for k in ("coupling", "iters", "tol", "relax")):
        out.add("links")
    return out


def given_fields(params):
    """The field ids an edit's parameters write (its `changes`, `amounts`,
    `time` and `params` opened one level)."""
    out = set()
    for name, value in (params or {}).items():
        if name in NOT_FIELDS:
            continue
        if name in ("changes", "amounts", "params") and isinstance(value, dict):
            for inner in value:
                out.update(GIVEN.get(inner, (inner,)))
            continue
        if name == "time" and isinstance(value, dict):
            out.update(value)
            out.add("shape")
            continue
        if name == "name" and isinstance(params.get("name"), str) and "capability" in params:
            continue
        if name in ("resistance",) and params.get("between"):
            out.add("contact:" + "|".join(sorted(params["between"])))
            continue
        if name == "name" and "part" in params and "value" in params:
            out.add(f"property:{value}")
            continue
        out.update(GIVEN.get(name, (name,)))
    return out


def record(session, before, source, sources, given, targets=()):
    """After an edit: the fields it wrote take the edit's source (the
    person's: stated); a new row's fields nobody gave are defaults; a field
    whose row is gone loses its mark. A cascade (a field the edit did not
    name changing with it) keeps its own mark."""
    after = field_values(session)
    rows_before = {p.rsplit("/", 1)[0] for p in before}
    sources = sources or {}
    for path, value in after.items():
        row, fid = path.rsplit("/", 1)
        new_row = row not in rows_before
        named = fid in given or fid in sources
        if not new_row and (not named or (before.get(path) == value and row not in targets)):
            continue          # a cascade, or a row the edit did not address
        if new_row and not named:
            session.sources.setdefault(path, "default")     # a renamed row keeps its moved marks
            continue
        session.sources[path] = sources.get(fid) or source or "stated"
    for path in list(session.sources):
        if path not in after:
            del session.sources[path]


def rename(session, old, new):
    for path in list(session.sources):
        if path.startswith(f"part:{old}/"):
            session.sources[f"part:{new}/" + path.split("/", 1)[1]] = session.sources.pop(path)
    if old in session.placements:
        session.placements[new] = session.placements.pop(old)
    if old in session.part_steps:
        session.part_steps[new] = session.part_steps.pop(old)
    for rel in session.placements.values():
        if rel.get("against") == old:
            rel["against"] = new


def field_source(session, path):
    if path in session.sources:
        return session.sources[path]
    if session.from_file or session.reopened_draft:
        return "file"
    return "default"


def waiting_parts(session):
    return sorted({p.split("/", 1)[0][5:] for p, s in session.sources.items()
                   if s == "waiting" and p.startswith("part:") and p.endswith("/size")})


def _library_names():
    import g4molecule
    return {m.name for m in g4molecule.MATERIALS}


def estimated_parts(session):
    """Parts whose material is not the library's and whose conductivity or
    specific heat is still a mixing estimate: kept until values are stated."""
    names = _library_names()
    out = []
    for b in geometry.scene(session)["bodies"]:
        matter = b.get("matter") or {}
        if matter and matter.get("label") not in names:
            tiers = [p.get("tier") for p in geometry.properties(session, b["name"], ["conductivity", "specific_heat"])]
            if "mixed" in tiers or not tiers:
                out.append(b["name"])
    return out


PART_FIELD = {"temperature": "part.field.start", "inner": "part.field.hollow", "place": "part.field.place"}
EFFECT_FIELD = {"power": "effect.amount.heating", "temperature": "effect.amount.held", "rate": "effect.amount.dose",
                "flux": "effect.amount.neutron_flux", "load": "effect.amount.mechanical",
                "sub": "effect.amount.mechanical.sub", "parts": "effect.section.where",
                "where": "effect.section.where", "shape": "effect.section.time", "points": "time.field.table"}
GOAL_FIELD = {"forms": "goal.field.form"}
STUDY_FIELD = {"kind": "study.section.kind", "duration": "study.field.duration", "vary": "study.vary.label",
               "tries": "study.tries"}


def field_label(row, fid):
    """A field's name as the card's own label (a Text with its key), or None
    where the card has none: the panel never shows a raw field id (Batch 2, 4)."""
    head = str(row).split(":", 1)[0]
    candidates = []
    if head == "part":
        candidates = [PART_FIELD.get(fid), f"part.field.{fid}"]
    elif head == "effect":
        candidates = [EFFECT_FIELD.get(fid), f"effect.amount.{fid}", f"time.field.{fid}", f"effect.amount.{fid}"]
    elif head == "goal":
        candidates = [GOAL_FIELD.get(fid), f"goal.field.{fid}"]
    elif head == "study":
        candidates = [STUDY_FIELD.get(fid)]
    elif head == "contacts":
        candidates = ["contacts.name"]
    elif head == "rigor":
        candidates = ["model.rigor.label"]
    elif head == "solver":
        candidates = [f"model.field.{fid}", f"model.lead.{fid}"]
    elif head == "links":
        candidates = [f"model.loop.field.{fid.replace('coupling_', '')}", "model.loop.field.coupling"]
    for key in candidates:
        if key and key in TEXTS:
            return app(key)
    return None


def field_word(row, fid):
    """The field's name as a Word: its key where the card has one, else its
    id said as an id (raw: true in the args)."""
    label = field_label(row, fid)
    if label is not None:
        return Word(label["text"], key=label.get("key"), id=fid)
    return Word(fid, id=fid, args={"raw": True})


def value_word(session, path, raw=None):
    """A field's value for a sentence: a Num (a number with its unit) or a
    Word, or None where it does not say itself in a few words."""
    row, fid = path.rsplit("/", 1)
    if raw is None:
        raw = field_values(session).get(path)
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if isinstance(value, dict) and "value" in value and isinstance(value.get("value"), (int, float)):
        return Num(value["value"], value.get("unit") or "")
    if row.startswith("part:") and fid == "temperature" and isinstance(value, (int, float)):
        return Num(round(float(value) - 273.15, 6), "C")
    if fid == "duration" and isinstance(value, (int, float)):
        from . import units
        unit = units.best_time_unit(float(value))
        return Num(float(value) / units.TIME[unit], unit)
    if fid == "size" and isinstance(value, dict) and isinstance(value.get("size"), dict):
        dims = [v for v in value["size"].values() if isinstance(v, (int, float))]
        from .words import fmt
        return Word(" × ".join(fmt(v) for v in dims) + " " + str(value.get("unit") or ""), id="size")
    if fid == "place" and isinstance(value, dict) and value.get("against"):
        face = app(f"face.{value.get('face')}")["text"] if f"face.{value.get('face')}" in TEXTS else value.get("face")
        return Word(f"{value['against']}, {face}", id=value.get("face"), args={"against": value["against"]})
    if fid == "position" and isinstance(value, dict) and all(isinstance(value.get(k), (int, float)) for k in "xyz"):
        from .words import fmt
        return Word(" · ".join(fmt(value[k]) for k in "xyz") + " " + str(value.get("unit") or ""), id="position")
    if isinstance(value, dict) and isinstance(value.get("parts"), list) and value["parts"]:
        return Word(", ".join(str(p) for p in value["parts"]))
    if isinstance(value, str):
        return Word(value, id=value)
    if isinstance(value, list) and all(isinstance(v, str) for v in value) and value:
        return Word(", ".join(value))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return Num(value, "")
    return None


def proposed_text(session, path):
    """"20 °C proposed": the value with its unit and the field's keyed name."""
    row, fid = path.rsplit("/", 1)
    value = value_word(session, path)
    if isinstance(value, Num):
        return say("assistant.mark.proposed.value", value=value, field=field_word(row, fid))
    if value is not None:
        return say("assistant.mark.proposed.word", value=value, field=field_word(row, fid))
    return say("assistant.mark.proposed.field", field=field_word(row, fid))


def row_marks(session, row_id, derived_waiting=0, estimates=0):
    mine = {p: s for p, s in session.sources.items() if p.rsplit("/", 1)[0] == row_id}
    proposed = [p for p, s in mine.items() if s == "proposed"]
    waiting = [p for p, s in mine.items() if s == "waiting"]
    n_wait = len(waiting) + derived_waiting
    out = {"action": "waiting" if n_wait else "proposed" if proposed else None, "waiting": n_wait,
           "proposed": len(proposed), "defaults": len([s for s in mine.values() if s == "default"]),
           "estimates": estimates, "text": None}
    if n_wait:
        out["text"] = app("assistant.mark.waiting")
    elif len(proposed) == 1:
        out["text"] = proposed_text(session, proposed[0])
    elif proposed:
        out["text"] = app("assistant.mark.proposed", count=len(proposed))
    return out


def decorate(session, card):
    """A built card with its marks: `marks` on every row, `source` on every
    field of an open row (and `assumed` only where the source is a default),
    a waiting part's line, and the contacts and effects that hang on a part
    whose size waits."""
    waits = set(waiting_parts(session))
    estimates = set(estimated_parts(session)) if card["id"] == "system" else set()
    for r in card["rows"] + card.get("pending", []):
        derived = 0
        if r["kind"] == "contacts" and waits:
            for c in r.get("contacts") or []:
                hit = bool(set(c.get("between") or []) & waits)
                c["waiting"] = hit
                derived += int(hit)
        if r["kind"] == "effect" and waits:
            where = (r.get("effect") or {}).get("where") or {}
            parts = set(where.get("parts") or ([where["part"]] if where.get("part") else []))
            derived += int(bool(parts & waits))
        name = r["id"][5:] if r["id"].startswith("part:") else None
        r["marks"] = row_marks(session, r["id"], derived,
                               estimates=int(name in estimates) if name else 0)
        if name and name in waits:
            shape = r.get("shape") or "box"
            wait_material = session.sources.get(f"{r['id']}/material") == "waiting"
            r["line"] = say(f"part.line.waiting{'.material' if wait_material else ''}",
                            shape=Word(app(f"part.shape.{shape}")["text"], key=f"part.shape.{shape}", id=shape),
                            part=name)
            r["waiting_size"] = True
        for section in ((r.get("form") or {}).get("sections") or []):
            for f in section.get("fields") or []:
                path = f"{r['id']}/{f['id']}"
                f["source"] = field_source(session, path)
                if f["source"] == "waiting" and (session.waiting_dims or {}).get(path):
                    f["waiting_dims"] = list(session.waiting_dims[path])
                if f["source"] not in ("default", "file") and f.get("assumed"):
                    f["assumed"] = False
            for layer in section.get("layers") or []:
                for f in layer.get("fields") or []:
                    f["source"] = field_source(session, f"part:{layer['part']}/{f['id']}")
    return card


def pending(session):
    """Proposals grouped by field AND value ("start temperature 20 °C on
    three cells" is one to confirm, three fields), and the fields waiting."""
    groups = {}
    values = field_values(session) if any(s == "proposed" for s in session.sources.values()) else {}
    for path, s in session.sources.items():
        if s == "proposed":
            fid = path.rsplit("/", 1)[1]
            groups.setdefault((fid, values.get(path)), []).append(path)
    fields = sum(len(v) for v in groups.values())
    return {"confirm": len(groups), "confirm_fields": fields,
            "waiting": len([s for s in session.sources.values() if s == "waiting"]),
            "groups": [{"field": f, "value": v, "paths": sorted(p)}
                       for (f, v), p in sorted(groups.items(), key=lambda kv: (kv[0][0], str(kv[0][1])))]}


def confirm(session, fields=None, all_=False):
    done = []
    for path, s in list(session.sources.items()):
        if s == "proposed" and (all_ or path in (fields or ())):
            session.sources[path] = "confirmed"
            done.append(path)
    return done


# ---------------------------------------------------------------------------
# the turn: snapshots in memory
# ---------------------------------------------------------------------------

def snapshot(session, label=None):
    from . import thoughtedit
    stack = session.snapshots
    n = (int(stack[-1]["id"][1:]) + 1) if stack else 1
    stack.append({"id": f"s{n}", "label": label or f"turn {n}", "snap": thoughtedit._snapshot(session),
                  "sources": copy.deepcopy(session.sources), "placements": copy.deepcopy(session.placements),
                  "values": field_values(session)})
    del stack[:-SNAPSHOTS]
    return {"id": f"s{n}", "label": stack[-1]["label"], "depth": len(stack), "kept": SNAPSHOTS}


def _find_snapshot(session, sid):
    for i, s in enumerate(session.snapshots):
        if s["id"] == sid:
            return i, s
    raise ServiceError("no_such_snapshot", app("assistant.no_snapshot", id=str(sid)))


def snapshot_summary(session, sid):
    _i, s = _find_snapshot(session, sid)
    now = field_values(session)
    rows_then = {p.rsplit("/", 1)[0] for p in s["values"]}
    rows_now = {p.rsplit("/", 1)[0] for p in now}
    cards = {c: {"added": [], "changed": [], "removed": [], "count": 0} for c in ("system", "effects", "question",
                                                                              "model")}
    for r in sorted(rows_now - rows_then):
        cards[card_of(r)]["added"].append(r)
    for r in sorted(rows_then - rows_now):
        cards[card_of(r)]["removed"].append(r)
    for r in sorted(rows_now & rows_then):
        if any(now.get(p) != v for p, v in s["values"].items() if p.rsplit("/", 1)[0] == r) or \
                any(p not in s["values"] for p in now if p.rsplit("/", 1)[0] == r):
            cards[card_of(r)]["changed"].append(r)
    # a placeholder the turn took away (a row nobody had stated anything on)
    # is no change a person would name (Batch 2, 6)
    then_sources = s["sources"]
    for c in cards.values():
        c["placeholders"] = [r for r in c["removed"] if r.startswith("part:") and (
            s["values"].get(f"{r}/material") in (None, "null")
            or not any(then_sources.get(p) not in (None, "default")
                       for p in s["values"] if p.rsplit("/", 1)[0] == r))]
        c["count"] = len(c["added"]) + len(c["changed"]) + len(c["removed"]) - len(c["placeholders"])
    added = {c: len(v["added"]) for c, v in cards.items()}

    def touched(card, head):
        return len([r for r in cards[card]["added"] + cards[card]["changed"] if r.startswith(head)])
    parts = touched("system", "part:")
    effects = touched("effects", "effect:")
    goals = touched("question", "goal:")
    p = pending(session)
    pieces = [app(f"assistant.turn.{name}", count=n) for name, n in
              (("parts", parts), ("effects", effects), ("goals", goals)) if n]
    waits = [app(f"assistant.turn.{name}", count=n) for name, n in
             (("proposals", p["confirm"]), ("waiting", p["waiting"])) if n]
    text = ", ".join(t["text"] for t in pieces) or app("assistant.turn.nothing")["text"]
    if waits:
        text += " · " + ", ".join(t["text"] for t in waits)
    line = say("assistant.turn.applied", items=Word(text, args={"pieces": pieces + waits}), parts=parts,
               effects=effects, goals=goals, proposals=p["confirm"], waiting=p["waiting"])
    return {"id": sid, "since": s["label"], "cards": cards, "proposals": p["confirm"], "waiting": p["waiting"],
            "line": line, "rail": {c: v["count"] for c, v in cards.items()}, "added": added}


def restore(session, sid):
    from . import thoughtedit
    i, s = _find_snapshot(session, sid)
    thoughtedit._restore(session, copy.deepcopy(s["snap"]))
    session.sources = copy.deepcopy(s["sources"])
    session.placements = copy.deepcopy(s["placements"])
    session.changed()
    del session.snapshots[i:]
    return {"restored": sid, "depth": len(session.snapshots)}


# ---------------------------------------------------------------------------
# placement against a face
# ---------------------------------------------------------------------------

FACES = {"x-": (0, -1), "x+": (0, 1), "y-": (1, -1), "y+": (1, 1), "z-": (2, -1), "z+": (2, 1),
         "end-": (2, -1), "end+": (2, 1)}


def place_centre(session, part, rel):
    """The centre (in `against`'s position unit, in its mother's frame) that
    puts `part`'s opposite face on `against`'s face, centred on it, at `gap`."""
    bodies = {b["name"]: b for b in geometry.scene(session)["bodies"]}
    against = bodies.get(rel.get("against"))
    me = bodies.get(part)
    if against is None or me is None:
        raise ServiceError("refused", say("part.place.no_part", part=str(rel.get("against"))))
    face = rel.get("face")
    if face not in FACES:
        raise ServiceError("refused", say("part.place.face", face=str(face)))
    axis, sign = FACES[face]
    for b in (against, me):
        if b["shape"] == "cad":
            # a part from a file stands where its file's origin goes; it has no centred box to lean with
            raise ServiceError("refused", say("part.place.file_part", part=b["name"]))
        if b.get("rotation"):
            raise ServiceError("refused", say("part.place.turned", part=b["name"]))
        if b["shape"] == "sphere":
            raise ServiceError("refused", say("part.place.not_flat", part=b["name"]))
        if b["shape"] == "tube" and axis != 2:
            raise ServiceError("refused", say("part.place.axis", part=b["name"]))
    if against["shape"] == "box" and face.startswith("end") or against["shape"] == "tube" and not face.startswith(
            "end") and face not in ("z-", "z+"):
        raise ServiceError("refused", say("part.place.face", face=face))
    gap = 0.0
    if rel.get("gap"):
        g = rel["gap"]
        gap = float(g.get("value") if isinstance(g, dict) else g) * units_length(
            g.get("unit") if isinstance(g, dict) else "m")
    centre = list(against["centre_m"])
    centre[axis] += sign * (against["extent_m"][axis] + gap + me["extent_m"][axis])
    mother = against.get("mother") or "World"
    origin = [0.0, 0.0, 0.0] if mother == "World" else list(bodies[mother]["centre_m"])
    unit = (against.get("position") or {}).get("unit", "cm")
    scale = units_length(unit)
    return {k: round((centre[i] - origin[i]) / scale, 12) for i, k in enumerate(("x", "y", "z"))}, unit, mother


def units_length(unit):
    from . import units
    return units.LENGTH[units.length_unit(unit or "m")]


def touching(session, a, b):
    """Whether two parts touch: the core's contacts where both hold matter
    (only those are found by it), else their faces meeting by geometry (a
    part not yet given a material is still placed exactly)."""
    if any({x, y} == {a, b} for x, y, _area, _d in fx._interfaces(session)):
        return True
    bodies = {x["name"]: x for x in geometry.scene(session)["bodies"]}
    pa, pb = bodies.get(a), bodies.get(b)
    if not pa or not pb or not pa.get("extent_m") or not pb.get("extent_m"):
        return False
    if pa.get("filled") and pb.get("filled"):
        return False
    meet, overlap = 0, 0
    for k in range(3):
        lo = max(pa["centre_m"][k] - pa["extent_m"][k], pb["centre_m"][k] - pb["extent_m"][k])
        hi = min(pa["centre_m"][k] + pa["extent_m"][k], pb["centre_m"][k] + pb["extent_m"][k])
        scale = max(pa["extent_m"][k], pb["extent_m"][k], 1e-9)
        if abs(hi - lo) <= 1e-9 * scale:
            meet += 1
        elif hi - lo > 0:
            overlap += 1
    return meet == 1 and overlap == 2


# ---------------------------------------------------------------------------
# the check-up
# ---------------------------------------------------------------------------

ROW_SECTION = {"part": "shape", "effect": "amount", "goal": "goal", "study": "kind", "contacts": "contacts",
               "solver": "level", "links": "links", "sentence": "sentence", "question": "question"}
FIELD_SECTION = {"part": {"material": "material", "same_as": "material", "density": "material", "position": "place", "mother": "place",
                          "turn": "place", "repeat": "place", "inner": "place", "place": "place"},
                 "effect": {"parts": "where", "where": "where", "shape": "time", "start": "time", "lasts": "time",
                            "every": "time", "tau": "time", "outside": "time", "until": "time", "points": "time",
                            "hydraulic_diameter": "channel", "flow_area": "channel",
                            "fluid_conductivity": "channel", "viscosity": "channel"},
                 "study": {"duration": "duration", "vary": "vary", "tries": "tries", "have": "have"}}


def field_section(row, fid):
    head = str(row).split(":", 1)[0]
    return FIELD_SECTION.get(head, {}).get(fid) or ROW_SECTION.get(head)


def row_word(session, row):
    """A row as a person names it: a part by its name, an effect by its kind
    and parts, a goal by its number, the study, the contacts."""
    head, _, rest = str(row).partition(":")
    if head == "part":
        return Word(rest, id=row)
    if head == "effect":
        e = next((x for x in session.effects or [] if x.get("id") == rest), None)
        if e is not None:
            parts = fx._parts(session, e)
            return word(say("checkup.row.effect", effect=word(app(f"effect.kind.{e['kind']}")), parts=parts))
    if head == "goal":
        refs = [session.goal_ref(g) for g in session.study.goals]
        if rest in refs:
            return word(app("goal.name", n=refs.index(rest) + 1))
    key = {"study": "study.name", "contacts": "contacts.name", "sentence": "question.sentence.label"}.get(head)
    if key:
        return word(app(key))
    return Word(row, id=row)


def _finding(fid, severity, card, row, text, **extra):
    return dict({"id": fid, "severity": severity, "card": card, "row": row, "section": None, "text": text}, **extra)


def checkup(session):
    """Model-free findings, blocks first (the compile's verdict,
    not Study.missing()'s engine line)."""
    from . import thought
    out = []
    cards = {c: thought.build_card(session, c) for c in ("system", "effects", "question", "model")}
    model_card = cards["model"]
    waits = [path for path, s in session.sources.items() if s == "waiting"]
    waiting_rows = {path.rsplit("/", 1)[0] for path in waits}
    for c, card in cards.items():
        for r in card["rows"]:
            if r["id"] in waiting_rows or str((r.get("refusal") or {}).get("key")).startswith("assistant.row.waiting"):
                continue        # one finding per fact: the waiting fields say it (Batch 2, 7)
            if r["status"] in ("needs", "refused", "blocked") and r.get("refusal"):
                out.append(_finding(f"row:{r['id']}", "blocks", c, r["id"], r["refusal"],
                                    section=(r.get("form") or {}).get("focus") or ROW_SECTION.get(r["kind"])))
    for p in model_card.get("pending") or []:
        out.append(_finding(f"question:{p['id']}", "blocks", "model", p["id"], p["name"]))
    verdict = model_card.get("verdict") or {}
    for problem in verdict.get("problems") or []:
        out.append(_finding("problem:" + str(len(out)), "blocks", "model", None, problem))
    for reason in verdict.get("reasons") or []:
        if reason.get("solver"):
            out.append(_finding(f"runs_here:{reason['solver']}", "blocks", "model", reason["solver"], reason["text"]))
    p = pending(session)
    for path in waits:
        row, fid = path.rsplit("/", 1)
        out.append(_finding(f"waiting:{path}", "blocks", card_of(row), row,
                            say("checkup.waiting", field=field_word(row, fid), row=row_word(session, row)),
                            field=fid, section=field_section(row, fid)))
    for n, group in enumerate(p["groups"], 1):
        rows = [x.rsplit("/", 1)[0] for x in group["paths"]]
        fid = group["field"]
        value = value_word(session, group["paths"][0], group.get("value"))
        name = field_word(rows[0], fid)
        text = (say("checkup.proposal.value" if isinstance(value, Num) else "checkup.proposal.word",
                    field=name, value=value, count=len(rows), rows=[row_word(session, r).text for r in rows])
                if value is not None else say("checkup.proposal", field=name, count=len(rows)))
        out.append(_finding(f"proposal:{fid}:{n}", "confirm", card_of(rows[0]), rows[0], text,
                            rows=rows, field=fid, section=field_section(rows[0], fid),
                            action={"method": "study.confirm", "params": {"fields": group["paths"]}}))
    contract = model_card.get("contract") or {}
    missing = []
    for line in contract.get("missing") or []:
        if line.get("text") not in [m.get("text") for m in missing]:
            missing.append(line)
    if missing:
        # the contract's open lines, one finding with its items (not one per line)
        out.append(_finding("contract:missing", "attention", "model", None,
                            app("checkup.contract.missing", count=len(missing)), items=missing))
    by_material = {}
    bodies = {b["name"]: b for b in geometry.scene(session)["bodies"]}
    for part in estimated_parts(session):
        matter = bodies[part].get("matter") or {}
        by_material.setdefault(matter.get("named_material") or matter.get("label") or part, []).append(part)
    for material, parts in by_material.items():
        out.append(_finding(f"estimate:{material}", "attention", "system", f"part:{parts[0]}",
                            say("checkup.estimates", material=material, parts=parts), section="material",
                            rows=[f"part:{p}" for p in parts]))
    out += geometry_findings(session)
    out += default_findings(session, cards)
    for f in out:
        # "Go" opens the row at its section: every finding with a row has one (Batch 2, 7)
        if f.get("row") and not f.get("section"):
            f["section"] = ROW_SECTION.get(str(f["row"]).split(":", 1)[0])
        if f.get("row"):
            go = {"method": "thought.card", "params": {"card": f["card"], "open": {"row": f["row"],
                                                                                  "section": f.get("section")}}}
            f["open"] = go
            if not f.get("action"):
                f["action"] = go
    order = {"blocks": 0, "confirm": 1, "attention": 2}
    out.sort(key=lambda f: order[f["severity"]])
    counts = {k: len([f for f in out if f["severity"] == k]) for k in order}
    return {"findings": out, "counts": counts,
            "line": say("checkup.line", count=len(out), blocks=counts["blocks"], confirm=counts["confirm"]),
            "verdict": {"can_run": verdict.get("can_run"), "text": verdict.get("text")},
            "run": {"proposals": p["confirm"], "waiting": p["waiting"]}}


def geometry_findings(session):
    out = []
    bodies = [b for b in geometry.scene(session)["bodies"]
              if b.get("extent_m") and not b.get("rotation") and (b.get("mother") or "World") == "World"]
    found = {frozenset((a, b)) for a, b, _area, _d in fx._interfaces(session)}
    for i, a in enumerate(bodies):
        for b in bodies[i + 1:]:
            lo = [max(a["centre_m"][k] - a["extent_m"][k], b["centre_m"][k] - b["extent_m"][k]) for k in range(3)]
            hi = [min(a["centre_m"][k] + a["extent_m"][k], b["centre_m"][k] + b["extent_m"][k]) for k in range(3)]
            span = [hi[k] - lo[k] for k in range(3)]
            pair = frozenset((a["name"], b["name"]))
            if all(s > 1e-9 for s in span) and a["shape"] == "box" and b["shape"] == "box":
                out.append(_finding(f"overlap:{a['name']}|{b['name']}", "blocks", "system", f"part:{a['name']}",
                                    say("checkup.geometry.overlap", a=a["name"], b=b["name"])))
                continue
            gaps = [k for k in range(3) if span[k] < 0]
            if len(gaps) == 1 and pair not in found and not touching(session, a["name"], b["name"]):
                gap = -span[gaps[0]]
                thinnest = min(min(a["extent_m"]), min(b["extent_m"])) * 2.0
                if 0 < gap < min(NEAR_M, 0.01 * thinnest if thinnest else NEAR_M):
                    out.append(_finding(f"near:{a['name']}|{b['name']}", "attention", "system", f"part:{a['name']}",
                                        say("checkup.geometry.near", a=a["name"], b=b["name"],
                                            gap=Num(round(gap * 1000, 6), "mm"))))
    for part, rel in (session.placements or {}).items():
        if not touching(session, part, rel.get("against")):
            out.append(_finding(f"lost_contact:{part}", "blocks", "system", f"part:{part}",
                                say("checkup.geometry.lost_contact", part=part, against=rel.get("against"))))
    return out


def default_findings(session, cards):
    out = []
    contacts = next((r for r in cards["system"]["rows"] if r["kind"] == "contacts"), None)
    perfect = [c for c in (contacts or {}).get("contacts") or [] if not c.get("resistance")]
    if perfect and not any(s for p, s in session.sources.items() if p.startswith("contacts/")):
        out.append(_finding("default:contacts", "attention", "system", "contacts",
                            app("checkup.default.contacts", count=len(perfect)),
                            action={"method": "thought.card", "params": {"card": "system", "open": {"row": "contacts"}}}))
    for b in geometry.scene(session)["bodies"]:
        if field_source(session, f"part:{b['name']}/size") == "default":
            out.append(_finding(f"default:size:{b['name']}", "attention", "system", f"part:{b['name']}",
                                say("checkup.default.size", part=b["name"]), section="shape", field="size"))
    temps = [b["name"] for b in geometry.scene(session)["bodies"]
             if field_source(session, f"part:{b['name']}/temperature") == "default" and b.get("filled")]
    if temps:
        out.append(_finding("default:temperature", "attention", "system", f"part:{temps[0]}",
                            say("checkup.default.temperature", parts=temps), rows=[f"part:{t}" for t in temps]))
    from . import thought
    for goal in session.study.goals:
        start = thought._start_value(session, goal)
        limit = goal.limit or {}
        if start is None or limit.get("value") is None or goal.quantity != "temperature":
            continue
        value_c = float(limit["value"]) - 273.15          # the core holds a temperature limit in K
        crossed = (limit.get("sense") == "not_below" and start["value"] < value_c) or             (limit.get("sense") == "not_above" and start["value"] > value_c)
        if crossed:
            ref = session.goal_ref(goal)
            out.append(_finding(f"limit_at_start:{ref}", "attention", "question", f"goal:{ref}",
                                say("checkup.limit.at_start", start=Num(start["value"], "C"),
                                    limit=Num(round(value_c, 9), "C"), sense=Word(limit.get("sense"),
                                                                                  id=limit.get("sense"))),
                                section="goal", field="limit"))
    if field_source(session, "study/duration") == "default" and session.study.needs_clock():
        out.append(_finding("default:duration", "attention", "question", "study",
                            say("checkup.default.duration", duration=Num(session.study.schedule.get("t_end", 3600),
                                                                         "s"))))
    for e in session.effects or []:
        if e.get("kind") == "fluid_cooling" and not (e.get("amounts") or {}).get("cp"):
            out.append(_finding(f"default:cp:{e['id']}", "attention", "effects", f"effect:{e['id']}",
                                say("checkup.default.cp", cp=Num(fx.CP_DEFAULT, "J/kg/K")), section="amount"))
    return out


# ---------------------------------------------------------------------------
# the model loop's reads
# ---------------------------------------------------------------------------

def _plain(t):
    return t["text"] if isinstance(t, dict) and "text" in t else t


def digest(session, card_id):
    from . import thought
    card = decorate(session, thought.build_card(session, card_id))
    rows = []
    for r in card["rows"] + card.get("pending", []):
        entry = {"id": r["id"], "kind": r["kind"], "line": _plain(r.get("line")) or _plain(r.get("name")),
                 "status": r["status"]}
        if r.get("refusal"):
            entry["refusal"] = _plain(r["refusal"])
        if r["marks"]["action"]:
            entry["mark"] = r["marks"]["action"]
        if r["kind"] == "contacts":
            entry["contacts"] = [c["between"] for c in r.get("contacts") or []]
        rows.append(entry)
    out = {"card": card_id, "complete": card["complete"], "needs": _plain(card.get("needs")), "rows": rows}
    if card.get("assumptions"):
        out["assumptions"] = [_plain(a["text"]) for a in card["assumptions"]]
    if card_id == "model":
        v = card.get("verdict") or {}
        out["verdict"] = {"can_run": v.get("can_run"), "text": _plain(v.get("text")),
                          "reasons": [_plain(x["text"]) for x in v.get("reasons") or []]}
        out["links"] = [_plain(e["line"]) for e in card.get("links") or []]
    if card_id == "system" and session.part_draft is not None:
        from . import partsteps
        out["part_draft"] = partsteps.draft_digest(session)
    p = pending(session)
    out["proposals"] = {"to_confirm": p["confirm"], "groups": [g["field"] for g in p["groups"]]}
    out["waiting"] = p["waiting"]
    return out


def search(session, kind, query, limit=12):
    from . import catalog_api
    q = str(query or "").strip().casefold()
    found = []
    if kind == "material":
        from . import starters
        # the desktop's own starter recipes first, by the words a person uses
        for st in (starters.matches(query) if q else starters.starters()):
            found.append(starters.entry(st))
        listed = catalog_api.materials(session, "")
        for m in listed["library"]:
            hit = not q or q in m["name"].casefold() or any(q in a for a in ALIASES.get(m["name"], ()))
            if hit:
                found.append({"id": m["id"], "label": {"key": None, "text": m["name"], "source": "core"},
                              "hint": m["category"]})
        for m in listed["mine"]:
            if not q or q in m["name"].casefold():
                found.append({"id": m["id"], "label": {"key": None, "text": m["name"], "source": "study"}, "hint": "mine"})
    elif kind == "substance":
        for s in catalog_api.substances_library(""):
            if not q or q in s["name"].casefold() or q in s["formula"].casefold():
                found.append({"id": s["id"], "label": {"key": None, "text": s["name"], "source": "core"},
                              "hint": s["formula"]})
    elif kind == "quantity":
        for group in catalog_api.goal_quantities(session).get("groups", []):
            for entry in group.get("quantities", []):
                name = (entry.get("name") or {}).get("text", "") if isinstance(entry.get("name"), dict) else str(
                    entry.get("name", ""))
                if entry.get("reachable", True) and (not q or q in entry["id"].casefold() or q in name.casefold()):
                    found.append({"id": entry["id"], "label": {"key": None, "text": name or entry["id"],
                                                               "source": "core"}, "hint": entry.get("unit")})
    elif kind == "effect":
        for k in fx.ORDER:
            label = app(f"effect.kind.{k}")
            if not q or q in k or q in label["text"].casefold():
                found.append({"id": k, "label": label})
    elif kind == "phenomenon":
        from . import modelcard
        for o in modelcard.phenomena_offered(session):
            if not q or q in o["id"] or q in str(_plain(o["plain"])).casefold():
                found.append({"id": o["id"], "label": o["plain"], "hint": None if o["available"] else "not here"})
    elif kind == "study_kind":
        for fam in catalog_api.study_types()["families"] if isinstance(catalog_api.study_types(), dict) else \
                catalog_api.study_types():
            for t in fam["types"]:
                label = app(f"study.type.{t['id']}") if f"study.type.{t['id']}" in TEXTS else t["label"]
                if not q or q in t["id"] or q in _plain(label).casefold():
                    found.append({"id": t["id"], "label": label})
    else:
        raise ServiceError("refused", say("assistant.search.kind", kind=str(kind)))
    return {"kind": kind, "query": query, "results": found[:limit], "more": len(found) > limit}


def ask(session, questions):
    """Mark the fields asked for as waiting; each question's form (kind,
    units, choices) is the field's own, read from its card."""
    values = field_values(session)
    out, refused = [], []
    forms_seen = {}
    for n, q in enumerate(questions or (), 1):
        paths = list(q.get("fields") or ([q["field"]] if q.get("field") else []))
        if not paths and q.get("words"):
            # a question no card field holds ("how is it heated?", "what is too hot?"): it writes
            # nothing and waits on nothing; the answer is the person's words in the next turn
            out.append({"id": f"q{n}", "n": n, "card": None, "rows": [], "field": None, "fields": [], "dims": None,
                        "prompt": q.get("prompt") if isinstance(q.get("prompt"), dict)
                        else {"key": None, "text": str(q.get("prompt") or ""), "source": "assistant"},
                        "kind": "words", "units": None, "unit": None, "choices": None, "search": None,
                        "search_kind": None, "label": None, "section": None})
            continue
        if not paths:
            refused.append({"question": n, "field": None, "text": app("assistant.ask.no_field")})
            continue
        asked = []
        for path in paths:
            definition, dims, why = _askable(session, path, values, forms_seen)
            if why is not None:
                # one refused field refuses only itself (Batch 2, 3)
                refused.append({"question": n, "field": path, "text": why})
                continue
            asked.append((path, definition, dims))
        if not asked:
            continue
        for path, _d, dims in asked:
            base = path.split(".", 1)[0] if dims else path
            if session.sources.get(base) not in ("stated", "confirmed"):
                session.sources[base] = "waiting"
            if dims:
                session.waiting_dims[base] = sorted(set(session.waiting_dims.get(base, [])) | set(dims))
        first, definition, dims = asked[0]
        row, fid = first.split(".", 1)[0].rsplit("/", 1)
        out.append({"id": f"q{n}", "n": n, "card": card_of(row),
                    "rows": sorted({p.rsplit("/", 1)[0] for p, _d, _x in asked}),
                    "field": fid, "fields": [p for p, _d, _x in asked], "dims": dims or None,
                    "prompt": q.get("prompt") if isinstance(q.get("prompt"), dict)
                    else {"key": None, "text": str(q.get("prompt") or ""), "source": "assistant"},
                    "kind": (definition or {}).get("kind"), "units": (definition or {}).get("units"),
                    "unit": (definition or {}).get("unit"), "choices": (definition or {}).get("choices"),
                    "search": (definition or {}).get("search"), "search_kind": (definition or {}).get("search_kind"),
                    "label": (definition or {}).get("label") or field_label(row, fid),
                    "section": field_section(row, fid)})
    return {"questions": out, "refused": refused,
            "flow_pending": {k: v for k, v in pending(session).items() if k != "groups"}}


SIZE_DIMS = {"box": ("x", "y", "z"), "tube": ("outer_diameter", "inner_diameter", "length"),
             "sphere": ("outer_diameter", "inner_diameter")}


def _askable(session, path, values, forms_seen):
    """(the field's definition, the dimensions asked, why not): a field is
    askable when its row's open form holds it (every section: an effect's
    amounts before they are given, its time numbers, its where), or the
    study holds its value; a size may be asked by dimension
    ("part:Bariyer AB/size.x": only the thickness)."""
    from . import thought
    if "/" not in str(path):
        return None, None, say("assistant.ask.unknown_field", field=str(path))
    head, dims = str(path), []
    if "/size." in head:
        head, dim = head.split(".", 1)[0], head.split("/size.", 1)[1]
        dims = [dim]
    row, fid = head.rsplit("/", 1)
    if row not in forms_seen:
        found = {}
        try:
            built = thought.build_card(session, card_of(row), {"row": row})
            for r in built["rows"]:
                if r["id"] != row:
                    continue
                for section in ((r.get("form") or {}).get("sections") or []):
                    for f in section.get("fields") or []:
                        found[f["id"]] = f
        except ServiceError:
            pass
        forms_seen[row] = found
    definition = forms_seen[row].get(fid)
    if definition is None and head not in values:
        return None, None, say("assistant.ask.unknown_field", field=str(path))
    if dims:
        shape = next((b.get("shape") for b in geometry.scene(session)["bodies"] if f"part:{b['name']}" == row), None)
        if fid != "size" or dims[0] not in SIZE_DIMS.get(shape, ()):
            return None, None, say("assistant.ask.unknown_field", field=str(path))
        definition = dict(definition or {}, dims=dims)
    return definition, dims, None


# ---------------------------------------------------------------------------
# what the person said: the core's checks, then a small closed reader
# ---------------------------------------------------------------------------

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "a": 1, "an": 1, "half": 0.5, "quarter": 0.25,
    "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10,
    "on bir": 11, "on iki": 12, "yarım": 0.5, "çeyrek": 0.25,
    # the round numbers a person says of years (the set: "forty years", "Sekiz yıl", "fifteen years")
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "on beş": 15, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60,
}
TIME_WORDS = {
    "s": 1, "sn": 1, "sec": 1, "second": 1, "seconds": 1, "saniye": 1,
    "min": 60, "minute": 60, "minutes": 60, "dk": 60, "dakika": 60,
    "h": 3600, "hour": 3600, "hours": 3600, "sa": 3600, "saat": 3600,
    "day": 86400, "days": 86400, "gün": 86400,
    # the card's year (units.TIME: 365.25 days)
    "year": 365.25 * 86400, "years": 365.25 * 86400, "yr": 365.25 * 86400, "yıl": 365.25 * 86400,
}
TR_SUFFIX = r"(?:'?(?:de|da|te|ta|den|dan|ten|tan|e|a|ye|ya|i|ı|u|ü|yi|yı|yu|yü|in|ın|un|ün|nin|nın|nun|nün|lik|lık|luk|lük|te|ta|tir|tır|dir|dır|dur|dür|tür|tur|ki|lık|sı|si|su|sü))?"
NUM = r"(?P<n>\d+(?:[.,]\d+)?|" + "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True)) + ")"
UNIT = r"(?P<u>" + "|".join(sorted((re.escape(w) for w in TIME_WORDS), key=len, reverse=True)) + ")"
# a Turkish ordinal ("60. saniyede": at the 60th second) keeps its dot before the unit
TIME_RE = re.compile(r"(?<![\w.,])" + NUM + r"(?:\.(?=\s))?\s*" + UNIT + TR_SUFFIX + r"(?![\w])", re.IGNORECASE)
START_AFTER = r"\s*(sonra|later|başla\w*)\b"
LASTS_AFTER = r"\s*(boyunca|süreyle|sürer|süren|sürecek)\b"
START_BEFORE = r"\b(after|starting at|beginning at|starting|from)\s*$"


def read_time(quote, turkish):
    """Every time the quote states exactly, in seconds, with what it is:
    `start` ("after X" / "X sonra"), `lasts` ("for Y" / "Y boyunca"),
    `within` ("within Z" / "Z içinde", "Z'te"), else `time`. A number with a
    grouping mark, a range or an approximation is not read."""
    if re.search(r"\d[.,]\d{3}(?!\d)", quote) and not re.search(r"\d[.,]\d{1,2}(?!\d)", quote):
        return None, "grouping"
    # "half an hour" is one half hour, not "an hour"
    quote = re.sub(r"\bhalf (an|a)\b", "half", quote, flags=re.IGNORECASE)
    if re.search(r"\b(about|around|roughly|approximately|yaklaşık|civarı|kadar|few|birkaç|several|-|–)\b", quote,
                 re.IGNORECASE):
        return None, "approximate"
    found = []
    for m in TIME_RE.finditer(quote):
        word = m.group("n").casefold()
        if word in NUMBER_WORDS:
            n = NUMBER_WORDS[word]
        else:
            text = m.group("n")
            if "," in text and not turkish:
                return None, "grouping"
            n = float(text.replace(",", "."))
        unit = m.group("u").casefold()
        if unit in ("s", "h") and m.group("u") != m.group("u").lower():
            return None, "unit_case"
        seconds = n * TIME_WORDS[unit]
        tail = quote[m.end():m.end() + 14].casefold()
        head = quote[max(0, m.start() - 16):m.start()].casefold()
        role = ("start" if re.match(START_AFTER, tail) or re.search(START_BEFORE, head) else
                "lasts" if re.match(LASTS_AFTER, tail) or re.search(r"\bfor\s*$", head) else
                "within" if re.match(r"\s*(içinde)\b", tail) or re.search(r"\b(within|in)\s*$", head) else "time")
        found.append({"value": seconds, "unit": "s", "role": role})
    if not found:
        return None, "no_number"
    return found, None


SIZE_RE = re.compile(r"(?<![\w.,])(?P<a>\d+(?:[.,]\d+)?)\s*[x×]\s*(?P<b>\d+(?:[.,]\d+)?)\s*[x×]\s*"
                     r"(?P<c>\d+(?:[.,]\d+)?)\s*(?P<u>mm|cm|m)\b")
LENGTH_RE = re.compile(r"(?<![\w.,])(?P<a>\d+(?:[.,]\d+)?)\s*(?P<u>mm|cm|m)\b")
CUBE_WORDS = r"(?<!\w)(küp\w*|cube|cubic|kübik)(?!\w)"


_N = r"\d+(?:[.,]\d+)?"
_U = r"(?:mm|cm|m)"
# "10 cm x 10 cm x 5 mm": each length may carry its own unit, the last one must
SIZE3_RE = re.compile(rf"(?<![\w.,])(?P<a>{_N})\s*(?P<ua>{_U})?\s*[x×]\s*(?P<b>{_N})\s*(?P<ub>{_U})?\s*[x×]\s*"
                      rf"(?P<c>{_N})\s*(?P<uc>{_U})(?![a-zA-Z])")
# "20 cm x 20 cm, kalınlığı 0,5 cm", "10 x 10 cm boyutlarında, 2 cm kalınlığında": a face and a thickness (z)
SIZE2_RE = re.compile(rf"(?<![\w.,])(?P<a>{_N})\s*(?P<ua>{_U})?\s*[x×]\s*(?P<b>{_N})\s*(?P<ub>{_U})(?![a-zA-Z])")
THICK_WORDS = r"(?<!\w)(kalinli\w*|kalin|thick\w*)(?!\w)"       # on the folded quote (ı -> i)
SCALE = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}


def _metres(text, unit, turkish):
    if "," in text and not turkish:
        return None
    return float(text.replace(",", ".")) * SCALE[unit]


def read_size(quote, turkish):
    """A box's three full lengths: {x, y, z} in metres, as written
    "a x b x c unit" (each length may carry its own unit: "10 cm x 10 cm x
    5 mm"), as a face and a thickness ("20 cm x 20 cm, kalınlığı 0,5 cm":
    the thickness is z), or one length of a cube. Anything else is not read."""
    three = list(SIZE3_RE.finditer(quote))
    if len(three) == 1 and not list(SIZE_RE.finditer(quote))[1:]:
        m = three[0]
        uc = m.group("uc")
        dims = [_metres(m.group(g), m.group(u) or uc, turkish) for g, u in (("a", "ua"), ("b", "ub"), ("c", "uc"))]
        if None in dims:
            return None, "grouping"
        return {"value": dict(zip("xyz", dims)), "unit": "m"}, None
    if len(three) > 1:
        return None, "several"
    two = list(SIZE2_RE.finditer(quote))
    if len(two) == 1 and re.search(THICK_WORDS, _fold(quote)):
        m = two[0]
        others = [x for x in LENGTH_RE.finditer(quote) if x.start() >= m.end() or x.end() <= m.start()]
        if len(others) != 1:
            return None, "no_size" if not others else "several"
        ub = m.group("ub")
        dims = [_metres(m.group("a"), m.group("ua") or ub, turkish), _metres(m.group("b"), ub, turkish),
                _metres(others[0].group("a"), others[0].group("u"), turkish)]
        if None in dims:
            return None, "grouping"
        return {"value": dict(zip("xyz", dims)), "unit": "m"}, None
    found = list(SIZE_RE.finditer(quote))
    if not found and re.search(CUBE_WORDS, _fold(quote)):
        # "10 cm'lik bir küp", "a 5 cm cube": one length, all three sides
        lengths = list(LENGTH_RE.finditer(quote))
        if len(lengths) != 1:
            return None, "no_size" if not lengths else "several"
        text = lengths[0].group("a")
        if "," in text and not turkish:
            return None, "grouping"
        side = float(text.replace(",", ".")) * {"mm": 1e-3, "cm": 1e-2, "m": 1.0}[lengths[0].group("u")]
        return {"value": {"x": side, "y": side, "z": side}, "unit": "m"}, None
    if len(found) != 1:
        return None, "no_size" if not found else "several"
    m = found[0]
    nums = []
    for g in ("a", "b", "c"):
        text = m.group(g)
        if "," in text and not turkish:
            return None, "grouping"
        nums.append(float(text.replace(",", ".")))
    scale = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}[m.group("u")]
    return {"value": {"x": nums[0] * scale, "y": nums[1] * scale, "z": nums[2] * scale}, "unit": "m"}, None


def _compare_size(out, read, value, unit):
    if not isinstance(value, dict):
        return out
    scale = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}.get(unit or "m")
    if scale is None:
        out["why"] = "unit"
        return out
    try:
        out["matches"] = all(abs(float(value[k]) * scale - read["value"][k]) <= 1e-9 for k in ("x", "y", "z"))
    except (KeyError, TypeError, ValueError):
        out["matches"] = False
    if not out["matches"]:
        out["why"] = "differs"
    return out


def _spaced(s):
    return re.sub(r"\s+", " ", _fold(s)).strip()


def quoted(quote, text):
    """(in the text, why not): the core's `quoted_in` decides. Where it says
    no to words that are plainly there with their spaces kept (its squeezed
    form joins a sentence's full stop or a newline to the number after it:
    "... geçmesin. 30 dakika izle" is refused), the
    answer is still no, with why `core_reader`, so an evaluation counts it
    apart from a real miss. The desktop does not loosen the core's check."""
    import g4autofill as A
    quote, text = str(quote or ""), str(text or "")
    if not quote.strip():
        return False, "not_quoted"
    with core.core_call():
        if A.quoted_in(quote, text):
            return True, None
    q, t = _spaced(quote), _spaced(text)
    for m in re.finditer(re.escape(q), t):
        before, after = t[:m.start()], t[m.end():]
        if q[0].isdigit() and re.search(r"(\d|\d[.,])$", before):
            continue
        if q[-1].isdigit() and re.match(r"(\d|[.,]\d)", after):
            continue
        return False, "core_reader"
    return False, "not_quoted"


UNIT_SPELLINGS = ((r"²", "2"), (r"³", "3"), (r"·", ""), (r"W/m2K\b", "W/m2/K"), (r"W/mK\b", "W/m/K"),
                  (r"J/kgK\b", "J/kg/K"), (r"W/\(m2K\)", "W/m2/K"), (r"W/\(m2 K\)", "W/m2/K"),
                  (r"(?<=\d)\s*[Kk]ilovat\w*", " kW"), (r"(?<=\d)\s*[Vv]at\w*", " W"))


def _unit_spelled(s):
    for pattern, put in UNIT_SPELLINGS:
        s = re.sub(pattern, put, s)
    return s


def check_stated(text, quote, value=None, unit=None, kind=None, _clauses=True):
    """Is `quote` in `text`, and does the number with its unit read from
    that quote equal `value`? The core's functions first (quoted_in,
    stated_load_value, stated_param_value); the service's closed reader for
    times (Turkish units, number words, "after X for Y"). Anything not read
    exactly is not stated. A quote of several clauses ("500 W for two
    minutes, 0 W outside") whose whole reads another number is read clause
    by clause (", " and "; "): a clause that reads the value exactly holds."""
    out = _check_stated(text, quote, value, unit, kind)
    k = str(kind or "")
    if (_clauses and out["quoted"] and not out["matches"] and value is not None and k != "size"
            and not k.startswith("time")):
        for clause in re.split(r",\s+|;\s*|\s+(?:and|ve)\s+", str(quote or "")):
            if clause.strip() and clause.strip() != str(quote).strip():
                part = check_stated(text, clause.strip(), value, unit, kind, _clauses=False)
                if part["matches"]:
                    part["by"] = f"{part['by']} (clause of the quote)"
                    return part
    return out


def _check_stated(text, quote, value=None, unit=None, kind=None):
    import types
    import g4autofill as A
    text = str(text or "")
    quote = str(quote or "")
    is_in, why_not = quoted(quote, text)
    with core.core_call():
        turkish = bool(A.reads_as_turkish(text))
    out = {"quoted": is_in, "read": None, "reads": [], "matches": False, "why": None, "by": None}
    if not is_in:
        out["why"] = why_not
        return out
    kind = str(kind or "")
    try:
        if kind.startswith("load:"):
            load = kind.split(":", 1)[1]
            out["by"] = "g4autofill.stated_load_value"
            with core.core_call():
                read = A.stated_load_value(load, quote, text)
                if read is None and _unit_spelled(quote) != quote:
                    # "100 vatla", "1,8 kilovatlık": the unit in Turkish words, with its case ending
                    read = A.stated_load_value(load, _unit_spelled(quote), _unit_spelled(text))
                    if read is not None:
                        out["by"] = "g4autofill.stated_load_value (unit spelling normalised)"
            entry = __import__("g4catalog").load(load)
            if read is not None:
                if not turkish and re.search(r"\d\.\d{3}(?!\d)", quote):
                    out["why"] = "grouping"           # "3.200 W": not guessed
                    return _compare(out, None, value, unit)
                out["read"] = {"value": read, "unit": entry.unit if entry else ""}
        elif kind == "size":
            out["by"] = "service size reader (after g4autofill.quoted_in)"
            read, why = read_size(quote, turkish)
            if read is None:
                out["why"] = why
            else:
                out["read"] = read
                return _compare_size(out, read, value, unit)
        elif kind in ("time", "time.start", "time.lasts", "time.within"):
            out["by"] = "service time reader (after g4autofill.quoted_in)"
            found, why = read_time(quote, turkish)
            if found is None:
                out["why"] = why
            else:
                out["reads"] = found
                role = kind.split(".", 1)[1] if "." in kind else None
                picked = [f for f in found if role is None or f["role"] == role] or (found if len(found) == 1 else [])
                if len(picked) == 1:
                    out["read"] = {"value": picked[0]["value"], "unit": "s", "role": picked[0]["role"]}
                else:
                    out["why"] = "several" if picked else "role"
        else:
            target = {"length": "m", "temperature": "K"}.get(kind, kind or unit or "")
            out["by"] = "g4autofill.stated_param_value"
            param = types.SimpleNamespace(unit=target, kind="float", name="x")
            with core.core_call():
                read = A.stated_param_value(param, quote, text)
                if read is None and _unit_spelled(quote) != quote:
                    # "12 W/m²K" is the unit W/m2/K written as people write it
                    read = A.stated_param_value(param, _unit_spelled(quote), _unit_spelled(text))
                    if read is not None:
                        out["by"] = "g4autofill.stated_param_value (unit spelling normalised)"
            if read is not None:
                if not turkish and target and re.search(r"\d\.\d{3}(?!\d)", quote):
                    out["why"] = "grouping"
                    return _compare(out, None, value, unit)
                out["read"] = {"value": read, "unit": target}
    except Exception as error:     # never the text in a log: its type and place only
        core.log("check_stated:", core.fault_line(error))
        out["why"] = "unreadable"
        return out
    if out["read"] is None and not out["why"]:
        out["why"] = "unreadable"
    return _compare(out, out["read"], value, unit)


def _compare(out, read, value, unit):
    from . import units
    if read is None or value is None:
        return out
    try:
        given = float(value)
        u = unit or read["unit"]
        if read["unit"] == "s":
            given = given * units.TIME[u] if u in units.TIME else given
        elif read["unit"] == "K" and u in ("C", "°C"):
            given = given + 273.15
        elif read["unit"] == "m" and u in units.LENGTH:
            given = given * units.LENGTH[u]
        elif read["unit"] == "W" and u == "kW":
            given *= 1e3
        elif read["unit"] == "Pa":
            given *= {"Pa": 1, "kPa": 1e3, "MPa": 1e6, "bar": 1e5, "atm": 101325.0}.get(u, 1)
        out["matches"] = abs(given - float(read["value"])) <= 1e-9 * max(1.0, abs(float(read["value"])))
        if not out["matches"]:
            out["why"] = "differs"
    except (TypeError, ValueError, KeyError):
        out["why"] = "unit"
    return out


# Each library material's names in the person's words, English and Turkish:
# whole words only. A name two materials share ("steel", "UO2") matches both,
# and two matches are asked, never chosen.
ALIASES = {
    "Light water": ("water", "light water", "h2o", "su", "hafif su"),
    "Heavy water (D2O)": ("heavy water", "d2o", "ağır su"),
    "Borated water (1200 ppm B)": ("borated water", "borlu su"),
    "Liquid sodium": ("liquid sodium", "sodium", "sıvı sodyum", "sodyum"),
    "FLiBe (Li-7)": ("flibe",),
    "UO2, natural": ("uo2", "uranium dioxide", "uranyum dioksit", "natural uo2", "doğal uo2"),
    "UO2, 3.2% enriched": ("uo2", "uranium dioxide", "uranyum dioksit"),
    "UO2, 4.95% enriched": ("uo2", "uranium dioxide", "uranyum dioksit"),
    "UO2, depleted": ("uo2", "uranium dioxide", "uranyum dioksit", "depleted uo2"),
    "UO2 with 8% gadolinia": ("gadolinia", "gadolinyum"),
    "Uranium metal": ("uranium metal", "metallic uranium", "uranyum metal", "metal uranyum"),
    "316 stainless steel": ("316", "316 stainless", "316 stainless steel", "316 paslanmaz", "stainless steel",
                            "paslanmaz çelik", "steel", "çelik"),
    "304 stainless steel": ("304", "304 stainless", "304 stainless steel", "304 paslanmaz", "stainless steel",
                            "paslanmaz çelik", "steel", "çelik"),
    "Carbon steel": ("carbon steel", "karbon çeliği", "steel", "çelik"),
    "Zircaloy-4": ("zircaloy", "zircaloy-4", "zirkaloy"),
    "Inconel 718": ("inconel", "inconel 718"),
    "Aluminium 6061": ("aluminium", "aluminum", "6061", "alüminyum"),
    "Copper": ("copper", "bakır"),
    "Titanium": ("titanium", "titanyum"),
    "Graphite": ("graphite", "grafit"),
    "Beryllium": ("beryllium", "berilyum"),
    "Polyethylene": ("polyethylene", "polietilen"),
    "Boron carbide, natural": ("boron carbide", "b4c", "bor karbür"),
    "Boron carbide, 90% B-10": ("boron carbide", "b4c", "bor karbür"),
    "Borated polyethylene (5% B)": ("borated polyethylene", "borlu polietilen"),
    "Cadmium": ("cadmium", "kadmiyum"),
    "Hafnium": ("hafnium", "hafniyum"),
    "Lead": ("lead", "kurşun"),
    "Tungsten": ("tungsten", "volfram"),
    "Ordinary concrete": ("concrete", "beton"),
    "Air": ("air", "hava"),
    "Helium": ("helium", "helyum"),
    "Argon": ("argon",),
    "Carbon dioxide": ("carbon dioxide", "co2", "karbondioksit", "karbon dioksit"),
    "Vacuum": ("vacuum", "vakum"),
    "PMMA (Perspex)": ("pmma", "perspex", "plexiglass", "pleksiglas", "akrilik", "acrylic"),
    "PTFE (Teflon)": ("ptfe", "teflon"),
    "Polystyrene": ("polystyrene", "polistiren"),
    "Kapton": ("kapton",),
    "Epoxy": ("epoxy", "epoksi"),
    "Germanium": ("germanium", "germanyum"),
    "Sodium iodide": ("sodium iodide", "nai", "sodyum iyodür"),
    "BGO": ("bgo",),
    "Silicon": ("silicon", "silisyum"),
}
# a word after the material that says "made of" rather than "a kind of"
MADE_OF_AFTER = ("material", "malzeme", "malzemesi", "malzemeden", "madde", "maddesi")
CONNECTORS = ("and", "or", "with", "ve", "veya", "ile", "ya", "da", "de", "is", "are", "olan", "the", "a", "an")


def _fold(text):
    return str(text or "").replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i").replace("̇", "")


def material_matches(quote):
    """(material id, alias, start, end, suffix) for every whole-word alias in
    the quote; a longer alias over the same words wins."""
    q = _fold(quote)
    hits = []
    for mid, names in ALIASES.items():
        for alias in names:
            a = _fold(alias)
            for m in re.finditer(r"(?<![\w-])" + re.escape(a) + r"(?P<suffix>'?[a-zçğıöşü]{0,5})?(?![\w])", q):
                suffix = m.group("suffix") or ""
                if suffix and not re.fullmatch(TR_SUFFIX, suffix):
                    continue
                hits.append((mid, alias, m.start(), m.end(), suffix))
    kept = []
    for h in hits:
        covered = any(o[2] <= h[2] and o[3] >= h[3] and (o[3] - o[2]) > (h[3] - h[2]) for o in hits)
        if not covered:
            kept.append(h)
    # a material whose words lie inside another's longer naming is that one's
    # ("316 paslanmaz çelik" names 316, not every stainless steel)
    reach = {}
    for mid, _a, start, end, _s in hits:
        reach.setdefault(mid, set()).update(range(start, end))
    inside = {m for m in reach for o in reach if o != m and reach[m] < reach[o]}
    kept = [h for h in kept if h[0] not in inside] or [h for h in hits if h[0] not in inside]
    return kept, q


def check_material(text, quote, material_id=None):
    """`stated` only when the quote is in the text, names exactly one library
    material by a whole word (the alias table, English and Turkish), and that
    word is not the modifier of another noun ("lityum hücre", "steel-reinforced
    concrete", "water-cooled"): otherwise the assistant asks, offering the
    candidates. The core's fuzzy match never decides."""
    is_in, why_not = quoted(quote, text)
    out = {"quoted": is_in, "status": "ask", "candidates": [], "why": None, "material_id": material_id}
    if not is_in:
        out["why"] = why_not
        return out
    hits, folded = material_matches(quote)
    ids = sorted({h[0] for h in hits})
    from . import starters
    # a starter is offered first among the candidates, never stated ("lityum hücre" still asks)
    offered = [st["id"] for st in starters.matches(quote)]
    out["candidates"] = offered + ids
    out["starters"] = offered
    if not ids:
        out["why"] = "starter_offered" if offered else "no_library_match"
        return out
    if len(ids) > 1:
        out["why"] = "several"
        return out
    mid = ids[0]
    start = min(h[2] for h in hits)
    last = max(hits, key=lambda h: h[3])          # the material's words taken together
    end, suffix = last[3], last[4]
    # what follows and precedes the material in the person's own words, not
    # only in the quote ("316 paslanmaz çelik" in "... çelik bir boru")
    whole = _fold(text)
    at = whole.find(folded)
    if at >= 0:
        folded, start, end = whole, at + start, at + end
    after = folded[end:].lstrip()
    before = folded[:start].rstrip()
    ablative = bool(re.fullmatch(r"'?(den|dan|ten|tan)", suffix or ""))
    made_of = ablative or re.search(r"\b(made of|of)$", before) or after.startswith(MADE_OF_AFTER)
    modifier = (folded[end:end + 1] == "-") or (
        not made_of and re.match(r"[a-zçğıöşü]", after or "") and not after.startswith(CONNECTORS))
    if modifier:
        out["why"] = "modifier"
        return out
    if material_id and mid != material_id:
        out["why"] = "differs"
        return out
    out["status"] = "stated"
    out["material_id"] = mid
    return out


# ---------------------------------------------------------------------------
# the tools: declared once, checked by the RPC, given to the model
# ---------------------------------------------------------------------------

def NUMU(units_=None):
    return {"type": "object", "additionalProperties": False, "required": ["value", "unit"],
            "properties": {"value": {"type": "number"}, "unit": {"type": "string", **({"enum": units_} if units_ else {})}}}


STR = {"type": "string"}
OPEN = {"type": "object", "additionalProperties": False, "required": ["row"],
        "properties": {"row": STR, "section": STR}}
COMMON = {"open": OPEN, "dry_run": {"type": "boolean"},
          "source": {"enum": list(EDIT_SOURCES)},
          "sources": {"type": "object", "additionalProperties": {"enum": list(EDIT_SOURCES)},
                      "description": "a different source for some of the values this edit writes, by parameter "
                                     "path (\"amounts.power\", \"time.start\", \"size\") or field id"},
          "quotes": {"type": "object", "additionalProperties": {"type": "string"},
                     "description": "the person's exact words every stated value reads from, by field id "
                                    "(\"size\", \"power\", \"start\"), by parameter path (\"amounts.power\", "
                                    "\"size.x\") or by field path (\"part:A/size\"); \"*\" for every field of "
                                    "the edit"},
          "catalogue": {"type": "object", "additionalProperties": {"type": "string"},
                        "description": "the catalogue entry a catalogue value is taken from, by parameter path: "
                                       "load:<id>, load:<id>/typical/<n>, param:<capability>/<method>/<name>, "
                                       "coupling:<iters|tol|relax>"}}
PLACE = {"type": "object", "additionalProperties": False, "required": ["against", "face"],
         "properties": {"against": "@parts", "face": {"enum": list(FACES)}, "gap": NUMU(["mm", "cm", "m"])}}
SIZE = {"type": "object", "additionalProperties": False,
        "properties": {k: {"type": "number"} for k in ("x", "y", "z", "outer_diameter", "inner_diameter", "length")}}
XYZ = {"type": "object", "additionalProperties": False, "properties": {k: {"type": "number"} for k in "xyz"}}
LENGTHS = ["mm", "cm", "m"]
TIME_UNITS = ["s", "min", "h", "day", "year"]
# a material choice (geometry.set_matter's keys); a starter is the person's pick, never the assistant's
CHOICE = {"type": "object", "additionalProperties": False, "required": ["source"],
          "properties": {"source": {"enum": ["library", "substance", "mine", "custom", "empty", "starter"]},
                         "name": STR, "components": {"type": "array", "items": {"type": "array"}},
                         "basis": {"enum": ["mole", "mass"]}, "density": {"type": "number"},
                         "phase": STR, "from": STR, "keep_in_catalog": {"type": "boolean"}}}
AMOUNT = {"type": ["object", "null"], "additionalProperties": False, "required": ["value"],
          "properties": {"value": {"type": "number"}, "unit": STR}}
AMOUNTS = {"type": "object", "additionalProperties": False,
           "properties": {k: AMOUNT for k in ("power", "surroundings", "h", "temperature", "inlet", "flow", "cp",
                                              "pressure", "rate", "flux", "current", "load", "hydraulic_diameter",
                                              "flow_area", "fluid_conductivity", "viscosity")}}
TIME = {"type": "object", "additionalProperties": False, "required": ["shape"],
        "properties": {"shape": {"enum": list(fx.TIME_SHAPES)},
                       **{k: NUMU(TIME_UNITS) for k in ("start", "lasts", "every", "tau", "until")},
                       "outside": NUMU(), "points": {"type": "array", "items": {"type": "array"}},
                       "points_text": STR, "time_unit": {"enum": TIME_UNITS}, "value_unit": STR}}
WHERE = {"type": "object", "additionalProperties": False,
         "properties": {"parts": {"type": "array", "items": "@parts"}, "part": "@parts", "face": STR}}
LIMIT = {"type": "object", "additionalProperties": False,
         "properties": {"sense": {"enum": ["not_above", "not_below", "none"]}, "value": {"type": "number"},
                        "unit": STR, "against": STR, "choice": {"enum": ["none"]}}}
CHANGES = {"type": "object", "additionalProperties": False,
           "properties": {"name": STR, "shape": {"enum": ["box", "tube", "sphere"]}, "size": SIZE,
                          "unit": {"enum": LENGTHS}, "position": XYZ, "pos_unit": {"enum": LENGTHS}, "mother": STR,
                          "inner": NUMU(LENGTHS), "thickness": NUMU(LENGTHS), "temperature": NUMU(["C", "K"]),
                          "turn": {"type": ["object", "null"], "additionalProperties": False,
                                   "properties": {"axis": {"type": "array", "items": {"type": "number"}},
                                                  "angle": {"type": "number"}}},
                          "repeat": {"type": ["object", "null"]}}}

PIECE_REF = {"type": ["string", "integer"], "description": "\"of\", or the index of an earlier piece in `with`"}
PIECE = {"type": "object", "additionalProperties": False, "required": ["shape"],
         "properties": {"shape": {"enum": ["box", "tube", "sphere"]}, "size": SIZE, "unit": {"enum": LENGTHS},
                        "position": dict(XYZ, description="the piece's centre in the part's own frame (the first "
                                                          "piece's centre is its origin); leave it out where a rule "
                                                          "places the piece"),
                        "pos_unit": {"enum": LENGTHS},
                        "rotation": {"type": "object", "additionalProperties": False,
                                     "properties": {"axis": {"type": "array", "items": {"type": "number"}},
                                                    "angle": {"type": "number"}}},
                        "on": {"type": "object", "additionalProperties": False, "required": ["piece", "face"],
                               "description": "rests on that piece's face, centred on it; the position is "
                                              "worked out by the service",
                               "properties": {"piece": PIECE_REF,
                                              "face": {"enum": ["x-", "x+", "y-", "y+", "z-", "z+"]}}},
                        "spread": {"type": "object", "additionalProperties": False, "required": ["count", "along"],
                                   "description": "with `on`: `count` copies along an axis of the face, the end "
                                                  "ones flush with its edges, equal gaps (worked out by the "
                                                  "service); `count` is the person's number, quoted",
                                   "properties": {"count": {"type": "integer", "minimum": 2},
                                                  "along": {"enum": ["x", "y", "z"]}}},
                        "centred_on": PIECE_REF,
                        "through": {"type": "boolean", "description": "with centred_on, a tube: right through the "
                                                                      "piece it is centred on (its length worked "
                                                                      "out)"}}}
STEP_PLACE = {"type": "object", "additionalProperties": False,
              "description": "where the step stands, as the person described it; its centre is worked out by the "
                             "service. `on`: rests on that step's face, centred on it. `centred_on`: the same centre. "
                             "`from_edges`: how far its centre is from the first step's edges (the person's "
                             "distances, quoted); it may go with `on`.",
              "properties": {"on": {"type": "object", "additionalProperties": False, "required": ["step", "face"],
                                    "properties": {"step": STR, "face": {"enum": ["x-", "x+", "y-", "y+", "z-", "z+"]}}},
                             "centred_on": STR,
                             "from_edges": {"type": "object", "additionalProperties": False,
                                            "properties": {k: NUMU(LENGTHS) for k in
                                                           ("x-", "x+", "y-", "y+", "z-", "z+")}}}}
STEP_PATTERN = {"type": "object", "additionalProperties": False, "required": ["kind"],
                "description": "copies. row: `count` along an axis, spread evenly over the first step unless `pitch` "
                               "was said; ring: `count` around the first step's middle; mirror: across its middle in "
                               "x, y or both (four corners: x and y); none: no copies. `count` is the person's.",
                "properties": {"kind": {"enum": ["row", "ring", "mirror", "none"]}, "along": {"enum": ["x", "y", "z"]},
                               "count": {"type": "integer", "minimum": 2}, "pitch": NUMU(LENGTHS),
                               "x": {"type": "boolean"}, "y": {"type": "boolean"}}}
STEP = {"name": STR, "op": {"enum": ["fuse", "cut", "common"]}, "size": SIZE, "unit": {"enum": LENGTHS},
        "place": STEP_PLACE, "position": dict(XYZ, description="the centre in the part's own frame, only when the "
                                                               "person gave it as numbers"),
        "through": {"type": "boolean", "description": "a cut tube: right through (its length is worked out)"},
        "pattern": STEP_PATTERN}
DRAWN = {"type": "object", "additionalProperties": False, "required": ["kind"],
         "description": "a shape drawn on the face: rect (w, h), circle (d: its diameter), slot (length end to end, "
                        "width; round ends); `at` its centre in the drawing (x along the face, y across), only as the "
                        "person said it, else the face's middle. Every number is the person's, quoted.",
         "properties": {"kind": {"enum": ["rect", "circle", "slot"]}, "w": NUMU(LENGTHS), "h": NUMU(LENGTHS),
                        "d": NUMU(LENGTHS), "length": NUMU(LENGTHS), "width": NUMU(LENGTHS),
                        "at": {"type": "object", "additionalProperties": False,
                               "properties": {"x": NUMU(LENGTHS), "y": NUMU(LENGTHS)}}}}
PARAMS = {"type": "object", "description": "a method's settings by name; through assistant.apply every number has "
                                            "its unit: {value, unit} in the unit the person said, or bare with "
                                            "<name>_unit beside it ('' for a number with none); the entry converts "
                                            "to the setting's own unit"}
# what a tool's schema declares that only assistant.apply reads (the edit itself never sees it)
APPLY_ONLY = {"*": ("quotes", "catalogue"), "part.property": ("unit",)}

# (card, the row an unknown parameter is refused on, {param: schema}, required)
EDIT_PARAMS = {
    "part.add": ("system", "add_part", {"shape": {"enum": ["box", "tube", "sphere", "layered"]}, "name": STR,
                                        "size": SIZE, "unit": {"enum": ["mm", "cm", "m"]}, "position": XYZ,
                                        "pos_unit": {"enum": ["mm", "cm", "m"]}, "mother": STR,
                                        "layers": {"type": "object"}, "material": CHOICE,
                                        "temperature": NUMU(["C", "K"]), "place": PLACE}, ["shape"]),
    "part.add_combined": ("system", "add_part", {"op": {"enum": ["cut", "fuse", "common"]}, "of": PIECE,
                                                 "with": {"type": "array", "items": PIECE, "minItems": 1},
                                                 "name": STR, "position": XYZ, "pos_unit": {"enum": LENGTHS}},
                          ["op", "of", "with"]),
    "part.step_add": ("system", "part_draft", {"shape": {"enum": ["box", "tube", "sphere"]}, **STEP}, ["shape", "size"]),
    "part.step_set": ("system", "part_draft", {"step": STR, **STEP}, ["step"]),
    "part.step_draw": ("system", "part_draft", {"on": {"enum": ["xy", "xz", "yz", "x-", "x+", "y-", "y+", "z-", "z+"]},
                                                "outline": DRAWN, "holes": {"type": "array", "items": DRAWN},
                                                "length": NUMU(LENGTHS), "angle": NUMU(["deg"]),
                                                "axis": {"enum": ["u", "v"]}, "op": {"enum": ["fuse", "cut", "common"]},
                                                "through": {"type": "boolean"}, "name": STR}, ["on", "outline"]),
    "part.step_edges": ("system", "part_draft", {"kind": {"enum": ["round", "bevel"]}, "r": NUMU(LENGTHS),
                                                 "edges": {"enum": ["upright", "top", "bottom", "all"]}, "name": STR},
                        ["kind", "r", "edges"]),
    "part.step_remove": ("system", "part_draft", {"step": STR}, ["step"]),
    "part.edit": ("system", "part", {"part": "@parts", "changes": CHANGES, "place": PLACE}, ["part"]),
    "part.add_layer": ("system", "part", {"part": "@parts", "thickness": NUMU(["mm", "cm", "m"])}, ["part"]),
    "part.remove": ("system", "part", {"part": "@parts", "all_instances": {"type": "boolean"}}, ["part"]),
    "part.material": ("system", "parts", {"parts": {"type": "array", "items": "@parts"}, "choice": CHOICE},
                      ["parts", "choice"]),
    "part.property": ("system", "part", {"part": "@parts", "name": STR, "value": {"type": ["number", "null"]},
                                         "unit": {"type": "string", "description": "the value's unit (g/cm3 for a "
                                                  "density, W/m/K, J/kg/K...): assistant.apply checks it and "
                                                  "converts to the property's own unit"}}, ["part", "name"]),
    "contact.set": ("system", "contacts", {"between": {"type": "array", "items": "@parts"},
                                           "resistance": NUMU(["m2K/W"])}, ["between"]),
    "effect.add": ("effects", "add_effect", {"kind": {"enum": list(fx.ORDER)}, "sub": STR,
                                             "parts": {"type": "array", "items": "@parts"}}, ["kind"]),
    "effect.set": ("effects", "effect", {"effect": STR, "amounts": AMOUNTS, "where": WHERE, "time": TIME, "sub": STR},
                   ["effect"]),
    "effect.remove": ("effects", "effect", {"effect": STR}, ["effect"]),
    "study.set_sentence": ("question", "sentence", {"text": STR}, ["text"]),
    "study.set_kind": ("question", "study", {"type": "@study_kinds", "duration": NUMU(["s", "min", "h", "day", "year"]),
                                             "vary": {"type": "array"}, "tries": {"type": "integer"},
                                             "have": {"type": "array"}}, []),
    "goal.add": ("question", "add_goal", {"quantity": STR}, []),
    "goal.set": ("question", "goal", {"goal": STR, "quantity": STR, "where": {"type": "array", "items": "@parts"},
                                      "which": STR, "when": {"enum": ["peak", "end"]}, "limit": LIMIT,
                                      "forms": {"type": "array"}}, ["goal"]),
    "goal.drop": ("question", "goal", {"goal": STR}, ["goal"]),
    "question.answer": ("model", "row", {"row": STR, "value": {}}, ["row"]),
    "model.rigor": ("model", "rigor", {"rigor": {"enum": ["sizing", "design", "publication", "safety"]}}, ["rigor"]),
    "phenomenon.add": ("model", "add_phenomenon", {"capability": STR, "parts": {"type": "array", "items": "@parts"},
                                                   "method": STR, "params": PARAMS}, ["capability", "parts"]),
    "phenomenon.set": ("model", "row", {"row": STR, "level": STR, "params": PARAMS}, ["row"]),
    "phenomenon.remove": ("model", "row", {"row": STR}, ["row"]),
    "solver.add": ("model", "add_solver", {"kind": {"enum": ["formula", "table"]}, "engine": STR, "usage": STR,
                                           "produces": {"type": "array"}, "needs": {"type": "array"},
                                           "formulas": {"type": "object"}, "path": STR,
                                           "parts": {"type": "array", "items": "@parts"}}, ["kind", "engine"]),
    "solver.set": ("model", "row", {"row": STR, "params": {"type": "object"}}, ["row"]),
    "solver.remove": ("model", "row", {"row": STR}, ["row"]),
    "link.set": ("model", "links", {"coupling": {"enum": ["explicit", "picard"]}, "iters": {"type": "integer"},
                                    "tol": {"type": "number"}, "relax": {"type": "number"}}, []),
}
# the edits of the part screen's draft: the only edits offered while it is open, and offered only then
DRAFT_TOOLS = ("part.step_add", "part.step_set", "part.step_remove", "part.step_draw", "part.step_edges")
DESCRIPTIONS = {
    "part.step_add": "The person is on the part screen, building one part step by step (the system digest's "
                     "`part_draft` holds the steps so far). Add a step: a box, a tube or a sphere, joined (fuse), cut "
                     "out (cut) or kept in common (common) with the steps before it; the first step has no op and no "
                     "place. A hole is a cut tube, `through` when it goes right through. Every size, distance and "
                     "count is the person's, quoted; one they did not say is asked (ask_person with `words: true`), "
                     "never given. OpenCASCADE builds the solid and refuses what is not one. What you make is shown "
                     "as a proposal: the person applies it.",
    "part.step_set": "Change a step of the part being built: its size, place, operation, copies or name. Only what "
                     "the person asked to change.",
    "part.step_remove": "Take a step out of the part being built.",
    "part.step_draw": "On the part screen: a shape drawn on a face of the part so far (x-, x+, y-, y+, z-, z+: z+ "
                      "is its top) or on one of its planes (xy, xz, yz), with holes inside it, then pulled out of the "
                      "face by `length` (fuse), cut into the part (`op` cut, `through` for right through, else "
                      "`length` deep) or turned by `angle` degrees about the drawing's upright `axis` v (or u). "
                      "Every size is the person's, quoted; one they did not say is asked (ask_person with `words: "
                      "true`), never given. The core judges the drawing (holes inside, nothing crossing) and refuses "
                      "what is not one solid.",
    "part.step_edges": "On the part screen: edges of the part so far rounded (kind round, `r` its radius) or "
                       "bevelled (kind bevel, `r` the distance on each face), picked by words: upright (along z), "
                       "top, bottom or all. The size is the person's, quoted; asked when they did not say it. The "
                       "core refuses a size that does not fit.",
    "part.add": "Add a part. To put it beside another part, give `place` (against, face, gap): never a centre "
                "you worked out. A size the person did not say is asked, not given.",
    "part.add_combined": "One solid made of pieces (boxes, tubes, spheres) the person described: `op` fuse joins "
                         "them, cut takes the `with` pieces out of `of`, common keeps what they share. OpenCASCADE "
                         "builds and measures it and refuses what is not one solid. Every size is the person's, "
                         "quoted; a size they did not say is asked, never given. A position they described in words "
                         "(on top of, spread evenly, in the middle, right through) is a rule (`on`, `spread`, "
                         "`centred_on`, `through`): the service works it out; never a position you computed. A "
                         "shape that cannot be made of boxes, tubes and spheres with sizes is not built: say so, "
                         "and that a STEP or BREP file can be brought in.",
    "part.material": "Give parts a material: a library id from catalog.search (check it with "
                     "assistant.check_material), or a recipe of substance ids.",
    "effect.set": "Set an effect's amounts ({value, unit}), its parts and its time shape.",
    "study.set_sentence": "Never called by the assistant: the person's sentence is used as typed.",
}
READS = {
    "thought.digest": ({"card": {"enum": ["system", "effects", "question", "model"]}}, ["card"],
                       "Read one card in short."),
    "study.checkup": ({}, [], "The model-free findings, blocking first."),
    "catalog.search": ({"kind": {"enum": ["material", "substance", "quantity", "effect", "phenomenon", "study_kind"]},
                        "query": STR}, ["kind", "query"], "Look up ids: never the whole catalogue."),
    "assistant.check_stated": ({"text": STR, "quote": STR, "value": {"type": "number"}, "unit": STR, "kind": STR},
                               ["text", "quote", "kind"], "Is the quote in the person's words, and does it say this "
                                                          "number with this unit?"),
    "assistant.check_material": ({"text": STR, "quote": STR, "material_id": STR}, ["text", "quote"],
                                 "Does the quote name exactly this library material?"),
    "ask_person": ({"questions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                              "required": ["prompt"],
                                                              "properties": {"fields": {"type": "array",
                                                                                        "items": STR},
                                                                             "prompt": STR, "why": STR,
                                                                             "words": {"type": "boolean"}}}}},
                   ["questions"], "Ask the person what they did not say: each question tied to card fields (paths "
                                  "<row id>/<field id>); their form comes from the field. A question no field "
                                  "holds (how it is heated, what 'too hot' means) is `words: true` with no fields: "
                                  "it writes nothing and its answer comes as the person's words. Never fill a "
                                  "number they did not say."),
}
SOURCE_RULE = ("Every tool call goes through assistant.apply, which checks it before the edit is made. Every value "
               "an edit writes has a source (`source`, or `sources` by parameter path): stated: the person said "
               "it; give their exact words in `quote` (or `quotes` by parameter path): the number with its unit "
               "must read from them, and a material must be named by them; catalogue: taken from the catalogue "
               "entry named in `catalogue` (its value exactly); proposed: your suggestion, shown and counted until "
               "the person confirms it, refused where the field is asked, never proposed (sizes, places, "
               "durations, limits, film coefficients, a material the library does not hold...): ask the person "
               "then. Never stated for a number the person did not say.")


def _fill(schema, vocab):
    if schema == "@parts":
        return {"enum": vocab["parts"]} if vocab["parts"] else dict(STR)
    if schema == "@study_kinds":
        return {"enum": vocab["study_kinds"]}
    if isinstance(schema, dict):
        return {k: _fill(v, vocab) for k, v in schema.items()}
    if isinstance(schema, list):
        return [_fill(v, vocab) for v in schema]
    return schema


def vocabulary(session):
    from . import catalog_api
    kinds = catalog_api.study_types()
    families = kinds["families"] if isinstance(kinds, dict) else kinds
    return {"parts": [b["name"] for b in geometry.scene(session)["bodies"]],
            "study_kinds": [t["id"] for f in families for t in f["types"]]}


def tools(session):
    vocab = vocabulary(session)
    out = []
    for name, (card, _row, params, required) in EDIT_PARAMS.items():
        if (name in DRAFT_TOOLS) != (session.part_draft is not None):
            continue            # on the part screen the draft is edited and nothing else; elsewhere never
        props = dict(params)
        if name != "study.set_sentence":
            props.update(COMMON)
        out.append({"name": name, "card": card,
                    "description": DESCRIPTIONS.get(name, f"The {card} card's edit {name}."),
                    "input_schema": _fill({"type": "object", "additionalProperties": False,
                                           "required": list(required), "properties": props}, vocab)})
    for name, (params, required, description) in READS.items():
        out.append({"name": name, "description": description,
                    "input_schema": _fill({"type": "object", "additionalProperties": False, "required": required,
                                           "properties": params}, vocab)})
    return {"version": "assistant/1", "count": len(out), "tools": out, "source_rule": SOURCE_RULE,
            "vocabulary": vocab}
