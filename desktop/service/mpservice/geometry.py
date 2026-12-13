"""
The system's bodies and what fills them, edited through the core's own doors.

Reimplemented from the old app's body panel (g4spatialpage.py, BodyPanel and
SpatialWorkspace), never imported - it is tkinter:

    a new part            BodyPanel._draft / next_part (l.2197-2284): the volume
                          dict it writes, refused by g4gen._validate's fresh errors
    an edit               BodyPanel.commit / _change_volume (l.1922-2026) and
                          SpatialWorkspace._apply_volume (l.3269): a rename carries
                          children's mothers and the body's region
    a removal             SpatialWorkspace._delete_volume (l.3297)
    layered               LayersDialog._on_save (l.4183): g4gen.make_layered_*
    what fills it         BodyPanel.fill_with_selected / fill_with_named /
                          apply_mix / empty (l.1217, 1693, 1489, 2067), through
                          Region.set_matter, SystemSpec.put_material and
                          SystemSpec.name_material
    start temperature,    BodyPanel._commit_region (l.2039)
    fixed temperature

Sizes come in as a person measures them - full lengths and diameters - and are
stored as the file keeps them: half-lengths and radii (BodyPanel.LENGTHS).
"""

import copy
import datetime
import hashlib
import math
import os

from . import units
from .session import ServiceError
from .texts import app

EMPTY = "G4_Galactic"                 # BodyPanel.EMPTY
EDITED_SHAPES = ("box", "tube", "sphere")
# shape -> (file key, the size key a person gives, factor stored/given)
SIZES = {
    "box": (("half_x", "x", 0.5), ("half_y", "y", 0.5), ("half_z", "z", 0.5)),
    "tube": (("rmax", "outer_diameter", 0.5), ("rmin", "inner_diameter", 0.5),
             ("half_z", "length", 0.5)),
    "sphere": (("rmax", "outer_diameter", 0.5), ("rmin", "inner_diameter", 0.5)),
}
PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948",
           "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac"]


def core_text(text, origin):
    return {"key": None, "text": str(text), "source": "core", "from": origin}


def refuse(code, text, **data):
    raise ServiceError(code, text, data)


# ---------------------------------------------------------------------------
# sizes
# ---------------------------------------------------------------------------

def params_from_size(shape, size):
    """{"half_x": ...} from {"x": ...}: the file's half-lengths and radii from
    a person's full lengths and diameters. Refusals in the panel's words."""
    if shape not in SIZES:
        refuse("bad_shape", app("A2.shape.file.not_here"))
    size = dict(size or {})
    params = {}
    for key, given, factor in SIZES[shape]:
        raw = size.get(given, 0.0 if given == "inner_diameter" else None)
        if raw is None:
            refuse("bad_size", {"key": "geometry.size.missing", "source": "app",
                                "text": f"{given.replace('_', ' ')}: no value given."})
        try:
            value = units.number(raw)
        except (TypeError, ValueError):
            refuse("bad_size", {"key": "geometry.size.not_a_number", "source": "app",
                                "text": f"{given.replace('_', ' ')}: {raw!r} is not a number."})
        if given == "inner_diameter":
            if value < 0:
                refuse("bad_size", {"key": "geometry.size.inner_below_zero", "source": "app",
                                    "text": "The inner diameter cannot be below 0."})
        elif value <= 0:
            refuse("bad_size", {"key": "geometry.size.not_above_zero", "source": "app",
                                "text": f"{given.replace('_', ' ')} must be above 0."})
        params[key] = value * factor
    if "rmin" in params and params["rmin"] >= params["rmax"]:
        refuse("bad_size", {"key": "geometry.size.inner_not_smaller", "source": "app",
                            "text": "The inner diameter must be smaller than the outer one."})
    return params


def size_from_params(shape, params):
    """The person's full lengths and diameters from the file's params."""
    if shape not in SIZES:
        return None
    return {given: float(params.get(key, 0.0)) / factor
            for key, given, factor in SIZES[shape]}


def extent_m(volume):
    """Half-extents of a body's box in metres, about its own centre."""
    scale = units.LENGTH.get(volume.get("unit", "cm"), 1e-2)
    p = volume.get("params") or {}
    shape = volume.get("shape")
    if shape == "box":
        return [float(p.get(k, 0.0)) * scale for k in ("half_x", "half_y", "half_z")]
    if shape == "tube":
        r = float(p.get("rmax", 0.0)) * scale
        return [r, r, float(p.get("half_z", 0.0)) * scale]
    if shape == "sphere":
        r = float(p.get("rmax", 0.0)) * scale
        return [r, r, r]
    box = p.get("box_m")
    if isinstance(box, (list, tuple)) and len(box) == 3:
        return [abs(float(v)) / 2.0 for v in box]
    return None


# ---------------------------------------------------------------------------
# the scene
# ---------------------------------------------------------------------------

def _colour(region, spec):
    """A colour for a filled body: its named material's colour where the
    study's table holds one, else one of a fixed palette picked by what fills
    it. Not in the core; the service's own (colour comes from the
    matter)."""
    if region is None or not region.mixture:
        return None
    named = getattr(region, "material_name", None)
    if named:
        colour = (spec.materials.get(named) or {}).get("colour")
        if isinstance(colour, str) and colour.startswith("#"):
            return colour
    label = named or region.mixture.label or ",".join(
        f"{m.name}:{x:.4f}" for m, x in region.mixture.components)
    digest = hashlib.sha256(label.encode("utf-8")).digest()
    return PALETTE[digest[0] % len(PALETTE)]


def _matter(region):
    if region is None or not region.mixture:
        return None
    mixture = region.mixture
    try:
        density = mixture.effective_density()
    except Exception:
        density = None
    try:
        phase = mixture.dominant_phase()
    except Exception:
        phase = None
    return {"label": mixture.label, "named_material": getattr(region, "material_name", None),
            "components": [[m.name, x] for m, x in mixture.components],
            "component_ids": [m.name for m, _x in mixture.components],
            "density_g_cm3": density, "density_stated": mixture.density is not None,
            "phase": phase, "describe": mixture.describe(),
            "stated": {q: {"value": v, "source": s} for q, (v, s, _w)
                       in (getattr(mixture, "stated", {}) or {}).items()},
            **composition(mixture)}


