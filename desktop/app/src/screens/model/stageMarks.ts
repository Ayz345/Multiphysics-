/**
 * What the model station draws on the stage beyond the layer API: per-part
 * labels of what is computed there (several small pills stacked on one part),
 * thin lines between parts that a computation couples, and the screen
 * position of a part (for the "model is being built" lines).
 *
 * Composed here, not in Stage.ts: the objects are added to the stage's public
 * `scene` as one group and removed with it; the stage draws them with its own
 * renderers, on demand (one invalidate per change, no loop).
 */
import * as THREE from "three";
import { CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import type { Scene, SceneBody } from "../../api";
import { stage } from "../../stage/Stage";
import { toStage } from "../../stage/types";

export interface PartLabel {
  body: string;
  pills: string[];
}

export interface Link {
  a: string;
  b: string;
}

function centre(b: SceneBody): THREE.Vector3 {
  return new THREE.Vector3(...toStage(b.centre_m ?? [0, 0, 0]));
}

/** half extents in stage axes (study z is stage y) */
function extent(b: SceneBody): THREE.Vector3 {
  const e = b.extent_m ?? [0.01, 0.01, 0.01];
  return new THREE.Vector3(e[0], e[2], e[1]);
}

export class ModelMarks {
  private group = new THREE.Group();
  private attached = false;

  private attach() {
    if (!this.attached) {
      stage.scene.add(this.group);
      this.attached = true;
    }
  }

  /** replace everything this layer draws */
  set(scene: Scene | null, labels: PartLabel[], links: Link[], opts: { stagger?: boolean } = {}) {
    this.clearChildren();
    if (!scene) return;
    this.attach();
    const byName = new Map(scene.bodies.map((b) => [b.name, b]));
    const named = labels.length > 1;
    const placed: { at: THREE.Vector3; r: number; body: SceneBody }[] = [];
    const leaders: number[] = [];
    labels.forEach((l, i) => {
      const b = byName.get(l.body);
      if (!b || !l.pills.length) return;
      // the CSS2D renderer owns the outer element's transform; the inner one fades in
      const el = document.createElement("div");
      el.className = "mdl-label";
      el.dataset.body = l.body;
      const inner = document.createElement("div");
      inner.className = "mdl-label-in";
      if (opts.stagger) inner.style.animationDelay = `${120 + i * 70}ms`;
      if (named) {
        const n = document.createElement("span");
        n.className = "mdl-pill-name";
        n.textContent = l.body;
        inner.append(n);
      }
      for (const p of l.pills) {
        const s = document.createElement("span");
        s.className = "mdl-pill";
        s.textContent = p;
        inner.append(s);
      }
      el.append(inner);
      const o = new CSS2DObject(el);
      const e = extent(b);
      const r = Math.max(e.x, e.y, e.z);
      const at = centre(b).add(new THREE.Vector3(0, e.y + r * 0.22, 0));
      // a part inside another (a pellet in its cladding) would put its label on the other's:
      // it goes beside the outer part instead, with a thin leader to its own centre
      const clash = placed.find((q) => q.at.distanceTo(at) < Math.max(q.r, r) * 0.6);
      if (clash) {
        const outer = [clash.body, b].reduce((x, y) => (Math.max(...extent(x).toArray()) >= Math.max(...extent(y).toArray()) ? x : y));
        const oc = centre(outer);
        const oe = extent(outer);
        const side = placed.filter((q) => q.body !== clash.body && q.at.x > oc.x).length;
        at.set(oc.x + oe.x + Math.max(oe.x, oe.y) * 0.45, oc.y - side * oe.y * 0.35, oc.z);
        const c = centre(b);
        leaders.push(c.x, c.y, c.z, at.x, at.y, at.z);
      }
      o.position.copy(at);
      placed.push({ at: at.clone(), r, body: b });
      this.group.add(o);
    });
    const pts: number[] = [];
    for (const k of links) {
      const a = byName.get(k.a);
      const b = byName.get(k.b);
      if (!a || !b) continue;
      const p = centre(a);
      const q = centre(b);
      if (p.distanceTo(q) < 1e-6 * Math.max(1, p.length())) {
        // one part inside the other: the coupling crosses from the inner centre to the outer wall
        const [inner, outer] = Math.max(...extent(a).toArray()) <= Math.max(...extent(b).toArray()) ? [a, b] : [b, a];
        const c = centre(inner);
        const w = centre(outer).add(new THREE.Vector3(-extent(outer).x, 0, 0));
        pts.push(c.x, c.y, c.z, w.x, w.y, w.z);
        continue;
      }
      pts.push(p.x, p.y, p.z, q.x, q.y, q.z);
    }
    if (leaders.length) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(leaders, 3));
      const lead = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.28, depthTest: false, depthWrite: false }));
      lead.renderOrder = 7;
      this.group.add(lead);
    }
    if (pts.length) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
      const line = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.42, depthTest: false, depthWrite: false }));
      line.renderOrder = 7;
      this.group.add(line);
      // a small dot where each line meets a part
      const dots = new THREE.Points(g.clone(), new THREE.PointsMaterial({ color: 0xffffff, size: 4, sizeAttenuation: false, transparent: true, opacity: 0.7, depthTest: false }));
      dots.renderOrder = 7;
      this.group.add(dots);
    }
    stage.invalidate();
  }

  /** the label elements now on screen (for the C3 -> C4 gather) */
  labelElements(): HTMLElement[] {
    return this.group.children.filter((c): c is CSS2DObject => c instanceof CSS2DObject).map((c) => c.element);
  }

  private clearChildren() {
    for (const c of [...this.group.children]) {
      this.group.remove(c);
      if (c instanceof CSS2DObject) c.element.remove();
      const m = c as THREE.Mesh;
      m.geometry?.dispose?.();
      (m.material as THREE.Material | undefined)?.dispose?.();
    }
  }

  dispose() {
    this.clearChildren();
    if (this.attached) stage.scene.remove(this.group);
    this.attached = false;
    stage.invalidate();
  }
}

/**
 * Screen position (CSS px) of each part's centre with the camera as last
 * drawn, and of the whole system's middle under "*". Parts behind the camera
 * are left out.
 */
export function partPoints(scene: Scene | null): Map<string, { x: number; y: number }> {
  const out = new Map<string, { x: number; y: number }>();
  const host = document.querySelector(".stage");
  if (!scene || !host) return out;
  const r = host.getBoundingClientRect();
  stage.camera.updateMatrixWorld();
  const sum = new THREE.Vector3();
  let n = 0;
  const put = (name: string, v: THREE.Vector3) => {
    const p = v.clone().project(stage.camera);
    if (p.z > 1 || p.z < -1) return;
    out.set(name, { x: r.left + ((p.x + 1) / 2) * r.width, y: r.top + ((1 - p.y) / 2) * r.height });
  };
  for (const b of scene.bodies) {
    const c = centre(b);
    sum.add(c);
    n++;
    put(b.name, c);
  }
  if (n) put("*", sum.divideScalar(n));
  return out;
}
