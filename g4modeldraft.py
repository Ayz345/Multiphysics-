"""Staged, validated geometry and material changes proposed by a local LLM.

The language model never receives a writable SystemSpec.  It emits operations;
this module checks those operations against the app's vocabulary, applies them
to a clone, and gives the UI that clone to preview.  The live model is changed
only after the user accepts the complete proposal.
"""

import copy
import math
import re

import g4gen
import g4molecule
import g4placement


MODULE_VERSION = 1
SHAPES = ("box", "sphere", "tube")
SHAPE_ALIASES = {"cylinder": "tube", "cylindrical": "tube",
                 "cuboid": "box", "rectangular_prism": "box",
                 "ball": "sphere"}
UNITS = ("mm", "cm", "m")


class ModelDraftError(ValueError):
    """A proposed system edit could not be made safe or unambiguous."""


def _safe_name(value):
    text = str(value or "").strip()
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in text)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned[:64]


def _finite(value, default=None):
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _quoted(fragment, source):
    """Conservative source check that keeps signs and decimal points."""
    if not fragment:
        return False
    def normal(text):
        return re.sub(r"\s+", " ", str(text or "").strip().casefold())
    return normal(fragment) in normal(source)


def describe_spec(spec):
    """Compact, prompt-safe description of the current editable model."""
    lines = []
    for region in spec.region_list():
        volume = region.volume
        shape = volume.get("shape", "?")
        params = ", ".join(f"{key}={value:g}" for key, value in
                           sorted((volume.get("params") or {}).items())
                           if isinstance(value, (int, float)))
        fill = region.mixture.describe() if region.mixture else "empty"
        lines.append(
            f'  "{region.name}": {shape} ({params}) {volume.get("unit", "cm")}; '
            f'mother={volume.get("mother", "World")}; '
            f'position={volume.get("pos", {})} {volume.get("pos_unit", "cm")}; '
            f'contents={fill}; transport_material={volume.get("material", "")}; '
            f'temperature={region.temperature:g} K; '
            f'fixed_temperature={region.fixed_temperature}; '
            f'chemistry={region.chemistry}; damage={region.damage}; '
            f'defect_kinetics={region.defect_kinetics}')
    return "\n".join(lines) or "  (no bodies exist yet)"


def molecule_list(spec):
    library = dict(g4molecule.MOLECULES)
    library.update(spec.molecules)
    return "\n".join(
        f'  "{name}" - {molecule.formula}, {molecule.phase}, '
        f'{molecule.density:g} g/cm3'
        for name, molecule in sorted(library.items()))


class ModelDraft:
    """A set of operations and the validated model they would produce."""

    def __init__(self):
        self.operations = []
        self.repairs = []
        self.warnings = []
        self.preview_spec = None

    def changed(self):
        return bool(self.operations)

    def describe(self):
        lines = []
        for item in self.operations:
            op = item["op"]
            if op == "add":
                lines.append("ADD " + _body_summary(item["after"]))
            elif op == "remove":
                lines.append("REMOVE " + item["target"])
            else:
                changed = ", ".join(item.get("changed", ())) or "contents"
                lines.append(f'EDIT {item["target"]}: {changed}\n'
                             f'      -> {_body_summary(item["after"])}')
        return lines


def _body_summary(body):
    volume = body["volume"]
    params = ", ".join(f"{key}={value:g}" for key, value in
                       sorted(volume["params"].items()))
    contents = body.get("contents")
    fill = "empty"
    if contents:
        fill = ", ".join(f'{part["name"]} {part["fraction"]:g}'
                         for part in contents["components"])
        fill += " (" + contents["basis"] + ")"
    pos = volume.get("pos") or {}
    switches = ", ".join(
        name for name in ("fixed_temperature", "chemistry", "damage",
                          "defect_kinetics") if body.get(name)) or "none"
    return (f'{volume["name"]}: {volume["shape"]} ({params}) '
            f'{volume["unit"]}; in {volume["mother"]}; position '
            f'({pos.get("x", 0):g}, {pos.get("y", 0):g}, '
            f'{pos.get("z", 0):g}) {volume.get("pos_unit", volume["unit"])}; '
            f'{fill}; transport material {volume.get("material", "")}; '
            f'{body["temperature_K"]:g} K; switches: {switches}')


