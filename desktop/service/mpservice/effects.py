"""
Card 2's effects: the person's statement of what acts on the system, and the
one lowering that writes it into the core's own fields.

An effect is `{id, kind, sub?, amounts, where, time, why?, core?}`:
amounts `{name: {value, unit}}` in the units the person typed; where
`{parts: [...]}` (empty: every part) or `{part, face}`; time `{shape, ...}`.

The effects are the statement while a session lives (`session.effects`), and
are kept in the interview state, so three heaters on one part stay three. The
core fields are written from them by `lower` after every edit, and read back
into effects by `raise_from_core` when a file holds no list of its own, or
when the core fields were changed by something else (the old cards, a file
edited outside): `sync` compares the core fields with the signature taken at
the last lowering.

What the lowering knows of the core (each checked by a run):
  - an Applied load gives each body it names the whole value
    (g4compile._applied_sources l.983-986), and a second load of one id on
    one body is dropped without a word (_connect_constant l.904-905): the
    constant heaters of a part are summed into one load;
  - two heat_load/profile domains on one body add up (they contribute,
    g4domain l.5860-5863); a constant load beside a profile domain on one body
    is not read at all ("nothing in this model reads heat_source"): a part
    with any shaped heater has every heater written as a profile domain;
  - a varied value reaches only the first domain of a capability and the
    first load of an id (g4studytypes.apply_assignment l.209-220): a varied
    effect is written first.
"""

import copy
import json
import math

from . import units
from .session import ServiceError
from .texts import app
from .texts import core as ctext
from .words import Num, Word, say, word

# -- the kinds -------------------------------------------------------------------

# Why a domain the lowering writes says it is there. The heat-loss carrier's
# is heatloss.WHY, so a loss written by B5.heat_loss reads back as a loss.
WHY_HEAT = "you said it is heated"
WHY_SOURCE = "you said it acts on it"
WHY_LOSS = "you said it loses heat to its surroundings"
WHY_FLUID = "you said a fluid cools it"
WHY_FACE = "you set something on one of its faces"
OUR_WHYS = (WHY_HEAT, WHY_SOURCE, WHY_LOSS, WHY_FLUID, WHY_FACE)

PROFILE_CAPS = {"heat_load": "heating", "dose_schedule": "dose", "flux_schedule": "neutron_flux",
                "electrical_load": "current", "flow_schedule": "fluid_cooling"}

# kind -> {load, profile, unit (catalogue), units, applies, faces, time, group}
KINDS = {
    "heating": {"load": "heat_load", "profile": "heat_load", "amount": "power", "unit": "W",
                "units": ["W", "kW"], "applies": "has_matter", "faces": False, "time": True, "group": "main"},
    "heat_loss": {"applies": "has_matter", "faces": True, "time": False, "group": "main"},
    "fluid_cooling": {"load": "mass_flow", "profile": "flow_schedule", "amount": "flow", "unit": "kg/s",
                      "units": ["kg/s"], "applies": "has_matter", "faces": True, "time": True, "group": "main"},
    "held": {"applies": "has_matter", "faces": True, "time": False, "group": "main"},
    "mechanical": {"applies": "solid", "faces": False, "time": False, "group": "main"},
    "pressure": {"load": "ambient_pressure", "amount": "pressure", "unit": "Pa",
                 "units": ["Pa", "kPa", "MPa", "bar", "atm"], "applies": "has_matter", "faces": False,
                 "time": False, "group": "other"},
    "dose": {"load": "dose_rate", "profile": "dose_schedule", "amount": "rate", "unit": "Gy/s",
             "units": ["Gy/s"], "applies": "has_matter", "faces": False, "time": True, "group": "other"},
    "neutron_flux": {"load": "neutron_flux", "profile": "flux_schedule", "amount": "flux", "unit": "n/cm2/s",
                     "units": ["n/cm2/s"], "applies": "has_matter", "faces": False, "time": True,
                     "group": "other"},
    "lattice_damage": {"load": "niel_rate", "amount": "rate", "unit": "Gy/s", "units": ["Gy/s"],
                       "applies": "solid", "faces": False, "time": False, "group": "other"},
    "current": {"load": "current", "profile": "electrical_load", "amount": "current", "unit": "A",
                "units": ["A"], "applies": "has_matter", "faces": False, "time": True, "group": "other"},
}
ORDER = ("heating", "heat_loss", "fluid_cooling", "held", "mechanical", "pressure", "dose",
         "neutron_flux", "lattice_damage", "current")
MECHANICAL = {"stress": ("applied_stress", "Pa", ["Pa", "kPa", "MPa", "GPa"]),
              "force": ("applied_force", "N", ["N"]),
              "strain_rate": ("strain_rate", "1/s", ["1/s"])}
LOAD_KIND = {"heat_load": ("heating", None), "ambient_pressure": ("pressure", None),
             "dose_rate": ("dose", None), "neutron_flux": ("neutron_flux", None),
             "niel_rate": ("lattice_damage", None), "current": ("current", None),
             "applied_stress": ("mechanical", "stress"), "applied_force": ("mechanical", "force"),
             "strain_rate": ("mechanical", "strain_rate")}
H_UNITS = ["W/m2/K"]
CP_DEFAULT = 4182.0          # convection.wall_film / correlation `cp` default (g4catalog l.1850, 2706)
CHANNEL = ("hydraulic_diameter", "flow_area", "fluid_conductivity", "viscosity")
TIME_SHAPES = ("constant", "pulse", "ramp", "step", "table", "repeat", "decay")
MORE_SHAPES = ("repeat", "decay")
CORE_SHAPE = {"constant": "constant", "pulse": "pulse", "ramp": "ramp", "step": "step",
              "table": "table", "repeat": "train", "decay": "exp"}
SHAPE_OF_CORE = {v: k for k, v in CORE_SHAPE.items()}


def amount_unit(effect):
    """The catalogue unit of an effect's main amount."""
    spec = KINDS.get(effect.get("kind"), {})
    if effect.get("kind") == "mechanical":
        return MECHANICAL.get(effect.get("sub") or "stress", MECHANICAL["stress"])[1]
    return spec.get("unit")


def load_of(effect):
    if effect.get("kind") == "mechanical":
        return MECHANICAL.get(effect.get("sub") or "stress", MECHANICAL["stress"])[0]
    return KINDS.get(effect.get("kind"), {}).get("load")


def main_amount_name(effect):
    if effect.get("kind") == "mechanical":
        return "load"
    if effect.get("kind") == "held":
        return "temperature"
    return KINDS.get(effect.get("kind"), {}).get("amount")


# -- values ------------------------------------------------------------------------

def _value(amount, catalogue_unit):
    """{value, unit} -> a number in the catalogue unit (K for temperatures)."""
    if amount is None:
        return None
    if catalogue_unit == "K":
        return units.to_kelvin(amount.get("value"), amount.get("unit", "K"))
    return units.to_catalogue(amount.get("value"), amount.get("unit"), catalogue_unit)


def main_value(effect):
    name = main_amount_name(effect)
    unit = "K" if effect.get("kind") == "held" else amount_unit(effect)
    return _value((effect.get("amounts") or {}).get(name), unit)


def _seconds(entry, default=0.0):
    if entry in (None, ""):
        return default
    if isinstance(entry, dict):
        return units.to_seconds(entry.get("value"), entry.get("unit", "s"))
    return units.number(entry)


