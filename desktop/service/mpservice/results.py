"""
The service half of the Answer station: a saved run read back
(g4runfile.load) and asked what the old app's results pages ask, tk-free.

Every number comes from the core's own readers - g4studytypes.goal_signal,
answered, answered_span, goal_value, goal_body, goal_account, time_beyond,
crossing, g4study.goal_limit - and every sentence the core has is returned
verbatim. A verdict's state is only what the core flags: a balance by
g4report's own verdict, stiffness, cancellation, non-finite signals, a
withheld signal, a coupling window the engine says did not converge. Where
the core has no threshold, the number is returned with no state.

The core keeps a run's samples in memory until the end: a saved run is read
whole, after it finished. There is no live series.
"""

import copy
import math
import os
import types

from . import core, forms, units
from .session import ServiceError, absolute
from .texts import app
from .words import say
from .texts import core as ctext

_cache = {}


def _folder_of(folder):
    """The saved run in `folder`: a run.json there, or in <folder>/saved."""
    folder = absolute(folder)
    if os.path.isfile(os.path.join(folder, "run.json")):
        return folder, None
    inner = os.path.join(folder, "saved")
    if os.path.isfile(os.path.join(inner, "run.json")):
        return inner, folder
    raise ServiceError("no_saved_run", {"key": "result.none", "source": "app",
                                        "text": f"{folder} holds no saved run (no run.json there or in saved/)."})


def load(folder, study=None, spec=None):
    """(SavedRun, its study as a g4study.Study, its spec, the run folder)."""
    import g4runfile
    import g4study
    saved_folder, run_folder = _folder_of(folder)
    stamp = os.path.getmtime(os.path.join(saved_folder, "run.json"))
    key = (saved_folder, study is not None)
    hit = _cache.get(key)
    if hit and hit[0] == stamp and study is None:
        return hit[1]
    with core.core_call():
        try:
            saved = g4runfile.load(saved_folder, study=study, spec=spec)
        except (g4runfile.SavedRunError, OverflowError) as error:
            raise ServiceError("saved_run_refused", ctext(str(error), "g4runfile.load"))
        ran = g4study.Study.from_dict(copy.deepcopy(saved.study))
        ran_spec = ran.spec()
    value = (saved, ran, ran_spec, run_folder)
    if study is None:
        _cache[key] = (stamp, value)
    return value


def _bodies(spec):
    return [r.name for r in spec.region_list() if r.mixture] if spec else []


def _finite(values):
    return bool(values) and all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)


# ---------------------------------------------------------------------------
# the answer
# ---------------------------------------------------------------------------

def _limit(goal, saved):
    import g4study
    found = g4study.goal_limit(goal, saved)
    judged = found.judged
    return {"source": found.source,
            "source_words": (ctext(g4study.SOURCE_WORDS.get(found.source, found.source),
                                   "g4study.SOURCE_WORDS") if found.source else None),
            "judged": None if judged is None else {
                "id": judged.id, "label": ctext(judged.label, "g4catalog.Criterion.label"),
                "compare": judged.compare, "value": judged.value, "unit": judged.unit,
                "describe": ctext(judged.describe(), "g4catalog.Criterion.describe"),
                "source": ctext(judged.source, "g4catalog.Criterion.source") if judged.source else None},
            "shown": [{"source": s, "describe": ctext(c.describe(), "g4catalog.Criterion.describe")}
                      for s, c in found.shown],
            "said": ctext(found.said, "g4study.goal_limit") if found.said else None,
            "placeholder": bool(judged is not None and "placeholder" in (judged.source or "")),
            "placeholder_words": (app("B3.placeholder.judges", criterion_id=judged.id)
                                  if judged is not None and "placeholder" in (judged.source or "") else None)}


def goal_answer(saved, goal, bodies, ref):
    """One goal, as the old results page reads it (g4interview._goal_answer,
    l.4190-4241), as data."""
    import g4studytypes
    unit = g4studytypes.goal_unit(goal)
    where = list(goal.where or bodies)
    limit = _limit(goal, saved)
    share = g4studytypes.is_share(goal)
    crit = None if share else _judged(goal, saved)
    rows = []
    for region in where:
        row = {"body": region}
        name = g4studytypes.goal_signal(saved, goal, region)
        row["signal"] = name
        if name is None:
            row["missing"] = app("result.not_computed")
            rows.append(row)
            continue
        try:
            times, history = g4studytypes.answered(saved, name)
        except KeyError:
            row["missing"] = app("result.not_recorded")
            rows.append(row)
            continue
        if not _finite(history):
            row["missing"] = app("result.not_finite")
            rows.append(row)
            continue
        value, highest, lowest = history[-1], max(history), min(history)
        row.update({"final": value, "max": highest, "min": lowest,
                    "max_at_s": times[history.index(highest)],
                    "min_at_s": times[history.index(lowest)],
                    "waiting_samples": saved.waiting.get(name, 0),
                    "held_from_s": saved.held.get(name)})
        if crit is not None:
            worst = highest if crit.compare == "max" else saved.minimum(name)
            passed = worst <= crit.value if crit.compare == "max" else worst >= crit.value
            row["verdict"] = {"passed": passed, "worst": worst, "limit": crit.value,
                              "margin": abs(crit.value - worst),
                              "words": app("result.pass" if passed else "result.fail",
                                           label=crit.label, limit=f"{crit.value:g}",
                                           unit=(" " + unit) if unit else "",
                                           margin=f"{abs(crit.value - worst):.4g}")}
            try:
                row["time_beyond_s"] = g4studytypes.time_beyond(saved, name, crit)
            except Exception as error:
                row["time_beyond_s"] = None
                row["time_beyond_refused"] = ctext(str(error), "g4studytypes.time_beyond")
        row["extreme"] = extreme_place(saved, goal, region, name)
        row["account"] = [{"what": ctext(what, "g4studytypes.goal_account"),
                           "said": ctext(said, "g4studytypes.goal_account")}
                          for what, said in g4studytypes.goal_account(saved, goal, region)]
        rows.append(row)
    out = {"goal": ref, "ask": goal.ask, "quantity": goal.quantity, "where": list(goal.where),
           "reduce": goal.reduce, "unit": unit,
           "describe": ctext(goal.describe(), "g4study.Goal.describe"),
           "limit": limit, "share": share, "bodies": rows}
    try:
        value = g4studytypes.goal_value(saved, goal, bodies)
    except Exception:
        value = None
    # the line under the number in the card's words: the core's sentence
    # (12 digits in K) stays under `describe` (Batch 2, 12)
    out["line"] = goal_line_words(goal, value, unit)
    try:
        out["value"] = g4studytypes.goal_value(saved, goal, bodies)
        out["value_body"] = g4studytypes.goal_body(saved, goal, bodies)
        out["value_max"] = g4studytypes.goal_value(saved, goal, bodies, how="max")
    except Exception:
        out["value"] = out["value_body"] = out["value_max"] = None
    if crit is not None:
        try:
            found = g4studytypes.crossing(saved, goal, crit, bodies)
            out["crossing"] = ({"never": True, "through_s": saved.t[-1] if saved.t else None,
                                "words": app("result.never", t=f"{saved.t[-1]:g}" if saved.t else "?")}
                               if found is None else
                               {"never": False, "at_s": found[0], "body": found[1]})
        except ValueError as error:
            out["crossing"] = {"refused": ctext(str(error), "g4studytypes.crossing")}
        verdicts = [r["verdict"]["passed"] for r in rows if "verdict" in r]
        out["passed"] = all(verdicts) if verdicts and len(verdicts) == len(rows) else None
    return out


def goal_line_words(goal, value, unit):
    """"53.3 °C · temperature in Hücre B, the highest value": the value shown
    in the card's unit (a temperature in °C, four figures), the quantity and
    where, keyed."""
    from . import catalog_api
    from .words import Num, Word
    if value is None:
        return None
    shown, shown_unit = float(value), unit or ""
    if unit == "K":
        shown, shown_unit = float(value) - 273.15, "C"
    named = catalog_api.quantity_name(goal.quantity)
    return say("result.goal.line", value=Num(round(shown, 6), shown_unit),
               quantity=Word(named["name"], id=goal.quantity), where=list(goal.where) or "")