def schema():
    number = {"type": "number"}
    return {
        "type": "object",
        "properties": {
            "operations": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "op": {"type": "string", "enum": ["add", "edit", "remove"]},
                    "target": {"type": "string"},
                    "evidence": {"type": "string"},
                    "reason": {"type": "string"},
                    "volume": {"type": "object", "properties": {
                        "name": {"type": "string"},
                        "shape": {"type": "string", "enum": list(SHAPES)},
                        "params": {"type": "object", "additionalProperties": number},
                        "unit": {"type": "string", "enum": list(UNITS)},
                        "mother": {"type": "string"},
                        "position": {"type": "object", "properties": {
                            "x": number, "y": number, "z": number}},
                        "position_unit": {"type": "string", "enum": list(UNITS)},
                        "sensitive": {"type": "boolean"},
                    }},
                    "contents": {"type": "object", "properties": {
                        "components": {"type": "array", "items": {
                            "type": "object", "properties": {
                                "name": {"type": "string"},
                                "fraction": number},
                            "required": ["name", "fraction"]}},
                        "basis": {"type": "string", "enum": ["mole", "mass"]},
                        "density_g_cm3": number,
                    }},
                    "temperature_K": number,
                    "fixed_temperature": {"type": "boolean"},
                    "chemistry": {"type": "boolean"},
                    "damage": {"type": "boolean"},
                    "defect_kinetics": {"type": "boolean"},
                },
                "required": ["op", "target", "evidence", "reason"]}},
        },
        "required": ["operations"],
    }


def prompt(description, spec):
    return f"""Propose only the geometry or material changes explicitly needed by
the request.  You are editing a model which may already exist.  Return no
operation when the current model already describes the requested physical
system.  Never change a body merely because another plausible design exists.

THE REQUEST
{description}

THE CURRENT MODEL
{describe_spec(spec)}

LEGAL MOLECULES AND MATERIAL COMPONENTS
{molecule_list(spec)}

Return {{"operations": [...]}}.  Each operation is add, edit, or remove.

Rules:
- For edit/remove, target must be an exact current body name.  For add, target
  is the new body name.
- evidence must quote the exact words in THE REQUEST that require this change.
  If you cannot quote them, do not propose the operation.
- add must give a complete volume.  edit gives only fields that change; omitted
  fields are preserved.  remove has no volume or contents.
- Legal shapes are box, sphere, tube.  Dimensions use half_x/half_y/half_z for
  box, rmin/rmax for sphere, and rmin/rmax/half_z for tube.  All dimensions are
  half-lengths or radii.  Use only mm, cm, or m.  A solid cylinder is one tube
  with rmin=0, rmax=diameter/2, and half_z=full_length/2.  For example, a
  cylinder 1 m in diameter and 2 m long is rmin=0, rmax=0.5, half_z=1, unit=m.
- Put the complete new body in one add operation.  Do not add an incomplete
  body and follow it with an edit.
- Never invent a mesh file.  Never invent a dimension, position, temperature,
  density, material fraction, parent, or switch.  A body whose dimensions are
  not stated cannot be added safely; explain that by returning no operation.
- contents components must use exact names from LEGAL MOLECULES.  Fractions are
  relative amounts and must be positive.  Use basis mole or mass.
- Preserve existing names, dimensions, contents and switches unless the request
  explicitly changes them.  Do not remove a body unless the request explicitly
  says to remove/delete it.
- The user will see this proposal before it is applied.  `reason` says plainly
  what the operation does; it does not replace evidence.
"""


def plan(client, description, spec, log=None, cancel=None):
    """Ask for system operations, validate them, and build a preview clone."""
    log = log or (lambda _line: None)
    cancel = cancel or (lambda: False)
    log("Reading the physical model: bodies, shapes and contents.")
    data = client.chat_json(
        [{"role": "system", "content": (
            "You edit simulation geometry conservatively. Answer with one JSON "
            "object only. Never invent dimensions, materials, or body names.")},
         {"role": "user", "content": prompt(description, spec)}],
        schema=schema(), cancel=cancel, log=log)
    draft = ModelDraft()
    if not isinstance(data, dict) or not isinstance(data.get("operations"), list):
        draft.warnings.append("The model did not return a usable model-change list.")
        draft.preview_spec = copy.deepcopy(spec)
        return draft
    draft.preview_spec = _apply_operations(spec, data["operations"], description,
                                           draft)
    return draft