def profile_params(effect):
    """The core's `<cap>.profile` settings for an effect's amount and time
    (g4catalog l.2387-2408; shapes g4nuc.ProfileSource.value l.62-109)."""
    time = effect.get("time") or {"shape": "constant"}
    shape = time.get("shape", "constant")
    unit = amount_unit(effect)
    value = main_value(effect) or 0.0
    outside = _value(time.get("outside"), unit) if time.get("outside") else 0.0
    params = {"shape": CORE_SHAPE[shape], "value": float(value), "baseline": float(outside or 0.0),
              "start": _seconds(time.get("start")), "width": 1.0, "period": 1.0, "tau": 1.0,
              "stop": _seconds(time.get("until")), "points": ""}
    if shape in ("pulse", "ramp", "repeat"):
        params["width"] = _seconds(time.get("lasts"), 1.0)
    if shape == "repeat":
        params["period"] = _seconds(time.get("every"), 1.0)
    if shape == "decay":
        params["tau"] = _seconds(time.get("tau"), 1.0)
    if shape == "table":
        t_unit = time.get("time_unit", "s")
        v_unit = time.get("value_unit") or (effect.get("amounts", {}).get(main_amount_name(effect)) or {}).get("unit")
        params["points"] = [[units.to_seconds(t, t_unit), units.to_catalogue(v, v_unit, unit)]
                            for t, v in time.get("points") or []]
    return params


def time_from_params(params, unit):
    """The inverse, for a profile domain read from a file."""
    shape = SHAPE_OF_CORE.get(str(params.get("shape", "pulse")), "pulse")
    out = {"shape": shape}

    def s(v):
        return {"value": float(v or 0.0), "unit": "s"}
    if shape in ("pulse", "ramp", "step", "repeat", "decay"):
        out["start"] = s(params.get("start"))
        out["outside"] = {"value": float(params.get("baseline") or 0.0), "unit": unit}
    if shape in ("pulse", "ramp", "repeat"):
        out["lasts"] = s(params.get("width", 1.0))
    if shape == "repeat":
        out["every"] = s(params.get("period", 1.0))
    if shape == "decay":
        out["tau"] = s(params.get("tau", 1.0))
    if shape == "table":
        out.update(points=[[float(a), float(b)] for a, b in params.get("points") or []],
                   time_unit="s", value_unit=unit)
    if float(params.get("stop") or 0.0) > 0:
        out["until"] = s(params.get("stop"))
    return out


def shaped(effect):
    return (effect.get("time") or {}).get("shape", "constant") != "constant"


# -- faces -------------------------------------------------------------------------

def _volume(session, part):
    import g4placement
    for volume in g4placement.volumes(session.spec.config):
        if volume.get("name") == part:
            return volume
    return None


def stack_axis(session, part):
    """The axis a box's through-the-thickness solve runs along: the one on
    which it touches the boxes beside it, as the core finds it
    (HeatStack1D._contact_axis / _box_face, g4domain l.3925-3970), or None
    (a lone box, or touched on two axes). Shells run radially: 'r'."""
    import g4placement
    import g4regions
    volume = _volume(session, part)
    if volume is None:
        return None
    if volume.get("shape") in ("tube", "sphere"):
        return "r"
    if volume.get("shape") != "box":
        return None
    placed = g4placement.volumes(session.spec.config)
    by_name = {v.get("name"): v for v in placed}
    axes = set()
    for other in placed:
        if other is volume or other.get("name") not in session.spec.regions:
            continue
        try:
            found = g4regions.touching_faces(volume, other, by_name)
        except SystemError:
            return None
        if found is not None:
            axes.add(found[0][0])
    return axes.pop() if len(axes) == 1 else None


def touching(session, part):
    """{face: other part} for each face of a box that touches another box."""
    import g4placement
    import g4regions
    volume = _volume(session, part)
    out = {}
    if volume is None or volume.get("shape") != "box":
        return out
    placed = g4placement.volumes(session.spec.config)
    by_name = {v.get("name"): v for v in placed}
    for other in placed:
        if other is volume:
            continue
        try:
            found = g4regions.touching_faces(volume, other, by_name)
        except SystemError:
            continue
        if found is not None:
            out[found[0]] = other.get("name")
    return out


def faces_of(session, part):
    volume = _volume(session, part)
    shape = volume.get("shape") if volume else None
    if shape == "box":
        return ["x-", "x+", "y-", "y+", "z-", "z+"]
    hollow = bool(volume and float((volume.get("params") or {}).get("rmin", 0.0) or 0.0) > 0)
    if shape == "tube":
        return ["outer"] + (["inner"] if hollow else []) + ["end-", "end+"]
    if shape == "sphere":
        return ["outer"] + (["inner"] if hollow else [])
    return []


def face_area(session, part, face):
    """m2 of one face of a primitive, from its own params."""
    import g4regions
    volume = _volume(session, part)
    if volume is None:
        return None
    p = volume.get("params") or {}
    s = g4regions._scale(volume)
    shape = volume.get("shape")
    if shape == "box":
        hx, hy, hz = p["half_x"] * s, p["half_y"] * s, p["half_z"] * s
        return {"x": 4 * hy * hz, "y": 4 * hx * hz, "z": 4 * hx * hy}[face[0]]
    rmax, rmin = p.get("rmax", 0.0) * s, p.get("rmin", 0.0) * s
    if shape == "tube":
        hz = p["half_z"] * s
        return {"outer": 2 * math.pi * rmax * 2 * hz, "inner": 2 * math.pi * rmin * 2 * hz,
                "end-": math.pi * (rmax ** 2 - rmin ** 2), "end+": math.pi * (rmax ** 2 - rmin ** 2)}.get(face)
    if shape == "sphere":
        return {"outer": 4 * math.pi * rmax ** 2, "inner": 4 * math.pi * rmin ** 2}.get(face)
    return None


def stack_end(session, part, face):
    """'front' / 'back' of the part's through-the-thickness solve for a face,
    or None where the face is not one of its two ends."""
    axis = stack_axis(session, part)
    if axis is None:
        return None
    if axis == "r":
        return {"inner": "front", "outer": "back"}.get(face)
    if face in (f"{axis}-", f"{axis}+"):
        return "front" if face.endswith("-") else "back"
    return None


def axis_word(axis):
    """An axis in the card's words ("radius" was an id on a Turkish card, Batch 2, 12)."""
    name = "radius" if axis == "r" else str(axis)
    return word(app(f"axis.{name}")) if f"axis.{name}" in _keys() else Word(name, id=name)


def face_choices(session, part, kind):
    """Each face of a part with whether this kind may be placed on it, and why
    not (a held or cooled face only where the core has an
    axis; heat loss by area on any free face)."""
    out = []
    axis = stack_axis(session, part)
    touches = touching(session, part)
    for face in faces_of(session, part):
        entry = {"id": face, "label": app(f"face.{face}"), "area_m2": face_area(session, part, face),
                 "available": True, "why_not": None}
        if face in touches:
            entry.update(available=False, why_not=app("effects.face.touches", other=touches[face]))
        elif kind in ("held", "fluid_cooling"):
            lone = [p for p in without_axis(session) if p != part]
            if axis is None:
                entry.update(available=False, why_not=app("effects.face.needs_mesh", part=part))
            elif stack_end(session, part, face) is None:
                entry.update(available=False, why_not=say("effects.face.not_on_axis", part=part,
                                                          axis=axis_word(axis)))
            elif lone:
                # through the thickness is a level for every part (lumped beside
                # it is not established): a part with no axis stops it
                entry.update(available=False, why_not=app("effects.face.others_no_axis",
                                                          parts=", ".join(lone), bodies=lone))
            elif any(e.get("kind") == "heat_loss" for e in session.effects or []):
                entry.update(available=False, why_not=app("effects.face.loss_not_on_profile"))
        out.append(entry)
    return out


