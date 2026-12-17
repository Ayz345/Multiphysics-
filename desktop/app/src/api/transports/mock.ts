/**
 * In-memory stand-in for the service (?api=mock). It speaks the real protocol
 * for the methods Home, A1 and A2 use, with cards shaped as the service sends
 * them, so screens behave the same on either. Beyond A2 it serves a few plain
 * cards for the generic renderer; any other method answers as the service
 * once did (./examples.ts: catalog.quantity_names, result.*, model.* ...). Dev controls:
 *   ?latency=1200   delay every call (ms)
 *   ?fail=flow.get  that method always fails (a ServiceError)
 *   window.__mock.failNext("flow.answer")
 */
import { Refused, ServiceError, type Card, type Flow, type Json, type LengthUnit, type SceneBody, type Txt } from "../types";
import type { Transport } from "../transport";
import { exampleResult } from "./examples";

const T = (key: string, text: string): Txt => ({ key, text, source: "app" });
const S = (text: string): Txt => ({ key: null, text, source: "study" });
const M_PER: Record<LengthUnit, number> = { mm: 0.001, cm: 0.01, m: 1 };

interface Study {
  ask: string | null;
  title: string;
  bodies: SceneBody[];
  answered: Set<string>;
  path: string | null;
}

function q(): URLSearchParams {
  try {
    return new URLSearchParams(location.search);
  } catch {
    return new URLSearchParams();
  }
}

function refuse(code: string, key: string, text: string): never {
  throw new Refused(code, T(key, text), code);
}

function sizeM(shape: string, size: Record<string, number>, unit: LengthUnit) {
  const k = M_PER[unit];
  const out: Record<string, number> = {};
  for (const [a, v] of Object.entries(size)) out[a] = v * k;
  let extent: [number, number, number];
  if (shape === "box") extent = [out.x / 2, out.y / 2, out.z / 2];
  else if (shape === "tube") extent = [out.outer_diameter / 2, out.outer_diameter / 2, out.length / 2];
  else extent = [out.outer_diameter / 2, out.outer_diameter / 2, out.outer_diameter / 2];
  return { size_m: out, extent_m: extent };
}

function checkSize(shape: string, size: Record<string, unknown>): Record<string, number> {
  const keys = shape === "box" ? ["x", "y", "z"] : shape === "tube" ? ["outer_diameter", "inner_diameter", "length"] : ["outer_diameter", "inner_diameter"];
  const out: Record<string, number> = {};
  for (const k of keys) {
    const raw = size[k] ?? (k === "inner_diameter" ? 0 : undefined);
    if (raw === undefined || raw === null) refuse("bad_size", "geometry.size.missing", `${k.replace("_", " ")}: no value given.`);
    const n = Number(raw);
    if (!Number.isFinite(n)) refuse("bad_size", "geometry.size.not_a_number", `${k.replace("_", " ")}: '${raw}' is not a number.`);
    if (k === "inner_diameter") {
      if (n < 0) refuse("bad_size", "geometry.size.inner_below_zero", "The inner diameter cannot be below 0.");
    } else if (!(n > 0)) refuse("bad_size", "geometry.size.not_above_zero", `${k.replace("_", " ")} must be above 0.`);
    out[k] = n;
  }
  if (shape !== "box" && out.inner_diameter >= out.outer_diameter)
    refuse("bad_size", "geometry.size.inner_not_smaller", "The inner diameter must be smaller than the outer one.");
  return out;
}

class MockService {
  private s: Study = { ask: null, title: "", bodies: [], answered: new Set(), path: null };
  private latency = Number(q().get("latency") ?? 60);
  private always = new Set(q().getAll("fail"));
  private once = new Set<string>();

  failNext(method: string) {
    this.once.add(method);
  }

