"""
g4study.py - what the user asked for, and the rule that turns it into a model.

A study is the contract between the interview and whatever eventually runs it.
It records *intent* - a method by name, never a graph of blocks - so a study
written today still opens when a better method exists behind that name.

The resolver
------------
There is one rule, and every question the interview asks comes out of it:

    A quantity that is needed and has no owner is a question. Answering it may
    need further quantities. Repeat until nothing is unowned.

Seeded with the user's goals, that walks outwards through the catalog: ask for a
temperature and you get two questions; ask whether the window survives ten years
and the same rule reaches damage, then the non-ionising dose that drives it, then
whatever provides that. Where exactly one method applies it is adopted silently
and reported; where several apply the user is asked; where none applies the user
is asked to supply the number instead.

Nothing here runs a model. `resolve()` decides what would run and why, which is
what the contract page reads. `g4compile` assembles that study into a g4system
run plan; `g4studytypes` executes it through the GUI or the Python API.

Design rules for the file format, in order of how much trouble they save:

    intent, never implementation      a method id, not a block graph
    names, never indices              regions survive being renamed
    every entry carries `why`         the contract page is written from it
    holes are legal                   a half-answered study still saves
    unknown keys are preserved        a newer catalog's file still opens
    one study is many runs            `study` and `vary` sit beside the model
"""

import copy
import json
import math
import os
from collections import deque, namedtuple

import g4catalog

MODULE_VERSION = 2

FORMAT = "g4study"

# Properties that come from the mixture a body is made of. Nothing needs to
# provide these: describing matter as molecules is what supplies them, which is
# the whole point of the Molecules page.
FROM_MIXTURE = {"conductivity", "heat_capacity", "density", "emissivity",
                "resistivity", "yield_strength", "phase"}

# What every body has without anything producing it: the compiler gives each
# one its inventory (`g4domain.SpeciesInventory`). So a stated domain's read
# of it is fed - not left unfed, not held, and not walked: walking it is how
# a chemistry model, a heat model under that and a contact face under that
# were adopted for study 11's membranes. A new study's resolve still walks
# it, as it always has; that is not this rule's to change.
FROM_BODY = {"moles"}

TIER_ORDER = {"screening": 0, "working": 1, "reference": 2}
COST_ORDER = {"free": 0, "seconds": 1, "minutes": 2, "hours": 3}

GLOBAL = "*"

# How many times one resolve may set aside a method it chose and walk again,
# for each body (stage 6b). Each try sets aside, in one body, a
# method it had not, or stops; the catalogue offers a handful of methods for
# any one quantity. Measured over every shipped file, as saved and built
# fresh, with a goal on every body: at most 7 tries, 11_heart's six cells.
GO_BACK_LIMIT = 12


def inputs_asked(plan):
    """
    The inputs nobody gave that a compile's model and wiring steps refuse
    (`g4compile.wiring`): the words of every refusal of kind "input".

    A method cannot bring a connection with it - a transport's model, a deck,
    a case are the study's to give - and the wiring step refuses an engine
    whose connection lacks one as the study's input (`NeedsInput`). So a walk
    that adopts such a method is refused for an input nobody gave: the
    go-back does not mend to it, and the field question does not offer it as
    a method - it names the engine and what its connection must name (stage
    7: review 1's F2, folded into the kind rule on Gate's placement).
    """
    return {found.words for found in plan.refused if found.kind == "input"}

def field_engines(quantity):
    """
    The engines the catalogue has whose bridges can answer `quantity` as a
    field - a shape through a body, or values on a mesh - each with what its
    connection has to name for it: ["label, with what"]. Read off each
    bridge's own declaration (`Adapter.FIELD_WHEN`), never off the lists of
    what an engine answers, which answer one number a body as readily
    (stage 7, review 1, F3).
    """
    import g4engine
    out = []
    for engine in g4catalog.ENGINES:
        bridge = g4engine.adapter_class(engine.id, {})
        when = (getattr(bridge, "FIELD_WHEN", None) or {}).get(quantity)
        if when:
            out.append(f"{engine.label}, with {when}")
    return out


def _is_global(quantity):
    """Whether `quantity` is one number for the whole model (`scope`)."""
    entry = g4catalog.quantity(quantity)
    return entry is not None and entry.scope == "global"


# One property a study uses of one body: the method (or goal) that reads it,
# what it does where the body's material has none (g4domain.READS's rules, or
# STANDS_IN), and the number the method states in its place, or None
# (stage 7b, M0c (B1)).
PropertyUse = namedtuple("PropertyUse", "method rule stated")
# a goal judged against a criterion written for one material's property
STANDS_IN = "a criterion stands in for it"


class _Bodies:
    """What a method asks of a model to say what it reads: the bodies that
    hold matter, the methods beside it, the interfaces at the start."""

    def __init__(self, spec, domains):
        self.spec = spec
        self.domains = list(domains)
        self.regions = [r for r in spec.region_list() if r.mixture]
        try:
            self.interfaces = spec.interfaces()
        except Exception:
            self.interfaces = []


def properties_used(study, spec):
    """
    {body: {property: [PropertyUse]}} - every property of a body's material
    the study's methods read, and the goals whose criterion stands in for one
    (g4compile.STANDS_IN_FOR), each with what it does where the material has
    none. Made of each method's `property_uses`, which the compile check
    (`Domain.check_reads`) reads too; the window reads this (stage 7b, M0c).
    """
    import g4compile
    domains, _missing = g4compile._domains_for(study)
    view = _Bodies(spec, domains)
    out = {}
    for domain in domains:
        for region, name, rule, stated in domain.property_uses(view):
            out.setdefault(region.name, {}).setdefault(name, []).append(
                PropertyUse(domain.ID, rule, stated))
    for goal in study.goals:
        if goal.against not in g4compile.STANDS_IN_FOR:
            continue
        name = g4compile.STANDS_IN_FOR[goal.against][0]
        if name is None:
            continue
        for body in goal.where or sorted(spec.regions):
            region = spec.regions.get(body)
            if region is None or region.mixture is None:
                continue
            out.setdefault(body, {}).setdefault(name, []).append(PropertyUse(
                f"goal {goal.quantity} against {goal.against}", STANDS_IN, None))
    return out


def properties_out_of_range(spec):
    """
    '' or the refusal, body by body, of every property value a body's mixture
    states - stated by a person, or written as the mixture's own conductivity
    or specific heat - that no material can have (g4props.RANGES; stage 7b,
    Reviewer's H2 on piece 2's merge). Asked where every compile starts
    (`g4compile._model_step`); a value a method states is the method's own
    check (`Domain.check_reads`).
    """
    import g4props
    said = []
    for name, region in spec.regions.items():
        mixture = region.mixture
        if not mixture:
            continue
        values = [(q, value) for q, (value, _source, _when)
                  in (getattr(mixture, "stated", None) or {}).items()]
        values += [(q, getattr(mixture, q, None)) for q in ("conductivity", "specific_heat")
                   if getattr(mixture, q, None) is not None]
        for quantity, value in values:
            refused = g4props.range_refusal(quantity, value)
            if refused:
                said.append(f"{name}: {refused}")
    return "; ".join(said)


def names_refused(study, geometry):
    """
    '' or the refusal, by name, of every body name `study` states that is not
    a body `geometry` places (stage 6b, M3c; Gate's C11).

    One rule for every stated name - a goal's, a load's, a domain's, a held
    value's, an engine's, an interface's (`Study.stated_bodies`) - in the one
    wording `g4placement.refuse_a_name_that_is_not_a_body` has: a name that is
    a body passes; the name of a body a rule repeats is its description, not a
    body, and is refused pointing at the instances; anything else is not a
    body, and the bodies there are are said. Each name once, with what the
    user stated it in - or, where only the resolver's own working names it (a
    domain it adopted, a coupling), with that.

    Asked where every compile starts (`g4compile._model_step`), which is also
    what the resolver asks of its own choices - so the compile and the
    resolver cannot answer the question two ways.
    """
    import g4placement
    naming, working = {}, {}
    for what, name in study.stated_bodies(geometry, derived=False):
        naming.setdefault(name, []).append(what)
    for what, name in study.stated_bodies(geometry):
        if name not in naming:
            working.setdefault(name, []).append(what)
    naming.update(working)
    try:
        placed = set(g4placement.names(geometry))
    except g4placement.PlacementError as error:
        # a geometry that cannot be placed - a rule nobody can read, a name
        # written with the instances' mark - is the user's to correct, in its
        # own words, before any name can be held to it (review 8, B2)
        return str(error)
    return " ".join(
        g4placement.refuse_a_name_that_is_not_a_body(name, geometry, whats)
        for name, whats in naming.items() if name not in placed)


def engine_bodies_without_matter(study, spec):
    """
    '' or the refusal, by name, of every body an engine names - in its
    `where` or in a setting it reads by body, as it reads it
    (`EngineUse.bodies_named`) - that nothing gives matter (stage 6b,
    review 9, D2; Gate's placement).

    An engine is handed the bodies that hold matter and no others
    (`g4domain.CoupledModel.configure`), so a body it names that holds none is
    not in its solve. Measured on 989bfa3, the stage's start, before any body
    was repeated: a written body with no matter that a meshing engine's
    per-body `boundary` named, with no `where`, was compiled, run and left out
    of the solve - its neighbour's shared face insulated, a note in the
    solver's log the only word - and one its `where` named was refused in
    words saying it was not a body at all. An instance whose entry took none
    of its description's matter was the same fault (review 9, D2). Never a
    body silently out of a solve: it is refused here, by name, whether it is
    written or placed by a rule.

    Asked where every compile starts, after `names_refused`, whose answer it
    stands on: every name it reads is a body the geometry places.
    """
    import g4placement
    try:
        holding = {region.name for region in spec.region_list()
                   if region.mixture}
        table = g4placement.instance_table(getattr(spec, "config", None) or {})
    except (AttributeError, g4placement.PlacementError):
        return ""
    refusals = []
    for use in study.engine_uses:
        named = {}
        # a body the use's own setting states holds nothing is no body it solves (M2-14a r2)
        empty = use.bodies_stated_empty()
        for key, names in use.bodies_named():
            for name in names:
                if name not in holding and name not in empty and key not in named.get(name, []):
                    named.setdefault(name, []).append(key)
        for name, keys in named.items():
            settings = (", ".join(keys[:-1]) + " and " + keys[-1]
                        if len(keys) > 1 else keys[0])
            given = (f"its own, or {table[name][0]['name']}'s, the body the "
                     f"rule repeats, which each of its instances takes"
                     if name in table else "on the Regions page")
            refusals.append(
                f"{name} is in {use.id}'s {settings}, and nothing gives it "
                f"matter. An engine solves only a body that holds some, so "
                f"{name} would be left out of that solve without a word. Give "
                f"it a mixture - {given} - or take it out of {settings}.")
    return " ".join(refusals)


def _set_aside(pair, where, aside):
    """Whether the go-back set this (capability, method) aside for `where`:
    `aside` holds (capability id, method id, the bodies it was refused in),
    no bodies meaning every one."""
    cap, method = pair
    return any(cap.id == capability and method.id == name
               and (not bodies or where == GLOBAL or where in bodies)
               for capability, name, bodies in aside)


# ===========================================================================
# The pieces a study is made of
# ===========================================================================

class Goal:
    """One thing the user wants to know."""

    def __init__(self, ask="", quantity="", where=None, at=None, against="",
                 id=None, reduce="", limit=None):
        self.id = id or ""
        self.ask = ask                      # in the user's own words
        self.quantity = quantity
        self.where = list(where or [])      # region names; empty means anywhere
        self.at = at                        # seconds, or None for "throughout"
        self.against = against              # criterion id, making it pass/fail
        # Which number of a field the goal is: "max", "volume_mean",
        # "probe(x, y, z)" - see g4reduce. Empty is the one number the field
        # stands behind. Stated here because a solver's field holds more than
        # one number, and which one answers the question is the study's to say.
        self.reduce = str(reduce or "")
        # The user's own limit, {"sense": "not_above" | "not_below", "value":
        # x} in the quantity's catalogue unit (stage 7b, M1c; Gate's C3): it
        # judges the goal where it is stated, and a criterion stated beside it
        # is shown and does not decide (`goal_limit`). Kept as written, and
        # refused at the compile where it is not one (`limit_problems`).
        self.limit = copy.deepcopy(limit) if limit is not None else None

    def describe(self):
        spec = g4catalog.quantity(self.quantity)
        unit = f" [{spec.unit}]" if spec and spec.unit else ""
        where = ", ".join(self.where) if self.where else "anywhere"
        text = f"{self.quantity}{unit} in {where}"
        if self.reduce:
            import g4reduce
            try:
                text += f", {g4reduce.parse(self.reduce).describe()}"
            except g4reduce.ReductionError:
                text += f", reduced by {self.reduce!r}"
        # The limit that judges it: yours, else the one that follows the
        # body's material once compiled (stage 7b, M0b), else the criterion.
        crit = goal_limit(self).judged
        if crit:
            text += f" - {crit.describe()}"
        return text

    def to_dict(self):
        out = {"id": self.id, "ask": self.ask, "quantity": self.quantity,
               "where": list(self.where)}
        if self.at is not None:
            out["at"] = self.at
        if self.against:
            out["against"] = self.against
        if self.reduce:
            out["reduce"] = self.reduce
        if self.limit is not None:
            out["limit"] = copy.deepcopy(self.limit)
        return out

    @classmethod
    def from_dict(cls, data):
        return cls(ask=data.get("ask", ""), quantity=data.get("quantity", ""),
                   where=data.get("where", []), at=data.get("at"),
                   against=data.get("against", ""), id=data.get("id", ""),
                   reduce=data.get("reduce", ""), limit=data.get("limit"))


# ---------------------------------------------------------------------------
# The limit a goal is judged by (stage 7b, M1c; Gate's C3 and his answers to
# M1c's plan line)
# ---------------------------------------------------------------------------

