"""
assistant.apply: the one guarded entry every tool call a model makes goes
through (the four locks), whoever calls it: the app for its
panel, a headless evaluation runner for the set. The locks live here, not in
the helper process that runs the model and not in the app.

    assistant.apply {tool, input, text, turn?, dry_run?, reply?}

  1. closed lists: `tool` is a name `assistant.tools` lists, `input` is
     checked against that tool's generated schema (strict: a key it does not
     declare, a wrong type, an id not in an enum is refused);
  2. every value an edit writes has a source (stated / catalogue /
     proposed): a stated number must read, with its unit, from the person's
     words the model quotes (`assistant.check_stated`), a stated material
     must be named by them (`assistant.check_material`), a stated word must
     at least quote them; a catalogue value must equal the named entry's; a
     proposal is refused where the field is asked, never proposed;
  3. a proposal is written as `proposed` (visible, counted until the person
     confirms it: the marks of assistant.py);
  4. never the study's title or a goal's question; a part is removed only by
     the person (the assistant shows it with dry_run).

`text` is everything the person has written in the conversation so far: it
is read by the checks and dropped with the call. It is never kept, never
logged, never put in an answer (a refusal says only the quote the model
itself gave).
"""

import re

from . import assistant as A, core, units
from .session import ServiceError
from .texts import app

# the closed list of refusal codes (protocol_assistant.md "assistant.apply")
# (named as the helper's adapter names them, mphelper/host/service_tools.py, so nothing is renamed twice)
CODES = ("lock.call.bad", "lock.tool.unknown", "lock.param.unknown", "lock.param.missing", "lock.param.type",
         "lock.param.enum", "lock.param.unit", "lock.id.unknown", "lock.source.missing", "lock.stated.no_quote",
         "lock.stated.not_quoted", "lock.stated.core_reader", "lock.stated.unread", "lock.stated.differs",
         "lock.catalogue.unknown", "lock.catalogue.differs", "lock.catalogue.none", "lock.proposed.not_allowed",
         "lock.material.ask", "assistant.never.sentence", "lock.remove.confirm", "lock.turn.unknown",
         "lock.ask.refused", "card.refused")

CONTROL = ("source", "sources", "quotes", "catalogue", "open", "dry_run")
ADDRESS = ("part", "effect", "goal", "row", "between", "all_instances", "step")
UNIT_KEYS = ("unit", "pos_unit", "time_unit", "value_unit")
READS = ("thought.digest", "study.checkup", "catalog.search", "assistant.check_stated", "assistant.check_material")
# a model setting no number may be proposed for (the third lock)
NEVER_PARAMS = ("h", "mesh_size")
RADIUS = r"yariçap|radius|radii"
DIAMETER = r"(?<!yari)çap|diameter|bore|ø|⌀"
# a recipe's substances in the person's words beside the library's own aliases (assistant.ALIASES)
SUBSTANCE_WORDS = {"Ethanol": ("ethanol", "etanol"), "Alumina": ("alumina", "alümina", "alüminyum oksit"),
                   "Graphite": ("graphite", "grafit"), "Copper": ("copper", "bakır"), "Silica": ("silica", "silika"),
                   "Water": ("water", "su"), "Lithium": ("lithium", "lityum"), "Iron": ("iron", "demir")}
MOLE_WORDS = r"(?<!\w)(mol\w*|molar)(?!\w)"
MASS_WORDS = r"(?<!\w)(kütle\w*|mass|ağırlık\w*|wt)(?!\w)"


class Refused(Exception):
    def __init__(self, code, field=None, quote=None, key=None, text=None, **args):
        super().__init__(code)
        assert code in CODES, code
        self.code, self.field, self.quote, self.key, self.text, self.args_ = code, field, quote, key, text, args

    def as_dict(self):
        key = self.key or "assistant.apply." + self.code.split("lock.", 1)[-1]
        text = self.text
        if text is None:
            values = dict(self.args_)
            values.setdefault("field", self.field or "input")
            if self.quote is not None:
                values.setdefault("quote", self.quote)
            text = app(key, **{k: ("" if v is None else v) for k, v in values.items()})
        out = {"code": self.code, "text_key": key, "text": text}
        if self.field is not None:
            out["field"] = self.field
        if self.quote is not None:
            out["quote"] = self.quote
        for name in ("why", "candidates", "row_code"):
            if self.args_.get(name) is not None:
                out[name] = self.args_[name]
        return out


# ---------------------------------------------------------------------------
# lock 1: the generated schema, strictly
# ---------------------------------------------------------------------------

def _is(kind, value):
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, {"object": dict, "array": list, "string": str, "boolean": bool,
                              "null": type(None)}[kind])


def _join(path, name):
    return f"{path}.{name}" if path else str(name)


def _short(value):
    text = str(value)
    return text if len(text) <= 60 else text[:57] + "..."


