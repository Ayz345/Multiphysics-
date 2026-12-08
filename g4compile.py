"""
g4compile.py - turning a study into something that runs.

The study says what the user wants in terms of intent: these phenomena, by
these methods, in these bodies, with these codes used these ways. This module
turns that into a g4system graph and hands it back, and it is the only place
that knows how the two are related.

Three things get built, in this order:

    the coupled model   every domain the study chose, sharing one state vector
    the engines         every external code, each with its usage mode
    the wiring          one connection per coupling the resolver derived

Nothing here decides anything. The resolver already worked out who owns each
quantity and who needs it; this walks that list and calls `connect`. If a
coupling cannot be made the run does not quietly proceed with a zero - it is
reported, by name, before anything starts.

Why the wiring is uniform
-------------------------
A connection is a connection. An engine feeding a domain, an engine feeding
another engine, a stated constant feeding either - all three are the same call
with different endpoints, because all three were described the same way: a
quantity, an owner, a consumer, a body. That is what makes adding a code a
matter of writing an adapter rather than a matter of editing this file.
"""

import copy
import math

import g4blocks
import g4catalog
import g4domain
import g4engine
import g4follow
import g4motion
import g4molecule
import g4placement
import g4reduce
import g4study
import g4system
from g4system import SystemError

MODULE_VERSION = 5


# ===========================================================================
# The plan
# ===========================================================================

class RunPlan:
    """A study, resolved into something with a `run` method."""

    def __init__(self, study, spec):
        self.study = study
        self.spec = spec
        self.model = None           # g4system.System
        self.coupled = None         # g4domain.CoupledModel
        self.engines = {}           # provider id -> EngineBlock
        self.constants = {}         # port -> value
        self.stated = set()         # domain ids that are a number, not physics
        self.refused_loads = set()  # (quantity, body) a stated load was refused on
        self.problems = []          # things wrong with the study itself
        self.unavailable = []       # things this machine has not got
        self.notes = []             # things worth saying first
        # (quantity, body, rule) -> the block that makes a goal's named number
        # of a field. See `_wire_goal_reductions`.
        self.reductions = {}
        # (domain object, the study's record it was built from), so a refusal
        # made after the model step can still be traced to its record by
        # identity; and what the wiring step refused by object - a `Refusal`
        # each - beside the words in `problems` (stage 7).
        self.made = []
        self.refused = []
        self.by_object = {}         # index in `problems` -> its `Refusal`
        # Whether the wiring step got as far as the goals' numbers of a field:
        # a refusal before it hides what they would have said (stage 7,
        # review 1, F6), and the resolve says so.
        self.goals_reached = False
        self.result = None
        self.runtime_config = None  # configuration used again by study executors

    def wired(self):
        """Whether the study itself is sound, whatever is installed here.

        A study can be correct and still not run, because the solver it names
        lives on another machine. Keeping that separate from a miswiring is
        what lets the app say `install OpenMC` instead of `fix your study`.
        """
        return not self.problems and self.model is not None

    def ready(self):
        return self.wired() and not self.unavailable

    def describe(self):
        lines = []
        if self.coupled is not None:
            lines.append(f"{len(self.coupled.domains)} domains sharing "
                         f"{len(self.coupled.state_names())} state variables")
        for name, block in self.engines.items():
            lines.append(f"{name}: {block.adapter.describe()} ({block.usage})")
            if block.surrogate is not None and block.surrogate.samples:
                lines.append("   " + block.surrogate.report())
        for port, value in sorted(self.constants.items()):
            lines.append(f"{port} held at {value:g}")
        return lines

    def run(self, log=None, cancel=None, resume=None):
        """
        Run the study, optionally continuing one that was stopped.

        `resume` is what a previous `Result.restart` carried out: the state
        vector, the held engine responses, every carried inventory and the
        shared compositions. Passing it makes this run the tail of that one
        rather than a fresh study - which is the difference between resuming
        a burn and starting it again with the clock moved forward.
        """
        if not self.ready():
            raise SystemError("this study cannot run yet: "
                              + "; ".join(self.problems + self.unavailable))
        if isinstance(resume, g4system.Result):
            # A result - live, or saved to disk (g4runfile) - holds what a run
            # gave, not where it got to (stage 7b, M1a; Gate's C2(c)).
            raise SystemError(getattr(resume, "RESUME_REFUSED", None) or (
                "a run's result is not where it got to: resume takes its "
                "restart record (Result.restart)"))
        self.result = self.model.run(log=log, cancel=cancel, resume=resume)
        return self.result

    def restart(self):
        """Where the last run of this plan got to, or None if it has not run."""
        return self.result.restart if self.result is not None else None


# ===========================================================================
# Building it
# ===========================================================================

def compile_study(study, spec, runtime_config=None):
    """
    Assemble a study into a RunPlan. Never raises for a user's mistake - the
    complaint goes in `problems` so the whole list can be shown at once rather
    than one error per attempt.
    """
    plan = RunPlan(study, spec)
    plan.runtime_config = copy.deepcopy(runtime_config)
    try:
        _build(plan, plan.runtime_config)
    except g4system.Unavailable as e:
        plan.unavailable.append(str(e))
    except SystemError as e:
        plan.problems.append(str(e))
    except Exception as e:                      # a bug here, not a user error
        plan.problems.append(f"{type(e).__name__}: {e}")
    return plan


def _build(plan, runtime_config):
    study, spec = plan.study, plan.spec

    model = g4system.System(study.title or "Study")
    model.solver.update(_solver_from(study))
    plan.model = model
    # A materials table entry, or a body's named material, the model refused
    # on reading: the study does not run on matter it could not read (stage
    # 7b, M5a; each said by name).
    refused = list(getattr(spec, "material_refusals", ()) or ())
    plan.problems.extend(refused)
    # The model's beam acts only in SystemSpec.build, the spatial page's model,
    # which a study's compile never calls: one that is on would be run without,
    # in silence. A study's source is its engine use's (stage 7b's close, Gate's
    # ruling 25; stage 8, M0). Said beside a material refused, and a mode the
    # build does not know said as that, not as on (M0's review 31, AH1, AH2).
    mode = str((getattr(spec, "beam", None) or {}).get("mode", "off") or "off")
    if mode in ("constant", "geant4"):
        plan.problems.append(
            f"the model's beam is on ({mode}), and a study does not fire it: a "
            f"study's source is its engine use's. Give the source to a Geant4 or "
            f"OpenMC engine use, and set the model's beam off.")
    elif mode != "off":
        plan.problems.append(
            f"the model's beam mode is {mode!r}, which is none of the app's (off, "
            f"constant or geant4), and a study does not fire a beam: a study's "
            f"source is its engine use's. Set the model's beam off, and give the "
            f"source to a Geant4 or OpenMC engine use.")
    if refused:
        return
    # The limit that follows a body's material, set before the wiring step:
    # a bare share's level is read from the goal's limit there (stage 7b,
    # M1c, Gate's Q2 - the share followed the catalogue while its goal was
    # judged by the material).
    follow_material_limits(study, spec)

    # -- the domains -------------------------------------------------------
    coupled = _model_step(plan, plan.made)
    # A choice still open - what produces a quantity a goal asks for, every
    # candidate set aside - is one no default answers: what the goal would
    # read there nobody makes. The compile names it, so the plan is not wired
    # and nothing runs it (stage B5's later item G-10, R-639, R-737: such a
    # study ran "compile: wired"). A blocking state question is not ruled
    # here (G-13).
    plan.problems.extend(
        f"an open question of this study: nothing is chosen to produce "
        f"{hole.quantity} in {hole.where}, which a goal asks for - "
        f"{hole.question}"
        for hole in study.open
        if hole.kind == "choice" and hole.blocking and not hole.answered())
    if coupled is None:
        # With nothing to compute, a goal's field question is what stands
        # between the study and an answer - the go-back may have set aside
        # every method that could have been adopted - so the refusal names
        # it, as the wiring step does (stage 7).
        plan.problems.extend(
            f"the goal asks for a number of {hole.quantity} in {hole.where} "
            f"as a field, which is an open question of this study: "
            f"{hole.question}"
            for hole in study.open if hole.kind == "field" and not hole.answered())
        return

    # -- the engines, the sources and the wiring ----------------------------
    _wiring_step(plan, runtime_config)

    # -- anything left unfed is worth saying out loud ----------------------
    for wanted in coupled.input_specs():
        port = wanted.name
        # A profile input is optional - the number beside it is the answer -
        # so an unfed one is not something to warn about. Not called `spec`:
        # that name is the model's own here, and it is read again below.
        if wanted.rank == "scalar" and model.connection_into("model", port) is None:
            quantity, region = g4engine.split_port(port)
            plan.notes.append(
                f"{quantity} in {region} has nothing feeding it, so it is zero.")
    # A coolant run with no flow stated holds its fluid at the inlet - an
    # endless coolant, the most flattering answer there is - and says so
    # (stage 7b, M0b's review N1; Gate's ruling).
    for domain in getattr(coupled, "domains", ()):
        if getattr(domain, "ID", "") != "convection.correlation":
            continue
        for body in domain.regions(coupled):
            # A flow stated and refused is not a flow left unstated: the
            # refusal says what is wrong (M0b's review 13, T2).
            if ("mass_flow", body.name) in plan.refused_loads:
                continue
            port = g4domain.port_name("mass_flow", body.name)
            if model.connection_into("model", port) is None and \
                    not coupled._internally_supplies("mass_flow", body.name):
                plan.notes.append(
                    f"{domain.ID} in {body.name} runs with no coolant flow stated, so "
                    f"its coolant is taken as endless - held at its inlet temperature. "
                    f"State its flow (a mass_flow load) to run it as a stream.")
    # And what a file's domain reads that the file never supplied, which a
    # re-resolve now leaves as it was saved: said by who reads it, because a
    # read that is no input port of the model - an inventory, an activity -
    # is not in the list above, and silence would pass for completeness.
    said = set(plan.notes)
    rows = [(domain, quantity, [
                place for place in places
                if f"{quantity} in {place} has nothing feeding it, "
                   f"so it is zero." not in said])
            for domain, quantity, places
            in study.left_unfed(g4catalog.SystemView(spec))]
    plan.notes.extend(study._unfed_lines([row for row in rows if row[2]]))

    # One pass: validating configures every block, and for an engine that means
    # asking the machine whether its solver is there, which can cost a
    # subprocess. Partition the single answer rather than asking three times.
    for problem in (model.validate() if hasattr(model, "validate") else []):
        if problem.startswith("WARNING"):
            continue
        if problem.startswith("UNAVAILABLE "):
            plan.unavailable.append(problem[12:])
        elif problem not in plan.problems:
            # Not twice: what the wiring step already refused (a connection
            # lacking a key) the block's own check refuses again, in its words.
            plan.problems.append(problem)
    _check_goals_are_readable(plan, study, coupled)
    _check_goal_limits(plan, study)
    _check_goals_are_written(plan, study, coupled)
    plan.notes.extend(spec.motion_problems())
    # A body inside another is said, until its space is cut out (stage 7b).
    if hasattr(spec, "nested_notes"):
        plan.notes.extend(spec.nested_notes())
        plan.problems.extend(spec.nesting_refusals())
        # A protruding daughter is ill-formed for Geant4, whose overlap check
        # only warns and transports on (stage 7b, Gate's ruling (c)).
        if any(use.engine == "geant4" for use in study.engine_uses):
            plan.problems.extend(
                f"{child} sticks out of {mother}, which Geant4 cannot transport "
                "as written; place it beside, or inside wholly, to use Geant4."
                for child, mother, _share in spec.crossing_children())
            # A body cut out of another it overlaps is two solids sharing space,
            # which Geant4 transports as an overlap (stage 8, M2-6 (b)).
            plan.problems.extend(
                f"{cutter} is cut out of {target}, which Geant4 cannot transport "
                "as written; it is for an OpenMC model built from the app's bodies."
                for cutter, target, _space in spec.cutting_bodies())
    # A region that is a measured material by its parts, running on estimates.
    if hasattr(spec, "material_notes"):
        plan.notes.extend(spec.material_notes())
    # A limit written for another material than the body's (stage 7b, M0 (h)).
    plan.notes.extend(stand_in_limit_notes(study, spec))
    # Which limit judges a goal with yours stated, and which are shown beside
    # it (stage 7b, M1c; C3: never one silently).
    plan.notes.extend(your_limit_notes(study))
    plan.problems.extend(spec.motion_refusals())
    # What the physics is taking for granted, in front of whoever reads the
    # answer rather than only in the source. Asked of each domain, so a caveat
    # appears when the study actually leans on it and not otherwise.
    for domain in getattr(coupled, "domains", ()):
        try:
            plan.notes.extend(domain.assumptions(coupled))
        except Exception:
            continue
    # And what a method computes on that the body's material does not give
    # it - its own default, a zero, the body's own setting (stage 7b, M0c).
    for domain in getattr(coupled, "domains", ()):
        plan.notes.extend(line for line in domain.read_notes(coupled)
                          if line not in plan.notes)
    # And what an engine's own model takes for granted, as its connection
    # states it. A study computed by solvers has no domain to ask, and its
    # number used to arrive with no conditions at all - which a surface held
    # at a fixed temperature, or a pin that does not expand, certainly are.
    for block in plan.engines.values():
        options = getattr(block.adapter, "options", None)
        if options is None:
            continue
        try:
            stated = options().get("assumptions") or []
        except Exception:
            continue
        plan.notes.extend(f"{block.name}: {line}" for line in stated
                          if isinstance(line, str) and line.strip())
    # And what an engine has to say about the bodies it was given - a CAD part
    # whose file has changed since it was described, say.
    for block in plan.engines.values():
        remarks = getattr(block.adapter, "remarks", None)
        if remarks is None:
            continue
        try:
            plan.notes.extend(remarks(
                list(block.regions),
                block.geometry_at(0.0) if block.geometry_at else {}))
        except Exception:
            continue
    # One start temperature (stage 8, M3-6): the feedback's zero, the
    # expansion's reference and the first field are one state, or nothing that
    # reads them is about the run that was asked for.
    plan.problems.extend(_start_temperatures_disagree(plan, coupled))