def composition(mixture):
    """What a mixture is, on both bases, each labelled: the core holds a
    mixture by mole fraction (g4molecule.Mixture: mass amounts are converted
    on the way in, l.848-853), and its describe() writes mole %. The mass %
    is each part's mole fraction times its molar mass, renormalised - the
    inverse of that conversion."""
    parts = [(m, x) for m, x in mixture.components]
    mass = [x * m.molar_mass for m, x in parts]
    total = sum(mass) or 1.0
    try:
        elements = mixture.element_mass_fractions()
    except Exception:
        elements = {}
    try:
        density = mixture.effective_density()
    except Exception:
        density = None
    return {
        "composition": [{"id": m.name, "name": m.name, "formula": m.formula, "molar_mass_g_mol": m.molar_mass,
                         "mole_percent": x * 100.0, "mass_percent": w / total * 100.0}
                        for (m, x), w in zip(parts, mass)],
        "composition_labels": {"mole_percent": app("matter.basis.mole"),
                               "mass_percent": app("matter.basis.mass")},
        "describe_basis": "mole_percent",
        "elements_mass_percent": {s: f * 100.0 for s, f in elements.items()},
        "density": {"g_cm3": density, "stated": mixture.density is not None,
                    "words": app("matter.density.stated" if mixture.density is not None
                                 else "matter.density.worked_out")},
        "describe_text": core_text(mixture.describe(), "g4molecule.Mixture.describe (mole %)"),
    }


def preview_matter(session, body, choice):
    """set_matter on a copy of the system: the same reading and the same
    refusals, nothing written - not the study, not the session, not this
    computer's catalog (keep_in_catalog is not honoured here)."""
    import types
    choice = dict(choice or {})
    choice.pop("keep_in_catalog", None)
    holder = types.SimpleNamespace(spec=copy.deepcopy(session.spec), emptied=set(session.emptied),
                                   changed=lambda: None)
    holder.body_names = lambda: [r.name for r in holder.spec.region_list()]
    try:
        note = set_matter(holder, body, choice)
    except ServiceError as error:
        return {"ok": False, "body": body, "refusal": error.text, "code": error.code, "reading": None}
    region = holder.spec.regions.get(body)
    return {"ok": True, "body": body, "refusal": None, "note": note,
            "reading": _matter(region), "empty": region is not None and region.mixture is None}


def _part_of(volume):
    """A CAD part's record as the card and the view read it: its file (or that it is made of others), the size of
    its box in metres and its volume, both as OpenCASCADE measured them when it was brought in (g4cad.describe)."""
    params = volume.get("params") or {}
    box = params.get("box_m")
    size = [abs(float(box[i + 3]) - float(box[i])) for i in range(3)] \
        if isinstance(box, (list, tuple)) and len(box) == 6 else None
    path = params.get("file")
    solid = params.get("solid")
    # which triangles draw it (cadpart.surface's own cache key): one file's solids share a digest, and the same
    # BREP read in another unit is another size, so the solid and the unit are part of it
    key = "|".join([str(params.get("digest") or ""), str(params.get("unit") or ""),
                    repr(sorted(solid.items())) if isinstance(solid, dict) else ""]) if params.get("digest") else None
    return {"file": os.path.basename(str(path)) if path else None,
            "made": any(k in params for k in ("boolean", "profile", "edges")),
            "size_m": size, "box_m": list(box) if size else None,
            "volume_m3": params.get("volume_m3"), "declared_unit": params.get("declared_unit") or None,
            "stated_unit": params.get("unit") or None, "digest": params.get("digest"), "surface_key": key}


def scene(session):
    """Every body as placed, renderable: shape, sizes in metres, centre in
    metres (g4placement.absolute_centre), filled, colour; and the contacts
    the core finds (SystemSpec.interfaces)."""
    import g4placement
    spec = session.spec
    placed = g4placement.volumes(spec.config)
    written = {v.get("name"): v for v in g4placement.described(spec.config)}
    by_name = {v.get("name"): v for v in placed}
    by_name.update({k: v for k, v in written.items() if k not in by_name})
    table = g4placement.instance_table(spec.config)
    bodies = []
    for volume in placed:
        name = volume.get("name")
        region = spec.regions.get(name)
        unit = volume.get("unit", "cm")
        scale = units.LENGTH.get(unit, 1e-2)
        shape = volume.get("shape")
        params = volume.get("params") or {}
        size_m = None
        if shape in SIZES:
            size_m = {given: float(params.get(key, 0.0)) / factor * scale
                      for key, given, factor in SIZES[shape]}
        description = table[name][0].get("name") if name in table else None
        centre = g4placement.absolute_centre(volume, by_name)
        turn = volume.get("rotation") or volume.get("instance_turn")
        bodies.append({
            "name": name,
            "described_as": description,
            "shape": shape,
            "unit": unit,
            "params": copy.deepcopy(params) if shape in SIZES else None,
            "size": size_from_params(shape, params),
            "size_m": size_m,
            "extent_m": extent_m(volume),
            "position": {"x": float((volume.get("pos") or {}).get("x", 0.0)),
                         "y": float((volume.get("pos") or {}).get("y", 0.0)),
                         "z": float((volume.get("pos") or {}).get("z", 0.0)),
                         "unit": volume.get("pos_unit", "cm")},
            "centre_m": list(centre),
            "mother": volume.get("mother", "World"),
            "rotation": copy.deepcopy(turn) if turn else None,
            "repeat": copy.deepcopy((written.get(description or name) or {}).get("repeat")),
            "filled": bool(region is not None and region.mixture),
            "emptied": name in session.emptied,
            "matter": _matter(region),
            "colour": _colour(region, spec),
            "temperature_K": float(region.temperature) if region is not None else None,
            "fixed_temperature": bool(getattr(region, "fixed_temperature", False)),
            "editable": shape in EDITED_SHAPES and description is None,
            # a copy a repeat rule places: the part it belongs to (edit that
            # name), its number, its own turn and the rule's turn apart
            "repeat_of": description,
            "repeat_index": table[name][1] if name in table else None,
            "edit_name": description or name,
            "own_rotation": copy.deepcopy(volume.get("rotation")) if volume.get("rotation") else None,
            "instance_turn": copy.deepcopy(volume.get("instance_turn")) if volume.get("instance_turn") else None,
            "volume_m3": (region.volume_m3() if region is not None else None),
            # a part from a file or a recipe (g4cad): what its record says, never measured here
            "part": _part_of(volume) if shape == "cad" else None,
        })
    contacts = []
    try:
        for a, b, area, distance in spec.interfaces():
            contacts.append({"between": [a, b], "area_m2": area, "distance_m": distance})
    except Exception as error:
        contacts = [{"refused": str(error)}]
    world = copy.deepcopy(spec.config.get("world") or {})
    repeated = []
    for volume in g4placement.described(spec.config):
        if not volume.get("repeat"):
            continue
        own = volume.get("name")
        repeated.append({
            "name": own, "shape": volume.get("shape"), "unit": volume.get("unit", "cm"),
            "size": size_from_params(volume.get("shape"), volume.get("params") or {}),
            "position": {"x": float((volume.get("pos") or {}).get("x", 0.0)),
                         "y": float((volume.get("pos") or {}).get("y", 0.0)),
                         "z": float((volume.get("pos") or {}).get("z", 0.0)),
                         "unit": volume.get("pos_unit", "cm")},
            "centre_m": list(g4placement.absolute_centre(volume, by_name)),
            "mother": volume.get("mother", "World"),
            "rotation": copy.deepcopy(volume.get("rotation")) if volume.get("rotation") else None,
            "repeat": copy.deepcopy(volume.get("repeat")),
            "instances": [n for n, (by, _i) in table.items() if by.get("name") == own],
            "editable": volume.get("shape") in EDITED_SHAPES})
    said = geometry_said(spec, getattr(session, "study", None))
    for body in bodies:
        body["said"] = [i for i, item in enumerate(said) if body["name"] in item["bodies"]]
    return {"bodies": bodies, "contacts": contacts, "world": world,
            "stated_interfaces": copy.deepcopy(spec.config.get("interfaces") or []),
            "repeated_parts": repeated, "said": said}


