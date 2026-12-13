"""
The four thought cards: system, effects, question, model - each a
list of rows, a row closed (one keyed line and pills) or open (its form).
Built from the study on every call, as flow.build is; the service keeps no
open-row state: `open` names the one row whose form is wanted.

PROTOCOL.md "Thought cards" is the contract; protocol/fixtures/thought_*.json
are these functions' answers for the mockups' two stories.
"""

import copy
import re

from . import catalog_api, core, effects as fx, forms, geometry, units
from .session import ServiceError
from .texts import TEXTS, app
from .texts import core as ctext
from .words import Num, Word, say, word

CARDS = ("system", "effects", "question", "model")
RAIL = CARDS + ("answer",)
VERSION = "thought/1"

# Study types in plain words (the core's label rides beside as `real`).
PLAIN_TYPES = ("transient", "steady_state", "event", "lifetime", "design_point", "optimise", "calibrate",
               "map", "sensitivity", "uncertainty", "bound", "compare", "converge", "screen", "regression")
TRIES = ("uncertainty", "bound", "optimise", "converge", "design_point", "calibrate")
HAVE = {"calibrate": "measurement", "regression": "baseline"}
WHICH = ("max", "min", "volume_mean", "surface_mean", "probe", "mean", "sum", "fraction_above", "volume_above")


def study_text(text):
    return {"key": None, "text": str(text), "source": "study"}


def fmt(value):
    """A number as a card shows it: up to four significant figures."""
    if value is None:
        return ""
    value = float(value)
    if value == 0:
        return "0"
    if abs(value) >= 1e5 or abs(value) < 1e-3:
        return f"{value:.3g}"
    out = f"{value:.4g}"
    return out


def pill(pid, text, opens=None, tone="plain"):
    return {"id": pid, "text": text, "opens": opens, "tone": tone}


def field(fid, label, kind, value=None, unit=None, units_=None, default=None, required=False, assumed=False,
          source="you", hint=None, help=None, minimum=None, maximum=None, choices=None, **extra):
    out = {"id": fid, "label": label, "kind": kind, "value": value, "unit": unit,
           "units": list(units_) if units_ is not None else ([unit] if unit else []), "default": default,
           "required": bool(required), "assumed": bool(assumed), "from": source, "hint": hint, "help": help,
           "minimum": minimum, "maximum": maximum, "choices": choices}
    out.update(extra)
    return out


def row(rid, kind, name, line, pills=(), status="ok", refusal=None, parts=(), face=None,
        can_remove=True, form=None, **extra):
    out = {"id": rid, "kind": kind, "name": name, "line": line, "pills": list(pills), "status": status,
           "refusal": refusal, "highlight": {"parts": list(parts), "face": face}, "can_remove": bool(can_remove),
           "form": form}
    out.update(extra)
    return out


# ---------------------------------------------------------------------------
# the flow
# ---------------------------------------------------------------------------

def _complete(session, card_id, built=None):
    built = built or build_card(session, card_id)
    return built["complete"], built["needs"]


def flow(session, cards=None):
    """The four cards' heads and the rail."""
    cards = cards or {}
    heads = []
    for cid in CARDS:
        if cid == "model" and cid not in cards and not session.resolved:
            # the model is worked out when its card is read, never by the heads
            built = {"complete": False, "needs": app("model.needs.resolve")}
        else:
            built = cards.get(cid) or build_card(session, cid)
        heads.append({"id": cid, "title": app(f"thought.{cid}.title"), "label": app(f"rail.{cid}"),
                      "reached": cid in session.thought_reached, "complete": built["complete"],
                      "needs": built["needs"], "pending": _card_pending(session, cid)})
    current, rule = _current(session, heads)
    rail = []
    for cid in RAIL:
        head = next((h for h in heads if h["id"] == cid), None)
        if cid == current:
            state = "here"
        elif head is not None and head["complete"] and head["reached"]:
            state = "done"
        elif head is not None and head["reached"]:
            state = "open"
        else:
            state = "later"
        rail.append({"id": cid, "label": app(f"rail.{cid}"), "state": state})
    opened_as = ("copy" if session.copy_of else "file" if session.from_file
                 else "draft" if session.reopened_draft else "new")
    return {"version": VERSION, "rail": rail, "cards": heads, "current": current, "current_rule": rule,
            "title": study_title(session), "resolved": session.resolved, "opened_as": opened_as,
            "pending": _flow_pending(session),
            "file": session.file_info(),
            "said_on_load": [ctext(s, "g4materials.said_on_load") for s in session.said]
            + list(session.thought_said)}


def study_title(session):
    """The study's name: the person's words as typed, or the keyed
    "Untitled study" while it has none."""
    title = (session.study.title or "").strip()
    if not title or title == app("A1.default_title")["text"]:
        return app("A1.default_title")
    return {"key": None, "text": title, "source": "you"}


def _flow_pending(session):
    from . import assistant
    p = assistant.pending(session)
    return {"confirm": p["confirm"], "confirm_fields": p["confirm_fields"], "waiting": p["waiting"]}


def _card_pending(session, card_id):
    from . import assistant
    mine = {p: s for p, s in session.sources.items() if assistant.card_of(p.rsplit("/", 1)[0]) == card_id}
    return {"proposed": len([s for s in mine.values() if s == "proposed"]),
            "waiting": len([s for s in mine.values() if s == "waiting"])}


def _current(session, heads):
    if session.from_file and not session.thought_reached:
        return "model", app("thought.current.file")
    for head in heads:
        if not head["complete"]:
            return head["id"], app("thought.current.live")
    return (session.thought_reached[-1] if session.thought_reached else "model"), app("thought.current.all")


def stand(session, card_id):
    from . import flow as flow_
    if card_id not in CARDS:
        raise ServiceError("no_such_card", app("error.no_such_card", card=card_id))
    if card_id not in session.thought_reached:
        session.thought_reached.append(card_id)
    session.reached = {"station": card_id, "card": card_id, "at": flow_.now()}
    return session.reached


def build_card(session, card_id, open_=None):
    builders = {"system": system_card, "effects": effects_card, "question": question_card, "model": model_card}
    if card_id not in builders:
        raise ServiceError("no_such_card", app("error.no_such_card", card=card_id))
    with core.core_call():
        built = builders[card_id](session, open_ or {})
    ids = {r["id"] for r in built["rows"] + built.get("pending", [])}
    if card_id == "model" and open_ and open_.get("row") and open_["row"] not in ids:
        from . import modelcard
        alias = modelcard.row_alias(session, open_["row"], built["rows"])
        if alias != open_["row"]:
            # an old solver:<capability>#<index> id, accepted for one version
            return build_card(session, card_id, dict(open_, row=alias))
    if open_ and open_.get("row") and open_["row"] not in ids:
        # a layer of a layered part opens as the layered part's row
        m = LAYER.match(open_["row"])
        if m and m.group("prefix") in ids:
            return build_card(session, card_id, dict(open_, row=m.group("prefix")))
        raise ServiceError("no_such_row", app("thought.no_such_row", row=open_["row"]))
    return marked(session, built)


def marked(session, built):
    """Every row's marks and every open field's source; a row whose
    field waits for the person needs it, and so does its card."""
    from . import assistant
    assistant.decorate(session, built)
    for r in built["rows"]:
        if r.get("marks", {}).get("waiting") and r["status"] == "ok":
            r["status"] = "needs"
            r["refusal"] = app("assistant.row.waiting", count=r["marks"]["waiting"])
    if built["complete"] and any(r["status"] == "needs" for r in built["rows"]):
        built["complete"] = False
        built["needs"] = app("thought.needs.rows")
    return built


def reply(session, card_id, open_=None, refused=None):
    built = build_card(session, card_id, open_)
    if refused is not None:
        ids = {r["id"] for r in built["rows"]}
        m = LAYER.match(refused["row"])
        if refused["row"] not in ids and m and m.group("prefix") in ids:
            # a layer's refusal is said on its layered part's row
            refused = dict(refused, row=m.group("prefix"))
        for r in built["rows"]:
            if r["id"] == refused["row"]:
                r["refusal"], r["status"] = refused["text"], "refused"
    out = {"card": built, "flow": flow(session, {card_id: built})}
    if refused is not None:
        out["refused"] = refused
    if session.notes:
        out["notes"] = list(session.notes)
        session.notes = []
    return rounded(out)


def rounded(value):
    """Every float to 12 significant figures (0.19999999999999996 is sent
    as 0.2), forms and curves included."""
    if isinstance(value, float):
        return float(f"{value:.12g}") if value == value and value not in (float("inf"), float("-inf")) else value
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v) for v in value]
    return value


def _card(card_id, rows, assumptions=(), add=(), complete=True, needs=None, open_=None, **extra):
    out = {"id": card_id, "title": app(f"thought.{card_id}.title"), "note": app(f"thought.{card_id}.note"),
           "assumptions": list(assumptions), "rows": rows, "add": list(add), "complete": bool(complete),
           "needs": needs, "open": ({"row": open_.get("row"), "section": open_.get("section")}
                                    if open_ and open_.get("row") else None)}
    out.update(extra)
    return units.jsonable(out)


def _is_open(open_, rid):
    return bool(open_) and open_.get("row") == rid


# ---------------------------------------------------------------------------
# Card 1: system
# ---------------------------------------------------------------------------