def validate(schema, value, path=""):
    if not isinstance(schema, dict) or not schema:
        return
    kinds = schema.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if not any(_is(k, value) for k in kinds):
            raise Refused("lock.param.type", field=path or "input", expected=" or ".join(kinds))
    if "enum" in schema and value not in schema["enum"]:
        raise Refused("lock.param.enum", field=path or "input", value=_short(value))
    if isinstance(value, dict):
        props = schema.get("properties") or {}
        for name in schema.get("required") or ():
            if name not in value:
                raise Refused("lock.param.missing", field=_join(path, name))
        extra = schema.get("additionalProperties", True)
        for name, inner in value.items():
            if name in props:
                validate(props[name], inner, _join(path, name))
            elif extra is False:
                raise Refused("lock.param.unknown", field=_join(path, name))
            elif isinstance(extra, dict):
                validate(extra, inner, _join(path, name))
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, inner in enumerate(value):
            validate(schema["items"], inner, _join(path, i))


# ---------------------------------------------------------------------------
# the values an edit writes ("slots") and where their grounding is
# ---------------------------------------------------------------------------

def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _key(path):
    return next((p for p in reversed(path) if not p.isdigit()), path[-1])


def slots(tool, inp):
    """Every value the edit writes, by parameter path: numbers (a {value,
    unit} or a bare number), a part's size and centre (one value of several
    numbers), a material choice, a table, a solver's verbatim text, and
    words (a string, or a list of strings)."""
    out = []

    def add(form, path, value, **extra):
        out.append(dict(form=form, path=".".join(path), key=_key(path), value=value, **extra))

    def walk(path, value, parent):
        key = path[-1]
        if value is None or isinstance(value, bool):
            return
        if tool in A.DRAFT_TOOLS and key in ("on", "centred_on"):
            return              # which step and face: the service works the place out (partsteps._placed)
        if tool in A.DRAFT_TOOLS and key == "pattern" and isinstance(value, dict):
            # the copies' places are worked out; how many, and a pitch, are the person's numbers, quoted
            if value.get("count") is not None:
                add("number", path + ("count",), value["count"], unit=None, bare=True)
            if isinstance(value.get("pitch"), dict):
                add("number", path + ("pitch",), value["pitch"].get("value"), unit=value["pitch"].get("unit"),
                    whole=value["pitch"])
            return
        if tool == "part.add_combined" and key in ("on", "centred_on", "through"):
            return              # a rule the service works out (cadpart._resolve): which piece and face, no value
        if tool == "part.add_combined" and key == "spread" and isinstance(value, dict):
            # the copies' places are worked out; how many is the person's number, quoted
            return add("number", path + ("count",), value.get("count"), unit=None, bare=True)
        if key == "size" and isinstance(value, dict):
            return add("size", path, value, unit=parent.get("unit") or "cm")
        if key == "position" and isinstance(value, dict):
            return add("position", path, value, unit=parent.get("pos_unit") or parent.get("unit") or "cm")
        if key in ("choice", "material") and isinstance(value, dict):
            return add("material", path, value)
        if path[:2] == ("time", "points"):
            return add("table", path, value)
        if key in ("formulas", "path") and tool.startswith("solver."):
            return add("verbatim", path, value)
        if isinstance(value, dict) and _num(value.get("value")):
            return add("number", path, value["value"], unit=value.get("unit"), whole=value)
        if isinstance(value, dict) and value.get("against") is not None:
            return add("word", path + ("against",), value["against"])
        if isinstance(value, dict):
            for name, inner in value.items():
                if name not in UNIT_KEYS and not (path == ("params",) and name.endswith("_unit")):
                    walk(path + (name,), inner, value)
            return
        if isinstance(value, list):
            if all(isinstance(v, str) for v in value):
                return add("word", path, value)
            for i, inner in enumerate(value):
                walk(path + (str(i),), inner, parent)       # a list's numbers take the unit beside the list
            return
        if _num(value):
            # a bare number's unit: `<name>_unit` beside it (a method's settings), else the `unit` beside it
            unit = parent.get(f"{key}_unit") if f"{key}_unit" in parent else parent.get("unit")
            return add("number", path, value, unit=unit, bare=True)
        if isinstance(value, str):
            return add("word", path, value)

    for name, value in inp.items():
        if name in CONTROL or name in ADDRESS or name in UNIT_KEYS:
            continue
        if tool == "part.material" and name == "parts":
            continue            # the parts named: which rows, not a value
        if tool == "part.property" and name == "name":
            continue            # which property: the field, not a value
        walk((name,), value, inp)
    if tool == "part.property":
        for slot in out:
            if slot["path"] == "value":
                slot["aliases"] = (f"property:{inp.get('name')}", str(inp.get("name")))
    return out


def _names(slot):
    """The names a slot answers to beside its parameter path: its field id,
    the field it writes (assistant.GIVEN), and its own aliases."""
    return (slot["key"],) + tuple(A.GIVEN.get(slot["key"], ())) + tuple(slot.get("aliases", ()))


def _map_key(key):
    """A key of `sources`/`quotes`/`catalogue`: a parameter path, a field id,
    or a field path ("part:A/size", "part:A/property:density") read as its
    field id."""
    key = str(key)
    if "/" in key:
        key = key.rsplit("/", 1)[-1]
    return key


