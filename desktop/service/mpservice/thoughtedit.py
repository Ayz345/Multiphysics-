"""
The thought cards' edits. Each composes what the old cards and
calls already do (geometry.*, matter.*, region.*, flow._apply for the B
cards) and answers with the card it was made on, rebuilt. A refusal leaves
the study as it was - the session is restored from a copy taken before the
edit - and comes back on the row it belongs to.
"""

import copy

from . import core, effects as fx, flow, geometry, thought, units
from .texts import core as ctext
from .words import say, word
from .session import ServiceError
from .texts import TEXTS, app

STATE = ("effects", "effects_signature", "effects_stated", "heat_level", "mesh_parts", "contact_resistance", "goal_time", "vary_effects", "pending_ask",
         "emptied", "shown_units", "resolved", "confirmed", "notes", "goal_proposed", "goals_assumed", "sources",
         "placements", "start_temperatures", "part_steps", "part_draft", "goal_said", "waiting_dims", "last_plan")


def _snapshot(session):
    return {"study": copy.deepcopy(session.study), "spec": copy.deepcopy(session.spec),
            **{k: copy.deepcopy(getattr(session, k, None)) for k in STATE if k != "last_plan"}}


def _restore(session, snap):
    session.study, session.spec = snap["study"], snap["spec"]
    for k in STATE:
        if k in snap:
            setattr(session, k, snap[k])
    session.last_plan = None


def run(session, card_id, row_id, fn, open_=None, dry_run=False):
    """Do one edit; answer with the card. A ServiceError is the refusal.
    An edit on a card is standing on it. The edit's source marks the fields
    it writes (the person's edit makes them stated); `dry_run` (on
    every edit) builds the card and puts the study back."""
    from . import assistant
    edit = session.edit or {}
    session.edit = {}
    dry_run = bool(dry_run or edit.get("dry_run"))
    if card_id not in session.thought_reached:
        session.thought_reached.append(card_id)
    snap = _snapshot(session)
    before = assistant.field_values(session)

    def refuse(code, text):
        _restore(session, snap)
        refused = {"row": row_id, "code": code, "text": text}
        try:
            return thought.reply(session, card_id, open_, refused=refused)
        except ServiceError:
            return thought.reply(session, card_id, None, refused=refused)

    try:
        with core.core_call():
            if card_id == "model":
                from . import modelcard
                if modelcard.looked_at_only(session) and session.study.goals:
                    # an edit on the model card of an opened study: its
                    # model is worked out for real now (the edit writes)
                    from . import model
                    model.resolve(session)
            # a face condition, a contact resistance or a part placed that leaves a tube met across its end
            # under the profile: refused here, whichever edit did it
            ends_before = fx.profile_across_ends(session)
            made = fn()
            fx.refuse_new_profile_across_ends(session, ends_before)
            assistant.record(session, before, edit.get("source"), edit.get("sources"), edit.get("given") or set(),
                             edit.get("targets") or set())
        if isinstance(made, dict) and made.get("row"):
            # an add: the new row opens at its first field, whatever was asked
            open_ = made
        elif open_ is None and made and isinstance(made, str):
            open_ = {"row": made}
        try:
            out = thought.reply(session, card_id, open_)
        except ServiceError as error:
            if error.code != "no_such_row":
                raise
            out = thought.reply(session, card_id, None)      # the row asked for is gone (a removal)
    except ServiceError as error:
        return refuse(error.code, error.text)
    except Exception:
        # never a -32603 out of a thought edit: said in words, the study as it was
        import traceback
        core.log(f"thought edit on {card_id}/{row_id} failed:\n{traceback.format_exc()}")
        return refuse("internal", app("thought.edit.failed"))
    if dry_run:
        _restore(session, snap)
        out["dry_run"] = True
    return out


def _open(open_):
    if open_ is None:
        return None
    if not isinstance(open_, dict) or "row" not in open_:
        raise ServiceError("bad_open", app("thought.bad_open"))
    return open_


# ---------------------------------------------------------------------------
# Card 1
# ---------------------------------------------------------------------------

def _free_name(session, wanted, layered=False):
    """`wanted`, or the first free name after it ("Kutu 1" taken: "Kutu 2";
    "Pelet" taken: "Pelet 2"): a part's name is unique, and a layered part's
    prefix leaves its layers' names free too."""
    import re
    taken = set(geometry._taken(session.spec)) | {"World"}

    def free(name):
        if name in taken:
            return False
        if layered and any(t == f"{name}_L1" or t.startswith(f"{name}_L") for t in taken):
            return False
        return True
    if free(wanted):
        return wanted
    m = re.match(r"^(.*?)(\s*)(\d+)$", wanted)
    stem, sep, n = (m.group(1), m.group(2) or " ", int(m.group(3))) if m else (wanted, " ", 1)
    while True:
        n += 1
        candidate = f"{stem}{sep}{n}"
        if free(candidate):
            return candidate


def _default_name(session, shape):
    """A part added with no name: the shape's keyed default ("Box 1"); the
    app sends its own name in its own language, so this is a fallback."""
    key = f"part.default.{shape}" if f"part.default.{shape}" in TEXTS else "part.default.box"
    return _free_name(session, app(key, n=1)["text"], layered=shape == "layered")


def place(session, part, rel):
    """Put `part` against a face (no arithmetic from outside): the
    service computes the centre so the faces meet exactly, keeps the
    relation, and refuses where the contact is not then found."""
    from . import assistant
    if not isinstance(rel, dict) or not rel.get("against") or not rel.get("face"):
        raise ServiceError("refused", app("part.place.bad"))
    position, unit, mother = assistant.place_centre(session, part, rel)
    geometry.edit_body(session, part, {"position": position, "pos_unit": unit, "mother": mother})
    if not assistant.touching(session, part, rel["against"]) and not rel.get("gap"):
        raise ServiceError("refused", say("part.place.no_contact", part=part, against=rel["against"]))
    session.placements[part] = {k: rel[k] for k in ("against", "face", "gap") if rel.get(k) is not None}


def replace_dependents(session, moved):
    """Parts leaning on `moved` (and on those, in turn) follow it; a relation
    that no longer holds is dropped and said."""
    todo = [moved]
    seen = set()
    while todo:
        current = todo.pop(0)
        for part, rel in list(session.placements.items()):
            if rel.get("against") != current or part in seen:
                continue
            seen.add(part)
            try:
                place(session, part, rel)
            except ServiceError:
                session.placements.pop(part, None)
                session.notes.append(say("part.place.broke", part=part, against=current))
                continue
            todo.append(part)


def _lean_on_last(session, part):
    """A new part given no centre leans on the previous part's +x face (QA
    walk 2, S5), through `place` (the relation is kept: it follows that
    part). Where it cannot (a sphere, a turned part, a tube along x), it stays
    where it was put and an overlap is a finding."""
    bodies = [b for b in geometry.scene(session)["bodies"] if b["name"] != part and not b.get("repeat_of")
              and (b.get("mother") or "World") == "World"]
    if not bodies:
        return
    last = bodies[-1]["name"]
    snap = (copy.deepcopy(session.spec), copy.deepcopy(session.study), dict(session.placements))
    try:
        place(session, part, {"against": last, "face": "x+"})
    except ServiceError:
        session.spec, session.study, session.placements = snap
        return
    session.notes.append(say("part.place.default", part=part, against=last))