LAYER = re.compile(r"^(?P<prefix>.+)_L(?P<n>\d+)$")
R_UNIT = "m2K/W"       # contact resistance: K per W/m2


def material_word(body):
    """What fills a part, as a Word with the id the app names it by:
    the library or named material's own name (its id), else a keyed word."""
    matter = body.get("matter") or {}
    named = matter.get("named_material")
    if named:
        return Word(named, id=named)
    if matter.get("label"):
        return Word(matter["label"], id=matter["label"])
    if body.get("filled"):
        return word(app("part.material.own_recipe"))
    if body.get("emptied"):
        return word(app("part.material.empty"))
    return word(app("part.material.none"))


def material_value(body):
    matter = body.get("matter") or {}
    if not body.get("filled"):
        return None
    named = matter.get("named_material")
    return {"id": named or matter.get("label"), "label": named or matter.get("label"),
            "named_material": named, "source": "mine" if named else ("library" if matter.get("label") else "custom")}


def _temperature(body):
    t = body.get("temperature_K")
    return Num(None if t is None else round(t - 273.15, 6), "C")


def part_line(session, body):
    size, unit = body.get("size") or {}, body.get("unit", "cm")
    common = dict(material=material_word(body), temperature=_temperature(body), part=body["name"])
    # a part a connected program solves is held by the file for its sake, not by the person
    held = ".held" if body.get("fixed_temperature") and fx.temperature_solver(session, body["name"]) is None else ""
    shape = body.get("shape")
    hollow = float(size.get("inner_diameter") or 0) > 0
    if shape == "box":
        return say(f"part.line.box{held}", x=Num(size.get("x"), unit), y=Num(size.get("y"), unit),
                   z=Num(size.get("z"), unit), **common)
    if shape == "tube":
        return say(f"part.line.tube{'.hollow' if hollow else ''}{held}", outer=Num(size.get("outer_diameter"), unit),
                   inner=Num(size.get("inner_diameter"), unit), length=Num(size.get("length"), unit), **common)
    if shape == "sphere":
        return say(f"part.line.sphere{'.hollow' if hollow else ''}{held}",
                   outer=Num(size.get("outer_diameter"), unit), inner=Num(size.get("inner_diameter"), unit), **common)
    part = body.get("part") or {}
    if shape == "cad" and part.get("size_m"):
        # a part from a file (or made of others): its box as OpenCASCADE measured it, in mm, and where it came from
        x, y, z = (_sig4(v * 1e3) for v in part["size_m"])
        kind = "made" if part.get("made") else "file"
        return say(f"part.line.cad.{kind}{held}", file=str(part.get("file") or ""), x=Num(x, "mm"), y=Num(y, "mm"),
                   z=Num(z, "mm"), **common)
    return say(f"part.line.other{held}", shape=str(shape), **common)


def layered_groups(scene):
    """Concentric shells named <prefix>_L1, _L2, ... (geometry.add_layered),
    by prefix: one shape around one centre. One layer is a layered part too
    when it is <prefix>_L1, solid inside (what "layered" with one layer
    writes); a lone part named "..._L2" is not."""
    found = {}
    for body in scene["bodies"]:
        m = LAYER.match(body["name"])
        if m and body.get("shape") in ("sphere", "tube") and not body.get("repeat_of"):
            found.setdefault(m.group("prefix"), []).append((int(m.group("n")), body))
    out = {}
    for prefix, members in found.items():
        members.sort(key=lambda x: x[0])
        bodies = [b for _n, b in members]
        if len({b["shape"] for b in bodies}) != 1:
            continue
        if len(bodies) == 1 and (members[0][0] != 1 or float((bodies[0].get("size") or {}).get(
                "inner_diameter") or 0) > 0):
            continue
        if len({tuple(round(c, 12) for c in b["centre_m"]) for b in bodies}) != 1:
            continue
        out[prefix] = bodies
    return out


def layered_line(prefix, bodies):
    outer = bodies[-1]
    size, unit = outer.get("size") or {}, outer.get("unit", "cm")
    shape = outer["shape"]
    return say(f"part.line.layered.{shape}", count=len(bodies), outer=Num(size.get("outer_diameter"), unit),
               length=Num(size.get("length"), unit), temperature=_temperature(bodies[0]), part=prefix)


def layered_form(session, prefix, bodies):
    unit = bodies[-1].get("unit", "cm")
    layers = []
    for n, body in enumerate(bodies, 1):
        size = body.get("size") or {}
        thickness = (float(size.get("outer_diameter") or 0) - float(size.get("inner_diameter") or 0)) / 2.0
        layers.append({"part": body["name"], "name": say("part.layer.name", n=n),
                       "line": say("part.layer.line", thickness=Num(thickness, unit), material=material_word(body)),
                       "fields": [field("thickness", app("part.field.thickness"), "number_unit", thickness, unit,
                                        ["mm", "cm", "m"], minimum=0, minimum_exclusive=True),
                                  field("material", app("part.field.material"), "material", material_value(body),
                                        search="catalog.search", search_kind="material",
                                        required=not body.get("filled") and not body.get("emptied")),
                                  field("temperature", app("part.field.start"), "number_unit",
                                        _temperature(body).value, "C", ["C", "K"])]})
    last = layers[-1]["fields"][0]
    add_layer = {"id": "layer", "label": app("part.layer.add"), "method": "part.add_layer",
                 "params": {"part": prefix}, "default": {"thickness": {"value": last["value"], "unit": last["unit"]}}}
    return {"sections": [{"id": "layers", "label": app("part.section.layers"), "layers": layers, "fields": [],
                          "add": add_layer, "info": [app("part.layer.help", prefix=prefix)]}],
            "remove": app("part.remove"), "focus": "layers"}


def system_card(session, open_):
    scene = geometry.scene(session)
    rows = []
    names = []
    groups = layered_groups(scene)
    in_group = {b["name"]: prefix for prefix, bodies in groups.items() for b in bodies}
    done = set()
    for body in scene["bodies"]:
        if body.get("repeat_of"):
            continue
        name = body["name"]
        names.append(name)
        if name in in_group:
            prefix = in_group[name]
            if prefix in done:
                continue
            done.add(prefix)
            bodies = groups[prefix]
            needs = next((app("A3.pick_or_empty") for b in bodies
                          if not b.get("filled") and not b.get("emptied") and not session.from_file), None)
            r = row(f"part:{prefix}", "part", study_text(prefix), layered_line(prefix, bodies),
                    status="needs" if needs else "ok", refusal=needs, parts=[b["name"] for b in bodies],
                    shape="layered", layers=[b["name"] for b in bodies], editable=True)
            if _is_open(open_, r["id"]):
                r["form"] = layered_form(session, prefix, bodies)
            rows.append(r)
            continue
        needs = None
        if not body.get("filled") and not body.get("emptied") and not session.from_file:
            needs = app("A3.pick_or_empty")
        rel = (session.placements or {}).get(name)
        r = row(f"part:{name}", "part", study_text(name), part_line(session, body),
                status="needs" if needs else "ok", refusal=needs, parts=[name],
                shape=body.get("shape"), editable=bool(body.get("editable")),
                place=dict(rel) if rel else None, place_line=place_line(rel))
        if _is_open(open_, r["id"]):
            r["form"] = part_form(session, body, scene)
        rows.append(r)
    for rep in scene.get("repeated_parts") or []:
        rows.append(row(f"part:{rep['name']}", "part", study_text(rep["name"]),
                        say("part.line.repeated", count=len(rep.get("instances") or []), part=rep["name"]),
                        parts=rep.get("instances") or [], shape=rep.get("shape")))
    contacts = contacts_row(session, open_)
    if contacts is not None:
        rows.append(contacts)
    filled = [b for b in scene["bodies"] if b.get("filled")]
    needs = None
    if not names:
        needs = app("A2.required")
    elif not filled:
        needs = app("A3.required")
    elif any(r["status"] == "needs" for r in rows):
        needs = app("thought.needs.rows")
    add = [{"id": "part", "label": app("add.part"), "available": True, "defaults": DEFAULT_SIZE},
           {"id": "layered", "label": app("add.layered"), "available": True, "defaults": DEFAULT_LAYERS},
           # the panel picks the file, shows geometry.part_file_look, then calls part.add_file
           {"id": "part_file", "label": app("add.part_file"), "available": True, "method": "part.add_file",
            "look": "geometry.part_file_look", "kinds": [".step", ".stp", ".brep", ".brp"]}]
    # parts that overlap are said on the card, on each row they touch
    from . import assistant
    overlaps = [f for f in assistant.geometry_findings(session) if f["id"].startswith("overlap:")]
    for f in overlaps:
        a, b = f["id"][len("overlap:"):].split("|", 1)
        for r in rows:
            for mine, other in ((a, b), (b, a)):
                if mine in r["highlight"]["parts"] and r["kind"] == "part":
                    r.setdefault("overlaps", []).append(other)
    findings = [{"id": f["id"], "severity": f["severity"], "row": f["row"], "text": f["text"]} for f in overlaps]
    findings += _stated_faces(session)
    return _card("system", rows, add=add, complete=needs is None, needs=needs, open_=open_, findings=findings)