def _apply_operations(spec, entries, description, draft):
    preview = copy.deepcopy(spec)
    original_names = {region.name for region in spec.region_list()}
    entries = _coalesce_new_bodies(entries, original_names, description, draft)
    seen = set()
    for raw in entries:
        if not isinstance(raw, dict):
            draft.repairs.append("Dropped a model change that was not an object.")
            continue
        op = str(raw.get("op", "")).lower()
        placed_by_rule = _placed_by_a_rule(raw.get("target"), preview.config)
        if op in ("edit", "remove") and placed_by_rule:
            # said before the name is made safe, which would turn Cell#2 into
            # Cell_2 and call it no body at all (review 8, B8)
            draft.repairs.append(f"Dropped {op} {raw.get('target')}: "
                                 f"{placed_by_rule}")
            continue
        target = _safe_name(raw.get("target"))
        evidence = str(raw.get("evidence", "")).strip()
        if op not in ("add", "edit", "remove") or not target:
            draft.repairs.append("Dropped a model change with no valid operation or body name.")
            continue
        if not _quoted(evidence, description):
            draft.repairs.append(
                f"Dropped {op} {target}: its evidence is not in your description.")
            continue
        key = (op, target)
        if key in seen:
            draft.repairs.append(f"Dropped a duplicate {op} for {target}.")
            continue
        seen.add(key)
        names = {region.name for region in preview.region_list()}
        # a repeated body's own name is written but places no region of that
        # name - taken all the same (review 8, B8)
        written = {v.get("name") for v in g4placement.described(preview.config)}
        if op == "add" and (target in names or target in written):
            draft.repairs.append(f"Dropped add {target}: that body already exists.")
            continue
        if op in ("edit", "remove") and target not in names:
            draft.repairs.append(f"Dropped {op} {target}: there is no such body.")
            continue
        if op == "remove":
            children = [v["name"] for v in g4placement.described(preview.config)
                        if v.get("mother") == target]
            if children:
                draft.warnings.append(
                    f"Could not remove {target}: it still contains {', '.join(children)}.")
                continue
            before = _snapshot(preview.regions[target])
            preview.config["volumes"] = [v for v in g4placement.described(preview.config)
                                         if v.get("name") != target]
            preview.sync_regions()
            draft.operations.append({"op": op, "target": target,
                                     "before": before, "evidence": evidence})
            continue
        checked_raw = copy.deepcopy(raw)
        checked_volume = checked_raw.get("volume")
        if isinstance(checked_volume, dict):
            proposed_shape = str(checked_volume.get("shape", "")).lower()
            if proposed_shape in SHAPE_ALIASES:
                legal_shape = SHAPE_ALIASES[proposed_shape]
                checked_volume["shape"] = legal_shape
                draft.repairs.append(
                    f"Read shape {proposed_shape!r} for {target} as "
                    f"the app's {legal_shape!r} shape.")
        proposed_contents = checked_raw.get("contents")
        if (op == "edit" and isinstance(proposed_contents, dict)
                and not proposed_contents.get("components")):
            checked_raw.pop("contents", None)
            draft.repairs.append(
                f"Preserved {target} contents because the proposed contents "
                "did not list any components.")
        try:
            # One bad operation must not leak part of itself into the review
            # clone.  Qwen commonly returns an otherwise useful edit with one
            # malformed optional object, so validate each operation on its own
            # candidate and promote it only after the whole edit succeeds.
            candidate = copy.deepcopy(preview)
            item = _add_or_edit(candidate, checked_raw, target, op, original_names)
        except ModelDraftError as problem:
            draft.repairs.append(f"Dropped {op} {target}: {problem}")
            continue
        preview = candidate
        item.update({"op": op, "target": target, "evidence": evidence,
                     "evidence_parts": checked_raw.get(
                         "_evidence_parts", [evidence]),
                     "reason": str(raw.get("reason", "")).strip()})
        draft.operations.append(item)

    problems = preview.problems()
    # the geometry as the app places it - not as the Geant4 generator would
    # have to write it: a repeat, a turn or a CAD part is that generator's own
    # refusal, and discarded every change here (review 8, B8)
    geometry = g4gen._validate(preview.config, writes=False)
    if geometry:
        draft.warnings.extend("Proposed geometry: " + problem for problem in geometry)
    if problems:
        draft.warnings.extend("Proposed model: " + problem for problem in problems)
    if geometry:
        # Invalid geometry must never become applyable.  Keep it visible in the
        # review but discard all operations from the clone.
        draft.operations = []
        preview = copy.deepcopy(spec)
    return preview


