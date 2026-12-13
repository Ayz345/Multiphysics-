"""
study.peek: what an opening screen shows of a study file, read without
touching the open session and without writing anything - the file is opened
in a session of its own (Session.open, as study.open reads it), and dropped.
"""

import datetime
import os
import types

from . import core
from .session import ServiceError, absolute
from .texts import app
from .texts import core as ctext


def _station(held):
    """The station the person would land on: the station of the card
    flow.current would choose among the system and question cards (A, B) -
    the model's cards are not built here, as they compile the model - else
    the model station."""
    from . import flow
    cards = flow._a_cards(held) + flow._b_cards(held)
    open_cards = [c for c in cards if not c["answered"] and not c.get("read_only")]
    if held.reopened_draft:
        first = open_cards[0] if open_cards else None
    else:
        first = next((c for c in cards if c["required"] and not c["answered"]), None) or \
            (open_cards[0] if open_cards else None)
    return first["station"] if first else "model", first["id"] if first else None


def peek_one(path):
    from . import geometry
    from .session import Session
    out = {"path": path, "exists": os.path.isfile(path), "ask": None, "title": None, "kind": None,
           "station": None, "card": None, "modified": None, "draft": False, "bodies": 0,
           "scene": None, "error": None}
    if not out["exists"]:
        return out
    out["modified"] = datetime.datetime.fromtimestamp(os.path.getmtime(path)).astimezone() \
        .isoformat(timespec="seconds")
    try:
        held = Session().open(path, copy=True)
    except ServiceError as error:
        out["error"] = error.text
        return out
    except Exception as error:      # the core's refusal, in its words
        out["error"] = ctext(f"{type(error).__name__}: {error}", "g4study.Study.load")
        return out
    study = held.study
    out["title"] = study.title
    out["ask"] = (study.goals[0].ask if study.goals and study.goals[0].ask else held.pending_ask) or None
    out["draft"] = bool(held.reopened_draft)
    with core.core_call():
        spec = study.type_spec()
        out["kind"] = ({"id": study.study_type, **ctext(spec.label, "g4catalog.StudyType.label")}
                       if spec else None)
        try:
            shown = geometry.scene(types.SimpleNamespace(spec=held.spec, emptied=held.emptied))
            out["scene"] = {"study_file": path, "tinted": False, "quantity": None, "scene": shown}
            out["bodies"] = len(shown["bodies"])
        except Exception as error:
            out["error"] = ctext(f"{type(error).__name__}: {error}", "geometry.scene")
        if held.reached:
            # where the person last stood, as the interview state kept it
            out["station"], out["card"] = held.reached.get("station"), held.reached.get("card")
            out["station_from"], out["reached_at"] = "reached", held.reached.get("at")
        else:
            try:
                out["station"], out["card"] = _station(held)
                out["station_from"] = "cards"
            except Exception as error:
                out["error"] = out["error"] or ctext(f"{type(error).__name__}: {error}", "flow")
    return out


def peek(paths):
    if not isinstance(paths, list):
        raise ServiceError("bad_paths", app("peek.paths"))
    out = []
    for path in paths:
        try:
            full = absolute(path)
        except ServiceError as error:
            out.append({"path": path, "exists": False, "error": error.text, "scene": None})
            continue
        out.append(peek_one(full))
    return {"studies": out}