  async call(method: string, p: Record<string, unknown> = {}): Promise<unknown> {
    await new Promise((r) => setTimeout(r, this.latency));
    if (this.always.has(method) || this.once.has(method)) {
      this.once.delete(method);
      throw new ServiceError(`No reply to ${method}() (mock failure).`, method);
    }
    const s = this.s;
    switch (method) {
      case "service.hello":
        return { service: "mock", version: "0", protocol: "mpservice/1", core: "-", python: "-", bytecode: false, probes: "none" };
      case "text.table":
        return { texts: {} };
      case "study.new":
        this.s = { ask: null, title: "", bodies: [], answered: new Set(), path: null };
        return { flow: this.flow() };
      case "study.open_copy":
        return this.call("study.open", { ...p, copy: true });
      case "catalog.examples":
        return {
          examples: [
            { path: "C:/examples/17_pressure_vessel.json", file: "17_pressure_vessel.json", group: "studies", title: "Pressure vessel, 40 years", study_type: "lifetime", bodies: 2, goals: 1, engines: [], description: { key: null, text: "A thick-walled vessel under pressure and heat for 40 years.", source: "core" }, first_ask: "Will this vessel last 40 years?" },
            { path: "C:/examples/03_fuel_rod.json", file: "03_fuel_rod.json", group: "studies", title: "Fuel rod in a reactor channel", study_type: "transient", bodies: 3, goals: 2, engines: [], description: { key: null, text: "Pellet, gap and cladding heating up after a power step.", source: "core" }, first_ask: "Does the fuel go over 800 °C?" },
            { path: "C:/examples/krusty_free_run_study.json", file: "krusty_free_run_study.json", group: "examples", title: "KRUSTY's 15-cent free run on one clock", study_type: "transient", bodies: 49, goals: 1, engines: [], description: null, first_ask: null },
            { path: "C:/examples/09_wind_farm.json", file: "09_wind_farm.json", group: "studies", title: "Wind farm at 4 diameters", study_type: "transient", bodies: 5, goals: 1, engines: [], description: null, first_ask: null },
            { path: "C:/examples/21_lifetime_farm.json", file: "21_lifetime_farm.json", group: "studies", title: "Wind farm: how long do the blades last", study_type: "lifetime", bodies: 5, goals: 1, engines: [], description: null, first_ask: null },
          ],
          open_with: null,
        };
      case "study.open": {
        this.s = { ask: "Will the pressure vessel last 40 years?", title: "Will the pressure vessel last 40 years?", bodies: [], answered: new Set(["A1.sentence"]), path: String(p.path) };
        this.add({ shape: "tube", name: "Shell", size: { outer_diameter: 120, inner_diameter: 112, length: 180 }, unit: "cm" });
        this.add({ shape: "sphere", name: "Head", size: { outer_diameter: 120, inner_diameter: 112 }, unit: "cm", position: { x: 0, y: 0, z: 90 }, pos_unit: "cm" });
        const copy = !!p.copy;
        const file = { path: copy ? null : String(p.path), has_path: !copy, writable: !copy && !String(p.path).includes("examples"), not_writable_because: null, copy_of: copy ? String(p.path) : null, opened_as_copy: copy, copy_words: copy ? T("file.copy", "Opened as a copy: it has no file until you save it somewhere.") : null };
        this.s.path = file.path;
        return { path: file.path, file, flow: this.flow() };
      }
      case "study.save":
        s.path = String(p.path);
        return { path: s.path, folder_made: false, file: { path: s.path, has_path: true, writable: true, not_writable_because: null, copy_of: null, opened_as_copy: false, copy_words: null } };
      case "study.get":
        return { study: { title: s.title }, path: s.path, resolved: false };
      case "study.set_title":
        s.title = String(p.title);
        return { flow: this.flow() };
      case "study.sentence":
        return { sentence: this.flow().sentence, title: s.title };
      case "flow.get":
        return this.flow();
      case "flow.answer":
        return this.answer(String(p.card), p.value as Json, !!p.accept);
      case "geometry.scene":
        return this.scene();
      case "geometry.add_body":
        return { name: this.add(p), flow: this.flow() };
      case "geometry.edit_body":
        return { name: this.edit(String(p.name), (p.changes ?? {}) as Record<string, unknown>), flow: this.flow() };
      case "geometry.remove_body": {
        const i = s.bodies.findIndex((b) => b.name === p.name);
        if (i < 0) refuse("not_a_body", "error.not_a_body", `'${p.name}' is not a part of this system.`);
        s.bodies.splice(i, 1);
        return { removed: [p.name], flow: this.flow() };
      }
      case "run.list":
        return { root: "C:/Users/me/Documents/Multiphysics/runs", runs: q().get("runs") === "demo" ? demoRuns() : [], disk: null };
      /* Home (screens/start): the shapes the service is adding (study.peek, run.list's ask and
         headline, catalog.examples' scene), so Home can be seen with them before they land */
      case "run.status": {
        const r = demoRuns().find((x) => x.folder === p.folder);
        if (!r) throw new ServiceError(`No run in ${String(p.folder)}.`, method);
        return r;
      }
      case "run.scene": {
        const r = demoRuns().find((x) => x.folder === p.folder);
        if (!r) refuse("no_snapshot", "run.no_snapshot", "This run has no snapshot of its study.");
        return r.state === "done"
          ? { folder: `${r.folder}/saved`, quantity: "temperature", t: 3600, range: { min: 293.15, max: 685.4 }, tinted: true, scene: { bodies: demoBlock(true) } }
          : { tinted: false, study_file: `${r.folder}/study.json`, scene: { bodies: demoVessel() } };
      }
      case "study.peek":
        return {
          studies: ((p.paths ?? []) as string[]).map((path) => {
            const gone = /gone|missing/i.test(path);
            const vessel = /vessel/i.test(path);
            const block = /block/i.test(path);
            const bodies = vessel ? demoVessel() : block ? demoBlock(false) : [];
            return gone
              ? { path, exists: false, ask: null, kind: null, station: null, modified: null, draft: false, bodies: 0, scene: null }
              : { path, exists: true, ask: null, kind: vessel ? T("study_type.lifetime", "When does it fail?") : null, station: vessel ? "question" : block ? "model" : "system", modified: null, draft: /studies/i.test(path), bodies: bodies.length, scene: bodies.length ? { study_file: path, tinted: false, quantity: null, scene: { bodies } } : null };
          }),
        };
      case "catalog.example_scene": {
        const path = String(p.path);
        const bodies = /vessel/i.test(path) ? demoVessel() : /fuel/i.test(path) ? demoRod() : /farm/i.test(path) ? demoFarm() : /krusty/i.test(path) ? demoReactor() : [];
        return { path, scene: bodies.length ? { study_file: path, tinted: false, quantity: null, scene: { bodies } } : null, error: null };
      }
      case "catalog.study_types":
        return {
          families: [
            {
              id: "time",
              label: T("study_family.time", "Over time"),
              types: [
                { id: "transient", label: T("study_type.transient", "What happens over time") },
                { id: "lifetime", label: T("study_type.lifetime", "When does it fail?") },
                { id: "map", label: T("study_type.map", "Across a range") },
              ],
            },
          ],
        };
      default:
        // everything else as the service answered it once (protocol/fixtures/examples)
        return exampleResult(method).catch(() => {
          throw new ServiceError(`The mock does not offer ${method}.`, method, -32601);
        });
    }
  }