def _placed_by_a_rule(target, config):
    """'' or why this door leaves `target` alone: a body a repeat's rule
    places, or the description the rule repeats. Such a body is changed by
    changing the one entry somebody wrote, which places them all - on the
    Geometry page, which keeps the rule; this door changes a body written
    once (stage 6b, review 8, B8). Looked up, never taken apart."""
    name = str(target or "").strip()
    try:
        table = g4placement.instance_table(config)
    except g4placement.PlacementError:
        return ""                   # a geometry that cannot be placed says so
    descriptions = {by.get("name"): by for by, _number in table.values()}
    if name in table:
        description = table[name][0]
    elif name in descriptions:
        description = descriptions[name]
    else:
        return ""
    count = sum(1 for by, _number in table.values() if by is description)
    written = description.get("name")
    said = (f"it is one of the {count} bodies {written}'s rule places"
            if name in table else
            f"it is the description a rule repeats {count} times, not a body")
    return (f"{said}, and this door changes a body written once. Change "
            f"{written}, which places them all, on the Geometry page, which "
            f"keeps the rule.")


def _merge_objects(base, extra):
    """Recursively merge JSON objects without sharing model-owned values."""
    out = copy.deepcopy(base) if isinstance(base, dict) else {}
    for key, value in (extra.items() if isinstance(extra, dict) else ()):
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge_objects(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _coalesce_new_bodies(entries, original_names, description, draft):
    """Repair Qwen's common ``incomplete add`` + ``edit`` split."""
    rows = [copy.deepcopy(row) for row in entries if isinstance(row, dict)]
    additions = {}
    consumed = set()
    for index, row in enumerate(rows):
        target = _safe_name(row.get("target"))
        if row.get("op") == "add" and target and target not in original_names:
            additions[target] = index
        elif (row.get("op") == "edit" and target in additions
              and target not in original_names):
            add_index = additions[target]
            evidence_parts = list(rows[add_index].get(
                "_evidence_parts", [rows[add_index].get("evidence", "")]))
            if row.get("evidence"):
                evidence_parts.append(row["evidence"])
            merged = _merge_objects(rows[add_index], row)
            merged["op"] = "add"
            merged["target"] = target
            merged["evidence"] = rows[add_index].get("evidence", "")
            merged["_evidence_parts"] = evidence_parts
            rows[add_index] = merged
            consumed.add(index)
            draft.repairs.append(
                f"Combined Qwen's separate add and edit for new body {target}.")
    remaining = [row for index, row in enumerate(rows) if index not in consumed]
    for row in remaining:
        if row.get("op") != "add":
            continue
        volume = row.get("volume")
        if not isinstance(volume, dict) or not volume.get("params"):
            explicit = _explicit_basic_volume(description, row.get("target"))
            if explicit:
                row["volume"] = _merge_objects(explicit, volume)
                draft.repairs.append(
                    f"Built {row.get('target')} dimensions directly from the "
                    "stated diameter/radius and length because Qwen omitted "
                    "the volume object.")
    return remaining


def _measure(text, labels):
    number = r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)"
    units = r"(mm|cm|m)"
    label = "(?:" + "|".join(labels) + ")"
    match = re.search(number + r"\s*" + units + r"\s*(?:in\s+)?" + label,
                      text, re.IGNORECASE)
    if not match:
        return None
    return float(match.group(1)), match.group(2).lower()


def _as_unit(value, source_unit, target_unit):
    millimetres = {"mm": 1.0, "cm": 10.0, "m": 1000.0}
    return value * millimetres[source_unit] / millimetres[target_unit]


