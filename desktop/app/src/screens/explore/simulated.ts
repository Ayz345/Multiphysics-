/**
 * SIMULATED run data for the flags no run here can produce yet (waiting,
 * held, withheld, invalid, a signal that never answered, Monte Carlo noise). Served
 * for the folder "simulated:flags" only, in the shapes of result.* (PROTOCOL.md).
 * Nothing here came from a run; every screen showing it says "Simulated".
 */
import { Refused, type Txt } from "../../api";

const core = (text: string, from = "simulated"): Txt => ({ key: null, text, source: "core", from } as Txt);
const N = 181;
const DT = 10;
const T = Array.from({ length: N }, (_, i) => i * DT);

function box(name: string, half: [number, number, number], centre: [number, number, number], colour: string) {
  return {
    name,
    described_as: null,
    shape: "box",
    unit: "cm",
    params: { half_x: half[0] * 100, half_y: half[1] * 100, half_z: half[2] * 100 },
    size: { x: half[0] * 200, y: half[1] * 200, z: half[2] * 200 },
    size_m: { x: half[0] * 2, y: half[1] * 2, z: half[2] * 2 },
    extent_m: half,
    position: { x: centre[0] * 100, y: centre[1] * 100, z: centre[2] * 100, unit: "cm" },
    centre_m: centre,
    mother: "World",
    rotation: null,
    repeat: null,
    filled: true,
    emptied: false,
    matter: { label: "simulated" },
    colour,
    temperature_K: 300,
    fixed_temperature: false,
    editable: false,
  };
}

/* the series, sample by sample */
const WAIT = 12; // samples before the engine's first answer
const HELD = 1500; // the engine's last answer
const data: Record<string, (number | null)[]> = {
  "engine.power@Core": T.map((t, i) => (i < WAIT ? null : t <= HELD ? 800 + 160 * Math.sin(t / 220) + ((i * 37) % 11) - 5 : 800 + 160 * Math.sin(HELD / 220) + ((Math.round(HELD / DT) * 37) % 11) - 5)),
  "model.temperature@Core": T.map((t) => 300 + 260 * (1 - Math.exp(-t / 600)) + 18 * Math.sin(t / 150)),
  "model.temperature@Shell": T.map((t) => 300 + 140 * (1 - Math.exp(-t / 900))),
  "model.stress@Shell": T.map((t, i) => (i % 47 === 30 ? null : 40e6 + 25e6 * (1 - Math.exp(-t / 700)))),
  "engine.dose@Shell": T.map(() => null),
};

const signals = [
  { name: "engine.power@Core", label: core("Power: Core", "g4catalog.Quantity.help + the body"), quantity: "power", body: "Core", kind: "scalar", unit: "W", waiting: WAIT, held_from_s: HELD, invalid: false, withheld: null, field: false, internal: false, noise: { sd: 6.5, from: "simulated" } },
  { name: "model.temperature@Core", label: core("How hot each body is: Core", "g4catalog.Quantity.help + the body"), quantity: "temperature", body: "Core", kind: "scalar", unit: "K", waiting: 0, held_from_s: null, invalid: false, withheld: null, field: false, internal: false },
  { name: "model.temperature@Shell", label: core("How hot each body is: Shell", "g4catalog.Quantity.help + the body"), quantity: "temperature", body: "Shell", kind: "scalar", unit: "K", waiting: 0, held_from_s: null, invalid: false, withheld: null, field: false, internal: false },
  { name: "model.stress@Shell", label: core("Stress: Shell", "g4catalog.Quantity.help + the body"), quantity: "stress", body: "Shell", kind: "scalar", unit: "Pa", waiting: 0, held_from_s: null, invalid: true, withheld: null, field: false, internal: false },
  { name: "engine.dose@Shell", label: core("Dose: Shell", "g4catalog.Quantity.help + the body"), quantity: "dose", body: "Shell", kind: "scalar", unit: "Gy", waiting: N, held_from_s: null, invalid: false, withheld: null, field: false, internal: false },
  { name: "engine.flux@Core", label: core("Neutron flux: Core", "g4catalog.Quantity.help + the body"), body: "Core", kind: "withheld", recorded: false, withheld: core("the engine reported no flux tally for this region, so none was recorded", "g4system.Result.withheld") },
];

