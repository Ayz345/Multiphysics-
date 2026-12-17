"""
One open study: the core's `g4study.Study` and the `g4regions.SystemSpec`
it is about, held the way the old app's SystemFlow and SpatialWorkspace hold
them.

    study       g4study.Study - the question, the derived model, the clock
    spec        g4regions.SystemSpec - the bodies and what fills them
    resolved    whether the resolver's questions are current (SystemFlow's
                `_resolved`): an opened file that records domains or engines
                is resolved as it was saved (g4interview.py l.2389-2390);
                a change to the question or the system clears it

Saving is the old app's: `study.save(path, spec)` (g4interview.py l.2410),
which writes the system from the spec (`SystemSpec.to_dict(measured=True)`).
"""

import copy
import os

from . import core
from .texts import app


class ServiceError(Exception):
    """A request that cannot be honoured, with a code and a Text."""

    def __init__(self, code, text, data=None):
        self.code = code
        self.text = text
        self.data = data or {}
        super().__init__(text["text"] if isinstance(text, dict) else str(text))


def absolute(path):
    if not isinstance(path, str) or not path or not os.path.isabs(path):
        raise ServiceError("relative_path", app("error.relative_path", path=path))
    return os.path.normpath(path)


THOUGHT_KEYS = ("effects", "effects_signature", "contact_resistance", "goal_time", "vary_effects",
                "thought_reached", "heat_level", "mesh_parts", "goal_proposed", "goals_assumed", "sources",
                "placements", "start_temperatures", "part_steps")
INTERVIEW_KEY = "multiphysics_desktop"
KEPT_SOURCES = ("stated", "catalogue", "proposed", "confirmed", "default", "waiting")   # the type only


def inside_core(path):
    root = os.path.normcase(os.path.abspath(core.CORE or core.core_path()))
    path = os.path.normcase(os.path.abspath(path))
    return path == root or path.startswith(root + os.sep)


def write_study(study, spec, path):
    """The bytes Study.save(path, spec) writes (g4study.py l.2875-2892) -
    `Study.to_dict` with the system as `spec.to_dict(measured=True)` writes
    it, CAD paths as `g4cad.written` writes them, json indent 2 - and none of
    what Study.save does to the study in memory: it sets `model` and `path`
    and marks every domain, engine use and question as stated
    (`_now_stated`), which the resolver then keeps. A save here is an
    autosave: the study after it is the study before it."""
    import json as _json
    import g4cad
    data = copy.deepcopy(study.to_dict())
    if spec is not None:
        data["model"] = copy.deepcopy(spec.to_dict(measured=True))
    if data.get("model"):
        data["model"] = g4cad.written(data["model"], os.path.dirname(os.path.abspath(path)))
    with open(path, "w", encoding="utf-8") as handle:
        _json.dump(data, handle, indent=2)
    return path


def new_geometry():
    """What a new study's system starts from: the old app's own new
    configuration (`g4gen.default_config()`, multiphysics.py l.60) with its
    example body taken out - a new study starts with no parts."""
    import g4gen
    config = g4gen.default_config()
    config["volumes"] = []
    return config


def old_card_station(card):
    """The thought card an old (A1-C4) card's answer now lives on."""
    card = str(card or "")
    if card.startswith(("B5", "A4.fixed")):
        return "effects"
    if card.startswith(("B1", "B2", "B3", "B4", "B6")) or card == "A1.sentence":
        return "question"
    if card.startswith("A"):
        return "system"
    if card.startswith(("B7", "C")):
        return "model"
    return None