def _explicit_basic_volume(description, target):
    """Recover a basic solid only from dimensions literally present in prose."""
    text = str(description or "")
    lowered = text.lower()
    mother = "World" if re.search(r"\bworld\b", text, re.IGNORECASE) else None
    if not mother:
        return None
    position = ({"x": 0.0, "y": 0.0, "z": 0.0}
                if re.search(r"\b(?:origin|cent(?:er|re)(?:ed)?)\b", lowered)
                else None)

    if re.search(r"\b(?:cylinder|cylindrical|tube)\b", lowered):
        diameter = _measure(text, ("diameter",))
        radius = _measure(text, (r"outer\s+radius", "radius", "rmax"))
        length = _measure(text, ("long", "length"))
        half_length = _measure(text, ("half[_ -]?z", "half[- ]length"))
        radial = diameter or radius
        axial = length or half_length
        if not radial or not axial:
            return None
        unit = radial[1]
        rmax = _as_unit(radial[0], radial[1], unit)
        if diameter:
            rmax /= 2.0
        half_z = _as_unit(axial[0], axial[1], unit)
        if length:
            half_z /= 2.0
        volume = {"name": _safe_name(target), "shape": "tube",
                  "params": {"rmin": 0.0, "rmax": rmax,
                             "half_z": half_z},
                  "unit": unit, "mother": mother}
        if position is not None:
            volume.update({"position": position, "position_unit": unit})
        return volume

    if re.search(r"\b(?:sphere|spherical|ball)\b", lowered):
        diameter = _measure(text, ("diameter",))
        radius = _measure(text, (r"outer\s+radius", "radius", "rmax"))
        radial = diameter or radius
        if not radial:
            return None
        rmax = radial[0] / 2.0 if diameter else radial[0]
        volume = {"name": _safe_name(target), "shape": "sphere",
                  "params": {"rmin": 0.0, "rmax": rmax},
                  "unit": radial[1], "mother": mother}
        if position is not None:
            volume.update({"position": position, "position_unit": radial[1]})
        return volume
    return None


def _snapshot(region):
    volume = copy.deepcopy(region.volume)
    contents = None
    if region.mixture:
        contents = {
            "components": [{"name": molecule.name, "fraction": fraction}
                           for molecule, fraction in region.mixture.components],
            "basis": "mole",
            "density_g_cm3": region.mixture.density,
        }
    return {"volume": volume, "contents": contents,
            "temperature_K": region.temperature,
            "fixed_temperature": region.fixed_temperature,
            "chemistry": region.chemistry, "damage": region.damage,
            "defect_kinetics": region.defect_kinetics}


