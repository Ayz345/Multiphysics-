"""
The model station: resolve, compile, the contract and the model summary,
read off the core's own objects (Study.resolve, g4compile.compile_study,
Study.will_run / wont_tell / missing / cost_note / conditions, RunPlan).

The contract's three groups are assembled from the core's words;
what the old app printed on its contract page (g4interview._write_contract)
is reproduced, section by section, with the same sources.
"""

import copy
import re
import os

from . import core, units
from .texts import TEXTS, app
from .texts import core as ctext


def resolve(session):
    """Study.resolve on the current system (SystemFlow._resolve). Returns
    the open questions and what the resolver said."""
    mark = len(core.PROBES)
    with core.core_call():
        session.study.notes = []
        session.study.resolve(session.view())
    session.resolved = True
    session.last_plan = None
    return {"open": [hole_dict(h) for h in session.study.open],
            "notes": [ctext(n, "g4study.Study.resolve") for n in session.study.notes],
            "starts": core.probes_since(mark),
            "blocking": sum(1 for h in session.study.open if h.blocking and not h.answered())}


def hole_dict(hole):
    data = units.jsonable(hole.to_dict())
    data["answered"] = hole.answered()
    data["key"] = hole_key(hole)
    return data


def hole_key(hole):
    where = hole.where if hole.where not in (None, "") else "-"
    return f"{hole.kind}:{hole.quantity}@{where}"


def compile_plan(session, rebuild=False):
    """g4compile.compile_study(study, spec, the window's configuration) -
    the configuration is the system's own geometry config, as the old app's
    `app.config_data` is after an open (g4interview.py l.2366-2368)."""
    import g4compile
    if session.last_plan is not None and not rebuild:
        return session.last_plan
    mark = len(core.PROBES)
    with core.core_call():
        plan = g4compile.compile_study(session.study, session.spec, session.spec.config)
    plan._mp_starts = core.probes_since(mark)
    session.last_plan = plan
    return plan


FENCE_WORDS = "not exercised by the desktop service"


def _split(lines):
    """(the core's own lines, the lines the fence caused): a start the fence
    refused can surface as a problem (`g4compile.compile_study` wraps any
    exception: "OSError: not exercised ..."), which is the service's doing,
    not the study's."""
    own = [p for p in lines if FENCE_WORDS not in p]
    fenced = [p for p in lines if FENCE_WORDS in p]
    return own, fenced


def compile_result(session, rebuild=True):
    plan = compile_plan(session, rebuild=rebuild)
    problems, fenced = _split(plan.problems)
    return {"ready": plan.ready(), "wired": plan.wired() if not fenced else None,
            "not_exercised": [{"key": "C4.not_exercised", "source": "app", "text": p} for p in fenced],
            "problems": [ctext(p, "g4compile.RunPlan.problems") for p in problems],
            "unavailable": [ctext(p, "g4compile.RunPlan.unavailable") for p in plan.unavailable],
            "notes": [ctext(p, "g4compile.RunPlan.notes") for p in plan.notes],
            "describe": [ctext(p, "g4compile.RunPlan.describe") for p in (plan.describe() if plan.model else [])],
            "starts": getattr(plan, "_mp_starts", [])}


def _goal_account(goal, spec):
    """Which limit judges the goal and what is shown beside it
    (GoalDialog._account: g4compile.follow_material_limits on the goal
    alone, then g4study.goal_limit)."""
    import g4compile
    import g4study
    from types import SimpleNamespace
    draft = copy.copy(goal)
    if spec is not None:
        try:
            g4compile.follow_material_limits(SimpleNamespace(goals=[draft]), spec)
        except Exception:
            pass
    limit = g4study.goal_limit(draft)
    if limit.said:
        words = ctext(limit.said, "g4study.goal_limit")
    elif limit.judged is None:
        words = app("B3.account.nothing")
    else:
        said = g4study.limit_said(limit.source, limit.judged, limit.shown)
        words = ctext(said or f"judged by {g4study.SOURCE_WORDS[limit.source]}: "
                      f"{limit.judged.describe()}", "g4study.limit_said")
    return {"source": limit.source,
            "judged": ctext(limit.judged.describe(), "g4catalog.Criterion.describe") if limit.judged else None,
            "judged_value": limit.judged.value if limit.judged else None,
            "judged_unit": limit.judged.unit if limit.judged else None,
            "shown": [{"source": s, "describe": ctext(c.describe(), "g4catalog.Criterion.describe")}
                      for s, c in limit.shown],
            "account": words}


# The two forms the core says a zero in (read against their producers'
# f-strings, never against samples): g4compile.compile_study's unfed input
# (l.220-221) and g4study's resolver note (l.2139-2141).
_ZERO_UNFED = re.compile(r"^(?P<quantity>\S+) in (?P<body>.+) has nothing feeding it, so it is zero\.$")
_ZERO_NOTHING = re.compile(r"^(?P<quantity>\S+?)(?: in (?P<body>.+?))? is zero - nothing simple produces it"
                           r"(?P<unstated>, and no value was stated)?\.$")


def _zero_line(note):
    """A zero line by key, with the quantity's id and the body; the core's
    own sentence beside it (`core`)."""
    from . import catalog_api
    said = ctext(note, "g4compile.RunPlan.notes")
    for key, pattern in (("C4.reads_zero.unfed", _ZERO_UNFED), ("C4.reads_zero.nothing", _ZERO_NOTHING)):
        found = pattern.match(note)
        if found:
            quantity = found.group("quantity")
            body = found.group("body") or ""
            if not body:
                key += ".everywhere"
            return {**app(key, quantity=catalog_api.quantity_name(quantity)["name"], quantity_id=quantity,
                          body=body), "core": said}
    return {**said, "core": said}


def _reason_of(domain):
    """A reason this service wrote itself, by key (`reason`, `reason_id`);
    the resolver's own reasons stay its words in `why`."""
    from . import heatloss, modeledit
    keyed = {heatloss.WHY: "heat_loss", modeledit.ASKED: "asked"}
    found = keyed.get(domain.why)
    return {"reason": app(f"C3.reason.{found}") if found else None, "reason_id": found}


