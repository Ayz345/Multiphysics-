"""
The question flow as data: stations and cards, rebuilt from the study on
every call - the way g4interview.SystemFlow._steps (l.266-346) rebuilds its
steps - in this order:

    A system     A1 sentence, A2 parts, A3 matter, A4 start state
    B question   B1 type, B2 goal(s), B3 limit(s), B4 duration, B5 loads,
                 B6 data, B7 rigor
    C model      C0 resolve (while the resolver's answer is stale), C1 one
                 card per blocking or answered open question and one "zeros"
                 card for the rest, C2 vary (only for a type that varies),
                 C3 the model, C4 the contract

A card holds: id, station, kind, prompt, why, options,
default, writes, required, refusal - plus answered and value. A card that
does not apply is absent. `answer(card, value)` writes the one field the
card names, through the core's own objects, and the flow is built again.
"""

import copy

from . import catalog_api, core, forms, geometry, heatloss, model, units
from .session import ServiceError
from .texts import app
from .texts import core as ctext

STATIONS = [("system", "A"), ("question", "B"), ("model", "C")]
MANY_BODIES = 6           # more than this and matter is asked as a list
TITLE_LENGTH = 60


def card(id, station, kind, prompt, why, options=None, default=None, writes="",
         required=False, refusal=None, answered=False, value=None, **extra):
    out = {"id": id, "station": station, "kind": kind, "prompt": prompt, "why": why,
           "options": options, "default": default, "writes": writes,
           "required": bool(required), "refusal": refusal, "answered": bool(answered),
           "value": value}
    out.update(extra)
    return units.jsonable(out)


def _seen(session, card_id, differs):
    """Answered: a person answered or accepted it here, the study was read
    from a file (every field a file holds is the file's statement), or the
    value is no longer the default."""
    return card_id in session.confirmed or session.from_file or bool(differs)


# ---------------------------------------------------------------------------
# station A
# ---------------------------------------------------------------------------

def _a_cards(session):
    study, spec = session.study, session.spec
    cards = []
    sentence = study.goals[0].ask if study.goals else session.pending_ask
    cards.append(card(
        "A1.sentence", "system", "text", app("A1.prompt"), app("A1.why"),
        default="", writes="goals[0].ask; title",
        answered=bool(sentence) or "A1.sentence" in session.confirmed or session.from_file,
        value=sentence, title=study.title,
        examples=[app("A1.example.1"), app("A1.example.2")]))

    scene = geometry.scene(session)
    names = [b["name"] for b in scene["bodies"]]
    shapes = [{"id": s, "label": app(f"A2.shape.{s}"), "available": s != "file",
               "note": app("A2.shape.file.not_here") if s == "file" else None}
              for s in ("box", "tube", "sphere", "layered", "file")]
    cards.append(card(
        "A2.parts", "system", "bodies", app("A2.prompt"), app("A2.why"), options=shapes,
        default=None, writes="model.geometry.volumes", required=not names,
        refusal=app("A2.required") if not names else None, answered=bool(names),
        value=names, scene=scene, contacts=app("A2.contacts", count=len(scene["contacts"])),
        said=scene.get("said", [])))

    filled = [b["name"] for b in scene["bodies"] if b["filled"]]
    sources = [{"id": s, "label": app(f"A3.option.{s}")} for s in ("library", "mine", "custom", "empty")]
    need_one = not filled

    def matter_value(body):
        region = spec.regions.get(body)
        if region is None:
            return None
        if getattr(region, "material_name", None):
            return {"source": "mine", "name": region.material_name}
        if region.mixture is not None:
            if region.mixture.label:
                return {"source": "library", "name": region.mixture.label}
            return {"source": "custom",
                    "components": [[m.name, x] for m, x in region.mixture.components],
                    "density": region.mixture.density}
        if body in session.emptied or session.from_file:
            # left empty on purpose here, or by the file that states it
            # ("not chosen yet" and "vacuum on purpose" are the same bytes in
            # a file; a file's statement is taken as said)
            return {"source": "empty"}
        return None

    if names and len(names) <= MANY_BODIES:
        for body in names:
            value = matter_value(body)
            cards.append(card(
                f"A3.matter:{body}", "system", "material", app("A3.prompt", body=body), app("A3.why"),
                options=sources, default=None, default_source="library",
                writes=f"model.regions[{body}].mixture", required=value is None,
                refusal=(app("A3.required") if need_one else app("A3.pick_or_empty"))
                if value is None else None,
                answered=value is not None, value=value, body=body,
                no_default=app("A3.no_default")))
    elif names:
        items = [{"body": body, "value": matter_value(body), "card": f"A3.matter:{body}"} for body in names]
        cards.append(card(
            "A3.matter", "system", "list", app("A3.prompt.list"), app("A3.why"), options=sources,
            default=None, default_source="library", writes="model.regions[*].mixture", required=not all(i["value"] is not None for i in items),
            refusal=app("A3.required") if need_one else None,
            answered=all(i["value"] is not None for i in items), value=items,
            item_card="A3.matter:<body>"))

    if names:
        temps = {b["name"]: b["temperature_K"] for b in scene["bodies"]}
        same = len(set(temps.values())) <= 1
        first = next(iter(temps.values()))
        value = ({"value": first, "unit": "K", "celsius": first - 273.15} if same
                 else {"per_body": {n: {"value": t, "unit": "K"} for n, t in temps.items()}})
        cards.append(card(
            "A4.start_temperature", "system", "number_unit", app("A4.prompt"), app("A4.why"),
            options={"units": ["C", "K"], "per_body": app("A4.per_body"), "bodies": names},
            default={"value": 20.0, "unit": "C"}, writes="model.regions[*].temperature (K)",
            answered=_seen(session, "A4.start_temperature",
                           any(abs(t - 293.15) > 1e-9 for t in temps.values())),
            value=value))
        fixed = [b["name"] for b in scene["bodies"] if b["fixed_temperature"]]
        cards.append(card(
            "A4.fixed", "system", "checklist", app("A4.fixed.prompt"), app("A4.fixed.why"),
            options=[{"id": n, "label": {"key": None, "text": n, "source": "study"}} for n in names],
            default=[], writes="model.regions[<body>].fixed_temperature",
            answered=_seen(session, "A4.fixed", fixed), value=fixed))
    return cards


# ---------------------------------------------------------------------------
# station B
# ---------------------------------------------------------------------------

