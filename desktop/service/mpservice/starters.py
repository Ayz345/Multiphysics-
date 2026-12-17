"""
Starter recipes the desktop ships itself (starters.json beside this file),
offered by `catalog.search {kind: material}` beside the library. Read-only:
never written into the person's own catalogue. A starter holds only what a
study of the physics program's own states (the Li-ion cell: the recipe of
studies/06_battery_runaway.json), every property null, so the program's
mixing estimate is used and said as an estimate. Picked, it is copied into
the study as the person's own named recipe (editable there), and the fields
it leaves to the person (its density) wait for their answer.
"""

import json
import os
import re

from .texts import app

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "starters.json")
_cache = {}


def starters():
    if "all" not in _cache:
        with open(PATH, encoding="utf-8") as handle:
            _cache["all"] = json.load(handle)["materials"]
    return _cache["all"]


def get(starter_id):
    return next((s for s in starters() if s["id"] == starter_id), None)


def _fold(text):
    return str(text or "").casefold().replace("ı", "i").replace("İ".casefold(), "i")


def matches(query):
    """The starters a query names: one of its words, whole, in either language
    ("lityum iyon hücre", "Li-ion", "battery cell")."""
    q = _fold(query)
    out = []
    for s in starters():
        for w in s["words"]:
            if re.search(r"(?<![\w])" + re.escape(_fold(w)) + r"(?![\w])", q):
                out.append(s)
                break
    return out


def label(s):
    return app(s["name_key"])


def entry(s):
    """A `catalog.search` result."""
    return {"id": s["id"], "label": label(s), "hint": "starter", "note": app(s["note_key"]),
            "source": dict(s["source"])}


def choice(s):
    """The `part.material` choice the starter is copied in as: the person's
    own named recipe, no property stated."""
    # the file's fractions as the recipe editor's percentages (0.18 -> 18): the same proportions
    total = sum(float(v) for _n, v in s["components"]) or 1.0
    return {"source": "custom", "name": label(s)["text"],
            "components": [[n, round(100.0 * float(v) / total, 9)] for n, v in s["components"]],
            "basis": s.get("basis") or "mole"}
