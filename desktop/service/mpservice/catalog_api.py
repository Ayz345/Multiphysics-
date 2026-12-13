"""
The catalogue as data for the cards: every list is read from g4catalog,
g4molecule, g4materials and g4study, never written here. A sentence the
catalogue holds is returned verbatim (`core(...)`).
"""

from . import units
from .texts import app, core

# The five families, by the study type ids of g4catalog.STUDY_TYPES.
FAMILIES = [
    ("see", ["transient", "steady_state"]),
    ("limit", ["event", "lifetime"]),
    ("value", ["design_point", "optimise", "calibrate"]),
    ("change", ["map", "sensitivity", "uncertainty", "bound", "compare"]),
    ("trust", ["converge", "screen", "regression"]),
]

# A quantity no capability provides takes the field of the engine that
# produces it - the service's own grouping, for the 12 headings of FIELDS.
ENGINE_FIELD = {"geant4": "nuclear", "openmc": "nuclear", "fem": "mechanics",
                "cfd": "fluids", "meshfem": "heat", "cantera": "chemistry",
                "thermo": "materials"}

KIND_ORDER = {"state": 0, "derived": 1, "source": 2, "property": 3}


def quantity_label(name):
    """A plain label for a quantity: the catalogue's own words for it
    (Quantity.help, e.g. "Von Mises equivalent stress" for stress_vm) - the
    catalogue holds no other; its name with spaces where it has no help."""
    import g4catalog
    spec = g4catalog.quantity(name)
    if spec is not None and spec.help:
        return core(spec.help, "g4catalog.Quantity.help")
    return {"key": None, "text": str(name).replace("_", " "), "source": "study"}


# Words that make a help text a sentence rather than a name: the finite
# verbs and openings the catalogue's help sentences use ("How hot each body
# is", "Contributions to strain add", "What two surfaces press on ...").
_SENTENCE_OPENINGS = ("how", "what", "where", "whether", "why", "when", "which", "the", "a", "an", "1")
_SENTENCE_WORDS = {"is", "are", "add", "has", "have", "does", "do", "makes", "raises", "leaves",
                   "press", "asks", "gives", "holds", "stays", "opens", "closes", "kept",
                   "produces", "made", "held", "now", "there", "still", "this", "a", "each"}
NAME_WORDS = 5


def _help_phrase(name, help_text):
    """The catalogue's help text as a name, where it is one: cut at its first
    ';', ' - ', ',' or ' (' - at most five words, not opening or running as a
    sentence, and naming at least one word of the quantity's own id (so
    "Thermal conductivity" names conductivity and "Power deposited in a
    body" does not name heat_source). None otherwise."""
    import re
    phrase = re.split(r";| - |,| \(", help_text or "", maxsplit=1)[0].strip()
    words = phrase.lower().split()
    if not words or len(words) > NAME_WORDS or words[0] in _SENTENCE_OPENINGS:
        return None
    if _SENTENCE_WORDS & set(words):
        return None
    own = [w for w in str(name).lower().split("_") if len(w) >= 3]
    if not any(word.startswith(part) or part.startswith(word) for part in own for word in words
               if len(word) >= 3):
        return None
    return phrase


def quantity_name(name):
    """A quantity's `id`, a short `name` and its `help` sentence, apart. The
    name is the catalogue's own words where it has a name for the quantity,
    tried in this order: the capability of the same id (Capability.label),
    the quantity's help text where it is a noun phrase naming the quantity
    (see _help_phrase), the load of the same id (Load.label); else the id
    with underscores as spaces, `name_source: "id"`. The old app prints the
    id itself on a plot axis (g4viz.profile: `{quantity} ({unit})`), so
    nothing in the core is better than these."""
    import g4catalog
    spec = g4catalog.quantity(name)
    help_text = spec.help if spec is not None else ""
    cap = next((c for c in g4catalog.CAPABILITIES if c.id == name), None)
    load = next((entry for entry in g4catalog.LOADS if entry.id == name), None)
    phrase = _help_phrase(name, help_text)
    if cap is not None and cap.label:
        found, source = cap.label, "g4catalog.Capability.label"
    elif phrase:
        found, source = phrase, "g4catalog.Quantity.help"
    elif load is not None and load.label:
        found, source = load.label, "g4catalog.Load.label"
    else:
        found, source = str(name).replace("_", " "), "id"
    return {"id": name, "name": found, "name_source": source,
            "name_text": ({"key": None, "text": found, "source": "study"} if source == "id"
                          else core(found, source)),
            "help": core(help_text, "g4catalog.Quantity.help") if help_text else None,
            "unit": spec.unit if spec is not None else None}