def _mentioned(text, names):
    """The body names a sentence names - longest first, so "Tube#1" is not
    taken for "Tube"."""
    found, rest = [], str(text)
    for name in sorted(names, key=len, reverse=True):
        if name and name in rest:
            found.append(name)
            rest = rest.replace(name, "\x00")
    return sorted(found)


def geometry_said(spec, study=None):
    """What the core says of the geometry as it stands, said at the edit
    rather than first at the compile - each in the core's words, with the
    bodies it names. Nothing here is a rule of the service's:

      refused_at_compile  SystemSpec.nesting_refusals() (a child that cannot
                          be cut out of its mother, two children that
                          overlap inside one) - g4compile adds them to the
                          plan's problems (l.272); g4study.names_refused - a
                          name stated that is no body (g4compile's model step)
      note                SystemSpec.nested_notes() - a child cut out of its
                          mother, a child that sticks out of it - the plan's
                          notes (l.271); a child that sticks out is refused
                          where a Geant4 engine is used (l.275-279)
    """
    import g4placement
    import g4study
    names = ([r.name for r in spec.region_list()]
             + [v.get("name") for v in g4placement.described(spec.config)])
    out = []
    try:
        refused = spec.nesting_refusals()
    except Exception as error:
        refused = [f"{type(error).__name__}: {error}"]
    for line in refused:
        out.append({"kind": "refused_at_compile", "text": core_text(line, "g4regions.SystemSpec.nesting_refusals"),
                    "bodies": _mentioned(line, names), "means": app("geometry.said.refused_at_compile")})
    crossing = {(c, m) for c, m, _s in spec.crossing_children()}
    geant4 = bool(study is not None and any(u.engine == "geant4" for u in study.engine_uses))
    for line in spec.nested_notes():
        sticks = any(f"{c} sticks out of {m}" in line for c, m in crossing)
        kind = "refused_at_compile" if (sticks and geant4) else "note"
        out.append({"kind": kind, "text": core_text(line, "g4regions.SystemSpec.nested_notes"),
                    "bodies": _mentioned(line, names), "sticks_out": sticks,
                    "means": app("geometry.said.refused_with_geant4" if sticks
                                 else "geometry.said.note")})
    if study is not None:
        try:
            said = g4study.names_refused(study, spec.config)
        except Exception as error:
            said = f"{type(error).__name__}: {error}"
        if said:
            out.append({"kind": "refused_at_compile", "text": core_text(said, "g4study.names_refused"),
                        "bodies": _mentioned(said, names), "means": app("geometry.said.refused_at_compile")})
    return out


def contacts(session):
    """The contacts the core finds (SystemSpec.interfaces -> find_interfaces:
    bodies with matter that touch, with the shared area and the gap) and the
    interfaces the geometry states (geometry.interfaces), by body too."""
    spec = session.spec
    found, refused = [], None
    try:
        for a, b, area, distance in spec.interfaces():
            found.append({"between": [a, b], "area_m2": area, "distance_m": distance})
    except Exception as error:
        refused = core_text(str(error), "g4regions.SystemSpec.interfaces")
    stated = copy.deepcopy(spec.config.get("interfaces") or [])
    by_body = {}
    for index, entry in enumerate(found):
        for body in entry["between"]:
            by_body.setdefault(body, {"found": [], "stated": []})["found"].append(index)
    for index, entry in enumerate(stated):
        for body in (entry.get("between") or []) if isinstance(entry, dict) else []:
            by_body.setdefault(body, {"found": [], "stated": []})["stated"].append(index)
    return {"found": found, "stated": stated, "by_body": by_body, "refused": refused,
            "words": app("A2.contacts", count=len(found)),
            "found_by": "g4regions.find_interfaces (bodies with matter only)"}


# ---------------------------------------------------------------------------
# helpers on the written list
# ---------------------------------------------------------------------------

def _taken(spec):
    import g4placement
    return ({v.get("name") for v in g4placement.described(spec.config)}
            | set(g4placement.instance_table(spec.config)))