def part_add(session, shape="box", name=None, size=None, unit="cm", position=None, pos_unit=None,
             mother="World", layers=None, material=None, temperature=None, open=None, place_=None):
    def do():
        # a named part keeps its name, or the first free one after it (said);
        # never an invented "Body N" for a part the app named
        asked = str(name).strip() if name is not None and str(name).strip() else None
        chosen = _free_name(session, asked, layered=shape == "layered") if asked else _default_name(session, shape)
        if asked and chosen != asked:
            session.notes.append(say("part.name.taken_other", asked=asked, took=chosen))
        # the defaults A2 adds a part with (app/src/system/geometry.ts DEFAULT_SIZE_CM)
        if shape == "layered":
            lay = dict(thought.DEFAULT_LAYERS, **(layers or {}))
            made = geometry.add_layered(session, chosen, lay["shape"],
                                        lay.get("thicknesses") or [1.0], lay.get("length", 10.0), lay.get("unit", unit),
                                        position, pos_unit or unit, mother)
            names = made
        else:
            given = size if size is not None else thought.DEFAULT_SIZE.get(shape, {}).get("size")
            names = [geometry.add_body(session, shape, chosen, given, unit, position, pos_unit, mother)]
        for part in names:
            if material:
                geometry.set_matter(session, part, material)
                session.confirmed.add(f"A3.matter:{part}")
            if temperature:
                geometry.set_temperature(session, temperature.get("value"), temperature.get("unit", "C"), [part])
        if place_ is not None:
            for part in names:
                place(session, part, place_)
        elif position is None and shape != "layered":
            _lean_on_last(session, names[0])
        _relower(session)
        if shape == "layered":
            return {"row": f"part:{names[0].rsplit('_L', 1)[0]}", "section": "layers"}
        return {"row": f"part:{names[0]}", "section": "shape"}
    return run(session, "system", "add_part", do, _open(open))


def part_add_file(session, path, name=None, unit=None, position=None, pos_unit="cm", open=None):
    """The solids of a STEP or BREP file as parts (cadpart.add, the core's g4cad doors), empty and where the
    file's origin goes; no lean on the last part: a part from a file stands where its file puts it."""
    from . import cadpart

    def do():
        names = cadpart.add(session, path, name, unit, position, pos_unit)
        _relower(session)
        return {"row": f"part:{names[0]}", "section": "material"}
    return run(session, "system", "add_part", do, _open(open))


def part_add_combined(session, name=None, op="fuse", of=None, with_=None, position=None, pos_unit="cm", open=None):
    """A part made of others (cadpart.add_combined): one solid OpenCASCADE makes of the pieces, empty.

    Each piece's size and position is a field of its own (part:<name>/of.size, .../with.<i>.position), marked
    with where it came from: the edit's source for what was given, "rule" for what a rule worked out (a
    spread's positions, a through-hole's length) - written here, before the edit's own marks, which keep them
    (assistant.record sets a new row's unnamed fields only when unset)."""
    from . import cadpart
    edit = dict(session.edit or {})          # run() takes session.edit before do() runs
    given = edit.get("sources") or {}

    def source_of(path):
        for key in (path, path.rsplit(".", 1)[0]):
            if given.get(key):
                return given[key]
        return edit.get("source") or "stated"

    def do():
        made, plan = cadpart._combine(session, name, op, of, with_, position, pos_unit)
        row = f"part:{made}"
        session.sources[f"{row}/op"] = source_of("op")
        for n, entry in enumerate(plan):
            here = "of" if n == 0 else f"with.{n - 1}"
            template = "of" if entry["template"] == 0 else f"with.{entry['template'] - 1}"
            session.sources[f"{row}/{here}.size"] = "rule" if entry["length"] else source_of(f"{template}.size")
            if entry["length"] and isinstance(edit.get("sources"), dict):
                # the edit's own map is what assistant.record writes last: a size a rule finished (a through
                # hole's length) is the rule's there too, not the stated diameter's
                edit["sources"][f"{here}.size"] = "rule"
            # the first piece with no position given stands at the part's own origin: the frame's, a rule
            unplaced = n == 0 and not (of or {}).get("position")
            session.sources[f"{row}/{here}.position"] = ("rule" if entry["position"] or unplaced
                                                         else source_of(f"{template}.position"))
        _relower(session)
        return {"row": f"part:{made}", "section": "material"}
    return run(session, "system", "add_part", do, _open(open))


def _beside_last(session, part):
    """A new part of steps given no place stands beside the last part, its box against that part's +x side and
    centred on it (a plain part leans there, _lean_on_last; a part made of steps has no face to lean with)."""
    bodies = {b["name"]: b for b in geometry.scene(session)["bodies"]}
    others = [b for n, b in bodies.items() if n != part and not b.get("repeat_of")
              and (b.get("mother") or "World") == "World"]
    box = (bodies[part].get("part") or {}).get("box_m")
    if not others or not box:
        return
    last = others[-1]
    if last.get("rotation"):
        return
    held = (last.get("part") or {}).get("box_m")
    if held:
        side, middle = held[3], [(held[i] + held[i + 3]) / 2 for i in (1, 2)]
    elif last.get("extent_m"):
        side, middle = last["extent_m"][0], [0.0, 0.0]
    else:
        return
    at = last["centre_m"]
    k = units.LENGTH[bodies[part]["position"].get("unit", "mm")]
    geometry.edit_body(session, part, {"position": {
        "x": round((at[0] + side - box[0]) / k, 9),
        "y": round((at[1] + middle[0] - (box[1] + box[4]) / 2) / k, 9),
        "z": round((at[2] + middle[1] - (box[2] + box[5]) / 2) / k, 9)}})


def part_set_steps(session, steps, part=None, name=None, position=None, pos_unit="mm", open=None):
    """A part built step by step (partsteps.write): a new one, or `part` made again from its steps. Every
    size and place is the person's, but what a rule worked out (copies, a cut's length right through)."""
    from . import partsteps
    edit = dict(session.edit or {})
    source = edit.get("source") or "stated"

    def do():
        fx.sync(session)
        made, expanded = partsteps.write(session, part, name, steps, position, pos_unit)
        if part and made != part:
            _rename(session, part, made)
        for other in list(session.sources):
            if other.startswith((f"part:{made}/of.", f"part:{made}/with.")):
                del session.sources[other]
        row = f"part:{made}"
        if len(expanded) > 1:
            session.sources[f"{row}/op"] = source
            n = 0
            for entry in expanded:
                for piece in entry["pieces"]:
                    here = "of" if n == 0 else f"with.{n - 1}"
                    session.sources[f"{row}/{here}.size"] = "rule" if entry["made"]["length"] else source
                    session.sources[f"{row}/{here}.position"] = "rule" if entry["made"]["position"] else source
                    n += 1
        session.sources[f"{row}/size"] = source
        if part:
            session.placements.pop(made, None)
        elif position is None:
            plain = len(expanded) == 1 and expanded[0]["step"]["shape"] != partsteps.FILE
            _lean_on_last(session, made) if plain else _beside_last(session, made)
        replace_dependents(session, made)
        _relower(session)
        return {"row": f"part:{made}", "section": "material"}
    return run(session, "system", f"part:{part}" if part else "add_part", do, _open(open))


def part_step_add(session, shape, size=None, name=None, op=None, unit=None, place=None, position=None,
                  through=None, pattern=None, open=None):
    """One more step on the part screen's draft (partsteps.step_add): the assistant's edit, never the study's."""
    from . import partsteps
    edit = dict(session.edit or {})
    return run(session, "system", "part_draft", lambda: partsteps.step_add(
        session, edit, shape, size, name, op, unit, place, position, through, pattern) and None, _open(open))


def part_step_set(session, step, size=None, name=None, op=None, unit=None, place=None, position=None, through=None,
                  pattern=None, open=None):
    from . import partsteps
    edit = dict(session.edit or {})
    return run(session, "system", "part_draft", lambda: partsteps.step_set(
        session, edit, step, size, name, op, unit, place, position, through, pattern) and None, _open(open))


def part_step_draw(session, on, outline, holes=None, length=None, angle=None, axis=None, op=None, through=None,
                   name=None, open=None):
    """A drawing pulled or turned on the part screen's draft (partsteps.step_draw)."""
    from . import partsteps
    edit = dict(session.edit or {})
    return run(session, "system", "part_draft", lambda: partsteps.step_draw(
        session, edit, on, outline, holes, length, angle, axis, op, through, name) and None, _open(open))