def _lookup(mapping, slot, star=True):
    """A slot's entry in a {key: x} map: its own path, the nearest enclosing
    path, its field id (or the field it writes, or a field path ending in
    it), then "*" (every field of the edit)."""
    if not isinstance(mapping, dict):
        return None
    keyed = {}
    for key, value in mapping.items():
        keyed.setdefault(str(key), value)
        keyed.setdefault(_map_key(key), value)
        if ":" in _map_key(key):
            keyed.setdefault(_map_key(key).split(":", 1)[1], value)
    parts = slot["path"].split(".")
    for n in range(len(parts), 0, -1):
        hit = keyed.get(".".join(parts[:n]))
        if hit is not None:
            return hit
    for n in range(1, len(parts) - 1):
        # a path below a parameter, from the field id on: "size.x" for "changes.size.x"
        hit = keyed.get(".".join(parts[n:]))
        if hit is not None:
            return hit
    for name in _names(slot):
        if keyed.get(name) is not None:
            return keyed[name]
    return keyed.get("*") if star else None


def _check_maps(inp, found):
    for name in ("sources", "quotes", "catalogue"):
        for raw in (inp.get(name) or {}):
            key = _map_key(raw)
            keys = {key, key.split(":", 1)[-1]}
            ok = raw == "*" or any(s["path"] in keys or any(s["path"].startswith(k + ".") for k in keys)
                                   or keys & set(_names(s))
                                   or any(k.startswith(n + ".") for k in keys for n in (s["path"], s["key"]))
                                   for s in found)
            if not ok:
                raise Refused("lock.param.unknown", field=f"{name}.{raw}")


# ---------------------------------------------------------------------------
# what reader a number takes, and whether it may be proposed
# ---------------------------------------------------------------------------

def _effect(session, effect_id):
    return next((e for e in session.effects or [] if e.get("id") == effect_id), None)


def _amount_policy(effect, name):
    """(reader kind, may be proposed) for an effect's amount."""
    from . import effects as fx
    if name == "surroundings":
        return "temperature", True          # the catalogue's ambient 293.15 K (g4catalog l.2713)
    if name in ("temperature", "inlet"):
        return "temperature", False
    if name == "h":
        return "W/m2/K", False              # never proposed (the third lock)
    if name == "cp":
        return "J/kg/K", False              # the default is water's: another fluid's number
    if name == "hydraulic_diameter":
        return "length", False
    if name in ("flow_area", "fluid_conductivity", "viscosity"):
        return {"flow_area": "m2", "fluid_conductivity": "W/m/K", "viscosity": "Pa s"}[name], False
    if effect is not None and name == fx.main_amount_name(effect) and fx.load_of(effect):
        return "load:" + fx.load_of(effect), True          # a load with a catalogue default
    return "", False


# settings the catalogue declares with no unit whose number the core reads in an SI unit
SI_UNITS = {("trips", "limit"): lambda params: "K" if (params or {}).get("watch", "temperature") == "temperature"
            else ""}


def _param_unit(capability, name, params=None):
    if (capability, name) in SI_UNITS:
        return SI_UNITS[(capability, name)](params)
    import g4catalog
    try:
        cap = g4catalog.capability(capability)
    except Exception:
        cap = None
    for method in (cap.methods if cap is not None else ()):
        for p in method.params:
            if p.name == name:
                return p.unit or ""
    return None


def policy(session, tool, slot, inp):
    """(reader kind for assistant.check_stated, may be proposed or taken from
    the catalogue). Sizes, places, times, durations, limits, densities,
    resistances, film coefficients: asked, never proposed."""
    path = slot["path"].split(".")
    key, head = slot["key"], path[0]
    if tool == "part.add_combined" or tool in A.DRAFT_TOOLS:
        if key in ("x", "y", "z", "length", "outer_diameter", "inner_diameter", "pitch", "w", "h", "d", "width",
                   "r") or key in ("x-", "x+", "y-", "y+", "z-", "z+"):
            return "length", False          # a piece's size or place: asked, never proposed
        return "", False                    # a count of copies: the person's number
    if tool in ("part.add", "part.edit"):
        if key == "temperature":
            return "temperature", True      # the card's 20 C start, a visible default
        if key in ("inner", "thickness", "thicknesses", "gap", "x", "y", "z", "length", "outer_diameter",
                   "inner_diameter"):
            return "length", False
        return "", False
    if tool == "part.add_layer":
        return "length", False
    if tool == "part.property":
        return ("g/cm3" if inp.get("name") == "density" else slot.get("unit") or ""), False
    if tool == "contact.set":
        return "m2K/W", False
    if tool == "effect.set":
        effect = _effect(session, inp.get("effect"))
        if head == "amounts":
            return _amount_policy(effect, path[1])
        if head == "time":
            if key == "outside":
                from . import effects as fx
                load = fx.load_of(effect) if effect is not None else None
                return ("load:" + load if load else ""), True   # the load's catalogue default (0 W)
            return {"start": "time.start", "lasts": "time.lasts"}.get(key, "time"), False
        return "", False
    if tool == "study.set_kind":
        return ("time" if key == "duration" else ""), False
    if tool == "goal.set" and head == "limit":
        unit = str(slot.get("unit") or "")
        return ("temperature" if unit in ("C", "K", "°C") else unit), False
    if tool in ("phenomenon.add", "phenomenon.set") and head == "params":
        capability = inp.get("capability") or str(inp.get("row") or "").split(":", 1)[-1].split("@")[0].split("#")[0]
        unit = _param_unit(capability, key, inp.get("params"))
        kind = {"K": "temperature", "m": "length", "s": "time"}.get(unit or "", unit if unit is not None else "")
        return kind or (slot.get("unit") or ""), key not in NEVER_PARAMS
    if tool == "link.set":
        return "", True                     # the core's coupling defaults (modelcard.COUPLING_DEFAULTS)
    return "", False