def study_type_entry(spec):
    return {"id": spec.id, "label": core(spec.label, "g4catalog.StudyType.label"),
            "says": core(spec.says, "g4catalog.StudyType.says"),
            "produces": core(spec.produces, "g4catalog.StudyType.produces"),
            "note": core(spec.note, "g4catalog.StudyType.note") if spec.note else None,
            "needs": list(spec.needs), "clock": bool(spec.clock), "runs": spec.runs,
            "implemented": bool(spec.implemented)}


def study_types():
    import g4catalog
    by_id = {s.id: s for s in g4catalog.STUDY_TYPES}
    out = []
    placed = set()
    for family, ids in FAMILIES:
        members = [study_type_entry(by_id[i]) for i in ids if i in by_id]
        placed.update(ids)
        out.append({"id": family, "label": app(f"B1.family.{family}"),
                    "default": ids[0], "types": members})
    rest = [study_type_entry(s) for s in g4catalog.STUDY_TYPES if s.id not in placed]
    if rest:
        out.append({"id": "other", "label": {"key": "catalog.other", "source": "app", "text": "Other"},
                    "default": rest[0]["id"], "types": rest})
    return out


def _fields_of(name):
    import g4catalog
    fields = []
    for cap, _method in g4catalog.providers_of(name):
        if cap.field not in fields:
            fields.append(cap.field)
    if not fields:
        for engine, _usage in g4catalog.engines_producing(name):
            field = ENGINE_FIELD.get(engine.id)
            if field and field not in fields:
                fields.append(field)
    return fields


def _owners(session, name, body, view):
    """Who could own `name` in `body`, as the resolver looks: a load, the
    mixture (FROM_MIXTURE), a candidate method (Study._candidates) or an
    engine that produces it."""
    import g4catalog
    import g4study
    owners = []
    for load in g4catalog.LOADS:
        if load.quantity == name:
            region = view.region(body) if body != g4study.GLOBAL else None
            if region is None or g4catalog.applies(load.applies_when, region, view):
                owners.append({"by": "load", "id": load.id})
    if name in g4study.FROM_MIXTURE:
        owners.append({"by": "mixture"})
    for cap, method in session.study._candidates(name, body, view):
        owners.append({"by": "method", "id": f"{cap.id}/{method.id}", "ready": bool(method.ready())})
    for engine, usage in g4catalog.engines_producing(name):
        owners.append({"by": "engine", "id": f"{engine.id}:{usage}"})
    for use in session.study.engine_uses:
        # what a use of this study says it produces; and a meshing bridge's
        # record of each mesh's shortfall (g4catalog.Engine.meshes, its note)
        eng = use.spec()
        if name in use.produces or (name == "mesh_deficit" and eng is not None and eng.meshes):
            owners.append({"by": "engine_use", "id": use.id})
    return owners