# A limit's sense, and the criterion's comparison it judges as - one copy of
# the comparison, a criterion's.
LIMIT_SENSES = {"not_above": "max", "not_below": "min"}
LIMIT_KEYS = ("sense", "value")
# Where the limit that judges a goal comes from, in the order one beats the
# next: yours, the body's material's (`g4compile.follow_material_limits`), the
# catalogue's criterion.
LIMIT_SOURCES = ("yours", "material", "catalogue")
SOURCE_WORDS = {"yours": "your limit", "material": "the limit that follows the "
                "body's material", "catalogue": "the catalogue's criterion"}
NOT_RECORDED = ("the limit this run was judged by was not recorded (saved "
                "before stage 7b's M1c)")


class GoalLimit(namedtuple("GoalLimit", "judged source shown said")):
    """
    What judges a goal, and what is shown beside it and does not decide:
    `judged` a `g4catalog.Criterion` or None, `source` one of LIMIT_SOURCES
    (None where nothing judges it, "not recorded" for a saved run that kept
    none), `shown` ((source, Criterion), ...), and `said` the sentence the
    account gives for it - '' where one source alone stands, as before M1c.
    """


def _criterion_words(source, crit):
    words = f"{SOURCE_WORDS[source]}, {crit.describe()}"
    if source == "catalogue":
        words = f"{SOURCE_WORDS[source]} {crit.id}, {crit.describe()}"
        if "placeholder" in (crit.source or ""):
            words += " (a placeholder)"
    elif source == "material" and crit.source:
        words += f" ({crit.source})"
    return words


def limit_said(judged_source, judged, shown, share=False):
    """The account's sentence for a goal judged by `judged` with `shown`
    beside it: which limit judged it and which were shown (C3: never one
    silently). A share is not judged: the limit is the level it is over."""
    if not shown:
        return ""
    if share:
        return (f"the share is over {_criterion_words(judged_source, judged)}; shown "
                f"and not its level: " + "; ".join(_criterion_words(s, c) for s, c in shown))
    return (f"judged by {_criterion_words(judged_source, judged)}; shown and not "
            f"judged: " + "; ".join(_criterion_words(s, c) for s, c in shown))


def _a_bare_share(goal):
    """Whether the goal's number is a share over a level it does not write."""
    import g4reduce
    try:
        how = g4reduce.parse(goal.reduce) if goal.reduce else None
    except g4reduce.ReductionError:
        return False
    return how is not None and how.operator in g4reduce.OVER and how.limit is None


def your_limit(goal):
    """The goal's own limit as the criterion it judges as, or None where none
    is stated or it is not one (`limit_problems` refuses it by name)."""
    limit = getattr(goal, "limit", None)
    if limit is None or limit_problems(goal):
        return None
    entry = g4catalog.quantity(goal.quantity)
    return g4catalog.Criterion(
        "yours", "your limit", goal.quantity, LIMIT_SENSES[limit["sense"]],
        float(limit["value"]), entry.unit if entry else "",
        applies_to="this goal", source="yours")


def goal_limit(goal, result=None):
    """
    What judges `goal`: yours where it is stated, else the limit that follows
    the body's material (set at compile), else the catalogue's criterion -
    with the others there are shown beside it, not judged (Gate's Q1). The one
    reader of a goal's limit: every module asks this, and nothing else asks
    the catalogue for a goal's criterion.

    For a saved run (`result` carrying `recorded_limits`, g4runfile), the limit it
    recorded is what judges, never one derived today (N3); a run saved before
    M1c recorded none, and its goals are not judged.
    """
    if goal is None:
        return GoalLimit(None, None, (), "")
    recorded = getattr(result, "recorded_limits", _NO_RECORD)
    if recorded is not _NO_RECORD:
        import g4runfile
        return g4runfile.recorded_limit(recorded, goal)
    catalogue = g4catalog.criterion(goal.against) if goal.against else None
    material = getattr(goal, "material_limit", None)
    yours = your_limit(goal)
    if yours is not None:
        shown = tuple((s, c) for s, c in (("material", material),
                                          ("catalogue", catalogue)) if c is not None)
        return GoalLimit(yours, "yours", shown,
                         limit_said("yours", yours, shown, _a_bare_share(goal)))
    if material is not None:
        # Said by the compile's note on the stand-in, as before M1c.
        return GoalLimit(material, "material",
                         (("catalogue", catalogue),) if catalogue else (), "")
    if catalogue is not None:
        return GoalLimit(catalogue, "catalogue", (), "")
    return GoalLimit(None, None, (), "")


_NO_RECORD = object()


def limit_problems(goal):
    """
    Why a goal's stated limit is not one, each by name - [] where it is, or
    none is stated: a limit is {"sense": "not_above" or "not_below", "value":
    a finite number} on a goal with a quantity, and a sense the goal's share
    contradicts is refused (C3 (i)).
    """
    limit = getattr(goal, "limit", None)
    if limit is None:
        return []
    who = f"goal {goal.id!r}" if goal.id else f"the goal on {goal.quantity or 'nothing'}"
    shape = ('a limit is {"sense": "not_above" or "not_below", "value": a number '
             'in the quantity\'s catalogue unit}')
    if not isinstance(limit, dict):
        return [f"{who}'s limit is {limit!r}: {shape}"]
    out = []
    extra = sorted(set(limit) - set(LIMIT_KEYS))
    if extra:
        out.append(f"{who}'s limit holds {', '.join(map(repr, extra))}, which a "
                   f"limit does not have: {shape}")
    sense = limit.get("sense")
    if "sense" not in limit:
        out.append(f"{who}'s limit states no sense: write \"not_above\" or "
                   f"\"not_below\" - there is no default")
    elif sense not in LIMIT_SENSES:
        out.append(f"{who}'s limit has the sense {sense!r}, which is neither "
                   f"\"not_above\" nor \"not_below\"")
    value = limit.get("value")
    if "value" not in limit:
        out.append(f"{who}'s limit states no value: {shape}")
    elif isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        out.append(f"{who}'s limit value is {value!r}, which is not a finite "
                   f"number: {shape}")
    if not goal.quantity:
        out.append(f"{who} states a limit and asks for no quantity: a limit is "
                   f"in its quantity's unit")
    if sense in LIMIT_SENSES:
        import g4reduce
        try:
            how = g4reduce.parse(goal.reduce) if goal.reduce else None
        except g4reduce.ReductionError:
            how = None
        if how is not None and how.operator in g4reduce.OVER and sense != "not_above":
            out.append(f"{who} asks for {how.describe()} with a limit {sense}: the "
                       f"share over a limit is the share that breaks a not_above "
                       f"limit, and over a not_below one it is the share that "
                       f"meets it - write the sense as not_above, or the level "
                       f"in the reduction")
    return out


class Have:
    """Something the user already has, which changes the model rather than
    decorating it: a measured property is not computed, and measurements plus a
    free parameter make calibration possible where it was not before."""

    KINDS = [("measurement", "Measurements of something the model predicts"),
             ("property", "A material property from a datasheet"),
             ("history", "An operating log to drive the model with"),
             ("baseline", "A previous run to compare against"),
             ("benchmark", "A published case this should reproduce")]

    def __init__(self, kind="measurement", quantity="", where="", path="",
                 note=""):
        self.kind = kind
        self.quantity = quantity
        self.where = where
        self.path = path
        self.note = note

    def describe(self):
        label = dict(self.KINDS).get(self.kind, self.kind)
        bits = [label]
        if self.quantity:
            bits.append(self.quantity)
        if self.where:
            bits.append(f"in {self.where}")
        if self.path:
            bits.append(os.path.basename(self.path))
        return " - ".join(bits)

    def to_dict(self):
        return {"kind": self.kind, "quantity": self.quantity,
                "where": self.where, "path": self.path, "note": self.note}

    @classmethod
    def from_dict(cls, data):
        return cls(**{k: data.get(k, "") for k in
                      ("kind", "quantity", "where", "path", "note")})


class Applied:
    """
    One external effect, switched on with a value.

    Not physics the model works out - a condition it works under. Because it
    owns its quantity outright, saying "it is at one atmosphere" stops the app
    asking where the pressure comes from, which is the whole point of asking
    for it up front.
    """

    def __init__(self, load="", where=None, value=None, note=""):
        self.load = load                    # catalog Load id
        self.where = list(where or [])      # bodies; empty means all of them
        self.value = value
        self.note = note

    @property
    def id(self):
        return f"load:{self.load}"

    def spec(self):
        return g4catalog.load(self.load)

    def quantity(self):
        entry = self.spec()
        return entry.quantity if entry else ""

    def amount(self):
        entry = self.spec()
        if self.value is not None:
            return float(self.value)
        return float(entry.default) if entry else 0.0

    def describe(self):
        entry = self.spec()
        if entry is None:
            return self.load
        where = ", ".join(self.where) if self.where else "every body"
        return f"{entry.label}: {self.amount():g} {entry.unit} in {where}".strip()

    def to_dict(self):
        return {"load": self.load, "where": list(self.where),
                "value": self.value, "note": self.note}

    @classmethod
    def from_dict(cls, data):
        return cls(load=data.get("load", ""), where=data.get("where", []),
                   value=data.get("value"), note=data.get("note", ""))


class Domain:
    """One capability, computed one way, in some set of bodies."""

    def __init__(self, capability="", method="", where=None, params=None,
                 why="", pinned=False):
        self.capability = capability
        self.method = method
        self.extended = []
        self.where = list(where or [])
        self.params = dict(params or {})
        self.why = why                      # which goal or need put it here
        self.pinned = pinned                # the user chose it; do not re-derive
        # Read from a file: the method and bodies it was stated with; None for
        # a domain made in this session. Never written, and `to_dict` and
        # equality of documents ignore it; `from_dict` sets it, a copy keeps
        # it. A file is its author's statement, so reading one is what keeps
        # it - through the app, a script or a test alike - and `pinned` is
        # written back as it was read.
        self.stated = None

    # Bodies a goal of the user's extended this kept domain to (`extended`)
    # are worked out again on every resolve - taken back first, and put back
    # only while a goal still asks - so a goal added and removed leaves the
    # domain where it was. In memory only: once saved, its bodies are stated.
    # A body set by hand is not an extension: whoever assigns `where` - the
    # "Add a phenomenon" dialog, a script - has said where the domain is, and
    # nothing is taken back from that. The resolver's own extension appends.
    @property
    def where(self):
        return self._where

    @where.setter
    def where(self, bodies):
        self._where = list(bodies)
        self.extended = []

    @property
    def id(self):
        return f"domain:{self.capability}"

    def kept(self):
        """Whether `Study.resolve` keeps this domain as it stands: a file
        stated it, or the user chose it. Anything else the resolver adopted,
        and adopts again from what asks for it."""
        return bool(self.pinned or self.stated is not None)

    def as_stated(self):
        """Whether this is still the method, on the bodies, a file stated."""
        return self.stated == (self.method, tuple(self.where))

    def cap(self):
        return g4catalog.capability(self.capability)

    def spec(self):
        cap = self.cap()
        return cap.method(self.method) if cap else None

    def implemented(self):
        """Whether this can be built, not whether it says it can."""
        method = self.spec()
        return bool(method and method.ready())

    def label(self):
        cap, method = self.cap(), self.spec()
        return f"{cap.label if cap else self.capability} - " \
               f"{method.label if method else self.method}"

    def to_dict(self):
        return {"capability": self.capability, "method": self.method,
                "where": list(self.where), "params": dict(self.params),
                "why": self.why, "pinned": self.pinned}

    @classmethod
    def from_dict(cls, data):
        domain = cls(capability=data.get("capability", ""),
                     method=data.get("method", ""), where=data.get("where", []),
                     params=data.get("params", {}), why=data.get("why", ""),
                     pinned=data.get("pinned", False))
        domain.stated = (domain.method, tuple(domain.where))
        return domain