# -- lowering ----------------------------------------------------------------------
#
# The rules the lowering keeps:
#   1. whenever anything thermal is asked or acts, every filled part carries a
#      temperature: `heat.lumped` over every part (what shipped 01-20 state),
#      never a silent stack_1d (a lone box on it is an equivalent slab with no
#      axis). A part with no heat method conducts nothing (seen in a
#      run, 1 Dec: Story B's cells stayed isolated). Through the thickness is
#      a level for the whole study, only where every part has an axis: lumped
#      beside stack_1d is not established by the core's own studies.
#   2. heat loss as gray_ambient in convection mode on lumped parts only
#      (shipped 06, 20), over the faces it acts on.
#   3. one heat_load/profile domain per part: several time-shaped heaters on a
#      part, or a constant beside a shaped one, are combined into one table
#      ; a constant-only part takes the sum as one load (a second
#      load on one body is dropped).

WHY_LEVEL = "you set how heat is solved here"
HEAT_QUANTITIES = ("temperature", "temperature_max", "temperature_back", "heat_flux", "face_power",
                   "energy_balance", "energy_stored", "energy_lost")
THERMAL_KINDS = ("heating", "heat_loss", "fluid_cooling", "held")
EDGE = 1e-6          # s: a jump in a combined table is drawn over this (the core sorts a table's rows
                     # by time then value, g4nuc l.143, so two rows at one time fall the wrong way)
COMBINABLE = ("constant", "pulse", "step", "ramp", "table")


def _resolver_made(domain):
    why = str(domain.why or "")
    return why.endswith(" needs it") or why.startswith("goal ")


def owned(domain):
    """Whether a domain is one the lowering writes (an effect's carrier, or
    the heat level it set)."""
    from . import heatloss
    if domain.why in OUR_WHYS or domain.why == WHY_LEVEL:
        return True
    if domain.capability in PROFILE_CAPS and domain.method == "profile" and not _resolver_made(domain):
        return True
    if (domain.capability, domain.method) == (heatloss.CAPABILITY, heatloss.METHOD) and domain.why == heatloss.WHY:
        return True
    if (domain.capability, domain.method) == ("radiative_exchange", "gray_ambient") \
            and str((domain.params or {}).get("mode", "radiation")) == "convection" and not _resolver_made(domain):
        return True
    return False


def loss_carrier(part, surroundings_K, h, area):
    """The one place the heat-loss carrier is chosen:
    radiative_exchange/gray_ambient in its convection mode, q = h*A*(T - T_amb)
    off the part's one temperature (g4domain l.3158-3163, g4blocks l.1114-1124).
    Shipped on lumped bodies (06, 20); `area` is a stated number."""
    import g4study
    return g4study.Domain("radiative_exchange", "gray_ambient", [part],
                          {"mode": "convection", "ambient_temperature": float(surroundings_K),
                           "h": float(h), "area": float(area)}, why=WHY_LOSS, pinned=True)


def signature(session):
    """What the lowering owns in the core, as one string."""
    study, spec = session.study, session.spec
    held = sorted((r.name, round(float(r.temperature), 9)) for r in spec.region_list() if r.fixed_temperature)
    doms = [d.to_dict() for d in study.domains if owned(d)]
    uses = [u.to_dict() for u in study.engine_uses if u.why == WHY_MESH]
    return json.dumps({"loads": [a.to_dict() for a in study.loads], "domains": doms, "held": held,
                       "uses": uses}, sort_keys=True, default=str)


def sync(session):
    """The effects as the session holds them, raised again from the core
    when something else changed what they own."""
    if getattr(session, "effects", None) is None or getattr(session, "effects_signature", None) != signature(session):
        session.effects = raise_from_core(session)
        session.effects_signature = signature(session)
        kept = [e for e in session.effects if e.get("kind") == "as_stated"]
        if kept and hasattr(session, "thought_said"):
            # a file whose effects map incompletely says what was carried as it stood
            session.thought_said = [app("thought.said.as_stated", count=len(kept))]
    return session.effects


def _filled(session):
    return [r.name for r in session.view().filled()]


def _parts(session, effect):
    where = effect.get("where") or {}
    if "part" in where:
        return [where["part"]]
    if where.get("choose"):
        return []
    parts = list(where.get("parts") or [])
    return parts or _filled(session)


def _face(effect):
    where = effect.get("where") or {}
    return where.get("face") if "part" in where else None


def thermal(session):
    """Whether anything thermal acts or is asked."""
    if any(e.get("kind") in THERMAL_KINDS for e in session.effects or [] if not e.get("assumed")):
        return True
    if session.contact_resistance or getattr(session, "mesh_parts", None):
        return True
    import g4catalog
    for goal in session.study.goals:
        if goal.quantity in HEAT_QUANTITIES:
            return True
        if any(cap.id == "heat" for cap, _m in g4catalog.providers_of(goal.quantity or "")):
            return True
    return False


def needs_profile(session, effects=None):
    """Whether something stated needs the parts solved through the thickness:
    a held or cooled face, a contact resistance."""
    effects = session.effects if effects is None else effects
    if any(_face(e) and e.get("kind") in ("held", "fluid_cooling") for e in effects or []):
        return True
    return bool(session.contact_resistance)


def tube_ends_met(session):
    """[(tube, other, where)]: each part solved here (filled, not on a 3-D
    mesh) that is a tube a found contact meets where its radial profile has no
    cell, with the body that meets it and the core's words for where
    (g4catalog RegionView.ends_met, the one answer heat.stack_1d's compile and
    the catalog's offer read; g4regions.how_met)."""
    import g4regions
    if session.spec is None:
        return []
    solved = set(_filled(session)) - set(mesh_parts(session))
    volumes = {r.volume.get("name"): r.volume for r in session.spec.active_regions() if r.volume}
    out = []
    for region in session.view().regions:
        if region.name not in solved:
            continue
        for other in region.ends_met:
            if region.name in volumes and other in volumes:
                out.append((region.name, other, g4regions.how_met(volumes[region.name], volumes[other], volumes)))
    return out


def profile_across_ends(session):
    """The tubes a face condition or a contact resistance would put through
    the thickness (every part, `profile_level`) where a body meets them across
    an end: the compile refuses that, and heat.lumped does not carry the
    condition (a stated resistance is
    heat.stack_1d's gap_conductance alone). Empty without such a condition."""
    if not needs_profile(session):
        return []
    return tube_ends_met(session)


def refuse_new_profile_across_ends(session, before):
    """Refuse an edit that leaves a tube met across its end under a face
    condition or a contact resistance where it was not before: a condition
    being set, or a part placed against such a tube. The words name
    the tube, the body meeting it, where (the core's), and the one way the core
    offers."""
    new = [entry for entry in profile_across_ends(session) if entry not in before]
    if not new:
        return
    tube, other, where = new[0]
    text = say("effects.profile.tube_end", tube=tube, other=other, where=where)
    text["core"] = ctext(where, "g4regions.how_met")
    raise ServiceError("refused", text)


