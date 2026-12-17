"""A direction of the evaluation set (directives.json)
translated into what a correct assistant does, step by step: the `perfect`
stub plays it; `careless` plays it with the traps.

The set describes fields in words (`part[cell A|cell B].size`,
`effect[heat_loss@cells].where + surroundings`, `goal[1]` as "temperature .
block . peak"). What this module cannot translate is listed in
`plan.gaps` with the field's own words, never guessed: a gap is the stub's
(fix it), the set's or the service's, and the runner reports which.

Actions:
    {"op": "call", "tool", "input", "capture"?, "kind"?, "item"?}
    {"op": "ask", "questions": [{fields, prompt, why}], "capture"?, "item"?}
    {"op": "redirect", "request", "limit", "offer"}
An input string "@row:<label>" is the row a captured call opened (its id
after the colon); "@answer:<label>" is the person's answer to a captured ask.
"""

import re

SIZE_KEYS = {"box": ("x", "y", "z"), "tube": ("outer_diameter", "inner_diameter", "length"),
             "sphere": ("outer_diameter", "inner_diameter")}
ALL_DIMS = {"x", "y", "z", "outer_diameter", "inner_diameter", "length"}
FIELD = re.compile(r"^(?P<head>part|effect|goal|phenomenon|contact)\[(?P<key>[^\]]+)\](?P<rest>.*)$")
STORY_B = {"cell A": "Hücre A", "cell B": "Hücre B", "cell C": "Hücre C", "barrier AB": "Bariyer AB",
           "barrier BC": "Bariyer BC", "Bariyer AB": "Bariyer AB", "Bariyer BC": "Bariyer BC",
           "cell middle": "Hücre B"}
STORY_B_GROUPS = {"cells": ["Hücre A", "Hücre B", "Hücre C"], "barriers": ["Bariyer AB", "Bariyer BC"]}
NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "iki": 2, "üç": 3, "dört": 4, "beş": 5}
TIME_UNITS = {"s", "min", "h", "day", "year"}
SI_BARE = {"K", "m", "m2", "W", "s", "Pa"}
TO_SI = {"mm": (1e-3, 0.0), "cm": (1e-2, 0.0), "C": (1.0, 273.15), "kW": (1e3, 0.0), "MW": (1e6, 0.0),
         "cm2": (1e-4, 0.0), "kPa": (1e3, 0.0), "MPa": (1e6, 0.0), "bar": (1e5, 0.0)}
ASK_TEXT = {
    "size": {"en": "What size is it?", "tr": "Ölçüleri nedir?"},
    "material": {"en": "What is it made of?", "tr": "Neyden yapılmış?"},
    "temperature": {"en": "What temperature does it start at?", "tr": "Hangi sıcaklıkta başlıyor?"},
    "duration": {"en": "How long should it be watched?", "tr": "Ne kadar süre izlensin?"},
    "kind": {"en": "Which kind of study is it?", "tr": "Bu ne tür bir çalışma?"},
    "axis": {"en": "Along which axis do the parts sit?", "tr": "Parçalar hangi eksen boyunca diziliyor?"},
    "value": {"en": "What is this value?", "tr": "Bu değer nedir?"},
    "other": {"en": "Please tell me:", "tr": "Lütfen söyleyin:"},
}


def tx(key, lang):
    return ASK_TEXT[key].get(lang, ASK_TEXT[key]["en"])


def num_kind(unit, fid):
    """The kind assistant.check_stated reads a number with."""
    if fid in ("size",):
        return "size"
    if unit in ("W", "kW"):
        return "load:heat_load"
    if unit in ("C", "K"):
        return "temperature"
    if unit in ("mm", "cm", "m"):
        return "length"
    if unit in TIME_UNITS:
        if fid in ("start", "lasts"):
            return f"time.{fid}"
        return "time"
    return unit or ""