def _source_name(study, provider_id):
    """A coupling's source by key, with ids: a method (its capability's and
    method's ids beside the catalogue's own name), an engine use, the
    material, a value stated."""
    import g4catalog
    import g4study
    if provider_id.startswith("domain:"):
        cap_id = provider_id.split(":", 1)[1]
        domain = next((d for d in study.domains if d.capability == cap_id), None) if study else None
        method = domain.spec() if domain else None
        cap = g4catalog.capability(cap_id)
        return app("C3.source.method", method=cap.label if cap else cap_id, capability_id=cap_id,
                   method_id=domain.method if domain else None,
                   method_label=method.label if method else None)
    if provider_id.startswith("engine:"):
        parts = provider_id.split(":")
        eng = g4catalog.engine(parts[1]) if len(parts) > 1 else None
        return app("C3.source.engine", engine=eng.label.split(" - ")[0] if eng else parts[1],
                   engine_id=parts[1] if len(parts) > 1 else None, usage=parts[-1], usage_id=parts[-1])
    if provider_id == "system":
        return app("C3.source.material", source_id="system")
    if provider_id.startswith("stated:"):
        return app("C3.source.stated", source_id="stated")
    return app("C3.source.other", source=g4study._short(provider_id), source_id=provider_id)


def _coupling_entry(c, study=None):
    """A derived coupling, with its line by key: what the target takes,
    from what, how often - ids beside the core's words."""
    import g4study
    from . import catalog_api
    return {"quantity": c.quantity, "where": c.where, "from": c.source, "to": c.target,
            "from_name": _source_name(study, c.source), "to_name": _source_name(study, c.target),
            "from_words": ctext(g4study._short(c.source), "g4study._short"),
            "to_words": ctext(g4study._short(c.target), "g4study._short"),
            "cadence": c.cadence,
            "cadence_words": ctext(c.CADENCE.get(c.cadence, c.cadence), "g4study.Coupling.CADENCE"),
            "line": app("C3.takes.material" if c.cadence == "material" else "C3.takes", quantity=catalog_api.quantity_name(c.quantity)["name"],
                        quantity_id=c.quantity, source=g4study._short(c.source), source_id=c.source,
                        cadence=app(f"C3.cadence.{c.cadence}")["text"] if f"C3.cadence.{c.cadence}" in TEXTS
                        else c.cadence, cadence_id=c.cadence, body=c.where)}


# Engine adapter kinds that answer inside this process; every other engine
# use starts a program of its own (a native bridge's worker, Geant4's build
# and executable, a command's shell) - g4engine.ADAPTERS and g4native.NATIVE.
IN_PROCESS = ("table", "analytic")


def runs_here_blockers(session, plan, zeros):
    """Why a study that compiles cannot run here, keyed: an engine use that
    must start a program the service's fence does not let it start (fence
    'all': any; 'native': a WSL or Docker runtime, and Geant4's build and a
    command's shell), and a goal whose own quantity reads zero in one of its
    bodies because nothing in the model produces it there."""
    import g4catalog
    import g4engine
    mode = core.fence_mode() if core.fence_enabled() else "off"
    blocking = []
    state = None
    native = set(g4engine.native_adapters())
    for use in session.study.engine_uses:
        # a table or a formula stands in for the program and starts nothing:
        # the adapter is chosen by the use's own settings (g4engine.adapter_class
        # l.1738-1761), not by the engine's name (bug B1, fixed 1 Dec)
        kind = g4engine.adapter_class(use.engine, use.params)
        if use.engine in IN_PROCESS or kind in (g4engine.TableAdapter, g4engine.AnalyticAdapter):
            continue
        runtime = "native"
        if use.engine in native:
            try:
                adapter = g4engine.make_adapter(use.engine, "where", dict(use.params))
                runtime = (adapter.options() or {}).get("runtime", "native")
            except Exception:
                runtime = None
        allowed = (mode == "off" or (mode == "native" and use.engine in native and runtime == "native"))
        if not allowed:
            entry = g4catalog.engine(use.engine)
            blocking.append(app("C4.blocked.engine", engine=entry.label if entry else use.engine,
                                engine_id=use.engine, use=use.id, runtime=runtime or "unknown"))
            state = "not_exercised"
    zero_at = {(z["args"]["quantity_id"], z["args"]["body"]) for z in zeros}
    from . import catalog_api
    view = session.view()
    filled = [r.name for r in view.filled()]
    for goal in session.study.goals:
        for body in goal.where or filled:
            if (goal.quantity, body) in zero_at:
                blocking.append(app("C4.blocked.goal_zero",
                                    quantity=catalog_api.quantity_name(goal.quantity)["name"],
                                    quantity_id=goal.quantity, body=body, goal=session.goal_ref(goal)))
                state = state or "not_yet"
    return {"blocking": blocking, "state": state, "fence_mode": mode}


def profile_gives_nothing(params):
    """Whether a profile source's settings give exactly zero at every time:
    a table by its rows' values (its `value` and `baseline` are not read,
    g4nuc.ProfileSource.value l.62-109), any other shape by its `value` and
    `baseline` (two heaters on one part are one table whose
    `value` is 0 and which heats)."""
    params = params or {}
    if str(params.get("shape", "")) == "table":
        rows = params.get("points") or []
        if isinstance(rows, str):
            return not rows.strip()
        return all(float(v or 0.0) == 0.0 for _t, v in rows)
    return float(params.get("value", 0.0) or 0.0) == 0.0 and float(params.get("baseline", 0.0) or 0.0) == 0.0


def fed(study, port, body):
    """Whether something in the study gives `port` in `body`: a load of that
    quantity on it, a domain acting there that provides it (a profile source
    that is not all zero), or an engine use that produces it there. An
    absence ("nothing heats X") is said only where this is False."""
    import g4catalog
    for applied in study.loads:
        entry = g4catalog.load(applied.load)
        if entry is not None and entry.quantity == port and (not applied.where or body in applied.where):
            if float(applied.amount() or 0.0) != 0.0:
                return True
    for domain in study.domains:
        if domain.where and body not in domain.where:
            continue
        method, cap = domain.spec(), domain.cap()
        provides = list((method.provides if method else None) or (cap.provides if cap else []))
        if port not in provides:
            continue
        if domain.method == "profile" and profile_gives_nothing(domain.params):
            continue
        return True
    for use in study.engine_uses:
        if port not in (use.produces or []):
            continue
        where = (use.params or {}).get("where")
        if not where or body in where:
            return True
    return False


def zero_lines(study, plan):
    """The zeros a run stands on, one source for the model card and the
    answer: the compile's own notes (a port nothing feeds) and the profile
    sources that give exactly zero, less any the study does feed."""
    lines = [z for z in (_zero_line(n) for n in plan.notes
                         if n.endswith("has nothing feeding it, so it is zero.") or " is zero - " in n)
             if z.get("key")] + zero_sources(study)
    out = []
    for z in lines:
        args = z.get("args") or {}
        port, body = args.get("quantity_id"), args.get("body")
        if port and body and fed(study, port, body):
            continue
        out.append(z)
    return out