def _start_temperatures_disagree(plan, coupled):
    """For each body a stated reactivity-feedback block reads: its start
    temperature, the expansion_reference of every engine that follows that
    body, and the body's own temperature, which seeds the first field - one
    number, or a refusal naming all three (stage 8, M3-6; Gate's condition 4 of
    the one-clock answer). A block that cannot be read is said by its own
    refusal, once."""
    found = []
    for domain in getattr(coupled, "domains", ()):
        stated = getattr(domain, "_stated_feedback", None)
        if stated is None:
            continue
        try:
            block = stated()
        except SystemError as error:
            found.append(str(error))
            continue
        if not block:
            continue
        start = float(block["start"]["temperature"])
        bodies = [block["body"]] if block.get("body") else [r.name for r in domain.regions(coupled)]
        for name in bodies:
            seen = [("reactivity_feedback's start", start)]
            region = coupled.region(name)
            if region is None:
                # No start to compare, and a run that would read this
                # body's temperature at a fallback (stage 8, M3; review
                # 37, AK2): refused here, by name.
                found.append(
                    f"reactivity_feedback ({(domain.p('reactivity_feedback') or {}).get('path')}) reads "
                    f"{name}, which is no body of the study "
                    f"({', '.join(r.name for r in coupled.regions) or 'none'}): its Doppler term would read a "
                    f"293.15 K fallback. Name the body the block was computed for, as the study names it.")
                continue
            seen.append((f"{name}'s temperature", float(region.temperature)))
            for engine in plan.engines.values():
                try:
                    options = engine.adapter.options()
                except Exception:
                    continue
                follow = options.get("follow")
                follow = [follow] if isinstance(follow, str) else list(follow or ())
                if name not in follow:
                    continue
                reference = options.get("expansion_reference")
                if isinstance(reference, dict):
                    reference = reference.get(name)
                if reference is not None:
                    seen.append((f"{engine.name}'s expansion_reference", float(reference)))
            if len({value for _what, value in seen}) > 1:
                found.append(
                    f"{name} starts at more than one temperature: "
                    + ", ".join(f"{what} {value:g} K" for what, value in seen)
                    + ". The feedback's zero, the expansion's reference and the first field are one state - "
                      "state one number in all three.")
    return found


def _wiring_step(plan, runtime_config):
    """
    Everything a compile does after the model step and before the machine is
    asked anything: the engine blocks, the conditions imposed and stated, the
    one-writer checks, the wires, and a goal's named number of a field.

    The second step of every compile, and - with the model step - what the
    resolver asks of a choice of its own at resolve time (`refusal`,
    stage 7): one function, so the two cannot come to disagree. It builds no
    solver and meshes nothing; `validate`, which asks the machine, comes after
    it and is never gone back from.
    """
    study, spec, model = plan.study, plan.spec, plan.model
    coupled = plan.coupled

    # -- the engines -------------------------------------------------------
    # Two uses of one engine in one mode share a derived id until this is
    # asked. Idempotent, and it leaves the first use's id alone.
    study.name_engines()
    for use in study.engine_uses:
        block, problem = _engine_block(use, spec, coupled, runtime_config,
                                      solver=model.solver)
        if problem:
            plan.problems.append(problem)
            continue
        model.add(block)
        plan.engines[use.id] = block
        # A connection that lacks a key it must name - a model, a case, a mesh
        # size - is the study's input, at this step, where the resolver sees
        # it: a method that brought the engine brought none of them (stage 7,
        # Gate's placement on milestone 1's review).
        missing = block.adapter.unstated() if block.adapter is not None else []
        if missing:
            plan.problems.append(
                f"{block.name}: {g4engine.unstated_words(missing)}")
            # The study's record of the method that brought it, if one did:
            # an engine-backed method builds no domain of the model, so it is
            # found among the study's records, by the id the use names.
            record = next((entry for entry in study.domains
                           if use.adopted_by and entry.id == use.adopted_by),
                          None)
            plan.by_object[len(plan.problems) - 1] = Refusal(
                plan.problems[-1], record=record, kind="input", step="wiring")
        if block.surrogate is not None:
            coupled.surrogates.append(block.surrogate)
        # Coefficients an engine reports go into the model, where a domain can
        # integrate them between calls at the solver's own resolution.
        block.coefficient_sink = coupled
        _wire_surrogate_shapes(model, coupled, block)
        block.drift_threshold = float(use.params.get("refresh_on_drift", 0.0))

    # -- conditions imposed from outside ------------------------------------
    _applied_sources(plan)

    # -- values the user stated rather than computed ------------------------
    _stated_sources(plan)
    for hole in study.open:
        if not hole.answered() or isinstance(hole.answer, str):
            continue
        port = g4domain.port_name(hole.quantity, hole.where)
        source = f"stated_{_ident(hole.quantity)}_{_ident(hole.where)}"
        _connect_constant(plan, source, port, float(hole.answer))

    # -- the wiring, one call per derived coupling -------------------------
    _check_one_writer(plan)
    _check_one_mesh_answers(plan)
    _wire(plan)
    _wire_engine_inputs(plan)
    _check_live_shapes(plan)
    # A postprocessor's held value is zero until the clock ends. It cannot
    # drive a transient domain or an earlier engine exchange.
    for connection in model.connections:
        source, target = model.blocks[connection.src], model.blocks[connection.dst]
        if source.is_post() and not target.is_post():
            plan.problems.append(
                f"{source.name}.{connection.src_port} is available only after the run; "
                f"it cannot feed {target.name} during the simulation.")
    _wire_engine_fields(plan)
    _mark_deposited_heat(plan)
    _wire_goal_reductions(plan)


def _model_step(plan, made=None):
    """
    The coupled model: every domain the study chose, sharing one state
    vector, each one claimed and asked its own check (`configure`).

    The first step of every compile, and the step the resolver asks at
    resolve time whether a choice of its own compiles (`refusal`) - one
    function, so the two cannot come to disagree. No engine is built and
    nothing is meshed here; that comes after it, in `_build`.

    `made`, when given, collects (domain, the study's record it was built
    from). Returns the configured model, or None when there is nothing to
    compute; raises what `configure` raises.
    """
    study, spec = plan.study, plan.spec
    # Every name the study states is a body the geometry places, before
    # anything is built on one (stage 6b, M3c; Gate's C11): one rule, asked
    # here where the compile and the resolver's go-back both start. A name
    # nobody placed is the user's to correct, never the resolver's to go
    # back on.
    refused = g4study.names_refused(study, getattr(spec, "config", None) or {})
    if refused:
        raise g4system.NeedsInput(refused)
    # ... and every body an engine names holds matter, or it is not in that
    # engine's solve - which was without a word (stage 6b, review 9, D2).
    refused = g4study.engine_bodies_without_matter(study, spec)
    if refused:
        raise g4system.NeedsInput(refused)
    # ... and no body's mixture states a value no material has (stage 7b,
    # Reviewer's H2 on piece 2's merge).
    refused = g4study.properties_out_of_range(spec)
    if refused:
        raise g4system.NeedsInput(refused)
    domains, missing = _domains_for(study, made)
    plan.problems.extend(missing)
    if not domains and study.engine_uses:
        domains = [g4domain.SpeciesInventory()]
    if not domains:
        plan.problems.append(
            "nothing in this study can be computed yet - every method it chose "
            "is still only described in the catalog.")
        return None
    coupled = g4domain.CoupledModel("model", spec, domains)
    plan.model.add(coupled)
    coupled.configure()
    plan.coupled = coupled
    return coupled


class Refusal:
    """
    What the compiler's model step said no to, whose choice that was, and
    what kind of no it is.

    `record` is the study's own `Domain` whose method refused, found by the
    domain object the refusal came from (`g4domain._said_by`) - never by
    reading the words, which are for a person. It is None when the refusal is
    no one domain's: no body holds any matter, say. `kind` is what the
    refusal said it is where it was raised: "unfit" (`g4system.Unfit`, the
    method cannot mean anything in `region`), "input" (`g4system.NeedsInput`,
    something nobody gave), or None for any other refusal. `unavailable` is
    what this machine lacks, which is nobody's choice at all.

    `step` is the step that made it: "model", or "wiring" (stage 7).
    `field` is set on a goal's named number of a field that nothing publishes
    as one there - (the goal, its quantity, the body, the rule) - and
    `record` is then the domain that answers the quantity as one number.
    """

    def __init__(self, words, record=None, domain=None, unavailable=False,
                 kind=None, region=None, step="model", field=None):
        self.words = words
        self.record = record
        self.domain = domain
        self.unavailable = unavailable
        self.kind = kind
        self.region = region
        self.step = step
        self.field = field

    def __repr__(self):
        whose = (f"{self.record.capability}.{self.record.method}"
                 if self.record is not None else "nobody's")
        what = f", {self.kind}" if self.kind else ""
        where = f" in {self.region}" if self.region else ""
        kind = ("unavailable" if self.unavailable
                else f"refused, {whose}{what}{where}")
        return f"<Refusal {kind}: {self.words[:60]}>"


def refusal(study, spec):
    """
    Whether what the study chose gets past the compiler's model step and its
    wiring step: None, or the first `Refusal`, saying what refused and whose
    it was.

    `g4study.Study.resolve` asks the same of its own choices before it keeps
    them (stages 6b and 7), reading the whole of the plan `wiring`
    leaves - since review 1 of stage 7's first milestone, a set-aside for a
    goal's field is proved on it. It is `wiring` - `_model_step` and
    `_wiring_step`, the start of every compile: the domains claimed and
    checked, the engine blocks built and wired, a goal's named number of a
    field wired after its field - and nothing that asks the machine: no
    solver started, nothing meshed, a few milliseconds a study (1.6 ms the
    median over stage 7's goal corpus). So a choice the resolver keeps is one
    no compile refuses before `validate`, which asks the machine and is never
    gone back from.

    A fault that is not a refusal - a domain's own bug - is not an answer
    about the study, and gives None here; the compile reports it.
    """
    refused = wiring(study, spec).refused
    return refused[0] if refused else None


def wiring(study, spec):
    """
    The model step and the wiring step of a compile on `study` as it stands,
    and the plan they leave: `plan.refused` holds what they refused, in the
    order they refused it - by object wherever the refusal knows its domain
    or its goal (`Refusal.field`), in words otherwise. Writes nothing into
    the study but the engine uses' derived ids, which every compile writes
    the same.
    """
    plan = RunPlan(study, spec)
    plan.model = g4system.System(study.title or "Study")
    try:
        coupled = _model_step(plan, plan.made)
    except g4system.Unavailable as error:
        plan.refused.append(Refusal(str(error), unavailable=True))
        return plan
    except SystemError as error:
        plan.refused.append(_refusal_of(error, plan.made))
        return plan
    except Exception:
        return plan
    if coupled is None:
        return plan
    before = len(plan.problems)
    try:
        _wiring_step(plan, None)
    except g4system.Unavailable as error:
        plan.refused.append(Refusal(str(error), unavailable=True, step="wiring"))
        return plan
    except SystemError as error:
        plan.refused.append(_refusal_of(error, plan.made, step="wiring"))
        return plan
    except Exception:
        return plan
    for index in range(before, len(plan.problems)):
        plan.refused.append(plan.by_object.get(index) or Refusal(
            plan.problems[index], step="wiring"))
    return plan