def ready_name(spec):
    """SpatialWorkspace._ready_name: the first "Body N" nothing holds."""
    names = _taken(spec)
    number = 1
    while f"Body {number}" in names:
        number += 1
    return f"Body {number}"


def _name_problem(spec, name, current=None):
    import g4placement
    if not name:
        return {"key": "geometry.name.missing", "source": "app", "text": "A part needs a name."}
    said = g4placement.refuse_a_written_name(name)
    if said:
        return core_text(said, "g4placement.refuse_a_written_name")
    if name != current and (name in _taken(spec) or name == "World"):
        return {"key": "geometry.name.taken", "source": "app", "text": f"{name} is taken."}
    return None


def _fresh_problems(spec, candidate):
    """What g4gen would refuse of `candidate` that it does not refuse now -
    the panel's own test (BodyPanel.commit, next_part)."""
    import g4gen
    before = set(g4gen._validate(spec.config, writes=False))
    return [e for e in g4gen._validate(candidate, writes=False) if e not in before]


def _description_of(spec, name):
    """(index in the written list, the written volume) of a placed body - the
    description, for a body a repeat places (SpatialWorkspace._index_of)."""
    import g4placement
    table = g4placement.instance_table(spec.config)
    if name in table:
        name = table[name][0]["name"]
    for index, volume in enumerate(g4placement.described(spec.config)):
        if volume.get("name") == name:
            return index, volume
    refuse("not_a_body", app("error.not_a_body", name=name))


def _mother_choices(spec, name):
    """SpatialWorkspace._mother_choices."""
    import g4placement
    volumes = g4placement.described(spec.config)
    inside = {name}
    grew = True
    while grew:
        grew = False
        for volume in volumes:
            if volume.get("mother") in inside and volume["name"] not in inside:
                inside.add(volume["name"])
                grew = True
    return ["World"] + [v["name"] for v in volumes if v["name"] not in inside]


def grow_world(spec):
    """The world box is not asked; it grows to hold the parts.
    Grow-only, in the world's own unit, with a tenth to spare. The service's
    rule, not the core's: the core reads the world only for Geant4."""
    import g4placement
    world = spec.config.setdefault("world", {"half_x": 1.0, "half_y": 1.0,
                                             "half_z": 1.0, "unit": "m",
                                             "material": "G4_AIR"})
    scale = units.LENGTH.get(world.get("unit", "m"), 1.0)
    placed = g4placement.volumes(spec.config)
    by_name = {v.get("name"): v for v in g4placement.described(spec.config)}
    need = [0.0, 0.0, 0.0]
    for volume in placed:
        ext = extent_m(volume)
        centre = g4placement.absolute_centre(volume, by_name)
        if ext is None:
            box = (volume.get("params") or {}).get("box_m")
            if volume.get("shape") != "cad" or not isinstance(box, (list, tuple)) or len(box) != 6:
                continue
            # a part from a file stands where its file's origin goes; its box is about that origin, not centred
            reach = math.sqrt(sum(max(abs(float(box[i])), abs(float(box[i + 3]))) ** 2 for i in range(3)))
            for axis in range(3):
                need[axis] = max(need[axis], abs(centre[axis]) + reach)
            continue
        reach = max(ext)        # a turned body may point any way
        for axis in range(3):
            need[axis] = max(need[axis], abs(centre[axis]) + reach)
    grown = []
    for axis, key in enumerate(("half_x", "half_y", "half_z")):
        wanted = need[axis] * 1.1 / scale
        if wanted > float(world.get(key, 0.0)):
            world[key] = float(f"{wanted:.3g}")
            if world[key] < wanted:
                world[key] = float(f"{wanted * 1.001:.3g}")
            grown.append(key)
    return grown


# ---------------------------------------------------------------------------
# bodies
# ---------------------------------------------------------------------------

def _position(given, default_unit):
    pos = {}
    for axis in ("x", "y", "z"):
        raw = (given or {}).get(axis, 0.0)
        try:
            pos[axis] = units.number(raw)
        except (TypeError, ValueError):
            refuse("bad_position", {"key": "geometry.pos.not_a_number", "source": "app",
                                    "text": f"{axis}: {raw!r} is not a number."})
    return pos


def add_body(session, shape="box", name=None, size=None, unit="cm", position=None,
             pos_unit=None, mother="World"):
    """A new part, as BodyPanel._draft writes it, empty (G4_Galactic)."""
    import g4placement
    spec = session.spec
    if shape not in EDITED_SHAPES:
        refuse("bad_shape", app("A2.shape.file.not_here"))
    try:
        unit = units.length_unit(unit)
        pos_unit = units.length_unit(pos_unit or unit)
    except units.UnitError as error:
        refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    name = (name if name is not None else ready_name(spec)).strip()
    problem = _name_problem(spec, name)
    if problem:
        refuse("bad_name", problem)
    if mother not in (["World"] + session.described_names()):
        refuse("bad_mother", app("error.not_a_body", name=mother))
    volume = {"name": name, "shape": shape, "params": params_from_size(shape, size),
              "unit": unit, "material": EMPTY, "mother": mother or "World",
              "pos": _position(position, pos_unit), "pos_unit": pos_unit,
              "color": "0.5 0.5 0.5 0.5", "sensitive": False}
    candidate = copy.deepcopy(spec.config)
    g4placement.add_described(candidate, volume)
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    g4placement.add_described(spec.config, volume)
    spec.sync_regions()
    grow_world(spec)
    session.changed()
    return name