def part_step_edges(session, kind, r, edges, name=None, open=None):
    """Edges of the part screen's draft rounded or bevelled (partsteps.step_edges)."""
    from . import partsteps
    edit = dict(session.edit or {})
    return run(session, "system", "part_draft", lambda: partsteps.step_edges(
        session, edit, kind, r, edges, name) and None, _open(open))


def part_step_remove(session, step, open=None):
    from . import partsteps
    return run(session, "system", "part_draft", lambda: partsteps.step_remove(session, step), _open(open))


def _relower(session):
    """After a change to the parts, the effects and the heat level are
    written again: an area, a face, a part's list change with the geometry."""
    fx.sync(session)
    if session.effects or fx.thermal(session):
        _drop_missing_parts(session)
        fx.lower(session, varied=_varied(session))


def _drop_missing_parts(session):
    known = set(session.body_names())
    kept = []
    for e in session.effects:
        where = e.get("where") or {}
        if "part" in where:
            if where["part"] not in known:
                session.notes.append(app("effects.dropped", kind=app(f"effect.kind.{e['kind']}")["text"],
                                         part=where["part"]))
                continue
        elif where.get("parts"):
            parts = [p for p in where["parts"] if p in known]
            if not parts:
                session.notes.append(app("effects.dropped", kind=app(f"effect.kind.{e['kind']}")["text"],
                                         part=", ".join(where["parts"])))
                continue
            where["parts"] = parts
        kept.append(e)
    session.effects = kept
    session.contact_resistance = {k: v for k, v in session.contact_resistance.items()
                                  if all(p in known for p in k.split("|", 1))}


def _rename(session, old, new):
    from . import assistant
    assistant.rename(session, old, new)
    for goal in session.study.goals:
        goal.where = [new if p == old else p for p in goal.where]
    for e in session.effects or []:
        where = e.get("where") or {}
        if where.get("part") == old:
            where["part"] = new
        if where.get("parts"):
            where["parts"] = [new if p == old else p for p in where["parts"]]
    session.contact_resistance = {"|".join(sorted(new if p == old else p for p in k.split("|", 1))): v
                                  for k, v in session.contact_resistance.items()}
    kept = getattr(session, "start_temperatures", None) or {}
    if old in kept:
        kept[new] = kept.pop(old)


PART_CHANGES = ("name", "shape", "size", "unit", "position", "pos_unit", "mother", "inner", "turn", "repeat",
                "temperature", "thickness")


def _length(given, unit):
    """{value, unit} or a bare number (in `unit`), in `unit`."""
    try:
        if isinstance(given, dict):
            return units.number(given.get("value")) * units.LENGTH[units.length_unit(
                given.get("unit") or unit)] / units.LENGTH[units.length_unit(unit)]
        return units.number(given)
    except (TypeError, ValueError, units.UnitError):
        raise ServiceError("refused", app("C1.refusal.not_a_number",
                                          text=given.get("value") if isinstance(given, dict) else given))


def _layer_thickness(session, part, thickness):
    """One layer of a layered part made thicker or thinner: the layer keeps
    its inside, every layer outside it moves out (or in) by the change, so
    the layers still sit one on the next. Outer layers are moved first when
    growing and last when shrinking, so no step overlaps another."""
    groups = thought.layered_groups(geometry.scene(session))
    found = next(((prefix, bodies) for prefix, bodies in groups.items()
                  if any(b["name"] == part for b in bodies)), None)
    if found is None:
        raise ServiceError("refused", say("part.thickness.not_a_layer", part=part))
    _prefix, bodies = found
    i = next(n for n, b in enumerate(bodies) if b["name"] == part)
    unit = bodies[i].get("unit", "cm")
    value = _length(thickness, unit)
    if not value > 0:
        raise ServiceError("refused", app("part.thickness.above_zero"))
    size = bodies[i].get("size") or {}
    old = (float(size.get("outer_diameter") or 0) - float(size.get("inner_diameter") or 0)) / 2.0
    delta = value - old
    if abs(delta) <= 1e-12 * max(abs(old), 1.0):
        return
    plan = []
    for j in range(i, len(bodies)):
        b = bodies[j]
        s = b.get("size") or {}
        d = 2.0 * delta * units.LENGTH[units.length_unit(unit)] / units.LENGTH[units.length_unit(b.get("unit", "cm"))]
        new = {"outer_diameter": float(s.get("outer_diameter") or 0) + d}
        if j > i:
            new["inner_diameter"] = float(s.get("inner_diameter") or 0) + d
        plan.append((b["name"], new))
    for name, new in (reversed(plan) if delta > 0 else plan):
        geometry.edit_body(session, name, {"size": new})


def part_add_layer(session, part, thickness=None, open=None):
    """One more layer outside a layered part's last one: same shape, centre,
    length and mother, empty (its material is chosen like any part's),
    `thickness` {value, unit} or a bare number in the part's unit, or as
    thick as the last layer."""
    def do():
        groups = thought.layered_groups(geometry.scene(session))
        prefix = part if part in groups else next((p for p, bodies in groups.items()
                                                    if any(b["name"] == part for b in bodies)), None)
        if prefix is None:
            raise ServiceError("refused", say("part.thickness.not_a_layer", part=part))
        bodies = groups[prefix]
        last = bodies[-1]
        unit = last.get("unit", "cm")
        size = last.get("size") or {}
        outer = float(size.get("outer_diameter") or 0)
        given = (outer - float(size.get("inner_diameter") or 0)) / 2.0 if thickness is None else _length(thickness, unit)
        if not given > 0:
            raise ServiceError("refused", app("part.thickness.above_zero"))
        new_size = {"outer_diameter": outer + 2.0 * given, "inner_diameter": outer}
        if last["shape"] == "tube":
            new_size["length"] = size.get("length")
        pos = last.get("position") or {}
        name = _free_name(session, f"{prefix}_L{len(bodies) + 1}")
        geometry.add_body(session, last["shape"], name, new_size, unit,
                          {"x": pos.get("x", 0.0), "y": pos.get("y", 0.0), "z": pos.get("z", 0.0)},
                          pos.get("unit", unit), last.get("mother", "World"))
        _relower(session)
        return {"row": f"part:{prefix}", "section": "layers"}
    return run(session, "system", f"part:{part}", do, _open(open))