def zero_sources(study):
    """A source the model holds that gives exactly zero: a profile source
    (the catalogue's `profile` method, g4catalog heat_load and its kin,
    which the resolver adopts for an open source question) whose `value`
    and `baseline` are both 0 (a table: whose rows are all 0) - it is there,
    and it gives nothing. Keyed as a zero line, beside the core's."""
    from . import catalog_api
    out = []
    view_names = None
    for domain in study.domains:
        if domain.method != "profile":
            continue
        params = domain.params or {}
        if not profile_gives_nothing(params):
            continue
        cap = domain.cap()
        provides = list((domain.spec().provides if domain.spec() else None) or (cap.provides if cap else []))
        if view_names is None:
            spec = study.spec()
            view_names = [r.name for r in spec.region_list()] if spec else []
        for quantity in provides:
            for body in (domain.where or view_names):
                out.append(app("C4.reads_zero.given_zero",
                               quantity=catalog_api.quantity_name(quantity)["name"], quantity_id=quantity,
                               body=body, method_id=f"{domain.capability}/{domain.method}"))
    return out


def _domains_in(plan, body):
    """The compiled domains acting in `body`: (domain, what it provides and
    publishes, the ports it reads)."""
    coupled = getattr(plan, "coupled", None)
    out = []
    for domain in getattr(coupled, "domains", ()) or ():
        try:
            names = [r.name for r in domain.regions(coupled)]
        except Exception:
            continue
        if body in names:
            gives = set(getattr(domain, "PROVIDES", ()) or ()) | set(getattr(domain, "PUBLISHES", ()) or ())
            out.append((domain, gives, set(getattr(domain, "REQUIRES", ()) or ())))
    return out


def _bearing(plan, quantity, body, zero_at):
    """The zeros that bear on `quantity` in `body`: an input a compiled
    domain acting there reads (its REQUIRES) while it gives the quantity
    (its PROVIDES or PUBLISHES), and that reads zero there. A coolant
    temperature is left out where the same body's heat transfer coefficient
    is zero too: the exchange is htc x (T - coolant), so with no htc the
    coolant's temperature changes nothing."""
    found = []
    for domain, gives, reads in _domains_in(plan, body):
        if quantity not in gives:
            continue
        if _face_not_cooled(domain):
            # a face that is not cooled reads htc and coolant_temperature
            # and ignores them (HeatStack1D's own words, g4domain l.3290)
            reads = reads - {"htc", "coolant_temperature"}
        for port in sorted(reads):
            if (port, body) in zero_at and port not in found:
                found.append(port)
    if "htc" in found and "coolant_temperature" in found:
        found.remove("coolant_temperature")
    return found


def _face_not_cooled(domain):
    try:
        return str(domain.p("cooled_face", "none") or "none") == "none"
    except Exception:
        return False


# The study's own ways a part loses heat: a convection or radiation method
# acting in it, a heat method's cooled face, a face held at a temperature.
LOSS_CAPABILITIES = ("convection", "radiative_exchange")


def insulated(study, body):
    """Whether nothing in the study takes heat out of `body`: no domain of a
    loss capability acts in it, and the heat method acting there has no
    cooled face and holds no face at a temperature (0 K means insulated, its
    own help). A part held at a temperature as a whole is not insulated:
    what holds it takes or gives whatever heat it must."""
    spec = study.spec()
    region = spec.regions.get(body) if spec is not None else None
    if region is not None and getattr(region, "fixed_temperature", False):
        return False
    for domain in study.domains:
        if domain.where and body not in domain.where:
            continue
        if domain.capability in LOSS_CAPABILITIES:
            return False
        if domain.capability == "heat":
            p = domain.params or {}
            if str(p.get("cooled_face", "none") or "none") != "none":
                return False
            if float(p.get("left_temperature", 0.0) or 0.0) > 0 or float(p.get("right_temperature", 0.0) or 0.0) > 0:
                return False
    return True


def assumptions(study, plan, zeros, ref_of, filled):
    """Per goal and body, the zeros the answer stands on, by key: a key of
    their own for the quantities whose zero has a plain meaning (no heat
    leaves, nothing heats it, not irradiated), else the general one."""
    from . import catalog_api
    zero_at = {(z["args"]["quantity_id"], z["args"]["body"]) for z in zeros}
    out = []
    for goal in study.goals:
        lines = []
        for body in goal.where or filled:
            heats = [d for d, gives, _r in _domains_in(plan, body) if goal.quantity in gives
                     and getattr(d, "CAPABILITY", "") == "heat"]
            if heats and insulated(study, body):
                lines.append(app("assumption.insulated", body=body, goal_quantity_id=goal.quantity))
            if heats and any(_is_heat_loss(d) and body in d.where for d in study.domains):
                lines.append(app("assumption.loss_by_volume", body=body, goal_quantity_id=goal.quantity))
            for port in _bearing(plan, goal.quantity, body, zero_at):
                key = f"assumption.zero.{port}" if f"assumption.zero.{port}" in TEXTS else "assumption.zero"
                lines.append(app(key, quantity=catalog_api.quantity_name(port)["name"], quantity_id=port,
                                 body=body, goal_quantity_id=goal.quantity))
        out.append({"goal": ref_of(goal), "assumptions": lines})
    return out


def nothing_drives(study, plan, zeros, ref_of, filled):
    """A goal's quantity that nothing can change: every input the domains
    giving it in a body read is zero there - a warning, not a refusal (a
    start that differs from the surroundings, or a fixed temperature, still
    moves it)."""
    from . import catalog_api
    zero_at = {(z["args"]["quantity_id"], z["args"]["body"]) for z in zeros}
    out = []
    for goal in study.goals:
        for body in goal.where or filled:
            reads = set()
            givers = [x for x in _domains_in(plan, body) if goal.quantity in x[1]]
            for _d, _g, r in givers:
                reads |= r
            if givers and reads and all((port, body) in zero_at for port in reads):
                out.append(app("C4.warning.nothing_drives",
                               quantity=catalog_api.quantity_name(goal.quantity)["name"],
                               quantity_id=goal.quantity, body=body, goal=ref_of(goal),
                               inputs=sorted(reads)))
    return out


def _readers(study, quantity, body):
    out = []
    for domain in study.domains:
        if domain.where and body not in domain.where:
            continue
        method, cap = domain.spec(), domain.cap()
        reads = list((method.requires if method else None) or (cap.requires if cap else []))
        if quantity in reads:
            out.append(domain)
    return out


def _is_heat_loss(domain):
    from . import heatloss
    return (domain.capability == heatloss.CAPABILITY and domain.method == heatloss.METHOD
            and domain.why == heatloss.WHY)