def edit_body(session, name, changes):
    """BodyPanel.commit for each change, applied together: name, shape,
    size (full lengths), unit, position, pos_unit, mother."""
    import g4placement
    spec = session.spec
    index, volume = _description_of(spec, name)
    if volume.get("shape") not in EDITED_SHAPES and set(changes) - {"name", "mother", "position", "pos_unit"}:
        refuse("not_edited", {"key": "geometry.not_edited", "source": "app",
                              "text": f"{volume.get('shape')}: shown, not edited here; it is kept exactly as it is."})
    new = copy.deepcopy(volume)
    changes = dict(changes or {})
    if "name" in changes:
        wanted = str(changes["name"]).strip()
        problem = _name_problem(spec, wanted, current=volume["name"])
        if problem:
            refuse("bad_name", problem)
        new["name"] = wanted
    if "shape" in changes and changes["shape"] != new.get("shape"):
        if changes["shape"] not in EDITED_SHAPES:
            refuse("bad_shape", app("A2.shape.file.not_here"))
        if "size" not in changes:
            # BodyPanel._reshaped: keep about its size
            params = new.get("params") or {}
            r = max(float(params.get(k, 0.0)) for k in ("half_x", "half_y", "rmax")) or 5.0
            half_z = float(params.get("half_z", r))
            new["params"] = {"box": {"half_x": r, "half_y": r, "half_z": half_z},
                             "tube": {"rmin": 0.0, "rmax": r, "half_z": half_z},
                             "sphere": {"rmin": 0.0, "rmax": r}}[changes["shape"]]
        new["shape"] = changes["shape"]
    if "size" in changes:
        new["params"] = dict(new.get("params") or {})
        given = dict(size_from_params(new["shape"], new["params"]) or {})
        given.update(changes["size"] or {})
        new["params"].update(params_from_size(new["shape"], given))
    for key in ("unit", "pos_unit"):
        if key in changes:
            try:
                new[key] = units.length_unit(changes[key])
            except units.UnitError as error:
                refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    if "position" in changes:
        pos = dict(new.get("pos") or {"x": 0.0, "y": 0.0, "z": 0.0})
        pos.update(_position({**pos, **(changes["position"] or {})}, new.get("pos_unit")))
        new["pos"] = pos
    if "mother" in changes:
        if changes["mother"] not in _mother_choices(spec, volume["name"]):
            refuse("bad_mother", {"key": "geometry.mother.not_allowed", "source": "app",
                                  "text": f"{volume['name']} cannot sit inside {changes['mother']}."})
        new["mother"] = changes["mother"]
    if new == volume:
        return volume["name"]
    candidate = copy.deepcopy(spec.config)
    g4placement.replace_described(candidate, volume["name"], new)
    if new["name"] != volume["name"]:
        for other in g4placement.described(candidate):
            if other.get("mother") == volume["name"]:
                other["mother"] = new["name"]
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    _apply_volume(session, index, new)
    grow_world(spec)
    session.changed()
    return new["name"]


def _interfaces_follow(spec, old, new):
    """The faces two parts of one file share (stated interfaces, cadpart.add) follow a part's rename, and go
    with it when it is removed: a stated interface naming no body is refused at the compile
    (g4study.names_refused). A name that was the default (g4cad.interface_name) is made again."""
    stated = spec.config.get("interfaces")
    if not stated:
        return
    kept = []
    for entry in stated:
        between = list(entry.get("between") or [])
        if old not in between:
            kept.append(entry)
            continue
        if new is None:
            continue
        was_default = entry.get("name") == "|".join(sorted(str(b) for b in between))
        between = sorted(new if b == old else b for b in between)
        entry = dict(entry, between=between)
        if was_default:
            entry["name"] = "|".join(between)
        kept.append(entry)
    spec.config["interfaces"] = kept


def _apply_volume(session, index, new_volume):
    """SpatialWorkspace._apply_volume."""
    import g4placement
    spec = session.spec
    volumes = g4placement.described(spec.config)

    def instances(volume):
        return {number: name for name, (by, number)
                in g4placement.instance_table(spec.config).items() if by is volume}
    placed_before = instances(volumes[index])
    old_name = volumes[index]["name"]
    new_name = new_volume["name"]
    g4placement.replace_described(spec.config, old_name, new_volume)
    if new_name != old_name:
        _interfaces_follow(spec, old_name, new_name)
        for volume in volumes:
            if volume.get("mother") == old_name:
                volume["mother"] = new_name
        placed_after = instances(volumes[index])
        moves = ([(placed_before[n], placed_after[n]) for n in placed_before
                  if n in placed_after] or [(old_name, new_name)])
        for was, now in moves:
            region = spec.regions.pop(was, None)
            if region is not None:
                region.name = now
                spec.regions[now] = region
            if was in session.emptied:
                session.emptied.discard(was)
                session.emptied.add(now)
    spec.sync_regions()
    return new_name


def remove_body(session, name, all_instances=False):
    """SpatialWorkspace._delete_volume."""
    import g4placement
    spec = session.spec
    index, volume = _description_of(spec, name)
    volumes = g4placement.described(spec.config)
    placed = [n for n, (by, _num) in g4placement.instance_table(spec.config).items()
              if by is volume]
    if placed and not all_instances:
        refuse("repeated_body", app("geometry.remove.repeated", name=name, rule=volume["name"],
                                    count=len(placed)),
               instances=placed)
    children = [v["name"] for v in volumes if v.get("mother") == volume["name"]]
    if children:
        refuse("has_children", {"key": "geometry.remove.has_children", "source": "app",
                                "text": f"{volume['name']} is the parent of {', '.join(children)}. "
                                        "Delete or reparent those first."})
    del volumes[index]
    _interfaces_follow(spec, volume["name"], None)
    spec.regions.pop(volume["name"], None)
    session.emptied.discard(volume["name"])
    session.part_steps.pop(volume["name"], None)
    spec.sync_regions()
    session.changed()
    return volume["name"]