def goal_quantities(session):
    """The quantities a goal can point at (g4interview.goal_quantities: kind
    state, derived or source - not the internal properties), those the
    resolver could find an owner for in this system, grouped by the
    catalogue's 12 FIELDS, with a top three.

    "Meaningful here" is the resolver's own test run ahead of time: a goal
    on a quantity nobody could own in any filled body becomes a blocking gap
    (`Study._record_gap`), so it is listed apart, not hidden."""
    import g4catalog
    import g4study
    view = session.view()
    filled = [r.name for r in view.filled()] or view.names()
    groups = {key: [] for key, _label in g4catalog.FIELDS}
    unowned = []
    for name, spec in g4catalog.QUANTITIES.items():
        if spec.kind not in ("state", "derived", "source"):
            continue
        bodies = [g4study.GLOBAL] if spec.scope == "global" else filled
        reach = {}
        for body in bodies:
            owners = _owners(session, name, body, view)
            if owners:
                reach[body] = owners
        named = quantity_name(name)
        entry = {"name": name, "unit": spec.unit, "help": core(spec.help, "g4catalog.Quantity.help"),
                 "label": quantity_label(name), "display_units": units.display_units(spec.unit),
                 "id": name, "display_name": named["name_text"], "name_source": named["name_source"],
                 "kind": spec.kind, "scope": spec.scope, "components": spec.components,
                 "bodies": sorted(reach) if spec.scope != "global" else [],
                 "ready_bodies": sorted(b for b, owners in reach.items()
                                        if any(o.get("ready", True) for o in owners)),
                 "fields": _fields_of(name)}
        if not reach:
            unowned.append(entry)
            continue
        field = entry["fields"][0] if entry["fields"] else None
        if field in groups:
            groups[field].append(entry)
        else:
            groups.setdefault("other", []).append(entry)
    labels = dict(g4catalog.FIELDS)
    ordered = [{"id": key, "label": core(labels[key], "g4catalog.FIELDS"), "quantities": groups[key]}
               for key, _label in g4catalog.FIELDS if groups.get(key)]
    if groups.get("other"):
        ordered.append({"id": "other", "label": {"key": "catalog.other", "source": "app", "text": "Other"},
                        "quantities": groups["other"]})
    order = list(g4catalog.QUANTITIES)
    candidates = [q for group in ordered for q in group["quantities"]]
    candidates.sort(key=lambda q: (-len(q["ready_bodies"] or ([1] if q["scope"] == "global" else [])),
                                   KIND_ORDER.get(q["kind"], 9), order.index(q["name"])))
    return {"groups": ordered, "suggested": [q["name"] for q in candidates[:3]],
            "suggestion_rule": app_rule(), "not_reachable_here": unowned}


def app_rule():
    return {"key": "B2.quantity.rule", "source": "app",
            "text": "Suggested first: quantities a built method answers in the most "
                    "filled parts; then states before derived values and sources; then "
                    "the catalogue's own order."}


def reductions(quantity, body=None):
    """The rules a goal may name for a number of `quantity` (g4reduce.OPERATORS),
    and which the core refuses for it before anything runs: a global quantity
    takes none (Study._ask_fields; the compile refuses it); an amount
    (extensive) is only summed; a value at a place is never summed
    (g4reduce._reduce)."""
    import g4catalog
    import g4reduce
    spec = g4catalog.quantity(quantity)
    if spec is None:
        return {"quantity": quantity, "offered": [], "why": app("B2.refusal.unknown_quantity", name=quantity)}
    if spec.scope == "global":
        return {"quantity": quantity, "offered": [],
                "why": app("B2.refusal.reduce_global", name=quantity)}
    out = []
    for op in g4reduce.OPERATORS:
        refused = None
        if spec.extensive is True and op != "sum":
            refused = {"key": "B2.reduce.amount_only_sum", "source": "app", "from": "g4reduce._reduce",
                       "text": "It is an amount per place: any number but its total depends on how "
                               "finely the part was cut, so it is refused; take the total."}
        if spec.extensive is False and op == "sum":
            refused = {"key": "B2.reduce.no_sum", "source": "app", "from": "g4reduce (module rule)",
                       "text": "A value at each place is not summed: the sum of values at places "
                               "is not a quantity of anything."}
        if spec.components != 1 and op not in ("max", "min"):
            refused = {"key": "B2.reduce.tensor", "source": "app", "from": "g4reduce._reduce",
                       "text": "It has several components at each place; only one component can be "
                               "made into one number."}
        shape = {"max": "max", "min": "min", "volume_mean": "volume_mean", "surface_mean": "surface_mean(face)",
                 "probe": "probe(x, y, z)", "mean": "mean", "sum": "sum",
                 "fraction_above": "fraction_above(value unit)", "volume_above": "volume_above(value unit)"}[op]
        try:
            words = g4reduce.parse(op if op not in ("probe",) else "probe(0, 0, 0)").describe()
        except Exception:
            words = op
        out.append({"operator": op, "written": shape, "describe": core(words, "g4reduce.Reduction.describe"),
                    "offered": refused is None, "refused": refused,
                    "takes": {"surface_mean": "face", "probe": "point_m",
                              "fraction_above": "limit", "volume_above": "limit",
                              "max": "face (optional)", "min": "face (optional)"}.get(op)})
    return {"quantity": quantity, "unit": spec.unit, "extensive": spec.extensive,
            "offered": out,
            "note": {"key": "B2.reduce.field_note", "source": "app",
                     "text": "Whether the part is solved as a field for it is the resolver's to say: "
                             "where it is not, a field question is asked in the model step."}}