def _refusal_of(error, made, step="model"):
    """A refusal raised as an error, traced to the study's record by the
    domain object it came from (`g4domain._said_by`)."""
    domain = getattr(error, "domain", None)
    record = next((entry for built, entry in made if built is domain), None)
    kind = ("unfit" if isinstance(error, g4system.Unfit) else
            "input" if isinstance(error, g4system.NeedsInput) else None)
    return Refusal(str(error), record=record, domain=domain, kind=kind,
                   region=getattr(error, "region", None), step=step)


def _check_goals_are_readable(plan, study, coupled):
    """Refuse a goal that names a quantity the run will not report as one number.

    `moles` is the case: a body holding three species publishes
    `moles.Water`, `moles.Ethanol` and `moles.Calcium`, and there is no signal
    called `moles` for a goal to read. Every study type that reduces a goal to
    a figure - a map's range, a sensitivity ranking, an uncertainty spread, a
    lifetime's crossing - then quietly produced nothing for it, and "nothing"
    is indistinguishable from "the study did not reach the limit".

    Two shipped study files had exactly this and had it for months, because
    every check on them asked whether *something* moved rather than whether
    the thing they were about could be read. Refused here instead, naming the
    species that are there, because the fix is one word and the failure is
    invisible.
    """
    per_species = {q.name for q in g4catalog.QUANTITIES.values()
                   if q.name in ("moles",)}
    species = list(getattr(coupled, "species", ()) or ())
    if not species:
        return
    for goal in study.goals:
        if goal.quantity not in per_species:
            continue
        plan.problems.append(
            f"the goal asks for {goal.quantity!r}, and a body holding several "
            f"species does not have one of those - it has "
            + ", ".join(f"{goal.quantity}.{name}" for name in species[:6])
            + (", ..." if len(species) > 6 else "")
            + ". Name the one this study is about; a goal nothing can read "
              "reports no answer rather than a wrong one, which is worse.")


# The catalogue's criteria that stand in for a material's own property, and the
# ready-made materials each is written for (stage 7b, M0 (h); read beside the
# catalogue, which this stage does not change).
STANDS_IN_FOR = {
    "melt_generic": ("melting_point", {"Carbon steel"}),
    "yield_ss316": ("yield_strength", {"316 stainless steel"}),
    "dbtt_limit": (None, {"Carbon steel"}),
}


# The criteria that follow the body's material where its own value is MEASURED
# (stage 7b, M0b, on the project owner's word): the goal is judged against that value,
# and says so. The others keep their note.
FOLLOWS_MATERIAL = {"melt_generic"}


def _own_limit(goal, body, spec):
    """(recipe, the body's own value of the property the criterion stands in
    for, or None) - None where the body is the material it is written for,
    or has no mixture. A value stated for the body's mixture (YOURS) is its
    own and beats the recipe's (stage 7b, M0b's review N2)."""
    import g4props
    quantity, written_for = STANDS_IN_FOR[goal.against]
    region = spec.regions.get(body)
    mixture = getattr(region, "mixture", None)
    if mixture is None:
        return None
    recipe = (g4molecule.material(mixture.label) if getattr(mixture, "label", None)
              else g4molecule.recipe_matching(mixture))
    if quantity and quantity in (getattr(mixture, "stated", None) or {}):
        return recipe, mixture.property(quantity, region.temperature)
    if recipe is not None and recipe.name in written_for:
        return None
    own = None
    if recipe is not None and quantity and quantity in recipe.properties:
        own = g4props.mixture_property(quantity, recipe.mixture())
    return recipe, own


FOLLOWED_TIERS = ("measured", "stated")


def _whose(recipe, body, quantity, own):
    """Whose value a limit that follows the material is: the body's own
    stated one, or its recipe's."""
    words = quantity.replace("_", " ")
    if own.tier == "stated" or recipe is None:
        return f"{body}'s stated {words}"
    return f"{recipe.name}'s {words}"


def stand_in_limit_notes(study, spec):
    """
    One line per goal judged against a criterion that stands in for a
    material's property, on a body of another material: the limit, who it is
    written for, and the body's own measured value where the app holds one -
    else that the body's own limit is not known. For a criterion that follows
    the material (FOLLOWS_MATERIAL) and a body whose own value is measured,
    the line says the goal is judged against that value instead
    (`follow_material_limits` sets it).
    """
    out = []
    for goal in getattr(study, "goals", None) or []:
        if goal.against not in STANDS_IN_FOR or spec is None:
            continue
        if g4study.your_limit(goal) is not None:
            continue            # yours judges it: `your_limit_notes` says so
        criterion = g4catalog.criterion(goal.against)
        quantity = STANDS_IN_FOR[goal.against][0]
        for body in goal.where or sorted(spec.regions):
            found = _own_limit(goal, body, spec)
            if found is None:
                continue
            recipe, own = found
            catalogue = (f"{criterion.value:g} {criterion.unit}".rstrip()
                         + f" written for {criterion.applies_to}")
            if own is not None and goal.against in FOLLOWS_MATERIAL and own.tier in FOLLOWED_TIERS:
                out.append(f"{goal.quantity} in {body} is judged against "
                           f"{_whose(recipe, body, quantity, own)}, {own.value:g} {own.unit} "
                           f"({own.tier}), in place of {catalogue}.")
                continue
            line = (f"{goal.quantity} in {body} is judged against "
                    f"{criterion.value:g} {criterion.unit}".rstrip()
                    + f", written for {criterion.applies_to}; ")
            if own is not None:
                line += (f"{recipe.name}'s own {quantity} is {own.value:g} {own.unit} "
                         f"({own.tier}).")
            else:
                line += f"{body}'s own {quantity or 'limit'} is not known."
            out.append(line)
    return out


def follow_material_limits(study, spec):
    """
    Set `goal.material_limit` - a copy of the goal's criterion holding the
    body's own measured value - on each goal whose criterion follows the
    material (FOLLOWS_MATERIAL), where every body it names has one; the
    strictest of them for a goal over several bodies. Where a body's own is
    not known the catalogue's value stands, and `stand_in_limit_notes` says
    so. Read by `g4studytypes.goal_criterion`; never written to a file.
    """
    import copy
    for goal in getattr(study, "goals", None) or []:
        goal.material_limit = None
        if goal.against not in FOLLOWS_MATERIAL or spec is None:
            continue
        criterion = g4catalog.criterion(goal.against)
        owns, tiers = [], set()
        for body in goal.where or sorted(spec.regions):
            found = _own_limit(goal, body, spec)
            own = found[1] if found else None
            if own is None or own.tier not in FOLLOWED_TIERS:
                owns = []
                break
            owns.append(float(own.value))
            tiers.add(own.tier)
        if not owns:
            continue
        limit = copy.copy(criterion)
        limit.value = min(owns) if criterion.compare == "max" else max(owns)
        limit.applies_to = "this body's own material"
        limit.source = "the body's material, " + " and ".join(sorted(tiers))
        goal.material_limit = limit


def _check_goal_limits(plan, study):
    """Refuse a goal's stated limit that is not one, by name
    (`g4study.limit_problems`; stage 7b, M1c)."""
    for goal in study.goals:
        for problem in g4study.limit_problems(goal):
            if problem not in plan.problems:
                plan.problems.append(problem)


def your_limit_notes(study):
    """
    One line per goal with its own limit stated: which limit judges it and
    which are shown beside it, not judged (Gate's Q1) - and, where its
    reduction writes the level a share is over, that the level written is
    the level and your limit is as stated, not used (C3 (ii)).
    """
    out = []
    for goal in getattr(study, "goals", None) or []:
        yours = g4study.your_limit(goal)
        if yours is None:
            continue
        who = f"goal {goal.id}" if goal.id else f"the goal on {goal.quantity}"
        try:
            how = g4reduce.parse(goal.reduce) if goal.reduce else None
        except g4reduce.ReductionError:
            how = None
        if how is not None and how.operator in g4reduce.OVER and how.limit is not None:
            out.append(f"{who}: its reduction writes the level the share is over, "
                       f"{how.text()}, and that is the level; your limit, "
                       f"{yours.describe()}, is as stated, not used.")
            continue
        said = g4study.goal_limit(goal).said
        if not said:
            said = (f"the share is over your limit, {yours.describe()}"
                    if how is not None and how.operator in g4reduce.OVER
                    else f"judged by your limit, {yours.describe()}")
        out.append(f"{who}: {said}.")
    return out


def _check_goals_are_written(plan, study, coupled):
    """Refuse a goal on a number a domain names but will not write there.

    A domain's `publishes` leaves out what it cannot write in a body - a
    yield margin where nothing gives the body a yield strength - so that no
    NaN is recorded. A goal that asks for it, whether its own number, a
    reduction of it or a criterion read from it, would then read nothing,
    and nothing looks the same as a study that did not reach the question.
    Refused instead, in the domain's words, which name the input that would
    make the number: a NaN never enters a goal, a reduction or a criterion
    (stage 6b, M1's second review, R2).
    """
    bodies = [r.name for r in getattr(coupled, "regions", ())]
    said = set()
    for goal in study.goals:
        wanted = [(goal.quantity, "the goal asks for")]
        crit = g4study.goal_limit(goal).judged
        if crit is not None and crit.quantity != goal.quantity:
            wanted.append((crit.quantity,
                           f"the goal's criterion {crit.id} reads"))
        where = set(goal.where or bodies)
        for domain in getattr(coupled, "domains", ()):
            withheld = getattr(domain, "withheld", None)
            if withheld is None:
                continue
            for region in domain.regions(coupled):
                if region.name not in where:
                    continue
                for quantity, asks in wanted:
                    words = withheld(coupled, region, quantity)
                    if words and (quantity, region.name) not in said:
                        said.add((quantity, region.name))
                        plan.problems.append(
                            f"{asks} {quantity} in {region.name}, and {words}")


def _read_in(coupled, quantity, region):
    """Whether a method of the model reads `quantity` in `region` - a
    domain there that requires it."""
    for domain in getattr(coupled, "domains", ()):
        if quantity not in tuple(domain.REQUIRES):
            continue
        if region in [r.name for r in domain.regions(coupled)]:
            return True
    return False


def _connect_constant(plan, name, port, value):
    """
    Send an explicit boundary value to every declared consumer, including
    engines, and return the blocks it fed - none is falsy, as the flag it was.
    """
    if not math.isfinite(value):
        raise SystemError(f"{port}: stated inputs must be finite")
    destinations = [plan.coupled] + list(plan.engines.values())
    fed = []
    for block in destinations:
        if port not in {p.name for p in block.input_specs()}:
            continue
        if plan.model.connection_into(block.name, port) is not None:
            continue
        source = _constant_named(plan.model, name, value)
        plan.model.connect(source, "out", block.name, port)
        plan.constants[port] = value
        fed.append(block)
    return fed


def _constant_named(model, name, value):
    """
    The name of a Constant block holding `value`, made if there is none.

    A name is built from a body's name made safe for a block, and two bodies
    whose names differ only in punctuation - `Wall-A` and `Wall_A` - make the
    same one. Reusing whatever block already had it handed the second body the
    first one's number, silently (found beside stage 4 review F1). So a block
    under the name is shared only when it holds the same value; otherwise the
    next free numbered name is taken. A study with no such clash keeps exactly
    the names it always had.
    """
    candidate, index = name, 1
    while candidate in model.blocks:
        existing = model.blocks[candidate]
        if (isinstance(existing, g4blocks.Constant)
                and float(existing.p("value")) == float(value)):
            return candidate
        index += 1
        candidate = f"{name}_{index}"
    model.add(g4blocks.Constant(candidate, {"value": value}))
    return candidate


def _source_regions(plan, quantity, where):
    entry = g4catalog.quantity(quantity)
    if entry is not None and entry.scope == "global":
        return [g4study.GLOBAL]
    return where or [r.name for r in plan.coupled.regions]