def add_layered(session, name="Core", shape="sphere", thicknesses=(1.0,), length=None,
                unit="cm", centre=None, pos_unit="cm", mother="World"):
    """LayersDialog._on_save: concentric shells <name>_L1, _L2, ... empty."""
    import g4gen
    import g4placement
    spec = session.spec
    prefix = str(name or "").strip()
    if not prefix:
        refuse("bad_name", {"key": "geometry.layers.no_name", "source": "app",
                            "text": "The layers need a name."})
    try:
        unit = units.length_unit(unit)
        pos_unit = units.length_unit(pos_unit)
    except units.UnitError as error:
        refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    layers = []
    for i, raw in enumerate(thicknesses or (), start=1):
        try:
            value = units.number(raw)
        except (TypeError, ValueError):
            refuse("bad_size", {"key": "geometry.layers.not_a_number", "source": "app",
                                "text": f"Layer L{i}: {raw!r} is not a number."})
        if not value > 0:
            refuse("bad_size", {"key": "geometry.layers.not_above_zero", "source": "app",
                                "text": f"Layer L{i} must be above 0."})
        layers.append({"thickness": value, "material": EMPTY, "sensitive": False})
    if not layers:
        refuse("bad_size", {"key": "geometry.layers.none", "source": "app",
                            "text": "Give at least one layer."})
    where = _position(centre, pos_unit)
    mother = mother or "World"
    if mother not in (["World"] + session.described_names()):
        refuse("bad_mother", app("error.not_a_body", name=mother))
    if shape == "tube":
        try:
            full = units.number(length)
        except (TypeError, ValueError):
            refuse("bad_size", {"key": "geometry.layers.length", "source": "app",
                                "text": f"Length: {length!r} is not a number."})
        if not full > 0:
            refuse("bad_size", {"key": "geometry.layers.length_zero", "source": "app",
                                "text": "Length must be above 0."})
        made = g4gen.make_layered_tube(prefix, layers, full / 2.0, center=where,
                                       pos_unit=pos_unit, unit=unit, mother=mother)
    elif shape == "sphere":
        made = g4gen.make_layered_sphere(prefix, layers, center=where,
                                         pos_unit=pos_unit, unit=unit, mother=mother)
    else:
        refuse("bad_shape", {"key": "geometry.layers.shape", "source": "app",
                             "text": "Layers are a sphere or a tube."})
    for volume in made:
        said = g4placement.refuse_a_written_name(volume["name"])
        if said:
            refuse("bad_name", core_text(said, "g4placement.refuse_a_written_name"))
    clashes = [v["name"] for v in made if v["name"] in _taken(spec)]
    if clashes:
        refuse("bad_name", {"key": "geometry.layers.clash", "source": "app",
                            "text": f"These already exist: {', '.join(clashes)}. Pick a different name prefix."})
    candidate = copy.deepcopy(spec.config)
    for volume in made:
        g4placement.add_described(candidate, volume)
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    for volume in made:
        g4placement.add_described(spec.config, volume)
    spec.sync_regions()
    grow_world(spec)
    session.changed()
    return [v["name"] for v in made]


def set_rotation(session, name, axis=None, angle=None):
    """A body's own turn, {"axis": [x, y, z], "angle": degrees}, read as
    g4cad reads it (`g4cad._turn`); None clears it."""
    import g4cad
    spec = session.spec
    index, volume = _description_of(spec, name)
    new = copy.deepcopy(volume)
    if axis is None and angle is None:
        new.pop("rotation", None)
    else:
        turn = {"axis": list(axis or []), "angle": angle}
        try:
            g4cad._turn(turn, volume["name"], "a rotation")
        except g4cad.CadError as error:
            refuse("bad_rotation", core_text(str(error), "g4cad._turn"))
        new["rotation"] = turn
    _apply_volume(session, index, new)
    grow_world(spec)
    session.changed()
    return volume["name"]


def set_repeat(session, name, rule=None):
    """A body's `repeat` rule (g4placement: grid, ring or list), read by
    g4placement itself; None takes it off."""
    import g4placement
    spec = session.spec
    index, volume = _description_of(spec, name)
    new = copy.deepcopy(volume)
    if rule is None:
        new.pop("repeat", None)
    else:
        new["repeat"] = copy.deepcopy(rule)
    candidate = copy.deepcopy(spec.config)
    g4placement.replace_described(candidate, volume["name"], new)
    try:
        g4placement.volumes(candidate)
    except g4placement.PlacementError as error:
        refuse("bad_repeat", core_text(str(error), "g4placement.volumes"))
    fresh = _fresh_problems(spec, candidate)
    if fresh:
        refuse("geometry_refused", core_text(fresh[0], "g4gen._validate"))
    _apply_volume(session, index, new)
    grow_world(spec)
    session.changed()
    return volume["name"]


# ---------------------------------------------------------------------------
# what fills a body
# ---------------------------------------------------------------------------

def _library(spec):
    import g4molecule
    merged = dict(g4molecule.MOLECULES)
    merged.update(spec.molecules)
    return merged


def entry_mixture(entry, library):
    """g4materialui.entry_mixture (tk module, not imported)."""
    import g4molecule
    own = dict(library)
    for key, data in (entry.get("molecules") or {}).items():
        own[key] = g4molecule.Molecule.from_dict(data)
    return g4molecule.Mixture.from_dict(entry["mixture"], own)


def _region(session, body):
    region = session.spec.regions.get(body)
    if region is None:
        refuse("not_a_body", app("error.not_a_body", name=body))
    return region


def _dropped_note(old, body, what):
    """BodyPanel._carry_stated with a `drop_for`: what was stated for the old
    matter is not carried to the new, each by name."""
    if old is None:
        return None
    items = []
    phase = getattr(old, "stated_phase", None)
    if phase:
        items.append(f"phase {phase[0]}")
    for name, (value, _source, _when) in sorted((getattr(old, "stated", None) or {}).items()):
        items.append(f"{name} {value!r}")
    if not items:
        return None
    return app("A3.dropped", body=body, what=what, items=", ".join(items))


def _read_components(spec, rows):
    """BodyPanel._read_mix: [(Molecule, amount)]."""
    import g4molecule
    library = _library(spec)
    out = []
    for row in rows or ():
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            refuse("bad_mix", {"key": "matter.mix.row", "source": "app",
                               "text": f"{row!r} is not a part: [name or formula, amount]."})
        name, amount = str(row[0]).strip(), row[1]
        if not name:
            continue
        try:
            value = units.number(amount)
        except (TypeError, ValueError):
            refuse("bad_mix", {"key": "matter.mix.amount", "source": "app",
                               "text": f"{name}: {amount!r} is not an amount."})
        if not value > 0:
            refuse("bad_mix", {"key": "matter.mix.amount_zero", "source": "app",
                               "text": f"{name}: the amount must be above 0."})
        # a substance by its library id first, whatever its letters' case
        # ("graphite" is Graphite), a formula after
        molecule = library.get(name)
        if molecule is None:
            folded = {str(k).casefold(): m for k, m in list(g4molecule.MOLECULES.items()) + list(library.items())}
            molecule = folded.get(name.casefold())
        if molecule is None:
            try:
                molecule = g4molecule.lookup(name)
            except (KeyError, ValueError, g4molecule.FormulaError) as error:
                said = app("matter.mix.unknown_substance", name=name)
                said["core"] = core_text(f"{name}: {error}", "g4molecule.lookup")
                refuse("bad_mix", said)
        out.append((molecule, value))
    return out