def _limit_options(goal, required):
    out = []
    if not required:
        out.append({"id": "none", "label": app("B3.option.none")})
    out.append({"id": "yours", "label": app("B3.option.yours"),
                "senses": [{"id": "not_above", "label": app("B3.sense.not_above")},
                           {"id": "not_below", "label": app("B3.sense.not_below")}]})
    out.append({"id": "material", "label": app("B3.option.material"), "selectable": False,
                "note": app("B3.material.note")})
    out.append({"id": "catalogue", "label": app("B3.option.catalogue"),
                "criteria": catalog_api.criteria(goal.quantity) if goal.quantity else []})
    return out


def _quantity_options(session):
    """The quantity list is long (138 in the catalogue): a card names where
    it comes from and carries the top three; `catalog.goal_quantities`
    returns the groups."""
    found = catalog_api.goal_quantities(session)
    return {"from": "catalog.goal_quantities", "suggested": found["suggested"],
            "suggestion_rule": found["suggestion_rule"],
            "count": sum(len(g["quantities"]) for g in found["groups"])}


def _form_card(session, goal, gid, global_quantity):
    """B2.form: what to see about the goal - several may be chosen. The run
    keeps everything it computes whatever is chosen; this orders the answer."""
    show = forms.forms_of(session.study, gid)
    return card(
        f"B2.form:{gid}", "question", "checklist", app("B2.form.prompt"), app("B2.form.why"),
        options=forms.options(global_quantity), default=list(forms.DEFAULT),
        writes=f"outputs[goal={gid}].show",
        answered=_seen(session, f"B2.form:{gid}",
                       forms.stated(session.study, gid) and show != forms.DEFAULT),
        value=show, goal=gid)


def _goal_cards(session, goal, view, filled, clock):
    import g4catalog
    import g4reduce
    gid = session.goal_ref(goal)
    q = g4catalog.quantity(goal.quantity)
    cards = []
    quantities = _quantity_options(session)
    cards.append(card(
        f"B2.quantity:{gid}", "question", "quantity", app("B2.quantity.prompt"), app("B2.quantity.why"),
        options=quantities, default=quantities["suggested"][0] if quantities["suggested"] else None,
        writes=f"goals[{gid}].quantity", required=True, answered=bool(goal.quantity),
        value=goal.quantity, goal=gid, unit=q.unit if q else None))
    if q is not None and q.scope != "global":
        bodies = filled or view.names()
        default = [bodies[0]] if len(bodies) == 1 else []
        cards.append(card(
            f"B2.where:{gid}", "question", "bodies", app("B2.where.prompt"), app("B2.where.why"),
            options={"bodies": bodies, "anywhere": app("B2.where.anywhere"), "multiple": True},
            default=default, writes=f"goals[{gid}].where",
            answered=_seen(session, f"B2.where:{gid}", goal.where), value=list(goal.where), goal=gid))
    if q is not None:
        cards.append(_form_card(session, goal, gid, q.scope == "global"))
    if q is not None and q.scope != "global" and "number" in forms.forms_of(session.study, gid):
        refusal = None
        if goal.reduce:
            try:
                g4reduce.parse(goal.reduce)
            except g4reduce.ReductionError as error:
                refusal = ctext(str(error), "g4reduce.parse")
        cards.append(card(
            f"B2.reduce:{gid}", "question", "reduce", app("B2.reduce.prompt"), app("B2.reduce.why"),
            options={**catalog_api.reductions(goal.quantity), "own": app("B2.reduce.own")},
            default="", writes=f"goals[{gid}].reduce", refusal=refusal,
            answered=_seen(session, f"B2.reduce:{gid}", goal.reduce), value=goal.reduce, goal=gid))
    if clock and "number" in forms.forms_of(session.study, gid):
        cards.append(card(
            f"B2.at:{gid}", "question", "number_unit", app("B2.at.prompt"), app("B2.at.why"),
            options={"any": app("B2.at.any"), "one": app("B2.at.one"), "units": list(units.TIME)},
            default=None, writes=f"goals[{gid}].at (s)",
            answered=_seen(session, f"B2.at:{gid}", goal.at is not None), value=goal.at, goal=gid))
    return cards


def _shown_limit(session, goal, gid):
    """The unit a person typed the limit in, and the limit read back in it
    (the core holds it in the quantity's catalogue unit)."""
    import g4catalog
    unit = session.shown_units.get("limits", {}).get(gid)
    if not unit or goal.limit is None or "value" not in goal.limit:
        return {"shown_unit": None, "shown_value": None}
    q = g4catalog.quantity(goal.quantity)
    try:
        shown = units.from_catalogue(goal.limit["value"], unit, q.unit if q else "")
    except (units.UnitError, TypeError, ValueError):
        return {"shown_unit": None, "shown_value": None}
    return {"shown_unit": unit, "shown_value": shown}


def _limit_card(session, goal, required):
    import g4study
    gid = session.goal_ref(goal)
    problems = g4study.limit_problems(goal)
    refusal = ctext("; ".join(problems), "g4study.limit_problems") if problems else None
    has = goal.limit is not None or bool(goal.against)
    if required and not has and refusal is None:
        refusal = app("B3.required")
    account = model._goal_account(goal, session.spec) if goal.quantity else None
    choice = ("yours" if goal.limit is not None else "catalogue" if goal.against else "none")
    return card(
        f"B3.limit:{gid}", "question", "limit", app("B3.prompt"), app("B3.why"),
        options=_limit_options(goal, required), default=None if required else {"choice": "none"},
        writes=f"goals[{gid}].limit | goals[{gid}].against", required=required and not has,
        refusal=refusal, answered=has or (not required and _seen(session, f"B3.limit:{gid}", False)),
        value={"choice": choice, "limit": copy.deepcopy(goal.limit), "against": goal.against,
               **_shown_limit(session, goal, gid)},
        goal=gid, account=account,
        candidates=model.limit_candidates(session, goal) if goal.quantity else None)