def one_value(session, quantity, parts):
    """Whether a quantity is one number per part in all the parts named: the
    temperature where heat is lumped there. A reduction over a part then
    has nothing to reduce, and the core asks for a field instead (seen: a
    blocking field question for 'max' on a lumped part, 1 Dec)."""
    if quantity != "temperature":
        return False
    parts = parts or _filled(session)
    for part in parts:
        if part in mesh_parts(session):
            return False
        heat = [d for d in session.study.domains if d.capability == "heat" and (not d.where or part in d.where)]
        if not heat or any(d.method != "lumped" for d in heat):
            return False
    return True


def without_axis(session):
    return [p for p in _filled(session) if stack_axis(session, p) is None]


def stated_heat(session):
    """Heat domains a person or a file stated (not ours, not the resolver's)."""
    return [d for d in session.study.domains if d.capability == "heat" and not owned(d) and not _resolver_made(d)]


def lower(session, varied=None):
    """Write every effect into the core's fields: loads, the effects' own
    domains, held parts, face and contact settings, and the heat level.
    `varied`: effect ids whose entry must come first (a vary path reaches
    only the first domain of a capability, apply_assignment l.209-214)."""
    import g4study
    study, spec = session.study, session.spec
    if varied is None:
        varied = [str(v).split("/", 1)[0] for v in getattr(session, "vary_effects", None) or [] if v]
    effects = [e for e in session.effects if missing(e) is None]
    first = [e for e in effects if e["id"] in varied]
    effects = first + [e for e in effects if e["id"] not in varied]
    # 1. take away what the effects own
    study.domains = [d for d in study.domains if not owned(d)]
    # a part held as a whole carries the held temperature in its own field;
    # its start temperature is kept aside and given back when it is no longer
    # held so (a held FACE never touches the start)
    kept = getattr(session, "start_temperatures", None)
    if kept is None:
        kept = session.start_temperatures = {}
    for region in spec.region_list():
        if region.fixed_temperature and region.name in kept:
            region.temperature = float(kept[region.name])
        region.fixed_temperature = False
    kept.clear()
    loads, domains = [], []
    # 2. sources with a profile capability: per part, a load (all constant) or one profile
    for kind in ("heating", "dose", "neutron_flux", "current"):
        domains_k, loads_k = _sources(session, [e for e in effects if e["kind"] == kind], kind, varied)
        domains += domains_k
        loads += loads_k
    heat_settings = {}
    for e in effects:
        kind = e["kind"]
        parts = _parts(session, e)
        if kind == "as_stated":
            core = e.get("core") or {}
            if "load" in core:
                loads.append(g4study.Applied.from_dict(core["load"]))
            if "domain" in core:
                domains.append(g4study.Domain.from_dict(core["domain"]))
        elif kind in ("pressure", "mechanical", "lattice_damage"):
            where = list((e.get("where") or {}).get("parts") or [])
            loads.append(g4study.Applied(load=load_of(e), where=where, value=main_value(e)))
        elif kind == "heat_loss":
            a = e.get("amounts") or {}
            t_k = _value(a.get("surroundings"), "K")
            h = units.number((a.get("h") or {}).get("value"))
            face = _face(e)
            for p in parts:
                area = face_area(session, p, face) if face else free_area(session, p)
                domains.append(loss_carrier(p, t_k, h, area))
        elif kind == "fluid_cooling":
            a = e.get("amounts") or {}
            t_in = _value(a.get("inlet"), "K")
            cp = units.number((a.get("cp") or {}).get("value", CP_DEFAULT))
            face = _face(e)
            for p in parts:
                if face:
                    params = {"T_in": t_in, "cp": cp}
                    if a.get("h"):
                        params["h"] = units.number(a["h"]["value"])
                    for name in CHANNEL:
                        if a.get(name):
                            params[name] = units.number(a[name]["value"])
                    domains.append(g4study.Domain("convection", "wall_film", [p], params, why=WHY_FLUID, pinned=True))
                    heat_settings.setdefault(p, {})["cooled_face"] = stack_end(session, p, face)
                else:
                    domains.append(g4study.Domain("convection", "correlation", [p],
                                                  {"T_in": t_in, "h": units.number(a["h"]["value"]),
                                                   "area": fluid_area(session, p), "cp": cp},
                                                  why=WHY_FLUID, pinned=True))
                if shaped(e):
                    domains.append(g4study.Domain("flow_schedule", "profile", [p], profile_params(e),
                                                  why=WHY_FLUID, pinned=True))
                else:
                    loads.append(g4study.Applied(load="mass_flow", where=[p], value=main_value(e)))
        elif kind == "held":
            t_k = main_value(e)
            face = _face(e)
            for p in parts:
                if face:
                    end = stack_end(session, p, face)
                    heat_settings.setdefault(p, {})["left_temperature" if end == "front" else "right_temperature"] = t_k
                else:
                    kept[p] = float(spec.regions[p].temperature)
                    spec.regions[p].fixed_temperature = True
                    spec.regions[p].temperature = t_k
    if getattr(session, "contact_resistance", None):
        plan = contact_plan(session)
        if plan["conflict"] is None:
            for side, resistance in sorted(plan["carry"].items()):
                heat_settings.setdefault(side, {})["gap_conductance"] = 1.0 / float(resistance)
    # 3. the heat level (rule 1), and the parts on a 3-D mesh
    domains += _heat_level(session, heat_settings)
    study.engine_uses = [u for u in study.engine_uses if u.why != WHY_MESH]
    if thermal(session) and not stated_heat(session):
        for part in mesh_parts(session):
            study.engine_uses.append(mesh_use(session, part))
    study.domains = domains + study.domains if varied else study.domains + domains
    study.loads = loads
    session.effects_signature = signature(session)
    session.effects_stated = True
    session.changed()


def mesh_parts(session):
    return [p for p in getattr(session, "mesh_parts", None) or [] if p in _filled(session)]


def profile_level(session, heat_settings=None):
    """Whether every part is solved through the thickness: something needs it
    (a face, a contact resistance), or the person chose it."""
    return bool(heat_settings) or needs_profile(session) or getattr(session, "heat_level", None) == "stack_1d"


def _heat_level(session, heat_settings):
    """Every filled part carries a temperature when anything thermal acts or
    is asked: one `heat.lumped` over all; through the thickness for every
    part when something needs it or the person chose it (and every part has
    an axis); a part the person put on a 3-D mesh is that mesh's alone. A heat
    model a person or a file stated is left as it is."""
    import g4study
    study = session.study
    if not thermal(session) or stated_heat(session):
        return []
    # the resolver's own pick goes: one solver per temperature
    study.domains = [d for d in study.domains if not (d.capability == "heat" and _resolver_made(d))]
    meshed = mesh_parts(session)
    rest = [p for p in _filled(session) if p not in meshed]
    if not rest:
        return []
    if not profile_level(session, heat_settings):
        return [g4study.Domain("heat", "lumped", [] if not meshed else rest, {}, why=WHY_LEVEL, pinned=True)]
    plain = [p for p in rest if p not in heat_settings]
    out = []
    if plain:
        out.append(g4study.Domain("heat", "stack_1d", plain, {}, why=WHY_LEVEL, pinned=True))
    for part, settings in heat_settings.items():
        out.append(g4study.Domain("heat", "stack_1d", [part], dict(settings), why=WHY_LEVEL, pinned=True))
    return out


WHY_MESH = "you chose to solve its heat on a 3-D mesh"


