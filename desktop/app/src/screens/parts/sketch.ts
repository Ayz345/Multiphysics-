/**
 * A drawing on the part screen: shapes in a plane, in mm in
 * the plane's own u and v. What is worked out here is only what the hand needs while it draws - the pieces to draw,
 * whether the drawing is closed, crossing or has a hole outside, its area; the service hands the drawing to the
 * core's door P, which judges it again and builds it (PROTOCOL.md part.steps_preview).
 */

export type UV = [number, number];
export type V3 = [number, number, number];

export interface Plane {
  origin: V3;
  u: V3;
  v: V3;
}

export type SketchShape =
  | { kind: "path"; points: UV[]; arcs: Record<string, UV>; closed: boolean }
  | { kind: "rect"; x: number; y: number; w: number; h: number }
  | { kind: "circle"; x: number; y: number; r: number };

export type Make = { kind: "pull"; length: number; side: 1 | -1 } | { kind: "turn"; axis: "u" | "v" | { shape: number; piece: number }; angle: number };

export interface Sketch {
  plane: Plane;
  shapes: SketchShape[];
  make: Make;
}

/** an edge as the core's surface() gave it: how the core finds it again (metres, the part's frame) */
export interface EdgeSig {
  type: string;
  length: number;
  centre: V3;
  box: [number, number, number, number, number, number];
}

export const normalOf = (p: Plane): V3 => [p.u[1] * p.v[2] - p.u[2] * p.v[1], p.u[2] * p.v[0] - p.u[0] * p.v[2], p.u[0] * p.v[1] - p.u[1] * p.v[0]];

/** a point of the plane in the part's frame: u, v along the plane, w along its normal */
export function inPart(p: Plane, u: number, v: number, w = 0): V3 {
  const n = normalOf(p);
  return [0, 1, 2].map((i) => p.origin[i] + p.u[i] * u + p.v[i] * v + n[i] * w) as V3;
}

/** a point of the part's frame in the plane's u, v (and its height off it) */
export function inPlane(p: Plane, q: V3): [number, number, number] {
  const d = [0, 1, 2].map((i) => q[i] - p.origin[i]);
  const n = normalOf(p);
  const dot = (a: number[]) => a[0] * d[0] + a[1] * d[1] + a[2] * d[2];
  return [dot(p.u), dot(p.v), dot(n)];
}

/** the planes of an empty part: its ground, and the two upright ones through its origin */
export const BASE_PLANES: Record<"xy" | "xz" | "yz", Plane> = {
  xy: { origin: [0, 0, 0], u: [1, 0, 0], v: [0, 1, 0] },
  xz: { origin: [0, 0, 0], u: [1, 0, 0], v: [0, 0, 1] },
  yz: { origin: [0, 0, 0], u: [0, 1, 0], v: [0, 0, 1] },
};

/** whether a face's outward normal looks exactly along one study axis */
export const alongAxis = (normal: V3): boolean => normal.filter((x) => x !== 0).length === 1;

/** a flat face as a plane: u and v so that u x v is its outward normal. A face looking along a study axis: upright
 * faces drawn with v up. A slanted face: u level (across the slope), v up the slope. */
export function faceplane(normal: V3, centre: V3): Plane {
  if (alongAxis(normal)) {
    const i = normal.findIndex((x) => x !== 0);
    const s = normal[i] > 0 ? 1 : -1;
    if (i === 2) return { origin: centre, u: [s, 0, 0], v: [0, 1, 0] };
    if (i === 1) return { origin: centre, u: [-s, 0, 0], v: [0, 0, 1] };
    return { origin: centre, u: [0, s, 0], v: [0, 0, 1] };
  }
  const l = Math.hypot(...normal);
  const n = normal.map((x) => x / l) as V3;
  // u = z x n, level; it is not zero, since a face looking along z is taken above
  const lu = Math.hypot(n[0], n[1]);
  const u: V3 = [-n[1] / lu, n[0] / lu, 0];
  const v: V3 = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]];
  return { origin: centre, u, v };
}

/** a face of the solid from its triangles' corners (mm, the part's frame) and the way the picked triangle looks:
 * its outward unit normal (exactly along a study axis where it looks that way), the middle of its extent on the
 * plane and that extent along faceplane's u and v; null where it is not flat to a micrometre */
