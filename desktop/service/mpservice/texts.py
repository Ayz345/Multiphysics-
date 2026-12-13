"""
Every sentence the service itself owns, under a stable key, in English.

A sentence is handed to the UI as a Text object:

    {"key": "A1.prompt", "text": "What do you want to find out?", "source": "app"}

A sentence that comes from the physics core - the catalogue's questions,
limits and notes, the resolver's questions, the compiler's refusals - is
handed over verbatim and never translated:

    {"key": null, "text": "...", "source": "core", "from": "g4catalog.Load.question"}

The UI translates app sentences by key (English and
Turkish tables); core sentences are shown as they are. Keys never change
meaning; a new wording gets a new key.
"""

TEXTS = {
    # -- stations ----------------------------------------------------------
    "station.system": "The system",
    "station.question": "The question",
    "station.model": "The model",

    # -- A1 ----------------------------------------------------------------
    "A1.prompt": "What do you want to find out?",
    "A1.why": "This sentence stays at the top to the end; the answer is given to it.",
    "A1.example.1": "Does the fuel go over 800 °C?",
    "A1.example.2": "Will this vessel last 40 years?",
    "A1.default_title": "Untitled study",

    # -- A2 ----------------------------------------------------------------
    "A2.prompt": "What parts is it made of?",
    "A2.why": "Everything else is asked about these parts.",
    "A2.required": "Add at least one part to go on.",
    "A2.shape.box": "Box",
    "A2.shape.tube": "Cylinder / tube",
    "A2.shape.sphere": "Sphere",
    "A2.shape.layered": "Layered",
    "A2.shape.file": "From a file",
    "A2.shape.file.not_here": "Importing a CAD or mesh file is not offered here yet.",
    "cad.file.not_readable": "{file}: a part is read from {kinds}.",
    "cad.file.missing": "There is no file at {file}.",
    "cad.unit.step_declares": "A STEP file carries its own length unit; that unit is used.",
    "cad.unit.brep_needs": "A BREP file has no unit: say whether its numbers are mm, cm or m.",
    "cad.look.check_size": "Check that the size matches the unit you chose.",
    "cad.name.taken": "These names are taken or repeated: {names}. Give another name.",
    "cad.surface.not_a_part": "{name} is not a part from a file.",
    "cad.operand.shape": "Piece {n}: a piece is one of {shapes}.",
    "cad.combine.op": "{op}: the pieces are cut, fused or intersected ({ops}).",
    "cad.combine.two": "A combined part takes one piece and at least one more.",
    "cad.rule.turned": "Piece {n}: a turned piece is placed by its position, not by a rule.",
    "cad.rule.no_target": "Piece {n}: {ref} is not an earlier, unturned piece to place it against.",
    "cad.rule.spread_needs_on": "Piece {n}: copies are spread over a face: say which (on).",
    "cad.rule.spread": "Piece {n}: spread at least 2 copies along an axis that lies in the face.",
    "cad.rule.no_room": "Piece {n}: {count} copies do not fit side by side on that face.",
    "cad.rule.face": "Piece {n}: {face} is not a face (x-, x+, y-, y+, z-, z+).",
    "cad.rule.through": "Piece {n}: right through takes a tube centred on the piece it cuts.",
    "steps.none": "A part is made of at least one step.",
    "steps.bad": "Step {n} cannot be read.",
    "steps.pattern.bad": "Step {n}: these copies cannot be read.",
    "steps.pattern.count": "Copies: from 2 to {most}.",
    "steps.pattern.no_room": "{name}: {count} copies do not fit side by side.",
    "steps.cut.misses": "{name} does not reach the part.",
    "steps.refused": "With {name} this is not one solid.",
    "steps.not_here": "{name} is not made of steps.",
    "steps.file.one": "{file} holds {count} solids; a step takes a file of one.",
    "steps.file.mirror": "{name}: a file's solid is not mirrored.",
    "steps.draft.none": "No part is being built.",
    "steps.draft.first": "The first step stays while others stand on it.",
    "steps.place.target": "There is no step {ref} to place it against.",
    "steps.place.turned": "{name}: a turned step is placed by its position.",
    "steps.place.distance": "A distance from an edge needs a number and a unit.",
    "steps.place.needed": "{name}: say where it stands.",
    "steps.sketch.bad": "This drawing cannot be read.",
    "steps.sketch.open": "The drawing is open: close it before it is pulled or turned.",
    "steps.sketch.empty": "Nothing is drawn.",
    "steps.sketch.axis": "The axis is one of the drawing's straight lines.",
    "steps.edges.first": "Edges are rounded on a part that is there: add a step first.",
    "steps.edges.size": "The size is a length above 0.",
    "steps.edges.none": "Pick at least one edge.",
    "steps.edges.bad": "A picked edge cannot be read: pick it again.",
    "steps.draw.number": "The {what} needs a length above 0, with its unit.",
    "steps.draw.where": "Say where it is drawn: on a face (x-, x+, y-, y+, z-, z+) or a plane (xy, xz, yz).",
    "steps.draw.no_face": "There is no part yet: draw on one of its planes (xy, xz, yz).",
    "steps.draw.shape": "A shape is a rectangle (w, h), a circle (d) or a slot (length, width).",
    "steps.draw.slot": "A slot is longer than it is wide.",
    "steps.draw.length": "Say how far it is pulled.",
    "steps.export.kind": "A part is written as a STEP file (.step, .stp) or an STL file (.stl).",
    "steps.export.folder": "There is no folder {folder}.",
    "steps.export.empty": "There is no part to write yet: add a step first.",
    "steps.export.failed": "The part could not be written as a file.",
    "steps.edges.which": "Edges are picked as upright, top, bottom or all.",
    "steps.edges.missing": "The part has no such edges to round.",
    "steps.name.extrude": "Extrusion",
    "steps.name.revolve": "Revolution",
    "steps.name.round": "Fillet",
    "steps.name.bevel": "Chamfer",
    "steps.part.name": "Part",
    "steps.name.box": "Box",
    "steps.name.tube": "Cylinder",
    "steps.name.sphere": "Sphere",
    "A2.contacts": "{count} contacts found",
    "A2.contacts.one": "{count} contact found",
    "A2.contacts.other": "{count} contacts found",

    # -- A3 ----------------------------------------------------------------
    "A3.prompt": "What is {body} made of?",
    "A3.prompt.list": "What are the parts made of?",
    "A3.why": "What fills a part decides its properties: density, heat capacity, conductivity.",
    "A3.option.library": "From the library",
    "A3.option.mine": "From my materials",
    "A3.option.custom": "Define it myself",
    "A3.option.empty": "Empty",
    "A3.required": "Give at least one part something to be made of.",
    "A3.pick_or_empty": "Pick what it is made of, or leave it empty on purpose.",
    "A3.no_default": "There is no material to accept by default: a part is filled with what you pick, or left empty because you say so.",
    "A3.dropped": "What was stated for {body} is not carried to {what}: {items} - state it again if it still holds.",

    # -- A4 ----------------------------------------------------------------
    "A4.prompt": "What temperature does it start at?",
    "A4.why": "Every part starts here; the model works out what happens next.",
    "A4.per_body": "Different for each part",
    "A4.fixed.prompt": "Is any part held at a fixed temperature from outside?",
    "A4.fixed.why": "A held part is not solved for: it stays where it starts, like a coolant or the surroundings.",
    "A4.fixed.none": "None",
    "A4.refusal.not_above_zero": "The temperature must be above 0 K.",
    "A4.refusal.not_a_number": "{text!r} is not a number.",

    # -- B1 ----------------------------------------------------------------
    "B1.prompt": "What kind of question is this?",
    "B1.why": "Not what physics - what you are trying to find out. It changes what follows.",
    "B1.family.see": "I want to see what will happen",
    "B1.family.limit": "Does it cross a limit, and when?",
    "B1.family.value": "I am looking for the right value",
    "B1.family.change": "What happens if something changes?",
    "B1.family.trust": "Can I trust the answer?",
    "B1.not_built": "Not built yet: nothing can run this kind of study.",

    # -- B2 ----------------------------------------------------------------
    "B2.quantity.prompt": "What is your question about?",
    "B2.quantity.why": "Pick the quantity your sentence is about, such as the temperature. What you want to see of it - one number, a curve, a map or all the data - is asked next.",
    "B2.where.prompt": "Where?",
    "B2.where.why": "Which parts the number is read in.",
    "B2.where.anywhere": "Anywhere it applies",
    "B2.reduce.prompt": "Which value?",
    "B2.reduce.why": "A part's number can be its largest, its mean, or its value at a place.",
    "B2.reduce.own": "The part's own number",
    "B2.at.prompt": "When?",
    "B2.at.why": "At any moment of the run, or at one moment.",
    "B2.at.any": "At any moment during the run",
    "B2.at.one": "At one moment",
    "B2.more.prompt": "Is there anything else you want to know?",
    "B2.more.why": "Each thing you want to know is one goal.",
    "B2.more.add": "Yes, add another",
    "B2.more.done": "No, go on",
    "B2.refusal.unknown_quantity": "{name!r} is not a quantity the catalogue holds.",
    "B2.refusal.unknown_body": "{name!r} is not a part of this system.",
    "B2.refusal.reduce_global": "{name} is one number for the whole model, so it has no largest value or mean over a part.",
    "B2.refusal.not_a_time": "The time is not a number of seconds.",

    # -- B3 ----------------------------------------------------------------
    "B3.prompt": "Is there a limit beyond which this counts as bad?",
    "B3.why": "With a limit the answer is a pass or a fail with its margin.",
    "B3.option.none": "No, I only want to see the value",
    "B3.option.yours": "Yes, I have my own limit",
    "B3.option.material": "The material's own limit",
    "B3.option.catalogue": "A criterion from the catalogue",
    "B3.material.note": "Followed at compile where the part's material states one; it cannot be chosen here.",
    "B3.placeholder": "This is a placeholder - write your own value.",
    "B3.required": "This kind of study needs a limit.",
    "B3.sense.not_above": "Must not go above",
    "B3.sense.not_below": "Must not go below",
    "B3.outranked": "Picked, but another limit judges this goal: your own limit comes first, then the material's, then the catalogue's - here the {source} limit judges it.",
    "B3.account.nothing": "nothing judges it - it reports a number",

    # -- B4 ----------------------------------------------------------------
    "B4.prompt": "How long shall we watch it?",
    "B4.why": "The time the system lives through in the run.",
    "B4.refusal.not_above_zero": "A duration must be above 0.",
    "B4.output_every_not_read": "Kept in the study but not read by the core: a run records a sample at every macro step (dt), so the record interval is the step (g4compile._solver_from passes no output_every).",

    # -- B5 ----------------------------------------------------------------
    "B5.prompt": "Is anything acting on it from outside?",
    "B5.why": "A condition set here settles it: the app stops asking where it comes from.",
    "B5.where.all": "Every part",
    "B5.refusal.unknown_load": "{name!r} is not a load the catalogue holds.",

    # -- B6 ----------------------------------------------------------------
    "B6.prompt": "Do you already have any data?",
    "B6.why": "Measurements make a fit possible; a baseline makes a comparison possible.",
    "B6.option.none": "No",
    "B6.required.measurement": "This kind of study needs a measurement file to match.",
    "B6.required.baseline": "This kind of study needs a previous run to compare against.",
    "B6.refusal.unknown_kind": "{kind!r} is not a kind of data this app keeps.",

    # -- B7 ----------------------------------------------------------------
    "B7.prompt": "What will you use this result for?",
    "B7.why": "It moves which method is recommended underneath, and how loudly the last page speaks.",

    # -- C -----------------------------------------------------------------
    "C0.prompt": "Work out the model",
    "C0.why": "The app turns your goals into the physics that answers them, and asks what it cannot decide.",
    "C1.why": "Asked because: {why}.",
    "C1.option.none": "Nothing - leave it at zero",
    "C1.option.none.hint": "Legitimate, and often right. It stays out of the model.",
    "C1.option.value": "State a value",
    "C1.option.value.hint": "A stated value has no transport behind it. It is exactly as good as your estimate.",
    "C1.not_built": "Not built yet - it is described here, but nothing can work it out.",
    "C1.field.exits": "Change how it is computed, add the engine to the study, or take the rule off the goal. Until then the goal cannot be answered as it is asked.",
    "C1.field.exit.method": "Change the method",
    "C1.field.exit.engine": "Add an engine",
    "C1.field.exit.reduce": "Take the rule off the goal",
    "C1.zeros.prompt": "I did not ask about these: each is zero, or an assumption",
    "C1.zeros.why": "None of these stops the study. Each says what was taken; open one to answer it.",
    "C1.zeros.provisional": "assumed: {label}",
    "C1.zeros.zero": "stays zero",
    "C1.refusal.not_a_number": "{text!r} is not a number. Type a plain figure such as 2.5, or 2.5e3 - no units.",
    "C1.refusal.not_an_option": "{answer!r} is not one of the choices of this question.",
    "C1.refusal.field": "A field question is answered by a method that publishes the field, never by a value.",
    "C2.prompt": "What changes between the runs?",
    "C2.why": "This kind of study runs the model more than once; say what moves.",
    "C2.prompt.compare": "What is the difference between A and B?",
    "C2.why.compare": "A runs at the low end of each entry, B at the high end.",
    "C2.samples.prompt": "How many tries?",
    "C2.samples.why": "Each try is one run of the model.",
    "C2.refusal.unknown_target": "{target!r} is not something this study can vary.",
    "C2.refusal.kind": "{kind!r} is not a way to vary something.",
    "C3.prompt": "This is what would run",
    "C3.why": "Worked out from your goals. Every method says why it is here.",
    "C4.prompt": "And this is what it will not tell you",
    "C4.why": "Every limit here is quoted from the method that was chosen.",
    "C4.sound_but_missing": "The study is sound. This machine is missing what it needs to run:",
    "C4.also_missing": "Also missing on this machine:",
    "C4.ready": "Yes, it can run.",
    "C4.not_yet": "Not yet:",
    "C4.nothing_missing": "Nothing. Every quantity has an owner.",
    "C4.cost.estimate": "No time or disk estimate: none is made before a run.",
    "C4.no_spec": "This study carries no system, so it cannot be compiled.",
    "C4.not_exercised": "{the start the service refused, as the compile reported it}",
    "C4.not_exercised_state": "Not decided here: working this study out would start a separate program (a solver or a helper process), which this app does not start in its current safety setting.",

    "C1.field.title": "{quantity} in {where} is not a field here",
    "C1.blocking_hint": "Leave it at nothing and it stays zero.",
    "model.why_absent": "The file states no reason for this method.",
    "model.couplings_derived": "The file states no couplings; these are the ones the resolver would derive, worked out on a copy - the study is unchanged until it is resolved.",
    "model.param.undeclared": "Held by the domain and not declared by its method: the method may not read it.",
    "have.no_reader": "Nothing in the model reads a file of this kind, so there is nothing to preview.",
    "have.no_path": "No file is named.",
    "machine.not_exercised": "Not run: the check can start WSL, Docker or the solver's own Python.",

    "catalog.shared": "Saved to your materials catalogue and usable in the studies on this computer. Each study runs on its own copy; a change in the catalogue does not change a study.",
    "examples.open_copy": "Open one with study.open {copy: true}: it opens as a new study with no file, so the example is never written over.",
    "geometry.said.refused_at_compile": "The compile refuses this; it is said now so it can be put right here.",
    "geometry.said.note": "The compile says this beside the answer.",
    "geometry.said.refused_with_geant4": "The compile refuses this where Geant4 is one of the study's engines; otherwise it is a note.",
    "matter.basis.mole": "by amount of substance (mole %)",
    "matter.basis.mass": "by mass (mass %)",
    "matter.density.stated": "density as stated",
    "matter.density.worked_out": "density worked out from the parts",
    "file.inside_core": "This folder belongs to the physics program and cannot be written to: save the study somewhere else.",
    "file.not_writable": "This file cannot be written here.",
    "file.copy": "Opened as a copy: it has no file until you save it somewhere.",
    "save.folder_made": "The folder did not exist and was made.",

    # -- runs ----------------------------------------------------------------
    "run.interrupted.gone": "The run stopped without finishing: its process is no longer running.",
    "run.interrupted.silent": "The run has not been heard from for {seconds} s and did not finish.",
    "run.interrupted.silent.one": "The run has not been heard from for {count} s and did not finish.",
    "run.interrupted.silent.other": "The run has not been heard from for {count} s and did not finish.",
    "run.no_answer": "No run produced an answer.",
    "run.fenced": "Not a fault of the study: a safety setting stopped this app from starting what the run needs (a solver, a helper process, WSL or Docker). Allow it in the settings to run it here.",
    "run.regression_needs_baseline": "A regression study compares with an earlier run: choose that run first.",
    "have.not_read": "Stored, not yet read by the model.",
    "have.read_by": "Read by the {types} study type.",
    "have.read_by.one": "Read by the {types} study type.",
    "have.read_by.other": "Read by the {types} study types.",
    "C2.objective": "The objective is the first goal ({goal}): its value, taken as its largest over each run, is minimised, subject to its limit. It is not asked here; the optimiser reads it so.",
    "C2.ab": "A runs at the low bound of each entry, B at its high bound.",
    "C2.prompt.optimise": "What can be changed to find the best design?",

    # -- results (the old results page's words where it had them) -------------
    "result.not_computed": "nothing in the model computed this.",
    "result.not_recorded": "not recorded.",
    "result.not_finite": "undefined/non-finite results; no numerical answer or criterion verdict.",
    "result.pass": "PASS at recorded samples against {label} ({limit}{unit}), margin {margin}",
    "result.fail": "FAIL against {label} ({limit}{unit}), margin {margin}",
    "result.never": "never crossed in the recorded samples, through {t} s",
    "result.cancelled": "Stopped before the end. The numbers below are where it got to, not an answer.",
    "result.no_live": "A run's numbers arrive when it has finished: they are kept in memory until its end, so there is no live curve - only the log, the state and the run counts while it runs.",
    "result.no_signal": "{name!r} is not a signal this run recorded.",
    "result.not_a_profile": "{name!r} is recorded on a mesh, not as a profile.",
    "result.decimation": "At most about max_points samples: the first, the last, and the smallest and largest of each run of samples between; nothing interpolated, a non-finite sample kept as null (a break), and the samples before a signal's first answer left out.",
    "result.engine_calls_note": "Each solver call leaves a folder under engine_runs/ (or in the run's work/ folder). With outside programs turned off, no solver is called.",
    "result.tint.not_answered": "No answer at this moment: before the signal's first answer, or after the last answer its samples hold.",
    "geometry.remove.repeated": "{name} is one of the {count} bodies {rule}'s rule places. Delete {rule}, and all {count} of them?",
    "geometry.remove.repeated.one": "{name} is the one body {rule}'s rule places. Delete {rule}, and it?",
    "geometry.remove.repeated.other": "{name} is one of the {count} bodies {rule}'s rule places. Delete {rule}, and all {count} of them?",
    "model.domain.ambiguous": "{ref} is set up {count} times here; name the domain by its index.",
    "model.domain.ambiguous.one": "{ref} is set up {count} time here; name the domain by its index.",
    "model.domain.ambiguous.other": "{ref} is set up {count} times here; name the domain by its index.",
    "C1.why.because": "Asked because:",
    "model.engine_why_absent": "The file states no reason for this engine use.",
    "machine.exercised": "Checked in this session by machine.check: its answer is under check_here.last.",
    "catalog.quantity_names.rule": "A quantity's name is the catalogue's own words where it has a name for it, tried in this order: the capability of the same id (name_source g4catalog.Capability.label), its help text where that is a short noun phrase naming the quantity (g4catalog.Quantity.help), the load of the same id (g4catalog.Load.label); else the id with underscores as spaces (name_source id). The old app prints the id itself on a plot axis.",
    "B2.form.prompt": "What do you want to see about it?",
    "B2.form.why": "The run always keeps everything it computes. This decides what the answer shows first; several may be chosen.",
    "B2.form.number": "One number",
    "B2.form.number.help": "The highest, the lowest, the mean, the value at a point - one figure, judged against a limit if you set one.",
    "B2.form.number.short": "one number",
    "B2.form.over_time": "Its course over time",
    "B2.form.over_time.help": "A curve of it against time, from the start of the clock to its end.",
    "B2.form.over_time.short": "over time",
    "B2.form.through_part": "How it is spread through the part",
    "B2.form.through_part.help": "A map and a profile through the part, where the model works it out in space.",
    "B2.form.through_part.short": "through the part",
    "B2.form.through_part.global": "This quantity is one number for the whole model: it has no spread through a part.",
    "B2.form.everything": "Everything the run computes",
    "B2.form.everything.help": "Every quantity, every part, and the raw data to take away.",
    "B2.form.everything.short": "everything",
    "B2.form.refusal.empty": "Choose at least one thing to see.",
    "B2.form.refusal.unknown": "{form!r} is not one of the things the answer can show.",
    "sentence.goal.forms": "{quantity} in {where}: {forms}",
    "sentence.goal.everywhere.forms": "{quantity}: {forms}",
    "C1.form.title": "{quantity} in {where} is computed as one number for the part",
    "C1.form.why": "You asked to see how it is spread through the part. As the model is wired, what computes it here gives one number for the part, not a profile or values on a mesh. Some methods still keep its shape in the run's record; the answer says after the run whether one was kept. To be sure of a map or a profile, change the method or add an engine below. The goal's number is answered either way.",
    "C1.form.exit.form": "Don't ask for the spread",
    "C1.form.candidates_note": "Every method the catalogue has that computes this quantity for this part, with its tier, cost and whether it is built; whether one gives a map or a profile is known once it is in place and the model is compiled again.",
    "result.through_part.none": "This run kept {quantity} in {body} as one number: no profile and no values on a mesh.",
    "result.through_part.global": "{quantity} is one number for the whole model: it has no spread through a part.",
    "result.export.report": "Report (HTML)",
    "result.export.csv": "Every signal (CSV)",
    "result.export.paraview": "Fields for ParaView",
    "examples.scenes": "Each example's bodies, drawn untinted from its file (geometry.scene's shape); read once and kept until the file changes - about a second for all of them the first time.",
    "peek.paths": "paths is a list of absolute study file paths.",
    "result.engine_calls.count": "{count} solver calls",
    "result.engine_calls.count.one": "{count} solver call",
    "result.engine_calls.count.other": "{count} solver calls",
    "machine.builtin": "{count} built-in methods need no outside engine.",
    "machine.builtin.one": "{count} built-in method needs no outside engine.",
    "machine.builtin.other": "{count} built-in methods need no outside engine.",
    "machine.builtin.not_claimed": "Not said to be ready: a built-in method can still need a Python package (Cantera's) or start a helper process of its own (an FMU, a mesh-to-mesh mapping); whether a study's methods are ready shows when it is worked out.",
    "machine.found.not_checked": "Not checked yet.",
    "machine.found.unusable": "Checked: it could not be used as connected ({said}).",
    "C1.form.writes": "outputs[goal={goal}].show - its exit takes through_part off the goal's answer forms",
    "sentence.type": "{type}",
    "sentence.duration": "{value} {unit}",
    "sentence.loads": "{loads}",
    "sentence.loads.one": "{loads}",
    "sentence.loads.other": "{loads}",
    "sentence.rigor": "{rigor}",
    "C4.asked_as": "{type} - {says}",
    "C4.condition": "{load}: {value} {unit} in {where}",
    "C4.every_body": "every body",
    "C4.reads_zero.unfed": "{quantity} in {body}: nothing feeds it, read as zero",
    "C4.reads_zero.nothing": "{quantity} in {body}: nothing simple produces it, read as zero",
    "C4.reads_zero.given_zero": "{quantity} in {body}: what was assumed for it gives zero",
    "C4.reads_zero.nothing.everywhere": "{quantity}: nothing simple produces it, read as zero",
    "C4.reads_zero.unfed.everywhere": "{quantity}: nothing feeds it, read as zero",
    "C4.runs": "{count} runs; the slowest part of each takes {slowest}. That adds up - check it before starting.",
    "C4.cost.free": "no time to speak of",
    "C4.cost.seconds": "seconds",
    "C4.cost.minutes": "minutes",
    "C4.cost.hours": "hours",
    "C4.runs.one": "One run; its slowest part takes {slowest}.",
    "C4.runs.other": "{count} runs; the slowest part of each takes {slowest}. That adds up - check it before starting.",
    "C3.takes": "takes {quantity} from {source}, {cadence}",
    "C3.takes.material": "takes {quantity} from the material",
    "C3.cadence.substep": "every substep",
    "C3.cadence.macro": "held across a step",
    "C3.cadence.constant": "fixed before the clock starts",
    "C3.cadence.material": "from the material",
    "C4.state.not_exercised": "Not on this machine as it is set up: a piece of this study is a separate program this app does not start.",
    "C4.state.not_yet": "Not yet: what a goal asks for is not computed by anything in the model.",
    "C4.blocked.engine": "{engine} would have to be started as a program of its own, which this app does not do in its current safety setting.",
    "C4.blocked.goal_zero": "Nothing in the model works out {quantity} in {body}, so the goal would read zero.",
    "C4.warning.nothing_drives": "{quantity} in {body} may not change: nothing that drives it was stated.",
    "C4.missing.assumed": "{question} - assumed for now: {assumed}",
    "C4.missing.open": "{question} - still open",
    "assumption.zero": "{quantity} in {body} is taken as zero: nothing was said about it.",
    "assumption.zero.htc": "No heat leaves {body}: nothing was said about its surroundings, so its faces are taken as insulated.",
    "assumption.zero.heat_source": "Nothing heats {body}: no heating power was stated.",
    "assumption.zero.dose_rate": "{body} is not irradiated: no dose rate was stated.",
    "assumption.zero.coolant_temperature": "The coolant at {body} is taken at zero: nothing was said about it.",
    "B3.placeholder.judges": "This limit is a placeholder in the catalogue, not a value for your material: state your own before trusting a pass.",
    "examples.not_checked": "Not checked yet on this machine.",
    "run.failed.plain": "The run stopped with an error before it finished.",
    "run.failed.fenced": "The run needed a program this app does not start in its current safety setting.",
    "run.phase.starting": "Starting",
    "run.phase.compiling": "Building the model",
    "run.phase.running": "Running",
    "run.phase.saving": "Saving the answer",
    "run.phase.done": "Finished",
    "run.phase.failed": "Stopped with an error",
    "run.phase.cancelled": "Stopped",
    "run.phase.interrupted": "Interrupted",
    "B2.refusal.duplicate": "There is already a goal for {quantity} in {where} that shows the same: change this one, or remove one of them.",
    "result.flat": "{quantity} stays at {value} {unit}: nothing changed it during the run.",
    "result.no_such_run": "{run} is not one of the runs this study kept.",
    "result.range": "Over {count} runs {quantity} goes from {low} to {high} {unit}.",
    "result.range.one": "Over {count} run {quantity} is {low} {unit}.",
    "result.range.other": "Over {count} runs {quantity} goes from {low} to {high} {unit}.",
    "trust.reason.not_reported": "Not reported: this model reports no conservation residual to check.",
    "trust.reason.residual": "A conservation residual was reported and is worth a look.",
    "trust.reason.within_bounds": "The conservation residuals reported are small.",
    "record.phase_by.stated": "stated as {phase}",
    "record.phase_by.label": "from its name, {label}",
    "record.phase_by.largest_part": "from its largest part",
    "B3.name.catalogue": "The catalogue's general {label}: {value} {unit}",
    "B3.name.material": "{material}'s own {property} ({tier})",
    "B5.heat_loss.prompt": "Does it lose heat to its surroundings?",
    "B5.heat_loss.why": "Unless you say so, every part is taken as perfectly insulated: no heat leaves it, so it can only warm up.",
    "B5.heat_loss.insulated": "No, treat it as insulated",
    "B5.heat_loss.insulated.help": "No heat leaves the part. Right for a part wrapped in insulation; otherwise it overstates how hot it gets.",
    "B5.heat_loss.own": "Yes, to surroundings I will describe",
    "B5.heat_loss.own.help": "The temperature around it, and how strongly it exchanges heat with it (a film coefficient). Heat then leaves in proportion to how much hotter the part is.",
    "B5.heat_loss.surroundings": "Temperature of the surroundings",
    "B5.heat_loss.h": "How strongly it exchanges heat (film coefficient)",
    "B5.heat_loss.refusal.choice": "Choose insulated, or describe the surroundings.",
    "B5.heat_loss.refusal.numbers": "Give the surroundings' temperature and a film coefficient above zero.",
    "B5.heat_loss.no_still_air": "There is no 'still air' choice: give the film coefficient yourself.",
    "sentence.heat_loss.insulated": "insulated",
    "sentence.heat_loss.own": "loses heat to surroundings at {surroundings} {unit}, film coefficient {h} W/m2/K",
    "assumption.insulated": "No heat leaves {body}: nothing was said about its surroundings, so it is taken as perfectly insulated.",
    "examples.kind.ready": "Runs on this machine.",
    "examples.kind.switch_on": "Needs an engine this machine has, which is not switched on: allow engines that run on this machine in the settings to run it.",
    "examples.kind.missing": "Needs an engine this machine does not have.",
    "examples.kind.not_wired": "Not ready: what a goal asks for is not computed by anything in the model.",
    "assumption.loss_by_volume": "Heat leaves {body} through the whole part at its mean temperature, not through one face.",
    "C4.detail.loss_input": "Kept in Detail: an input of the heat-loss method you chose, which it is run without on purpose (no flow: plain cooling to the surroundings).",
    "C4.detail.engine_runs_here": "Kept in Detail: the core lists every engine as not wired in; this one is set up and runs here.",
    "result.flat.shown": "{quantity} stays at {shown_value} {shown_unit}: nothing changed it during the run.",
    "machine.fence.all": "Nothing outside is started by itself: no solver, helper process or Docker. WSL starts only when you press its own check, and it is left running.",
    "machine.fence.native": "Engines that run on this computer may be started. WSL starts only when you press its own check; Docker never.",
    "machine.fence.off": "Every program a study asks for may be started.",
    "sentence.goal.reduce": "{quantity} in {where}, {reduction}",
    "sentence.goal.reduce.everywhere": "{quantity}, {reduction}",
    "sentence.goal.reduce.forms": "{quantity} in {where}, {reduction}: {forms}",
    "sentence.goal.reduce.everywhere.forms": "{quantity}, {reduction}: {forms}",
    "settings.runs_root_note": "Runs are kept in {runs_root}.",
    "settings.runs_root_note.local": "Runs are kept on this computer in {runs_root}, not in a folder that syncs.",
    "settings.runs_root_note.syncs": "Runs are kept in {runs_root}, a folder that syncs to the cloud: large runs would be uploaded.",
    "C3.reason.heat_loss": "you said it loses heat to its surroundings",
    "C3.reason.asked": "you asked for it",
    "C3.source.method": "{method}",
    "C3.source.engine": "{engine} ({usage})",
    "C3.source.material": "the material",
    "C3.source.stated": "a value you stated",
    "C3.source.other": "{source}",
    "sentence.goal": "{quantity} in {where}",
    "sentence.goal.everywhere": "{quantity}",
    "signal.label": "{quantity} in {body}",
    "C1.field.candidates_note": "Every method the catalogue has that computes this quantity for this body; `answers_as_field` is the core's own test (Study._answers_as_field) - the ones that answer it as a field are the card's `methods`.",
    "flow.current.draft_first_open": "A draft reopened: the first card not answered, by the interview state it saved.",
    "flow.current.draft_all_answered": "A draft reopened with every card answered: the last station's first card.",
    "flow.current.file": "A file opened as its author's statement: the first required card not answered, else the first card not answered.",
    "flow.current.live": "The first required card not answered, else the first card not answered.",
    "result.along": "A place along the body's own coordinate, from 0 at its start to 1 at its end: the centre of the cell that held the largest value.",
    "result.few_for_tails": "Fewer than 100 valid samples say little about the tails of the spread.",
    "result.no_standard_error": "How well the samples fix the mean or the spread is not computed (no standard error): the answer says how many samples were valid, and holds back the statistics when the sampling did not complete.",
    "result.outside_run": "That is not a file directly inside one of this run's engine call folders (as result.engine_calls lists them).",
    "result.not_text": "That is not a text file of an engine call.",
    "result.no_snapshot": "{folder} holds no study.json (a run folder's snapshot).",
    "result.no_message_time": "A run's messages are recorded without the time each was said.",
    "compare.study": "study type, rigor, samples",
    "compare.goals": "goals and limits",
    "compare.loads": "loads",
    "compare.model.regions": "materials and start state",
    "compare.model.materials": "named materials",
    "compare.vary": "what varies",
    "compare.schedule": "solver settings and clock",
    "compare.domains": "methods",
    "compare.engines": "engine uses",
    "compare.model.geometry": "geometry",
    "compare.other": "everything else",
    "run.no_snapshot": "This run folder holds no study.json snapshot.",
    "machine.unknown": "{engine!r} is not an engine the catalogue holds.",
    "machine.not_checked_container": "Not checked on this machine: checking it would start {where}.",
    # Found on this computer, this study's connection, and a check, kept apart
    "machine.find.found": "Found on this computer, by its files. Not run: whether it works shows when it is checked or run.",
    "machine.find.partly": "Partly found on this computer: some of what it needs is not there.",
    "machine.find.not_found": "Not found on this computer.",
    "machine.find.not_looked_up": "Nothing of it can be looked up by its files.",
    "machine.find.elsewhere": "Runs in {where}, not checked here.",
    "machine.conn.not_used": "This study does not use it.",
    "machine.conn.standin": "Your own formula or table: nothing to connect.",
    "machine.conn.missing": "This study's connection does not name: {keys}.",
    "machine.conn.dead": "This study names {what} at {path}, and nothing is there on this computer.",
    "machine.offer.executable": "Found on this computer: {path}. Use it for this study?",
    "machine.offer.python": "The Python at {path} has {modules}. Use it for this study?",
    "machine.offer.gone": "That offer no longer stands: the study or this computer has changed.",
    "machine.wsl.answered": "A Linux distribution answered.",
    "machine.wsl.timeout": "No answer in {seconds} s.",
    "machine.wsl.ready": "Checked in WSL: every step answered.",
    "machine.wsl.not_ready": "Checked in WSL: a step did not answer as needed.",
    "machine.version_after_run": "An engine's version is known only from a run it answered; without starting it nothing here can tell.",
    "trust.balances": "Conservation residuals",
    "trust.coupling": "Coupling exchanges",
    "trust.windows": "Coupling windows",
    "trust.steps": "Steps",
    "trust.stiff": "Stiffness",
    "trust.cancelled": "Stopped early",
    "trust.noise": "Monte Carlo noise",
    "trust.invalid": "Non-finite signals",
    "trust.withheld": "Withheld signal",
    "trust.message": "What the run reported",
    "trust.sweep_balances": "Residuals answered within sweeps",
    "trust.note": "A state is given only where the run itself flags one; elsewhere the numbers stand alone.",

    # -- generic -------------------------------------------------------------
    "error.no_such_card": "There is no card {card!r} in the flow now.",
    "error.read_only_card": "This card is read, not answered.",
    "error.relative_path": "{path!r} is not an absolute path.",
    "error.not_a_body": "{name!r} is not a part of this system.",
    "unit.unknown": "{unit!r} is not a unit this question takes; one of {units}.",
}