def _hole_for_heat_loss(study, quantity, body):
    """An input only the heat-loss method the person chose reads - it is run
    without it on purpose (no flow: Newton cooling)."""
    if not quantity:
        return False
    readers = _readers(study, quantity, body)
    return bool(readers) and all(_is_heat_loss(d) for d in readers)


def _missing_on_card(study, missing, runs_here):
    """Study.missing's items, each marked whether the card shows it: not an
    engine the core lists as 'not wired in yet' where it is set up and runs
    here (can_run ready), and not a domain or question that only feeds the
    person's heat-loss method's deliberately unfed inputs. Those stay in
    `missing_all` with `detail_reason`."""
    names = [r.name for r in study.spec().region_list()] if study.spec() else []
    by_label = {}
    for domain in study.domains:
        by_label.setdefault(domain.label(), []).append(domain)
    questions = {h.question: h for h in study.open if not h.answered()}
    out = []
    for item in missing:
        text = item["text"]["text"]
        card, reason = True, None
        if text.endswith(" is not wired in yet") and runs_here:
            card, reason = False, app("C4.detail.engine_runs_here")
        elif text.endswith(" is below the rigor you asked for"):
            label = text[:-len(" is below the rigor you asked for")]
            for domain in by_label.get(label, []):
                method, cap = domain.spec(), domain.cap()
                gives = list((method.provides if method else None) or (cap.provides if cap else []))
                if gives and all(_hole_for_heat_loss(study, q, b) for q in gives
                                 for b in (domain.where or names)):
                    card, reason = False, app("C4.detail.loss_input")
        elif text in questions:
            hole = questions[text]
            if _hole_for_heat_loss(study, hole.quantity, hole.where):
                card, reason = False, app("C4.detail.loss_input")
        out.append({**item, "card": card, "detail_reason": reason})
    return out


def _missing_lines(study):
    """Study.missing's items said as one story with C1: an open question the
    resolver answered for now (provisional) is 'assumed: <what it took>';
    one with nothing taken is still open."""
    out = []
    for hole in study.open:
        if hole.answered():
            continue
        label = None
        if hole.provisional:
            label = next((l for c, m, l in hole.options if f"{c}/{m}" == hole.provisional), hole.provisional)
        args = dict(question=hole.question or "", quantity_id=hole.quantity, body=hole.where or "",
                    blocking=bool(hole.blocking))
        line = (app("C4.missing.assumed", assumed=label, assumed_id=hole.provisional, **args) if label
                else app("C4.missing.open", **args))
        out.append({"line": line, "blocking": bool(hole.blocking), "provisional": hole.provisional or None,
                    "question": ctext(hole.question, "g4study.Open.question") if hole.question else None})
    return out


def _placeholder_of(goal, spec):
    """Whether the limit that judges the goal is a catalogue placeholder
    (its source says so): said by key, never silently."""
    found = _judged_by(goal, spec, goal.limit, goal.against)
    judged = found.get("judged") or {}
    text = ((judged.get("source") or {}).get("text") or "")
    if "placeholder" in text:
        return {"placeholder": True, "placeholder_words": app("B3.placeholder.judges", criterion_id=judged.get("id"))}
    return {"placeholder": False, "placeholder_words": None}


