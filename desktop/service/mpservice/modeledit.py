"""
C3 made editable: what the old review page changes (g4interview.py),
reimplemented without its windows.

    set_method      SystemFlow._change_method + MethodDialog (l.1134-1172,
                    2925-3047): the domain's method, pinned; its settings
                    merged, never replaced - the new method's own defaults
                    seeded for what it declares and nothing set - then the
                    resolver again
    set_params      ParamEditor.values (l.2878-2922): each value coerced by
                    the method's own Param (g4system.Param.coerce: its kind,
                    its minimum and maximum, its choices), the whole set
                    refused by the first that does not read; then pinned, and
                    the resolver again
    add_phenomenon  SystemFlow._add_phenomenon + PhenomenonDialog
                    (l.1174-1190, 3482-3573): the capability on every body it
                    applies to (SystemView.applicable), its first built
                    method, its defaults, "you asked for it", pinned
    constants       every setting of every domain: value, unit, kind, help,
                    default, from the library (the catalogue's default) or
                    stated, and whose it is

Engine uses (UsageDialog, l.3069-3415) are not edited here: see the
protocol's notes.
"""

from . import core, model, units
from .session import ServiceError
from .texts import app
from .texts import core as ctext


def _domain(study, ref):
    """A domain by its index in study.domains, or by "<capability>" when one
    domain of it is there."""
    if isinstance(ref, int) or (isinstance(ref, str) and ref.isdigit()):
        index = int(ref)
        if 0 <= index < len(study.domains):
            return study.domains[index]
    else:
        found = [d for d in study.domains if d.capability == ref]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise ServiceError("ambiguous_domain", app("model.domain.ambiguous", ref=ref,
                                                       count=len(found)))
    raise ServiceError("no_domain", {"key": "model.domain.none", "source": "app",
                                     "text": f"There is no domain {ref!r} in this study."})


def _param_out(param, value, method_id):
    return {"name": param.name, "label": ctext(param.label, "g4system.Param.label"),
            "kind": param.kind, "unit": param.unit, "default": units.jsonable(param.default),
            "value": units.jsonable(value), "choices": list(param.choices),
            "minimum": param.minimum, "maximum": param.maximum,
            "help": ctext(param.help, "g4system.Param.help") if param.help else None,
            "from": "library" if value == param.default else "stated", "method": method_id}


def _coerce(param, raw):
    """ParamEditor.values for one field."""
    if param.kind in ("float", "int") and (raw is None or str(raw).strip() == ""):
        return param.default
    if param.kind == "table":
        if isinstance(raw, (list, tuple)):
            return [(float(a), float(b)) for a, b in raw]
        points = []
        for number, line in enumerate(str(raw).splitlines(), 1):
            text = line.split("#", 1)[0].strip()
            if not text:
                continue
            parts = [bit for bit in text.replace(",", " ").split() if bit]
            if len(parts) != 2:
                raise ValueError("line %d is not a time and a value" % number)
            points.append((float(parts[0]), float(parts[1])))
        return points
    return param.coerce(raw)


def methods_for(session, ref):
    """MethodDialog's list: every method of the domain's capability, with
    tier, cost, whether it is built, its limits, and its settings."""
    import g4catalog
    domain = _domain(session.study, ref)
    cap = domain.cap()
    out = []
    for method in (cap.methods if cap else []):
        engine = g4catalog.engine(method.engine) if method.engine else None
        out.append({"id": method.id, "label": ctext(method.label, "g4catalog.Method.label"),
                    "tier": method.tier, "cost": method.cost, "ready": bool(method.ready()),
                    "current": method.id == domain.method,
                    "limits": ctext(method.limits, "g4catalog.Method.limits") if method.limits else None,
                    "engine": method.engine or None,
                    "engine_label": ctext(engine.label, "g4catalog.Engine.label") if engine else None,
                    "params": [_param_out(p, domain.params.get(p.name, p.default), method.id)
                               for p in method.params]})
    return {"domain": session.study.domains.index(domain), "capability": domain.capability,
            "question": ctext(cap.question, "g4catalog.Capability.question") if cap else None,
            "off_means": ctext(cap.off_means, "g4catalog.Capability.off_means") if cap and cap.off_means else None,
            "methods": out}


def set_method(session, ref, method_id, params=None):
    domain = _domain(session.study, ref)
    cap = domain.cap()
    method = cap.method(method_id) if cap else None
    if method is None:
        raise ServiceError("no_method", {"key": "model.method.none", "source": "app",
                                         "text": f"{method_id!r} is not a method of {domain.capability}."})
    values = _values(method, params or {})
    domain.method = method.id
    domain.pinned = True
    settled = dict(domain.params)
    settled.update(values)
    for spec in method.params:
        settled.setdefault(spec.name, spec.default)
    domain.params = settled
    model.resolve(session)
    return session.study.domains.index(domain) if domain in session.study.domains else None


