/**
 * A part's steps as the part screen holds them (PROTOCOL.md part.steps / part.steps_preview / part.set_steps),
 * in mm. The service works every place out (copies, a cut's length right through) and OpenCASCADE
 * builds and measures the solid; what is worked out here is only the dashed outline that follows the pointer
 * until the service answers.
 */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { PartSurface, Txt } from "../../api/types";
import type { EdgeSig, Sketch } from "./sketch";

/** file: the one solid of a STEP file; it stands where its file's origin goes, its box is read; sketch: a drawing
 * pulled or turned (door P); round, bevel: chosen edges of what the steps before make (door E) */
export type Shape = "box" | "tube" | "sphere" | "file" | "sketch" | "round" | "bevel";
export type Op = "fuse" | "cut" | "common";
export type Axis = "x" | "y" | "z";
export const AXES: Axis[] = ["x", "y", "z"];

export type Pattern = { kind: "row"; along: Axis; count: number; pitch: number | null } | { kind: "ring"; count: number } | { kind: "mirror"; x: boolean; y: boolean };

export interface Step {
  id: string;
  name: string;
  shape: Shape;
  /** null: what the part starts from */
  op: Op | null;
  size: Record<string, number>;
  unit: "mm";
  position: Record<Axis, number>;
  rotation: { axis: number[]; angle: number } | null;
  through: boolean;
  pattern: Pattern | null;
  file?: { path: string; unit: string | null } | null;
  sketch?: Sketch | null;
  /** round, bevel: the picked edges, as the core gave them */
  edges?: EdgeSig[] | null;
}

export const isDrawn = (s: { shape: Shape }) => s.shape === "sketch";
export const isEdges = (s: { shape: Shape }) => s.shape === "round" || s.shape === "bevel";
/** the app's own shapes and a file's: what the stage can outline, move and size itself */
export const isSolidShape = (s: { shape: Shape }) => !isDrawn(s) && !isEdges(s);

export interface Piece {
  size: Record<string, number>;
  position: Record<Axis, number>;
  rotation: { axis: number[]; angle: number } | null;
}

export interface PreviewStep {
  id: string;
  count: number;
  pieces: Piece[];
  made: { length: boolean; position: boolean };
  size: Record<string, number>;
  position: Record<Axis, number>;
  /** from where it stands to its box's middle, mm (a file's solid; none for the app's own shapes) */
  offset?: [number, number, number];
  pitch_mm?: number;
  gap_mm?: number;
  /** a drawing cut right through: the length worked out */
  length_mm?: number | null;
}

export interface Preview {
  ok: boolean;
  refused: { code: string; step: string; text: Txt; core?: Txt | null } | null;
  steps: PreviewStep[];
  surface: PartSurface | null;
  volume_cm3: number | null;
  size_mm: number[] | null;
  single: boolean;
}

/** the kinds the strip offers: a cylinder is a tube with no bore */
export type AddKind = "box" | "cylinder" | "tube" | "sphere";

export const isCylinder = (s: Step) => s.shape === "tube" && !(s.size.inner_diameter > 0);
export const kindOf = (s: Step): AddKind | "file" | "sketch" | "round" | "bevel" => (s.shape === "tube" ? (isCylinder(s) ? "cylinder" : "tube") : s.shape);

/** full extents along x, y, z, unturned (a tube's axis is z) */
export function extents(s: { shape: Shape; size: Record<string, number> }): [number, number, number] {
  const z = s.size;
  if (!isSolidShape(s)) return [0, 0, 0];
  if (s.shape === "box" || s.shape === "file") return [z.x, z.y, z.z];
  if (s.shape === "tube") return [z.outer_diameter, z.outer_diameter, z.length];
  return [z.outer_diameter, z.outer_diameter, z.outer_diameter];
}

/** a step moved to the middle of its box (a file's solid stands off its own origin): what is measured and mirrored from */
export function centred(s: Step, seen: { steps: PreviewStep[] } | null): Step {
  const o = seen?.steps.find((x) => x.id === s.id)?.offset;
  // OpenCASCADE's box carries its tolerance in the last digits (60.0002 for a 60 mm edge)
  const round = (v: number) => Math.round(v * 1000) / 1000;
  const size = s.shape === "file" ? (Object.fromEntries(Object.entries(s.size).map(([k, v]) => [k, round(v)])) as Record<string, number>) : s.size;
  return o && o.some((v) => v) ? { ...s, size, position: { x: round(s.position.x + o[0]), y: round(s.position.y + o[1]), z: round(s.position.z + o[2]) } } : { ...s, size };
}

export const at = (p: Record<Axis, number>): [number, number, number] => [p.x, p.y, p.z];

export function turnOf(r: { axis: number[]; angle: number } | null): Quaternion {
  const q = new Quaternion();
  if (r && r.angle) q.setFromAxisAngle(new Vector3(r.axis[0], r.axis[1], r.axis[2]).normalize(), (r.angle * Math.PI) / 180);
  return q;
}

/** the axis a turn is about when it is one of x, y, z (else null): what the settings line can show */
export function axisOf(r: Step["rotation"]): { axis: Axis; angle: number } | null {
  if (!r || !r.angle) return { axis: "z", angle: 0 };
  const n = Math.hypot(...r.axis) || 1;
  const i = r.axis.findIndex((v) => Math.abs(Math.abs(v) / n - 1) < 1e-9);
  return i < 0 ? null : { axis: AXES[i], angle: Math.sign(r.axis[i]) * r.angle };
}

