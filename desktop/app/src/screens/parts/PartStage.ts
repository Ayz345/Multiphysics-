/**
 * The part screen's stage: its own canvas, in mm, the study's axes (x right, y back, z up).
 *
 * It draws what it is given (View): the solid as the service last built it (its triangles), the picked step's
 * outline and handles, a dashed outline for what is dragged, placed, cut away or proposed, a picked face, the
 * measured points. It turns the pointer into what the screen asks for (PartStageEvents) and keeps nothing.
 */
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { PartSurface } from "../../api/types";
import { flatFace, inPart, inPlane, normalOf, pieces, type Plane, type SketchShape, type UV, type V3 } from "./sketch";
import { AXES, distanceTo, extents, ghostCopies, isSolidShape, turnOf, uprightTo, type Shape, type Step } from "./steps";

/** a drawing on the stage: its shapes in the plane, what the hand is drawing, what is wrong with it */
export interface SketchView {
  plane: Plane;
  shapes: SketchShape[];
  selected: number | null;
  /** dashed: what follows the pointer */
  temp: UV[][];
  /** rings round the points where it is open or crosses */
  marks: UV[];
  /** the gap of an open drawing, dashed */
  gap: [UV, UV] | null;
  fill: { outline: UV[]; holes: UV[][] } | null;
  /** half the grid's span, mm */
  span: number;
}
/** a plane offered while one is chosen: a face of the solid, or one of the part's own through its origin */
export interface PlaneOffer {
  key: string;
  plane: Plane;
  w: number;
  h: number;
  /** a plane through the empty room (drawn faint and dashed), not a face */
  open: boolean;
}
export interface EdgesView {
  /** each edge's points, mm */
  lines: { points: V3[]; seam: boolean }[];
  picked: number[];
  over: number | null;
}

export type Tool = "pick" | "face" | "move" | "turn" | "size" | "measure";
export interface Placed {
  position: [number, number, number];
  turn: THREE.Quaternion;
}
/** the middle of a step's box where one copy stands (a file's solid stands off its own origin) */
const middle = (c: Placed, offset: [number, number, number]): Placed =>
  offset.some((v) => v) ? { turn: c.turn, position: new THREE.Vector3(...offset).applyQuaternion(c.turn).add(new THREE.Vector3(...c.position)).toArray() as [number, number, number] } : c;
export interface PickedFace {
  /** outward, unit; exactly along a study axis where the face looks that way */
  normal: [number, number, number];
  centre: [number, number, number];
  /** lengths along the face's drawing u and v (sketch.faceplane): for a face along an axis, the other two axes in
   * study order */
  size: [number, number];
  triangles: number[];
}
export interface View {
  steps: Step[];
  /** each step's copies as the service worked them out */
  placed: Record<string, { size: Record<string, number>; copies: Placed[]; offset: [number, number, number] }>;
  surface: PartSurface | null;
  selected: Step | null;
  tool: Tool;
  adding: { step: Step; at: Placed | null } | null;
  /** dashed and faintly filled: the helper's proposal */
  proposed: Step[];
  dragging: boolean;
  section: { axis: 0 | 1 | 2; at: number } | null;
  transparent: boolean;
  snap: boolean;
  face: PickedFace | null;
  points: [number, number, number][];
  reduceMotion: boolean;
  /** the planes offered, the open drawing, the edges to pick, the pull's arrow, a turn's axis, a cut's
   * outline (dashed lines, mm) */
  planes: PlaneOffer[] | null;
  planeOver: string | null;
  sketch: SketchView | null;
  edges: EdgesView | null;
  arrow: { at: V3; dir: V3; over: boolean } | null;
  dashed: V3[][];
}
export interface PartStageEvents {
  select(id: string | null): void;
  /** "face": a flat face of the solid, as the face tool gives it; else an offered plane's key */
  planeOver(key: string | null, face: PickedFace | null): void;
  planePick(key: string, face: PickedFace | null): void;
  /** in the drawing's plane, mm, unsnapped; `moved`: the pointer travelled since it went down */
  drawDown(at: UV, x: number, y: number): void;
  drawMove(at: UV, x: number, y: number, held: boolean): void;
  drawUp(at: UV, moved: boolean): void;
  edgeOver(i: number | null): void;
  edgePick(i: number | null): void;
  arrowOver(on: boolean): void;
  arrowStart(): void;
  arrowDrag(by: number, x: number, y: number, fine: boolean): void;
  arrowEnd(): void;
  dragStart(): void;
  drag(step: Step, said: string | null, x: number, y: number): void;
  dragEnd(): void;
  hover(at: Placed | null, x: number, y: number): void;
  place(at: Placed): void;
  point(p: [number, number, number]): void;
  face(f: PickedFace | null): void;
  frame(): void;
}

const VS = `varying vec3 vN; varying vec3 vP; void main(){ vec4 w = modelMatrix*vec4(position,1.); vP=w.xyz; vN=normalize(mat3(modelMatrix)*normal); gl_Position=projectionMatrix*viewMatrix*w; }`;
const FS = `uniform float uA, uG, uKa, uKd; uniform vec3 uKn; varying vec3 vN; varying vec3 vP;
void main(){ if(uKa>.5 && dot(vP,uKn)>uKd) discard;
if(uKa>.5 && !gl_FrontFacing){ float s=step(.72,fract((gl_FragCoord.x+gl_FragCoord.y)/13.)); gl_FragColor=vec4(mix(vec3(.30,.30,.33),vec3(.62),s),1.); return; }
vec3 n=normalize(vN), v=normalize(cameraPosition-vP); if(!gl_FrontFacing) n=-n;
float f=pow(1.-clamp(dot(n,v),0.,1.),2.4), top=clamp(n.y*.5+.5,0.,1.); vec3 L=normalize(vec3(-.45,.85,.55));
float d=max(dot(n,L),0.), s=pow(max(dot(reflect(-L,n),v),0.),42.);
vec3 c=vec3(.11,.11,.125)+vec3(.82,.84,.88)*(.05+.22*f+.16*top+.16*d)*(1.+uG)+vec3(s*.4);
gl_FragColor=vec4(c,uKa>.5?1.:uA); }`;

const UNIT = [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1)];
/** the study's axes in stage directions */
const DIR = [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, -1), new THREE.Vector3(0, 1, 0)];

