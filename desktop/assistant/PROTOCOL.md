# The helper's wire (`mphelper/1`)

The assistant's model loop runs in its own process. Its **host** starts it: the app's shell
later, `tools/run_eval.py` now. The helper never talks to the service, never opens a socket and writes no file
but its own log; the host executes every call through the same edits the cards use.

```
python -I -B assistant/helper_main.py --provider perfect|careless|replay [--set FILE] [--replay FILE]
                                      [--log FILE] [--max-steps 80] [--refusal-limit 2]
```

## Lines

One JSON object per line, UTF-8, `\n`-terminated, in both directions; every object has `type`. Unknown
keys are refused (`error bad_message`), so both sides find a drift at once. `mphelper/wire.py` holds the same
table as code.

### host → helper

| type | keys | meaning |
|---|---|---|
| `turn.start` | `turn`, `text`, `language`?, `digests`?, `tools`?, `history`? | the person's words for one turn; `digests` the four cards' `thought.digest`; `tools` the service's `assistant.tools().tools`; `history` the earlier turns of this conversation, `[{text, rows}]` (the person's words and that turn's mapping rows), oldest first: put into the View before this turn's words, for providers that use it. The host keeps it in memory only and drops it on `study.new` / `study.open`; nothing is written to disk |
| `tool.result` | `id`, `ok`, `digest`?, `refused`?, `result`?, `opened`?, `marks`? | the answer to `tool.call {id}`: an edit's card digest, or its refusal `{code, text, field?}`; a read's `result`; `opened` the row an add made (`effect:e1`) |
| `person.answer` | `id`, `answers`, `digests`? | the answer to `ask {id}`: `[{question, fields, status: applied \| given \| left \| refused \| not_asked, value?}]`. `applied`: the host wrote the person's answer as their own edit (no source); `given` + `value`: an answer no edit carries (an axis), handed to the model as the person's words; `left`: they did not know; `not_asked`: the service could not ask that field |
| `turn.cancel` | `turn`? | stop now; the helper ends the turn with `stop: cancelled` (the host restores its snapshot) |
| `bye` | | the helper exits (end of stdin does the same) |

### helper → host

| type | keys | meaning |
|---|---|---|
| `ready` | `version`, `provider` | once, at start |
| `tool.call` | `id`, `tool`, `input` | one card edit or read for the host to execute through its guarded entry; an edit's `input` may carry `quotes {field id: the person's words}` for every `stated` field |
| `ask` | `id`, `fields`, `questions` | `questions: [{fields: [field path], prompt, why?}]`, `fields` the flat list; the host calls `assistant.ask` (the fields wait, the form comes from the field) and answers with `person.answer` |
| `say` | `kind`, `key`?, `text`?, `rows`? | `mapping`: the turn's phrase → card rows `{words, to, status: went \| proposed \| refused \| asked, source?, code?, text?, by?}`; `refusal`: a redirect `{request, limit, offer}`; `note` |
| `turn.end` | `turn`, `summary` | `{steps, calls, accepted, refused, proposed, asked, asked_by_loop, redirects, blocked, dropped_text, prompt_dropped, stop: no_calls \| stopped \| turn_limit \| cancelled \| provider \| internal}` |
| `error` | `code`, `turn`?, `detail`? | `bad_line`, `bad_message`, `no_turn`, `provider`, `turn_limit`, `internal` (a fault of the helper: `detail` is the exception's type name, never a traceback); `detail` is never the person's words |

A turn: `turn.start` → (`tool.call` → `tool.result` | `ask` → `person.answer` | `say`)* → `say mapping` →
`turn.end`. Calls are one at a time: the helper waits for each answer before the next. A bad line is answered
with `error` and skipped; the turn goes on.

## What the loop itself enforces

- **The model's words are not shown.** What the person reads is built from structure (`say mapping`, `say
  refusal`); free text from the provider is dropped and counted (`dropped_text`).
- **Every call's input is checked against its tool's schema** (`mphelper/schema.py`) before anything else: a
  fault is refused in the helper, `loop.schema` with `field` the path and `text` "path: reason" (never the value).
- **A refused edit is never sent again**, whatever the tool: the same tool with the same input (quotes aside)
  is stopped in the helper (`loop.same_guess`).
- **After `--refusal-limit` refusals of one field** further writes of it are stopped (`loop.refusal_limit`). Every
  edit names at least one field (`fields.written`; `call:<tool>` when it names none), and a new row's fields
  are counted under `<kind>:new/<key>` too, so renaming a part does not make a fresh attempt. For an existing
  row the loop then asks the person for the field itself; for a new row (`part.add`, `effect.add`,
  `goal.add`, `solver.add`, `phenomenon.add`) there is no field to ask yet, so the model gets one refusal that
  says what to do instead (add the row without that key so the field waits, then `ask_person`).
- **The model's words reach the person only through `ask_person` and `redirect`, through a gate:**
  `redirect.request` / `.offer` with a claim word (`rules.claim_hits`) is refused `loop.claim_phrase` (`limit`
  is exempt: saying why not is its job); a question WITH card fields whose `prompt`/`why` holds a claim word or
  a number the person did not write this turn (digits compared after normalising `,` and `.`) still goes out,
  with an empty prompt (the host labels it from the service's field), counted `prompt_dropped`; such a question
  with NO field is refused (`loop.claim_phrase`, `loop.prompt.number`).
- A tool that is not in the turn's list is refused in the helper (`loop.tool.unknown`); `redirect` is the
  helper's own tool (nothing is written). `study.set_sentence` is not among the tools the model sees.
- Anything unexpected inside the helper is answered with `error internal` (the exception's type name) and the
  turn ends with `stop: internal`; the helper does not die with a traceback.
- `--max-steps` bounds a turn (`error turn_limit`, `stop: turn_limit`).

## The host's guarded entry

`mphelper/host/service_tools.py` `ServiceTools.apply(tool, input, text)`: `assistant.apply` when the service has
it (probed once: `-32601` means not yet), else today's methods composed: a number with no source, a `stated`
number its quote does not read (`assistant.check_stated`, plus one adapter rule: a cube's one length states its
three sides), a `stated` material `assistant.check_material` does not state, a heat-loss coefficient or a path
`proposed`, a `catalogue` number where no catalogue entry can hold it (only a method's or solver's parameter
and a load's typical amount may be `catalogue`), and every `study.set_sentence` are refused before the edit;
every number is checked, also inside lists (layers' thicknesses, a vary range, a table's points). Then the
card's edit runs with `source`/`sources` (the `quotes` are not sent to the service).

`text` is everything the person wrote in this conversation (each turn's words and every answer they gave in
words), kept by the host in memory (`HelperProcess.said()`) and dropped on a new study (`forget()`), so a
value the person typed in an answer can be quoted in a later edit. Refusal codes: `lock.source.missing`,
`lock.stated.no_quote | not_quoted | unread | differs`, `lock.material.ask` (with `candidates`),
`lock.proposed.not_allowed`, `lock.catalogue.none`, `assistant.never.sentence`, `lock.tool.unknown`; the
service's own row refusals pass through with their code.

## The log

`--log FILE`: JSON lines of event names, message types, tool names, refusal codes, counts and milliseconds.
`mphelper/log.py` drops any value that is not a number, a bool or a string from a closed set, so the person's
words cannot reach it (`tests/test_runner.py` checks a run's log against the directions' words).