# ---------------------------------------------------------------------------
# lock 2: the checks
# ---------------------------------------------------------------------------

def _not_quoted(why, field, quote):
    if why == "core_reader":
        raise Refused("lock.stated.core_reader", field=field, quote=quote)
    raise Refused("lock.stated.not_quoted", field=field, quote=quote)


def _judge(result, field, quote):
    if not result["quoted"]:
        _not_quoted(result.get("why"), field, quote)
    if result["matches"]:
        return
    if result.get("read") is None:
        raise Refused("lock.stated.unread", field=field, quote=quote, why=result.get("why") or "unreadable")
    raise Refused("lock.stated.differs", field=field, quote=quote, why=result.get("why") or "differs")


def _quote(inp, slot, field=None):
    """The person's words for a slot (or one dimension of it: `field`):
    `quotes` by its path, the nearest enclosing path, its field id, "*"."""
    if field is None:
        q = _lookup(inp.get("quotes"), slot)
    else:
        q = _lookup(inp.get("quotes"), dict(slot, path=field, key=_key(field.split("."))), star=False)
        if q is None:
            q = _lookup(inp.get("quotes"), slot)
    return q if isinstance(q, str) and q.strip() else None


def _need_quote(inp, slot, text, field=None):
    q = _quote(inp, slot, field)
    if q is None:
        raise Refused("lock.stated.no_quote", field=field or slot["path"])
    is_in, why = A.quoted(q, text)
    if not is_in:
        _not_quoted(why, field or slot["path"], q)
    return q


def _turkish(text):
    import g4autofill
    with core.core_call():
        return bool(g4autofill.reads_as_turkish(text))


def numbers_in(quote, turkish):
    """Every number the quote writes, in order; one with a grouping mark is
    None (not read: "3.200", "1,500")."""
    out = []
    for m in re.finditer(r"(?<![\w.,])(\d+(?:[.,]\d+)*)(?!\d)", quote):
        s = m.group(1)
        if turkish and re.fullmatch(r"\d+(,\d+)?", s):
            out.append(float(s.replace(",", ".")))
        elif not turkish and re.fullmatch(r"\d+(\.\d+)?", s):
            out.append(float(s))
        else:
            out.append(None)
    return out


def _same(a, b):
    return a is not None and b is not None and abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(b)))


def _named(words, quote):
    folded = A._fold(quote)
    return any(re.search(r"(?<![\w-])" + re.escape(A._fold(w)) + r"(?:'?[a-zçğıöşü]{0,5})?(?![\w])", folded)
               for w in words if w)


def _named_alone(words, quote, text):
    """None when the quote names the substance by a whole word that is not
    the modifier of another noun ("lityum hücre" is a cell, not lithium;
    "lityumdan", "made of lithium" are lithium), else why not (the rule of
    assistant.check_material, for a substance the library does not list)."""
    whole, folded = A._fold(text), A._fold(quote)
    at = whole.find(folded)
    for w in words:
        m = re.search(r"(?<![\w-])" + re.escape(A._fold(w)) + r"(?P<s>'?[a-zçğıöşü]{0,5})?(?![\w])", folded)
        if not m:
            continue
        start, end = (at + m.start(), at + m.end()) if at >= 0 else (m.start(), m.end())
        hay = whole if at >= 0 else folded
        after, before = hay[end:].lstrip(), hay[:start].rstrip()
        made_of = bool(re.fullmatch(r"'?(den|dan|ten|tan)", m.group("s") or "")) or bool(
            re.search(r"\b(made of|of)$", before)) or after.startswith(A.MADE_OF_AFTER)
        first = re.match(r"[a-zçğıöşü]+", after or "")
        if hay[end:end + 1] == "-" or (not made_of and first and first.group(0) not in A.CONNECTORS):
            return "modifier"
        return None
    return "not_named"