def part_edit(session, part, changes, open=None, place_=None):
    if not isinstance(changes, dict):
        raise ServiceError("bad_changes", app("thought.bad_changes"))

    def do():
        fx.sync(session)
        changes_ = dict(changes)
        unknown = [k for k in changes_ if k not in PART_CHANGES]
        if unknown:
            # a change the service does not read is refused, never dropped
            raise ServiceError("refused", say("part.edit.unknown", names=unknown, known=list(PART_CHANGES)))
        thickness = changes_.pop("thickness", None)
        if thickness is not None:
            _layer_thickness(session, part, thickness)
        turn = changes_.pop("turn", "unset")
        repeat = changes_.pop("repeat", "unset")
        temperature = changes_.pop("temperature", None)
        inner = changes_.pop("inner", None)
        name = part
        if inner is not None:
            # {value, unit} (or a bare number in the part's own unit)
            body = next((b for b in geometry.scene(session)["bodies"] if b["name"] == part), None)
            if body is None:
                raise ServiceError("refused", app("B2.refusal.unknown_body", name=part))
            size = dict(changes_.get("size") or body["size"])
            unit = changes_.get("unit") or body.get("unit", "cm")
            if isinstance(inner, dict):
                try:
                    value = units.number(inner.get("value") or 0.0) * units.LENGTH[units.length_unit(
                        inner.get("unit") or unit)] / units.LENGTH[units.length_unit(unit)]
                except (TypeError, ValueError, units.UnitError):
                    raise ServiceError("refused", app("C1.refusal.not_a_number", text=inner.get("value")))
            else:
                value = inner
            size["inner_diameter"] = value
            changes_["size"] = size
        if changes_:
            if "position" in changes_ and place_ is None:
                # a centre the person gave: the part leans on nothing any more
                session.placements.pop(part, None)
            name = geometry.edit_body(session, part, changes_)
            if name != part:
                _rename(session, part, name)
        if place_ is not None:
            place(session, name, place_)
        elif name in session.placements and ({"size", "shape", "unit", "inner"} & set(changes) or thickness):
            place(session, name, session.placements[name])
        replace_dependents(session, name)
        if turn != "unset":
            geometry.set_rotation(session, name, *((turn or {}).get("axis"), (turn or {}).get("angle"))
                                  if turn else (None, None))
        if repeat != "unset":
            geometry.set_repeat(session, name, repeat)
        if temperature is not None:
            geometry.set_temperature(session, temperature.get("value"), temperature.get("unit", "C"), [name])
            for e in session.effects or []:
                if e["kind"] == "held" and name in ((e.get("where") or {}).get("parts") or []):
                    e["amounts"]["temperature"] = dict(temperature)
        _relower(session)
        return f"part:{name}"
    return run(session, "system", f"part:{part}", do, _open(open))


def removal_consequences(session, parts):
    """What else removing these parts changes, as sentences the app shows
    before it confirms: the effects, goals and contacts that named them."""
    gone = set(parts)
    said = []
    for e in session.effects or []:
        if e.get("assumed"):
            continue
        where = e.get("where") or {}
        named = [where["part"]] if "part" in where else list(where.get("parts") or [])
        if not gone & set(named):
            continue
        kind = word(app(f"effect.kind.{e['kind']}"))
        left = [p for p in named if p not in gone]
        said.append(say("part.remove.effect_narrows", effect=kind, parts=left) if left
                    else say("part.remove.effect_goes", effect=kind))
    for n, goal in enumerate(session.study.goals, 1):
        if not gone & set(goal.where):
            continue
        left = [p for p in goal.where if p not in gone]
        said.append(say("part.remove.goal_narrows", n=n, parts=left) if left else say("part.remove.goal_goes", n=n))
    for a, b, _area, _d in fx._interfaces(session):
        if a in gone or b in gone:
            said.append(say("part.remove.contact_goes", other=b if a in gone else a))
    return said


def part_remove(session, part, all_instances=False, dry_run=False, open=None):
    """A part, or a layered part's every layer; with `dry_run`, only what it
    would change (`consequences`)."""
    import re
    fx.sync(session)
    names = session.body_names()
    layered = sorted((n for n in names if re.match(re.escape(part) + r"_L\d+$", n)),
                     key=lambda n: int(n.rsplit("_L", 1)[1]))
    parts = layered if part not in names and layered else [part]
    head = say("part.remove.consequences", part=part)
    consequences = removal_consequences(session, parts)
    if not consequences:
        head = say("part.remove.nothing_else", part=part)

    def do():
        fx.sync(session)
        for name in reversed(parts):
            geometry.remove_body(session, name, all_instances)
        known = set(session.body_names())
        for goal in list(session.study.goals):
            if set(goal.where) - known:
                kept = [p for p in goal.where if p in known]
                if goal.where and not kept:
                    session.study.goals.remove(goal)
                else:
                    goal.where = kept
        _relower(session)
    out = run(session, "system", f"part:{part}", do, _open(open), dry_run=dry_run)
    out["consequences"] = {"head": head, "items": consequences}
    return out


def part_material(session, parts, choice, dry_run=False, open=None):
    if not isinstance(parts, list) or not parts:
        raise ServiceError("bad_parts", app("thought.bad_parts"))

    def do():
        first = parts[0]
        note = geometry.set_matter(session, first, choice)
        if note:
            session.notes.append(note)
        rest = choice
        if choice.get("source") == "custom" and str(choice.get("name") or "").strip():
            rest = {"source": "mine", "name": str(choice["name"]).strip()}
        for other in parts[1:]:
            note = geometry.set_matter(session, other, rest)
            if note:
                session.notes.append(note)
        for p in parts:
            session.confirmed.add(f"A3.matter:{p}")
            path = f"part:{p}/density"
            if (choice or {}).get("source") == "starter":
                # what a starter leaves to the person waits for their answer: asked, never proposed
                session.sources[path] = "waiting"
            elif session.sources.get(path) == "waiting":
                session.sources.pop(path, None)
        _relower(session)
        return f"part:{first}"
    return run(session, "system", f"part:{parts[0]}", do, _open(open), dry_run=dry_run)


def part_property(session, part, name, value=None, open=None):
    def do():
        if name == "density":
            geometry.state_density(session, part, value)
        else:
            geometry.state_property(session, part, name, value)
        if name == "density":
            region_ = session.spec.regions.get(part)
            named_ = getattr(region_, "material_name", None)
            sharing_ = [r.name for r in session.spec.region_list()
                        if named_ and getattr(r, "material_name", None) == named_] or [part]
            for p in sharing_:
                if value is not None:
                    session.sources[f"part:{p}/density"] = "stated"
                elif session.sources.get(f"part:{p}/density") == "stated":
                    session.sources.pop(f"part:{p}/density", None)
        region = session.spec.regions.get(part)
        named = getattr(region, "material_name", None)
        if named:
            sharing = [r.name for r in session.spec.region_list() if getattr(r, "material_name", None) == named]
            if len(sharing) > 1:
                session.notes.append(app("part.property.shared", material=named, parts=", ".join(sharing),
                                         bodies=sharing))
        return f"part:{part}"
    return run(session, "system", f"part:{part}", do, _open(open))


def contact_set(session, between=None, resistance=None, open=None, part=None):
    """One contact's resistance (`between`), or one part's for all its
    contacts (`part`: a part takes one resistance for all its contacts,
    g4domain l.3699-3736). The reply's notes say which other contacts the
    value now acts on too."""
    if part is None and (not isinstance(between, list) or len(between) != 2):
        raise ServiceError("bad_contact", app("thought.bad_contact"))
    key = "|".join(sorted(between)) if part is None else None
    row_id = "contacts"

    def do():
        fx.sync(session)
        clearing = resistance in (None, "", 0) or (isinstance(resistance, dict) and resistance.get("value") in (None, "", 0))
        # a part with no material carries no heat and the core finds no contact for it: a resistance asked there
        # was refused as "do not touch" though the parts touch. Named for what it is.
        filled = set(fx._filled(session))
        empty = sorted(p for p in ([part] if part is not None else between) if p not in filled)
        if empty and not clearing:
            raise ServiceError("refused", say("contact.resistance.needs_material", parts=empty))
        found = {"|".join(sorted((a, b))) for a, b, _area, _d in fx._interfaces(session)}
        if part is not None:
            keys = sorted(k for k in found if part in k.split("|", 1))
            if not keys:
                raise ServiceError("no_contact", say("contact.part.none", part=part))
        else:
            if key not in found:
                raise ServiceError("no_contact", app("contact.none_between", a=between[0], b=between[1]))
            keys = [key]
        before = fx.contact_plan(session)["acting"]
        if clearing:
            for k in keys:
                session.contact_resistance.pop(k, None)
        else:
            value = resistance.get("value") if isinstance(resistance, dict) else resistance
            try:
                value = units.number(value)
            except (TypeError, ValueError):
                raise ServiceError("refused", app("C1.refusal.not_a_number", text=value))
            if not value > 0:
                raise ServiceError("refused", app("contact.resistance.not_above_zero"))
            for k in keys:
                session.contact_resistance[k] = value
            lone = fx.without_axis(session)
            if lone:
                raise ServiceError("refused", app("contact.resistance.no_axis", parts=", ".join(lone), bodies=lone))
            if any(e.get("kind") == "heat_loss" for e in session.effects or []):
                raise ServiceError("refused", app("effects.loss.not_on_profile"))
            plan = fx.contact_plan(session)
            if plan["conflict"] is not None:
                a, b = plan["conflict"].split("|", 1)
                raise ServiceError("refused", say("contact.resistance.cannot_differ", a=a, b=b,
                                                  contacts=[k.replace("|", " / ") for k in keys]))
        after = fx.contact_plan(session)["acting"]
        changed = sorted(k for k in set(before) | set(after) if k not in keys
                         and (before.get(k) or {}).get("value") != (after.get(k) or {}).get("value"))
        for k in changed:
            a, b = k.split("|", 1)
            now = after.get(k)
            session.notes.append(say("contact.resistance.also", a=a, b=b, by=now["by"],
                                     resistance=thought.Num(now["value"], thought.R_UNIT)) if now
                                 else say("contact.resistance.also_none", a=a, b=b))
        fx.lower(session, varied=_varied(session))
        return "contacts"
    return run(session, "system", row_id, do, _open(open) or {"row": "contacts"})