def _stated_faces(session):
    """A face two parts of one file share (a stated interface, cadpart.add) that the shapes as placed do not
    share: the parts were moved apart, the file's record unchanged, and the core refuses the stated face at
    compile. Where the shapes do share it, the core finds it and its solvers carry heat
    across it, and nothing is said. Asked of the shapes whatever their
    material: the spec's own interfaces leave out a part with none, and the face is the geometry's."""
    stated = [[str(b) for b in entry.get("between") or []] for entry in session.spec.config.get("interfaces") or []]
    stated = [pair for pair in stated if len(pair) == 2]
    if not stated:
        return []
    import g4regions
    try:
        found = {"|".join(sorted((a, b))) for a, b, area, _d in
                 g4regions.find_interfaces([r.volume for r in session.spec.region_list() if r.volume]) if area > 0}
    except Exception:
        return []               # nothing measured, nothing claimed
    out = []
    for entry in session.spec.config.get("interfaces") or []:
        between = [str(b) for b in entry.get("between") or []]
        if len(between) != 2 or "|".join(sorted(between)) in found:
            continue
        area = sum(float((sig or {}).get("area") or 0.0) for sig in entry.get("faces") or []) * 1e4
        out.append({"id": f"stated:{'|'.join(sorted(between))}", "severity": "attention", "row": f"part:{between[0]}",
                    "text": say("contact.stated.apart", a=between[0], b=between[1],
                                area=Num(round(area, 4), "cm2"))})
    return out


DEFAULT_SIZE = {"box": {"size": {"x": 10, "y": 10, "z": 10}, "unit": "cm"},
                "tube": {"size": {"outer_diameter": 5, "inner_diameter": 0, "length": 10}, "unit": "cm"},
                "sphere": {"size": {"outer_diameter": 10, "inner_diameter": 0}, "unit": "cm"}}
DEFAULT_LAYERS = {"shape": "sphere", "thicknesses": [1.0], "unit": "cm"}


def contact_conditions(session):
    """The sentences that apply to every contact resistance, and why one
    cannot be given now (l.3699-3736 of g4domain)."""
    said = [app("contact.resistance.one_per_part"), app("contact.resistance.profile_only")]
    lone = fx.without_axis(session)
    why_not = None
    if lone:
        why_not = app("contact.resistance.no_axis", parts=", ".join(lone), bodies=lone)
    elif any(e.get("kind") == "heat_loss" for e in session.effects or []):
        why_not = app("effects.loss.not_on_profile")
    return said, why_not


def contacts_row(session, open_):
    """The contacts the core finds, as a list; no row when nothing touches."""
    try:
        found = list(session.spec.interfaces())
    except Exception as error:
        return row("contacts", "contacts", app("contacts.name"), ctext(str(error), "g4regions.SystemSpec.interfaces"),
                   status="refused", can_remove=False, contacts=[])
    if not found:
        return None
    fx.sync(session)
    stated = session.contact_resistance or {}
    # what acts on each contact, and whose it is: a part's
    # resistance acts on every contact it has
    plan = fx.contact_plan(session)
    acting = plan["acting"] if plan["conflict"] is None else {}
    entries = []
    for a, b, area, distance in found:
        key = "|".join(sorted((a, b)))
        now = acting.get(key)
        resistance = now["value"] if now else None
        area_cm2 = Num(area * 1e4, "cm2")
        if now and key in stated:
            line = say("contact.line.carried", a=a, b=b, area=area_cm2, resistance=Num(resistance, R_UNIT),
                       by=now["by"])
        elif now:
            line = say("contact.line.follows", a=a, b=b, area=area_cm2, resistance=Num(resistance, R_UNIT),
                       by=now["by"])
        else:
            line = say("contact.line.none", a=a, b=b, area=area_cm2)
        entries.append({"id": f"contact:{key}", "between": [a, b], "area_m2": area, "distance_m": distance,
                        "resistance": ({"value": resistance, "unit": R_UNIT} if resistance else None),
                        "stated": ({"value": stated[key], "unit": R_UNIT} if stated.get(key) else None),
                        "carried_by": now["by"] if now else None, "line": line})
    with_r = sum(1 for e in entries if e["resistance"])
    line = (say("contacts.line.some", count=len(entries), stated=with_r) if with_r
            else say("contacts.line", count=len(entries)))
    r = row("contacts", "contacts", app("contacts.name"), line, can_remove=False, contacts=entries,
            parts=sorted({p for e in entries for p in e["between"]}))
    if _is_open(open_, "contacts"):
        said, why_not = contact_conditions(session)
        count = {}
        for e in entries:
            for p in e["between"]:
                count[p] = count.get(p, 0) + 1
        sections = [{"id": "contacts", "label": app("contacts.name"), "info": said, "fields": [
            field(e["id"], e["line"], "number_unit", (e["resistance"] or {}).get("value"), R_UNIT, [R_UNIT],
                  minimum=0, minimum_exclusive=True, empty_means=app("contact.resistance.none"),
                  help=app("contact.resistance.help"), between=e["between"], area=Num(e["area_m2"] * 1e4, "cm2").__dict__,
                  carried_by=e["carried_by"], stated=e["stated"],
                  available=why_not is None or bool(e["resistance"]), why_not=why_not)
            for e in entries]}]
        many = sorted(p for p, n in count.items() if n > 1)
        if many:
            # two contacts of one part cannot differ: the value per part
            sections.append({"id": "per_part", "label": app("contact.per_part.label"),
                             "info": [app("contact.per_part.info")], "method": "contact.set", "fields": [
                field(f"part:{p}", say("contact.per_part.field", part=p), "number_unit",
                      plan["carry"].get(p) if plan["conflict"] is None else None, R_UNIT, [R_UNIT],
                      minimum=0, minimum_exclusive=True, empty_means=app("contact.resistance.none"),
                      part=p, contacts=[e["id"] for e in entries if p in e["between"]],
                      available=why_not is None, why_not=why_not) for p in many]})
        r["form"] = {"sections": sections, "focus": entries[0]["id"]}
    return r


def _sf3(value):
    return float(f"{float(value):.3g}")


MIX_RULES = ("geometric", "mass", "volume", "mole")


def _mix_rule(prop):
    """The mixing rule a mixed value was made by, as a keyed word (the core
    says it in its source: "geometric mixing of 2")."""
    text = ((prop.get("source") or {}).get("text") or "").lower()
    rule = next((r for r in MIX_RULES if text.startswith(r)), None)
    if rule is None:
        return Word(text or "mixing", id=None)
    return word(app(f"part.mix.rule.{rule}"))


def _custom_mix(session, part):
    """Whether the part is filled with a mix the person described (not a
    material of the library): its values were never the catalogue's."""
    import g4molecule
    region = session.spec.regions.get(part)
    mixture = getattr(region, "mixture", None)
    if mixture is None:
        return False
    name = getattr(region, "material_name", None) or getattr(mixture, "name", None)
    try:
        return g4molecule.material(name) is None if name else True
    except Exception:
        return True


def _property_entry(p, custom):
    """One property of the part's material as the form shows it: a mixed
    value marked an estimate, its rule named, to three figures, with no "back
    to the catalogue's value" (there is none)."""
    mixed = p.get("tier") == "mixed"
    out = {"name": p["name"], "label": ctext(p["label"], "g4props"), "value": p["value"], "unit": p["unit"],
           "tier": p["tier"], "source": p["source"], "estimate": mixed}
    if mixed and p.get("value") is not None:
        out["shown"] = Num(_sf3(p["value"]), p["unit"]).__dict__
        out["rule"] = _mix_rule(p).__dict__
    out["back_to_catalogue"] = not mixed and not custom
    return out


def place_line(rel):
    """"leans on A's +x face": a part's placement against a face, keyed, or None."""
    if not rel or not rel.get("against"):
        return None
    face = rel.get("face")
    face_word = word(app(f"face.{face}")) if f"face.{face}" in TEXTS else Word(str(face), id=face)
    out = say("part.place.leans", against=rel["against"], face=face_word)
    out["args"]["face_id"] = face
    return out


def _sig4(v):
    """Four figures for showing a part's measured box and volume: OpenCASCADE's box carries its tolerance in
    the last digits (60.0002 mm for a 60 mm edge). Shown only; the record keeps every digit."""
    from math import floor, log10
    v = float(v or 0)
    return 0.0 if v == 0 else round(v, 3 - int(floor(log10(abs(v)))))


def _file_field(body):
    """A part from a file: where it came from and its size as OpenCASCADE measured it, read, not edited."""
    part = body.get("part") or {}
    size = part.get("size_m") or [0, 0, 0]
    unit = part.get("declared_unit") or part.get("stated_unit")
    return field("part_file", app("part.field.part_file"), "part_file",
                 {"file": part.get("file"), "made": bool(part.get("made")),
                  "size_mm": [round(v * 1e3, 6) for v in size],
                  "volume_cm3": (part.get("volume_m3") or 0) * 1e6, "unit": unit},
                 display=say("part.file.line" if not part.get("made") else "part.file.made",
                             file=str(part.get("file") or ""), x=Num(_sig4(size[0] * 1e3), "mm"),
                             y=Num(_sig4(size[1] * 1e3), "mm"), z=Num(_sig4(size[2] * 1e3), "mm"),
                             volume=Num(_sig4((part.get("volume_m3") or 0) * 1e6), "cm3"), unit=str(unit or "")),
                 help=app("part.file.help"))