def mesh_use(session, part):
    """The meshfem use for one part, written by the program (params
    alone are a connection, g4native l.405-430): transient, one body, g4fem
    (its energy outputs need it), the part's own conductivity and specific
    heat copied in as numbers, a mesh size of a tenth of its smallest
    dimension. Inline, not a connection file: see the notes."""
    import g4study
    from . import geometry
    k = cp = None
    for p in geometry.properties(session, part, ["conductivity", "specific_heat"]):
        if p["name"] == "conductivity":
            k = p["value"]
        if p["name"] == "specific_heat":
            cp = p["value"]
    body = next(b for b in geometry.scene(session)["bodies"] if b["name"] == part)
    sizes = [v for v in (body.get("size_m") or {}).values() if v]
    mesh = min(sizes) / 10.0 if sizes else 0.01
    params = {"backend": "g4fem", "transient": True, "carry_state": True, "mesh_size": round(mesh, 12),
              "conductivity": k, "specific_heat": cp, "where": [part]}
    return g4study.EngineUse(engine="meshfem", usage="per_step",
                             produces=["temperature", "energy_stored", "energy_lost"],
                             params=params, why=WHY_MESH, pinned=True)


def free_area(session, part):
    """The part's outer area less the faces it shares with another box: the
    faces a loss to the surroundings acts on (the area is a stated number
    and must not include a face something else carries)."""
    import g4regions
    area = float(g4regions.outer_area(session.spec.regions[part].volume))
    for face in touching(session, part):
        area -= float(face_area(session, part, face) or 0.0)
    return max(area, 0.0)


def fluid_area(session, part):
    """The faces a whole-part fluid cooling takes: the free area less the
    faces a heat loss on that part was put on (one face, one carrier: never
    counted twice)."""
    area = free_area(session, part)
    for e in session.effects or []:
        if e.get("kind") == "heat_loss" and _face(e) and (e.get("where") or {}).get("part") == part:
            area -= float(face_area(session, part, _face(e)) or 0.0)
    return max(area, 0.0)


def _source_of(effect):
    import g4nuc
    return g4nuc.ProfileSource(where=["-"], params=profile_params(effect))


def _sources(session, effects, kind, varied):
    """Per part: the sum as one load where every source on it is constant;
    one profile domain where one is shaped (its own settings when it is the
    only one there, else every source on the part combined into one table).
    Parts with the same answer share one entry."""
    import g4study
    load, cap = KINDS[kind]["load"], KINDS[kind]["profile"]
    why = WHY_HEAT if kind == "heating" else WHY_SOURCE
    on = {}
    for e in effects:
        for p in _parts(session, e):
            on.setdefault(p, []).append(e)
    loads, profiles = {}, {}
    for part, mine in on.items():
        if all(not shaped(e) for e in mine) and not any(e["id"] in varied for e in mine):
            loads.setdefault(sum(float(main_value(e) or 0.0) for e in mine), []).append(part)
            continue
        if len(mine) == 1:
            params = profile_params(mine[0])
        else:
            params = combined_table(mine)
        profiles.setdefault(json.dumps(params, sort_keys=True), (params, []))[1].append(part)
    domains = [g4study.Domain(cap, "profile", parts, params, why=why, pinned=True)
               for params, parts in profiles.values()]
    return domains, [g4study.Applied(load=load, where=parts, value=value) for value, parts in loads.items()]


def combined_table(effects):
    """Several sources on one part as one `table` profile: the sum, exact
    between edges for constant, pulse, step, ramp and table shapes (each is
    piecewise linear); a jump drawn over EDGE seconds."""
    sources = [_source_of(e) for e in effects]
    edges = {0.0}
    horizon = 1e30
    for s in sources:
        t = 0.0
        for _ in range(100000):
            nxt = s.next_discontinuity(None, t, horizon)
            if nxt is None or nxt <= t:
                break
            edges.add(float(nxt))
            t = nxt
    points = []
    for t in sorted(edges):
        before = sum(s.value(max(t - EDGE, 0.0)) if t > 0 else s.value(0.0) for s in sources)
        at = sum(s.value(t) for s in sources)
        if t > 0 and abs(before - at) > 1e-12 * max(abs(before), abs(at), 1.0):
            points.append([t, before])
            points.append([t + EDGE, at])
        else:
            points.append([t, at])
    return {"shape": "table", "value": 0.0, "baseline": 0.0, "start": 0.0, "width": 1.0, "period": 1.0,
            "tau": 1.0, "stop": 0.0, "points": points}


FACE_KEYS = ("cooled_face", "left_temperature", "right_temperature", "gap_conductance")


def contact_plan(session, stated=None):
    """Which part carries each stated contact resistance, and the resistance
    that then acts on EVERY contact.

    The core (HeatStack1D._gap_resistance, g4domain l.3699-3736): a part's
    `gap_conductance` is one number for the part, so it acts on every
    contact that part has; one interface takes its conductance from
    whichever side states one; two sides stating different values on one
    interface are refused by the core. So one value on one side of an
    interface also sets every other contact of that side.

    A stated contact is carried by a side that does not already carry a
    different value and whose other stated contacts agree with it; of
    those, the side already carrying the same value, else the side with
    fewer contacts (fewer others change), else the first by name: the same
    statement always gives the same carriers, whatever the order of edits.
    Returns {"carry": {part: R}, "owner": {key: part}, "acting": {key:
    {"value": R, "by": part, "stated": bool}}, "conflict": key or None}."""
    stated = dict(session.contact_resistance if stated is None else stated)
    keys = {}
    for a, b, _area, _d in _interfaces(session):
        keys["|".join(sorted((a, b)))] = (a, b)
    count = {}
    for a, b in keys.values():
        count[a] = count.get(a, 0) + 1
        count[b] = count.get(b, 0) + 1
    carry, owner = {}, {}

    def same(x, y):
        return abs(float(x) - float(y)) <= 1e-12 * max(abs(float(x)), abs(float(y)), 1e-30)
    for key in sorted(k for k in stated if stated[k]):
        r = float(stated[key])
        sides = keys.get(key) or tuple(key.split("|", 1))
        ok = []
        for side in sides:
            if side in carry:
                if same(carry[side], r):
                    ok.append(side)
                continue
            others = [k for k, pair in keys.items() if side in pair and k != key]
            if any(k in stated and stated[k] and not same(stated[k], r) for k in others):
                continue
            ok.append(side)
        if not ok:
            return {"carry": carry, "owner": owner, "acting": {}, "conflict": key}
        side = min(ok, key=lambda s: (0 if s in carry else 1, count.get(s, 0), s))
        carry[side] = r
        owner[key] = side
    acting = {}
    for key, (a, b) in keys.items():
        by = [p for p in (a, b) if p in carry]
        values = {round(carry[p], 15) for p in by}
        if len(values) > 1:
            return {"carry": carry, "owner": owner, "acting": acting, "conflict": key}
        if by:
            part = owner.get(key) or by[0]
            acting[key] = {"value": carry[part], "by": part, "stated": key in stated and bool(stated[key])}
    return {"carry": carry, "owner": owner, "acting": acting, "conflict": None}


def contact_side(session, key, resistance):
    """Which of a contact's two parts states its resistance: one whose other
    contacts have the same resistance, or none stated (one value per part
    covers all its contacts, g4domain l.3699-3736)."""
    a, b = key.split("|", 1)
    stated = getattr(session, "contact_resistance", None) or {}
    for side in (a, b):
        others = [r for k, r in stated.items() if side in k.split("|", 1) and k != key]
        if all(abs(float(r) - float(resistance)) < 1e-15 for r in others):
            return side
    return None


# -- raising -----------------------------------------------------------------------