# ---------------------------------------------------------------------------
# Card 2
# ---------------------------------------------------------------------------

def _varied(session):
    return [str(v).split("/", 1)[0] for v in session.vary_effects or [] if v]


def _assumed_pressure(session):
    if not any(e["kind"] == "pressure" for e in session.effects):
        session.effects.append({"id": fx.next_id(session), "kind": "pressure", "assumed": True,
                                "amounts": {"pressure": {"value": 101325.0, "unit": "Pa"}},
                                "where": {"parts": []}, "time": {"shape": "constant"}})


def effect_add(session, kind, sub=None, parts=None, open=None):
    def do():
        fx.sync(session)
        if kind not in fx.KINDS:
            raise ServiceError("refused", app("effects.refusal.kind", kind=str(kind)))
        filled = [r.name for r in session.view().filled()]
        if parts:
            where = {"parts": list(parts)}
        elif kind in ("heat_loss",):
            # every part that has no heat loss yet (the offer's applies_to)
            losing = {p for e in session.effects or [] if e.get("kind") == "heat_loss" for p in fx._parts(session, e)}
            where = {"parts": [p for p in filled if p not in losing] or list(filled)}
        elif kind in ("pressure",):
            where = {"parts": []}
        elif len(filled) == 1:
            where = {"parts": [filled[0]]}
        else:
            where = {"choose": True}
        effect = {"id": fx.next_id(session), "kind": kind, "amounts": {}, "where": where,
                  "time": {"shape": "constant"}}
        if kind == "mechanical":
            effect["sub"] = sub if sub in fx.MECHANICAL else "stress"
        if kind == "pressure":
            existing = next((e for e in session.effects if e["kind"] == "pressure" and e.get("assumed")), None)
            if existing is not None:
                existing.pop("assumed", None)
                fx.lower(session, varied=_varied(session))
                return {"row": f"effect:{existing['id']}", "section": "amount"}
        if "choose" not in where:
            fx.check(session, effect)
        session.effects.append(effect)
        _assumed_pressure(session)
        fx.lower(session, varied=_varied(session))
        return {"row": f"effect:{effect['id']}", "section": "where" if "choose" in where else "amount"}
    return run(session, "effects", "add_effect", do, _open(open))


def _find(session, effect_id):
    fx.sync(session)
    found = next((e for e in session.effects if e["id"] == effect_id), None)
    if found is None:
        raise ServiceError("no_such_effect", app("thought.no_such_effect", effect=effect_id))
    return found


def _editable(e):
    if e.get("read_only"):
        raise ServiceError("refused", app("effects.read_only"))
    return e


def effect_set(session, effect, amounts=None, where=None, time=None, sub=None, dry_run=False, open=None):
    def do():
        e = _editable(_find(session, effect))
        draft = copy.deepcopy(e)
        if amounts is not None:
            if not isinstance(amounts, dict):
                raise ServiceError("bad_amounts", app("thought.bad_amounts"))
            for name, value in amounts.items():
                if value is None:
                    draft["amounts"].pop(name, None)
                elif isinstance(value, dict):
                    draft["amounts"][name] = {"value": value.get("value"), "unit": value.get("unit")}
                else:
                    draft["amounts"][name] = {"value": value, "unit": None}
            for name, value in draft["amounts"].items():
                if value.get("unit") is None:
                    value["unit"] = fx.amount_unit(draft) if name == fx.main_amount_name(draft) else ""
        if sub is not None:
            draft["sub"] = sub
        if where is not None:
            if not isinstance(where, dict):
                raise ServiceError("bad_where", app("thought.bad_where"))
            draft["where"] = ({"part": where["part"], "face": where.get("face")} if "part" in where
                              else {"parts": list(where.get("parts") or [])})
        if time is not None:
            if not isinstance(time, dict) or "shape" not in time:
                raise ServiceError("bad_time", app("thought.bad_time"))
            draft["time"] = copy.deepcopy(time)
            if "points_text" in time:
                draft["time"]["points"] = _table(time["points_text"])
                draft["time"].pop("points_text", None)
        fx.check(session, draft)
        draft.pop("assumed", None)
        e.clear()
        e.update(draft)
        fx.lower(session, varied=_varied(session))
        return f"effect:{e['id']}"
    return run(session, "effects", f"effect:{effect}", do, _open(open) or {"row": f"effect:{effect}"},
               dry_run=dry_run)


def _table(text):
    return fx.parse_table(text)


def effect_remove(session, effect, open=None):
    def do():
        e = _editable(_find(session, effect))
        session.effects.remove(e)
        session.vary_effects = [v for v in session.vary_effects if not (v and str(v).split("/", 1)[0] == effect)]
        fx.lower(session, varied=_varied(session))
    return run(session, "effects", f"effect:{effect}", do, _open(open))


# ---------------------------------------------------------------------------
# Card 3
# ---------------------------------------------------------------------------

def _apply(session, card_id, value, target=None):
    flow._apply(session, card_id, target or {}, value)
    session.confirmed.add(card_id)


def study_set_sentence(session, text, open=None):
    def do():
        _apply(session, "A1.sentence", text)
        return "sentence"
    return run(session, "question", "sentence", do, _open(open))


def default_forms(study):
    """What a new goal shows first: a number, and its curve when the study
    watches it over time."""
    return ["number", "over_time"] if study.study_type == "transient" else ["number"]


def _new_goal(session, q, where=None):
    """A goal as goal.add makes it: the quantity, its part, "highest" where a
    mesh gives many values, the forms the study kind shows first."""
    from . import catalog_api, forms as forms_
    before = {id(g) for g in session.study.goals}
    _apply(session, "B2.quantity:new", q)
    goal = next(g for g in session.study.goals if id(g) not in before)
    ref = session.goal_ref(goal)
    if where:
        _apply(session, f"B2.where:{ref}", list(where))
    offered = {r["operator"] for r in catalog_api.reductions(q).get("offered", []) if r["offered"]}
    fx.lower(session)
    if goal.where and "max" in offered and not fx.one_value(session, q, list(goal.where)):
        _apply(session, f"B2.reduce:{ref}", "max")
    forms_.set_forms(session.study, ref, default_forms(session.study))
    return goal, ref


