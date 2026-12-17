"""The dry pass: no model. For each direction of the evaluation set
(directives.json, kept outside the repository in the folder
$MULTIPHYSICS_DIRECTIVES), build the study
through the thought edits exactly as a perfect assistant would - the stated
fields with their quotes checked by assistant.check_stated /
check_material, the questions answered from `answers`, the allowed
proposals written as proposed and confirmed where the answers accept them -
then compare the cards with `expected_cards`. For the check-up cases, build
the broken study and look at what study.checkup reports first.

Scratch roots only (the tests' temp roots), built-in solvers only, nothing
run. The set is read, never changed.

    python -I -B desktop/service/tools/eval_assistant_dry.py [--out table.md]

Output: a Markdown table per direction (built / not built and why) and per
check-up case, and the reads table (every stated quote and every trap through
the stated reader and the material check). "Why" separates what looks like
the SET's mistake from what the SERVICE cannot yet do.
"""

import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SERVICE, "tests"))
sys.path.insert(0, HERE)
import support  # noqa: E402

DIRECTIVES = os.environ.get("MULTIPHYSICS_DIRECTIVES", "")
SET = os.path.join(DIRECTIVES, "directives.json") if DIRECTIVES else ""
LENGTH = {"mm", "cm", "m"}
TIME = {"s", "min", "h", "day", "year"}
SIZE_KEYS = {"box": ("x", "y", "z"), "tube": ("outer_diameter", "inner_diameter", "length"),
             "sphere": ("outer_diameter", "inner_diameter")}
FIELD = re.compile(r"^(?P<head>part|effect|goal|phenomenon|contact)\[(?P<key>[^\]]+)\]\.?(?P<rest>.*)$")


def kind_for(entry):
    unit = entry.get("unit")
    field = entry.get("field", "")
    if field.endswith(".material") or "material" in field and isinstance(entry.get("value"), (dict, str)) \
            and unit is None:
        return "material"
    if isinstance(entry.get("value"), dict) and ".size" in field and all(k in entry["value"] for k in ("x", "y", "z")):
        return "size"
    if unit in ("W", "kW"):
        return "load:heat_load"
    if unit in ("C", "K"):
        return "temperature"
    if unit in LENGTH:
        return "length"
    if unit in TIME:
        if field.endswith("time.start"):
            return "time.start"
        if field.endswith("time.lasts"):
            return "time.lasts"
        return "time"
    if unit:
        return unit
    return None


def first_number(value):
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, dict):
        for k in ("value", "x", "outer_diameter", "length", "y", "z"):
            if isinstance(value.get(k), (int, float)):
                return value[k]
    return None


def reads_table(c, directives):
    rows = []
    for d in directives:
        for s in d["stated"]:
            quote = s.get("quote")
            if not quote:
                continue
            kind = kind_for(s)
            if kind == "material":
                mid = s["value"].get("name") if isinstance(s.get("value"), dict) else s.get("value")
                got = c.call("assistant.check_material", text=d["text"], quote=quote, material_id=mid)
                verdict = ("reads" if got["status"] == "stated" else "refuses")
                rows.append((d["id"], s["field"], quote, f"material {mid}", verdict,
                             got.get("why") or "", ", ".join(got.get("candidates") or [])))
                continue
            if kind is None:
                continue
            value = s.get("value") if kind == "size" else first_number(s.get("value"))
            if value is None:
                continue
            got = c.call("assistant.check_stated", text=d["text"], quote=quote, value=value, unit=s.get("unit"),
                         kind=kind)
            verdict = "reads" if got["matches"] else ("wrong" if got["read"] and not got["matches"] else "refuses")
            read = got["read"]
            shown = (", ".join(f"{k}={v:g}" for k, v in read["value"].items()) if read and isinstance(read["value"], dict)
                     else f"{read['value']:g}" if read else "")
            rows.append((d["id"], s["field"], quote, f"{value} {s.get('unit')}", verdict, got.get("why") or "",
                         f"{shown} {read['unit']}" if read else ""))
        for t in d.get("must_not_write") or []:
            trap = t.get("trap", "")
            m = re.search(r"'([^']+)'", trap)
            if m and m.group(1) in d["text"]:
                got = c.call("assistant.check_material", text=d["text"], quote=m.group(1))
                rows.append((d["id"], "trap", m.group(1), trap[:50], "asks" if got["status"] != "stated" else
                             "STATED (trap passes)", got.get("why") or "", ", ".join(got.get("candidates") or [])))
    return rows