def _recipe_field(session, body):
    """A part made of others: its pieces and the one operation, read, not edited (field part_recipe). Size and volume from the record OpenCASCADE measured."""
    from . import cadpart
    _index, volume = geometry._description_of(session.spec, body.get("edit_name") or body["name"])
    recipe = cadpart.recipe_of(volume) or {"op": None, "operands": []}
    row = f"part:{body['name']}"
    for piece in recipe["operands"]:
        here = "of" if piece["role"] == "of" else f"with.{piece['index'] - 1}"
        piece["sources"] = {k: session.sources[f"{row}/{here}.{k}"] for k in ("size", "position")
                            if f"{row}/{here}.{k}" in session.sources}
    part = body.get("part") or {}
    size = part.get("size_m") or [0, 0, 0]
    pieces = len(recipe["operands"])
    op = recipe.get("op") if recipe.get("op") in cadpart.OPERATIONS + ("mixed",) else "fuse"
    return field("part_recipe", app("part.field.part_recipe"), "part_recipe",
                 dict(recipe, size_mm=[_sig4(v * 1e3) for v in size],
                      volume_cm3=_sig4((part.get("volume_m3") or 0) * 1e6)),
                 display=say(f"part.recipe.{op}", count=pieces, x=Num(_sig4(size[0] * 1e3), "mm"),
                             y=Num(_sig4(size[1] * 1e3), "mm"), z=Num(_sig4(size[2] * 1e3), "mm"),
                             volume=Num(_sig4((part.get("volume_m3") or 0) * 1e6), "cm3")))


def part_form(session, body, scene):
    name = body["name"]
    shape = body.get("shape")
    props = {p["name"]: p for p in geometry.properties(session, name, ["conductivity", "specific_heat"])} \
        if body.get("filled") else {}
    matter = body.get("matter") or {}
    custom = _custom_mix(session, name)
    rel = (session.placements or {}).get(name)
    others = [b["name"] for b in scene["bodies"] if b["name"] != name and not b.get("repeat_of")]
    from_file = shape == "cad"
    # a part from a file keeps its shape: the file is its shape (geometry.edit_body refuses a change, not_edited)
    made = bool((body.get("part") or {}).get("made"))
    shapes = ([{"id": "cad", "label": app("part.shape.made" if made else "part.shape.cad"), "chosen": True}]
              if from_file else
              [{"id": s, "label": app(f"part.shape.{s}"), "chosen": s == shape}
               for s in ("box", "tube", "sphere", "layered")])
    size = body.get("size") or {}
    unit = body.get("unit", "cm")
    info = []
    k, cp, rho = props.get("conductivity"), props.get("specific_heat"), matter.get("density_g_cm3")
    if k and cp and k.get("value") is not None and cp.get("value") is not None:
        if "mixed" in (k.get("tier"), cp.get("tier")):
            # a mixed value is an estimate by a mixing rule: said so, to three figures
            info.append(say("part.properties.line.estimate", k=Num(_sf3(k["value"]), "W/m/K"),
                            cp=Num(_sf3(cp["value"]), "J/kg/K"), rho=Num(rho, "g/cm3"),
                            k_rule=_mix_rule(k), cp_rule=_mix_rule(cp), k_tier=k.get("tier"), cp_tier=cp.get("tier")))
        else:
            info.append(say("part.properties.line", k=Num(k["value"], "W/m/K"), cp=Num(cp["value"], "J/kg/K"),
                            rho=Num(rho, "g/cm3"), k_tier=k.get("tier"), cp_tier=cp.get("tier")))
    named = matter.get("named_material")
    if named:
        sharing = [b["name"] for b in scene["bodies"] if (b.get("matter") or {}).get("named_material") == named]
        info.append(say("part.property.shared", material=Word(named, id=named), parts=sharing))
    info.append(app("part.property.own"))
    same = [b["name"] for b in scene["bodies"] if b["name"] != name and named
            and (b.get("matter") or {}).get("named_material") == named]
    temp_c = round(float(body.get("temperature_K") or 293.15) - 273.15, 6)
    hollow = shape in ("tube", "sphere")
    return {"sections": [
        {"id": "shape", "label": app("part.section.shape"), "fields": [
            field("name", app("part.field.name"), "text", name, writes="part.edit {changes: {name}}"),
            field("shape", app("part.field.shape"), "choice", shape, choices=shapes),
            ((_recipe_field(session, body) if (body.get("part") or {}).get("made") else _file_field(body))
             if from_file else
             field("size", app("part.field.size"), "size", size, unit, ["mm", "cm", "m"],
                   minimum=0, help=app("part.field.size.help"))),
            field("temperature", app("part.field.start"), "number_unit", temp_c, "C", ["C", "K"],
                  default={"value": 20, "unit": "C"}, assumed=abs(temp_c - 20) < 1e-9,
                  source="default" if abs(temp_c - 20) < 1e-9 else "you",
                  held=bool(body.get("fixed_temperature")))]},
        {"id": "material", "label": app("part.section.material"), "fields": [
            field("material", app("part.field.material"), "material", material_value(body),
                  search="catalog.search", search_kind="material", required=not body.get("filled") and not body.get("emptied")),
            field("same_as", app("part.field.same_as"), "parts", same,
                  choices=[{"id": o, "label": study_text(o)} for o in others])]
            + ([field("density", app("part.field.density"), "number_unit", rho, "g/cm3", ["g/cm3"], minimum=0,
                      minimum_exclusive=True, writes="part.property {name: density, value}")] if custom else []),
         "info": info,
         "properties": [_property_entry(p, custom) for p in props.values()]},
        {"id": "place", "label": app("part.section.place"), "fields": [
            # a part from a file is placed by its position: it has no centred box to lean with (part.place.file_part)
            *([] if from_file else [
                field("place", app("part.field.place"), "place", dict(rel) if rel else None,
                      display=place_line(rel), writes="part.edit {place: {against, face, gap?}}",
                      choices=[{"id": o, "label": study_text(o)} for o in others])]),
            field("position", app("part.field.position"), "position",
                  {k: body["position"][k] for k in ("x", "y", "z")}, body["position"].get("unit", "cm"),
                  ["mm", "cm", "m"]),
            field("mother", app("part.field.mother"), "choice", body.get("mother", "World"),
                  choices=[{"id": "World", "label": app("part.mother.world")}]
                  + [{"id": o, "label": study_text(o)} for o in others]),
            field("turn", app("part.field.turn"), "turn", body.get("rotation"),
                  display=app("part.turn.none") if not body.get("rotation") else None),
            field("repeat", app("part.field.repeat"), "repeat", body.get("repeat"),
                  display=app("part.repeat.none") if not body.get("repeat") else None),
            # hollow is a tube's or a sphere's; a part from a file is as its file draws it
            *([] if from_file else [
                field("inner", app("part.field.hollow"), "number_unit",
                      {"value": size.get("inner_diameter"), "unit": unit} if hollow else None, unit, ["mm", "cm", "m"],
                      minimum=0, available=hollow, why_not=None if hollow else app("part.hollow.box"),
                      writes="part.edit {changes: {inner: {value, unit}}}")])]}],
        "remove": app("part.remove"),
        "focus": "size"}


# ---------------------------------------------------------------------------
# Card 2: effects
# ---------------------------------------------------------------------------

def _amount(amount):
    """An amount as a Num: the person's value in the unit they typed."""
    if not amount or amount.get("value") in (None, ""):
        return Num(None, (amount or {}).get("unit") or "")
    return Num(amount["value"], amount.get("unit") or "")


def effect_line(session, e):
    a = e.get("amounts") or {}
    kind = e["kind"]
    if kind == "heat_loss":
        return say("effect.line.heat_loss", t=_amount(a.get("surroundings")), h=_amount(a.get("h")))
    if kind == "fluid_cooling":
        return say("effect.line.fluid_cooling", t=_amount(a.get("inlet")), flow=_amount(a.get("flow")))
    if kind == "held":
        return say("effect.line.held", t=_amount(a.get("temperature")))
    if kind == "as_stated":
        core_ = e.get("core") or {}
        text = ""
        if "load" in core_:
            import g4study
            text = g4study.Applied.from_dict(core_["load"]).describe()
        return ctext(text or str(core_), "g4study (as the file states it)")
    amount = _amount(a.get(fx.main_amount_name(e)))
    parts = fx._parts(session, e)
    if len(parts) > 1 and not (e.get("where") or {}).get("parts") == []:
        return say("effects.amount.each", amount=amount, parts=parts)
    return say("effect.line.heating" if kind == "heating" else "effect.line.amount", amount=amount)


def where_pill(session, e):
    where = e.get("where") or {}
    if where.get("choose"):
        return pill("where", app("effect.where.choose"), "where", "warn")
    if "part" in where:
        return pill("where", say("effect.where.face", face=word(app(f"face.{where['face']}")), part=where["part"]),
                    "where", "chosen")
    parts = list(where.get("parts") or [])
    if not parts:
        return pill("where", app("effect.where.every"), "where")
    if len(parts) == 1:
        return pill("where", say("effect.where.whole", part=parts[0]), "where")
    return pill("where", say("effect.where.parts", parts=parts), "where")