def _b_cards(session):
    import g4catalog
    study = session.study
    view = session.view()
    filled = [r.name for r in view.filled()]
    type_spec = study.type_spec()
    clock = study.needs_clock()
    cards = [card(
        "B1.type", "question", "choice", app("B1.prompt"), app("B1.why"),
        options=catalog_api.study_types(), default="transient", writes="study.type",
        answered=_seen(session, "B1.type", study.study_type != "transient"),
        value=study.study_type,
        refusal=app("B1.not_built") if type_spec is not None and not type_spec.implemented else None)]
    for goal in study.goals:
        cards.extend(_goal_cards(session, goal, view, filled, clock))
    if not study.goals or session.adding_goal:
        quantities = _quantity_options(session)
        cards.append(card(
            "B2.quantity:new", "question", "quantity", app("B2.quantity.prompt"), app("B2.quantity.why"),
            options=quantities, default=quantities["suggested"][0] if quantities["suggested"] else None,
            writes="goals[+].quantity", required=not study.goals, answered=False, value=None,
            goal=None))
    if study.goals:
        cards.append(card(
            "B2.more", "question", "choice", app("B2.more.prompt"), app("B2.more.why"),
            options=[{"id": "done", "label": app("B2.more.done")},
                     {"id": "add", "label": app("B2.more.add")}],
            default="done", writes="goals[]",
            answered=_seen(session, "B2.more", len(study.goals) > 1) and not session.adding_goal,
            value="add" if session.adding_goal else "done"))
    required = bool(type_spec is not None and "criteria" in type_spec.needs)
    for goal in study.goals:
        cards.append(_limit_card(session, goal, required))
    if clock:
        t_end = float(study.schedule.get("t_end", 3600.0))
        shown_unit = session.shown_units.get("duration")
        unit = shown_unit if shown_unit in units.TIME else units.best_time_unit(t_end)
        refusal = app("B4.refusal.not_above_zero") if not t_end > float(study.schedule.get("t_start", 0.0) or 0.0) else None
        cards.append(card(
            "B4.duration", "question", "duration", app("B4.prompt"), app("B4.why"),
            options={"units": list(units.TIME)}, default={"value": 1, "unit": "h"},
            detail=model.schedule_detail(study),
            writes="schedule.t_end (s)", refusal=refusal,
            answered=_seen(session, "B4.duration", abs(t_end - 3600.0) > 1e-9),
            value={"seconds": t_end, "value": t_end / units.TIME[unit], "unit": unit,
                   "shown_unit": shown_unit}))
    offered = catalog_api.loads(session)
    loads = [a.to_dict() for a in study.loads]
    refusal = _loads_refusal(session)
    default = [{"load": o["id"], "where": [], "value": o["default"], "note": ""}
               for o in offered if o["common"]]
    cards.append(card(
        "B5.loads", "question", "loads", app("B5.prompt"), app("B5.why"), options=offered,
        default=default, writes="loads[]", refusal=refusal,
        answered=_seen(session, "B5.loads", loads), value=loads, where_all=app("B5.where.all")))
    if any(r.mixture for r in session.spec.region_list()) if session.spec else False:
        loss = heatloss.card_value(session)
        cards.append(card(
            "B5.heat_loss", "question", "choice", app("B5.heat_loss.prompt"), app("B5.heat_loss.why"),
            options=heatloss.options(), default={"choice": "insulated"},
            writes="domains[convection/correlation, one per part: T_in, h, area]",
            answered=_seen(session, "B5.heat_loss", loss["choice"] != "insulated"), value=loss,
            no_still_air=app("B5.heat_loss.no_still_air")))
    needs = set(type_spec.needs) if type_spec else set()
    have = [h.to_dict() for h in study.have]
    kinds = {h["kind"] for h in have}
    need_have = None
    if "data" in needs and "measurement" not in kinds:
        need_have = app("B6.required.measurement")
    elif "baseline" in needs and "baseline" not in kinds:
        need_have = app("B6.required.baseline")
    cards.append(card(
        "B6.have", "question", "list", app("B6.prompt"), app("B6.why"),
        options={"kinds": catalog_api.have_kinds(), "none": app("B6.option.none"),
                 "quantities": sorted(g4catalog.QUANTITIES), "bodies": view.names()},
        default=[], writes="have[]", required=need_have is not None, refusal=need_have,
        answered=(need_have is None) and _seen(session, "B6.have", have), value=have))
    cards.append(card(
        "B7.rigor", "question", "choice", app("B7.prompt"), app("B7.why"),
        options=catalog_api.rigor(), default="design", writes="study.rigor",
        answered=_seen(session, "B7.rigor", study.rigor != "design"), value=study.rigor))
    return cards


def _loads_refusal(session):
    """A load the compile would refuse at its value (g4compile._applied_sources:
    `not value > entry.above`), said where it is entered - the compiler's
    sentence, built from the catalogue's `above` and `above_why`."""
    said = []
    for applied in session.study.loads:
        entry = applied.spec()
        if entry is None:
            said.append(app("B5.refusal.unknown_load", name=applied.load)["text"])
            continue
        value = applied.amount()
        if entry.above is not None and not value > entry.above:
            unit = f" {entry.unit}" if entry.unit else ""
            where = ", ".join(applied.where) or "every body"
            said.append(f"{applied.load} {value:g}{unit} on {where} is outside what this model "
                        f"takes: above {entry.above:g} - {entry.above_why}.")
    if not said:
        return None
    return ctext(" ".join(said), "g4compile._applied_sources (its sentence, asked before the compile)")


# ---------------------------------------------------------------------------
# station C
# ---------------------------------------------------------------------------

def _option_entries(hole):
    import g4catalog
    out = []
    for cap_id, method_id, label in hole.options:
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        head, _, tail = str(label).partition(" - ")
        out.append({"id": f"{cap_id}/{method_id}", "label": ctext(tail or head, "g4study.Open.options"),
                    "capability": ctext(head, "g4study.Open.options"),
                    "tier": method.tier if method else None, "cost": method.cost if method else None,
                    "limits": ctext(method.limits, "g4catalog.Method.limits") if method and method.limits else None,
                    "ready": bool(method and method.ready()),
                    "not_built": app("C1.not_built") if method and not method.ready() else None})
    return out


def _why_items(session, hole):
    """C1's reason as separate Texts: the app's own words by key, the
    core's reason as it gives it (Open.why), and - where that reason names a
    goal ("goal g2") - the goal's readable line (Goal.describe) as data."""
    import re
    items = []
    if hole.why:
        items.append(app("C1.why.because"))
        items.append(ctext(hole.why, "g4study.Open.why"))
        named = re.match(r"^goal (\S+)$", str(hole.why))
        if named:
            goal = next((g for g in session.study.goals if g.id == named.group(1)), None)
            if goal is not None:
                items.append({**ctext(goal.describe(), "g4study.Goal.describe"),
                              "goal": session.goal_ref(goal)})
    if not hole.blocking:
        items.append(app("C1.blocking_hint"))
    return items