def raise_from_core(session):
    """Effects read back from the core's fields: every load, every domain
    an effect owns, every held part. Something with no effect kind is kept as
    it stands (`as_stated`) and written back unchanged."""
    from . import heatloss
    study, spec = session.study, session.spec
    out = []
    n = [0]

    def add(**effect):
        n[0] += 1
        effect.setdefault("id", f"e{n[0]}")
        out.append(effect)
    for applied in study.loads:
        kind, sub = LOAD_KIND.get(applied.load, (None, None))
        if kind is None:
            add(kind="as_stated", core={"load": applied.to_dict()}, amounts={}, where={"parts": list(applied.where)},
                time={"shape": "constant"})
            continue
        effect = {"kind": kind, "where": {"parts": list(applied.where)}, "time": {"shape": "constant"}}
        if sub:
            effect["sub"] = sub
        unit = amount_unit(effect)
        effect["amounts"] = {main_amount_name(effect): {"value": float(applied.amount()), "unit": unit}}
        if kind == "pressure" and not applied.where and abs(float(applied.amount()) - 101325.0) < 1e-6:
            effect["assumed"] = True       # the catalogue's common default, said as an assumption
        add(**effect)
    fluid_bodies = {}
    for domain in study.domains:
        if not owned(domain):
            continue
        if domain.capability in PROFILE_CAPS and domain.method == "profile":
            kind = PROFILE_CAPS[domain.capability]
            if kind == "fluid_cooling":
                continue
            effect = {"kind": kind, "where": {"parts": list(domain.where)}, "why": domain.why}
            unit = amount_unit(effect)
            effect["amounts"] = {main_amount_name(effect): {"value": float(domain.params.get("value", 0.0) or 0.0),
                                                            "unit": unit}}
            effect["time"] = time_from_params(domain.params, unit)
            add(**effect)
        elif domain.capability == "radiative_exchange" or (
                (domain.capability, domain.method) == (heatloss.CAPABILITY, heatloss.METHOD)
                and domain.why == heatloss.WHY):
            p = domain.params or {}
            t_k = float(p.get("ambient_temperature", p.get("T_in", 293.15)))
            h = float(p.get("h", 0.0))
            part = domain.where[0] if domain.where else None
            face = None
            if part is not None:
                import g4regions
                area = float(p.get("area", 0.0) or 0.0)
                whole = float(g4regions.outer_area(spec.regions[part].volume)) if part in spec.regions else area
                if area and abs(area - whole) > 1e-9 * max(whole, 1.0):
                    face = next((f for f in faces_of(session, part)
                                 if abs((face_area(session, part, f) or -1) - area) < 1e-9 * max(area, 1.0)), None)
            same = next((e for e in out if e["kind"] == "heat_loss" and face is None and "parts" in e["where"]
                         and e["_k"] == (t_k, h)), None)
            if same is not None and part:
                same["where"]["parts"].append(part)
                continue
            where = {"part": part, "face": face} if face else {"parts": list(domain.where)}
            add(kind="heat_loss", where=where, time={"shape": "constant"}, _k=(t_k, h),
                amounts={"surroundings": {"value": round(t_k - 273.15, 9), "unit": "C"},
                         "h": {"value": h, "unit": "W/m2/K"}})
        elif domain.capability == "convection" and domain.why == WHY_FLUID:
            fluid_bodies.setdefault(domain.where[0], {})["domain"] = domain
    for e in out:
        e.pop("_k", None)
    # a fluid cooling: its convection domain, its flow, its face (all ours)
    for part, held in fluid_bodies.items():
        d = held["domain"]
        p = d.params
        amounts = {"inlet": {"value": round(float(p.get("T_in", 293.15)) - 273.15, 9), "unit": "C"},
                   "cp": {"value": float(p.get("cp", CP_DEFAULT)), "unit": "J/kg/K"}}
        if float(p.get("h", 0.0) or 0.0) > 0:
            amounts["h"] = {"value": float(p["h"]), "unit": "W/m2/K"}
        for name in CHANNEL:
            if float(p.get(name, 0.0) or 0.0) > 0:
                amounts[name] = {"value": float(p[name]), "unit": ""}
        flow = next((x for x in out if x["kind"] == "as_stated" and (x.get("core") or {}).get("load", {}).get("load") == "mass_flow"
                     and (x["core"]["load"].get("where") or []) == [part]), None)
        time = {"shape": "constant"}
        if flow is not None:
            out.remove(flow)
            amounts["flow"] = {"value": float(flow["core"]["load"]["value"]), "unit": "kg/s"}
        else:
            prof = next((x for x in study.domains if x.capability == "flow_schedule" and x.why == WHY_FLUID
                         and x.where == [part]), None)
            if prof is not None:
                amounts["flow"] = {"value": float(prof.params.get("value", 0.0)), "unit": "kg/s"}
                time = time_from_params(prof.params, "kg/s")
        where = {"parts": [part]}
        if d.method == "wall_film":
            heat = next((x for x in study.domains if x.capability == "heat" and x.why == WHY_LEVEL and part in x.where), None)
            end = str((heat.params if heat else {}).get("cooled_face", "none"))
            face = next((f for f in faces_of(session, part) if stack_end(session, part, f) == end), None)
            where = {"part": part, "face": face}
        n[0] += 1
        out.append({"id": f"e{n[0]}", "kind": "fluid_cooling", "amounts": amounts, "where": where, "time": time})
    # held faces from our own per-part stacks; held parts
    for domain in study.domains:
        if domain.capability == "heat" and domain.why == WHY_LEVEL:
            for key, end in (("left_temperature", "front"), ("right_temperature", "back")):
                t = float(domain.params.get(key, 0.0) or 0.0)
                if t > 0:
                    part = domain.where[0]
                    face = next((f for f in faces_of(session, part) if stack_end(session, part, f) == end), None)
                    n[0] += 1
                    out.append({"id": f"e{n[0]}", "kind": "held", "where": {"part": part, "face": face},
                                "time": {"shape": "constant"},
                                "amounts": {"temperature": {"value": round(t - 273.15, 9), "unit": "C"}}})
    by_t = {}
    for region in spec.region_list():
        if region.fixed_temperature:
            by_t.setdefault(round(float(region.temperature), 9), []).append(region.name)
    for t, parts in by_t.items():
        # a part a solver works out the temperature of is not held by the
        # person: the file holds it for that solver's sake. It is kept as the
        # file states it and said read-only, never an editable effect
        solved = {p: temperature_solver(session, p) for p in parts}
        for group in ([p for p in parts if solved[p] is None], [p for p in parts if solved[p] is not None]):
            if not group:
                continue
            n[0] += 1
            effect = {"id": f"e{n[0]}", "kind": "held", "where": {"parts": group}, "time": {"shape": "constant"},
                      "amounts": {"temperature": {"value": round(t - 273.15, 9), "unit": "C"}}}
            if solved[group[0]] is not None:
                effect["read_only"] = say("effects.held.for_solver", parts=group, t=Num(round(t - 273.15, 9), "C"),
                                          solver=solver_word(solved[group[0]]))
            out.append(effect)
    # contact resistances from our per-part stacks
    stated = {}
    for domain in study.domains:
        if domain.capability == "heat" and domain.why == WHY_LEVEL and float(domain.params.get("gap_conductance", 0.0) or 0.0) > 0:
            part = domain.where[0]
            for a, b, _area, _d in _interfaces(session):
                if part in (a, b):
                    stated["|".join(sorted((a, b)))] = 1.0 / float(domain.params["gap_conductance"])
    session.contact_resistance = stated
    return out