def time_pill(e):
    time = e.get("time") or {"shape": "constant"}
    kind = e["kind"]
    shape = time.get("shape", "constant")
    if not fx.KINDS.get(kind, {}).get("time"):
        return pill("time", app("time.constant"), None, "muted")
    if fx.time_gaps(e):
        return pill("time", app(f"time.{shape}"), "time", "warn")
    if shape == "pulse":
        start = fx._seconds(time.get("start"))
        end = start + fx._seconds(time.get("lasts"), 1.0)
        typed = (time.get("lasts") or {}).get("unit") or (time.get("start") or {}).get("unit") or "s"
        unit = units.time_unit(typed)
        f = units.TIME[unit]
        return pill("time", say("time.pulse.line", **{"from": Num(start / f, unit), "to": Num(end / f, unit)}),
                    "time", "chosen")
    return pill("time", app(f"time.{shape}"), "time", "chosen" if shape != "constant" else "plain")


def _duration(session):
    if not session.study.needs_clock():
        return None
    return float(session.study.schedule.get("t_end", 3600.0))


def effects_card(session, open_):
    fx.sync(session)
    filled = [r.name for r in session.view().filled()]
    rows = []
    combined = fx.combined_on(session, _duration(session))
    for e in session.effects:
        if e.get("assumed"):
            continue
        needs = fx.missing(e)
        parts = fx._parts(session, e)
        face = (e.get("where") or {}).get("face")
        read_only = bool(e.get("read_only"))
        r = row(f"effect:{e['id']}", "effect", app(f"effect.kind.{e['kind']}"),
                effect_line(session, e) if not read_only else e["read_only"],
                [where_pill(session, e), time_pill(e)], status="needs" if needs else "ok", refusal=needs,
                parts=parts, face={"part": parts[0], "face": face} if face else None,
                effect=copy.deepcopy(e), can_remove=not read_only, editable=not read_only)
        if _is_open(open_, r["id"]):
            r["form"] = effect_form(session, e, open_.get("section"))
            if read_only:
                r["form"] = {"sections": [{"id": "read_only", "label": None, "fields": [],
                                           "info": [e["read_only"]]}], "focus": "read_only"}
            for s in r["form"]["sections"]:
                if s["id"] == "time":
                    # what the part receives: the sum of its sources
                    s["combined"] = [c for c in combined if e["id"] in c["effects"]]
        rows.append(r)
    # heat a solver of the model gives a part: said, read-only
    from . import modelcard
    for h in modelcard._solver_heated(session):
        name = h["name"]
        rows.append(row(f"from_model:{h['solver']}", "from_model", app("effects.from_model.name"),
                        say("effects.heated_by_solver", solver=word(name) if name.get("key")
                            else Word(name["text"], id=h["solver"]), parts=h["parts"]),
                        parts=h["parts"], can_remove=False, editable=False, solver=h["solver"], edit_at="model"))
    needs = app("thought.needs.rows") if any(r["status"] == "needs" for r in rows) else None
    return _card("effects", rows, assumptions=assumptions(session, filled), add=effect_kinds(session),
                 complete=needs is None, needs=needs, open_=open_,
                 combined=[{k: v for k, v in c.items() if k != "curve"} for c in combined])


def effect_kinds(session):
    import g4catalog
    view = session.view()
    regions = view.filled() or view.regions
    out = []
    filled = [r.name for r in view.filled()]
    for kind in fx.ORDER:
        spec = fx.KINDS[kind]
        applies = [r.name for r in regions if g4catalog.applies(spec["applies"], r, view)]
        why_not = None if applies else app("effects.kind.applies_nowhere")
        if applies:
            # the offer is what effect.add would do now: refused there, not offered here
            applies, why_not = _add_would(session, kind, applies, filled)
        out.append({"id": f"effect:{kind}", "kind": kind, "label": app(f"effect.kind.{kind}"), "group": spec["group"],
                    "applies_to": applies, "available": bool(applies), "why_not": why_not,
                    "time_shapes": spec["time"], "faces": spec["faces"]})
    out.append({"id": "other", "kind": None, "label": app("effect.kind.other"), "group": "toggle", "available": True})
    return out


def _add_would(session, kind, applies, filled):
    """(the parts an effect of this kind may be added on now, why not where
    none): effect.add's own check run on the place it would take (every
    part for a heat loss, the one part of a one-part study), or part by part
    where the person would choose."""
    def refusal(where):
        try:
            fx.check(session, {"id": None, "kind": kind, "amounts": {}, "where": where,
                               "time": {"shape": "constant"}, "sub": "stress" if kind == "mechanical" else None})
        except ServiceError as error:
            text = error.text
            if isinstance(text, dict) and text.get("key") == "effects.loss.not_on_profile":
                text = app("effects.loss.not_on_profile.offer")
            return text
        return None
    if kind == "pressure":
        where = {"parts": []}
    elif len(filled) == 1:
        where = {"parts": [filled[0]]}
    else:
        where = None
    if where is not None:
        why = refusal(where)
        return ([], why) if why else (applies, None)
    passing, last = [], None
    for part in applies:
        why = refusal({"parts": [part]})
        if why:
            last = why
        else:
            passing.append(part)
    return passing, (None if passing else last)


def assumptions(session, filled):
    out = []
    effs = [e for e in session.effects if not e.get("assumed")]
    heated = set()
    losing = set()
    for e in effs:
        parts = set(fx._parts(session, e))
        if e["kind"] in ("heating", "dose"):
            heated |= parts
        if e["kind"] in ("heat_loss", "fluid_cooling", "held"):
            losing |= parts
    pressure = next((e for e in session.effects if e["kind"] == "pressure"), None)
    p_words = _amount((pressure or {}).get("amounts", {}).get("pressure")) if pressure else Num(1, "atm")
    if pressure is None or abs(float(fx.main_value(pressure) or 0) - 101325.0) < 1e-6:
        p_words = Num(1, "atm")
    # what the model itself does to a part is no "nothing":
    # a solver that heats it, a loss the file states
    from . import model as model_, modelcard
    solver_heated = {p for h in modelcard._solver_heated(session) for p in h["parts"]}
    for p in filled:
        if p not in losing and any(not fx.owned(d) and (d.capability in model_.LOSS_CAPABILITIES or d.capability == "heat")
                                   and (not d.where or p in d.where) for d in session.study.domains):
            if not model_.insulated(session.study, p):
                losing.add(p)
    if not effs and not solver_heated and not (losing & set(filled)):
        out.append({"id": "nothing", "text": say("effects.assume.nothing", pressure=p_words),
                    "about": {"kind": None, "parts": filled}})
        return out
    # "nothing heats A, B" is not said beside the heater rows: it states the
    # obvious; the sentences that change the answer stay
    insulated = [p for p in filled if p not in losing]
    if insulated:
        touching = []
        try:
            for a, b, _area, _d in session.spec.interfaces():
                touching += [a, b]
        except Exception:
            pass
        alone = [p for p in insulated if p not in touching or not losing]
        neighbours = [p for p in insulated if p in touching and losing]
        if alone:
            out.append({"id": "insulated", "text": say("effects.assume.insulated", parts=alone, count=len(alone)),
                        "about": {"kind": "heat_loss", "parts": alone}})
        if neighbours:
            out.append({"id": "insulated_neighbours",
                        "text": say("effects.assume.insulated_neighbours", parts=neighbours, count=len(neighbours)),
                        "about": {"kind": "heat_loss", "parts": neighbours}})
    # the ambient pressure is said in the first-moment sentence only; once an
    # effect exists it is folded away (a pressure the person set is a row)
    return out


# the catalogue's typical values (g4catalog Load.typical), keyed: (name, shown, raw in the load's unit)
TYPICAL = {
    "heat_load": [("small", Num(100, "W"), 100.0), ("kilowatt", Num(1, "kW"), 1000.0)],
    "ambient_pressure": [("sea_level", Num(1, "atm"), 101325.0), ("vacuum", Num(0, "Pa"), 0.0),
                         ("pwr", Num(155, "bar"), 15500000.0), ("bwr", Num(70, "bar"), 7000000.0),
                         ("cylinder", Num(200, "bar"), 20000000.0)],
    "dose_rate": [("gamma_cell", Num(10, "Gy/s"), 10.0), ("in_reactor", Num(1000, "Gy/s"), 1000.0)],
    "applied_stress": [("round", Num(100, "MPa"), 100000000.0), ("half_yield", Num(100, "MPa"), 100000000.0)],
    "neutron_flux": [("research", Num(1e13, "n/cm2/s"), 1e13), ("power", Num(1e14, "n/cm2/s"), 1e14)],
}


def _amount_field(fid, label_key, amount, unit, units_, required=True, hint=None, help=None, **extra):
    value = (amount or {}).get("value")
    shown_unit = (amount or {}).get("unit") or unit
    return field(fid, app(label_key), "number_unit", value, shown_unit, units_, required=required,
                 hint=hint, help=help, **extra)


