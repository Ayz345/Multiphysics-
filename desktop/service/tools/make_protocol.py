"""Write protocol/PROTOCOL.md from the method table below and the exchanges
tools/capture.py recorded from the running service (fixtures/examples/).
Every example in the document is a captured response, shortened where long
(lists cut to their first items, long strings cut) and marked so; the whole
response is in the example's file.

    python -I -B desktop/service/tools/capture.py
    python -I -B desktop/service/tools/make_protocol.py
"""

import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
ROOT = os.path.dirname(SERVICE)
PROTOCOL = os.path.join(ROOT, "protocol")
EXAMPLES = os.path.join(PROTOCOL, "fixtures", "examples")
sys.path.insert(0, SERVICE)

# What every thought-card edit returns.
R = "`{card, flow, refused?, notes?}` (a ThoughtReply: the card the edit was made on, rebuilt; a refusal is `refused` on its row, the study unchanged)"

# (method, params, result, errors) - the reference; examples come from capture.
METHODS = [
    ("Service", [
        ("service.hello", "none", "`{service, version, protocol: \"mpservice/1\", core, python, bytecode: false, probes}`", "-"),
        ("text.table", "none", "`{texts: {key: English text}, detail: [keys]}` - every app-owned sentence; an inline sentence as its template with `{placeholders}`. Card texts name no part of the program (core, service, worker, executor); the `detail` keys are written for the Detail drawer and may name them", "-"),
    ]),
    ("Study", [
        ("study.new", "none", "`{flow}` - a new study: no parts, the old app's new configuration otherwise (`g4gen.default_config()` with its example body removed)", "-"),
        ("study.open", "`path` (absolute), `copy`? (bool)", "`{path, file, flow}`. A study that records domains or engines opens resolved, as saved. With `copy: true` it opens as a new unsaved study with no path (`path: null`, `file.opened_as_copy`), so nothing is ever written back to the file", "`relative_path`; `open_refused` (the core's `Study.load`/`spec()` words)"),
        ("study.open_copy", "`path` (absolute)", "as `study.open {copy: true}`", "as study.open"),
        ("study.peek", "`paths` [absolute study file paths]", "`{studies: [{path, exists, title, ask, kind: {id, key, text, source, from} or null, station, card, modified, draft, bodies, scene, error}]}` - read in a session of their own; the open study is untouched and nothing is written. `station`/`card`: where the person last stood (`station_from: reached`, with `reached_at`) when the file's interview state keeps it, else where flow.current would land among the A and B cards (`station_from: cards`; the model's cards are not built: they compile), else `model`. `scene` is run.scene's untinted shape. A missing file is `exists: false`; an unreadable one `exists: true, scene: null, error` (the core's words)", "-"),
        ("study.save", "`path` (absolute, outside the core's folder; a missing folder is made)", "`{path, folder_made, file}`. Written by `study.save(path, spec)`, the old app's own writer, with the interview's state under the top-level key `multiphysics_desktop` only when there is some (see below)", "`relative_path`, `save_refused` with `error.inside_core`, `error.not_a_folder`, `error.folder_not_made` or the core's words"),
        ("study.get", "none", "`{study, path, resolved, file: {path, has_path, writable, not_writable_because, copy_of, opened_as_copy, copy_words}, interview_state}` - the study as the file would hold it now (`Study.to_dict` with `model` from the spec)", "-"),
        ("study.set_title", "`title`", "`{flow}` (the top bar's correction of A1's 60 characters)", "-"),
        ("study.sentence", "none", "`{sentence: [chip], title}` - chip `{card, label, parts?}`: the answered parts, each with the card to jump back to. By key, with `args`: B1 `sentence.type` (`type_id`), B2 `sentence.goal*` (`quantity_id`, `goal`, `bodies`, `form_ids`), B4 `sentence.duration` (`number`, `unit_id` - the unit the person typed, else the most readable one - `seconds`), B5 `sentence.loads` (`load_ids`; `parts.loads: [{load_id, label, value, unit, bodies}]`), B7 `sentence.rigor` (`rigor_id`); A chips and B3 carry the study's or the core's own words A goal with a reduction says it: `sentence.goal.reduce*` with `reduction` (the core's words), `reduce`, `reduce_id`.", "-"),
        ("flow.stand", "`card`", "`{reached: {station, card, at}}` - the card the person now stands on (navigating, not answering; flow.answer records it too), kept in the interview state as `multiphysics_desktop.reached` when the study is saved, never in a core field; study.peek reads it", "`no_such_card`"),
        ("goal.remove", "`goal` (a goal's card name: `g1`, or `#0` where the file gave no id)", "`{removed, flow}`; the goal's answer forms (its `outputs` entry) go with it", "`no_such_goal`"),
    ]),
    ("Flow", [
        ("flow.get", "none", "`{stations, cards, current, sentence, resolved, title, study_type, said_on_load}`. `stations`: `[{id, letter, label, cards: [ids]}]`; `current`: for a draft reopened from its file (its saved interview state), the first card not answered, else the last station's first card; otherwise the first required unanswered card, else the first unanswered one; `current_rule` (a Text: flow.current.draft_first_open / draft_all_answered / file / live) says which rule chose it. A sentence chip for a goal is `{card, label, parts: {quantity: quantity_name, where}}`, its label the key `sentence.goal` (or `sentence.goal.everywhere`) with `args`", "-"),
        ("flow.answer", "`card`, `value` (the kind's answer shape, see cards.schema.json), or `accept: true` for the card's default", "`{flow, refused?, notes?}`. A refusal leaves the study as it was and is set as the card's `refusal`; `refused: {card, code, text}`", "`no_such_card`, `read_only_card` (as JSON-RPC errors); every refusal of the value itself comes back in `refused`"),
    ]),
    ("System (A2-A4)", [
        ("geometry.scene", "none", "`{bodies, contacts, world, stated_interfaces, repeated_parts, said}` - every body as placed: shape, `size` (full lengths/diameters in `unit`), `size_m`, `extent_m`, `centre_m`, mother, rotation, repeat, filled, colour, matter (with `composition`: mole % and mass % labelled, `density`), temperature_K, fixed_temperature, editable, and for a copy a rule places `repeat_of`, `repeat_index`, `edit_name`, `own_rotation`, `instance_turn`; `said` indexes into the scene's `said`. `repeated_parts`: each part that states a repeat, with its own position, rotation, rule, instances and `editable: true`", "-"),
        ("geometry.contacts", "none", "`{found: [{between, area_m2, distance_m}], stated: [geometry.interfaces], by_body: {body: {found: [i], stated: [i]}}, words, refused, found_by}` - the core's find_interfaces (bodies with matter) and the stated interfaces", "-"),
        ("geometry.add_body", "`shape` box/tube/sphere, `name`?, `size` (box `{x,y,z}`; tube `{outer_diameter, inner_diameter, length}`; sphere `{outer_diameter, inner_diameter}`, full sizes), `unit` mm/cm/m, `position` `{x,y,z}`, `pos_unit`, `mother`", "`{name, said, said_here, flow}`; stored as half-lengths and radii, empty (G4_Galactic). `said`: every sentence the core has of the geometry now (`kind` refused_at_compile / note, `text`, `bodies`, `sticks_out`, `means`); `said_here`: those naming this part - warnings, since the core refuses them at the compile, not at the edit", "`bad_shape`, `bad_unit`, `bad_name`, `bad_size`, `bad_mother`, `geometry_refused` (g4gen._validate's words)"),
        ("geometry.edit_body", "`name`, `changes` `{name?, shape?, size?, unit?, position?, pos_unit?, mother?}`", "`{name, said, said_here, flow}`; a rename carries children's mothers and the body's matter", "as add_body; `not_edited` (a CAD part or mesh)"),
        ("geometry.remove_body", "`name`, `all_instances`?", "`{removed, flow}`", "`has_children`, `repeated_body` (data.instances)"),
        ("geometry.add_layered", "`name` (prefix), `shape` sphere/tube, `thicknesses` [..], `length` (tube), `unit`, `centre`, `pos_unit`, `mother`? (default World)", "`{names: [<name>_L1, ...], said, said_here, flow}`", "`bad_name`, `bad_size`, `bad_shape`"),
        ("geometry.set_rotation", "`name`, `axis` [x,y,z], `angle` (degrees); both omitted clears it", "`{name, flow}`", "`bad_rotation` (g4cad._turn's words)"),
        ("geometry.part_file_look", "`path` (a .step/.stp/.brep/.brp file), `unit`? (mm/cm/m: a BREP's only; a STEP declares its own)", "`{file, name, needs_unit, units, unit: {declared, stated}, solids: [{name, name_in_file, size_mm, box_m, volume_cm3, faces, face_kinds}], shared: [{between, area_mm2}], words}` - what the file holds, as OpenCASCADE measures it (g4cad.describe_all), nothing added; a BREP with no unit answers `needs_unit: true` and nothing measured", "`bad_file`, `bad_unit`, `cad_refused` (g4cad's words)"),
        ("geometry.add_part_file", "`path`, `name`? (the part's, or the stem of several), `unit`? (a BREP's), `position`? `{x,y,z}` (where the file's origin goes), `pos_unit`? (cm), `mother`?", "`{names, said, said_here, flow}` - each solid a body, shape `cad`, unit m, params = g4cad's record, empty; the faces two solids of one file share are stated interfaces (conformal). Names as the core's import makes them: letters, digits, `_`", "`bad_file`, `bad_unit`, `bad_name`, `bad_mother`, `cad_refused`, `geometry_refused`"),
        ("geometry.add_combined", "`op` cut/fuse/common, `of` one piece, `with` [pieces] (each `{shape box/tube/sphere, size (full sizes), unit, position {x,y,z} in the part's own frame, pos_unit?, rotation? {axis, angle}}`), `name`?, `position`? (where the part's origin goes), `pos_unit`?, `mother`?", "`{name, said, said_here, flow}` - one solid OpenCASCADE makes of the pieces (g4cad.describe_boolean), shape `cad`, unit m, params = the recipe's record, empty; written as the old app's Combine writes it", "`bad_op`, `bad_recipe`, `bad_shape`, `bad_size`, `bad_unit`, `bad_rotation`, `bad_name`, `cad_refused` (the core's words: two solids left, pieces not touching)"),
        ("geometry.part_surface", "`name` (a `cad` body)", "`{name, points: [[x,y,z]] (m, the part's own frame: its file's origin at 0), triangles: [[i,j,k]], face: [i], outward}` - for drawing only (g4cad.surface): a face index is this reply's; volume and size shown anywhere come from the record (`geometry.scene` body `part`), never from these. Cached per file digest in the service", "`not_a_body`, `not_a_part`, `cad_refused`"),
        ("geometry.set_repeat", "`name`, `rule` (g4placement: `{kind: grid, counts, pitch}`, `{kind: ring, count, radius, axis, start_angle?, face_outward?}`, `{kind: list, places}`); omitted takes it off", "`{name, flow}`", "`bad_repeat` (g4placement's words)"),
        ("matter.set", "`body`, `choice` (a matter choice: library / substance / mine / custom / empty), `dry_run`? (bool: as matter.preview)", "`{note, flow}` - note: what the core said of the pick, or what was dropped", "`bad_material`, `bad_mix`, `catalog_refused`"),
        ("matter.preview", "`body`, `choice`", "`{ok, body, refusal, code, note, reading, empty}` - what matter.set would make of it, on a copy of the system: the same reading (`composition` [{name, formula, molar_mass_g_mol, mole_percent, mass_percent}], `composition_labels`, `elements_mass_percent`, `density: {g_cm3, stated, words}`, `describe_text` - the core's sentence, by mole) and the same refusals, nothing written (not the study, not the session, not the catalog: `keep_in_catalog` is ignored)", "a refusal comes back in `refusal`, not as an error"),
        ("matter.new_substance", "`name`, `formula`, `density` (g/cm3), `phase`, `enrichment`? (\"U-235 = 4.95\"), `note`?", "`{substance, flow}` - into the study's own molecules", "`bad_substance` (g4molecule's words for a formula)"),
        ("matter.state_property", "`body`, `name` (a g4props property), `value` (null takes it back)", "`{properties, flow}`", "`bad_value` (g4props range refusal), `empty_body`"),
        ("matter.properties", "`body`, `names`?", "`{body, properties: [{name, label, value, unit, tier, word, source}]}` - the detail drawer; an unknown name comes back `refused`", "-"),
        ("region.set_temperature", "`value`, `unit` C/K, `bodies`? (all when omitted)", "`{kelvin, flow}`", "`bad_unit`, `bad_value`"),
        ("region.set_fixed", "`bodies` (those held at their start temperature)", "`{flow}`", "`not_a_body`"),
    ]),
    ("Catalog", [
        ("catalog.study_types", "none", "`{families: [{id, label, default, types: [{id, label, says, produces, note, needs, clock, runs, implemented}]}]}` - the five families", "-"),
        ("catalog.quantity_names", "`ids`? (a list; every quantity when omitted)", "`{quantities: [{id, name, name_source, name_text, help, unit}], rule}` - `name` a short noun phrase from the catalogue's own words (Capability.label of the same id, the help text where it is a short noun phrase naming the quantity, Load.label of the same id), else the id with underscores as spaces and `name_source: \"id\"`; `help` the catalogue's sentence. The app keys its own translations by `id`", "-"),
        ("catalog.goal_quantities", "none", "`{groups: [{id, label, quantities: [{name, unit, help, label, display_units, id, display_name, name_source, kind, scope, components, bodies, ready_bodies, fields}]}]` - `name` and `id` are the quantity's id; `display_name` is its short name (catalog.quantity_names); `help` and `label` are both the catalogue's explanation (Quantity.help, a sentence such as \"How hot each body is\") - `label` is kept for compatibility and is not a name. `, suggested: [3 names], suggestion_rule, not_reachable_here}` - grouped by g4catalog.FIELDS", "-"),
        ("catalog.reductions", "`quantity`, `body`?", "`{quantity, unit, extensive, offered: [{operator, written, describe, offered, refused, takes}], note}`", "-"),
        ("catalog.loads", "none", "`{loads: [{id, label, question, quantity, unit, default, typical, common, above, above_why, note, applies_when, bodies}]}` - those applying to the current bodies", "-"),
        ("catalog.criteria", "`quantity`", "`{quantity, criteria: [{id, label, compare, value, unit, describe, applies_to, source, validity, placeholder, placeholder_says}]}`", "-"),
        ("catalog.rigor", "none", "`{levels: [{id, label, hint, tier, tier_label}]}`", "-"),
        ("catalog.materials", "`query`?", "`{library: [{id, name, category, phase, density_g_cm3, ...}], categories, substances: [{id, name, ...}], mine: [{id, name, where, colour, digest, used_by, differs, density_g_cm3, density_stated, phase}], catalog: {path, found, problem}, substances_library: [{name, formula, phase, density_g_cm3, molar_mass_g_mol, enriched, enrichment, note}]}`", "-"),
        ("catalog.examples", "`scenes`? (bool, default true)", "`{examples: [{path, file, group, title, study_type, bodies, goals, engines, description, description_from, first_ask, scene, scene_error}], open_with, scenes}` - the shipped studies; `description` is studies/README.md's line where it has one, else the file's own first ask (`source: study`, `description_from: goals[0].ask`); `scene` is the study's bodies in run.scene's untinted shape `{study_file, tinted: false, quantity: null, scene}` - read once (about a second for the 55) and cached by each file's write time", "-"),
        ("catalog.example_scene", "`path` (absolute)", "`{path, scene, error}` - one study file's bodies as catalog.examples gives them, cached ", "`relative_path`"),
        ("catalog.example_check", "`path` (absolute)", "`{runs_here: true|false|null, state, why, reasons, kind, kind_words, switch, with_engines_on?}` - `kind`: ready / switch_on (an engine this machine has that the fence keeps off: the contract worked out again with engines that run on this machine allowed is ready; `switch: {method: service.set_settings, params: {fence: native}}`) / missing (an engine this machine lacks) / not_wired. The study's contract verdict (model.contract can_run) read apart, cached by the file's write time and the fence mode; catalog.examples rows carry the cached answer (`{check: true}` works out every row, `{check_first: n}` the first n: about a second each; the answers are kept between starts in the local app data folder, Multiphysics\\\\cache\\\\example_checks.json, keyed by path, file time and fence mode)", "-"),
        ("catalog.have_kinds", "none", "`{kinds: [{id, label}]}`", "-"),
        ("catalog.vary_kinds", "none", "`{kinds: [{id, label}]}`", "-"),
        ("catalog.phenomena", "none", "`{fields: [{id, label, capabilities: [{id, label, provides, applies_to, applies_when, question, off_means, built, in_study}]}]}` - the old PhenomenonDialog's list", "-"),
        ("have.preview", "`path` (absolute), `kind`? (measurement/baseline/...), `max_points`?", "`{ok, kind, path, points, t, v}` for a measurement (g4studytypes._read_measurements, calibrate's reader), `{ok, final, signals}` for a baseline (_read_baseline), or `{ok: false, refusal}` - the core's words where it has them", "-"),
        ("catalog.vary_targets", "none", "`{targets: [{target, words, unit, value, numeric, from}]}` Ordered: what the person set first (loads, the duration, a value stated for an open question), then the model's own settings (a method's parameters, an engine's settings) with `internal: true` and `group: model`.", "-"),
    ]),
    ("Thought cards (PROTOCOL \"Thought cards\" below)", [
        ("thought.flow", "none", "`{version, rail, cards, current, current_rule, title, resolved, opened_as, file, said_on_load}` - the four cards' heads", "-"),
        ("thought.card", "`card` (system/effects/question/model), `open`? `{row, section?}`", "`{card, flow}` - the card's rows, the one row asked for open with its form", "`no_such_card`, `no_such_row`"),
        ("thought.stand", "`card`", "`{reached}` - the card the person stands on, kept in the interview state", "`no_such_card`"),
        ("part.add", "`shape` box/tube/sphere/layered, `name`?, `size`, `unit`, `position`?, `pos_unit`?, `mother`?, `layers`? `{shape, thicknesses, length}`, `material`? (a matter choice), `temperature`? `{value, unit}`, `open`?", R, "-"),
        ("part.edit", "`part`, `changes` `{name?, shape?, size?, unit?, position?, pos_unit?, mother?, inner?, thickness?, turn?, repeat?, temperature?}`, `open`?", R, "`bad_changes`"),
        ("part.add_combined", "as geometry.add_combined, and `open`?", R + "; the part's open row has the read-only field `part_recipe` (`{op, operands: [{index, role of/with, shape, size, unit, position, rotation, sources}], size_mm, volume_cm3}`, display `part.recipe.<op>`)", "as geometry.add_combined"),
        ("part.add_file", "`path` (a STEP/BREP file; `geometry.part_file_look` first), `name`?, `unit`? (a BREP's), `position`?, `pos_unit`?, `open`?", R + "; the file's solids as parts, empty, where the file's origin goes (no lean on the last part); the row opens at its material", "as geometry.add_part_file"),
        ("part.steps", "`part`", "`{part, steps}` - a part as steps: `{id, name, shape box/tube/sphere, op null/fuse/cut/common, size (full sizes), unit, position {x,y,z} in the part's own frame, rotation? {axis, angle}, through (a cut tube right through), file {path, unit} for shape file (a STEP file's one solid, standing where its file's origin goes; its size is read), pattern null / {kind: row, along, count, pitch or null} / {kind: ring, count} / {kind: mirror, x, y}}`; shape sketch (`sketch: {plane: {origin, u, v}, shapes: [{kind: path, points, arcs: {i: [u, v]}, closed} / {kind: rect, x, y, w, h} / {kind: circle, x, y, r}], make: {kind: pull, length, side 1 or -1} / {kind: turn, axis u, v or {shape, piece}, angle}}`, the core's door P) and shape round / bevel (`op` null, `size: {r}`, `edges`: the signatures the preview's surface gave, door E); a plain box, tube or sphere is one step; a part whose kept steps no longer make its recipe is read from the recipe, each piece a step", "`not_steps` (a file's part), `not_a_body`"),
        ("part.steps_preview", "`steps`, `solid`? (false: only the copies), `edges`? (the triangles and `surface.edges` even for one plain step)", "`{ok, refused: {code, step, text, core?}, steps: [{id, count, pieces: [{size, position, rotation}], made: {length, position}, size, position, pitch_mm?, gap_mm?}], surface: {points, triangles, face, outward, edges: [{signature, points, seam}]} or null, volume_cm3, size_mm, single}` - nothing is written; a refusal is said on its step (`cad_refused`: the first step after which there is no one solid, the core's words in `core`; `cut_misses`; `no_room`; `bad_size`...)", "`no_steps`"),
        ("part.export", "`steps`, `path` (.step, .stp or .stl, in a folder that exists)", "`{path, format: step|stl, bytes, volume_cm3, size_mm, triangles?}` - the steps' solid as a file of its own, the study untouched; STEP declares metres, is written by g4cad.write_part in a child process (mpcad_main.py: OpenCASCADE prints on stdout) and read back through the core's import to the solid's volume and box; STL is the core's surface in millimetres, wound outward", "`bad_export`, `no_steps`, `cad_refused` (on its step, or the writer's words in `core`), the step refusals above"),
        ("part.set_steps", "`steps`, `part`? (made again: keeps its material, place and turn), `name`?, `position`?, `pos_unit`?, `open`?", R + "; one step is the plain shape, more are one solid of nested recipes (shape cad); the steps are kept in the file's `multiphysics_desktop.part_steps`", "as geometry.add_combined, and the step refusals above"),
        ("part.draft_set", "`steps`, `part`?", "`{draft: {part, steps, sources}}` - the part screen's steps handed over for one assistant's turn; while a draft is open `assistant.tools` offers only `part.step_add` / `part.step_set` / `part.step_remove` (and the reads), and the system digest holds `part_draft`. Never saved", "the step refusals"),
        ("part.draft_get", "none", "`{draft}` (null when none is open)", "-"),
        ("part.draft_end", "none", "`{draft}` as it was; it is closed", "-"),
        ("part.step_add", "`shape`, `size`, `unit`?, `name`?, `op`?, `place`? `{on: {step, face}, centred_on, from_edges: {x+: {value, unit}...}}`, `position`?, `through`?, `pattern`? `{kind: row/ring/mirror/none, along, count, pitch, x, y}`", R + "; the draft changes, never the study; refused where the steps do not make one solid", "`no_draft`, `bad_rule`, `no_such_step`, the step refusals"),
        ("part.step_set", "`step`, and what changes, as part.step_add", R, "as part.step_add"),
        ("part.step_draw", "`on` (xy, xz, yz, or a face of the part so far: x-, x+, y-, y+, z-, z+), `outline` `{kind: rect/circle/slot, w, h, d, length, width, at: {x, y}}` each a `{value, unit}`, `holes`? the same, `length`? `{value, unit}` (a pull), `angle`? `{value, unit: deg}` and `axis`? u/v (a turn), `op`?, `through`?, `name`?", R + "; a drawing pulled or turned on the draft; where it stands is worked out (the face's middle)", "`no_draft`, `bad_rule`, the step refusals"),
        ("part.step_edges", "`kind` round/bevel, `r` `{value, unit}`, `edges` upright/top/bottom/all, `name`?", R + "; the edges of the draft's solid the words pick, rounded or bevelled", "`no_draft`, `edges_first`, `edges_none`, `bad_rule`, the step refusals"),
        ("part.step_remove", "`step`", R, "`no_draft`, `no_such_step`, `first_step`"),
        ("part.add_layer", "`part` (the layered part or one of its layers), `thickness`? `{value, unit}` or a bare number (as thick as the last layer when omitted), `open`?", R + "; one more empty layer outside the last, same shape, centre, length and mother", "-"),
        ("part.remove", "`part`, `all_instances`?, `dry_run`?, `open`?", R + "; plus `consequences: {head, items}`: what else the removal changes, said before it is confirmed", "-"),
        ("part.material", "`parts` [..], `choice`, `dry_run`?, `open`?", R, "`bad_parts`"),
        ("part.property", "`part`, `name`, `value` (null takes it back), `open`?", R, "-"),
        ("contact.set", "`between` [a, b] or `part` (every contact of that part), `resistance` `{value, unit}` or null, `open`?", R, "`bad_contact`"),
        ("effect.add", "`kind`, `sub`? (mechanical), `parts`?, `open`?", R, "-"),
        ("effect.set", "`effect`, `amounts`?, `where`?, `time`?, `sub`?, `dry_run`?, `open`?", R + "; with `dry_run`, nothing is written and `dry_run: true`", "`no_such_effect`, `bad_amounts`, `bad_where`, `bad_time`"),
        ("effect.remove", "`effect`", R, "`no_such_effect`"),
        ("study.set_sentence", "`text`, `open`?", R, "-"),
        ("study.set_kind", "`type`?, `duration`? `{value, unit}`, `vary`? [..], `tries`?, `have`? [..], `open`?", R, "-"),
        ("goal.add", "`quantity`?, `open`?", R, "-"),
        ("goal.set", "`goal`, `quantity`?, `where`?, `which`?, `when`? (peak/end), `limit`?, `forms`?, `open`?", R, "`no_such_goal`"),
        ("goal.drop", "`goal`", R, "`no_such_goal`"),
        ("question.answer", "`row` (`question:<key>`), `value`, `open`?", R + "; a resolver question on the model card, answered as C1 is", "`no_such_row`"),
        ("model.rigor", "`rigor` (sizing/design/publication/safety)", R + "; then the resolver", "-"),
        ("phenomenon.add", "`capability`, `parts`, `method`?, `params`?, `open`?", R + "; pinned on the parts named only; a damage phenomenon sets those parts' flags; a reaction's fuel must be a species of each part", "-"),
        ("phenomenon.set", "`row` (a solver row), `level`? (heat/lumped, heat/stack_1d, engine/meshfem, or <capability>/<method>), `params`?, `open`?", R, "`no_such_row`"),
        ("phenomenon.remove", "`row`", R + "; only what a person added", "`no_such_row`"),
        ("solver.add", "`kind` formula/table, `engine`, `usage`?, `produces`, `needs`?, `formulas`? (formula), `path`? (table), `parts`?, `open`?", R + "; a stand-in in place of a solver, the person's own statement", "-"),
        ("solver.set", "`row`, `params` (`formulas`, `needs`, `path`, `where`), `open`?", R + "; a stand-in the person stated", "`no_such_row`"),
        ("solver.remove", "`row`", R + "; a stand-in, or a part's 3-D mesh level", "`no_such_row`"),
        ("link.set", "`coupling`? (explicit/picard), `iters`?, `tol`?, `relax`?, `open`?", R + "; schedule.coupling*, checked by the core's own solver check", "-"),
    ]),
    ("Assistant (PROTOCOL \"Assistant\" below; every thought edit also takes `source`?, `sources`?, `dry_run`?)", [
        ("study.confirm", "`fields`? [path] or `all`?, `card`?, `open`?", R + "; plus `confirmed: [path]`", "-"),
        ("study.snapshot", "`label`?", "`{id, label, depth, kept}` (in memory only)", "-"),
        ("study.snapshot_summary", "`id`", "`{id, since, cards: {card: {added, changed, removed, count}}, proposals, waiting, line, rail}`", "`no_such_snapshot`"),
        ("study.restore", "`id`", "`{restored, depth, flow}`", "`no_such_snapshot`"),
        ("study.checkup", "none", "`{findings: [{id, severity, card, row, section, text, core?, action?}], counts, line, verdict, run}`", "-"),
        ("thought.digest", "`card`", "`{card, complete, needs, rows: [{id, kind, line, status, refusal?, mark?}], ..., proposals, waiting}` (about 1-2 KB)", "`no_such_card`"),
        ("catalog.search", "`kind` (material/substance/quantity/effect/phenomenon/study_kind), `query`", "`{kind, query, results: [{id, label, hint?}], more}` (at most 12)", "-"),
        ("assistant.ask", "`questions: [{fields: [path], prompt, why?}]`", "`{questions: [{id, n, card, rows, field, fields, prompt, kind, units, unit, choices, search, label}], flow_pending}`; the fields are marked waiting", "-"),
        ("assistant.tools", "none", "`{version, count, tools: [{name, description, input_schema}], source_rule, vocabulary}`", "-"),
        ("assistant.check_stated", "`text`, `quote`, `value`?, `unit`?, `kind` (load:<id>/time/time.start/time.lasts/time.within/length/temperature/a unit)", "`{quoted, read, reads, matches, why, by}`; the text is never kept or logged", "-"),
        ("assistant.check_material", "`text`, `quote`, `material_id`?", "`{quoted, status: stated/ask, candidates, why, material_id}`", "-"),
        ("assistant.apply", "`tool`, `input`, `text` (the person's words so far), `turn`?, `dry_run`?, `reply`?", "`{ok, tool, refused: {code, text_key, text, field?, quote?, why?, candidates?, row_code?} or null, digest, marks, opened, dry_run, result?, consequences?, notes?, reply?}` - the one guarded entry for every tool call a model makes (section Assistant, `assistant.apply`); `text` is read and dropped, never kept or logged", "a refusal is `refused` with a code from the closed list, never a JSON-RPC error"),
    ]),
    ("Model", [
        ("model.resolve", "none", "`{open, notes, starts, blocking, flow}` - Study.resolve on the current system", "-"),
        ("model.compile", "none", "`{ready, wired, problems, unavailable, notes, describe, starts}` - g4compile.compile_study, every sentence the core's", "-"),
        ("model.contract", "none", "`{will_answer, will_not_tell, cost, can_run, where_numbers_came_from}`. The lines it composes come by key with `args` beside the core's own words: `will_answer.goals[].line` (the goal line, as the sentence chip) with `parts` and `limit.shown_unit`/`shown_value`; `will_answer.asked_as_line` (`C4.asked_as`, `type_id`); `will_answer.condition_lines` (`C4.condition`: `load_id`, `number`, `unit`, `bodies`); `will_not_tell.reads_zero_lines` (`C4.reads_zero.unfed` / `.nothing`, `.everywhere` without a body: `quantity_id`, `body`, and the core's sentence in `core`); `cost.line` (`C4.runs`, counted: `count`, `slowest_id` free/seconds/minutes/hours). Method limits stay the core's (`source: core`). `can_run.blocked_here`: why a study that compiles cannot run here (`C4.blocked.engine`: an engine use that would start a program the fence does not let start; `C4.blocked.goal_zero`: a goal's own quantity reads zero in one of its bodies) - with any, `ready` is false and `state` is not_exercised or not_yet. `assumptions` (per goal), `warnings` (`C4.warning.nothing_drives`), `missing_lines` (each open question said `C4.missing.assumed` or `C4.missing.open`, as C1.zeros says it) and `runs_here` sit at the top level; goals' limits carry `placeholder`. A zero line `C4.reads_zero.given_zero` is a source the model holds that gives zero (a profile source of value and baseline 0). `can_run.state`: ready / sound_but_machine_missing / not_yet / not_exercised (compiling would start a process the service does not start; `can_run.not_exercised` names it) `will_not_tell.missing` is what the card shows; `missing_all` is every Study.missing item with `card` and `detail_reason` (`C4.detail.engine_runs_here`: an engine the core lists as not wired in that is set up and runs here, the contract ready; `C4.detail.loss_input`: a domain or question that only feeds the heat-loss method's deliberately unfed inputs). `missing_lines` items carry `card` too. The plan is compiled again when the fence changes, so these never contradict `can_run`.", "-"),
        ("model.methods", "`domain` (its index in study.domains, or its capability where it has one domain)", "`{domain, capability, question, off_means, methods: [{id, label, tier, cost, ready, current, limits, engine, engine_label, params: [{name, label, kind, unit, default, value, choices, minimum, maximum, help, from}]}]}` - the old MethodDialog's list", "`no_domain`, `ambiguous_domain`"),
        ("model.set_method", "`domain`, `method`, `params`? ({name: value})", "`{domain, flow}` - the method pinned, its settings merged (never dropped), the new method's defaults seeded, then resolved (SystemFlow._change_method)", "`no_method`, `no_param`, `bad_param` (g4system.Param.coerce's words)"),
        ("model.set_params", "`domain`, `params` ({name: value})", "`{flow}` - each coerced by the method's own Param, the domain pinned, resolved", "`no_param`, `bad_param`"),
        ("model.add_phenomenon", "`capability`", "`{flow}` - on every body it applies to, its first built method, defaults, why 'you asked for it', pinned (SystemFlow._add_phenomenon)", "`no_capability`, `applies_nowhere`"),
        ("model.constants", "none", "`{constants: [{name, label, kind, unit, default, value, choices, minimum, maximum, help, from: library/stated, belongs_to}], engine_settings, counts}`", "-"),
        ("model.executor_runs", "none", "`{core_run_count, trials, exact, at_most, extra_model_runs, differs_from_core, ladders_refused?, from}` - the runs the type's executor makes, beside Study.run_count", "-"),
        ("model.summary", "none", "`{bodies, domains, couplings, engines, constants}`; a domain's constants counted from the library (the catalogue default) and stated. A domain's or an engine use's `why` is null where the file states none, with `why_absent` (model.why_absent / model.engine_why_absent) Each coupling has `line`: `C3.takes` (or `C3.takes.material`) with `quantity_id`, `source_id`, `cadence_id`, and `from_name`/`to_name` by key (`C3.source.method` with `capability_id`, `method_id` and the catalogue's own names; `.engine`, `.material`, `.stated`, `.other`). A domain whose reason this service wrote has `reason` (`C3.reason.heat_loss`, `C3.reason.asked`) and `reason_id`; the resolver's reasons stay its words in `why`.", "-"),
    ]),
    ("Settings", [
        ("service.settings", "none", "`{settings: {fence, fence_mode, runs_root, runs_root_from, trial_workers, probes}, config_file, materials_catalog: {path, exists, chosen_by, said, shared_with_old_app, shared_words, entries}}` Also `documents: {path, from, syncs, home_documents, same_as_home}` (the person's Documents as Windows gives it, SHGetKnownFolderPath), `runs_root_note` (`settings.runs_root_note.local` for the default, `.syncs` where the folder syncs, else `settings.runs_root_note`; with runs_root, runs_root_from, syncs, exists) and `runs_root_proposal: {path, syncs, applied: true}` (kept for the batch before: the local default is applied).", "-"),
        ("schedule.set", "`dt`? (s, or {value, unit}), `output_every`?, `integrator`? (ros2/rk45/rk4), `rtol`?, `atol`?, `clear`? ([\"rtol\", \"atol\"])", "`{detail, flow}` - checked by the core's own solver check (g4system.System._validate_solver); `detail` as B4's", "`schedule_refused` with the core's sentence"),
        ("service.set_settings", "`runs_root`?, `fence`? (true/'all', 'native', false/'off'), `probes`? (python/none), `trial_workers`?", "`{settings}` - for the life of the process; the config file is not written", "-32602 for a bad value"),
    ]),
    ("Run", [
        ("run.start", "`folder`? (absolute, empty or new), `root`? (a runs root; default the `runs_root` setting)", "`{folder, root_from, pid, disk: {free_bytes, total_bytes, drive}, runs_total, status, live_series}`. The study is snapshotted to `<run>/study.json` and a detached worker is started at below-normal priority", "`not_resolved`, `nothing_to_run`, `folder_not_empty`, `inside_core`"),
        ("run.status", "`folder`", "status.json: `{state, pid, started, heartbeat, finished?, title, study_type, runs_done, runs_total, last_run?, error?, reasons?, fenced?, refused_starts?, saved?, saved_label?, summary?, disk, cancel_requested}`; `state` starting / compiling / running / saving / done / failed / cancelled, or `interrupted` (with `state_written` and `interrupted` words) where the worker's pid is gone or it has not beaten for 120 s Also `phase: {id, label}` (the state, named by key), `error_plain` for a failed run (a keyed sentence first; the core's words stay in `error`), and for a many-run study `saved_runs: [{index, label, folder, headline}]` (every run of a study of at most 12) and `headline_rule` (highest / lowest: the saved run is the one whose first goal's value is the worst against its limit).", "`no_run`"),
        ("run.log", "`folder`, `after`? (line offset, default 0), `limit`? (500)", "`{lines: [{line, time, text, source}], next, total}`", "-"),
        ("run.cancel", "`folder`", "the status after the `cancel` file is written; the executors poll it", "`no_run`"),
        ("run.list", "`root`?", "`{root, runs: [status], disk, legacy_root?}`, newest first; with no `root`, `legacy_root: {path, exists, runs}` says whether the folder runs went to before (~/Documents/Multiphysics/runs) holds any (read only). Each row has `ask` (the study's sentence: written by the worker at its start; for an older run read from its study.json snapshot) and `headline` (`{goal, describe, value, unit, passed, body}`: the first goal's answer, written by the worker when the run is saved; null for a run before this or one that did not finish) and `spark: {t, v, unit, body, signal, limit}` (the first goal's course, at most 24 points kept as result.series keeps them, and the value of the limit judging it; written with the headline) - no saved run is loaded", "-"),
        ("run.study", "`folder` (a run folder)", "`{folder, study_file, title, sentence, study_type, rigor, samples, goals: [{goal, quantity, where, reduce, describe}], loads: [{load, where, value, unit, describe}], vary: [{target, kind, describe}], within, schedule}` - read off the run's study.json snapshot, opened apart: the current study is not touched. `describe` is the core's words (Goal/Applied/Vary.describe); `within` (label, assignments) once the run is saved", "`no_snapshot`, `open_refused`"),
        ("run.scene", "`folder`, `quantity`?, `time`?, `reduce`?", "before the run is saved: `{tinted: false, study_file, scene}` (geometry.scene's shape, from the snapshot); once saved: result.scene's answer with `tinted: true` - by `quantity`, else the first goal's quantity and reduction", "`no_snapshot`"),
    ]),
    ("Result", [
        ("result.open", "`folder` (a run folder, or a saved run folder holding run.json)", "`{goals: [{goal, ask, quantity, unit, value, value_body, value_max, limit: {source, source_words, judged, shown, said}, crossing: {at_s, body} or {never, through_s}, passed, bodies: [{body, signal, final, max, min, max_at_s, min_at_s, waiting_samples, held_from_s, verdict: {passed, worst, limit, margin, words}, time_beyond_s, extreme, account: [{what, said}]}]}], study_result: {study_type, summary, describe, answer, estimates, runs, figure, sampling?}, trust, said, within, cancelled, record, live_series, messages: [{text, t_s: null}], messages_time, all_data: {signals, profiles, fields, engine_calls, exports: [{id, label}], export_with}, lead: answer|all_data}`; each goal has `assumptions` (the zeros its answer stands on, keyed - `assumption.zero.<quantity>` - from the run's own compiled model; null for a run saved before), `flat` and `flat_words` (`result.flat.shown`, where its value never moved: `args.value` and `unit` in the catalogue unit, `shown_number`/`shown_value` and `shown_unit` - the limit's shown unit, else °C for a temperature); the top level has `warnings` (C4.warning.nothing_drives); a goal's `limit` has `placeholder` and `placeholder_words` where the limit judging it is a catalogue placeholder; a many-run figure's points have `varied: [{target, id, label, unit, value}]` and the figure `range: {low, high, unit, words}`; each goal's `limit` has `shown_unit` and `shown_value` (the unit the limit was typed in, from the run's own study's interview state, and the limit read in it; null where none was kept); each goal also has `forms` (B2.form's choice from the run's own study; `[\"number\"]` for a run saved before) and `views: {over_time: {signals: [{body, signal}]}, through_part: {available, profiles: [{body, signal, samples}], fields: [...], missing_bodies, why_not}}`; `lead` is `all_data` when any goal chose `everything`. `extreme` is where the goal's largest/smallest value was: for a max/min reduction `{value, operator, at_m [x,y,z], ties, t, samples_at_extreme, near: {band, places, box_m, share_of_spread}}` from the reduction's own at_x/at_y/at_z/ties signals (g4reduce.BESIDE), else from a recorded field of the quantity in the body `{value, operator: max, t, field}` with `along` (a profile, 0-1) or `at_m, ties, index, location, frame, box, faces` (a mesh) (Result.hottest), else null. `sampling` (uncertainty only): `{status, requested, seed, goals: [{goal, quantity, requested, valid, invalid, not_returned, status, statistics, withheld, few_for_tails, few_for_tails_words}], threshold: {tails: 100}, not_computed}` - the core computes no standard error", "`no_saved_run`, `saved_run_refused` (g4runfile.load's words)"),
        ("result.trust", "`folder`", "`{state, items: [{id, label, value, state: fine/look/bad/null, words, flagged_by}], note}` - a state only where the core flags one The balances item has `reason` (not_reported / residual / within_bounds) and `reason_words`; `state_measured` leaves an unreported residual out of the strip's state; each item has `depth` (detail / expert) and `expert_fields` names the fields only Expert shows.", "as result.open"),
        ("result.signals", "`folder`", "`{samples, signals: [{name, label, label_signal, quantity, body, kind, unit, unit_from?, load?, waiting, held_from_s, invalid, withheld, field, internal, noise}]}` - `label` is the quantity's plain label (catalogue help, as the quantity lists use) and the body; `label_signal` is g4viz.label_of's; a stated load's signal (`load_<id>_<body>.out`) carries `load`, its quantity and the catalogue's unit; `noise` `{sd, from}` where Result.noise holds one for the quantity and body, else null", "as result.open"),
        ("result.series", "`folder`, `signals` [names], `max_points`? (2000)", "`{series: [{name, t, v, points, of, waiting, waiting_until_s, held_from_s, min, max, min_at_s, max_at_s, noise}], rule}` - decimated keeping first, last and each bucket's min and max; samples before the first answer left out; a non-finite sample as null; `min_at_s`/`max_at_s` the first time of the min/max over every sample", "as result.open"),
        ("result.profile", "`folder`, `signal` (a profile field), `max_steps`? (200)", "`{quantity, unit, steps: [{t, edges, widths, values, kind, measures, axis, body}], carpet: {times, edges, values, edges_vary}, of}`", "`no_field`, `not_a_profile`"),
        ("result.fields", "`folder`", "`{fields: [{name, quantity, body, rank, samples, times, on: mesh/profile, components, kind, location, cells, points, cell_type, faces, read_as}]}` - list only", "as result.open"),
        ("result.provenance", "`folder`", "`{provenance, solver_settings, materials, app}` `phase_by: {body: {id: stated|label|largest_part, words}}`.", "as result.open"),
        ("result.engine_calls", "`folder`", "`{calls: [{folder, name, files, time, engine, usage, text_files: [{file, bytes}]}], note, read_with, count_words}` - the call folders under the run's engine_runs/ and work/, oldest first; `time` the folder's write time, `engine` and `usage` from its request.json", "-"),
        ("result.engine_call_file", "`folder`, `call` (a call's name or folder, as result.engine_calls lists it), `file` (a name directly inside it), `max_bytes`? (262144, also the cap)", "`{file, bytes, returned, truncated, text}` - text files only (.json .log .txt .inp .dat .sta .cvg .csv .out .msg), decoded as UTF-8 with replacement", "`outside_run`, `not_text`"),
        ("result.integrity", "`folder`, `against_open`? (bool: say how the open study differs)", "`{readable, app: {commit, changed, said}, study_digest, saved_at, version, fields_file, said, mismatches, today_differs, today_pairs: [{body, property, at_K, saved: {value, unit, tier, word, source}, today: {...}, from}], sha256: {run.json, study.json, fields.vtkhdf: {path, sha256, bytes} or null}}`; an unreadable record comes back `readable: false` with the core's refusal. `today_pairs` are g4runfile._today's comparisons as data", "-"),
        ("result.export", "`folder`, `out` (absolute folder), `what` report/csv/paraview/all", "`{written: [paths]}` - g4report.write, Result.write_csv, g4vtk.write_result", "`inside_core`, `bad_export`"),
        ("result.scene", "`folder`, `quantity`, `time`? (s; the last sample when omitted), `reduce`? (a reduction, as a goal names it), `run`? (a many-run study's run: its index or label; default the headline's)", "`run: {index, label, headline, rule, choices}` says which run it shows, and `range_all: {min, max, unit, runs, from}` is the range over every run the study kept (one colour scale for all of them); where the quantity has a profile (a Field, not a mesh) in a body, `tint.profile: {signal, values, widths (fractions summing to 1), unit, kind, along, axis_said, from, resampled, cells, t, run_min, run_max}` at the sample nearest `t` - `along` from the model's own Field.axis: x / y / z (a slab whose orientation is stated), radial_cyl (r), radial_sph (radius), null where the model says only \"depth\" (a slab it was given no orientation for); `from` near_face, centre or inner_face, and `from_end` low / high (the lower or higher coordinate on `along`): low for a radius, which runs from the centre or inner face outward; null for a slab, whose cells run from its front face while the model does not know which way round the box sits (an orientation only names the axis) - then draw one colour; at most 64 cells, merged by width-weighted mean (an amount by its sum); `range` and `range_all` include the profile cells; a mesh field gives no profile; `{quantity, t, range: {min, max}, scene}` - the saved run's bodies in geometry.scene's shape, each with `tint: {signal, value, t, extreme}` or `{value: null, why}`; `extreme` is the reduction's own place at that sample (`{at_m, ties, t}`) where it publishes one", "as result.open"),
        ("result.compare", "`a`, `b` (two run folders)", "`{a, b, rows: [{section, path, where, a, b, a_absent, b_absent}], sections: [{id, label, rows}], assignments: {a, b}}` - every place the two study.json snapshots differ (g4runfile.study_differences), grouped by section (study, goals, loads, model.regions, model.materials, vary, schedule, domains, engines, model.geometry, other); no interpretation", "`no_snapshot`"),
    ]),
    ("Machine", [
        ("machine.engines", "none", "`{engines: [{id, label, modes, needs, cost, detect, note, meshes, check: {method, exercised: false, why}, found, found_by, version: null, version_note, native_bridge, uses: [{use, runs_where}], check_here: {method, native_only, last}, found_state, found_words}], study_uses, last_compile_refused_starts, fence, on_path, builtin: {ready: null, methods_built, methods_with_an_engine, text, not_claimed}}` - Three things are kept apart: `here` `{state, runs_where, items: [{what (program/package/python/geant4), name, path, version, from, base_missing?}], missing: [{what, name, runs_where?}], words, python, by}` - found on this computer by file lookups only (machinefind.found: what the core's bridge needs, needed_modules / needed_executable, looked for in the connection's path, the PATH, the core's tools/solvers, and the Pythons a worker could run in), state found / partly / not_found / elsewhere (runs in WSL or Docker, not checked here) / not_looked_up, never \"works\"; `connection` `{state (not_used / complete / missing), uses: [{use, state, runs_where, missing, said (the core's available() words where a key is missing, asked before it starts anything), dead: [{field, path, said}], offers: [{id, use, field (executable/python), value, from, was, words}]}], words}` - this study's connection (machinefind.connection); `check_here.last` - what a machine.check the person pressed ran, with `at`. `found` and `found_state` are `here`'s alone; a check's answer is never folded into them. `check.exercised` follows the last machine.check. `builtin.ready` is null: the built methods that name no engine run in the core's own Python, but one may still need a package or start a worker of its own, so readiness is a compile's to say; the core tells an engine's version only in a run's provenance `fence: {mode, policy (the same: the fence mode in force), words (machine.fence.<mode>), probes, starts}`.", "-"),
        ("machine.check", "`engine` (an adapter kind: a catalogue engine, a native bridge, or table/command/analytic), `use`? (an engine use id of the open study)", "`{engine, use, checked, runs_where, usable, said, starts, at}` - the core's own Check (`make_adapter(engine, 'check', params).available()`, with the use's connection) under the fence's native mode, for a native runtime; a Docker runtime, and a WSL one without `start_wsl`, is `checked: false` with `why` (machine.not_checked_container) and nothing is started. `start_wsl: true` (the person pressed the WSL check), for a use that runs in WSL: one bounded sequence, `steps: [{step: wsl / version / file / command, ok, said?, program?, key?, path?}]` - the core's wsl_available, the program's `--version`, `test -e` of each file the connection names on the Linux side - each with a 60 s timeout; only `wsl` starts pass the fence while it runs, never one that would stop, remove or change a distribution; WSL is never shut down", "-"),
        ("machine.accept_offer", "`offer` (an offer id from machine.engines' connection.uses[].offers)", "machine.engines' result, after the offer's field (executable or python) entered that use's own params - the study changes only here, never on listing or opening; `refused` (machine.offer.gone) where the offer no longer stands", "-"),
    ]),
]

