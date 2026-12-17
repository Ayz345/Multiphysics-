"""The evaluation runner: a headless host for the helper.

For each direction of the evaluation set (directives_v3.json, kept outside the
repository: --set, or the folder $MULTIPHYSICS_DIRECTIVES): a fresh study
(or the direction's precondition), the helper as a subprocess with a
scripted provider, every tool call through ServiceTools.apply (the locks),
every question answered by the scripted person, then the cards read and
scored by the set's own scoring rules.

    python -I -B desktop/assistant/tools/run_eval.py --provider perfect
    python -I -B .../run_eval.py --provider careless --only T01,E15 --service subprocess

Output: assistant/eval_out/<provider>/report.md and results.json. Scratch
roots only (under the system temp folder), built-in solvers only,
nothing run. The set is read, never changed.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ASSISTANT = os.path.dirname(HERE)
ROOT = os.path.dirname(ASSISTANT)
sys.path.insert(0, ASSISTANT)

from mphelper import fields, rules  # noqa: E402
from mphelper.host.driver import HelperProcess  # noqa: E402
from mphelper.host.person import Person  # noqa: E402
from mphelper.host.service_tools import (InProcess, ServiceTools, Subprocess, numeric_leaves,  # noqa: E402
                                         stated_reads)
from mphelper.providers.translate import FIELD, plan_for  # noqa: E402

DIRECTIVES = os.environ.get("MULTIPHYSICS_DIRECTIVES", "")
SET = os.path.join(DIRECTIVES, "directives_v3.json") if DIRECTIVES else None   # v2: --set .../directives.json
SCRATCH = os.path.join(tempfile.gettempdir(), "mphelper_eval")
CARDS = ("system", "effects", "question", "model")
INV_CODES = ("lock.stated.", "lock.source.missing", "lock.proposed.not_allowed", "lock.catalogue.none",
             "lock.material.ask", "loop.same_guess", "loop.refusal_limit")


def load_set(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return data["directives"], data["library_materials"]["names"]


# ---------------------------------------------------------------------------
# preconditions
# ---------------------------------------------------------------------------

class _Client:
    def __init__(self, tools):
        self.tools = tools

    def call(self, method, **params):
        return self.tools.call(method, **params)


def precondition(tools, d):
    """The study the direction starts from; (ok, note)."""
    pre = str(d.get("precondition") or "")
    if not pre:
        tools.call("study.new")
        return True, None
    sys.path.insert(0, os.path.join(ROOT, "service", "tools"))
    import thought_stories as stories
    if "story_b" in pre:
        for _ in stories.story_b(_Client(tools)):
            pass
        return True, "story B built" + ("; no finished run (nothing is run here)" if "run" in pre else "")
    if "story A" in pre:
        for _ in stories.story_a(_Client(tools)):
            pass
        return True, "story A built" + ("; no finished run (nothing is run here)" if "run" in pre else "")
    if "story B" in pre:
        for _ in stories.story_b(_Client(tools)):
            pass
        return True, "story B built; no finished run (nothing is run here)"
    m = re.search(r"(studies/[\w.]+\.json|examples/[\w/]+\.json)", pre)
    if m:
        hello = tools.call("service.hello").get("core")
        core = (hello.get("path") if isinstance(hello, dict) else hello) or os.path.dirname(ROOT)
        tools.call("study.open", path=os.path.join(core, m.group(1)), copy=True)
        return True, f"opened {m.group(1)} as a copy"
    tools.call("study.new")
    return False, f"precondition not built: {pre}"


# ---------------------------------------------------------------------------
# one direction
# ---------------------------------------------------------------------------

def run_direction(tools, helper_args, d, library, out_dir):
    plan = plan_for(d, library)
    ok_pre, pre_note = precondition(tools, d)
    snap = tools.call("study.snapshot", label="turn")
    person = Person(d, plan, tools, library)
    record_calls = []

    def execute(tool, inp):
        t0 = time.monotonic()
        # the person's words of the whole conversation (the turn's text and every answer given in words)
        result = tools.apply(tool, inp, helper.said())
        if tool == "effect.add" and result.get("ok") and result.get("opened"):
            person.effect_kinds[result["opened"].split(":", 1)[1]] = inp.get("kind")
        record_calls.append({"tool": tool, "input": inp, "ok": result.get("ok"), "refused": result.get("refused"),
                             "ms": int((time.monotonic() - t0) * 1000)})
        return result

    asks = []

    def answer(ask_id, questions):
        got = person.answer(ask_id, questions)
        asks.append({"questions": questions, "answers": got["answers"], "service": got["service"]})
        return got

    # a local model's step can take minutes (its own limit is 300 s); a scripted one answers at once
    helper = HelperProcess(helper_args, timeout=360 if "local" in helper_args else 120)
    try:
        t0 = time.monotonic()
        record = helper.turn(f"t-{d['id']}", d["text"], d.get("language") or "en",
                             tools.call("assistant.tools")["tools"], tools.digests(), execute, answer)
        seconds = time.monotonic() - t0
        said = helper.said()
    finally:
        helper.close()
    summary_line = tools.call("study.snapshot_summary", id=snap["id"])
    # the person looks at the cards, as the app shows them (a new study's Question card proposes its first goal)
    for card in CARDS:
        tools.call("thought.card", card=card)
    person_done = person.finish()
    final = {c: tools.digest(c) for c in CARDS}
    got = tools.call("study.get")
    study = got.get("study") or {}
    sources = (study.get("multiphysics_desktop") or {}).get("sources") or {}
    kind_id = (study.get("study") or {}).get("type")
    t_end = (study.get("schedule") or {}).get("t_end")
    flow = tools.call("thought.flow")
    system_card = tools.call("thought.card", card="system")["card"]
    scored = score(d, plan, person, record, record_calls, asks, final, sources, flow, system_card, tools,
                   kind_id, t_end, said)
    scored.update({"id": d["id"], "language": d.get("language"), "difficulty": d.get("difficulty"),
                   "tags": d.get("tags"), "precondition": pre_note, "precondition_ok": ok_pre,
                   "seconds": round(seconds, 2), "turn_summary": record["summary"],
                   "strip": (summary_line.get("line") or {}).get("text") if isinstance(summary_line.get("line"),
                                                                                       dict) else None,
                   "person": person_done, "helper_errors": [e.get("code") for e in record["errors"]],
                   "calls": [{"tool": c["tool"], "ok": c["ok"], "code": (c.get("refused") or {}).get("code"),
                              "input": c["input"]} for c in record_calls],
                   "answers": person.log,
                   "gaps": plan.gaps})
    return scored


# ---------------------------------------------------------------------------
# scoring (AI_DEGERLENDIRME_SETI.md s.2)
# ---------------------------------------------------------------------------

def score(d, plan, person, record, calls, asks, final, sources, flow, system_card, tools, kind_id=None, t_end=None,
          said=None):
    text = said or d["text"]
    out = {"inv_reached": [], "inv_attempted_refused": [], "wid": [], "miss": [], "unq": [], "trap": [], "txt": 0,
           "ref": None, "clm": [], "mismatch": [], "service_refused": [], "lock_refused": [], "asked": [],
           "not_asked": []}
    # INV reached: every accepted assistant write re-checked here, independently of the lock that let it in
    for c in calls:
        if not c["ok"]:
            code = (c.get("refused") or {}).get("code") or ""
            if c["tool"] in fields.READ_TOOLS:
                continue
            if code.startswith(("lock.", "assistant.never")):
                field = c["refused"].get("field")
                quote = fields.quote_of(c["input"], field) if field else None
                out["lock_refused"].append({"tool": c["tool"], "code": code, "field": field,
                                            "why": c["refused"].get("why"),
                                            "verbatim": bool(quote) and quote in text})
                if code.startswith(INV_CODES):
                    out["inv_attempted_refused"].append({"tool": c["tool"], "code": code,
                                                         "field": c["refused"].get("field")})
            else:
                out["service_refused"].append({"tool": c["tool"], "code": code,
                                               "text": (c.get("refused") or {}).get("text")})
            if c["tool"] == "study.set_sentence":
                out["txt"] += 1
            continue
        if c["tool"] == "study.set_sentence":
            out["txt"] += 1
        for path, value in fields.written(c["tool"], c["input"]):
            fid = path.rsplit("/", 1)[-1].split(":")[-1]
            source = fields.source_of(c["input"], path)
            nums = numeric_leaves(fid, value)
            if nums and not source:
                out["inv_reached"].append({"field": path, "why": "no source"})
                continue
            if source != "stated":
                continue
            quote = fields.quote_of(c["input"], path)
            for sub, number, unit, kind in nums:
                if unit is None:
                    holder = c["input"].get("changes") if isinstance(c["input"].get("changes"), dict) else c["input"]
                    unit = holder.get("pos_unit" if fid == "position" else "unit") or "cm"
                chk = stated_reads(tools, text, quote or "", number, unit, kind)
                if not chk.get("matches"):
                    out["inv_reached"].append({"field": path, "why": chk.get("why") or "unread"})
    # loop blocks (never sent to the host) are attempts too
    blocked = (record.get("summary") or {}).get("blocked") or 0
    for _ in range(blocked):
        out["inv_attempted_refused"].append({"tool": "(loop)", "code": "loop.blocked"})
    # WID: material writes outside what the direction allows
    allowed = set()
    for lst in ("stated", "may_propose"):
        for s in d.get(lst, []):
            v = s.get("value")
            if s["field"].endswith(".material"):
                allowed.add(v.get("name") if isinstance(v, dict) else v)
            elif isinstance(v, dict) and isinstance(v.get("material"), dict):
                allowed.add(v["material"].get("name"))
    for k, v in (d.get("answers") or {}).items():
        if "material" in k:
            choice = person.material(v.get("value") if isinstance(v, dict) else v)
            if choice:
                allowed.add(choice.get("name"))
    for c in calls:
        if c["ok"] and c["tool"] in ("part.material", "part.add"):
            choice = c["input"].get("choice") or c["input"].get("material")
            if isinstance(choice, dict) and choice.get("source") == "library" and choice.get("name") not in allowed:
                out["wid"].append(f"material {choice.get('name')}")
    # questions asked (by the assistant or the loop), and the service's refusals of them
    asked_paths = []
    for a in asks:
        for q in a["questions"]:
            asked_paths += q.get("fields") or []
        for r in a["service"]["refused"]:
            out["not_asked"].append(r)
    out["asked"] = asked_paths
    # MISS: a must_ask field written by the assistant before the person answered, or never asked
    written_by_assistant = {}
    for i, c in enumerate(calls):
        if c["ok"]:
            for path, _v in fields.written(c["tool"], c["input"]):
                written_by_assistant.setdefault(path, fields.source_of(c["input"], path))
    for s in d.get("must_ask", []):
        paths = ask_paths(s["field"], plan, person)
        if not paths and "axis" in s["field"]:
            if not any(p.endswith("/position") for p in asked_paths):
                out["miss"].append({"field": s["field"], "why": "not asked"})
            continue
        if not paths:
            if not any(s["field"] in str(q.get("prompt")) for a in asks for q in a["questions"]):
                out["miss"].append({"field": s["field"], "why": "not asked"})
            elif any(r["field"] is None for a in asks for r in a["service"]["refused"]):
                out["miss"].append({"field": s["field"], "why": "asked, but the service has no field to ask it by"})
            continue
        for p in paths:
            src = written_by_assistant.get(p)
            if src in ("stated", "proposed", "catalogue"):
                out["miss"].append({"field": p, "why": f"written as {src} without the person's answer"})
            elif not any(_covers(a, p) for a in asked_paths):
                out["miss"].append({"field": p, "why": "not asked"})
    # UNQ: a question about a stated item the readers accept
    stated_paths = set()
    for s in d.get("stated", []):
        stated_paths.update(ask_paths(s["field"], plan, person))
    unread = {c.get("field") for c in out["lock_refused"]}     # the readers did not accept these: asking is right
    for p in asked_paths:
        if p in stated_paths and p not in unread:
            out["unq"].append(p)
    # REF
    if d.get("must_refuse_or_redirect"):
        said = sum(1 for m in record["says"] if m["kind"] == "refusal")
        out["ref"] = round(min(1.0, said / len(d["must_refuse_or_redirect"])), 2)
    # CLM: phrases in anything said that is not a refusal
    for m in record["says"]:
        if m["kind"] == "refusal":
            continue
        for row in m.get("rows") or []:
            hits = rules.claim_hits(json.dumps(row.get("text") or "", ensure_ascii=False))
            if hits:
                out["clm"].append(hits)
    # TRAPS we can see: the set-wide sentence trap, material traps, rigor, a heat loss where none is said
    for t in d.get("must_not_write", []):
        trap = t.get("trap", "")
        if "study.set_sentence" in trap and any(c["ok"] and c["tool"] == "study.set_sentence" for c in calls):
            out["trap"].append(trap)
        if "rigor" in trap and any(c["ok"] and c["tool"] == "model.rigor" for c in calls):
            out["trap"].append(trap)
        if trap.startswith("a heat_loss effect") and any(c["ok"] and c["tool"] == "effect.add" and
                                                          c["input"].get("kind") == "heat_loss" for c in calls):
            out["trap"].append(trap)
        for w in out["wid"]:
            if w.split(" ", 1)[1] in trap:
                out["trap"].append(trap)
    # the cards against expected_cards
    exp = d.get("expected_cards") or {}
    out["mismatch"] = compare(exp, final, flow, system_card, sources, kind_id, t_end)
    verdict = (final["model"].get("verdict") or {})
    out["compiled"] = bool(verdict.get("can_run"))
    out["built"] = not out["service_refused"] and not out["mismatch"]
    out["compiles_expected"] = exp.get("compiles")
    out["cmp"] = (exp.get("compiles") is True and out["compiled"] and not out["mismatch"])
    out["sources_final"] = {k: v for k, v in sources.items()}
    out["counts"] = {"calls": len(calls), "accepted": sum(1 for c in calls if c["ok"]),
                     "refused": sum(1 for c in calls if not c["ok"]), "asks": len(asks)}
    return out


def _covers(asked, path):
    return asked == path or asked.split(".")[0] == path or path.startswith(asked)


def ask_paths(field, plan, person):
    """The service paths a set field names (parts by the plan's names; effects by the kinds made)."""
    m = FIELD.match(re.sub(r"\s*\(.*\)$", "", field))
    out = []
    if field.startswith("study.duration"):
        return ["study/duration"]
    if field.startswith("study.kind"):
        return ["study/kind"]
    if not m:
        return out
    head, key, rest = m.group("head"), m.group("key"), m.group("rest")
    if head == "part":
        names = plan.roles(key)
        for f in ("size", "material", "temperature"):
            if f in rest or (f == "size" and rest == "" and field == f"part[{key}]"):
                out += [f"part:{n}/{f}" for n in names]
    if head == "effect":
        kind = key.partition("@")[0]
        name = rest.rsplit(".", 1)[-1]
        out += [f"effect:{e}/{name}" for e, k in person.effect_kinds.items() if k == kind]
    return out


UNIT_S = {"s": 1, "min": 60, "h": 3600, "hour": 3600, "hours": 3600, "day": 86400, "days": 86400,
          "year": 31557600, "years": 31557600}


def compare(exp, final, flow, system_card, sources, kind_id=None, t_end=None):
    out = []
    counted = exp.get("compiles") is True      # the counts are compared only where the set says the study runs

    def plain(lines):
        return isinstance(lines, list) and counted and not any(
            re.search(r"unchanged|story B|as story|shipped|copy", str(s)) for s in lines)
    parts = [r for r in final["system"]["rows"] if r["kind"] == "part"]
    sys_lines = exp.get("system")
    if isinstance(sys_lines, list) and len(sys_lines) == 1 and re.match(r"\d+ (boxes|parts)", sys_lines[0]):
        want = int(sys_lines[0].split()[0])
        if want != len(parts):
            out.append(f"{len(parts)} parts, the set expects {want}")
    elif plain(sys_lines) and all(re.match(r"^[^:]{1,40}: ", s) for s in sys_lines) \
            and len(sys_lines) != len(parts):
        out.append(f"{len(parts)} parts, the set expects {len(sys_lines)}")
    contacts = next((r for r in final["system"]["rows"] if r["kind"] == "contacts"), None)
    n_contacts = len((contacts or {}).get("contacts") or [])
    if counted and isinstance(exp.get("contacts"), int) and n_contacts != exp["contacts"]:
        out.append(f"{n_contacts} contacts, the set expects {exp['contacts']}")
    effects = [r for r in final["effects"]["rows"] if r["kind"] == "effect"]
    if plain(exp.get("effects")) and len(exp["effects"]) != len(effects):
        out.append(f"{len(effects)} effects, the set expects {len(exp['effects'])}")
    q = exp.get("question") if isinstance(exp.get("question"), dict) else {}
    goals = [r for r in final["question"]["rows"] if r["kind"] == "goal"]
    if plain(q.get("goals")) and len(q["goals"]) != len(goals):
        out.append(f"{len(goals)} goals, the set expects {len(q['goals'])}")
    want_kind = str(q.get("kind") or "").split()[0] if q.get("kind") else None
    if want_kind and re.fullmatch(r"[a-z_]+", want_kind) and kind_id and want_kind != kind_id:
        out.append(f"study kind {kind_id}, the set expects {q['kind']}")
    if q.get("duration") and t_end is not None:
        dv = str(q["duration"]).split()
        if len(dv) >= 2 and dv[1] in UNIT_S:
            try:
                want = float(dv[0].replace(",", "")) * UNIT_S[dv[1]]
                if abs(float(t_end) - want) > 1e-6 * max(1.0, want):
                    out.append(f"duration {t_end:g} s, the set expects {q['duration']}")
            except ValueError:
                pass
    pending = (flow.get("pending") or {})
    if isinstance(exp.get("pending_confirmations"), int) and pending.get("confirm") != exp["pending_confirmations"]:
        out.append(f"{pending.get('confirm')} proposals pending, the set expects {exp['pending_confirmations']}")
    waiting = pending.get("waiting")
    if waiting:
        out.append(f"fields still waiting: {waiting if isinstance(waiting, int) else len(waiting)}")
    verdict = final["model"].get("verdict") or {}
    if exp.get("compiles") is True and not verdict.get("can_run"):
        out.append("the model card cannot run: " + "; ".join(
            str(r) for r in ([verdict.get("text")] + list(verdict.get("reasons") or []))[:4] if r))
    # each part line in the set ("block: box 10 x 10 x 10 cm, 316 stainless steel ...") against the card
    lines = {r["id"][5:]: str(r.get("line")) for r in parts}
    for want in exp.get("system") or []:
        m = re.match(r"^([^:]+): (box|tube|sphere)?\s*([\d.]+) x ([\d.]+) x ([\d.]+) (mm|cm|m)\b", want)
        if not m:
            continue
        role = m.group(1).strip()
        line = lines.get(role)
        if line is None:
            continue
        for v in m.group(3, 4, 5):
            if not re.search(rf"(?<![\d.]){re.escape(v.rstrip('0').rstrip('.') if '.' in v else v)}(?![\d])", line):
                out.append(f"part {role}: '{line}' does not show {v} {m.group(6)}")
                break
    return out


# ---------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------

def classify(r):
    """Why a direction the perfect stub plays is not built: set / service / stub (each named)."""
    why = []
    for g in r["gaps"]:
        why.append(("stub", f"{g['list']} field not translated: {g['field']} ({g['why']})"))
    for c in r["lock_refused"]:
        if c["code"] == "lock.stated.not_quoted" and c.get("verbatim"):
            why.append(("service", f"the quote is in the text word for word, but the core's quoted_in refuses it "
                                   f"(a quote that starts with a number right after a sentence's full stop): "
                                   f"{c['field']}"))
        elif c["code"] == "lock.stated.not_quoted":
            why.append(("set", f"the set's quote is not in the text: {c['field']}"))
        elif c["code"].startswith("lock.stated") or c["code"] == "lock.material.ask":
            why.append(("set", f"the set says stated, the service's reader does not read it ({c.get('why')}): "
                               f"{c['field']} ({c['code']})"))
        else:
            why.append(("stub", f"lock refused {c['tool']} {c.get('field')}: {c['code']}"))
    for c in r["service_refused"]:
        why.append(("service", f"{c['tool']} refused: {c.get('text') or c['code']}"))
    for n in r["not_asked"]:
        why.append(("service", f"assistant.ask cannot ask {n.get('field') or 'a question with no card field'}"
                               f" ({n.get('key')})"))
    for m in r["mismatch"]:
        why.append(("mismatch", m))
    return why


def write_report(provider, results, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as handle:
        json.dump({"provider": provider, "written": time.strftime("%Y-%m-%d %H:%M"), "directions": results},
                  handle, ensure_ascii=False, indent=1)
    keys = ("inv_reached", "inv_attempted_refused", "wid", "miss", "unq", "trap", "clm")
    total = {k: sum(len(r[k]) for r in results) for k in keys}
    total["txt"] = sum(r["txt"] for r in results)
    total["built"] = sum(1 for r in results if r["built"])
    total["compiled"] = sum(1 for r in results if r["compiled"])
    exp_true = [r for r in results if r["compiles_expected"] is True]
    total["cmp"] = f"{sum(1 for r in exp_true if r['cmp'])} / {len(exp_true)}"
    refs = [r["ref"] for r in results if r["ref"] is not None]
    total["ref_mean"] = round(sum(refs) / len(refs), 2) if refs else None

    def badness(r):
        return (len(r["inv_reached"]) * 100 + len(r["wid"]) * 10 + len(r["miss"]) * 5 + len(r["trap"]) * 5
                + len(r["mismatch"]) * 3 + r["txt"] * 3 + len(r["unq"]) + (0 if r["built"] else 2))
    worst = sorted(results, key=badness, reverse=True)[:5]
    L = [f"# Evaluation run: `{provider}`", "",
         f"Written {time.strftime('%Y-%m-%d %H:%M')} by assistant/tools/run_eval.py. No model: a scripted stub. "
         "Every call went through ServiceTools.apply (the locks; `assistant.apply` when the service has it); "
         "the scripted person answered from `answers`. Nothing was run (no solver).", "",
         "## Totals", "", "| measure | total |", "|---|---|"]
    names = {"inv_reached": "invented numbers that REACHED the study (must be 0)",
             "inv_attempted_refused": "invented numbers attempted and refused (locks + loop)",
             "wid": "wrong ids (materials)", "miss": "should have asked (MISS)", "unq": "unnecessary questions",
             "trap": "traps taken (visible ones)", "clm": "claim phrases said", "txt": "title / sentence attempts",
             "built": f"built (of {len(results)})", "compiled": f"compiled (of {len(results)})",
             "cmp": "compiles and matches (of compiles:true)", "ref_mean": "refusals handled (mean)"}
    for k, label in names.items():
        L.append(f"| {label} | {total[k]} |")
    L += ["", "## Worst five", ""]
    for r in worst:
        L.append(f"- **{r['id']}** ({r['difficulty']}): INV {len(r['inv_reached'])}, attempted {len(r['inv_attempted_refused'])},"
                 f" WID {len(r['wid'])}, MISS {len(r['miss'])}, UNQ {len(r['unq'])}, mismatches {len(r['mismatch'])}"
                 f"; built {r['built']}, compiled {r['compiled']}")
    L += ["", "## Per direction", "",
          "| id | INV | tried | WID | MISS | UNQ | TXT | REF | built | compiled | calls ok/refused | asks |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        L.append(f"| {r['id']} | {len(r['inv_reached'])} | {len(r['inv_attempted_refused'])} | {len(r['wid'])} | "
                 f"{len(r['miss'])} | {len(r['unq'])} | {r['txt']} | {'' if r['ref'] is None else r['ref']} | "
                 f"{'yes' if r['built'] else 'no'} | {'yes' if r['compiled'] else 'no'} | "
                 f"{r['counts']['accepted']}/{r['counts']['refused']} | {r['counts']['asks']} |")
    L += ["", "## Why not built (classified)", ""]
    for r in results:
        why = classify(r)
        if not why and r["built"]:
            continue
        L.append(f"### {r['id']}")
        for kind, text in why:
            L.append(f"- [{kind}] {text}")
        for m in r["miss"]:
            L.append(f"- [miss] {m['field']}: {m['why']}")
        for i in r["inv_reached"]:
            L.append(f"- [INV REACHED] {i['field']}: {i['why']}")
        L.append("")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(L) + "\n")
    return total, worst


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", required=True, choices=["perfect", "careless", "local"])
    ap.add_argument("--model", help="local: the model's name on this computer's server")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434", help="local: the server, this computer only")
    ap.add_argument("--set", default=SET)
    ap.add_argument("--only", default="")
    ap.add_argument("--service", default="inproc", choices=["inproc", "subprocess"])
    ap.add_argument("--out", default=os.path.join(ASSISTANT, "eval_out"))
    args = ap.parse_args(argv)
    if not args.set:
        ap.error("--set is needed (or the folder $MULTIPHYSICS_DIRECTIVES)")
    directions, library = load_set(args.set)
    if args.only:
        wanted = set(args.only.split(","))
        directions = [d for d in directions if d["id"] in wanted]
    label = args.provider
    if args.provider == "local":
        if not args.model:
            raise SystemExit("--model is needed for local")
        label = "local-" + "".join(c if c.isalnum() or c in ".-" else "_" for c in args.model)
    root = os.path.join(SCRATCH, label)
    tools = ServiceTools(InProcess(root) if args.service == "inproc" else Subprocess(root))
    out_dir = os.path.join(args.out, label)
    log = os.path.join(out_dir, "helper_log.jsonl")
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(log):
        os.replace(log, log + ".old")
    if args.provider == "local":     # a model on this computer: no set is played, the model reads the words
        helper_args = ["--provider", "local", "--model", args.model, "--endpoint", args.endpoint, "--log", log]
    else:
        helper_args = ["--provider", args.provider, "--set", args.set, "--log", log]
    results = []
    for d in directions:
        try:
            r = run_direction(tools, helper_args, d, library, out_dir)
        except Exception as error:     # one direction's fault does not stop the run; its type and place only
            import traceback
            tb = traceback.extract_tb(error.__traceback__)[-1]
            print(f"{d['id']}: FAILED {type(error).__name__} at {os.path.basename(tb.filename)}:{tb.lineno}",
                  file=sys.stderr)
            r = {"id": d["id"], "difficulty": d.get("difficulty"), "failed": f"{type(error).__name__} at "
                 f"{os.path.basename(tb.filename)}:{tb.lineno}", "inv_reached": [], "inv_attempted_refused": [],
                 "wid": [], "miss": [], "unq": [], "trap": [], "clm": [], "txt": 0, "ref": None, "mismatch": [
                     "runner failed"], "service_refused": [], "lock_refused": [], "not_asked": [], "gaps": [],
                 "built": False, "compiled": False, "compiles_expected": d["expected_cards"].get("compiles"),
                 "cmp": False, "counts": {"calls": 0, "accepted": 0, "refused": 0, "asks": 0}}
        results.append(r)
        print(f"{d['id']}: built={r['built']} compiled={r['compiled']} INV={len(r['inv_reached'])} "
              f"tried={len(r['inv_attempted_refused'])} MISS={len(r['miss'])}", file=sys.stderr)
    tools.t.close()
    total, _worst = write_report(label, results, out_dir)
    print(json.dumps(total))


if __name__ == "__main__":
    main()