def temperature_solver(session, part):
    """An engine use that works out the temperature of `part` (a program the
    file connects, meshfem in 28_coupled_pin), or None. A part such a
    program solves is not one the person holds at a temperature."""
    bodies = session.body_names()
    for use in session.study.engine_uses:
        if use.why == WHY_MESH:
            continue
        if "temperature" in (use.produces or []) and part in use.regions(bodies):
            return use
    return None


def solver_word(thing):
    """A solver as a Word: an engine use by its program's proper name, a
    domain by its capability and method."""
    from . import modelcard
    if hasattr(thing, "engine"):
        name = modelcard.engine_name(thing.engine)
        return Word(name["text"], key=name.get("key"), id=thing.id)
    return Word(f"{thing.capability}.{thing.method}", id=f"{thing.capability}.{thing.method}")


def _interfaces(session):
    try:
        return list(session.spec.interfaces())
    except Exception:
        return []


def next_id(session):
    used = {e["id"] for e in session.effects}
    n = 1
    while f"e{n}" in used:
        n += 1
    return f"e{n}"


# -- checks before writing -----------------------------------------------------------

def check(session, effect):
    """Refuse an effect the core would lose or refuse, in words."""
    kind = effect.get("kind")
    if kind not in KINDS:
        raise ServiceError("refused", app("effects.refusal.kind", kind=str(kind)))
    known = session.body_names()
    where = effect.get("where") or {}
    parts = [where["part"]] if "part" in where else list(where.get("parts") or [])
    for part in parts:
        if part not in known:
            raise ServiceError("refused", app("B2.refusal.unknown_body", name=part))
    face = where.get("face") if "part" in where else None
    if face is not None:
        if not KINDS[kind]["faces"]:
            raise ServiceError("refused", app("effects.refusal.no_faces", kind=label(kind)["text"]))
        choice = next((f for f in face_choices(session, where["part"], kind) if f["id"] == face), None)
        if choice is None:
            raise ServiceError("refused", app("effects.refusal.face", face=face, part=where["part"]))
        if not choice["available"]:
            raise ServiceError("refused", choice["why_not"])
    if kind == "heat_loss":
        others = [e for e in session.effects or [] if e.get("id") != effect.get("id")]
        meshed = sorted(set(parts or _filled(session)) & set(mesh_parts(session)))
        if meshed:
            raise ServiceError("refused", app("effects.loss.not_on_mesh", parts=", ".join(meshed), bodies=meshed))
        if needs_profile(session, others) or getattr(session, "heat_level", None) == "stack_1d":
            # gray_ambient on a part solved through the thickness is not
            # established (it would be driven by the first node)
            raise ServiceError("refused", app("effects.loss.not_on_profile"))
    if kind in ("heat_loss", "fluid_cooling") and face is None:
        # a heat loss and a fluid over the whole of one part would both take
        # its free faces: the heat would leave twice
        other_kind = "fluid_cooling" if kind == "heat_loss" else "heat_loss"
        mine = set(parts or _filled(session))
        for other in session.effects or []:
            if other.get("id") == effect.get("id") or other.get("kind") != other_kind or _face(other):
                continue
            if (other.get("where") or {}).get("choose"):
                continue
            both = sorted(mine & set(_parts(session, other)))
            if both:
                raise ServiceError("refused", say("effects.refusal.loss_and_fluid", parts=both,
                                                  area=Num(sum(free_area(session, p) for p in both) * 1e4, "cm2")))
    if kind in ("heating", "dose", "neutron_flux", "current"):
        mine = set(parts or session.body_names())
        shape = (effect.get("time") or {}).get("shape", "constant")
        for other in session.effects or []:
            if other.get("id") == effect.get("id") or other.get("kind") != kind:
                continue
            ow = other.get("where") or {}
            theirs = set([ow["part"]] if "part" in ow else (ow.get("parts") or session.body_names()))
            other_shape = (other.get("time") or {}).get("shape", "constant")
            if mine & theirs and (shape not in COMBINABLE or other_shape not in COMBINABLE):
                both = sorted(mine & theirs)
                raise ServiceError("refused", app("effects.refusal.not_combinable", kind=label(kind)["text"],
                                                  parts=", ".join(both), bodies=both))
    if shaped(effect) and not KINDS[kind]["time"]:
        raise ServiceError("refused", app("time.not_for_kind", kind=label(kind)["text"]))
    time = effect.get("time") or {}
    if time.get("shape", "constant") not in TIME_SHAPES:
        raise ServiceError("refused", app("effects.refusal.shape", shape=str(time.get("shape"))))
    if time.get("shape") == "table":
        seen = set()
        for row in time.get("points") or []:
            if row[0] in seen:
                raise ServiceError("refused", app("time.table.same_time", time=f"{row[0]:g}"))
            seen.add(row[0])
    # one of a kind per part where the core keeps only one
    if kind in ("pressure", "mechanical", "lattice_damage", "heat_loss", "fluid_cooling", "held"):
        mine = set(parts or session.body_names())
        for other in session.effects:
            if other["id"] == effect.get("id") or other.get("kind") != kind:
                continue
            if kind == "mechanical" and other.get("sub") != effect.get("sub"):
                continue
            ow = other.get("where") or {}
            theirs = set([ow["part"]] if "part" in ow else (ow.get("parts") or session.body_names()))
            both = sorted(mine & theirs)
            if both:
                raise ServiceError("refused", app("effects.refusal.one_per_part", kind=label(kind)["text"],
                                                  parts=", ".join(both), bodies=both))
    # values: a number where one is given, the flow above zero
    for name, amount in (effect.get("amounts") or {}).items():
        if amount is None:
            continue
        try:
            units.number(amount.get("value"))
        except (TypeError, ValueError):
            raise ServiceError("refused", app("C1.refusal.not_a_number", text=amount.get("value")))
    if kind == "fluid_cooling":
        flow = (effect.get("amounts") or {}).get("flow")
        if flow is not None and not units.number(flow.get("value")) > 0:
            raise ServiceError("refused", ctext("a stopped pump is not a coolant held at its inlet",
                                                "g4catalog.Load.above_why (mass_flow)"))


def missing(effect):
    """What an effect still needs before it can be written: a Text, or None."""
    kind = effect.get("kind")
    a = effect.get("amounts") or {}
    where = effect.get("where") or {}
    if kind == "as_stated":
        return None
    if where.get("choose"):
        return app("effects.needs.where")
    need = {"heating": ["power"], "heat_loss": ["surroundings", "h"], "held": ["temperature"],
            "fluid_cooling": ["inlet", "flow"], "pressure": ["pressure"], "dose": ["rate"],
            "neutron_flux": ["flux"], "lattice_damage": ["rate"], "current": ["current"],
            "mechanical": ["load"]}.get(kind, [])
    for name in need:
        if a.get(name) in (None, {}) or (a.get(name) or {}).get("value") in (None, ""):
            return app(f"effects.needs.{name}" if f"effects.needs.{name}" in _keys() else "effects.needs.amount")
    if kind == "fluid_cooling" and not a.get("h") and not (a.get("hydraulic_diameter") and a.get("fluid_conductivity")):
        return app("effects.fluid.needs_h")
    gaps = time_gaps(effect)
    if gaps:
        shape = (effect.get("time") or {}).get("shape")
        return say("effects.needs.time", shape=word(app(f"time.{shape}")),
                   missing=Word(", ".join(app(TIME_FIELD_KEY.get(g, f"time.field.{g}"))["text"] for g in gaps),
                                id=",".join(gaps)))
    return None