def propose_goal(session):
    """A new study's Question card opens with one goal, proposed from what is
    described ("Sıcaklık · Kutu 1 · sınır yok"): the first
    suggested quantity (it follows the effects), on the first part, no
    limit, marked as proposed. Once only: a goal the person removed is not
    proposed again. Nothing is proposed while nothing can be suggested."""
    if session.goal_proposed or session.study.goals or session.from_file or session.reopened_draft:
        # never on a study opened from a file or a reopened draft: opening
        # and looking does not write anything but where the person stood
        return False
    filled = [r.name for r in session.view().filled()]
    if not filled:
        return False
    from . import catalog_api
    snap = _snapshot(session)
    refs = []
    try:
        with core.core_call():
            fx.sync(session)
            suggested = thought.suggested_quantities(session, catalog_api.goal_quantities(session)["suggested"])
            if not suggested:
                return False
            for part in proposed_parts(session, filled):
                _goal, ref = _new_goal(session, suggested[0], [part])
                refs.append(ref)
            fx.sync(session)
            fx.lower(session)
    except Exception:
        import traceback
        _restore(session, snap)
        core.log(f"no goal proposed:\n{traceback.format_exc()}")
        return False
    session.goal_proposed = True
    session.goals_assumed = refs
    return True


def proposed_parts(session, filled):
    """The parts a first goal is proposed on: where the
    effects act - the parts a source heats or drives first, else the parts
    any stated effect acts on - one goal per part (up to three), else the
    first part with a material."""
    def parts_of(kinds):
        out = []
        for e in session.effects or []:
            if e.get("assumed") or e.get("kind") not in kinds or fx.missing(e) is not None:
                continue
            for p in fx._parts(session, e):
                if p in filled and p not in out:
                    out.append(p)
        return out
    found = parts_of(("heating", "dose", "neutron_flux", "current", "mechanical", "lattice_damage"))
    if not found:
        found = parts_of(("held", "fluid_cooling", "heat_loss"))
    if len(found) > 3 or not found:
        found = found[:1] or [filled[0]]
    return found


def keep_proposal(session):
    """A proposed goal the person ran with, or stood on and continued past,
    is the study's: it is in the study already (still marked
    proposed); a draft that has a file is saved again so the file holds it.
    Returns the path written, or None (no file, a file that is not a draft
    of this app, or nothing proposed)."""
    if not session.goals_assumed or not session.path or session.from_file or session.copy_of:
        return None
    refs = {session.goal_ref(g) for g in session.study.goals}
    if not any(r in refs for r in session.goals_assumed):
        return None
    try:
        return session.save(session.path)
    except ServiceError as error:
        core.log(f"the proposed goal was not saved: {error.text}")
        return None


def goal_add(session, quantity=None, open=None):
    def do():
        fx.sync(session)
        q = quantity
        if not q:
            from . import catalog_api
            found = catalog_api.goal_quantities(session)
            suggested = thought.suggested_quantities(session, found["suggested"])
            q = suggested[0] if suggested else "temperature"
        _goal, ref = _new_goal(session, q)
        session.goal_proposed = True
        return {"row": f"goal:{ref}", "section": "goal"}
    return run(session, "question", "add_goal", do, _open(open))


def goal_set(session, goal, quantity=None, where=None, which=None, when=None, limit=None, forms=None, open=None):
    def do():
        g = session.goal(goal)
        ref = session.goal_ref(g)
        # a proposed goal the person changes is theirs
        session.goals_assumed = [r for r in session.goals_assumed if r != ref]
        if quantity is not None:
            _apply(session, f"B2.quantity:{ref}", quantity)
        if where is not None:
            _apply(session, f"B2.where:{ref}", list(where))
        if which is not None:
            text = "" if which in ("", "none", None) else str(which)
            if text and fx.one_value(session, g.quantity, list(g.where)):
                raise ServiceError("refused", app("goal.which.one_value"))
            _apply(session, f"B2.reduce:{ref}", text)
        if when is not None:
            if when not in ("peak", "end"):
                raise ServiceError("refused", app("goal.when.unknown", when=str(when)))
            session.goal_time[ref] = when
        if limit is not None:
            value = _limit_value(limit)
            target = flow._limit_card(session, g, thought._needs_limit(session))
            _apply(session, f"B3.limit:{ref}", value, target)
        if forms is not None:
            _apply(session, f"B2.form:{ref}", list(forms))
        fx.sync(session)
        fx.lower(session)
        if _split_goal(session, g):
            fx.lower(session)
        return f"goal:{ref}"
    return run(session, "question", f"goal:{goal}", do, _open(open) or {"row": f"goal:{goal}"})


def _split_goal(session, g):
    """A goal over several parts that hold one value each (one temperature
    per part) is one goal per part: "its one value" over
    two parts is two numbers, and the answer must say whose each is. The
    goal keeps its first part; each other part gets a goal of its own with
    the same quantity, limit, time and forms; the rows and the reply say so.
    Returns the new refs."""
    from . import forms as forms_
    where = list(g.where)
    if len(where) < 2 or g.reduce or not fx.one_value(session, g.quantity, where):
        return []
    ref = session.goal_ref(g)
    n = session.study.goals.index(g) + 1
    _apply(session, f"B2.where:{ref}", [where[0]])
    show = forms_.forms_of(session.study, ref)
    made = []
    for part in where[1:]:
        before = {id(x) for x in session.study.goals}
        _apply(session, "B2.quantity:new", g.quantity)
        new = next(x for x in session.study.goals if id(x) not in before)
        new_ref = session.goal_ref(new)
        _apply(session, f"B2.where:{new_ref}", [part])
        new.limit = copy.deepcopy(g.limit)
        new.against = g.against
        new.ask = g.ask
        forms_.set_forms(session.study, new_ref, list(show))
        if ref in session.goal_time:
            session.goal_time[new_ref] = session.goal_time[ref]
        limits = (session.shown_units or {}).get("limits") or {}
        if ref in limits:
            limits[new_ref] = limits[ref]
        if ref in session.goals_assumed:
            session.goals_assumed.append(new_ref)
        made.append(new_ref)
    said = say("goal.split", n=n, parts=where)
    session.notes.append(said)
    for r in [ref] + made:
        session.goal_said[r] = said
    return made


def _limit_value(limit):
    if not isinstance(limit, dict):
        raise ServiceError("refused", app("thought.bad_limit"))
    if limit.get("choice") == "none" or limit.get("sense") == "none":
        return {"choice": "none"}
    if limit.get("against"):
        return {"choice": "catalogue", "against": limit["against"]}
    return {"choice": "yours", "sense": limit.get("sense", "not_above"), "value": limit.get("value"),
            "unit": limit.get("unit")}


def goal_drop(session, goal, open=None):
    def do():
        from . import forms as forms_
        found = session.goal(goal)
        session.goals_assumed = [r for r in session.goals_assumed if r != session.goal_ref(found)]
        session.study.goals.remove(found)
        forms_.drop(session.study, goal)
        session.goal_time.pop(goal, None)
        fx.sync(session)
        fx.lower(session)
    return run(session, "question", f"goal:{goal}", do, _open(open))


def _probe_values(entry):
    """The values a vary entry would visit, or two that bracket a draw."""
    import g4studytypes
    if entry.kind == "normal":
        return [float(entry.mean) - float(entry.sd or 0.0), float(entry.mean) + float(entry.sd or 0.0)]
    if entry.kind == "uniform":
        return [float(entry.low), float(entry.high)]
    return [float(v) for v in g4studytypes.grid_for(entry)]


def _read_fingerprint(study):
    """What a run reads, as one string: the study's own fields, with every
    profile source said by its curve (its value at each edge and evenly
    between) rather than by its settings - a table does not read `value`."""
    import json
    import g4nuc
    data = study.to_dict()
    t_end = float(study.schedule.get("t_end", 3600.0) or 3600.0)
    for d in data.get("domains") or []:
        if d.get("method") != "profile":
            continue
        try:
            source = g4nuc.ProfileSource(where=["-"], params=dict(d.get("params") or {}))
            times, t = {0.0, t_end}, 0.0
            for _ in range(2000):
                nxt = source.next_discontinuity(None, t, t_end)
                if nxt is None or nxt <= t:
                    break
                times.update((float(nxt), max(0.0, float(nxt) - 1e-6)))
                t = nxt
            times.update(t_end * i / 64.0 for i in range(65))
            d["params"] = [float(f"{float(source.value(x)):.12g}") for x in sorted(times)]
        except Exception:
            pass
    return json.dumps(data, sort_keys=True, default=str)