def loads(session):
    """The loads that apply to the current bodies (g4interview._build_external:
    any filled body - or any body while none is filled - passing applies_when)."""
    import g4catalog
    view = session.view()
    bodies = [r for r in view.filled()] or view.regions
    out = []
    for entry in g4catalog.LOADS:
        applies = [r.name for r in bodies if g4catalog.applies(entry.applies_when, r, view)]
        if not applies:
            continue
        out.append({"id": entry.id, "label": core(entry.label, "g4catalog.Load.label"),
                    "question": core(entry.question, "g4catalog.Load.question"),
                    "quantity": entry.quantity, "unit": entry.unit, "default": entry.default,
                    "typical": [{"label": core(label, "g4catalog.Load.typical"), "value": value}
                                for label, value in entry.typical],
                    "common": bool(entry.common), "above": entry.above,
                    "above_why": core(entry.above_why, "g4catalog.Load.above_why") if entry.above_why else None,
                    "note": core(entry.note, "g4catalog.Load.note") if entry.note else None,
                    "applies_when": entry.applies_when, "bodies": applies,
                    "display_units": units.display_units(entry.unit)})
    return out


def criterion_entry(crit):
    return {"id": crit.id, "label": core(crit.label, "g4catalog.Criterion.label"),
            "quantity": crit.quantity, "compare": crit.compare, "value": crit.value,
            "unit": crit.unit, "describe": core(crit.describe(), "g4catalog.Criterion.describe"),
            "applies_to": core(crit.applies_to, "g4catalog.Criterion.applies_to") if crit.applies_to else None,
            "source": core(crit.source, "g4catalog.Criterion.source") if crit.source else None,
            "validity": core(crit.validity, "g4catalog.Criterion.validity") if crit.validity else None,
            "placeholder": "placeholder" in (crit.source or ""),
            "placeholder_says": app("B3.placeholder") if "placeholder" in (crit.source or "") else None}


def criteria(quantity):
    import g4catalog
    return [criterion_entry(c) for c in g4catalog.criteria_for(quantity)]


def rigor():
    import g4catalog
    out = []
    for key, label in g4catalog.RIGOR_LEVELS:
        head, _, tail = label.partition(" - ")
        tier = g4catalog.RIGOR_TIER.get(key)
        tier_label = dict(g4catalog.TIERS).get(tier)
        out.append({"id": key, "label": core(head, "g4catalog.RIGOR_LEVELS"),
                    "hint": core(tail, "g4catalog.RIGOR_LEVELS"),
                    "tier": tier, "tier_label": core(tier_label, "g4catalog.TIERS")})
    return out


def materials(session, query=""):
    """The ready-made library (g4molecule.MATERIALS, searched as the panel
    searches), the study's own substances, and "my materials": this
    computer's catalog (g4materials.read_catalog) and the study's table."""
    import g4materials
    import g4molecule
    import g4props
    library = []
    for entry in g4molecule.search_materials(query):
        try:
            made = entry.mixture()
            density = made.effective_density()
        except Exception:
            made, density = None, entry.density
        measured = []
        for name in entry.properties:
            try:
                value = g4props.mixture_property(name, made)
                measured.append({"name": name, "value": float(value.value), "unit": value.unit})
            except Exception:
                continue
        library.append({"id": entry.name, "name": entry.name, "category": entry.category, "phase": entry.phase,
                        "density_g_cm3": density, "density_stated": entry.density is not None,
                        "basis": entry.basis, "components": [list(c) for c in entry.components],
                        "component_ids": [c[0] for c in entry.components],
                        "note": core(entry.note, "g4molecule.Material.note") if entry.note else None,
                        "measured": measured})
    q = (query or "").strip().lower()
    substances = [{"id": name, "name": name, "formula": m.formula, "density_g_cm3": m.density, "phase": m.phase}
                  for name, m in sorted(session.spec.molecules.items())
                  if not q or q in name.lower()]
    problem = None
    try:
        catalog = g4materials.read_catalog()
        held = catalog.entries
        catalog_path = catalog.path
        found = catalog.found
    except g4materials.CatalogError as error:
        held, catalog_path, found, problem = {}, None, False, core(str(error), "g4materials.read_catalog")
    study = session.spec.materials
    mine = []
    for name in sorted(set(held) | set(study)):
        if q and q not in name.lower():
            continue
        where = "both" if name in held and name in study else ("study" if name in study else "catalog")
        entry = study.get(name) or held[name]
        users = [r.name for r in session.spec.regions.values()
                 if getattr(r, "material_name", None) == name]
        reading = _entry_reading(entry, session)
        mine.append({"id": name, "name": name, "where": where, "colour": entry.get("colour"),
                     "digest": entry.get("digest"), "used_by": users,
                     "differs": bool(name in held and name in study
                                     and held[name].get("digest") != study[name].get("digest")),
                     **reading})
    return {"library": library, "categories": list(g4molecule.material_categories()),
            "substances": substances, "mine": mine,
            "catalog": {"path": catalog_path, "found": found, "problem": problem},
            "substances_library": substances_library(query)}


