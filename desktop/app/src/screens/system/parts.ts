/**
 * The parts as a person thinks of them, from geometry.scene's placed bodies.
 *
 * - A repeated body is ONE part: the scene lists its copies (`Pin#1` ...,
 *   `repeat_of: "Pin"`, `repeat_index`, `edit_name`) and, in
 *   `repeated_parts`, the part itself with its own position, turn and rule;
 *   the service takes `edit_name` for edit, turn, repeat and remove.
 * - A layered part is its rings `<name>_L1`, `_L2` ... (g4gen.make_layered_*).
 * - Many parts: siblings named `<stem><n>` (HeatPipe0 ... HeatPipe7) fold into
 *   one row; children sit under their mother.
 *
 * Also a mirror of g4placement's rules for the live preview of a repeat (the
 * service stays the judge: it refuses what it refuses, in its words).
 */
import type { Json, LengthUnit, SceneBody, Txt } from "../../api";

export const MOST_COPIES = 49; // g4placement.MOST: the most bodies the rules of one study may place

/** a sentence the core has of the geometry (geometry.scene `said`, add/edit `said_here`) */
export interface Said {
  kind: "refused_at_compile" | "note";
  text: Txt;
  bodies: string[];
  sticks_out?: boolean;
  means?: Txt | null;
}

/** a placed body with the fields geometry.scene gives beside the shared SceneBody */
export type PlacedBody = SceneBody & {
  repeat_of?: string | null;
  repeat_index?: number | null;
  edit_name?: string;
  own_rotation?: SceneBody["rotation"];
  instance_turn?: SceneBody["rotation"];
  said?: number[];
};

/** geometry.scene's part that states a repeat */
export interface RepeatedPart {
  name: string;
  shape: string;
  position: SceneBody["position"];
  centre_m?: [number, number, number];
  mother?: string;
  rotation: SceneBody["rotation"];
  repeat: Json;
  instances: string[];
  editable: boolean;
}

/** the scene as the system package reads it */
export interface PlacedScene {
  bodies: PlacedBody[];
  repeated_parts?: RepeatedPart[];
  said?: Said[];
}

export interface Part {
  /** what the service takes: the body's name, or the part's own (`edit_name`) for a repeated body */
  name: string;
  /** the body as it would stand once: a copy of the scene body with the part's own place */
  body: SceneBody;
  /** the copies a rule places (empty for a body written once), in the rule's order */
  copies: SceneBody[];
  rule: RepeatRule | null;
  /** what the core says of this part's place (nesting, overlap), from the scene's `said` */
  said: Said[];
}

export type RepeatRule =
  | { kind: "grid"; counts: [number, number, number]; pitch: [number, number, number] }
  | { kind: "ring"; count: number; radius: number; axis: [number, number, number] | string; start_angle?: number; face_outward?: boolean }
  | { kind: "list"; places: { pos: [number, number, number]; rotation?: Json }[] };

/** offsets (in the body's pos_unit) and the rule's own turn of every copy, as g4placement places them */
export function ruleOffsets(rule: RepeatRule): { offset: [number, number, number]; turn: { axis: [number, number, number]; angle: number } | null }[] {
  if (rule.kind === "grid") {
    const [nx, ny, nz] = rule.counts.map((n) => Math.max(1, Math.floor(n || 1)));
    const out: { offset: [number, number, number]; turn: null }[] = [];
    for (let k = 0; k < nz; k++) for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) out.push({ offset: [i * rule.pitch[0], j * rule.pitch[1], k * rule.pitch[2]], turn: null });
    return out;
  }
  if (rule.kind === "ring") {
    const { axis, sense } = principal(rule.axis);
    const [a, b] = ({ x: [1, 2], y: [2, 0], z: [0, 1] } as const)[axis];
    const unit: [number, number, number] = axis === "x" ? [1, 0, 0] : axis === "y" ? [0, 1, 0] : [0, 0, 1];
    const n = Math.max(1, Math.floor(rule.count || 1));
    return Array.from({ length: n }, (_, i) => {
      const angle = sense * ((rule.start_angle ?? 0) + (i * 360) / n);
      const r = (angle * Math.PI) / 180;
      const o: [number, number, number] = [0, 0, 0];
      o[a] = rule.radius * Math.cos(r);
      o[b] = rule.radius * Math.sin(r);
      return { offset: o, turn: rule.face_outward ? { axis: unit, angle } : null };
    });
  }
  return rule.places.map((p) => ({ offset: p.pos, turn: null }));
}