def scan_refusal(session):
    """A scan whose runs would all carry the same inputs, in words, or None
   : each vary entry is applied, at the values it visits,
    to a copy of the study, and what a run reads is compared."""
    import g4studytypes
    study = session.study
    if not study.vary:
        return None
    try:
        if study.run_count() < 2:
            return None
    except Exception:
        return None
    moves, one_value = False, True
    for entry in study.vary:
        try:
            values = _probe_values(entry)
        except Exception:
            return None
        if len({f"{v:.12g}" for v in values}) > 1:
            one_value = False
        seen = set()
        for value in values:
            trial = copy.deepcopy(study)
            try:
                g4studytypes.apply_assignment(trial, entry.target, value)
            except Exception:
                pass
            seen.add(_read_fingerprint(trial))
        if len(seen) > 1:
            moves = True
            break
    if moves:
        return None
    if one_value:
        return app("study.vary.identical.values")
    targets = {t["target"]: t for t in thought.vary_targets(session) if t.get("target")}
    named = []
    for i, entry in enumerate(study.vary):
        effect = session.vary_effects[i] if i < len(session.vary_effects or []) else None
        t = next((x for x in thought.vary_targets(session) if effect and x["id"] == effect), None) \
            or targets.get(entry.target)
        named.append(t["words"]["text"] if t else entry.target)
    return say("study.vary.identical", what=", ".join(named))


def study_set_kind(session, type=None, duration=None, vary=None, tries=None, have=None, open=None):
    def do():
        from . import forms as forms_
        fx.sync(session)
        if type is not None:
            # a goal still showing the old kind's first forms takes the new kind's
            old = default_forms(session.study)
            _apply(session, "B1.type", type)
            new = default_forms(session.study)
            if new != old:
                for g in session.study.goals:
                    ref = session.goal_ref(g)
                    if forms_.forms_of(session.study, ref) == old:
                        forms_.set_forms(session.study, ref, new)
        if duration is not None:
            _apply(session, "B4.duration", duration)
        if vary is not None:
            if not isinstance(vary, list):
                raise ServiceError("refused", app("thought.bad_vary"))
            targets = {t["id"]: t for t in thought.vary_targets(session)}
            entries, of = [], []
            for entry in vary:
                entry = dict(entry)
                ref = entry.pop("effect", None) or entry.get("target")
                found = targets.get(ref)
                if found is None:
                    raise ServiceError("refused", app("C2.refusal.unknown_target", target=ref))
                if not found["available"]:
                    raise ServiceError("refused", found["why_not"])
                entry["target"] = found["target"]
                for bound in ("low", "high"):
                    if isinstance(entry.get(bound), dict):
                        entry[bound] = units.to_catalogue(entry[bound]["value"], entry[bound].get("unit"),
                                                          found["unit"] or "")
                entries.append(entry)
                of.append(ref if found["effect"] else None)
            effect_ids = [r.split("/", 1)[0] for r in of if r]
            if len(effect_ids) != len(set(effect_ids)):
                raise ServiceError("refused", app("study.vary.twice"))
            kinds = [fx.KINDS.get(next(e for e in session.effects if e["id"] == i)["kind"], {}).get("profile") for i in effect_ids]
            if len([k for k in kinds if k]) != len({k for k in kinds if k}):
                raise ServiceError("refused", app("study.vary.same_kind"))
            session.vary_effects = of
            fx.lower(session, varied=effect_ids)
            flow._set_vary(session, entries)
            problem = scan_refusal(session)
            if problem:
                raise ServiceError("refused", problem)
            session.confirmed.add("C2.vary")
        if tries is not None:
            _apply(session, "C2.samples", tries)
        if have is not None:
            _apply(session, "B6.have", have)
        return "study"
    return run(session, "question", "study", do, _open(open) or {"row": "study"})


# ---------------------------------------------------------------------------
# Card 4
# ---------------------------------------------------------------------------

def _solver_row(session, row_id):
    from . import modelcard
    with core.core_call():
        built = thought.build_card(session, "model")
    row_id = modelcard.row_alias(session, row_id, built["rows"])
    found = next((r for r in built["rows"] if r["id"] == row_id and r["kind"] == "solver"), None)
    if found is None:
        raise ServiceError("no_such_row", app("thought.no_such_row", row=row_id))
    return found, modelcard


def question_answer(session, row, value=None, open=None):
    """A resolver question on the model card: today's C1 answer."""
    def do():
        from . import model
        key = str(row).split(":", 1)[1] if ":" in str(row) else str(row)
        hole = next((h for h in session.study.open if model.hole_key(h) == key), None)
        if hole is None:
            raise ServiceError("no_such_row", app("thought.no_such_row", row=row))
        target = flow.hole_card(session, hole)
        flow._answer_hole(session, target, value)
        session.confirmed.add(target["id"])
    return run(session, "model", row, do, _open(open))


def model_rigor(session, rigor, open=None):
    def do():
        _apply(session, "B7.rigor", rigor)
    return run(session, "model", "rigor", do, _open(open))


def phenomenon_add(session, capability, parts, method=None, params=None, open=None):
    """A phenomenon on the parts named only (not every part it applies to),
    pinned, 'you asked for it'; a damage phenomenon sets those parts' damage
    flags; a reaction on a solid part needs its fuel among that part's species
    (otherwise its rate is silently zero)."""
    import g4catalog
    import g4study
    from . import modeledit, modelcard

    def do():
        fx.sync(session)
        cap = g4catalog.capability(capability)
        if cap is None:
            raise ServiceError("refused", app("model.add.unknown", capability=str(capability)))
        offered = {o["id"]: o for o in modelcard.phenomena_offered(session)}
        entry = offered.get(capability)
        if entry is None:
            raise ServiceError("refused", app("model.add.not_here"))
        if not entry["available"]:
            raise ServiceError("refused", entry["why_not"])
        chosen = list(parts or [])
        wrong = [p for p in chosen if p not in entry["applies_to"]]
        if not chosen or wrong:
            raise ServiceError("refused", say("model.add.parts", parts=wrong or chosen))
        m = cap.method(method) if method else next((x for x in cap.methods if x.ready()), None)
        if m is None or not m.ready():
            raise ServiceError("refused", app("model.not_built"))
        values = {p.name: p.default for p in m.params}
        values.update(modeledit._values(m, params or {}))
        if capability == "combustion":
            fuel = values.get("fuel") or ""
            if not fuel:
                raise ServiceError("refused", say("model.add.fuel.missing",
                                                  species=modelcard.species_of(session, chosen)))
            for part in chosen:
                if fuel not in modelcard.species_of(session, [part]):
                    raise ServiceError("refused", say("model.add.fuel", part=part,
                                                      species=modelcard.species_of(session, [part])))
        domain = g4study.Domain(capability, m.id, chosen, values, why=modeledit.ASKED, pinned=True)
        session.study.domains.append(domain)
        for flag in modelcard.DAMAGE_FLAGS.get(capability, ()):
            for part in chosen:
                setattr(session.spec.regions[part], flag, True)
        session.changed()
        from . import model
        model.resolve(session)
        index = session.study.domains.index(domain) if domain in session.study.domains else None
        return ({"row": modelcard.domain_row_id(session, index), "section": "lead"}
                if index is not None else None)
    return run(session, "model", "add_phenomenon", do, _open(open))