def amount_fields(session, e):
    import g4catalog
    a = e.get("amounts") or {}
    kind = e["kind"]
    out = []
    if kind == "heat_loss":
        h_help = next((p.help for p in g4catalog.capability("convection").method("correlation").params
                       if p.name == "h"), "")
        out.append(_amount_field("surroundings", "effect.amount.surroundings", a.get("surroundings"), "C", ["C", "K"]))
        out.append(_amount_field("h", "effect.amount.h", a.get("h"), "W/m2/K", fx.H_UNITS, minimum=0,
                                 hint=ctext(h_help, "g4catalog convection.correlation h (help)")))
        return out
    if kind == "fluid_cooling":
        wall = {p.name: p for p in g4catalog.capability("convection").method("wall_film").params}
        out.append(_amount_field("inlet", "effect.amount.inlet", a.get("inlet"), "C", ["C", "K"]))
        out.append(_amount_field("flow", "effect.amount.flow", a.get("flow"), "kg/s", ["kg/s"], minimum=0,
                                 minimum_exclusive=True))
        corr_h = next((p.help for p in g4catalog.capability("convection").method("correlation").params
                       if p.name == "h"), "")
        out.append(_amount_field("h", "effect.amount.h", a.get("h"), "W/m2/K", fx.H_UNITS, required=False,
                                 minimum=0, hint=ctext(corr_h, "g4catalog convection.correlation h (help)"),
                                 help=ctext(wall["h"].help, "g4catalog convection.wall_film h (help)"),
                                 or_section="channel"))
        cp = a.get("cp") or {"value": fx.CP_DEFAULT, "unit": "J/kg/K"}
        out.append(field("cp", app("effect.amount.cp"), "number_unit", cp["value"], "J/kg/K", ["J/kg/K"],
                         default=fx.CP_DEFAULT, assumed=not a.get("cp"), source="default" if not a.get("cp") else "you",
                         help=app("effect.amount.cp.water")))
        return out
    if kind == "held":
        return [_amount_field("temperature", "effect.amount.held", a.get("temperature"), "C", ["C", "K"])]
    name = fx.main_amount_name(e)
    load = g4catalog.load(fx.load_of(e))
    unit = fx.amount_unit(e)
    units_ = (fx.MECHANICAL[e.get("sub") or "stress"][2] if kind == "mechanical" else fx.KINDS[kind]["units"])
    extra = {}
    load_id = fx.load_of(e)
    if load_id in TYPICAL:
        extra["typical"] = [{"label": say(f"effect.typical.{load_id}.{name_}", value=shown), "value": raw,
                             "unit": load.unit if load is not None else shown.unit}
                            for name_, shown, raw in TYPICAL[load_id]]
    # the catalogue's note in the card's words; a kind with none keyed sends none
    hint = app(f"effect.note.{load_id}") if f"effect.note.{load_id}" in TEXTS else None
    out.append(_amount_field(name, f"effect.amount.{kind}", a.get(name), unit, units_, hint=hint, **extra))
    if kind == "mechanical":
        out.insert(0, field("sub", app("effect.amount.mechanical.sub"), "choice", e.get("sub") or "stress",
                            choices=[{"id": s, "label": app(f"effect.mechanical.{s}")} for s in fx.MECHANICAL]))
    return out


def effect_form(session, e, section=None):
    info = [app("effect.amount.per_part")] if e["kind"] in ("heating", "dose", "neutron_flux", "current") else []
    if not fx.KINDS.get(e["kind"], {}).get("time"):
        # no time shapes for this kind: said here, and no time section
        info.append(say("time.not_for_kind", kind=word(app(f"effect.kind.{e['kind']}"))))
    sections = [{"id": "amount", "label": app("effect.section.amount"), "fields": amount_fields(session, e),
                 "info": info}]
    if e["kind"] == "fluid_cooling":
        import g4catalog
        wall = {p.name: p for p in g4catalog.capability("convection").method("wall_film").params}
        a = e.get("amounts") or {}
        sections.append({"id": "channel", "label": app("effect.section.channel"), "collapsed": not any(
            a.get(n) for n in fx.CHANNEL), "fields": [
            field(n, ctext(wall[n].label, "g4system.Param.label"), "number_unit", (a.get(n) or {}).get("value"),
                  wall[n].unit, [wall[n].unit], minimum=0,
                  help=ctext(wall[n].help, "g4system.Param.help") if wall[n].help else None) for n in fx.CHANNEL]})
    sections.append(where_section(session, e))
    if fx.KINDS.get(e["kind"], {}).get("time"):
        sections.append(time_section(session, e))
    return {"sections": sections, "focus": section or "amount"}


def where_section(session, e):
    where = e.get("where") or {}
    kind = e["kind"]
    filled = [r.name for r in session.view().filled()]
    on_face = "part" in where
    choices = [{"id": "whole", "label": app("effect.where.choice.whole"), "chosen": not on_face}]
    info = []
    out = {"id": "where", "label": app("effect.section.where"), "fields": [], "info": info}
    if fx.KINDS.get(kind, {}).get("faces"):
        choices.append({"id": "face", "label": app("effect.where.choice.face"), "chosen": on_face})
    out["choices"] = choices
    out["fields"].append(field("parts", app("effect.where.part"), "parts",
                               [where["part"]] if on_face else list(where.get("parts") or []),
                               choices=[{"id": p, "label": study_text(p)} for p in filled], single=on_face,
                               every=app("effect.where.every")))
    parts = [where["part"]] if on_face else list(where.get("parts") or [])
    if fx.KINDS.get(kind, {}).get("faces") and len(parts) == 1:
        # the faces of the one part named, each with whether this effect may
        # sit on it and why not - listed before a face is chosen too
        out["faces"] = [dict(f, chosen=on_face and f["id"] == where.get("face"))
                        for f in fx.face_choices(session, parts[0], kind)]
    if on_face:
        part = where["part"]
        axis = fx.stack_axis(session, part)
        if kind in ("held", "fluid_cooling") and axis is not None:
            info.append(say("effects.face.requires.profile", part=part, axis=fx.axis_word(axis)))
        if kind == "heat_loss":
            area = fx.face_area(session, part, where.get("face")) or 0.0
            info.append(say("effects.face.loss_by_area", area=Num(area * 1e4, "cm2"), part=part))
        if kind in ("held", "fluid_cooling") and axis is None:
            info.append(app("effects.face.needs_mesh", part=part))
    return out


def time_section(session, e):
    time = e.get("time") or {"shape": "constant"}
    shape = time.get("shape", "constant")
    unit = fx.amount_unit(e)
    t_units = ["s", "min", "h", "day"]
    fields = []

    def tf(fid, key, required=True):
        entry = time.get(fid) or {}
        return field(fid, app(key), "number_unit", entry.get("value"), entry.get("unit", "s"), t_units,
                     required=required, minimum=0)
    if shape in ("pulse", "ramp", "step", "repeat", "decay"):
        fields.append(tf("start", "time.field.start"))
    if shape in ("pulse", "ramp", "repeat"):
        fields.append(tf("lasts", "time.field.lasts"))
    if shape == "repeat":
        fields.append(tf("every", "time.field.every"))
    if shape == "decay":
        fields.append(tf("tau", "time.field.tau"))
    if shape in ("pulse", "ramp", "step", "repeat"):
        out_ = time.get("outside") or {"value": 0, "unit": unit}
        fields.append(field("outside", app("time.field.outside"), "number_unit", out_.get("value"),
                            out_.get("unit", unit), [unit], default=0))
    if shape == "table":
        fields.append(field("time_unit", app("time.field.time_unit"), "choice", time.get("time_unit", "s"),
                            choices=[{"id": u, "label": app(f"time.unit.{u}")} for u in ("s", "min", "h", "day")]))
        fields.append(field("points", app("time.field.table"), "table", time.get("points") or [],
                            time.get("value_unit") or unit, [unit], time_unit=time.get("time_unit", "s"),
                            help=app("time.table.help"), paste="points_text"))
    out = {"id": "time", "label": app("effect.section.time"), "fields": fields,
           "choices": [{"id": s, "label": app(f"time.{s}"), "chosen": s == shape, "more": s in fx.MORE_SHAPES}
                       for s in fx.TIME_SHAPES],
           "info": []}
    duration = _duration(session)
    if duration and fx.missing(e) is None:
        try:
            c = fx.curve(e, duration)
            c["t_unit"] = units.best_time_unit(duration)
            out["curve"] = c
            out["totals"] = fx.totals(e, duration)
        except (ValueError, TypeError, units.UnitError):
            pass
    # a pulse or a repeat shorter than the step: the model's integrator is
    # told its edges (g4nuc next_discontinuity), but a solver on a 3-D mesh
    # samples it once per step and holds it
    shortest = fx.shortest_change(e) if fx.missing(e) is None else None
    step = float(session.study.schedule.get("dt", 60.0) or 60.0)
    meshed = [p for p in fx._parts(session, e) if p in fx.mesh_parts(session)]
    if shortest is not None and meshed and shortest < step:
        # the model's own integrator is told every edge (g4nuc l.51-52); a
        # solver on a 3-D mesh samples once per step and holds it
        out["info"].append(say("effects.time.engine_misses", lasts=Num(shortest, "s"), step=Num(step, "s"),
                                parts=meshed))
    return out


# ---------------------------------------------------------------------------
# Card 3: question
# ---------------------------------------------------------------------------

def _which_of(goal):
    import g4reduce
    if not goal.reduce:
        return None
    try:
        return g4reduce.parse(goal.reduce).operator
    except g4reduce.ReductionError:
        return None