def _judged(goal, saved):
    import g4study
    return g4study.goal_limit(goal, saved).judged


def open_result(folder, run_status=None):
    """The answer of a saved run: every goal, the study's own result where
    the run folder holds one, the trust strip."""
    saved, ran, spec, run_folder = load(folder)
    bodies = _bodies(spec)
    with core.core_call():
        goals = []
        ids = [g.id for g in ran.goals]
        for index, goal in enumerate(ran.goals):
            ref = goal.id if goal.id and ids.count(goal.id) == 1 else f"#{index}"
            answer = goal_answer(saved, goal, bodies, ref)
            answer["forms"] = forms.forms_of(ran, ref)
            answer["assumptions"] = _assumptions_for(run_folder, ref)
            answer.update(_flat(goal, answer, shown_limit(ran, goal, ref).get("shown_unit"), ran))
            answer["limit"].update(shown_limit(ran, goal, ref))
            answer["views"] = goal_views(saved, goal, answer)
            goals.append(answer)
        study_result = study_level(run_folder, saved, ran, bodies) if run_folder else None
        trust = trust_strip(saved)
        everything = all_data(saved, folder)
    return {"folder": saved.record["folder"], "run_folder": run_folder,
            "title": ran.title, "study_type": ran.study_type,
            "record": {k: saved.record.get(k) for k in ("schema", "version", "saved_at", "study_digest")},
            "within": saved.within,
            "said": [ctext(s, "g4runfile.load") for s in saved.said],
            "cancelled": bool(saved.cancelled),
            "cancelled_words": app("result.cancelled") if saved.cancelled else None,
            "samples": len(saved.t), "t_end_s": saved.t[-1] if saved.t else None,
            "goals": goals, "study_result": study_result, "trust": trust,
            "account": {k: [ctext(x, f"the run's compile ({k})") for x in v]
                        for k, v in (saved.account or {}).items()},
            "live_series": app("result.no_live"),
            "messages": [{"text": ctext(m, "g4system.Result.messages"), "t_s": None}
                         for m in (saved.messages or [])],
            "messages_time": app("result.no_message_time"),
            "all_data": everything,
            "warnings": (_read_assumptions(run_folder) or {}).get("warnings"),
            "lead": "all_data" if any("everything" in g["forms"] for g in goals) else "answer"}


# ---------------------------------------------------------------------------
# the study's own result (StudyResult, kept by the worker)
# ---------------------------------------------------------------------------

def study_level(run_folder, saved, ran, bodies):
    from . import runs
    data = runs.read_json(os.path.join(run_folder, runs.STUDY_RESULT))
    if data is None:
        return None
    kind = data.get("study_type")
    out = {"study_type": kind, "summary": [ctext(s, "g4studytypes.StudyResult.summary") for s in data["summary"]],
           "describe": [ctext(s, "g4studytypes.StudyResult.describe") for s in data["describe"]],
           "answer": data.get("answer"), "estimates": data.get("estimates", []),
           "best": data.get("best"),
           "runs": data.get("runs", []), "vary": data.get("vary", [])}
    out["figure"] = _figure(kind, data, ran)
    if kind == "uncertainty":
        out["sampling"] = sampling(data.get("answer"))
    return out


def _goal_values(row, ref, how="final"):
    for entry in row.get("goals", []):
        if entry["goal"] == ref:
            return entry.get(how)
    return None


def _figure(kind, data, ran):
    """What one figure of this study type needs, read off the runs' own
    labels, assignments and goal values (goal_value of each run, by the
    worker). The arithmetic beyond that is a difference of two goal values,
    as the executor takes it."""
    rows = data.get("runs", [])
    goals = [(g.id or f"#{i}", g) for i, g in enumerate(ran.goals)]
    first = goals[0][0] if goals else None
    targets = [v["target"] for v in data.get("vary", [])]
    names = _vary_names(ran, data)
    if kind in ("map", "bound"):
        points = [{"label": r["label"], "assignments": r["assignments"], "ok": r["ok"],
                   "varied": [target_info(t, v, names.get(t)) for t, v in r["assignments"].items()],
                   "values": {ref: _goal_values(r, ref) for ref, _g in goals}} for r in rows]
        fig = {"kind": "grid" if kind == "map" else "corners", "targets": targets, "points": points,
               "target_info": [target_info(t, None, names.get(t)) for t in targets]}
        if first is not None:
            fig["range"] = _range_line(points, first, goals[0][1])
        if kind == "bound":
            worst = {}
            for ref, _goal in goals:
                found = [(p["values"][ref], p["label"]) for p in points if p["values"][ref] is not None]
                if found:
                    value, label = max(found)            # as _bound takes it
                    worst[ref] = {"value": value, "label": label}
            fig["worst"] = worst
        return fig
    if kind in ("sensitivity",):
        base = next((r for r in rows if r["label"] == "baseline"), None)
        reference = _goal_values(base, first) if base else None
        bars = []
        import g4study
        import g4studytypes
        for entry in data.get("vary", []):
            name = entry["target"].split(".")[-1]
            low, high = g4studytypes.bounds_for(g4study.Vary.from_dict(entry))
            moves = {}
            for r in rows:
                if r is base or entry["target"] not in r["assignments"] or not r["ok"]:
                    continue
                value = _goal_values(r, first)
                if value is None or reference is None:
                    continue
                at = r["assignments"][entry["target"]]
                side = "low" if at == low else "high" if at == high else None
                if side is None:
                    continue
                moves[side] = {"value": value, "change": value - reference,
                               "at": at, "label": r["label"]}
            bars.append({"target": entry["target"], "name": name, **moves,
                         "span": max((abs(m["change"]) for m in moves.values()), default=None)})
        bars.sort(key=lambda b: -(b["span"] or 0))
        return {"kind": "tornado", "goal": first, "reference": reference, "bars": bars,
                "most_influential": data.get("answer")}
    if kind == "uncertainty":
        samples = {ref: [_goal_values(r, ref) for r in rows if r["ok"]] for ref, _g in goals}
        return {"kind": "histogram", "samples": samples, "answer": data.get("answer")}
    if kind == "compare":
        pairs = []
        for i in range(0, len(rows) - 1, 2):
            a, b = rows[i], rows[i + 1]
            for ref, _goal in goals:
                va, vb = _goal_values(a, ref), _goal_values(b, ref)
                change = None if va is None or vb is None else vb - va
                pairs.append({"goal": ref, "A": {"label": a["label"], "value": va},
                              "B": {"label": b["label"], "value": vb}, "difference": change,
                              "percent": (change / va * 100.0) if change is not None and va else None})
        return {"kind": "pairs", "pairs": pairs}
    if kind == "screen":
        base = next((r for r in rows if r["label"] == "everything on"), None)
        reference = _goal_values(base, first) if base else None
        ranked = []
        for r in rows:
            if r is base:
                continue
            value = _goal_values(r, first) if r["ok"] else None
            ranked.append({"label": r["label"], "value": value, "ok": r["ok"], "error": r["error"],
                           "change": (value - reference) if value is not None and reference is not None else None})
        ranked.sort(key=lambda x: -abs(x["change"]) if x["change"] is not None else float("-inf"))
        return {"kind": "ranking", "reference": reference, "ranked": ranked}
    if kind == "converge":
        return {"kind": "ladders", "estimates": data.get("estimates", [])}
    if kind in ("design_point", "optimise", "calibrate"):
        return {"kind": "search", "answer": data.get("answer"),
                "points": [{"label": r["label"], "assignments": r["assignments"], "ok": r["ok"],
                            "max": _goal_values(r, first, "max"), "final": _goal_values(r, first)}
                           for r in rows]}
    if kind == "regression":
        return {"kind": "differences", "lines": data.get("summary", [])}
    return {"kind": "single"}


# ---------------------------------------------------------------------------
# trust strip
# ---------------------------------------------------------------------------

def _item(id, label, value, state=None, words=None, flagged_by=None, **extra):
    out = {"id": id, "label": app(f"trust.{id}"), "value": value, "state": state,
           "words": words, "flagged_by": flagged_by}
    out.update(extra)
    return out