class EngineUse:
    """An external code, and the one way this study uses it.

    The same code appears twice if a study wants it twice - once tabulated
    before the clock starts and once live - because those are different
    questions, not different codes."""

    def __init__(self, engine="", usage="per_step", produces=None, params=None,
                 why="", tag="", pinned=False, adopted_by=""):
        self.engine = engine
        self.usage = usage
        self.produces = list(produces or [])
        self.params = dict(params or {})
        self.why = why
        # Empty for the first use of an engine in a mode, so every study
        # written before this existed keeps exactly the ids it had. A second
        # use of the same engine in the same mode - two OpenFOAM cases, a
        # coolant loop and a plenum - needs telling apart, and `Study.
        # name_engines` is what assigns it.
        self.tag = str(tag or "")
        # Chosen, not derived: kept by `Study.resolve` as it stands, the way a
        # pinned domain is. A study that names its solvers directly - OpenMC
        # and a finite-element solve, say, which no catalogue method stands
        # for - would otherwise lose them the first time anything re-resolved
        # it, and run on whatever the catalogue recommends instead.
        self.pinned = bool(pinned)
        # The domain whose method brought this engine in, if one did. Such a
        # use is that method's: it goes when the method changes, and if the
        # user edits it, it is the edit of that method's engine that is kept -
        # never a use some other method or the file named, which a method
        # wanting the same engine at another usage must not be folded into.
        self.adopted_by = str(adopted_by or "")
        # Read from a file, as `Domain.stated` is: never saved.
        self.stated = False

    def regions(self, names):
        """Which of the bodies `names` this use answers for.

        The compiler's own rule (`g4compile._engine_block`): every body, unless
        the use or its connection file lists `where`. Read here from the file
        itself, because the resolver has to know which bodies an engine claims
        before anything is compiled. A connection that cannot be read claims
        every body, and compiling it reports why it cannot be read.
        """
        chosen = self.params.get("where")
        if chosen is None:
            chosen = self._connection().get("where")
        if isinstance(chosen, list):
            return [name for name in names if name in chosen]
        return list(names)

    def setting(self, name):
        """(True, value) where this use or its connection sets `name`.

        What a study may change about an engine: a setting it already has, in
        the study or in the connection file behind it. A name neither sets is
        one the bridge would never read, and a sweep over it would come back
        flat and look like an answer.
        """
        if name in self.params:
            return True, self.params[name]
        connection = self._connection()
        if name in connection:
            return True, connection[name]
        return False, None

    def bodies_named(self):
        """
        [(setting, [body names])]: every body this use names in a setting its
        engine reads by body, read as that engine reads it (stage 6b,
        review 8, B1 and B7).

        Each setting once, where it is in effect - the study's entry over the
        connection file (`setting`), as the bridge's own options are merged -
        so a connection setting the study overrides names nothing. And in the
        form the bridge that will run declares it reads it in
        (`g4engine.Adapter.BY_BODY`, the bridge `g4engine.adapter_class`
        picks): a `boundary` names bodies only where it is kept by body, not
        where it states the faces of the one body its `where` names; a
        conductivity only where it is a map.
        """
        import g4engine
        kind = g4engine.adapter_class(self.engine, self.params) or g4engine.Adapter
        found = []
        for key, read in kind.BY_BODY.items():
            known, value = self.setting(key)
            names = read(value) if known else []
            if names:
                found.append((key, names))
        return found

    def bodies_stated_empty(self):
        """
        The bodies this use's settings themselves state hold nothing, read as
        its bridge declares (`g4engine.Adapter.STATED_EMPTY`): an OpenMC
        connection's {"void": true} entry (stage 8, M2-14a r2). Only the
        matter check leaves them out; they stay names `bodies_named` holds to
        the geometry.
        """
        import g4engine
        kind = g4engine.adapter_class(self.engine, self.params) or g4engine.Adapter
        empty = set()
        for key, read in kind.STATED_EMPTY.items():
            known, value = self.setting(key)
            empty.update(read(value) if known else [])
        return empty

    def _connection(self):
        """The connection file's settings, or {} where there is none to read
        (`connection_unread` says which of the two)."""
        return self._read_connection()[0]

    def connection_unread(self):
        """Why the connection file this use names cannot be read here, or None
        where it names none or it reads. The path is read against the working
        folder, so the same study opened from another folder does not find it;
        that miss was silent, and what followed blamed the file's content
        (stage B5's later item G-11 (a))."""
        return self._read_connection()[1]

    def _read_connection(self):
        if not self.params.get("config"):
            return {}, None
        path = os.path.abspath(self.params["config"])
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as error:
            return {}, (f"connection file {path} ({self.params['config']!r} read "
                        f"against the working folder {os.getcwd()}) cannot be "
                        f"read: {error.strerror or error}")
        except ValueError as error:
            return {}, f"connection file {path} cannot be read as JSON: {error}"
        return (data if isinstance(data, dict) else {}), None

    @property
    def id(self):
        base = f"engine:{self.engine}:{self.usage}"
        return f"{base}:{self.tag}" if self.tag else base

    def spec(self):
        return g4catalog.engine(self.engine)

    def label(self):
        eng = self.spec()
        mode = dict((m, l) for m, l, _h in g4catalog.USAGE_MODES).get(self.usage,
                                                                     self.usage)
        return f"{eng.label if eng else self.engine} - {mode.lower()}"

    def to_dict(self):
        entry = {"engine": self.engine, "usage": self.usage,
                 "produces": list(self.produces), "params": dict(self.params),
                 "why": self.why}
        if self.tag:
            entry["tag"] = self.tag
        if self.pinned:
            entry["pinned"] = True
        if self.adopted_by:
            entry["adopted_by"] = self.adopted_by
        return entry

    @classmethod
    def from_dict(cls, data):
        use = cls(engine=data.get("engine", ""),
                  usage=data.get("usage", "per_step"),
                  produces=data.get("produces", []),
                  params=data.get("params", {}), why=data.get("why", ""),
                  tag=data.get("tag", ""), pinned=data.get("pinned", False),
                  adopted_by=data.get("adopted_by", ""))
        use.stated = True
        return use


def _engine_reads(use):
    """The quantities an engine use reads, as its bridge declares them.

    Asked of the adapter the compiler would build, imported here rather than
    at the top because the compiler imports this module. An engine whose
    bridge cannot be built reads nothing as far as the resolver is concerned,
    and compiling it says why.
    """
    try:
        import g4compile
        adapter, _problem = g4compile._adapter_for(use, None, None)
        return list(adapter.needs()) if adapter is not None else []
    except Exception:
        return []


class Coupling:
    """One derived connection: who tells whom what, and how often.

    Never drawn by hand. It exists because two catalog entries named the same
    quantity and the resolver matched them in the same body."""

    CADENCE = {"substep": "every substep", "macro": "held across a macro step",
               "constant": "fixed before the clock starts",
               "material": "from the material"}

    def __init__(self, quantity="", source="", target="", where="",
                 cadence="substep"):
        self.quantity = quantity
        self.source = source
        self.target = target
        self.where = where
        self.cadence = cadence

    def describe(self):
        where = "" if self.where == GLOBAL else f" in {self.where}"
        return (f"{self.quantity}{where}: {_short(self.source)} "
                f"-> {_short(self.target)}")

    def to_dict(self):
        return {"quantity": self.quantity, "from": self.source,
                "to": self.target, "where": self.where,
                "cadence": self.cadence, "derived": True}

    @classmethod
    def from_dict(cls, data):
        return cls(quantity=data.get("quantity", ""), source=data.get("from", ""),
                   target=data.get("to", ""), where=data.get("where", ""),
                   cadence=data.get("cadence", "substep"))


class Open:
    """A hole, or a choice. Legal, saved, and shown on the contract page.

    `blocking` separates a question that stops the study from one that merely
    defaults: a source quantity nobody provides is zero, which is often exactly
    right, while a state quantity nobody solves is a real gap.

    `kind` separates the two shapes a question comes in. A *state* question
    wants a number. A *choice* question is what a driver really is - "what is
    heating this?" - and it carries the candidates the catalog found, so the
    interview can list them instead of inventing an answer."""

    def __init__(self, question="", quantity="", where="", blocking=True,
                 why="", answer=None, kind="state", options=None,
                 provisional=""):
        self.question = question
        self.quantity = quantity
        self.where = where
        self.blocking = blocking
        self.why = why
        self.answer = answer                # None until the user states one
        self.kind = kind                    # "state" or "choice"
        self.options = list(options or [])  # [(capability id, method id, label)]
        self.provisional = provisional      # capability adopted pending an answer
        # Read from a file, as `Domain.stated` is: never saved. A question the
        # file holds says its read was never left unfed; one this session
        # raised says nothing about the file.
        self.stated = False

    # The kinds of question a stated value or choice answers, named in one
    # place (stage 7, milestone 3; N2, Gate's C-a): a number answers a state
    # question, a capability answers a choice. A field question is answered
    # only by a method that publishes the field, never by a value or a choice,
    # and a kind nobody has classed is answered by none until someone does
    # (`tests/test_field_goals.py` fails on a kind in the source that neither
    # tuple names).
    ANSWERED_BY_A_VALUE = ("state", "choice")
    NOT_ANSWERED_BY_A_VALUE = ("field",)

    def answered(self):
        """Whether an answer stated here answers the question: only on a kind
        a value answers. Elsewhere an answer a file or a script states is kept
        on its question as stated, and matched or carried nowhere else - a key
        without its kind once moved a field question's "none" onto the walk's
        choice of what produces the quantity, and every method that did went
        (stage 7, milestone 3; N2, found by the LLM session)."""
        return self.answer is not None and self.kind in self.ANSWERED_BY_A_VALUE

    def to_dict(self):
        return {"question": self.question, "quantity": self.quantity,
                "where": self.where, "blocking": self.blocking,
                "why": self.why, "answer": self.answer, "kind": self.kind,
                "options": [list(o) for o in self.options],
                "provisional": self.provisional}

    @classmethod
    def from_dict(cls, data):
        hole = cls(question=data.get("question", ""),
                   quantity=data.get("quantity", ""), where=data.get("where", ""),
                   blocking=data.get("blocking", True), why=data.get("why", ""),
                   answer=data.get("answer"), kind=data.get("kind", "state"),
                   options=[tuple(o) for o in data.get("options", [])],
                   provisional=data.get("provisional", ""))
        hole.stated = True
        return hole


class Vary:
    """One thing that is not a single number: a range to sweep, a distribution
    to sample, or a parameter a fit is allowed to move."""

    KINDS = [("range", "Sweep a range"), ("list", "Try these values"),
             ("normal", "Normal distribution"),
             ("uniform", "Uniform between bounds"),
             ("free", "Let a fit move it")]

    def __init__(self, target="", kind="range", low=0.0, high=1.0, steps=5,
                 values=None, mean=0.0, sd=0.0, source="", correlated_with="",
                 correlation=0.0):
        self.target = target                # dotted path into the study
        self.kind = kind
        self.low = low
        self.high = high
        self.steps = steps
        self.values = list(values or [])
        self.mean = mean
        self.sd = sd
        self.source = source                # where the range came from
        # Two uncertain inputs that move together are not two independent
        # ones, and sampling them as if they were understates the spread when
        # they reinforce and overstates it when they oppose. `correlation` is
        # a rank correlation with `correlated_with`, in -1 to 1, and nothing
        # here is assumed: an entry that says nothing is independent, which is
        # a modelling choice and is now one somebody made rather than one the
        # sampler made for them.
        self.correlated_with = correlated_with
        self.correlation = float(correlation)

    def describe(self):
        if self.kind == "range":
            return f"{self.target}: {self.low:g} to {self.high:g}, {self.steps} steps"
        if self.kind == "list":
            return f"{self.target}: {', '.join(str(v) for v in self.values)}"
        tied = (f", rank correlation {self.correlation:+g} with "
                f"{self.correlated_with}"
                if self.correlated_with and self.correlation else "")
        if self.kind == "normal":
            return (f"{self.target}: normal, mean {self.mean:g}, "
                    f"sd {self.sd:g}{tied}")
        if self.kind == "uniform":
            return f"{self.target}: uniform {self.low:g} to {self.high:g}{tied}"
        return f"{self.target}: free parameter"

    def run_count(self):
        if self.kind == "range":
            return max(int(self.steps), 1)
        if self.kind == "list":
            return max(len(self.values), 1)
        return 1

    def to_dict(self):
        return {"target": self.target, "kind": self.kind, "low": self.low,
                "high": self.high, "steps": self.steps,
                "values": list(self.values), "mean": self.mean, "sd": self.sd,
                "source": self.source,
                "correlated_with": self.correlated_with,
                "correlation": self.correlation}

    @classmethod
    def from_dict(cls, data):
        return cls(**{k: data.get(k, getattr(cls(), k)) for k in
                      ("target", "kind", "low", "high", "steps", "values",
                       "mean", "sd", "source", "correlated_with",
                       "correlation")})


def _short(provider_id):
    """Provider ids are prefixed so the contract page can tell them apart."""
    if provider_id.startswith("domain:"):
        cap = g4catalog.capability(provider_id.split(":", 1)[1])
        return cap.label if cap else provider_id
    if provider_id.startswith("engine:"):
        parts = provider_id.split(":")
        eng = g4catalog.engine(parts[1]) if len(parts) > 1 else None
        return f"{eng.label.split(' - ')[0] if eng else parts[1]} ({parts[-1]})"
    if provider_id == "system":
        return "the material"
    if provider_id.startswith("stated:"):
        return "a value you stated"
    if provider_id.startswith("load:"):
        entry = g4catalog.load(provider_id.split(":", 1)[1])
        return entry.label if entry else provider_id
    return provider_id


# ===========================================================================
# The study
# ===========================================================================

