"""
g4studytypes.py - one study, many runs.

The catalog has always described fourteen kinds of question and the run plan has
always executed one of them. "How hot does it get" and "what thickness keeps it
under 900 K" use the same model - the second is a root find over the first - and
"how sure are you" is a distribution over many of the first. None of that is new
physics, and all of it was invisible to a layer that only knew how to run
forwards once.

So a study is executed as a *tree of runs*. Every executor here does the same
three things in a different order: decide what to vary, run the model with those
values, and say what the collection of answers means.

    trial = the study with some values replaced
    run   = one compiled trial, integrated
    study = whatever this file makes of a set of runs

The fifteenth arrived later and asks a different kind of question. `converge`
is not about the physics at all: it runs the same study at several resolutions
and reads the differences, so that the answer can say how much of itself is the
model and how much is the mesh. Its arithmetic lives in `g4qualify`.

The sixteenth, `sobol`, is "what matters" asked of the whole range at once:
it shares the answer's variance out among the inputs, alone and through each
other, from runs it designs itself, and leaves the estimate to
scipy.stats.sobol_indices.

What is deliberately simple
---------------------------
The algorithms are the plain ones: a Cartesian grid for a map, one-at-a-time
perturbation for sensitivity, coordinate descent for a fit or an optimisation,
a secant for a design point. None of them is clever, all of them are legible,
and each says in its own summary what it will not do - a coordinate descent
finds a local optimum and will not tell you it is local, so this says so
instead. Better search belongs behind the same interface later; a study file
that asked for `optimise` does not change when it arrives.

Cost is the thing to watch. A map over three ranges of five is 125 runs, and a
run with a per-step engine in it is not cheap. `Study.run_count()` says how many
before anything starts, and every executor reports progress through `log` so a
long one can be watched and stopped.
"""

import copy
import json
import math
import os
import random
import statistics

import g4catalog
import g4compile
import g4meshfield
import g4reduce
import g4study

MODULE_VERSION = 5


# ===========================================================================
# What a study produces
# ===========================================================================

class RunPlanError(ValueError):
    """A run's plan compiled here is not the plan it ran (said by name)."""


class Run:
    """
    One trial: what was changed, what it ran on, and what came out.

    `plan` is the trial's own compiled plan - the study as this run ran it,
    its assignments applied - so a run saved is recorded as the run it was,
    never as the study it was varied from (stage 7b, M1d's review 1, AA1). A
    trial run in another process sends back no plan; its study is kept
    instead and compiled here the first time the plan is asked for, and that
    plan's digest is held to the digest the worker sent of the study it ran
    (`ran_digest`) - a plan that is not the one run is refused, never kept
    (Gate's ruling on M1d's review 1).
    """

    def __init__(self, label, assignments, result=None, error="", plan=None,
                 study=None, spec=None, runtime=None, ran_digest=None):
        self.label = label
        self.assignments = dict(assignments)
        self.result = result
        self.error = error or ("run was cancelled before completion"
                               if getattr(result, "cancelled", False) else "")
        self._plan = plan
        self._source = None if plan is not None or study is None else (study, spec, runtime)
        self.ran_digest = ran_digest
        if result is not None:
            # So whoever holds only the result finds the run that made it -
            # its label, its assignments and its plan (`run_of`).
            result._ran_by = self

    @property
    def plan(self):
        if self._plan is None and self._source is not None:
            study, spec, runtime = self._source
            plan = g4compile.compile_study(study, spec, runtime)
            if self.ran_digest is not None:
                import g4runfile
                here = g4runfile.study_digest(plan.study, plan.spec)
                if here != self.ran_digest:
                    raise RunPlanError(
                        f"run {self.label}'s study, compiled here from the study it was "
                        f"varied from with its assignments applied, has digest "
                        f"{here[:12]}..., and the study it ran in its worker had "
                        f"{self.ran_digest[:12]}...: this is not the plan it ran, and "
                        f"it is not taken for it")
            self._plan = plan
            self._source = None
        return self._plan

    def ok(self):
        return self.result is not None and not self.error


def run_of(result):
    """The `Run` that made `result`, or None for a result no trial made."""
    return getattr(result, "_ran_by", None)


class StudyResult:
    """Every run a study made, and what the set of them says."""

    def __init__(self, study_type, runs=None, summary=None, answer=None):
        self.study_type = study_type
        self.runs = list(runs or [])
        self.summary = list(summary or [])
        self.answer = answer            # the headline, when there is one
        # One `g4qualify.Estimate` per goal, where the study type produced
        # them. A converge study's real result is these rather than any single
        # number: the value, what the discretisation is still worth, and what
        # no amount of refining would touch.
        self.estimates = []

    def best(self):
        """The run a reader would look at first."""
        for run in self.runs:
            if run.ok():
                return run
        return None

    def failures(self):
        return [r for r in self.runs if not r.ok()]

    def describe(self):
        lines = list(self.summary)
        bad = self.failures()
        if bad:
            lines.append(f"{len(bad)} of {len(self.runs)} runs failed; "
                         f"first: {bad[0].error}")
        return lines


# ===========================================================================
# Changing a study, and reading an answer out of a run
# ===========================================================================

class AssignmentError(ValueError):
    """A dotted path that cannot be set, and why, in words for the run's error."""


def _engine_use(study, engine):
    """The one use of `engine` that `engines.<engine>` means."""
    uses = [use for use in study.engine_uses if use.engine == engine]
    if not uses:
        named = sorted({use.engine for use in study.engine_uses})
        raise AssignmentError(
            f"engines.{engine}: this study uses no engine called {engine!r}"
            + (f"; it uses {', '.join(named)}" if named else "; it uses none"))
    if len(uses) > 1:
        raise AssignmentError(
            f"engines.{engine}: this study uses {engine} {len(uses)} times "
            f"({', '.join(use.id for use in uses)}), and the path does not say "
            f"which; one setting cannot be varied on two engines at once")
    return uses[0]


def apply_assignment(study, target, value):
    """
    Set one dotted path on a study. Returns True if anything was set.

    The paths are the ones the Vary dialog offers, and nothing else is
    accepted: a typo should fail loudly here rather than run a hundred
    identical trials and report a suspiciously flat sensitivity.

    `engines.<engine>.params.<name>` sets one of an engine's settings - a
    mesh size, a particle count - and only one the study or the engine's
    connection already has; anything else is refused with an
    `AssignmentError` that says why, because a setting nothing reads is the
    flat sweep this rule exists to prevent.
    """
    parts = str(target).split(".")
    if parts[0] == "engines" and len(parts) == 4 and parts[2] == "params":
        use = _engine_use(study, parts[1])
        known, _value = use.setting(parts[3])
        unread = None if known else use.connection_unread()
        if unread:
            raise AssignmentError(
                f"{target}: {parts[1]}'s {unread}, so whether it sets {parts[3]!r} "
                f"is not known here; open the study from the folder its path is "
                f"written from, or give the path whole")
        if not known:
            raise AssignmentError(
                f"{target}: neither this study nor {parts[1]}'s connection sets "
                f"{parts[3]!r}, so nothing would read it and every trial would "
                f"be the same run")
        use.params[parts[3]] = value
        return True
    if parts[0] == "schedule" and len(parts) == 2:
        study.schedule[parts[1]] = value
        return True
    if parts[0] == "study" and len(parts) == 2:
        setattr(study, parts[1], value)
        return True
    if parts[0] == "domains" and len(parts) == 4 and parts[2] == "params":
        for domain in study.domains:
            if domain.capability == parts[1]:
                domain.params[parts[3]] = value
                return True
        return False
    if parts[0] == "loads" and len(parts) == 2:
        for applied in study.loads:
            if applied.load == parts[1]:
                applied.value = value
                return True
        return False
    if parts[0] == "open" and len(parts) == 3:
        # Only a question of a kind a value answers takes one (N2's rule,
        # `Open.ANSWERED_BY_A_VALUE`): a field question is answered by a
        # method that publishes the field, and a number written onto it
        # would be a level every trial reads and nothing computes from
        # (stage 7, milestone 3's review, K2).
        field = None
        for hole in study.open:
            if hole.quantity == parts[1] and hole.where == parts[2]:
                if hole.kind in g4study.Open.ANSWERED_BY_A_VALUE:
                    hole.answer = value
                    return True
                field = field or hole
        if field is not None:
            raise AssignmentError(
                f"{target}: the only question on {parts[1]} in {parts[2]} is "
                f"of kind {field.kind!r} ({field.question!r}), which no value "
                f"answers - a method that publishes the field does")
        return False
    return False


def read_assignment(study, target):
    """What a study currently has at one dotted path, or None.

    The inverse of `apply_assignment`, and it exists for the same reason that
    one refuses unknown paths: a refinement ladder has to know which of its
    levels is the study's own, and guessing at that produces a correction
    measured from the wrong place.
    """
    parts = str(target).split(".")
    if parts[0] == "engines" and len(parts) == 4 and parts[2] == "params":
        try:
            return _engine_use(study, parts[1]).setting(parts[3])[1]
        except AssignmentError:
            return None
    if parts[0] == "schedule" and len(parts) == 2:
        return study.schedule.get(parts[1])
    if parts[0] == "study" and len(parts) == 2:
        return getattr(study, parts[1], None)
    if parts[0] == "domains" and len(parts) == 4 and parts[2] == "params":
        for domain in study.domains:
            if domain.capability == parts[1]:
                return domain.params.get(parts[3])
        return None
    if parts[0] == "loads" and len(parts) == 2:
        for applied in study.loads:
            if applied.load == parts[1]:
                return applied.value
        return None
    if parts[0] == "open" and len(parts) == 3:
        for hole in study.open:
            if (hole.quantity == parts[1] and hole.where == parts[2]
                    and hole.kind in g4study.Open.ANSWERED_BY_A_VALUE):
                return hole.answer
        return None
    return None


def _copy(study):
    return g4study.Study.from_dict(copy.deepcopy(study.to_dict()))


# A body's state, recorded `model:<body>:<short>`, under the quantity it is:
# the one table the study types and the results page read it by (stage 6b).
STATE_NAMES = {"temperature": "T", "dpa": "dpa", "neutron_power": "n"}


def goal_signal(result, goal, region):
    """The recorded signal that holds `goal`'s answer in `region`: its
    number of a field by the rule it names, a bare share completed by its
    criterion (`g4reduce.of_goal`, stage 7), or its own number - the one way
    a goal is read, by the study types and the results page alike.

    A saved run that recorded no level for a bare share, and whose record
    does not hold the signal `of_goal` names for it, answers with the one
    share signal of that quantity, operator and body it does hold
    (`g4reduce.recorded_share`; M1c's review 1, W1) - the number is the
    record's, the level it was wired at is not known and `goal_account` says
    so."""
    name = series_for(result, goal.quantity, region, g4reduce.of_goal(goal, result))
    if name is None and hasattr(result, "recorded_limits"):
        name = g4reduce.recorded_share(result.data, goal, region)
    return name


def goal_unit(goal):
    """The unit a goal's answer is in: its quantity's, except a share over a
    limit (a fraction of the body) and a volume over one (the mesh's
    measure) - stage 7."""
    try:
        how = g4reduce.parse(g4reduce.of_goal(goal)) if goal.reduce else None
    except g4reduce.ReductionError:
        how = None
    if how is not None and how.operator in g4reduce.UNIT_OF:
        return g4reduce.UNIT_OF[how.operator]
    spec = g4catalog.quantity(goal.quantity)
    return spec.unit if spec else ""


def is_share(goal):
    """Whether the goal's number is how much of a body is over a limit - whose
    criterion, if it names one, is that limit rather than a verdict."""
    try:
        return bool(goal.reduce) and (g4reduce.parse(goal.reduce).operator
                                      in g4reduce.OVER)
    except g4reduce.ReductionError:
        return False


def goal_criterion(goal, result=None):
    """The limit a goal's number is judged against, or None: a share's limit
    is the level the share is over, and a fraction of the body is never
    compared with a temperature (stage 7). Which limit is
    `g4study.goal_limit`'s: yours, else the body's material's (stage 7b, M0b),
    else the catalogue's - for a saved run (`result`), the one it recorded."""
    if goal is None or is_share(goal):
        return None
    return g4study.goal_limit(goal, result).judged


def answered(result, name):
    """
    (times, values) of the recorded signal `name` from its first answer on.

    Samples recorded before the block that makes it had answered at all - an
    engine before its first call, a reduction of that engine's field - are
    not part of any goal's reading: they hold the placeholder a port keeps
    for whoever is wired to it, not an answer (`Result.waiting` counts them).
    An engine asked only after the clock answers in the last sample alone,
    and a goal's smallest value over time read the 0.0 before it (stage 7,
    Gate's placement on milestone 1's review).
    """
    start = getattr(result, "waiting", {}).get(name, 0)
    return result.t[start:], result.series(name)[start:]