  private add(p: Record<string, unknown>): string {
    const shape = String(p.shape);
    if (!["box", "tube", "sphere"].includes(shape)) refuse("bad_shape", "geometry.layers.shape", `${shape}: not a shape here.`);
    const unit = (String(p.unit ?? "cm") as LengthUnit) || "cm";
    const size = checkSize(shape, (p.size ?? {}) as Record<string, unknown>);
    let name = typeof p.name === "string" && p.name.trim() ? p.name.trim() : "";
    if (!name) {
      let n = this.s.bodies.length + 1;
      while (this.s.bodies.some((b) => b.name === `Body ${n}`)) n++;
      name = `Body ${n}`;
    }
    if (this.s.bodies.some((b) => b.name === name)) refuse("bad_name", "geometry.name.taken", `${name} is taken.`);
    const pos = (p.position ?? { x: 0, y: 0, z: 0 }) as { x: number; y: number; z: number };
    const pu = (String(p.pos_unit ?? unit) as LengthUnit) || unit;
    const b: SceneBody = {
      name,
      described_as: null,
      shape,
      unit,
      size,
      ...sizeM(shape, size, unit),
      position: { x: +pos.x || 0, y: +pos.y || 0, z: +pos.z || 0, unit: pu },
      centre_m: [(+pos.x || 0) * M_PER[pu], (+pos.y || 0) * M_PER[pu], (+pos.z || 0) * M_PER[pu]],
      mother: String(p.mother ?? "World"),
      rotation: null,
      repeat: null,
      filled: false,
      matter: null,
      colour: null,
      editable: true,
    } as SceneBody;
    this.s.bodies.push(b);
    return name;
  }

