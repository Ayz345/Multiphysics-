"""
B5.heat_loss: does a part lose heat to its surroundings?

Written through the study's own fields: a domain of the catalogue's
`convection` capability, method `correlation`, on the part (pinned, as a
person's choice). That method's block (g4blocks.Coolant, l.1677-1706) with
no flow fed to it - nothing in a study of a solid block feeds `mass_flow` -
takes `q = h * A * (T_wall - T_in)` off the part: Newton cooling to
surroundings at `T_in` through a film coefficient `h` over an area `A`.
`A` is the part's outer surface less the faces it shares with another
part (effects.free_area: the one rule for a loss to the surroundings). The heat leaves by volume (the method's own
limits say so: it uses the part's mean temperature), not through one face.

Not the `wall_film` method: with no flow it carries nothing away (its own
words), and a flow would be invented. Not the heat method's `cooled_face`:
it takes its fluid temperature from `coolant_temperature`, which only
`wall_film` gives.

"Still air" is not offered: the catalogue gives no film coefficient for it,
only "A few tens for air" in the method's help, and no shipped study states
one; a number here would be invented.
"""

from . import core, units
from .session import ServiceError
from .texts import app
from .texts import core as ctext

CAPABILITY, METHOD = "convection", "correlation"
WHY = "you said it loses heat to its surroundings"
H_UNITS = ("W/m2/K",)


def _ours(study, body):
    return [d for d in study.domains if d.capability == CAPABILITY and d.method == METHOD
            and list(d.where) == [body]]


def state(session):
    """Per filled body: insulated (no correlation domain of its own), or its
    surroundings' temperature (K) and film coefficient (W/m2/K)."""
    out = {}
    for region in session.view().filled():
        found = _ours(session.study, region.name)
        if found:
            p = found[0].params
            out[region.name] = {"choice": "own", "surroundings_K": float(p.get("T_in", 293.15)),
                                "h": float(p.get("h", 0.0)), "area_m2": float(p.get("area", 0.0))}
        else:
            out[region.name] = {"choice": "insulated"}
    return out


def card_value(session):
    per_body = state(session)
    own = [b for b, v in per_body.items() if v["choice"] == "own"]
    first = per_body[own[0]] if own else None
    return {"choice": "own" if own else "insulated", "bodies": own or list(per_body),
            "per_body": per_body,
            "surroundings": ({"value": first["surroundings_K"], "unit": "K"} if first else None),
            "h": ({"value": first["h"], "unit": "W/m2/K"} if first else None)}


def options():
    import g4catalog
    method = g4catalog.capability(CAPABILITY).method(METHOD)
    h_help = next((p.help for p in method.params if p.name == "h"), "")
    return [{"id": "insulated", "label": app("B5.heat_loss.insulated"),
             "help": app("B5.heat_loss.insulated.help")},
            {"id": "own", "label": app("B5.heat_loss.own"), "help": app("B5.heat_loss.own.help"),
             "fields": [{"id": "surroundings", "label": app("B5.heat_loss.surroundings"),
                         "units": list(units.TEMPERATURE), "default": {"value": 20, "unit": "C"}},
                        {"id": "h", "label": app("B5.heat_loss.h"), "units": list(H_UNITS),
                         "default": None, "hint": ctext(h_help, "g4catalog convection.correlation h (help)")}]}]


def apply(session, value):
    """Write the answer: for each named body (all filled ones by default),
    take its correlation domain away (insulated), or set one with the
    surroundings' temperature, the film coefficient and the body's outer
    area."""
    import g4catalog
    import g4study
    value = dict(value or {})
    choice = value.get("choice")
    if choice not in ("insulated", "own"):
        raise ServiceError("refused", app("B5.heat_loss.refusal.choice"))
    filled = [r.name for r in session.view().filled()]
    bodies = list(value.get("bodies") or filled)
    for body in bodies:
        if body not in filled:
            raise ServiceError("refused", app("B2.refusal.unknown_body", name=body))
    if choice == "own":
        surroundings = value.get("surroundings") or {}
        h = value.get("h") or {}
        try:
            t_in = units.to_kelvin(surroundings.get("value"), surroundings.get("unit", "K"))
            h_value = units.number(h.get("value") if isinstance(h, dict) else h)
        except units.UnitError as error:
            raise ServiceError("refused", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
        except (TypeError, ValueError):
            raise ServiceError("refused", app("B5.heat_loss.refusal.numbers"))
        if isinstance(h, dict) and h.get("unit") not in (None, "", *H_UNITS):
            raise ServiceError("refused", app("unit.unknown", unit=h.get("unit"), units=", ".join(H_UNITS)))
        if not (t_in > 0) or not (h_value > 0):
            raise ServiceError("refused", app("B5.heat_loss.refusal.numbers"))
    method = g4catalog.capability(CAPABILITY).method(METHOD)
    for body in bodies:
        for domain in _ours(session.study, body):
            session.study.domains.remove(domain)
        if choice == "insulated":
            continue
        region = session.spec.regions.get(body)
        with core.core_call():
            # one rule for a loss to the surroundings: the
            # part's outer area less the faces it shares with another part
            from . import effects
            area = float(effects.free_area(session, body)) if region is not None else 0.0
        params = {p.name: p.default for p in method.params}
        params.update({"T_in": t_in, "h": h_value, "area": area})
        session.study.domains.append(g4study.Domain(CAPABILITY, METHOD, [body], params,
                                                    why=WHY, pinned=True))
    session.changed()