const fields: unknown[] = [];

function series(name: string, maxPoints: number) {
  const sig = signals.find((s) => s.name === name);
  const v = data[name];
  if (!v || !sig) return { name, refused: { key: "result.no_signal", text: `${name} was not recorded.`, source: "app" } };
  const start = sig.waiting ?? 0;
  const t = T.slice(start);
  const vv = v.slice(start);
  const keep: number[] = [];
  if (vv.length <= maxPoints) for (let i = 0; i < vv.length; i++) keep.push(i);
  else {
    const buckets = Math.max(1, Math.floor((maxPoints - 2) / 2));
    const set = new Set([0, vv.length - 1]);
    const size = (vv.length - 2) / buckets;
    for (let b = 0; b < buckets; b++) {
      const lo = 1 + Math.floor(b * size);
      const hi = Math.min(vv.length - 1, 1 + Math.floor((b + 1) * size));
      let mn = -1;
      let mx = -1;
      for (let i = lo; i < hi; i++) {
        const x = vv[i];
        if (x === null) {
          set.add(i);
          continue;
        }
        if (mn < 0 || x < (vv[mn] as number)) mn = i;
        if (mx < 0 || x > (vv[mx] as number)) mx = i;
      }
      if (mn >= 0) set.add(mn);
      if (mx >= 0) set.add(mx);
    }
    keep.push(...[...set].sort((a, b) => a - b));
  }
  const finite = vv.filter((x): x is number => x !== null);
  return {
    name,
    t: keep.map((i) => t[i]),
    v: keep.map((i) => vv[i]),
    points: keep.length,
    of: vv.length,
    waiting: start,
    waiting_until_s: start > 0 && start < N ? T[start] : null,
    held_from_s: sig.held_from_s,
    min_at_s: finite.length ? t[vv.indexOf(Math.min(...finite))] : null,
    max_at_s: finite.length ? t[vv.indexOf(Math.max(...finite))] : null,
    noise: sig.name === "engine.power@Core" ? { sd: 6.5, from: "simulated" } : null,
    min: finite.length ? Math.min(...finite) : null,
    max: finite.length ? Math.max(...finite) : null,
  };
}

function at(name: string, t: number): number | null {
  const v = data[name];
  const i = Math.min(N - 2, Math.max(0, Math.floor(t / DT)));
  const a = v[i];
  const b = v[i + 1];
  if (a === null || b === null) return null;
  const f = Math.min(1, Math.max(0, (t - T[i]) / DT));
  return a + (b - a) * f;
}

function scene(quantity: string, time: number | undefined) {
  const t = time ?? T[N - 1];
  const bodies = [box("Core", [0.05, 0.05, 0.08], [0, 0, 0.08], "#a39e93"), box("Shell", [0.12, 0.12, 0.02], [0, 0, -0.02], "#8f969e")];
  let lo: number | null = null;
  let hi: number | null = null;
  const out = bodies.map((b) => {
    const name = `model.${quantity}@${b.name}`;
    if (!data[name]) return { ...b, tint: null };
    const fin = data[name].filter((x): x is number => x !== null);
    lo = Math.min(lo ?? Infinity, ...fin);
    hi = Math.max(hi ?? -Infinity, ...fin);
    return { ...b, tint: { signal: name, value: at(name, t), t } };
  });
  return { quantity, t, range: { min: lo, max: hi }, scene: { bodies: out, contacts: [], world: {} } };
}