def _entry_reading(entry, session):
    """A material entry's density and phase, read as the core reads a named
    material (g4regions.SystemSpec._named_material: its mixture with its own
    molecules beside the library)."""
    from . import geometry
    try:
        mixture = geometry.entry_mixture(entry, geometry._library(session.spec))
    except Exception as error:
        return {"density_g_cm3": None, "phase": None,
                "unreadable": core(f"{type(error).__name__}: {error}", "g4molecule.Mixture.from_dict")}
    try:
        density = mixture.effective_density()
    except Exception:
        density = None
    try:
        phase = mixture.dominant_phase()
    except Exception:
        phase = None
    return {"density_g_cm3": density, "density_stated": mixture.density is not None, "phase": phase}


def substances_library(query=""):
    """The library's substances (g4molecule.MOLECULES) - name, formula,
    phase, density - for a recipe's suggestions."""
    import g4molecule
    q = (query or "").strip().lower()
    out = []
    for name, molecule in g4molecule.MOLECULES.items():
        if q and q not in name.lower() and q not in molecule.formula.lower():
            continue
        out.append({"id": name, "name": name, "formula": molecule.formula, "phase": molecule.phase,
                    "density_g_cm3": molecule.density, "molar_mass_g_mol": molecule.molar_mass,
                    "enriched": molecule.is_enriched(),
                    "enrichment": molecule.enrichment_text() or None,
                    "note": core(molecule.description, "g4molecule.Molecule.description")
                    if molecule.description else None})
    return out


def materials_catalog():
    """Where this computer's materials catalog is, and what it holds - the
    file the old app's "My materials" reads and writes too
    (g4materials.catalog_path: $GEANT4APP_CATALOG, else catalog.json in
    "Geant4app materials" in the home folder)."""
    import g4materials
    import os
    path = g4materials.catalog_path()
    out = {"path": os.path.abspath(path), "exists": os.path.isfile(path),
           "chosen_by": "GEANT4APP_CATALOG" if os.environ.get(g4materials.CATALOG_VARIABLE) else "default",
           "said": core(g4materials.catalog_said(os.path.abspath(path)), "g4materials.catalog_said"),
           "shared_with_old_app": True,
           "shared_words": app("catalog.shared")}
    try:
        catalog = g4materials.read_catalog(path)
        out["entries"] = sorted(catalog.entries)
    except g4materials.CatalogError as error:
        out["entries"] = None
        out["problem"] = core(str(error), "g4materials.read_catalog")
    return out


def _readme_lines():
    """{file name: its line} from studies/README.md's table."""
    import os
    import re
    from . import core as mpcore
    path = os.path.join(mpcore.CORE or mpcore.core_path(), "studies", "README.md")
    out = {}
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                found = re.match(r"\|\s*\d+\s*\|\s*`([^`]+)`\s*\|\s*(.+?)\s*\|\s*$", line)
                if found:
                    out[found.group(1)] = found.group(2)
    except OSError:
        pass
    return out