HEAD = """# Multiphysics desktop service - protocol `mpservice/1`

The UI knows no physics: it draws what this service hands it. The
service is a Python process that imports the physics core
(this repository's g4study, g4catalog, g4compile, g4regions) read-only and
turns it into a question flow of cards.

Every example below was captured from the running service by
`service/tools/capture.py`; this file is generated by
`service/tools/make_protocol.py`. Long values are cut and marked
`"... (N more)"`; the whole exchange is in `fixtures/examples/<method>.json`.

## Transport

- Start: `python -I -B desktop/service/mpservice_main.py`
  (`-I` keeps the folder off `sys.path`, so the launcher adds it; `-B` and
  `sys.dont_write_bytecode` keep bytecode out of the core).
- JSON-RPC 2.0, **one JSON object per line** on stdin, one per line on stdout,
  UTF-8. Params are named (an object). A request without `id` is a
  notification and gets no answer. A batch (array) is answered as an array.
- stderr carries logs (`[mpservice] ...`); stdout carries nothing else.
- One study per process.
- The core is found at `$MPSERVICE_CORE`, else `service/mpservice.config.json`
  `{"core": "..."}`, else the repository the service sits in.
- The person's own materials catalog is the core's: `$GEANT4APP_CATALOG`, else
  `~/Geant4app materials/catalog.json` (read; written only by a custom matter
  answer with `keep_in_catalog: true`).

## Errors

| code | meaning |
|---|---|
| -32700 | the line is not JSON |
| -32600 | not a JSON-RPC 2.0 request |
| -32601 | method not found |
| -32602 | invalid params (a param missing, unknown, or of the wrong type) |
| -32000 | refused: `error.data.code` names why, `error.data.text` says it (a Text) |
| -32603 | a fault in the service: `error.data.trace` |

A refusal of an **answer** is not a JSON-RPC error: `flow.answer` returns the
flow with the refusal on the card that caused it and `refused: {card, code,
text}` beside it, and the study is left as it was.

## Where runs go

Runs are kept on this computer: by default in the local app data folder
Windows gives (`...\\AppData\\Local\\Multiphysics\\runs`; elsewhere the platform's
local data folder), never in a folder that syncs. The folder is made when a
run is started. In order: `run.start {root}`, `service.set_settings
{runs_root}`, `MPSERVICE_RUNS`, `runs_root` in `mpservice.config.json`, then
that default. `service.settings` says which (`runs_root_from`).

## The process fence

The desktop app starts the service with no fence setting, so it runs with the
fence fully on (`fence_mode: all`): no solver, worker, WSL or Docker is
started. That is decided by the service (`core.load_settings`: the
`MPSERVICE_FENCE` environment variable, else `mpservice.config.json`'s `fence`,
else on). A study that needs an engine running on this machine (CalculiX, the
mesh conduction solver, ...) runs once the fence is `native`:
`service.set_settings {fence: \"native\"}` for the life of the service, or
`{\"fence\": \"native\"}` in `service/mpservice.config.json`, or
`MPSERVICE_FENCE=native` before the app starts. WSL and Docker are never
started. `catalog.example_check` says which examples that switch would let run.

## Text

Every sentence is a Text: `{"key", "text", "source"}`.

- `source: "app"` - the service's own sentence. `key` is stable; translate by
  key (`text.table` lists every key with its English template).
- `source: "core"` - the catalogue's or the core's own words (a load's
  question, a method's limits, a resolver question, a compile refusal),
  returned verbatim with `from` naming where they came from. Never translated.
- `source: "study"` - the person's own text (a body's name, their sentence).
- Wherever an app Text's `args.quantity` is an English name, `args.quantity_id`
  carries the quantity's id (name it in your own language from that); body
  lists ride as `args.bodies`, answer forms as `args.form_ids`.
- An app Text said with values carries them in `args` (`{count: 3}`,
  `{quantity: "Thermal conductivity", where: "Fuel"}`), so a translation
  fills its own template. A counted sentence comes back under its form's key
  - `<key>.one` or `<key>.other` (English: one for exactly 1) - with
  `plural: {of: <key>, count}`; `text.table` lists both forms and the bare
  key. Counted sentences: A2.contacts, have.read_by, run.interrupted.silent,
  geometry.remove.repeated, model.domain.ambiguous.

## Cards

A card holds: `id, station, kind, prompt, why, options,
default, writes, required, refusal` plus `answered` and `value` (the study's
current value, in the answer shape of the kind). `protocol/cards.schema.json`
gives every kind's options and value shape.

Order: **A** `A1.sentence` text - `A2.parts` bodies (parts are
added with `geometry.*`) - `A3.matter:<body>` material (one per body; a single
`A3.matter` list beyond six bodies) - `A4.start_temperature` number_unit -
`A4.fixed` checklist; **B** `B1.type` choice - per goal `B2.quantity:<g>`
quantity, `B2.where:<g>` bodies, `B2.form:<g>` checklist (what to see:
`number`, `over_time`, `through_part`, `everything`; several may be chosen;
default `["number"]`; stored in the study's `outputs` as `{goal, show}`),
`B2.reduce:<g>` reduce and `B2.at:<g>` number_unit (both only while
`number` is chosen: the core reads `at` nowhere but its file) - `B2.quantity:new` while there is no goal or another was asked for
- `B2.more` - per goal `B3.limit:<g>` limit - `B4.duration` duration -
`B5.loads` loads - `B5.heat_loss` choice (\"Does it lose heat to its
surroundings?\": `insulated`, the default, or `own` with `fields` surroundings
(K / C) and h (W/m2/K); written as a pinned `convection/correlation` domain per
part - T_in, h, and the part's outer area - which with no flow takes
h*A*(T - T_in) off it; no \"still air\" choice: the catalogue has no film
coefficient for it) - `B6.have` list - `B7.rigor` choice; **C** `C0.resolve`
action (while the resolver's answer is stale) - `C1.open:<kind>:<quantity>@<where>`
one per blocking or answered open question (a `field` one carries
`options.candidates` - every catalogue method that computes the quantity for
the body, with tier, cost, ready and `answers_as_field`, the core's own test -
and `options.engines`; every C1 card has `why_items`, its reason as separate
Texts) - `C1.form:<g>@<body>` info, not blocking, where a goal asked
`through_part` and the compiled model publishes the quantity in that body
only as one number, with `why_items` and `writes` (its exit takes
`through_part` off the goal's forms) - `C1.zeros` checklist (the
non-blocking ones, each with its own card id and what the resolver took for it)
- `C2.vary` list (its refusal shows once it was answered; `still_needed` carries it before) and `C2.samples` number (only for a type that varies); a goal that would repeat another (same quantity, bodies, forms, reduction) is refused as `duplicate_goal` -
`C3.model` info - `C4.contract` info.

Absent when they do not apply: no `B4.duration` or `B2.at` for a type without a
clock (steady_state); no `B2.where`/`B2.reduce` for a quantity that is one
number for the whole model; no C cards before the first goal; `B3.limit` has no
"none" option and is `required` for a type that needs criteria (event,
lifetime, design_point, optimise); `B6.have` is required for calibrate (a
measurement) and regression (a baseline); `C2.vary` only where the type needs
vary, and for compare.

`answered`: a person answered or accepted it in this session, or the study was
read from a file (its fields are the file's statement), or the value is no
longer the card's default. A change to the system or the question clears
`resolved`; the C1-C4 cards then give way to `C0.resolve`. Answering B7 (the
last question card) resolves, as the old app resolves on leaving its last
question step. Answering a C1 card resolves again, and the cards that existed
only to support an answer go with it (see `fixtures/wall_loss_*`).

## Fixtures (`protocol/fixtures/`)

| file | what |
|---|---|
| `new_study_0_empty.flow.json` | `study.new` |
| `new_study_1_one_part.flow.json` | one box, filled with 316 stainless steel |
| `new_study_2_goal.flow.json` | the goal "temperature" chosen |
| `new_study_3_resolved.flow.json` | every card answered or accepted; resolved, contract ready |
| `new_study_saved.study.json` | that study as saved (the old app opens it) |
| `wall_loss_0_resolved.flow.json` | a goal with two phenomena behind it: asked, nothing adopted |
| `wall_loss_1_corrosion.flow.json` | corrosion chosen: what heats the body is now asked |
| `wall_loss_2_none.flow.json` | taken back: that question is gone |
| `shipped_17_pressure_vessel.flow.json` | a shipped study as opened |
| `shipped_krusty_free_run_study.flow.json` | a shipped engine study as opened (OpenMC + meshfem) |
| `shipped_fuelrod_study.flow.json` | a shipped study with answered open questions |
| `run_tiny_status.json` | the tiny run's final status (done) |
| `result_tiny_open.json` | `result.open` of the tiny run: a FAIL against your limit, its crossing and time beyond |
| `result_tiny_signals.json` | `result.signals` |
| `result_tiny_series.json` | `result.series` of two signals, 40 points |
| `result_tiny_trust.json` | the trust strip |
| `result_tiny_profile.json` | `result.profile` of the body's temperature profile |
| `run_map_status.json`, `result_map_open.json` | a finished 2-point map: StudyResult, its grid figure |
| `matter_preview_by_mass.json` | `matter.preview` of 88/12 U-Mo by mass: both bases, labelled |
| `catalog_examples.json` | `catalog.examples` |
| `shipped_09_wind_farm_as_copy.flow.json` | a shipped study opened as a copy (no path) |
| `scene_repeated_and_nested.json` | a scene with a repeated part (copies and `repeated_parts`) and two overlapping children (`said`) |
| `examples/geometry.add_body.said.json` | an edit whose reply carries the core's nesting sentence |
| `shipped_17_summary_couplings_derived.json` | `model.summary` of a file stating no couplings: the ones the resolver would derive, on a copy |
| `examples/<method>.json` | each method's captured request and response |
| `examples/flow.answer.refused.json` | an answer refused in the core's words |
| `examples/error.no_such_card.json` | a JSON-RPC error |

## Saving is invisible

`study.save` writes the bytes the core's `Study.save(path, spec)` writes and
changes nothing in memory: the core's own save also sets the study's model and
path and marks every domain, engine use and question as stated
(`_now_stated`, g4study.py l.2894-2912), which the resolver then keeps. The app
autosaves after every answer, so a save here is not an answer: `answered`, the
defaults offered, the open questions and taking an answer back are the same
with and without saves (tests/test_saving.py). A study made here is saved as a
draft (`multiphysics_desktop.draft`, with the cards answered in
`confirmed`), so a half-finished draft reopens half-finished; a file from
elsewhere is the file's statement and every card it holds is answered.

## Engines and the fence

The fence has three modes (`service.set_settings {fence}`, `"fence"` in
mpservice.config.json, `MPSERVICE_FENCE`): `all` (default: start nothing but
`python -c "import X"` probes), `native` (also a native solver or a Python
worker on this machine - never WSL, Docker, git or a shell), `off`. The run
worker puts every engine's work in `<run>/work`, overriding each engine use's
`workdir` in the run's own study - the core's long-run driver does the same
(tests/run_krusty_free_run.py l.333, 452) - because a bridge's default
`engine_runs` and a shipped study's own (`tests/calculix_validation`) are
relative to the core's folder. The saved run's study therefore holds that
`workdir` (status.json `workdir_overrides` says what it was). Engine uses
themselves (the old UsageDialog: usage mode, connection file, backend,
per-face boundaries and their precedence) are not edited by this service yet.

## The interview's own state in the file

Two things the interview knows that no core field holds - a part a person
chose to leave empty (an empty mixture is also what a part not yet asked
about holds), and A1's sentence while there is no goal to carry it - are
saved under one top-level key, `multiphysics_desktop`:

```json
{"multiphysics_desktop": {"version": 1, "emptied": ["Gap"], "pending_ask": "..."}}
```

The core keeps a key it does not know as it is (`Study.from_dict` ->
`unknown` -> `to_dict`, g4study.py l.2827, 2867-2872): a load -> save writes
it back byte for byte, and resolve and compile do not read it (tested). It is
written only when there is something to keep, and taken out when there is
not, so none of the 55 shipped files gains it. `Study.to_dict` writes unknown
keys first, so it sits at the top of the file.

## Runs (the Run station)

`run.start` snapshots the open study into a new run folder
(`<runs root>/<yyyymmdd-hhmmss>-<title slug>/`) and starts a **separate,
detached** worker (`python -I -B service/mpworker_main.py <run folder>`,
below-normal priority on Windows). The worker outlives the window and the
service. It does what the old app's RunDialog does: `compile_study`, then
`g4studytypes.run_study(study, spec, runtime, log, cancel)`, then
`g4runfile.save(the best run's own plan, its result, <run>/saved, within)`.

| file in the run folder | what |
|---|---|
| `study.json` | the study as started (Study.save's bytes, the open study untouched) |
| `status.json` | the worker's state, rewritten whole every 2 s (heartbeat) and on every change |
| `log.jsonl` | every line the executors log, `{line, time, text, source}` |
| `cancel` | written by `run.cancel`; the executors' `cancel` polls it |
| `saved/` | the saved run (`run.json`, `fields.vtkhdf` where a field is on a mesh) |
| `study_result.json` | what the study made of its runs: summary, answer, estimates, every run's label, assignments, error and goal values (the core keeps a StudyResult in memory only; this is the service's file) |
| `worker.log`, `worker.pid` | the worker's own output, and its pid as started |

**Honest limit:** the core returns a run's result in memory at its end. While a
run runs there are **no live sample series** - only the log lines, the state
and the run counts (`runs_done`/`runs_total`; done is counted as each trial
returns). Nothing in the protocol fakes a live trace.

With the process fence on (the default; `service.set_settings {fence}` or
`"fence"` in mpservice.config.json, or `MPSERVICE_FENCE=0`), the worker starts
no solver, worker, WSL, Docker or git: a study that needs an engine fails
cleanly with `state: failed`, `fenced: true`, `error` = "The study is sound.
This machine is missing what it needs to run:" and the core's own `reasons`.
The saved run's commit is then read from the core's .git files (no git
process), and whether its tracked files differ is said as not known. Trials
run one at a time (`trial_workers`, default 1).

A regression study with no baseline is refused before it runs: the core would
write `baseline.json` into its working folder, which is the core's own.

## Results (the Answer station)

`result.*` reads a saved run with `g4runfile.load` - a run folder or a saved
run folder - and answers with the core's own readers (`goal_value`,
`goal_account`, `crossing`, `time_beyond`, `g4study.goal_limit`), their
sentences verbatim. The trust strip states fine/look/bad only where the core
flags it (g4report's balance verdict, stiffness, cancellation, non-finite
signals, a withheld signal, a coupling window an engine says did not
converge); elsewhere it gives the number alone. Shapes: `protocol/results.schema.json`.

## What the service will not start

Compiling asks the machine whether each engine is there
(`g4native.Bridge.available`), which can start WSL (`wsl -l -q`), Docker
(`docker info`), a worker, or the solver's Python. Every start is fenced:
WSL, Docker, workers and solvers are refused with an OSError the core reports
as "unavailable" (and listed in `starts_refused`); a bare
`python -c "import <module>"` probe is let through from a scratch folder
(`MPSERVICE_PROBES=none` refuses it too). So a study whose engine runs in WSL
reads "sound but this machine is missing what it needs" here even where WSL is
installed. `machine.engines` lists each engine's Check as not exercised.

## Methods
"""