def _field_candidates(session, hole):
    """What the catalogue has that computes the quantity for this body
    (Study._candidates: g4catalog.providers_of, applicable to the body), each
    with tier, cost, limits and whether it is built - and whether the core's
    own test found that it answers the goal as a field (it is then one of
    the card's `methods`, from Open.options), and whether a domain of the
    study already runs it on this body."""
    study = session.study
    view = session.view()
    offered = {(c, m) for c, m, _l in hole.options}
    set_up = {(d.capability, d.method) for d in study.domains
              if not d.where or hole.where in d.where}
    out = []
    for cap, method in study._candidates(hole.quantity, hole.where, view):
        out.append({"id": f"{cap.id}/{method.id}", "capability": ctext(cap.label, "g4catalog.Capability.label"),
                    "label": ctext(method.label, "g4catalog.Method.label"),
                    "tier": method.tier, "cost": method.cost,
                    "limits": ctext(method.limits, "g4catalog.Method.limits") if method.limits else None,
                    "ready": bool(method.ready()),
                    "not_built": app("C1.not_built") if not method.ready() else None,
                    "answers_as_field": (cap.id, method.id) in offered,
                    "set_up_for_body": (cap.id, method.id) in set_up})
    return out


def _field_engines(hole):
    """The engines whose bridges answer the quantity as a field, in the
    core's words (g4study.field_engines: each bridge's FIELD_WHEN)."""
    import g4study
    return [ctext(line, "g4study.field_engines") for line in g4study.field_engines(hole.quantity)]


def hole_card(session, hole):
    import g4catalog
    key = model.hole_key(hole)
    q = g4catalog.quantity(hole.quantity)
    unit = q.unit if q else ""
    why_bits = [app("C1.why", why=hole.why)["text"]] if hole.why else []
    if not hole.blocking:
        why_bits.append(app("C1.blocking_hint")["text"])
    why = {"key": "C1.why", "text": " ".join(why_bits), "source": "app"} if why_bits else None
    why_items = _why_items(session, hole)
    common = dict(writes=f"open[{hole.quantity}@{hole.where}].answer", hole=model.hole_dict(hole),
                  quantity=hole.quantity, where=hole.where, unit=unit)
    if hole.kind == "field":
        return card(
            f"C1.open:{key}", "model", "info",
            app("C1.field.title", quantity=hole.quantity, quantity_id=hole.quantity, where=hole.where), why,
            options={"exits": [{"id": "method", "label": app("C1.field.exit.method")},
                               {"id": "engine", "label": app("C1.field.exit.engine")},
                               {"id": "reduce", "label": app("C1.field.exit.reduce")}],
                     "methods": _option_entries(hole),
                     "candidates": _field_candidates(session, hole), "engines": _field_engines(hole)},
            default=None, required=hole.blocking, answered=False, value=None,
            detail=ctext(hole.question, "g4study.Open.question"), exits=app("C1.field.exits"),
            candidates_note=app("C1.field.candidates_note"), why_items=why_items,
            **{k: v for k, v in common.items() if k != "writes"}, read_only=True)
    prompt = ctext(hole.question or session.study._state_question(hole.quantity, hole.where),
                   "g4study.Open.question")
    if hole.kind == "choice":
        options = ([{"id": "none", "label": app("C1.option.none"), "hint": app("C1.option.none.hint")}]
                   + _option_entries(hole)
                   + [{"id": "value", "label": app("C1.option.value"), "hint": app("C1.option.value.hint"),
                       "unit": unit}])
        default = hole.provisional or "none"
        kind = "choice"
    else:
        options = {"unit": unit, "hint": app("C1.option.value.hint"),
                   "display_units": units.display_units(unit)}
        default = None
        kind = "number_unit"
    return card(f"C1.open:{key}", "model", kind, prompt, why, options=options, default=default,
                required=hole.blocking and not hole.answered(), answered=hole.answered(),
                value=hole.answer, provisional=hole.provisional or None, why_items=why_items, **common)


def _form_cards(session):
    """For each goal that asked how its quantity is spread through a part,
    and each body where the compiled model publishes it only as one number
    (no profile, no values on a mesh): a field question in C1's shape - what
    computes it there (the catalogue's methods for that body), the engines
    whose bridges answer it as a field, and the exits. Not blocking: the
    goal's number is still answered; the spread is what is missing."""
    import g4catalog
    import types
    study = session.study
    wanted = [(g, session.goal_ref(g)) for g in study.goals
              if "through_part" in forms.forms_of(study, session.goal_ref(g))]
    wanted = [(g, r) for g, r in wanted
              if g4catalog.quantity(g.quantity) and g4catalog.quantity(g.quantity).scope != "global"]
    if not wanted:
        return []
    try:
        plan = model.compile_plan(session)
    except Exception:
        return []
    published = forms.field_outputs(plan)
    view = session.view()
    filled = [r.name for r in view.filled()]
    out = []
    for goal, ref in wanted:
        for body in (goal.where or filled):
            if published.get((goal.quantity, body)):
                continue
            hole = types.SimpleNamespace(quantity=goal.quantity, where=body, options=[])
            out.append(card(
                f"C1.form:{ref}@{body}", "model", "info",
                app("C1.form.title", quantity=catalog_api.quantity_name(goal.quantity)["name"],
                    quantity_id=goal.quantity, where=body),
                app("C1.form.why"),
                options={"exits": [{"id": "method", "label": app("C1.field.exit.method")},
                                   {"id": "engine", "label": app("C1.field.exit.engine")},
                                   {"id": "form", "label": app("C1.form.exit.form")}],
                         "methods": [],
                         "candidates": _field_candidates(session, hole),
                         "engines": _field_engines(hole)},
                default=None, required=False, answered=False, value=None, read_only=True,
                writes=f"outputs[goal={ref}].show",
                writes_words=app("C1.form.writes", goal=ref),
                why_items=[app("C1.form.why"),
                           {**ctext(goal.describe(), "g4study.Goal.describe"), "goal": ref}],
                goal=ref, quantity=goal.quantity, where=body,
                candidates_note=app("C1.form.candidates_note")))
    return out