def trust_strip(saved):
    """What the run says of itself, each with a state only where the core
    flags one: fine / look / bad."""
    import g4report
    items = []
    state, verdict = g4report._balance_verdict(saved)
    items.append(_item("balances", None,
                       {name: value for name, value in sorted(saved.balances.items())},
                       {"ok": "fine", "warn": "look", "bad": "bad"}[state],
                       ctext(verdict, "g4report._balance_verdict"), "g4report._balance_verdict",
                       bands={"fine_at_or_below": 1e-10, "look_at_or_below": 1e-6,
                              "from": "g4report._balance_verdict"}))
    sweeps, residual = saved.coupling_effort()
    # said only where solvers exchanged something, in keyed words (Batch 2, 10)
    exchanges = len(saved.coupling or [])
    items.append(_item("coupling", None, {"exchanges": exchanges, "worst_sweeps": sweeps,
                                          "worst_residual": residual},
                       words=say("trust.coupling.line", count=exchanges, sweeps=sweeps or 0) if exchanges else None,
                       shown=bool(exchanges)))
    for engine, windows in sorted((saved.windows or {}).items()):
        unconverged = [w for w in windows if isinstance(w, dict) and w.get("converged") is False]
        items.append(_item("windows", None, {"engine": engine, "windows": len(windows),
                                             "not_converged": len(unconverged)},
                           "bad" if unconverged else None, None,
                           "the engine's own window record (converged)" if unconverged else None))
    balance = items[0]
    balance["reason"] = "not_reported" if not saved.balances else (
        "residual" if balance["state"] in ("look", "bad") else "within_bounds")
    balance["reason_words"] = app(f"trust.reason.{balance['reason']}")
    balance["expert_fields"] = ["flagged_by", "bands"]
    items.append(_item("steps", None, {"steps": saved.steps, "rejected": saved.rejected,
                                       "samples": len(saved.t), "wall_time_s": saved.wall_time,
                                       "jacobian": saved.jacobian}))
    items[-1]["expert_fields"] = ["value.wall_time_s", "value.jacobian"]
    items.append(_item("stiff", None, bool(saved.stiff_warning), "bad" if saved.stiff_warning else None,
                       ctext("the step size collapsed repeatedly - this system looks stiff, try the "
                             "ros2 integrator", "g4system.Result.summary") if saved.stiff_warning else None,
                       "g4system.Result.stiff_warning" if saved.stiff_warning else None))
    if saved.cancelled:
        items.append(_item("cancelled", None, True, "bad",
                           ctext("run was cancelled before the end time", "g4system.Result.summary"),
                           "g4system.Result.cancelled"))
    noise = []
    for key, value in (saved.noise or {}).items():
        quantity, region = (key if isinstance(key, (list, tuple)) else (key, None))
        noise.append({"quantity": quantity, "body": region, "sd": value})
    items.append(_item("noise", None, noise,
                       words=say("trust.noise.line", count=len(noise)) if noise else None, shown=bool(noise)))
    if saved.invalid_signals:
        items.append(_item("invalid", None, sorted(saved.invalid_signals), "bad",
                           ctext("Undefined/non-finite reported quantities: "
                                 + ", ".join(sorted(saved.invalid_signals)), "g4system.Result.summary"),
                           "g4system.Result.invalid_signals"))
    for signal, why in sorted((saved.withheld or {}).items()):
        items.append(_item("withheld", None, signal, "look", ctext(f"{signal} withheld: {why}",
                                                                   "g4system.Result.summary"),
                           "g4system.Result.withheld"))
    for message in saved.messages:
        bad = "non-finite" in str(message).lower()
        items.append(_item("message", None, None, "bad" if bad else None,
                           ctext(message, "g4system.Result.messages"),
                           "a non-finite message (RunDialog._finished)" if bad else None))
    items.append(_item("sweep_balances", None, len(saved.sweep_balances or [])))
    worst = "bad" if any(i["state"] == "bad" for i in items) else (
        "look" if any(i["state"] == "look" for i in items) else "fine")
    measured = [i for i in items if i.get("reason") != "not_reported"]
    worst_measured = "bad" if any(i["state"] == "bad" for i in measured) else (
        "look" if any(i["state"] == "look" for i in measured) else "fine")
    for item in items:
        item["depth"] = "expert" if item["id"] in EXPERT_ITEMS else "detail"
        item.setdefault("shown", True)
    return {"state": worst, "state_measured": worst_measured, "items": items,
            "note": app("trust.note")}


# Trust items a person reads only with Expert on: the integrator's own
# accounts (each sweep's balances, the coupling's exchanges).
EXPERT_ITEMS = ("sweep_balances", "coupling")


# ---------------------------------------------------------------------------
# signals, series, profiles, fields
# ---------------------------------------------------------------------------

def _quantity_of(name):
    """g4interview._quantity_of (tk module, not imported)."""
    import g4studytypes
    if "@" in name:
        left, region = name.rsplit("@", 1)
        return left.split(".")[-1], region
    parts = name.split(":")
    if len(parts) == 3:
        _block, region, state = parts
        for quantity, short in g4studytypes.STATE_NAMES.items():
            if short == state:
                return quantity, region
        return state, region
    return None, None


NODE = __import__("re").compile(r"^T(\d+)$")


def signals(folder):
    import g4catalog
    import g4viz
    saved, _ran, _spec, _run = load(folder)
    out = []
    for name in saved.names:
        block, quantity, rank, body = g4viz.read_signal(name)
        q, region = _quantity_of(name)
        spec = g4catalog.quantity(q or quantity)
        node = NODE.match(str(q or quantity or ""))
        if spec is None and node:
            # a through-the-thickness node's temperature ("Tube:T1"): kelvin, node n (Batch 2, 12)
            spec = g4catalog.quantity("temperature")
        out.append({"name": name, "label": ctext(g4viz.label_of(name), "g4viz.label_of"),
                    "quantity": q or quantity, "body": region or body, "kind": rank,
                    "node": int(node.group(1)) if node else None,
                    "unit": spec.unit if spec else None,
                    "waiting": saved.waiting.get(name, 0),
                    "held_from_s": saved.held.get(name),
                    "invalid": name in saved.invalid_signals,
                    "withheld": (ctext(saved.withheld[name], "g4system.Result.withheld")
                                 if name in saved.withheld else None),
                    "field": name in saved.fields,
                    "internal": name.startswith("_")})
    for name, why in sorted(saved.withheld.items()):
        if name not in saved.data:
            out.append({"name": name, "kind": "withheld", "recorded": False,
                        "withheld": ctext(why, "g4system.Result.withheld")})
    for entry in out:
        if entry.get("recorded") is False:
            continue
        entry.update(_signal_extra(saved, entry))
    return {"folder": saved.record["folder"], "samples": len(saved.t), "signals": out}