class Session:
    def __init__(self):
        self.study = None
        self.spec = None
        self.path = None
        self.resolved = False
        self.opened = False          # read from a file, or saved (kept for callers; not "answered")
        self.from_file = False       # every field is a file's statement: opened from a file
                                     # that is no desktop draft (see _read_interview)
        self.confirmed = set()       # card ids a person answered or accepted here
        self.emptied = set()         # bodies a person chose to leave empty
        self.pending_ask = ""        # A1's sentence while no goal exists yet
        self.adding_goal = False     # "add another goal" asked, quantity not yet chosen
        self.last_plan = None
        self.said = []               # what the core said on load
        self.refusals = {}           # card id -> the refusal of its last answer
        self.notes = []              # what an edit said (a Text each)
        self.copy_of = None          # the file a copy was opened from
        self.folder_made = False
        self.new()

    # -- lifecycle -----------------------------------------------------------
    def new(self):
        import g4regions
        import g4study
        with core.core_call():
            self.study = g4study.Study()
            self.spec = g4regions.SystemSpec(new_geometry())
        self.path = None
        self.resolved = False
        self.opened = False
        self.from_file = False
        self.reopened_draft = False
        self.shown_units = {}        # the units a limit (by goal) and the duration were typed in
        self.reached = None          # {station, card, at}: where the person last stood
        self.confirmed = set()
        self.emptied = set()
        self.pending_ask = ""
        self.adding_goal = False
        self.last_plan = None
        self.said = []
        self.refusals = {}
        self.notes = []
        self.copy_of = None
        self._thought_state()
        return self

    def _thought_state(self):
        """The thought cards' own state: the effects as the person
        stated them (None: read them from the core), the signature of the
        core fields they were last written to, contact resistances by
        'a|b', the time each goal leads with, the effect each vary entry
        varies, and which cards were reached."""
        self.effects = None
        self.effects_signature = None
        self.effects_stated = False      # written by an edit here (else read from the core: not kept)
        self.contact_resistance = {}
        self.goal_time = {}
        self.vary_effects = []
        self.thought_reached = []
        self.thought_said = []
        self.heat_level = None            # "stack_1d" when the person chose through the thickness
        self.mesh_parts = []              # parts the person put on a 3-D mesh (meshfem)
        self.goal_proposed = False        # the Question card proposed its first goal once
        self.goals_assumed = []           # goal refs proposed and not yet touched by the person
        self.sources = {}                 # {<row id>/<field id>: source type}; never a quote
        self.placements = {}              # {part: {against, face, gap}}: a part leaning on a face
        self.start_temperatures = {}      # {part: K}: the start of a part held as a whole, given back after
        self.part_steps = {}              # {part: steps}: a part built step by step (partsteps)
        self.part_draft = None            # the part screen's steps during an assistant's turn (not saved)
        self.waiting_dims = {}            # {path: [dims]}: a size asked by dimension (in memory)
        self.goal_said = {}               # {goal ref: Text}: a goal split per part, said on its row (not saved)
        self.snapshots = []               # the turn's snapshots, in memory only (never saved)
        self.edit = {}                    # the edit in hand: its source, sources, given fields, dry_run

    def open(self, path, copy=False):
        import g4study
        path = absolute(path)
        with core.core_call():
            try:
                study = g4study.Study.load(path)
                spec = study.spec()
            except Exception as error:      # the core's refusal, in its words
                raise ServiceError("open_refused", {"key": None, "text": str(error),
                                                    "source": "core",
                                                    "from": "g4study.Study.load"})
        self.study = study
        if spec is None:
            # A file written before studies carried their model: the old app
            # keeps whatever geometry is loaded; a fresh window has none.
            import g4regions
            with core.core_call():
                spec = g4regions.SystemSpec(new_geometry())
        self.spec = spec
        self.path = path
        self.opened = True
        self.resolved = bool(study.domains or study.engine_uses)
        self.confirmed = set()
        self.emptied = set()
        self.pending_ask = ""
        self.adding_goal = False
        self.last_plan = None
        self.said = list(getattr(study, "said", []) or [])
        self.refusals = {}
        self.notes = []
        self.copy_of = None
        self.from_file = True
        self.reopened_draft = False
        self.shown_units = {}
        self.reached = None
        self._thought_state()
        self._read_interview()
        if copy:
            # A new, unsaved study with no file: nothing can be written back
            # to the one it came from. Its fields are still the file's
            # statement (opened stays True), and it is resolved as saved.
            self.copy_of = path
            self.path = None
            self.study.path = None
        return self

    def save(self, path):
        path = absolute(path)
        folder = os.path.dirname(path)
        if inside_core(path):
            raise ServiceError("save_refused", {
                "key": "error.inside_core", "source": "app",
                "text": f"{path} is in the physics program's folder; it cannot be written to."})
        made = False
        if folder and not os.path.isdir(folder):
            if os.path.exists(folder):
                raise ServiceError("save_refused", {
                    "key": "error.not_a_folder", "source": "app",
                    "text": f"{folder} is a file, not a folder: the study cannot be saved inside it."})
            try:
                os.makedirs(folder)
                made = True
            except OSError as error:
                raise ServiceError("save_refused", {
                    "key": "error.folder_not_made", "source": "app",
                    "text": f"The folder {folder} could not be made: {error}"})
        self._store_interview()
        with core.core_call():
            try:
                write_study(self.study, self.spec, path)
            except Exception as error:
                raise ServiceError("save_refused", {"key": None, "text": str(error),
                                                    "source": "core",
                                                    "from": "g4study.Study.save (its writing)"})
        # Saving states nothing new: what was answered stays answered, and
        # what was not stays a question (a save after every answer is an
        # autosave, not an answer).
        self.path = path
        self.opened = True
        self.copy_of = None
        self.folder_made = made
        return path

    # -- the interview's own state, in the file ------------------------------
    def interview_state(self):
        """What the interview knows that the core's fields do not hold: the
        parts a person chose to leave empty (an empty mixture is also what a
        part not yet asked about holds), and A1's sentence while there is no
        goal to carry it. {} when there is nothing to keep."""
        state = {}
        if self.spec is not None:
            empty = sorted(b for b in self.emptied
                           if b in self.spec.regions and not self.spec.regions[b].mixture)
            if empty:
                state["emptied"] = empty
        if self.pending_ask and not self.study.goals:
            state["pending_ask"] = self.pending_ask
        if self.reached:
            # where the person last stood, so Home can say where a study stopped
            state["reached"] = dict(self.reached)
        shown = {k: v for k, v in (self.shown_units or {}).items() if v}
        if shown:
            # what a person typed a limit or the duration in; the core holds
            # them in the catalogue's unit and seconds
            state["shown_units"] = shown
        thought = self._thought_interview()
        if thought:
            state.update(thought)
        if not self.from_file:
            # A study made here is a draft: which cards were answered is
            # kept, so a half-finished draft reopens half-finished.
            state["draft"] = True
            state["confirmed"] = sorted(self.confirmed)
        return state

    def _store_interview(self):
        """The interview's state under INTERVIEW_KEY, a top-level key the core
        keeps as one it does not know (Study.from_dict -> unknown -> to_dict,
        g4study.py l.2827, 2867-2872); taken out when there is nothing to
        keep, so a file that needs none never gains it."""
        state = self.interview_state()
        held = self.study.unknown.get(INTERVIEW_KEY)
        rest = ({k: v for k, v in held.items()
                 if k not in ("emptied", "pending_ask", "version", "draft", "confirmed", "shown_units", "reached")
                 + THOUGHT_KEYS}
                if isinstance(held, dict) else {})
        if state or rest:
            version = held.get("version", 1) if isinstance(held, dict) else 1
            if "effects" in state:
                version = max(version, 2)
            self.study.unknown[INTERVIEW_KEY] = {"version": version, **rest, **state}
        else:
            self.study.unknown.pop(INTERVIEW_KEY, None)

    def _read_interview(self):
        held = self.study.unknown.get(INTERVIEW_KEY)
        if not isinstance(held, dict):
            return
        if held.get("draft"):
            # the desktop's own draft: answered is what it says was answered
            self.from_file = False
            self.reopened_draft = True
            self.confirmed = {c for c in held.get("confirmed") or () if isinstance(c, str)}
        for body in held.get("emptied") or ():
            region = self.spec.regions.get(body) if self.spec else None
            if region is not None and not region.mixture:
                self.emptied.add(body)
        reached = held.get("reached")
        if isinstance(reached, dict) and isinstance(reached.get("card"), str):
            self.reached = {"station": reached.get("station"), "card": reached["card"], "at": reached.get("at")}
        shown = held.get("shown_units")
        if isinstance(shown, dict):
            self.shown_units = {"limits": {str(g): str(u) for g, u in (shown.get("limits") or {}).items()
                                           if isinstance(u, str)},
                                **({"duration": shown["duration"]} if isinstance(shown.get("duration"), str) else {})}
        ask = held.get("pending_ask")
        if isinstance(ask, str) and ask and not self.study.goals:
            self.pending_ask = ask
        self._read_thought(held)

    def _thought_interview(self):
        """The thought cards' state for the file: only what there is."""
        out = {}
        if self.effects and self.effects_stated:
            out["effects"] = self.effects
            out["effects_signature"] = self.effects_signature
        if self.contact_resistance:
            out["contact_resistance"] = dict(self.contact_resistance)
        if self.goal_time:
            out["goal_time"] = dict(self.goal_time)
        if any(self.vary_effects or ()):
            out["vary_effects"] = list(self.vary_effects)
        if self.thought_reached:
            out["thought_reached"] = list(self.thought_reached)
        if self.heat_level:
            out["heat_level"] = self.heat_level
        if self.mesh_parts:
            out["mesh_parts"] = list(self.mesh_parts)
        if self.goal_proposed:
            out["goal_proposed"] = True
        if self.goals_assumed:
            out["goals_assumed"] = list(self.goals_assumed)
        if self.sources:
            out["sources"] = {k: v for k, v in sorted(self.sources.items()) if v in KEPT_SOURCES}
        if self.placements:
            out["placements"] = {k: dict(v) for k, v in sorted(self.placements.items())}
        if self.part_steps:
            out["part_steps"] = {k: copy.deepcopy(v) for k, v in sorted(self.part_steps.items())}
        if self.start_temperatures:
            out["start_temperatures"] = {k: float(v) for k, v in sorted(self.start_temperatures.items())}
        return out

    def _read_thought(self, held):
        effects = held.get("effects")
        if isinstance(effects, list) and all(isinstance(e, dict) for e in effects):
            self.effects = effects
            self.effects_signature = held.get("effects_signature")
            self.effects_stated = True
        if isinstance(held.get("contact_resistance"), dict):
            self.contact_resistance = {str(k): float(v) for k, v in held["contact_resistance"].items()}
        if isinstance(held.get("goal_time"), dict):
            self.goal_time = {str(k): str(v) for k, v in held["goal_time"].items() if v in ("peak", "end")}
        if isinstance(held.get("vary_effects"), list):
            self.vary_effects = list(held["vary_effects"])
        if held.get("heat_level") in ("stack_1d", "lumped"):
            self.heat_level = held["heat_level"]
        if isinstance(held.get("mesh_parts"), list):
            self.mesh_parts = [p for p in held["mesh_parts"] if isinstance(p, str)]
        if held.get("goal_proposed") is True:
            self.goal_proposed = True
        if isinstance(held.get("goals_assumed"), list):
            self.goals_assumed = [g for g in held["goals_assumed"] if isinstance(g, str)]
        if isinstance(held.get("sources"), dict):
            self.sources = {str(k): v for k, v in held["sources"].items() if v in KEPT_SOURCES}
        if isinstance(held.get("placements"), dict):
            self.placements = {str(k): dict(v) for k, v in held["placements"].items()
                               if isinstance(v, dict) and v.get("against") and v.get("face")}
        if isinstance(held.get("part_steps"), dict):
            # read as written; partsteps holds them against the part's recipe before it shows them
            self.part_steps = {str(k): copy.deepcopy(v) for k, v in held["part_steps"].items()
                               if isinstance(v, list)}
        if isinstance(held.get("start_temperatures"), dict):
            self.start_temperatures = {str(k): float(v) for k, v in held["start_temperatures"].items()
                                       if isinstance(v, (int, float))}
        if isinstance(held.get("thought_reached"), list):
            self.thought_reached = [c for c in held["thought_reached"] if isinstance(c, str)]
        elif held.get("draft"):
            # an old draft (version 1): its cards mapped into the four
            reached = set()
            for card in list(self.confirmed) + ([self.reached["card"]] if self.reached else []):
                mapped = old_card_station(card)
                if mapped:
                    reached.add(mapped)
            self.thought_reached = [c for c in ("system", "effects", "question", "model") if c in reached]

    def file_info(self):
        """Whether the study has a file, whether that file may be written, and
        whether it was opened as a copy."""
        path = self.path
        writable, why = False, None
        if path:
            if inside_core(path):
                why = app("file.inside_core")
            elif os.path.exists(path):
                writable = os.access(path, os.W_OK)
            else:
                folder = os.path.dirname(path)
                writable = os.path.isdir(folder) and os.access(folder, os.W_OK)
            if not writable and why is None:
                why = app("file.not_writable")
        return {"path": path, "has_path": bool(path), "writable": writable,
                "not_writable_because": why, "copy_of": self.copy_of,
                "opened_as_copy": self.copy_of is not None,
                "copy_words": app("file.copy") if self.copy_of else None}

    # -- reading -------------------------------------------------------------
    def view(self):
        import g4catalog
        return g4catalog.SystemView(self.spec)

    def study_dict(self):
        """The study as a file would hold it now (`Study.to_dict`, with the
        system as the spec writes it) - nothing written to disk."""
        self._store_interview()
        with core.core_call():
            data = copy.deepcopy(self.study.to_dict())
            if self.spec is not None:
                data["model"] = self.spec.to_dict(measured=True)
        return data

    def body_names(self):
        """Bodies as placed (`SystemSpec.region_list`, geometry order)."""
        return [r.name for r in self.spec.region_list()] if self.spec else []

    def described_names(self):
        import g4placement
        return [v.get("name") for v in g4placement.described(self.spec.config)]

    def changed(self, model=True):
        """Something the resolver reads changed: its questions are stale."""
        self.resolved = False
        self.last_plan = None

    def goal_ref(self, goal):
        """A goal's name in card ids: its id where it has one no other goal
        shares, else "#<index>" - files may leave ids empty (wall_study.json's
        two goals have none)."""
        ids = [g.id for g in self.study.goals]
        index = next(i for i, g in enumerate(self.study.goals) if g is goal)
        if goal.id and ids.count(goal.id) == 1 and not goal.id.startswith("#"):
            return goal.id
        return f"#{index}"

    def goal(self, ref):
        for index, goal in enumerate(self.study.goals):
            if self.goal_ref(goal) == ref:
                return goal
        raise ServiceError("no_such_goal", {"key": "error.no_such_goal", "source": "app",
                                            "text": f"There is no goal {ref!r}."})