def _applied_sources(plan):
    """
    The external effects, as blocks holding their value.

    An effect nothing reads is reported rather than dropped: setting an ambient
    pressure on a model with no mechanics is a perfectly reasonable thing to
    have done, and being told it went nowhere is better than wondering later
    whether it did anything.
    """
    for applied in plan.study.loads:
        quantity = applied.quantity()
        if not quantity:
            # A load id the catalogue does not hold is refused by name, never
            # run without it (stage 7b, M0b on the project owner's word: until 08 and
            # 15's mass_flow became a load it was a note, the C7 mends).
            known = g4catalog.quantity(applied.load)
            unit = f" {known.unit}" if known is not None and known.unit else ""
            amount = (f" {float(applied.value):g}{unit}"
                      if isinstance(applied.value, (int, float)) else "")
            where = ", ".join(applied.where) or "every body"
            plan.problems.append(
                f"a load of {applied.load}{amount} on {where} is no load this "
                f"app applies: the loads it applies are "
                f"{', '.join(entry.id for entry in g4catalog.LOADS)}. Name one of "
                f"them, or take the load out.")
            continue
        where = _source_regions(plan, quantity, applied.where)
        value = applied.amount()
        entry = g4catalog.load(applied.load)
        if entry is not None and entry.above is not None and not value > entry.above:
            unit = f" {entry.unit}" if entry.unit else ""
            plan.problems.append(
                f"{applied.load} {value:g}{unit} on {', '.join(where) or 'every body'} "
                f"is outside what this model takes: above {entry.above:g} - "
                f"{entry.above_why}.")
            plan.refused_loads.update((quantity, region) for region in where)
            continue
        landed = False
        unread = []
        for region in where:
            port = g4domain.port_name(quantity, region)
            name = f"load_{_ident(applied.load)}_{_ident(region)}"
            fed = _connect_constant(plan, name, port, value)
            landed = landed or bool(fed)
            # An engine fed the port reads it there as a domain requiring it
            # does; the coupled model's port alone reads nothing (M0b's
            # review 13, T1: a heat load meshfem took was said "no effect").
            engine_reads = any(block is not plan.coupled for block in fed)
            if not engine_reads and not _read_in(plan.coupled, quantity, region):
                unread.append(region)
        if not landed:
            plan.notes.append(
                f"{applied.describe()} - nothing in this model reads "
                f"{quantity}, so it has no effect on the answer.")
        elif unread:
            # A port lands on every body; a method reading it is what makes
            # it count (stage 7b, M0b's review N5: a flow on the Die, which
            # no coolant reads, was taken with no word).
            plan.notes.append(
                f"{applied.describe()} - nothing in {', '.join(unread)} reads "
                f"{quantity}, so it has no effect there.")


def _stated_sources(plan):
    """
    A number the user gave, as a block feeding the boundary.

    Values come from the domain's params: either one `value` for every body it
    covers, or `per_region` naming them one at a time.
    """
    study = plan.study
    for entry in study.domains:
        if not _is_stated(entry):
            continue
        plan.stated.add(entry.id)
        cap = g4catalog.capability(entry.capability)
        method = entry.spec()
        quantities = list(method.provides if method and method.provides
                          else cap.provides if cap else [])
        per_region = entry.params.get("per_region", {})
        default = float(entry.params.get("value", 0.0) or 0.0)
        for quantity in quantities:
            for region in _source_regions(plan, quantity, entry.where):
                port = g4domain.port_name(quantity, region)
                value = float(per_region.get(region, default))
                name = f"stated_{_ident(quantity)}_{_ident(region)}"
                _connect_constant(plan, name, port, value)


def _solver_from(study):
    """
    The solver settings a study asks for.

    Tolerances are passed through where the study set them. They were not, and
    that was a real hole rather than a missing convenience: how tightly the
    integrator works is a property of the question, not of the app, and a
    twenty-year ageing run and a millisecond excursion want different answers.
    Anything the study leaves out keeps the System's own default.
    """
    schedule = dict(study.schedule)
    solver = {"integrator": schedule.get("integrator", "ros2"),
              "t_start": schedule.get("t_start", 0.0),
              "t_end": schedule.get("t_end", 3600.0),
              "dt": schedule.get("dt", 60.0)}
    for name in ("rtol", "atol", "atol_by_state", "max_step", "min_step",
                 "jacobian_age", "jacobian", "max_substeps", "substeps",
                 "coupling", "coupling_tol", "coupling_iters", "coupling_relax",
                 "coupling_time"):
        if schedule.get(name) is not None:
            solver[name] = schedule[name]
    return solver


# Methods that are not physics but a number the user supplies. They become a
# source feeding the model's boundary rather than a domain inside it - "a dose
# rate I state" owns no state and integrates nothing.
STATED_BACKENDS = ("constant", "source_dose")


def _is_stated(entry):
    cap = g4catalog.capability(entry.capability)
    method = cap.method(entry.method) if cap else None
    return bool(method and method.backend in STATED_BACKENDS)


def _domains_for(study, made=None):
    """Turn the study's chosen methods into domain objects.

    `made`, when given, collects each object with the study's record it was
    built from, so a refusal can be traced to that record by identity."""
    domains, missing = [], []
    for entry in study.domains:
        if _is_stated(entry):
            continue                    # handled as a source, see _stated_sources
        cls = g4domain.domain_for(entry.capability, entry.method)
        if cls is None:
            cap = g4catalog.capability(entry.capability)
            method = cap.method(entry.method) if cap else None
            if method and method.engine:
                use = _engine_of(study, entry, method)
                if use is not None:
                    required = set(method.provides or cap.provides)
                    absent = required - set(use.produces)
                    if absent:
                        missing.append(f"{entry.capability}.{entry.method}: engine use "
                                       f"does not request {', '.join(sorted(absent))}")
                    continue
            label = f"{cap.label if cap else entry.capability}"
            if method is not None and not method.ready():
                missing.append(f"{label} by '{method.label}' has no backend yet")
            else:
                missing.append(f"nothing implements {label}.{entry.method}")
            continue
        domain = cls(where=entry.where, params=entry.params)
        domains.append(domain)
        if made is not None:
            made.append((domain, entry))
    return domains, missing


def _lag_start(spec, quantity, region):
    """A lagged input's value before its source has answered: the body's stated start of that quantity, or None where
    it states none (stage 9, M1-2d; Gate's condition: a 0.0 is never handed)."""
    if quantity == "temperature":
        body = spec.regions.get(region)
        value = getattr(body, "temperature", None)
        return float(value) if value is not None else None
    return None


def _use_of(plan, block):
    return next((u for u in plan.study.engine_uses if _ident(u.id) == block.name), None)


def _lagged_quantity(plan, block, port):
    """The quantity of `port` (a number's or its shape's) where the block's use states a lag on it, else None."""
    use = _use_of(plan, block)
    quantity = g4engine.split_port(port)[0].split(".")[0]
    return quantity if use is not None and quantity in (use.params.get("lag") or {}) else None


def _lag_of(plan, block, quantity, region, source):
    """(lag, start, problem) for the wire into `block`'s input of `quantity` in `region` from `source` (stage 9,
    M1-2d): (1, the body's stated start, None) where the block's use states a lag on it and its source is another
    engine; (0, None, None) where it states none; a problem where the source is not an engine - a lag is between
    engines, where a cycle needs one."""
    use = _use_of(plan, block)
    if use is None or quantity not in (use.params.get("lag") or {}):
        return 0, None, None
    if source is None or source not in plan.model.blocks or not isinstance(plan.model.blocks[source],
                                                                           g4engine.EngineBlock):
        return 0, None, (f"{use.id}: lag on {quantity}, whose source here is {source or 'nothing'}, not an engine: a "
                         f"lag is between engines, where a cycle needs one")
    return 1, _lag_start(plan.spec, quantity, region), None


def _lag_refused(use, adapter, spec, regions):
    """Why the use's `lag` cannot be, or None (stage 9, M1-2d): {quantity: 1} for a quantity it needs, whose body
    states a start for it, so that before its source has answered the input is that start."""
    if "lag" not in use.params:
        return None
    lag = use.params["lag"]
    if not isinstance(lag, dict) or not lag:
        return f"{use.id}: lag is {{quantity: 1}}, the inputs handed one macro step late, not {lag!r}"
    for quantity, steps in lag.items():
        if quantity not in adapter.needs():
            return (f"{use.id}: lag names {quantity}, which it does not need; a lag is on an input it is handed "
                    f"(it needs {', '.join(adapter.needs()) or 'none'})")
        if not isinstance(steps, int) or isinstance(steps, bool) or steps != 1:
            return (f"{use.id}: lag {steps!r} on {quantity}: a lag is one macro step (1), the last answer its source "
                    f"gave")
        missing = [r for r in regions if _lag_start(spec, quantity, r) is None]
        if missing:
            return (f"{use.id}: lag on {quantity}, and {', '.join(missing)} states no start for it: before its source "
                    f"has answered, a lagged input is the body's stated start, and a 0.0 is never handed")
    return None


def _stated_every(use, adapter):
    """(every, None), or (None, why it is refused) - the use's `every`, read as stated (stage 9, M1-2a). It had been
    int(...) for every usage and acted on by on_trigger alone: a per_step use's every was ignored, and 0 became 1."""
    if "every" not in use.params:
        return 1, None
    every = use.params["every"]
    whole = (isinstance(every, int) and not isinstance(every, bool)) or (
        isinstance(every, float) and every.is_integer())
    if not whole or every < 1:
        return None, (f"{use.id}: every {every!r} is not a whole number of steps of at least 1; state how many macro "
                      f"steps lie between its calls, or leave it out to call it every step.")
    if use.usage not in ("per_step", "on_trigger"):
        return None, (f"{use.id}: every is a number of steps between calls, and a {use.usage} use is not called by "
                      f"step; leave it out.")
    every = int(every)
    if use.usage == "per_step" and every > 1 and getattr(adapter, "answers_at_step_end", lambda: False)():
        # AK1's note says its sample at t holds its state at t + dt; called every N steps, a sample would hold an
        # older call's end, and the note would be wrong (Gate's (e)).
        return None, (f"{use.id}: every {every} on an engine that answers its state at its step's end would have its "
                      f"samples hold an older call's end, and the run's note about them would be wrong; leave it out.")
    return every, None


def _stated_at(use, adapter, solver):
    """(the use's named times, None), (None, None) where it states none, or (None, why it is refused) - a per_step use's
    `at`: model times, each the start of a step on the clock (stage 9, M1-3a: the k checks' cadence)."""
    if "at" not in use.params:
        return None, None
    at = use.params["at"]
    if (not isinstance(at, (list, tuple)) or not at
            or any(isinstance(t, bool) or not isinstance(t, (int, float)) for t in at)):
        return None, (f"{use.id}: at is a list of the model times its steps start at, not {at!r}")
    if use.usage != "per_step":
        return None, f"{use.id}: at names steps to call it at, and a {use.usage} use is not called at named steps"
    if "every" in use.params:
        return None, (f"{use.id}: at and every together say twice when it is called; state the named times or the "
                      f"steps between calls, not both")
    times = [float(t) for t in at]
    if any(b <= a for a, b in zip(times, times[1:])):
        return None, f"{use.id}: at {at!r} lists its times in order, each once"
    # The run's own clock, read as it is: a missing key is refused, never judged against an invented clock.
    missing = [k for k in ("t_start", "t_end", "dt") if (solver or {}).get(k) is None]
    if missing:
        return None, (f"{use.id}: at is read against the run's clock, and the clock it was handed states no "
                      f"{', '.join(missing)}")
    start, end, dt = (float(solver[k]) for k in ("t_start", "t_end", "dt"))
    outside = [t for t in times if t < start or t >= end]
    if outside:
        return None, (f"{use.id}: at {outside!r} lies outside the clock ([{start:g}, {end:g}) s): a call is the start "
                      f"of a step, and there is no step there")
    off = [t for t in times if abs((t - start) / dt - round((t - start) / dt)) > 1e-9]
    if off:
        return None, (f"{use.id}: at {off!r} is not on the clock's dt grid ({start:g} s + n x {dt:g} s): a call is "
                      f"the start of a step")
    if getattr(adapter, "answers_at_step_end", lambda: False)():
        # As every > 1 (Gate's (e) at M1-2a): a sample would hold an older call's end, and its note would be wrong.
        return None, (f"{use.id}: at on an engine that answers its state at its step's end would have its samples "
                      f"hold an older call's end, and the run's note about them would be wrong; leave it out.")
    return tuple(times), None