def _c_cards(session):
    study = session.study
    cards = []
    if not session.resolved and not study.goals:
        return cards
    if not session.resolved:
        cards.append(card("C0.resolve", "model", "action", app("C0.prompt"), app("C0.why"),
                          default=True, writes="domains[]; engines[]; couplings[]; open[]",
                          required=True, answered=False, value=None))
        return cards
    zeros = []
    for hole in study.open:
        if hole.blocking or hole.answered() or hole.kind == "field":
            cards.append(hole_card(session, hole))
        else:
            label = None
            if hole.provisional:
                label = next((l for c, m, l in hole.options if f"{c}/{m}" == hole.provisional),
                             hole.provisional)
            zeros.append({"card": f"C1.open:{model.hole_key(hole)}",
                          "question": ctext(hole.question, "g4study.Open.question"),
                          "quantity": hole.quantity, "where": hole.where, "kind": hole.kind,
                          "provisional": hole.provisional or None,
                          "status": (app("C1.zeros.provisional", label=label) if hole.provisional
                                     else app("C1.zeros.zero")),
                          "item": hole_card(session, hole)})
    if zeros:
        cards.append(card("C1.zeros", "model", "checklist", app("C1.zeros.prompt"), app("C1.zeros.why"),
                          options=None, default=None, writes="(nothing: each item is answered by its own card id)",
                          answered=True, value=zeros))
    cards.extend(_form_cards(session))
    varies = study.needs_vary() or study.study_type == "compare"
    if varies:
        import g4studytypes
        kind = study.study_type
        extra = {}
        if kind == "compare":
            # g4studytypes._compare: for each entry, run A at its low bound and
            # B at its high bound (bounds_for, l.948-953; l.1588-1592).
            prompt, why = app("C2.prompt.compare"), app("C2.ab")
            pairs = []
            for entry in study.vary:
                low, high = g4studytypes.bounds_for(entry)
                pairs.append({"target": entry.target, "A": low, "B": high})
            extra["ab"] = {"A": "low bound", "B": "high bound", "pairs": pairs,
                           "from": "g4studytypes._compare"}
        elif kind == "optimise":
            # g4studytypes._optimise (l.1723-1764): goals[0], its value by
            # how="max", minimised; its limit decides what is feasible.
            prompt, why = app("C2.prompt.optimise"), app("C2.why")
            goal = study.goals[0] if study.goals else None
            extra["objective"] = {
                "goal": session.goal_ref(goal) if goal else None,
                "quantity": goal.quantity if goal else None, "sense": "minimise",
                "of": "max", "subject_to": "the goal's limit",
                "text": app("C2.objective", goal=(session.goal_ref(goal) if goal else "none")),
                "from": "g4studytypes._optimise"}
        else:
            prompt, why = app("C2.prompt"), app("C2.why")
        missing = None
        if not study.vary:
            missing = (ctext("This study type needs something to vary", "g4study.Study.missing")
                       if study.needs_vary() else
                       ctext("Nothing varies, so there is nothing to compare.",
                             "g4studytypes._compare (what its run says)"))
        cards.append(card(
            "C2.vary", "model", "list", prompt, why,
            options={"targets": catalog_api.vary_targets(session), "kinds": catalog_api.vary_kinds(),
                     "suggested": catalog_api.VARY_SUGGESTED.get(kind, [])},
            default=[], writes="vary[]", required=not study.vary,
            refusal=missing if ("C2.vary" in session.confirmed or "C2.vary" in session.refusals) else None,
            still_needed=missing,
            answered=bool(study.vary), value=[v.to_dict() for v in study.vary], **extra))
        if study.study_type in ("uncertainty", "bound"):
            cards.append(card(
                "C2.samples", "model", "number", app("C2.samples.prompt"), app("C2.samples.why"),
                options={"minimum": 1}, default=100, writes="study.samples",
                answered=_seen(session, "C2.samples", study.samples != 100), value=study.samples))
    cards.append(card("C3.model", "model", "info", app("C3.prompt"), app("C3.why"),
                      default=None, writes="", answered=True, value=model.summary(session),
                      read_only=True))
    cards.append(card("C4.contract", "model", "info", app("C4.prompt"), app("C4.why"),
                      default=None, writes="", answered=True, value=model.contract(session),
                      read_only=True))
    return cards


# ---------------------------------------------------------------------------
# the flow
# ---------------------------------------------------------------------------

def _reduction_words(goal):
    """A goal's reduction in the core's words (g4reduce Reduction.describe)
    with its operator as the id; None where it has none or it does not parse."""
    import g4reduce
    if not goal.reduce:
        return None
    try:
        how = g4reduce.parse(goal.reduce)
    except g4reduce.ReductionError:
        return None
    return {"id": how.operator, "text": how.describe(), "source": "core", "from": "g4reduce.Reduction.describe"}


def goal_line(session, goal):
    """A goal as one line, by key: its quantity's short name (with its
    id), its bodies, and its answer forms where they are not the default -
    (label, parts). The sentence chip and the contract both read it."""
    study = session.study
    ref = session.goal_ref(goal)
    named = catalog_api.quantity_name(goal.quantity)
    show = forms.forms_of(study, ref)
    where = ", ".join(goal.where)
    common = dict(quantity=named["name"], quantity_id=goal.quantity, goal=ref)
    reduction = _reduction_words(goal)
    if reduction is not None:
        common.update(reduction=reduction["text"], reduce=goal.reduce, reduce_id=reduction["id"])
        words = ", ".join(t["text"] for t in forms.labels(show))
        label = (app("sentence.goal.reduce.forms" if show != forms.DEFAULT else "sentence.goal.reduce",
                     **common, where=where, bodies=list(goal.where), forms=words, form_ids=show)
                 if goal.where else
                 app("sentence.goal.reduce.everywhere.forms" if show != forms.DEFAULT
                     else "sentence.goal.reduce.everywhere", **common, forms=words, form_ids=show))
        return label, {"goal": ref, "quantity": named, "where": list(goal.where), "forms": show,
                       "form_labels": forms.labels(show), "reduce": goal.reduce,
                       "reduction": reduction}
    if show != forms.DEFAULT:
        words = ", ".join(t["text"] for t in forms.labels(show))
        label = (app("sentence.goal.forms", **common, where=where, bodies=list(goal.where),
                     forms=words, form_ids=show)
                 if goal.where else
                 app("sentence.goal.everywhere.forms", **common, forms=words, form_ids=show))
    else:
        label = (app("sentence.goal", **common, where=where, bodies=list(goal.where))
                 if goal.where else app("sentence.goal.everywhere", **common))
    return label, {"goal": ref, "quantity": named, "where": list(goal.where), "forms": show,
                   "form_labels": forms.labels(show)}


