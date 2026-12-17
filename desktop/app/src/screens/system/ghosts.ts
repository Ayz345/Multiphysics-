/**
 * Previews the stage cannot draw from the scene, because they are not bodies
 * yet: a layered part's half section while its rings are typed, a part turned
 * before the turn is kept, a repeat's copies before the rule is kept.
 *
 * A ghost group lives in the stage's scene; every change asks for ONE frame
 * (stage.invalidate()), nothing animates on its own, so idle stays idle.
 * Monochrome: rings differ in lightness only (colour is data).
 */
import * as THREE from "three";
import { stage } from "../../stage/Stage";
import { glassFragment, glassVertex } from "../../stage/shaders";
import { toStage } from "../../stage/types";

export interface GhostBody {
  shape: "box" | "tube" | "sphere";
  /** full sizes in metres, keys as geometry.scene size_m */
  sizeM: Record<string, number>;
  /** centre, study metres */
  centreM: [number, number, number];
  /** a turn in study axes, degrees */
  turn?: { axis: [number, number, number]; angle: number } | null;
  strength?: number;
}

export interface GhostSection {
  shape: "sphere" | "tube";
  centreM: [number, number, number];
  /** ring outer radii from the inside out, metres */
  radii: number[];
  /** tube length, metres */
  lengthM?: number;
  /** the ring being typed */
  active: number | null;
}

const glass = (alpha: number) =>
  new THREE.ShaderMaterial({
    vertexShader: glassVertex,
    fragmentShader: glassFragment,
    uniforms: { uTint: { value: new THREE.Color(0xffffff) }, uAlpha: { value: alpha }, uGlow: { value: 0.25 } },
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
const line = (opacity: number) => new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity, depthWrite: false });

function dispose(o: THREE.Object3D) {
  o.traverse((x) => {
    const m = x as THREE.Mesh;
    m.geometry?.dispose();
    const mat = m.material as THREE.Material | THREE.Material[] | undefined;
    if (Array.isArray(mat)) mat.forEach((y) => y.dispose());
    else mat?.dispose();
  });
}

export class Ghosts {
  private group = new THREE.Group();
  constructor() {
    this.group.renderOrder = 3;
    stage.scene.add(this.group);
  }
  private reset() {
    for (const c of [...this.group.children]) {
      this.group.remove(c);
      dispose(c);
    }
  }
  clear() {
    if (!this.group.children.length) return;
    this.reset();
    stage.invalidate();
  }
  destroy() {
    this.reset();
    stage.scene.remove(this.group);
    stage.invalidate();
  }

