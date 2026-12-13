
## Thought cards

**Status.** All four cards are served live. This section is kept
in `service/tools/protocol_thought.md` and appended by `make_protocol.py`. Every `protocol/fixtures/thought_*`
card fixture is written by `service/tools/capture_thought.py` from the running service and pinned by
`tests/test_thought.py` (stories A and B, the layered sphere L, and the shipped studies K, C and P). The rules the core sets are
written where they bind.

### What replaces what

The ~20 question cards (`A1.sentence` ... `C4.contract`) become **four cards**, one per station:
`system`, `effects`, `question`, `model`. The rail is `system · effects · question · model · answer`; the
run is the passage from `model` to `answer`, not a card. A card is a list of **rows**; a row is closed (one
line) or open (its form, edited in place); the app keeps at most one row open. A person who knows nothing
finishes every card without opening a row. There is no Expert switch: depth is a row's form.

- **New study** (Home) calls `study.new`, then `thought.card {card: "system"}`. A1 is gone.
- **A shipped example** opens on `model` (as C4 today): `study.open {copy: true}` then
  `thought.card {card: "model"}`; "Look through it from the start" walks `system` onward.
- Every **edit** returns a `ThoughtReply` (below): the card the edit was made on, rebuilt, and the flow
  heads. The study is autosaved by the app as today; a save is not an answer.

### Reading

#### `thought.flow`
- params: none
- result: `ThoughtFlow`:
  `{version: "thought/1", rail: [{id, label: Text, state: done|here|open|later}] (5, ends with answer),
  cards: [{id, title: Text, label: Text, reached, complete, needs: Text|null}] (4), current, current_rule:
  Text, title: Text, resolved, opened_as: new|draft|file|copy|example, file (as study.get's), said_on_load:
  [Text], run: {can_run, state, folder: Text}|null}`.
- `title` is the study's name as a Text: the keyed `A1.default_title` ("Untitled study") while it has none,
  else the person's words as typed, `{key: null, text, source: "you"}`.
  A title made from the sentence is cut at a word boundary and ends with an ellipsis when it is longer
  than 60 characters, never mid-word.
- `reached`: the person has stood on the card (kept as `multiphysics_desktop.reached`, see "Files").
  `complete`: nothing on the card waits (`needs` null). `current`: a draft reopened lands on the first card
  not complete; a new study on `system`; a file or an example on `model`.

#### `thought.card`
- params: `card` (system|effects|question|model), `open`? `{row, section?}`
- result: `ThoughtReply` `{card: ThoughtCard, flow: ThoughtFlow, refused?, notes?}`.
- `open` asks for that one row's `form` (forms are computed: a curve, a face list, a method list, the
  catalogue's limits). The service keeps no open-row state; **every** thought edit (`part.*`, `contact.set`,
  `effect.*`, `goal.*`, `study.set_*`, `question.answer`, `model.rigor`, `phenomenon.*`, `solver.*`,
  `link.set`) takes the same `open` so its reply comes back with the row still open
  (`tests/test_thought_edits.py` calls each one with it). `section` names the part of the form the app
  focuses (`time`, `where`, `level`, `lead`, `vary`, ...).
- **An add opens its new row**, whatever `open` was sent: `part.add` at `shape` (a layered part at
  `layers`), `effect.add` at `amount` (at `where` while it waits for its part), `goal.add` at `goal`,
  `solver.add` at `solver`, `phenomenon.add` at `lead`. A removal whose `open` names the row it removed
  answers with no row open. A row named by `open` that does not exist is still `-32000 no_such_row`.
- `thought.stand {card}` -> `{reached}` (as `flow.stand` today): where the person stands, navigating.

#### Shapes (JSON schema: `cards.schema.json` `$defs/thought_*`)

```
ThoughtCard {id, title: Text, note: Text,
  assumptions: [{id, text: Text, about: {kind, parts}, core_note?: Text}],
  rows: [Row], add: [{id, kind?, label: Text, group?, applies_to?, available, why_not?: Text}],
  complete, needs: Text|null, open: {row, section}|null, version,
  # model card only:
  rigor, pending: [Row], solvers: [Solver], links: [Link], loops: [Loop], contract, run}
Row {id, kind, name: Text, line: Text|null, pills: [Pill], status: ok|needs|refused|blocked,
  refusal: Text|null, highlight: {parts: [..], face: {part, face}|null}, can_remove, form: Form|null,
  ...kind's own data (effect, goal, lead_inputs, lands, ...)}
Pill {id, text: Text, opens: <section>|null, tone: plain|chosen|warn|muted}
Form {sections: [{id, label: Text|null, fields: [Field], choices?, info?: [Text], curve?, totals?,
  faces?, levels?, families?}], focus}
Field {id, label: Text, kind, value, unit, units, default, required, assumed, from, hint: Text|null,
  help: Text|null, minimum, maximum, choices}
```