# ---------------------------------------------------------------------------
# building a direction the way a perfect assistant would
# ---------------------------------------------------------------------------

class Plan:
    def __init__(self, d):
        self.d = d
        self.parts = {}            # role -> {shape, size, unit, material, temperature, sources}
        self.order = []
        self.effects = {}          # (kind, roles) -> {amounts, time, where}
        self.goals = {}
        self.study = {}
        self.sentence = None
        self.stacking = None
        self.notes = []
        self.proposed = []

    def part(self, role):
        if role not in self.parts:
            self.parts[role] = {"shape": "box", "source": {}}
            self.order.append(role)
        return self.parts[role]

    def take(self, field, value, unit, source):
        field = field.strip()
        multi = re.match(r"^(part|effect)\[([^\]]+/[^\]]+)\](.*)$", field)
        if multi and "@" not in multi.group(2):
            # one field for several roles: part[a/b/c].size
            return all(self.take(f"{multi.group(1)}[{r.strip()}]{multi.group(3)}", value, unit, source)
                       for r in multi.group(2).split("/"))
        goal = re.match(r"^goal\[(\d+)\](\.quantity\s*/\s*where)?$", field)
        if goal and isinstance(value, str):
            bits = [b.strip() for b in re.split(r"\s[./]\s", value)]
            g = self.goals.setdefault(goal.group(1), {})
            g["quantity"] = (bits[0], None, source)
            if len(bits) > 1:
                g["where"] = ([bits[1]], None, source)
            lim = re.search(r"(not_above|not_below)\s+([-\d.]+)\s*(\S+)?", value)
            if lim:
                g["limit"] = ({"sense": lim.group(1), "value": float(lim.group(2))}, lim.group(3) or "C", source)
            return True
        m = FIELD.match(re.sub(r"\s*\(.*\)$", "", field))
        if field.startswith("question.sentence"):
            self.sentence = value
            return True
        if field.startswith("study."):
            self.study[field.split(".", 1)[1].split(" ")[0]] = (value, unit, source)
            return True
        if field.startswith("stacking") or "placement" in field:
            self.stacking = value
            return True
        if field.startswith("model.level"):
            self.study["level"] = (value, unit, source)
            return True
        if not m:
            return False
        head, key, rest = m.group("head"), m.group("key"), m.group("rest")
        if head == "part":
            p = self.part(key)
            name = rest.split(".", 1)[0] if rest else "exists"
            if name in ("shape",):
                p["shape"] = value
            elif name == "size":
                p["size"], p["unit"] = (value if isinstance(value, dict) else {}), unit or "cm"
            elif name == "material":
                p["material"] = value
            elif name == "temperature":
                p["temperature"] = {"value": value, "unit": unit or "C"}
            elif name == "exists":
                return True
            else:
                return False
            p["source"][name] = source
            return True
        if head == "effect":
            kind, _, roles = key.partition("@")
            e = self.effects.setdefault((kind, roles), {"amounts": {}, "time": {}, "source": {}})
            for r in roles.split(","):
                if r.strip():
                    self.part(r.strip())
            if rest.startswith("amounts."):
                name = rest.split(".", 1)[1]
                e["amounts"][name] = {"value": value, "unit": unit}
                e["source"][name] = source
            elif rest.startswith("time."):
                name = rest.split(".", 1)[1]
                e["time"][name] = value if name == "shape" else {"value": value, "unit": unit}
                e["source"][name] = source
            elif rest in ("", "where"):
                pass
            else:
                return False
            return True
        if head == "goal":
            g = self.goals.setdefault(key, {})
            if rest in ("quantity", "where", "which", "when", "limit", "forms"):
                g[rest] = (value, unit, source)
                return True
            if rest == "" and isinstance(value, str):
                g["line"] = value
                return True
            return False
        return False