def set_matter(session, body, choice):
    """What fills `body`: {"source": "library"|"substance"|"mine"|"custom"|"empty", ...}.
    Returns a note (Text) or None."""
    import g4materials
    import g4molecule
    import g4props
    spec = session.spec
    region = _region(session, body)
    choice = dict(choice or {})
    if choice.get("source") == "starter":
        # a desktop starter recipe, copied in as the person's own (starters.py)
        from . import starters
        found = starters.get(choice.get("name") or choice.get("id"))
        if found is None:
            refuse("bad_material", {"key": "matter.library.unknown", "source": "app",
                                    "text": f"{choice.get('name')!r} is not in the library."})
        choice = starters.choice(found)
    source = choice.get("source")
    old = region.mixture
    note = None
    if source == "library":
        recipe = g4molecule.material(choice.get("name"))
        if recipe is None:
            refuse("bad_material", {"key": "matter.library.unknown", "source": "app",
                                    "text": f"{choice.get('name')!r} is not in the library."})
        mixture, said = g4molecule.picked_mixture(recipe.name, recipe.components,
                                                  recipe.density, recipe.basis)
        region.set_matter(mixture)
        note = (core_text(said, "g4molecule.picked_mixture") if said
                else _dropped_note(old, body, "the material picked"))
    elif source == "substance":
        library = _library(spec)
        molecule = library.get(choice.get("name"))
        if molecule is None:
            refuse("bad_material", {"key": "matter.substance.unknown", "source": "app",
                                    "text": f"{choice.get('name')!r} is not a substance here."})
        mixture, _said = g4molecule.picked_mixture(None, [(molecule, 1.0)])
        region.set_matter(mixture)
        note = _dropped_note(old, body, "the material picked")
    elif source == "mine":
        name = choice.get("name")
        entry = spec.materials.get(name)
        if entry is None:
            try:
                catalog = g4materials.read_catalog()
            except g4materials.CatalogError as error:
                refuse("catalog_refused", core_text(str(error), "g4materials.read_catalog"))
            entry = catalog.entries.get(name)
        if entry is None:
            refuse("bad_material", {"key": "matter.mine.unknown", "source": "app",
                                    "text": f"{name} is not in your catalog now."})
        if getattr(region, "material_name", None) != name:
            note = _dropped_note(old, body, name)
            try:
                spec.put_material(name, entry)
                spec.name_material(region, name)
            except g4materials.CatalogError as error:
                refuse("catalog_refused", core_text(str(error), "g4regions.SystemSpec.put_material"))
    elif source == "custom":
        components = _read_components(spec, choice.get("components"))
        if not components:
            refuse("bad_mix", {"key": "matter.mix.empty", "source": "app",
                               "text": "Name at least one part, pick a material, or empty it."})
        total = sum(v for _m, v in components)
        if abs(total - 100) > 0.01:
            refuse("bad_mix", {"key": "matter.mix.total", "source": "app",
                               "text": f"The parts add up to {total:.4g}%, not 100%."})
        density = choice.get("density")
        if density not in (None, ""):
            try:
                density = units.number(density)
            except (TypeError, ValueError):
                refuse("bad_mix", {"key": "matter.mix.density", "source": "app",
                                   "text": f"Density: {density!r} is not a number."})
            if not density > 0:
                refuse("bad_mix", {"key": "matter.mix.density_zero", "source": "app",
                                   "text": "The density must be above 0."})
        else:
            density = None
        basis = choice.get("basis") or "mole"
        if basis not in ("mole", "mass"):
            refuse("bad_mix", {"key": "matter.mix.basis", "source": "app",
                               "text": f"{basis!r}: amounts are by mole or by mass."})
        mixture, said = g4molecule.picked_mixture(choice.get("from"), components, density, basis)
        if choice.get("phase"):
            try:
                mixture.state_phase(choice["phase"])
            except g4props.PropertyError as error:
                refuse("bad_mix", core_text(str(error), "g4molecule.Mixture.state_phase"))
        name = str(choice.get("name") or "").strip()
        if not name:
            region.set_matter(mixture)
            note = core_text(said, "g4molecule.picked_mixture") if said else None
        else:
            if name in spec.materials and getattr(region, "material_name", None) != name:
                refuse("bad_mix", {"key": "matter.mix.name_held", "source": "app",
                                   "text": f"This study already holds a material named {name}: pick it "
                                           "from your materials, or give this one another name."})
            was = spec.materials.get(name)
            molecules = {}
            for molecule in mixture.molecules():
                if molecule.name in spec.molecules:
                    molecules[molecule.name] = spec.molecules[molecule.name].to_dict()
            now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            try:
                entry = g4materials.entry_of(name, mixture.to_dict(True), molecules,
                                             choice.get("colour") or (was or {}).get("colour"),
                                             made=(was or {}).get("made") or now, changed=now)
                if choice.get("keep_in_catalog"):
                    catalog = g4materials.read_catalog()
                    on_disk = catalog.entries.get(name)
                    if on_disk is not None and on_disk["digest"] != entry["digest"]:
                        refuse("bad_mix", {"key": "matter.mix.catalog_other", "source": "app",
                                           "text": f"{name} is already in your catalog as another material: "
                                                   "pick it from your materials, or give this one another name."})
                    if on_disk is None:
                        g4materials.keep(entry, catalog.digests())
                spec.put_material(name, entry)
                spec.name_material(region, name)
            except g4materials.CatalogError as error:
                refuse("catalog_refused", core_text(str(error), "g4materials"))
    elif source == "empty":
        region.set_matter(None)
        index, volume = _description_of(spec, body)
        if volume.get("material") != EMPTY and body == volume["name"]:
            new = copy.deepcopy(volume)
            new["material"] = EMPTY
            _apply_volume(session, index, new)
        session.emptied.add(body)
    else:
        refuse("bad_material", {"key": "matter.source.unknown", "source": "app",
                                "text": f"{source!r}: what fills a part is library, substance, mine, custom or empty."})
    if source != "empty":
        session.emptied.discard(body)
    session.changed()
    return note