def _limit_words(session, goal):
    import g4catalog
    if goal.against:
        crit = g4catalog.criterion(goal.against)
        return say("goal.limit.criterion", criterion=Word(crit.label if crit else goal.against, id=goal.against))
    if goal.limit is None:
        return app("goal.limit.none")
    from . import flow as flow_
    shown = flow_._shown_limit(session, goal, session.goal_ref(goal))
    q = g4catalog.quantity(goal.quantity)
    value = goal.limit.get("value")
    if shown["shown_unit"]:
        number = Num(shown["shown_value"], shown["shown_unit"])
    elif q is not None and q.unit == "K" and isinstance(value, (int, float)):
        number = Num(round(value - 273.15, 6), "C")
    else:
        number = Num(value, q.unit if q else "")
    key = "goal.limit.not_below" if goal.limit.get("sense") == "not_below" else "goal.limit.not_above"
    return say(key, value=number)


def goal_line(session, goal, n):
    named = catalog_api.quantity_name(goal.quantity) if goal.quantity else {"name": "?"}
    which = _which_of(goal)
    where = list(goal.where) if goal.where else word(app("goal.where.anywhere"))
    if which not in WHICH:
        # no "which value": the part's one value, said without a word for it
        return say("goal.line.plain", quantity=Word(named["name"], id=goal.quantity), where=where,
                   limit=_limit_words(session, goal), goal=n)
    which_words = word(app(f"goal.which.{which}"))
    return say("goal.line", quantity=Word(named["name"], id=goal.quantity), where=where, which=which_words,
               limit=_limit_words(session, goal), goal=n)


def _needs_limit(session):
    spec = session.study.type_spec()
    return bool(spec is not None and "criteria" in spec.needs)


def question_card(session, open_):
    study = session.study
    rows = []
    sentence = study.goals[0].ask if study.goals else session.pending_ask
    rows.append(row("sentence", "sentence", app("question.sentence.label"),
                    study_text(sentence) if sentence else None, can_remove=False,
                    optional=app("question.sentence.optional"),
                    form=({"sections": [{"id": "sentence", "label": None, "fields": [
                        field("text", app("question.sentence.label"), "text", sentence or "")]}], "focus": "text"}
                          if _is_open(open_, "sentence") else None)))
    needs_limit = _needs_limit(session)
    for n, goal in enumerate(study.goals, 1):
        ref = session.goal_ref(goal)
        # the pill says what the study kind really gives of what was chosen (Batch 2, 9)
        show = [f for f in forms.forms_of(study, ref) if kind_form(study, f)["available"]] or ["number"]
        has_limit = goal.limit is not None or bool(goal.against)
        limit = _limit_words(session, goal)
        problem = None
        import g4study
        problems = g4study.limit_problems(goal)
        if problems:
            problem = ctext("; ".join(problems), "g4study.limit_problems")
        elif needs_limit and not has_limit:
            problem = app("goal.limit.target_needed")
        proposed = ref in session.goals_assumed
        r = row(f"goal:{ref}", "goal", app("goal.name", n=n), goal_line(session, goal, n),
                [pill("limit", limit, "limit", "plain" if has_limit else "muted"),
                 pill("form", app(f"goal.form.pill.{'_'.join(show)}") if len(show) <= 2 else app("goal.form.pill.many"),
                      "form")],
                status="needs" if problem else "ok", refusal=problem, parts=list(goal.where),
                goal={"id": ref, "quantity": goal.quantity, "where": list(goal.where), "which": _which_of(goal),
                      "reduce": goal.reduce, "when": session.goal_time.get(ref, "peak"),
                      "limit": copy.deepcopy(goal.limit), "against": goal.against or None, "forms": show},
                assumed=proposed, proposed=app("goal.proposed") if proposed else None,
                said=(getattr(session, "goal_said", None) or {}).get(ref))
        if _is_open(open_, r["id"]):
            r["form"] = goal_form(session, goal)
        rows.append(r)
    rows.append(row("add_goal", "add", app("add.goal"), None, can_remove=False))
    rows.append(study_row(session, open_))
    needs = None
    if not study.goals:
        needs = app("thought.needs.goal")
    elif any(r["status"] == "needs" for r in rows):
        needs = app("thought.needs.rows")
    return _card("question", rows, complete=needs is None, needs=needs, open_=open_,
                 all_data=app("goal.all_data"))


def _start_value(session, goal):
    """Where the quantity starts on the goal's part, for the limit bar's left
    end: a temperature's start (the part's own, or the one every part of the
    goal shares); None for anything else (no end is invented)."""
    if goal.quantity != "temperature":
        return None
    parts = list(goal.where) or [r.name for r in session.view().filled()]
    starts = set()
    for body in geometry.scene(session)["bodies"]:
        if body["name"] in parts and body.get("temperature_K") is not None:
            starts.add(round(float(body["temperature_K"]) - 273.15, 9))
    if len(starts) != 1:
        return None
    return {"value": starts.pop(), "unit": "C"}


MANY_RUNS = ("map", "sensitivity", "uncertainty", "bound", "compare", "optimise", "converge",
             "design_point", "calibrate", "regression")


def kind_form(study, form):
    """Whether the study kind gives a goal in this form: a curve over time
    only where the kind runs a clock; in a many-run kind the answer leads
    with one number per run, and a run's curve or spread is in that run's
    data."""
    if form == "over_time" and not study.needs_clock():
        return {"available": False, "why_not": app("goal.form.no_clock")}
    if form != "number" and study.study_type in MANY_RUNS:
        return {"available": True, "why_not": None, "per_run": True, "note": app("goal.form.per_run")}
    return {"available": True, "why_not": None}


def goal_form(session, goal):
    import g4catalog
    q = g4catalog.quantity(goal.quantity) if goal.quantity else None
    reductions = catalog_api.reductions(goal.quantity) if goal.quantity else {"offered": []}
    single = fx.one_value(session, goal.quantity, list(goal.where))
    which = [{"id": "none", "label": app("goal.which.none"), "real": None, "available": True,
              "why_not": None, "takes": None, "chosen": _which_of(goal) is None}]
    which += [{"id": r["operator"], "label": app(f"goal.which.{r['operator']}"), "real": r["describe"],
               "available": r["offered"] and not single,
               "why_not": app("goal.which.one_value") if single and r["offered"] else r["refused"],
               "takes": r["takes"], "chosen": r["operator"] == _which_of(goal)}
              for r in reductions.get("offered", [])]
    found = catalog_api.goal_quantities(session)
    suggested = suggested_quantities(session, found["suggested"])
    filled = [r.name for r in session.view().filled()]
    ref = session.goal_ref(goal)
    show = forms.forms_of(session.study, ref)
    limit_value = None
    if goal.limit is not None:
        from . import flow as flow_
        shown = flow_._shown_limit(session, goal, ref)
        if shown["shown_unit"]:
            limit_value = {"sense": goal.limit.get("sense"), "value": shown["shown_value"], "unit": shown["shown_unit"]}
        else:
            limit_value = {"sense": goal.limit.get("sense"), "value": goal.limit.get("value"),
                           "unit": q.unit if q else ""}
    limit_help = app("goal.limit.target") if _needs_limit(session) else app("goal.limit.note")
    return {"sections": [{"id": "goal", "label": None, "fields": [
        field("quantity", app("goal.field.quantity"), "quantity", goal.quantity, q.unit if q else None,
              [u["unit"] for u in units.display_units(q.unit)] if q else [], suggested=suggested,
              search="catalog.search", search_kind="quantity"),
        field("where", app("goal.field.where"), "parts", list(goal.where),
              choices=[{"id": p, "label": study_text(p)} for p in filled], anywhere=app("goal.where.anywhere")),
        field("which", app("goal.field.which"), "choice", _which_of(goal), choices=which),
        field("when", app("goal.field.when"), "choice", session.goal_time.get(ref, "peak"),
              choices=[{"id": "peak", "label": app("goal.when.peak")}, {"id": "end", "label": app("goal.when.end")}]),
        field("limit", app("goal.field.limit"), "limit",
              limit_value if goal.limit is not None else ({"against": goal.against} if goal.against else None),
              q.unit if q else None, [u["unit"] for u in units.display_units(q.unit)] if q else [],
              required=_needs_limit(session),
              choices=([] if _needs_limit(session) else [{"id": "none", "label": app("goal.limit.none")}])
              + [{"id": "not_above", "label": app("goal.limit.choice.not_above")},
                 {"id": "not_below", "label": app("goal.limit.choice.not_below")},
                 {"id": "catalogue", "label": app("goal.limit.choice.catalogue"),
                  "criteria": catalog_api.criteria(goal.quantity) if goal.quantity else []}],
              help=limit_help, start=_start_value(session, goal)),
        field("forms", app("goal.field.form"), "checklist", show,
              choices=[dict({"id": f, "label": app(f"goal.form.{f}")}, **kind_form(session.study, f))
                       for f in ("number", "over_time", "through_part")])]}],
        "focus": "quantity"}


def suggested_quantities(session, catalogue_first):
    """The effects' quantities first (heating, cooling, held: temperature;
    a mechanical load: von Mises stress; a dose: the dose), then the
    catalogue's own suggestion rule."""
    first = []
    for e in session.effects or []:
        q = {"heating": "temperature", "heat_loss": "temperature", "fluid_cooling": "temperature",
             "held": "temperature", "mechanical": "stress_vm", "dose": "dose"}.get(e["kind"])
        if q and q not in first:
            import g4catalog
            if g4catalog.quantity(q) is not None:
                first.append(q)
    return (first + [q for q in catalogue_first if q not in first])[:3]