def _add_or_edit(preview, raw, target, op, _original_names):
    before = _snapshot(preview.regions[target]) if op == "edit" else None
    base = copy.deepcopy(before) if before else {
        "volume": {"name": target, "shape": "", "params": {}, "unit": "cm",
                   "material": "G4_AIR", "mother": "World",
                   "pos": {"x": 0.0, "y": 0.0, "z": 0.0}, "pos_unit": "cm",
                   "color": "0.50 0.50 0.50 0.50", "sensitive": False},
        "contents": None, "temperature_K": 293.15,
        "fixed_temperature": False, "chemistry": True,
        "damage": False, "defect_kinetics": False}

    change = raw.get("volume") or {}
    if not isinstance(change, dict):
        raise ModelDraftError("volume must be an object")
    volume = base["volume"]
    new_name = _safe_name(change.get("name", volume.get("name", target)))
    shape = str(change.get("shape", volume.get("shape", ""))).lower()
    unit = str(change.get("unit", volume.get("unit", "cm"))).lower()
    if op == "add" and not change.get("mother"):
        draft_parent = "World"
    else:
        draft_parent = change.get("mother", volume.get("mother", "World"))
    mother = _safe_name(draft_parent) or "World"
    if shape not in SHAPES:
        raise ModelDraftError("shape must be box, sphere or tube")
    if unit not in UNITS:
        raise ModelDraftError("dimension unit must be mm, cm or m")
    known = {r.name for r in preview.region_list()} | {"World"}
    if mother not in known or mother == target or mother == new_name:
        raise ModelDraftError(f"mother {mother!r} is not a valid parent")
    taken = known | {v.get("name") for v in g4placement.described(preview.config)}
    if new_name != target and new_name in taken:
        raise ModelDraftError(f"the name {new_name!r} is already used")

    params = copy.deepcopy(volume.get("params") or {})
    incoming = change.get("params") or {}
    if not isinstance(incoming, dict):
        raise ModelDraftError("params must be an object")
    allowed = {"box": ("half_x", "half_y", "half_z"),
               "sphere": ("rmin", "rmax"),
               "tube": ("rmin", "rmax", "half_z")}[shape]
    if op == "add" and any(key not in incoming for key in allowed):
        raise ModelDraftError("a new body needs every dimension explicitly")
    if shape != volume.get("shape"):
        params = {}
    for key in allowed:
        value = _finite(incoming.get(key), params.get(key))
        if value is None:
            raise ModelDraftError(f"{key} is missing or not finite")
        params[key] = value
    params = {key: params[key] for key in allowed}
    if any(params[key] <= 0 for key in allowed if key not in ("rmin",)):
        raise ModelDraftError("dimensions must be positive")
    if params.get("rmin", 0.0) < 0 or (
            "rmax" in params and params.get("rmin", 0.0) >= params["rmax"]):
        raise ModelDraftError("rmin must be non-negative and smaller than rmax")

    position = copy.deepcopy(volume.get("pos") or {"x": 0, "y": 0, "z": 0})
    incoming_pos = change.get("position") or {}
    if not isinstance(incoming_pos, dict):
        raise ModelDraftError("position must be an object")
    for axis in ("x", "y", "z"):
        value = _finite(incoming_pos.get(axis), position.get(axis, 0.0))
        if value is None:
            raise ModelDraftError(f"position {axis} is not finite")
        position[axis] = value
    pos_unit = str(change.get("position_unit", volume.get("pos_unit", unit))).lower()
    if pos_unit not in UNITS:
        raise ModelDraftError("position unit must be mm, cm or m")
    volume.update({"name": new_name, "shape": shape, "params": params,
                   "unit": unit, "mother": mother, "pos": position,
                   "pos_unit": pos_unit,
                   "sensitive": bool(change.get("sensitive",
                                                 volume.get("sensitive", False)))})

    if op == "add":
        preview.config.setdefault("volumes", []).append(volume)
    else:
        for index, existing in enumerate(g4placement.described(preview.config)):
            if existing.get("name") == target:
                g4placement.described(preview.config)[index] = volume
                break
        if new_name != target:
            for existing in g4placement.described(preview.config):
                if existing.get("mother") == target:
                    existing["mother"] = new_name
    preview.sync_regions()
    region = preview.regions[new_name]

    contents_was_given = "contents" in raw
    contents = raw.get("contents", base.get("contents"))
    if op == "edit" and contents == {}:
        contents = base.get("contents")
    if contents is not None:
        if not isinstance(contents, dict):
            raise ModelDraftError("contents must be an object")
        library = dict(g4molecule.MOLECULES)
        library.update(preview.molecules)
        parts = []
        for part in contents.get("components") or []:
            name = str(part.get("name", "")) if isinstance(part, dict) else ""
            amount = _finite(part.get("fraction")) if isinstance(part, dict) else None
            if name not in library or amount is None or amount <= 0:
                raise ModelDraftError(f"contents contain an unknown material or bad fraction: {name!r}")
            parts.append((library[name], amount))
        if not parts:
            raise ModelDraftError("contents need at least one known component")
        density = _finite(contents.get("density_g_cm3"))
        if density is not None and density <= 0:
            raise ModelDraftError("density must be positive")
        basis = str(contents.get("basis", "mole")).lower()
        if basis not in ("mole", "mass"):
            raise ModelDraftError("basis must be mole or mass")
        region.mixture = g4molecule.Mixture(parts, density, basis)
        # Mixture.material_config() creates a custom material under this exact
        # name.  Prefixing it with G4_ would refer to a different, nonexistent
        # NIST material and makes otherwise valid proposals fail validation.
        region.volume["material"] = new_name
        material = region.mixture.material_config(new_name)
        customs = preview.config.setdefault("custom_materials", [])
        customs[:] = [entry for entry in customs if entry.get("name") != new_name]
        customs.append(material)
    elif op == "add":
        raise ModelDraftError("a new body needs contents explicitly")
    elif contents_was_given:
        region.mixture = None
        region.volume["material"] = "G4_AIR"

    for field in ("fixed_temperature", "chemistry", "damage", "defect_kinetics"):
        setattr(region, field, bool(raw.get(field, base[field])))
    temperature = _finite(raw.get("temperature_K"), base["temperature_K"])
    if temperature is None or temperature <= 0:
        raise ModelDraftError("temperature must be positive kelvin")
    region.temperature = temperature

    after = _snapshot(region)
    changed = []
    if before:
        for field in after:
            if after[field] != before[field]:
                changed.append(field)
    else:
        changed = ["new body"]
    return {"before": before, "after": after, "changed": changed}


def commit(model_draft, live_spec):
    """Replace the live spec only after the validated proposal is accepted."""
    if not model_draft or not model_draft.changed():
        return []
    candidate = copy.deepcopy(model_draft.preview_spec)
    geometry = g4gen._validate(candidate.config, writes=False)
    if geometry:
        raise ModelDraftError("; ".join(geometry))
    live_spec.__dict__.clear()
    live_spec.__dict__.update(candidate.__dict__)
    return [f"Applied {len(model_draft.operations)} model change(s)."]