- **Text** is today's `{key, text, source, args?, from?}`. A closed line is one keyed app Text whose `args`
  carry every value (see "Numbers and words in args"), so the Turkish table fills its own template. A
  Turkish template never hangs a suffix on a `{name}` (the vowel harmony of a person's part name is unknown):
  `{part} (tamamı)`, `{part}, {face}`. Every key with its English and Turkish template is in
  `fixtures/thought_keys.json` (`count` says how many; generated from `service/mpservice/thought_texts.py`).
  No interface text uses an em dash.

#### Numbers and words in args

One rule for every line of every card (`service/mpservice/words.py`):
- **A number is sent raw**, a JSON number rounded to 12 significant figures (an integer where it is one),
  and **its unit id beside it in `<name>_unit`**: `{"x": 10, "x_unit": "cm"}`,
  `{"total": 60, "total_unit": "kJ"}`, `{"value": 250, "value_unit": "C"}`. A number with no unit has
  `<name>_unit: ""`. The template prints `{x} {x_unit}`; the app formats the number for its language
  (a decimal comma in Turkish) and prints the unit id its own way. Unit ids: `cm mm m cm2 m2 C K W kW J kJ MJ
  Gy Gy/s n/cm2 n/cm2/s A C kg kg/s Pa kPa MPa bar atm W/m2/K W/m/K J/kg/K g/cm3 m2K/W s min h day year`.
  `shown` holds the English text's own rendering of each number, as a fallback only.
- **A word the app can name in its own language** comes with `<name>_key` (a text key: translate it by key,
  with `<name>_args` when it has values) or `<name>_id` (a catalogue id: a material's name, a quantity, a
  study type, a criterion). Examples: `material` + `material_id`; `which` + `which_key`; `limit` +
  `limit_key` + `limit_args` (a keyed Text inside a line); `type` + `type_key` + `type_id`; `face` +
  `face_key`. The person's own words (part names) are plain strings; lists of them are JSON lists.
- `count` stays a raw integer and picks the `.one` / `.other` key as before.
- **Every number the service sends** in a thought reply or `thought.flow` (forms, curves, totals, sizes
  and lines alike) is rounded to 12 significant figures: `0.19999999999999996` is sent as `0.2`.
- **Field.kind**: number_unit, number, int, choice, checklist, text, parts, face, material, table, bool,
  size, position, turn, repeat, duration, quantity, limit, list. `assumed: true` means the value is a
  default the card says out loud as an assumption (`from`: catalogue, material, default); `hint` is the
  catalogue's own sentence (`source: core`), never an invented number.
  - `list` (the study's `vary` and `have` fields): `value` is the list of entries as `study.get` gives
    them; a vary field carries `targets: [{id, effect, target, words: Text, unit, available, why_not,
    internal?}]`, `kinds` (`catalog.vary_kinds`) and `suggested` (the kinds this study type suggests); a
    have field carries `kind_id`.
  - `quantity` (a goal's quantity): `search: "catalog.search"`, `search_kind: "quantity"`, `suggested: [quantity id]` (at most
    three, the effects' own quantities first). The sorting rule is not sent: it is not the person's
    business.
  - `limit` also carries `start: {value, unit}|null`: where the quantity starts on the goal's part (a
    temperature's start, the one the goal's parts share), the limit bar's left end; no other end is
    invented.
- **Row ids**: `part:<name>`, `contacts`, `effect:<eN>`, `sentence`, `goal:<gid>`, `add_goal`, `study`,
  `phenomenon:<capability>#<n>`, `unsolved:<parts>`, `question:<hole key>`. Stable while the study's shape
  holds; an edit may renumber `#<n>` (the reply carries the new card).

#### Refusals

An edit the service or the core refuses changes nothing (the session is restored from a copy taken
before the edit) and comes back in the reply, not as a JSON-RPC error, with the row still open when
`open` was asked: `refused: {row, code, text}`, the same Text set as the row's `refusal` (the core's sentence where the
core says it: `g4gen._validate`, `g4props`, `g4study.limit_problems`, `g4compile._applied_sources`,
`g4system.Param.coerce`, a resolver question). JSON-RPC `-32000` stays for addressing errors only
(`no_such_row`, `no_such_card`, `no_such_effect`, `read_only_row`). **No thought edit answers `-32603`:** an
unexpected failure inside an edit (or while its card is built) is logged with its traceback on the
service's stderr, the study is put back as it was, and the reply refuses on the row with `code: "internal"`
and `thought.edit.failed` ("This change could not be made; nothing was changed."), never the program's
message (`tests/test_thought_robust.py`). A row that is incomplete but not wrong
has `status: needs` and its `refusal` says what it waits for (fixture `thought_B_2_effects_open_face.json`:
a fluid cooling without a film coefficient). The model card's verdict is today's `can_run` / `blocked_here`
in the core's and the service's own sentences (`contract.can_run`).

### Card 1: `system` ("What is it made of?")

Rows: one `part:<name>` per part (a layered part is one row), then `contacts` when two or more parts
touch (no row at all when nothing touches). Closed part lines, each with a `.held` form for a part held at
a fixed temperature:

| shape | key | args |
|---|---|---|
| box | `part.line.box` | `x y z` (+ `_unit`), `material` + `material_id`, `temperature` + `temperature_unit` |
| cylinder (solid tube) | `part.line.tube` | `outer length` |
| hollow tube | `part.line.tube.hollow` | `outer inner length` |
| sphere | `part.line.sphere` | `outer` |
| hollow sphere | `part.line.sphere.hollow` | `outer inner` |
| layered sphere / tube | `part.line.layered.sphere` / `.tube` | `count`, `outer` (`length`), `temperature` |
| anything else (a file's mesh or CAD part) | `part.line.other` | `shape`, `material`, `temperature` |

Open part form (`form.sections`): `shape` (name, shape, size with unit, start temperature), `material`
(material search, "same material as", the material's real properties line `part.properties.line` with `k`
W/m/K, `cp` J/kg/K, `rho` g/cm3, "replace a property with your own measurement"; the material field's value
is `{id, label, named_material, source}`), `place` (centre, inside which part, turn, repeat, hollow), and
`form.remove`, the quiet "Remove this part" at the foot. A layered part's form has one section `layers`,
from the inside out, each layer `{part, name, line, fields: thickness (number_unit), material, temperature}`
(each layer is a part of its own, `<prefix>_L1`, `_L2`, ...: edit a layer through `part.edit` /
`part.material` on its own name; an `open` naming a layer opens the layered row). A layered part holds
with **one** layer (`<prefix>_L1`, solid inside: what `part.add {shape: "layered"}` writes by default;
`part.line.layered.<shape>.one`); a lone part named `..._L2` stays a part. The section's `add`
`{id: "layer", label: part.layer.add, method: "part.add_layer", params: {part}, default: {thickness}}` is the
"+ layer": `part.add_layer {part, thickness?, open?}` puts one more empty layer outside the last (same shape,
centre, length and mother; as thick as the last one unless `thickness` is given) and opens the layered row.

The contacts row's form: one field per contact (`contact:<a>|<b>`), `kind: number_unit`, unit `m2K/W`,
empty = perfect contact (`empty_means`), with `between`, `area` `{value, unit: "cm2"}`, and the sentences
that bind every resistance: `contact.resistance.one_per_part` (one value per part for all its contacts) and
`contact.resistance.profile_only` (a resistance solves every part through the thickness). While one cannot
be given, each field is `available: false` with the reason (`contact.resistance.no_axis`,
`effects.loss.not_on_profile`). Fixtures: `thought_A_1_system*.json`, `thought_B_1_system*.json`
(`..._open_contacts`, `..._remove_dry_run`), `thought_L_1_system_open_layered.json`.

| method | params | composes (today's code) |
|---|---|---|
| `part.add` | `shape` box/tube/sphere/layered, `name`? (the app sends it, in its language: "Kutu 1"; a name already taken becomes the first free one after it, "Kutu 2", and the reply's `notes` says so, `part.name.taken_other` {asked, took}; with no name, the shape's keyed default `part.default.<shape>` "Box 1", never "Body N"), `size`?, `unit`? (cm), `position`?, `pos_unit`?, `mother`?, `layers`? `{shape: sphere/tube, thicknesses: [..], length?, unit?}`, `material`? (a matter choice), `temperature`? `{value, unit}`, `open`? | `geometry.add_body` / `geometry.add_layered`, then `matter.set`, `region.set_temperature`. **Defaults when `size` is omitted** (A2's own, `card.add[].defaults`): box 10 × 10 × 10 cm; tube ⌀ 5 cm (solid) × 10 cm; sphere ⌀ 10 cm; layered: a sphere, one layer of 1 cm. The reply opens the new row |
| `part.edit` | `part`, `changes` `{name?, shape?, size?, unit?, position?, pos_unit?, mother?, inner?, thickness?, turn?: {axis: [x, y, z], angle}\|null, repeat?: rule\|null, temperature?: {value, unit}}`, `open`? | `geometry.edit_body`, `set_rotation`, `set_repeat`, `region.set_temperature`. `inner` (hollow) is `{value, unit}` (a bare number is in the part's own unit); 0 makes it solid. **`thickness`** is a layer's: `part` names the layer (`<prefix>_L2`), the value is `{value, unit}` or a bare number in the layer's unit; the layer keeps its inside and every layer outside it moves out (or in) by the change, so the layers still sit one on the next (`part.thickness.above_zero` for 0 or less; `part.thickness.not_a_layer` on a part that is not a layer; a layer's refusal is said on the layered row). A rename (`name`, edited in the open row's head) carries the part's effects, goals and contacts. A change the service does not read is refused by name (`part.edit.unknown`, `names`, `known`), never dropped; `tests/test_thought_edits.py` checks each documented change moves the part |
| `part.remove` | `part` (a layered part's prefix removes every layer), `all_instances`?, `dry_run`? | `geometry.remove_body`. The reply's `consequences: {head, items: [Text]}` says what else it changes, for the app to show before it confirms: an effect that goes or stays on the other parts (`part.remove.effect_goes` / `effect_narrows`), a goal that goes or keeps its other parts (`goal_goes` / `goal_narrows`), a contact that goes (`contact_goes`); `part.remove.nothing_else` when nothing does. With `dry_run: true` nothing is written |
| `part.material` | `parts` [..] (one or several: "same material as"), `choice`, `dry_run`? | `matter.set` per part; several parts given one library or custom choice share one named study material (`custom` with `name`), so a later property change reaches all of them |
| `part.property` | `part`, `name` (a g4props property), `value` (null takes it back) | `matter.state_property`. Per part where the part holds its own mixture; for a named study material it changes every part using it, and the reply's `notes` says which (`part.property.shared`) |
| `contact.set` | `between` [a, b], `resistance` `{value, unit: "m2K/W"}` or null | `gap_conductance` (W/m2/K = 1/R) on one side's own `heat.stack_1d` domain. A resistance needs the parts solved through the thickness, so it is refused while a part has no axis (`contact.resistance.no_axis`) or a heat loss is stated (`effects.loss.not_on_profile`) |

Reads kept as they are: `geometry.scene`, `geometry.contacts`, `catalog.materials`, `matter.preview`,
`matter.properties`, `matter.new_substance`. `catalog.materials` gives every entry its `id` (library, `mine` and the study's substances
alike): the name a `part.material` choice takes and the material field's `value.id`. The `contacts` row lists every found contact
(`contacts: [{id, between, area_m2, distance_m, resistance, line}]`, the line `contact.line.none` or
`contact.line.resistance` with `area` cm2 and `resistance` m2K/W), not a count. No file import (STEP)
in this step: the shape list has no "from a file" tile.

### Card 2: `effects` ("What happens to it?")

Rows: one `effect:<eN>` per effect, in the order made; above them the **assumption sentences** the service
computes from the effects and the parts (`assumptions[]`): at the first moment one combined sentence,
nothing at all (`effects.assume.nothing`: "Nothing acts on it: it is not heated, it is insulated from its
surroundings, and it stands in {pressure}."); once effects exist, "nothing heats A, B" is not said (it
states the obvious beside the rows), and what stays is parts insulated and parts that lose heat only into
their neighbours (`effects.assume.insulated_neighbours`). The assumed ambient pressure is said only in the
first-moment sentence; once an effect exists it is folded away (a pressure the person set is a row of its
own). `add[]` is the "+ effect" list, filtered to the parts it applies to (`applies_when` of the load or
capability); `group: other` entries sit under "Other effects". Several effects of one kind are allowed.

**Effect** `{id, kind, sub?, amounts: {id: {value, unit}|null}, where, time}`:

| kind | amounts (unit choices) | where | time shapes | hint shown (keyed) |
|---|---|---|---|---|
| heating | power (W, kW) | parts | yes | `effect.note.heat_load` + typical (100 W, 1 kW) |
| heat_loss | surroundings (C, K), h (W/m2/K, required, no default) | parts, or part+face | no | "A few tens for air, thousands for water, tens of thousands for boiling." |
| fluid_cooling | inlet (C, K), flow (kg/s, above 0), h (W/m2/K) or the channel's four, cp (assumed 4182 J/kg/K, the catalogue's default) | parts, or part+face | the flow only | h help of `convection.wall_film`; above_why of `mass_flow` |
| held | temperature (C, K) | parts, or part+face | no | - |
| mechanical | sub stress (Pa, MPa) / force (N) / strain_rate (1/s) | parts (solid) | no | `effect.note.applied_stress` / `.strain_rate`; stress typical |
| pressure | pressure (Pa, bar, atm) | every part | no | `effect.note.ambient_pressure` + typical (1 atm, vacuum, 155 bar, 70 bar, 200 bar) |
| dose | dose rate (Gy/s) | parts | yes | `effect.note.dose_rate` + typical |
| neutron_flux | flux (n/cm2/s) | parts | yes | typical |
| lattice_damage | rate (Gy/s) | parts (solid) | no | `effect.note.niel_rate` |
| current | current (A) | parts | yes | - |

The amount field's `hint` is the catalogue's note in the card's words (`effect.note.<load>`); a kind with
none keyed sends none. Its `typical: [{label, value, unit}]`: `label` keyed per value
(`effect.typical.<load>.<name>` with `value` + `value_unit`, "A small heater, 100 W"), `value` raw in the
amount's own unit.

- **where**: `{parts: [..]}` (default: the only part; with several parts every kind but heat loss and
  pressure starts `{choose: true}` and waits for a part, `status: needs`: heating, dose, flux, current,
  held, mechanical, lattice damage and **fluid cooling** too, since a channel runs along one part or one
  face and the service does not guess which; a heat loss takes every filled part; pressure every part) or
  `{part, face}`. Faces:
  box `x- x+ y- y+ z- z+` (labels left, right, front, back, bottom, top: the stage confirms the axes), tube
  `outer`, `inner` (hollow), `end-`, `end+`, sphere `outer`, `inner`. The open `where` section lists the
  faces of the one part named (also before a face is chosen) with `available` and `why_not` per face, and
  says in one sentence what the face requires (`effects.face.requires.profile`). A held
  or cooled face needs the part solved through the thickness, and lumped beside stack_1d is not
  established by the core's own studies, so a face condition puts **every** part through the thickness
  and is offered only when every filled part has an axis (a box whose contacts run along one line, a tube,
  a sphere): `effects.face.needs_mesh` for a part with none (it points at the 3-D level of the model card),
  `effects.face.others_no_axis`, `effects.face.not_on_axis`, `effects.face.touches`, and
  `effects.face.loss_not_on_profile` while a heat loss is stated (the loss carrier is not
  established on stack_1d). A heat loss on one face is by area on any free face (`effects.face.loss_by_area`). An amount goes into **each**
  part named (the core's rule), said as `effect.amount.per_part`.
- **time**: `{shape: constant}` |
  `{shape: pulse, start, lasts, outside}` | `{shape: ramp, start, lasts, outside}` (from `outside` to the
  amount over `lasts`) | `{shape: step, start, outside}` | `{shape: repeat, start, lasts, every, outside}` |
  `{shape: decay, start, tau}` | `{shape: table, points: [[t, v]..], time_unit, value_unit}` (pasted text
  accepted as `points_text`); each `{value, unit}`; optional `until`.
  **A shape with a number missing** (a pulse without `start` or `lasts`, a table with fewer than two rows)
  is `status: needs` with `effects.needs.time` (`shape` + `shape_key`, `missing` + `missing_id`, e.g.
  `start,lasts`; a table's rows are `points`, named by the table field's own words); its pill is the shape's
  name alone (`tone: warn`), and no curve, total or combined table
  is made from a number the person did not give. **Pasted table rows** (`points_text`): one row per line,
  a time and a value separated by a comma, a semicolon, a tab or spaces; a decimal comma is read where the
  separator is not a comma (`0; 1,5`); `#` starts a remark. A row that does not read is refused by its
  number and its own text (`time.table.row_unreadable` `row`, `text`), fewer than two rows by
  `time.table.too_few`; never a program's message. The table's form has a `time_unit` choice field (s, min,
  h, day; labels `time.unit.<id>`) beside `points`. The open time section's `info` holds only
  `effects.time.engine_misses` (`lasts`, `step` with units, `parts`), and only when the shape's shortest
  change (a pulse's width, the closest two table rows that differ) is shorter than the solver's step on a
  part solved on a 3-D mesh. A kind with no time shapes (heat loss, held, mechanical, pressure, lattice
  damage) has no time section; its amount section says so (`time.not_for_kind`, `kind` + `kind_key`). "Steps" in the design is `step` (one
  switch); a staircase of several levels is a table, and the service refuses a table row pair with the same
  time (the core interpolates between rows, `g4nuc.py` l.139-152) with `time.table.same_time`.
  One profile per part. Several sources of one kind on one part are combined by the service
  into one `table` (exact between edges for constant, pulse, step, ramp and table; a jump is drawn over
  1 µs, because the core sorts a table's rows by time and then value, `g4nuc.py` l.143, so two rows at one
  time would fall the wrong way); a repeating pulse or a decay beside another source on the same part is
  refused (`effects.refusal.not_combinable`). The rows stay as the person stated them.
- **Assumed pressure.** The catalogue's common `ambient_pressure` (101 325 Pa, every part) is written
  with the first effect as an effect marked `assumed: true`; it is said as an assumption, not shown as a
  row, until `effect.add {kind: "pressure"}` makes it one.
- **Curve and totals** (open time section): `curve {t_s, value, unit, duration_s, t_unit, edges_s}` is the
  core's own `ProfileSource.value` (`g4nuc.py` l.62-109) evaluated by the service at every edge and enough
  points between them (exact for every shape: they are piecewise linear or one exponential), over the
  study's duration. `totals {total, if_constant, line}`: the integral and "constant, it would be" for the
  amount's own integral unit (W -> J, Gy/s -> Gy, n/cm2/s -> n/cm2, A -> C, kg/s -> kg); key
  `effects.total.energy` "Total {total}. Constant, it would be {constant} in {duration}." No totals for a
  study without a clock (steady state).

| method | params | result |
|---|---|---|
| `effect.add` | `kind`, `sub`? (mechanical), `parts`?, `open`? | reply, the new row open on `amount` |
| `effect.set` | `effect`, `amounts`?, `where`?, `time`?, `dry_run`?, `open`? | reply; with `dry_run` nothing is written and the reply is what the card would be (the curve while typing) |
| `effect.remove` | `effect` | reply |

Refusals of an effect (all in the reply): `effects.refusal.one_per_part` (a second pressure, mechanical
load of one sort, lattice damage, heat loss, fluid cooling or held condition on one part: the core keeps
one), `effects.refusal.not_combinable`, `effects.loss.not_on_profile`, `time.not_for_kind` (a time shape on
a kind with no profile capability), the face refusals above, and the core's own `above_why` for a flow of
0 ("a stopped pump is not a coolant held at its inlet"). A fluid cooling waits (`status: needs`,
`effects.fluid.needs_h`) until it has a film coefficient or the channel: a run of `wall_film` with neither
stops with the core's `NeedsInput` "with no stated film coefficient this needs a hydraulic diameter and
the fluid's conductivity to work one out" (run, 1 Dec).

Fixtures: `thought_A_2_effects*.json` (one heating, constant, its totals), `thought_B_2_effects.json`,
`..._open_time.json` (500 W pulse 60-180 s: 60 kJ, constant 900 kJ in 30 minutes),
`..._open_face.json` (fluid cooling on Hücre C's right face).

### Card 3: `question` ("What do you want to find out?")

Rows: `sentence`, one `goal:<gid>` per goal, `add_goal`, `study`. **A proposed first goal:** when a new
study's Question card is first read or stood on (`thought.card` / `thought.stand` with `question`) and
it has no goal, the service proposes one from what is described: the first suggested
quantity (it follows the effects), on the first part with a material, no limit, the study kind's first
forms. Its row says `assumed: true` and `proposed: goal.proposed` ("Proposed from what you described:
change it or remove it."), until the person changes it (`goal.set`). Once only: a proposed goal that is
removed is not proposed again, nor after a `goal.add`; a study opened from a file is never given one;
with no part to put it on there is no goal and the `add_goal` line stays. **Forms follow the study kind:**
a new goal shows a number and its curve (`["number", "over_time"]`) when the study watches it over time
(`transient`), else a number; a goal still showing one kind's first forms takes the next kind's when the
kind changes; the forms are written to `outputs`, which the answer page reads. The sentence is the person's own text
(`source: study`), written to `goals[0].ask` and the title (first 60 characters), as A1 writes today; it is
not parsed. A title made from the sentence is cut at a word (see `thought.flow`). A goal's closed line:
`goal.line` "{quantity} in {where}, {which} · {limit}" (`goal.line.plain` without a which word, where the
part has one value); the limit is
optional and its empty state is said (`goal.limit.none` "No limit"). The study row's line is
"{type} · {duration}" with the seconds as a muted pill.

Goal form fields: `quantity` (suggestions follow the effects first: heating, cooling, held -> temperature;
mechanical -> stress_vm; dose -> dose; then `catalog.goal_quantities`' own rule), `where` (parts or
anywhere), `which` (the 9 `g4reduce` operators with the core's own words, offered or refused per quantity
as `catalog.reductions` says), `when` (`peak` or `end`: which number over time the answer leads with),
`limit` (`none` | `not_above` | `not_below` with a value and a unit | a catalogue criterion), `forms`
(number, over_time, through_part; "all data" is always kept, `goal.all_data`). A limit never changes the
calculation; its empty state is a real pill, `goal.limit.none` "No limit", and a goal row never `needs` a
limit unless the study type requires one (`event`, `lifetime`, `design_point`, `optimise`: there the
form says it is the target, `goal.limit.target`, and the row needs it, `goal.limit.target_needed`).
**Which value under one temperature per part:** where heat is lumped, a temperature is one number per
part, so `which` offers only `none` ("its value"); the others are `available: false` with
`goal.which.one_value`, a `goal.set {which}` other than none is refused the same way, and `goal.add`
leaves it at none (a reduction there would make the core ask a blocking field question, seen 1 Dec).

Study form: `kind` (the 15 types by family, each `plain` keyed words + `real` the kind's id
(`transient`, `steady_state`, ...: the parenthesis after the plain words) + `core: {label}` + `says`,
the keyed sentence `study.type.<id>.says`, the core's own `StudyType.says` only as a `source: core`
fallback for a type without one, + `needs`, `runs`), `duration`, and only when the chosen type needs it:
`vary` (targets in keyed words: an effect's amount `study.vary.effect.amount` / `.shaped` with `effect` + `effect_key`, its
`amount` and `part` as a list, "Heating 500 W, Pulse · Hücre B" (below); the duration `study.vary.duration`; a number you stated
`study.vary.stated` with `quantity` + `quantity_id` and `part`; a setting of the model
`study.vary.setting` with `setting` + `setting_id` (the capability or program) and `value` + `value_id`
(the setting's own name)), `tries` (types that read `samples`), `have` (calibrate: a measurement;
regression: a baseline). Rigor is not here: it moved to the model card.

| method | params | writes |
|---|---|---|
| `study.set_sentence` | `text` | `goals[0].ask` (or the pending ask), `title` |
| `goal.add` | `quantity`?, `open`? | a goal with defaults filled (quantity suggestion, the only part, `which` max where offered, no limit, the study kind's first forms) |
| `goal.set` | `goal`, `quantity`?, `where`?, `which`?, `when`?, `limit`?, `forms`?, `open`? | `goals[g]`, `outputs[{goal, show}]`, `when` in the interview state |
| `goal.drop` | `goal` | removes the goal (and its forms and `when`); a ThoughtReply. `goal.remove` stays as it is (`{removed, flow}`) until the old cards go |
| `study.set_kind` | `type`?, `duration`? `{value, unit}`, `vary`? [..], `tries`?, `have`? [..], `open`? | `study.type`, `schedule.t_end`, `vary[]`, `study.samples`, `have[]` |

Fixtures: `thought_A_3_question*.json` (the 15 types), `thought_B_3_question*.json` (two goals; the second
open; "scan a range" with what varies asked in place: heating power of Hücre B 200 to 800 W, 4 runs).

### Card 4: `model` ("This is how it will be computed")

Built from the resolver's model, the study's engine uses and the compiled plan (`service/mpservice/modelcard.py`). Reading the card works the model out when it is not yet resolved.
Every number in a line is raw with its unit and every word carries its key or id (above).

**Language.** Everything the card prints is a keyed app Text (English and Turkish), a program's proper name
(keyed too, `model.engine.<id>`: OpenMC, meshfem, CalculiX, OpenFOAM, Cantera, Geant4, CALPHAD) or an id.
The core's English prose comes only as a fallback, in a separate `core` field beside the keyed one (a row's
`core: {label, why, limits}`, a level's and a setting's `core: {label, help?}`, a verdict reason's `core`),
never as the line itself. The exceptions, said as such: a method outside the tables below keeps the
catalogue's `limits` and its settings outside the lead table the catalogue's label (`source: core`).

**Note** (`note`), by what is on the card: `model.note.one` ("One solver is at work. Run it as it is, or open
the row to change how it is solved."), `model.note.together` {count} (several, side by side or in a line),
`model.note.loop` {count} (solvers that feed each other: the loop's members). The generic
`thought.model.note` only while the model is not worked out.

**Rows.** `pending` first: the resolver's blocking questions (`question:<key>`, their form is today's C1
card). Then **one list of solver rows**, built-in phenomena and engine uses alike (`kind: "solver"`), then
the `links` row when solvers pass something between them.

```
solver row {id: "solver:<capability>#<domain index>" | "solver:<engine use id>", kind: "solver",
  name: Text (plain words: model.plain.<capability> / model.plain.engine.<engine>, else the catalogue's label),
  short: Text (the chain strip's name: model.short.<capability>[.<method>] "Heat", "Point kinetics",
    "Reaction"; for an engine use the program's proper name model.engine.<id>),
  real: string (a built-in's catalogue id "heat.lumped", "neutronics.point_kinetics"; an engine use's proper
    name "OpenMC"), core: {label, why, limits} (the core's own words, fallback only),
  limits: Text|null (what this level does not show: model.limits.heat.lumped | .stack_1d | .mesh | .fem,
    model.limits.neutronics.point_kinetics, model.limits.combustion.global_rate; another method's catalogue
    limits as fallback; it states the limit only, never a way out), points_to: level id|null (one solver
    only: the next level up that IS offered here) with points_to_text: Text|null (`model.points_to.mesh`
    "Solve it in three dimensions", `.stack` "Solve it through the thickness", `.other`); no level, no
    link, summary: Text|null (the long plain sentence, `model.summary.*`, for the help; `name` is two or
    three words: "Heat"),
  line: model.row.line {level, method} | model.row.engine {engine + engine_key + engine_id, usage + usage_key, parts},
  pills: [cost (model.cost, cost_key/cost_id), stand-in (solver.pill.table | .formula)],
  status: ok | blocked, refusal: why it does not run here,
  source: "domain" | "engine", parts,
  cadence: Text (model.cadence.substep for a built-in; model.usage.<usage> for an engine),
  capability, method, domain (index) | engine_use, engine, usage, adapter (native|table|formula|command),
  produces, config, stand_in: Text|null ("read from a stored table; the program is not started",
  "a formula in place of OpenMC: heat_source = ..."; `solver.stand_in.formula.yours` / `.table.yours` "Your
  own formula in place of ..." for one the person stated), runs_here: true|false, runs_here_why: Text|null,
  switch: {method: "service.set_settings", params: {fence: "native"}, label, says}|null,
  program_written, lead_inputs: [...], other_settings: Text (counted), tier, cost_id, can_remove}
```

Not rows: an effect's own carrier (heat_load profiles, the heat-loss and cooling carriers: they are the
Effects card's, and the contract's `rests_on` says them) and the resolver's plumbing under them.

**Runs here.** Built-in rows run. A table or formula stand-in runs (it starts nothing: bug B1 fixed, the
adapter is read from the use's own settings, `g4engine.adapter_class` l.1738-1761). OpenMC and OpenFOAM run
in WSL, which this app never starts (`model.verdict.wsl` {solver + solver_key + solver_id}: "OpenMC runs
inside Linux on Windows (WSL), which this app never starts.", no switch). Any other engine blocked by the
app's safety setting says `model.verdict.fenced` {solver} ("meshfem would have to be started as a program of
its own; the app's safety setting does not allow that.", the contract's own sentence under `core`) and,
under fence `all`, the `switch` (allow programs of this machine; whether the program is there is found out
when it starts: nothing is started to check).

**Chain** (two or more solver rows with links): `chain: {nodes: [row ids], edges: [link ids]}`, nodes in
the order what passes runs (producers before consumers, a loop's members adjacent), rows with no link at
the end. One solver: `chain: null`, `one_solver: true`.

**Links** (`links: [...]`): `{id, quantity, where, from, to, cadence (substep|macro|constant), within_model,
proven: {by} | null, line: model.link.line {quantity + quantity_id, from, to, where, cadence + cadence_key},
proof: Text}`. From the study's derived couplings (on a copy where a file states none) and from the
compiled plan's own wires between engines and the model (bug B2: the resolver records no coupling between
two engines); a coupling's provider is matched to its row by capability and body (bug B3). `proven` comes
from the table (28_coupled_pin, krusty_free_run, check_openmc_live_cut_fuel, check_openmc_fields,
check_coupled_openfoam, coupled_study for formula stand-ins, slab_too_hot for a heat profile into meshfem):
`model.link.proven` "Exercised by ...". Built-in to built-in is `within_model` ("Solved together in one
model"). Anything else is `model.link.not_proven` "Resolves, but not proven by the physics program's own
studies", shown as the file states it and never suggested. Fields wires (`.profile`, `.mesh`) are left out.

**Loops** (`loops: [...]`): solvers that feed each other and are not all in one model:
`{id, members, settings: {coupling, coupling_iters, coupling_tol, coupling_relax}, line: model.loop.picard
{iters} | model.loop.explicit, mc_noise: Text|null}` (the defaults are the core's: explicit, 1e-4, 20, 1.0,
`g4system.py` l.2065-2068). `mc_noise` is said when a live OpenMC is a member ("cannot agree below its
noise").

**The `links` row** (`links`): closed `model.links.line` {count, loop}; open: section `links` (the list
above) and, with a loop, section `loop`: `coupling` (explicit "in turn, once" | picard "repeat until they
agree"), `coupling_iters`, `coupling_tol`, `coupling_relax`, each with the core's default, and
`model.loop.help` (+ `mc_noise`). Written by `link.set`.

**Levels** (a solver row's open form, section `level`): one list of built-in methods and engine levels,
each `{id, plain, help, real (the catalogue id: heat.lumped, heat.stack_1d, heat.fem, or meshfem), core:
{label}, limits: Text (as the row's), kind, tier, cost {text, key, id}, chosen, available, why_not,
runs_here, runs_here_why, switch, program_writable?, exercised_by?, needs?: [Text]
(model.level.mesh.needs.*)}`. For heat:
- `heat/lumped` one temperature per part (refused while a face condition or a contact resistance needs the
  thickness);
- `heat/stack_1d` in one direction, through the thickness, for every part at once: not offered while a part
  has no axis (`model.level.stack.no_axis`, Story A's lone cube), where the core does not offer it for a part
  (the method's `applies_when` asked through the session's view: a tube met across its end,
  `model.level.stack.end_met` {tube, other, where} with the core's `where` under `core`, from
  `g4regions.how_met`; any other refusal `model.level.stack.not_offered` {parts}),
  or a heat loss is stated. A face held or cooled, or a contact resistance, that would put a tube met across
  its end through the thickness is refused when it is set, and a part placed against such a tube's end is
  refused at the placing (or, with no material, when it gets one): `effects.profile.tube_end` {tube, other,
  where}. A contact resistance between parts with no material is refused by name,
  `contact.resistance.needs_material` {parts};
- `engine/meshfem` on a 3-D mesh: a part at a time, transient, as `krusty_free_run_study` exercises it; not
  offered for several parts at once, for a part that touches another part with a temperature (its contact
  faces would be insulated: not proven), or for a part with a heat loss, a fluid cooling or a held face
  (not carried yet); `runs_here: false` under the fence with the switch;
- `heat/fem` CalculiX: needs a hand-made set-up file (`program_writable: false`); a program of its own,
  so no tier and no cost: `side: model.level.outside_program` "outside program".
A level not started under the safety setting says it short: `model.runs_here.fenced` "On this machine: not
started, the safety setting is off.", with the switch labelled `model.switch.native` "Turn on".
Other phenomena list their capability's methods: built ones offered, unbuilt ones `model.not_built`, an
engine-backed one with what it needs (`model.level.engine.needs`: a case, a database, a mechanism file).
Section `parts` (heat: every part, not editable) and section `lead`: the lead inputs, each `{name, label,
value, unit, kind, default, assumed, from (catalogue|stated|material), per_part (material properties: each
part's own value and unit), core: {label, help}, line}` (`model.lead.assumed` "... assumed (the catalogue's
default)"). Every lead input's `label` is keyed: `model.lead.<capability>.<method>.<name>` (e.g.
`model.lead.neutronics.point_kinetics.generation_time` "Neutron generation time",
`model.lead.combustion.global_rate.A` "Pre-exponential factor") and `model.lead.material.<property>`
(specific heat, density, conductivity, expansion, Young's modulus). A material property is changed on the
System card. **Other settings**: the closed count `other_settings` ("{count} other settings") opens as its
own section when asked for, `open: {row, section: "other"}`: section `other` with `settings: [...]` (the
same shape as a lead input) and one field per setting (label keyed where the lead table has it, else the
catalogue's label as fallback), written by `phenomenon.set {row, params}`.

**Writing a 3-D mesh level** (`phenomenon.set {row, level: "engine/meshfem"}`): a pinned EngineUse
`{engine: meshfem, usage: per_step, produces: [temperature, energy_stored, energy_lost], params: {backend:
g4fem, transient: true, carry_state: true, mesh_size: a tenth of the part's smallest dimension, conductivity
and specific_heat copied from the part's material, where: [part]}}`, inline (no connection file: see the
notes); the part leaves the heat domain; a goal on the part with no "which value" takes "highest" (a mesh
answer needs one; said in `notes`). The keys `path`, `command`, `formulas`, `shapes` are never written by
it. `phenomenon.set {row: <the meshfem row>, level: "heat/lumped"}` takes it back.

**Verdict** (`verdict`): `{can_run, state, text (model.verdict.ready | model.verdict.model when the reason
is the model's, state not_yet: the core refuses it or a goal nothing computes | model.verdict.not_here for the
machine's reasons), reasons:
[{solver: row id | null, text}], switch: {...} | null, problems, unavailable}`: a question the model leaves
open first (`model.needs.question`), then one reason per solver that does not run here, in its row's words
(`model.verdict.fenced`, `model.verdict.wsl`), then the contract's other reasons, keyed:
`model.verdict.goal_zero` {quantity + quantity_id, part} "Nothing in the model works out temperature in
Fuel, so the goal would read zero." (the contract's own Text under `core`); `switch` only when every blocked
solver has one. `run: {can_run, state, folder: Text, disk: {free_bytes, total_bytes, drive}|null, free:
Text|null}`: the folder chip, with the free space where runs are written (`runs.free_disk`, the launch
card's own source; `run.folder.free` "{free} {free_unit} free of {total} {total_unit} on {drive}", in GB). It measures the
service's own `runs_root` setting (`service.settings`, the folder the launch card lists with `run.list`)
on its drive, with `shutil.disk_usage`, when the card is built: nothing is cached, so two screens read at
different moments differ by what was written between them. A fixture holds a fixed free space.

**Add.** `add[0]` "Something else also happens" (`phenomenon.add`): `offered: [{id, label, plain, field,
applies_to, available, why_not, note, in_study, sets_flags}]`, built methods only (`Method.ready()`); the
effects' own capabilities are not here. A reaction (`combustion`) is offered on parts that hold species,
with `model.add.combustion.note`, and `phenomenon.add` refuses a fuel that is not a species of each part
(`model.add.fuel`: its rate would be silently zero). A damage phenomenon sets the parts' `damage`
(and `defect_kinetics`) flags. `add[1]` "Connect a solver" (`solver.add`): your own formula, or a stored
table, in place of a solver (said as your statement on every page); the engines are listed with why not
(meshfem: "a level of the heat row"; OpenMC, OpenFOAM: WSL; CalculiX, OpenFOAM, CALPHAD, Cantera: a
hand-made case, database or mechanism; Geant4: not exercised this way), each `label` the proper name. Usage
is only a mode the catalogue lists for that engine, never `on_trigger`.
The two that can be connected, `formula` and `table`, each carry `method: "solver.add"` and a `form`:
`{kind, engines: [{id, label, modes: [{id, label (model.usage.<mode>), produces: [quantity Text with
id]}]}], sections: [{id: "connect", fields, info: [model.connect.yours]}], focus}`. Fields, in order:
`engine` (choice: which program it stands for; Geant4 is not offered, it always runs as itself), `usage`
(choice, `choices_from: "engine.modes"`), `produces` (checklist, `choices_from:
"engine.modes.produces"`), for a formula `needs` (checklist of what the model computes) and `formulas` (kind
`formulas`, one text per produced quantity, `one_per: "produces"`; help `model.connect.formulas.help`: t,
what it reads, a part's mass_kg, volume_m3, density, temperature), for a table `path` (kind `file`,
`file_types: ["json"]`, help `model.connect.path.help`: the JSON shape the program itself gives back), then
`parts`. A quantity in the form is `{id, quantity_id, label}` (the label the core's name; the app prints
its own name by `quantity_id`). The app sends `solver.add {kind, engine, usage, produces, needs?, formulas? |
path?, parts}`; the row that comes back says it is the person's own statement
(`solver.stand_in.formula.yours` / `.table.yours`, `why`: "you stated it in place of a solver"). Its open
form's `solver` section holds the same fields, keyed and of the same kinds: `formulas` (kind `formulas`, its
`quantities` with `quantity_id`), `needs` (checklist), `path` (file) for a table, `where` (parts), editable
only for a stand-in the person stated (`solver.set {row, params}`), and `model.connect.yours`; any other
setting a file holds is shown by its id, read only. A program named inside a sentence
(`model.level.engine.needs`, `model.verdict.*`) carries its proper name's key (`engine_key` / `solver_key`,
`model.engine.<id>`) and its id.

**Contract** (`contract`): `answers` (one per goal: `model.contract.answer` {quantity + quantity_id, where
(parts, or `model.contract.where.every`), how, forms + forms_id + forms_keys} "temperature in Fuel: the
largest value, one number", `.plain` without a reduction; `how` is keyed `model.reduce.<operator>` "the
largest value", "the mean by volume", `.face` {face}, `model.reduce.probe` {x, y, z with unit} "the value at
(0, 0, 0) m" (the interpolation as `method_id`), `fraction_above` / `volume_above` {limit} or `.criterion`;
forms `model.contract.form.<form>` "one number", "over time", "through the part"), `rests_on`
(the ambient pressure `effects.assume.pressure`; then every effect the cards hold, in the Effects card's
own words, `model.rests.effect` {effect + effect_key, what (the row's line, a Text with its own key and raw args), when (the time pill), where (the
where pill)} "Heating: 500 W, Pulse, 60 to 180 s · The whole of Hücre B", `model.rests.effect.no_time` for a
kind with no time shape, args `effect_id` and `effect_kind`; a solver's heat `effects.heated_by_solver`;
a file's read-only held part its own sentence; then the assumptions), `will_not_say` (each solver's `limits`, keyed as
above, then any catalogue limit or study type note no row says; with one solver its own limit is said on
its row and not again here), `missing`, `cost` (`C4.runs`, or `C4.runs.instant` "One run; it finishes at
once." when the slowest piece is instant), `labels`. `rests_on` says an absence only where it bears on what
is asked: a "nothing does X" line about a radiation quantity (dose rate, neutron flux, ...) only with a
radiation effect, goal or phenomenon, the same for an electric one (`model.assume.zero.dose_rate` "Kutu 1
gets no radiation dose: none was stated." when it does); the ambient pressure is said as the Effects card
says it (`effects.assume.pressure` "It stands in 1 atm."), never as a pressure inside a part.
`rigor`: the "how careful" pill, written by `model.rigor`.

| method | params | writes |
|---|---|---|
| `question.answer` | `row` (`question:<key>`), `value` | today's C1 answer, then the resolver |
| `model.rigor` | `rigor` | `study.rigor`, then the resolver |
| `phenomenon.add` | `capability`, `parts`, `method`?, `params`? | a pinned domain on those parts only, "you asked for it"; flags; then the resolver |
| `phenomenon.set` | `row`, `level`?, `params`? | heat: `heat_level` (stack_1d for every part) or a part's 3-D mesh, kept in the interview state; another phenomenon: its method; params: coerced by the method's own Param |
| `phenomenon.remove` | `row` | only what a person added; a resolver-made row says it would come back |
| `solver.add` | `kind` formula/table, `engine`, `usage`?, `produces`, `needs`?, `formulas`?, `path`?, `parts`? | a pinned EngineUse stand-in |
| `solver.set` | `row`, `params` (`formulas`, `needs`, `path`, `where`) | a stand-in the person stated |
| `solver.remove` | `row` | a stand-in, or a part's 3-D mesh level |
| `link.set` | `coupling`?, `iters`?, `tol`?, `relax`? | `schedule.coupling*`, checked by `g4system.System._validate_solver` |

Fixtures (from the service, pinned): `thought_A_4_model*.json` (one solver, the levels),
`thought_B_4_model*.json` (heat on every part and the reaction in the cells, the chain, the reaction open
with its parts and lead inputs), `thought_K_4_model_krusty.json` (shipped krusty_free_run: point kinetics,
OpenMC from a stored table, meshfem; the chain; not run here, the switch),
`thought_C_4_model_coupled*.json` (shipped coupled_study: two formula stand-ins in a Picard loop, the links
row open), `thought_P_4_model_pin.json` (shipped 28_coupled_pin: the proven OpenMC-meshfem loop, OpenMC in
WSL, the Monte Carlo noise sentence), `thought_Q_4_model_question.json` (a question the model leaves open:
the largest stress in a heated box, which nothing works out; the resolver's blocking question open, the
verdict saying it first).

### Lands in the core (the service's lowering)

The effects, the per-part settings and the contacts are the person's statement; the core fields are
written from them on every edit (one deterministic lowering), and read back from them on open (raising).

| card statement | core field | core reference |
|---|---|---|
| part, size, place, turn, repeat, hollow, layers | `model.geometry.volumes` | as `geometry.*` today (`g4gen`, `g4placement.py` l.452) |
| material, own property | `model.regions[b].mixture` / named material; `Mixture.state` | as `matter.*` today |
| start temperature | `regions[b].temperature` | `g4regions.py` l.548-552 |
| heating, every heater on the part constant | one `Applied(heat_load, [parts], sum)` (parts with equal sums share one) | each body in `where` gets the whole value: `g4compile._applied_sources` l.944-1004; a second Applied of one load on one part is skipped silently (`_connect_constant` l.904-905), so the service sums |
| heating, a time-shaped heater on the part (or a varied one) | one pinned `heat_load/profile` domain per part: the effect's own settings when it is the only source there, else every source on the part combined into one `table` | One profile per body (two publish over each other, `g4nuc.py` l.164-167); a constant load beside a profile on one body is not read at all ("nothing in this model reads heat_source", run 1 Dec) |
| dose, neutron flux, current, flow rate: constant / shaped | `Applied(dose_rate / neutron_flux / current / mass_flow)` / `dose_schedule`, `flux_schedule`, `electrical_load`, `flow_schedule` `profile` domains | `g4catalog.py` l.3090-3133, 1529-1582, 2645-2657 |
| mechanical, pressure, lattice damage | `Applied(applied_stress / applied_force / strain_rate / ambient_pressure / niel_rate)`, constant only | `g4catalog.py` l.3072-3121 |
| heat loss, whole part | per part `radiative_exchange/gray_ambient {mode: convection, ambient_temperature, h, area}` with `area` = the outer area less the faces touching another part (`effects.loss_carrier`, the one place to change the carrier); today's `convection/correlation` loss is still read back | Shipped on lumped bodies (06, 20), `area` a stated number; `g4domain.py` l.3158-3163 |
| heat loss, one face | the same with `area` = that face's area | face areas from the volume's params |
| fluid cooling, whole part | `convection/correlation {T_in, h, area: outer area, cp}` + `Applied(mass_flow, [part])` | `g4domain.py` l.3165-3169; `g4catalog.py` l.2700-2709, 3128-3133 |
| fluid cooling, one face | the part's own `heat/stack_1d` domain with `cooled_face` front/back + `convection/wall_film {T_in, h or channel, cp}` + `Applied(mass_flow, [part])` | `g4domain.py` l.3382-3399 (front = the axis' minus face), l.4303-4329 (wall_film checks the face); compiled ready in the probe |
| held, whole part | `regions[b].fixed_temperature = true` and `regions[b].temperature` = the held value | held at its start temperature: `g4regions.py` l.539-541 |
| held, one face | the part's own `heat/stack_1d` with `left_temperature` / `right_temperature` (K) | `g4catalog.py` l.2414-2418; a face both held and cooled is refused, `g4domain.py` l.3315-3322 |
| contact resistance | `gap_conductance` on one side's own `heat/stack_1d` (one value per part for all its contacts) | `g4domain.py` l.3699-3736; lumped conduction has no gap term, `g4regions.py` l.953-963 |
| goal quantity, where, which, limit | `goals[g].quantity, where, reduce, limit / against` | as B2/B3 today |
| goal forms | `outputs[{goal, show}]` | `forms.py` (the core reads nothing of it) |
| goal `when` | interview state `goal_time` | read by `result.open` (`goal_value(how=final/max)`, `g4studytypes.py` l.600-609) |
| study type, duration, vary, tries, have | `study.type`, `schedule.t_end`, `vary[]`, `study.samples`, `have[]` | `g4studytypes.apply_assignment` l.178-240 |
| phenomenon on parts, level, settings | `domains[]`, partitioned: for each capability, parts with equal (method, settings) share one domain | several domains of one capability are legal (3 shipped files) |
| engine level, solver settings | `engines[]` (EngineUse: engine, usage, produces, params, why, pinned) | `g4study.py` l.699-853 |
| loop settings | `schedule.coupling, coupling_iters, coupling_tol, coupling_relax` | `g4system.py` l.2065-2068, 3983-3990; `g4compile.py` l.1050 |
| rigor | `study.rigor` | `g4catalog.py` l.491-503 |

A varied value reaches only the **first** domain of a capability and the first load of an id
(`apply_assignment` l.209-220). The lowering therefore writes a varied effect's entry first; a vary on an
effect written as several entries (a heat loss on three parts) is offered with `available: false`
(`study.vary.not_one_entry`).

### Files: what is kept, and old files

The interview state (`multiphysics_desktop`) gains `version: 2`, `effects: [Effect]` (the person's
statement, so three heaters stay three rows), `goal_time: {gid: peak|end}`, and `reached` holds a card id.
On open: when `effects` is there and lowering it gives the file's core fields, the rows are the saved
effects; otherwise (a file from elsewhere, an old draft, a file edited outside) the effects are raised from
the core fields, one row per entry (a `convection/correlation` with today's `why` raises as a heat loss).
An old draft's `reached.card` and `confirmed` ids map A1 and B1-B4/B6 -> question, A2-A3 -> system,
A4.fixed and B5.* -> effects, B7 and C* -> model, and those cards are reached. Raised effects are kept in the
file only once an edit wrote them (`effects_stated`): opening and reading never adds the interview key to
a file. Something with no effect kind (a load of an id the catalogue does not hold) is kept as it stands
(`kind: "as_stated"`) and the flow's `said_on_load` says so (`thought.said.as_stated`). The 55 shipped files and every saved study keep opening: no
core field changes meaning.

**Opening and looking writes nothing but where the person stood.** For a study opened from a file or a
reopened draft, reading the four cards and standing on each changes, on save, only
`multiphysics_desktop.reached` and `thought_reached`: the model card works an unresolved model out on the
side and puts the study back (an edit on the model card works it out for real), and no goal is proposed
into it (`tests/test_old_drafts.py`, on a synthetic old-flow draft; the owner's two drafts were checked
the same way on copies).

Smaller words: an effect's own carrier that the resolver adopted (a heating of zero on a part nothing
heats) is a solver row named by the effect kind (`effect.kind.heating`, level `model.level.carrier.profile`
or `.stated`), the core's label under `core`. A measurement file the core cannot read is refused in
words, `have.measurement_unreadable` {file} (`have.preview`'s refusal and the verdict's `problems`), the
core's sentence under `core`. Every substance carries its `id`: `catalog.materials` `substances_library[].id`
and `library[].component_ids`, a part's `matter.component_ids` and `matter.composition[].id`.

### Today's methods: stay, change, go

| today | in thought cards |
|---|---|
| `study.new/open/open_copy/save/get/peek`, `text.table`, `service.*`, `run.*`, `result.*`, `machine.*`, `catalog.*`, `have.preview` | stay; `study.peek` reports `card` (a thought card id) |
| `geometry.*`, `matter.*`, `region.*` | stay as reads (`scene`, `contacts`, `preview`, `properties`, `new_substance`); their edits move under `part.*` (same code) and go when the app has moved |
| `model.resolve/compile/contract/summary/constants/methods/executor_runs` | stay (the model card is built from them) |
| `model.set_method`, `model.set_params`, `model.add_phenomenon` | change into `phenomenon.set` / `phenomenon.add` (per part); go with the old screens |
| `schedule.set` | stays for dt, integrator, rtol, atol (the model card's Detail); `output_every` is no longer offered (read by nothing) |
| `study.set_title`, `study.sentence`, `goal.remove` | stay unchanged until the old cards go; `goal.drop` is the thought cards' removal |
| `flow.get`, `flow.answer`, `flow.stand` and the A1-C4 cards | go once the app reads `thought.*`; until then both are served from the same study |
| B2.at, B6's three kinds nothing reads, A1's unread sentence card, `outputs: everything` | go (B2.at becomes `when`: peak or end, which the answer reads) |

### What the cards say is what is applied

A second walk through the cards found the service saying and
applying wrong physics in places. What changed in the contract:

- **Rests on** (B1): built from the effects (see the contract above). An absence ("Nothing heats X") is said
  only where nothing in the study feeds it: no load of that quantity on the part, no domain acting there that
  provides it (a profile source counts unless it gives exactly zero at every time; a summed table by its
  rows), no engine use producing it there (`model.fed`, `model.zero_lines`). The answer's assumption lines
  (`assumptions.json`, written by the worker) come from the same `model.zero_lines`. A part held at a
  temperature as a whole is not said insulated.
- **What varies** (B2): an effect's entry is named `study.vary.effect.amount` {effect, amount + unit, part}
  "Heating 50 W · Hücre B" or `study.vary.effect.shaped` {..., shape + shape_key} "Heating 500 W, Pulse ·
  Hücre B" (`study.vary.effect` is no longer sent). A source on a part that holds another source of its kind
  is `available: false`, `why_not` `study.vary.shared` {effect, parts}: the part receives one summed table,
  which does not read `value`. A scan whose runs would all carry the same inputs (each entry applied at the
  values it visits to a copy of the study, profile sources compared by their curves) is refused:
  `study.set_kind` answers on the `study` row, `run.start` with error data `{code: "identical_runs", text:
  study.vary.identical {what} | study.vary.identical.values}`; no folder is made. In a many-run answer an
  effect's varied amount is `target_info.label` = the same words (from the run's own study file), else
  `effect.kind.<kind>` with `effect_kind`; never the catalogue's "Amplitude".
- **Held face** (B3): holding one face never touches the part's start temperature; holding the whole part
  writes the held value into it and the System row says `part.line.<shape>.held` "held at ..."; the start is
  kept aside (interview `start_temperatures` {part: K}) and given back when the part is no longer held whole.
- **A proposal is saved** (B6): `thought.stand {card: "model"}` and `run.start`, while a proposed goal stands
  and the study is a draft with a file (not opened from a file, not a copy), save the draft to its file:
  `thought.stand` answers `saved: <path>`, `run.start` answers `draft_saved: <path>`. The goal stays marked
  proposed (`goals_assumed`).
- **A reaction asks for its fuel** (B7): the `combustion` offer carries `form` {sections: [{id: "add",
  fields: parts, fuel (choice, required; each choice `{id, label, parts}`: the parts that hold that species),
  Ea, heat_of_reaction, A (the catalogue's values)}], method: "phenomenon.add", params: {capability}}. No
  part with species: `available: false`, `model.add.combustion.no_species`. `phenomenon.add` without a fuel:
  `model.add.fuel.missing` {species}.
- **Contacts** (B8): a part's `gap_conductance` acts on every contact it has; one interface takes its
  conductance from whichever side states one; two sides stating different values are refused by the
  computation (g4domain l.3699-3736). Each contact entry carries the resistance that ACTS on it
  (`resistance`), what was stated on it (`stated`) and `carried_by` (the part); lines `contact.line.carried`
  {a, b, area, resistance, by}, `contact.line.follows` (a contact that takes its neighbour's value),
  `contact.line.none`. Which side carries a stated value does not depend on the order of edits (the side
  already carrying it, else the side with fewer contacts, else the first by name). An edit's notes name each
  other contact whose resistance changed (`contact.resistance.also` {a, b, resistance, by},
  `contact.resistance.also_none`). Two values a part cannot both take: refused
  `contact.resistance.cannot_differ` {a, b}. The open row has a `per_part` section (one field `part:<name>`
  per part with two or more contacts, with `part` and `contacts`), sent as `contact.set {part, resistance}`.
- **Add offers** (S1): every `add[]` entry of the Effects card is what `effect.add` would do now: refused
  there, `available: false` with that refusal as `why_not` (a heat loss while parts are solved through the
  thickness: `effects.loss.not_on_profile.offer`, which names the fluid cooling on a face as the way that is
  computed; a second held temperature on a part; a fluid beside a whole-part heat loss; ...); `applies_to`
  lists only the parts it may be added on.
- **The proposed goal** (S3) is put on the parts the effects act on (a source's parts first, else any
  effect's), one goal per part, up to three, each marked proposed.
- **New parts** (S5): a part added with no `position` leans on the previous part's +x face (through
  `place`; the relation is kept), note `part.place.default`. The System card carries `findings: [{id:
  "overlap:<a>|<b>", severity, row, text}]` and each part row it touches `overlaps: [names]`;
  `study.checkup` lists the same.
- **Model card** (S7, S8, S10): the 3-D level over several parts says `model.level.mesh.one_part` (new
  words); a resolver's profile source that gives nothing is plumbing (no row, no chain, no limit); a goal a
  blocked solver would compute is not said "nothing works it out" (nor `C4.blocked.goal_zero` in the
  contract: that zero is fed); the note counts what is true: `model.note.loop.of` {count, loop} when the
  card holds more rows than the loop; the point kinetics row beside a stored OpenMC table carries `note`
  `model.row.note.kinetics_table` (no link is drawn for it).
- **Shipped studies** (S11, S12): parts heated by a solver of the model are Effects rows `kind:
  "from_model"` (`from_model:<solver>`, `effects.heated_by_solver` {solver, parts}, `can_remove: false`,
  `editable: false`, `edit_at: "model"`), and the "Nothing acts on it" sentence is not said; a part a
  connected program solves that the file holds at a temperature is an effect with `read_only` (its line
  `effects.held.for_solver`, `can_remove: false`, `editable: false`; `effect.set` and `effect.remove` refused
  `effects.read_only`) and its System line is not "held". The contract's cost counts a formula or table
  stand-in as instant; a flat answer of a value the solvers found together is `result.flat.settled`.
- **Goals** (S13, S14): a goal over several parts that each hold one value (one temperature per part, no
  reduction) is split on write into one goal per part with the same quantity, limit, time and forms; the
  reply's notes and each row's `said` carry `goal.split` {n, parts}. The closed line's limit says its sense:
  `goal.limit.not_above` "at most 150 °C", `goal.limit.not_below` "at least ...".
- **Will not say** (S15): only the limits of what is used, in the mode used: a heat loss in convection mode
  `model.limits.heat_loss.convection`; a film coefficient you gave `model.limits.convection.h_stated`
  (correlation) or `model.limits.convection.wall_film.h_stated`; never the resolver's plumbing.
- **Loss and fluid** (S16): a heat loss and a fluid cooling over the whole of one part are refused
  (`effects.refusal.loss_and_fluid` {parts, area}); with the loss on chosen faces, the fluid takes the free
  area less those faces.
- **Two sources on a part** (S17): the Effects card carries `combined: [{part, kind, effects, total {value,
  unit}, peak {value, unit}, line}]` (`effects.combined.line`, `.no_clock`), and the open row's `time`
  section `combined` with the summed `curve` too.
- **Materials** (S18): a recipe's substance is read by its library id whatever its case ("graphite" is
  Graphite), else as a formula; neither: `matter.mix.unknown_substance` {name}, the formula reader's sentence
  under `core`. A mixed property is `estimate: true` with `shown` (three significant figures) and `rule`
  (keyed `part.mix.rule.<geometric|mass|volume|mole>`); `back_to_catalogue` is false for it and for any
  property of a mix the person described; the info line is `part.properties.line.estimate`.
- **How heat passes** (S19): the one-temperature heat row's lead inputs end with `contact_conductance`
  (`from: "computed"`, `editable: false`, field kind `per_contact`): per contact `{between, value (W/K),
  unit, area_m2, distance_m, line: model.lead.contact.line}`, G = A / (d/2/k_a + d/2/k_b) (g4domain
  HeatLumped l.1028-1041), `line` `model.lead.contacts.from`.

### The cards, as the live service gives them

- **Placement** (panel 2): a part that leans on a face carries `place` {against, face, gap?} and `place_line`
  (`part.place.leans` {against, face + face_key, face_id}) on its closed row, and its open `place` section
  starts with a `place` field (kind `place`, value the relation or null, `display` the same line, `choices`
  the other parts; written by `part.edit {place}`).
- **Searching fields** say `search: "catalog.search"` with `search_kind` (`material`, `quantity`), never
  `catalog.materials` / `catalog.goal_quantities` (those methods stay).
- **Assumptions** (8): `effects.assume.insulated` and `.insulated_neighbours` are counted sentences
  (`.one` / `.other`, `count` = the number of parts), in EN and TR.
- **Goal forms** (9): the goal row's form pill shows the chosen forms the study kind gives; the open form's
  `forms` choices carry `available` / `why_not` (`goal.form.no_clock`: no curve without a clock) and, in a
  many-run kind, `per_run: true` with `note` `goal.form.per_run`.
- **Answer strip** (10): every `trust.items[]` has `shown`; `coupling` is shown only where solvers handed each
  other values (`words` `trust.coupling.line` {count, sweeps}), `noise` only where an answer carries Monte
  Carlo noise (`trust.noise.line` {count}).
- **Engine settings** (11): the settings of the shipped engine uses are named `model.engine.setting.<id>`
  (config, workdir, map, mesh_size with unit `m`, cells, boundary, shapes, volume_tolerance, backend,
  transient, carry_state, conductivity, specific_heat; `.help` for config); any other is its id with
  `raw_id: true` (field and label).
- **Words, not ids** (12): a vary target's setting is `model.plain.<capability>` and its value
  `model.lead.<method>.<name>` where the card has them (else the catalogue's English with `source: core` in
  its args); a through-the-thickness node signal (`Tube:T1`) is a temperature in K with `node`; each goal
  answer carries `line` `result.goal.line` {value + value_unit (a temperature in °C), quantity, where} beside
  the core's `describe`; an axis is `axis.<x|y|z|radius>`; a capability's `applies_when` is
  `applies.<id>` in `model.add.nowhere` (`raw: true` for an id with no words); the formula reader's sentence
  is `matter.mix.unknown_substance`.