def answered_span(result, name):
    """
    (times, values) of `name` from its first answer to its last.

    `answered`, and then no further than the answer its last samples hold: a
    per_step engine answers at the start of each step and nothing is called
    at the clock's end, so its last sample repeats the last step's answer
    (`Result.held`). The time after that answer is not counted by a time
    above a limit - nothing says what the value did then - and the words
    beside the answer say so (`goal_account`). Stage 7, Gate on milestone 2:
    the engine loop is not changed here; a call at the clock's end would
    move every per_step study's last sample.
    """
    times, series = answered(result, name)
    held = getattr(result, "held", {}).get(name)
    if held is None:
        return times, series
    keep = [i for i, at in enumerate(times) if at <= held]
    return [times[i] for i in keep], [series[i] for i in keep]


def time_beyond(result, name, criterion):
    """How long the recorded signal `name` stood beyond `criterion` - above a
    "max" limit, below a "min" one - as a line between samples, from its
    first answer to its last (`answered_span`, `g4system.time_above`, stage
    7)."""
    import g4system
    times, series = answered_span(result, name)
    if criterion.compare == "max":
        return g4system.time_above(times, series, criterion.value)
    return g4system.time_above(times, [-v for v in series], -criterion.value)


def goal_account(result, goal, region):
    """
    What a goal's number has beside it in the run's record, in words -
    [(what, text)] - for the results page and the report alike (stage 7):
    where a largest or smallest value was, at the sample the run reached it;
    the bracket around a share over a limit; and how long the number stood
    beyond the goal's criterion. Empty where there is nothing beside it.
    """
    name = goal_signal(result, goal, region)
    if name is None or name not in result.data:
        return []
    try:
        how = g4reduce.parse(g4reduce.of_goal(goal, result)) if goal.reduce else None
    except g4reduce.ReductionError:
        how = None
    unit = goal_unit(goal)
    unit = f" {unit}" if unit else ""
    base = name[:-len(".out")] if name.endswith(".out") else None
    times, series = answered(result, name)
    if not series or not all(math.isfinite(v) for v in series):
        return []
    skipped = len(result.t) - len(times)
    said = []
    if (how is not None and how.operator in ("max", "min") and base
            and f"{base}.at_x" in result.data):
        best = max(series) if how.operator == "max" else min(series)
        index = series.index(best)
        at = [result.series(f"{base}.at_{k}")[skipped + index] for k in "xyz"]
        ties = int(result.series(f"{base}.ties")[skipped + index])
        when = sum(1 for v in series if v == best)
        text = (f"{best:.6g}{unit} at ({', '.join(f'{c:.4g}' for c in at)}) m, "
                f"first at t = {times[index]:.6g} s")
        if ties > 1:
            text += f"; held there at {ties} places of the mesh"
        near = _near_extreme(result, name, how, times[index], best)
        if near is not None:
            low, high = near.near_box
            text += (f"; within {near.band:.3g}{unit} of it ("
                     f"{g4meshfield.NEAR_SHARE:.0%} of the field's spread) at "
                     f"{near.near} place{'s' if near.near != 1 else ''}, "
                     + (f"from ({', '.join(f'{c:.4g}' for c in low)}) to "
                        f"({', '.join(f'{c:.4g}' for c in high)}) m"
                        if near.near > 1 else "that one alone"))
        if when > 1:
            text += f"; at {when} of the {len(series)} samples"
        said.append(("where" if how.operator == "max" else "where, the smallest",
                     text))
    if (how is not None and how.operator in g4reduce.OVER and base
            and f"{base}.low" in result.data):
        low = result.series(f"{base}.low")[-1]
        high = result.series(f"{base}.high")[-1]
        if name == g4reduce.signal_name(goal.quantity, region, how):
            # The name holds the digest of the rule with its level: the level
            # in words is the one the record's own signal was made at.
            level = how.describe().split(" over ", 1)[-1]
        else:
            # Found by `g4reduce.recorded_share`: the record's one share of
            # this quantity on this body (W1). Its level is the one the run's
            # own goal of that share was judged at, where the record holds it
            # (a version-2 record; M1c's review 2, X1) - the number is the
            # share over that level, not over the goal read now - and unread
            # for a record that holds none.
            import g4runfile
            own = g4runfile.recorded_level(getattr(result, "recorded_limits", None),
                                           goal, region)
            level = ("a level this run did not record" if own is None else
                     f"{g4reduce._number(own.value)}{' ' + own.unit if own.unit else ''}"
                     f" - the run's own level, not your goal's")
        said.append((f"over {level}",
                     f"{series[-1]:.4g}{unit} at the end - between {low:.4g} and "
                     f"{high:.4g}: the cells wholly over and the cells partly "
                     f"over"))
    crit = g4study.goal_limit(goal, result).judged
    if crit is not None and (how is None or how.operator not in g4reduce.OVER):
        beyond = "above" if crit.compare == "max" else "below"
        span_times, _span = answered_span(result, name)
        text = (f"{time_beyond(result, name, crit):.6g} s of the "
                f"{span_times[-1] - span_times[0]:.6g} s answered, taken as a "
                f"line between samples - a peak between two samples is not "
                f"seen")
        held = getattr(result, "held", {}).get(name)
        if held is not None:
            text += (f"; the last answer is from t = {held:.6g} s, and the "
                     f"{result.t[-1] - held:.6g} s after it are not counted")
        said.append((f"{beyond} {crit.label}", text))
    return said


def _near_extreme(result, name, how, t, best):
    """
    The `Place` of the recorded field a reduction's extreme was taken of, at
    the sample `t` the goal's value is from - asked of the one copy, so it
    says how far the field stays near its extreme (stage 7, milestone 2's
    review, H3) - or None where the run kept no such field: the reduction's
    wire names none it recorded, or none at that sample, or what is there
    does not hold the value the goal read.
    """
    source = getattr(result, "read_from", {}).get(name)
    if source is None:
        return None
    field = next((f for at, f in reversed(result.fields.get(source, []))
                  if at == t), None)
    if field is None or not hasattr(field, "mesh"):
        return None
    try:
        place = g4meshfield.extreme(field, how.operator, how.face)
    except g4meshfield.MeshFieldError:
        return None
    return place if place.value == best else None


def series_for(result, quantity, region, reduce=""):
    """Which recorded signal answers this quantity for this body.

    A goal that names a number of a field is answered by the block made for
    that number and by nothing else. The field's own number is a different
    answer, and falling back to it would report one as the other. The one
    rule: the results page asks it too (stage 6b, M2's first review, X1).
    """
    if reduce:
        name = g4reduce.signal_name(quantity, region, reduce)
        return name if name in result.data else None
    for name in (f"model:{region}:{STATE_NAMES.get(quantity, quantity)}",
                 f"model.{quantity}@{region}"):
        if name in result.data:
            return name
    # A recorded signal is `<block>.<quantity>@<body>`: matched from the dot,
    # so `x.some_mesh_deficit@Fuel` is not an answer to `mesh_deficit@Fuel`
    # (stage 6b, Gate on M2). Still the first match - stage 7 makes this a
    # lookup keyed by (quantity, body, source), and a compile refuses a goal
    # two engines would answer until then.
    for name in result.data:
        if name == f"{quantity}@{region}" or \
                name.endswith(f".{quantity}@{region}"):
            return name
    return None


def worst_of(values, goal):
    """
    One number out of several bodies, chosen the way the goal is worded.

    A goal may name five turbines and still have to come back as one figure,
    and which of the five that is cannot be left to the order they were typed
    in. It used to be: this returned `values[0]`, so a farm whose second
    machine was the one taking the fatigue reported its first machine instead -
    eighty-seven per cent low, and right often enough to be trusted.

    The limit the goal is measured against says which end matters. A criterion
    written as a maximum is broken by the largest value, one written as a
    minimum by the smallest. With no limit stated there is no notion of worse,
    so the largest excursion is taken - which is the same number for a single
    body, and for the positive quantities most goals name is simply the
    largest.
    """
    if not values:
        return None
    if len(values) == 1:
        return values[0][0]
    crit = goal_criterion(goal)
    if crit is not None and crit.compare != "max":
        return min(values)[0]
    if crit is not None:
        return max(values)[0]
    return max(values, key=lambda pair: abs(pair[0]))[0]


def goal_parts(result, goal, regions=None, how="final"):
    """Every body's number for a goal, as (value, body) pairs."""
    where = goal.where or list(regions or [])
    parts = []
    for region in where:
        name = goal_signal(result, goal, region)
        if name is None:
            return []
        try:
            if len(result.series(name)) != len(result.t):
                return []
            # From its first answer: samples recorded before it are no number.
            _times, history = answered(result, name)
            if not history or not all(math.isfinite(value) for value in history):
                return []
            if how == "max":
                parts.append((max(history), region))
            elif how == "min":
                parts.append((min(history), region))
            else:
                parts.append((history[-1], region))
        except Exception:
            return []
    return parts


def goal_body(result, goal, regions=None, how="final"):
    """Which body the goal's answer came from, or None."""
    parts = goal_parts(result, goal, regions, how)
    if not parts:
        return None
    if how == "max":
        return max(parts)[1]
    if how == "min":
        return min(parts)[1]
    chosen = worst_of(parts, goal)
    for value, region in parts:
        if value == chosen:
            return region
    return parts[0][1]


def goal_value(result, goal, regions=None, how="final"):
    """One number for a goal out of one run, or None if it was not recorded."""
    parts = goal_parts(result, goal, regions, how)
    if not parts:
        return None
    if how == "max":
        return max(parts)[0]
    if how == "min":
        return min(parts)[0]
    return worst_of(parts, goal)


def crossing(result, goal, criterion, regions=None):
    """
    When a goal first breaks its limit, and where. None if it never does.

    Two things this has to get right and used not to. It is the *earliest*
    crossing among the bodies the goal names, not the first body in the list
    that crosses at all - a lifetime is decided by whichever part goes first,
    and the order they were typed in has nothing to do with it. And the time is
    interpolated between the two samples that straddle the limit rather than
    reported as the sample after it: the recording cadence is a choice about
    file size, and it was quietly setting the precision of every lifetime the
    app quoted.
    """
    first = None
    where = goal.where or list(regions or [])
    if not where or not goal_parts(result, goal, where):
        raise ValueError("limit assessment needs complete finite histories for every body")
    for region in where:
        name = goal_signal(result, goal, region)
        if name is None:
            continue
        times, series = answered_span(result, name)
        for index, value in enumerate(series):
            broken = (value > criterion.value if criterion.compare == "max"
                      else value < criterion.value)
            if not broken:
                continue
            when = times[index]
            if index > 0:
                # The one interpolation of a crossing, which a time above a
                # limit uses too (stage 7).
                import g4system
                when = g4system.crossing_time(times[index - 1],
                                              series[index - 1], times[index],
                                              value, criterion.value)
            if first is None or when < first[0]:
                first = (when, region)
            break
    return first


# ===========================================================================
# Turning a `vary` entry into values
# ===========================================================================

def grid_for(entry):
    """The values a sweep should visit for one varied thing."""
    if entry.kind == "list":
        return [float(v) for v in entry.values] or [entry.low]
    steps = max(int(entry.steps), 1)
    if steps == 1:
        return [0.5 * (entry.low + entry.high)]
    span = entry.high - entry.low
    return [entry.low + span * i / (steps - 1) for i in range(steps)]


def sample_for(entry, rng):
    """One draw, for the study types that sample rather than sweep."""
    if entry.kind == "normal":
        return rng.gauss(entry.mean, entry.sd)
    if entry.kind == "uniform":
        return rng.uniform(entry.low, entry.high)
    if entry.kind == "list" and entry.values:
        return float(rng.choice(entry.values))
    return rng.uniform(entry.low, entry.high)