  private edit(name: string, c: Record<string, unknown>): string {
    const b = this.s.bodies.find((x) => x.name === name);
    if (!b) refuse("not_a_body", "error.not_a_body", `'${name}' is not a part of this system.`);
    if (typeof c.name === "string") {
      const nn = c.name.trim();
      if (!nn) refuse("bad_name", "geometry.name.missing", "A part needs a name.");
      if (nn !== name && this.s.bodies.some((x) => x.name === nn)) refuse("bad_name", "geometry.name.taken", `${nn} is taken.`);
      for (const o of this.s.bodies) if (o.mother === name) o.mother = nn;
      b.name = nn;
    }
    if (c.unit || c.size) {
      const unit = (c.unit as LengthUnit) ?? b.unit;
      const size = checkSize(String(b.shape), { ...(b.size ?? {}), ...((c.size ?? {}) as object) });
      Object.assign(b, { unit, size, ...sizeM(String(b.shape), size, unit) });
    }
    if (c.position) {
      const pu = (c.pos_unit as LengthUnit) ?? b.position.unit;
      const pos = c.position as { x: number; y: number; z: number };
      for (const ax of ["x", "y", "z"] as const) if (!Number.isFinite(Number(pos[ax]))) refuse("bad_position", "geometry.pos.not_a_number", `${ax}: '${pos[ax]}' is not a number.`);
      b.position = { x: +pos.x, y: +pos.y, z: +pos.z, unit: pu };
      b.centre_m = [pos.x * M_PER[pu], pos.y * M_PER[pu], pos.z * M_PER[pu]];
    }
    if (typeof c.mother === "string") b.mother = c.mother;
    return b.name;
  }

  private scene() {
    return { bodies: structuredClone(this.s.bodies), contacts: [], world: { half_x: 1, half_y: 1, half_z: 1, unit: "m" }, stated_interfaces: [] };
  }

  private answer(card: string, value: Json, accept: boolean): unknown {
    const s = this.s;
    const f = this.flow();
    const c = f.cards.find((x) => x.id === card);
    if (!c) throw new ServiceError(`There is no card '${card}' in the flow now.`, "flow.answer", -32000);
    if (card === "A1.sentence") {
      s.ask = typeof value === "string" ? value.trim() : "";
      s.title = (s.ask || "Untitled study").slice(0, 60);
    }
    if (card.startsWith("A3.matter:") && !accept) {
      const body = s.bodies.find((b) => b.name === c.body);
      if (body) {
        body.filled = (value as { source?: string } | null)?.source !== "empty";
        body.colour = body.filled ? "#8f9aa6" : null;
      }
    }
    s.answered.add(card);
    return { flow: this.flow() };
  }