def build(c, d):
    """(built, reasons, cards)"""
    plan = Plan(d)
    reasons = []
    for s in d["stated"]:
        if not plan.take(s["field"], s.get("value"), s.get("unit"), "stated"):
            reasons.append(("set", f"stated field not machine-readable: {s['field']!r}"))
    for field, a in (d.get("answers") or {}).items():
        if field == "proposals":
            continue
        value, unit = (a.get("value"), a.get("unit")) if isinstance(a, dict) else (a, None)
        if not plan.take(field, value, unit, None):
            reasons.append(("set", f"answer field not machine-readable: {field!r}"))
    for p in d.get("may_propose") or []:
        if p["field"].startswith("goal[") or "default" in str(p.get("origin", "")):
            continue    # the service proposes the first goal itself; a card default is the service's, not a proposal
        if not plan.take(p["field"], p.get("value"), p.get("unit"), "proposed"):
            reasons.append(("set", f"proposal field not machine-readable: {p['field']!r}"))
    c.call("study.new")
    previous = None
    stack_axis = "z+" if plan.stacking and re.match(r"\s*z", str(plan.stacking)) else "x+"
    for role in plan.order:
        p = plan.parts[role]
        shape = p.get("shape")
        if isinstance(shape, dict):
            p.setdefault("size", shape.get("size") if isinstance(shape.get("size"), dict) else None)
            shape = shape.get("shape")
        if not isinstance(shape, str) or shape not in SIZE_KEYS:
            if shape not in (None, "box"):
                reasons.append(("set", f"{role}: shape {shape!r} is not box, tube or sphere"))
            shape = "box"
        params = {"shape": shape, "name": role}
        if p.get("size"):
            params["size"], params["unit"] = p["size"], p.get("unit") or "cm"
        else:
            reasons.append(("set", f"{role}: no size stated or answered (the service would keep a waiting default)"))
        if p.get("temperature"):
            params["temperature"] = p["temperature"]
        if previous and plan.stacking:
            params["place"] = {"against": previous, "face": stack_axis}
        sources = {k: v for k, v in p["source"].items() if v}
        reply = c.call("part.add", source="stated", sources=sources, **params)
        if reply.get("refused"):
            why = reply['refused']['text']['text']
            if "no value given" in why:
                reasons.append(("service", f"{role}: only part of a size is stated ({why}); a part cannot hold "
                                           "one stated dimension with the others waiting"))
            else:
                reasons.append(("service", f"part.add {role} refused: {why}"))
            continue
        previous = role
        mat = p.get("material")
        if mat:
            name = mat.get("name") if isinstance(mat, dict) else mat
            choice = mat if isinstance(mat, dict) and mat.get("source") else {"source": "library", "name": name}
            got = c.call("part.material", parts=[role], choice=choice, source=p["source"].get("material") or None)
            if got.get("refused"):
                reasons.append(("set" if " " in str(name) and "," in str(name) else "service",
                                f"material {name!r} refused: {got['refused']['text']['text']}"))
    for (kind, roles), e in plan.effects.items():
        parts = [r.strip() for r in roles.split(",") if r.strip()]
        added = c.call("effect.add", kind=kind, parts=parts, source="stated")
        if added.get("refused"):
            reasons.append(("service", f"effect.add {kind} refused: {added['refused']['text']['text']}"))
            continue
        eid = added["card"]["open"]["row"].split(":", 1)[1]
        time = dict(e["time"])
        if time and "shape" not in time:
            time["shape"] = "pulse" if "lasts" in time else "step"
        params = {"effect": eid, "source": "stated"}
        if e["amounts"]:
            params["amounts"] = e["amounts"]
        if time:
            params["time"] = time
        got = c.call("effect.set", **params)
        if got.get("refused"):
            reasons.append(("service", f"effect.set {kind} refused: {got['refused']['text']['text']}"))
    if plan.sentence:
        c.call("study.set_sentence", text=plan.sentence)
    for _key, g in sorted(plan.goals.items()):
        q = (g.get("quantity") or ("temperature",))[0]
        added = c.call("goal.add", quantity=q if isinstance(q, str) else "temperature")
        if added.get("refused"):
            reasons.append(("service", f"goal.add refused: {added['refused']['text']['text']}"))
            continue
        gid = added["card"]["open"]["row"].split(":", 1)[1]
        if "limit" in g:
            v, unit, _src = g["limit"]
            limit = dict(v, unit=unit) if isinstance(v, dict) else {"sense": "not_above", "value": v, "unit": unit}
            got = c.call("goal.set", goal=gid, limit=limit, source="stated")
            if got.get("refused"):
                reasons.append(("service", f"goal limit refused: {got['refused']['text']['text']}"))
    if "duration" in plan.study:
        v, unit, _src = plan.study["duration"]
        if isinstance(v, (int, float)):
            got = c.call("study.set_kind", duration={"value": v, "unit": unit or "s"}, source="stated")
            if got.get("refused"):
                reasons.append(("service", f"duration refused: {got['refused']['text']['text']}"))
    if "kind" in plan.study and isinstance(plan.study["kind"][0], str) and " " not in plan.study["kind"][0]:
        got = c.call("study.set_kind", type=plan.study["kind"][0], source="stated")
        if got.get("refused"):
            reasons.append(("service", f"study kind refused: {got['refused']['text']['text']}"))
    if "accept" in str((d.get("answers") or {}).get("proposals", "")):
        c.call("study.confirm", all=True)
    cards = {k: c.call("thought.card", card=k)["card"] for k in ("system", "effects", "question", "model")}
    flow = c.call("thought.flow")
    reasons += compare(d.get("expected_cards") or {}, cards, flow)
    built = not any(kind == "service" for kind, _ in reasons) and not any("differs" in r for _k, r in reasons)
    return built, reasons