def _values(method, given):
    by_name = {p.name: p for p in method.params}
    out = {}
    for name, raw in given.items():
        param = by_name.get(name)
        if param is None:
            raise ServiceError("no_param", {"key": "model.param.none", "source": "app",
                                            "text": f"{name!r} is not a setting of {method.id}."})
        try:
            out[name] = _coerce(param, raw)
        except (ValueError, TypeError) as problem:
            # ParamEditor.values's words: "<label>: <what the Param said>"
            raise ServiceError("bad_param", ctext(f"{param.label}: {problem}", "g4system.Param.coerce"))
    return out


def set_params(session, ref, params):
    domain = _domain(session.study, ref)
    method = domain.spec()
    if method is None:
        raise ServiceError("no_method", {"key": "model.method.none", "source": "app",
                                         "text": f"{domain.method!r} is not a method of {domain.capability}."})
    values = _values(method, params or {})
    domain.params = {**domain.params, **values}
    domain.pinned = True
    model.resolve(session)


def phenomena(session):
    """PhenomenonDialog's list: every capability by field, with the bodies it
    applies to here (SystemView.applicable) and whether any method is built."""
    import g4catalog
    view = session.view()
    out = []
    for field, label in g4catalog.FIELDS:
        caps = []
        for cap in g4catalog.capabilities_in(field):
            where = [r.name for r in view.applicable(cap)]
            caps.append({"id": cap.id, "label": ctext(cap.label, "g4catalog.Capability.label"),
                         "provides": list(cap.provides), "applies_to": where,
                         "applies_when": cap.applies_when,
                         "question": ctext(cap.question, "g4catalog.Capability.question"),
                         "off_means": ctext(cap.off_means, "g4catalog.Capability.off_means") if cap.off_means else None,
                         "built": bool(cap.any_implemented()),
                         "in_study": bool(session.study.domain(cap.id))})
        if caps:
            out.append({"id": field, "label": ctext(label, "g4catalog.FIELDS"), "capabilities": caps})
    return out


ASKED = "you asked for it"     # the reason a phenomenon added here is given


def add_phenomenon(session, capability):
    import g4catalog
    import g4study
    cap = g4catalog.capability(capability)
    if cap is None:
        raise ServiceError("no_capability", {"key": "model.capability.none", "source": "app",
                                             "text": f"{capability!r} is not a phenomenon the catalogue holds."})
    where = [r.name for r in session.view().applicable(cap)]
    if not where:
        # PhenomenonDialog._save adds nothing that applies nowhere
        raise ServiceError("applies_nowhere", {"key": "model.capability.nowhere", "source": "app",
                                               "text": f"Nothing in your system matches '{cap.applies_when}'."})
    existing = session.study.domain(cap.id)
    if existing is None:
        method = next((m for m in cap.methods if m.ready()), cap.methods[0])
        session.study.domains.append(g4study.Domain(
            capability=cap.id, method=method.id, where=where,
            params={p.name: p.default for p in method.params},
            why=ASKED, pinned=True))
    else:
        existing.where, existing.pinned = where, True
    model.resolve(session)


def constants(session):
    """Every setting the study's methods read, for the Detail drawer: each
    domain's declared parameters with value, unit, kind, help, default and
    whether it is the library's (the catalogue's default) or stated; a value
    a domain holds that its method does not declare is listed as such."""
    out = []
    for index, domain in enumerate(session.study.domains):
        method = domain.spec()
        declared = {p.name: p for p in (method.params if method else [])}
        owner = {"domain": index, "capability": domain.capability, "method": domain.method,
                 "label": ctext(domain.label(), "g4study.Domain.label"), "where": list(domain.where)}
        for name, param in declared.items():
            row = _param_out(param, domain.params.get(name, param.default), domain.method)
            row["belongs_to"] = owner
            out.append(row)
        for name, value in domain.params.items():
            if name not in declared:
                out.append({"name": name, "label": None, "kind": None, "unit": None, "default": None,
                            "value": units.jsonable(value), "from": "stated", "declared": False,
                            "note": app("model.param.undeclared"), "belongs_to": owner})
    engines = []
    for use in session.study.engine_uses:
        for name, value in sorted(use.params.items()):
            engines.append({"name": name, "value": units.jsonable(value), "from": "stated",
                            "belongs_to": {"engine_use": use.id, "label": ctext(use.label(), "g4study.EngineUse.label")}})
    return {"constants": out, "engine_settings": engines,
            "counts": {"total": len(out), "from_library": sum(1 for r in out if r["from"] == "library"),
                       "stated": sum(1 for r in out if r["from"] == "stated")}}


def edit_reply(session):
    with core.core_call():
        return {"summary": model.summary(session)}