def check_number(session, tool, inp, slot, source, text):
    kind, may = policy(session, tool, slot, inp)
    field = slot["path"]
    if source == "proposed":
        if not may:
            raise Refused("lock.proposed.not_allowed", field=field, why="asked")
        q = _quote(inp, slot)
        if q is not None and slot["form"] == "number":
            read = A.check_stated(text, q, slot["value"], slot.get("unit"), kind)
            if read.get("why") in ("grouping", "approximate") or None in numbers_in(q, _turkish(text)):
                # a number the person wrote two ways a thousand apart is confirmed by asking
                raise Refused("lock.proposed.not_allowed", field=field, quote=q, why=read["why"])
        return
    if source == "catalogue":
        if not may or slot["form"] != "number":
            raise Refused("lock.catalogue.none", field=field)
        ref = _lookup(inp.get("catalogue"), slot)
        if not ref:
            raise Refused("lock.catalogue.unknown", field=field, ref="(none)")
        own = _catalogue_for(session, tool, slot, inp)
        if own is None or not (str(ref) == own or str(ref).startswith(own + "/")
                               or (own.endswith("/") and str(ref).startswith(own) and
                                   str(ref).endswith("/" + slot["key"]))):
            # the entry must be this field's own: catalogue is never a way around the quote
            raise Refused("lock.catalogue.none", field=field)
        value, unit = catalogue_value(ref)
        given = _in_unit(slot["value"], slot.get("unit"), unit)
        if not _same(given, value):
            raise Refused("lock.catalogue.differs", field=field, ref=ref)
        return
    # stated
    if slot["form"] == "size":
        return _check_size(session, inp, slot, text)
    if slot["form"] == "position":
        for axis, value in slot["value"].items():
            sub = f"{field}.{axis}"
            q = _need_quote(inp, slot, text, sub)
            if _num(value) and value != 0:       # 0 is the frame's own centre ("both centred")
                _judge(A.check_stated(text, q, value, slot["unit"], "length"), sub, q)
        return
    if slot["form"] == "table":
        q = _need_quote(inp, slot, text)
        flat = [v for row in slot["value"] for v in (row if isinstance(row, list) else [row])]
        if [float(v) if _num(v) else None for v in flat] != numbers_in(q, _turkish(text)):
            raise Refused("lock.stated.differs", field=field, quote=q, why="table")
        return
    q = _need_quote(inp, slot, text)
    if tool in A.DRAFT_TOOLS and _in_pair(text, q, slot["value"], slot.get("unit")):
        return              # "56 × 16 mm": a drawn shape's two sides, each in the unit after them
    _judge(A.check_stated(text, q, slot["value"], slot.get("unit"), kind), field, q)


PAIR = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m)(?![a-zA-Zçğıöşü])")


def _in_pair(text, quote, value, unit):
    """Whether the quote, found in the text, writes `value` `unit` as one of a pair of lengths that share the unit
    after them ("56 × 16 mm"), as a drawn rectangle's or slot's sides are said. Nothing else is read here."""
    if not _num(value) or not unit or not A.quoted(quote, text)[0]:
        return False
    for m in PAIR.finditer(quote):
        for g in (1, 2):
            said = float(m.group(g).replace(",", "."))
            got = _in_unit(value, unit, m.group(3))
            if got is not None and _same(got, said):
                return True
    return False


def _check_size(session, inp, slot, text):
    field = slot["path"]
    dims = {k: v for k, v in slot["value"].items() if _num(v)}
    shape = inp.get("shape") or (inp.get("changes") or {}).get("shape")
    if shape is None and inp.get("part"):
        from . import geometry
        shape = next((b.get("shape") for b in geometry.scene(session)["bodies"] if b["name"] == inp["part"]), None)
    # sources by dimension ("size.x": stated beside "size.y" asked): a size is never proposed, so every
    # dimension written is stated; a dimension the person did not give is left out of the edit and asked
    for dim in dims:
        own = _lookup(inp.get("sources"), dict(slot, path=f"{field}.{dim}", key=dim), star=False)
        if own == "proposed":
            raise Refused("lock.proposed.not_allowed", field=f"{field}.{dim}", why="asked")
        if own == "catalogue":
            raise Refused("lock.catalogue.none", field=f"{field}.{dim}")
    whole = _quote(inp, slot)
    if whole is not None and (shape in (None, "box")) and set(dims) == {"x", "y", "z"}:
        read = A.check_stated(text, whole, dims, slot["unit"], "size")
        if not read["quoted"]:
            _not_quoted(read.get("why"), field, whole)
        if read["matches"]:
            return
        if read.get("read") is not None:
            raise Refused("lock.stated.differs", field=field, quote=whole, why="size")
    for dim, value in dims.items():
        sub = f"{field}.{dim}"
        if dim == "inner_diameter" and value == 0:
            continue            # a solid part: no bore is no number
        q = _need_quote(inp, slot, text, sub)
        if dim.endswith("diameter") and re.search(RADIUS, A._fold(q)) and not re.search(DIAMETER, A._fold(q)):
            # the person said a radius: the diameter is twice what reads; the radius itself in a diameter is wrong
            half = A.check_stated(text, q, value / 2.0, slot["unit"], "length")
            if half["matches"]:
                continue
            if A.check_stated(text, q, value, slot["unit"], "length")["matches"]:
                raise Refused("lock.stated.differs", field=sub, quote=q, why="radius")
            _judge(half, sub, q)
            continue
        _judge(A.check_stated(text, q, value, slot["unit"], "length"), sub, q)


def _catalogue_for(session, tool, slot, inp):
    """The catalogue entry (or its prefix) a field may take its value from:
    an effect's main amount and its outside, its own load; a method's
    setting, that setting of that capability; the loop's settings, the
    core's. Anything else: none (a start temperature is a card default,
    proposed; a surroundings is proposed)."""
    from . import effects as fx
    path = slot["path"].split(".")
    if tool == "effect.set":
        effect = _effect(session, inp.get("effect"))
        load = fx.load_of(effect) if effect is not None else None
        if load and ((path[0] == "amounts" and path[1] == fx.main_amount_name(effect)) or path[-1] == "outside"):
            return f"load:{load}"
        return None
    if tool in ("phenomenon.add", "phenomenon.set") and path[0] == "params":
        capability = inp.get("capability") or str(inp.get("row") or "").split(":", 1)[-1].split("@")[0].split("#")[0]
        return f"param:{capability}/"
    if tool == "link.set":
        return f"coupling:{slot['key']}"
    return None