def _engine_block(use, spec, coupled, runtime_config, solver=None):
    """One engine, with whatever adapter the study pointed it at."""
    adapter, problem = _adapter_for(use, spec, runtime_config)
    if adapter is None:
        return None, problem

    regions = [r.name for r in coupled.regions]
    if hasattr(adapter, "options"):
        options = adapter.options()
        if (adapter.ID == "openmc" and options.get("depletion")
                and use.usage != "post" and not options.get("carry_state")):
            return None, (
                "OpenMC depletion runs a complete schedule in one invocation, "
                "so it answers at the end of a run and must use post mode. To "
                "burn along the study's own clock instead, set carry_state on "
                "the connection: each macro step then continues the inventory "
                "the last one left, and the composition it produces is "
                "published where the rest of the model can read it. Such an "
                "engine can still sit in a coupling loop or an implicit step - "
                "it is put back to the start of the step between sweeps, so "
                "the sweeps that are thrown away burn nothing.")
        if adapter.ID == "openmc" and options.get("follow") is not None:
            problem = _follow_refused(use, options, spec)
            if problem:
                return None, problem
        if (adapter.ID == "openmc" and options.get("carry_state") and not options.get("depletion")
                and options.get("restart") is None):
            # A transport carries nothing from one call to the next but the source it restarts from, and only where
            # the connection says how (stage 9, M1-2b): without it the first call would answer no state, refused late.
            return None, (
                "an OpenMC transport carries state only to restart each call from the last call's source; state "
                "restart {\"inactive\": n} on the connection with carry_state, or leave carry_state out.")
        if (adapter.ID == "openfoam" and options.get("participants")
                and use.usage != "precompute"):
            return None, (
                f"two OpenFOAM participants coupled by preCICE run in "
                f"precompute only, not {use.usage}: a window preCICE has "
                f"converged cannot be undone; a study step that may be "
                f"rejected cannot carry one. Use precompute - the coupled "
                f"case runs to its end once, before the study's clock.")
        unsupported = [q for q in use.produces if not adapter.supplies(q)]
        if unsupported:
            return None, f"{adapter.ID} does not supply {unsupported}; Cantera inventory evolution uses chemistry.cantera"
    # What the use answers for is its `where`, for EVERY bridge - read by the one rule the resolver reads it by
    # (g4study.EngineUse.regions), called here rather than copied. It had been read for a bridge with options() alone,
    # so an analytic, table, command or Geant4 use claimed its where and answered every body that holds matter (stage
    # 8, M2-14d). An unset where is every body, as it was; an empty one is refused below (M2-14d's mend).
    known, selected = use.setting("where")
    if known and isinstance(selected, list) and not selected:
        # The resolver reads an empty list as no body and the compile had read it as every one (M2-14d's mend, Gate
        # 23:59): which it means is the user's to say.
        return None, (f"{use.id}: an empty where answers for no body; leave it out to answer every body, or name "
                      f"the bodies it answers for.")
    if known and selected:
        if not isinstance(selected, list) or set(selected) - set(regions):
            return None, "engine where must list existing region names"
        regions = use.regions(regions)
    wants = []
    for quantity in use.produces:
        scope = g4catalog.quantity(quantity)
        if scope is not None and scope.scope == "global":
            wants.append((quantity, None))
        else:
            wants.extend((quantity, name) for name in regions
                         if adapter.answers(quantity, name))

    every, problem = _stated_every(use, adapter)
    if problem:
        return None, problem
    at, problem = _stated_at(use, adapter, solver)
    if problem:
        return None, problem
    problem = _lag_refused(use, adapter, spec, regions)
    if problem:
        return None, problem
    block = g4engine.EngineBlock(_ident(use.id), adapter, use.usage,
                                 regions=regions, wants=wants, every=every, at=at)
    # Engines are handed the geometry as it stands at that moment, so a body
    # that moves is in the right place for the transport too.
    # The stand-in that lets this engine act between its own calls.
    # None for a per_step engine called every N > 1 steps: a domain reads its
    # held answer by a wire, not a slope extrapolated across N steps - the
    # held answer is what was measured (stage 9, M1-2a; Gate's (b)).
    block.surrogate = None if block.calls_every() else g4engine.Surrogate(
        block.name, produces=use.produces,
        needs=adapter.needs(), regions=regions,
        damping=float(use.params.get("damping", 1.0)))
    block.geometry_at = coupled.geometry_at
    geometry_at = coupled.geometry_at
    follow = (adapter.options().get("follow") if adapter.ID == "openmc" and hasattr(adapter, "options") else None)
    if follow is not None:
        # This block alone is handed the geometry at the dimensions the expansion last handed (the coupled model's
        # followed_dimensions) - its cells and its snapshots' volumes, so a followed body's density is its mass over
        # the followed volume (M1c). meshfem and PointKinetics keep the coupled model's geometry, so meshfem's mesh
        # and its fingerprint do not move (stage 9, M1-2c). Said in the block's log as each call is handed it.
        def geometry_at(t, said=False):
            config, words = g4follow.followed_config(coupled.geometry_at(t), coupled.coefficients, follow)
            if said:
                block.log_lines.extend(f"t {t:g} s: {w}" for w in words)
            return config
        block.geometry_at = lambda t: geometry_at(t, said=True)
    # What it answers for is `where` (wants, the surrogate, its regions); the bodies it is HANDED are the bridge's to
    # say, since one that builds the app's own geometry transports every body its connection gives matter (stage 8,
    # M2-14b; Gate's ruling of 22:53).
    handed = adapter.bodies_handed(regions, [r.name for r in coupled.regions])
    block.snapshot_at = lambda t, u: [r for r in _live_snapshots(coupled, t, u, solver, geometry_at)
                                      if r.name in handed]
    return block, None


def _follow_refused(use, options, spec):
    """Why an OpenMC connection's `follow` cannot be, or None (stage 9, M1-2c): the followed dimensions are a tube's
    (rmax, rmin, half_z), they move the cells the app builds from its own bodies, and only a body the transport holds
    matter in."""
    follow = options.get("follow")
    if not (isinstance(follow, list) and all(isinstance(n, str) for n in follow)) and not isinstance(follow, dict):
        return (f"{use.id}: follow is a list of the bodies whose followed dimensions the transport takes, or a map of "
                f"each to its rule (held, carries, stretches), not {follow!r}")
    try:
        g4follow.follow_rules(spec.config, follow)
    except g4follow.FollowError as error:
        return f"{use.id}: {error}"
    if options.get("geometry") != "app":
        return (f"{use.id}: follow moves the cells OpenMC builds from the app's own bodies (geometry: app); this "
                f"connection's cells are a model file's, which are not the app's to move")
    shapes = {v.get("name"): v.get("shape") for v in g4placement.volumes(spec.config)}
    for name in follow:
        if name not in (options.get("regions") or {}) or (options["regions"].get(name) or {}).get("void"):
            return (f"{use.id}: follow names {name}, a body the connection gives no matter; the followed dimensions "
                    f"are taken for a body the transport holds")
        if shapes.get(name) != "tube":
            return (f"{use.id}: follow names {name}, and {name} is a {shapes.get(name)}; the followed dimensions are "
                    f"a tube's (rmax, rmin, half_z)")
    return None


def _live_snapshots(coupled, t, u, solver=None, geometry_at=None):
    """Describe current inventory and geometry without mutating the study. `geometry_at`, where given, is the
    geometry this engine is handed (an OpenMC connection's followed one, stage 9 M1-2c); else the coupled model's."""
    solver = solver or {}
    atol = float(solver.get("atol", 1e-9))
    tolerances = solver.get("atol_by_state", {}) or {}
    geometry = (geometry_at or coupled.geometry_at)(t)
    volumes = {v["name"]: v for v in g4placement.volumes(geometry)}
    # the space cut out of each body there, by the rule its start's was cut by: a copy of the region keeps the start's
    # cut, and a body grown into its cutters was handed its mass over a volume its cell has not got (stage 9, M1-5)
    cuts, refused = coupled.spec.cuts_at(geometry)
    # what the rule cannot cut there: a mass over a volume nobody can tell is refused (a study that runs was cut at
    # its written geometry - what could not be is a compile problem)
    if refused:
        raise SystemError(f"the geometry handed at t = {t:g} s cannot be cut: " + " ".join(refused))
    molecules = dict(getattr(coupled.spec, "molecules", {}))
    for body in coupled.regions:
        molecules.update({m.name: m for m in body.mixture.molecules()})
    snapshots = []
    state = coupled.last_state
    # the first amounts, against which an inventory is asked whether it moved (M2-14e)
    initial = coupled.initial_state() if state is not None and hasattr(coupled, "initial_state") else None
    for region in coupled.regions:
        live = copy.copy(region)
        live.volume = volumes.get(region.name, region.volume)
        live.cut = cuts[region.name]
        volume = live.volume_m3()
        if not math.isfinite(volume) or volume <= 0:
            raise SystemError(f"{region.name}: engine snapshot has invalid volume {volume}")
        mixture = region.mixture
        base = coupled.find("moles", region.name)
        mass = region.mass_kg()
        if base is not None and state is not None:
            # What the body holds, which is a sum over its cells where its
            # inventory has them. An engine is handed a body, not a cell.
            amounts = coupled.body_moles(state, region.name)
            components = []
            mass = 0.0
            for index, name in enumerate(coupled.species):
                amount = float(amounts[index])
                key = f"{coupled.name}:{coupled._names[base + index]}"
                # The tolerance is stated per state, and a body-wide amount
                # held cell by cell is a sum of that many states - so what it
                # is allowed to be negative by is that many tolerances, not
                # one. Otherwise a wall resolved finely enough is refused for
                # rounding that every cell was individually allowed.
                tolerance = float(tolerances.get(key, atol)) * max(
                    1, coupled.moles_cells(region.name))
                if not math.isfinite(amount) or amount < -tolerance:
                    raise SystemError(f"{region.name}: invalid inventory of {name}: {amount} mol")
                if amount <= 0:
                    continue        # only negative roundoff within absolute tolerance
                molecule = molecules.get(name)
                if molecule is None:
                    try:
                        molecule = g4molecule.lookup(name)
                    except (ValueError, KeyError) as exc:
                        raise SystemError(
                            f"{region.name}: cannot describe evolved species {name!r} "
                            "to an engine; define its molecular formula") from exc
                    if molecule.name != name:
                        molecule = copy.copy(molecule)
                        molecule.name = name
                components.append((molecule, amount))
                mass += amount * molecule.molar_mass / 1000.0
            if components:
                # an inventory still at its first amounts has moved no mass (M2-14e)
                unmoved = initial is not None and [float(a) for a in amounts] == [
                    float(a) for a in coupled.body_moles(initial, region.name)]
                mass, density = _held(region, mass, volume, unmoved)
                mixture = g4molecule.Mixture(components, density=density)
            else:
                snapshot = g4engine.RegionSnapshot(
                    region.name, volume_m3=volume, mass_kg=0.0, density=0.0,
                    temperature=_live_temperature(coupled, u, region)
                    if _live_temperature(coupled, u, region) is not None else region.temperature)
                snapshots.append(snapshot)
                continue
        else:
            mixture = copy.copy(mixture)
            mass, mixture.density = _held(region, mass, volume, unmoved=True)
        live.mixture = mixture
        snapshot = g4engine.RegionSnapshot.from_region(
            live, temperature=_live_temperature(coupled, u, region))
        # This protocol retains its documented g/cm3 density convention: the density is the mixture's as handed, both
        # it and the mass by the one rule `_held`.
        snapshot.mass_kg = mass
        snapshot.density = mixture.density
        snapshots.append(snapshot)
    return snapshots


def _held(region, mass, volume, unmoved):
    """
    (mass in kg, density in g/cm3) an engine is handed for a body: where nothing moved its mass (`unmoved`: no
    inventory, or one still at its first amounts) or its volume (its volume the one stated), the mass and the density
    its mixture states, as doubles; otherwise `mass` - kept (M1c) or summed from its inventory - over the volume it has
    now. Dividing the stated mass back by the stated volume does not give the stated density to the last bit, and an
    engine handed 8.969999999999999 for a stated 8.97 is handed a number nobody said (stage 8, M2-14e: on ea92bff
    seventeen of KRUSTY's forty-one bodies, and OpenMC's random walk moved with them).
    """
    if unmoved and volume == region.volume_m3():
        return region.mass_kg(), region.mixture.density
    return mass, mass / volume / 1000.0