export function flatFace(corners: V3[][], looks: V3): { normal: V3; centre: V3; size: [number, number] } | null {
  if (!corners.length) return null;
  const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  // the triangles' cross products summed: each weighs by its area
  const sum: V3 = [0, 0, 0];
  for (const [a, b, c] of corners) {
    const p = sub(b, a);
    const q = sub(c, a);
    sum[0] += p[1] * q[2] - p[2] * q[1];
    sum[1] += p[2] * q[0] - p[0] * q[2];
    sum[2] += p[0] * q[1] - p[1] * q[0];
  }
  const l = Math.hypot(...sum);
  if (!(l > 0)) return null;
  let n = sum.map((x) => x / l) as V3;
  if (dot(n, looks) < 0) n = n.map((x) => -x) as V3;
  const first = corners[0][0];
  for (const tri of corners) for (const c of tri) if (Math.abs(dot(sub(c, first), n)) > 1e-3) return null;
  const i = n.findIndex((x) => Math.abs(x) > 1 - 1e-6);
  const normal: V3 = i >= 0 ? [0, 0, 0] : n;
  if (i >= 0) normal[i] = Math.sign(n[i]);
  const p = faceplane(normal, first);
  const lo = [Infinity, Infinity];
  const hi = [-Infinity, -Infinity];
  for (const tri of corners)
    for (const c of tri) {
      const ab = inPlane(p, c);
      for (const j of [0, 1]) {
        lo[j] = Math.min(lo[j], ab[j]);
        hi[j] = Math.max(hi[j], ab[j]);
      }
    }
  return { normal, centre: inPart(p, (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2), size: [hi[0] - lo[0], hi[1] - lo[1]] };
}

/* ---------------------------------------------------------------- pieces */

export function arcCentre(a: UV, m: UV, b: UV): UV | null {
  const d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]));
  if (Math.abs(d) < 1e-9) return null;
  const k = (p: UV) => p[0] ** 2 + p[1] ** 2;
  return [(k(a) * (m[1] - b[1]) + k(m) * (b[1] - a[1]) + k(b) * (a[1] - m[1])) / d, (k(a) * (b[0] - m[0]) + k(m) * (a[0] - b[0]) + k(b) * (m[0] - a[0])) / d];
}

/** the points of an arc from a through m to b */
export function arcPoints(a: UV, m: UV, b: UV, n = 48): UV[] {
  const c = arcCentre(a, m, b);
  if (!c) return [a, b];
  const r = Math.hypot(a[0] - c[0], a[1] - c[1]);
  const T = Math.PI * 2;
  const wrap = (x: number) => ((x % T) + T) % T;
  const f = (p: UV) => Math.atan2(p[1] - c[1], p[0] - c[0]);
  const a0 = f(a);
  const am = wrap(f(m) - a0);
  const ab = wrap(f(b) - a0);
  const sweep = am <= ab ? ab : ab - T;
  return Array.from({ length: n + 1 }, (_, i) => [c[0] + r * Math.cos(a0 + (sweep * i) / n), c[1] + r * Math.sin(a0 + (sweep * i) / n)] as UV);
}

/** a shape's pieces, each a polyline; a path's i-th piece runs from its i-th point to the next */
export function pieces(s: SketchShape): UV[][] {
  if (s.kind === "circle") return [Array.from({ length: 193 }, (_, i) => [s.x + s.r * Math.cos((i / 192) * Math.PI * 2), s.y + s.r * Math.sin((i / 192) * Math.PI * 2)] as UV)];
  if (s.kind === "rect") {
    const [a, b] = [s.w / 2, s.h / 2];
    const p: UV[] = [
      [s.x - a, s.y - b],
      [s.x + a, s.y - b],
      [s.x + a, s.y + b],
      [s.x - a, s.y + b],
    ];
    return p.map((c, i) => [c, p[(i + 1) % 4]]);
  }
  const out: UV[][] = [];
  const n = s.points.length;
  for (let i = 0; i < (s.closed ? n : n - 1); i++) {
    const a = s.points[i];
    const b = s.points[(i + 1) % n];
    const m = s.arcs[String(i)];
    out.push(m ? arcPoints(a, m, b) : [a, b]);
  }
  return out;
}

export const isStraight = (s: SketchShape, i: number) => s.kind === "rect" || (s.kind === "path" && !s.arcs[String(i)]);

const area = (p: UV[]) => {
  let t = 0;
  for (let i = 0; i < p.length; i++) {
    const a = p[i];
    const b = p[(i + 1) % p.length];
    t += a[0] * b[1] - b[0] * a[1];
  }
  return t / 2;
};

/** a closed shape's outline, counter-clockwise */
export function ring(s: SketchShape): UV[] {
  const p = pieces(s).flatMap((c) => c.slice(0, -1));
  return area(p) < 0 ? p.reverse() : p;
}
export const isClosed = (s: SketchShape) => s.kind !== "path" || s.closed;

const inside = (pt: UV, p: UV[]) => {
  let c = false;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) if (p[i][1] > pt[1] !== p[j][1] > pt[1] && pt[0] < ((p[j][0] - p[i][0]) * (pt[1] - p[i][1])) / (p[j][1] - p[i][1]) + p[i][0]) c = !c;
  return c;
};

function crossing(a: UV, b: UV, c: UV, d: UV): UV | null {
  const r = [b[0] - a[0], b[1] - a[1]];
  const s = [d[0] - c[0], d[1] - c[1]];
  const k = r[0] * s[1] - r[1] * s[0];
  if (Math.abs(k) < 1e-12) return null;
  const t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / k;
  const u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / k;
  return t > -1e-9 && t < 1 + 1e-9 && u > -1e-9 && u < 1 + 1e-9 ? [a[0] + r[0] * t, a[1] + r[1] * t] : null;
}