const open = {
  folder: "simulated:flags",
  run_folder: null,
  title: "Simulated: every flag",
  study_type: "transient",
  record: { schema: "simulated", version: 0, saved_at: "—", study_digest: "simulated" },
  within: null,
  said: [],
  cancelled: false,
  cancelled_words: null,
  samples: N,
  t_end_s: T[N - 1],
  goals: [
    {
      goal: "g1",
      ask: "Simulated: how does a run with every flag look?",
      quantity: "temperature",
      where: ["Core"],
      unit: "K",
      limit: { source: "yours", source_words: core("your limit"), judged: { id: "yours", label: core("your limit"), compare: "max", value: 520, unit: "K", describe: core("temperature must stay below 520 K"), source: null }, shown: [], said: null },
      bodies: [{ body: "Core", signal: "model.temperature@Core", final: data["model.temperature@Core"][N - 1], max_at_s: 1800 }],
      value: data["model.temperature@Core"][N - 1],
      value_body: "Core",
      value_max: null,
      crossing: { never: false, at_s: 1010, body: "Core" },
      passed: false,
    },
  ],
  study_result: null,
  trust: {
    state: "bad",
    items: [
      { id: "noise", label: { key: "trust.noise", text: "Monte Carlo noise", source: "app" }, value: [{ quantity: "power", body: "Core", sd: 6.5 }], state: null, words: null, flagged_by: null },
      { id: "invalid", label: { key: "trust.invalid", text: "Non-finite signals", source: "app" }, value: ["model.stress@Shell"], state: "bad", words: core("Undefined/non-finite reported quantities: model.stress@Shell"), flagged_by: "g4system.Result.invalid_signals" },
      { id: "withheld", label: { key: "trust.withheld", text: "Withheld signals", source: "app" }, value: "engine.flux@Core", state: "look", words: core("engine.flux@Core withheld: the engine reported no flux tally for this region, so none was recorded"), flagged_by: "g4system.Result.withheld" },
      { id: "message", label: { key: "trust.message", text: "Messages", source: "app" }, value: null, state: null, words: core("simulated: the engine's last answer came at 1500 s; later samples hold it"), flagged_by: null },
    ],
    note: { key: "trust.note", text: "A state is given only where the core itself flags one; elsewhere the numbers stand alone.", source: "app" },
  },
  account: { notes: [], problems: [], unavailable: [] },
};

const provenance = {
  provenance: {},
  solver_settings: { integrator: "ros2", dt: DT, t_start: 0, t_end: T[N - 1] },
  materials: { bodies: {} },
  app: { commit: null, changed: null, said: "simulated: no commit" },
};

export async function simulatedCall(name: string, method: string, params: Record<string, unknown>): Promise<unknown> {
  await new Promise((r) => setTimeout(r, 30));
  if (name !== "flags") throw new Refused("no_saved_run", { key: "result.none", text: `simulated:${name} is no simulated run.`, source: "app" }, method);
  switch (method) {
    case "result.open":
      return open;
    case "result.signals":
      return { folder: "simulated:flags", samples: N, signals };
    case "result.fields":
      return { folder: "simulated:flags", fields };
    case "result.provenance":
      return provenance;
    case "result.series":
      return { series: (params.signals as string[]).map((n) => series(n, Number(params.max_points ?? 2000))), rule: { key: "result.decimation", text: "Simulated: decimated as the service does (first, last, each bucket's min and max).", source: "app" } };
    case "result.scene":
      return scene(String(params.quantity), params.time as number | undefined);
    case "result.trust":
      return open.trust;
    case "result.engine_calls":
      return { calls: [], note: { key: "result.engine_calls_note", text: "Simulated: no engine call folders.", source: "app" } };
    case "result.integrity":
      return { readable: true, app: provenance.app, study_digest: "simulated", saved_at: "—", version: 0, fields_file: null, said: [], mismatches: [], today_differs: [] };
    case "result.profile":
      throw new Refused("not_a_profile", { key: "result.not_a_profile", text: `${params.signal} is not a profile.`, source: "app" }, method);
    default:
      throw new Refused("simulated", { key: null, text: "Simulated data: nothing is written or exported.", source: "app" }, method);
  }
}