def contract(session):
    """What it will answer, what it will not tell you, what it
    costs - and whether it can run here."""
    study, spec = session.study, session.spec
    with core.core_call():
        plan = compile_plan(session)
        type_spec = study.type_spec()
        will_answer = []
        from . import flow
        for goal in study.goals:
            line, parts = flow.goal_line(session, goal)
            ref = session.goal_ref(goal)
            will_answer.append({"goal": goal.id, "ask": goal.ask, "quantity": goal.quantity,
                                "describe": ctext(goal.describe(), "g4study.Goal.describe"),
                                "limit": {**_goal_account(goal, spec), **flow._shown_limit(session, goal, ref)},
                                "line": line, "parts": parts})
        asked_as = (ctext(f"{type_spec.label.lower()} - {type_spec.says.lower()}",
                          "g4catalog.StudyType (label - says)") if type_spec else None)
        asked_as_line = (app("C4.asked_as", type=type_spec.label, says=type_spec.says,
                             type_id=study.study_type) if type_spec else None)
        conditions = [ctext(c, "g4study.Study.conditions") for c in study.conditions()]
        condition_lines = []
        for applied in study.loads:
            entry = applied.spec()
            condition_lines.append(app(
                "C4.condition", load=entry.label if entry else applied.load, load_id=applied.load,
                value=f"{applied.amount():g}", number=applied.amount(), unit=entry.unit if entry else "",
                where=", ".join(applied.where) if applied.where else app("C4.every_body")["text"],
                bodies=list(applied.where)))
        will_run = [{"what": ctext(r["what"], "g4study.Study.will_run"),
                     "where": r["where"],
                     "why": ctext(r["why"], "g4study.Study.will_run (why)") if r["why"] else None,
                     "why_absent": None if r["why"] else app("model.why_absent"),
                     "cost": r["cost"], "ready": r["ready"],
                     "status": ctext(r["status"], "g4study.Study.will_run") if r.get("status") else None}
                    for r in study.will_run()]
        method_limits = [{"what": ctext(what, "g4study.Study.wont_tell"),
                          "limit": ctext(limit, "g4catalog.Method.limits / StudyType.note")}
                         for what, limit in study.wont_tell()]
        missing = [{"text": ctext(m["text"], "g4study.Study.missing"),
                    "detail": ctext(m["detail"], "g4study.Study.missing") if m["detail"] else None,
                    "blocking": m["blocking"]} for m in study.missing()]
        reads_zero = [ctext(n, "g4compile.RunPlan.notes") for n in plan.notes
                      if n.endswith("has nothing feeding it, so it is zero.") or " is zero - " in n]
        reads_zero_lines = [_zero_line(n) for n in plan.notes
                            if n.endswith("has nothing feeding it, so it is zero.") or " is zero - " in n]
        reads_zero_lines += zero_sources(study)
        # a zero the study does feed is no zero
        reads_zero_lines = [z for z in reads_zero_lines
                            if not ((z.get("args") or {}).get("quantity_id") and (z.get("args") or {}).get("body")
                                    and fed(study, z["args"]["quantity_id"], z["args"]["body"]))]
        other_notes = [ctext(n, "g4compile.RunPlan.notes") for n in plan.notes
                       if not (n.endswith("has nothing feeding it, so it is zero.") or " is zero - " in n)]
        resolver_notes = [ctext(n, "g4study.Study.notes") for n in (study.notes or [])]
        unconnected = [ctext(f"{d.label()} is described and nothing computes it.", "service from g4catalog.Method.ready")
                       for d in study.domains if d.spec() is not None and not d.spec().ready()]
        provenance = []
        view = session.view()
        for region in view.filled():
            body = spec.regions.get(region.name)
            if body is None or not body.mixture:
                continue
            wanted = ["conductivity", "specific_heat"]
            if getattr(body, "damage", False):
                wanted.append("displacement_energy")
            values = body.mixture.provenance(wanted, body.temperature)
            provenance.append({"body": region.name,
                               "values": [{"name": v.name, "tier": v.tier,
                                           "describe": ctext(v.describe(), "g4props.Value.describe")}
                                          for v in values]})
        # Study.run_count and Study.cost_note's own parts (g4study.py
        # l.2781-2810): the run count a many-run type implies, each chosen
        # method's cost class, and an engine use counted as at least
        # "minutes", as cost_note counts it. No time or disk is estimated.
        pieces = []
        for domain in study.domains:
            method = domain.spec()
            pieces.append({"what": ctext(domain.label(), "g4study.Domain.label"),
                           "kind": "method", "cost": method.cost if method else None})
        import g4engine
        for use in study.engine_uses:
            eng = use.spec()
            # a formula or a stored table stands in for the program and
            # answers at once: it is not "minutes"
            try:
                stand_in = g4engine.adapter_class(use.engine, use.params) in (g4engine.TableAdapter,
                                                                              g4engine.AnalyticAdapter)
            except Exception:
                stand_in = False
            pieces.append({"what": ctext(use.label(), "g4study.EngineUse.label"), "kind": "engine",
                           "cost": "free" if stand_in else "minutes", "stand_in": stand_in,
                           "engine_cost": ctext(eng.cost, "g4catalog.Engine.cost") if eng and eng.cost else None})
        order = {"free": 0, "seconds": 1, "minutes": 2, "hours": 3}
        known = [p["cost"] for p in pieces if p["cost"] in order]
        type_spec = study.type_spec()
        cost = {"runs": study.run_count(), "runs_kind": type_spec.runs if type_spec else None,
                "executor_runs": executor_runs(study),
                "runs_executor": executor_runs(study)["total"],
                "runs_executor_is": executor_runs(study)["total_is"],
                "pieces": pieces,
                "slowest": max(known, key=order.get) if known else "free",
                "sentence": ctext(study.cost_note(), "g4study.Study.cost_note"),
                "line": app("C4.runs.instant" if not known or max(known, key=order.get) == "free" else "C4.runs",
                            count=study.run_count(),
                            slowest=app(f"C4.cost.{max(known, key=order.get) if known else 'free'}")["text"],
                            slowest_id=max(known, key=order.get) if known else "free"),
                "time_and_disk": app("C4.cost.estimate")}
    ready, wired = plan.ready(), plan.wired()
    problems, fenced = _split(plan.problems)
    with core.core_call():
        zeros = [z for z in reads_zero_lines if z.get("key")]
        here = runs_here_blockers(session, plan, zeros)
        filled = [r.name for r in session.view().filled()]
        bearing = assumptions(session.study, plan, zeros, session.goal_ref, filled)
        drives = nothing_drives(session.study, plan, zeros, session.goal_ref, filled)
        missing_lines = _missing_lines(session.study)
        for entry, goal in zip(will_answer, session.study.goals):
            entry["limit"].update(_placeholder_of(goal, spec))
    if ready and here["blocking"]:
        ready = False
        verdict = {"state": here["state"], "text": app(f"C4.state.{here['state']}"),
                   "reasons": here["blocking"]}
    elif ready:
        verdict = {"state": "ready", "text": app("C4.ready"),
                   "describe": [ctext(d, "g4compile.RunPlan.describe") for d in plan.describe()]}
    elif fenced and not problems:
        verdict = {"state": "not_exercised", "text": app("C4.not_exercised_state")}
    elif wired and plan.unavailable:
        verdict = {"state": "sound_but_machine_missing", "text": app("C4.sound_but_missing")}
    else:
        verdict = {"state": "not_yet", "text": app("C4.not_yet")}
    with core.core_call():
        missing_all = _missing_on_card(session.study, missing, verdict["state"] == "ready" and ready)
        for entry in missing_lines:
            entry["card"] = not _hole_for_heat_loss(session.study, entry["line"]["args"].get("quantity_id"),
                                                    entry["line"]["args"].get("body"))
    missing = [m for m in missing_all if m["card"]]
    return {
        "will_answer": {"goals": will_answer, "asked_as": asked_as, "asked_as_line": asked_as_line,
                        "conditions": conditions, "condition_lines": condition_lines,
                        "will_run": will_run},
        "will_not_tell": {"unconnected": unconnected, "reads_zero": reads_zero,
                          "reads_zero_lines": reads_zero_lines,
                          "method_limits": method_limits, "missing": missing, "missing_all": missing_all,
                          "nothing_missing": app("C4.nothing_missing") if not missing else None,
                          "notes": other_notes, "resolver_notes": resolver_notes},
        "cost": cost,
        "can_run": {**verdict, "ready": ready, "wired": wired if not fenced else None,
                    "not_exercised": [{"key": "C4.not_exercised", "source": "app", "text": p} for p in fenced],
                    "problems": [ctext(p, "g4compile.RunPlan.problems") for p in problems],
                    "unavailable": [ctext(p, "g4compile.RunPlan.unavailable") for p in plan.unavailable],
                    "also_missing": app("C4.also_missing") if (plan.unavailable and not wired) else None,
                    "starts_refused": [p for p in getattr(plan, "_mp_starts", []) if not p["allowed"]],
                    "blocked_here": here["blocking"]},
        "where_numbers_came_from": provenance,
        # what stands behind the answer: zeros that bear on a goal's quantity
        # (the assumptions), a quantity nothing drives (a warning), each open
        # question said as assumed or still open
        "assumptions": bearing,
        "warnings": drives,
        "missing_lines": missing_lines,
        "runs_here": here,
        # What the core says of the geometry (geometry.geometry_said): the
        # compile states a nesting refusal only once its earlier steps pass,
        # so it is carried here whether or not the compile reached it.
        "geometry_said": _geometry_said(session),
    }