  /** whole bodies: a part turned, a repeat's copies */
  bodies(list: GhostBody[]) {
    this.reset();
    for (const g of list) {
      const geo = bodyGeometry(g);
      const root = new THREE.Group();
      root.position.set(...toStage(g.centreM));
      if (g.turn && g.turn.angle) {
        const ax = new THREE.Vector3(...toStage(g.turn.axis));
        if (ax.lengthSq() > 0) root.quaternion.setFromAxisAngle(ax.normalize(), (g.turn.angle * Math.PI) / 180);
      }
      const s = g.strength ?? 1;
      root.add(new THREE.Mesh(geo, glass(0.9 * s)));
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 24), line(0.5 * s));
      edges.renderOrder = 4;
      root.add(edges);
      this.group.add(root);
    }
    stage.invalidate();
  }

  /** a layered part as a half section: rings from the inside out, the cut facing the camera */
  section(s: GhostSection) {
    this.reset();
    const root = new THREE.Group();
    root.position.set(...toStage(s.centreM));
    root.rotation.y = THREE.MathUtils.degToRad(36); // the A2 camera's azimuth: the cut faces it
    const n = s.radii.length;
    let rmin = 0;
    s.radii.forEach((rmax, i) => {
      if (!(rmax > rmin)) return;
      const active = s.active === i;
      // the cut face: lighter towards the outside, the ring being typed lightest
      const shade = active ? 0.62 : 0.2 + 0.24 * (n > 1 ? i / (n - 1) : 0);
      const face = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: shade, depthWrite: false, side: THREE.DoubleSide });
      const surf = glass(active ? 1.1 : 0.7);
      const edge = line(active ? 0.9 : 0.42);
      if (s.shape === "sphere") {
        root.add(new THREE.Mesh(new THREE.SphereGeometry(rmax, 72, 36, Math.PI, Math.PI), surf));
        root.add(new THREE.Mesh(new THREE.RingGeometry(rmin, rmax, 96, 1), face));
        root.add(circle(rmax, edge, "xy"));
      } else {
        const h = Math.max(1e-4, s.lengthM ?? rmax * 2);
        root.add(new THREE.Mesh(new THREE.CylinderGeometry(rmax, rmax, h, 72, 1, true, Math.PI / 2, Math.PI), surf));
        for (const sign of [1, -1]) {
          const cap = new THREE.RingGeometry(rmin, rmax, 72, 1, 0, Math.PI);
          cap.rotateX(-Math.PI / 2);
          cap.translate(0, (sign * h) / 2, 0);
          root.add(new THREE.Mesh(cap, face));
          // the cut through the wall, both sides of the axis
          const strip = new THREE.PlaneGeometry(rmax - rmin, h);
          strip.translate((sign * (rmax + rmin)) / 2, 0, 0);
          root.add(new THREE.Mesh(strip, face));
        }
        const pts: number[] = [];
        for (const sign of [1, -1]) pts.push(sign * rmax, -h / 2, 0, sign * rmax, h / 2, 0);
        root.add(new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)), edge));
        root.add(halfCircle(rmax, h / 2, edge));
        root.add(halfCircle(rmax, -h / 2, edge));
      }
      rmin = rmax;
    });
    this.group.add(root);
    stage.invalidate();
  }
}

function circle(r: number, mat: THREE.LineBasicMaterial, _plane: "xy") {
  const pts: number[] = [];
  const n = 128;
  for (let i = 0; i < n; i++) {
    const a0 = (i / n) * Math.PI * 2;
    const a1 = ((i + 1) / n) * Math.PI * 2;
    pts.push(Math.cos(a0) * r, Math.sin(a0) * r, 0, Math.cos(a1) * r, Math.sin(a1) * r, 0);
  }
  const l = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)), mat);
  l.renderOrder = 5;
  return l;
}

/** the back half of a horizontal circle (z <= 0), at height y */
function halfCircle(r: number, y: number, mat: THREE.LineBasicMaterial) {
  const pts: number[] = [];
  const n = 64;
  for (let i = 0; i < n; i++) {
    const a0 = (i / n) * Math.PI;
    const a1 = ((i + 1) / n) * Math.PI;
    pts.push(Math.cos(a0) * r, y, -Math.sin(a0) * r, Math.cos(a1) * r, y, -Math.sin(a1) * r);
  }
  const l = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)), mat);
  l.renderOrder = 5;
  return l;
}

/** stage-axis geometry of a body (study z is up: a tube's axis and a box's height) */
function bodyGeometry(g: GhostBody): THREE.BufferGeometry {
  const s = g.sizeM;
  const v = (k: string) => Math.max(1e-4, s[k] ?? 0);
  if (g.shape === "box") return new THREE.BoxGeometry(v("x"), v("z"), v("y"));
  const ro = v("outer_diameter") / 2;
  const ri = Math.max(0, (s.inner_diameter ?? 0) / 2);
  if (g.shape === "tube") {
    if (ri > 1e-4 && ri < ro * 0.995) {
      const shape = new THREE.Shape();
      shape.absarc(0, 0, ro, 0, Math.PI * 2, false);
      const hole = new THREE.Path();
      hole.absarc(0, 0, ri, 0, Math.PI * 2, true);
      shape.holes.push(hole);
      const geo = new THREE.ExtrudeGeometry(shape, { depth: v("length"), bevelEnabled: false, curveSegments: 48 });
      geo.translate(0, 0, -v("length") / 2);
      geo.rotateX(-Math.PI / 2);
      return geo;
    }
    return new THREE.CylinderGeometry(ro, ro, v("length"), 64, 1);
  }
  return new THREE.SphereGeometry(ro, 48, 32);
}