def normal_quantile(position):
    """The standard normal quantile, by Acklam's rational approximation.

    Good to about one part in a billion across the range, which is far tighter
    than anything a sampled study will notice. Pulled out of `sample_at`
    because inducing a correlation needs the same function on plotting
    positions rather than on a distribution, and two copies of a rational
    approximation is two of them the first time either is touched.
    """
    position = min(max(float(position), 1e-12), 1.0 - 1e-12)
    a = (-3.969683028665376e+01, 2.209460984245205e+02,
         -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02,
         -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01,
         -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01,
         2.445134137142996e+00, 3.754408661907416e+00)
    low, high = 0.02425, 1.0 - 0.02425
    if position < low:
        q = math.sqrt(-2 * math.log(position))
        return ((((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q
                 + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1))
    if position > high:
        q = math.sqrt(-2 * math.log(1 - position))
        return -((((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q
                  + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1))
    q = position - 0.5
    r = q * q
    return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r
             + a[5]) * q
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1))


def sample_at(entry, position):
    """
    The draw that sits at `position` through this entry's distribution, where
    position runs 0 to 1. The same thing `sample_for` does, asked for a place
    rather than a coin - which is what lets a set of draws be spread on purpose
    rather than left to land where they fall.
    """
    position = min(max(position, 1e-9), 1.0 - 1e-9)
    if entry.kind == "normal":
        if entry.sd <= 0:
            return entry.mean
        return entry.mean + entry.sd * normal_quantile(position)
    if entry.kind == "list" and entry.values:
        index = min(int(position * len(entry.values)), len(entry.values) - 1)
        return float(entry.values[index])
    low, high = entry.low, entry.high
    return low + (high - low) * position


def latin_hypercube(entries, count, rng):
    """
    `count` draws that between them cover every part of every range.

    Independent random draws leave gaps and clumps: with thirty of them a
    quarter of a range routinely gets nothing, and the answer moves depending
    on which quarter that was. A Latin hypercube cuts each range into `count`
    equal slices and spends exactly one draw in each, shuffling the slices
    between inputs so no accidental pairing is built in. The mean of the answer
    settles several times faster for it, which matters here because the summary
    tells the user that under a hundred samples the interval ends are not worth
    quoting.
    """
    draws = []
    columns = {}
    for entry in entries:
        order = list(range(count))
        rng.shuffle(order)
        columns[entry.target] = order
    for index in range(count):
        draw = {}
        for entry in entries:
            slot = columns[entry.target][index]
            draw[entry.target] = sample_at(entry, (slot + rng.random()) / count)
        draws.append(draw)
    return draws


def correlation_matrix(entries):
    """The rank correlations the entries declare, as a full symmetric matrix.

    Each entry states at most one partner, which is enough for the cases that
    come up - two properties from the same fit, a flow and the pressure that
    drives it - and keeps the thing a user has to fill in to one number per
    pair rather than a matrix they would have to keep positive definite by
    hand. Both halves are written, and a pair stated twice with two different
    numbers is refused rather than silently resolved in favour of whichever
    was read last.
    """
    index = {entry.target: i for i, entry in enumerate(entries)}
    size = len(entries)
    matrix = [[1.0 if i == j else 0.0 for j in range(size)]
              for i in range(size)]
    stated = {}
    for entry in entries:
        partner = getattr(entry, "correlated_with", "") or ""
        value = float(getattr(entry, "correlation", 0.0) or 0.0)
        if not partner or value == 0.0:
            continue
        if partner not in index:
            raise ValueError(
                f"{entry.target} says it is correlated with {partner!r}, "
                f"which is not one of this study's uncertain inputs. Both "
                f"halves of a correlation have to be sampled for it to mean "
                f"anything.")
        if partner == entry.target:
            raise ValueError(
                f"{entry.target} cannot be correlated with itself.")
        if not -1.0 <= value <= 1.0:
            raise ValueError(
                f"{entry.target}: a rank correlation runs from -1 to 1, "
                f"not {value:g}.")
        key = tuple(sorted((entry.target, partner)))
        if key in stated and abs(stated[key] - value) > 1e-12:
            raise ValueError(
                f"{key[0]} and {key[1]} are given two different correlations, "
                f"{stated[key]:g} and {value:g}. One pair, one number.")
        stated[key] = value
        i, j = index[entry.target], index[partner]
        matrix[i][j] = matrix[j][i] = value
    return matrix


def cholesky(matrix):
    """Lower-triangular `L` with `L Lt = matrix`, or None if it is not one.

    None rather than an exception because a correlation matrix a user typed in
    can easily fail to be positive definite - three inputs each 0.9 correlated
    with the next is not a set of correlations anything can have - and the
    caller turns that into a sentence naming what to change.
    """
    size = len(matrix)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            total = sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                pivot = matrix[i][i] - total
                if pivot <= 1e-12:
                    return None
                lower[i][j] = math.sqrt(pivot)
            else:
                lower[i][j] = (matrix[i][j] - total) / lower[j][j]
    return lower


def _forward_substitute(lower, vector):
    """Solve `L x = vector` for lower-triangular `L`."""
    size = len(lower)
    out = [0.0] * size
    for i in range(size):
        total = sum(lower[i][k] * out[k] for k in range(i))
        out[i] = (vector[i] - total) / lower[i][i]
    return out


def _normal_scores(count):
    """Van der Waerden scores: the normal quantiles of the plotting positions.

    These stand in for the sample when the correlation is induced, which is
    what makes the method distribution-free - the marginals are never touched,
    only the order the existing draws are used in.
    """
    return [normal_quantile((i + 1) / (count + 1.0)) for i in range(count)]


def induce_correlation(draws, entries, rng):
    """Reorder the draws so their ranks carry the stated correlations.

    Iman and Conover (1982). The columns are permuted rather than resampled,
    so every marginal distribution comes out *exactly* as it went in - the
    Latin hypercube's coverage of each range is untouched - and only the
    pairing between columns changes. That matters: a method that adjusted the
    values themselves would trade a correlation the user asked for against
    marginals they had already specified.

    In outline: build a score matrix whose columns are normal scores in random
    order, whiten it against its own sample correlation, colour it with the
    Cholesky factor of the target, and then reorder each column of the real
    draws to match the ranks of the corresponding column of the result.

    Returns the draws in a new order, and never fails on a matrix it cannot
    factor - the caller is told instead, because silently sampling something
    independent when a correlation was asked for is the failure this exists to
    prevent.
    """
    targets = [entry.target for entry in entries]
    if len(draws) < 2 or len(targets) < 2:
        return draws, None
    matrix = correlation_matrix(entries)
    if all(matrix[i][j] == 0.0 for i in range(len(targets))
           for j in range(len(targets)) if i != j):
        return draws, None              # nothing stated: independent, as asked
    wanted = cholesky(matrix)
    if wanted is None:
        return draws, ("those correlations cannot all hold at once - the "
                       "matrix they describe is not positive definite. Two "
                       "inputs each strongly tied to a third are also tied to "
                       "each other, and the numbers have to agree about by "
                       "how much.")

    count = len(draws)
    scores = _normal_scores(count)
    columns = []
    for _ in targets:
        column = list(scores)
        rng.shuffle(column)
        columns.append(column)

    # The sample correlation of the scores as shuffled, which is near the
    # identity but not it - and the difference is exactly what would leak into
    # the answer if it were assumed away.
    observed = [[_pearson(columns[i], columns[j]) for j in range(len(targets))]
                for i in range(len(targets))]
    have = cholesky(observed)
    if have is None:                    # degenerate shuffle; try nothing clever
        return draws, None

    coloured = []
    for row in range(count):
        raw = [columns[i][row] for i in range(len(targets))]
        whitened = _forward_substitute(have, raw)
        coloured.append([sum(wanted[i][k] * whitened[k] for k in range(i + 1))
                         for i in range(len(targets))])

    order = []
    for i in range(len(targets)):
        wanted_ranks = _ranks([coloured[row][i] for row in range(count)])
        values = sorted(draw[targets[i]] for draw in draws)
        order.append([values[rank] for rank in wanted_ranks])

    out = []
    for row in range(count):
        out.append({target: order[i][row] for i, target in enumerate(targets)})
    return out, None


def _ranks(values):
    """The rank of each value, 0-based, ties broken by position."""
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    ranks = [0] * len(values)
    for rank, index in enumerate(order):
        ranks[index] = rank
    return ranks


def _pearson(a, b):
    n = len(a)
    mean_a, mean_b = math.fsum(a) / n, math.fsum(b) / n
    top = math.fsum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    left = math.fsum((x - mean_a) ** 2 for x in a)
    right = math.fsum((y - mean_b) ** 2 for y in b)
    if left <= 0 or right <= 0:
        return 0.0
    return top / math.sqrt(left * right)


def spearman(a, b):
    """Rank correlation, which is what the entries state and what is induced."""
    return _pearson([float(r) for r in _ranks(a)],
                    [float(r) for r in _ranks(b)])


def bounds_for(entry):
    if entry.kind == "list" and entry.values:
        return min(entry.values), max(entry.values)
    if entry.kind == "normal":
        return entry.mean - 2 * entry.sd, entry.mean + 2 * entry.sd
    return entry.low, entry.high


def _stats(values):
    """Descriptive sample statistics, with interpolated empirical quantiles."""
    n = len(values)
    if not n:
        return None
    if not all(math.isfinite(v) for v in values):
        raise ValueError("sample statistics require finite values")
    mean = statistics.mean(values)
    if n < 2:
        return mean, 0.0, mean, mean
    sd = statistics.stdev(values)
    ordered = sorted(values)

    def quantile(p):
        position = p * (n - 1)
        left = int(position)
        weight = position - left
        return ((1.0 - weight) * ordered[left]
                + weight * ordered[min(left + 1, n - 1)])

    low, high = quantile(0.05), quantile(0.95)
    if not all(math.isfinite(v) for v in (mean, sd, low, high)):
        raise ValueError("sample statistics exceed finite numeric range")
    return mean, sd, low, high


# The level of every interval the sampled study types state about their own
# estimates: one number, so a report never mixes two (stage 10, P-1).
INTERVAL_LEVEL = 0.95


def _binomial_tails(n, p):
    """P(B <= k) and P(B >= k) for k = 0..n, B ~ Bin(n, p).

    Each summed from its own end, so a tail near zero is never the small
    difference of two numbers near one. Logarithms rather than math.comb,
    which overflows a float long before a sample count does.
    """
    log_p, log_q = math.log(p), math.log1p(-p)
    top = math.lgamma(n + 1)
    pmf = [math.exp(top - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                    + i * log_p + (n - i) * log_q) for i in range(n + 1)]
    below, total = [], 0.0
    for value in pmf:
        total += value
        below.append(total)
    above, total = [0.0] * (n + 1), 0.0
    for i in range(n, -1, -1):
        total += pmf[i]
        above[i] = total
    return below, above


def quantile_interval(values, p, level=INTERVAL_LEVEL):
    """
    An interval on the p-quantile of what was sampled, between two of the
    sample's own order statistics, with no assumption about its distribution.

    How many draws fall below the true p-quantile is binomial, Bin(n, p),
    whatever the distribution is, so the interval from the l-th to the u-th
    smallest value covers it with probability P(l <= B <= u - 1). l is the
    largest rank with P(B <= l - 1) at most half of what `level` leaves out,
    u the smallest with P(B >= u) at most the same, and the coverage that
    pair gives - never below `level` - is returned beside the ends. This is
    the textbook construction for independent draws (Conover, Practical
    Nonparametric Statistics, sec. 3.2). A Latin hypercube's draws are not
    independent; tests/test_uncertainty_accuracy.py measures what that does
    to the coverage on a closed-form case.

    None where the sample is too small for any such pair: with four samples
    nothing can be said about a 5th percentile at 95%, and returning nothing
    is the honest form of that.
    """
    n = len(values)
    if n < 2 or not 0.0 < p < 1.0:
        return None
    tail = (1.0 - level) / 2.0
    below, above = _binomial_tails(n, p)
    low = 0
    for rank in range(1, n + 1):
        if below[rank - 1] <= tail:
            low = rank
        else:
            break
    high = None
    for rank in range(n, 0, -1):
        if above[rank] <= tail:
            high = rank
        else:
            break
    if low < 1 or high is None or low >= high:
        return None
    ordered = sorted(values)
    return {"low": ordered[low - 1], "high": ordered[high - 1],
            "ranks": [low, high],
            "coverage": below[high - 1] - below[low - 1]}


# ===========================================================================
# The runner
# ===========================================================================

def _run_job(payload):
    """
    One trial, in whatever process it lands in.

    At module level because that is the only kind of function that can be sent
    to another process. It takes a study that has already been copied, so
    nothing here is shared with the caller and nothing needs locking.
    """
    study, spec, runtime, label, assignments = payload
    try:
        for target, value in assignments.items():
            try:
                if not apply_assignment(study, target, value):
                    return (label, assignments,
                            f"nothing to set at {target!r}", None, None)
            except AssignmentError as error:
                return label, assignments, str(error), None, None
        plan = g4compile.compile_study(study, spec, runtime)
        if not plan.ready():
            return (label, assignments,
                    "; ".join(plan.problems + plan.unavailable), None, None)
        # The digest of the study this run ran, so the parent's plan of it,
        # compiled when asked for, is held to it (M1d's review 1).
        import g4runfile
        ran = g4runfile.study_digest(plan.study, plan.spec)
        return label, assignments, "", plan.run(log=None, cancel=None), ran
    except Exception as e:
        return label, assignments, f"{type(e).__name__}: {e}", None, None


def _as_assigned(study, assignments):
    """`study` - the parent's copy of a trial sent to another process - with
    the trial's assignments applied as the worker applied them: the study
    that run ran, from which its plan is compiled when it is asked for. A copy
    the worker could not assign is kept as None (that run is an error)."""
    try:
        for target, value in assignments.items():
            if not apply_assignment(study, target, value):
                return None
    except AssignmentError:
        return None
    return study


class Runner:
    """Compiles and runs trials, and keeps the bookkeeping out of the executors."""

    def __init__(self, study, spec, runtime=None, log=None, cancel=None):
        self.study = study
        self.spec = spec
        self.runtime = runtime
        self._log = log
        self._cancel = cancel
        self.runs = []

    def say(self, message):
        if self._log:
            self._log(message)

    def stopped(self):
        return bool(self._cancel and self._cancel())

    def trial(self, label, assignments=None, mutate=None):
        """One run: copy the study, change it, compile it, integrate it."""
        assignments = dict(assignments or {})
        trial = _copy(self.study)
        for target, value in assignments.items():
            try:
                applied = apply_assignment(trial, target, value)
                refused = None if applied else f"nothing to set at {target!r}"
            except AssignmentError as error:
                refused = str(error)
            if refused:
                run = Run(label, assignments, error=refused)
                self.runs.append(run)
                return run
        if mutate:
            mutate(trial)
        try:
            plan = g4compile.compile_study(trial, self.spec, self.runtime)
            if not plan.ready():
                # What this machine lacks is as much a reason as what the
                # study got wrong, and without it a trial that could not run
                # for want of a solver reported nothing at all.
                run = Run(label, assignments,
                          error="; ".join(plan.problems + plan.unavailable))
                self.runs.append(run)
                return run
            result = plan.run(log=None, cancel=self._cancel)
        except Exception as e:
            run = Run(label, assignments, error=f"{type(e).__name__}: {e}")
            self.runs.append(run)
            return run
        run = Run(label, assignments, result=result, plan=plan)
        self.runs.append(run)
        return run

    def workers(self, jobs):
        """
        How many trials to have in flight at once.

        A map, an uncertainty sample and a set of corners are all the same
        model run against different numbers, with nothing passing between them
        - so they are the one thing in this app that parallelises without an
        argument. What stops it being free is that every worker is a fresh
        interpreter which has to import and rebuild the catalog, so a handful
        of quick runs is faster left alone.

        `workers` in the schedule decides it: 1 to keep everything in this
        process, a number to fix it, 0 or absent to use the machine.
        """
        if jobs < 4:
            return 1
        asked = self.study.schedule.get("workers")
        if asked:               # 0, None and absent all mean "use the machine"
            return max(1, min(int(asked), jobs))
        available = os.cpu_count() or 1
        return max(1, min(available - 1, jobs, 16))

    def trials(self, jobs):
        """
        Several independent trials, in order, run together where that is
        allowed.

        The runs come back in the order they were asked for however they were
        computed, so a study's answer does not depend on how many cores it
        found. Anything at all going wrong with the pool falls back to running
        them here, because a study that is slow is better than one that does
        not finish.
        """
        jobs = [(label, dict(assignments or {})) for label, assignments in jobs]
        if not jobs:
            return []
        workers = self.workers(len(jobs))
        if workers <= 1:
            return [self.trial(label, assignments) for label, assignments in jobs]

        payloads = [(_copy(self.study), self.spec, self.runtime, label, assignments)
                    for label, assignments in jobs]
        done = [None] * len(payloads)
        try:
            import concurrent.futures
            import multiprocessing
            context = multiprocessing.get_context("spawn")
            self.say(f"running {len(jobs)} of them, {workers} at a time")
            with concurrent.futures.ProcessPoolExecutor(
                    max_workers=workers, mp_context=context) as pool:
                pending = {pool.submit(_run_job, p): i
                           for i, p in enumerate(payloads)}
                finished = 0
                for future in concurrent.futures.as_completed(pending):
                    index = pending[future]
                    label, assignments, error, result, ran = future.result()
                    done[index] = Run(label, assignments, result=result,
                                      error=error,
                                      study=_as_assigned(payloads[index][0], assignments),
                                      spec=self.spec, runtime=self.runtime,
                                      ran_digest=ran)
                    finished += 1
                    if finished % max(len(jobs) // 10, 1) == 0:
                        self.say(f"  {finished} of {len(jobs)}")
        except Exception as e:
            self.say(f"could not run them side by side ({e}); "
                     f"doing them one at a time instead")
            return [self.trial(label, assignments) for label, assignments in jobs]

        if any(run is None for run in done):
            return [self.trial(label, assignments) for label, assignments in jobs]
        self.runs.extend(done)
        return done

    def regions(self):
        try:
            return [r.name for r in self.spec.region_list() if r.mixture]
        except Exception:
            return []


# ===========================================================================
# The executors
# ===========================================================================

def _transient(runner):
    run = runner.trial("the run")
    summary = ["One run over the clock you set."]
    if run.ok():
        summary.append(f"{len(run.result.t)} samples, "
                       f"{run.result.steps} solver steps.")
    return StudyResult("transient", runner.runs, summary)


def _map(runner):
    entries = runner.study.vary
    if not entries:
        return StudyResult("map", [], ["Nothing to vary, so there is no map."])
    grids = [grid_for(e) for e in entries]
    total = 1
    for g in grids:
        total *= len(g)
    runner.say(f"mapping {total} combinations")

    jobs = []

    def walk(index, chosen):
        if index == len(entries):
            label = ", ".join(f"{e.target.split('.')[-1]}={v:g}"
                              for e, v in zip(entries, chosen))
            jobs.append((label, dict(zip((e.target for e in entries), chosen))))
            return
        for value in grids[index]:
            walk(index + 1, chosen + [value])

    walk(0, [])
    runner.trials(jobs)
    summary = [f"{len(runner.runs)} runs over "
               f"{', '.join(e.target.split('.')[-1] for e in entries)}."]
    goal = runner.study.goals[0] if runner.study.goals else None
    if goal:
        values = [(r, goal_value(r.result, goal, runner.regions()))
                  for r in runner.runs if r.ok()]
        values = [(r, v) for r, v in values if v is not None]
        if values:
            lo = min(values, key=lambda p: p[1])
            hi = max(values, key=lambda p: p[1])
            summary.append(f"{goal.quantity} ranged {lo[1]:.6g} ({lo[0].label}) "
                           f"to {hi[1]:.6g} ({hi[0].label}).")
    return StudyResult("map", runner.runs, summary)


def _sensitivity(runner):
    entries = runner.study.vary
    if not entries:
        return StudyResult("sensitivity", [], ["Nothing to vary, so nothing "
                                               "can be ranked."])
    goal = runner.study.goals[0] if runner.study.goals else None
    base = runner.trial("baseline")
    if not base.ok() or goal is None:
        return StudyResult("sensitivity", runner.runs,
                           ["The baseline run did not produce an answer."])
    reference = goal_value(base.result, goal, runner.regions())
    # Both ends, not just the top. Moving one way only measures half of a
    # response and reports it as though it were symmetric - which it is for a
    # straight line and for almost nothing else. A quantity that saturates
    # upward and falls away sharply downward looked unimportant when only its
    # flat side was tried.
    ranked = []
    for entry in entries:
        low, high = bounds_for(entry)
        if runner.stopped():
            break
        name = entry.target.split(".")[-1]
        moves = []
        for label, value in (("low", low), ("high", high)):
            run = runner.trial(f"{name}={value:g}", {entry.target: value})
            if not run.ok():
                continue
            moved = goal_value(run.result, goal, runner.regions())
            if moved is None or reference is None:
                continue
            moves.append((label, moved - reference))
        if not moves:
            continue
        span = max(abs(change) for _label, change in moves)
        ranked.append((span, entry.target, dict(moves)))
    ranked.sort(key=lambda row: row[0], reverse=True)
    summary = [f"Baseline {goal.quantity} = {reference:.6g}. "
               f"Taking each input to each end of its range:"]
    for span, target, moves in ranked:
        down = moves.get("low")
        up = moves.get("high")
        summary.append(
            f"   {target}: {'' if down is None else f'{down:+.6g} at the bottom'}"
            f"{', ' if down is not None and up is not None else ''}"
            f"{'' if up is None else f'{up:+.6g} at the top'}")
        if down is not None and up is not None and down * up > 0:
            summary.append("      both ends move it the same way, so the "
                           "middle of the range is not the middle of the "
                           "answer")
    if ranked:
        summary.append(f"Most influential: {ranked[0][1]}.")
    summary.append("One at a time, so it says nothing about two moving "
                   "together.")
    return StudyResult("sensitivity", runner.runs, summary,
                       ranked[0][1] if ranked else None)


def _uncertainty_problem(entry):
    """Reject malformed distributions before spending runs on invalid draws."""
    try:
        if not entry.target:
            return "an uncertain input has no target"
        if entry.kind == "normal":
            if not all(math.isfinite(v) for v in (entry.mean, entry.sd)):
                return f"{entry.target}: normal mean and standard deviation must be finite"
            if entry.sd < 0:
                return f"{entry.target}: standard deviation cannot be negative"
        elif entry.kind == "list":
            if not entry.values or not all(math.isfinite(float(v)) for v in entry.values):
                return f"{entry.target}: list samples need nonempty finite values"
        elif entry.kind in ("range", "uniform", "free"):
            if not all(math.isfinite(v) for v in (entry.low, entry.high)):
                return f"{entry.target}: bounds must be finite"
            if entry.low > entry.high:
                return f"{entry.target}: lower bound exceeds upper bound"
        else:
            return f"{entry.target}: unsupported uncertainty distribution {entry.kind!r}"
    except (TypeError, ValueError, OverflowError):
        return f"{entry.target}: distribution values must be finite numbers"
    return ""


def _uncertainty_value(run, goal, regions, schedule):
    """Require a complete, finite history for every body named by the goal.

    The general result reader allows partial coverage for browsing plots. An
    ensemble estimate cannot: failures or missing bodies may be exactly the
    cases that would have populated its upper tail.
    """
    if not run.ok():
        return None, run.error or "trial failed"
    result = run.result
    if getattr(result, "cancelled", False):
        return None, "trial was cancelled"
    try:
        times = result.t
        start = float(run.assignments.get("schedule.t_start",
                                         schedule.get("t_start", 0.0)))
        end = float(run.assignments.get("schedule.t_end",
                                       schedule.get("t_end", 3600.0)))
        if (not times or not all(math.isfinite(t) for t in times)
                or any(a >= b for a, b in zip(times, times[1:]))
                or not math.isclose(times[0], start, rel_tol=1e-12, abs_tol=1e-12)
                or not math.isclose(times[-1], end, rel_tol=1e-12, abs_tol=1e-12)):
            return None, "trial did not record the complete requested time interval"
        where = goal.where or list(regions or [])
        if not where:
            return None, "goal has no resolved bodies"
        values = []
        for region in where:
            name = goal_signal(result, goal, region)
            if name is None:
                return None, f"missing {goal.quantity} for {region}"
            if len(result.series(name)) != len(times):
                return None, f"incomplete {goal.quantity} history for {region}"
            _answered_times, history = answered(result, name)
            if not history:
                return None, f"incomplete {goal.quantity} history for {region}"
            if not all(math.isfinite(v) for v in history):
                return None, f"nonfinite {goal.quantity} history for {region}"
            values.append((history[-1], region))
        return worst_of(values, goal), ""
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        return None, f"unusable goal result: {exc}"


def _uncertainty(runner):
    entries = runner.study.vary
    if not entries:
        return StudyResult("uncertainty", [], ["Nothing was declared uncertain."])
    problems = [p for e in entries if (p := _uncertainty_problem(e))]
    targets = [e.target for e in entries]
    if len(set(targets)) != len(targets):
        problems.append("Each uncertain input target must appear once.")
    try:
        samples = int(runner.study.samples)
        seed = int(runner.study.schedule.get("uncertainty_seed", 20260901))
        if seed != float(runner.study.schedule.get("uncertainty_seed", 20260901)):
            problems.append("uncertainty_seed must be an integer.")
        if samples != float(runner.study.samples) or samples < 2:
            problems.append("Uncertainty needs an integer sample count of at least two.")
    except (TypeError, ValueError, OverflowError):
        samples, seed = 0, 20260901
        problems.append("Sample count and uncertainty_seed must be finite integers.")
    if problems:
        return StudyResult("uncertainty", [], problems,
                           {"status": "invalid", "problems": problems})
    rng = random.Random(seed)
    runner.say(f"sampling {samples} times")
    draws = latin_hypercube(entries, samples, rng)
    draws, refused = induce_correlation(draws, entries, rng)
    runner.trials([(f"sample {i + 1}", draw)
                   for i, draw in enumerate(draws)])
    summary = [f"Latin hypercube: {samples} requested trials; seed {seed}."]
    tied = [e for e in entries
            if getattr(e, "correlated_with", "") and getattr(e, "correlation", 0.0)]
    if refused:
        summary.append("Correlations were asked for and not applied: " + refused)
    elif tied:
        summary.append(
            "Correlated by rank (Iman-Conover), so every marginal is exactly "
            "the one declared and only the pairing changed: " +
            "; ".join(f"{e.target} with {e.correlated_with} at "
                      f"{e.correlation:+g}" for e in tied) + ".")
    reports = []
    regions = runner.regions()
    for goal in runner.study.goals:
        values, invalid = [], []
        for run in runner.runs:
            value, problem = _uncertainty_value(
                run, goal, regions, runner.study.schedule)
            if problem:
                invalid.append({"trial": run.label, "reason": problem})
            else:
                values.append(value)
        count = len(values)
        report = {"goal": goal.id, "quantity": goal.quantity,
                  "requested": samples, "valid": count,
                  "invalid": invalid, "not_returned": max(samples - len(runner.runs), 0),
                  "status": "incomplete", "statistics": None,
                  "engine_noise": None}
        reports.append(report)
        label = goal.ask or goal.quantity
        if count != samples or invalid or len(runner.runs) != samples:
            summary.append(f"{label}: {count}/{samples} complete finite trials. "
                           "Ensemble mean, spread and interval withheld: missing or "
                           "failed trials can bias the distribution.")
            if invalid:
                summary.append(f"   first unusable trial: {invalid[0]['trial']}: "
                               f"{invalid[0]['reason']}.")
            continue
        try:
            stats = _stats(values)
        except (ValueError, OverflowError) as exc:
            report["status"] = "invalid"
            report["reason"] = str(exc)
            summary.append(f"{label}: statistics withheld: {exc}.")
            continue
        mean, sd, low, high = stats
        # The estimates' own sampling error (stage 10, P-1): FUTURE_PLANS
        # asks for Monte Carlo sampling error reported on its own, and a mean
        # from forty runs is not the mean of the model.
        standard_error = sd / math.sqrt(count)
        intervals = {"q05": quantile_interval(values, 0.05),
                     "q95": quantile_interval(values, 0.95)}
        report["status"] = "complete"
        report["statistics"] = {"mean": mean, "sample_sd": sd,
                                "empirical_q05": low, "empirical_q95": high,
                                "mean_standard_error": standard_error,
                                "q05_interval": intervals["q05"],
                                "q95_interval": intervals["q95"],
                                "interval_level": INTERVAL_LEVEL}
        summary.append(f"{label}: mean {mean:.6g}, sample standard deviation "
                       f"{sd:.4g}; empirical 5th-95th percentiles "
                       f"{low:.6g} to {high:.6g} ({count}/{samples} trials).")
        level = f"{INTERVAL_LEVEL:.0%}"
        said = [f"   sampling error: standard error of the mean "
                f"{standard_error:.3g} (s / sqrt(n))"]
        shown = [(name, title) for name, title in (("q05", "5th"), ("q95", "95th"))
                 if intervals[name] is not None]
        if shown:
            said.append(f"; {level} intervals from the sample's own order "
                        f"statistics: " + ", ".join(
                            f"{title} percentile {intervals[name]['low']:.6g} "
                            f"to {intervals[name]['high']:.6g}"
                            for name, title in shown))
        if len(shown) < 2:
            missing = " or ".join(title for name, title in (("q05", "5th"), ("q95", "95th"))
                                  if intervals[name] is None)
            said.append(f"; no {level} interval on the {missing} percentile at "
                        f"{count} samples - too few for any pair of order "
                        f"statistics to cover it")
        summary.append("".join(said) + ".")
        # The engine's own statistical error (stage 10, P-2), read as the
        # converge study reads it: a Monte Carlo engine's spread on this
        # goal's number, worst over the goal's bodies. Said beside the
        # ensemble's spread so the two are not mistaken for each other, and
        # said in words where no trial reported one - not printed as a zero.
        readings = [reading for reading in (_noise_reading(run.result, goal, regions)
                                            for run in runner.runs)
                    if reading[0] is not None]
        reported = [value for value, _form in readings]
        if reported:
            forms = sorted({form for _value, form in readings})
            report["engine_noise"] = {"largest": max(reported),
                                      "trials": len(reported), "of": count,
                                      "read_as": forms}
            said_forms = " and ".join(
                "per body" if form == "quantity@body" else
                "as one number under the quantity's own name"
                for form in forms)
            summary.append(f"   engine-reported statistical error on it: "
                           f"largest {max(reported):.3g} in {len(reported)} "
                           f"of {count} trials (read {said_forms}), beside "
                           f"the sample standard deviation {sd:.3g}.")
        else:
            summary.append("   no trial reported an engine statistical error "
                           "on it, so none is separated from the spread above.")
        if count < 100:
            summary.append(f"   {count} samples provides little information about "
                           "the tails. Check larger sample counts and independent "
                           "seeds before using the percentile estimates.")
    summary.append("These describe the sampled model outputs, not confidence "
                   "intervals or a verified error bound. The standard error and "
                   "the percentile intervals are sampling error only, and treat "
                   "the draws as independent, which a Latin hypercube's are not.")
    summary.append(
        ("Inputs with no stated correlation are sampled independently, which "
         "is a modelling choice: two properties from one fit move together, "
         "and sampling them apart understates the spread where they reinforce."
         if not tied else
         "Inputs with no stated correlation are sampled independently.") +
        " Only declared input variation is covered; model discrepancy, "
        "numerical error and external solver statistical uncertainty need "
        "separate assessment.")
    answer = {"status": ("complete" if reports and all(r["status"] == "complete"
                                                      for r in reports)
                         else "incomplete"),
              "requested": samples, "seed": seed, "goals": reports}
    return StudyResult("uncertainty", runner.runs, summary, answer)


# How many bootstrap resamples the Sobol' study's intervals take: scipy's own
# default for SobolResult.bootstrap.
SOBOL_RESAMPLES = 999


def _sobol_designs(entries, count, seed):
    """
    The A, B and AB designs of Saltelli et al. (2010), as input values.

    A and B are the two halves of one scrambled Sobol' sequence in twice the
    dimension - the way scipy.stats.sobol_indices builds its own (its
    sample_A_B) - and each unit coordinate is taken through the entry's own
    distribution by `sample_at`, the same marginals the uncertainty study
    samples. AB_i is A with its i-th column taken from B. The study runs these
    through its own Runner and hands scipy the answers, because the trials are
    the app's and the estimator is scipy's.
    """
    import numpy as np
    from scipy.stats import qmc
    width = len(entries)
    unit = qmc.Sobol(d=2 * width, scramble=True,
                     rng=np.random.default_rng(seed)).random(count)
    targets = [entry.target for entry in entries]

    def row(points):
        return {target: sample_at(entry, float(point))
                for target, entry, point in zip(targets, entries, points)}

    a = [row(unit[i, :width]) for i in range(count)]
    b = [row(unit[i, width:]) for i in range(count)]
    ab = [[dict(a[i], **{target: b[i][target]}) for i in range(count)]
          for target in targets]
    return a, b, ab


def _sobol(runner):
    """
    First-order and total Sobol' indices of each goal, by
    scipy.stats.sobol_indices on runs this study makes itself.

    A new study type rather than a mode of `sensitivity`, so that a study
    file that asked for one-at-a-time sensitivity keeps meaning exactly that
    (stage 10, R-579). The inputs must be independent - Sobol' indices as
    scipy computes them are defined for independent inputs - so a stated
    correlation is refused by name rather than dropped.
    """
    entries = runner.study.vary
    if not entries:
        return StudyResult("sobol", [], ["Nothing was declared uncertain."])
    problems = [p for e in entries if (p := _uncertainty_problem(e))]
    targets = [e.target for e in entries]
    if len(set(targets)) != len(targets):
        problems.append("Each uncertain input target must appear once.")
    tied = [e for e in entries
            if getattr(e, "correlated_with", "") and getattr(e, "correlation", 0.0)]
    if tied:
        problems.append(
            "Sobol' indices need independent inputs, and a correlation is "
            "stated for " + "; ".join(f"{e.target} with {e.correlated_with}"
                                      for e in tied) +
            ". Remove it, or ask the uncertainty study, which samples "
            "correlated inputs.")
    try:
        count = int(runner.study.samples)
        seed = int(runner.study.schedule.get("uncertainty_seed", 20260901))
        if seed != float(runner.study.schedule.get("uncertainty_seed", 20260901)):
            problems.append("uncertainty_seed must be an integer.")
        if (count != float(runner.study.samples) or count < 2
                or count & (count - 1)):
            problems.append(
                f"Sobol' indices need a base sample count that is a power of "
                f"two, at least 2 (the balance of Sobol' points), not "
                f"{runner.study.samples!r}; the study then makes count x "
                f"(inputs + 2) runs.")
    except (TypeError, ValueError, OverflowError):
        count, seed = 0, 20260901
        problems.append("Sample count and uncertainty_seed must be finite integers.")
    if problems:
        return StudyResult("sobol", [], problems,
                           {"status": "invalid", "problems": problems})

    import warnings
    import numpy as np
    from scipy.stats import sobol_indices

    width = len(entries)
    a, b, ab = _sobol_designs(entries, count, seed)
    jobs = [(f"A {i + 1}", draw) for i, draw in enumerate(a)]
    jobs += [(f"B {i + 1}", draw) for i, draw in enumerate(b)]
    for column, rows in enumerate(ab):
        name = targets[column].split(".")[-1]
        jobs += [(f"AB {name} {i + 1}", draw) for i, draw in enumerate(rows)]
    total = len(jobs)
    runner.say(f"Sobol' indices: {count} base points, {total} runs")
    runner.trials(jobs)

    summary = [f"Sobol' indices of {width} independent input"
               f"{'s' if width > 1 else ''}: {count} base points, {total} "
               f"requested runs (count x (inputs + 2)); seed {seed}."]
    reports = []
    regions = runner.regions()
    for goal in runner.study.goals:
        values, invalid = [], []
        for run in runner.runs:
            value, problem = _uncertainty_value(
                run, goal, regions, runner.study.schedule)
            if problem:
                invalid.append({"trial": run.label, "reason": problem})
            else:
                values.append(value)
        report = {"goal": goal.id, "quantity": goal.quantity,
                  "requested": total, "valid": len(values),
                  "invalid": invalid,
                  "not_returned": max(total - len(runner.runs), 0),
                  "base_samples": count, "status": "incomplete",
                  "indices": None}
        reports.append(report)
        label = goal.ask or goal.quantity
        if len(values) != total or invalid or len(runner.runs) != total:
            summary.append(f"{label}: {len(values)}/{total} complete finite "
                           "trials. Indices withheld: a missing or failed run "
                           "leaves its design row without an answer.")
            if invalid:
                summary.append(f"   first unusable trial: {invalid[0]['trial']}: "
                               f"{invalid[0]['reason']}.")
            continue
        f_a = np.array([values[:count]], dtype=float)
        f_b = np.array([values[count:2 * count]], dtype=float)
        f_ab = np.array([[values[(2 + j) * count:(3 + j) * count]]
                         for j in range(width)], dtype=float)
        if float(np.var(np.concatenate([f_a, f_b], axis=1))) == 0.0:
            report["status"] = "complete"
            report["indices"] = []
            summary.append(f"{label}: the answer did not move across the "
                           "sample, so there is no variance to share out and "
                           "no index.")
            continue
        result = sobol_indices(func={"f_A": f_a, "f_B": f_b, "f_AB": f_ab},
                               n=count)
        first = np.atleast_1d(np.asarray(result.first_order, dtype=float)).ravel()
        whole = np.atleast_1d(np.asarray(result.total_order, dtype=float)).ravel()
        # scipy's bootstrap draws from numpy's global generator; it is seeded
        # here and put back as it was, so the intervals repeat with the seed
        # and nothing else in the process sees a changed stream.
        state = np.random.get_state()
        try:
            np.random.seed(seed % (2 ** 32))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                boot = result.bootstrap(confidence_level=INTERVAL_LEVEL,
                                        n_resamples=SOBOL_RESAMPLES)
        finally:
            np.random.set_state(state)

        def ends(interval, index):
            low = np.atleast_1d(np.asarray(interval.low, dtype=float)).ravel()
            high = np.atleast_1d(np.asarray(interval.high, dtype=float)).ravel()
            pair = [float(low[index]), float(high[index])]
            return pair if all(math.isfinite(v) for v in pair) else None

        rows = []
        for index, entry in enumerate(entries):
            rows.append({
                "input": entry.target,
                "first_order": float(first[index]),
                "first_order_interval": ends(
                    boot.first_order.confidence_interval, index),
                "total_order": float(whole[index]),
                "total_order_interval": ends(
                    boot.total_order.confidence_interval, index)})
        report["status"] = "complete"
        report["indices"] = rows
        report["interval_level"] = INTERVAL_LEVEL
        summary.append(f"{label}: share of its variance, first-order (alone) "
                       f"and total (with every interaction), "
                       f"{int(INTERVAL_LEVEL * 100)}% bootstrap intervals:")
        for row in sorted(rows, key=lambda r: r["total_order"], reverse=True):
            def text(value, interval):
                if interval is None:
                    return f"{value:.3g} (no interval)"
                return f"{value:.3g} [{interval[0]:.3g}, {interval[1]:.3g}]"
            summary.append(f"   {row['input']}: first {text(row['first_order'], row['first_order_interval'])}, "
                           f"total {text(row['total_order'], row['total_order_interval'])}")
    summary.append(
        "Estimated by scipy.stats.sobol_indices (Saltelli et al. 2010) on "
        "these runs, with scipy's bootstrap (BCa, "
        f"{SOBOL_RESAMPLES} resamples) for the intervals: they describe the "
        "sampling error of the indices, not model or numerical error. Inputs "
        "are independent by requirement; an index a little below zero is "
        "sampling noise around zero.")
    answer = {"status": ("complete" if reports and all(r["status"] == "complete"
                                                      for r in reports)
                         else "incomplete"),
              "requested": total, "base_samples": count, "seed": seed,
              "goals": reports}
    return StudyResult("sobol", runner.runs, summary, answer)


def _bound(runner):
    entries = runner.study.vary
    if not entries:
        return StudyResult("bound", [], ["Nothing to vary, so nothing to bound."])
    corners = [[]]
    for entry in entries:
        low, high = bounds_for(entry)
        corners = [c + [v] for c in corners for v in (low, high)]
    runner.trials([
        (", ".join(f"{e.target.split('.')[-1]}={v:g}"
                   for e, v in zip(entries, chosen)),
         dict(zip((e.target for e in entries), chosen)))
        for chosen in corners])
    summary = [f"{len(corners)} corners of the input ranges."]
    for goal in runner.study.goals:
        values = [(goal_value(r.result, goal, runner.regions()), r.label)
                  for r in runner.runs if r.ok()]
        values = [(v, l) for v, l in values if v is not None]
        if values:
            worst = max(values)
            summary.append(f"{goal.quantity}: worst {worst[0]:.6g} at "
                           f"{worst[1]}.")
    summary.append("Corners only. A worst case inside the box would be missed.")
    return StudyResult("bound", runner.runs, summary)


def _event(runner):
    run = runner.trial("the run")
    summary = []
    if not run.ok():
        return StudyResult("event", runner.runs, ["The run did not finish."])
    for goal in runner.study.goals:
        crit = goal_criterion(goal)
        if crit is None:
            summary.append(f"{goal.quantity}: no limit was set, so there is "
                           f"nothing to cross.")
            continue
        try:
            found = crossing(run.result, goal, crit, runner.regions())
        except ValueError as error:
            summary.append(f"{crit.label}: no limit verdict: {error}.")
            continue
        if found is None:
            summary.append(f"{crit.label}: no crossing in the recorded samples "
                           f"through {run.result.t[-1]:g} s. Refine the recording "
                           "and integration steps to check short excursions.")
        else:
            summary.append(f"{crit.label}: crossed at t = {found[0]:g} s "
                           f"in {found[1]}.")
    return StudyResult("event", runner.runs, summary)


def _lifetime(runner):
    result = _event(runner)
    result.study_type = "lifetime"
    run = result.best()
    if run and run.ok():
        result.summary.insert(0, f"Followed for {run.result.t[-1]:g} s.")
    result.summary.append("A limit not reached inside the run is not a "
                          "lifetime - extend the clock before quoting one.")
    return result


def _steady_state(runner):
    run = runner.trial("to equilibrium")
    summary = []
    if run.ok():
        for goal in runner.study.goals:
            for region in goal.where or runner.regions():
                name = goal_signal(run.result, goal, region)
                if name is None:
                    continue
                _times, series = answered(run.result, name)
                if len(series) < 3:
                    continue
                last, previous = series[-1], series[-2]
                drift = abs(last - previous)
                scale = max(abs(last), 1e-30)
                settled = drift / scale < 1e-4
                summary.append(
                    f"{goal.quantity} in {region}: {last:.6g}, "
                    f"{'settled' if settled else 'still moving'} "
                    f"({drift:.3g} over the last sample).")
        summary.append("Run forward until it stops changing, rather than "
                       "solved for directly - so a slow drift can look "
                       "settled. Lengthen the clock if it matters.")
    return StudyResult("steady_state", runner.runs, summary)


def _design_point(runner):
    entries = runner.study.vary
    goal = runner.study.goals[0] if runner.study.goals else None
    crit = goal_criterion(goal)
    if not entries or goal is None or crit is None:
        return StudyResult("design_point", [], [
            "This needs one thing to vary and a goal with a limit on it."])
    entry = entries[0]
    low, high = bounds_for(entry)
    target = crit.value
    points = []
    for value in (low, high):
        run = runner.trial(f"{entry.target.split('.')[-1]}={value:g}",
                           {entry.target: value})
        if run.ok():
            got = goal_value(run.result, goal, runner.regions(), how="max")
            if got is not None:
                points.append((value, got))
    summary = []
    answer = None
    for _ in range(12):
        if len(points) < 2 or runner.stopped():
            break
        (x0, y0), (x1, y1) = points[-2], points[-1]
        if abs(y1 - y0) < 1e-12:
            break
        nxt = x1 + (target - y1) * (x1 - x0) / (y1 - y0)
        nxt = max(min(nxt, max(low, high)), min(low, high))
        if any(abs(nxt - x) < 1e-9 for x, _ in points):
            break
        run = runner.trial(f"{entry.target.split('.')[-1]}={nxt:g}",
                           {entry.target: nxt})
        if not run.ok():
            break
        got = goal_value(run.result, goal, runner.regions(), how="max")
        if got is None:
            break
        points.append((nxt, got))
        if abs(got - target) <= abs(target) * 1e-4:
            answer = nxt
            break
    if answer is not None:
        summary.append(f"{entry.target} = {answer:.6g} puts {goal.quantity} "
                       f"at the limit of {target:g}.")
    else:
        summary.append("No value inside the range put it exactly at the limit; "
                       "the runs below bracket it.")
    summary.append("A secant search, so it wants a response that moves "
                   "monotonically with the thing being varied.")
    return StudyResult("design_point", runner.runs, summary, answer)


def _compare(runner):
    entries = runner.study.vary
    if not entries:
        return StudyResult("compare", [], ["Nothing varies, so there is "
                                           "nothing to compare."])
    for entry in entries:
        low, high = bounds_for(entry)
        name = entry.target.split(".")[-1]
        runner.trial(f"A: {name}={low:g}", {entry.target: low})
        runner.trial(f"B: {name}={high:g}", {entry.target: high})
    summary = []
    for goal in runner.study.goals:
        pairs = [(r.label, goal_value(r.result, goal, runner.regions()))
                 for r in runner.runs if r.ok()]
        pairs = [(l, v) for l, v in pairs if v is not None]
        for index in range(0, len(pairs) - 1, 2):
            (la, va), (lb, vb) = pairs[index], pairs[index + 1]
            change = vb - va
            relative = change / va * 100.0 if va else float("nan")
            summary.append(f"{goal.quantity}: {la} -> {va:.6g}, "
                           f"{lb} -> {vb:.6g}  ({change:+.4g}, "
                           f"{relative:+.2f}%)")
    summary.append("A difference is not a significant difference: with a Monte "
                   "Carlo engine in the model, check it against the noise.")
    return StudyResult("compare", runner.runs, summary)


def _screen(runner):
    goal = runner.study.goals[0] if runner.study.goals else None
    base = runner.trial("everything on")
    if not base.ok() or goal is None:
        return StudyResult("screen", runner.runs,
                           ["The baseline run did not produce an answer."])
    reference = goal_value(base.result, goal, runner.regions())
    ranked = []
    for domain in list(runner.study.domains):
        if runner.stopped():
            break
        label = domain.capability

        def drop(trial, capability=domain.capability):
            trial.domains = [d for d in trial.domains
                             if d.capability != capability]

        run = runner.trial(f"without {label}", mutate=drop)
        if not run.ok():
            ranked.append((float("inf"), label, "the model will not run "
                                                "without it"))
            continue
        without = goal_value(run.result, goal, runner.regions())
        if without is None or reference is None:
            continue
        change = without - reference
        share = abs(change) / max(abs(reference), 1e-30) * 100.0
        ranked.append((abs(change), label,
                       f"{change:+.6g} ({share:.2f}%)"))
    ranked.sort(reverse=True)
    summary = [f"Baseline {goal.quantity} = {reference:.6g}. "
               f"Leaving each phenomenon out:"]
    for _size, label, text in ranked:
        summary.append(f"   {label}: {text}")
    keep = [l for size, l, _t in ranked if size > abs(reference) * 0.01]
    summary.append("Worth keeping (moves it by more than 1%): "
                   + (", ".join(keep) if keep else "none of them"))
    return StudyResult("screen", runner.runs, summary)


def _calibrate(runner):
    entries = [e for e in runner.study.vary]
    data = [h for h in runner.study.have if h.kind == "measurement" and h.path]
    if not entries or not data:
        return StudyResult("calibrate", [], [
            "This needs parameters free to move and a measurement file to "
            "match. Add both on the earlier steps."])
    measured = _read_measurements(data[0].path)
    if not measured:
        return StudyResult("calibrate", [], [
            f"Could not read measurements from {os.path.basename(data[0].path)}."])

    def residual(assignments):
        run = runner.trial("fit " + ", ".join(f"{k.split('.')[-1]}={v:.4g}"
                                              for k, v in assignments.items()),
                           assignments)
        if not run.ok():
            return float("inf")
        total = 0.0
        for time, value in measured:
            name = series_for(run.result, data[0].quantity, data[0].where)
            if name is None:
                return float("inf")
            try:
                total += (run.result.at(name, time) - value) ** 2
            except Exception:
                return float("inf")
        return total

    current = {}
    for entry in entries:
        low, high = bounds_for(entry)
        current[entry.target] = 0.5 * (low + high)
    best = residual(current)
    for _sweep in range(3):
        for entry in entries:
            if runner.stopped():
                break
            low, high = bounds_for(entry)
            step = (high - low) / 4.0
            for direction in (1, -1):
                trial = dict(current)
                trial[entry.target] = min(max(current[entry.target]
                                              + direction * step, low), high)
                value = residual(trial)
                if value < best:
                    best, current = value, trial
    summary = [f"Best fit residual {best:.6g}:"]
    for target, value in current.items():
        summary.append(f"   {target} = {value:.6g}")
    summary.append("Coordinate descent from the middle of each range - a local "
                   "fit, and it does not report a confidence interval.")
    return StudyResult("calibrate", runner.runs, summary, current)


def _read_measurements(path):
    """(time, value) pairs from a two-column CSV, header optional."""
    out = []
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                bits = line.replace(",", " ").split()
                if len(bits) < 2:
                    continue
                try:
                    out.append((float(bits[0]), float(bits[1])))
                except ValueError:
                    continue
    except OSError:
        return []
    return out


def _optimise(runner):
    entries = runner.study.vary
    goal = runner.study.goals[0] if runner.study.goals else None
    if not entries or goal is None:
        return StudyResult("optimise", [], [
            "This needs something to vary and a goal to minimise."])
    crit = goal_criterion(goal)

    # A design that breaks the constraint is not an answer, but it is not
    # featureless either: one that misses by a little is nearer an answer than
    # one that misses by a lot. Ranking infeasible points behind every feasible
    # one, and among themselves by how badly they miss, is what lets a search
    # that starts outside the allowed region walk into it. Returning a flat
    # infinity - which is what this did - leaves it with nowhere to go, and it
    # reports that nothing satisfies the constraint while standing next to
    # points that do.
    #
    # The rank is a pair rather than a big number on purpose. Adding a penalty
    # to a sentinel like 1e300 does nothing at all: the violation lands below
    # the last bit of that exponent, every infeasible design scores exactly the
    # same, and the search is back to the flat landscape this is here to avoid.
    #
    #     (0, value)   a design that meets the constraint, best value first
    #     (1, missed)  one that does not, least missed first
    #     (2, 0)       a run that produced no answer to judge
    FEASIBLE, MISSED, NO_ANSWER = 0, 1, 2

    def score(assignments):
        run = runner.trial("try " + ", ".join(f"{k.split('.')[-1]}={v:.4g}"
                                              for k, v in assignments.items()),
                           assignments)
        if not run.ok():
            return (NO_ANSWER, 0.0), None
        value = goal_value(run.result, goal, runner.regions(), how="max")
        if value is None:
            return (NO_ANSWER, 0.0), None
        if crit is not None:
            over = (value - crit.value if crit.compare == "max"
                    else crit.value - value)
            if over > 0:
                return (MISSED, over), value
        return (FEASIBLE, value), value

    # A compass search: try a step each way in every direction, and when a
    # whole round of that finds nothing, halve the step and look closer. The
    # halving is the part that was missing. With a step fixed at a quarter of
    # the range the search could only ever land on five points per direction,
    # so "the best design" came back rounded to a quarter of whatever range had
    # been typed in, and three sweeps could not improve on it however long they
    # ran.
    spans = {e.target: bounds_for(e) for e in entries}
    steps = {t: (high - low) / 4.0 for t, (low, high) in spans.items()}
    finest = {t: (high - low) / 512.0 for t, (low, high) in spans.items()}
    current = {t: 0.5 * (low + high) for t, (low, high) in spans.items()}
    best, best_value = score(current)
    budget = max(int(getattr(runner.study, "samples", 0) or 60), 20)

    while budget > 0 and not runner.stopped():
        improved = False
        for entry in entries:
            if runner.stopped() or budget <= 0:
                break
            low, high = spans[entry.target]
            for direction in (1, -1):
                moved = min(max(current[entry.target]
                                + direction * steps[entry.target], low), high)
                if moved == current[entry.target]:
                    continue            # already against that end of the range
                trial = dict(current)
                trial[entry.target] = moved
                rank, value = score(trial)
                budget -= 1
                if rank < best:
                    best, best_value, current, improved = (rank, value,
                                                           trial, True)
                    break               # keep going the way that worked
        if improved:
            continue
        # Nothing at this scale helped, so the answer is somewhere between the
        # steps rather than a step away.
        if all(steps[t] <= finest[t] for t in steps):
            break
        for target in steps:
            steps[target] = max(steps[target] * 0.5, finest[target])

    if best[0] == FEASIBLE:
        summary = [f"Best {goal.quantity} found: {best_value:.6g}"]
    elif best[0] == MISSED:
        summary = [f"Nothing inside the ranges satisfied the constraint. The "
                   f"closest reached {best_value:.6g}, missing it by "
                   f"{best[1]:.4g}, at:"]
    else:
        summary = ["No run inside the ranges produced an answer at all."]
    for target, value in current.items():
        summary.append(f"   {target} = {value:.6g}")
    resolved = max((steps[t] / (spans[t][1] - spans[t][0])
                    for t in steps if spans[t][1] > spans[t][0]), default=0.0)
    summary.append(f"Compass search, refined to about {resolved * 100:.2g}% of "
                   f"each range in {len(runner.runs)} runs. It is a local "
                   f"optimum and does not know it - widen the ranges or start "
                   f"elsewhere to check.")
    return StudyResult("optimise", runner.runs, summary, current)


def _noise_reading(result, goal, regions):
    """The engine-reported statistical spread on a goal's number, and the form
    it was read in: (spread, "quantity@body"), (spread, "quantity") or
    (None, None).

    Worst over the bodies the goal names rather than the one the goal's value
    happened to come from: the goal reduces several bodies to one figure, and
    the honest spread on that figure is the largest of theirs.

    An engine that reports one number for the whole model keeps it under the
    quantity's own name, with no body (g4system.py's reading of a
    monte_carlo_std_dev that is not per region - OpenMC's k_eff). Read when no
    per-body spread is found, so that a study does not say no trial reported
    an error while every trial did (stage B5, P-2b).
    """
    noise = getattr(result, "noise", {}) or {}
    spreads = []
    for region in (goal.where or list(regions or [])):
        value = noise.get(f"{goal.quantity}@{region}")
        if value is not None and math.isfinite(value):
            spreads.append(abs(value))
    if spreads:
        return max(spreads), "quantity@body"
    value = noise.get(goal.quantity)
    if value is not None and math.isfinite(value):
        return abs(value), "quantity"
    return None, None


def _noise_for(result, goal, regions):
    """The engine-reported statistical spread on a goal's number, if any
    (`_noise_reading`, without the form)."""
    return _noise_reading(result, goal, regions)[0]


def _parametric_spread(runner, goals, regions, uncertain, samples, seed):
    """How far the answer moves when the uncertain inputs are sampled.

    Run at the study's own settings, so this measures the inputs alone and
    nothing else: sampling on a coarse mesh would mix the two error sources
    back together, which is exactly what keeping them apart is for.

    Reported as a sample standard deviation, which is a description of the
    sampled outputs and not a confidence interval - the same caveat the
    `uncertainty` study type carries, and for the same reason.
    """
    rng = random.Random(seed)
    draws = latin_hypercube(uncertain, samples, rng)
    draws, refused = induce_correlation(draws, uncertain, rng)
    runner.say(f"sampling {samples} draws of "
               f"{len(uncertain)} uncertain input"
               f"{'s' if len(uncertain) > 1 else ''}")
    runs = runner.trials([(f"sample {i + 1}", draw)
                          for i, draw in enumerate(draws)])
    spreads, problems = {}, []
    if refused:
        problems.append("Correlations were asked for and not applied, so the "
                        "parametric spread below is for independent inputs: "
                        + refused)
    for index, goal in enumerate(goals):
        values = [goal_value(r.result, goal, regions) for r in runs if r.ok()]
        values = [v for v in values if v is not None and math.isfinite(v)]
        if len(values) != samples:
            problems.append(
                f"{goal.quantity}: {len(values)} of {samples} samples came "
                f"back usable, so no parametric spread is claimed - missing "
                f"trials bias a distribution rather than widening it")
            continue
        spreads[index] = statistics.stdev(values)
    return spreads, problems


def _reproducible(runner, goals, regions):
    """Does stopping halfway and continuing give the same answer?

    Run the study as written, then run it again in two halves through a
    restart record that has been through JSON - which is what actually happens
    when somebody stops a long run and picks it up tomorrow. The two are
    compared on the goals themselves.

    This is the "reproducible results" half of qualification, and it is a
    measurement rather than a promise. What it catches is state that lives
    somewhere the record does not reach: a buffer, a counter, a seed an engine
    advances itself. Each of those produces an answer that is right every time
    you run it start to finish and wrong the first time somebody does not.

    Returns (worst relative difference, per-goal detail, problems).
    """
    schedule = dict(runner.study.schedule)
    t0 = float(schedule.get("t_start", 0.0))
    t1 = float(schedule.get("t_end", 0.0))
    if not (t1 > t0):
        return None, {}, ["the clock does not advance, so there is nothing "
                          "to stop halfway through"]
    middle = t0 + 0.5 * (t1 - t0)
    step = float(schedule.get("dt", 0.0) or 0.0)
    if step > 0:
        # Land the split on a macro boundary. A restart record is written at
        # an accepted step, and asking for one between two of them is asking
        # the run to stop somewhere it never was.
        steps = max(1, round((middle - t0) / step))
        middle = t0 + steps * step
    if not (t0 < middle < t1):
        return None, {}, ["this run is one macro step long, so it cannot be "
                          "split into two"]

    whole = runner.trial("uninterrupted")
    if not whole.ok():
        return None, {}, [f"the uninterrupted run failed: {whole.error}"]

    first = _copy(runner.study)
    first.schedule["t_end"] = middle
    try:
        plan = g4compile.compile_study(first, runner.spec, runner.runtime)
        if not plan.ready():
            return None, {}, ["the first half did not compile: "
                              + "; ".join(plan.problems)]
        opening = plan.run(log=None, cancel=runner._cancel)
        record = json.loads(json.dumps(opening.restart))
        second = _copy(runner.study)
        plan = g4compile.compile_study(second, runner.spec, runner.runtime)
        if not plan.ready():
            return None, {}, ["the continuation did not compile: "
                              + "; ".join(plan.problems)]
        resumed = plan.run(log=None, cancel=runner._cancel, resume=record)
    except Exception as e:
        return None, {}, [f"the split run failed: {type(e).__name__}: {e}"]

    worst, detail = 0.0, {}
    for goal in goals:
        a = goal_value(whole.result, goal, regions)
        b = goal_value(resumed, goal, regions)
        if a is None or b is None:
            continue
        scale = max(abs(a), 1e-30)
        difference = abs(a - b) / scale
        detail[goal.quantity] = difference
        worst = max(worst, difference)
    if not detail:
        return None, {}, ["neither run reported the goal, so they cannot be "
                          "compared"]
    return worst, detail, []


def _converge(runner):
    """
    Run the same study at several resolutions and say what the answer is worth.

    Every other executor here answers a question about the physics. This one
    answers the question that comes after any of them: how much of that number
    is the model, and how much is the mesh, the step and the coupling loop
    that were used to get it.

    Each `vary` entry naming one of the app's own discretisation settings
    becomes a refinement ladder - the values are levels, coarse to fine, and
    `g4qualify` knows which way each setting runs and what order to expect
    from it. The ladders are run **one at a time from the study's own
    baseline**, not as a combined grid: three knobs of three levels is nine
    runs this way and twenty-seven the other, and the separate bands are what
    say *which* knob is the one still costing accuracy. That is the number a
    user acts on.

    Nothing here refines anything by itself. A study says which settings to
    walk and over what, because only its author knows which of them the answer
    is allowed to depend on - a coupling tolerance that has to stay loose for
    an engine that costs an hour a call is a constraint on the study, not a
    defect in it.
    """
    import g4qualify

    # Two kinds of `vary` entry mean two different things here, and telling
    # them apart is the whole design. A list of levels on a discretisation
    # setting is a refinement ladder. A distribution on a physical input is an
    # uncertain parameter, and refining a mesh does nothing about it - so it is
    # sampled instead, and reported as its own term beside the mesh band.
    entries = [e for e in runner.study.vary if e.kind == "list"]
    uncertain = [e for e in runner.study.vary
                 if e.kind in ("normal", "uniform")]
    knobs, refused = [], []
    for entry in entries:
        levels = [v for v in entry.values if isinstance(v, (int, float))]
        if len(levels) < 3:
            refused.append(f"{entry.target}: a ladder needs three levels to "
                           f"measure an order; this has {len(levels)}")
            continue
        try:
            knob = g4qualify.knob_for(entry.target, levels)
        except ValueError as e:
            refused.append(str(e))
            continue
        if knob is None:
            refused.append(f"{entry.target} is not a discretisation setting, "
                           f"so refining it is a parameter sweep rather than "
                           f"a convergence check - use a map for that")
            continue
        # The study's own level has to be one of the ladder's, because the
        # ladders are combined by adding each one's correction to the answer
        # the study itself gives. A correction is `extrapolated - the value at
        # the setting you wrote`, and without that value in the ladder there
        # is nothing to measure the correction from - the knobs would each be
        # reporting an answer for a different model.
        own = read_assignment(runner.study, entry.target)
        if own is None:
            refused.append(f"{entry.target}: this study does not set it, so "
                           f"there is nothing to refine around")
            continue
        if not any(abs(float(own) - level) <= 1e-12 * max(1.0, abs(level))
                   for level in knob.levels):
            refused.append(
                f"{entry.target}: the study runs at {float(own):g}, which is "
                f"not one of the levels {', '.join(f'{v:g}' for v in knob.levels)}. "
                f"Include it, so the correction this ladder finds can be "
                f"applied to the answer the study actually gives.")
            continue
        knob.baseline = float(own)
        knobs.append(knob)

    if not knobs:
        return StudyResult("converge", [], (refused or [
            "Nothing to refine. List the levels for a setting like "
            "`schedule.dt` or a method's `nodes` as a 'try these values' "
            "entry, coarse to fine."]))

    goals = runner.study.goals
    if not goals:
        return StudyResult("converge", [], ["No goal, so there is no number "
                                            "whose convergence could be checked."])

    regions = runner.regions()
    ladders = {}                      # (goal index, knob) -> values
    cost = {}                         # knob -> [seconds per level]
    size = {}                         # knob -> [what each level divided]
    unsized = {}                      # space knob -> [levels with no size]
    made = {}                         # engine's space knob -> [h of the mesh made]
    noise = {}                        # goal index -> engine-reported spread
    balances = {}                     # signal -> worst residual seen anywhere
    for knob in knobs:
        runner.say(f"refining {knob.describe()}")
        for level in knob.ordered():
            if runner.stopped():
                break
            label = f"{knob.label} = {level:g}"
            run = runner.trial(label, {knob.target: level})
            if not run.ok():
                continue
            cost.setdefault(knob.target, []).append(
                float(getattr(run.result, "wall_time", 0.0) or 0.0))
            measured = _size_of(run.result, knob, runner.study)
            if measured is None:
                unsized.setdefault(knob.target, []).append(level)
            size.setdefault(knob.target, []).append(measured)
            if knob.refines_space() and knob.target.startswith("engines."):
                made.setdefault(knob.target, []).append(
                    _h_of(run.result, knob, runner.study))
            for signal, worst in getattr(run.result, "balances", {}).items():
                balances[signal] = max(balances.get(signal, 0.0), worst)
            for index, goal in enumerate(goals):
                value = goal_value(run.result, goal, regions)
                if value is None:
                    continue
                ladders.setdefault((index, knob.target), []).append(value)
                # The engine's own error bar on the same number, taken at the
                # finest level it was reported for - refining the mesh under a
                # Monte Carlo answer does not make its histories any less
                # noisy, so the term stands whatever the ladder says.
                reported = _noise_for(run.result, goal, regions)
                if reported is not None:
                    noise[index] = reported

    # And what the *inputs* are worth, which no amount of refining touches.
    # Sampled at the study's own settings so the two error sources stay apart:
    # sampling on a coarse mesh would mix them back together, which is exactly
    # what separating them is for.
    parametric, sampling_problems = {}, []
    if uncertain:
        try:
            samples = max(int(runner.study.samples), 2)
            seed = int(runner.study.schedule.get("uncertainty_seed", 20260901))
        except (TypeError, ValueError, OverflowError):
            samples, seed = 0, 20260901
            sampling_problems.append(
                "Sample count and uncertainty_seed must be finite integers, "
                "so no parametric spread was measured.")
        if samples >= 2 and not runner.stopped():
            parametric, sampling_problems = _parametric_spread(
                runner, goals, regions, uncertain, samples, seed)

    # And whether stopping halfway and continuing gives the same answer, which
    # is the other half of what a qualified result claims. Off unless the study
    # asks, because it costs two more runs and a long one is a long one twice.
    restart_worst, restart_detail, restart_problems = None, {}, []
    if runner.study.schedule.get("check_restart") and not runner.stopped():
        restart_worst, restart_detail, restart_problems = _reproducible(
            runner, goals, regions)

    # Compiled once rather than per goal: the assumptions, and which bodies
    # are divided into cells, are properties of the study's methods and not of
    # which number you are asking them for.
    assumptions, bodies_in_cells = _study_facts(runner)
    estimates = []
    for index, goal in enumerate(goals):
        estimate = g4qualify.Estimate(goal.quantity, None,
                                      goal_body(_last_good(runner), goal, regions))
        estimate.incomplete_ladders = list(refused)
        estimate.restart_required = bool(runner.study.schedule.get("check_restart"))
        at_baseline, corrections = None, []
        for knob in knobs:
            values = ladders.get((index, knob.target)) or []
            if len(values) != len(knob.levels):
                failure = (
                    f"{knob.label}: only {len(values)} of {len(knob.levels)} "
                    f"levels produced a number, so no order was measured")
                estimate.notes.append(failure)
                estimate.incomplete_ladders.append(failure)
                continue
            # The floor is the solver's own relative tolerance on this
            # answer. Two levels that agree to inside it agree, and an order
            # measured on the difference between them is arithmetic on the
            # integrator's rounding rather than a fact about the mesh.
            rtol = float(runner.study.schedule.get("rtol", 1e-6) or 1e-6)
            floor = rtol * max(abs(v) for v in values)
            blind = unsized.get(knob.target)
            # An engine's mesh is what its mesher made, not what it was asked
            # for: the ladder's h is measured off the meshes where every level
            # recorded one (stage 7, milestone 2's review, H1). The app's own
            # nodes and cells make the count they are asked for, so their h is
            # the level's.
            hs = made.get(knob.target)
            measured_h = (hs if hs and len(hs) == len(values)
                          and all(h is not None for h in hs) else None)
            ladder = g4qualify.Ladder(knob, values, goal.quantity,
                                      costs=cost.get(knob.target),
                                      sizes=None if blind else size.get(knob.target),
                                      floor=floor, h=measured_h)
            if blind:
                # A space knob whose runs recorded nothing it divided: its
                # levels' sizes are not known, and the space is not called
                # refined on its word (stage 7, Gate on milestone 2).
                ladder.sized = False
                estimate.notes.append(
                    f"{knob.label}: no run at "
                    f"{', '.join(f'{v:g}' for v in blind)} recorded a mesh or "
                    f"an unknown it divided, so the levels' sizes are not "
                    f"known, the order is on the sizes asked, and the space "
                    f"is not called refined")
            # The study's own value: the knob's baseline is always one of its
            # levels (refused above otherwise), and every level ran, so it is
            # here. A ladder not asymptotic carries its distance from the
            # finest in its band (Gate's option (i), found by doing H1).
            here = dict(zip(knob.ordered(), values)).get(knob.baseline)
            ladder.unit = goal_unit(goal)
            ladder.carry_to(here)
            estimate.add_ladder(ladder)
            if here is None:
                continue
            # Every ladder passes through the study's own settings, so they
            # all report the same number there - and that is the one the study
            # would have given on its own. Each knob then contributes what
            # refining *it* alone would have moved that number by, and the
            # corrections add, which is exactly true while the errors are
            # separable and is the standard one-at-a-time decomposition.
            at_baseline = here if at_baseline is None else at_baseline
            answer = ladder.answer()
            if answer is not None and ladder.asymptotic():
                corrections.append(answer - here)
        if at_baseline is not None:
            estimate.value = at_baseline + math.fsum(corrections)
        estimate.statistical = noise.get(index)
        estimate.parametric = parametric.get(index)
        estimate.omitted = assumptions
        estimate.bodies_in_cells = (None if bodies_in_cells is None
                                    else list(bodies_in_cells))
        estimate.balances = dict(balances)
        estimate.restart_difference = restart_detail.get(goal.quantity)
        estimates.append(estimate)

    parts = [f"{len(knobs)} refinement ladder"
             f"{'s' if len(knobs) > 1 else ''}"]
    if uncertain:
        parts.append(f"{len(uncertain)} sampled input"
                     f"{'s' if len(uncertain) > 1 else ''}")
    if restart_worst is not None:
        parts.append("a restart check")
    summary = [f"{len(runner.runs)} runs: " + ", ".join(parts) + "."]
    for estimate in estimates:
        summary.append(estimate.describe())
        for ladder in estimate.ladders:
            summary.append("  " + ladder.describe())
            price = ladder.next_level_cost()
            if price is not None and ladder.costs and ladder.costs[-1] > 0:
                exponent = ladder.cost_exponent()
                summary.append(
                    f"    the finest level took {ladder.costs[-1]:.3g} s; "
                    + (f"time grows as h^{-exponent:+.2f} against the meshes "
                       f"made, so a mesh of half the finest's h would cost "
                       f"about {price:.3g} s" if ladder.h_measured else
                       f"time grows as h^{-exponent:+.2f}, so halving it again "
                       f"would cost about {price:.3g} s"))
        for note in estimate.notes:
            summary.append("  " + note)
    summary.extend(refused)
    summary.extend(sampling_problems)
    summary.extend(restart_problems)
    if restart_worst is not None:
        summary.append(
            f"Stopped at the halfway macro boundary, written to a restart "
            f"record and continued: the goals agreed with the uninterrupted "
            f"run to {restart_worst:.3g} relative.")
    if estimates and estimates[0].omitted:
        summary.append("Assumptions this answer rests on, which no amount of "
                       "refinement touches:")
        summary.extend("  " + note for note in estimates[0].omitted)

    result = StudyResult("converge", runner.runs, summary,
                         answer=estimates[0].value if estimates else None)
    result.estimates = estimates
    return result


def _last_good(runner):
    for run in reversed(runner.runs):
        if run.ok():
            return run.result
    return None


def _study_facts(runner):
    """What this study's methods take for granted, and what they divide.

    Read off a compiled plan rather than the catalog, because a method states
    only the limits that apply to *this* study - and it is the difference
    between the two lists that makes them worth reading at all.

    The second answer is every (quantity, body, cells) the model solves on
    cells of a body: an empty list when nothing is divided, and `None` when
    that cannot be said - the plan did not compile, or a solver outside the
    app is in the loop, keeping a discretisation of its own that the model
    cannot see into.
    """
    try:
        plan = g4compile.compile_study(_copy(runner.study), runner.spec,
                                       runner.runtime)
    except Exception:
        return [], None
    notes = list(plan.notes)
    coupled = getattr(plan, "coupled", None)
    if coupled is None or not hasattr(coupled, "bodies_in_cells"):
        return notes, None
    import g4engine
    blocks = getattr(getattr(plan, "model", None), "blocks", None) or {}
    meshed = []
    for block in blocks.values():
        if not isinstance(block, g4engine.EngineBlock):
            continue
        adapter = getattr(block, "adapter", None)
        # An engine that meshes the app's own geometry divides its bodies
        # where this can see it - the mesh is made from the study, and a
        # converge ladder can refine it (stage 7); one that keeps a
        # discretisation of its own cannot be seen into.
        if adapter is None or not adapter.makes_meshes():
            return notes, None
        meshed += [(quantity, region, "a mesh of")
                   for quantity in (adapter.mesh_outputs() or adapter.produces())
                   for region in block.regions]
    try:
        return notes, coupled.bodies_in_cells() + meshed
    except Exception:
        return notes, None


def _regression(runner):
    run = runner.trial("the run")
    baseline = next((h for h in runner.study.have if h.kind == "baseline"), None)
    if not run.ok():
        return StudyResult("regression", runner.runs, ["The run did not finish."])
    if baseline is None or not baseline.path:
        path = os.path.join(os.getcwd(), "baseline.json")
        _write_baseline(path, run.result)
        return StudyResult("regression", runner.runs, [
            f"No baseline was given, so one was written to "
            f"{os.path.basename(path)}. Point at it next time to compare."])
    stored = _read_baseline(baseline.path)
    summary = []
    for name, value in sorted(stored.items()):
        if name not in run.result.data:
            summary.append(f"   {name}: gone")
            continue
        now = run.result.final(name)
        if abs(now - value) > abs(value) * 1e-9 + 1e-12:
            summary.append(f"   {name}: {value:.8g} -> {now:.8g} "
                           f"({now - value:+.4g})")
    summary.insert(0, "Nothing moved." if len(summary) == 0
                   else f"{len(summary)} signals differ from the baseline:")
    return StudyResult("regression", runner.runs, summary)


def _knob_meshes(result, knob, study):
    """
    The distinct meshes (by fingerprint) that the engine an `engines.<name>`
    knob names recorded its own fields on - only that engine's: a study with
    a tally mesh of another engine beside it would otherwise count that mesh,
    which the knob does not refine (stage 7, milestone 2's review, H1).
    """
    engine = knob.target.split(".")[1] if knob.target.count(".") >= 1 else ""
    try:
        block = g4compile._ident(_engine_use(study, engine).id)
    except AssignmentError:
        return []
    meshes = {}
    for name, snapshots in (getattr(result, "fields", None) or {}).items():
        if not name.startswith(block + "."):
            continue
        field = snapshots[-1][1] if snapshots else None
        mesh = getattr(field, "mesh", None)
        if mesh is not None:
            meshes.setdefault(mesh.fingerprint(), mesh)
    return list(meshes.values())


def _size_of(result, knob, study):
    """
    How big one level of a ladder was, or None where the run cannot say.

    A knob that divides space is sized by what the run divided, read off the
    run's own structured record and never off a sentence (stage 7;
    Gate on milestone 2): an engine's knob - its mesh size, its cells - by the
    points of the distinct meshes that engine recorded its fields on
    (`_knob_meshes`: each `MeshField` with its `Mesh`, as it came back from
    the worker); a domain's knob - the app's own nodes or cells - by the
    unknowns the model solved, its state variables. A space knob whose run
    recorded neither is None, and the converge study says so by name and does
    not call the space refined: counting the recorded signals, which a mesh
    size does not change, is the defect this replaced. Any other knob keeps
    the count of recorded signals, as it always had.
    """
    if not knob.refines_space():
        return len(getattr(result, "names", ()) or ())
    if knob.target.startswith("engines."):
        meshes = _knob_meshes(result, knob, study)
        return sum(len(mesh.points) for mesh in meshes) if meshes else None
    states = [name for name in (getattr(result, "names", ()) or ())
              if ":" in name]
    return len(states) or None


# The dimension a mesh's cells fill, for its representative size.
_MESH_DIMENSION = {"body": 3, "face": 2}


def _h_of(result, knob, study):
    """
    The representative cell size of the mesh an engine's space knob made, in
    metres, or None where the run recorded no mesh of that engine's.

    h = (the meshes' measure / their cells)^(1/d) - the volume (or area) per
    cell, to the power of one over the dimension the cells fill - which is
    the h the grid convergence procedure takes for an unstructured mesh
    (Celik et al. 2008, the GCI procedure; ASME V&V 20). A mesher does not
    make the size it is asked for: asked to halve the pellet's elements, it
    made meshes 1.73 and 1.94 times finer, and an order computed on the
    halving it was asked for is an order of a refinement that did not happen
    (stage 7, milestone 2's review, H1). Over every mesh of the engine's that
    fills the same dimension - its bodies if it has any, else its faces.
    """
    meshes = _knob_meshes(result, knob, study)
    for support in ("body", "face"):
        chosen = [mesh for mesh in meshes if mesh.support == support]
        if not chosen:
            continue
        cells = sum(len(mesh.cells) for mesh in chosen)
        measure = math.fsum(math.fsum(mesh.measures) for mesh in chosen)
        if cells <= 0 or not measure > 0:
            return None
        return (measure / cells) ** (1.0 / _MESH_DIMENSION[support])
    return None

def _write_baseline(path, result):
    data = {name: result.final(name) for name in result.data}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"format": "g4baseline/1", "final": data}, handle, indent=2)


def _read_baseline(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle).get("final", {})
    except Exception:
        return {}


EXECUTORS = {
    "transient": _transient,
    "map": _map,
    "sensitivity": _sensitivity,
    "uncertainty": _uncertainty,
    "sobol": _sobol,
    "bound": _bound,
    "event": _event,
    "lifetime": _lifetime,
    "steady_state": _steady_state,
    "design_point": _design_point,
    "compare": _compare,
    "screen": _screen,
    "calibrate": _calibrate,
    "optimise": _optimise,
    "regression": _regression,
    "converge": _converge,
}


def run_study(study, spec, runtime=None, log=None, cancel=None):
    """Execute a study of whatever kind it is. Always returns a StudyResult."""
    executor = EXECUTORS.get(study.study_type)
    if executor is None:
        return StudyResult(study.study_type, [], [
            f"No executor for a '{study.study_type}' study."])
    runner = Runner(study, spec, runtime, log, cancel)
    return executor(runner)


def implemented():
    return sorted(EXECUTORS)
