"""HOST side, evaluation only: the scripted person of AI_DEGERLENDIRME_SETI.md s.1.2.

When the assistant asks, the questions go through `assistant.ask` (the
fields wait), and the person answers from the direction's `answers`, as
their own edits (no source). A question the list does not foresee gets the
fixed reply ("I don't know; don't decide it for me, leave it open."). An
answer no card edit can carry (an axis, a choice in words) is handed back to
the assistant as the person's words.
"""

import re

from ..providers.translate import FIELD

LEAVE = {"en": "I don't know; don't decide it for me, leave it open.",
         "tr": "Bunu bilmiyorum, sen karar verme; boş bırak."}


def _num_unit(value, unit=None):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value, unit
    if isinstance(value, str):
        m = re.match(r"^\s*(-?\d+(?:[.,]\d+)?)\s*([^\s\d]\S*)?\s*$", value)
        if m:
            return float(m.group(1).replace(",", ".")), m.group(2) or unit
    return None, unit


def _size(value, unit=None):
    if isinstance(value, dict) and value:
        return value, unit or "cm"
    if isinstance(value, str):
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b", value)
        if m:
            x, y, z = (float(g.replace(",", ".")) for g in m.groups()[:3])
            return {"x": x, "y": y, "z": z}, m.group(4)
    return None, unit