def phenomenon_set(session, row, level=None, params=None, open=None):
    """A solver row's level or settings: heat's level for the study
    (one temperature / through the thickness, every part) or a part's 3-D
    mesh (meshfem); another phenomenon's method; a method's settings."""
    from . import modeledit, model

    def do():
        found, modelcard = _solver_row(session, row)
        mesh = found["source"] == "engine" and found.get("program_written") and found.get("engine") == "meshfem"
        if found["source"] != "domain" and not mesh:
            raise ServiceError("refused", app("model.set.not_a_phenomenon"))
        if mesh:
            found = dict(found, capability="heat", method="meshfem")
        index = found.get("domain")
        domain = session.study.domains[index] if index is not None else None
        if level is not None:
            if found["capability"] == "heat":
                levels = {lv["id"]: lv for lv in modelcard.heat_levels(session, found)}
                chosen = levels.get(level)
                if chosen is None:
                    raise ServiceError("refused", app("model.set.unknown_level", level=str(level)))
                if not chosen["available"]:
                    raise ServiceError("refused", chosen["why_not"])
                if level == "engine/meshfem":
                    part = found["parts"][0]
                    session.mesh_parts = sorted(set(session.mesh_parts) | {part})
                    for goal in session.study.goals:
                        if part in goal.where and not goal.reduce:
                            goal.reduce = "max"
                            session.notes.append(say("model.mesh.goal_max", n=session.study.goals.index(goal) + 1,
                                                     part=part))
                else:
                    session.mesh_parts = [p for p in session.mesh_parts if p not in found["parts"]]
                    session.heat_level = "stack_1d" if level == "heat/stack_1d" else None
                fx.lower(session)
                model.resolve(session)
                if level == "engine/meshfem":
                    use = next((u for u in session.study.engine_uses if u.why == fx.WHY_MESH
                                and (u.params.get("where") or [None])[0] == found["parts"][0]), None)
                    return f"solver:{use.id}" if use is not None else None
                heat = next((i for i, d in enumerate(session.study.domains) if d.capability == "heat"), None)
                return modelcard.domain_row_id(session, heat) if heat is not None else None
            cap_id, _, method = str(level).partition("/")
            if cap_id != found["capability"]:
                raise ServiceError("refused", app("model.set.unknown_level", level=str(level)))
            levels = {lv["id"]: lv for lv in modelcard.method_levels(session, found)}
            if level not in levels or not levels[level]["available"]:
                raise ServiceError("refused", (levels.get(level) or {}).get("why_not")
                                   or app("model.set.unknown_level", level=str(level)))
            modeledit.set_method(session, index, method)
        if params:
            if domain.capability == "combustion" and "fuel" in params:
                for part in domain.where:
                    if params["fuel"] not in modelcard.species_of(session, [part]):
                        raise ServiceError("refused", say("model.add.fuel", part=part,
                                                          species=modelcard.species_of(session, [part])))
            modeledit.set_params(session, index, params)
        return row
    return run(session, "model", row, do, _open(open))


def phenomenon_remove(session, row, open=None):
    def do():
        found, _m = _solver_row(session, row)
        if found["source"] != "domain":
            raise ServiceError("refused", app("model.set.not_a_phenomenon"))
        domain = session.study.domains[found["domain"]]
        from . import modeledit, model
        if domain.why != modeledit.ASKED:
            raise ServiceError("refused", app("model.remove.resolver_made"))
        session.study.domains.remove(domain)
        session.changed()
        model.resolve(session)
    return run(session, "model", row, do, _open(open))


def solver_add(session, kind, engine, usage="per_step", produces=None, needs=None, formulas=None, path=None,
               parts=None, open=None):
    """Your own formula or stored table in place of a solver (an analytic or
    table stand-in), said as your statement; usage only a mode the catalogue
    lists for that engine, never on_trigger."""
    import g4catalog
    import g4study
    from . import modelcard, model

    def do():
        eng = g4catalog.engine(engine)
        if eng is None:
            raise ServiceError("refused", app("model.connect.unknown", engine=str(engine)))
        if usage not in [m for m in eng.mode_ids() if m != "on_trigger"]:
            raise ServiceError("refused", say("model.connect.usage", engine=modelcard.engine_word(eng.id),
                                              modes=[m for m in eng.mode_ids() if m != "on_trigger"]))
        out = list(produces or [])
        allowed = eng.produces(usage)
        if not out or any(q not in allowed for q in out):
            raise ServiceError("refused", say("model.connect.produces", engine=modelcard.engine_word(eng.id),
                                              allowed=allowed))
        params = {}
        if kind == "formula":
            if not isinstance(formulas, dict) or set(formulas) != set(out):
                raise ServiceError("refused", app("model.connect.formulas"))
            params = {"formulas": {k: str(v) for k, v in formulas.items()}, "needs": list(needs or [])}
        elif kind == "table":
            import os
            if not path or not os.path.isfile(str(path)):
                raise ServiceError("refused", app("model.connect.table_missing", path=str(path)))
            params = {"path": os.path.abspath(str(path))}
        else:
            raise ServiceError("refused", app("model.connect.kind", kind=str(kind)))
        if parts:
            params["where"] = list(parts)
        use = g4study.EngineUse(engine=engine, usage=usage, produces=out, params=params,
                                why=modelcard.WHY_STANDIN, pinned=True)
        session.study.engine_uses.append(use)
        session.study.name_engines()
        session.changed()
        model.resolve(session)
        return {"row": f"solver:{use.id}", "section": "solver"}
    return run(session, "model", "add_solver", do, _open(open))


def solver_remove(session, row, open=None):
    def do():
        found, modelcard = _solver_row(session, row)
        if found["source"] != "engine":
            raise ServiceError("refused", app("model.set.not_a_solver"))
        use = next(u for u in session.study.engine_uses if u.id == found["engine_use"])
        if use.why == fx.WHY_MESH:
            part = (use.params.get("where") or [None])[0]
            session.mesh_parts = [p for p in session.mesh_parts if p != part]
            fx.lower(session)
        elif use.why == modelcard.WHY_STANDIN:
            session.study.engine_uses.remove(use)
            session.changed()
        else:
            raise ServiceError("refused", app("model.remove.file_stated"))
        from . import model
        model.resolve(session)
    return run(session, "model", row, do, _open(open))


def solver_set(session, row, params=None, open=None):
    """A stand-in's own settings (its formulas, what it needs, its table)."""
    def do():
        found, modelcard = _solver_row(session, row)
        if found["source"] != "engine":
            raise ServiceError("refused", app("model.set.not_a_solver"))
        use = next(u for u in session.study.engine_uses if u.id == found["engine_use"])
        if use.why != modelcard.WHY_STANDIN:
            raise ServiceError("refused", app("model.set.not_yours"))
        allowed = {"formulas", "needs", "path", "where"}
        bad = [k for k in (params or {}) if k not in allowed]
        if bad:
            raise ServiceError("refused", app("model.set.unknown_setting", name=bad[0]))
        use.params.update(params or {})
        session.changed()
        from . import model
        model.resolve(session)
        return row
    return run(session, "model", row, do, _open(open) or {"row": row})


def link_set(session, coupling=None, iters=None, tol=None, relax=None, open=None):
    """The loop's settings: schedule.coupling (explicit | picard),
    coupling_iters, coupling_tol, coupling_relax, checked by the core's own
    solver check (g4system l.3983-3990)."""
    from . import model

    def do():
        changes = {k: v for k, v in (("coupling", coupling), ("coupling_iters", iters), ("coupling_tol", tol),
                                     ("coupling_relax", relax)) if v is not None}
        draft = dict(session.study.schedule)
        draft.update(changes)
        problem = model.schedule_problem(draft)
        if problem:
            raise ServiceError("refused", ctext(problem, "g4system.System._validate_solver"))
        session.study.schedule.update(changes)
        session.last_plan = None
        return "links"
    return run(session, "model", "links", do, _open(open) or {"row": "links"})