def _live_temperature(coupled, u, region):
    """
    The temperature to describe a body with when calling an engine.

    Whatever the model has reached, if the model solves for it; the body's own
    starting value if nothing does. Reading it off the input dictionary alone
    returns None the moment the engine has no temperature port, and None turns
    into the starting value further down - which is how a frozen snapshot ends
    up looking like a live one.
    """
    port = g4domain.port_name("temperature", region.name)
    if port in u:
        return u[port]
    slot = coupled.find("temperature", region.name)
    if slot is not None and coupled.last_state is not None:
        return coupled.last_state[slot]
    return None


def _adapter_for(use, spec, runtime_config):
    """
    Which adapter satisfies this engine.

    Native bridges are selected by engine id. Explicit table, command and
    analytic overrides remain available for existing studies. Which one, in
    the one order `g4engine.adapter_class` keeps - the order the one rule for
    a name reads a use's settings by, too (stage 6b, review 8, B1).
    """
    params = dict(use.params)
    kind = g4engine.adapter_class(use.engine, params)
    if kind is g4engine.Geant4Adapter:
        adapter = g4engine.Geant4Adapter(_ident(use.id), params)
        adapter.spec = spec
        adapter.runtime_config = runtime_config or spec.config
        return adapter, None
    if kind is g4engine.TableAdapter:
        return g4engine.TableAdapter(_ident(use.id), params,
                                     produces=use.produces), None
    if kind is g4engine.CommandAdapter:
        return g4engine.CommandAdapter(_ident(use.id), params,
                                       produces=use.produces,
                                       needs=params.get("needs", [])), None
    if kind is g4engine.AnalyticAdapter:
        shapes = {quantity: tuple(entry)
                  for quantity, entry in (params.get("shapes") or {}).items()
                  if isinstance(entry, (list, tuple))}
        return g4engine.AnalyticAdapter(_ident(use.id), params,
                                        produces=use.produces,
                                        needs=params.get("needs", []),
                                        formulas=params.get("formulas") or {},
                                        shapes=shapes,
                                        cells=params.get("cells", 0),
                                        shape_axis=params.get("shape_axis")), None
    if kind is not None:
        return g4engine.make_adapter(use.engine, _ident(use.id), params), None
    entry = g4catalog.engine(use.engine)
    label = entry.label if entry else use.engine
    return None, (f"{label} has no adapter behind it. Give it a command to run "
                  f"or a table to read, and it can take part.")


def _wire(plan):
    """One connection per coupling the resolver derived."""
    model, coupled = plan.model, plan.coupled
    inputs = set(coupled.input_names())

    for coupling in plan.study.couplings:
        if coupling.source in ("system",) or coupling.source.startswith("stated:"):
            continue                    # a property, or already a constant
        if coupling.source.startswith("load:"):
            continue                    # handled by _applied_sources
        if coupling.source in plan.stated:
            # A number the user gave. _stated_sources has already connected it
            # if there was one to connect; a value of zero is an answer, not a
            # failure, and the note below says so.
            continue
        target_port = g4domain.port_name(coupling.quantity, coupling.where)
        if coupling.target.startswith("domain:"):
            if target_port not in inputs:
                continue                # provided inside the coupled model
            block = plan.engines.get(coupling.source)
            if (block is not None and block.surrogate is not None
                    and not block.is_post()     # refused below, by its wire
                    and coupling.quantity in block.surrogate.produces
                    and coupling.where in list(block.surrogate.regions) + ["*"]):
                # An engine's number reaches the model through its surrogate,
                # which `CoupledModel.input` asks before any wire. A wire
                # beside it carried nothing, and was drawn only once a study
                # had been re-resolved - so the study that came back was not
                # the one that was saved.
                continue
            destination = ("model", target_port)
        elif coupling.target in plan.engines:
            destination = (plan.engines[coupling.target].name, target_port)
        else:
            continue

        source = _source_of(plan, coupling)
        if source is None:
            plan.problems.append(
                f"{coupling.quantity} in {coupling.where}: nothing here "
                f"produces it, so {_short(coupling.target)} would read zero.")
            continue
        if model.connection_into(*destination) is not None:
            continue                    # already fed; sources are summed upstream
        # A use's stated lag on this input (stage 9, M1-2d): the wire carries its source's last answer, one macro
        # step late, and the body's stated start before any - between engines alone.
        lag, start = 0, None
        if coupling.target in plan.engines:
            lag, start, problem = _lag_of(plan, plan.engines[coupling.target], coupling.quantity, coupling.where,
                                          source[0])
            if problem:
                plan.problems.append(problem)
                continue
        # Its shape, where both ends have one, goes on a wire the system
        # draws beside it when the model is checked (`System._wire_shapes`).
        try:
            model.connect(source[0], source[1], destination[0], destination[1], lag=lag, start=start)
        except SystemError as e:
            plan.problems.append(str(e))
            continue


def _wire_mesh_input(plan, block, spec):
    """
    Values on a mesh, from an engine that has them, onto this engine's own mesh.

    Wired only where another engine publishes the same quantity on a mesh.
    Two engines mesh a body differently - that is the case this exists for -
    so the wire carries a mapping, and which mapping is the study's to say:
    `map` in this engine's parameters, by quantity. A study that has both ends
    and names none is refused here, rather than left to be refused at the
    first exchange, because an ambiguous connection is refused when it is
    compiled.
    """
    other = _engine_producing(plan, spec.name, exclude=block.name)
    if other is None:
        return
    quantity, _region = g4engine.split_port(spec.name)
    if quantity.endswith(".mesh"):
        quantity = quantity[:-len(".mesh")]
    use = next((u for u in plan.study.engine_uses
                if _ident(u.id) == block.name), None)
    maps = use.params.get("map") if use is not None else None
    stated = maps.get(quantity) if isinstance(maps, dict) else None
    as_given = quantity in (block.adapter.mesh_as_given() if block.adapter else ())
    if as_given and stated is not None:
        plan.problems.append(
            f"{block.name} reads {quantity} where the values arrive, onto its "
            f"own cells, and holds no mesh to carry them onto; the map "
            f"{stated!r} in its parameters has nowhere to go. Remove it.")
        return
    if stated is None and not as_given:
        plan.problems.append(
            f"{other} publishes {quantity} on a mesh, and {block.name} takes it "
            f"on a mesh of its own. Say how the values are carried between the "
            f"two: \"map\": {{\"{quantity}\": \"scaled-consistent:rbf\"}} in "
            f"{block.name}'s parameters, or 'conservative:...' to keep the sum "
            f"exact by construction.")
        return
    try:
        plan.model.connect(other, spec.name, block.name, spec.name, map=stated)
    except SystemError as error:
        plan.problems.append(str(error))


def _wire_surrogate_shapes(model, coupled, block):
    """
    The shape behind every number this engine's surrogate carries into the model.

    An engine feeding a domain does so through its surrogate, which carries a
    number - `CoupledModel.input` asks the surrogates before any wire - so the
    distribution behind that number needs a wire of its own, from the same
    engine, or it would not arrive. It used to be found by asking the engine
    directly, from a table the last engine registered for a quantity won,
    while the number came from the first engine's surrogate: two engines
    producing one quantity in one body put one engine's watts in the other's
    cells. Wired here in the order the surrogates are asked, so the first
    engine to produce a quantity is the one both its number and its shape come
    from, and the model says how the two stay one answer (`shape_of`).

    A postprocessor is left out: it answers only when the clock has ended, so
    its surrogate carries nothing during the run and neither does its shape.
    """
    if block.is_post():
        return
    for quantity, region in block.wants:
        if not region:
            continue
        shape = g4engine.profile_port_name(quantity, region)
        if (coupled.input_spec(shape) is None
                or block.output_spec(shape) is None
                or model.connection_into(coupled.name, shape) is not None):
            continue
        model.connect(block.name, shape, coupled.name, shape)


def _engine_of(study, domain, method):
    """The engine use a domain's method runs as: at the method's own usage,
    or the one the method adopted, set to another on the review page."""
    return next((use for use in study.engine_uses
                 if use.engine == method.engine
                 and (use.usage == method.usage or use.adopted_by == domain.id)),
                None)


def _check_one_mesh_answers(plan):
    """
    Refuse a goal on a body's `mesh_deficit` that no one mesh answers.

    The deficit is per engine mesh, never per body (stage 6b, Gate's G2): two
    engines that mesh one body each have their own, and a goal read by the
    end of a recorded name would take whichever the record happened to list
    first. So a goal on it - its own quantity, or its criterion's - in a body
    two meshing engines share is refused naming both; and one in a body no
    engine meshes is refused too, since nothing would answer it and nothing
    looks the same as a study that did not reach the question. Stage 7 makes
    the goal able to name its mesh.
    """
    study = plan.study
    bodies = [r.name for r in getattr(plan.coupled, "regions", ())]
    meshing = {name: block for name, block in sorted(plan.engines.items())
               if block.adapter is not None and block.adapter.makes_meshes()}
    said = set()
    for goal in study.goals:
        crit = g4study.goal_limit(goal).judged
        if "mesh_deficit" not in (goal.quantity, crit.quantity if crit else None):
            continue
        for body in goal.where or bodies:
            if body in said:
                continue
            said.add(body)
            engines = [name for name, block in meshing.items()
                       if body in block.regions]
            if len(engines) > 1:
                plan.problems.append(
                    f"the goal asks for mesh_deficit in {body}, and "
                    f"{' and '.join(engines)} each mesh {body} on a mesh of "
                    f"its own, so which mesh's deficit is meant is not said. "
                    f"A goal cannot name its mesh yet; it is refused rather "
                    f"than answered by whichever the record lists first.")
            elif not engines:
                plan.problems.append(
                    f"the goal asks for mesh_deficit in {body}, and nothing in "
                    f"this study solves {body} on a mesh of its geometry, so "
                    f"there is no deficit to report.")
            elif meshing[engines[0]].usage in ("post", "on_trigger"):
                # Its mesh is made when it is first asked - after the clock
                # has started, or never - so the record holds no deficit
                # until then and the goal would read nothing (stage 6b, M2's
                # first review, X2).
                plan.problems.append(
                    f"the goal asks for mesh_deficit in {body}, and "
                    f"{engines[0]}, which meshes {body}, is asked "
                    f"'{meshing[engines[0]].usage}' - after the clock has "
                    f"started, if at all - so the goal is asked before its "
                    f"mesh exists and would read nothing. Ask the engine "
                    f"before the clock (precompute or per_step), or take the "
                    f"goal off.")


