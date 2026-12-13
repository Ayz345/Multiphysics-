# Building screens on the shell

Four packages build screens in parallel, each in its own clone and branch. Stay
inside your folders and your merges will not conflict.

| package | screens | your folders |
|---|---|---|
| system | A2 parts and its side doors (layered, from a file, rotate, repeat, motion, name a face) | `src/screens/system/`, `src/i18n/{en,tr}/system.ts` |
| matter | A3 materials (`A3.matter:<body>`, `A3.matter`), A4 (`A4.start_temperature`, `A4.fixed`) | `src/screens/matter/`, `src/i18n/{en,tr}/matter.ts` |
| question | B1-B7 (`B1.type` … `B7.rigor`) | `src/screens/question/`, `src/i18n/{en,tr}/question.ts` |
| model | "building the model" (`C0.resolve`), `C1.*`, `C2.*`, `C3.model`, `C4.contract` | `src/screens/model/`, `src/i18n/{en,tr}/model.ts` |
| run | D1, D2, E1-E4, Home's run rows, This machine | `src/screens/run/`, `src/i18n/{en,tr}/run.ts` |

Anything outside those (shared components, the stage, the shell, the flow
controller, `api/types.ts`) is shared: change it in a separate small commit and
say so, or ask for it.

## Add a screen