def shorten(value, depth=0, items=3, text=240):
    if isinstance(value, dict):
        if depth > 7:
            return "... (object)"
        return {k: shorten(v, depth + 1, items, text) for k, v in value.items()}
    if isinstance(value, list):
        head = [shorten(v, depth + 1, items, text) for v in value[:items]]
        if len(value) > items:
            head.append(f"... ({len(value) - items} more)")
        return head
    if isinstance(value, str) and len(value) > text:
        return value[:text] + f"... ({len(value) - text} more characters)"
    return value


def flow_short(value):
    """A flow in an example: its cards by id, kind and answered only."""
    if isinstance(value, dict) and "cards" in value and "stations" in value:
        return {"stations": [{"id": s["id"], "cards": s["cards"]} for s in value["stations"]],
                "current": value["current"], "resolved": value["resolved"],
                "cards": f"... ({len(value['cards'])} cards; see fixtures/examples)"}
    return value


def example(method):
    path = os.path.join(EXAMPLES, f"{method}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    response = data["response"]
    if "result" in response and isinstance(response["result"], dict):
        result = dict(response["result"])
        if "flow" in result:
            result["flow"] = flow_short(result["flow"])
        result = flow_short(result)
        response = dict(response, result=result)
    return data["request"], shorten(response)


def main():
    from mpservice import rpc
    listed = {m for _group, rows in METHODS for m, *_ in rows}
    missing = sorted(set(rpc.METHODS) - listed)
    if missing:
        raise SystemExit(f"methods not documented: {missing}")
    out = [HEAD]
    for group, rows in METHODS:
        out.append(f"\n### {group}\n")
        for method, params, result, errors in rows:
            out.append(f"\n#### `{method}`\n")
            out.append(f"- params: {params}")
            out.append(f"- result: {result}")
            out.append(f"- errors: {errors}")
            found = example(method)
            if found:
                request, response = found
                out.append("\nRequest:\n\n```json\n" + json.dumps(request, ensure_ascii=False) + "\n```")
                out.append("\nResponse (captured" + (", shortened" if json.dumps(response) != "" else "")
                           + f"; whole in `fixtures/examples/{method}.json`):\n\n```json\n"
                           + json.dumps(response, indent=1, ensure_ascii=False) + "\n```")
            else:
                out.append("\n(no captured example)")
    for name, title in (("flow.answer.refused", "A refused answer"),
                        ("error.no_such_card", "A JSON-RPC error")):
        found = example(name)
        if found:
            request, response = found
            out.append(f"\n### {title} (captured)\n\n```json\n" + json.dumps(request, ensure_ascii=False)
                       + "\n```\n\n```json\n" + json.dumps(response, indent=1, ensure_ascii=False) + "\n```")
    # the thought cards' contract, kept beside this script
    with open(os.path.join(HERE, "protocol_thought.md"), encoding="utf-8") as handle:
        out.append(handle.read().rstrip("\n"))
    # the assistant's ground, kept beside it
    with open(os.path.join(HERE, "protocol_assistant.md"), encoding="utf-8") as handle:
        out.append(handle.read().rstrip("\n"))
    with open(os.path.join(PROTOCOL, "PROTOCOL.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(out) + "\n")
    print("PROTOCOL.md written:", len(listed), "methods")


if __name__ == "__main__":
    main()