TIME_FIELD_KEY = {"points": "time.field.table"}     # a table's rows are its `table` field
TIME_NEEDS = {"pulse": ("start", "lasts"), "ramp": ("start", "lasts"), "step": ("start",),
              "repeat": ("start", "lasts", "every"), "decay": ("start", "tau"), "table": ("points",)}


def shortest_change(effect):
    """The shortest stretch of time in which the shape changes and changes
    back (a pulse's width, a repeat's width, the closest two table rows with
    a change between them), in seconds; None for a shape with none."""
    time = effect.get("time") or {}
    shape = time.get("shape", "constant")
    if shape in ("pulse", "repeat"):
        return _seconds(time.get("lasts"), 1.0)
    if shape == "table":
        unit = time.get("time_unit", "s")
        rows = sorted((units.to_seconds(t, unit), v) for t, v in time.get("points") or [])
        gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:]) if b[0] > a[0] and b[1] != a[1]]
        return min(gaps) if gaps else None
    return None


def time_gaps(effect):
    """The numbers a time shape still lacks (none is filled in for the person:
    no pill, curve or total is made from a number they did not give)."""
    time = effect.get("time") or {}
    gaps = []
    for name in TIME_NEEDS.get(time.get("shape", "constant"), ()):
        if name == "points":
            if len(time.get("points") or []) < 2:
                gaps.append("points")
            continue
        entry = time.get(name)
        if not isinstance(entry, dict) or entry.get("value") in (None, ""):
            gaps.append(name)
    return gaps


def parse_table(text, unit=""):
    """Pasted rows of time and value: two numbers per row, separated by a
    comma, a semicolon, a tab or spaces; a decimal comma is read where the
    separator is not a comma. A row that does not read is named, in words."""
    import re
    points = []
    for number, line in enumerate(str(text or "").splitlines(), 1):
        row = line.split("#", 1)[0].strip()
        if not row:
            continue
        parts = None
        if ";" in row or "\t" in row:
            parts = [p.strip().replace(",", ".") for p in re.split(r"[;\t]+", row) if p.strip()]
        else:
            spaced = row.split()
            if len(spaced) == 2 and not any(p.endswith(",") for p in spaced):
                parts = [p.replace(",", ".") for p in spaced]
            else:
                parts = [p.strip() for p in re.split(r"\s*,\s*", row) if p.strip()]
        try:
            if len(parts) != 2:
                raise ValueError
            points.append([float(parts[0]), float(parts[1])])
        except ValueError:
            raise ServiceError("refused", say("time.table.row_unreadable", row=number, text=line.strip()))
    if len(points) < 2:
        raise ServiceError("refused", app("time.table.too_few"))
    return points


def _keys():
    from .texts import TEXTS
    return TEXTS


def label(kind):
    return app(f"effect.kind.{kind}")


# -- the curve and its totals ---------------------------------------------------------

INTEGRAL = {"W": ("J", "effects.total.energy"), "Gy/s": ("Gy", "effects.total.dose"),
            "n/cm2/s": ("n/cm2", "effects.total.fluence"), "A": ("C", "effects.total.charge"),
            "kg/s": ("kg", "effects.total.mass")}


def curve(effect, duration_s, points=400):
    """The core's own ProfileSource.value (g4nuc l.62-109) over the study's
    duration: at every edge (and just before it) and evenly between."""
    return curve_of(profile_params(effect), duration_s, amount_unit(effect), points)


def curve_of(params, duration_s, unit, points=400):
    import g4nuc
    source = g4nuc.ProfileSource(where=["-"], params=params)
    t_end = float(duration_s)
    edges = []
    t = 0.0
    for _ in range(10000):
        nxt = source.next_discontinuity(None, t, t_end)
        if nxt is None or nxt <= t:
            break
        edges.append(float(nxt))
        t = nxt
    grid = sorted(set([0.0, t_end] + [t_end * i / points for i in range(points + 1)] + edges
                      + [max(0.0, e - 1e-9 * max(t_end, 1.0)) for e in edges]))
    values = [float(source.value(x)) for x in grid]
    return {"t_s": grid, "value": values, "unit": unit, "duration_s": t_end,
            "edges_s": edges, "from": "g4nuc.ProfileSource.value"}


def totals(effect, duration_s):
    """The integral of the amount over the duration, and what a constant
    amount would give: exact on the curve's edges (trapezoids between)."""
    unit = amount_unit(effect)
    if unit not in INTEGRAL or not duration_s:
        return None
    c = curve(effect, duration_s, points=4000)
    t, v = c["t_s"], c["value"]
    total = sum((t[i + 1] - t[i]) * (v[i] + v[i + 1]) / 2 for i in range(len(t) - 1))
    constant = float(main_value(effect) or 0.0) * float(duration_s)
    out_unit, key = INTEGRAL[unit]
    words = units.best_time_unit(duration_s)
    duration = Num(duration_s / units.TIME[words], words)
    if shaped(effect):
        line = say(key, total=_nice(total, out_unit), constant=_nice(constant, out_unit), duration=duration)
    else:
        line = say(f"{key}.constant", total=_nice(total, out_unit), duration=duration)
    return {"total": {"value": total, "unit": out_unit}, "if_constant": {"value": constant, "unit": out_unit},
            "line": line}


def _nice(value, unit):
    """The integral as a Num in a readable unit (kJ, MJ; kC, MC)."""
    if unit in ("J", "C"):
        for prefix, f in (("M", 1e6), ("k", 1e3)):
            if abs(value) >= f:
                return Num(round(value / f, 12), prefix + unit)
    return Num(value, unit)


SOURCE_KINDS = ("heating", "dose", "neutron_flux", "current")


def combined_on(session, duration_s):
    """Each part that holds two or more sources of one kind: what is applied
    to it is their sum, one table. [{part, kind, effects,
    curve, total, peak, line}]: the summed curve over the duration, its
    integral and its highest value, said in one line."""
    out = []
    for kind in SOURCE_KINDS:
        on = {}
        for e in session.effects or []:
            if e.get("kind") != kind or e.get("assumed") or missing(e) is not None:
                continue
            for p in _parts(session, e):
                on.setdefault(p, []).append(e)
        for part, mine in on.items():
            if len(mine) < 2:
                continue
            unit = KINDS[kind]["unit"]
            params = combined_table(mine)
            entry = {"part": part, "kind": kind, "effects": [e["id"] for e in mine], "curve": None,
                     "total": None, "peak": None, "line": None}
            if duration_s:
                c = curve_of(params, duration_s, unit, points=4000)
                t, v = c["t_s"], c["value"]
                total = sum((t[i + 1] - t[i]) * (v[i] + v[i + 1]) / 2 for i in range(len(t) - 1))
                peak = max(v) if v else 0.0
                out_unit = INTEGRAL.get(unit, (unit, None))[0]
                words = units.best_time_unit(duration_s)
                entry.update(curve=curve_of(params, duration_s, unit), peak={"value": peak, "unit": unit},
                             total={"value": total, "unit": out_unit},
                             line=say("effects.combined.line", part=part, effect=word(app(f"effect.kind.{kind}")),
                                      count=len(mine), peak=Num(peak, unit), total=_nice(total, out_unit),
                                      duration=Num(duration_s / units.TIME[words], words)))
            else:
                entry["line"] = say("effects.combined.line.no_clock", part=part, count=len(mine),
                                    effect=word(app(f"effect.kind.{kind}")))
            out.append(entry)
    return out


def copy_effects(session):
    return copy.deepcopy(session.effects)
