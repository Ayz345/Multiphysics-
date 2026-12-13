import type { PartSurface, SceneBody } from "../api/types";
import { materialTone } from "./materialTone";

export type StageMode = "home" | "void" | "parts";

/**
 * A body as the stage draws it: metres, three.js axes (y up).
 * Study axes map as: study x -> x, study y -> -z, study z -> y (height / tube axis is up).
 */
export interface StageBody {
  id: string;
  name: string;
  shape: "box" | "tube" | "sphere" | "mesh";
  /** a part from a file (shape "mesh"): its triangles in stage axes, about the centre of its box */
  mesh?: { positions: Float32Array; index: Uint32Array } | null;
  /** box half extents in stage axes (a mesh's: of its box) */
  hx: number;
  hy: number;
  hz: number;
  /** tube and sphere radii; tube half length along y */
  rmax: number;
  rmin: number;
  hh: number;
  pos: [number, number, number];
  /** rotation in stage axes (axis, radians) */
  rot?: { axis: [number, number, number]; angle: number } | null;
  /** solid (material chosen) instead of glass */
  filled: boolean;
  color?: string | null;
  /** the part being added right now */
  draft?: boolean;
  /** waiting for the person's answer: drawn as edges only, no glass body (its size is a placeholder) */
  outline?: boolean;
}

export interface DimensionItem {
  key: string; // x | y | z | outer_diameter | inner_diameter | length
  text: string; // as typed, e.g. "200"
  unit: string;
  active: boolean;
}

export interface DimensionSpec {
  bodyId: string;
  items: DimensionItem[];
}

/** study (x, y, z) metres -> stage axes */
export function toStage(v: [number, number, number]): [number, number, number] {
  return [v[0], v[2], -v[1]];
}

/** stage axes -> study (x, y, z) */
export function toStudy(v: [number, number, number]): [number, number, number] {
  return [v[0], -v[2], v[1]];
}

const MIN = 0.0001; // keep geometry valid while a field is empty

/**
 * geometry.scene body -> stage body. `size_m` carries full lengths/diameters in
 * metres; `override` lets a screen preview typed sizes before they are sent.
 */
export function stageBodyFromScene(b: SceneBody, opts: { id?: string; draft?: boolean; outline?: boolean; sizeM?: Record<string, number>; centreM?: [number, number, number] } = {}): StageBody | null {
  const shape = b.shape;
  if (shape !== "box" && shape !== "tube" && shape !== "sphere") return null;
  const s = opts.sizeM ?? b.size_m ?? {};
  const pos = toStage(opts.centreM ?? b.centre_m ?? [0, 0, 0]);
  const half = (n: number | undefined) => Math.max(MIN, (Number.isFinite(n) ? (n as number) : 0) / 2);
  const rot = b.rotation && Array.isArray(b.rotation.axis) ? { axis: toStage(b.rotation.axis as [number, number, number]), angle: (b.rotation.angle * Math.PI) / 180 } : null;
  const base = {
    id: opts.id ?? b.name,
    name: b.name,
    shape,
    hx: 0,
    hy: 0,
    hz: 0,
    rmax: 0,
    rmin: 0,
    hh: 0,
    pos,
    rot,
    filled: !!b.filled,
    color: materialTone(b.colour),
    draft: !!opts.draft,
    outline: opts.outline ?? !!b.waiting,
  } as StageBody;
  if (shape === "box") return { ...base, hx: half(s.x), hy: half(s.z), hz: half(s.y) };
  const rmax = half(s.outer_diameter);
  const rmin = bore(half(s.inner_diameter), rmax);
  if (shape === "tube") return { ...base, rmax, rmin, hh: half(s.length) };
  return { ...base, rmax, rmin };
}

/** v turned by angle (radians) about a unit axis (Rodrigues) */
function turned(v: [number, number, number], axis: [number, number, number], angle: number): [number, number, number] {
  const n = Math.hypot(...axis) || 1;
  const k = axis.map((a) => a / n) as [number, number, number];
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  const dot = k[0] * v[0] + k[1] * v[1] + k[2] * v[2];
  const cross: [number, number, number] = [k[1] * v[2] - k[2] * v[1], k[2] * v[0] - k[0] * v[2], k[0] * v[1] - k[1] * v[0]];
  return [0, 1, 2].map((i) => v[i] * c + cross[i] * s + k[i] * dot * (1 - c)) as [number, number, number];
}

/**
 * A part from a file (geometry.scene shape "cad") with its triangles (geometry.part_surface): drawn as a mesh
 * whose box stands for it wherever the stage needs a size (framing, nesting). The surface is in the part's own
 * frame, its file's origin at 0; the body's centre_m is where that origin goes and its rotation turns it there,
 * as every reader places a CAD part (g4cad.placement). The mesh is moved to its box's centre, and that centre
 * placed (turned) about the origin, so the stage's own placement (pos, then the same turn) lands it right.
 */
/** one surface's triangles in stage axes, about its box's centre: made once, so the stage sees the same mesh */
const built = new WeakMap<PartSurface, { mesh: { positions: Float32Array; index: Uint32Array }; mid: [number, number, number]; half: [number, number, number] }>();

function stageMesh(surface: PartSurface) {
  const got = built.get(surface);
  if (got) return got;
  const pts = surface.points.map((p) => toStage(p));
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const p of pts)
    for (let i = 0; i < 3; i++) {
      lo[i] = Math.min(lo[i], p[i]);
      hi[i] = Math.max(hi[i], p[i]);
    }
  const mid = [0, 1, 2].map((i) => (lo[i] + hi[i]) / 2) as [number, number, number];
  const positions = new Float32Array(pts.length * 3);
  pts.forEach((p, j) => {
    for (let i = 0; i < 3; i++) positions[j * 3 + i] = p[i] - mid[i];
  });
  const index = new Uint32Array(surface.triangles.length * 3);
  surface.triangles.forEach((t, j) => index.set(t, j * 3));
  const half = [0, 1, 2].map((i) => Math.max(MIN, (hi[i] - lo[i]) / 2)) as [number, number, number];
  const made = { mesh: { positions, index }, mid, half };
  built.set(surface, made);
  return made;
}

export function stageBodyFromPart(b: SceneBody, surface: PartSurface, opts: { id?: string } = {}): StageBody | null {
  if (b.shape !== "cad" || !surface.points.length || !surface.triangles.length) return null;
  const { mesh, mid, half } = stageMesh(surface);
  const origin = toStage(b.centre_m ?? [0, 0, 0]);
  const rot = b.rotation && Array.isArray(b.rotation.axis) ? { axis: toStage(b.rotation.axis as [number, number, number]), angle: (b.rotation.angle * Math.PI) / 180 } : null;
  const off = rot ? turned(mid, rot.axis, rot.angle) : mid;
  return {
    id: opts.id ?? b.name,
    name: b.name,
    shape: "mesh",
    mesh,
    hx: half[0],
    hy: half[1],
    hz: half[2],
    rmax: 0,
    rmin: 0,
    hh: 0,
    pos: [origin[0] + off[0], origin[1] + off[1], origin[2] + off[2]],
    rot,
    filled: !!b.filled,
    color: materialTone(b.colour),
    draft: false,
    outline: !!b.waiting,
  };
}

/** An impossible bore (inner >= outer) is drawn solid while the refusal explains it. */
function bore(rmin: number, rmax: number) {
  return rmin > MIN && rmin < rmax * 0.995 ? rmin : 0;
}