def examples(scenes=True, check=False, check_first=0):
    """The shipped studies (studies/*.json, examples/engines/*_study.json):
    title, type, how many bodies it places, and its one line from
    studies/README.md where that has one. Read only; open one with
    study.open {copy: true}."""
    import glob
    import json
    import os
    import g4placement
    from . import core as mpcore
    root = mpcore.CORE or mpcore.core_path()
    lines = _readme_lines()
    out = []
    for group, pattern in (("studies", os.path.join(root, "studies", "*.json")),
                           ("engine examples", os.path.join(root, "examples", "engines", "*_study.json"))):
        for path in sorted(glob.glob(pattern)):
            name = os.path.basename(path)
            entry = {"path": os.path.abspath(path), "file": name, "group": group}
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError) as error:
                entry["unreadable"] = str(error)
                out.append(entry)
                continue
            geometry = (data.get("model") or {}).get("geometry") or {}
            try:
                bodies = len(g4placement.volumes(geometry))
            except Exception:
                bodies = len(g4placement.described(geometry))
            goals = data.get("goals") or []
            engines = sorted({e.get("engine") for e in data.get("engines") or [] if e.get("engine")})
            entry.update({"title": data.get("title"), "study_type": (data.get("study") or {}).get("type"),
                          "bodies": bodies, "goals": len(goals), "engines": engines,
                          "description": ({"key": None, "text": lines[name], "source": "core",
                                           "from": "studies/README.md"} if name in lines else None),
                          "first_ask": goals[0].get("ask") if goals and goals[0].get("ask") else None})
            if entry["description"] is None and entry["first_ask"]:
                # no line in studies/README.md (the engine examples): the
                # file's own sentence, as the file states it
                entry["description"] = {"key": None, "text": entry["first_ask"], "source": "study"}
            entry["description_from"] = ("studies/README.md" if name in lines else
                                         "goals[0].ask" if entry["description"] else None)
            entry.update(example_runs_here(entry["path"]) if check or len(out) < int(check_first or 0)
                         else cached_runs_here(entry["path"]))
            if scenes:
                drawn = example_scene(entry["path"])
                entry["scene"] = drawn["scene"]
                entry["scene_error"] = drawn["error"]
            out.append(entry)
    return {"examples": out, "open_with": app("examples.open_copy"),
            "scenes": app("examples.scenes") if scenes else None}


# Which study type reads each kind of `have` (g4studytypes.py l.1652:
# calibrate reads a measurement with a path; l.2279: regression reads a
# baseline). Nothing else in the core reads a `have` entry.
HAVE_READ_BY = {"measurement": ["calibrate"], "baseline": ["regression"]}


def have_kinds():
    import g4study
    out = []
    for kind, label in g4study.Have.KINDS:
        types = HAVE_READ_BY.get(kind, [])
        out.append({"id": kind, "label": core(label, "g4study.Have.KINDS"),
                    "read_by_model": bool(types), "read_by_study_types": types,
                    "status": (app("have.read_by", types=", ".join(types), count=len(types)) if types
                               else app("have.not_read"))})
    return out


def vary_kinds():
    import g4study
    return [{"id": kind, "label": core(label, "g4study.Vary.KINDS")} for kind, label in g4study.Vary.KINDS]


def vary_targets(session):
    """What a study may vary, what the person set first (the loads, the
    duration, a value stated for an open question), then the model's own
    settings (a method's parameters, an engine's settings) marked
    `internal: true` - each entry as _vary_targets gives it."""
    found = _vary_targets(session)
    for entry in found:
        entry["internal"] = entry["target"].startswith(("domains.", "engines."))
        entry["group"] = "model" if entry["internal"] else "yours"
    order = {"loads": 0, "schedule": 1, "open": 2, "domains": 3, "engines": 4}
    found.sort(key=lambda e: order.get(e["target"].split(".")[0], 5))
    return found