def sentence(session, cards):
    """The answered parts as chips: a label and the card to jump back to."""
    chips = []
    by_id = {c["id"]: c for c in cards}

    def chip(card_id, text):
        if card_id in by_id and by_id[card_id]["answered"]:
            chips.append({"card": card_id, "label": {"key": None, "text": text, "source": "study"}})
    study = session.study
    ask = study.goals[0].ask if study.goals else session.pending_ask
    chip("A1.sentence", ask or study.title)
    bodies = by_id.get("A2.parts", {}).get("value") or []
    if bodies:
        chip("A2.parts", ", ".join(bodies))
    for c in cards:
        if c["id"].startswith("A3.matter:") and c["value"]:
            v = c["value"]
            chip(c["id"], f"{c['body']}: {v.get('name') or v.get('source')}")
    def keyed(card_id, label, **parts):
        if card_id in by_id and by_id[card_id]["answered"]:
            chips.append({"card": card_id, "label": label, **({"parts": parts} if parts else {})})

    if "B1.type" in by_id:
        spec = study.type_spec()
        keyed("B1.type", app("sentence.type", type=spec.label if spec else study.study_type,
                             type_id=study.study_type))
    for goal in study.goals:
        card_id = f"B2.quantity:{session.goal_ref(goal)}"
        if card_id in by_id and by_id[card_id]["answered"]:
            label, parts = goal_line(session, goal)
            chips.append({"card": card_id, "label": label, "parts": parts})
        lim = by_id.get(f"B3.limit:{session.goal_ref(goal)}")
        if lim and lim["account"] and lim["value"]["choice"] != "none":
            chip(f"B3.limit:{session.goal_ref(goal)}", lim["account"]["account"]["text"])
    if "B4.duration" in by_id:
        v = by_id["B4.duration"]["value"]
        keyed("B4.duration", app("sentence.duration", value=f"{v['value']:g}", unit=v["unit"],
                                 unit_id=v["unit"], seconds=v["seconds"], number=v["value"]))
    if "B5.heat_loss" in by_id and by_id["B5.heat_loss"]["answered"]:
        loss = by_id["B5.heat_loss"]["value"]
        if loss["choice"] == "own" and loss["surroundings"]:
            label = app("sentence.heat_loss.own", surroundings=f"{loss['surroundings']['value'] - 273.15:g}",
                        unit="°C", surroundings_K=loss["surroundings"]["value"], h=f"{loss['h']['value']:g}",
                        h_number=loss["h"]["value"], bodies=loss["bodies"])
        else:
            label = app("sentence.heat_loss.insulated", bodies=loss["bodies"])
        chips.append({"card": "B5.heat_loss", "label": label})
    if study.loads:
        loads = []
        for applied in study.loads:
            entry = applied.spec()
            loads.append({"load_id": applied.load, "label": entry.label if entry else applied.load,
                          "value": applied.amount(), "unit": entry.unit if entry else "",
                          "bodies": list(applied.where)})
        keyed("B5.loads", app("sentence.loads", loads="; ".join(a.describe() for a in study.loads),
                              load_ids=[x["load_id"] for x in loads], count=len(loads)), loads=loads)
    labels = {r["id"]: r["label"]["text"] for r in catalog_api.rigor()}
    keyed("B7.rigor", app("sentence.rigor", rigor=labels.get(study.rigor, study.rigor), rigor_id=study.rigor))
    return chips


def _current(session, cards, stations):
    """The card to land on, and which rule chose it. A draft reopened from
    its file (the interview state it saved says what was answered): the
    first card not answered, in order, else the last station's first card.
    Anything else - a new study, a file opened as its author's statement -
    as before: the first required card not answered, else the first card
    not answered."""
    open_cards = [c for c in cards if not c["answered"] and not c.get("read_only")]
    if session.opened and not session.from_file and session.reopened_draft:
        if open_cards:
            return open_cards[0]["id"], app("flow.current.draft_first_open")
        last = next((st for st in reversed(stations) if st["cards"]), None)
        return (last["cards"][0] if last else None), app("flow.current.draft_all_answered")
    first = next((c["id"] for c in cards if c["required"] and not c["answered"]), None)
    rule = "flow.current.file" if session.from_file else "flow.current.live"
    if first is not None:
        return first, app(rule)
    return (open_cards[0]["id"] if open_cards else None), app(rule)


def build(session):
    """Every card that applies now, in order, with the stations."""
    with core.core_call():
        cards = _a_cards(session) + _b_cards(session) + _c_cards(session)
        chips = sentence(session, cards)
    stations = []
    for station, letter in STATIONS:
        stations.append({"id": station, "letter": letter, "label": app(f"station.{station}"),
                         "cards": [c["id"] for c in cards if c["station"] == station]})
    current, current_rule = _current(session, cards, stations)
    for c in cards:
        if c["id"] in session.refusals:
            c["refusal"] = session.refusals[c["id"]]
    return {"stations": stations, "cards": cards, "current": current, "current_rule": current_rule,
            "sentence": chips,
            "resolved": session.resolved, "title": session.study.title,
            "study_type": session.study.study_type,
            "said_on_load": [ctext(s, "g4materials.said_on_load") for s in session.said],
            "file": session.file_info()}


# ---------------------------------------------------------------------------
# answers
# ---------------------------------------------------------------------------

def _refuse_duplicate(session, quantity, where, show, goal):
    """A goal that would repeat another - the same quantity, the same
    bodies, the same forms and reduction - is refused by name."""
    from . import catalog_api
    reduce = goal.reduce if goal is not None else ""
    for other in session.study.goals:
        if other is goal:
            continue
        if (other.quantity == quantity and sorted(other.where) == sorted(where)
                and forms.forms_of(session.study, session.goal_ref(other)) == show
                and (other.reduce or "") == (reduce or "")):
            _refuse(app("B2.refusal.duplicate", quantity=catalog_api.quantity_name(quantity)["name"],
                        quantity_id=quantity, where=", ".join(where) or "every body", bodies=list(where),
                        goal=session.goal_ref(other)), "duplicate_goal")


def _refuse(text, code="refused"):
    raise ServiceError(code, text)


def answer(session, card_id, value=None, accept=False):
    """Write one answer, then build the flow again. A refusal is kept on the
    card it belongs to and the study is left as it was."""
    flow_before = build(session)
    ids = {c["id"]: c for c in flow_before["cards"]}
    for c in flow_before["cards"]:
        if c["id"] == "C1.zeros":
            for item in c["value"]:
                ids.setdefault(item["card"], item["item"])
    target = ids.get(card_id)
    if target is None:
        raise ServiceError("no_such_card", app("error.no_such_card", card=card_id))
    if target.get("read_only"):
        raise ServiceError("read_only_card", app("error.read_only_card"))
    if accept or value is None:
        value = copy.deepcopy(target["default"])
    try:
        with core.core_call():
            _apply(session, card_id, target, value)
    except ServiceError as error:
        session.refusals[card_id] = error.text
        flow = build(session)
        flow["refused"] = {"card": card_id, "code": error.code, "text": error.text}
        return flow
    session.refusals.pop(card_id, None)
    session.confirmed.add(card_id)
    stand(session, card_id, target.get("station"))
    return build(session)