# The thought cards' sentences, English; their Turkish lines are in
# thought_texts.TR for the app's table.
from .thought_texts import EN as _THOUGHT_EN  # noqa: E402

_CLASH = sorted(k for k in _THOUGHT_EN if k in TEXTS and TEXTS[k] != _THOUGHT_EN[k])
if _CLASH:
    raise SystemError(f"thought_texts says these keys another way: {_CLASH}")
TEXTS.update(_THOUGHT_EN)


# Texts written for the Detail drawer: they name the program's parts
# (the physics core, this service, its worker, a module) on purpose, and are
# not meant for a card. text.table lists them as `detail`.
DETAIL_KEYS = ("C4.detail.engine_runs_here", "C4.detail.loss_input", "B4.output_every_not_read", "C4.not_exercised", "result.engine_calls_note",
               "C1.field.candidates_note", "catalog.quantity_names.rule", "examples.scenes")


def plural_key(key, count):
    """The form of a counted sentence for `count`: `<key>.one` or
    `<key>.other` where the table has them (English: one for exactly 1);
    the key itself otherwise. A table in another language keeps the same
    two keys and may add its own forms (`.few`, `.many`, ...) by its rules."""
    if f"{key}.one" in TEXTS and isinstance(count, (int, float)):
        return f"{key}.one" if count == 1 else f"{key}.other"
    return key