def _vary_targets(session):
    """What a study may vary: VaryDialog._targets (a domain's parameter, a
    number stated for an open question, schedule.t_end), and what
    g4studytypes.apply_assignment also takes - a load's value, an engine
    setting the study or its connection already sets. In plain words."""
    import g4catalog
    study = session.study
    out = []
    for domain in study.domains:
        cap = domain.cap()
        method = domain.spec()
        specs = {p.name: p for p in (method.params if method else [])}
        for name, value in domain.params.items():
            p = specs.get(name)
            out.append({"target": f"domains.{domain.capability}.params.{name}",
                        "words": core(f"{cap.label if cap else domain.capability}: "
                                      f"{p.label if p else name}", "g4catalog (capability and parameter labels)"),
                        "unit": getattr(p, "unit", ""), "value": units.jsonable(value),
                        "numeric": isinstance(value, (int, float)) and not isinstance(value, bool),
                        "from": "VaryDialog._targets"})
    for hole in study.open:
        if hole.answered() and not isinstance(hole.answer, str):
            q = g4catalog.quantity(hole.quantity)
            out.append({"target": f"open.{hole.quantity}.{hole.where}",
                        "words": core(f"the value you stated for {hole.quantity} in {hole.where}", "service"),
                        "unit": q.unit if q else "", "value": hole.answer, "numeric": True,
                        "from": "VaryDialog._targets"})
    out.append({"target": "schedule.t_end", "words": app("B4.prompt"), "unit": "s",
                "value": study.schedule.get("t_end"), "numeric": True, "from": "VaryDialog._targets"})
    for applied in study.loads:
        entry = applied.spec()
        out.append({"target": f"loads.{applied.load}",
                    "words": core(entry.label if entry else applied.load, "g4catalog.Load.label"),
                    "unit": entry.unit if entry else "", "value": applied.amount(), "numeric": True,
                    "from": "g4studytypes.apply_assignment"})
    seen = {}
    for use in study.engine_uses:
        seen[use.engine] = seen.get(use.engine, 0) + 1
    for use in study.engine_uses:
        if seen[use.engine] != 1:
            continue
        keys = set(use.params) | set(use._connection())
        for name in sorted(keys):
            if name in ("config", "where"):
                continue
            known, value = use.setting(name)
            if known and isinstance(value, (int, float)) and not isinstance(value, bool):
                out.append({"target": f"engines.{use.engine}.params.{name}",
                            "words": core(f"{use.label()}: {name}", "g4study.EngineUse.label"),
                            "unit": "", "value": value, "numeric": True,
                            "from": "g4studytypes.apply_assignment"})
    return out


# What is suggested for each study type (`suggested` kinds); every
# kind of g4study.Vary.KINDS is accepted for every type.
VARY_SUGGESTED = {"map": ["range", "list"], "sensitivity": ["range"],
                  "uncertainty": ["normal", "uniform"], "bound": ["uniform", "range"],
                  "design_point": ["range"], "optimise": ["free"], "calibrate": ["free"],
                  "converge": ["list"], "compare": ["range", "list"]}


_SCENES = {}        # path -> (mtime, scene)


def example_scene(path):
    """A shipped study's bodies in geometry.scene's shape (untinted, as
    run.scene draws a run before it is saved), read from the file without
    making it the open study; cached by the file's write time."""
    import os
    from . import peek
    from .session import absolute
    path = absolute(path)
    stamp = os.path.getmtime(path) if os.path.isfile(path) else None
    hit = _SCENES.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    found = peek.peek_one(path)
    value = {"path": path, "scene": found["scene"], "error": found["error"]}
    _SCENES[path] = (stamp, value)
    return value


_RUNS_HERE = {}     # path -> (mtime, fence mode, answer)
_RUNS_HERE_LOADED = [False]


def _check_cache_file():
    """Where example checks are kept between starts: MPSERVICE_CACHE (the
    tests' own folder), else this computer's local app data
    (Multiphysics\\cache\\example_checks.json) - never the core's folder
    nor the person's Documents."""
    import os
    from . import folders
    root = os.environ.get("MPSERVICE_CACHE") or os.path.join(folders.local_data_root(), "Multiphysics", "cache")
    return os.path.join(root, "example_checks.json")


def _load_checks():
    import json
    import os
    if _RUNS_HERE_LOADED[0]:
        return
    _RUNS_HERE_LOADED[0] = True
    path = _check_cache_file()
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict) or data.get("version") != 1:
        return
    for key, entry in (data.get("checks") or {}).items():
        try:
            _RUNS_HERE[key] = (entry["mtime"], entry["mode"], entry["answer"])
        except (KeyError, TypeError):
            continue