def catalogue_value(ref):
    """(value, catalogue unit) of a catalogue entry: load:<id> (its default),
    load:<id>/typical/<n>, param:<capability>/<method>/<name> (the
    setting's default), coupling:<iters|tol|relax>."""
    import g4catalog
    from . import modelcard
    head, _, rest = str(ref).partition(":")
    try:
        if head == "load":
            load_id, _, typical = rest.partition("/typical/")
            entry = g4catalog.load(load_id)
            if entry is None:
                raise KeyError(load_id)
            value = entry.typical[int(typical)][1] if typical else entry.default
            return float(value), entry.unit
        if head == "param":
            cap, method, name = rest.split("/")
            found = g4catalog.capability(cap).method(method)
            p = next(p for p in found.params if p.name == name)
            return float(p.default), p.unit or ""
        if head == "coupling":
            return float(modelcard.COUPLING_DEFAULTS[f"coupling_{rest}"]), ""
    except Exception:
        pass
    raise Refused("lock.catalogue.unknown", field=None, ref=str(ref))


def _in_unit(value, unit, target):
    try:
        if target == "K":
            return units.to_kelvin(value, unit or "K")
        if unit and target and unit != target:
            return units.to_catalogue(value, unit, target)
        return float(value)
    except Exception:
        return None


def check_material(session, inp, slot, source, text):
    field, choice = slot["path"], slot["value"]
    kind, name = choice.get("source"), choice.get("name")
    if kind == "starter":
        # offered among the candidates; the person picks it (density then waits)
        raise Refused("lock.material.ask", field=field, why="starter")
    if source == "catalogue":
        raise Refused("lock.catalogue.none", field=field)
    if kind == "library" and name not in A._library_names():
        raise Refused("lock.id.unknown", field=f"{field}.name", value=_short(name))
    if kind == "substance":
        from . import catalog_api
        if name not in {s["name"] for s in catalog_api.substances_library("")}:
            raise Refused("lock.id.unknown", field=f"{field}.name", value=_short(name))
    if kind == "empty":
        if source == "stated":
            _need_quote(inp, slot, text)
        return
    if source == "proposed":
        if kind != "library":
            raise Refused("lock.material.ask", field=field, why="not_in_library")
        q = _quote(inp, slot)
        if q is None:
            raise Refused("lock.material.ask", field=field, why="no_quote")
        found = A.check_material(text, q, name)
        if not found["quoted"]:
            _not_quoted(found.get("why"), field, q)
        library = [c for c in found["candidates"] if not str(c).startswith("starter:")]
        if not ((found["status"] == "stated" and found["material_id"] == name) or library == [name]):
            raise Refused("lock.material.ask", field=field, quote=q, why=found["why"] or "differs", candidates=library)
        return
    q = _need_quote(inp, slot, text)
    if kind == "library":
        found = A.check_material(text, q, name)
        if found["status"] != "stated" or found["material_id"] != name:
            raise Refused("lock.material.ask", field=field, quote=q, why=found["why"] or "differs",
                          candidates=[c for c in found["candidates"] if not str(c).startswith("starter:")])
        return
    if kind in ("substance", "mine"):
        words = (name,) + SUBSTANCE_WORDS.get(name, ()) + tuple(A.ALIASES.get(name, ()))
        why = _named_alone(words, q, text)
        if why:
            raise Refused("lock.material.ask", field=field, quote=q, why=why)
        return
    if kind == "custom":
        _check_recipe(choice, field, q, text)


def _check_recipe(choice, field, q, text):
    """A recipe the person wrote: every amount reads from the quote, in order,
    every substance is named there, and the basis (mole or mass) is said."""
    rows = []
    for c in choice.get("components") or []:
        if isinstance(c, (list, tuple)) and len(c) >= 2:
            rows.append((str(c[0]), c[1]))
        elif isinstance(c, dict):
            rows.append((str(c.get("name")), c.get("amount", c.get("value"))))
        else:
            raise Refused("lock.stated.differs", field=f"{field}.components", quote=q, why="recipe")
    amounts = numbers_in(q, _turkish(text))
    if len(amounts) != len(rows) or not all(_num(v) and _same(v, a) for (_n, v), a in zip(rows, amounts)):
        raise Refused("lock.stated.differs", field=f"{field}.components", quote=q, why="recipe_amounts")
    for substance, _v in rows:
        words = (substance,) + SUBSTANCE_WORDS.get(substance, ()) + tuple(A.ALIASES.get(substance, ()))
        if not _named(words, q):
            raise Refused("lock.stated.differs", field=f"{field}.components", quote=q, why="recipe_names")
    folded = A._fold(q)
    said = "mole" if re.search(MOLE_WORDS, folded) else "mass" if re.search(MASS_WORDS, folded) else None
    if said is None:
        raise Refused("lock.stated.unread", field=f"{field}.basis", quote=q, why="basis")
    if (choice.get("basis") or "mole") != said:
        raise Refused("lock.stated.differs", field=f"{field}.basis", quote=q, why="basis")
    if choice.get("density") is not None:
        _judge(A.check_stated(text, q, choice["density"], "g/cm3", "g/cm3"), f"{field}.density", q)