def _check_one_writer(plan):
    """
    Refuse a quantity whose writers nothing reconciles.

    A value - a body's temperature, k - is written once (invariant 2), whoever
    writes it: the model and an engine, or two engines. Wiring used to settle
    two writers without a word: an engine that needed the number took the
    model's, or the first engine's, while its shape and its mesh came from
    the other.

    An amount - heat - differs in one way only. The model reads it by adding
    its own sources to one engine's surrogate, so the model's sources and one
    engine may both supply it where only the model reads it; study 15's heat
    load and Geant4's heat on the heatsink are that. Nothing else adds: an
    engine that reads the amount is handed the model's part or one engine's,
    never the sum, and nothing adds two engines' together - the second one's
    watts reached nothing. So an amount is refused with two engine writers,
    and with the model and an engine where an engine reads it. A residual is
    each solver's own. What is refused is refused here, at compile time, in the
    review page's words (invariant 4).
    """
    uses = {use.id: use for use in plan.study.engine_uses}
    labels = {block.name: uses[use_id].label()
              for use_id, block in plan.engines.items() if use_id in uses}

    def said(blocks):
        named = [labels.get(b, b) for b in blocks]
        return [f"'{n}' ({b})" if named.count(n) > 1 else f"'{n}'"
                for n, b in zip(named, blocks)]

    model_writers = {}
    for spec in plan.coupled.output_specs():
        if spec.rank != "scalar":
            continue
        quantity, region = g4engine.split_port(spec.name)
        model_writers[spec.name] = [
            f"'{d.label()}'" for d in plan.study.domains
            if (region is None or region in (d.where or [region]))
            and quantity in _provided_by(d)
            and not (d.spec() is not None and d.spec().engine)] or ["the model"]
    engine_writers, engine_readers, own_records = {}, {}, set()
    for block in plan.engines.values():
        for spec in block.output_specs():
            # A block's own record (stage 9, M1-3g) is its own: two blocks' are two records, not two writers.
            if spec.own_record:
                own_records.add(g4engine.split_port(spec.name)[0])
            elif spec.rank == "scalar":
                engine_writers.setdefault(spec.name, []).append(block.name)
        for spec in block.input_specs():
            if spec.rank == "scalar":
                engine_readers.setdefault(spec.name, []).append(block.name)
    # A live transport's own k is a check's number (stage 9, M1-3b): nothing reads it, so the reactivity stays the
    # model's and k_eff keeps its one writer.
    for name in sorted(engine_readers):
        quantity, _region = g4engine.split_port(name)
        if quantity in READ_BY_NOTHING:
            plan.problems.append(
                f"{' and '.join(said(engine_readers[name]))} would read {quantity}: {quantity} is a check's own "
                f"number, read by nothing - its engine's k is recorded beside the model's reactivity, never fed into "
                f"it. Take {quantity} out of what the engine needs.")
    # And the model: a domain whose REQUIRES holds it would have the model read it as an input (Gate's widening).
    model_reads = sorted({g4engine.split_port(spec.name)[0] for spec in plan.coupled.input_specs()}
                         & set(READ_BY_NOTHING))
    for quantity in model_reads:
        readers = sorted({getattr(d, "ID", type(d).__name__) for d in getattr(plan.coupled, "domains", ())
                          if quantity in tuple(getattr(d, "REQUIRES", ()))}) or ["the model"]
        plan.problems.append(
            f"the model's {', '.join(readers)} would read {quantity}: {quantity} is a check's own number, read by "
            f"nothing - it is recorded beside the model's reactivity, never fed into it.")
    # And a block's own record (stage 9, M1-3g): a cadenced engine's answered_at says which call its held answers
    # are, under the block's own name; nothing reads it, neither an engine nor the model.
    for name in sorted(engine_readers):
        quantity, _region = g4engine.split_port(name)
        if quantity in own_records:
            plan.problems.append(
                f"{' and '.join(said(engine_readers[name]))} would read {quantity}: {quantity} is a cadenced "
                f"engine's record of which call its answers are - its own record, read by nothing. Take {quantity} "
                f"out of what the engine needs.")
    for quantity in sorted({g4engine.split_port(spec.name)[0] for spec in plan.coupled.input_specs()}
                           & own_records):
        readers = sorted({getattr(d, "ID", type(d).__name__) for d in getattr(plan.coupled, "domains", ())
                          if quantity in tuple(getattr(d, "REQUIRES", ()))}) or ["the model"]
        plan.problems.append(
            f"the model's {', '.join(readers)} would read {quantity}: {quantity} is a cadenced engine's record of "
            f"which call its answers are - its own record, read by nothing, kept beside the run and never fed into "
            f"it.")
    blocks = {block.name: block for block in plan.engines.values()}
    for name in sorted(engine_writers):
        engines = engine_writers[name]
        model = model_writers.get(name, [])
        quantity, region = g4engine.split_port(name)
        entry = g4catalog.QUANTITIES.get(quantity)
        if entry is not None and entry.balance:
            continue
        amount = bool(entry is not None and entry.extensive)
        what = f"{quantity} in {region}" if region else quantity
        if len(engines) > 1 and amount:
            plan.problems.append(
                f"{what} would come from {' and from '.join(said(engines))}, "
                f"and nothing here adds two engines' {quantity} together: "
                f"whatever reads it would take one of them. Keep one engine for "
                f"it.")
        elif len(engines) > 1:
            plan.problems.append(
                f"{what} would be written by {' and by '.join(said(engines))}. "
                f"It has one writer; keep one of them.")
        elif model and not amount:
            plan.problems.append(
                f"{what} would be written by {' and by '.join(model)} in the "
                f"model and by {said(engines)[0]}. It has one writer; keep one "
                f"of them.")
        elif model:
            # A reader that takes the quantity's shape alone from the one engine
            # (stage 9, M1-2e) reads no second amount: its number is the
            # model's, and _check_live_shapes refuses it after the wiring
            # unless the engine's only wire of it into the reader is the mesh.
            readers = [b for b in engine_readers.get(name, []) if b not in engines
                       and not _shape_alone(blocks.get(b), quantity)]
            if readers:
                plan.problems.append(
                    f"{' and '.join(said(readers))} would read {what} from "
                    f"{' and '.join(model)} in the model and from "
                    f"{said(engines)[0]}, and an engine reading it is handed "
                    f"one of them, never their sum. Keep one source, or let "
                    f"only the model read it.")


def _shape_alone(block, quantity):
    """Whether this engine block takes `quantity`'s mesh as a shape alone."""
    adapter = getattr(block, "adapter", None)
    try:
        return adapter is not None and quantity in adapter.shape_alone()
    except Exception:
        return False


def _check_live_shapes(plan):
    """
    A reader that takes a quantity's shape alone (stage 9, M1-2e; Gate's
    ruling on M1-2e-3): after the wiring, for each body it takes the mesh of,
    the shape comes from ONE engine by the mesh wire alone, and the number
    from somewhere else - or it is refused by name. Said once each: where the
    number and the shape come from, and that the shaping engine's own scalar
    of the quantity is its tally's normalisation, not the power.
    """
    model = plan.model
    uses = {use.id: use for use in plan.study.engine_uses}
    labels = {block.name: uses[use_id].label()
              for use_id, block in plan.engines.items() if use_id in uses}
    for block in plan.engines.values():
        for quantity in (block.adapter.shape_alone() if block.adapter is not None else ()):
            reader = labels.get(block.name, block.name)
            for spec in block.input_specs():
                if spec.rank != "mesh_field" or g4engine.split_port(spec.name)[0] != f"{quantity}.mesh":
                    continue
                region = g4engine.split_port(spec.name)[1]
                shape = model.connection_into(block.name, spec.name)
                if shape is None or shape.src == "model":
                    plan.problems.append(
                        f"'{reader}' states heat_shape \"live\" for {region}, and no engine publishes {quantity} "
                        f"on a mesh of {region}: the shape it takes would have no source. Add an engine that "
                        f"answers {quantity} on a mesh of {region}, or state a shape file.")
                    continue
                shaper = labels.get(shape.src, shape.src)
                port = g4domain.port_name(quantity, region)
                number = model.connection_into(block.name, port)
                if number is None or number.src == shape.src:
                    plan.problems.append(
                        f"'{reader}' takes {quantity} in {region} as a shape from '{shaper}', and its number "
                        f"{'from the same engine' if number is not None else 'from nothing'}: the shape's watts are "
                        f"never the power. Give {quantity} in {region} a source of its own - the model's.")
                    continue
                others = [c.dst_port for c in model.connections
                          if c.src == shape.src and c.dst == block.name and c is not shape
                          and g4engine.split_port(c.dst_port)[0].split(".")[0] == quantity]
                if others:
                    plan.problems.append(
                        f"'{reader}' takes {quantity} in {region} as a shape from '{shaper}' by its mesh, and "
                        f"'{shaper}' is wired into it by {', '.join(sorted(others))} too: a shape has one wire.")
                    continue
                if number.src == "model":
                    whose = [d.label() for d in plan.study.domains
                             if region in (d.where or [region]) and quantity in _provided_by(d)
                             and not (d.spec() is not None and d.spec().engine)] or ["the model"]
                    source = f"the model ({', '.join(whose)})"
                else:
                    whose = [labels.get(number.src, number.src)]
                    source = f"'{whose[0]}'"
                plan.notes.append(
                    f"'{reader}': {quantity} in {region}, its number from {source}, its shape live from "
                    f"the mesh of '{shaper}', carried by {shape.map}.")
                plan.notes.append(
                    f"{port} of '{shaper}' is its own tally normalisation, not the power; the power is "
                    f"{', '.join(whose)}.")


# Quantities recorded and read by no engine or domain (stage 9, M1-3b).
READ_BY_NOTHING = ("k_live", "k_live_sigma")


def _provided_by(domain):
    cap, method = domain.cap(), domain.spec()
    if cap is None:
        return []
    return list(method.provides if method and method.provides else cap.provides)


def _wire_engine_inputs(plan):
    """
    Feed the engines what they said they need.

    This is the half of the data flow the resolver cannot derive: it reasons
    about what the *domains* require, and an engine's appetite is a property of
    the adapter behind it. Without this an engine asks for a temperature every
    step and is handed a zero, which looks exactly like a converged answer and
    is not one.

    The source may be the coupled model or another engine, and the code doing
    the connecting cannot tell the difference - which is what makes one engine
    feeding another an ordinary case rather than a special one.
    """
    model, coupled = plan.model, plan.coupled
    outputs = {p.name for p in coupled.output_specs()}
    for block in plan.engines.values():
        for spec in block.input_specs():
            port = spec.name
            if model.connection_into(block.name, port) is not None:
                continue
            if spec.rank == "mesh_field":
                _wire_mesh_input(plan, block, spec)
                continue
            if spec.rank != "scalar":
                # A shape is optional. The number beside it is wired below and
                # carries the answer either way, so a profile is connected only
                # where a producer really has one - the model or another engine,
                # in the same order the number is looked for - and never to a
                # constant, which would be a flat shape that nobody computed.
                lagged = _lagged_quantity(plan, block, port)
                if _shape_alone(block, g4engine.split_port(port)[0].rsplit(".", 1)[0]):
                    # Its shape is the mesh's (stage 9, M1-2e): a profile beside
                    # it would be a second one.
                    continue
                if port in outputs:
                    if lagged is None:
                        model.connect("model", port, block.name, port)
                else:
                    other = _engine_producing(plan, port, exclude=block.name)
                    if other is not None:
                        # A lagged number's shape is lagged too: one answer at two ranks; a shape has no start.
                        model.connect(other, port, block.name, port, lag=1 if lagged else 0)
                continue
            quantity, region = g4engine.split_port(port)
            lag, start, problem = _lag_of(plan, block, quantity, region,
                                          "model" if port in outputs else _engine_producing(plan, port,
                                                                                            exclude=block.name))
            if problem:
                plan.problems.append(problem)
                continue
            if port in outputs:
                model.connect("model", port, block.name, port)
                continue
            other = _engine_producing(plan, port, exclude=block.name)
            if other is not None:
                model.connect(other, port, block.name, port, lag=lag, start=start)
                continue
            body = coupled.region(region)
            if quantity == "temperature" and body is not None:
                name = _constant_named(model, f"initial_temperature_{_ident(region)}",
                                       body.temperature)
                model.connect(name, "out", block.name, port)
                plan.constants[port] = body.temperature
                continue
            plan.problems.append(
                f"{block.name} requires {quantity} in {region}, but no provider "
                "is connected. Add a source or a simulation that produces it.")


def _wire_engine_fields(plan):
    """
    Say out loud where a shape will not be able to follow its number.

    The wiring itself is `System._wire_shapes`, because the graph is the
    system's knowledge and a hand-built model deserves the same treatment.
    What is left here is the one thing the compiler can usefully say: a wire
    carrying an offset passes the number and not the distribution, since
    adding a constant to every cell of a total invents it once per cell.
    """
    model = plan.model
    for block in plan.engines.values():
        offsets = []
        for port in (p.name for p in block.input_specs()):
            connection = model.connection_into(block.name, port)
            if connection is not None and connection.offset:
                offsets.append(f"{connection.src}.{connection.src_port} -> {port}")
        if offsets:
            plan.notes.append(
                f"{block.name} reads " + ", ".join(offsets) + " across a wire "
                "with an offset, so it receives those as numbers only; a "
                "distribution cannot cross an offset without being distorted.")


def _mark_deposited_heat(plan):
    """A single engine may report the same deposition in both Gy/s and W."""
    equivalent = {block.name for block in plan.engines.values()
                  if block.adapter.p("heat_includes_dose", block.adapter.HEAT_INCLUDES_DOSE)}
    for region in plan.coupled.regions:
        heat = plan.model.connection_into("model", g4domain.port_name("heat_source", region.name))
        dose = plan.model.connection_into("model", g4domain.port_name("dose_rate", region.name))
        if heat is not None and dose is not None and heat.src == dose.src:
            # Require an engine as source: two independent ordinary signals
            # sharing a block need not describe the same physical deposition.
            if (heat.src in equivalent and heat.scale == dose.scale == 1.0
                    and heat.offset == dose.offset == 0.0):
                plan.coupled.dose_in_heat_source.add(region.name)


