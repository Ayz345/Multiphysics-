
## Assistant

**Status: served.** The ground the assistant ("Yardımcı") stands on, in
`service/mpservice/assistant.py`. This section is kept in `service/tools/protocol_assistant.md` and appended by
`make_protocol.py`. Its fixtures, `protocol/fixtures/assistant_*.json`, are written from the running service by
`service/tools/capture_assistant.py` (story B at the mockup's states); `tests/test_assistant.py` holds the rules.
Folded in below: `waiting` and `file` are sources; a **waiting field blocks
the run** (the verdict names it), a **proposal does not** (it is counted and named); proposals are counted by
field-and-value group (the strip and the button) and by field; solver rows have stable ids; the assistant may
name parts (shown as the person's words or as proposed) but never writes the title or a goal's question.

### What the service is, and is not, in this

- **No model and no network in the service, now or later.** The model loop lives in a helper process the shell
  starts; the **app** executes each tool call through the same RPC the cards use, so the cards change live. The
  service stays stdlib-only and offline; it never sees a key, a prompt or a model answer, and never writes one to
  a study, a log or its settings.
- The assistant is a **card user**: its tools are the thought edits, a few reads, and `ask_person`. What a card
  refuses, the assistant cannot do.
- **"Does not make things up" is structure.** Four locks, three of them here:
  1. **Closed lists.** Every id the assistant uses comes from a read of this service (`catalog.search`,
     `thought.digest`, `assistant.tools`' enums).
  2. **Every value has a source** (below), kept per field.
  3. **A proposal is visible and counted** on its row, in the flow, in the verdict and on the run chip, until the
     person confirms it.
  4. **No silent defaults.** What the service or the core fills in by itself is marked `default`, never shown as
     an answer.

### Source marks

Every field of every card carries `source`:

| source | meaning | set by |
|---|---|---|
| `stated` | the person said it: typed on a card, or in their direction (the app checked the quote with `assistant.check_stated`) | an edit with no `source`, or `source: "stated"` |
| `catalogue` | taken from a catalogue id: a library material's measured property, a load's typical value picked as such, a method parameter left at the catalogue's value **by choice** | an edit with `source: "catalogue"`; the material's own properties |
| `proposed` | the assistant's suggestion, waiting for the person | an edit with `source: "proposed"` |
| `confirmed` | a proposal the person confirmed | `study.confirm` |
| `default` | the service or the core filled it in; nobody said it | the service, at the edit that left it unsaid |
| `estimate` | a property the core estimates for a recipe not in the library (Dulong-Petit, Wiedemann-Franz, mixing, class default: `g4props` tier `mixed`/estimate) | the core's own reading |
| `waiting` | a value the person was asked for (`assistant.ask`) and has not given; the field holds a default meanwhile | `assistant.ask` |
| `file` | stated by a file opened without marks (a shipped study, an old draft): its author's, not the person's here | opening |

- **A field path** names a field: `<row id>/<field id>` (`part:Hücre B/size`, `part:Hücre B/temperature`,
  `part:Hücre B/property:conductivity`, `effect:e1/power`, `effect:e1/start`, `goal:g1/limit`, `study/duration`,
  `study/tries`, `study/vary`, `contacts/contact:A|B`, `solver:heat/nodes`, `links/coupling_iters`). Solver rows are
  addressed by their **stable ids**: `solver:<capability>` (or `solver:<capability>@<part>+<part>` where the
  capability holds several rows, `:<method>` if those share parts too), an engine use by its own id
  (`solver:engine:openmc:precompute`). The old `solver:<capability>#<index>` is accepted on input for one version
  (an `open`, a `phenomenon.set`, a `solver.*` row).
- **What is kept in the file:** only `multiphysics_desktop.sources: {<field path>: <source>}`, the type and nothing
  else (never a quote, never the direction: whatever is in the study file is copied into every run folder). A
  rename moves its keys; a removal drops them. `default` and `estimate` are worked out again when a card is built;
  `waiting` is kept so a reopened study does not show a waiting default as an answer.
- **A direct edit by the person** makes every field it writes `stated` and clears `proposed` and `waiting` there;
  an assistant's edit marks the fields it **names** with its `source` (also when the value stays the same: a
  proposal of the default value is a proposal); a field the edit did not name keeps its mark; a new row's fields
  nobody gave are `default`. A stated 20 °C is `stated`, not "assumed" (the field's `assumed` is kept only for a
  `default` or `file` source).
- **Rows** carry `marks: {action: "waiting" | "proposed" | null, waiting, proposed, defaults, estimates, text}`:
  the closed row shows **one** mark, the one that needs action (`assistant.mark.waiting` "waiting",
  `assistant.mark.proposed.value` "20 °C proposed", `assistant.mark.proposed` "{count} proposed"); the open row
  shows each field's own `source`.
- A part whose size or material **waits** is not drawn with a size it does not have: its line is
  `part.line.<shape>.waiting` "Box, size and material wait" (fixture `assistant_B_1_questions.json`), and the stage
  draws it outlined. A waiting part's contacts are themselves `waiting` (`contacts[].waiting`), and so is an effect
  on it (its area hangs on the size): nothing downstream uses the placeholder quietly, and the run is blocked
  while anything waits.
- **`thought.flow`** carries `pending: {confirm, confirm_fields, waiting}`: proposals grouped by field and value
  ("start temperature 20 °C on three cells" is one to confirm, three fields), and the fields still waiting. Each
  card head carries the same counts for the rail.

### Every edit: `source`, `sources`, `dry_run`

- Every thought edit takes `source?: "stated" | "catalogue" | "proposed"` (absent: the person typed it) and
  `sources?: {<param path>: source}` for the fields of one edit that differ (`{"temperature": "proposed"}` beside a
  stated size). The app sends them for the assistant's edits only.
- Every thought edit takes `dry_run?`: the edit is made, the card built, and the study put back (today only
  `part.remove`, `part.material`, `effect.set` take it).
- **A wrong or missing parameter name** comes back as a refusal on the row (`thought.param.unknown` {names,
  known}, `thought.param.missing` {names}), not as JSON-RPC `-32602`.
- **Never from the assistant:** `study.set_sentence` with a `source` (the title and a goal's ask enter every run
  record: the person's sentence is used as typed, or the person writes it) is refused,
  `assistant.never.sentence`. Nothing the assistant sends is written to a log.

| method | params | result |
|---|---|---|
| `study.confirm` | `fields?: [path]` or `all?: true`, `card?`, `open?` | ThoughtReply of `card` (default: the first field's card); every listed `proposed` becomes `confirmed` |
| `assistant.ask` | `questions: [{field: path, prompt: Text or string, why?}]` (or `fields: [path]`; `part:<name>/size.<dim>` asks one dimension) | `{questions: [{id, n, card, rows, field, fields, dims, prompt, kind, units, unit, choices?, search?, search_kind?, label, section}], refused: [{question, field, text}], flow_pending}`: each askable field marked `waiting`, each other one refused alone (Batch 2); the form's kind, units and choices come from the field itself (closed lists), not from the model |

### One rule for a loss to the surroundings' area

A heat loss on a whole part acts on the part's outer area less the faces it shares with another part
(`effects.free_area`); a heat loss on one face acts on that face's area (`effects.face_area`), and a face that
touches another part is not offered. The B5 card (`heatloss.py`) uses the same free area. Fluid cooling's heat
capacity 4182 J/kg/K is water's: the field is a `default`, its help says so (`effect.amount.cp.water`), and the
check-up flags it while nobody gave one.

### Placement without arithmetic

`part.add` and `part.edit` take `place: {against: <part>, face: <face id>, gap?: {value, unit}}` (gap 0 by
default). The service computes the centre so the two faces meet exactly and the contact is found (a 0.1 mm error
loses a contact and silently insulates the parts): the placed part's opposite face lies on `against`'s face, its
centre on that face's centre in the other two axes; its mother is `against`'s. Flat faces only: a box's six, a
tube's `end-`/`end+` (a tube placed on a box face lies along that axis). A sphere, a curved face or a face the
placed part has no match for is refused (`part.place.not_flat`, `part.place.axis`). After placing, the contact
must be found (`part.place.no_contact` otherwise).

- The relation is kept in the interview state (`placements: {part: {against, face, gap}}`: geometry, not words)
  and shown as the placement: `part.place.leans` "leans on Bariyer AB's right face" (the `place` field and the
  System card's placement pill).
- Moving or resizing the neighbour keeps the relation (the placed part moves with it); an edit that makes it
  impossible drops it and says so in `notes` (`part.place.broke`).

### Turn transaction

| method | params | result |
|---|---|---|
| `study.snapshot` | `label?` | `{id, label, depth, kept}`: a copy of the study and the interview state, in memory only (a stack of 8; the oldest goes) |
| `study.snapshot_summary` | `id` | `{id, since, cards: {<card>: {added, changed, removed, count}}, proposals, line, rail}`: what changed since the snapshot, by card and row; `line` the turn strip ("Your words and answers applied: 5 parts, 2 effects, 1 goal · 1 proposal waits"), `rail` the counters |
| `study.restore` | `id` | `{restored, flow, depth}`: the study as it was at the snapshot; later snapshots dropped |

Never written to a file. A save does not keep the stack.

### The check-up: `study.checkup`

- params: none. result: `{findings: [Finding], counts: {blocks, confirm, attention}, line: Text, verdict, run}`.
- `Finding {id, severity: blocks | confirm | attention, card, row, rows?, section, field?, text: Text, core?: Text,
  action?: {method, params}, change?: {card, open}}`, blocks first, then confirm, then attention. Model-free: it is
  what the "check-up" button shows first, and is useful with no model at all.
- Built from:
  - the compile's verdict, problems, unavailable and notes; for a study with engines the compile's verdict, not
    `Study.missing()`'s "not wired in yet";
  - an input nothing feeds (zero), a load nothing reads, a limit's shape (`g4study.limit_problems`), names that are
    not parts, properties out of range, "runs on estimates";
  - the contract's missing and will-not-say lines; refusals on rows; rows in `needs`;
  - unconfirmed proposals (`confirm`, action `study.confirm`); defaults still standing where the person said
    nothing that bear on the question (`attention`: perfect contacts, an unsaid start temperature, a default
    duration, catalogue parameter defaults at design or safety rigor);
  - geometry: neighbours that almost touch (a gap above 0 and below 0.5 mm, or 1 % of the smaller part's thinnest
    size, whichever is smaller), boxes that overlap, a part placed against a neighbour whose contact is not found;
  - a temperature limit already crossed at the start (a `not_below` above the start, a `not_above` below it);
  - the contract's open lines as one finding with its `items`; estimates grouped by material.
- Fixture `assistant_B_3_checkup.json`: three findings at ?kontrol (the proposed start temperature, the cells'
  estimated properties, four perfect contacts).

### For the model loop (shapes)

| method | params | result |
|---|---|---|
| `thought.digest` | `card` | about 2 KB: `{card, complete, needs, rows: [{id, kind, line, status, refusal?, mark?, contacts?}], assumptions?, verdict?, pending_questions?, links?, proposals, waiting}` (plain English lines: the model reads them; the person reads the cards). Fixtures `assistant_B_5_digest_*.json` |
| `assistant.tools` | none | `{version, tools: [{name, description, input_schema}], $defs}`: JSON Schemas generated from the edits' own declared parameters (strict: `additionalProperties: false`, `required`; enums from the open study's vocabulary where short: parts, effect kinds, study kinds; a number as `{value, unit}` or as the edit takes it; every edit also declares `source`, `sources`, `quotes` and `catalogue`, which `assistant.apply` reads, see below). The helper never hand-writes a schema. Fixture `assistant_tools.json` |
| `catalog.search` | `kind: material \| substance \| quantity \| effect \| phenomenon \| study_kind`, `query` | `{kind, query, results: [{id, label: Text, hint?}], more}`: at most 12 ids, never the whole catalogue |
| `assistant.check_stated` | `text, quote, value, unit, kind` (`load:<id>` \| `length` \| `time` \| `temperature` \| a unit id) | `{quoted, read: {value, unit}\|null, matches, why, by}`: is the quote in the text, and does the number with its unit read from that quote. The core's own `g4autofill.quoted_in`, `stated_load_value`, `stated_param_value` first; then the service's closed readers, only after `quoted_in` holds: times (`kind: time | time.start | time.lasts | time.within`: units s/sn/saniye, min/dk/dakika, h/sa/saat, day/gün; number words one..twelve, bir..on iki, half/yarım, quarter/çeyrek; "X sonra" / "after X" a start, "Y boyunca" / "for Y" a length, "Z içinde" / "within Z"), a box's size (`kind: size`, "a x b x c unit"). A grouping mark ("3.200 W" in English, "1.013 bar" in Turkish), a range or an approximation is not read: `read: null`, and the assistant asks. The text is the call's own: never stored, never logged. Fixture `assistant_check_stated.json` |

| `assistant.check_material` | `text, quote, material_id?` | `{quoted, status: stated \| ask, candidates, why, material_id}`: `stated` only when the quote names exactly one library material by a whole word of the service's own alias table (English and Turkish, with Turkish case endings), and that word is not the modifier of another noun ("lityum hücre", "PTFE bariyer", "steel-reinforced", "water-cooled": looked at in the person's text around the quote); a "made of" form ("PTFE'den", "made of PTFE", "PTFE malzemeden") is. Two materials, no match, or a modifier: `ask`, with the candidates. The core's fuzzy match never decides |

`ask_person` is a tool name, not a method: through `assistant.apply` it is `assistant.ask`; its answer comes back
as the person's own edits (no `source`), and the questions it shows are `assistant.ask`'s.

### Verdict and run

- The model card's verdict lists unconfirmed proposals: `verdict.proposals {count, fields, text:
  assistant.verdict.proposals}` "1 proposal waits for your confirmation." It may run (the person decides); `run`
  carries `proposals` for the launch's count.

### Text keys (English and Turkish)

`assistant.mark.waiting`, `assistant.mark.proposed`, `assistant.mark.proposed.value`, `part.line.<shape>.waiting`,
`assistant.ask.*`, `assistant.note.no_library_match`, `assistant.turn.drafted`, `assistant.turn.applied`,
`assistant.verdict.proposals`, `assistant.never.sentence`, `thought.param.unknown`, `thought.param.missing`,
`part.place.leans`, `part.place.not_flat`, `part.place.axis`, `part.place.no_contact`, `part.place.broke`,
`checkup.line`, `checkup.proposal`, `checkup.estimates`, `checkup.default.*`, `checkup.geometry.near`,
`checkup.geometry.overlap`, `checkup.geometry.lost_contact`.

### Batch 2 (2 Dec): where the live service did not match

- `geometry.scene` bodies carry `waiting` (bool), `waiting_fields` (`size` and/or `material`) and, for a size
  asked by dimension, `waiting_dims`: the stage draws a waiting part outlined (its 0.1 m box is a placeholder).
- `assistant.ask` takes any field the row's open form holds (an effect's amounts before they are given, its
  time numbers, its `parts`), or that the study holds a value for; a size may be asked by dimension
  (`part:<name>/size.x`: the question carries `dims: ["x"]`, the open size field `waiting_dims`). It answers
  per field: `{questions: [...], refused: [{question, field, text}], flow_pending}`; a refused field refuses
  only itself. Each question also carries `label` (the field's keyed name), `section`, `search_kind`.
- Marks and the check-up name fields by their keyed label (`field_key` in args; an id with no label is sent
  with `raw: true`) and values with their unit: `assistant.mark.proposed.value` {value + value_unit, field}
  "25 °C proposed", `assistant.mark.proposed.word` {value, field} for a word ("316 stainless steel
  proposed"), `.field` only where the value does not say itself. Proposals are grouped by field AND value
  (`pending().groups[]` gains `value`); the finding is `checkup.proposal.value` / `.word` {field, value,
  count, rows (names)}, id `proposal:<field>:<n>`.
- One search name: a field that searches says `search: "catalog.search"` with `search_kind` (`material`,
  `quantity`).
- `study.snapshot_summary`: `line` is `assistant.turn.applied` {items} built from counted pieces
  (`assistant.turn.parts|effects|goals|proposals|waiting`, each `.one/.other`), counting what the turn ADDED
  or CHANGED per card ("2 parts, 2 effects, 1 goal · 11 proposals wait"); a removed part that held no
  material (the app's placeholder) is listed under `cards.<card>.placeholders` and not counted; the raw
  numbers stay in args (`parts`, `effects`, `goals`, `proposals`, `waiting`).
- `study.checkup`: one finding per fact (a row whose fields wait is said by its `waiting:` findings, a row
  that only waits on another's answer is not a finding of its own); `checkup.waiting` {row: the part's NAME,
  an effect as `checkup.row.effect` {effect, parts}, a goal as `goal.name`; field: its keyed label}; every
  finding with a row carries `section` and `open` (`thought.card {card, open: {row, section}}`), and
  `action` (the confirm for a proposal, else `open`).

### Starter recipes

The desktop ships read-only starter recipes (`service/mpservice/starters.json`, never written into the
person's own catalogue). Today one: `starter:li_ion_cell_06`, the cell recipe of the program's own
`studies/06_battery_runaway.json` (model.regions.CellA/B/C.mixture: Ethanol 0.18, Graphite 0.30, Copper
0.22, Alumina 0.30 by mole; density, conductivity and specific heat null).

- `catalog.search {kind: material}` lists a starter first for the words a person uses (cell, battery, Li-ion,
  lithium-ion, hücre, batarya, pil, Li-iyon, lityum iyon), as `{id, label: starter.li_ion_cell.name, hint:
  "starter", note: starter.li_ion_cell.note, source: {file, lines, commit, basis}}`.
- `part.material {parts, choice: {source: "starter", name: <starter id>}}` copies it into the study as the
  person's own named recipe (a `custom` material, editable), with no property number: every property is the
  program's mixing estimate (`estimate: true`). Each part's density becomes `waiting` (`part:<name>/density`,
  asked, never proposed); the open material section of a part filled with its own recipe has a `density`
  field (g/cm3), written by `part.property {part, name: "density", value}` (the recipe is written again with
  it; the field then reads `stated`). `study.checkup` keeps the `estimate:<material>` finding while the
  conductivity or the specific heat is still a mixing estimate.
- `assistant.check_material` never states a starter: "lityum hücre" still asks (`status: "ask"`); the starter
  is listed first among `candidates` and in `starters`, `why: "starter_offered"` when no library material
  matched.

Vary settings: a model setting a scan may vary is named in the card's words: the owner `model.plain.<id>`
(fatigue and wake_field added), the setting `model.lead.<method>.<name>` or `vary.param.<name>` (every
setting the stories A and B and the shipped studies' own scans offer).

### `assistant.apply`: the one guarded entry (2 Dec)

Every tool call a model makes goes through one method, whoever makes it: the app for its panel, the helper's
headless evaluation runner. The four locks live here (`service/mpservice/assistant_apply.py`), not in the helper
and not in the app; the plain edits keep working as they did for the person's own typing.

| method | params | result |
|---|---|---|
| `assistant.apply` | `tool` (a name `assistant.tools` lists), `input` (the tool's arguments), `text` (everything the person has written in the conversation so far), `turn?` (a `study.snapshot` id), `dry_run?`, `reply?` | `{ok, tool, refused: {code, text_key, text, field?, quote?, why?, candidates?, row_code?} \| null, digest, marks, opened, dry_run, result?, consequences?, notes?, reply?}` |

- `digest`: `thought.digest` of the card the edit touched (also after a card's own refusal); `marks`: every field
  whose source mark the call changed, `{<field path>: source}`; `opened`: the row the edit opened (an add's new row, `effect:e1`), for the next call to name it; `result`: a read's or `ask_person`'s answer;
  `consequences`: a removal's (shown with `dry_run`); `reply`: the edit's full ThoughtReply when `reply: true`
  (for the app to redraw); `dry_run`: the edit is made, read and taken back, the marks and digest are what it
  would make.
- **`text` is read and dropped.** It is never kept in the study, the interview state, a snapshot or the settings,
  never logged, never put in an answer; a refusal names only the quote the model itself gave. A read through the
  entry (`assistant.check_stated`, `assistant.check_material`) takes the call's `text`, not the model's.
- Reads (`thought.digest`, `study.checkup`, `catalog.search`, the two checks) need no lock and may come through
  the entry; `ask_person` goes to `assistant.ask`.

**Where the grounding travels (decided against the tools as they are).** The edits' own value shapes are kept
(a number `{value, unit}` or as the edit takes it; a box's size `{x, y, z}` with `unit`); the grounding rides
beside them in four parameters every edit's schema declares, keyed by a parameter path (`amounts.power`,
`time.start`, `size`, `size.x`, `changes.temperature`, `choice`), a field id (`power`, `start`, `size`,
`temperature`, `material`), a field path (`part:A/size`, `part:A/property:density`) or `"*"` (every value of
the edit), the nearest key winning:

- `source` (the whole edit) and `sources` (per key): `stated | catalogue | proposed`;
- `quotes`: the person's exact words each stated value reads from (the helper's `input.quotes {field id: words}`
  is this);
- `catalogue`: the entry a catalogue value is taken from: `load:<id>` (its default), `load:<id>/typical/<n>`,
  `param:<capability>/<method>/<name>` (the setting's default), `coupling:<iters|tol|relax>`.

A key that names no value of the edit is refused (`lock.param.unknown`). The edit itself is then run with the
sources by field id (the marks), never with the quotes.

**The locks, per value.** A value is a number (`{value, unit}` or bare), a part's size or centre, a material
choice, a table of points, a solver's verbatim text (`formulas`, `path`), or a word (a string, a list of names).

1. *Closed lists*: the tool is listed; `input` matches its generated schema strictly (a key it does not declare,
   also inside `changes`, `amounts`, `time`, `where`, `limit`, `choice`, `place`; a wrong type; a value not in an
   enum: parts, kinds, faces, shapes, units of time); a library material or a substance the catalogue does not
   hold is `lock.id.unknown`.
2. *Every value has a source*: a number, a size, a material, a table with no source is refused
   (`lock.source.missing`); **a word with no source is the assistant's: it is written `proposed`**, never as the
   person's own.
   - `stated`: the quote must be in `text` (the core's `g4autofill.quoted_in` decides), and the number with its
     unit must read from it (`assistant.check_stated`; a box's size as a whole, else each dimension from its own
     quote: `quotes {"size.x": ...}`; a diameter from a quote that says a radius reads twice the radius, and the
     radius itself in a diameter is `differs` with why `radius`; a solid part's inner diameter 0 and a centre's 0
     are no number). A material: `assistant.check_material` must state exactly this library id; a substance or
     one of the person's materials must be named by a whole word that is not the modifier of another noun; a
     recipe's amounts must read from the quote in order, its substances be named there, and its basis (mole or
     mass) be said. A table's numbers must be the quote's, in order. A word with its quote must find it in `text`; a word sent
     as stated with no quote is written `proposed` (the assistant's). A path or a formula must itself be in `text`.
     Numbers inside lists (layers' thicknesses, a scan's low, high and steps, a repeat's, a table's pairs) are
     numbers like any other: each needs its source and, stated, reads from its quote (a list's numbers take the
     unit beside the list).
   - `catalogue`: only for a number, only from the field's own entry (an effect's main amount and its outside:
     `load:<its load>`; a method's setting: `param:<that capability>/<method>/<that name>`; the loop's:
     `coupling:<that name>`), and the entry's value exactly (`lock.catalogue.differs`), in its unit; any other
     field, or another field's entry, is `lock.catalogue.none`: `catalogue` is never a way around the quote.
   - `proposed`: refused where the field is asked, never proposed (`lock.proposed.not_allowed`): a part's size
     (every dimension), centre, gap, thickness, inner diameter, turn, layers; a density and a material property;
     a contact resistance; a film coefficient `h`, `cp`, the channel's numbers; a held, an inlet temperature; an
     effect's time numbers (start, lasts, every, tau, until, a table); the duration, the tries, a scan's numbers;
     a goal's limit (a number or a criterion); a method's `h` and `mesh_size`; a solver's path or formula. Allowed
     (a catalogue default exists, or the contract offers it): a part's start temperature (the card's 20 °C), a
     loss's surroundings (the catalogue's 293.15 K), an effect's main amount (its load's default) and its
     `outside`, a method's other settings, the loop's settings; a library material only when the quote names it
     as its one candidate ("PTFE bariyer"). A proposal whose quote writes the number with a grouping mark
     ("3.200 W") is refused too: it is confirmed by asking.
3. *A proposal is written `proposed`*: shown, counted (`flow.pending`), confirmed by the person (`study.confirm`).
   A part the assistant adds with no size has its size `waiting`, not a silent 10 cm box.
4. *Never the title or a goal's question*: `study.set_sentence` through the entry is refused whatever its source
   (`assistant.never.sentence`). A part is removed by the person: `part.remove` comes through only with
   `dry_run` (its consequences shown).

**Units of bare numbers.** Where a method takes a bare number, the entry takes it with its unit and hands the
method its own unit: `part.property` takes `unit` beside `value` (a density in g/cm3 or kg/m3; a property in
its own unit), a method's settings take each number as `{value, unit}` in the unit the person said (`{"value":
80, "unit": "C"}` for a trip's limit the core reads in K) or bare with `<name>_unit` beside it; the entry
converts to the method's unit and the field stays `stated` with the person's quote (a unit conversion is not a
proposal); missing or not convertible: `lock.param.unit`.

**Refusal codes (closed list; the helper's names kept).**

| code | when |
|---|---|
| `lock.call.bad` | `tool` is not a string, `input` not an object, `text` not a string |
| `lock.tool.unknown` | not a name `assistant.tools` lists |
| `lock.param.unknown` | a key the schema does not declare (also nested), or a grounding key that names no value |
| `lock.param.missing` | a required key is missing |
| `lock.param.type` | a value of the wrong type |
| `lock.param.enum` | a value not in the closed list (a part, a kind, a face, a source) |
| `lock.param.unit` | a bare number without its unit, or in a unit that does not convert |
| `lock.id.unknown` | a library material or substance the catalogue does not hold |
| `lock.source.missing` | a number, size, material or table with no source |
| `lock.stated.no_quote` | stated with no quote |
| `lock.stated.not_quoted` | the quote is not in the person's words |
| `lock.stated.core_reader` | the words are there with their spaces, but the core's `quoted_in` says no (a number right after a sentence's full stop or a newline: "... geçmesin. 30 dakika izle"); sent to the core's owner, counted apart, never loosened here |
| `lock.stated.unread` | no number with its unit reads from the quote (`why`: unreadable, grouping, approximate, role, several, basis...) |
| `lock.stated.differs` | the quote reads another number (`why`: differs, size, radius, table, recipe_amounts, recipe_names, basis) |
| `lock.catalogue.unknown` | no such catalogue entry (or none named) |
| `lock.catalogue.differs` | the entry's value is not this one |
| `lock.catalogue.none` | the field takes no catalogue value (h, a size, a word, a material) |
| `lock.proposed.not_allowed` | asked, never proposed (`why`: asked, grouping, verbatim) |
| `lock.material.ask` | the words do not state exactly this library material, a material not in the library proposed, a starter (`why`, `candidates`) |
| `assistant.never.sentence` | the title or a goal's question |
| `lock.remove.confirm` | `part.remove` without `dry_run` |
| `lock.turn.unknown` | `turn` is not a snapshot of this session |
| `lock.ask.refused` | `ask_person`: no question could be asked (each refused field is in `result.refused`) |
| `card.refused` | the card's own edit refused it: `text_key`/`text` are the card's, `row_code` its code, `field` its row |

Each refusal's words are `assistant.apply.<code without "lock.">` (`card.refused` and `assistant.never.sentence`
carry their own), args `field`, `quote`, `why`, `expected`, `value`, `ref`, `tool`, `turn`. Fixtures
`assistant_apply_accepted.json` (story A's block: size, material and shape read from their quotes, the name
proposed) and `assistant_apply_refused.json` (a start temperature the words do not say), pinned by
`tests/test_assistant_apply.py`.

**What changed in `assistant.tools` (the helper and the panel read it).** Every edit declares `quotes` and
`catalogue` (beside `source`, `sources`, `open`, `dry_run`); `sources` is described by parameter path or field
id. Shapes tightened (strict where they were `{"type": "object"}`): `part.add.position` `{x, y, z}`,
`part.add.material` and `part.material.choice` (source, name, components, basis, density, phase, from,
keep_in_catalog), `part.edit.changes` (name, shape, size, unit, position, pos_unit, mother, inner, thickness,
temperature, turn, repeat), `effect.set.amounts` (the 16 amount names, each `{value, unit?}` or null),
`effect.set.time` (shape, start, lasts, every, tau, until, outside, points, points_text, time_unit, value_unit),
`effect.set.where` (parts, part, face), `goal.set.limit` (sense, value, unit, against, choice). `part.property`
gains `unit` and its `value` is a number or null; `phenomenon.add/set.params` say `<name>_unit`. `ask_person`'s
question needs only `prompt`: `fields` may be left out with `words: true` (below). `source_rule` now says the
entry. Nothing was renamed.

**`assistant.ask`: a question no field holds.** `{prompt, words: true}` with no fields: `kind: "words"`, no card,
no row; it writes nothing and waits on nothing; its answer is the person's words in the next turn.

**Readers added for the set's phrases** (`assistant.check_stated`): a box's lengths each with its own unit ("10 cm
x 10 cm x 5 mm"), a face and a thickness ("20 cm x 20 cm, kalınlığı 0,5 cm": the thickness is z), a cube's one
length ("10 cm'lik bir küp"); Turkish unit words with their endings ("100 vatla", "kilovatlık"); "W/m²K",
"W/m2K", "W/mK", "J/kgK"; years (year, yıl) and the round number words of years (fifteen, twenty, forty, sekiz,
yirmi...); a Turkish ordinal before a time unit ("60. saniyede") and the start and length words "başlayıp",
"süren", "starting at"; a quote of several clauses is read clause by clause (", ", "; ", " and ", " ve ").