def check_word(inp, slot, source, text):
    """The source a word is written with: stated only with the person's
    words quoted (and found); a word sent as stated with no quote is the
    assistant's (proposed), never the person's own."""
    field = slot["path"]
    if source == "catalogue":
        raise Refused("lock.catalogue.none", field=field)
    if source == "stated" and _quote(inp, slot) is None:
        source = "proposed"
    if source == "proposed":
        if field.endswith("limit.against"):
            raise Refused("lock.proposed.not_allowed", field=field, why="asked")    # a limit is the person's
        return "proposed"
    _need_quote(inp, slot, text)
    return "stated"


def check_verbatim(slot, source, text):
    field = slot["path"]
    if source != "stated":
        raise Refused("lock.proposed.not_allowed", field=field, why="verbatim")     # a path or a formula is never guessed
    values = slot["value"].values() if isinstance(slot["value"], dict) else [slot["value"]]
    for v in values:
        is_in, why = A.quoted(str(v), text)
        if not is_in:
            _not_quoted(why, field, _short(v))


def ground(session, tool, inp, text):
    """Every slot's source, checked; refuses at the first value that fails.
    Returns {field id: source} for the edit's own `sources`."""
    found = slots(tool, inp)
    _check_maps(inp, found)
    fields = {}
    for slot in found:
        source = _lookup(inp.get("sources"), slot) or inp.get("source")
        if source is None and slot["form"] == "size":
            # sources by dimension only ("size.x": stated beside "size.y" asked)
            dims = [_lookup(inp.get("sources"), dict(slot, path=f"{slot['path']}.{d}", key=d), star=False)
                    for d in slot["value"]]
            if dims and None not in dims:
                source = next((x for x in dims if x != "stated"), "stated")
        if source is None and slot["form"] == "word":
            # a word with no source (a part's name, a quantity) is the assistant's, never the person's own
            source = "proposed"
        if source is None:
            raise Refused("lock.source.missing", field=slot["path"])
        if source not in A.EDIT_SOURCES:
            raise Refused("lock.param.enum", field=slot["path"], value=_short(source))
        if slot["form"] == "material":
            check_material(session, inp, slot, source, text)
        elif slot["form"] == "word":
            source = check_word(inp, slot, source, text)
        elif slot["form"] == "verbatim":
            check_verbatim(slot, source, text)
        else:
            check_number(session, tool, inp, slot, source, text)
        slot["source"] = source
        if tool == "part.add_combined" or tool in A.DRAFT_TOOLS:
            # a piece's values are fields of their own ("with.0.size", "op"): never the made part's own shape
            # or size, which OpenCASCADE gives (thoughtedit.part_add_combined marks them by these paths)
            fields.setdefault(slot["path"], source)
            continue
        # the field ids it writes; a list of parts writes only "parts" (GIVEN's "material" is part.material's,
        # and would mark a material the edit did not touch)
        for name in (slot["key"],) + (() if slot["key"] == "parts" else tuple(A.GIVEN.get(slot["key"], ()))):
            fields.setdefault(name, source)
    return found, fields


# ---------------------------------------------------------------------------
# the entry
# ---------------------------------------------------------------------------

def _weakest(found, given):
    if given:
        return given
    kinds = {s["source"] for s in found}
    return next((k for k in ("proposed", "catalogue", "stated") if k in kinds), None)


def apply(service, tool, inp, text, turn=None, dry_run=False, reply=False):
    session = service.session
    out = {"ok": False, "tool": tool, "refused": None, "digest": None, "marks": {}, "dry_run": bool(dry_run)}
    try:
        if not isinstance(tool, str) or not isinstance(text, str) or (inp is not None and not isinstance(inp, dict)):
            raise Refused("lock.call.bad")
        inp = dict(inp or {})
        if turn is not None and not any(s["id"] == turn for s in session.snapshots):
            raise Refused("lock.turn.unknown", turn=_short(turn))
        if tool == "study.set_sentence":
            raise Refused("assistant.never.sentence", key="assistant.never.sentence", text=app("assistant.never.sentence"))
        with core.core_call():
            listed = {t["name"]: t for t in A.tools(session)["tools"]}
        if tool not in listed:
            raise Refused("lock.tool.unknown", tool=_short(tool))
        if tool in ("assistant.check_stated", "assistant.check_material"):
            inp["text"] = text          # the person's words are the call's, not the model's
        validate(listed[tool]["input_schema"], inp)
        if tool in READS:
            out["result"] = _read(session, tool, inp, text)
            out["ok"] = True
            return out
        if tool == "ask_person":
            with core.core_call():
                asked = A.ask(session, inp["questions"])
            out["result"] = asked
            if not asked["questions"]:
                first = (asked["refused"] or [{}])[0]
                raise Refused("lock.ask.refused", field=first.get("field"), text=first.get("text"))
            out["ok"] = True
            return out
        dry = bool(dry_run or inp.get("dry_run"))
        out["dry_run"] = dry
        if tool == "part.remove" and not dry:
            raise Refused("lock.remove.confirm", field=inp.get("part"))
        with core.core_call():
            given = with_units(session, tool, inp)
            found, fields = ground(session, tool, inp, text)
        return _edit(service, tool, dict(inp, **given), found, fields, dry, reply, out)
    except Refused as refused:
        out["refused"] = refused.as_dict()
        return out