def summary(session):
    """Per body: phenomena, method, why, constants (from the
    library vs stated), couplings, engine uses."""
    import g4catalog
    import g4study
    study = session.study
    bodies = session.body_names()
    with core.core_call():
        domains = []
        for d in study.domains:
            cap, method = d.cap(), d.spec()
            specs = {p.name: p for p in (method.params if method else [])}
            library = [n for n, v in d.params.items() if n in specs and v == specs[n].default]
            stated = [n for n, v in d.params.items() if n not in specs or v != specs[n].default]
            domains.append({
                "id": d.id, "capability": d.capability, "method": d.method,
                "label": ctext(d.label(), "g4study.Domain.label"),
                "phenomenon": ctext(cap.label if cap else d.capability, "g4catalog.Capability.label"),
                "field": cap.field if cap else None,
                "method_label": ctext(method.label if method else d.method, "g4catalog.Method.label"),
                "tier": method.tier if method else None, "cost": method.cost if method else None,
                "ready": bool(method and method.ready()),
                "where": list(d.where), "everywhere": not d.where,
                "why": ctext(d.why, "g4study.Domain.why") if d.why else None,
                "why_absent": None if d.why else app("model.why_absent"),
                **_reason_of(d),
                "pinned": d.pinned, "kept": d.kept(),
                "limits": ctext(method.limits, "g4catalog.Method.limits") if method and method.limits else None,
                "constants": {"total": len(d.params), "from_library": len(library),
                              "stated": len(stated), "stated_names": stated,
                              "declared": len(specs)},
            })
        couplings = [_coupling_entry(c, study) for c in study.couplings]
        engines = []
        for use in study.engine_uses:
            eng = use.spec()
            engines.append({"id": use.id, "engine": use.engine, "usage": use.usage,
                            "label": ctext(use.label(), "g4study.EngineUse.label"),
                            "usage_words": ctext(dict((m, l) for m, l, _h in g4catalog.USAGE_MODES).get(use.usage, use.usage),
                                                 "g4catalog.USAGE_MODES"),
                            "produces": list(use.produces),
                            "why": ctext(use.why, "g4study.EngineUse.why") if use.why else None,
                            "why_absent": None if use.why else app("model.engine_why_absent"),
                            "config": use.params.get("config"), "pinned": use.pinned,
                            "adopted_by": use.adopted_by,
                            "bodies": use.regions(bodies),
                            "cost": eng.cost if eng else None})
        per_body = []
        for name in bodies:
            here = [d for d in domains if d["everywhere"] or name in d["where"]]
            per_body.append({"body": name,
                             "phenomena": [d["id"] for d in here],
                             "engines": [e["id"] for e in engines if name in e["bodies"]],
                             "couplings": [i for i, c in enumerate(couplings)
                                           if c["where"] in (name, g4study.GLOBAL)]})
    totals = {"constants": sum(d["constants"]["total"] for d in domains),
              "from_library": sum(d["constants"]["from_library"] for d in domains),
              "stated": sum(d["constants"]["stated"] for d in domains)}
    derived = None
    if not study.couplings and study.domains:
        derived = _couplings_on_a_copy(session)
    return {"bodies": per_body, "domains": domains, "couplings": couplings, "engines": engines,
            "couplings_stated": len(study.couplings),
            "couplings_derived": derived,
            "constants": totals}


def machine(session):
    """The engines the catalogue knows, and what this machine says about
    them without starting anything. The old app's
    Check (UsageDialog.connection_report -> adapter.available()) can start
    WSL, Docker or a solver's Python, so it is not exercised here: the
    compile asks it under the fence, and what the fence refused is listed."""
    import g4catalog
    import shutil
    out = []
    for engine in g4catalog.ENGINES:
        out.append({"id": engine.id, "label": ctext(engine.label, "g4catalog.Engine.label"),
                    "modes": {m: list(q) for m, q in engine.modes.items()},
                    "needs": list(engine.needs), "cost": engine.cost, "detect": engine.detect,
                    "note": ctext(engine.note, "g4catalog.Engine.note") if engine.note else None,
                    "meshes": engine.meshes,
                    "check": {"method": "g4interview.UsageDialog.connection_report -> "
                                        "g4engine.make_adapter(engine, 'check', params).available()",
                              "exercised": False,
                              "why": app("machine.not_exercised")}})
    uses = []
    plan = session.last_plan
    for use in session.study.engine_uses:
        runtime = use.setting("runtime")[1] if use.setting("runtime")[0] else "native"
        uses.append({"id": use.id, "engine": use.engine, "config": use.params.get("config"),
                     "runtime": runtime})
    refused = [p for p in getattr(plan, "_mp_starts", []) if not p["allowed"]] if plan else []
    return {"engines": out, "study_uses": uses,
            "last_compile_refused_starts": refused,
            "fence": {"policy": core.fence_mode() if core.fence_enabled() else "off",
                      "mode": core.fence_mode() if core.fence_enabled() else "off",
                      "words": app(f"machine.fence.{core.fence_mode() if core.fence_enabled() else 'off'}"),
                      "probes": os.environ.get(core.ENV_PROBES, core.SETTINGS.get("probes", "python")),
                      "starts": [dict(p) for p in core.PROBES[-50:]]},
            "on_path": {"wsl": bool(shutil.which("wsl")), "docker": bool(shutil.which("docker"))}}


def _geometry_said(session):
    from . import geometry
    with core.core_call():
        said = geometry.geometry_said(session.spec, session.study)
    plan = session.last_plan
    reached = set(plan.problems + plan.notes) if plan is not None else set()
    for item in said:
        item["in_this_compile"] = item["text"]["text"] in reached
    return said


# ---------------------------------------------------------------------------
# B3: every limit that could judge a goal, before anything is picked
# ---------------------------------------------------------------------------

def _crit_out(crit):
    if crit is None:
        return None
    return {"id": crit.id, "value": crit.value, "unit": crit.unit, "compare": crit.compare,
            "sense": "not_above" if crit.compare == "max" else "not_below",
            "describe": ctext(crit.describe(), "g4catalog.Criterion.describe"),
            "source": ctext(crit.source, "g4catalog.Criterion.source") if crit.source else None}


def _judged_by(goal, spec, limit, against):
    """g4study.goal_limit on a copy of `goal` with `limit` and `against`, the
    material's limit followed first as the compile follows it."""
    import g4compile
    import g4study
    from types import SimpleNamespace
    draft = copy.copy(goal)
    draft.limit, draft.against = copy.deepcopy(limit), against or ""
    if spec is not None:
        try:
            g4compile.follow_material_limits(SimpleNamespace(goals=[draft]), spec)
        except Exception:
            pass
    found = g4study.goal_limit(draft)
    return {"source": found.source, "judged": _crit_out(found.judged),
            "shown": [{"source": s, "criterion": _crit_out(c)} for s, c in found.shown],
            "said": ctext(found.said, "g4study.goal_limit") if found.said else None}