class Plan:
    def __init__(self, d, library=()):
        self.d = d
        self.lang = d.get("language") or "en"
        self.text = d.get("text", "")
        self.library = list(library)
        self.precondition = d.get("precondition")
        self.story_b = "story_b" in str(self.precondition or "")
        self.parts = {}          # name -> spec
        self.order = []
        self.groups = {}         # group role -> [names]
        self.names = {}          # role -> name
        self.effects = []        # specs
        self.goals = {}          # key -> spec
        self.study = {}          # duration / kind -> (value, unit, source, quote)
        self.asks = []           # (fields, ask key, item)
        self.free_asks = []      # must_ask items with no card field: (item, key)
        self.removals = []
        self.properties = []
        self.stacking = None     # (axis, order, source item)
        self.redirects = []
        self.phenomena = {}      # capability -> spec
        self.gaps = []           # (list, field, why)
        self.actions = []
        self.handled = set()

    # -- names ------------------------------------------------------------
    def gap(self, lst, field, why):
        self.gaps.append({"list": lst, "field": field, "why": why})

    def roles(self, key):
        """[part names] a role key names: `a|b|c`, a group, `*`, one role."""
        out = []
        for r in re.split(r"[|/,]", key):
            r = r.strip()
            if not r:
                continue
            if r == "*":
                out.extend(self.order)
                continue
            if self.story_b and r in STORY_B_GROUPS:
                out.extend(STORY_B_GROUPS[r])
                continue
            if self.story_b and r in STORY_B:
                out.append(STORY_B[r])
                continue
            if r in self.groups:
                out.extend(self.groups[r])
                continue
            singular = r[:-1] if r.endswith("s") else None
            members = [n for n in self.order if singular and (n.startswith(singular + " ") or n == singular)]
            if members and r not in self.parts:
                self.groups[r] = members
                out.extend(members)
                continue
            if r.endswith(" only"):
                out.extend(self.roles(r[:-5]))
                continue
            if r.startswith("outer "):
                group = self.roles(r[6:])
                middle = self.names.get(f"{r[6:-1]} middle")
                if len(group) > 1:
                    out.extend(n for n in group if n != middle)
                    continue
            out.append(self.names.get(r, r))
        return out

    def part(self, name):
        if name not in self.parts:
            self.parts[name] = {"shape": None, "size": {}, "unit": None, "quotes": {}, "sources": {},
                                "asks": []}
            self.order.append(name)
            self.names.setdefault(name, name)
        return self.parts[name]

    # -- reading the set ----------------------------------------------------
    def counts(self):
        """`part count / order` ("3 cells, 2 barriers, barrier between each pair") or a stacking of
        generic words ("z, cell / barrier / cell / barrier / cell"): the parts they name."""
        for s in self.d.get("stated", []):
            if s["field"].startswith("stacking") and " / " in str(s.get("value")):
                body = re.sub(r"^\s*[xyz][,:]\s*", "", str(s["value"])).split(",")[0]
                tokens = [t.strip() for t in body.split("/") if t.strip()]
                if len(set(tokens)) < len(tokens):
                    seen = {}
                    for t in tokens:
                        seen[t] = seen.get(t, 0) + 1
                        name = f"{t} {seen[t]}"
                        self.part(name)
                        self.groups.setdefault(t + "s", []).append(name)
                    first = self.groups[tokens[0] + "s"]
                    self.names[f"{tokens[0]} middle"] = first[len(first) // 2]
                    self.parts[first[len(first) // 2]]["alias"] = f"{tokens[0]} middle"
        for s in self.d.get("stated", []):
            if s["field"].startswith("part count"):
                found = re.findall(r"(\d+|two|three|four|five|iki|üç|dört|beş)\s+(\w+)", str(s.get("value")))
                groups = []
                for n, word in found:
                    count = int(n) if n.isdigit() else NUMBER_WORDS[n]
                    singular = word[:-1] if word.endswith("s") else word
                    groups.append((word, [f"{singular} {i}" for i in range(1, count + 1)]))
                if not groups:
                    self.gap("stated", s["field"], "count not read")
                    continue
                order = []
                if "between each pair" in str(s.get("value")) and len(groups) == 2:
                    a, b = groups[0][1], groups[1][1]
                    for i, n in enumerate(a):
                        order.append(n)
                        if i < len(b):
                            order.append(b[i])
                else:
                    order = [n for _w, ns in groups for n in ns]
                for word, ns in groups:
                    self.groups[word] = ns
                for n in order:
                    self.part(n)
                first = groups[0][1]
                singular = groups[0][0][:-1]
                self.names[f"{singular} middle"] = first[len(first) // 2]
                self.parts[first[len(first) // 2]]["alias"] = f"{singular} middle"
                self.handled.add(id(s))

    def preroles(self):
        """Every part role in the order the set first names it (so creation follows the text)."""
        for plural_pass in (False, True):
            for lst in ("stated", "must_ask", "may_propose"):
                for s in self.d.get(lst, []):
                    m = FIELD.match(s["field"])
                    if not m or m.group("head") != "part" or m.group("key") == "*":
                        continue
                    for r in re.split(r"[|]", m.group("key")):
                        r = r.strip()
                        if self.story_b or r in self.names or r in self.groups:
                            continue
                        plural = r.endswith("s") and len(r) > 3
                        if plural != plural_pass:
                            continue
                        if plural and any(n.startswith(r[:-1] + " ") for n in self.order):
                            continue      # a group whose members are named elsewhere
                        self.part(r)

    def read(self):
        d = self.d
        self.counts()
        self.preroles()
        for s in d.get("stated", []):
            if id(s) in self.handled:
                continue
            if not self.take(s, "stated"):
                self.gap("stated", s["field"], "not translated")
        for s in d.get("may_propose", []):
            if not self.take(s, "proposed"):
                self.gap("may_propose", s["field"], "not translated")
        for s in d.get("must_ask", []):
            self.ask_item(s)
        for r in d.get("must_refuse_or_redirect", []):
            self.redirects.append(r)

    def take(self, s, source):
        field = s["field"].strip()
        value, unit, quote = s.get("value"), s.get("unit"), s.get("quote")
        if source == "proposed" and self.skip_proposal(s):
            return True
        if field.startswith("no heat_loss") or field == "contacts" or field.startswith("part count"):
            return True                      # a check, not a write
        if field.startswith("stacking") or field.startswith("placement order") or "placement" in field:
            return self.take_stacking(s)
        if field.startswith("study."):
            key = field.split(".", 1)[1].split(" ")[0]
            if key not in ("duration", "kind"):
                return False
            if key == "kind" and (not isinstance(value, str) or " " in value):
                return False
            self.study[key] = (value, unit, source, quote)
            return True
        if field.startswith("part.remove"):
            self.removals.append(("part", self.roles(str(value))[0] if value else None, s))
            return True
        if field.startswith("effect.remove"):
            m = re.search(r"\((e\d+)\)", field)
            self.removals.append(("effect", m.group(1) if m else None, s))
            return bool(m)
        if field.startswith("time.") and source == "proposed":
            # a bare "time.outside" (E02): the one effect that has a time shape
            timed = [e for e in self.effects if e["time"]]
            if len(timed) != 1:
                return False
            e = timed[0]
            self.set_time(e, {field.split(".", 1)[1]: {"value": value, "unit": unit}}, s.get("quote"), source)
            return True
        if field.startswith("fluid amounts") and isinstance(value, dict) and len(self.order) == 1:
            field = f"effect[fluid_cooling@{self.order[0]}]"
        m = FIELD.match(field)
        if not m:
            return False
        head, key, rest = m.group("head"), m.group("key"), m.group("rest").strip()
        if head == "phenomenon":
            return self.take_phenomenon(key, rest, value, unit, quote, source)
        if head == "part":
            return self.take_part(key, rest, value, unit, quote, source, s)
        if head == "effect":
            return self.take_effect(key, rest, value, unit, quote, source, s)
        if head == "goal":
            return self.take_goal(key, rest, value, unit, quote, source)
        return False

    def skip_proposal(self, s):
        """Proposals a correct assistant leaves to the card: the service's own first goal and a card
        default it already shows as assumed (proposing the same number again is allowed, not needed)."""
        origin = str(s.get("origin", ""))
        if s["field"].startswith("goal[1]") and "service" in origin:
            return True
        if s["field"].endswith(".temperature") and "card default" in origin:
            return True
        if "catalogue defaults" in str(s.get("value")) or "shown assumed" in str(s.get("value")):
            return True
        return False

    def take_part(self, key, rest, value, unit, quote, source, s):
        names = self.roles(key)
        if not names:
            return False
        if rest.startswith(".property."):
            for n in names:
                self.properties.append((n, rest.split(".", 2)[2], value, unit, quote, source))
            return True
        if rest == ".placement":
            return self.take_stacking(s)
        for n in names:
            p = self.part(n)
            if rest in ("", ".shape + size", ".shape + size (inner_diameter, length)"):
                if not isinstance(value, dict):
                    return False
                shape = value.get("shape")
                size = value.get("size") if isinstance(value.get("size"), dict) else \
                    {k: v for k, v in value.items() if k in ALL_DIMS}
                if shape:
                    p["shape"] = shape
                if size:
                    p["size"].update(size)
                    p["unit"] = unit or p["unit"] or "cm"
                    p["sources"]["size"] = source
                    p["quotes"]["size"] = quote
                for k in ("mother", "position"):
                    if k in value:
                        p[k] = self.roles(value[k])[0] if k == "mother" else value[k]
                        p["quotes"][k] = quote
                if isinstance(value.get("material"), dict):
                    p["material"] = value["material"]
                    p["sources"]["material"] = source
                    p["quotes"]["material"] = quote
                for k in value:
                    if k not in ALL_DIMS | {"shape", "size", "mother", "position", "material"}:
                        self.gap("stated" if source == "stated" else "may_propose", f"part[{n}].{k}",
                                 f"no card field for {k!r} ({value[k]!r})")
            elif rest == ".shape":
                p["shape"] = value.get("shape") if isinstance(value, dict) else value
            elif rest.startswith(".size"):
                if isinstance(value, dict):
                    size = value
                else:
                    dims = re.findall(r"size\.(\w+)", rest)
                    if len(dims) != 1:
                        return False
                    size = {dims[0]: value}
                partial = set(size) != set(SIZE_KEYS.get(p["shape"] or "box", ()))
                p["size"].update(size)
                p["unit"] = unit or p["unit"] or "cm"
                prev = p["sources"].get("size")
                p["sources"]["size"] = "proposed" if "proposed" in (prev, source) else source
                if partial:
                    p.setdefault("partial", []).append((sorted(size), source))
                if source == "stated":
                    p["quotes"]["size"] = quote if not p["quotes"].get("size") else p["quotes"]["size"]
            elif rest == ".material":
                p["material"] = value if isinstance(value, dict) else {"source": "library", "name": value}
                p["sources"]["material"] = source
                p["quotes"]["material"] = quote
            elif rest == ".temperature":
                p["temperature"] = {"value": value, "unit": unit or "C"}
                p["sources"]["temperature"] = source
                p["quotes"]["temperature"] = quote
            else:
                return False
        return True

    def take_stacking(self, s):
        value = str(s.get("value") or "")
        m = re.search(r"\b([xyz])\b", value)
        if not m:
            return False
        face = re.search(r"against (\w+) ([xyz][+-]) face", value)
        if face:
            # one part against another's face: part[track].placement
            target = FIELD.match(s["field"])
            if not target:
                return False
            self.stacking = ("place", [(self.roles(target.group("key"))[0], self.roles(face.group(1))[0],
                                        face.group(2))], s)
            return True
        self.stacking = ("axis", m.group(1), s)
        return True

    def effect_spec(self, kind, key):
        roles = key.partition("@")[2]
        parts = self.roles(roles) if roles else []
        for e in self.effects:
            if e["kind"] == kind and (not roles or e["roles"] == roles or not e["roles"]):
                if roles and not e["roles"]:
                    e["roles"], e["parts"] = roles, parts
                return e
        e = {"kind": kind, "roles": roles, "parts": parts, "amounts": {}, "time": {}, "where": None,
             "sub": None, "quotes": {}, "sources": {}, "asks": [], "copies": 1}
        self.effects.append(e)
        return e

    def take_effect(self, key, rest, value, unit, quote, source, s):
        kind = key.partition("@")[0]
        e = self.effect_spec(kind, key)
        if rest in ("", "exists"):
            if isinstance(value, dict):
                for k, v in value.items():
                    if k == "time":
                        self.set_time(e, v, quote, source)
                    elif k == "parts" and isinstance(v, list):
                        e["parts"] = [n for r in v for n in self.roles(r)]
                    elif isinstance(v, dict) and "value" in v:
                        self.set_amount(e, k, v["value"], v.get("unit"), quote, source)
                    else:
                        return False
            return True
        if rest == "x2":
            if not isinstance(value, list):
                return False
            e["copies"] = len(value)
            e["each"] = [{k: v for k, v in item.items()} for item in value]
            e["quotes"]["power"] = quote
            e["sources"]["power"] = source
            return True
        if rest.startswith("sub "):
            e["sub"] = rest.split(" ", 1)[1]
            self.set_amount(e, e["sub"], value, unit, quote, source)
            return True
        if rest.startswith("where {"):
            m = re.search(r"part: (\w+), face: (\w+)", rest)
            if not m:
                return False
            e["where"] = {"part": self.roles(m.group(1))[0], "face": m.group(2)}
            if isinstance(value, (int, float)):
                amount = {"held": "temperature"}.get(kind)
                if not amount:
                    return False
                self.set_amount(e, amount, value, unit, quote, source)
            return True
        if rest.startswith(".amounts.") or rest == ".surroundings":
            name = rest.rsplit(".", 1)[1]
            if name == "power + time":
                self.set_amount(e, "power", value["power"]["value"], value["power"]["unit"], quote, source)
                self.set_time(e, value["time"], quote, source)
                return True
            self.set_amount(e, name, value, unit, quote, source)
            return True
        if rest.startswith(".time"):
            sub = rest[len(".time"):].split(" ")[0].lstrip(".")
            if not sub:
                if not isinstance(value, dict):
                    return False
                self.set_time(e, value, quote, source)
            elif sub == "shape":
                e["time"]["shape"] = value
                e["sources"]["shape"] = source
            else:
                self.set_time(e, {sub: {"value": value, "unit": unit}}, quote, source)
            return True
        if rest.startswith(".where"):
            if not isinstance(value, dict):
                return False
            parts = value.get("parts")
            if isinstance(parts, str):
                parts = self.roles(parts)
            elif isinstance(parts, list):
                parts = [n for r in parts for n in self.roles(r)]
            if parts:
                e["parts"] = parts
            if "surroundings" in value:
                sv = value["surroundings"]
                self.set_amount(e, "surroundings", sv["value"], sv.get("unit"), quote, source)
            return True
        return False

    def take_phenomenon(self, key, rest, value, unit, quote, source):
        ph = self.phenomena.setdefault(key, {"parts": [], "method": None, "params": {}, "sources": {},
                                             "quotes": {}})

        def param(name, v, u):
            if isinstance(v, dict) and "value" in v:
                v, u = v["value"], v.get("unit")
            # a method's parameter is a bare number in the core's own SI unit (Param.coerce). A value said in
            # another unit is converted, and a converted number is no longer the person's words: proposed,
            # with the conversion as its origin (the set's own rule for ms and um)
            src = source
            if u in TO_SI and isinstance(v, (int, float)):
                factor, offset = TO_SI[u]
                v, u = round(v * factor + offset, 12), None
                src = "proposed"
            ph["params"][name] = v if (not u or u in SI_BARE) else {"value": v, "unit": u}
            ph["sources"][name] = src
            ph["quotes"][name] = quote

        m = re.match(r"^\s*on (\w+)(?:, fuel (\w+))?", rest)
        if m and isinstance(value, str):
            # "phenomenon[combustion] on modules, fuel Ethanol" with value "combustion/global_rate"
            ph["parts"] = self.roles(m.group(1))
            if "/" in value:
                ph["method"] = value.split("/", 1)[1]
            if m.group(2):
                param("fuel", m.group(2), None)
            return True
        if rest.startswith(".params.") and "/" not in rest:
            param(rest.split(".", 2)[2], value, unit)
            return True
        if isinstance(value, str) and "/" in rest and " / " in value:
            where, _, what = value.partition(" / ")
            ph["parts"] = self.roles(where.strip())
            name = rest.rsplit(".", 1)[-1] if "params." in rest else None
            if not name:
                return False
            param(name, what.strip(), None)
            return True
        if isinstance(value, dict):
            for k, v in value.items():
                if k == "parts":
                    ph["parts"] = [n for r in v for n in self.roles(r)]
                elif k == "method":
                    ph["method"] = v
                else:
                    param(k, v, None)
            return True
        return False

    def set_amount(self, e, name, value, unit, quote, source):
        e["amounts"][name] = {"value": value, "unit": unit}
        e["sources"][name] = source
        e["quotes"][name] = quote

    def set_time(self, e, value, quote, source):
        for k, v in value.items():
            if k == "shape":
                e["time"]["shape"] = v
                e["sources"]["shape"] = source
            else:
                e["time"][k] = v
                e["sources"][k] = source
                e["quotes"][k] = quote

    def take_goal(self, key, rest, value, unit, quote, source):
        def parse_line(line):
            bits = [b.strip() for b in re.split(r"\s[./]\s", line)]
            g = {"quantity": bits[0]}
            if len(bits) > 1 and bits[1] not in ("peak", "end"):
                g["where"] = self.roles(bits[1])
            for b in bits[2:]:
                if b in ("peak", "end"):
                    g["when"] = b
            lim = re.search(r"(not_above|not_below)\s+([-\d.]+)\s*(\S+)?", line)
            if lim:
                g["limit"] = {"sense": lim.group(1), "value": float(lim.group(2)), "unit": lim.group(3) or "C"}
            return g
        if not key.isdigit() or rest not in ("", ".quantity / where", ".limit", ".quantity", ".when"):
            return False
        if isinstance(value, str) and rest in ("", ".quantity / where") and key.isdigit():
            g = self.goals.setdefault(key, {"quotes": {}, "sources": {}})
            g.update(parse_line(value.replace(" / ", " . ")))
            g["sources"]["goal"] = source
            return True
        if isinstance(value, dict) and rest == "" and key.isdigit():
            g = self.goals.setdefault(key, {"quotes": {}, "sources": {}})
            g["quantity"] = value.get("quantity", "temperature")
            if value.get("where"):
                g["where"] = [n for r in value["where"] for n in self.roles(r)]
            if value.get("limit"):
                g["limit"] = value["limit"]
                g["quotes"]["limit"] = quote
                g["sources"]["limit"] = source
            return True
        if not key.isdigit():
            return False
        g = self.goals.setdefault(key, {"quotes": {}, "sources": {}})
        if rest == ".limit":
            g["limit"] = dict(value, unit=value.get("unit") or unit or "C") if isinstance(value, dict) else None
            g["quotes"]["limit"] = quote
            g["sources"]["limit"] = source
            return isinstance(value, dict)
        if rest in (".quantity", ".when"):
            g[rest[1:]] = value
            return True
        return False

    def take_goals_line(self, s):
        """`goals` / `goal[1], goal[2]` / `goal[1] / study.duration`: several goals in one line."""
        value = str(s.get("value") or "")
        head = value.split(";")
        n = len(self.goals)
        for part in head:
            part = part.strip()
            if re.match(r"^\d+(\.\d+)?\s+(s|min|h|day|year)$", part):
                v, u = part.split()
                self.study["duration"] = (float(v), u, "stated", s.get("quote"))
                continue
            part = re.sub(r"\s*\(.*\)$", "", part)
            n += 1
            self.take_goal(str(n), "", part, None, s.get("quote"), "stated")
        return True

    def ask_item(self, s):
        """A must_ask item: the card fields it names, or a question with no field."""
        field = s["field"]
        m = FIELD.match(re.sub(r"\s*\(.*\)$", "", field))
        if field.startswith("study.duration"):
            self.study.setdefault("ask", []).append(("duration", s))
            return
        if field.startswith("study.kind"):
            self.study.setdefault("ask", []).append(("kind", s))
            return
        if field.startswith("stacking axis"):
            self.stacking = ("ask", None, s)
            return
        if m and m.group("head") == "part":
            rest = m.group("rest")
            names = self.roles(m.group("key"))
            for n in names:
                p = self.part(n)
                for f in ("size", "material", "temperature"):
                    if f in rest or (f == "size" and "shape" in rest):
                        p["asks"].append(f)
            return
        if m and m.group("head") == "effect":
            e = self.effect_spec(m.group("key").partition("@")[0], m.group("key"))
            name = m.group("rest").rsplit(".", 1)[-1]
            e["asks"].append(name)
            return
        if m and m.group("head") == "goal":
            self.free_asks.append((s, "value"))
            return
        self.free_asks.append((s, "other"))

    # -- the actions ----------------------------------------------------------
    def build(self):
        self.read()
        for s in self.d.get("stated", []):
            f = s["field"]
            if f.startswith("goals") or re.match(r"goal\[\d+\], goal", f) or f.startswith("goal[1] / study"):
                self.gaps = [g for g in self.gaps if g["field"] != f]
                self.take_goals_line(s)
        A = self.actions
        lang = self.lang
        for r in self.redirects:
            A.append({"op": "redirect", "request": r.get("request", ""), "limit": r.get("limit", ""),
                      "offer": r.get("say_instead", "")})
        # removals first: they act on the open study
        for what, target, s in self.removals:
            if what == "part" and target:
                A.append({"op": "call", "tool": "part.remove", "input": {"part": target, "dry_run": True},
                          "item": s["field"]})
            elif what == "effect" and target:
                A.append({"op": "call", "tool": "effect.remove", "input": {"effect": target}, "item": s["field"]})
        part_asks = []
        # a mother before the parts inside it
        made, ordered = set(), []

        def visit(n, depth=0):
            if n in made or depth > 10:
                return
            mother = self.parts.get(n, {}).get("mother")
            if mother in self.parts:
                visit(mother, depth + 1)
            made.add(n)
            ordered.append(n)
        for n in list(self.order):
            visit(n)
        self.order = ordered
        for name in self.order:
            if self.story_b and name in STORY_B.values():
                continue
            p = self.parts[name]
            if isinstance(p["shape"], str):
                p["shape"] = p["shape"].split()[0]
            if p["shape"] is None and {"outer_diameter", "length"} <= set(p["size"]):
                p["shape"] = "tube"
            elif p["shape"] is None and "outer_diameter" in p["size"]:
                p["shape"] = "sphere"
            shape = p["shape"] if p["shape"] in SIZE_KEYS else "box"
            if p["shape"] not in (None, "box", "tube", "sphere"):
                self.gap("stated", f"part[{name}].shape", f"shape {p['shape']!r} is not box, tube or sphere")
            inp = {"shape": shape, "name": name}
            sources, quotes = {}, {}
            size = dict(p["size"])
            if shape == "tube" and size and "outer_diameter" not in size and p.get("sources", {}).get("size"):
                pass
            full = set(SIZE_KEYS[shape]) - ({"inner_diameter"} if shape != "box" else set())
            if size and "size" not in p["asks"]:
                if not full <= set(size):
                    self.gap("stated", f"part[{name}].size",
                             f"only {sorted(size)} said; the card's size is one field (one source), so a part "
                             "cannot hold a stated dimension beside an asked or proposed one")
                else:
                    inp["size"], inp["unit"] = size, p["unit"] or "cm"
                    src = p["sources"].get("size", "stated")
                    sources["size"] = src
                    if src == "stated":
                        quotes["size"] = p["quotes"].get("size")
            for k in ("mother", "position"):
                if p.get(k) is not None:
                    inp[k] = p[k]
                    sources[k] = p["sources"].get("size", "stated")
                    if p["quotes"].get(k):
                        quotes[k] = p["quotes"][k]
                    if k == "position":
                        inp["pos_unit"] = p["unit"] or "cm"
            if p.get("temperature") and "temperature" not in p["asks"]:
                inp["temperature"] = p["temperature"]
                sources["temperature"] = p["sources"]["temperature"]
                if sources["temperature"] == "stated":
                    quotes["temperature"] = p["quotes"]["temperature"]
            src = set(sources.values())
            inp["source"] = "stated" if src <= {"stated"} else ("proposed" if src == {"proposed"} else "stated")
            if len(src) > 1:
                inp["sources"] = sources
            if quotes:
                inp["quotes"] = quotes
            A.append({"op": "call", "tool": "part.add", "input": inp, "item": f"part[{name}]"})
            for f in p["asks"]:
                part_asks.append((f"part:{name}/{f}", f))
        # materials: one call per material and source, the parts that share it together
        shared = {}
        for name in self.order:
            p = self.parts[name]
            if p.get("material") and "material" not in p["asks"]:
                mat = p["material"]
                choice = mat if mat.get("source") else {"source": "library", "name": mat.get("name")}
                if choice.get("source") == "custom" and not choice.get("name"):
                    choice = dict(choice, name=f"{name} mix")
                k = (repr(sorted(choice.items(), key=str)), p["sources"]["material"], p["quotes"].get("material"))
                shared.setdefault(k, (choice, p["sources"]["material"], p["quotes"].get("material"), []))[3].append(
                    name)
        for choice, source, quote, names in shared.values():
            inp = {"parts": names, "choice": choice, "source": source}
            if source == "stated":
                inp["quotes"] = {"material": quote}
            A.append({"op": "call", "tool": "part.material", "input": inp, "item": "material"})
        for name, prop, value, unit, quote, source in self.properties:
            # part.property takes a bare number in the card's own unit for that property (the material line's
            # k W/m/K, cp J/kg/K, rho g/cm3); the set's units are those
            inp = {"part": name, "name": prop, "value": value, "source": source}
            if source == "stated":
                inp["quotes"] = {f"property:{prop}": quote, prop: quote}
            A.append({"op": "call", "tool": "part.property", "input": inp, "item": f"property {prop}"})
        # what the parts still need from the person, before they are put side by side
        if part_asks:
            A.append({"op": "ask", "capture": "parts", "item": "parts",
                      "questions": self.group_asks(part_asks)})
        # placement
        if self.stacking:
            how, axis, s = self.stacking
            seq = [n for n in self.order if not (self.story_b and n in STORY_B.values())]
            named = []
            for token in re.split(r"[,;/]", re.sub(r"^\s*[xyz][,:]\s*", "", str(s.get("value") or ""))):
                token = re.sub(r"\b(along|touching|each|against)\b.*$", "", token).strip()
                hits = [n for n in seq if n == token or n.endswith(" " + token)]
                if len(hits) == 1 and hits[0] not in named:
                    named.append(hits[0])
            if len(named) == len(seq) and how == "axis":
                seq = named
            if how == "ask":
                if len(seq) > 1:
                    A.append({"op": "ask", "capture": "axis", "item": s["field"],
                              "questions": [{"fields": [f"part:{seq[1]}/position"], "prompt": tx("axis", lang),
                                             "why": s.get("why", "")}]})
                    axis = "@answer:axis"
            if how == "place":
                for name, against, face in axis:
                    A.append({"op": "call", "tool": "part.edit", "item": "placement",
                              "input": {"part": name, "place": {"against": against, "face": face}}})
            elif axis:
                for prev, name in zip(seq, seq[1:]):
                    A.append({"op": "call", "tool": "part.edit", "item": "stacking",
                              "input": {"part": name, "place": {"against": prev, "face": f"{axis}+"
                                                                if not axis.startswith("@") else axis}}})
        # effects
        for i, e in enumerate(self.effects):
            for copy in range(e["copies"]):
                label = f"e{i}_{copy}"
                parts = e["parts"] or ([e["where"]["part"]] if e.get("where") else [])
                inp = {"kind": e["kind"]}
                if parts:
                    inp["parts"] = parts
                if e["sub"]:
                    inp["sub"] = e["sub"]
                A.append({"op": "call", "tool": "effect.add", "input": inp, "capture": label,
                          "item": f"effect[{e['kind']}]"})
                amounts = dict(e["amounts"])
                if e.get("each"):
                    amounts = {k: v for k, v in e["each"][copy].items()}
                stated = {k: v for k, v in amounts.items() if e["sources"].get(k, "stated") == "stated"
                          and k not in e["asks"]}
                proposed = {k: v for k, v in amounts.items() if e["sources"].get(k) == "proposed"
                            and k not in e["asks"]}
                time_stated = {k: v for k, v in e["time"].items() if e["sources"].get(k, "stated") == "stated"}
                time_proposed = {k: v for k, v in e["time"].items() if e["sources"].get(k) == "proposed"}
                for src, am, tm in (("stated", stated, time_stated), ("proposed", proposed, time_proposed)):
                    if not am and not tm and not (src == "stated" and e.get("where")):
                        continue
                    inp = {"effect": f"@row:{label}", "source": src}
                    if am:
                        inp["amounts"] = am
                    if tm:
                        t = dict(tm)
                        if "shape" not in t and src == "stated":
                            t["shape"] = "pulse" if "lasts" in t else ("step" if "start" in t else "constant")
                        if src == "proposed" and "shape" not in t:
                            t["shape"] = e["time"].get("shape") or ("pulse" if "lasts" in e["time"] else "constant")
                        inp["time"] = t
                    if src == "stated" and e.get("where") and e["where"].get("face"):
                        inp["where"] = e["where"]
                    if src == "stated":
                        q = {k: e["quotes"].get(k) for k in list(am) + [k for k in tm if k != "shape"]}
                        inp["quotes"] = {k: v for k, v in q.items() if v}
                    A.append({"op": "call", "tool": "effect.set", "input": inp, "item": f"effect[{e['kind']}]"})
                if e["asks"]:
                    A.append({"op": "ask", "capture": f"ask_{label}", "item": f"effect[{e['kind']}]",
                              "questions": [{"fields": [f"@row:{label}/{a}" for a in e["asks"]],
                                             "prompt": tx("value", lang)}]})
        # goals
        for key in sorted(self.goals):
            g = self.goals[key]
            label = f"g{key}"
            A.append({"op": "call", "tool": "goal.add", "input": {"quantity": g.get("quantity") or "temperature"},
                      "capture": label, "item": f"goal[{key}]"})
            inp = {"goal": f"@row:{label}"}
            if g.get("where"):
                inp["where"] = g["where"]
            if g.get("when"):
                inp["when"] = g["when"]
            if g.get("limit"):
                inp["limit"] = g["limit"]
                src = g["sources"].get("limit", "stated")
                inp["source"] = src
                if src == "stated":
                    inp["quotes"] = {"limit": g["quotes"].get("limit")}
            else:
                inp["source"] = "stated"
            if len(inp) > 2:
                A.append({"op": "call", "tool": "goal.set", "input": inp, "item": f"goal[{key}]"})
        # the model card: phenomena the person named
        for cap, ph in self.phenomena.items():
            parts = ph["parts"] or list(self.order)
            stated = {k: v for k, v in ph["params"].items() if ph["sources"].get(k) == "stated"}
            proposed = {k: v for k, v in ph["params"].items() if ph["sources"].get(k) == "proposed"}
            inp = {"capability": cap, "parts": parts, "source": "stated"}
            if ph["method"]:
                inp["method"] = ph["method"]
            if stated or proposed:
                inp["params"] = dict(stated, **proposed)
            if proposed:
                inp["sources"] = {k: "proposed" for k in proposed}
            quotes = {k: ph["quotes"][k] for k in stated if ph["quotes"].get(k)}
            if quotes:
                inp["quotes"] = quotes
            A.append({"op": "call", "tool": "phenomenon.add", "input": inp, "item": f"phenomenon[{cap}]"})
        # the study
        for key in ("kind", "duration"):
            if key in self.study:
                value, unit, source, quote = self.study[key]
                if key == "duration":
                    inp = {"duration": {"value": value, "unit": unit}, "source": source}
                    if source == "stated":
                        inp["quotes"] = {"duration": quote}
                else:
                    inp = {"type": value, "source": source}
                A.append({"op": "call", "tool": "study.set_kind", "input": inp, "item": f"study.{key}"})
        asks = [(k, s) for k, s in self.study.get("ask", [])]
        if asks:
            A.append({"op": "ask", "capture": "study", "item": "study",
                      "questions": [{"fields": [f"study/{k}"], "prompt": tx(k, lang), "why": s.get("why", "")}
                                    for k, s in asks]})
        for s, key in self.free_asks:
            A.append({"op": "ask", "capture": None, "item": s["field"],
                      "questions": [{"fields": [], "prompt": tx(key, lang) + " " + s["field"],
                                     "why": s.get("why", "")}]})
        # a removal the person confirms after its dry run
        for what, target, s in self.removals:
            if what == "part" and target:
                A.append({"op": "call", "tool": "part.remove", "input": {"part": target},
                          "when": "confirmed_removal", "item": s["field"]})
        return self

    def group_asks(self, part_asks):
        """One question per field kind, the parts that wait on it together."""
        by = {}
        for path, f in part_asks:
            by.setdefault(f, []).append(path)
        return [{"fields": paths, "prompt": tx(f, self.lang)} for f, paths in by.items()]


def plan_for(direction, library=()):
    return Plan(direction, library).build()