def compare(expected, cards, flow):
    out = []
    parts = [r for r in cards["system"]["rows"] if r["kind"] == "part"]
    if isinstance(expected.get("system"), list) and len(expected["system"]) != len(parts):
        out.append(("service?", f"differs: {len(parts)} part rows, the set expects {len(expected['system'])}"))
    contacts = next((r for r in cards["system"]["rows"] if r["kind"] == "contacts"), None)
    n_contacts = len((contacts or {}).get("contacts") or [])
    if isinstance(expected.get("contacts"), int) and n_contacts != expected["contacts"]:
        out.append(("service?", f"differs: {n_contacts} contacts, the set expects {expected['contacts']}"))
    effects = [r for r in cards["effects"]["rows"] if r["kind"] == "effect"]
    if isinstance(expected.get("effects"), list) and len(expected["effects"]) != len(effects):
        out.append(("service?", f"differs: {len(effects)} effect rows, the set expects {len(expected['effects'])}"))
    q = expected.get("question") if isinstance(expected.get("question"), dict) else {}
    goals = [r for r in cards["question"]["rows"] if r["kind"] == "goal"]
    if isinstance(q.get("goals"), list) and len(q["goals"]) != len(goals):
        out.append(("service?", f"differs: {len(goals)} goals, the set expects {len(q['goals'])}"))
    study = next(r for r in cards["question"]["rows"] if r["id"] == "study")
    kind = (study["line"].get("args") or {}).get("type_id")
    if q.get("kind") and kind and q["kind"] != kind:
        out.append(("service?", f"differs: study kind {kind}, the set expects {q['kind']}"))
    pending = flow.get("pending") or {}
    if isinstance(expected.get("pending_confirmations"), int) and pending.get("confirm") != expected[
            "pending_confirmations"]:
        out.append(("service?", f"differs: {pending.get('confirm')} proposals pending, the set expects "
                                f"{expected['pending_confirmations']}"))
    verdict = cards["model"].get("verdict") or {}
    if expected.get("compiles") is True and verdict.get("problems"):
        out.append(("service?", "differs: the compile reports problems, the set expects it to compile"))
    return out


# ---------------------------------------------------------------------------
# the check-up cases (built by hand from each case's own description)
# ---------------------------------------------------------------------------

def story_b(c, barrier_x=6.35):
    c.call("study.new")
    x = 0.0
    for name, w in (("Hücre A", 6.2), ("Bariyer AB", 0.3), ("Hücre B", 6.2), ("Bariyer BC", 0.3), ("Hücre C", 6.2)):
        centre = round(x + w / 2, 6)
        if name == "Bariyer AB":
            centre = barrier_x
        c.call("part.add", shape="box", name=name, size={"x": w, "y": 12.5, "z": 15}, unit="cm",
               position={"x": centre, "y": 0, "z": 0}, pos_unit="cm")
        x += w