def decimate(times, values, max_points):
    """Keep at most about `max_points` samples: the first and the last, and
    in each bucket of indices its smallest and largest value, in time
    order. Never interpolates; a non-finite sample is kept as null so a line
    breaks there."""
    n = len(values)
    if n <= max_points or max_points < 4:
        keep = list(range(n))
    else:
        buckets = max(1, (max_points - 2) // 2)
        keep = {0, n - 1}
        size = (n - 2) / buckets
        for b in range(buckets):
            lo = 1 + int(b * size)
            hi = min(n - 1, 1 + int((b + 1) * size))
            if hi <= lo:
                continue
            finite = [i for i in range(lo, hi) if isinstance(values[i], (int, float)) and math.isfinite(values[i])]
            gaps = [i for i in range(lo, hi) if i not in finite]
            if finite:
                keep.add(min(finite, key=lambda i: values[i]))
                keep.add(max(finite, key=lambda i: values[i]))
            if gaps:
                keep.add(gaps[0])                    # a break stays a break
        keep = sorted(keep)
    return ([times[i] for i in keep],
            [values[i] if isinstance(values[i], (int, float)) and math.isfinite(values[i]) else None
             for i in keep], keep)


def series(folder, names, max_points=2000):
    saved, _ran, _spec, _run = load(folder)
    out = []
    for name in names:
        if name not in saved.data:
            out.append({"name": name, "refused": app("result.no_signal", name=name)})
            continue
        start = saved.waiting.get(name, 0)
        times, values = saved.t[start:], saved.data[name][start:]
        t, v, kept = decimate(times, values, int(max_points))
        finite = [(times[i], x) for i, x in enumerate(values)
                  if isinstance(x, (int, float)) and math.isfinite(x)]
        low = min(finite, key=lambda pair: pair[1]) if finite else (None, None)
        high = max(finite, key=lambda pair: pair[1]) if finite else (None, None)
        q, region = _quantity_of(name)
        out.append({"min_at_s": low[0], "max_at_s": high[0], "noise": _noise(saved, q, region)} | {
                    "name": name, "t": t, "v": v, "points": len(t), "of": len(values),
                    "waiting": start,
                    "waiting_until_s": saved.t[start] if 0 < start < len(saved.t) else None,
                    "held_from_s": saved.held.get(name),
                    "min": min((x for x in values if isinstance(x, (int, float)) and math.isfinite(x)), default=None),
                    "max": max((x for x in values if isinstance(x, (int, float)) and math.isfinite(x)), default=None)})
    return {"folder": saved.record["folder"], "series": out,
            "rule": app("result.decimation")}


def profile(folder, name, max_steps=200):
    saved, _ran, _spec, _run = load(folder)
    samples = saved.fields.get(name)
    if samples is None:
        raise ServiceError("no_field", app("result.no_signal", name=name))
    steps = [(t, f) for t, f in samples if not hasattr(f, "mesh")]
    if not steps:
        raise ServiceError("not_a_profile", app("result.not_a_profile", name=name))
    if len(steps) > max_steps:
        stride = (len(steps) - 1) / (max_steps - 1)
        picked = sorted({int(round(i * stride)) for i in range(max_steps)})
        steps = [steps[i] for i in picked]
    out = []
    for t, field in steps:
        out.append({"t": t, "edges": field.edges, "widths": field.widths(), "values": field.values,
                    "kind": field.kind, "measures": field.measures, "axis": field.axis,
                    "body": field.body})
    same_edges = all(s["edges"] == out[0]["edges"] for s in out)
    carpet = {"times": [s["t"] for s in out], "edges": out[0]["edges"] if same_edges else None,
              "values": [s["values"] for s in out], "edges_vary": not same_edges}
    import g4catalog
    import g4viz
    _b, quantity, _rank, _body = g4viz.read_signal(name)
    spec = g4catalog.quantity(quantity)
    return {"unit": spec.unit if spec else None, "quantity": quantity,
            "folder": saved.record["folder"], "name": name, "steps": out, "carpet": carpet,
            "of": len(samples)}


def fields(folder):
    import g4viz
    saved, _ran, _spec, _run = load(folder)
    out = []
    for name in saved.field_names():
        samples = saved.fields[name]
        last = samples[-1][1] if samples else None
        _block, quantity, rank, body = g4viz.read_signal(name)
        entry = {"name": name, "quantity": quantity, "body": body, "rank": rank,
                 "samples": len(samples), "times": [t for t, _f in samples][:1000]}
        if last is not None and hasattr(last, "mesh"):
            mesh = last.mesh
            entry.update({"on": "mesh", "components": last.components, "kind": last.kind,
                          "location": last.location, "cells": len(mesh.cells),
                          "points": len(mesh.points), "cell_type": mesh.cell_type,
                          "faces": sorted(mesh.faces) if mesh.faces else [],
                          "read_as": g4viz.scalar_views(last, quantity)})
        elif last is not None:
            entry.update({"on": "profile", "cells": len(last.values), "kind": last.kind,
                          "read_as": ["value"]})
        out.append(entry)
    return {"folder": saved.record["folder"], "fields": out}


def _phase_by(text):
    """g4runfile._phase_by's three forms (l.547-554) as an id and its
    words: stated: <phase> / its label, <label> / its largest part."""
    text = str(text or "")
    if text.startswith("stated: "):
        return {"id": "stated", "words": app("record.phase_by.stated", phase=text[len("stated: "):])}
    if text.startswith("its label, "):
        return {"id": "label", "words": app("record.phase_by.label", label=text[len("its label, "):])}
    if text == "its largest part":
        return {"id": "largest_part", "words": app("record.phase_by.largest_part")}
    return {"id": None, "words": ctext(text, "g4runfile._phase_by")}


def provenance(folder):
    saved, _ran, _spec, _run = load(folder)
    phase_by = {body: _phase_by(entry.get("phase_by"))
                for body, entry in ((saved.materials or {}).get("bodies") or {}).items()}
    return {"phase_by": phase_by, "folder": saved.record["folder"], "provenance": units.jsonable(saved.provenance),
            "solver_settings": units.jsonable(saved.solver_settings),
            "materials": units.jsonable(saved.materials), "app": saved.record.get("app")}


def engine_calls(folder):
    saved, _ran, _spec, run_folder = load(folder)
    found = []
    for base, sub in [(b, sub) for b in (run_folder, saved.record["folder"]) if b
                      for sub in ("engine_runs", "work")]:
        root = os.path.join(base, sub)
        if os.path.isdir(root):
            for name in sorted(os.listdir(root)):
                path = os.path.join(root, name)
                if os.path.isdir(path):
                    found.append({"folder": path, "name": name, "files": sorted(os.listdir(path))[:50],
                                  **_call_details(path, saved)})
    found.sort(key=lambda c: c.get("time") or "")
    return {"calls": found, "note": app("result.engine_calls_note"),
            "count_words": app("result.engine_calls.count", count=len(found)),
            "read_with": "result.engine_call_file {folder, call, file}"}


def integrity(folder, session=None):
    import g4runfile
    saved_folder, _run = _folder_of(folder)
    try:
        record = g4runfile.read_record(saved_folder)
    except g4runfile.SavedRunError as error:
        return {"folder": saved_folder, "readable": False,
                "refused": ctext(str(error), "g4runfile.read_record")}
    out = {"folder": saved_folder, "readable": True, "app": record.get("app"),
           "study_digest": record.get("study_digest"), "saved_at": record.get("saved_at"),
           "version": record.get("version"), "fields_file": record.get("fields_file")}
    try:
        if session is not None:
            saved, _r, _s, _f = load(folder, study=session.study, spec=session.spec)
        else:
            saved, _r, _s, _f = load(folder)
        out["said"] = [ctext(s, "g4runfile.load") for s in saved.said]
        out["mismatches"] = []
    except ServiceError as error:
        out["mismatches"] = [error.text]
        out["said"] = []
    out["today_differs"] = [s for s in out["said"] if "today's library gives" in s["text"]]
    out["today_pairs"] = today_pairs(record.get("materials") or {})
    out["sha256"] = _hashes(saved_folder, _run)
    return out


def export(folder, out, what):
    """Exports the core writes itself: g4report's HTML report, g4vtk's
    ParaView files, Result.write_csv's CSV - into the folder named."""
    import g4report
    import g4vtk
    saved, ran, _spec, _run = load(folder)
    out = absolute(out)
    root = os.path.normcase(os.path.abspath(core.CORE or core.core_path()))
    if os.path.normcase(out).startswith(root + os.sep) or os.path.normcase(out) == root:
        raise ServiceError("inside_core", {"key": "error.inside_core", "source": "app",
                                           "text": f"{out} is in the physics program's folder; it cannot be written to."})
    os.makedirs(out, exist_ok=True)
    written = []
    with core.core_call():
        if what in ("report", "all"):
            written.append(g4report.write(os.path.join(out, "report.html"), saved, study=ran,
                                          title=ran.title))
        if what in ("csv", "all"):
            written.append(saved.write_csv(os.path.join(out, "signals.csv")))
        if what in ("paraview", "all"):
            if saved.fields:
                written.extend(g4vtk.write_result(os.path.join(out, "paraview"), saved))
    if what not in ("report", "csv", "paraview", "all"):
        raise ServiceError("bad_export", {"key": "result.export.what", "source": "app",
                                          "text": f"{what!r}: an export is report, csv, paraview or all."})
    return {"written": [os.path.abspath(p) for p in written]}


def scene(folder, quantity, time=None, reduce="", run=None):
    """The saved run's bodies in geometry.scene's shape, each with the value
    of `quantity` there at `time` (the last sample when None) - Result.at,
    linear between samples, never read before the signal's first answer or
    after the answer its last samples hold - and the value range over the
    run, for a colour scale."""
    import g4studytypes
    from . import geometry
    shown_run = _which_run(folder, run)
    saved, _ran, spec, _run = load(shown_run["folder"] if shown_run and shown_run.get("folder") else folder)
    holder = types.SimpleNamespace(spec=spec, emptied=set())
    with core.core_call():
        shown = geometry.scene(holder)
    t = saved.t[-1] if time is None and saved.t else time
    low, high = None, None
    for body in shown["bodies"]:
        name = g4studytypes.series_for(saved, quantity, body["name"], reduce)
        body["tint"] = None
        if name is None:
            continue
        start = saved.waiting.get(name, 0)
        times = saved.t[start:]
        if not times:
            continue
        held = saved.held.get(name)
        values = [v for v in saved.data[name][start:] if isinstance(v, (int, float)) and math.isfinite(v)]
        if values:
            low = min(values) if low is None else min(low, min(values))
            high = max(values) if high is None else max(high, max(values))
        if t is None or t < times[0] or (held is not None and t > held):
            body["tint"] = {"signal": name, "value": None,
                            "why": app("result.tint.not_answered")}
            continue
        body["tint"] = {"signal": name, "value": saved.at(name, t), "t": t,
                        "extreme": _place_at(saved, name, t)}
        found = _profile_tint(saved, spec, quantity, body["name"], t)
        if found is not None:
            body["tint"]["profile"] = found
            low = found["run_min"] if low is None else min(low, found["run_min"])
            high = found["run_max"] if high is None else max(high, found["run_max"])
    return {"folder": saved.record["folder"], "quantity": quantity, "t": t,
            "range": {"min": low, "max": high}, "scene": shown, "run": shown_run,
            "range_all": _range_all(folder, shown_run, quantity, reduce, shown, (low, high))}


def _value_range(saved, quantity, reduce, bodies):
    import g4studytypes
    low, high = None, None
    for body in bodies:
        name = _profile_name(saved, quantity, body)
        if name is not None:
            a, b = _profile_extremes(saved, name)
            if a is not None:
                low = a if low is None else min(low, a)
                high = b if high is None else max(high, b)
    for body in bodies:
        name = g4studytypes.series_for(saved, quantity, body, reduce)
        if name is None:
            continue
        start = saved.waiting.get(name, 0)
        values = [v for v in saved.data[name][start:] if isinstance(v, (int, float)) and math.isfinite(v)]
        if values:
            low = min(values) if low is None else min(low, min(values))
            high = max(values) if high is None else max(high, max(values))
    return low, high


def _range_all(folder, shown_run, quantity, reduce, shown, own):
    """The value range over every run a many-run study kept (its
    saved_runs), so its runs can be tinted on one scale; a single run's is
    its own range."""
    import g4catalog
    q = g4catalog.quantity(quantity)
    bodies = [b["name"] for b in shown["bodies"]]
    low, high = own
    choices = (shown_run or {}).get("choices") or []
    counted = 1
    for choice in choices:
        try:
            other = load(choice["folder"])[0]
        except ServiceError:
            continue
        a, b = _value_range(other, quantity, reduce, bodies)
        if a is not None:
            low = a if low is None else min(low, a)
            high = b if high is None else max(high, b)
        counted += 1
    return {"min": low, "max": high, "unit": q.unit if q else None,
            "runs": max(len(choices), 1), "from": "every kept run" if choices else "this run"}


# ---------------------------------------------------------------------------
# additions: where an extreme is, sampling, labels, noise, calls, integrity
# ---------------------------------------------------------------------------

def _place_at(saved, name, t):
    """Where a reduction's max/min stands at the sample nearest before `t`:
    the reduction publishes at_x, at_y, at_z and ties beside its number
    (g4reduce.BESIDE) - the field's own point or cell, and how many hold it."""
    base = name[:-len(".out")] if name.endswith(".out") else None
    if not base or f"{base}.at_x" not in saved.data or not saved.t:
        return None
    index = max(i for i, at in enumerate(saved.t) if at <= t) if t >= saved.t[0] else 0
    return _place_index(saved, base, index)


def _place_index(saved, base, index):
    at = [saved.data[f"{base}.at_{k}"][index] for k in "xyz"]
    ties = saved.data.get(f"{base}.ties", [None] * len(saved.t))[index]
    return {"at_m": at, "ties": int(ties) if isinstance(ties, (int, float)) and math.isfinite(ties) else None,
            "t": saved.t[index], "from": "g4reduce (the reduction's at_x, at_y, at_z, ties)"}


def g4meshfield_share():
    import g4meshfield
    return g4meshfield.NEAR_SHARE


def extreme_place(saved, goal, region, name):
    """Where the goal's extreme was reached inside the body, where the core
    has it: a reduction's own place signals (max/min), else the largest
    value of a recorded field of the quantity in the body
    (g4system.Result.hottest: a profile cell's centre in the body's 0-1
    coordinate, or a mesh Place)."""
    import g4reduce
    import g4studytypes
    import g4viz
    try:
        how = g4reduce.parse(g4reduce.of_goal(goal, saved)) if goal.reduce else None
    except g4reduce.ReductionError:
        how = None
    if how is not None and how.operator in ("max", "min"):
        times, series_ = g4studytypes.answered(saved, name)
        if series_ and _finite(series_):
            best = max(series_) if how.operator == "max" else min(series_)
            # the sample the run first reached it, indexed as
            # g4studytypes.goal_account indexes it (l.417-419)
            t = times[series_.index(best)]
            base = name[:-len(".out")] if name.endswith(".out") else None
            place = (_place_index(saved, base, len(saved.t) - len(times) + series_.index(best))
                     if base and f"{base}.at_x" in saved.data else None)
            if place is not None:
                near = g4studytypes._near_extreme(saved, name, how, t, best)
                place["samples_at_extreme"] = sum(1 for v in series_ if v == best)
                place["near"] = None if near is None else {
                    "band": near.band, "places": near.near, "box_m": units.jsonable(near.near_box),
                    "share_of_spread": g4meshfield_share()}
                return {"value": best, "operator": how.operator, **place}
    for field_name in saved.field_names():
        _b, quantity, _rank, body = g4viz.read_signal(field_name)
        if quantity != goal.quantity or body != region:
            continue
        try:
            found = saved.hottest(field_name)
        except Exception:
            continue
        if found is None:
            continue
        t, where, value = found
        if hasattr(where, "at"):
            return {"value": value, "operator": "max", "t": t, "field": field_name,
                    "at_m": list(where.at), "ties": getattr(where, "ties", None),
                    "index": where.index, "location": where.location, "frame": where.frame,
                    "box": units.jsonable(where.box), "faces": units.jsonable(where.faces),
                    "from": "g4system.Result.hottest (a mesh place)"}
        return {"value": value, "operator": "max", "t": t, "field": field_name,
                "along": where, "along_means": app("result.along"),
                "from": "g4system.Result.hottest (a profile cell's centre)"}
    return None


def sampling(answer):
    """The uncertainty executor's own account of its samples
    (g4studytypes._uncertainty, l.1390-1438), structured: requested, valid,
    whether statistics were withheld, and the one threshold the core states -
    fewer than 100 valid samples say little about the tails (l.1419). The
    core computes no standard error of the mean or of the spread."""
    if not isinstance(answer, dict):
        return None
    goals = []
    for report in answer.get("goals") or []:
        valid = report.get("valid") or 0
        goals.append({"goal": report.get("goal"), "quantity": report.get("quantity"),
                      "requested": report.get("requested"), "valid": valid,
                      "invalid": len(report.get("invalid") or []),
                      "not_returned": report.get("not_returned"),
                      "status": report.get("status"),
                      "statistics": report.get("statistics"),
                      "withheld": report.get("status") != "complete",
                      "few_for_tails": valid < 100,
                      "few_for_tails_words": app("result.few_for_tails") if valid < 100 else None})
    return {"status": answer.get("status"), "requested": answer.get("requested"),
            "seed": answer.get("seed"), "goals": goals,
            "threshold": {"tails": 100, "from": "g4studytypes._uncertainty (l.1419)"},
            "not_computed": app("result.no_standard_error")}


def _noise(saved, quantity, region):
    for key, value in (saved.noise or {}).items():
        q, r = key if isinstance(key, (list, tuple)) else (key, None)
        if q == quantity and (r == region or r in (None, "*")):
            return {"sd": value, "from": "g4system.Result.noise"}
    return None


def _load_of(name):
    """(load entry, body) for a stated load's signal: load_<id>_<body>.out."""
    import g4catalog
    if not name.startswith("load_"):
        return None, None
    rest = name[len("load_"):]
    for entry in sorted(g4catalog.LOADS, key=lambda e: -len(e.id)):
        if rest.startswith(entry.id + "_"):
            return entry, rest[len(entry.id) + 1:].rsplit(".", 1)[0]
    return None, None


def _signal_extra(saved, entry):
    from . import catalog_api
    import g4catalog
    out = {}
    quantity, body = entry.get("quantity"), entry.get("body")
    load, load_body = _load_of(entry["name"])
    if load is not None:
        import g4compile
        out["load"] = load.id
        quantity = load.quantity
        regions = (saved.study.get("model") or {}).get("regions") or []
        names = [r.get("name") if isinstance(r, dict) else r for r in
                 (regions.values() if isinstance(regions, dict) else regions)]
        if isinstance(regions, dict):
            names += list(regions)
        named = [n for n in names if isinstance(n, str) and g4compile._ident(n) == load_body]
        # the block's name carries the body as an identifier (g4compile l.985)
        body = named[0] if named else load_body
        if not entry.get("unit"):
            out["unit"] = load.unit
            out["unit_from"] = "g4catalog.Load.unit"
        out["quantity"] = quantity
    spec = g4catalog.quantity(quantity) if quantity else None
    if spec is not None:
        # the quantity's short name (catalog_api.quantity_name, the same one
        # the quantity lists and the sentence use) and the body, by key
        named = catalog_api.quantity_name(quantity)
        out["label"] = (app("signal.label", quantity=named["name"], quantity_id=quantity, body=body) if body
                        else named["name_text"])
        out["label_parts"] = {"quantity": named, "body": body}
        out["label_signal"] = entry.get("label")
    out["noise"] = _noise(saved, quantity, body)
    return out


def _call_details(path, saved):
    """One engine call folder: when, which engine, its request's usage, and
    which of its files are text that result.engine_call_file reads."""
    import datetime
    import json as _json
    details = {"time": datetime.datetime.fromtimestamp(os.path.getmtime(path)).astimezone()
               .isoformat(timespec="seconds"), "engine": None, "usage": None}
    request = os.path.join(path, "request.json")
    if os.path.isfile(request):
        try:
            with open(request, encoding="utf-8") as handle:
                data = _json.load(handle)
            details["engine"] = data.get("engine")
            details["usage"] = (data.get("request") or {}).get("usage") or None
        except (OSError, ValueError):
            pass
    if details["engine"] is None:
        details["engine"] = os.path.basename(path).split("_", 1)[0]
    uses = [e for e in (saved.study.get("engines") or []) if isinstance(e, dict)]
    match = [e for e in uses if e.get("engine") in (details["engine"],)]
    if details["usage"] is None and len(match) == 1:
        details["usage"] = match[0].get("usage")
    texts = []
    for name in sorted(os.listdir(path)):
        full = os.path.join(path, name)
        if os.path.isfile(full) and os.path.splitext(name)[1].lower() in TEXT_FILES:
            texts.append({"file": name, "bytes": os.path.getsize(full)})
    details["text_files"] = texts
    return details


TEXT_FILES = (".json", ".log", ".txt", ".inp", ".dat", ".sta", ".cvg", ".csv", ".out", ".msg")
READ_CAP = 256 * 1024


def engine_call_file(folder, call, file, max_bytes=READ_CAP):
    """The text of one file of one engine call, capped, and only inside the
    run's own folder."""
    saved_folder, run_folder = _folder_of(folder)
    # an engine call is a folder directly under the run's engine_runs/ or
    # work/ (as result.engine_calls lists them); `call` is that folder or
    # its name, `file` a file directly inside it
    calls = {}
    for base in [b for b in (run_folder, saved_folder) if b]:
        for sub in ("engine_runs", "work"):
            root = os.path.join(base, sub)
            if os.path.isdir(root):
                for name in os.listdir(root):
                    path = os.path.abspath(os.path.join(root, name))
                    if os.path.isdir(path):
                        calls[os.path.normcase(path)] = path
                        calls.setdefault(os.path.normcase(name), path)
    key = os.path.normcase(os.path.abspath(call) if os.path.isabs(call) else call)
    home = calls.get(key)
    name = os.path.basename(str(file))
    if home is None or name != str(file) or name in ("", ".", ".."):
        raise ServiceError("outside_run", app("result.outside_run"))
    target = os.path.join(home, name)
    if os.path.splitext(target)[1].lower() not in TEXT_FILES or not os.path.isfile(target):
        raise ServiceError("not_text", app("result.not_text"))
    size = os.path.getsize(target)
    cap = max(1, min(int(max_bytes), READ_CAP))
    with open(target, "rb") as handle:
        raw = handle.read(cap)
    return {"file": target, "bytes": size, "returned": len(raw), "truncated": size > len(raw),
            "text": raw.decode("utf-8", "replace")}


def today_pairs(materials):
    """g4runfile._today's comparisons as data: each property a method read
    of a body, as saved and as today's library reads it - only where they
    differ (the same test, value and tier)."""
    import g4molecule
    import g4runfile
    out = []
    for body, entry in (materials.get("bodies") or {}).items():
        try:
            mixture = g4molecule.Mixture.from_dict(entry["mixture"])
        except Exception as error:
            out.append({"body": body, "unreadable": ctext(f"{type(error).__name__}: {error}",
                                                          "g4molecule.Mixture.from_dict")})
            continue
        for row in entry.get("rows") or []:
            if row.get("how") != g4runfile.READ_BY_A_METHOD or row.get("value") is None:
                continue
            now = g4runfile._as_read(mixture, row["property"], row["at"])
            if now["value"] == row["value"] and now["tier"] == row["tier"]:
                continue
            out.append({"body": body, "property": row["property"], "at_K": row["at"],
                        "saved": {"value": row["value"], "unit": row.get("unit"), "tier": row.get("tier"),
                                  "word": row.get("word"), "source": row.get("source")},
                        "today": {"value": now["value"], "unit": now["unit"], "tier": now["tier"],
                                  "word": now["word"], "source": now["source"]},
                        "from": "g4runfile._today"})
    return out


def _hashes(saved_folder, run_folder):
    import g4runfile
    out = {}
    for label, path in (("run.json", os.path.join(saved_folder, "run.json")),
                        ("fields.vtkhdf", os.path.join(saved_folder, "fields.vtkhdf")),
                        ("study.json", os.path.join(run_folder, "study.json") if run_folder else None)):
        if path and os.path.isfile(path):
            out[label] = {"path": path, "sha256": g4runfile.sha256_of(path), "bytes": os.path.getsize(path)}
        else:
            out[label] = None
    return out


COMPARE_SECTIONS = (("study", "study type, rigor, samples"), ("goals", "goals and limits"),
                    ("loads", "loads"), ("model.regions", "materials and start state"),
                    ("model.materials", "named materials"), ("vary", "what varies"),
                    ("schedule", "solver settings and clock"), ("domains", "methods"),
                    ("engines", "engine uses"), ("model.geometry", "geometry"))


def compare(a, b):
    """Where two runs' studies differ, from their study.json snapshots, by
    g4runfile.study_differences - each place both ways, grouped by section.
    No interpretation."""
    import json as _json
    import g4runfile

    def snapshot(folder):
        folder = os.path.abspath(folder)
        for path in (os.path.join(folder, "study.json"), os.path.join(os.path.dirname(folder), "study.json")):
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as handle:
                    return path, _json.load(handle)
        raise ServiceError("no_snapshot", app("result.no_snapshot", folder=folder))

    path_a, one = snapshot(a)
    path_b, two = snapshot(b)
    rows = []
    for place, left, right in g4runfile.study_differences(one, two):
        dotted = ".".join(str(p) for p in place)
        section = next((key for key, _words in COMPARE_SECTIONS
                        if dotted == key or dotted.startswith(key + ".")), "other")
        absent = g4runfile._ABSENT
        rows.append({"section": section, "path": dotted, "where": g4runfile._where(place),
                     "a": None if left is absent else units.jsonable(left),
                     "b": None if right is absent else units.jsonable(right),
                     "a_absent": left is absent, "b_absent": right is absent})
    within = {}
    for side, folder in (("a", a), ("b", b)):
        try:
            saved = load(folder)[0]
            within[side] = saved.within
        except ServiceError:
            within[side] = None
    return {"a": path_a, "b": path_b, "rows": rows,
            "sections": [{"id": key, "label": app(f"compare.{key}"),
                          "rows": sum(1 for r in rows if r["section"] == key)}
                         for key, words in COMPARE_SECTIONS],
            "assignments": {"a": (within.get("a") or {}).get("assignments"),
                            "b": (within.get("b") or {}).get("assignments")},
            "from": "g4runfile.study_differences"}


# ---------------------------------------------------------------------------
# answer forms (B2.form): what a goal's answer shows first
# ---------------------------------------------------------------------------

def _fields_of(saved, quantity, body):
    import g4viz
    profiles, meshes = [], []
    for name in saved.field_names():
        _b, q, _rank, b = g4viz.read_signal(name)
        if q != quantity or b != body:
            continue
        samples = saved.fields.get(name) or []
        last = samples[-1][1] if samples else None
        (meshes if last is not None and hasattr(last, "mesh") else profiles).append(
            {"body": body, "signal": name, "samples": len(samples)})
    return profiles, meshes


def shown_limit(ran, goal, ref):
    """The unit the person typed the goal's limit in, from the run's own
    study (its interview state, `multiphysics_desktop.shown_units`), and the
    limit read back in it; null where none was kept."""
    held = (getattr(ran, "unknown", None) or {}).get("multiphysics_desktop") or {}
    unit = ((held.get("shown_units") or {}).get("limits") or {}).get(ref)
    if not unit or goal.limit is None or "value" not in goal.limit:
        return {"shown_unit": None, "shown_value": None}
    import g4catalog
    q = g4catalog.quantity(goal.quantity)
    try:
        return {"shown_unit": unit,
                "shown_value": units.from_catalogue(goal.limit["value"], unit, q.unit if q else "")}
    except (units.UnitError, TypeError, ValueError):
        return {"shown_unit": None, "shown_value": None}


def goal_views(saved, goal, answer):
    """The goal's answer as each form reads it: its signal over time in
    each body, and the profiles and mesh fields of its quantity in each body
    - with why there is none, where there is none."""
    import g4catalog
    from . import catalog_api
    over = [{"body": row["body"], "signal": row["signal"]} for row in answer["bodies"]
            if row.get("signal") and "missing" not in row]
    spec = g4catalog.quantity(goal.quantity)
    named = catalog_api.quantity_name(goal.quantity)["name"]
    if spec is not None and spec.scope == "global":
        through = {"available": False, "profiles": [], "fields": [], "missing_bodies": [],
                   "why_not": app("result.through_part.global", quantity=named, quantity_id=goal.quantity)}
    else:
        profiles, meshes, missing = [], [], []
        for row in answer["bodies"]:
            p, m = _fields_of(saved, goal.quantity, row["body"])
            profiles += p
            meshes += m
            if not p and not m:
                missing.append(row["body"])
        through = {"available": bool(profiles or meshes), "profiles": profiles, "fields": meshes,
                   "missing_bodies": missing,
                   "why_not": (app("result.through_part.none", quantity=named, quantity_id=goal.quantity,
                                   body=", ".join(missing), bodies=missing)
                               if missing else None)}
    return {"over_time": {"signals": over}, "through_part": through}


def all_data(saved, folder):
    """How much the run kept, and the exports that take it away."""
    meshes = sum(1 for name in saved.field_names()
                 if saved.fields.get(name) and hasattr(saved.fields[name][-1][1], "mesh"))
    try:
        calls = len(engine_calls(folder)["calls"])
    except Exception:
        calls = 0
    exports = [{"id": "report", "label": app("result.export.report")},
               {"id": "csv", "label": app("result.export.csv")}]
    if saved.fields:
        exports.append({"id": "paraview", "label": app("result.export.paraview")})
    return {"signals": len(saved.names), "profiles": len(saved.fields) - meshes, "fields": meshes,
            "engine_calls": calls, "engine_calls_words": app("result.engine_calls.count", count=calls),
            "exports": exports, "export_with": "result.export {folder, out, what}"}


# ---------------------------------------------------------------------------
# what the answer stands on, a flat answer, which run a scene shows, what varied
# ---------------------------------------------------------------------------

def _read_assumptions(run_folder):
    from . import runs
    if not run_folder:
        return None
    return runs.read_json(os.path.join(run_folder, "assumptions.json"))


def _assumptions_for(run_folder, ref):
    """The zeros this goal's answer stands on, as the worker wrote them from
    the run's own compiled model; null for a run saved before it did."""
    data = _read_assumptions(run_folder)
    if not data or "assumptions" not in data:
        return None
    entry = next((a for a in data["assumptions"] if a.get("goal") == ref), None)
    return entry["assumptions"] if entry else []


def _settled_by_solvers(study, goal):
    """Whether the goal's value is one a solver of the study works out from
    another's answer: an engine use gives it, or the schedule repeats the
    solvers until they agree (Picard). A value that stays put there was
    found, not left alone."""
    if study is None:
        return False
    if str((study.schedule or {}).get("coupling", "explicit")) == "picard":
        return True
    return any(goal.quantity in (u.produces or []) for u in study.engine_uses)


def _flat(goal, answer, shown_unit=None, study=None):
    """flat: the goal's value never moved in any body over the run (each
    body's largest equals its smallest), said by key; a value the solvers
    found together is said as found, not as untouched."""
    rows = [r for r in answer["bodies"] if "max" in r and "min" in r]
    if not rows or any(r["max"] != r["min"] for r in rows):
        return {"flat": False, "flat_words": None}
    from . import catalog_api
    import g4catalog
    q = g4catalog.quantity(goal.quantity)
    unit = q.unit if q else ""
    value = rows[0]["final"]
    shown = shown_unit or ("°C" if unit == "K" else unit)
    try:
        shown_value = units.from_catalogue(value, shown, unit)
    except (units.UnitError, TypeError, ValueError):
        shown, shown_value = unit, value
    return {"flat": True, "flat_words": app(
        "result.flat.settled" if _settled_by_solvers(study, goal) else "result.flat.shown", quantity=catalog_api.quantity_name(goal.quantity)["name"],
        quantity_id=goal.quantity, value=value, unit=unit,
        shown_value=f"{shown_value:.6g}", shown_number=shown_value, shown_unit=shown,
        bodies=[r["body"] for r in rows])}


def _which_run(folder, run):
    """The run a scene shows: `run` (an index or a label) among the runs a
    many-run study saved (status saved_runs), else the saved run - the one
    the headline speaks of."""
    from . import runs
    try:
        _saved, run_folder = _folder_of(folder)
    except ServiceError:
        return None
    if not run_folder:
        return None
    status = runs.read_json(os.path.join(run_folder, runs.STATUS)) or {}
    kept = status.get("saved_runs") or []
    headline = {"index": next((k["index"] for k in kept if k.get("headline")), None),
                "label": status.get("saved_label"), "folder": None, "headline": True,
                "rule": status.get("headline_rule"), "choices": kept}
    if run is None:
        return headline
    for entry in kept:
        if run == entry["index"] or str(run) == str(entry["index"]) or run == entry["label"]:
            return {**entry, "rule": status.get("headline_rule"), "choices": kept}
    raise ServiceError("no_such_run", app("result.no_such_run", run=str(run)))


def _vary_names(ran, data):
    """{target: Text}: an effect's amount a run varied, named as "what
    varies" names it on the Question card (never the core's
    "Amplitude"), from the run's own study file (its effects and which one
    each vary entry varies)."""
    from . import effects as fx, thought
    from .session import INTERVIEW_KEY
    held = (getattr(ran, "unknown", None) or {}).get(INTERVIEW_KEY) or {}
    if not isinstance(held, dict):
        return {}
    effects = {e.get("id"): e for e in held.get("effects") or [] if isinstance(e, dict)}
    of = held.get("vary_effects") or []
    out = {}
    for i, v in enumerate(data.get("vary", [])):
        ref = of[i] if i < len(of) else None
        e = effects.get(str(ref).split("/", 1)[0]) if ref else None
        if e is None or e.get("kind") not in fx.KINDS:
            continue
        where = e.get("where") or {}
        parts = [where["part"]] if "part" in where else list(where.get("parts") or [])
        try:
            out[v.get("target")] = thought.vary_effect_words(None, e, parts=parts)
        except Exception:
            continue
    return out


PROFILE_VALUE_KIND = {"heat_load": "heating", "dose_schedule": "dose", "flux_schedule": "neutron_flux",
                      "electrical_load": "current", "flow_schedule": "fluid_cooling"}


def target_info(target, value, named=None):
    """What varied, by id: a load's id, label and unit (g4catalog.Load), the
    duration in s, a method's parameter with its unit; the value beside. An
    effect's amount is named by the effect (`named`, or its kind's keyed
    word), never by the core's parameter label."""
    import g4catalog
    from . import effects as fx
    parts = str(target).split(".")
    info = {"target": target, "id": parts[-1], "label": None, "unit": None, "value": value}
    if parts[0] == "domains" and len(parts) == 4 and parts[1] in PROFILE_VALUE_KIND and parts[3] == "value":
        kind = PROFILE_VALUE_KIND[parts[1]]
        info.update(label=named or app(f"effect.kind.{kind}"), unit=fx.KINDS[kind].get("unit"),
                    effect_kind=kind)
        return info
    if parts[0] == "loads" and len(parts) == 2:
        entry = g4catalog.load(parts[1])
        if entry is not None:
            info.update(id=entry.id, label=ctext(entry.label, "g4catalog.Load.label"), unit=entry.unit)
    elif target == "schedule.t_end":
        info.update(id="t_end", label=app("B4.prompt"), unit="s")
    elif target == "schedule.dt":
        info.update(id="dt", unit="s")
    elif parts[0] == "domains" and len(parts) >= 4:
        cap = g4catalog.capability(parts[1])
        for method in (cap.methods if cap else []):
            spec = next((p for p in method.params if p.name == parts[-1]), None)
            if spec is not None:
                info.update(label=ctext(getattr(spec, "label", parts[-1]), "g4system.Param.label"),
                            unit=getattr(spec, "unit", None))
                break
    return info


def _range_line(points, ref, goal):
    """A many-run answer's range for its first goal, by key: the lowest and
    the highest value and what was set for each."""
    import g4catalog
    from . import catalog_api
    found = [(p["values"].get(ref), p) for p in points if p["values"].get(ref) is not None]
    if not found:
        return None
    low = min(found, key=lambda pair: pair[0])
    high = max(found, key=lambda pair: pair[0])
    q = g4catalog.quantity(goal.quantity)

    def setting(point):
        return [{"id": v["id"], "value": v["value"], "unit": v["unit"]} for v in point["varied"]]
    return {"low": {"value": low[0], "label": low[1]["label"], "set": setting(low[1])},
            "high": {"value": high[0], "label": high[1]["label"], "set": setting(high[1])},
            "unit": q.unit if q else None,
            "words": app("result.range", count=len(found),
                         quantity=catalog_api.quantity_name(goal.quantity)["name"], quantity_id=goal.quantity,
                         low=f"{low[0]:g}", high=f"{high[0]:g}", unit=q.unit if q else "")}


# ---------------------------------------------------------------------------
# a part coloured by its own profile
# ---------------------------------------------------------------------------

PROFILE_CELLS = 64
# The direction a profile runs, as the model's own Field.axis says it
# (g4blocks stack: SHAPE_AXIS cylindrical "r", spherical "radius"; a planar
# body its `orientation` "x"/"y"/"z" where stated, else "depth" - an
# equivalent slab with no orientation in the model).
ALONG = {"x": "x", "y": "y", "z": "z", "r": "radial_cyl", "radius": "radial_sph"}


def _profile_name(saved, quantity, body):
    """The recorded profile (a Field, not a mesh) of `quantity` in `body`:
    its `.profile` signal where there is one, else the scalar-named shadow
    a method keeps."""
    import g4viz
    best = None
    for name in saved.field_names():
        _b, q, rank, b = g4viz.read_signal(name)
        if q != quantity or b != body:
            continue
        samples = saved.fields.get(name) or []
        if not samples or hasattr(samples[-1][1], "mesh"):
            continue
        if rank == "profile":
            return name
        best = best or name
    return best


def _profile_extremes(saved, name):
    values = [v for _t, f in saved.fields.get(name) or [] if not hasattr(f, "mesh")
              for v in f.values if math.isfinite(v)]
    return (min(values), max(values)) if values else (None, None)


def _resample(widths, values, kind, cells):
    """At most `cells` cells: consecutive cells merged, a local value by its
    width-weighted mean, an amount ('total') by its sum."""
    n = len(values)
    if n <= cells:
        return widths, values, False
    out_w, out_v = [], []
    for i in range(cells):
        lo, hi = (i * n) // cells, ((i + 1) * n) // cells
        w = widths[lo:hi]
        v = values[lo:hi]
        span = sum(w)
        out_w.append(span)
        out_v.append(sum(v) if kind == "total" else
                     (sum(a * b for a, b in zip(w, v)) / span if span > 0 else sum(v) / len(v)))
    return out_w, out_v, True


def _profile_tint(saved, spec, quantity, body, t):
    """The body's own profile at the sample nearest `t`, for a texture:
    values, widths (fractions of the body's coordinate, summing to 1), unit,
    `along` (from the model's Field.axis: x/y/z, radial_cyl, radial_sph;
    null where the model says only "depth" - a slab it was given no
    orientation for), `from` (the end its first cell is at), at most 64
    cells (`resampled`)."""
    import g4catalog
    name = _profile_name(saved, quantity, body)
    if name is None:
        return None
    field = saved.field_at(name, t)
    widths = list(field.widths())
    total = sum(widths) or 1.0
    widths = [w / total for w in widths]
    widths, values, resampled = _resample(widths, list(field.values), field.kind, PROFILE_CELLS)
    along = ALONG.get(str(field.axis or "").strip())
    start = None
    if along in ("x", "y", "z"):
        start = "near_face"            # heat.stack_1d's left_temperature: "Near face held at"
    elif along in ("radial_cyl", "radial_sph"):
        region = spec.regions.get(body) if spec is not None else None
        params = (getattr(region, "volume", None) or {}).get("params", {}) if region is not None else {}
        start = "inner_face" if float(params.get("rmin", 0.0) or 0.0) > 0 else "centre"
    elif str(field.axis or "") == "depth":
        start = "near_face"
    q = g4catalog.quantity(quantity)
    low, high = _profile_extremes(saved, name)
    # Which end of `along` the first cell is: a radius runs from the inner
    # face or the centre outward, so the first cell is at the low end. A
    # slab's cells run from its front face (contact_face "front" is cell 0),
    # but the model does not know which way round a box sits (g4blocks
    # AXIS: "the model knows a box is 20 mm through and not which way round
    # it sits"; an orientation only names the axis) - so not fixed: null.
    from_end = "low" if along in ("radial_cyl", "radial_sph") else None
    return {"signal": name, "values": values, "widths": widths, "unit": q.unit if q else None,
            "kind": field.kind, "along": along, "axis_said": field.axis, "from": start,
            "from_end": from_end,
            "resampled": resampled, "cells": len(values), "t": t,
            "run_min": low, "run_max": high}