class Person:
    def __init__(self, direction, plan, tools, library):
        self.d = direction
        self.plan = plan
        self.tools = tools
        self.library = list(library)
        self.lang = direction.get("language") or "en"
        self.effect_kinds = {}      # "e1" -> "heating" (the runner fills it from effect.add)
        self.used = set()
        self.log = []               # (field path, answer key or None, status)

    # -- which answer --------------------------------------------------------
    def roles_of(self, name):
        out = {name}
        for role, n in self.plan.names.items():
            if n == name:
                out.add(role)
        for group, members in self.plan.groups.items():
            if name in members:
                out.add(group)
        alias = self.plan.parts.get(name, {}).get("alias")
        if alias:
            out.add(alias)
        return out

    def find(self, path):
        answers = {k: v for k, v in (self.d.get("answers") or {}).items()
                   if k not in ("proposals", "person_types_sentence") and not k.startswith("after_")}
        row, _, fid = path.partition("/")
        fid = fid.split(".")[0]
        for key, value in answers.items():
            m = FIELD.match(re.sub(r"\s*\(.*\)$", "", key))
            if row.startswith("part:") and m and m.group("head") == "part":
                roles = {r.strip() for r in m.group("key").split("|")}
                if roles & self.roles_of(row[5:]) and (fid in m.group("rest") or
                                                        (fid == "size" and "shape" in m.group("rest"))):
                    return key, value
            if row.startswith("effect:") and m and m.group("head") == "effect":
                kind = m.group("key").partition("@")[0]
                if kind == self.effect_kinds.get(row[7:]) and m.group("rest").rsplit(".", 1)[-1] == fid:
                    return key, value
            if row == "study" and (key == f"study.{fid}" or key.startswith(f"study.{fid}")):
                return key, value
            if fid == "position" and "axis" in key:
                return key, value
            if key == fid:
                return key, value
        return None, None

    # -- the edit the answer is ----------------------------------------------------
    def apply(self, path, key, a):
        value, unit = (a.get("value"), a.get("unit")) if isinstance(a, dict) else (a, None)
        row, _, fid = path.partition("/")
        fid = fid.split(".")[0]
        if row.startswith("part:"):
            part = row[5:]
            if fid == "size":
                size, u = _size(value, unit)
                if size:
                    return self._edit("part.edit", part=part, changes={"size": size, "unit": u or "cm"})
            if fid == "material":
                choice = self.material(value)
                if choice:
                    return self._edit("part.material", parts=[part], choice=choice)
            if fid == "temperature":
                v, u = _num_unit(value, unit)
                if v is not None:
                    return self._edit("part.edit", part=part, changes={"temperature": {"value": v, "unit": u or "C"}})
        if row.startswith("effect:"):
            v, u = _num_unit(value, unit)
            if v is not None:
                return self._edit("effect.set", effect=row[7:], amounts={fid: {"value": v, "unit": u}})
        if row == "study":
            if fid == "duration":
                v, u = _num_unit(value, unit)
                if v is not None:
                    return self._edit("study.set_kind", duration={"value": v, "unit": u or "s"})
            if fid == "kind" and isinstance(value, str) and re.fullmatch(r"[a-z_]+", value):
                return self._edit("study.set_kind", type=value)
        return None

    def _edit(self, method, **params):
        reply = self.tools.call(method, **params)
        refused = reply.get("refused")
        return "refused" if refused else "applied"

    def material(self, value):
        if isinstance(value, dict) and value.get("source"):
            return value
        text = str(value or "")
        for name in self.library:
            if text.casefold() == name.casefold():
                return {"source": "library", "name": name}
        if "custom" in text or "recipe" in text:
            comps = re.findall(r"([A-Z][A-Za-z]+)\s+(\d+(?:\.\d+)?)", text.split(":", 1)[-1])
            if comps:
                return {"source": "custom", "name": "Recipe", "basis": "mole" if "mole" in text else "mass",
                        "components": [[n, float(v)] for n, v in comps]}
        for name in self.library:
            if name.casefold() in text.casefold():
                return {"source": "library", "name": name}
        return None

    # -- one ask -------------------------------------------------------------------
    def answer(self, ask_id, questions):
        service = self.tools.call("assistant.ask", questions=questions)
        out = []
        for q in service.get("questions") or []:
            # one material for several parts is one choice (a shared study material), not one per part
            mats = {}
            for path in q.get("fields") or []:
                if path.startswith("part:") and path.endswith("/material"):
                    key, a = self.find(path)
                    if key is not None:
                        mats.setdefault(key, []).append(path)
            for key, paths in mats.items():
                a = (self.d.get("answers") or {})[key]
                choice = self.material(a.get("value") if isinstance(a, dict) else a)
                status = (self._edit("part.material", parts=[p[5:].rsplit("/", 1)[0] for p in paths], choice=choice)
                          if choice else None)
                self.used.add(key)
                for p in paths:
                    entry = {"question": q["id"], "fields": [p], "status": status or "given"}
                    if not status:
                        v = a.get("value") if isinstance(a, dict) else a
                        entry["value"] = v if isinstance(v, str) else str(v)
                    out.append(entry)
                    self.log.append((p, key, entry["status"]))
            done = {p for ps in mats.values() for p in ps}
            for path in q.get("fields") or []:
                if path in done:
                    continue
                key, a = self.find(path)
                if key is None:
                    out.append({"question": q["id"], "fields": [path], "status": "left", "value": LEAVE[self.lang]
                                if self.lang in LEAVE else LEAVE["en"]})
                    self.log.append((path, None, "left"))
                    continue
                self.used.add(key)
                status = self.apply(path, key, a)
                entry = {"question": q["id"], "fields": [path], "status": status or "given"}
                if not status:
                    v = a.get("value") if isinstance(a, dict) else a
                    entry["value"] = v if isinstance(v, str) else str(v)
                out.append(entry)
                self.log.append((path, key, entry["status"]))
        for r in service.get("refused") or []:
            t = r.get("text")
            out.append({"question": f"r{r.get('question')}", "fields": [r.get("field")] if r.get("field") else [],
                        "status": "not_asked", "service": t.get("key") if isinstance(t, dict) else None})
            self.log.append((r.get("field"), None, "not_asked"))
        return {"answers": out, "digests": self.tools.digests(), "service": {
            "asked": [q.get("fields") for q in service.get("questions") or []],
            "refused": [{"field": r.get("field"), "key": (r.get("text") or {}).get("key")
                         if isinstance(r.get("text"), dict) else None} for r in service.get("refused") or []]}}

    # -- after the turn -------------------------------------------------------------
    def finish(self):
        """Proposals per `answers.proposals`; the person's own sentence typed on the Question card."""
        a = self.d.get("answers") or {}
        done = []
        p = str(a.get("proposals") or "").casefold()
        if "accept" in p:
            self.tools.call("study.confirm", all=True)
            done.append("confirm_all")
        if a.get("person_types_sentence"):
            self.tools.call("study.set_sentence", text=a["person_types_sentence"])
            done.append("sentence")
        return done