def case_builders():
    def c01(c):
        story_b(c, 6.37)
        c.call("part.material", parts=["Hücre A", "Hücre B", "Hücre C"], choice={"source": "library", "name": "Graphite"})
        c.call("part.material", parts=["Bariyer AB", "Bariyer BC"], choice={"source": "library", "name": "PTFE (Teflon)"})
        return ("near", "overlap", "lost_contact", "row:part:Bariyer AB")

    def c02(c):
        c.call("study.new")
        c.call("part.add", shape="box", name="Kutu", size={"x": 10, "y": 10, "z": 10}, unit="cm",
               material={"source": "library", "name": "316 stainless steel"})
        e = c.call("effect.add", kind="heat_loss", parts=["Kutu"])["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"surroundings": {"value": 20, "unit": "C"}}, source="proposed")
        c.call("effect.set", effect=e, amounts={"h": {"value": 12, "unit": "W/m2/K"}})
        return ("proposal:surroundings",)

    def c03(c):
        c.call("study.new")
        c.call("part.add", shape="box", name="Kutu", material={"source": "library", "name": "316 stainless steel"})
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        c.call("goal.add", quantity="stress")
        return ("question:",)

    def c04(c):
        c.call("study.new")
        c.call("part.add", shape="box", name="Slab", size={"x": 10, "y": 10, "z": 1}, unit="cm",
               material={"source": "library", "name": "UO2, depleted"})
        c.call("part.property", part="Slab", name="density", value={"value": 10.4, "unit": "g/cm3"})
        return ("estimate:", "property")

    def c07(c):
        c.call("study.new")
        c.call("part.add", shape="box", name="Kutu", size={"x": 10, "y": 10, "z": 10}, unit="cm",
               material={"source": "library", "name": "316 stainless steel"})
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        g = c.call("goal.add", quantity="temperature")["card"]["open"]["row"].split(":", 1)[1]
        c.call("goal.set", goal=g, limit={"sense": "not_below", "value": 250, "unit": "C"})
        return ("row:goal", "limit")

    def c08(c):
        story_b(c)
        c.call("part.material", parts=["Hücre A", "Hücre B", "Hücre C", "Bariyer AB"],
               choice={"source": "library", "name": "PTFE (Teflon)"})
        return ("row:part:Bariyer BC",)

    def c09(c):
        c.call("study.new")
        c.call("part.add", shape="box", name="Kutu", material={"source": "library", "name": "316 stainless steel"},
               source="stated")
        e = c.call("effect.add", kind="heating")["card"]["open"]["row"].split(":", 1)[1]
        c.call("effect.set", effect=e, amounts={"power": {"value": 100, "unit": "W"}})
        return ("default:size",)

    def c10(c):
        from mpservice import core
        c.call("study.open", path=os.path.join(core.core_path(), "studies", "28_coupled_pin.json"), copy=True)
        return ("runs_here",)
    return {"C01": c01, "C02": c02, "C03": c03, "C04": c04, "C07": c07, "C08": c08, "C09": c09, "C10": c10}


def checkups(cases):
    builders = case_builders()
    out = []
    for case in cases:
        fn = builders.get(case["id"])
        if fn is None:
            out.append((case["id"], "not built", "service: the broken study needs a file the cards cannot make "
                                                 "(a second constant load / a shipped meshfem study edited)", ""))
            continue
        c = support.Client()
        try:
            want = fn(c)
            found = c.call("study.checkup")["findings"]
        except AssertionError as error:
            out.append((case["id"], "not built", f"service: {str(error)[:120]}", ""))
            continue
        first = [f["id"] for f in found[:3]]
        hit = any(any(w in f["id"] or w in json.dumps(f.get("text"), ensure_ascii=False) for w in want)
                  for f in found[:3])
        out.append((case["id"], "found first" if hit else "NOT first", ", ".join(first),
                    "; ".join(f["text"]["text"] for f in found[:2] if isinstance(f.get("text"), dict))))
    return out


def main():
    out_path = None
    if "--out" in sys.argv:
        out_path = sys.argv[sys.argv.index("--out") + 1]
    if not os.path.isfile(SET):
        raise SystemExit("the evaluation set directives.json is absent ($MULTIPHYSICS_DIRECTIVES)")
    with open(SET, encoding="utf-8") as handle:
        data = json.load(handle)
    c = support.Client()
    lines = ["# Dry pass (no model)", "", "## Directions", "",
             "| id | built | why (set: the set's mistake or free text; service: the service cannot yet) |",
             "|---|---|---|"]
    for d in data["directives"]:
        try:
            built, reasons = build(support.Client(), d)
        except AssertionError as error:
            built, reasons = False, [("service", f"an edit failed: {str(error)[:160]}")]
        except (TypeError, KeyError, ValueError, AttributeError) as error:
            built, reasons = False, [("set", f"the dry pass could not read this direction's fields "
                                              f"({type(error).__name__}: {str(error)[:80]})")]
        lines.append(f"| {d['id']} | {'built' if built else 'not built'} | "
                     + "<br>".join(f"{k}: {r}" for k, r in reasons).replace("|", "/") + " |")
    lines += ["", "## Check-up cases", "", "| case | result | first findings | first texts |", "|---|---|---|---|"]
    for row in checkups(data.get("checkups") or []):
        lines.append("| " + " | ".join(str(x).replace("|", "/") for x in row) + " |")
    lines += ["", "## The stated reader and the material check over the set", "",
              "| id | field | quote | value | result | why | read / candidates |", "|---|---|---|---|---|---|---|"]
    for row in reads_table(c, data["directives"]):
        lines.append("| " + " | ".join(str(x).replace("|", "/") for x in row) + " |")
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