class Study:
    """Everything the user asked for, and what the resolver made of it."""

    def __init__(self, title="Untitled study"):
        self.title = title

        # -- Act I: the question ---------------------------------------------
        self.study_type = "transient"
        self.rigor = "design"
        self.samples = 100                  # for the study types that sample
        self.goals = []
        self.have = []
        self.loads = []                     # external effects, as Applied

        # -- Act II: the model (derived, then corrected) ----------------------
        self.domains = []
        self.engine_uses = []
        self.couplings = []
        self.vary = []
        self.open = []

        # -- Act III: the clock ----------------------------------------------
        self.schedule = {"integrator": "ros2", "t_start": 0.0, "t_end": 3600.0,
                         "dt": 60.0, "output_every": 60.0, "phases": []}

        self.outputs = []
        self.notes = []                     # resolver commentary, not saved as truth
        self.unknown = {}                   # keys from a newer catalog, preserved
        self.path = None
        # What its named materials are beside this computer's catalog, said
        # when the file is opened and never saved (stage 7b, M5a): a material
        # the catalog lacks, or one it holds otherwise - never applied.
        self.said = []
        # The system this study is about, as a `g4regions.SystemSpec` dict.
        #
        # A study on its own is a question with nothing to ask it of: the
        # goals name bodies, the loads name bodies, and the bodies live in the
        # model. Carrying it here makes a study file one thing you can open
        # rather than two you have to open in the right order.
        self.model = None

    # -- convenience ---------------------------------------------------------
    def type_spec(self):
        return g4catalog.study_type(self.study_type)

    def needs_vary(self):
        spec = self.type_spec()
        return bool(spec and "vary" in spec.needs)

    def needs_clock(self):
        spec = self.type_spec()
        return bool(spec and spec.clock)

    def next_goal_id(self):
        n = 1
        used = {g.id for g in self.goals}
        while f"g{n}" in used:
            n += 1
        return f"g{n}"

    def domain(self, capability):
        for d in self.domains:
            if d.capability == capability:
                return d
        return None

    def stated_bodies(self, geometry=None, derived=True):
        """
        [(what states it, body name)] for every body this study points at by
        name: its goals, what it has, its loads, its domains, its answers and
        questions, its couplings, every setting an engine reads by body - as
        the engine reads it (`EngineUse.bodies_named`) - the model's settings
        for each body, and each interface the geometry states. Everywhere a
        study writes a body's name, in the order written; `GLOBAL` and blanks -
        "every body" - are not names. With `derived` False, what the resolver
        worked out from those - a domain it adopted, a coupling - is left out.

        Read by `names_refused`, which holds each against the bodies the
        geometry places (stage 6b, M3c; Gate's C11): one list of what a
        study names, so that no reader has to be found again to learn whether
        it asks the question.
        """
        found = []

        def add(what, names):
            for name in ([names] if isinstance(names, str) else names or ()):
                if isinstance(name, str) and name and name != GLOBAL:
                    found.append((what, name))

        for goal in self.goals:
            add(f"goal {goal.id or goal.quantity}", goal.where)
        for have in self.have:
            add(f"what you have ({have.kind}"
                + (f" of {have.quantity})" if have.quantity else ")"), have.where)
        for load in self.loads:
            add(f"the load {load.load}", load.where)
        for domain in self.domains:
            if derived or domain.kept():
                add(f"the {domain.capability} domain", domain.where)
        for hole in self.open:
            add(f"the {'value stated' if hole.answered() else 'question'} "
                f"for {hole.quantity}", hole.where)
        for coupling in (self.couplings if derived else ()):
            add(f"the coupling of {coupling.quantity}", coupling.where)
        for use in self.engine_uses:
            for key, names in use.bodies_named():
                whose = ("its study entry" if key in use.params
                         else "its connection file")
                add(f"the engine {use.id} ({whose}'s {key})", names)
        model = self.model if isinstance(self.model, dict) else {}
        if geometry is None:
            geometry = model.get("geometry") or {}
        regions = model.get("regions")
        if isinstance(regions, dict):
            # A repeated body's own entry is its matter, which each instance
            # takes where the file states none for it by name - a name, then,
            # that points at a description on purpose - unless it states what
            # no instance takes, which is said rather than dropped (review 8,
            # B10; `g4regions.INHERITED`).
            import g4placement
            import g4regions
            try:
                repeated = {by.get("name") for by, _number
                            in g4placement.instance_table(geometry).values()}
            except g4placement.PlacementError:
                repeated = set()    # `names_refused` says what is wrong there
            for name, entry in regions.items():
                withheld = (g4regions.never_inherited(entry)
                            if name in repeated else [])
                if name in repeated and not withheld:
                    continue
                add("the model's settings"
                    + (f" ({' and '.join(withheld)}, which no body a rule "
                       f"places takes from it)" if withheld else ""), name)
        for entry in (geometry or {}).get("interfaces") or ():
            if isinstance(entry, dict):
                add(f"the interface {entry.get('name')}",
                    list(entry.get("between") or ()))
        return found

    # ==================================================================
    # The resolver: the one rule, run to closure
    # ==================================================================
    def name_engines(self):
        """Give every engine use an id nothing else in this study answers to.

        An id is derived from the engine and the mode it is used in, which is
        unique for almost every study and is why it was never stored. Two live
        uses of the same engine - two OpenFOAM cases, or a transport model and
        a controller built on the same bridge - collide, and the collision used
        to surface as `there is already a block called ...` from deep inside
        the model builder, which says nothing about what to do.

        The first use of an engine in a mode keeps the bare id, so every study
        written before this keeps the ids its couplings already name. Order is
        the study's own, so the assignment is stable across a save and an open.
        """
        seen = {}
        for use in self.engine_uses:
            key = (use.engine, use.usage)
            seen[key] = seen.get(key, 0) + 1
            use.tag = "" if seen[key] == 1 else str(seen[key])
        return self.engine_uses

    def resolve(self, view):
        """
        Work out what would have to run to answer the goals.

        Resolving a study that is already resolved changes nothing. What a
        file stated or the user chose is kept as it stands - a domain with its
        method, its bodies and its numbers; an engine use - and only what the
        resolver itself adopted is worked out again, from what asks for it.
        What a file's domain reads and the file left unfed stays unfed
        (`_left_unfed`), and is said. Returns the list of open questions,
        which is also left on `self.open`.

        And what the resolver adopts is what the compiler takes, where the
        compiler says it cannot mean anything (stage 6b). Whether a
        method fits depends on the finished study - a gradient stress needs
        its body solved as a profile, which nothing halfway through the walk
        can know - so the walk is first tried on a copy and the compiler's own
        model step asked of the result (`_go_back`). A method of the
        resolver's choosing refused as unfit for a body (`g4system.Unfit`) is
        set aside in that body and the walk tried again; then the study itself
        is walked once, with what was set aside, and each set-aside is said in
        the compiler's words. A refusal that asks for an input nobody gave
        (`g4system.NeedsInput`) is the user's to answer, and so is one of what
        the file or the user chose, in the bodies they chose it for: refused,
        it stays refused, and the compile says so.
        """
        held = [o for o in self.open if o.kind == "field" and o.stated]
        # What a file or a script stated on a field question, by its key:
        # kept on the field question asked for that key again, said where it
        # goes (stage 7, milestone 3; N2).
        on_fields = {(o.quantity, o.where): (o.answer, o.why, o.stated)
                     for o in self.open
                     if o.kind == "field" and o.answer is not None}
        aside, said = self._go_back(view)
        self._walk(view, aside)
        self.notes.extend(self._went_back(said))
        # A stored formula read differently since stage 7b is said at every
        # resolve, while the spelling is in the file.
        reader = getattr(getattr(view, "spec", None), "read_notes", None)
        if reader is not None:
            self.notes.extend(note for note in reader() if note not in self.notes)
        self._ask_fields(view, held, on_fields)
        return self.open

    def _ask_fields(self, view, held=(), on_fields=None):
        """
        A goal that names a number of a field - its largest value, its mean
        by volume, the value at a place - where nothing here answers the
        quantity as a field: an open question on the goal, naming what could
        (stage 7), in place of a compile that says nothing publishes
        it.

        Asked of the compiler's own wiring step (`g4compile.wiring`), after
        the go-back has set aside whatever of the resolver's own it could:
        what is left is the study's own choice - a method the file or the
        user chose, which is theirs to change - or nothing the resolver may
        adopt. The question names the methods that would answer it as a
        field there, each found by asking the same step of the study with
        that method in place, and the engines whose bridges can answer it as
        a field, with what their connections must name (`field_engines`). It
        blocks: the goal cannot be answered as it is asked.

        Made again by every resolve, from the study as it stands, so that
        resolving twice is resolving once; a question the file held that is
        not asked again is named as gone. `held` is the file's field
        questions before this resolve.
        """
        spec = getattr(view, "spec", None)
        if spec is None or not any(g.reduce for g in self.goals):
            self._say_fields_gone(held, (), on_fields or {})
            return
        try:
            import g4compile
        except Exception:
            return
        wanted = {}         # (quantity, body) -> (goal, rule, producer record)
        plan = g4compile.wiring(self, spec)
        for found in plan.refused:
            if found.field is None:
                continue
            goal, quantity, body, how = found.field
            wanted.setdefault((quantity, body), (goal, how, found.record))
        owners = getattr(self, "_owners", {})
        for goal in self.goals:
            if not goal.reduce or _is_global(goal.quantity):
                # One number for the model has no field; the compile refuses
                # a rule on it at the goal (stage 7, review 1, F4).
                continue
            for body in self._goal_regions(goal, view):
                if body != GLOBAL and (goal.quantity, body) not in owners:
                    wanted.setdefault((goal.quantity, body),
                                      (goal, goal.reduce, None))
        if not plan.goals_reached and plan.refused:
            # A refusal before the goals hides what they would have said, and
            # it is said that they wait (stage 7, review 1, F6).
            waiting = sorted({goal.quantity for goal in self.goals
                              if goal.reduce and not _is_global(goal.quantity)})
            if waiting:
                self.notes.append(
                    f"Whether the goals' numbers of {', '.join(waiting)} can "
                    f"be answered as fields is not asked yet - it is asked "
                    f"once this, where the compile stops before the goals, is "
                    f"answered: {plan.refused[0].words}")
        mine_now = inputs_asked(plan)
        # Where the quantity is a profile there and the rule is asked of a
        # mesh - a face's points, a share of cells - the producer answers a
        # field, only not the one asked of (stage 7, milestone 2).
        on_a_profile = set()
        for quantity, body in wanted:
            source = (g4compile._field_source(plan, quantity, body)
                      if plan.goals_reached else None)
            if source is not None and source[2] == "profile":
                on_a_profile.add((quantity, body))
        asked = [self._field_question(view, spec, goal, quantity, body, how,
                                      record, owners.get((quantity, body), ""),
                                      mine_now,
                                      (quantity, body) in on_a_profile)
                 for (quantity, body), (goal, how, record) in wanted.items()]
        mine = {(o.quantity, o.where) for o in asked}
        self.open = [o for o in self.open
                     if (o.quantity, o.where) not in mine or o.answered()] + asked
        before = {(o.quantity, o.where, o.why) for o in held}
        for hole in asked:
            hole.stated = (hole.quantity, hole.where, hole.why) in before
            # An answer stated on this field question stays on it, as stated,
            # and answers nothing (`Open.answered`); it is said, not carried.
            # Carried by the key the question is asked for (one field
            # question a quantity and body), whichever goal asks it now; a
            # different goal from the one it was stated under is said.
            key = (hole.quantity, hole.where)
            if on_fields and key in on_fields:
                hole.answer, was_why, _stated = on_fields[key]
                place = ("" if hole.where in (None, "", GLOBAL)
                         else f" in {hole.where}")
                self.notes.append(
                    f"{hole.quantity}{place}: the answer {hole.answer!r} stated "
                    f"on its field question is kept as stated and answers "
                    f"nothing - a field question is answered by a method that "
                    f"publishes the field"
                    + ("" if was_why == hole.why else
                       "; it was stated when another goal asked the question, "
                       "and stays on the question this goal asks"))
        order = getattr(self, "_recorded_order", [])
        place = {key: index for index, key in reversed(list(enumerate(order)))}
        self.open.sort(key=lambda o: place.get((o.quantity, o.where), len(order)))
        self._say_fields_gone(held, mine, on_fields or {})

    def _say_fields_gone(self, held, asked, on_fields=None):
        """Name a field question the file held that this resolve did not ask,
        and an answer stated on one, which goes with its question - a file's
        or a script's alike (stage 7, milestone 3; N2)."""
        on_fields = on_fields or {}
        said = set()
        for hole in held:
            if (hole.quantity, hole.where) in asked:
                continue
            place = "" if hole.where in (None, "", GLOBAL) else f" in {hole.where}"
            answer = on_fields.get((hole.quantity, hole.where))
            said.add((hole.quantity, hole.where))
            self.notes.append(
                f"{hole.quantity}{place} was a question the file held, on a "
                f"goal's number of it as a field: nothing asks it now - the "
                f"body is solved in space for it, or no goal names such a "
                f"number - and the question went with it"
                + (f", with the answer {answer[0]!r} stated on it."
                   if answer is not None else "."))
        for (quantity, where), (answer, _why, _stated) in sorted(
                on_fields.items(), key=lambda item: str(item[0])):
            if (quantity, where) in asked or (quantity, where) in said:
                continue
            place = "" if where in (None, "", GLOBAL) else f" in {where}"
            self.notes.append(
                f"{quantity}{place}: the field question with the answer "
                f"{answer!r} stated on it is not asked now - the body is solved "
                f"in space for it, or no goal names such a number - and the "
                f"answer went with it.")

    def _field_question(self, view, spec, goal, quantity, body, how, record,
                        owner, asked_now=frozenset(), profile=False):
        """The open question on a goal's number of a field that nothing here
        answers as a field in `body`. See `_ask_fields`. `asked_now` is what
        `inputs_asked` reads off the study as it stands."""
        import g4reduce
        try:
            rule = g4reduce.parse(how).describe()
        except Exception:
            rule = how
        if record is not None:
            # Not whose choice it is: a save makes the resolver's pick the
            # file's own (stage 5d), and the question is the file's too - its
            # words read the same after a save and a reopen (review 1, found
            # by the sweep's `+field` on 03 once the go-back left it asked).
            now = (f"it comes from {record.label()} as a profile - cells "
                   f"along one line through the body - and the goal's rule "
                   f"is asked of a mesh" if profile else
                   f"it comes from {record.label()} as one number")
        elif owner == "system":
            now = "it is read from the mixture the body holds"
        elif owner.startswith("stated:"):
            now = "it is a number stated for it"
        else:
            use = next((e for e in self.engine_uses if e.id == owner), None)
            now = (f"it comes from {use.label()} as one number" if use else
                   "nothing here works it out" if not owner else
                   f"it comes from {owner} as one number")
        options, first = [], []
        for cap, method in self._candidates(quantity, body, view):
            if record is not None and (cap.id, method.id) == (
                    record.capability, record.method):
                continue
            answers, said = self._answers_as_field(
                view, spec, quantity, body, cap, method, record, asked_now)
            if answers == "field":
                options.append((cap.id, method.id,
                                f"{cap.label} - {method.label}"))
            elif answers == "input":
                # Not offered (milestone 1's second review, G1; Gate's
                # placement). The trial holds the catalogue's own defaults, so
                # an input it still asks for is one whose default the method
                # refuses - 27's conductor_length, 0 m - and no other value is
                # invented for a trial: whether it answers as a field is not
                # known until the user gives it. 27's plate showed one that,
                # given it, answers one number. Said beside the options.
                first.append(f"{cap.label} - {method.label} asks first: {said} "
                             f"- whether it answers as a field is asked once "
                             f"that is given")
            elif answers == "unavailable":
                # Nor what this machine could not try: said, never passed
                # over (milestone 1's second review, G2).
                first.append(f"{cap.label} - {method.label} could not be tried "
                             f"here: {said}")
        engines = field_engines(quantity)
        can = ("; ".join(label for _c, _m, label in options)
               or "no method the catalogue has for it here does")
        by = ("; or an engine the study states: " + "; ".join(engines)
              if engines else
              "; no engine the catalogue has answers it as a field")
        if first:
            by += "; and " + "; ".join(first)
        return Open(
            question=(f"The goal asks {rule} of {quantity} in {body}, and "
                      f"{quantity} there is not "
                      f"{'on a mesh' if profile else 'a field'}: {now}. "
                      + (f"To ask it, {body} has to be solved on a mesh for "
                         if profile else
                         f"To ask it of a field, {body} has to be solved in "
                         f"space for ")
                      + f"{quantity} - {can}{by}."),
            quantity=quantity, where=body, blocking=True,
            why=f"goal {goal.id or '?'}", kind="field", options=options)

    def _answers_as_field(self, view, spec, quantity, body, cap, method, record,
                          asked_now=frozenset()):
        """Whether `cap`.`method` in `body`, in place of what answers it now,
        publishes `quantity` there as a field: asked of the compiler's own
        wiring step on a copy of the study, as though the user had chosen it.
        (what, words): "field" where it does; "input" and the refusal's words
        where the step stops first at an input that method itself asks for
        (`NeedsInput`) - the trial holds the catalogue's own defaults, so this
        is an input whose default the method refuses; "unavailable" and the
        machine's words where it stops at what this machine lacks; "" otherwise
        - and where it would answer only through an engine it brings whose
        connection names nothing it must - an input the wiring step asks that
        was not asked before (`inputs_asked`): that is the engine's to offer,
        with what it needs."""
        import g4compile
        trial = self._trial()
        aside = list(getattr(self, "_aside", ()))
        if record is not None:
            # Out of that body, as the go-back takes a method out: a domain of
            # one capability is extended to a body unless its method is set
            # aside there (`_adopt`).
            for domain in trial.domains:
                if ((domain.capability, domain.method)
                        == (record.capability, record.method)
                        and (not domain.where or body in domain.where)):
                    domain.where = [w for w in (domain.where or view.names())
                                    if w != body]
            aside.append((record.capability, record.method, (body,)))
        trial.open = [o for o in trial.open
                      if (o.quantity, o.where) != (quantity, body)]
        trial.open.append(Open(quantity=quantity, where=body, blocking=False,
                               kind="choice", answer=f"{cap.id}/{method.id}"))
        try:
            trial._walk(view, aside)
            plan = g4compile.wiring(trial, spec)
        except Exception:
            return "", ""
        if any(found.kind == "input" and found.step == "wiring"
               and found.words not in asked_now for found in plan.refused):
            return "", ""   # only by an engine nobody connected
        if not plan.goals_reached:
            first = plan.refused[0] if plan.refused else None
            if first is not None and first.unavailable:
                return "unavailable", first.words
            asks = (first is not None and first.kind == "input"
                    and first.record is not None
                    and (first.record.capability, first.record.method)
                    == (cap.id, method.id))
            return ("input", first.words) if asks else ("", "")
        return ("", "") if any(found.field is not None
                               and found.field[1:3] == (quantity, body)
                               for found in plan.refused) else ("field", "")

    def _go_back(self, view):
        """
        What the walk has to leave out so that what it adopts compiles -
        [(capability, method, bodies)] - and what to say about it.

        Each try walks a copy of the study as it stands (`_trial`); the study
        itself is walked once, after, so everything a walk names as gone is
        named in the resolve in which it went. Each try is put to the
        compiler's model and wiring steps, `g4compile.wiring` - every domain
        claimed and asked its own check, the engines' bridges built and
        nothing of them started, nothing meshed. A method refused
        as unfit for a body the resolver chose it for sets that method aside
        in that body (`_resolvers`), and the walk is tried again. Anything
        else ends it: nothing refused; an input nobody gave; any refusal that
        does not say it is unfit; one of what the file or the user chose, in
        a body they chose it for; one that is no one domain's; or what this
        machine lacks, which is never gone back from - a resolve that did
        would pick other physics on another computer. The first refusal is
        the one the step raises, so an input asked for ends the go-back before
        anything unfit after it is found; that is gone back from once the
        input is given. What the machine lacks, and a resolver that cannot ask
        at all, is said rather than passed over.

        A method set aside because a goal's number of a field cannot be taken
        from it stays set aside only where what the walk adopts in its place
        answers that field, and asks no input that was not asked before
        (`inputs_asked`) - an engine it brought whose connection names nothing
        it must is one: a transport with no model answers nothing. Otherwise the resolver's pick stays, and the
        goal's question is asked, naming what could answer (stage 7, review
        1, F2).
        """
        spec = getattr(view, "spec", None)
        if spec is None:
            return [], [(None, (
                "The go-back was not asked: there is no system to ask about, "
                "so whether the methods the resolver picked compile is "
                "decided once there is one."), ())]
        try:
            import g4compile
        except Exception as error:
            return [], [(None, (
                f"The go-back is unavailable here ({type(error).__name__}: "
                f"{error}): whether the methods the resolver picked compile "
                f"was not asked, so the compile may still refuse one."), ())]
        aside, said = [], []
        # A set-aside for a goal's number of a field is proved by the first
        # try after it that reaches the goals: that field answered, and no
        # input asked that was not asked before (`inputs_asked`) - an engine
        # nobody connected is one. Unproved - a
        # try refused before the goals, the tries ending first - it is taken
        # back with everything set aside after it, and the resolver's pick
        # stays: the goal's question asks (stage 7, review 1, F2).
        pending = None      # (where it starts in aside, in said, field, before)

        def proved(plan):
            _a, _s, field, before = pending
            return (plan.goals_reached and not inputs_asked(plan) - before
                    and not any(r.field is not None
                                and tuple(r.field[1:3]) == field
                                for r in plan.refused))

        def taken_back():
            del aside[pending[0]:]
            del said[pending[1]:]
            return aside, said

        bodies = len(view.names()) if hasattr(view, "names") else 1
        for _try in range(GO_BACK_LIMIT * max(1, bodies)):
            trial = self._trial()
            trial._walk(view, aside)
            plan = g4compile.wiring(trial, spec)
            if pending is not None and plan.goals_reached:
                if not proved(plan):
                    return taken_back()
                pending = None
            found = plan.refused[0] if plan.refused else None
            if found is None:
                return taken_back() if pending is not None else (aside, said)
            if found.unavailable:
                if pending is not None:
                    # Unproved, and taken back - but what stopped it is said:
                    # what this machine lacks is never gone back from, and a
                    # resolve that could not ask says so (stage 7, milestone
                    # 1's second review, G2).
                    taken_back()
                said.append((None, (
                    f"The go-back was not asked past this: {found.words} - "
                    f"what this machine lacks is not the study's, so whether "
                    f"the methods the resolver picked compile beyond it is "
                    f"decided on a machine that has it."), ()))
                return aside, said
            key = trial._resolvers(found)
            if key is None:
                return taken_back() if pending is not None else (aside, said)
            if key in aside:
                break           # no way forward; said below
            aside.append(key)
            said.append((key, found.words,
                         trial._involved(found.record, key[2])))
            if found.field is not None and pending is None:
                pending = (len(aside) - 1, len(said) - 1,
                           tuple(found.field[1:3]), inputs_asked(plan))
        if pending is not None:
            taken_back()        # never proved: the tries ran out on it
        said.append((None, (
            f"The resolver stopped going back after {len(aside)} "
            f"set-aside(s); what it adopted last may still be refused at "
            f"compile."), ()))
        return aside, said

    def _trial(self):
        """A copy of the study to try a walk on. What a walk changes is the
        copy's own; what it only reads - the goals, the loads, the model - is
        shared."""
        trial = copy.copy(self)
        (trial.domains, trial.engine_uses, trial.couplings, trial.open,
         trial.notes) = copy.deepcopy((self.domains, self.engine_uses,
                                       self.couplings, self.open, self.notes))
        return trial

    def _resolvers(self, found):
        """
        What the go-back may set aside for the compiler's refusal `found` -
        (capability id, method id, the bodies it was refused in) - or None
        when it is not the resolver's to go back on.

        Only a method that cannot mean anything in a body is: the refusal
        says so by its kind (`g4system.Unfit`), where it was raised, and
        names the body. It is set aside in that body alone - one domain may
        answer for several bodies, and the others did not refuse it. And only
        in a body the resolver chose it for (`_theirs`): a domain the file
        states, or one adopted on the user's answer, may still have been
        extended by the resolver to a body nobody chose it for, and that body
        is the resolver's to take back. A refusal that does not name its body
        is about every body the domain has, so it is the resolver's only if
        all of them are.
        """
        record = found.record
        if found.kind != "unfit" or record is None:
            return None
        theirs = self._theirs(record)
        if theirs is None:
            return None
        if found.region is not None:
            if found.region in theirs:
                return None
            return (record.capability, record.method, (found.region,))
        if theirs:
            return None
        return (record.capability, record.method, tuple(record.where))

    def _theirs(self, record):
        """
        The bodies the file or the user chose `record` for: None when that
        is every body - a kept domain with no list of its own, or an answer
        for the whole system. A kept domain's own list, less the bodies the
        resolver extended it to; the bodies an answer adopted it for; none
        for a domain that is the resolver's alone.
        """
        if record.kept():
            if not record.where:
                return None
            return [w for w in record.where if w not in record.extended]
        answered = [where for domain, where in getattr(self, "_on_answer", ())
                    if domain is record]
        if GLOBAL in answered:
            return None
        return answered

    def _answering(self, by, where):
        """The domain `by` - an owner's id, as the walk records it - names in
        `where`. A domain's id names its capability, and a capability set up
        for some bodies one way and for others another has one domain per
        body: the first of them is not the one answering everywhere."""
        found = [d for d in self.domains if d.id == by]
        for domain in found:
            if where == GLOBAL or not domain.where or where in domain.where:
                return domain
        return found[0] if found else None

    def _involved(self, record, bodies=None):
        """
        Who answers, in the bodies a domain was refused in, for what its
        method reads: [(quantity, body, the label, whose choice)]. A refusal
        is usually about two choices - a gradient stress refused because heat
        there is one temperature is about the heat model too - and both are
        named.
        """
        cap, method = record.cap(), record.spec()
        wanted = list(cap.requires if cap else []) + list(
            method.requires if method else [])
        owners = getattr(self, "_owners", {})
        out, seen = [], set()
        for quantity in wanted:
            for where in (list(bodies or ()) or record.where or [GLOBAL]):
                by = owners.get((quantity, self._scope_of(quantity, where)))
                if not by or by == record.id or (quantity, where) in seen:
                    continue
                seen.add((quantity, where))
                domain = self._answering(by, where)
                use = next((e for e in self.engine_uses if e.id == by), None)
                if domain is not None:
                    label = domain.label()
                    whose = ("which the file states or the user chose"
                             if domain.kept() else
                             "which the resolver chose too")
                elif use is not None:
                    label, whose = use.label(), "an engine's answer"
                else:
                    label, whose = by, "a stated value"
                out.append((quantity, where, label, whose))
        return tuple(out)

    def _went_back(self, said):
        """The notes for what `_go_back` set aside, now that the study itself
        has been walked and what took each one's place is known."""
        notes = []
        for key, words, involved in said:
            if key is None:
                notes.append(words)
                continue
            capability, method, bodies = key
            place = ", ".join(bodies) if bodies else "every body"
            line = (f"{capability}.{method} was set aside in {place}, because "
                    f"the compiler refuses it: {words}")
            for quantity, where, label, whose in involved:
                at = "" if where in (None, "", GLOBAL) else f" in {where}"
                line += f" Its {quantity}{at} comes from {label}, {whose}."
            notes.append(line + self._in_its_place(capability, method, bodies))
        return notes

    def _in_its_place(self, capability, method, bodies):
        """What a note on a set-aside says took the method's place: whatever
        now answers, in those bodies, for what it gave - of its own
        capability or another's - or that it is asked, and whether the
        catalogue offered anything else for it there at all."""
        owners = getattr(self, "_owners", {})
        cap = g4catalog.capability(capability)
        spec = cap.method(method) if cap else None
        gave = list((spec.provides if spec else None)
                    or (cap.provides if cap else ()))
        now = []
        for where in bodies:
            for quantity in gave:
                by = owners.get((quantity, self._scope_of(quantity, where)))
                domain = self._answering(by, where)
                if domain is None:
                    continue
                name = f"{domain.capability}.{domain.method}"
                if name != f"{capability}.{method}" and name not in now:
                    now.append(name)
        if not bodies:
            now = [f"{capability}.{d.method}" for d in self.domains
                   if d.capability == capability and d.method != method][:1]
        if now:
            return f" In its place: {', '.join(now)}."
        asked = [o for o in self.open
                 if o.kind == "choice" and (not bodies or o.where in bodies)
                 and any(option[0] == capability and option[1] == method
                         for option in o.options)]
        if asked and all(len(o.options) == 1 for o in asked):
            return (" The catalogue offers nothing else for it here, so it "
                    "is asked instead.")
        return (" Nothing else the catalogue offers for it compiles here, so "
                "it is asked instead.")

    def _walk(self, view, aside=()):
        """
        One walk of the resolver, from what is kept to what the goals and the
        kept domains ask for - `resolve`'s body. `aside` is what the go-back
        found the compiler refuses: never recommended there again, though a
        user's own answer is honoured as given.
        """
        # In memory only, for the go-back: each domain adopted on a user's
        # answer, with the body the answer was for, which is the user's
        # choice; what is set aside in this walk; and who owns what.
        self._on_answer = []
        self._aside = list(aside)
        # What a method provides is merged in as its backend registers, and
        # who owns what is read before the walk asks the catalogue anything:
        # without this, what a file left unfed depended on import order.
        g4catalog._ensure_registered()
        pinned = [d for d in self.domains if d.kept()]
        for domain in pinned:
            domain.where = [w for w in domain.where if w not in domain.extended]
            domain.extended = []
        self.domains = list(pinned)
        self._engine_settings = {(e.engine, e.usage): copy.deepcopy(e.params)
                                 for e in self.engine_uses}
        # An engine the user edited that a method brought in goes with the
        # method, once the method is switched to one that does not run it.
        gone = [e for e in self.engine_uses
                if e.pinned and self._orphaned(e, pinned, complete=False)]
        # An engine a stated method brought in stays that method's: it goes if
        # the method is changed, as it always did, and comes back with its
        # numbers while the method stays. Only a use nothing in the file
        # accounts for - named by the file or the user - is kept by itself.
        brought = {(method.engine, method.usage) for method in
                   (self._stated_method(d) for d in pinned)
                   if method is not None and method.engine}
        chosen = [e for e in self.engine_uses if e not in gone and (
            e.pinned or (e.stated and not e.adopted_by
                         and (e.engine, e.usage) not in brought))]
        self.engine_uses = list(chosen)
        self.couplings = []
        self.notes = [self._went(use) for use in gone]
        answered = {(o.quantity, o.where): o
                    for o in self.open if o.answered()}
        stated = [o for o in self.open if o.answered()]
        file_questions = [o for o in self.open if o.stated and not o.answered()]
        recorded_order = [(o.quantity, o.where) for o in self.open]
        self._recorded_order = recorded_order       # for `_ask_fields`
        asked_before = self._asked()
        self.open = []

        owner = {}
        self._owners = owner
        self._claim_loads(owner, view)
        for domain in pinned:
            self._claim(owner, domain, view)
            method = domain.spec()
            if method and method.engine:
                self._adopt_engine(method, domain.cap(), domain.why, domain.id)
        # What a chosen engine produces is its body's, so the resolver does not
        # adopt a method that would write the same quantity beside it: two
        # writers of one body's temperature is invariant 2 broken quietly. An
        # engine a method brought in is claimed by that method's domain, which
        # the walk below adopts again, and so finds its edited engine.
        for use in chosen:
            if not use.adopted_by:
                self._claim_engine(owner, use, view)

        seen = set()
        queue = deque()

        def push(quantity, where, why, asked=False):
            key = (quantity, where)
            if key in seen:
                return
            seen.add(key)
            queue.append((quantity, where, why, asked))

        unfed = self._left_unfed(pinned, owner, asked_before, view)
        for domain in pinned:
            cap = domain.cap()
            if cap is not None:
                for quantity, where in self._reads(domain, view):
                    if (domain, quantity, where) in unfed:
                        continue
                    if quantity in FROM_BODY and self._on_stated_method(domain):
                        continue        # fed by the body itself
                    push(quantity, where, self._needs_it(domain))

        for goal in self.goals:
            if not goal.quantity:
                continue
            for where in self._goal_regions(goal, view):
                push(goal.quantity, where, f"goal {goal.id or '?'}", asked=True)
            crit = goal_limit(goal).judged
            if crit and crit.quantity != goal.quantity:
                for where in self._goal_regions(goal, view):
                    push(crit.quantity, where, f"criterion for goal {goal.id}",
                         asked=True)

        guard = 0
        while queue and guard < 500:
            guard += 1
            quantity, where, why, asked = queue.popleft()
            if (quantity, where) in owner:
                continue

            if quantity in FROM_MIXTURE:
                owner[(quantity, where)] = "system"
                continue

            candidates = self._candidates(quantity, where, view)
            prior = answered.get((quantity, where))
            # What the compiler refused of the resolver's own choices here is
            # not offered again (`_go_back`). A user's answer is theirs, and is
            # honoured from every candidate as given.
            usable = [pair for pair in candidates
                      if not _set_aside(pair, where, aside)]

            if prior is not None:
                picked = self._honour_answer(prior, candidates, quantity, where,
                                             why, owner)
                if picked is None:
                    continue
                cap, method = picked
            elif not candidates:
                self._record_gap(quantity, where, why)
                continue
            elif not usable:
                # Every candidate was set aside: asked, and not a study the
                # compiler refuses. The go-back's own notes say why each went.
                self._record_choice(quantity, where, why, candidates, None,
                                    refused=True)
                continue
            elif self._decided_not_assumed(quantity, asked):
                # How a body moves, and what controls it, are the user's
                # decisions (stage 7, Gate's ruling on 6b's hand-over):
                # a goal on a position used to bring a motion method and a
                # PID on every body, whose setpoint was then asked about the
                # first body it claimed. Asked instead, naming the body, and
                # nothing adopted until it is answered.
                self._record_choice(quantity, where, why, usable, None,
                                    blocking=True,
                                    question=self._decision_question(
                                        quantity, where))
                continue
            elif self._is_driver(quantity):
                # A source nobody asked for is not an assumption to make
                # quietly. Offer the candidates, default to the simplest one
                # that needs nothing itself, and say so.
                picked = self._driver_default(usable)
                self._record_choice(quantity, where, why, candidates, picked)
                if picked is None:
                    continue
                cap, method = picked
            elif (quantity in {"wall_loss"}
                  and len({cap.id for cap, _method in usable}) > 1):
                # A numerical ranking cannot decide which physical phenomenon
                # the user means. `wall_loss`, for example, can come from
                # corrosion or ablation. Both are valid models and choosing the
                # higher-tier one can put re-entry physics in a reactor. Keep a
                # surface the alternatives to the interview/autofill. There is
                # no safe provisional phenomenon: an unresolved result is more
                # honest than a fully runnable model of the wrong mechanism.
                self._record_choice(quantity, where, why, candidates, None)
                continue
            else:
                cap, method = self._recommend(usable)

            domain, extended = self._adopt(cap, method, where, why, view, asked)
            if domain is not None:
                self._claim(owner, domain, view)
                if prior is not None:
                    self._on_answer.append((domain, where))
            if (quantity, where) not in owner:
                # Kept physics that does not reach this far: a stated domain
                # on other bodies that only a question of the user's may
                # extend, or on a method that does not produce this quantity.
                self._record_gap(quantity, where, why)
                continue
            if not extended:
                continue        # a kept domain's reads were settled with it
            cap, method = domain.cap(), domain.spec()

            for extra in list(cap.requires) + list(method.requires if method else []):
                push(extra, self._scope_of(extra, where), f"{cap.label} needs it")

        if guard >= 500:
            self.notes.append(
                "Resolution stopped early - the catalog has a requirement cycle.")

        # And an edited engine whose method was not adopted again - nothing
        # needs it any more - goes too.
        for use in [e for e in chosen
                    if self._orphaned(e, self.domains, complete=True)]:
            chosen.remove(use)
            self.engine_uses.remove(use)
            self.notes.append(self._went(use))
        # A question the file held is still the file's when it is asked again.
        for hole in self.open:
            if (hole.quantity, hole.where, hole.why) in asked_before:
                hole.stated = True
        self._keep_what_chosen_engines_read(stated, chosen, owner, view)
        self._say_answers_gone(stated, owner)
        self._keep_questions(file_questions, owner)
        # What the file recorded, in the order it recorded it; what is new,
        # after. The walk asks in its own order, and a record kept rather than
        # asked again would otherwise move to the end and change the file.
        place = {key: index for index, key in reversed(
            list(enumerate(recorded_order)))}
        self.open.sort(key=lambda o: place.get((o.quantity, o.where),
                                               len(recorded_order)))
        self._derive_couplings(owner, view)
        # Said last, of the study as it now stands: a goal may have extended a
        # stated domain during the walk, and a second resolve has to say the
        # same as the first.
        self._say_unfed(pinned, {edge for edge in unfed
                                 if (edge[1], edge[2]) not in owner}, view)
        return self.open

    # -- resolution helpers --------------------------------------------------
    def _scope_of(self, quantity, where):
        spec = g4catalog.quantity(quantity)
        return GLOBAL if (spec and spec.scope == "global") else where

    def _goal_regions(self, goal, view):
        spec = g4catalog.quantity(goal.quantity)
        if spec and spec.scope == "global":
            return [GLOBAL]
        if goal.where:
            return list(goal.where)
        filled = [r.name for r in view.filled()]
        return filled or view.names()

    def _candidates(self, quantity, where, view):
        out = []
        region = view.region(where) if where != GLOBAL else None
        for cap, method in g4catalog.providers_of(quantity):
            if region is not None:
                if not g4catalog.applies(cap.applies_when, region, view):
                    continue
                if method.applies_when and not g4catalog.applies(
                        method.applies_when, region, view):
                    continue
            elif method.applies_when and not all(
                    g4catalog.applies(method.applies_when, r, view)
                    for r in view.regions
                    if g4catalog.applies(cap.applies_when, r, view)):
                # A pick for the whole system acts in every body, so it is
                # offered only where each body it would act in takes it - a
                # tube met across its end is not given heat.stack_1d this
                # way either (core finding F-7, R-212).
                continue
            out.append((cap, method))
        return out

    def _recommend(self, candidates):
        """
        Pick what to adopt.

        Something that actually exists beats something that does not, even when
        the user asked for a higher tier - and the contract page then says the
        recommendation is below the rigor requested, rather than silently
        promising a method nobody has written.
        """
        wanted = TIER_ORDER.get(g4catalog.RIGOR_TIER.get(self.rigor, "working"), 1)

        def rank(pair):
            _cap, method = pair
            return (0 if method.ready() else 1,
                    abs(TIER_ORDER.get(method.tier, 1) - wanted),
                    COST_ORDER.get(method.cost, 1))

        return sorted(candidates, key=rank)[0]

    # Decided by the user, never assumed by the resolver (stage 7): a
    # goal on where a body is, and the controller a movement is driven by.
    MOVED_BY_GOAL = ("position", "position_demand")
    CONTROLLER = "control_signal"

    def _decided_not_assumed(self, quantity, asked):
        return (quantity == self.CONTROLLER
                or (asked and quantity in self.MOVED_BY_GOAL))

    def _decision_question(self, quantity, where):
        """The question for a decision `_decided_not_assumed` leaves to the
        user, naming the body it is about."""
        if quantity == self.CONTROLLER:
            moved = sorted({body for d in self.domains
                            for method in [d.spec()] if method is not None
                            and quantity in method.requires
                            for body in (d.where or ["every body"])})
            bodies = ", ".join(moved) or "a body"
            return (f"What controls the movement of {bodies}? It is driven by "
                    f"a controller's signal, and none is assumed: choose the "
                    f"controller.")
        return (f"What moves {where}? The goal asks for its {quantity}, and "
                f"no movement is assumed: choose how it moves.")

    def _is_driver(self, quantity):
        """A source quantity the user did not ask about is a driver: something
        acting on the system from outside. Those get offered, not assumed."""
        spec = g4catalog.quantity(quantity)
        if not spec or spec.kind != "source":
            return False
        return quantity not in {g.quantity for g in self.goals}

    def _driver_default(self, candidates):
        """The simplest candidate that needs nothing itself, or nothing.

        A driver that would drag in three more unknowns is not a sensible
        default, however good a model it is - it is a decision the user should
        make deliberately."""
        simple = [(cap, m) for cap, m in candidates
                  if not cap.requires and not m.requires]
        if not simple:
            return None
        simple.sort(key=lambda pair: (0 if pair[1].ready() else 1,
                                      COST_ORDER.get(pair[1].cost, 1),
                                      TIER_ORDER.get(pair[1].tier, 1)))
        return simple[0]

    def _record_choice(self, quantity, where, why, candidates, chosen,
                       refused=False, blocking=None, question=None):
        """Ask which of `candidates` produces this, with `chosen` as the
        provisional answer. `refused`: every candidate was set aside because
        the compiler refuses it, which the go-back's notes say - not that
        nothing simple produces it. Something asked for it and nothing here
        can give it, so the question blocks, as a gap does, unless the
        quantity is a source that may stand at zero."""
        spec = g4catalog.quantity(quantity)
        unit = f" in {spec.unit}" if spec and spec.unit else ""
        # Named here rather than in the note below, where it was used and never
        # defined. The branch only runs when nothing at all can produce the
        # quantity, which stayed unreachable until enough physics existed for a
        # goal to ask for something the bodies present cannot have - boiling in
        # a solid, say.
        place = "" if where in (None, "", "*") else f" in {where}"
        options = [(cap.id, method.id, f"{cap.label} - {method.label}")
                   for cap, method in candidates]
        picked = f"{chosen[0].id}/{chosen[1].id}" if chosen else ""
        if blocking is None:
            blocking = bool(refused and not (spec and spec.kind == "source"))
        self.open.append(Open(
            question=question or (spec.ask(where) if spec
                                  else f"What produces {quantity}?"),
            quantity=quantity, where=where, blocking=blocking, why=why,
            kind="choice", options=options, provisional=picked,
            answer=None))
        if chosen is None and not refused and question is None:
            self.notes.append(
                f"{quantity}{place} is zero - nothing simple produces it"
                f"{unit and ', and no value was stated'}.")

    def _honour_answer(self, prior, candidates, quantity, where, why, owner):
        """Re-apply what the user already decided about this quantity.

        A stated number is kept as the record it was given in - its wording
        and its reason are the author's, and a file that states one comes
        back as the file. A choice is written out again with the candidates
        the catalogue has now."""
        answer = prior.answer
        record = Open(question=self._state_question(quantity, where),
                      quantity=quantity, where=where, blocking=False, why=why,
                      answer=answer)
        if isinstance(answer, str) and answer:
            if answer == "none":
                record.kind = "choice"
                spec = g4catalog.quantity(quantity)
                record.question = (spec.ask(where) if spec
                                   else f"What produces {quantity}?")
                self.open.append(record)
                return None
            for cap, method in candidates:
                if answer in (cap.id, f"{cap.id}/{method.id}"):
                    record.kind = "choice"
                    spec = g4catalog.quantity(quantity)
                    record.question = (spec.ask(where) if spec
                                       else f"What produces {quantity}?")
                    record.options = [(c.id, m.id, f"{c.label} - {m.label}")
                                      for c, m in candidates]
                    record.provisional = f"{cap.id}/{method.id}"
                    self.open.append(record)
                    return (cap, method)
        owner[(quantity, where)] = f"stated:{quantity}"
        self.open.append(prior)
        return None

    def _adopt(self, cap, method, where, why, view, asked=False):
        """
        The domain that answers for `cap` in `where`, and whether this call
        put it there - made it, or extended it to the body.

        A domain the resolver adopted grows to the bodies that ask. A kept one
        is its author's: an empty `where` already means every body and is
        never narrowed to the ones a question named, and a stated list is
        extended only by a question of the user's own, which is said. A
        driver's default or another domain's need never extends it - that
        copied one body's stated power onto its neighbours - and the caller
        asks instead.

        Where the go-back set a method of this capability aside (see
        stage 6b), each body takes the method recommended for it: the domain
        of that method grows to the body, or the body gets a domain of its
        own. Extending whichever domain of the capability came first would
        put a method back on a body it was refused in, or - walked in another
        order - keep a body off the method that fits it.
        """
        same = [d for d in self.domains if d.capability == cap.id]
        if same:
            for existing in same:
                if (where == GLOBAL or not existing.where
                        or where in existing.where):
                    return existing, False
            aside = getattr(self, "_aside", ())
            # A domain whose method this body is not offered is not widened to
            # it either - a tube met across its end is not given a neighbour's
            # heat.stack_1d this way (core finding F-7, R-212): the body takes
            # the method recommended for it, as after a go-back.
            unoffered = where != GLOBAL and any(
                not self._offers(d, where, view) for d in same)
            if unoffered or any(capability == cap.id for capability, _m, _b in aside):
                fit = [d for d in same if d.method == method.id]
                if not fit:
                    # Said, every time: one capability now answers for these
                    # bodies in two domains, and nothing about the study as
                    # saved would show that one body left the other's.
                    others = sorted({w for d in same for w in d.where})
                    self.notes.append(
                        f"{where} is now computed separately from "
                        f"{', '.join(others)}: {cap.id}.{method.id}, a domain "
                        f"of its own, answers for it beside "
                        + " and ".join(f"{cap.id}.{d.method}" for d in same)
                        + ".")
                    return self._new_domain(cap, method, where, why), True
                if len(fit) == 1:
                    same = fit
            existing = same[0]
            if len(same) > 1:
                # Two domains of one capability, each with its own numbers,
                # and neither is for this body. Extending whichever was listed
                # first would run the body on that one's constants because of
                # the order things were named in; the caller asks instead.
                self.notes.append(
                    f"{cap.label} is set up {len(same)} times here, for "
                    + " and for ".join(", ".join(d.where) for d in same)
                    + f"; neither was extended to {where}. Add it there to "
                    f"say which.")
                return None, False
            if existing.kept() and not asked:
                return None, False
            existing.where.append(where)    # said by `_say_unfed`, every time
            if existing.kept():
                existing.extended.append(where)
            return existing, True
        return self._new_domain(cap, method, where, why), True

    @staticmethod
    def _offers(domain, where, view):
        """Whether `domain`'s method is offered for the body `where`: its own
        applies_when, as `_candidates` asks it."""
        method = domain.spec()
        region = view.region(where)
        if method is None or region is None or not method.applies_when:
            return True
        return g4catalog.applies(method.applies_when, region, view)

    def _new_domain(self, cap, method, where, why):
        """A domain of the resolver's own for `method`, in `where`."""
        params = {p.name: p.default for p in method.params}
        domain = Domain(capability=cap.id, method=method.id,
                        where=[] if where == GLOBAL else [where],
                        params=params, why=why)
        self.domains.append(domain)
        if method.engine:
            self._adopt_engine(method, cap, why, domain.id)
        return domain

    def _adopt_engine(self, method, cap, why, domain_id=""):
        outputs = list(method.provides or cap.provides)
        for use in self.engine_uses:
            if use.engine != method.engine:
                continue
            # The same engine at the same usage; or this method's own engine,
            # which the user set to another usage on the review page - that
            # edit is kept rather than a second copy beside it. A use the file
            # or another method named, at another usage, is left alone: a
            # depletion asked after the clock is not the transport asked
            # before it.
            edited = bool(use.pinned and domain_id and use.adopted_by == domain_id)
            if use.usage == method.usage or edited:
                for q in outputs:
                    if q not in use.produces:
                        use.produces.append(q)
                return use
        use = EngineUse(engine=method.engine, usage=method.usage,
                        produces=outputs,
                        params=copy.deepcopy(getattr(self, "_engine_settings", {}).get(
                            (method.engine, method.usage), {})),
                        why=f"{cap.label} - {why}", adopted_by=domain_id)
        self.engine_uses.append(use)
        return use

    @staticmethod
    def _stated_method(domain):
        """The method a file stated for `domain`, or the one it has."""
        cap = domain.cap()
        if cap is None:
            return None
        return cap.method(domain.stated[0] if domain.stated else domain.method)

    @staticmethod
    def _places(domain, view):
        """
        The bodies a domain acts in, read as the compiler reads them
        (`g4domain.Domain.regions`): an empty `where` is every body. The
        resolver used to read it as one place, `*`, so a question about a body
        missed the domain that already answered for it, and the domain was
        then narrowed to the bodies that had been asked about.
        """
        if domain.where:
            return list(domain.where)
        if view is None:
            return [GLOBAL]
        return ([r.name for r in view.filled()] or list(view.names())
                or [GLOBAL])

    def _reads(self, domain, view):
        """Every (quantity, place) a domain reads, as the catalogue says."""
        cap, method = domain.cap(), domain.spec()
        if cap is None:
            return []
        out = []
        for quantity in list(cap.requires) + list(method.requires if method else []):
            for where in self._places(domain, view):
                key = (quantity, self._scope_of(quantity, where))
                if key not in out:
                    out.append(key)
        return out

    def _left_unfed(self, kept, owner, asked_before, view):
        """
        What a file's domains read and the file left unfed: every
        (domain, quantity, place) that nothing the study keeps supplies and no
        recorded question covers. It stays unfed. Filling it from the
        catalogue's defaults is what turned 26 of the 27 shipped studies into
        other physics on their first re-resolve: a depletion chain with no
        nuclides behind a decay-heat curve that reads no activity, a second
        heat model under a membrane.

        Held for the domain that reads it, not for the quantity: a goal, a
        phenomenon the user adds, or an adopted domain asking for the same
        quantity in the same body is another asker and is worked out as
        usual, and then feeds this one too. Held while the domain is on the
        method the file stated, in the bodies the file stated: change its
        method and what it reads is worked out again. Computed from the study
        each time, never stored.
        """
        out = set()
        for domain in kept:
            if not self._on_stated_method(domain):
                continue
            # The file's statement is about the bodies it named. A domain a
            # goal extended to another body reads there like any new domain,
            # and what it left unfed where the file put it stays so.
            was = Domain(capability=domain.capability, where=domain.stated[1])
            there = set(self._places(was, view)) | {GLOBAL}
            why = self._needs_it(domain)
            for quantity, where in self._reads(domain, view):
                if (where in there and quantity not in FROM_MIXTURE
                        and quantity not in FROM_BODY
                        and (quantity, where) not in owner
                        and (quantity, where, None) not in asked_before
                        and (quantity, where, why) not in asked_before):
                    out.add((domain, quantity, where))
        return out

    @staticmethod
    def _on_stated_method(domain):
        return domain.stated is not None and domain.stated[0] == domain.method

    @staticmethod
    def _needs_it(domain):
        cap = domain.cap()
        return f"{cap.label if cap else domain.capability} needs it"

    def left_unfed(self, view):
        """`_left_unfed` for whoever shows a study: [(domain, quantity, [places])]
        in the study's own order, without resolving anything."""
        g4catalog._ensure_registered()
        kept = [d for d in self.domains if d.kept()]
        owner = {}
        self._claim_loads(owner, view)
        for domain in self.domains:
            self._claim(owner, domain, view)
        for use in self.engine_uses:
            self._claim_engine(owner, use, view)
        held = self._left_unfed(kept, owner, self._asked(), view)
        return self._by_domain(kept, held, view)

    def _asked(self):
        """The questions on record, by who asked: (quantity, place, why). A
        question a goal raised about a quantity is not one a domain's read of
        it raised, and only the second says the read was never left unfed. An
        answer feeds whoever reads it, so it is on record for everyone: None.

        Only a question the *file* held counts. One this session raised - for
        a method the user tried and changed back from - used to count too, and
        then sustained itself: the read was no longer held, so it was asked
        again, so it was on record. What is held is decided by the study as it
        stands, never by the path taken to it."""
        # A read the file had a question on is never a hold, whatever became
        # of the question since - answered by the catalogue, say - so what the
        # file asked is remembered for as long as the study is.
        self._file_asked = getattr(self, "_file_asked", set()) | {
            (o.quantity, o.where, o.why) for o in self.open
            if o.stated and not o.answered()}
        return self._file_asked | {(o.quantity, o.where, None)
                                   for o in self.open if o.answered()}

    def unfed_lines(self, view):
        """`left_unfed`, in words: what the review page and a compile say."""
        return self._unfed_lines(self.left_unfed(view))

    @staticmethod
    def _unfed_lines(rows):
        out = []
        for domain, quantity, places in rows:
            where = ("" if places == [GLOBAL] else " in " + ", ".join(places))
            out.append(
                f"{domain.label()} is listed as reading {quantity}{where}, and "
                f"nothing in the file produces it: left as it was saved. Add "
                f"what produces it, or ask for it as a goal, to have it "
                f"worked out.")
        return out

    def _by_domain(self, kept, held, view):
        rows = []
        for domain in kept:
            for quantity in dict.fromkeys(q for q, _w in self._reads(domain, view)):
                places = [w for q, w in self._reads(domain, view)
                          if q == quantity and (domain, q, w) in held]
                if places:
                    rows.append((domain, quantity, places))
        return rows

    def _say_unfed(self, kept, held, view):
        """One line for each thing left as the file had it, and one for each
        stated domain the user changed - derived on every resolve from the
        study as it stands, so resolving twice says what resolving once did."""
        self.notes.extend(self._unfed_lines(self._by_domain(kept, held, view)))
        for domain in kept:
            if domain.stated is None or domain.as_stated():
                continue
            method, where = domain.stated
            if method != domain.method:
                old = domain.cap().method(method) if domain.cap() else None
                self.notes.append(
                    f"{domain.label()} was stated as "
                    f"{old.label if old else method} and the method has been "
                    f"changed, so what it reads is worked out again and "
                    f"nothing is left unfed for it.")
            if tuple(where) != tuple(domain.where):
                self.notes.append(
                    f"{domain.label()} was stated for "
                    f"{', '.join(where) or 'every body'} and is now for "
                    f"{', '.join(domain.where) or 'every body'}; what it reads "
                    f"in a body the file did not name is worked out.")

    def _claim_loads(self, owner, view):
        for applied in self.loads:
            quantity = applied.quantity()
            if not quantity:
                continue
            spec = g4catalog.quantity(quantity)
            if spec is not None and spec.scope == "global":
                places = [GLOBAL]
            else:
                places = applied.where or [r.name for r in view.filled()]
            if not places:
                places = [GLOBAL]
            for where in places:
                owner[(quantity, self._scope_of(quantity, where))] = applied.id

    def _claim(self, owner, domain, view=None):
        cap = domain.cap()
        method = domain.spec()
        if cap is None:
            return
        # A method must not claim outputs supplied only by a different method
        # of the same capability (e.g. Cantera temperature vs ordinary kinetics).
        provided = list(method.provides if method and method.provides else cap.provides)
        # A whole-model domain answers for every body and for the model: a
        # later ask at either must find it, or a second writer is adopted.
        places = self._places(domain, view) + ([] if domain.where else [GLOBAL])
        for quantity in provided:
            for where in places:
                owner.setdefault((quantity, self._scope_of(quantity, where)),
                                 domain.id)

    @staticmethod
    def _orphaned(use, domains, complete):
        """
        Whether the method that brought `use` in no longer runs its engine.

        Its domain is among `domains` with a method that runs another engine
        or none; or, when `domains` is every domain the study now has, it is
        not among them. A use no method brought in is the file's or the
        user's own, and is never orphaned.
        """
        if not use.adopted_by:
            return False
        owner = next((d for d in domains if d.id == use.adopted_by), None)
        if owner is None:
            return complete
        method = owner.spec()
        return method is None or method.engine != use.engine

    @staticmethod
    def _went(use):
        return (f"{use.label()} was set on the review page for a method this "
                f"study no longer uses, and went with it.")

    def _keep_what_chosen_engines_read(self, stated, chosen, owner, view):
        """
        Keep a number the user stated for an engine they chose.

        The resolver walks what goals and domains need, and an engine's needs
        are its bridge's to say, so a stated input to a chosen engine - a
        pellet's 250 W, a control signal - was dropped on every re-resolve and
        the study stopped compiling. Such an answer is kept as it was given,
        where the engine reads it and nothing else claims it. No question is
        asked for an engine's needs that nobody answered: a transport run
        takes its temperature from the body when nothing supplies one, and the
        resolver adopting a heat model to supply it would change the study.
        """
        if not stated or not chosen:
            return
        read = set()
        for use in chosen:
            for quantity in _engine_reads(use):
                if self._scope_of(quantity, "") == GLOBAL:
                    read.add((quantity, GLOBAL))
                else:
                    read.update((quantity, where)
                                for where in use.regions(view.names()))
        present = {(o.quantity, o.where) for o in self.open}
        for hole in stated:
            key = (hole.quantity, hole.where)
            if key in read and key not in present and key not in owner:
                self.open.append(hole)
                owner[key] = f"stated:{hole.quantity}"

    def _keep_questions(self, file_questions, owner):
        """
        A question a file records is stated content, kept as answers are.

        The resolver adopts a default for a driver and records the choice as
        a question: "what is heating it? - provisionally, a heat load". Once
        the study is saved the adopted domain is a statement and owns the
        quantity, so the walk never asks again, and the question - the only
        record that a default was assumed, and the place to choose otherwise -
        went without a word from every study made in the app. It is kept as
        the record it was while nothing has taken its place: the quantity is
        unowned, or owned by the very choice the question records. Where
        something else now produces the quantity the user changed what it
        depended on, and its going is named, in the resolve in which it goes.
        """
        present = {(o.quantity, o.where) for o in self.open}
        for hole in file_questions:
            key = (hole.quantity, hole.where)
            if key in present or hole.kind == "field":
                continue            # a field question is asked again, or named
                                    # as gone, by `_ask_fields`
            by = owner.get(key, "")
            chosen = hole.provisional.split("/")[0] if hole.provisional else ""
            if not by or by == f"domain:{chosen}":
                # Still that choice - on whatever method the user has since
                # put it: the page marks `provisional` as the one in force.
                now = next((d for d in self.domains if d.id == by), None)
                if now is not None:
                    hole.provisional = f"{now.capability}/{now.method}"
                self.open.append(hole)
                present.add(key)
                continue
            place = "" if hole.where in (None, "", GLOBAL) else f" in {hole.where}"
            thing = next((d.label() for d in self.domains if d.id == by), "") \
                or next((e.label() for e in self.engine_uses if e.id == by), "") \
                or by
            self.notes.append(
                f"{hole.quantity}{place} was a question the file held: "
                f"{thing} now produces it, and the question went with it.")

    def _say_answers_gone(self, stated, owner):
        """
        Keep every answer nothing has taken the place of, and name the rest.

        The walk keeps an answer where something asks its question. One that
        nothing asks about is still the author's statement - the compiler
        feeds it to the model as it did when the file was saved - so it stays
        as it was given. One whose quantity something else now produces goes:
        a pellet's stated 250 W went without a word the moment a heat load was
        added to it, and the study ran on the load's default instead. It still
        goes - the user changed what it depended on - and now it is said, in
        the resolve in which it went.
        """
        still = {(o.quantity, o.where) for o in self.open if o.answered()}
        for hole in stated:
            key = (hole.quantity, hole.where)
            if key in still:
                continue
            if key not in owner:
                self.open.append(hole)
                if not isinstance(hole.answer, str):
                    owner[key] = f"stated:{hole.quantity}"
                continue
            place = "" if hole.where in (None, "", GLOBAL) else f" in {hole.where}"
            by = owner.get(key, "")
            thing = next((d.label() for d in self.domains if d.id == by), "") \
                or next((e.label() for e in self.engine_uses if e.id == by), "") \
                or by
            self.notes.append(
                f"{hole.quantity}{place} was stated as {hole.answer!r}: "
                f"{thing} now produces it, and the stated value went with it.")

    def _claim_engine(self, owner, use, view):
        places = use.regions(view.names())
        for quantity in use.produces:
            for where in ([GLOBAL] if self._scope_of(quantity, "") == GLOBAL
                          else places):
                owner.setdefault((quantity, where), use.id)
        # An engine whose bridge solves on a mesh of the app's geometry
        # answers each body's mesh_deficit beside what it produces (stage 6b).
        # Claimed only where a goal asks for it, so that nothing else
        # resolves any differently for it, and never written into what the
        # use produces: no study file changes. Two meshing engines on one body
        # is the compiler's to refuse, naming both.
        engine = g4catalog.engine(use.engine)
        if engine is not None and engine.meshes and self._asks("mesh_deficit"):
            for where in places:
                owner.setdefault(("mesh_deficit", where), use.id)

    def _asks(self, quantity):
        """Whether a goal asks for `quantity`, itself or through its
        criterion."""
        for goal in self.goals:
            crit = goal_limit(goal).judged
            if quantity in (goal.quantity, crit.quantity if crit else None):
                return True
        return False

    def _record_gap(self, quantity, where, why):
        spec = g4catalog.quantity(quantity)
        soft = bool(spec and spec.kind == "source")
        self.open.append(Open(
            question=self._state_question(quantity, where),
            quantity=quantity, where=where, blocking=not soft, why=why))

    def _state_question(self, quantity, where):
        """
        Asked the way somebody would say it, with the model's own name for the
        thing in brackets - so the question is readable and the answer is still
        traceable to a quantity.
        """
        spec = g4catalog.quantity(quantity)
        if spec is None:
            return f"What produces {quantity}?"
        unit = f" in {spec.unit}" if spec.unit else ""
        tail = (" Nothing here works it out, so state a value"
                if spec.kind != "source" else
                " Nothing here produces it - state a value, or leave it at zero")
        return f"{spec.ask(where)}{tail}{unit}."

    def _derive_couplings(self, owner, view):
        seen = set()
        for domain in self.domains:
            cap, method = domain.cap(), domain.spec()
            if cap is None:
                continue
            for quantity, scope in self._reads(domain, view):
                # What the mixture supplies it supplies in every body, asked
                # there or not: a whole-model domain adopted for a question
                # about the model was asked at `*`, and its account has to
                # read the same once the domain is a statement and asks body
                # by body.
                # Whoever owns it first: a domain can produce what a mixture
                # otherwise supplies (`material_state` and conductivity).
                source = owner.get((quantity, scope))
                if quantity in FROM_MIXTURE and (not source or source == "system"):
                    source = "system"
                if not source or source == domain.id:
                    continue
                key = (quantity, source, domain.id, scope)
                if key in seen:
                    continue
                seen.add(key)
                self.couplings.append(Coupling(
                    quantity=quantity, source=source, target=domain.id,
                    where=scope, cadence=self._cadence(source)))

    def _cadence(self, source):
        if source == "system":
            return "material"
        if source.startswith(("stated:", "load:")):
            return "constant"
        if source.startswith("engine:"):
            usage = source.split(":")[-1]
            return {"precompute": "constant", "per_step": "macro",
                    "on_trigger": "macro", "post": "constant"}.get(usage, "macro")
        return "substep"

    # ==================================================================
    # What the contract page reads
    # ==================================================================
    def will_run(self):
        """Everything that would run, with the reason it is there."""
        rows = []
        for domain in self.domains:
            method = domain.spec()
            where = ", ".join(domain.where) if domain.where else "whole model"
            rows.append({
                "what": domain.label(),
                "where": where,
                "why": domain.why,
                "cost": method.cost if method else "?",
                "ready": bool(method and method.ready()),
                **({"status": "backend implemented; configure engine"}
                   if method and method.engine and method.ready() else {}),
            })
        for use in self.engine_uses:
            rows.append({
                "what": use.label(),
                "where": ", ".join(use.produces),
                "why": use.why,
                "cost": (use.spec().cost if use.spec() else "?"),
                "ready": False,
                "status": "external solver: check configuration" if use.params else "configure external solver",
            })
        return rows

    def conditions(self):
        """The external effects in force, for the contract page."""
        return [applied.describe() for applied in self.loads]

    def wont_tell(self):
        """Assembled from the limits of every chosen method, verbatim."""
        out = []
        for domain in self.domains:
            method = domain.spec()
            if method and method.limits:
                out.append((domain.label(), method.limits))
        spec = self.type_spec()
        if spec and spec.note:
            out.append((spec.label, spec.note))
        return out

    def missing(self):
        """What stands between this study and a number worth quoting."""
        out = []
        for hole in self.open:
            if hole.answered():
                continue
            out.append({
                "text": hole.question,
                "detail": f"needed because: {hole.why}" if hole.why else "",
                "blocking": hole.blocking,
            })

        wanted = g4catalog.RIGOR_TIER.get(self.rigor, "working")
        for domain in self.domains:
            method = domain.spec()
            if method is None:
                continue
            if not method.ready():
                out.append({
                    "text": f"{domain.label()} has no backend yet",
                    "detail": "The catalog describes it; nothing computes it.",
                    "blocking": True})
            elif TIER_ORDER.get(method.tier, 1) < TIER_ORDER.get(wanted, 1):
                out.append({
                    "text": f"{domain.label()} is below the rigor you asked for",
                    "detail": f"You asked for {self.rigor}; this is a "
                              f"{method.tier} method. It was chosen because "
                              f"the higher-fidelity option is not built.",
                    "blocking": False})

        for use in self.engine_uses:
            eng = use.spec()
            out.append({
                "text": f"{eng.label if eng else use.engine} is not wired in yet",
                "detail": "Needs: " + ", ".join(eng.needs) if eng else "",
                "blocking": True})

        spec = self.type_spec()
        if spec and not spec.implemented:
            out.append({
                "text": f"The '{spec.label}' study type is not built yet",
                "detail": f"It would produce: {spec.produces}",
                "blocking": True})

        if self.needs_vary() and not self.vary:
            out.append({
                "text": "This study type needs something to vary",
                "detail": "A sweep needs a range; a fit needs a free parameter.",
                "blocking": True})

        return out

    def run_count(self):
        """How many model runs this study implies. One is the exception."""
        spec = self.type_spec()
        if spec is None:
            return 1
        if spec.runs == "many":
            if spec.id == "uncertainty":
                return max(int(self.samples), 1)
            if spec.id == "bound":
                # The corners of the inputs' ranges, 2^d, as _bound runs them;
                # `samples` is not read there (stage B5's later item G-9).
                return 2 ** len(self.vary) if self.vary else 1
            if spec.id == "sobol":
                # The A, B and one AB design per input (stage 10, P-4).
                return max(int(self.samples), 1) * (len(self.vary) + 2)
            total = 1
            for entry in self.vary:
                total *= entry.run_count()
            return total if self.vary else 1
        if spec.runs == "iterative":
            return max(int(self.samples) // 10, 5)
        return 1

    def cost_note(self):
        """A sentence about what this will cost, in the units that matter."""
        runs = self.run_count()
        worst = "free"
        for domain in self.domains:
            method = domain.spec()
            if method and COST_ORDER.get(method.cost, 0) > COST_ORDER[worst]:
                worst = method.cost
        for use in self.engine_uses:
            worst = "minutes" if COST_ORDER[worst] < 2 else worst
        if runs == 1:
            return f"One run. Slowest piece: {worst}."
        return (f"{runs} runs, each with a {worst} piece in it. "
                f"That multiplies - check it before starting.")

    def diagnostics(self):
        blocking = [m for m in self.missing() if m["blocking"]]
        return {
            "runs": self.run_count(),
            "domains": len(self.domains),
            "engines": len(self.engine_uses),
            "couplings": len(self.couplings),
            "blocking": len(blocking),
            "ready": not blocking,
        }

    # ==================================================================
    # Persistence
    # ==================================================================
    def to_dict(self):
        data = dict(self.unknown)
        data.update({
            "format": FORMAT,
            "version": MODULE_VERSION,
            "title": self.title,
            "study": {"type": self.study_type, "rigor": self.rigor,
                      "samples": self.samples},
            "goals": [g.to_dict() for g in self.goals],
            "have": [h.to_dict() for h in self.have],
            "loads": [l.to_dict() for l in self.loads],
            "domains": [d.to_dict() for d in self.domains],
            "engines": [e.to_dict() for e in self.engine_uses],
            "couplings": [c.to_dict() for c in self.couplings],
            "vary": [v.to_dict() for v in self.vary],
            "open": [o.to_dict() for o in self.open],
            "schedule": dict(self.schedule),
            "outputs": list(self.outputs),
        })
        if self.model:
            data["model"] = self.model
        return data

    @classmethod
    def from_dict(cls, data):
        study = cls(title=data.get("title", "Untitled study"))
        block = data.get("study", {})
        study.study_type = block.get("type", "transient")
        study.rigor = block.get("rigor", "design")
        study.samples = block.get("samples", 100)
        study.goals = [Goal.from_dict(d) for d in data.get("goals", [])]
        study.have = [Have.from_dict(d) for d in data.get("have", [])]
        study.loads = [Applied.from_dict(d) for d in data.get("loads", [])]
        study.domains = [Domain.from_dict(d) for d in data.get("domains", [])]
        study.engine_uses = [EngineUse.from_dict(d) for d in data.get("engines", [])]
        study.couplings = [Coupling.from_dict(d) for d in data.get("couplings", [])]
        study.vary = [Vary.from_dict(d) for d in data.get("vary", [])]
        study.open = [Open.from_dict(d) for d in data.get("open", [])]
        study.schedule.update(data.get("schedule", {}))
        study.outputs = list(data.get("outputs", []))
        study.model = data.get("model") or None
        # Anything this version does not recognise is carried through untouched,
        # so a file written by a newer catalog degrades instead of breaking.
        known = {"format", "version", "title", "study", "goals", "have", "loads",
                 "domains", "engines", "couplings", "vary", "open", "schedule",
                 "outputs", "model"}
        study.unknown = {k: v for k, v in data.items() if k not in known}
        return study

    def save(self, path, spec=None, measured=True):
        """Write the study, and the system it is about if one is given -
        with each region's material name and measured values unless
        `measured` is False (the shipped files' makers, until M0b)."""
        if spec is not None:
            self.model = spec.to_dict(measured=measured)
        data = self.to_dict()
        if data.get("model"):
            # A CAD part is referenced where it is, by a path relative to this
            # file where the part is beside it or below (`g4cad.written`).
            import g4cad
            data["model"] = g4cad.written(
                data["model"], os.path.dirname(os.path.abspath(path)))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        self.path = path
        self._now_stated()
        return path

    def _now_stated(self):
        """
        Saving is the moment of statement: what was written is now what a
        file states, for this session as for whoever opens the file.

        Without it the session and its own file were two studies. A goal
        added, saved and removed left the domain on the extra body in the
        file and not in the session; a method changed, saved and changed back
        left an adopted load in the file only. Marks exactly what `from_dict`
        would mark on reading the file back.
        """
        for domain in self.domains:
            domain.extended = []
            domain.stated = (domain.method, tuple(domain.where))
        for use in self.engine_uses:
            use.stated = True
        for hole in self.open:
            hole.stated = True
        self._file_asked = set()

    def spec(self):
        """The system this study carries, or None if it carries none.

        A file written before studies carried their model still opens; it just
        has nothing to hand back, and whatever geometry is already loaded is
        used instead.
        """
        if not self.model:
            return None
        import g4molecule
        import g4regions
        try:
            return g4regions.SystemSpec.from_dict(self.model)
        except g4molecule.FormulaError as error:
            # what to change, and in which file (stage 7b)
            where = os.path.basename(self.path) if getattr(self, "path", None) else "the study"
            raise g4molecule.FormulaError(f"{where}: {error}") from None

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("format") != FORMAT:
            raise ValueError(f"{os.path.basename(path)} is not a study file")
        study = cls.from_dict(data)
        study.path = path
        if study.model:
            # A part's path written relative means beside this file, and is
            # held in memory as the file it means.
            import g4cad
            g4cad.resolved(study.model, os.path.dirname(os.path.abspath(path)))
            import g4materials
            study.said = g4materials.said_on_load(study.model)
        return study