def _wire_goal_reductions(plan):
    """
    A goal that names a number of a field gets a block that makes that number.

    Stage 4. A solver's field holds more than one answer to "the
    stress in this part" - the largest, the mean, the value at the bolt hole -
    and a bridge used to pick one on the way out, unseen. Now the study names
    it on the goal, and the compiler puts a `g4blocks.Reduction` after the
    field: named for the quantity, the body and the rule, so the goal's answer
    can only be read from the block that made it.

    The field comes from whatever publishes the quantity in that body, in the
    order a goal's own number is looked for: the model's profile first, then
    an engine's values on a mesh, then an engine's profile.

    And a goal that names no number, on a quantity an engine answers as values
    on a mesh, is refused. An amount has one number, its sum, and is not asked
    about; a value on a mesh has several, and which one the question is about
    is the study's to say rather than the reader's to guess.
    """
    model = plan.model
    plan.goals_reached = True
    for goal in plan.study.goals:
        regions = goal.where or [r.name for r in plan.coupled.regions]
        if not goal.reduce:
            _goal_names_no_number(plan, goal, regions)
            continue
        try:
            # A bare share takes its limit from the goal's criterion, and a
            # reader of the record completes it the same way (stage 7).
            how = g4reduce.parse(g4reduce.of_goal(goal))
        except g4reduce.ReductionError as error:
            plan.problems.append(f"the goal on {goal.quantity}: {error}")
            continue
        entry = g4catalog.quantity(goal.quantity)
        unit = entry.unit if entry else ""
        if entry is not None and entry.scope == "global":
            # One number for the whole model has no values at places to take
            # a rule's number of, in any body: refused at the goal, and not a
            # question on each body (stage 7, review 1, F4).
            plan.problems.append(
                f"the goal asks for {how.describe()} of {goal.quantity}, and "
                f"{goal.quantity} is one number for the whole model, with no "
                f"values at places to take that of: take the rule (\"reduce\") "
                f"off the goal, and it reads that number")
            continue
        refused = _limit_refused(goal, how, unit)
        if refused:
            plan.problems.append(refused)
            continue
        for region in regions:
            source = _field_source(plan, goal.quantity, region)
            if source is None:
                asked = next((o for o in plan.study.open if o.kind == "field"
                              and (o.quantity, o.where) == (goal.quantity,
                                                            region)), None)
                plan.problems.append(
                    f"the goal asks for {how.describe()} of {goal.quantity} in "
                    f"{region}, which is an open question of this study: "
                    f"{asked.question}" if asked is not None else
                    f"the goal asks for {how.describe()} of {goal.quantity} in "
                    f"{region}, and nothing in this study publishes "
                    f"{goal.quantity} there as a field - a profile or values on "
                    f"a mesh - so there is nothing to take that number from.")
                plan.by_object[len(plan.problems) - 1] = _not_a_field(
                    plan, goal, region, how, plan.problems[-1])
                continue
            producer, port, rank = source
            if rank != "mesh_field" and (how.face is not None
                                         or how.operator in g4reduce.OVER):
                # A face's points or cells with a volume are a mesh's: a
                # profile answers the quantity as a field, but not this
                # question of it - refused by object like any field the goal
                # cannot be asked of, so the go-back and the field question
                # see it (stage 7).
                asked = next((o for o in plan.study.open if o.kind == "field"
                              and (o.quantity, o.where) == (goal.quantity,
                                                            region)), None)
                plan.problems.append(
                    f"the goal asks for {how.describe()} of {goal.quantity} in "
                    f"{region}, which is an open question of this study: "
                    f"{asked.question}" if asked is not None else
                    f"the goal asks for {how.describe()} of {goal.quantity} in "
                    f"{region}, which is asked of a mesh - a named face's "
                    f"points, or cells with a volume - and {goal.quantity} "
                    f"there is a profile, cells along one line through the "
                    f"body.")
                plan.by_object[len(plan.problems) - 1] = _not_a_field(
                    plan, goal, region, how, plan.problems[-1])
                continue
            name = g4reduce.block_name(goal.quantity, region, how)
            existing = model.blocks.get(name)
            if existing is not None:
                # Shared only when it is the same number, judged by what the
                # number is rather than by the name it was given.
                built = getattr(existing, "p", lambda key, default=None: None)
                try:
                    same = (g4reduce.identity(built("quantity"), built("region"),
                                              built("how"))
                            == g4reduce.identity(goal.quantity, region, how))
                except g4reduce.ReductionError:
                    same = False
                if not same:
                    plan.problems.append(
                        f"the goal on {how.describe()} of {goal.quantity} in "
                        f"{region} would be recorded under {name}, which already "
                        f"holds a different number; two answers under one name "
                        f"would be read as one.")
                continue            # two goals asking one number share its block
            reduction = g4blocks.Reduction(name, {
                "how": g4reduce.of_goal(goal), "rank": rank,
                "quantity": goal.quantity,
                "region": str(region), "unit": unit})
            # An engine's field is there once it has answered, or never: the
            # block is told which engine, so that a field still missing after
            # an answer is refused by name rather than read as 0.0.
            reduction.producer = (model.blocks.get(producer)
                                  if producer != "model" else None)
            model.add(reduction)
            try:
                model.connect(producer, port, name, "in")
            except SystemError as error:
                plan.problems.append(str(error))
                continue
            plan.reductions[(goal.quantity, region, how.text())] = name


def _limit_refused(goal, how, unit):
    """
    Why a goal's share over a limit cannot be made as it is written, or ''
    (stage 7, Gate's G5): a limit written or taken from the goal's
    criterion, in the quantity's own catalogue unit - no conversion is made,
    so a number with no unit where the quantity has one, or in another unit,
    is refused; and a criterion on another quantity gives no limit for this
    one.
    """
    if how.operator not in g4reduce.OVER:
        return ""
    if how.limit is None:
        crit = g4study.goal_limit(goal).judged
        if crit is not None and crit.quantity != goal.quantity:
            return (f"the goal asks for {how.describe()} of {goal.quantity}, "
                    f"and its criterion {crit.id} is on {crit.quantity}, not "
                    f"{goal.quantity}: write the limit, as "
                    f"{how.operator}(value {unit or 'with no unit'})")
        if crit is not None and crit.compare != "max":
            # Stage 7, milestone 2's review, H2: the share over a minimum is
            # the share that meets it.
            return (f"the goal asks for {how.describe()} of {goal.quantity}, "
                    f"and its criterion {crit.id} is a minimum - "
                    f"{goal.quantity} must stay above {crit.value:g}"
                    f"{' ' + crit.unit if crit.unit else ''} - so the share "
                    f"over it is the share that meets it, not the share that "
                    f"breaks it. The share below a minimum is not asked here; "
                    f"write the limit, as {how.operator}(value "
                    f"{unit or 'with no unit'}), if the share over it is what "
                    f"is meant")
        return (f"the goal asks for {how.describe()} of {goal.quantity} and "
                f"names no limit: write one, as {how.operator}(value "
                f"{unit or 'with no unit'}), or give the goal a criterion on "
                f"{goal.quantity}")
    if how.unit != unit:
        written = f"in {how.unit}" if how.unit else "with no unit"
        wanted = f"in {unit}" if unit else "with no unit"
        return (f"the goal's limit {how.text()} is {written}, and "
                f"{goal.quantity} is {wanted} in the catalogue: write it "
                f"{wanted} - no unit is converted here")
    return ""


def _not_a_field(plan, goal, region, how, words):
    """
    The refusal of a goal's named number of a field that nothing publishes as
    one in `region`, by object (stage 7).

    Unfit, and traced to its record, where a domain answers the quantity
    there as one number: that method cannot answer the question, whatever it
    is given - the go-back sets it aside if the resolver chose it, and a
    study's own choice stays and is asked about (`g4study`'s field
    question). Where no domain answers it - an engine's number, a load, or
    nothing - it is nobody's to go back on.
    """
    domain = _producer_of(plan, goal.quantity, region)
    record = next((entry for built, entry in plan.made if built is domain),
                  None)
    return Refusal(words, record=record, domain=domain,
                   kind="unfit" if record is not None else None,
                   region=region, step="wiring",
                   field=(goal, goal.quantity, region, how.text()))


def _producer_of(plan, quantity, region):
    """The domain of the model that answers `quantity` in `region`, or None:
    one that provides it there, or publishes it there."""
    coupled = plan.coupled
    for domain in getattr(coupled, "domains", ()):
        try:
            places = [r for r in domain.regions(coupled) if r.name == region]
            if not places:
                continue
            if (quantity in (getattr(domain, "PROVIDES", ()) or ())
                    or quantity in domain.publishes(coupled, places[0])):
                return domain
        except Exception:
            continue
    return None


def _field_source(plan, quantity, region):
    """
    (block, port, rank) publishing a quantity in a body as a field, or None.

    An engine's port counts only where its bridge says a call fills it
    (`EngineBlock.sends_field`): a profile port is declared for every quantity
    an engine answers in a body, filled or not, and a goal's number taken
    from one no call fills was 0.0 (stage 7, review 1, F1).
    """
    profile = g4system.profile_port_name(quantity, region)
    if plan.coupled is not None and plan.coupled.output_spec(profile) is not None:
        return "model", profile, "profile"
    mesh = g4system.mesh_port_name(quantity, region)
    for block in plan.engines.values():
        if (block.output_spec(mesh) is not None
                and _sends(block, quantity, region, "mesh_field")):
            return block.name, mesh, "mesh_field"
    for block in plan.engines.values():
        if (block.output_spec(profile) is not None
                and _sends(block, quantity, region, "profile")):
            return block.name, profile, "profile"
    return None


def _sends(block, quantity, region, rank):
    """Whether a call of an engine fills that port, asked of its bridge; a
    block that is no engine answers what it declares, from its own outputs."""
    asked = getattr(block, "sends_field", None)
    return True if asked is None else asked(quantity, region, rank)


def _goal_names_no_number(plan, goal, regions):
    """Refuse a goal on a value an engine answers on a mesh that names no number."""
    entry = g4catalog.quantity(goal.quantity)
    if entry is not None and entry.extensive:
        return                      # an amount's one number is its sum
    for region in regions:
        if (plan.coupled is not None and plan.coupled.output_spec(
                g4domain.port_name(goal.quantity, region)) is not None):
            continue                # the goal reads the model's own number
        mesh = g4system.mesh_port_name(goal.quantity, region)
        engine = next((b for b in plan.engines.values()
                       if b.output_spec(mesh) is not None), None)
        if engine is None:
            continue
        adapter = getattr(engine, "adapter", None)
        if adapter is not None and adapter.mesh_kind(goal.quantity) == "total":
            continue                # its connection says each place holds an amount
        producer = engine.name
        plan.problems.append(
            f"{producer} answers {goal.quantity} in {region} as values on a "
            f"mesh, and the goal does not say which number of them it is "
            f"about - the largest, the mean by volume, the mean over a face, or "
            f"the value at a place. Name it on the goal: \"reduce\": \"max\", "
            f"\"volume_mean\", \"surface_mean(face)\" or \"probe(x, y, z)\" in "
            f"metres.")
        return


def _engine_producing(plan, port, exclude=None):
    for name, block in plan.engines.items():
        if block.name == exclude:
            continue
        if port in {p.name for p in block.output_specs()}:
            return block.name
    return None


def _source_of(plan, coupling):
    """Which block and port supply this quantity."""
    port = g4domain.port_name(coupling.quantity, coupling.where)
    if coupling.source.startswith("engine:"):
        block = plan.engines.get(coupling.source)
        if block is None:
            return None
        names = {p.name for p in block.output_specs()}
        if port in names:
            return (block.name, port)
        if coupling.quantity in names:
            return (block.name, coupling.quantity)
        return None
    if coupling.source.startswith("domain:"):
        domain = next((d for d in plan.study.domains if d.id == coupling.source), None)
        method = domain.spec() if domain else None
        if method and method.engine:
            use = _engine_of(plan.study, domain, method)
            block = plan.engines.get(use.id) if use is not None else None
            if block and port in {p.name for p in block.output_specs()}:
                return block.name, port
        names = {p.name for p in plan.coupled.output_specs()}
        return ("model", port) if port in names else None
    return None


def _short(provider):
    return g4study._short(provider)


def _ident(name):
    out = "".join(c if (c.isalnum() or c == "_") else "_" for c in str(name))
    return out.strip("_") or "x"