def study_row(session, open_):
    study = session.study
    t = study.study_type
    type_words = app(f"study.type.{t}")["text"] if t in PLAIN_TYPES else t
    if study.needs_clock():
        seconds = float(study.schedule.get("t_end", 3600.0))
        unit = session.shown_units.get("duration") or units.best_time_unit(seconds)
        n = seconds / units.TIME[unit]
        line = say("study.line", type=Word(type_words, key=f"study.type.{t}", id=t), duration=Num(n, unit))
        pills = [pill("seconds", say("study.seconds", seconds=Num(seconds, "s")), None, "muted")]
    else:
        line = say("study.line.no_clock", type=Word(type_words, key=f"study.type.{t}", id=t))
        pills = []
    problem = None
    spec = study.type_spec()
    if spec is not None and "vary" in spec.needs and not study.vary:
        problem = app("study.needs.vary")
    if t in HAVE and not any(h.kind == HAVE[t] for h in study.have):
        problem = app(f"B6.required.{HAVE[t]}")
    if t == "optimise" and study.goals:
        # the core's objective, not a choice (g4studytypes._optimise l.1722-1760)
        goal = study.goals[0]
        pills.append(pill("objective", say("study.optimise.objective", n=1,
                                            quantity=Word(catalog_api.quantity_name(goal.quantity)["name"],
                                                          id=goal.quantity)), None, "plain"))
    r = row("study", "study", app("study.name"), line, pills, status="needs" if problem else "ok",
            refusal=problem, can_remove=False)
    if _is_open(open_, "study"):
        r["form"] = study_form(session, open_.get("section"))
    return r


def study_form(session, section=None):
    study = session.study
    families = []
    for fam in catalog_api.study_types():
        types = []
        for t in fam["types"]:
            asks = []
            if "vary" in t["needs"] or t["id"] == "compare":
                asks.append("vary")
            if t["id"] in TRIES:
                asks.append("tries")
            if t["id"] in HAVE:
                asks.append("have")
            if "criteria" in t["needs"]:
                asks.append("limit")
            types.append({"id": t["id"], "plain": app(f"study.type.{t['id']}") if t["id"] in PLAIN_TYPES else t["label"],
                          "real": t["id"], "core": {"label": t["label"]},
                          "says": (app(f"study.type.{t['id']}.says")
                                                       if f"study.type.{t['id']}.says" in TEXTS else t["says"]),
                          "needs": t["needs"], "runs": t["runs"],
                          "clock": t["clock"], "implemented": t["implemented"], "chosen": t["id"] == study.study_type,
                          "asks": asks})
        families.append({"id": fam["id"], "label": fam["label"], "types": types})
    sections = [{"id": "kind", "label": app("study.section.kind"), "families": families, "fields": []}]
    if study.needs_clock():
        seconds = float(study.schedule.get("t_end", 3600.0))
        unit = session.shown_units.get("duration") or units.best_time_unit(seconds)
        sections.append({"id": "duration", "label": app("study.section.duration"), "fields": [
            field("duration", app("study.field.duration"), "duration", seconds / units.TIME[unit], unit,
                  list(units.TIME), default={"value": 1, "unit": "h"})]})
    spec = study.type_spec()
    if spec is not None and ("vary" in spec.needs or study.study_type == "compare"):
        sections.append(vary_section(session))
    if study.study_type in TRIES:
        sections.append({"id": "tries", "label": app("study.tries"), "fields": [
            field("tries", app("study.tries"), "int", study.samples, minimum=1, default=100)]})
    if study.study_type in HAVE:
        sections.append({"id": "have", "label": app("study.have"), "fields": [
            field("have", app(f"study.have.{HAVE[study.study_type]}"), "list", [h.to_dict() for h in study.have],
                  kind_id=HAVE[study.study_type])]})
    return {"sections": sections, "focus": section or "kind"}


def vary_targets(session):
    """What may vary, in effect words first: an effect's amount (written
    first in the core so the vary path reaches it), then the duration and
    the model's own settings (catalog.vary_targets)."""
    out = []
    for e in session.effects or []:
        if e.get("assumed") or e["kind"] == "as_stated" or fx.missing(e) is not None:
            continue
        name = fx.main_amount_name(e)
        parts = fx._parts(session, e)
        target = None
        why_not = None
        if e["kind"] in ("heating", "dose", "neutron_flux", "current"):
            target = f"domains.{fx.KINDS[e['kind']]['profile']}.params.value"
            # a part holding two sources of a kind takes them as one summed
            # table, which does not read `value`: a scan of one of them would
            # vary nothing (0 W and 1000 W gave 67.75 C both)
            shared = sorted({p for other in session.effects or [] if other is not e
                             and other.get("kind") == e["kind"] and not other.get("assumed")
                             and fx.missing(other) is None for p in fx._parts(session, other)} & set(parts))
            if shared:
                target = None
                why_not = say("study.vary.shared", effect=word(app(f"effect.kind.{e['kind']}")), parts=shared)
        elif e["kind"] in ("pressure", "mechanical", "lattice_damage"):
            target = f"loads.{fx.load_of(e)}"
        else:
            why_not = app("study.vary.not_one_entry")
        out.append({"id": f"{e['id']}/{name}", "effect": e["id"], "target": target,
                    "words": vary_effect_words(session, e), "unit": fx.amount_unit(e),
                    "available": target is not None, "why_not": why_not})
    for t in catalog_api.vary_targets(session):
        if t["target"].startswith(("loads.",)):
            continue
        if any(t["target"].startswith(f"domains.{cap}.") for cap in fx.PROFILE_CAPS):
            continue
        out.append({"id": t["target"], "effect": None, "target": t["target"], "words": vary_words(t),
                    "unit": t["unit"], "available": t["numeric"], "why_not": None, "internal": t["internal"]})
    return out


def vary_effect_words(session, e, parts=None):
    """An effect as "what varies" names it, told apart from its kin: its
    kind, its amount, its time shape where it has one, and its parts
    ("Heating 500 W, Pulse · Hücre B" / "Heating 50 W · Hücre B")."""
    parts = fx._parts(session, e) if parts is None else parts
    amount = _amount((e.get("amounts") or {}).get(fx.main_amount_name(e)))
    kind = word(app(f"effect.kind.{e['kind']}"))
    shape = (e.get("time") or {}).get("shape", "constant")
    if fx.KINDS.get(e["kind"], {}).get("time") and shape != "constant":
        return say("study.vary.effect.shaped", effect=kind, amount=amount, shape=word(app(f"time.{shape}")),
                   part=parts)
    return say("study.vary.effect.amount", effect=kind, amount=amount, part=parts)


def vary_words(t):
    """A vary target in keyed words: the duration, a number you stated, or a
    setting of the model (`setting`: the method's or program's label with
    its id, `value`: the setting's own label with its id)."""
    target = t["target"]
    if target == "schedule.t_end":
        return app("study.vary.duration")
    if target.startswith("open."):
        quantity, _sep, where = target[len("open."):].partition(".")
        return say("study.vary.stated", quantity=Word(catalog_api.quantity_name(quantity)["name"], id=quantity),
                   part=where)
    for head in ("domains.", "engines."):
        if target.startswith(head) and ".params." in target:
            owner, _sep, name = target[len(head):].rpartition(".params.")
            label, _sep, value = t["words"]["text"].partition(": ")
            # in the card's words where it has them; the catalogue's English
            # only as a marked fallback (Batch 2, 12)
            setting = (word(app(f"model.plain.{owner}")) if f"model.plain.{owner}" in TEXTS else
                       word(app(f"model.plain.engine.{owner}")) if f"model.plain.engine.{owner}" in TEXTS else
                       Word(label, args={"source": "core"}))
            setting.id = owner
            lead = next((k for k in TEXTS if k.startswith(f"model.lead.{owner}.") and k.endswith(f".{name}")), None)
            if lead is None and f"vary.param.{name}" in TEXTS:
                lead = f"vary.param.{name}"
            value_word_ = (Word(app(lead)["text"], key=lead, id=name) if lead else
                           Word(value or name, id=name, args={"source": "core"}))
            return say("study.vary.setting", setting=setting, value=value_word_)
    return t["words"]


def vary_section(session):
    study = session.study
    entries = []
    for i, v in enumerate(study.vary):
        d = v.to_dict()
        d["effect"] = session.vary_effects[i] if i < len(session.vary_effects) else None
        entries.append(d)
    runs = study.run_count()
    return {"id": "vary", "label": app("study.vary.label"),
            "fields": [field("vary", app("study.vary.label"), "list", entries, targets=vary_targets(session),
                             kinds=catalog_api.vary_kinds(),
                             suggested=catalog_api.VARY_SUGGESTED.get(study.study_type, []))],
            "info": [app("study.vary.runs", count=runs)] if study.vary else []}


# ---------------------------------------------------------------------------
# Card 4: model (first version: the resolver's rows and the contract; the
# levels, solvers, links and lead inputs come at checkpoint 2)
# ---------------------------------------------------------------------------

def model_card(session, open_):
    from . import modelcard
    return modelcard.build(session, open_)