function principal(axis: [number, number, number] | string): { axis: "x" | "y" | "z"; sense: 1 | -1 } {
  if (typeof axis === "string") return { axis: (["x", "y", "z"].includes(axis) ? axis : "z") as "x" | "y" | "z", sense: 1 };
  const i = axis.findIndex((n) => n !== 0);
  return { axis: (["x", "y", "z"][Math.max(0, i)] as "x" | "y" | "z") ?? "z", sense: (axis[i] ?? 1) < 0 ? -1 : 1 };
}

export function copiesOf(rule: RepeatRule): number {
  if (rule.kind === "grid") return rule.counts.reduce((a, n) => a * Math.max(1, Math.floor(n || 1)), 1);
  if (rule.kind === "ring") return Math.max(1, Math.floor(rule.count || 1));
  return rule.places.length;
}

function asRule(j: Json): RepeatRule | null {
  if (!j || typeof j !== "object" || Array.isArray(j)) return null;
  const k = (j as Record<string, Json>).kind;
  return k === "grid" || k === "ring" || k === "list" ? (j as unknown as RepeatRule) : null;
}

/** the part a placed body belongs to: its own name, or the repeated part's */
export function partNameOf(b: PlacedBody): string {
  return b.repeat_of ?? b.described_as ?? b.name;
}

/**
 * The placed bodies folded into parts, in the scene's order. A repeated part's
 * own place, turn and rule are the service's (`repeated_parts`); only a scene
 * without them (an older service) falls back to the first copy's place.
 */
export function partsOf(scene: PlacedScene | null | undefined): Part[] {
  const bodies = scene?.bodies ?? [];
  const said = scene?.said ?? [];
  const repeated = new Map((scene?.repeated_parts ?? []).map((r) => [r.name, r]));
  const saidOf = (b: PlacedBody) => (b.said ?? []).map((i) => said[i]).filter((s): s is Said => !!s);
  const out: Part[] = [];
  const byPart = new Map<string, Part>();
  for (const b of bodies) {
    const owner = b.repeat_of ?? b.described_as;
    if (!owner) {
      out.push({ name: b.edit_name ?? b.name, body: b, copies: [], rule: null, said: saidOf(b) });
      continue;
    }
    let p = byPart.get(owner);
    if (!p) {
      const rp = repeated.get(owner);
      const rule = asRule(rp?.repeat ?? b.repeat);
      const own: SceneBody = {
        ...b,
        name: owner,
        described_as: null,
        position: rp?.position ?? b.position,
        centre_m: rp?.centre_m ?? b.centre_m,
        mother: rp?.mother ?? b.mother,
        // the copy's `rotation` is its own turn or the rule's; the part's own is `own_rotation`
        rotation: rp ? rp.rotation : (b.own_rotation ?? null),
        editable: rp ? rp.editable : b.shape === "box" || b.shape === "tube" || b.shape === "sphere",
      };
      p = { name: b.edit_name ?? owner, body: own, copies: [], rule, said: [] };
      byPart.set(owner, p);
      out.push(p);
    }
    p.copies.push(b);
    for (const s of saidOf(b)) if (!p.said.includes(s)) p.said.push(s);
  }
  for (const p of out) if (p.copies.length > 1) p.copies.sort((a, b) => ((a as PlacedBody).repeat_index ?? 0) - ((b as PlacedBody).repeat_index ?? 0));
  return out;
}

/** the worst kind among some sentences: a compile refusal outranks a note */
export function saidKind(list: Said[]): "refused_at_compile" | "note" | null {
  if (!list.length) return null;
  return list.some((s) => s.kind === "refused_at_compile") ? "refused_at_compile" : "note";
}

/** the stage ids (scene names) a part is drawn with */
export function stageIds(p: Part): string[] {
  return p.copies.length ? p.copies.map((c) => c.name) : [p.name];
}

/** bodies placed by every rule of the study but one part's */
export function copiesElsewhere(parts: Part[], except: string): number {
  return parts.filter((p) => p.name !== except).reduce((a, p) => a + p.copies.length, 0);
}