def _save_checks():
    import json
    import os
    path = _check_cache_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        part = path + ".part"
        with open(part, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "checks": {k: {"mtime": m, "mode": f, "answer": a}
                                                for k, (m, f, a) in _RUNS_HERE.items()}},
                      handle, ensure_ascii=False)
        os.replace(part, path)
    except OSError:
        pass


def example_runs_here(path):
    """Whether a shipped study runs on this machine as the service is set up:
    the contract's own verdict (model.contract can_run), read in a session of
    its own; cached by the file's write time and the fence mode."""
    import os
    from . import model
    from .session import Session, absolute
    path = absolute(path)
    stamp = os.path.getmtime(path) if os.path.isfile(path) else None
    mode = mpcore_mode()
    _load_checks()
    hit = _RUNS_HERE.get(path)
    if hit and hit[0] == stamp and hit[1] == mode:
        return hit[2]
    try:
        held = Session().open(path, copy=True)
        if not held.resolved:
            model.resolve(held)
        can = model.contract(held)["can_run"]
        state = can["state"]
        reasons = can.get("blocked_here") or can.get("problems") or can.get("unavailable") or []
        answer = {"runs_here": state == "ready", "state": state,
                  "why": None if state == "ready" else (reasons[0] if reasons else can.get("text")),
                  "reasons": reasons}
        answer.update(_example_kind(held, can, mode))
    except Exception as error:
        answer = {"runs_here": None, "state": None,
                  "why": core(f"{type(error).__name__}: {error}", "model.contract"), "reasons": []}
    _RUNS_HERE[path] = (stamp, mode, units.jsonable(answer))
    _save_checks()
    return _RUNS_HERE[path][2]


def _example_kind(held, can, mode):
    """Which of the not-ready cases this is, keyed: an engine this machine
    has that the fence keeps off (the same study's contract, worked out
    again with engines that run on this machine allowed, is ready: the
    switch is service.set_settings {fence: "native"}), an engine it lacks
    (that contract is still not ready), or a model that does not compute
    what a goal asks."""
    from . import core as mpcore
    from . import model
    state = can["state"]
    if state == "ready":
        return {"kind": "ready", "kind_words": app("examples.kind.ready"), "switch": None}
    engines = [r for r in can.get("blocked_here") or [] if r.get("key") == "C4.blocked.engine"]
    if state == "sound_but_machine_missing" or (not engines and state != "not_yet"):
        return {"kind": "missing", "kind_words": app("examples.kind.missing"), "switch": None}
    if not engines:
        return {"kind": "not_wired", "kind_words": app("examples.kind.not_wired"), "switch": None}
    if mode != "all":
        return {"kind": "missing", "kind_words": app("examples.kind.missing"), "switch": None}
    saved = (mpcore.SETTINGS.get("fence_mode"), mpcore.SETTINGS.get("fence"))
    mpcore.SETTINGS["fence_mode"], mpcore.SETTINGS["fence"] = "native", True
    try:
        held.last_plan = None
        native = model.contract(held)["can_run"]
    except Exception:
        native = {"state": None}
    finally:
        mpcore.SETTINGS["fence_mode"], mpcore.SETTINGS["fence"] = saved
        held.last_plan = None
    if native.get("state") == "ready":
        return {"kind": "switch_on", "kind_words": app("examples.kind.switch_on"),
                "switch": {"method": "service.set_settings", "params": {"fence": "native"}}}
    return {"kind": "missing", "kind_words": app("examples.kind.missing"), "switch": None,
            "with_engines_on": {"state": native.get("state"),
                                "reasons": native.get("blocked_here") or native.get("unavailable") or []}}


def mpcore_mode():
    from . import core as mpcore
    return mpcore.fence_mode() if mpcore.fence_enabled() else "off"


def cached_runs_here(path):
    import os
    _load_checks()
    hit = _RUNS_HERE.get(path)
    stamp = os.path.getmtime(path) if os.path.isfile(path) else None
    if hit and hit[0] == stamp and hit[1] == mpcore_mode():
        return hit[2]
    return {"runs_here": None, "state": None, "why": app("examples.not_checked"), "reasons": [],
            "kind": None, "kind_words": None, "switch": None}