function shapeGeometry(shape: Shape, size: Record<string, number>): THREE.BufferGeometry {
  // a file's solid is outlined by its box: its own shape is drawn when the service has built it
  if (shape === "box" || shape === "file") return new THREE.BoxGeometry(size.x, size.y, size.z);
  if (shape === "sphere") return new THREE.SphereGeometry(size.outer_diameter / 2, 48, 32);
  const r = size.outer_diameter / 2;
  const bore = size.inner_diameter / 2;
  if (!(bore > 0)) return new THREE.CylinderGeometry(r, r, size.length, 64).rotateX(Math.PI / 2);
  const s = new THREE.Shape();
  s.absarc(0, 0, r, 0, Math.PI * 2, false);
  const h = new THREE.Path();
  h.absarc(0, 0, bore, 0, Math.PI * 2, true);
  s.holes.push(h);
  return new THREE.ExtrudeGeometry(s, { depth: size.length, bevelEnabled: false, curveSegments: 32 }).translate(0, 0, -size.length / 2);
}

interface Solid {
  geometry: THREE.BufferGeometry;
  lines: THREE.BufferGeometry;
  face: number[];
}
const solids = new WeakMap<PartSurface, Solid>();

/** the triangles in mm, smooth within each face of the solid, and the lines where two faces meet */
function solidOf(surface: PartSurface): Solid {
  const got = solids.get(surface);
  if (got) return got;
  const pts = surface.points;
  const tris = surface.triangles;
  const face = (surface as PartSurface & { face?: number[] }).face ?? tris.map(() => 0);
  const key = (p: number[]) => `${p[0].toFixed(6)},${p[1].toFixed(6)},${p[2].toFixed(6)}`;
  const keys = pts.map(key);
  const normals = new Map<string, THREE.Vector3>();
  const flat = tris.map((t) => {
    const [a, b, c] = t.map((i) => new THREE.Vector3(...(pts[i] as [number, number, number])));
    return b.sub(a).cross(c.sub(a));
  });
  tris.forEach((t, j) =>
    t.forEach((i) => {
      const k = `${face[j]}|${keys[i]}`;
      const n = normals.get(k);
      if (n) n.add(flat[j]);
      else normals.set(k, flat[j].clone());
    }),
  );
  const pos = new Float32Array(tris.length * 9);
  const nor = new Float32Array(tris.length * 9);
  const edges = new Map<string, { a: number; b: number; faces: Set<number> }>();
  tris.forEach((t, j) => {
    t.forEach((i, k) => {
      const n = normals.get(`${face[j]}|${keys[i]}`)!.clone().normalize();
      for (let d = 0; d < 3; d++) {
        pos[j * 9 + k * 3 + d] = pts[i][d] * 1000;
        nor[j * 9 + k * 3 + d] = n.getComponent(d);
      }
      const o = t[(k + 1) % 3];
      const e = keys[i] < keys[o] ? `${keys[i]}|${keys[o]}` : `${keys[o]}|${keys[i]}`;
      const had = edges.get(e);
      if (had) had.faces.add(face[j]);
      else edges.set(e, { a: i, b: o, faces: new Set([face[j]]) });
    });
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
  const line: number[] = [];
  for (const { a, b, faces } of edges.values()) if (faces.size > 1) for (const i of [a, b]) for (let d = 0; d < 3; d++) line.push(pts[i][d] * 1000);
  const lines = new THREE.BufferGeometry();
  lines.setAttribute("position", new THREE.Float32BufferAttribute(line, 3));
  const made = { geometry, lines, face };
  solids.set(surface, made);
  return made;
}

export class PartStage {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(30, 1, 1, 100000);
  private ctl: OrbitControls;
  /** everything in study axes (z up) hangs here */
  private root = new THREE.Group();
  private solid = new THREE.Group();
  private ghosts = new THREE.Group();
  private handles = new THREE.Group();
  private marks = new THREE.Group();
  /** the planes offered, the drawing, the edges, the pull's arrow */
  private plan10 = new THREE.Group();
  private pen: { from: [number, number]; moved: boolean } | null = null;
  private pulling: { from: number } | null = null;
  private drawing = false;
  private floor: THREE.LineSegments;
  private floorScale = { value: 1 };
  private clip = { uKa: { value: 0 }, uKn: { value: new THREE.Vector3(0, 0, 1) }, uKd: { value: 0 } };
  private plane = new THREE.Plane();
  private ray = new THREE.Raycaster();
  private mouse = new THREE.Vector2();
  private view: View | null = null;
  private solidKey = "";
  private over: number | null = null;
  private down: [number, number] | null = null;
  private held: { axis: number; from: number; step: Step } | null = null;
  private lastDist = 0;
  private ro: ResizeObserver;
  readonly canvas: HTMLCanvasElement;

  constructor(
    private host: HTMLElement,
    private on: PartStageEvents,
  ) {
    this.canvas = document.createElement("canvas");
    this.canvas.className = "ps-canvas";
    host.appendChild(this.canvas);
    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.localClippingEnabled = true;
    this.root.rotation.x = -Math.PI / 2;
    this.scene.add(this.root);
    this.root.add(this.solid, this.ghosts, this.handles, this.marks, this.plan10);
    this.floor = this.makeFloor();
    this.root.add(this.floor);
    this.ctl = new OrbitControls(this.camera, this.canvas);
    this.ctl.enableDamping = true;
    this.ctl.dampingFactor = 0.12;
    this.ctl.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.PAN, RIGHT: THREE.MOUSE.PAN };
    this.canvas.addEventListener("pointerdown", this.onDown, true);
    this.canvas.addEventListener("pointermove", this.onMove);
    this.canvas.addEventListener("pointerup", this.onUp);
    this.canvas.addEventListener("pointercancel", this.onUp);
    this.canvas.addEventListener("contextmenu", (e) => e.preventDefault());
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
    this.look(0.62, 0.5);
    this.renderer.setAnimationLoop(this.tick);
  }

  dispose() {
    this.renderer.setAnimationLoop(null);
    this.ro.disconnect();
    this.ctl.dispose();
    for (const g of [this.solid, this.ghosts, this.handles, this.marks, this.plan10]) this.clear(g);
    this.floor.geometry.dispose();
    this.renderer.dispose();
    this.canvas.remove();
  }

  /* ---------------- camera */

  private resize() {
    const w = this.host.clientWidth || 1;
    const h = this.host.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    // the free room is a little left of the middle: the helper stands at the lower right
    this.camera.setViewOffset(w, h, w * 0.035, h * 0.02, w, h);
    this.camera.updateProjectionMatrix();
  }

  /** the solid's box in mm (or the steps', before there is one) */
  private bounds(): THREE.Box3 {
    const box = new THREE.Box3();
    const v = this.view;
    if (v?.surface) return box.setFromBufferAttribute(solidOf(v.surface).geometry.getAttribute("position") as THREE.BufferAttribute);
    for (const s of v?.steps ?? []) {
      if (s.sketch) {
        // a drawing before its solid is back: its shapes, where they stand
        for (const g of s.sketch.shapes) for (const p of pieces(g)) for (const c of p) box.expandByPoint(new THREE.Vector3(...inPart(s.sketch.plane, c[0], c[1])));
        continue;
      }
      if (!isSolidShape(s)) continue;
      const e = extents(s);
      const c = new THREE.Vector3(s.position.x, s.position.y, s.position.z);
      box.union(new THREE.Box3().setFromCenterAndSize(c, new THREE.Vector3(...e)));
    }
    return box.isEmpty() ? box.set(new THREE.Vector3(-50, -50, 0), new THREE.Vector3(50, 50, 40)) : box;
  }

  /** look at the whole part from an azimuth and an elevation (radians) */
  look(azim: number, elev: number) {
    const b = this.bounds();
    const c = b.getCenter(new THREE.Vector3());
    const r = Math.max(b.getSize(new THREE.Vector3()).length() / 2, 1);
    this.ctl.target.set(c.x, c.z, -c.y);
    const dist = (r / Math.sin((this.camera.fov * Math.PI) / 360)) * 1.28;
    this.ctl.minDistance = r * 0.25;
    this.ctl.maxDistance = r * 40;
    this.camera.near = r / 100;
    this.camera.far = r * 120;
    this.camera.position.set(Math.sin(azim) * Math.cos(elev) * dist, Math.sin(elev) * dist, Math.cos(azim) * Math.cos(elev) * dist).add(this.ctl.target);
    this.camera.updateProjectionMatrix();
    this.ctl.update();
  }
  fit() {
    if (this.drawing && this.view?.sketch) return this.lookAlong(this.view.sketch.plane, this.view.sketch.span);
    this.look(0.62, 0.5);
  }

  /** a drawing is looked at straight on, almost in parallel: a narrow lens from further away; it is not turned */
  lookAlong(plane: Plane, half: number) {
    const n = normalOf(plane);
    const w = new THREE.Vector3(n[0], n[2], -n[1]);
    this.drawing = true;
    this.camera.fov = 5;
    this.ctl.enableRotate = false;
    const elev = Math.abs(w.y) > 0.99 ? Math.sign(w.y) * 1.5698 : 0.001;
    const azim = Math.abs(w.y) > 0.99 ? 0 : Math.atan2(w.x, w.z);
    const t = plane.origin;
    this.ctl.target.set(t[0], t[2], -t[1]);
    const dist = (half * 1.15) / Math.tan((this.camera.fov * Math.PI) / 360);
    this.ctl.minDistance = dist * 0.05;
    this.ctl.maxDistance = dist * 8;
    this.camera.near = dist / 100;
    this.camera.far = dist * 20;
    this.camera.position.set(Math.sin(azim) * Math.cos(elev) * dist, Math.sin(elev) * dist, Math.cos(azim) * Math.cos(elev) * dist).add(this.ctl.target);
    this.camera.updateProjectionMatrix();
    this.ctl.update();
  }
  /** back from a drawing: the usual lens, turning again */
  leaveDrawing() {
    if (!this.drawing) return;
    this.drawing = false;
    this.camera.fov = 30;
    this.ctl.enableRotate = true;
    this.look(0.62, 0.5);
  }
  /** mm across one pixel at the point looked at */
  perPx(): number {
    const d = this.camera.position.distanceTo(this.ctl.target);
    return (2 * d * Math.tan((this.camera.fov * Math.PI) / 360)) / Math.max(this.canvas.clientHeight, 1);
  }

  /** the camera's turn as a CSS matrix, for the view cube */
  cubeMatrix(): string {
    this.camera.updateMatrixWorld();
    const m = this.camera.matrixWorldInverse.elements;
    const f = [1, -1, 1];
    const out: number[] = [];
    for (let c = 0; c < 3; c++) {
      for (let r = 0; r < 3; r++) out.push(m[c * 4 + r] * f[r] * f[c]);
      out.push(0);
    }
    return `matrix3d(${out.map((v) => v.toFixed(5)).join(",")},0,0,0,1)`;
  }

  /** a study point (mm) on the screen, in px */
  project(p: [number, number, number]): [number, number] {
    const v = new THREE.Vector3(p[0], p[2], -p[1]).project(this.camera);
    const r = this.canvas.getBoundingClientRect();
    return [r.left + ((v.x + 1) / 2) * r.width, r.top + ((1 - v.y) / 2) * r.height];
  }
  /** a point of the open drawing's plane on the screen, in px (the window walks aim with it) */
  onScreen(u: number, v: number): [number, number] | null {
    const p = this.view?.sketch?.plane;
    return p ? this.project(inPart(p, u, v)) : null;
  }
  /** how long a handle is, in mm, at a study point */
  reach(p: [number, number, number]): number {
    return this.camera.position.distanceTo(new THREE.Vector3(p[0], p[2], -p[1])) * 0.085;
  }

  /* ---------------- drawing */

  private makeFloor(): THREE.LineSegments {
    const N = 12;
    const p: number[] = [];
    for (let i = -N; i <= N; i++) p.push(i, -N, 0, i, N, 0, -N, i, 0, N, i, 0);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
    const m = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      vertexShader: `varying vec2 r; void main(){ r=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
      fragmentShader: `varying vec2 r; void main(){ gl_FragColor=vec4(1.,1.,1.,.17*(1.-smoothstep(2.,11.5,length(r)))); }`,
    });
    return new THREE.LineSegments(g, m);
  }

  private clear(g: THREE.Group) {
    for (const c of [...g.children]) {
      g.remove(c);
      c.traverse((o) => {
        const m = o as THREE.Mesh;
        if (m.userData.own) m.geometry?.dispose();
        const mat = m.material as THREE.Material | undefined;
        mat?.dispose?.();
      });
    }
  }
  private glass(glow: number): THREE.ShaderMaterial {
    // while a drawing is open the part stands back: faint, and not hiding the drawing
    const faint = !!this.view?.sketch;
    const clear = !!this.view?.transparent || faint;
    return new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms: { uA: { value: faint ? 0.2 : clear ? 0.22 : 0.94 }, uG: { value: glow }, ...this.clip }, transparent: true, depthWrite: !clear, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
  }
  private line(opacity: number): THREE.LineBasicMaterial {
    return new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity, clippingPlanes: this.view?.section ? [this.plane] : [] });
  }
  private dashed(opacity: number): THREE.LineDashedMaterial {
    const s = this.reach([0, 0, 0]);
    return new THREE.LineDashedMaterial({ color: 0xffffff, transparent: true, opacity, dashSize: s * 0.1, gapSize: s * 0.075, depthTest: false });
  }
  private light(opacity: number) {
    return new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity, depthTest: false, side: THREE.DoubleSide });
  }

  /** what to draw changed */
  update(v: View) {
    const first = !this.view;
    const had = this.view;
    this.view = v;
    // the section plane, in world directions
    this.clip.uKa.value = v.section ? 1 : 0;
    if (v.section) {
      const sign = v.section.axis === 1 ? -1 : 1;
      this.clip.uKn.value.copy(DIR[v.section.axis]).multiplyScalar(sign);
      this.clip.uKd.value = v.section.at * sign;
      this.plane.normal.copy(this.clip.uKn.value).negate();
      this.plane.constant = this.clip.uKd.value;
    }
    this.drawSolid();
    this.drawGhosts();
    this.drawHandles();
    this.drawMarks();
    this.drawPlan10();
    const b = this.bounds();
    const span = Math.max(b.max.x - b.min.x, b.max.y - b.min.y, 1);
    const cell = 10 ** Math.ceil(Math.log10(span / 10) - 0.31) * (span / 10 ** Math.ceil(Math.log10(span / 10) - 0.31) > 12 ? 2 : 1);
    this.floor.scale.set(cell, cell, 1);
    this.floor.position.set(0, 0, v.steps.length ? b.min.z : 0);
    this.floorScale.value = cell;
    // the first solid, or the part's first step; a drawn first step when its solid comes back
    if (first || (!had?.steps.length && v.steps.length) || (!had?.surface && v.surface && v.steps.length === 1 && !isSolidShape(v.steps[0]))) this.fit();
  }

  private drawSolid() {
    const v = this.view!;
    const key = [v.surface ? "s" : v.steps.map((s) => s.id + JSON.stringify(s.size) + JSON.stringify(s.position)).join(), v.transparent, !!v.section, v.selected?.id ?? "", !!v.sketch].join("|");
    if (key === this.solidKey && this.solid.userData.surface === v.surface) return;
    this.solidKey = key;
    this.solid.userData.surface = v.surface;
    this.clear(this.solid);
    if (v.surface) {
      const s = solidOf(v.surface);
      this.solid.add(new THREE.Mesh(s.geometry, this.glass(0)), new THREE.LineSegments(s.lines, this.line(v.sketch ? 0.22 : 0.5)));
    } else if (v.steps.length === 1 && isSolidShape(v.steps[0])) {
      const s = v.steps[0];
      const g = shapeGeometry(s.shape, s.size);
      const m = new THREE.Mesh(g, this.glass(v.selected ? 0.4 : 0));
      m.userData.own = true;
      m.position.set(s.position.x, s.position.y, s.position.z);
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 28), this.line(0.6));
      e.userData.own = true;
      m.add(e);
      this.solid.add(m);
    }
    // the picked step's own outline on the solid
    const sel = v.selected;
    if (sel && v.surface && sel.op !== "cut" && isSolidShape(sel)) for (const c of v.placed[sel.id]?.copies ?? []) this.solid.add(this.outline(sel.shape, v.placed[sel.id].size, middle(c, v.placed[sel.id].offset), this.line(0.95)));
  }

  private outline(shape: Shape, size: Record<string, number>, c: Placed, m: THREE.Material): THREE.LineSegments {
    const g = shapeGeometry(shape, size);
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 28), m);
    g.dispose();
    e.userData.own = true;
    e.position.set(...c.position);
    e.quaternion.copy(c.turn);
    return e;
  }

  private ghost(shape: Shape, size: Record<string, number>, c: Placed, filled: boolean) {
    const e = this.outline(shape, size, c, this.dashed(0.9));
    e.computeLineDistances();
    e.renderOrder = 6;
    this.ghosts.add(e);
    if (shape === "tube") {
      const r = size.outer_diameter / 2;
      const h = size.length / 2;
      const p: number[] = [];
      for (let k = 0; k < 4; k++) p.push(Math.cos((k * Math.PI) / 2) * r, Math.sin((k * Math.PI) / 2) * r, -h, Math.cos((k * Math.PI) / 2) * r, Math.sin((k * Math.PI) / 2) * r, h);
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
      const l = new THREE.LineSegments(g, this.dashed(0.5));
      l.userData.own = true;
      l.computeLineDistances();
      l.renderOrder = 6;
      e.add(l);
    }
    if (filled) {
      const m = new THREE.Mesh(shapeGeometry(shape, size), this.light(0.13));
      m.userData.own = true;
      m.renderOrder = 5;
      e.add(m);
    }
  }

  private drawGhosts() {
    const v = this.view!;
    this.clear(this.ghosts);
    const head = v.steps[0] ?? v.proposed[0] ?? null;
    // copies are turned and mirrored about the first step's middle
    const o = head ? v.placed[head.id]?.offset : undefined;
    const first = head && o ? { ...head, position: { x: head.position.x + o[0], y: head.position.y + o[1], z: head.position.z + o[2] } } : head;
    if (v.adding?.at) this.ghost(v.adding.step.shape, v.adding.step.size, v.adding.at, false);
    const s = v.selected && isSolidShape(v.selected) ? v.selected : null;
    if (s && !v.section && !v.adding && !v.sketch) {
      const off = v.placed[s.id]?.offset ?? [0, 0, 0];
      if (v.dragging) for (const c of ghostCopies(s, first)) this.ghost(s.shape, v.placed[s.id] && s.through ? { ...s.size, length: v.placed[s.id].size.length } : s.size, middle(c, off), false);
      else if (s.op === "cut" || s.op === "common") for (const c of v.placed[s.id]?.copies ?? ghostCopies(s, first)) this.ghost(s.shape, v.placed[s.id]?.size ?? s.size, middle(c, off), false);
    }
    for (const p of v.proposed) if (isSolidShape(p)) for (const c of ghostCopies(p, first)) this.ghost(p.shape, p.size, c, true);
  }

  private drawHandles() {
    const v = this.view!;
    this.clear(this.handles);
    const s = v.selected;
    if (!s || v.adding || v.proposed.length || !["move", "turn", "size"].includes(v.tool) || !isSolidShape(s) || v.sketch || v.planes || v.edges) return;
    const base = s === v.steps[0] || s.id === v.steps[0]?.id;
    // the first step is not turned; a file's solid is the size its file says
    if ((base && v.tool === "turn") || (s.shape === "file" && v.tool === "size")) return;
    this.handles.position.set(s.position.x, s.position.y, s.position.z);
    const u = this.reach([s.position.x, s.position.y, s.position.z]);
    const own = (m: THREE.Mesh, order: number) => {
      m.userData.own = true;
      m.renderOrder = order;
      return m;
    };
    if (v.tool === "turn") {
      for (const i of [0, 1, 2]) {
        const ring = own(new THREE.Mesh(new THREE.TorusGeometry(u * 0.95, u * 0.012, 8, 96), this.light(this.over === i ? 1 : 0.5)), 9);
        ring.quaternion.setFromUnitVectors(UNIT[2], UNIT[i]);
        const grip = own(new THREE.Mesh(new THREE.TorusGeometry(u * 0.95, u * 0.07, 6, 48), this.light(0)), 8);
        grip.quaternion.copy(ring.quaternion);
        grip.userData.axis = i;
        this.handles.add(ring, grip);
      }
      return;
    }
    const row = s.pattern?.kind === "row" && s.pattern.pitch === null ? AXES.indexOf(s.pattern.along) : -1;
    const ext = extents(s);
    for (const i of [0, 1, 2]) {
      if (v.tool === "move" && (i === row || (s.through && !s.rotation && i === 2))) continue;
      if (v.tool === "size" && s.through && i === 2) continue;
      const on = this.over === i;
      const o = on ? 1 : 0.72;
      const r = u * (on ? 0.02 : 0.014);
      const start = v.tool === "size" ? ext[i] / 2 : 0;
      const arm = new THREE.Group();
      arm.quaternion.setFromUnitVectors(UNIT[1], UNIT[i]);
      // a size is the shape's own: its arms turn with it
      if (v.tool === "size") arm.quaternion.premultiply(turnOf(s.rotation));
      const shaft = own(new THREE.Mesh(new THREE.CylinderGeometry(r, r, u * 0.82, 10), this.light(o)), 9);
      const tip = own(new THREE.Mesh(v.tool === "size" ? new THREE.BoxGeometry(u * 0.11, u * 0.11, u * 0.11) : new THREE.ConeGeometry(u * 0.07, u * 0.2, 20), this.light(o)), 9);
      const grip = own(new THREE.Mesh(new THREE.CylinderGeometry(u * 0.13, u * 0.13, u * 1.05, 8), this.light(0)), 8);
      shaft.position.y = start + u * 0.41;
      tip.position.y = start + u * 0.9;
      grip.position.y = start + u * 0.52;
      grip.userData.axis = i;
      arm.add(shaft, tip, grip);
      this.handles.add(arm);
    }
    if (v.tool === "move") this.handles.add(own(new THREE.Mesh(new THREE.SphereGeometry(u * 0.045, 16, 12), this.light(1)), 10));
  }

  private drawMarks() {
    const v = this.view!;
    this.clear(this.marks);
    if (v.face && v.surface) {
      const src = solidOf(v.surface).geometry.getAttribute("position") as THREE.BufferAttribute;
      const p: number[] = [];
      for (const t of v.face.triangles) for (let k = 0; k < 3; k++) p.push(src.getX(t * 3 + k), src.getY(t * 3 + k), src.getZ(t * 3 + k));
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
      const m = new THREE.Mesh(g, this.light(0.16));
      m.userData.own = true;
      m.renderOrder = 4;
      this.marks.add(m);
    }
    const dot = (p: [number, number, number]) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(this.reach(p) * 0.03, 16, 12), this.light(1));
      m.userData.own = true;
      m.position.set(...p);
      m.renderOrder = 9;
      return m;
    };
    for (const p of v.points) this.marks.add(dot(p));
    if (v.points.length === 2) this.rule([[v.points[0], v.points[1]]]);
  }

  /** straight lines over everything (dimensions), in mm; cleared with the marks */
  rule(lines: [[number, number, number], [number, number, number]][]) {
    const p: number[] = [];
    for (const [a, b] of lines) p.push(...a, ...b);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
    const l = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.8, depthTest: false }));
    l.userData.own = true;
    l.renderOrder = 7;
    this.marks.add(l);
  }

  /* ---------------- planes, the drawing, edges, the pull's arrow */

  private own<T extends THREE.Object3D>(o: T, order: number): T {
    o.userData.own = true;
    o.renderOrder = order;
    return o;
  }
  private polyline(points: V3[], opacity: number, dashed: boolean, depth = false): THREE.Line {
    const g = new THREE.BufferGeometry().setFromPoints(points.map((p) => new THREE.Vector3(...p)));
    const px = this.perPx();
    const m = dashed ? new THREE.LineDashedMaterial({ color: 0xffffff, transparent: true, opacity, dashSize: px * 7, gapSize: px * 5, depthTest: depth }) : new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity, depthTest: depth });
    const l = this.own(new THREE.Line(g, m), 8);
    if (dashed) l.computeLineDistances();
    return l;
  }
  private planeMatrix(p: Plane, lift = 0): THREE.Matrix4 {
    const n = normalOf(p);
    const o = inPart(p, 0, 0, lift);
    return new THREE.Matrix4().makeBasis(new THREE.Vector3(...p.u), new THREE.Vector3(...p.v), new THREE.Vector3(...n)).setPosition(new THREE.Vector3(...o));
  }
  private tube(points: V3[], opacity: number, r: number): THREE.Mesh {
    const v = points.map((p) => new THREE.Vector3(...p));
    const path = new THREE.CatmullRomCurve3(v.length < 3 ? [v[0], v[0].clone().lerp(v[v.length - 1], 0.5), v[v.length - 1]] : v, false, "catmullrom", 0);
    return this.own(new THREE.Mesh(new THREE.TubeGeometry(path, Math.max(8, v.length * 2), r, 6), this.light(opacity)), 9);
  }

  private drawPlan10() {
    const v = this.view!;
    this.clear(this.plan10);
    const px = this.perPx();
    for (const o of v.planes ?? []) {
      const on = v.planeOver === o.key;
      if (!on && !o.open) continue;
      const m = this.own(new THREE.Mesh(new THREE.PlaneGeometry(o.w, o.h), this.light(on ? 0.22 : 0.035)), 5);
      (m.material as THREE.Material).depthTest = !on;
      m.applyMatrix4(this.planeMatrix(o.plane, px * 0.5));
      this.plan10.add(m);
      const [a, b] = [o.w / 2, o.h / 2];
      this.plan10.add(this.polyline([[-a, -b], [a, -b], [a, b], [-a, b], [-a, -b]].map(([x, y]) => inPart(o.plane, x, y, px * 0.5)), on ? 0.95 : 0.3, o.open, !on));
    }
    const s = v.sketch;
    if (s) {
      const P = s.plane;
      const at = (c: UV, w = 0) => inPart(P, c[0], c[1], w);
      // the grid: ten lines a side, one cell a round number of mm
      const cell = 10 ** Math.floor(Math.log10(s.span / 5)) * (s.span / 10 ** Math.floor(Math.log10(s.span / 5)) >= 25 ? 5 : s.span / 10 ** Math.floor(Math.log10(s.span / 5)) >= 10 ? 2 : 1);
      const N = Math.ceil(s.span / cell);
      for (let i = -N; i <= N; i++) {
        const o = i === 0 ? 0.34 : 0.1;
        this.plan10.add(this.polyline([at([i * cell, -N * cell]), at([i * cell, N * cell])], o, false), this.polyline([at([-N * cell, i * cell]), at([N * cell, i * cell])], o, false));
      }
      if (s.fill) {
        const sh = new THREE.Shape(s.fill.outline.map((c) => new THREE.Vector2(...c)));
        sh.holes = s.fill.holes.map((h) => new THREE.Path([...h].reverse().map((c) => new THREE.Vector2(...c))));
        const m = this.own(new THREE.Mesh(new THREE.ShapeGeometry(sh), this.light(0.16)), 6);
        m.applyMatrix4(this.planeMatrix(P, px * 0.2));
        this.plan10.add(m);
      }
      const dot = (c: UV, r: number, o = 1) => {
        const m = this.own(new THREE.Mesh(new THREE.CircleGeometry(r, 24), this.light(o)), 9);
        m.applyMatrix4(this.planeMatrix(P, px));
        m.position.copy(new THREE.Vector3(...at(c, px)));
        return m;
      };
      s.shapes.forEach((g, i) => {
        const on = s.selected === i;
        for (const p of pieces(g)) this.plan10.add(this.polyline(p.map((c) => at(c, px * 0.3)), on ? 1 : 0.82, false));
        if (g.kind === "path") for (const c of g.points) this.plan10.add(dot(c, px * (on ? 3.4 : 2.6)));
        if (g.kind === "circle") this.plan10.add(dot([g.x, g.y], px * (on ? 3.4 : 2), on ? 1 : 0.5));
        if (g.kind === "rect" && on) for (const p of pieces(g)) this.plan10.add(dot(p[0], px * 3.4));
      });
      for (const c of s.marks) {
        const m = this.own(new THREE.Mesh(new THREE.RingGeometry(px * 8, px * 10, 40), this.light(1)), 10);
        m.applyMatrix4(this.planeMatrix(P, px));
        m.position.copy(new THREE.Vector3(...at(c, px)));
        this.plan10.add(m);
      }
      if (s.gap) this.plan10.add(this.polyline(s.gap.map((c) => at(c, px * 0.3)), 0.8, true));
      for (const l of s.temp) this.plan10.add(this.polyline(l.map((c) => at(c, px * 0.3)), 0.9, true));
    }
    if (v.edges) {
      v.edges.lines.forEach((l, i) => {
        if (l.seam) return;
        const on = v.edges!.picked.includes(i);
        const over = v.edges!.over === i;
        // where a picked edge was: a faint dashed line, hidden behind the solid; the one under the pointer, thick
        if (over) this.plan10.add(this.tube(l.points, on ? 0.95 : 0.6, px * 2.2));
        else if (on) this.plan10.add(this.polyline(l.points, 0.6, true, true));
      });
    }
    for (const l of v.dashed) this.plan10.add(this.polyline(l, 0.9, true));
    if (v.arrow) {
      const u = this.reach(v.arrow.at);
      const g = new THREE.Group();
      g.position.set(...v.arrow.at);
      g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...v.arrow.dir).normalize());
      const o = v.arrow.over ? 1 : 0.8;
      const shaft = this.own(new THREE.Mesh(new THREE.CylinderGeometry(u * 0.016, u * 0.016, u * 0.82, 10), this.light(o)), 11);
      const tip = this.own(new THREE.Mesh(new THREE.ConeGeometry(u * 0.08, u * 0.22, 20), this.light(o)), 11);
      const grip = this.own(new THREE.Mesh(new THREE.CylinderGeometry(u * 0.14, u * 0.14, u * 1.1, 8), this.light(0)), 10);
      shaft.position.y = u * 0.41;
      tip.position.y = u * 0.9;
      grip.position.y = u * 0.55;
      grip.userData.arrow = true;
      g.add(shaft, tip, grip);
      this.plan10.add(g);
    }
  }

  /** where the pointer meets the drawing's plane, in its u and v */
  private onPlane(): UV | null {
    const s = this.view?.sketch;
    if (!s) return null;
    const n = normalOf(s.plane);
    const o = s.plane.origin;
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(new THREE.Vector3(n[0], n[2], -n[1]), new THREE.Vector3(o[0], o[2], -o[1]));
    const p = new THREE.Vector3();
    if (!this.ray.ray.intersectPlane(plane, p)) return null;
    const [u, w] = inPlane(s.plane, this.study(p));
    return [u, w];
  }
  /** the open plane under the pointer, when no face of the solid is in front of it */
  private planeAt(): string | null {
    const v = this.view!;
    let best: { key: string; d: number } | null = null;
    for (const o of v.planes ?? []) {
      if (!o.open) continue;
      const n = normalOf(o.plane);
      const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(new THREE.Vector3(n[0], n[2], -n[1]), new THREE.Vector3(o.plane.origin[0], o.plane.origin[2], -o.plane.origin[1]));
      const p = new THREE.Vector3();
      if (!this.ray.ray.intersectPlane(plane, p)) continue;
      const [a, b] = inPlane(o.plane, this.study(p));
      if (Math.abs(a) > o.w / 2 || Math.abs(b) > o.h / 2) continue;
      const d = p.distanceTo(this.ray.ray.origin);
      // a plane seen edge on is not offered
      if (Math.abs(this.ray.ray.direction.dot(plane.normal)) < 0.15) continue;
      if (!best || d < best.d) best = { key: o.key, d };
    }
    return best?.key ?? null;
  }
  /** the nearest edge within 12 px of the pointer, not behind the solid */
  private edgeAt(e: PointerEvent): number | null {
    const v = this.view!;
    if (!v.edges) return null;
    let best: number | null = null;
    let near = 12;
    const meshes = this.solid.children.filter((c) => (c as THREE.Mesh).isMesh);
    const cam = this.camera.position;
    v.edges.lines.forEach((l, i) => {
      if (l.seam) return;
      for (let k = 0; k + 1 < l.points.length; k++) {
        const steps = l.points.length > 2 ? 2 : 14;
        for (let j = 0; j <= steps; j++) {
          const a = l.points[k];
          const b = l.points[k + 1];
          const q: V3 = [0, 1, 2].map((d) => a[d] + ((b[d] - a[d]) * j) / steps) as V3;
          const [x, y] = this.project(q);
          const m = Math.hypot(x - e.clientX, y - e.clientY);
          if (m >= near) continue;
          const w = new THREE.Vector3(q[0], q[2], -q[1]);
          const dir = w.clone().sub(cam);
          const L = dir.length();
          const hit = new THREE.Raycaster(cam, dir.normalize()).intersectObjects(meshes, false)[0];
          if (!hit || hit.distance > L - Math.max(L * 0.002, 0.05)) {
            near = m;
            best = i;
          }
        }
      }
    });
    return best;
  }
  private arrowGrip(): boolean {
    this.plan10.updateMatrixWorld(true);
    const l: THREE.Object3D[] = [];
    this.plan10.traverse((c) => {
      if (c.userData.arrow) l.push(c);
    });
    return this.ray.intersectObjects(l, false).length > 0;
  }

  private tick = () => {
    this.ctl.update();
    if (this.view && !this.held) {
      const d = this.camera.position.distanceTo(this.ctl.target);
      if (Math.abs(d - this.lastDist) > d * 0.01) {
        this.lastDist = d;
        this.drawHandles();
        if (this.view.sketch || this.view.edges || this.view.planes || this.view.arrow) this.drawPlan10();
      }
    }
    this.on.frame();
    this.renderer.render(this.scene, this.camera);
  };

  /* ---------------- the pointer */

  private aim(e: PointerEvent) {
    const r = this.canvas.getBoundingClientRect();
    this.mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2);
    this.ray.setFromCamera(this.mouse, this.camera);
  }
  private grip(): number | null {
    this.handles.updateMatrixWorld(true);
    const l: THREE.Object3D[] = [];
    this.handles.traverse((c) => {
      if (c.userData.axis !== undefined) l.push(c);
    });
    const h = this.ray.intersectObjects(l, false)[0];
    return h ? (h.object.userData.axis as number) : null;
  }
  private hit(): THREE.Intersection | null {
    const meshes = this.solid.children.filter((c) => (c as THREE.Mesh).isMesh);
    const cut = this.view?.section;
    return this.ray.intersectObjects(meshes, false).find((h) => !cut || this.plane.distanceToPoint(h.point) >= 0) ?? null;
  }
  private study(p: THREE.Vector3): [number, number, number] {
    return [p.x, -p.z, p.y];
  }
  private snap(v: number, fine: boolean): number {
    const a = fine || !this.view?.snap ? 0.1 : 1;
    return Math.round(Math.round(v / a) * a * 1e6) / 1e6;
  }
  /** along a world axis through a world point, the length nearest the pointer's ray */
  private along(o: THREE.Vector3, d: THREE.Vector3): number {
    const w = o.clone().sub(this.ray.ray.origin);
    const b = d.dot(this.ray.ray.direction);
    const n = 1 - b * b;
    return n < 1e-4 ? 0 : (b * this.ray.ray.direction.dot(w) - d.dot(w)) / n;
  }
  private angle(o: THREE.Vector3, n: THREE.Vector3): number {
    const p = new THREE.Vector3();
    if (!this.ray.ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(n, o), p)) return 0;
    p.sub(o);
    const u = Math.abs(n.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
    const w = n.clone().cross(u);
    return Math.atan2(p.dot(w), p.dot(u));
  }
  private axisDir(s: Step, i: number): THREE.Vector3 {
    if (this.view?.tool !== "size") return DIR[i].clone();
    const v = UNIT[i].clone().applyQuaternion(turnOf(s.rotation));
    return new THREE.Vector3(v.x, v.z, -v.y);
  }
  private world(p: Record<"x" | "y" | "z", number>) {
    return new THREE.Vector3(p.x, p.z, -p.y);
  }

  private onDown = (e: PointerEvent) => {
    if (e.button !== 0 || !this.view) return;
    this.aim(e);
    this.down = [e.clientX, e.clientY];
    if (this.view.sketch) {
      const at = this.onPlane();
      if (!at) return;
      this.pen = { from: [e.clientX, e.clientY], moved: false };
      this.canvas.setPointerCapture(e.pointerId);
      this.on.drawDown(at, e.clientX, e.clientY);
      return;
    }
    if (this.view.arrow && this.arrowGrip()) {
      e.stopImmediatePropagation();
      const a = this.view.arrow;
      this.pulling = { from: this.along(new THREE.Vector3(a.at[0], a.at[2], -a.at[1]), new THREE.Vector3(a.dir[0], a.dir[2], -a.dir[1]).normalize()) };
      this.ctl.enabled = false;
      this.canvas.setPointerCapture(e.pointerId);
      this.on.arrowStart();
      return;
    }
    const s = this.view.selected;
    const axis = this.view.adding || !s ? null : this.grip();
    if (axis === null || !s) return;
    e.stopImmediatePropagation();
    const o = this.world(s.position);
    this.held = { axis, from: this.view.tool === "turn" ? this.angle(o, DIR[axis]) : this.along(o, this.axisDir(s, axis)), step: JSON.parse(JSON.stringify(s)) as Step };
    this.ctl.enabled = false;
    this.canvas.setPointerCapture(e.pointerId);
    this.on.dragStart();
  };

  private onMove = (e: PointerEvent) => {
    const v = this.view;
    if (!v) return;
    this.aim(e);
    if (v.sketch) {
      const at = this.onPlane();
      if (this.pen && Math.hypot(e.clientX - this.pen.from[0], e.clientY - this.pen.from[1]) > 4) this.pen.moved = true;
      if (at) this.on.drawMove(at, e.clientX, e.clientY, !!this.pen);
      return;
    }
    if (this.pulling && v.arrow) {
      const a = v.arrow;
      const by = this.along(new THREE.Vector3(a.at[0], a.at[2], -a.at[1]), new THREE.Vector3(a.dir[0], a.dir[2], -a.dir[1]).normalize()) - this.pulling.from;
      this.on.arrowDrag(by, e.clientX, e.clientY, e.shiftKey);
      return;
    }
    if (v.planes) {
      const h = this.hit();
      const f = h ? this.faceAt(h) : null;
      this.on.planeOver(f ? "face" : h ? null : this.planeAt(), f);
      this.canvas.style.cursor = f || (!h && this.planeAt()) ? "pointer" : "";
      return;
    }
    if (v.edges) {
      const i = this.edgeAt(e);
      if (i !== v.edges.over) this.on.edgeOver(i);
      this.canvas.style.cursor = i !== null ? "pointer" : "";
      return;
    }
    if (v.arrow) {
      const on = this.arrowGrip();
      if (on !== v.arrow.over) this.on.arrowOver(on);
      this.canvas.style.cursor = on ? "grab" : "";
    }
    if (this.held) return this.dragTo(e);
    if (v.adding) {
      const at = this.placeFor(v.adding.step);
      this.on.hover(at, e.clientX, e.clientY);
      return;
    }
    const g = this.grip();
    if (g !== this.over) {
      this.over = g;
      this.drawHandles();
    }
    this.canvas.style.cursor = g !== null ? "grab" : v.tool === "measure" ? "crosshair" : "";
  };

  private dragTo(e: PointerEvent) {
    const { axis, from, step } = this.held!;
    const tool = this.view!.tool;
    const s = JSON.parse(JSON.stringify(step)) as Step;
    const key = AXES[axis];
    const o = this.world(step.position);
    if (tool === "turn") {
      const turned = ((this.angle(o, DIR[axis]) - from) * 180) / Math.PI;
      const step0 = e.shiftKey ? 1 : 15;
      const by = Math.round(turned / step0) * step0;
      const was = step.rotation && step.rotation.angle ? step.rotation : null;
      if (!was) s.rotation = by ? { axis: UNIT[axis].toArray(), angle: by } : null;
      else {
        // a second turn composes with the one there
        const q = new THREE.Quaternion().setFromAxisAngle(UNIT[axis], (by * Math.PI) / 180).multiply(turnOf(was));
        const w = Math.min(1, Math.max(-1, q.w));
        const a = 2 * Math.acos(w);
        const n = Math.sqrt(1 - w * w);
        s.rotation = n < 1e-9 ? null : { axis: [q.x / n, q.y / n, q.z / n].map((x) => Math.round(x * 1e12) / 1e12), angle: Math.round(((a * 180) / Math.PI) * 1e9) / 1e9 };
      }
      this.on.drag(s, `${by}°`, e.clientX, e.clientY);
      return;
    }
    const d = this.along(o, this.axisDir(step, axis)) - from;
    if (tool === "move") {
      s.position[key] = this.snap(step.position[key] + d, e.shiftKey);
      this.on.drag(s, null, e.clientX, e.clientY);
      return;
    }
    // the face under the handle moves, the opposite one stays (the base keeps its centre's plane)
    const ext = extents(step);
    // a round shape grows about its axis: both sides move, so the pointer's millimetre is two of the diameter
    const round = s.shape !== "box" && !(s.shape === "tube" && axis === 2);
    const n = Math.max(0.1, this.snap(ext[axis] + (round ? 2 * d : d), e.shiftKey));
    const grown = n - ext[axis];
    if (s.shape === "box") s.size[key] = n;
    else if (s.shape === "tube" && axis === 2) s.size.length = n;
    else {
      const was = s.size.outer_diameter;
      s.size.outer_diameter = n;
      if (s.size.inner_diameter > 0) s.size.inner_diameter = Math.max(0.1, Math.min(s.size.inner_diameter * (n / was), n - 0.1));
    }
    const shift = round ? 0 : grown / 2;
    if (shift && !(s.pattern?.kind === "row" && s.pattern.pitch === null && s.pattern.along === key)) {
      const v = UNIT[axis].clone().applyQuaternion(turnOf(step.rotation)).multiplyScalar(shift);
      s.position = { x: step.position.x + v.x, y: step.position.y + v.y, z: step.position.z + v.z };
    }
    this.on.drag(s, `${round ? "Ø" : key} ${n.toLocaleString(undefined, { maximumFractionDigits: 2 })} mm`, e.clientX, e.clientY);
  }

  /** where a new shape would stand: on the face under the pointer */
  private placeFor(s: Step): Placed | null {
    const e = extents(s);
    const h = this.hit();
    if (!h?.face) return null;
    const w = h.face.normal.clone().transformDirection(h.object.matrixWorld);
    const n = this.study(w);
    const i = n.findIndex((x) => Math.abs(x) > 0.99);
    const q = this.study(h.point);
    if (i < 0) {
      // a slanted face: the shape stands on it, its z along the face's normal, where the pointer is
      const turn = uprightTo(n);
      const reach = s.op === "cut" ? 0 : (s.shape === "tube" ? s.size.length : e[2]) / 2;
      return { position: q.map((x, k) => Math.round((x + n[k] * reach) * 1e6) / 1e6) as [number, number, number], turn };
    }
    const sign = Math.sign(n[i]);
    const pos = q.map((x, k) => (k === i ? x : this.snap(x, false))) as [number, number, number];
    const turn = new THREE.Quaternion();
    let reach = e[i] / 2;
    if (s.shape === "tube" && i !== 2) {
      // a cylinder stands on its end, whichever way the face looks
      const normal = [0, 0, 0] as [number, number, number];
      normal[i] = sign;
      turn.copy(uprightTo(normal));
      reach = s.size.length / 2;
    }
    if (s.op !== "cut") pos[i] += sign * reach;
    return { position: pos.map((x) => Math.round(x * 1e6) / 1e6) as [number, number, number], turn };
  }

  /** the flat face of the solid under the pointer, whichever way it looks; null for a curved one */
  private faceAt(h: THREE.Intersection): PickedFace | null {
    const v = this.view!;
    if (!v.surface || h.faceIndex === undefined || h.faceIndex === null || !h.face) return null;
    const solid = solidOf(v.surface);
    const id = solid.face[h.faceIndex];
    const triangles = solid.face.map((f, j) => (f === id ? j : -1)).filter((j) => j >= 0);
    const src = solid.geometry.getAttribute("position") as THREE.BufferAttribute;
    const corner = (t: number, k: number): V3 => [src.getX(t * 3 + k), src.getY(t * 3 + k), src.getZ(t * 3 + k)];
    const n = h.face.normal;
    const f = flatFace(triangles.map((t) => [corner(t, 0), corner(t, 1), corner(t, 2)]), [n.x, n.y, n.z]);
    return f ? { ...f, triangles } : null;
  }

  private onUp = (e: PointerEvent) => {
    const v = this.view;
    if (!v) return;
    if (this.pen) {
      const moved = this.pen.moved;
      this.pen = null;
      this.aim(e);
      const at = this.onPlane();
      if (at && e.type !== "pointercancel") this.on.drawUp(at, moved);
      return;
    }
    if (this.pulling) {
      this.pulling = null;
      this.ctl.enabled = true;
      this.on.arrowEnd();
      return;
    }
    if (this.held) {
      this.held = null;
      this.ctl.enabled = true;
      this.on.dragEnd();
      return;
    }
    if (e.button !== 0 || !this.down || Math.hypot(e.clientX - this.down[0], e.clientY - this.down[1]) > 4) return;
    this.aim(e);
    if (v.adding) {
      const at = this.placeFor(v.adding.step);
      if (at) this.on.place(at);
      return;
    }
    if (v.planes) {
      const h = this.hit();
      const f = h ? this.faceAt(h) : null;
      const key = f ? "face" : h ? null : this.planeAt();
      if (key) this.on.planePick(key, f);
      return;
    }
    if (v.edges) return this.on.edgePick(this.edgeAt(e));
    const h = this.hit();
    if (v.tool === "measure") {
      if (h) this.on.point(this.study(h.point));
      return;
    }
    if (v.tool === "face") return this.on.face(h ? this.faceAt(h) : null);
    if (!h) return this.on.select(null);
    // the step whose shape the picked point lies on, the later one when two do
    const p = this.study(h.point);
    let best: { id: string; d: number } | null = null;
    for (const s of v.steps)
      for (const c of v.placed[s.id]?.copies ?? ghostCopies(s, v.steps[0])) {
        const d = distanceTo(p, { shape: s.shape, size: v.placed[s.id]?.size ?? s.size }, middle(c, v.placed[s.id]?.offset ?? [0, 0, 0]));
        if (!best || d < best.d - 0.02) best = { id: s.id, d };
      }
    this.on.select(best?.id ?? null);
  };
}