def limit_candidates(session, goal):
    """What could judge `goal`: your limit, the limit that follows each
    body's material (g4compile._own_limit, for a criterion that stands in for
    a material's property), each catalogue criterion - and for each choice
    the card offers, which of them would judge it, by the core's own
    precedence (g4study.LIMIT_SOURCES: yours, the material's, the catalogue's)."""
    import g4catalog
    import g4compile
    import g4study
    spec = session.spec
    bodies = list(goal.where or sorted(spec.regions)) if spec is not None else []
    q = g4catalog.quantity(goal.quantity)
    yours = None
    if goal.limit is not None:
        yours = {"limit": copy.deepcopy(goal.limit), "unit": q.unit if q else "",
                 "problems": [ctext(p, "g4study.limit_problems") for p in g4study.limit_problems(goal)],
                 "criterion": _crit_out(g4study.your_limit(goal))}
    material, catalogue = [], []
    for crit in g4catalog.criteria_for(goal.quantity):
        entry = _crit_out(crit)
        entry.update({"name": app("B3.name.catalogue", label=crit.label, criterion_id=crit.id,
                                  value=f"{crit.value:g}", unit=crit.unit),
                      "label": ctext(crit.label, "g4catalog.Criterion.label"),
                      "applies_to": ctext(crit.applies_to, "g4catalog.Criterion.applies_to") if crit.applies_to else None,
                      "validity": ctext(crit.validity, "g4catalog.Criterion.validity") if crit.validity else None,
                      "placeholder": "placeholder" in (crit.source or ""),
                      "follows_material": crit.id in g4compile.FOLLOWS_MATERIAL,
                      "stands_in_for": (g4compile.STANDS_IN_FOR[crit.id][0]
                                        if crit.id in g4compile.STANDS_IN_FOR else None)})
        catalogue.append(entry)
        if crit.id not in g4compile.STANDS_IN_FOR or spec is None:
            continue
        probe = copy.copy(goal)
        probe.against = crit.id
        for body in bodies:
            found = g4compile._own_limit(probe, body, spec)
            if found is None:
                continue
            recipe, own = found
            material.append({
                "body": body, "criterion": crit.id,
                "property": g4compile.STANDS_IN_FOR[crit.id][0],
                "recipe": recipe.name if recipe is not None else None,
                "value": float(own.value) if own is not None and isinstance(own.value, (int, float)) else None,
                "unit": own.unit if own is not None else None,
                "tier": own.tier if own is not None else None,
                "source": ctext(own.source, "g4props") if own is not None and own.source else None,
                "sense": "not_above" if crit.compare == "max" else "not_below",
                "follows": bool(own is not None and crit.id in g4compile.FOLLOWS_MATERIAL
                                and own.tier in g4compile.FOLLOWED_TIERS),
                "name": app("B3.name.material", body=body,
                            material=recipe.name if recipe is not None else body,
                            property=g4compile.STANDS_IN_FOR[crit.id][0].replace("_", " "),
                            property_id=g4compile.STANDS_IN_FOR[crit.id][0],
                            tier=own.tier if own is not None else ""),
                "from": "g4compile._own_limit"})
    choices = [{"choice": "none", **_judged_by(goal, spec, None, "")}]
    if goal.limit is not None:
        choices.append({"choice": "yours", **_judged_by(goal, spec, goal.limit, goal.against)})
    for crit in g4catalog.criteria_for(goal.quantity):
        judged = _judged_by(goal, spec, None, crit.id)
        judged["outranked"] = judged["source"] != "catalogue"
        choices.append({"choice": f"catalogue:{crit.id}", **judged})
        if goal.limit is not None:
            choices.append({"choice": f"yours+catalogue:{crit.id}",
                            **_judged_by(goal, spec, goal.limit, crit.id)})
    return {"precedence": list(g4study.LIMIT_SOURCES), "yours": yours, "material": material,
            "catalogue": catalogue, "choices": choices, "bodies": bodies,
            "unit": q.unit if q else "", "display_units": units.display_units(q.unit if q else "")}


# ---------------------------------------------------------------------------
# B4's detail: the clock's step, record interval, integrator, tolerances
# ---------------------------------------------------------------------------

SCHEDULE_DETAIL = ("dt", "output_every", "integrator", "rtol", "atol")


def schedule_problem(schedule):
    """The core's own refusal of a schedule, or None: g4compile._solver_from
    read into a g4system.System's solver, then its _validate_solver."""
    import g4compile
    import g4system
    from types import SimpleNamespace
    system = g4system.System("check")
    system.solver.update(g4compile._solver_from(SimpleNamespace(schedule=dict(schedule))))
    try:
        system._validate_solver()
    except g4system.SystemError as error:
        return str(error)
    except Exception as error:
        return f"{type(error).__name__}: {error}"
    return None


def schedule_detail(study):
    """Each Detail setting: its value in the study, what the core uses when
    the study leaves it out, and who reads it."""
    import g4system
    defaults = g4system.System("defaults").solver
    s = study.schedule
    return {
        "dt": {"value": s.get("dt"), "default": 60.0, "unit": "s", "display_units": units.display_units("s"),
               "read_by": "g4compile._solver_from (the macro step: how often an engine is asked again and a sample recorded)"},
        "output_every": {"value": s.get("output_every"), "default": 60.0, "unit": "s",
                         "display_units": units.display_units("s"), "read_by": None,
                         "note": app("B4.output_every_not_read")},
        "integrator": {"value": s.get("integrator"), "default": "ros2", "choices": ["ros2", "rk45", "rk4"],
                       "read_by": "g4compile._solver_from"},
        "rtol": {"value": s.get("rtol"), "default": defaults.get("rtol"), "unit": "",
                 "read_by": "g4compile._solver_from (passed only where the study sets it)"},
        "atol": {"value": s.get("atol"), "default": defaults.get("atol"), "unit": "",
                 "read_by": "g4compile._solver_from (passed only where the study sets it)"},
    }