def stand(session, card_id, station=None):
    """Where the person stands now: kept in the interview state when the
    study is saved (multiphysics_desktop.reached), never in a core field."""
    if station is None:
        built = build(session)
        found = next((c for c in built["cards"] if c["id"] == card_id), None)
        if found is None:
            raise ServiceError("no_such_card", app("error.no_such_card", card=card_id))
        station = found["station"]
    session.reached = {"station": station, "card": card_id, "at": now()}
    return session.reached


def now():
    """The time a card is reached, as the interview state keeps it (one
    clock, so a test can hold it still)."""
    import datetime
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def short_title(text, length=TITLE_LENGTH):
    """A sentence cut down to a title: whole words only, with an ellipsis
    where it was cut; never mid-word."""
    text = " ".join(str(text or "").split())
    if len(text) <= length:
        return text
    cut = text[:length - 1]
    if " " in cut and not text[length - 1].isspace():
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:.-") + "…"


def _apply(session, card_id, target, value):
    import g4catalog
    import g4study
    study = session.study
    head, _, rest = card_id.partition(":")
    if card_id == "A1.sentence":
        text = str(value or "").strip()
        study.title = short_title(text) or app("A1.default_title")["text"]
        if study.goals:
            study.goals[0].ask = text
        else:
            session.pending_ask = text
        return
    if card_id == "A2.parts":
        if not session.body_names():
            _refuse(app("A2.required"))
        return
    if head == "A3.matter":
        if not value:
            _refuse(app("A3.no_default"), "no_default")
        note = geometry.set_matter(session, rest, value)
        if note:
            session.notes.append(note)
        return
    if card_id == "A3.matter":
        for item in value or ():
            geometry.set_matter(session, item["body"], item["value"])
        return
    if card_id == "A4.start_temperature":
        value = value or {}
        if "per_body" in value:
            for body, entry in value["per_body"].items():
                geometry.set_temperature(session, entry.get("value"), entry.get("unit", "K"), [body])
        else:
            geometry.set_temperature(session, value.get("value"), value.get("unit", "K"))
        return
    if card_id == "A4.fixed":
        geometry.set_fixed(session, value or [])
        return
    if card_id == "B1.type":
        if g4catalog.study_type(value) is None:
            _refuse({"key": "B1.refusal.unknown", "source": "app",
                     "text": f"{value!r} is not a kind of study the catalogue holds."})
        study.study_type = value
        session.changed()
        return
    if head == "B2.quantity":
        if g4catalog.quantity(value) is None:
            _refuse(app("B2.refusal.unknown_quantity", name=value))
        if rest == "new":
            view = session.view()
            filled = [r.name for r in view.filled()]
            q = g4catalog.quantity(value)
            where = [filled[0]] if q.scope != "global" and len(filled) == 1 else []
            _refuse_duplicate(session, value, where, list(forms.DEFAULT), None)
            goal = g4study.Goal(ask=session.pending_ask if not study.goals else "", quantity=value,
                                id=study.next_goal_id())
            if not study.goals:
                session.pending_ask = ""
            study.goals.append(goal)
            session.adding_goal = False
            view = session.view()
            filled = [r.name for r in view.filled()]
            q = g4catalog.quantity(value)
            if q.scope != "global" and len(filled) == 1:
                goal.where = [filled[0]]
        else:
            goal = session.goal(rest)
            goal.quantity = value
            q = g4catalog.quantity(value)
            if q.scope == "global":
                goal.where, goal.reduce = [], ""
        session.changed()
        return
    if head == "B2.where":
        goal = session.goal(rest)
        bodies = list(value or [])
        _refuse_duplicate(session, goal.quantity, bodies, forms.forms_of(study, rest), goal)
        known = session.body_names()
        for body in bodies:
            if body not in known:
                _refuse(app("B2.refusal.unknown_body", name=body))
        goal.where = bodies
        session.changed()
        return
    if head == "B2.reduce":
        import g4reduce
        goal = session.goal(rest)
        text = str(value or "").strip()
        if text:
            # Checked, then written as typed (GoalDialog._save, l.2688-2695).
            try:
                g4reduce.parse(text)
            except g4reduce.ReductionError as error:
                _refuse(ctext(str(error), "g4reduce.parse"))
        draft = copy.copy(goal)
        draft.reduce = text
        problems = g4study.limit_problems(draft)
        if problems:
            _refuse(ctext("; ".join(problems), "g4study.limit_problems"))
        goal.reduce = text
        session.changed()
        return
    if head == "B2.form":
        session.goal(rest)
        show = value if isinstance(value, list) else [value] if isinstance(value, str) else []
        unknown = [f for f in show if f not in forms.FORMS]
        if unknown:
            _refuse(app("B2.form.refusal.unknown", form=unknown[0]))
        if not show:
            _refuse(app("B2.form.refusal.empty"))
        goal = session.goal(rest)
        _refuse_duplicate(session, goal.quantity, list(goal.where),
                          [f for f in forms.FORMS if f in show], goal)
        forms.set_forms(study, rest, [f for f in forms.FORMS if f in show])
        # not the resolver's: it reads nothing of outputs, so the model stays
        # resolved (session.changed is not called)
        return
    if head == "B2.at":
        goal = session.goal(rest)
        if value in (None, "", "any"):
            goal.at = None
        else:
            try:
                if isinstance(value, dict):
                    goal.at = units.to_seconds(value.get("value"), value.get("unit", "s"))
                else:
                    goal.at = units.number(value)
            except (TypeError, ValueError, units.UnitError):
                _refuse(app("B2.refusal.not_a_time"))
        session.changed()
        return
    if card_id == "B2.more":
        session.adding_goal = (value == "add")
        return
    if head == "B3.limit":
        goal = session.goal(rest)
        value = dict(value or {})
        choice = value.get("choice")
        draft = copy.copy(goal)
        shown = None
        if choice == "none":
            if target["required"] or "none" not in [o["id"] for o in target["options"]]:
                _refuse(app("B3.required"))
            draft.limit, draft.against = None, ""
        elif choice == "yours":
            limit = {k: value[k] for k in ("sense", "value") if k in value}
            if "limit" in value and isinstance(value["limit"], dict):
                limit = dict(value["limit"])
            if value.get("unit") not in (None, "") and "value" in limit:
                # typed in a display unit (degC for a temperature, bar for a
                # pressure): stored in the quantity's catalogue unit
                q = g4catalog.quantity(goal.quantity)
                try:
                    limit["value"] = units.to_catalogue(limit["value"], value["unit"], q.unit if q else "")
                except units.UnitError as error:
                    _refuse(app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
                except (TypeError, ValueError):
                    pass            # not a number: limit_problems says so in its words
            draft.limit = limit
            shown = value.get("unit") if value.get("unit") not in (None, "") else None
        elif choice == "catalogue":
            crit = g4catalog.criterion(value.get("against") or value.get("id"))
            if crit is None or crit.quantity != goal.quantity:
                _refuse({"key": "B3.refusal.criterion", "source": "app",
                         "text": f"{value.get('against') or value.get('id')!r} is not a criterion for {goal.quantity}."})
            draft.against = crit.id
        else:
            if "limit" in value:
                draft.limit = copy.deepcopy(value["limit"])
            if "against" in value:
                draft.against = value["against"] or ""
        problems = g4study.limit_problems(draft)
        if problems:
            _refuse(ctext("; ".join(problems), "g4study.limit_problems"))
        goal.limit, goal.against = draft.limit, draft.against
        limits = session.shown_units.setdefault("limits", {})
        if shown and goal.limit is not None:
            limits[rest] = shown
        else:
            limits.pop(rest, None)
        if choice == "catalogue":
            # said at the pick: the core's precedence may judge it by another
            judged = model._judged_by(goal, session.spec, goal.limit, goal.against)
            if judged["source"] != "catalogue":
                session.notes.append(app("B3.outranked", source=judged["source"] or "nothing"))
        session.changed()
        return
    if card_id == "B4.duration":
        value = value or {}
        try:
            seconds = (units.to_seconds(value.get("value"), value.get("unit", "s"))
                       if isinstance(value, dict) else units.number(value))
        except units.UnitError as error:
            _refuse(app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
        except (TypeError, ValueError):
            _refuse(app("B2.refusal.not_a_time"))
        if not seconds > 0:
            _refuse(app("B4.refusal.not_above_zero"))
        detail = ({k: value[k] for k in model.SCHEDULE_DETAIL if k in value}
                  if isinstance(value, dict) else {})
        if detail:
            refused = model.set_schedule(study, detail)
            if refused is not None:
                _refuse(refused)
        study.schedule["t_end"] = seconds
        if isinstance(value, dict) and value.get("unit"):
            session.shown_units["duration"] = units.time_unit(value["unit"])
        else:
            session.shown_units.pop("duration", None)
        session.changed()
        return
    if card_id == "B5.heat_loss":
        heatloss.apply(session, value)
        return
    if card_id == "B5.loads":
        loads = []
        known = session.body_names()
        for entry in value or ():
            load_id = entry.get("load")
            spec = g4catalog.load(load_id)
            if spec is None:
                _refuse(app("B5.refusal.unknown_load", name=load_id))
            where = list(entry.get("where") or [])
            for body in where:
                if body not in known:
                    _refuse(app("B2.refusal.unknown_body", name=body))
            amount = entry.get("value")
            if amount is not None:
                try:
                    amount = units.to_catalogue(amount, entry.get("unit"), spec.unit)
                except units.UnitError as error:
                    _refuse(app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
                except (TypeError, ValueError):
                    _refuse(app("C1.refusal.not_a_number", text=amount))
            loads.append(g4study.Applied(load=load_id, where=where, value=amount,
                                         note=str(entry.get("note") or "")))
        before = study.loads
        study.loads = loads
        refusal = _loads_refusal(session)
        if refusal is not None:
            study.loads = before
            _refuse(refusal)
        session.changed()
        return
    if card_id == "B6.have":
        kinds = {k for k, _l in g4study.Have.KINDS}
        have = []
        for entry in value or ():
            if entry.get("kind") not in kinds:
                _refuse(app("B6.refusal.unknown_kind", kind=entry.get("kind")))
            have.append(g4study.Have.from_dict(entry))
        study.have = have
        return
    if card_id == "B7.rigor":
        if value not in dict(g4catalog.RIGOR_LEVELS):
            _refuse({"key": "B7.refusal.unknown", "source": "app",
                     "text": f"{value!r} is not a level of rigor the catalogue holds."})
        study.rigor = value
        session.changed()
        # The old app resolves on leaving the last question step
        # (SystemFlow._next, l.521-522).
        if study.goals and session.body_names():
            model.resolve(session)
        return
    if card_id == "C0.resolve":
        model.resolve(session)
        return
    if head == "C1.open":
        _answer_hole(session, target, value)
        return
    if card_id == "C2.vary":
        _set_vary(session, value)
        return
    if card_id == "C2.samples":
        try:
            n = int(units.number(value))
        except (TypeError, ValueError):
            _refuse(app("C1.refusal.not_a_number", text=value))
        if n < 1:
            _refuse(app("C1.refusal.not_a_number", text=value))
        study.samples = n
        session.last_plan = None
        return
    raise ServiceError("read_only_card", app("error.read_only_card"))


def _answer_hole(session, target, value):
    """SystemFlow._answer / _answer_value: the answer on the open question,
    then the resolver again (l.966-985)."""
    study = session.study
    hole_data = target["hole"]
    hole = next((h for h in study.open if model.hole_key(h) == hole_data["key"]), None)
    if hole is None:
        raise ServiceError("no_such_card", app("error.no_such_card", card=target["id"]))
    if hole.kind == "field":
        _refuse(app("C1.refusal.field"))
    if isinstance(value, dict):
        typed_unit = value.get("unit")
        value = value.get("value", value.get("answer"))
        if typed_unit not in (None, "") and isinstance(value, (int, float)) and not isinstance(value, bool):
            import g4catalog
            q = g4catalog.quantity(hole.quantity)
            try:
                value = units.to_catalogue(value, typed_unit, q.unit if q else "")
            except units.UnitError as error:
                _refuse(app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    if hole.kind == "choice" and isinstance(value, str) and value not in ("value",):
        allowed = {"none"} | {f"{c}/{m}" for c, m, _l in hole.options} | {c for c, _m, _l in hole.options}
        if value not in allowed:
            _refuse(app("C1.refusal.not_an_option", answer=value))
        hole.answer = value
    elif value is None or value == "":
        hole.answer = None
    else:
        try:
            hole.answer = units.number(value)
        except (TypeError, ValueError):
            _refuse(app("C1.refusal.not_a_number", text=value))
    model.resolve(session)


def _set_vary(session, value):
    import g4study
    targets = {t["target"] for t in catalog_api.vary_targets(session)}
    kinds = {k for k, _l in g4study.Vary.KINDS}
    out = []
    for entry in value or ():
        entry = dict(entry)
        if entry.get("target") not in targets:
            _refuse(app("C2.refusal.unknown_target", target=entry.get("target")))
        if entry.get("kind", "range") not in kinds:
            _refuse(app("C2.refusal.kind", kind=entry.get("kind")))
        out.append(g4study.Vary.from_dict(entry))
    session.study.vary = out
    session.last_plan = None