def app(key, **values):
    """An app-owned sentence, by key, with its English text. A counted
    sentence (a `count` value, with .one/.other forms in the table) comes
    back under the form's key, with `plural: {of, count}`; every value it
    was said with is in `args`."""
    count = values.get("count")
    chosen = plural_key(key, count) if "count" in values else key
    text = TEXTS[chosen]
    if values:
        text = text.format(**values)
    out = {"key": chosen, "text": text, "source": "app"}
    if values:
        out["args"] = {k: (v if isinstance(v, (int, float, str, bool)) or v is None
                           else list(v) if isinstance(v, (list, tuple)) else str(v))
                       for k, v in values.items()}
    if chosen != key:
        out["plural"] = {"of": key, "count": count}
    return out


def core(text, origin):
    """A sentence from the core, verbatim, never translated."""
    if text is None:
        return None
    return {"key": None, "text": str(text), "source": "core", "from": origin}


_INLINE = None


def _inline():
    """Keyed sentences written where they are said - a refusal built with
    the values it names ({"key": "geometry.name.taken", "source": "app",
    "text": f"{name} is taken."}) - read from this package's own source, as
    templates: {placeholders} are the values it is said with."""
    global _INLINE
    if _INLINE is not None:
        return _INLINE
    import glob
    import os
    import re
    literal = r'f?"((?:[^"\\]|\\.)*)"'
    pattern = re.compile(r'"key":\s*"([A-Za-z0-9_.:]+)",\s*"source":\s*"app",\s*'
                         r'(?:"from":\s*"[^"]*",\s*)?"text":\s*' + literal
                         + r'((?:\s*' + literal + r')*)')
    found = {}
    for path in glob.glob(os.path.join(os.path.dirname(__file__), "*.py")):
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for match in pattern.finditer(source):
            key, first, rest = match.group(1), match.group(2), match.group(3) or ""
            parts = [first] + re.findall(literal, rest)
            found.setdefault(key, "".join(parts).replace('\\"', '"').replace("\\'", "'"))
    _INLINE = found
    return found


def table():
    """The whole app table: {key: English text}; the inline sentences as
    templates with their {placeholders}."""
    out = dict(_inline())
    out.update(TEXTS)
    return out
