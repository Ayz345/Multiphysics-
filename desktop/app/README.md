# Multiphysics desktop app

Tauri 2 + React 18 + TypeScript + Vite, three.js stage, Motion for transitions,
uPlot for charts. Fonts (Geist, Geist Mono) are bundled; no network needed.
The app talks to the Python service (`../service`, protocol in `../protocol`).

## Run

```
npm install
npm run dev            # Vite at http://127.0.0.1:1420; the dev bridge starts the real service
npm run tauri dev      # the desktop window (needs cargo on PATH)
```

cargo must be on PATH. A low-priority build (4 jobs are set in `src-tauri/.cargo/config.toml`):

```
cmd /c start /low /b /wait npx tauri build --debug --no-bundle
src-tauri\target\debug\multiphysics.exe --smoke     # bridge check without a window
```

## Check

```
npm run build                    # tsc -b + vite build
```

Dev switches: `?api=mock`, `?fixture=new_study_3_resolved`, `?gallery`, `?lang=tr`,
`?reduce=1`. Console: `__stage.renderCount`, `__mock.failNext("flow.answer")`.

How to build screens on this shell: [CONTRIBUTING.md](CONTRIBUTING.md).

## Where things are

| Path | What |
|---|---|
| `src/api/types.ts` | the protocol's types (cards.schema.json); Refused / ServiceError |
| `src/api/service.ts`, `transport.ts`, `transports/` | the client over tauri / dev bridge / mock / fixture |
| `bridge/vite-bridge.ts` | dev bridge: the service behind `POST /rpc` |
| `src-tauri/src/bridge.rs`, `main.rs` | Rust bridge: child process, `rpc` command, log events, restart, `--smoke` |
| `src/app/` | settings + i18n (`t`, `tx`), flow controller (autosave, Save as), shell slots |
| `src/screens/` | start (Home, A1), system (A2), matter, question, model, run, generic |
| `src/stage/` | the stage (on demand), layers API, scene sync, value scale |
| `src/components/` | shared components and charts |
| `src/i18n/{en,tr}/` | strings per package; `service.ts`: the service's own sentences |
| `src/styles/tokens.css` | colour, glass, radii, 8 px space, type, motion |