  flow(): Flow {
    const s = this.s;
    const cards: Card[] = [];
    const base = { refusal: null, read_only: false };
    cards.push({
      ...base,
      id: "A1.sentence",
      station: "system",
      kind: "text",
      prompt: T("A1.prompt", "What do you want to find out?"),
      why: T("A1.why", "This sentence stays at the top to the end; the answer is given to it."),
      options: null,
      default: "",
      writes: "goals[0].ask; title",
      required: false,
      answered: s.answered.has("A1.sentence"),
      value: s.ask,
      title: s.title,
      examples: [T("A1.example.1", "Does the fuel go over 800 °C?"), T("A1.example.2", "Will this vessel last 40 years?")],
    });
    cards.push({
      ...base,
      id: "A2.parts",
      station: "system",
      kind: "bodies",
      prompt: T("A2.prompt", "What parts is it made of?"),
      why: T("A2.why", "Everything else is asked about these parts."),
      options: [
        { id: "box", label: T("A2.shape.box", "Box"), available: true, note: null },
        { id: "tube", label: T("A2.shape.tube", "Cylinder / tube"), available: true, note: null },
        { id: "sphere", label: T("A2.shape.sphere", "Sphere"), available: true, note: null },
        { id: "layered", label: T("A2.shape.layered", "Layered"), available: true, note: null },
        { id: "file", label: T("A2.shape.file", "From a file"), available: false, note: T("A2.shape.file.not_here", "Importing a CAD or mesh file is not offered by this service yet.") },
      ],
      default: null,
      writes: "model.geometry.volumes",
      required: false,
      answered: s.bodies.length > 0,
      value: s.bodies.map((b) => b.name),
      scene: this.scene() as never,
      refusal: null,
    });
    for (const b of s.bodies) {
      cards.push({
        ...base,
        id: `A3.matter:${b.name}`,
        station: "system",
        kind: "material",
        prompt: T("A3.prompt", `What is ${b.name} made of?`),
        why: T("A3.why", "What fills a part decides its properties: density, heat capacity, conductivity."),
        options: [
          { id: "library", label: T("A3.option.library", "From the library") },
          { id: "mine", label: T("A3.option.mine", "From my materials") },
          { id: "custom", label: T("A3.option.custom", "Define it myself") },
          { id: "empty", label: T("A3.option.empty", "Empty") },
        ],
        default: { source: "library" },
        writes: `model.regions[${b.name}].mixture`,
        required: false,
        answered: s.answered.has(`A3.matter:${b.name}`),
        value: null,
        body: b.name,
      });
    }
    if (s.bodies.length)
      cards.push({
        ...base,
        id: "A4.start_temperature",
        station: "system",
        kind: "number_unit",
        prompt: T("A4.prompt", "What temperature does it start at?"),
        why: T("A4.why", "Every part starts here; the model works out what happens next."),
        options: { units: ["C", "K"], per_body: T("A4.per_body", "Different for each part"), bodies: s.bodies.map((b) => b.name) },
        default: { value: 20, unit: "C" },
        writes: "model.regions[*].temperature (K)",
        required: false,
        answered: s.answered.has("A4.start_temperature"),
        value: { value: 293.15, unit: "K", celsius: 20 },
      });
    cards.push({
      ...base,
      id: "B4.duration",
      station: "question",
      kind: "duration",
      prompt: T("B4.prompt", "How long shall we watch it?"),
      why: T("B4.why", "The time the system lives through in the run."),
      options: { units: ["s", "min", "h", "day", "year"] },
      default: { value: 1, unit: "h" },
      writes: "schedule.t_end",
      required: false,
      answered: s.answered.has("B4.duration"),
      value: { seconds: 3600, value: 1, unit: "h" },
    });
    const ids = cards.map((c) => c.id);
    const sentence = [
      ...(s.ask !== null ? [{ card: "A1.sentence", label: S(s.ask || "Untitled study") }] : []),
      ...s.bodies.map((b) => ({ card: "A2.parts", label: S(b.name) })),
    ];
    const current = cards.find((c) => !c.answered)?.id ?? null;
    return {
      stations: [
        { id: "system", letter: "A", label: T("station.system", "The system"), cards: ids.filter((i) => i.startsWith("A")) },
        { id: "question", letter: "B", label: T("station.question", "The question"), cards: ids.filter((i) => i.startsWith("B")) },
        { id: "model", letter: "C", label: T("station.model", "The model"), cards: [] },
      ],
      cards,
      current,
      sentence,
      resolved: false,
      title: s.title,
      study_type: "transient",
      said_on_load: [],
    };
  }
}

/* ---------------- Home's demo runs (?runs=demo): one live, one finished with its answer */

function demoBody(name: string, shape: string, size_m: Record<string, number>, centre_m: [number, number, number], colour: string | null, tint?: number): SceneBody {
  return {
    name,
    described_as: null,
    shape,
    unit: "cm",
    size: null,
    size_m,
    extent_m: null,
    position: { x: centre_m[0] * 100, y: centre_m[1] * 100, z: centre_m[2] * 100, unit: "cm" },
    centre_m,
    mother: "World",
    rotation: null,
    repeat: null,
    filled: !!colour,
    matter: null,
    colour,
    editable: true,
    ...(tint !== undefined ? { tint: { signal: `model.temperature@${name}`, value: tint, t: 3600 } } : {}),
  } as SceneBody;
}