def _to(value, unit, target, field):
    """`value` in `unit` as the number `target` takes, or refused."""
    if (unit or "") == (target or ""):
        return value
    got = _in_unit(value, unit, target) if unit and target else None
    if got is None:
        raise Refused("lock.param.unit", field=field, expected=target or "no unit")
    return got


def with_units(session, tool, inp):
    """Where a method takes a bare number (a part's property, a method's
    settings), the number comes with its unit through this entry (`unit`,
    `<name>_unit`) and is handed to the method in the method's own unit.
    Returns the parameters to put in place of the model's."""
    if tool == "part.property" and _num(inp.get("value")):
        from . import geometry
        name = inp.get("name")
        if name == "density":
            target = "g/cm3"
        else:
            found = [p for p in geometry.properties(session, inp.get("part"), [name]) if p.get("name") == name]
            target = (found[0].get("unit") if found else None) or ""
        if "unit" not in inp:
            raise Refused("lock.param.unit", field="value", expected=target or "no unit")
        if target == "g/cm3" and inp["unit"] in ("kg/m3", "kg/m³"):
            return {"value": float(inp["value"]) / 1000.0}
        return {"value": _to(inp["value"], inp["unit"], target, "value")}
    if tool in ("phenomenon.add", "phenomenon.set") and isinstance(inp.get("params"), dict):
        params = inp["params"]
        capability = inp.get("capability") or str(inp.get("row") or "").split(":", 1)[-1].split("@")[0].split("#")[0]
        out = {}
        for name, value in params.items():
            if name.endswith("_unit"):
                if name[:-5] not in params:
                    raise Refused("lock.param.unknown", field=f"params.{name}")
                continue
            target = _param_unit(capability, name, params) or ""
            if isinstance(value, dict) and _num(value.get("value")):
                # {value, unit} in the unit the person said (80 C): the method gets its own (353.15 K); still stated
                value = _to(value["value"], value.get("unit") or "", target, f"params.{name}")
            elif _num(value):
                if f"{name}_unit" not in params:
                    raise Refused("lock.param.unit", field=f"params.{name}", expected=target or "no unit")
                value = _to(value, params[f"{name}_unit"], target, f"params.{name}")
            out[name] = value
        return {"params": out}
    return {}


def _read(session, tool, inp, text):
    from . import thought
    with core.core_call():
        if tool == "thought.digest":
            return thought.rounded(A.digest(session, inp["card"]))
        if tool == "study.checkup":
            return thought.rounded(A.checkup(session))
        if tool == "catalog.search":
            return A.search(session, inp["kind"], inp["query"])
        if tool == "assistant.check_stated":
            return A.check_stated(text, inp["quote"], inp.get("value"), inp.get("unit"), inp.get("kind"))
        return A.check_material(text, inp["quote"], inp.get("material_id"))


def _edit(service, tool, inp, found, fields, dry, reply, out):
    from . import rpc, thought, thoughtedit
    session = service.session
    card = A.EDIT_PARAMS[tool][0]
    fn = getattr(service, rpc.METHODS[tool])
    params = {k: v for k, v in inp.items() if (k not in CONTROL or k == "open")
              and k not in A.APPLY_ONLY.get(tool, ())}
    params["source"] = _weakest(found, inp.get("source"))
    params["sources"] = fields
    if params["source"] is None:
        params.pop("source")
    before = dict(session.sources)
    snap = thoughtedit._snapshot(session) if dry else None
    reached = list(session.thought_reached)
    try:
        params, refused = rpc._edit_params(service, tool, fn, params)
        if refused is None:
            try:
                result = fn(**params)
            except ServiceError as error:
                result = {"refused": {"row": None, "code": error.code, "text": error.text}}
            finally:
                session.edit = {}
        else:
            result = refused
        if result.get("refused"):
            r = result["refused"]
            text = r.get("text") if isinstance(r.get("text"), dict) else app("thought.edit.failed")
            out["refused"] = Refused("card.refused", field=r.get("row"), key=text.get("key"), text=text,
                                     row_code=r.get("code")).as_dict()
        else:
            out["ok"] = True
            if tool == "part.add" and "size" not in inp and inp.get("shape") != "layered":
                # no silent 10 cm box: a part the assistant adds with no size waits for it (lock 4)
                for path, s in list(session.sources.items()):
                    if path.endswith("/size") and s == "default" and before.get(path) is None:
                        session.sources[path] = "waiting"
            out["marks"] = {p: s for p, s in sorted(session.sources.items()) if before.get(p) != s}
            # the row the edit opened (an add's new row: e1, g1...), for the model's next call to name it
            out["opened"] = ((result.get("card") or {}).get("open") or {}).get("row")
            if result.get("consequences"):
                out["consequences"] = result["consequences"]
            if result.get("notes"):
                out["notes"] = result["notes"]
        with core.core_call():
            out["digest"] = thought.rounded(A.digest(session, card))
        if reply:
            out["reply"] = result
    finally:
        if dry:
            thoughtedit._restore(session, snap)
            session.thought_reached = reached
    return out