def new_substance(session, name, formula, density, phase="solid", enrichment="", note=""):
    """MoleculeDialog._save: a substance of the study's own (model.molecules)."""
    import g4molecule
    name = str(name or "").strip()
    if not name:
        refuse("bad_substance", {"key": "matter.substance.no_name", "source": "app",
                                 "text": "Give it a name."})
    try:
        density = units.number(density)
    except (TypeError, ValueError):
        refuse("bad_substance", {"key": "matter.substance.density", "source": "app",
                                 "text": "The density is not a number."})
    if not density > 0:
        refuse("bad_substance", {"key": "matter.substance.density_zero", "source": "app",
                                 "text": "The density must be above 0."})
    if phase not in ("solid", "liquid", "gas"):
        refuse("bad_substance", {"key": "matter.substance.phase", "source": "app",
                                 "text": f"{phase!r} is no phase: solid, liquid or gas."})
    try:
        parsed = g4molecule.parse_enrichment(enrichment) if enrichment else None
        molecule = g4molecule.Molecule(name, str(formula or "").strip(), density, phase,
                                       description=str(note or ""), enrichment=parsed)
    except (g4molecule.FormulaError, ValueError) as error:
        refuse("bad_substance", core_text(str(error), "g4molecule.Molecule"))
    session.spec.molecules[name] = molecule
    session.changed()
    return {"name": molecule.name, "formula": molecule.formula,
            "molar_mass": molecule.molar_mass, "density": molecule.density,
            "phase": molecule.phase, "enrichment": molecule.enrichment_text()}


def state_density(session, body, value):
    """A recipe's density stated (or taken back): the core holds it in the
    mixture, not as a property, so the recipe is written again with it (a
    named material for every part naming it)."""
    region = _region(session, body)
    if region.mixture is None:
        refuse("empty_body", {"key": "matter.state.empty", "source": "app",
                              "text": f"Nothing fills {body}, so no property of it can be stated."})
    named = getattr(region, "material_name", None)
    data = (session.spec.materials[named]["mixture"] if named else region.mixture.to_dict(True))
    comps = data.get("components") or []
    total = sum(float(v) for _n, v in comps) or 1.0
    choice = {"source": "custom", "name": named or "", "basis": data.get("basis") or "mole",
              "components": [[n, round(100.0 * float(v) / total, 9)] for n, v in comps],
              "density": value}
    return set_matter(session, body, choice)


def state_property(session, body, name, value=None):
    """BodyPanel.state_property / take_back: a value stated for one property
    of what fills `body` (Mixture.state) - None takes it back. A named
    material is edited as that material, for every body naming it."""
    import g4materials
    import g4props
    spec = session.spec
    region = _region(session, body)
    if region.mixture is None:
        refuse("empty_body", {"key": "matter.state.empty", "source": "app",
                              "text": f"Nothing fills {body}, so no property of it can be stated."})
    if value is not None:
        try:
            value = units.number(value)
        except (TypeError, ValueError):
            refuse("bad_value", {"key": "matter.state.not_a_number", "source": "app",
                                 "text": f"{value!r} is not a number."})
    named = getattr(region, "material_name", None)
    try:
        if named:
            entry = spec.materials[named]
            changed = entry_mixture(entry, _library(spec))
            changed.state(name, value)
            now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            new = g4materials.entry_of(named, changed.to_dict(True), dict(entry.get("molecules") or {}),
                                       entry.get("colour"), made=entry.get("made") or now, changed=now)
            spec.put_material(named, new)
        else:
            region.mixture.state(name, value)
    except g4props.PropertyError as error:
        refuse("bad_value", core_text(str(error), "g4molecule.Mixture.state"))
    except g4materials.CatalogError as error:
        refuse("catalog_refused", core_text(str(error), "g4regions.SystemSpec.put_material"))
    session.changed()


def properties(session, body, names=None):
    """Every property of what fills `body` with its value and how it is
    known (Region.material_property; g4props.tier_word) - the detail drawer."""
    import g4props
    region = _region(session, body)
    if region.mixture is None:
        return []
    out = []
    for name in (names or list(g4props.PROPERTIES)):
        if name not in g4props.PROPERTIES:
            out.append({"name": name, "refused": core_text(g4props.not_a_property(name),
                                                           "g4props.not_a_property")})
            continue
        try:
            value = region.material_property(name)
        except Exception:
            value = None
        word = g4props.tier_word(value)
        out.append({"name": name, "label": g4props.PROPERTIES[name].label,
                    "value": (float(value.value) if value is not None and word != "NOT KNOWN"
                              and isinstance(value.value, (int, float)) else None),
                    "unit": getattr(value, "unit", g4props.PROPERTIES[name].unit),
                    "tier": getattr(value, "tier", None), "word": word,
                    "source": core_text(getattr(value, "source", ""), "g4props") if value is not None else None})
    return out


def set_temperature(session, value, unit="K", bodies=None):
    """A start temperature in K for `bodies` (all when None): °C or K in."""
    try:
        kelvin = units.to_kelvin(value, unit)
    except units.UnitError as error:
        refuse("bad_unit", app("unit.unknown", unit=error.unit, units=", ".join(error.units)))
    except (TypeError, ValueError):
        refuse("bad_value", app("A4.refusal.not_a_number", text=value))
    if not kelvin > 0 or math.isinf(kelvin):
        refuse("bad_value", app("A4.refusal.not_above_zero"))
    names = session.body_names() if bodies is None else list(bodies)
    for body in names:
        _region(session, body).temperature = kelvin
    session.changed()
    return kelvin


def set_fixed(session, bodies):
    """Which bodies are held at their start temperature."""
    wanted = set(bodies or ())
    for body in wanted:
        _region(session, body)
    for name in session.body_names():
        session.spec.regions[name].fixed_temperature = name in wanted
    session.changed()