function demoBlock(tinted: boolean): SceneBody[] {
  return [
    demoBody("Block", "box", { x: 0.1, y: 0.1, z: 0.1 }, [0, 0, 0.05], "#8f9aa6", tinted ? 685.4 : undefined),
    demoBody("Plate", "box", { x: 0.24, y: 0.24, z: 0.02 }, [0, 0, -0.01], "#9c755f", tinted ? 512.0 : undefined),
    demoBody("Heater", "tube", { outer_diameter: 0.03, inner_diameter: 0, length: 0.12 }, [0.09, 0, 0.06], "#bab0ac", tinted ? 640.2 : undefined),
  ];
}

function demoVessel(): SceneBody[] {
  return [
    demoBody("Shell", "tube", { outer_diameter: 1.2, inner_diameter: 1.12, length: 1.8 }, [0, 0, 0], "#9c755f"),
    demoBody("Head", "sphere", { outer_diameter: 1.2, inner_diameter: 1.12 }, [0, 0, 0.9], "#9c755f"),
  ];
}

function demoRod(): SceneBody[] {
  return [
    demoBody("Fuel", "tube", { outer_diameter: 0.0082, inner_diameter: 0, length: 0.0126 }, [0, 0, 0], "#b07aa1"),
    demoBody("Clad", "tube", { outer_diameter: 0.0096, inner_diameter: 0.0082, length: 0.0126 }, [0, 0, 0], "#ff9da7"),
  ];
}

function demoFarm(): SceneBody[] {
  return [0, 1, 2, 3, 4].map((i) => demoBody(`T${i + 1}`, "box", { x: 4, y: 4, z: 4 }, [480 * i, 0, 0], "#bab0ac"));
}

/** a core ring with eight rods through it (the mock's own, shaped like the shipped reactor example) */
function demoReactor(): SceneBody[] {
  const out = [demoBody("Fuel", "tube", { outer_diameter: 0.11, inner_diameter: 0.04, length: 0.25 }, [0, 0, 0], "#9c755f")];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2;
    out.push(demoBody(`Pipe${i}`, "tube", { outer_diameter: 0.0127, inner_diameter: 0, length: 0.6 }, [0.0517 * Math.cos(a), 0.0517 * Math.sin(a), 0.1], "#edc948"));
  }
  return out;
}

const demoStarted =new Date(Date.now() - 4 * 60 * 1000).toISOString();
function demoRuns() {
  return [
    {
      state: "running",
      folder: "C:/Users/me/Documents/Multiphysics/runs/20261129-150201-vessel-forty-years",
      title: "Pressure vessel, forty years",
      ask: "Will the pressure vessel last 40 years?",
      study_type: "lifetime",
      started: demoStarted,
      heartbeat: new Date().toISOString(),
      runs_done: 3,
      runs_total: 8,
      headline: null,
    },
    {
      state: "done",
      folder: "C:/Users/me/Documents/Multiphysics/runs/20261129-141107-block-heater",
      title: "Block on a heater",
      ask: "How hot does the block get in an hour?",
      study_type: "transient",
      started: new Date(Date.now() - 52 * 60 * 1000).toISOString(),
      finished: new Date(Date.now() - 49 * 60 * 1000).toISOString(),
      runs_done: 1,
      runs_total: 1,
      headline: { goal: "g1", describe: S("temperature [K] in Block - temperature must stay below 773.15 K"), value: 685.4, unit: "K", passed: true, body: "Block" },
    },
  ];
}

export const mockService = new MockService();

declare global {
  interface Window {
    __mock?: MockService;
  }
}
if (typeof window !== "undefined") window.__mock = mockService;

export function mockTransport(): Transport {
  return {
    kind: "mock",
    call: (m, p) => mockService.call(m, p ?? {}),
    onLog: () => () => {},
    onRestart: () => () => {},
    draftsDir: async () => null,
    pickOpen: async () => "C:/Users/me/Documents/Multiphysics/studies/vessel.json",
    pickSave: async (s) => s,
    pickFolder: async (s) => s ?? null,
  };
}