def set_schedule(study, changes):
    """Write Detail settings, each checked by the core's own solver check;
    None takes rtol/atol back to the core's default. Returns the refusal
    Text or None, and changes nothing when refused."""
    draft = dict(study.schedule)
    for key, value in (changes or {}).items():
        if key not in SCHEDULE_DETAIL:
            continue
        if value is None and key in ("rtol", "atol"):
            draft.pop(key, None)
            continue
        if key in ("dt", "output_every"):
            try:
                draft[key] = (units.to_seconds(value.get("value"), value.get("unit", "s"))
                              if isinstance(value, dict) else units.number(value))
            except (TypeError, ValueError, units.UnitError):
                return app("B2.refusal.not_a_time")
        elif key == "integrator":
            draft[key] = str(value)
        else:
            try:
                draft[key] = units.number(value)
            except (TypeError, ValueError):
                return app("C1.refusal.not_a_number", text=value)
    if "output_every" in draft and not (isinstance(draft["output_every"], (int, float))
                                        and draft["output_every"] > 0):
        return app("B4.refusal.not_above_zero")
    said = schedule_problem(draft)
    if said:
        return ctext(said, "g4system.System._validate_solver")
    study.schedule.clear()
    study.schedule.update(draft)
    return None


def _couplings_on_a_copy(session):
    """The couplings the resolver would derive, worked out on a copy of the
    study: a file that states none keeps stating none (opening never
    resolves - a file is its author's statement), and the summary can still
    say who would tell whom what."""
    import json as _json
    import g4study
    with core.core_call():
        key = _json.dumps(session.study.to_dict(), sort_keys=True, default=str)
        held = getattr(session, "_derived_couplings", None)
        if held is not None and held[0] == key:
            return held[1]
        copy_ = g4study.Study.from_dict(copy.deepcopy(session.study.to_dict()))
        try:
            copy_.resolve(session.view())
        except Exception as error:
            out = {"refused": ctext(f"{type(error).__name__}: {error}", "g4study.Study.resolve (on a copy)")}
        else:
            out = {"note": app("model.couplings_derived"),
                   "couplings": [_coupling_entry(c, copy_) for c in copy_.couplings]}
        session._derived_couplings = (key, out)
        return out


def executor_runs(study):
    """How many runs the study type's executor will make (g4studytypes),
    where Study.run_count (the product of every vary entry's count, l.2781)
    says otherwise. `trials` are what Runner.trial runs - the worker's
    runs_done counts them; `extra_model_runs` are runs an executor makes
    without a trial (the converge restart check's two halves)."""
    import g4qualify
    import g4studytypes
    kind = study.study_type
    vary = list(study.vary)
    out = {"core_run_count": study.run_count(), "exact": True, "trials": None,
           "at_most": None, "extra_model_runs": 0, "from": f"g4studytypes._{kind}"}
    if kind in ("transient", "steady_state", "event", "lifetime", "regression"):
        out["trials"] = 1
    elif kind == "map":
        total = 1
        for entry in vary:
            total *= len(g4studytypes.grid_for(entry))
        out["trials"] = total if vary else 0
    elif kind == "sensitivity":
        out["trials"] = 1 + 2 * len(vary) if vary else 0
    elif kind == "uncertainty":
        out["trials"] = int(study.samples) if vary else 0
    elif kind == "bound":
        out["trials"] = 2 ** len(vary) if vary else 0
    elif kind == "compare":
        out["trials"] = 2 * len(vary)
    elif kind == "screen":
        out["trials"] = 1 + len(study.domains)
    elif kind == "converge":
        trials, refused = 0, []
        for entry in vary:
            if entry.kind != "list":
                continue
            levels = [v for v in entry.values if isinstance(v, (int, float))]
            knob = None
            if len(levels) >= 3:
                try:
                    knob = g4qualify.knob_for(entry.target, levels)
                except ValueError:
                    knob = None
            own = g4studytypes.read_assignment(study, entry.target)
            if knob is None or own is None or not any(
                    abs(float(own) - level) <= 1e-12 * max(1.0, abs(level)) for level in knob.levels):
                refused.append(entry.target)
                continue
            trials += len(knob.levels)
        if trials and any(e.kind in ("normal", "uniform") for e in vary):
            trials += max(int(study.samples), 2)
        if trials and study.schedule.get("check_restart"):
            trials += 1
            out["extra_model_runs"] = 2
        out["trials"] = trials
        out["ladders_refused"] = refused
    elif kind == "design_point":
        out.update({"exact": False, "trials": 2, "at_most": 14})
    elif kind == "optimise":
        budget = max(int(getattr(study, "samples", 0) or 60), 20)
        out.update({"exact": False, "trials": 1, "at_most": 1 + budget})
    elif kind == "calibrate":
        out.update({"exact": False, "trials": 1, "at_most": 1 + 6 * len(vary)})
    else:
        out["trials"] = study.run_count()
    # every model run the worker counts: each trial, and the runs an
    # executor makes outside a trial (the converge restart check's halves)
    out["runs"] = (out["trials"] or 0) + out["extra_model_runs"]
    out["runs_at_most"] = (None if out["at_most"] is None
                           else out["at_most"] + out["extra_model_runs"])
    out["total"] = out["runs"] if out["exact"] else out["runs_at_most"]
    out["total_is"] = "exact" if out["exact"] else "at_most"
    out["differs_from_core"] = out["total"] != out["core_run_count"] or not out["exact"]
    return out


def have_preview(path, kind="measurement", max_points=500):
    """What the core itself would read of a `have` file: a measurement by
    g4studytypes._read_measurements (calibrate's reader: (time, value) pairs
    from a two-column CSV, header optional), a baseline by _read_baseline
    (regression's: the "final" values of a g4baseline file). Decimated as
    result.series decimates, or the core's own refusal."""
    import g4studytypes
    from . import results
    if not path:
        return {"ok": False, "refusal": app("have.no_path")}
    if kind == "measurement":
        pairs = g4studytypes._read_measurements(path)
        if not pairs:
            said = ctext(f"Could not read measurements from {os.path.basename(path)}.", "g4studytypes._calibrate")
            refusal = app("have.measurement_unreadable", file=os.path.basename(path))
            refusal["core"] = said
            return {"ok": False, "kind": kind, "path": path, "refusal": refusal}
        times = [t for t, _v in pairs]
        values = [v for _t, v in pairs]
        t, v, _kept = results.decimate(times, values, int(max_points))
        return {"ok": True, "kind": kind, "path": path, "points": len(pairs), "t": t, "v": v,
                "read_by": "g4studytypes._read_measurements"}
    if kind == "baseline":
        final = g4studytypes._read_baseline(path)
        if not final:
            return {"ok": False, "kind": kind, "path": path,
                    "refusal": {"key": "have.baseline_empty", "source": "app",
                                "text": f"{os.path.basename(path)} holds no final values a regression reads (a g4baseline file's \"final\")."}}
        return {"ok": True, "kind": kind, "path": path, "final": units.jsonable(final),
                "signals": len(final), "read_by": "g4studytypes._read_baseline"}
    return {"ok": False, "kind": kind, "path": path, "refusal": app("have.no_reader")}