1. Write a component taking `ScreenProps` (`{ card, flow }`) in your package folder.
2. Add it to your folder's `index.ts`:
   `{ key: "B1", match: (cursor) => cursor === "B1.type", component: B1Screen }`.
   Cards that share a `key` stay on one mounted screen (their content slides
   inside one card, as A2's steps do).
3. Until a card is claimed, the generic renderer (`src/screens/generic/`) draws
   it from its kind. Run `?fixture=new_study_3_resolved` to walk every card kind.

A screen uses the flow controller (`useFlow()`), never the api for flow changes:

| call | does |
|---|---|
| `answer(cardId, value)` | `flow.answer` with the kind's answer shape (protocol/cards.schema.json); moves to the next card; resolves to the refusal `Txt` or null |
| `accept(cardId)` | `flow.answer {accept: true}`: the card's default |
| `geometry(() => api.editBody(...))` | any call returning `{flow}` (geometry.*, matter.*, region.*, schedule.*): stays on the card; a `Refused` is thrown for the screen to show |
| `advance()`, `goto(id)`, `back()`, `backTo(pred)` | moving |
| `flow.scene` | the system as `geometry.scene` gives it (drives the stage) |
| `flow.target` | where the study saves: `{kind: "none" \| "draft" \| "file", path, copyOf}` |

A refusal (`Refused`) comes back to the screen. Any other failure (the service
restarted, a timeout) shows the shell's error line with "Try again", and the
promise of `answer` / `accept` / `geometry` **stays pending** until the retry
succeeds: it then resolves with the retried call's result. So `await
flow.answer(...)` in a screen never needs a second Continue after "Try again";
keep `busy` on while it is pending.

### Where a study saves

| opened from | saves to |
|---|---|
| New study | a new draft in the drafts folder (`<slug>-<yyyymmdd-hhmmss>.json`) on the first change |
| a draft (inside the drafts folder) | in place |
| an example (`catalog.examples`, Home key 3) | always a copy in the drafts folder; the example stays as it is |
| any other file | the open-choice card asks once: "Work on a copy" (default) or "Edit this file"; a file the service marks not writable offers only the copy |
| Save as | the file chosen |

The drafts folder is `Documents/Multiphysics/studies/` unless overridden:
`"drafts"` in `multiphysics.config.json`, `$MULTIPHYSICS_DRAFTS` for the desktop
app, `?drafts=<folder>` on the dev page. The bar's menu always says where the
study saves. Open studies with `flow.openStudy(path, { example?, as?: "copy" | "edit" })`,
never with `api.studyOpen` directly.

The api wraps every protocol method (`src/api/service.ts`: `api.study*`,
`api.contacts`, `api.setRotation`, `api.setRepeat`, `api.matterPreview`,
`api.scheduleSet`, `api.catalog.*` incl. `examples`, `api.havePreview`,
`api.model.*`, `api.run.*`, `api.result.*`, ...); `api.call(method, params)`
is the escape hatch (see `protocol/PROTOCOL.md`).

### A transition around a slow answer

```ts
import { registerAnswerTransition } from "../../app/answerTransitions";
registerAnswerTransition({
  id: "model.build",
  match: (cardId, value) => cardId === "B7.rigor",
  showAfter: 900,               // ms; a faster answer shows nothing at all
  component: BuildingWires,     // drawn over the screen by the shell while shown
  onStart: (info) => {},        // when it becomes visible
  onEnd: ({ ms, shown, ok }) => {}, // always, with the measured duration
});
```

Register once from your package's `index.ts`. The component stays exactly as
long as the call: never add a wait of your own.

### Screens mount one at a time

The ScreenHost keeps the current screen and at most one leaving screen; a
leaving screen is removed when its exit ends or after 700 ms, whichever is
first. A held Enter or a quick run of Esc never leaves old screens mounted.
Do not keep state in a screen that must outlive it: put it in the service.

Register with the skeleton from your screen:
`useBottom({ showBack, showContinue, canContinue, busy, hints, onContinue, onBack })`
(Enter and Esc then work), `useDigits(n => …)` for 1-9, `useDetail(node, key)` for
the Detail drawer.

## Text

- The app's own strings: `t("question.something")`. Add every key to **both**
  `i18n/en/<pkg>.ts` and `i18n/tr/<pkg>.ts` (the Turkish table is typed against
  the English one: a missing key does not compile). Prefix keys with your package.
- A service sentence (`{key, text, source}`): always `tx(text)`. "app" sentences
  are translated by key (`i18n/{en,tr}/service.ts`; regenerate the English one
  from `text.table` when the service adds keys, then add the Turkish line);
  "core" and "study" sentences are shown as they are.
- The shell's own tables are `i18n/{en,tr}/shell.ts` (the bar, the open choice)
  and `start.ts` (Home, examples, run rows, recent studies).

Home's run rows open a run through `onRunOpened(fn)` (exported from
`src/screens/start`); the run package registers it. Until then a click shows a
quiet line.

## The stage

One scene for every screen; render on demand only. From a screen:

```ts
const L = useStageLayer("matter");          // cleared when the screen unmounts
L.style({ [body]: { filled: true, color } }); // solid with the material's colour
L.style({ [body]: { value: 812 } });          // tint on the value scale ...
stage.setValueScale({ min, max, unit, label }); // ... with its legend (null hides it)
L.style({ [other]: { emphasis: 0.22 } });     // dim; or stage.focusBody(body)
L.markers([{ body, kind: "lock" | "heat" | "flow" | "opposed" | "label" | "point", text }]);
L.pick("body" | "face" | "point", (hit) => …); // hit: { body, face, point (study m) }
stage.preset("frame" | "system-right" | "centre" | "focus", { body });
stage.frameSphere([x, y, z], r);               // frame a region (study m): a preview, a group
stage.setQuiet(true);                          // during runs: at most 5 redraws/s, no live blur
```

Stage body ids are body names. Drag orbits, the wheel zooms, a double-click
returns to the last preset.

Picking is owned: each layer's `L.pick(...)` registers under the layer's id,
the newest registration wins, and `L.pick("body", null)` or `L.clear()`
releases only that layer's, so the one below takes over again. A second click
on the same spot (within 6 px and 4 s) picks the next part along the ray: the
part nested inside. In face mode the picked face is outlined. Never start a loop: tweens end, `invalidate()` asks
for one frame. Check `window.__stage.renderCount` stays put while idle.

## Shared components (`src/components`)

GlassCard, CardHeader, Button (one `primary` per screen), OptionRow/OptionList,
ExpandableOptionRow + SubOption (B1), Tile, Chip, TextInput, NumberUnitInput +
UnitSwitch, SearchBox, GroupedSearchList (B2.1, A3), Checklist (A4.fixed,
B2.where), Ladder (B7), DurationInput (B4), LimitLine (B3, E1), Readout
(numbers with unit, ±σ, provenance), LineChart / Histogram / Tornado / HeatMap
(E1, E2), Switch, Loading/Error/Empty states. See them all at `?gallery`.

Colour is data: the interface is monochrome; the value scale
(`stage/colorScale.ts`) and the verdict colours (`--pass`, `--fail`, `--warn`)
are the only saturated colours.

## Motion

Take transitions from `useMotionPresets()` (`design/motion.ts`): `card` (with
`custom={flow.direction}`), `fade`, `pop`, `react`, `camera`, `station`. Reduce
motion turns every one into a 150 ms fade there; check `m.reduce` before any
choreography of your own. Shared elements morph with `layoutId` inside the
ScreenHost's LayoutGroup.

## Rules

- One primary (white) button per screen; a dev warning in the console checks it.
- Both language tables, every key.
- At most two glass layers; inside glass use flat surfaces, never nested blur.
- No render loops, no polling timers while idle.
- Text on glass sits on a local scrim (rows, fields, `.text-scrim`): 4.5:1.
- Every screen has its empty, loading and error state.
- The type check is `npm run typecheck` (`tsc -p tsconfig.app.json --noEmit`). Never
  `tsc --noEmit -p .`: the root `tsconfig.json` lists no files, so it checks nothing
  and always passes.
- Evidence, not claims: `npm run build`, then screenshots (`node scripts/shots-shell.mjs`
  is the pattern to copy) at 1280x800, looked at before reporting.
- Shots scripts never write into Documents: take `withDrafts(url)` and `DRAFTS`
  from `scripts/drafts.mjs` (`$DRAFTS`, else a fresh temp folder). A shipped
  study (the core's folder, an example) is opened through the open choice, so
  it is never written.

## Running

```
npm run dev                 # http://127.0.0.1:1420 with the real service behind /rpc
  ?api=mock                 # in-memory mock instead
  ?fixture=<name>           # read-only walk of protocol/fixtures/<name>.flow.json
  ?gallery[=inputs|choices|charts|stage]
  ?lang=tr  ?reduce=1  ?latency=1500 (mock)  ?fail=<method> (mock)
  ?drafts=<folder>          # the drafts folder for this page
  ?home=examples            # Home opens on the examples list
npm run tauri dev           # the desktop window (cargo on PATH)
npm run tauri build -- --debug --no-bundle
target/debug/multiphysics.exe --smoke            # the Rust bridge without a window
target/debug/multiphysics.exe --shot out.png     # the real window, captured once, then exit
target/debug/multiphysics.exe --shot-walk <dir>  # the whole flow, Home to Home (src/app/shot.tsx)
```

`--shot` and `--shot-walk` capture the window itself (PrintWindow with
PW_RENDERFULLCONTENT, WebView2 included), so they show what the desktop app
draws, not what a browser draws. The walk's run goes into `<dir>/runs` beside its
frames (`service.set_settings {runs_root}` for the session, set back at the end);
set `MULTIPHYSICS_DRAFTS` to a scratch folder for its draft: the walk refuses to
start when either would land in Documents/Multiphysics. The walk
types the sentence on Home, adds a 10 cm steel box, answers every card (two
answer forms on, a limit, a day at 10 W), builds the model, runs it with the
built-in solvers (a few seconds), opens the Answer, All the data and Record,
and goes Home, taking frames in the middle of the station changes too. The
same walk runs in the dev page for `node scripts/shots-p8.mjs`
(`window.__shotWalk`), which also measures every glass surface it passes.

Python, the service script and its arguments come from
`app/multiphysics.config.json` (`{"python", "service", "args", "drafts"}`; see
`multiphysics.config.example.json`); without it, `python -I -B ../service/mpservice_main.py`.