/** the turn that stands a shape's z on a face looking along `normal` (a study axis); none for up and down */
export function uprightTo(normal: [number, number, number]): Quaternion {
  // on a face looking along z a shape stands as it is; on any other face its z turns to the face's normal
  if (!normal[0] && !normal[1]) return new Quaternion();
  return new Quaternion().setFromUnitVectors(new Vector3(0, 0, 1), new Vector3(...normal).normalize());
}

/** where the copies stand while a step is dragged (the service's own places replace these on release) */
export function ghostCopies(s: Step, first: Step | null): { position: [number, number, number]; turn: Quaternion }[] {
  const c = at(s.position);
  const turn = turnOf(s.rotation);
  const p = s.pattern;
  if (!p || !first) return [{ position: c, turn }];
  const o = at(first.position);
  const size = extents(first);
  if (p.kind === "row") {
    const k = AXES.indexOf(p.along);
    const own = turnedExtents(s)[k];
    return Array.from({ length: p.count }, (_, i) => {
      const q = [...c] as [number, number, number];
      if (p.pitch !== null) q[k] = c[k] + i * p.pitch;
      else if (s.op === "cut") q[k] = o[k] - size[k] / 2 + (size[k] * (i + 0.5)) / p.count;
      else q[k] = o[k] - size[k] / 2 + own / 2 + ((size[k] - own) * i) / (p.count - 1);
      return { position: q, turn };
    });
  }
  if (p.kind === "ring")
    return Array.from({ length: p.count }, (_, i) => {
      const about = new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), (2 * Math.PI * i) / p.count);
      const v = new Vector3(c[0] - o[0], c[1] - o[1], c[2] - o[2]).applyQuaternion(about);
      return { position: [v.x + o[0], v.y + o[1], v.z + o[2]] as [number, number, number], turn: about.clone().multiply(turn) };
    });
  const out: { position: [number, number, number]; turn: Quaternion }[] = [];
  for (const sx of p.x ? [1, -1] : [1])
    for (const sy of p.y ? [1, -1] : [1]) {
      const m = new Matrix4().makeScale(sx, sy, 1);
      const r = new Matrix4().makeRotationFromQuaternion(turn);
      out.push({ position: [o[0] + sx * (c[0] - o[0]), o[1] + sy * (c[1] - o[1]), c[2]], turn: new Quaternion().setFromRotationMatrix(m.clone().multiply(r).multiply(m)) });
    }
  return out;
}

function turnedExtents(s: Step): [number, number, number] {
  const e = extents(s);
  if (!s.rotation?.angle) return e;
  const m = new Matrix4().makeRotationFromQuaternion(turnOf(s.rotation)).elements;
  return [0, 1, 2].map((i) => Math.abs(m[i]) * e[0] + Math.abs(m[4 + i]) * e[1] + Math.abs(m[8 + i]) * e[2]) as [number, number, number];
}

/** how far a point is from a piece's surface (inside or out), in mm: which step a picked point belongs to */
export function distanceTo(p: [number, number, number], s: { shape: Shape; size: Record<string, number> }, piece: { position: [number, number, number]; turn: Quaternion }): number {
  if (!isSolidShape(s)) return Infinity;
  const v = new Vector3(p[0] - piece.position[0], p[1] - piece.position[1], p[2] - piece.position[2]).applyQuaternion(piece.turn.clone().invert());
  if (s.shape === "box" || s.shape === "file") {
    const q = [Math.abs(v.x) - s.size.x / 2, Math.abs(v.y) - s.size.y / 2, Math.abs(v.z) - s.size.z / 2];
    const out = Math.hypot(Math.max(q[0], 0), Math.max(q[1], 0), Math.max(q[2], 0));
    return Math.abs(out + Math.min(Math.max(...q), 0));
  }
  if (s.shape === "sphere") {
    const r = v.length();
    return Math.min(Math.abs(r - s.size.outer_diameter / 2), s.size.inner_diameter > 0 ? Math.abs(r - s.size.inner_diameter / 2) : Infinity);
  }
  const r = Math.hypot(v.x, v.y);
  const q = [r - s.size.outer_diameter / 2, Math.abs(v.z) - s.size.length / 2];
  const outer = Math.abs(Math.hypot(Math.max(q[0], 0), Math.max(q[1], 0)) + Math.min(Math.max(...q), 0));
  return Math.min(outer, s.size.inner_diameter > 0 && Math.abs(v.z) <= s.size.length / 2 ? Math.abs(r - s.size.inner_diameter / 2) : Infinity);
}

let counter = 0;
export const freshId = (steps: Step[]) => {
  let id = "";
  do id = `p${++counter}`;
  while (steps.some((s) => s.id === id));
  return id;
};

/** the size a new shape starts at (the first one is a base to build on) */
export function startSize(kind: AddKind, first: boolean): Record<string, number> {
  if (kind === "box") return first ? { x: 100, y: 60, z: 8 } : { x: 20, y: 20, z: 10 };
  if (kind === "cylinder") return { outer_diameter: first ? 60 : 16, inner_diameter: 0, length: 20 };
  if (kind === "tube") return { outer_diameter: first ? 60 : 24, inner_diameter: first ? 40 : 16, length: 20 };
  return { outer_diameter: first ? 40 : 20, inner_diameter: 0 };
}