/** a bounding sphere (study m) of some bodies */
export function boundsOf(bodies: SceneBody[]): { centre: [number, number, number]; radius: number } | null {
  if (!bodies.length) return null;
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const b of bodies) {
    const e = b.extent_m ?? [0.01, 0.01, 0.01];
    const r = b.rotation ? Math.hypot(...e) : 0;
    for (let i = 0; i < 3; i++) {
      const h = r || e[i];
      lo[i] = Math.min(lo[i], b.centre_m[i] - h);
      hi[i] = Math.max(hi[i], b.centre_m[i] + h);
    }
  }
  const centre = [0, 1, 2].map((i) => (lo[i] + hi[i]) / 2) as [number, number, number];
  return { centre, radius: Math.max(0.005, Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2) };
}

/* ---------------------------------------------------------------- the list's rows */

export type Row =
  | { kind: "part"; part: Part; depth: number; hint?: string }
  | { kind: "group"; id: string; label: string; parts: Part[]; depth: number; open: boolean; layered: boolean };

const LAYER = /^(.*)_L(\d+)$/;
const SERIES = /^(.*?[^\d\s])\s?(\d+)$/;

/** how a name folds: a layered part's rings, or a numbered series */
export function stemOf(name: string): { stem: string; layered: boolean } | null {
  const l = LAYER.exec(name);
  if (l) return { stem: l[1], layered: true };
  const s = SERIES.exec(name);
  return s ? { stem: s[1], layered: false } : null;
}

/**
 * Rows for the parts list. Children under their mother; among siblings a
 * layered part's rings always fold, and a numbered series of three or more
 * folds when the study has many parts (more than `foldAbove`).
 */
export function rowsOf(parts: Part[], open: Set<string>, foldAbove = 12): Row[] {
  const names = new Set(parts.map((p) => p.name));
  const kids = new Map<string, Part[]>();
  for (const p of parts) {
    const m = p.body.mother && p.body.mother !== "World" && names.has(p.body.mother) ? p.body.mother : "World";
    if (!kids.has(m)) kids.set(m, []);
    kids.get(m)!.push(p);
  }
  const fold = parts.length > foldAbove;
  const rows: Row[] = [];
  const walk = (mother: string, depth: number) => {
    const list = kids.get(mother) ?? [];
    const groups = new Map<string, Part[]>();
    for (const p of list) {
      const s = stemOf(p.name);
      if (!s || (!s.layered && !fold)) continue;
      const key = `${s.layered ? "L" : "S"}:${s.stem}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(p);
    }
    const done = new Set<string>();
    for (const p of list) {
      const s = stemOf(p.name);
      const key = s ? `${s.layered ? "L" : "S"}:${s.stem}` : "";
      const g = key ? groups.get(key) : undefined;
      if (g && g.length >= (s!.layered ? 1 : 3)) {
        if (done.has(key)) continue;
        done.add(key);
        const id = `${mother}/${key}`;
        const isOpen = open.has(id);
        rows.push({ kind: "group", id, label: s!.stem, parts: g, depth, open: isOpen, layered: s!.layered });
        if (isOpen)
          for (const q of g) {
            rows.push({ kind: "part", part: q, depth: depth + 1 });
            walk(q.name, depth + 2);
          }
        continue;
      }
      rows.push({ kind: "part", part: p, depth });
      walk(p.name, depth + 1);
    }
  };
  walk("World", 0);
  return rows;
}

/** search: every part whose name holds the text, flat, each with where it sits */
export function searchRows(parts: Part[], q: string): Row[] {
  const s = q.trim().toLowerCase();
  return parts.filter((p) => p.name.toLowerCase().includes(s)).map((p) => ({ kind: "part" as const, part: p, depth: 0, hint: p.body.mother !== "World" ? p.body.mother : undefined }));
}

/** the first free "<word> <n>" among the names the study holds */
export function freshName(word: string, taken: Iterable<string>): string {
  const t = new Set(taken);
  for (let n = 1; ; n++) if (!t.has(`${word} ${n}`)) return `${word} ${n}`;
}

/** every name the scene holds, copies and the parts they repeat both */
export function takenNames(bodies: SceneBody[]): Set<string> {
  const s = new Set<string>();
  for (const b of bodies as PlacedBody[]) {
    s.add(b.name);
    if (b.described_as) s.add(b.described_as);
    if (b.repeat_of) s.add(b.repeat_of);
  }
  return s;
}

/** a part and everything inside it, to keep out of its own mother choices */
export function insideOf(parts: Part[], name: string): Set<string> {
  const inside = new Set([name]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const p of parts)
      if (inside.has(p.body.mother) && !inside.has(p.name)) {
        inside.add(p.name);
        grew = true;
      }
  }
  return inside;
}

export const LENGTH_UNITS: LengthUnit[] = ["mm", "cm", "m"];