export type Check =
  | { state: "empty" }
  | { state: "open"; points: [UV, UV]; gap: number; shape: number }
  | { state: "crossing"; points: UV[]; two: boolean }
  | { state: "outside" | "nested"; points: UV[] }
  | { state: "sound"; outline: UV[]; holes: UV[][]; area: number; outlineShape: number };

/** what the drawing is: open, crossing, a hole outside or inside another, or sound (the largest loop is the
 * outline, the others its holes) - the hand's view; the core judges it again */
export function check(shapes: SketchShape[]): Check {
  if (!shapes.length) return { state: "empty" };
  const open = shapes.findIndex((s) => !isClosed(s));
  if (open >= 0) {
    const s = shapes[open] as Extract<SketchShape, { kind: "path" }>;
    const a = s.points[0];
    const b = s.points[s.points.length - 1];
    return { state: "open", points: [a, b], gap: Math.hypot(a[0] - b[0], a[1] - b[1]), shape: open };
  }
  const loops = shapes.map((s) => {
    const p = ring(s);
    return p.map((a, i) => [a, p[(i + 1) % p.length]] as [UV, UV]);
  });
  for (let i = 0; i < loops.length; i++)
    for (let j = i; j < loops.length; j++)
      for (let m = 0; m < loops[i].length; m++)
        for (let n = i === j ? m + 2 : 0; n < loops[j].length; n++) {
          if (i === j && m === 0 && n === loops[i].length - 1) continue;
          const k = crossing(...loops[i][m], ...loops[j][n]);
          if (k) return { state: "crossing", points: [k], two: i !== j };
        }
  const rings = shapes.map(ring);
  const outer = rings.reduce((e, p, i) => (area(p) > area(rings[e]) ? i : e), 0);
  const holes = rings.map((_, i) => i).filter((i) => i !== outer);
  for (const i of holes) {
    const s = shapes[i];
    if (!inside(rings[i][0], rings[outer])) return { state: "outside", points: [s.kind === "path" ? rings[i][0] : [s.x, s.y]] };
    for (const j of holes) if (j !== i && inside(rings[i][0], rings[j])) return { state: "nested", points: [rings[i][0]] };
  }
  return { state: "sound", outline: rings[outer], holes: holes.map((i) => rings[i]), area: area(rings[outer]) - holes.reduce((t, i) => t + area(rings[i]), 0), outlineShape: outer };
}

/** a straight piece made `length` long: what lies beyond its middle moves with its far end, the shape keeps */
export function stretch(s: Extract<SketchShape, { kind: "path" }>, i: number, length: number): Extract<SketchShape, { kind: "path" }> {
  const a = s.points[i];
  const b = s.points[(i + 1) % s.points.length];
  const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
  if (!(length > 0) || l < 1e-9) return s;
  const d = [(b[0] - a[0]) / l, (b[1] - a[1]) / l];
  const mid = ((a[0] + b[0]) * d[0] + (a[1] + b[1]) * d[1]) / 2;
  const go = (c: UV): UV => (c[0] * d[0] + c[1] * d[1] > mid ? [c[0] + d[0] * (length - l), c[1] + d[1] * (length - l)] : c);
  return { ...s, points: s.points.map(go), arcs: Object.fromEntries(Object.entries(s.arcs).map(([k, p]) => [k, go(p)])) };
}

/** the axis a turn goes about, in the plane: a point and a unit direction */
export function axisOf(sk: Sketch): { at: UV; dir: UV } | null {
  if (sk.make.kind !== "turn") return null;
  const a = sk.make.axis;
  if (a === "u") return { at: [0, 0], dir: [1, 0] };
  if (a === "v") return { at: [0, 0], dir: [0, 1] };
  const s = sk.shapes[a.shape];
  const p = s ? pieces(s)[a.piece] : null;
  if (!p) return null;
  const q = p[p.length - 1];
  const l = Math.hypot(q[0] - p[0][0], q[1] - p[0][1]) || 1;
  return { at: p[0], dir: [(q[0] - p[0][0]) / l, (q[1] - p[0][1]) / l] };
}

/** the straight pieces a turn may go about: [shape, piece] */
export function straightPieces(shapes: SketchShape[]): [number, number][] {
  const out: [number, number][] = [];
  shapes.forEach((s, i) => {
    if (s.kind === "circle") return;
    pieces(s).forEach((_, j) => isStraight(s, j) && out.push([i, j]));
  });
  return out;
}

/** a turned profile on both sides of its axis: the hand's view (the core refuses it in its own words) */
export function acrossAxis(sk: Sketch): boolean {
  const ax = axisOf(sk);
  const c = check(sk.shapes);
  if (!ax || c.state !== "sound") return false;
  const side = (p: UV) => (p[0] - ax.at[0]) * ax.dir[1] - (p[1] - ax.at[1]) * ax.dir[0];
  const all = c.outline.map(side);
  return Math.min(...all) < -1e-6 && Math.max(...all) > 1e-6;
}

/** the middle of the outline, for the pull's arrow */
export function middleOf(outline: UV[]): UV {
  return [outline.reduce((t, c) => t + c[0], 0) / outline.length, outline.reduce((t, c) => t + c[1], 0) / outline.length];
}
