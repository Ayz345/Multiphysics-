/**
 * The stage: one three.js scene that is the app's background for every screen.
 * Screens do not change; the camera moves.
 *
 * RENDER ON DEMAND ONLY. There is no animation loop.
 * Anything that changes the picture calls `invalidate()`, which schedules one
 * frame. Tweens keep scheduling frames only while they run. `renderCount`
 * counts frames so the idle cost can be measured (window.__stage.renderCount).
 * `setQuiet(true)` (during runs) caps redraws at 5 per second.
 *
 * Screens add behaviour without editing this file through layers (see
 * `layer(id)` and stage/layers.ts): per-body style (tint, emphasis, glow,
 * solid colour), markers attached to a body, a value scale with its legend,
 * pick modes (body, face, point) and camera presets.
 */
import * as THREE from "three";
import { CSS2DObject, CSS2DRenderer } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { easeInOutCubic, easeOutCubic, motionTokens } from "../design/tokens";
import { glassFragment, glassVertex, gridFragment, gridVertex, horizonFragment, horizonVertex, poolFragment, poolVertex, thermalFragment, thermalVertex } from "./shaders";
import { scaleGradient, scaleHex, scaleRgb } from "./colorScale";
import { glassTone, lighten } from "./materialTone";
import { toStage, toStudy, type DimensionSpec, type StageBody, type StageMode } from "./types";
import type { BodyProfile, BodyStyle, CameraPreset, Marker, PickHit, PickMode, ValueScale } from "./layers";

interface CamState {
  target: THREE.Vector3;
  azim: number; // radians, 0 = looking along -z
  elev: number; // radians
  dist: number;
  /** where the target sits on screen, 0..1 of the width (0.5 = centre) */
  cx: number;
  cy: number;
}

interface Tween {
  start: number;
  dur: number;
  ease: (t: number) => number;
  step: (k: number) => void;
  done?: () => void;
}

interface BodyView {
  data: StageBody;
  /** the dims currently drawn (tweened toward data) */
  shown: StageBody;
  group: THREE.Group;
  meshes: THREE.Mesh[];
  edges: THREE.LineSegments | null;
  uniforms: { uTint: { value: THREE.Color }; uAlpha: { value: number }; uGlow: { value: number } };
  /** a part coloured by its result: tinted glass */
  thermalU: ThermalUniforms;
  thermalMat: THREE.ShaderMaterial;
  glassMat: THREE.ShaderMaterial;
  /** the profile texture now drawn and what it was built from */
  profileTex: THREE.DataTexture | null;
  profileKey: string;
  /** how many other parts enclose this one (the inner glass is more opaque) */
  depth: number;
  appear: number; // 0..1
  dims: THREE.Group;
  dimLabels: CSS2DObject[];
  markers: THREE.Group;
  /** one face outlined by name (a layer's style.face): a brighter rim and a faint fill, in the body's frame */
  faceMark?: THREE.Group | null;
  faceKey?: string;
}

interface ThermalUniforms {
  uColor: { value: THREE.Vector3 };
  uAlpha: { value: number };
  uGlow: { value: number };
  uProfile: { value: THREE.Texture | null };
  uMode: { value: number };
  uAxis: { value: THREE.Vector3 };
  uLo: { value: number };
  uHi: { value: number };
}

/**
 * Where the system sits (setFraming): the target at (cx, cy) of the viewport by the
 * camera's view offset; zoom as the proposal's (distance = radius / sin(fov/2) * 0.72 * zoom).
 * room: the rectangle a card leaves (px); the system sits in its middle and its drawn box takes
 * `fill` of the room's height (never more than 0.78). clearLeft: the drawn box keeps 40 px clear
 * of this x (px): the camera steps back until it does.
 */
export interface Framing {
  cx?: number;
  cy?: number;
  zoom?: number;
  room?: { left: number; top: number; right: number; bottom: number } | null;
  fill?: number;
  clearLeft?: number | null;
  /** the drawn box's height at most this share of the viewport (0.78 when not given) */
  maxH?: number;
}

/** Home's own system (Stage.setShowcase) */
export interface Showcase {
  /** what it is (a study path, a run folder): the same key does not turn in again */
  key: string;
  bodies: StageBody[];
  /** per body, as a layer's: a value on `scale` tints it */
  styles?: Record<string, BodyStyle>;
  scale?: ValueScale | null;
  /** where it sits (fractions of the viewport) and how close */
  cx?: number;
  cy?: number;
  zoom?: number;
  /** Home's left column ends here (px): the system keeps 40 px clear of it */
  clearLeft?: number | null;
}
const SHOWCASE_LAYER = "__showcase";
/** glass alpha by how deep a part is nested (0.55-0.9); its edges 0.45 */
const GLASS_ALPHA = [0.62, 0.76, 0.9];
const GLASS_EDGE = 0.45;
const NEUTRAL_POOL = "#cbd5e1";
/** the swap-in when the system changes: 0.93 -> 1 in scale, -0.18 -> 0 rad, 260 ms */
const SWAP_MS = 260;
const PROFILE_TEXELS = 256;

const HORIZON_R = 10;
const PARTS_AZIM = THREE.MathUtils.degToRad(36);
const PARTS_ELEV = THREE.MathUtils.degToRad(24);
const FOV = 30;
const QUIET_MS = 200; // 5 frames per second

export class Stage {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(FOV, 1, 0.001, 2000);
  renderCount = 0;
  reduceMotion = false;

  private renderer: THREE.WebGLRenderer | null = null;
  private labels: CSS2DRenderer | null = null;
  private host: HTMLElement | null = null;
  private frameQueued = false;
  private quiet = false;
  private lastFrame = 0;
  private tweens = new Set<Tween>();
  private ro: ResizeObserver | null = null;
  private w = 1;
  private h = 1;

  private cam: CamState = { target: new THREE.Vector3(0, 0.9, -6), azim: 0, elev: THREE.MathUtils.degToRad(-3.1), dist: 10, cx: 0.5, cy: 0.5 };
  private camTween: Tween | null = null;
  private lastPreset: { name: CameraPreset; body?: string } = { name: "frame" };

  private mode: StageMode = "home";
  private horizon: THREE.Mesh;
  private horizonU = { uOpacity: { value: 0 }, uPhase: { value: Math.PI - 0.5 } };
  private grid: THREE.Mesh;
  private gridU = { uCell: { value: 0.05 }, uFade: { value: 2 }, uCenter: { value: new THREE.Vector2() }, uOpacity: { value: 0 } };
  /** the pool of light under the system */
  private pool: THREE.Mesh;
  private poolU = { uColor: { value: new THREE.Color(NEUTRAL_POOL) }, uIntensity: { value: 0 } };
  private poolBase = 0.15;
  /** a screen's framing (setFraming); null: the presets' own */
  private framing: Framing | null = null;
  /** a room the system keeps to whatever the preset or the screen's framing (setKeepClear); null: none */
  private keep: Framing["room"] = null;
  /** the swap-in offsets, applied to the camera (azimuth, distance factor) */
  private swap = { az: 0, k: 1 };
  private swapTween: Tween | null = null;
  /** Home holds the lean while a run is live */
  private leanBlocked = false;
  private leanAt = 0;
  private rotateFns = new Set<() => void>();
  private bodyRoot = new THREE.Group();
  /** where a new part will appear: a faint cross on the ground, shown only while there are no parts */
  private origin: THREE.LineSegments;
  private bodies = new Map<string, BodyView>();
  private dimSpec: DimensionSpec | null = null;
  private focusId: string | null = null;
  private hoverId: string | null = null;
  /* Home's own system (setShowcase) and the bodies screens gave meanwhile */
  private studyList: StageBody[] = [];
  private showcase: Showcase | null = null;
  private showing = false;
  private showScale: ValueScale | null = null;
  private leanNow = { az: 0, el: 0 };
  private leanTo = { az: 0, el: 0 };
  private scaleEl: HTMLElement | null = null;
  private legendEl: HTMLElement | null = null;
  private scaleText = "";
  private raycaster = new THREE.Raycaster();
  private framedOffsetX = 0.7;

  /* layers */
  private styleLayers = new Map<string, Record<string, BodyStyle>>();
  private markerLayers = new Map<string, Marker[]>();
  private valueScale: ValueScale | null = null;
  /** pick registrations, newest last: one owner releasing its own never resets another's */
  private picks: { owner: string; mode: PickMode; handler: ((hit: PickHit | null) => void) | null }[] = [];
  private pickMark: THREE.Object3D | null = null;
  /** pick-through: a second click on the same spot takes the part behind (a nested part) */
  private lastClick: { x: number; y: number; t: number; ids: string[]; index: number } | null = null;
  private get pickMode(): PickMode {
    return this.picks[this.picks.length - 1]?.mode ?? "body";
  }
  private get pickHandler() {
    return this.picks[this.picks.length - 1]?.handler ?? null;
  }
  /** kept for A2: called with a body id (or null) on a click in body mode */
  pickListener: ((id: string | null) => void) | null = null;

  /* pointer */
  private drag: { x: number; y: number; azim: number; elev: number; moved: boolean } | null = null;

  constructor() {
    this.scene.background = null;
    const hemi = new THREE.HemisphereLight(0xffffff, 0x1a1a1e, 1.1);
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(-3, 6, 4);
    const rim = new THREE.DirectionalLight(0xffffff, 0.5);
    rim.position.set(4, 2, -5);
    this.scene.add(hemi, key, rim);

    const hg = new THREE.CylinderGeometry(HORIZON_R, HORIZON_R, 0.4, 256, 1, true);
    this.horizon = new THREE.Mesh(
      hg,
      new THREE.ShaderMaterial({ vertexShader: horizonVertex, fragmentShader: horizonFragment, uniforms: this.horizonU, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }),
    );
    this.horizon.renderOrder = -2;
    this.scene.add(this.horizon);

    const gg = new THREE.PlaneGeometry(1, 1);
    gg.rotateX(-Math.PI / 2);
    this.grid = new THREE.Mesh(gg, new THREE.ShaderMaterial({ vertexShader: gridVertex, fragmentShader: gridFragment, uniforms: this.gridU, transparent: true, depthWrite: false }));
    this.grid.renderOrder = -1;
    this.scene.add(this.grid);
    const pg = new THREE.PlaneGeometry(1, 1);
    pg.rotateX(-Math.PI / 2);
    this.pool = new THREE.Mesh(pg, new THREE.ShaderMaterial({ vertexShader: poolVertex, fragmentShader: poolFragment, uniforms: this.poolU, transparent: true, depthWrite: false }));
    this.pool.renderOrder = -1;
    this.pool.visible = false;
    this.scene.add(this.pool);
    this.scene.add(this.bodyRoot);

    const op: number[] = [-1, 0, 0, -0.35, 0, 0, 0.35, 0, 0, 1, 0, 0, 0, 0, -1, 0, 0, -0.35, 0, 0, 0.35, 0, 0, 1];
    for (let i = 0; i < 64; i++) {
      const a0 = (i / 64) * Math.PI * 2;
      const a1 = ((i + 1) / 64) * Math.PI * 2;
      op.push(Math.cos(a0) * 0.62, 0, Math.sin(a0) * 0.62, Math.cos(a1) * 0.62, 0, Math.sin(a1) * 0.62);
    }
    const og = new THREE.BufferGeometry();
    og.setAttribute("position", new THREE.Float32BufferAttribute(op, 3));
    this.origin = new THREE.LineSegments(og, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, depthWrite: false }));
    this.scene.add(this.origin);
  }

  /* ------------------------------------------------------------ lifecycle */

  mount(host: HTMLElement) {
    if (this.host === host) return;
    this.host = host;
    const r = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power", preserveDrawingBuffer: false });
    r.setClearColor(0x000000, 0);
    r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    r.outputColorSpace = THREE.SRGBColorSpace;
    r.domElement.className = "stage-canvas";
    host.appendChild(r.domElement);
    this.renderer = r;
    const l = new CSS2DRenderer();
    l.domElement.className = "stage-labels";
    host.appendChild(l.domElement);
    this.labels = l;

    const c = r.domElement;
    c.addEventListener("pointerdown", this.onPointerDown);
    c.addEventListener("pointermove", this.onPointerMove);
    c.addEventListener("pointerup", this.onPointerUp);
    c.addEventListener("pointerleave", this.onPointerLeave);
    c.addEventListener("wheel", this.onWheel, { passive: false });
    c.addEventListener("dblclick", this.onDoubleClick);

    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    window.addEventListener("pointermove", this.onWindowPointer, { passive: true });
    window.addEventListener("blur", this.onWindowBlur);
    this.resize();
    this.setMode(this.mode, { instant: true });
  }

  unmount() {
    window.removeEventListener("pointermove", this.onWindowPointer);
    window.removeEventListener("blur", this.onWindowBlur);
    this.ro?.disconnect();
    this.renderer?.dispose();
    this.renderer?.domElement.remove();
    this.labels?.domElement.remove();
    this.renderer = null;
    this.labels = null;
    this.host = null;
  }

  /** DOM elements the stage writes into: the scale bar and the value legend. */
  setScaleElement(el: HTMLElement | null) {
    this.scaleEl = el;
    this.invalidate();
  }
  setLegendElement(el: HTMLElement | null) {
    this.legendEl = el;
    this.writeLegend();
  }

  private resize() {
    if (!this.host || !this.renderer || !this.labels) return;
    this.w = Math.max(1, this.host.clientWidth);
    this.h = Math.max(1, this.host.clientHeight);
    this.renderer.setSize(this.w, this.h, false);
    this.labels.setSize(this.w, this.h);
    this.camera.aspect = this.w / this.h;
    // a room or a column edge is in pixels: the framing is worked out again for the new size
    if (this.showing) this.frameShowcase({ instant: true });
    else if (this.framing && this.mode === "parts") this.applyFraming({ instant: true });
    else if (this.keep && this.mode === "parts" && this.lastPreset.name !== "focus") this.preset(this.lastPreset.name, { instant: true });
    this.invalidate();
  }

  /* ------------------------------------------------------------ frame scheduling */

  /** Ask for exactly one frame. Cheap to call many times. */
  invalidate() {
    if (this.frameQueued || !this.renderer) return;
    this.frameQueued = true;
    if (this.quiet) {
      const wait = Math.max(0, QUIET_MS - (performance.now() - this.lastFrame));
      window.setTimeout(() => requestAnimationFrame(this.frame), wait);
    } else requestAnimationFrame(this.frame);
  }

  /** During a run: at most 5 redraws per second, whatever asks for them. */
  setQuiet(on: boolean) {
    this.quiet = on;
    document.documentElement.dataset.quiet = String(on);
  }

  private frame = (now: number) => {
    this.frameQueued = false;
    this.lastFrame = now;
    // the pointer's lean, damped: frames only while it eases
    const dla = this.leanTo.az - this.leanNow.az;
    const dle = this.leanTo.el - this.leanNow.el;
    let leaning = false;
    if (Math.abs(dla) > 0.0004 || Math.abs(dle) > 0.0004) {
      const dt = Math.min(0.05, Math.max(0.001, (now - (this.leanAt || now - 16)) / 1000));
      const k = 1 - Math.exp(-8.5 * dt);
      this.leanNow.az += dla * k;
      this.leanNow.el += dle * k;
      leaning = true;
    } else {
      this.leanNow.az = this.leanTo.az;
      this.leanNow.el = this.leanTo.el;
    }
    this.leanAt = leaning ? now : 0;
    for (const tw of [...this.tweens]) {
      if (tw.start < 0) tw.start = now;
      const raw = tw.dur <= 0 ? 1 : Math.min(1, (now - tw.start) / tw.dur);
      tw.step(tw.ease(raw));
      if (raw >= 1) {
        this.tweens.delete(tw);
        tw.done?.();
      }
    }
    this.render();
    if (this.tweens.size || leaning) this.invalidate();
  };

  private tween(dur: number, ease: (t: number) => number, step: (k: number) => void, done?: () => void): Tween {
    const tw: Tween = { start: -1, dur, ease, step, done };
    this.tweens.add(tw);
    this.invalidate();
    return tw;
  }

  private cancel(tw: Tween | null) {
    if (tw) this.tweens.delete(tw);
  }

  private render() {
    if (!this.renderer || !this.labels) return;
    this.applyCamera();
    const om = this.origin.material as THREE.LineBasicMaterial;
    om.opacity = this.bodies.size ? 0 : this.gridU.uOpacity.value * 0.45;
    this.origin.visible = om.opacity > 0.001;
    // the pool of light comes and goes with the ground under the system
    const ground = Math.min(1, this.gridU.uOpacity.value / 0.9);
    this.poolU.uIntensity.value = this.poolBase * ground;
    this.pool.visible = this.bodies.size > 0 && ground > 0.01;
    this.renderer.render(this.scene, this.camera);
    this.labels.render(this.scene, this.camera);
    this.renderCount++;
    this.updateScaleBar();
  }

  /* ------------------------------------------------------------ camera */

  private applyCamera() {
    const c = this.cam;
    // Home's system leans with the pointer (zero elsewhere)
    const azim = c.azim + this.leanNow.az + this.swap.az;
    const elev = c.elev + this.leanNow.el;
    const p = new THREE.Vector3(Math.sin(azim) * Math.cos(elev), Math.sin(elev), Math.cos(azim) * Math.cos(elev)).multiplyScalar(c.dist * this.swap.k);
    this.camera.position.copy(c.target).add(p);
    this.camera.lookAt(c.target);
    this.camera.near = Math.max(0.0005, c.dist / 500);
    this.camera.far = Math.max(60, c.dist * 50);
    // Shift the projection so the target lands at (cx, cy) of the viewport.
    this.camera.setViewOffset(this.w, this.h, -(c.cx - 0.5) * this.w, (c.cy - 0.5) * this.h, this.w, this.h);
    this.camera.updateProjectionMatrix();
  }

  /** Animate the camera (900 ms ease-in-out). Under reduce motion: a 150 ms fade. */
  private moveCamera(to: Partial<CamState>, opts: { instant?: boolean; dur?: number } = {}) {
    this.cancel(this.camTween);
    const from: CamState = { ...this.cam, target: this.cam.target.clone() };
    const goal: CamState = { ...from, ...to, target: (to.target ?? from.target).clone() };
    if (opts.instant) {
      this.cam = goal;
      this.invalidate();
      return;
    }
    if (this.reduceMotion) {
      this.fadeCut(() => {
        this.cam = goal;
      });
      return;
    }
    let dAz = goal.azim - from.azim;
    dAz = Math.atan2(Math.sin(dAz), Math.cos(dAz));
    const logD0 = Math.log(from.dist);
    const logD1 = Math.log(goal.dist);
    this.camTween = this.tween(opts.dur ?? motionTokens.camera, easeInOutCubic, (k) => {
      this.cam.target.lerpVectors(from.target, goal.target, k);
      this.cam.azim = from.azim + dAz * k;
      this.cam.elev = from.elev + (goal.elev - from.elev) * k;
      this.cam.dist = Math.exp(logD0 + (logD1 - logD0) * k);
      this.cam.cx = from.cx + (goal.cx - from.cx) * k;
      this.cam.cy = from.cy + (goal.cy - from.cy) * k;
    });
  }

  private fadeCut(apply: () => void) {
    const el = this.host;
    if (!el) {
      apply();
      return;
    }
    el.style.transition = "opacity 75ms linear";
    el.style.opacity = "0";
    window.setTimeout(() => {
      apply();
      this.invalidate();
      el.style.opacity = "1";
    }, 75);
  }

  /* ------------------------------------------------------------ modes and presets */

  /**
   * home  — empty, faint horizon (screen 0)
   * void  — empty, horizon dimmer (A1)
   * parts — grid, scale bar, bodies framed on the right of the card (A2 onward)
   */
  setMode(mode: StageMode, opts: { instant?: boolean } = {}) {
    const prev = this.mode;
    this.mode = mode;
    // Home's system comes and goes with Home; it frames the camera itself
    if (mode === "home" && this.showcase) {
      this.syncShowcase({ arrive: prev !== "home", instant: opts.instant });
      return;
    }
    if (this.showing) this.syncShowcase({ instant: opts.instant });
    const dur = opts.instant ? 0 : this.reduceMotion ? motionTokens.reduced : motionTokens.camera;
    const h0 = this.horizonU.uOpacity.value;
    const g0 = this.gridU.uOpacity.value;
    const h1 = mode === "home" ? 1 : mode === "void" ? 0.55 : 0;
    const g1 = mode === "parts" ? 1 : 0;
    this.tween(dur, easeInOutCubic, (k) => {
      this.horizonU.uOpacity.value = h0 + (h1 - h0) * k;
      this.gridU.uOpacity.value = g0 + (g1 - g0) * k;
    });
    if (mode === "home") {
      this.moveCamera({ target: new THREE.Vector3(0, 0.9, -6), azim: 0, elev: THREE.MathUtils.degToRad(-3.1), dist: 10, cx: 0.5, cy: 0.5 }, opts);
      // the light on the horizon drifts in once on arrival, then rests (no idle animation)
      if (prev !== "home" || opts.instant) {
        const p0 = Math.PI - 0.42;
        const p1 = Math.PI - 0.04;
        this.horizonU.uPhase.value = p0;
        this.tween(this.reduceMotion || opts.instant ? 0 : 2600, easeOutCubic, (k) => {
          this.horizonU.uPhase.value = p0 + (p1 - p0) * k;
        });
      }
    } else if (mode === "void") {
      this.moveCamera({ target: new THREE.Vector3(0, 1.1, -6), azim: 0, elev: THREE.MathUtils.degToRad(-2.2), dist: 10, cx: 0.5, cy: 0.5 }, opts);
    } else this.preset(this.lastPreset.name === "focus" ? "frame" : this.lastPreset.name, { instant: opts.instant });
  }

  getMode() {
    return this.mode;
  }

  /** Where the framed system sits horizontally (fraction of width). Screens with a left card use ~0.7. */
  setFrameOffset(cx: number) {
    this.framedOffsetX = cx;
  }

  /**
   * Camera presets:
   *   frame         the whole system, right of the card (A2, A4)
   *   system-right  the system settles to the right and smaller: a witness (station B)
   *   centre        the system turns to the middle (C3, D2)
   *   focus         one body forward, the others step back (A3, chips) - opts.body
   */
  preset(name: CameraPreset, opts: { body?: string; instant?: boolean } = {}) {
    this.lastPreset = { name, body: opts.body };
    if (name === "focus" && opts.body) return this.focusBody(opts.body, opts);
    this.focusId = null;
    this.refreshEmphasis();
    const { center, radius } = this.bounds();
    this.updateGrid(center, radius);
    const d = this.fitDistance(radius);
    if (this.framing && (name === "frame" || name === "system-right")) return this.applyFraming(opts);
    if (this.keep && (name === "frame" || name === "system-right" || name === "centre")) return this.applyFraming(opts);
    // the witness stands in the middle of the room the question card leaves (tokens --content-left
    // and --card-q, which scale with the window), a little larger than before so it carries the
    // right half of a large window
    // (at 1280 the wide cards leave less room: the system steps back so it stays clear of the card)
    if (name === "system-right") return this.moveCamera({ target: center, azim: PARTS_AZIM + 0.25, elev: THREE.MathUtils.degToRad(18), dist: d * 1.62 * roomScale(this.w), cx: witnessX(this.w), cy: 0.52 }, opts);
    if (name === "centre") return this.moveCamera({ target: center, azim: PARTS_AZIM, elev: PARTS_ELEV, dist: d * 0.92 * Math.min(1.4, Math.max(1, 1600 / (this.w || 1600))), cx: this.w && this.w < 1500 ? 0.57 : 0.5, cy: this.w && this.w < 1500 ? 0.56 : 0.5 }, opts);
    this.moveCamera({ target: center, azim: PARTS_AZIM, elev: PARTS_ELEV, dist: d * roomScale(this.w), cx: Math.max(this.framedOffsetX, witnessX(this.w)), cy: 0.5 }, opts);
  }

  /**
   * A screen's framing: where the system sits and how large, by the camera's view
   * offset. It holds for the presets "frame" and "system-right" until null takes it back (the last
   * preset is then applied again).
   */
  setFraming(f: Framing | null, opts: { instant?: boolean } = {}) {
    this.framing = f;
    if (this.mode !== "parts") return;
    if (f) this.applyFraming(opts);
    else if (this.lastPreset.name !== "focus") this.preset(this.lastPreset.name, opts);
  }

  /**
   * A room (px) the system keeps to whatever else frames it: the assistant's open panel leaves the
   * upper right, higher when the panel is tall. It meets the screen's own framing room
   * when there is one, and holds for the presets "frame", "system-right" and "centre" until null
   * gives the stage back (the last preset is applied again; a screen's framing stays as it set it).
   */
  setKeepClear(room: Framing["room"], opts: { instant?: boolean } = {}) {
    this.keep = room ?? null;
    if (this.mode !== "parts") return;
    if (this.framing && !this.keep) this.applyFraming(opts);
    else if (this.lastPreset.name !== "focus") this.preset(this.lastPreset.name, opts);
  }

  private applyFraming(opts: { instant?: boolean } = {}) {
    const base = this.framing;
    const keep = this.keep;
    // the kept room: the room's middle carries the system (the screen's cx / cy give way)
    const f: Framing | null = keep ? { ...(base ?? {}), cx: undefined, cy: undefined, fill: base?.fill ?? 0.7, room: base?.room ? meetRooms(base.room, keep) : keep } : base;
    if (!f) return;
    this.focusId = null;
    this.refreshEmphasis();
    const { center, radius } = this.bounds();
    this.updateGrid(center, radius);
    // the witness's turn (system-right) stays when only the kept room frames it
    const turn = !base && this.lastPreset.name === "system-right";
    this.moveCamera(this.framed(f, center, radius, turn ? PARTS_AZIM + 0.25 : PARTS_AZIM, turn ? THREE.MathUtils.degToRad(18) : PARTS_ELEV), opts);
  }

  /** the camera for a framing: cx, cy from the room or given; the distance from zoom, the room's fill and the limits */
  private framed(f: Framing, center: THREE.Vector3, radius: number, azim: number, elev: number): CamState {
    const w = this.w || 1;
    const h = this.h || 1;
    const room = f.room ?? null;
    const cx = f.cx ?? (room ? (room.left + room.right) / 2 / w : 0.5);
    // Framing.cy is measured from the top (as the proposal's); the camera state's cy from the bottom
    const cy = 1 - (f.cy ?? (room ? (room.top + room.bottom) / 2 / h : 0.5));
    const half = THREE.MathUtils.degToRad(FOV / 2);
    const cam: CamState = { target: center.clone(), azim, elev, dist: (radius / Math.sin(half)) * 0.72 * (f.zoom ?? 1.28), cx, cy };
    const box = this.boundsBox();
    if (room) {
      // the drawn box takes `fill` of the room's height and stays inside 0.92 of its width
      const fill = Math.min(0.78, f.fill ?? 0.7);
      const roomH = Math.max(40, room.bottom - room.top);
      const roomW = Math.max(40, room.right - room.left);
      for (let i = 0; i < 6; i++) {
        const r = this.projectBox(box, cam);
        const k = Math.max((r.bottom - r.top) / (fill * roomH), (r.right - r.left) / (0.92 * roomW));
        if (!Number.isFinite(k) || Math.abs(k - 1) < 0.01) break;
        cam.dist *= k;
      }
    }
    // never more than 0.78 of the height it stands in; clear of a column on its left by 40 px
    const maxH = (f.maxH ?? 0.78) * (room ? Math.max(40, room.bottom - room.top) / h : 1) * h;
    for (let i = 0; i < 40; i++) {
      const r = this.projectBox(box, cam);
      const tooTall = r.bottom - r.top > maxH;
      const tooNear = f.clearLeft !== undefined && f.clearLeft !== null && r.left < f.clearLeft + 40;
      if (!tooTall && !tooNear) break;
      cam.dist *= 1.05;
    }
    return cam;
  }

  /** the union of the parts' boxes (stage metres) */
  private boundsBox(): THREE.Box3 {
    const box = new THREE.Box3();
    if (!this.bodies.size) return box.setFromCenterAndSize(new THREE.Vector3(0, 0.05, 0), new THREE.Vector3(0.3, 0.1, 0.3));
    for (const b of this.bodies.values()) box.union(this.bodyBox(b.data));
    return box;
  }

  /** where a box lands on screen (px) for a camera state, the lean and the swap left out */
  private projectBox(box: THREE.Box3, c: CamState): { left: number; right: number; top: number; bottom: number } {
    const cam = new THREE.PerspectiveCamera(FOV, (this.w || 1) / (this.h || 1), Math.max(0.0005, c.dist / 500), Math.max(60, c.dist * 50));
    const p = new THREE.Vector3(Math.sin(c.azim) * Math.cos(c.elev), Math.sin(c.elev), Math.cos(c.azim) * Math.cos(c.elev)).multiplyScalar(c.dist);
    cam.position.copy(c.target).add(p);
    cam.lookAt(c.target);
    cam.setViewOffset(this.w, this.h, -(c.cx - 0.5) * this.w, (c.cy - 0.5) * this.h, this.w, this.h);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld();
    const out = { left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity };
    for (let i = 0; i < 8; i++) {
      const v = new THREE.Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(cam);
      const x = ((v.x + 1) / 2) * this.w;
      const y = ((1 - v.y) / 2) * this.h;
      out.left = Math.min(out.left, x);
      out.right = Math.max(out.right, x);
      out.top = Math.min(out.top, y);
      out.bottom = Math.max(out.bottom, y);
    }
    return out;
  }

  /** where the system is drawn now (px): tests and the evidence shots */
  drawnBox(): { left: number; right: number; top: number; bottom: number } | null {
    if (!this.bodies.size) return null;
    return this.projectBox(this.boundsBox(), this.cam);
  }

  /** Frame every body (or a default empty view) on the right of the card. */
  frameAll(opts: { instant?: boolean } = {}) {
    this.preset("frame", opts);
  }

  /** Bring one body to the front; the others step back (A2 while sizing, chips, A3). */
  focusBody(id: string, opts: { instant?: boolean } = {}) {
    const b = this.bodies.get(id);
    if (!b) return;
    this.lastPreset = { name: "focus", body: id };
    this.focusId = id;
    this.refreshEmphasis();
    const s = new THREE.Sphere();
    this.bodyBox(b.data).getBoundingSphere(s);
    this.moveCamera({ target: s.center.clone(), dist: this.fitDistance(s.radius) * 1.15, cx: this.framedOffsetX, elev: PARTS_ELEV, azim: PARTS_AZIM }, opts);
  }

  /**
   * Frame a sphere given in study metres (centre, radius), right of the card:
   * for what a screen draws that is not a body yet (a layered part before it is
   * added, a repeat's copies) or for a group of bodies.
   */
  frameSphere(centre: [number, number, number], radius: number, opts: { instant?: boolean } = {}) {
    this.lastPreset = { name: "frame" };
    this.focusId = null;
    this.refreshEmphasis();
    const target = new THREE.Vector3(...toStage(centre));
    this.moveCamera({ target, azim: PARTS_AZIM, elev: PARTS_ELEV, dist: this.fitDistance(Math.max(radius, 0.005)), cx: this.framedOffsetX, cy: 0.5 }, opts);
  }

  private fitDistance(radius: number) {
    const vfov = THREE.MathUtils.degToRad(FOV);
    const hfov = 2 * Math.atan(Math.tan(vfov / 2) * (this.w / this.h));
    const hUsable = 2 * Math.atan(Math.tan(hfov / 2) * 0.5); // the card covers the left half
    const usable = Math.min(vfov * 0.86, hUsable);
    return (radius / Math.sin(usable / 2)) * 1.18;
  }

  private bounds(): { center: THREE.Vector3; radius: number; ground: number } {
    if (!this.bodies.size) return { center: new THREE.Vector3(0, 0.05, 0), radius: 0.16, ground: 0 };
    const box = new THREE.Box3();
    for (const b of this.bodies.values()) box.union(this.bodyBox(b.data));
    const s = new THREE.Sphere();
    box.getBoundingSphere(s);
    return { center: s.center, radius: Math.max(s.radius, 0.005), ground: box.min.y };
  }

  private bodyBox(b: StageBody): THREE.Box3 {
    const e = extentOf(b);
    if (b.rot) {
      // a rotated body: bound by its circumscribed sphere
      const r = e.length();
      e.set(r, r, r);
    }
    const c = new THREE.Vector3(...b.pos);
    return new THREE.Box3(c.clone().sub(e), c.clone().add(e));
  }

  private updateGrid(center: THREE.Vector3, radius: number) {
    const { ground } = this.bounds();
    const cell = niceCell(radius * 0.42);
    this.gridU.uCell.value = cell;
    this.gridU.uFade.value = radius * 5;
    this.gridU.uCenter.value.set(center.x, center.z);
    this.grid.position.set(center.x, ground - radius * 0.002, center.z);
    this.grid.scale.setScalar(radius * 14);
    this.origin.position.set(center.x, ground + radius * 0.001, center.z);
    this.origin.scale.setScalar(cell * 0.5);
    this.scaleText = formatLength(cell);
    this.invalidate();
  }

  private updateScaleBar() {
    const el = this.scaleEl;
    if (!el) return;
    const show = this.mode === "parts" && this.gridU.uOpacity.value > 0.01;
    el.style.opacity = show ? String(Math.min(1, this.gridU.uOpacity.value)) : "0";
    if (!show) return;
    const cell = this.gridU.uCell.value;
    const a = this.cam.target.clone();
    const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0).normalize();
    const b = a.clone().addScaledVector(right, cell);
    a.project(this.camera);
    b.project(this.camera);
    const px = Math.abs(b.x - a.x) * 0.5 * this.w;
    const bar = el.querySelector<HTMLElement>("[data-bar]");
    const label = el.querySelector<HTMLElement>("[data-label]");
    if (bar) bar.style.width = `${Math.max(8, Math.min(240, px)).toFixed(1)}px`;
    if (label && label.textContent !== this.scaleText) label.textContent = this.scaleText;
  }

  /* ------------------------------------------------------------ bodies */

  /**
   * Replace the set of bodies. Diffed by id; size changes tween (the shape grows live).
   * While Home shows its own system (setShowcase), the list is kept and drawn
   * the moment the stage leaves Home.
   */
  setBodies(list: StageBody[]) {
    this.studyList = list;
    if (this.showing) return;
    this.applyBodies(list);
  }

  /* ------------------------------------------------------------ Home's system */

  /**
   * Home's own system (screen 0): the person's last study or run, or a shipped
   * example. Drawn only while the stage is in "home" mode; any other mode brings
   * back the bodies screens gave setBodies, whatever order effects run in. Its
   * styles and value scale belong to it alone: they leave with it.
   * null: Home shows the empty horizon, as before.
   */
  setShowcase(s: Showcase | null) {
    const before = this.showcase;
    this.showcase = s && s.bodies.length ? s : null;
    const same = !!before && !!this.showcase && before.key === this.showcase.key;
    this.syncShowcase({ arrive: !same });
  }

  /** Home holds the lean while a run is live */
  setLeanBlocked(on: boolean) {
    this.leanBlocked = on;
    if (on) this.releaseLean();
  }

  /** called once per drag that turns the system (Home's "Drag · Rotate" hint goes after the first) */
  onRotate(fn: () => void): () => void {
    this.rotateFns.add(fn);
    return () => this.rotateFns.delete(fn);
  }

  /** whether Home's system is on stage now (tests, the shots) */
  get showcaseShown(): string | null {
    return this.showing ? (this.showcase?.key ?? null) : null;
  }

  /**
   * The pointer leans the camera a little (horizontal +-0.085 rad, vertical
   * +-0.045, damped). Frames are drawn only while it eases. No lean while a run is live
   * (quiet, or Home's live run), the window is not focused, motion is reduced, a part is
   * dragged, or there is no system.
   */
  private leanOk(): boolean {
    return this.bodies.size > 0 && !this.quiet && !this.leanBlocked && !this.reduceMotion && !this.drag && (this.mode === "parts" || this.showing) && document.hasFocus();
  }

  private onWindowPointer = (ev: PointerEvent) => {
    if (!this.renderer) return;
    if (!this.leanOk()) return this.releaseLean();
    const x = Math.max(-1, Math.min(1, (ev.clientX / Math.max(1, window.innerWidth)) * 2 - 1));
    const y = Math.max(-1, Math.min(1, (ev.clientY / Math.max(1, window.innerHeight)) * 2 - 1));
    const az = x * 0.085;
    const el = y * 0.045;
    if (Math.abs(az - this.leanTo.az) < 0.0005 && Math.abs(el - this.leanTo.el) < 0.0005) return;
    this.leanTo = { az, el };
    this.invalidate();
  };

  private onWindowBlur = () => this.releaseLean();

  private releaseLean() {
    if (this.leanTo.az === 0 && this.leanTo.el === 0) return;
    this.leanTo = { az: 0, el: 0 };
    if (this.reduceMotion) this.leanNow = { az: 0, el: 0 };
    this.invalidate();
  }

  /** the swap-in: the new system settles from 0.93 to 1 and turns from -0.18 rad to rest (260 ms) */
  private swapIn() {
    this.cancel(this.swapTween);
    if (this.reduceMotion) {
      this.swap = { az: 0, k: 1 };
      return;
    }
    // the system turning by -0.18 rad is the camera turning by +0.18; 0.93 in scale is 1/0.93 in distance
    this.swap = { az: 0.18, k: 1 / 0.93 };
    this.swapTween = this.tween(SWAP_MS, easeOutCubic, (k) => {
      this.swap.az = 0.18 * (1 - k);
      this.swap.k = 1 / (0.93 + 0.07 * k);
    });
  }

  private syncShowcase(opts: { arrive?: boolean; instant?: boolean } = {}) {
    const want = this.mode === "home" && !!this.showcase;
    if (want) {
      const sc = this.showcase!;
      const first = !this.showing;
      this.showing = true;
      this.styleLayers.set(SHOWCASE_LAYER, sc.styles ?? {});
      this.showScale = sc.scale ?? null;
      const arrive = (first || !!opts.arrive) && !opts.instant;
      // another system: the old one goes at once and the new one swaps in
      this.applyBodies(sc.bodies, { instant: arrive || first });
      this.frameShowcase({ instant: true });
      if (arrive) this.swapIn();
      this.fadeHomeGround(opts.instant);
    } else if (this.showing) {
      this.showing = false;
      this.styleLayers.delete(SHOWCASE_LAYER);
      this.showScale = null;
      this.cancel(this.swapTween);
      this.swap = { az: 0, k: 1 };
      this.leanNow = { az: 0, el: 0 };
      this.leanTo = { az: 0, el: 0 };
      this.applyBodies(this.studyList);
      if (this.mode === "home") {
        this.fadeHomeGround(opts.instant);
        this.setMode("home", { instant: opts.instant });
      }
    }
  }

  /** the horizon under an empty Home; the grid under Home's system */
  private fadeHomeGround(instant?: boolean) {
    if (this.mode !== "home") return;
    const h0 = this.horizonU.uOpacity.value;
    const g0 = this.gridU.uOpacity.value;
    const h1 = this.showing ? 0 : 1;
    const g1 = this.showing ? 0.95 : 0;
    this.tween(instant ? 0 : this.reduceMotion ? motionTokens.reduced : motionTokens.camera, easeInOutCubic, (k) => {
      this.horizonU.uOpacity.value = h0 + (h1 - h0) * k;
      this.gridU.uOpacity.value = g0 + (g1 - g0) * k;
    });
  }

  /**
   * Home's system where Home's framing puts it (cx, cy, zoom; never over 78 % of the
   * height, clear of the left column), seen a little from above (the proposal's 36 deg, 24 deg).
   * It rests: no idle motion.
   */
  private frameShowcase(opts: { instant?: boolean } = {}) {
    this.focusId = null;
    const { center, radius } = this.bounds();
    this.updateGrid(center, radius);
    const sc = this.showcase;
    const goal = this.framed({ cx: sc?.cx ?? 0.68, cy: sc?.cy ?? 0.41, zoom: sc?.zoom ?? 1.28, clearLeft: sc?.clearLeft ?? null }, center, radius, PARTS_AZIM, PARTS_ELEV);
    this.moveCamera(goal, { instant: !!opts.instant || this.reduceMotion });
  }

  private applyBodies(list: StageBody[], opts: { instant?: boolean } = {}) {
    const seen = new Set<string>();
    if (opts.instant) for (const [id, v] of this.bodies) if (!list.some((b) => b.id === id)) this.dropBody(id, v);
    for (const b of list) {
      seen.add(b.id);
      const v = this.bodies.get(b.id);
      if (!v) this.addBody(b, opts.instant);
      else this.updateBody(v, b);
    }
    for (const [id, v] of this.bodies) if (!seen.has(id)) this.removeBody(id, v);
    if (this.focusId && !this.bodies.has(this.focusId)) this.focusId = null;
    this.updateDepths();
    this.refreshEmphasis();
    this.updateGround();
    this.rebuildMarkers();
    this.invalidate();
  }

  /** where a body's centre is on screen, in CSS pixels of the viewport (tests and screenshot walks) */
  projectBody(id: string): { x: number; y: number } | null {
    const v = this.bodies.get(id);
    if (!v || !this.renderer) return null;
    const p = new THREE.Vector3(...v.data.pos).project(this.camera);
    const r = this.renderer.domElement.getBoundingClientRect();
    return { x: r.left + ((p.x + 1) / 2) * r.width, y: r.top + ((1 - p.y) / 2) * r.height };
  }

  bodyIds(): string[] {
    return [...this.bodies.keys()];
  }

  /** Keep the grid under the lowest body while sizes change; spacing changes only on reframe. */
  private updateGround() {
    const { ground } = this.bounds();
    this.grid.position.y = ground - this.gridU.uFade.value * 0.0004;
  }

  /** Dimension lines and labels for the body whose size is being typed (A2), or null. */
  setDimensions(spec: DimensionSpec | null) {
    this.dimSpec = spec;
    for (const v of this.bodies.values()) this.buildDims(v);
    this.invalidate();
  }

  private addBody(b: StageBody, instant = false) {
    const uniforms = { uTint: { value: new THREE.Color(0xffffff) }, uAlpha: { value: 0 }, uGlow: { value: 0 } };
    const thermalU: ThermalUniforms = {
      uColor: { value: new THREE.Vector3(1, 1, 1) },
      uAlpha: { value: 0 },
      uGlow: { value: 0 },
      uProfile: { value: null },
      uMode: { value: 0 },
      uAxis: { value: new THREE.Vector3(1, 0, 0) },
      uLo: { value: 0 },
      uHi: { value: 1 },
    };
    const thermalMat = new THREE.ShaderMaterial({ vertexShader: thermalVertex, fragmentShader: thermalFragment, uniforms: thermalU as unknown as Record<string, THREE.IUniform>, transparent: true, depthWrite: false, side: THREE.DoubleSide });
    const group = new THREE.Group();
    group.userData.bodyId = b.id;
    const dims = new THREE.Group();
    const markers = new THREE.Group();
    const glassMat = new THREE.ShaderMaterial({ vertexShader: glassVertex, fragmentShader: glassFragment, uniforms, transparent: true, depthWrite: false, side: THREE.DoubleSide });
    const v: BodyView = { data: b, shown: { ...b }, group, meshes: [], edges: null, uniforms, thermalU, thermalMat, glassMat, profileTex: null, profileKey: "", depth: 0, appear: instant ? 1 : 0, dims, dimLabels: [], markers };
    group.add(dims);
    this.bodyRoot.add(group, markers);
    this.bodies.set(b.id, v);
    this.rebuild(v);
    if (instant) return;
    this.tween(this.reduceMotion ? motionTokens.reduced : motionTokens.card, easeOutCubic, (k) => {
      v.appear = k;
      this.applyAppearance(v);
    });
  }

  /** a part taken out at once (a system swapped for another) */
  private dropBody(id: string, v: BodyView) {
    this.bodies.delete(id);
    this.bodyRoot.remove(v.group, v.markers);
    this.disposeView(v);
  }

  private disposeView(v: BodyView) {
    disposeGroup(v.group);
    clearMarkers(v.markers);
    for (const l of v.dimLabels) l.element.remove();
    v.glassMat.dispose();
    v.thermalMat.dispose();
    v.profileTex?.dispose();
  }

  /** how deep each part is nested: a part inside another's box is drawn as more opaque glass */
  private updateDepths() {
    const views = [...this.bodies.values()];
    const boxes = views.map((v) => this.bodyBox(v.data));
    views.forEach((v, i) => {
      const inner = boxes[i].clone().expandByScalar(-1e-9);
      v.depth = boxes.filter((b, j) => j !== i && b.containsBox(inner) && !boxes[i].containsBox(b)).length;
    });
  }

  private updateBody(v: BodyView, b: StageBody) {
    const from = { ...v.shown };
    v.data = b;
    // a part from a file: its triangles are built once per change, never tweened (other triangles, or a move)
    const meshMoved = b.shape === "mesh" && (from.mesh !== b.mesh || from.pos.some((p, i) => p !== b.pos[i]) || JSON.stringify(from.rot) !== JSON.stringify(b.rot));
    if (from.shape !== b.shape || this.reduceMotion || meshMoved) {
      v.shown = { ...b };
      this.rebuild(v);
      return;
    }
    const keys = ["hx", "hy", "hz", "rmax", "rmin", "hh"] as const;
    const changed = keys.some((k) => Math.abs((from[k] ?? 0) - (b[k] ?? 0)) > 1e-12) || from.pos.some((p, i) => p !== b.pos[i]) || JSON.stringify(from.rot) !== JSON.stringify(b.rot);
    if (!changed) {
      v.shown = { ...b };
      this.applyAppearance(v);
      this.buildDims(v);
      return;
    }
    this.tween(220, easeOutCubic, (k) => {
      const s = { ...b } as StageBody;
      for (const key of keys) {
        const a = from[key];
        const z = b[key];
        if (typeof a === "number" && typeof z === "number") (s as unknown as Record<string, number>)[key] = a + (z - a) * k;
      }
      s.pos = [0, 1, 2].map((i) => from.pos[i] + (b.pos[i] - from.pos[i]) * k) as [number, number, number];
      v.shown = s;
      this.rebuild(v);
    });
  }

  private removeBody(id: string, v: BodyView) {
    this.bodies.delete(id);
    const a0 = v.appear;
    this.tween(
      this.reduceMotion ? motionTokens.reduced : 200,
      easeOutCubic,
      (k) => {
        v.appear = a0 * (1 - k);
        this.applyAppearance(v);
      },
      () => {
        this.bodyRoot.remove(v.group, v.markers);
        this.disposeView(v);
      },
    );
  }

  private rebuild(v: BodyView) {
    for (const m of v.meshes) {
      v.group.remove(m);
      m.geometry.dispose();
    }
    if (v.edges) {
      v.group.remove(v.edges);
      v.edges.geometry.dispose();
      (v.edges.material as THREE.Material).dispose();
    }
    const b = v.shown;
    v.group.position.set(b.pos[0], b.pos[1], b.pos[2]);
    if (b.rot) v.group.quaternion.setFromAxisAngle(new THREE.Vector3(...b.rot.axis).normalize(), b.rot.angle);
    else v.group.quaternion.identity();
    const geoms = bodyGeometries(b);
    v.meshes = geoms.map((g) => {
      const m = new THREE.Mesh(g, v.glassMat);
      m.userData.bodyId = b.id;
      m.renderOrder = 1;
      v.group.add(m);
      return m;
    });
    v.edges = new THREE.LineSegments(edgesFor(b, geoms[0]), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, depthWrite: false }));
    v.edges.renderOrder = 2;
    v.group.add(v.edges);
    v.faceKey = ""; // the dims changed: a face outline is drawn again at the new size
    this.applyAppearance(v);
    this.buildDims(v);
  }

  /** every layer's style for one body, merged in registration order (later wins) */
  private styleOf(id: string): BodyStyle {
    const out: BodyStyle = {};
    for (const layer of this.styleLayers.values()) {
      const s = layer[id];
      if (!s) continue;
      if (s.emphasis !== undefined) out.emphasis = (out.emphasis ?? 1) * s.emphasis;
      if (s.glow !== undefined) out.glow = Math.max(out.glow ?? 0, s.glow);
      if (s.filled !== undefined) out.filled = s.filled;
      if (s.color !== undefined) out.color = s.color;
      if (s.value !== undefined) out.value = s.value;
      if (s.tint !== undefined) out.tint = s.tint;
      if (s.profile !== undefined) out.profile = s.profile;
      if (s.hidden !== undefined) out.hidden = s.hidden;
      if (s.face !== undefined) out.face = s.face;
    }
    return out;
  }

  /**
   * How a part is drawn, the same on every screen:
   *   untinted   glass with a body (7.2) tinted by its material's tone lightened (#e8edf5 without
   *              one); alpha 0.62 / 0.76 / 0.9 as it is nested deeper, edges 0.45
   *   chosen     (hovered, focused, or given a glow by a layer): glow 0.3, edges 0.6, the others x 0.6
   *   tinted     a value on the scale (or a verdict's colour): tinted glass (7.1), base opacity 0.30,
   *              edges its own colour lightened at 0.6; along its real profile where it has one
   */
  private applyAppearance(v: BodyView, anyChosen = this.anyChosen()) {
    const st = this.styleOf(v.data.id);
    const chosen = this.isChosen(v.data.id, st);
    const emph = (this.focusId ? (v.data.id === this.focusId ? 1 : 0.22) : 1) * (st.emphasis ?? 1) * (anyChosen && !chosen ? 0.6 : 1);
    const draft = v.data.draft ? 1 : 0;
    const a = v.appear * (st.hidden ? 0 : 1);
    // a value on the scale or an explicit tint colours the body: colour is data
    const sc = this.showing ? this.showScale : this.valueScale;
    const norm = (x: number) => (sc ? (x - sc.min) / (sc.max - sc.min || 1) : 0);
    const tint = st.tint ?? (st.value !== undefined && st.value !== null && sc ? scaleHex(norm(st.value)) : null);
    v.group.scale.setScalar(0.94 + 0.06 * v.appear);
    const d = Math.min(2, v.depth);
    let edgeColour = "#ffffff";
    let edge: number;
    if (tint) {
      const rgb = st.tint ? hexRgb(tint) : scaleRgb(norm(st.value as number)).map((c) => c / 255);
      v.thermalU.uColor.value.set(rgb[0], rgb[1], rgb[2]);
      this.applyProfile(v, st.tint ? null : (st.profile ?? null), sc, norm);
      v.thermalU.uAlpha.value = a * emph;
      v.thermalU.uGlow.value = chosen ? 0.3 : 0;
      edgeColour = lighten(tint, 0.45);
      edge = a * emph * 0.6;
    } else {
      v.uniforms.uTint.value.set(glassTone(st.color ?? v.data.color));
      // a part waiting for its size or material: edges only, no glass body (its size is a placeholder)
      const outline = v.data.outline && !draft;
      v.uniforms.uAlpha.value = outline ? 0 : a * emph * GLASS_ALPHA[d] * (draft ? 1.15 : 1);
      v.uniforms.uGlow.value = outline ? 0 : chosen ? 0.3 : draft * 0.25;
      edge = a * emph * (chosen ? 0.6 : draft ? 0.62 : outline ? 0.5 : GLASS_EDGE);
    }
    if (v.edges) {
      const m = v.edges.material as THREE.LineBasicMaterial;
      m.opacity = edge;
      m.color.set(edgeColour);
    }
    const want = tint ? v.thermalMat : v.glassMat;
    for (const m of v.meshes) if (m.material !== want) m.material = want;
    v.markers.visible = a > 0.01;
    this.applyFace(v, st.face ?? null, a);
    this.invalidate();
  }

  /**
   * One face outlined by name (BodyStyle.face): a brighter rim and a faint fill, white, in the body's
   * own frame (it turns and grows with the body). Built only when the face or the body's size changes;
   * nothing here runs per frame.
   */
  private applyFace(v: BodyView, face: string | null, alpha: number) {
    const key = face ? `${face}|${v.shown.shape}|${v.shown.hx},${v.shown.hy},${v.shown.hz},${v.shown.rmax},${v.shown.rmin},${v.shown.hh}` : "";
    if (key !== (v.faceKey ?? "")) {
      if (v.faceMark) {
        v.group.remove(v.faceMark);
        disposeGroup(v.faceMark);
        v.faceMark = null;
      }
      v.faceKey = key;
      const mark = face ? faceMarkFor(v.shown, face) : null;
      if (mark) {
        v.faceMark = mark;
        v.group.add(mark);
      }
    }
    if (v.faceMark) {
      const k = Math.min(1, alpha);
      v.faceMark.visible = k > 0.01;
      v.faceMark.traverse((o) => {
        const m = (o as THREE.Mesh).material as THREE.Material | undefined;
        if (m && typeof m.userData.base === "number") m.opacity = m.userData.base * k;
      });
    }
  }

  /** the profile texture for a tinted part: scale colours along its real cells (none: one colour) */
  private applyProfile(v: BodyView, pf: BodyProfile | null, sc: ValueScale | null, norm: (x: number) => number) {
    const u = v.thermalU;
    const b = v.shown;
    const mode = pf && sc && pf.along && pf.values.length > 1 && pf.values.length === pf.widths.length ? profileMode(pf, b) : null;
    if (!mode || !pf) {
      u.uMode.value = 0;
      return;
    }
    const key = `${pf.values.join(",")}|${pf.widths.join(",")}|${sc!.min}|${sc!.max}`;
    if (key !== v.profileKey) {
      v.profileTex?.dispose();
      v.profileTex = profileTexture(pf, norm);
      v.profileKey = key;
    }
    u.uProfile.value = v.profileTex;
    u.uMode.value = mode.mode;
    u.uAxis.value.copy(mode.axis);
    u.uLo.value = mode.lo;
    u.uHi.value = mode.hi;
  }

  private isChosen(id: string, st: BodyStyle = this.styleOf(id)): boolean {
    return this.hoverId === id || this.focusId === id || (st.glow ?? 0) > 0;
  }

  private anyChosen(): boolean {
    for (const id of this.bodies.keys()) if (this.isChosen(id)) return true;
    return false;
  }

  private refreshEmphasis() {
    const any = this.anyChosen();
    for (const v of this.bodies.values()) this.applyAppearance(v, any);
    this.updatePool();
  }

  /**
   * The pool of light under the system: neutral #cbd5e1 at 0.15 under glass; under a
   * tinted system the scale's colour of its mean value (by volume), 0.22.
   */
  private updatePool() {
    const { center, radius, ground } = this.bounds();
    this.pool.position.set(center.x, ground + radius * 0.0005, center.z);
    this.pool.scale.setScalar(radius * 3.6);
    const sc = this.showing ? this.showScale : this.valueScale;
    let sum = 0;
    let vol = 0;
    if (sc)
      for (const v of this.bodies.values()) {
        const st = this.styleOf(v.data.id);
        if (st.tint || st.value === undefined || st.value === null || st.hidden) continue;
        const e = extentOf(v.data);
        const w = Math.max(1e-12, e.x * e.y * e.z);
        sum += w * (st.value - sc.min) / (sc.max - sc.min || 1);
        vol += w;
      }
    if (vol > 0) {
      this.poolU.uColor.value.set(scaleHex(sum / vol));
      this.poolBase = 0.22;
    } else {
      this.poolU.uColor.value.set(NEUTRAL_POOL);
      this.poolBase = 0.15;
    }
    this.invalidate();
  }

  /* ------------------------------------------------------------ layers */

  /** Per-body style from one layer (replaces that layer's previous styles). */
  setStyles(layerId: string, styles: Record<string, BodyStyle> | null) {
    if (styles) this.styleLayers.set(layerId, styles);
    else this.styleLayers.delete(layerId);
    this.refreshEmphasis();
  }

  /** Markers from one layer (replaces that layer's previous markers). */
  setMarkers(layerId: string, markers: Marker[] | null) {
    if (markers && markers.length) this.markerLayers.set(layerId, markers);
    else this.markerLayers.delete(layerId);
    this.rebuildMarkers();
  }

  /** The value scale for tints, and its legend; null hides the legend. */
  setValueScale(scale: ValueScale | null) {
    this.valueScale = scale;
    this.writeLegend();
    this.refreshEmphasis();
  }

  /**
   * Pick mode: what a click on the stage picks, and who hears it, for one owner
   * (a layer id). The newest registration is in force; releasing one brings back
   * the one before it, not the default.
   */
  setPickFor(owner: string, mode: PickMode, handler: ((hit: PickHit | null) => void) | null) {
    this.picks = this.picks.filter((p) => p.owner !== owner);
    this.picks.push({ owner, mode, handler });
    this.clearPickMark();
  }

  releasePick(owner: string) {
    const before = this.picks.length;
    this.picks = this.picks.filter((p) => p.owner !== owner);
    if (this.picks.length !== before) this.clearPickMark();
  }

  /** The unnamed owner (kept for callers of the first API): setPick("body", null) releases it. */
  setPick(mode: PickMode, handler: ((hit: PickHit | null) => void) | null) {
    if (mode === "body" && !handler) this.releasePick("default");
    else this.setPickFor("default", mode, handler);
  }

  private clearPickMark() {
    if (this.pickMark) {
      this.bodyRoot.remove(this.pickMark);
      clearMarkers(this.pickMark);
      this.pickMark = null;
    }
    this.invalidate();
  }

  private writeLegend() {
    const el = this.legendEl;
    if (!el) return;
    const sc = this.valueScale;
    el.style.opacity = sc ? "1" : "0";
    if (!sc) return;
    const bar = el.querySelector<HTMLElement>("[data-ramp]");
    if (bar) bar.style.background = scaleGradient();
    const set = (sel: string, text: string) => {
      const n = el.querySelector<HTMLElement>(sel);
      if (n && n.textContent !== text) n.textContent = text;
    };
    // in the window's language (214,4 in Turkish), as every other number on screen
    const f = (x: number) => (Math.abs(x) >= 1e4 || (Math.abs(x) < 1e-2 && x !== 0) ? x.toExponential(2).replace(".", decimalMark()) : num(+x.toPrecision(4)));
    set("[data-min]", f(sc.min));
    set("[data-max]", f(sc.max));
    set("[data-unit]", sc.unit);
    set("[data-title]", sc.label);
  }

  private rebuildMarkers() {
    for (const v of this.bodies.values()) clearMarkers(v.markers);
    for (const list of this.markerLayers.values())
      for (const m of list) {
        const v = this.bodies.get(m.body);
        if (!v) continue;
        const obj = buildMarker(m, v.data);
        if (obj) v.markers.add(obj);
      }
    this.invalidate();
  }

  /* ------------------------------------------------------------ dimension lines */

  private buildDims(v: BodyView) {
    for (const l of v.dimLabels) {
      v.dims.remove(l);
      l.element.remove();
    }
    v.dimLabels = [];
    for (const c of [...v.dims.children]) {
      v.dims.remove(c);
      if (c instanceof THREE.LineSegments) {
        c.geometry.dispose();
        (c.material as THREE.Material).dispose();
      }
    }
    const spec = this.dimSpec;
    if (!spec || spec.bodyId !== v.data.id) return;
    const b = v.shown;
    const lines: number[] = [];
    const seg = (a: THREE.Vector3, z: THREE.Vector3) => lines.push(a.x, a.y, a.z, z.x, z.y, z.z);
    const tick = (p: THREE.Vector3, dir: THREE.Vector3, len: number) => seg(p.clone().addScaledVector(dir, -len), p.clone().addScaledVector(dir, len));
    const dim = (key: string, a: THREE.Vector3, z: THREE.Vector3, tickDir: THREE.Vector3, labelAt: THREE.Vector3, len: number) => {
      seg(a, z);
      tick(a, tickDir, len);
      tick(z, tickDir, len);
      const item = spec.items.find((i) => i.key === key);
      if (item) v.dimLabels.push(this.label(item.text, item.unit, item.active, labelAt));
    };
    const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z);
    if (b.shape === "box") {
      const m = Math.max(b.hx, b.hy, b.hz);
      const o = m * 0.22;
      const t = m * 0.05;
      dim("x", V(-b.hx, -b.hy, b.hz + o), V(b.hx, -b.hy, b.hz + o), V(0, 0, 1), V(0, -b.hy, b.hz + o * 1.9), t);
      dim("y", V(b.hx + o, -b.hy, -b.hz), V(b.hx + o, -b.hy, b.hz), V(1, 0, 0), V(b.hx + o * 1.9, -b.hy, 0), t);
      // height on the front-right edge, the one nearest the camera (the card covers the left)
      const d = o * 0.75;
      dim("z", V(b.hx + d, -b.hy, b.hz + d), V(b.hx + d, b.hy, b.hz + d), V(1, 0, -1).normalize(), V(b.hx + d * 2.6, 0, b.hz + d * 2.6), t);
      seg(V(-b.hx, -b.hy, b.hz), V(-b.hx, -b.hy, b.hz + o * 1.2));
      seg(V(b.hx, -b.hy, b.hz), V(b.hx, -b.hy, b.hz + o * 1.2));
    } else if (b.shape === "tube") {
      const m = Math.max(b.rmax, b.hh);
      const o = m * 0.22;
      const t = m * 0.05;
      dim("outer_diameter", V(-b.rmax, b.hh + o, 0), V(b.rmax, b.hh + o, 0), V(0, 1, 0), V(0, b.hh + o * 1.9, 0), t);
      seg(V(-b.rmax, b.hh, 0), V(-b.rmax, b.hh + o * 1.2, 0));
      seg(V(b.rmax, b.hh, 0), V(b.rmax, b.hh + o * 1.2, 0));
      if (b.rmin > 0) {
        // the bore is measured at the bottom so its label never meets the outer one
        dim("inner_diameter", V(-b.rmin, -b.hh - o, 0), V(b.rmin, -b.hh - o, 0), V(0, 1, 0), V(0, -b.hh - o * 1.9, 0), t * 0.7);
        seg(V(-b.rmin, -b.hh, 0), V(-b.rmin, -b.hh - o * 1.2, 0));
        seg(V(b.rmin, -b.hh, 0), V(b.rmin, -b.hh - o * 1.2, 0));
      }
      dim("length", V(b.rmax + o, -b.hh, 0), V(b.rmax + o, b.hh, 0), V(1, 0, 0), V(b.rmax + o * 2.4, 0, 0), t);
    } else if (b.shape === "mesh") {
      // a part from a file has no typed sizes: its size is the file's
    } else {
      const o = b.rmax * 0.22;
      const t = b.rmax * 0.05;
      dim("outer_diameter", V(-b.rmax, -b.rmax - o, 0), V(b.rmax, -b.rmax - o, 0), V(0, 1, 0), V(0, -b.rmax - o * 1.9, 0), t);
      seg(V(-b.rmax, 0, 0), V(-b.rmax, -b.rmax - o * 1.2, 0));
      seg(V(b.rmax, 0, 0), V(b.rmax, -b.rmax - o * 1.2, 0));
      if (b.rmin > 0) dim("inner_diameter", V(-b.rmin, 0, 0), V(b.rmin, 0, 0), V(0, 1, 0), V(0, b.rmin * 0.35 + o * 0.4, 0), t * 0.7);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(lines, 3));
    const ls = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55, depthTest: false, depthWrite: false }));
    ls.renderOrder = 5;
    v.dims.add(ls);
    for (const l of v.dimLabels) v.dims.add(l);
  }

  private label(text: string, unit: string, active: boolean, at: THREE.Vector3): CSS2DObject {
    const el = document.createElement("div");
    el.className = `dim-label${active ? " is-active" : ""}`;
    const n = document.createElement("span");
    n.className = "dim-n";
    n.textContent = text;
    const u = document.createElement("span");
    u.className = "dim-u";
    u.textContent = unit;
    el.append(n, u);
    const o = new CSS2DObject(el);
    o.position.copy(at);
    return o;
  }

  /* ------------------------------------------------------------ picking and pointer */

  private ndc(ev: PointerEvent | MouseEvent) {
    const r = this.renderer!.domElement.getBoundingClientRect();
    return new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  }

  /** every body under the pointer, nearest first, one hit per body */
  private hits(ev: PointerEvent | MouseEvent): THREE.Intersection[] {
    if (!this.renderer || !this.bodies.size) return [];
    this.raycaster.setFromCamera(this.ndc(ev), this.camera);
    const meshes = [...this.bodies.values()].filter((v) => v.appear > 0.05).flatMap((v) => v.meshes);
    const seen = new Set<string>();
    return this.raycaster.intersectObjects(meshes, false).filter((h) => {
      const id = h.object.userData.bodyId as string;
      if (seen.has(id)) return false;
      seen.add(id);
      return true;
    });
  }

  private hit(ev: PointerEvent | MouseEvent): THREE.Intersection | null {
    return this.hits(ev)[0] ?? null;
  }

  /**
   * The hit a click means. The first click takes the nearest part; clicking the
   * same spot again takes the one behind it, and so on round (a part nested
   * inside another is reached by clicking twice).
   */
  private clickHit(ev: PointerEvent | MouseEvent): THREE.Intersection | null {
    const all = this.hits(ev);
    if (!all.length) {
      this.lastClick = null;
      return null;
    }
    const ids = all.map((h) => h.object.userData.bodyId as string);
    const now = performance.now();
    const l = this.lastClick;
    const same = l && Math.hypot(ev.clientX - l.x, ev.clientY - l.y) < 6 && now - l.t < 4000 && l.ids.join("|") === ids.join("|");
    const index = same ? (l!.index + 1) % ids.length : 0;
    this.lastClick = { x: ev.clientX, y: ev.clientY, t: now, ids, index };
    return all[index];
  }

  /** the body under the pointer, or null */
  pick(ev: PointerEvent | MouseEvent): string | null {
    return (this.hit(ev)?.object.userData.bodyId as string | undefined) ?? null;
  }

  private describeHit(h: THREE.Intersection): PickHit {
    const id = h.object.userData.bodyId as string;
    const v = this.bodies.get(id)!;
    const local = v.group.worldToLocal(h.point.clone());
    const n = (h.face?.normal ?? new THREE.Vector3()).clone();
    let face = "outer";
    const b = v.shown;
    if (b.shape === "box") {
      const ax = Math.abs(n.x) > Math.abs(n.y) ? (Math.abs(n.x) > Math.abs(n.z) ? "x" : "z") : Math.abs(n.y) > Math.abs(n.z) ? "y" : "z";
      // stage axes -> study faces: x->x, y->z (up), z->-y
      const sign = (n as unknown as Record<string, number>)[ax] > 0;
      face = ax === "x" ? (sign ? "xmax" : "xmin") : ax === "y" ? (sign ? "zmax" : "zmin") : sign ? "ymin" : "ymax";
    } else if (b.shape === "tube") {
      if (Math.abs(n.y) > 0.9) face = n.y > 0 ? "top" : "bottom";
      else face = Math.hypot(local.x, local.z) < (b.rmax + b.rmin) / 2 ? "inner" : "outer";
    } else face = local.length() < (b.rmax + b.rmin) / 2 ? "inner" : "outer";
    const p = h.point;
    return { body: id, face, point: toStudy([p.x, p.y, p.z]) };
  }

  /** the outline of the face a hit landed on, in the body's own frame */
  private faceOutline(h: THREE.Intersection): number[] {
    const v = this.bodies.get(h.object.userData.bodyId as string)!;
    const b = v.shown;
    const n = (h.face?.normal ?? new THREE.Vector3(0, 1, 0)).clone();
    const local = v.group.worldToLocal(h.point.clone());
    const pts: number[] = [];
    const seg = (a: number[], z: number[]) => pts.push(...a, ...z);
    const ring = (r: number, y: number, plane: "xz" | "xy" | "yz" = "xz") => {
      const k = 96;
      for (let i = 0; i < k; i++) {
        const a0 = (i / k) * Math.PI * 2;
        const a1 = ((i + 1) / k) * Math.PI * 2;
        const p = (a: number) => (plane === "xz" ? [Math.cos(a) * r, y, Math.sin(a) * r] : plane === "xy" ? [Math.cos(a) * r, Math.sin(a) * r, 0] : [0, Math.cos(a) * r, Math.sin(a) * r]);
        seg(p(a0), p(a1));
      }
    };
    if (b.shape === "box") {
      const half = [b.hx, b.hy, b.hz].map((x) => x * 1.004);
      const ax = [Math.abs(n.x), Math.abs(n.y), Math.abs(n.z)];
      const a = ax.indexOf(Math.max(...ax));
      const s = [n.x, n.y, n.z][a] > 0 ? 1 : -1;
      const [u, w] = [0, 1, 2].filter((i) => i !== a);
      const corner = (cu: number, cw: number) => {
        const q = [0, 0, 0];
        q[a] = s * half[a];
        q[u] = cu * half[u];
        q[w] = cw * half[w];
        return q;
      };
      const c = [corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)];
      for (let i = 0; i < 4; i++) seg(c[i], c[(i + 1) % 4]);
    } else if (b.shape === "tube") {
      if (Math.abs(n.y) > 0.9) {
        const y = (n.y > 0 ? 1 : -1) * b.hh * 1.004;
        ring(b.rmax * 1.004, y);
        if (b.rmin > 0) ring(b.rmin, y);
      } else {
        const r = Math.hypot(local.x, local.z) < (b.rmax + b.rmin) / 2 && b.rmin > 0 ? b.rmin : b.rmax * 1.004;
        ring(r, b.hh);
        ring(r, -b.hh);
        for (const a of [0, Math.PI / 2, Math.PI, (3 * Math.PI) / 2]) seg([Math.cos(a) * r, -b.hh, Math.sin(a) * r], [Math.cos(a) * r, b.hh, Math.sin(a) * r]);
      }
    } else if (b.shape === "mesh") {
      // a part from a file: no face outline here (its faces are the file's, named on the part)
    } else {
      const r = local.length() < (b.rmax + b.rmin) / 2 && b.rmin > 0 ? b.rmin : b.rmax * 1.004;
      ring(r, 0, "xz");
      ring(r, 0, "xy");
      ring(r, 0, "yz");
    }
    return pts;
  }

  private showPickMark(hit: PickHit, h: THREE.Intersection) {
    if (this.pickMark) {
      this.bodyRoot.remove(this.pickMark);
      clearMarkers(this.pickMark);
    }
    const v = this.bodies.get(hit.body);
    if (!v) return;
    const root = new THREE.Group();
    const m = buildMarker({ body: hit.body, kind: "point", at: hit.point ?? undefined, text: this.pickMode === "face" ? (hit.face ?? undefined) : undefined }, v.data);
    if (m) root.add(m);
    if (this.pickMode === "face") {
      // the picked face outlined, in the body's frame
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(this.faceOutline(h), 3));
      const outline = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95, depthTest: false, depthWrite: false }));
      outline.renderOrder = 7;
      const frame = new THREE.Group();
      frame.position.copy(v.group.position);
      frame.quaternion.copy(v.group.quaternion);
      frame.add(outline);
      root.add(frame);
    }
    this.pickMark = root;
    this.bodyRoot.add(root);
    this.invalidate();
  }

  private canTurn(): boolean {
    return this.mode === "parts" || (this.mode === "home" && this.showing);
  }

  private onPointerDown = (ev: PointerEvent) => {
    if (!this.canTurn() || ev.button !== 0) return;
    this.drag = { x: ev.clientX, y: ev.clientY, azim: this.cam.azim, elev: this.cam.elev, moved: false };
    (ev.target as Element).setPointerCapture?.(ev.pointerId);
  };

  private onPointerMove = (ev: PointerEvent) => {
    if (!this.canTurn()) return;
    const d = this.drag;
    if (d) {
      const dx = ev.clientX - d.x;
      const dy = ev.clientY - d.y;
      if (!d.moved && Math.hypot(dx, dy) < 4) return;
      if (!d.moved) for (const fn of [...this.rotateFns]) fn();
      d.moved = true;
      this.cancel(this.camTween);
      this.cam.azim = d.azim - dx * 0.006;
      this.cam.elev = THREE.MathUtils.clamp(d.elev + dy * 0.005, THREE.MathUtils.degToRad(-12), THREE.MathUtils.degToRad(82));
      if (this.renderer) this.renderer.domElement.style.cursor = "grabbing";
      this.invalidate();
      return;
    }
    if (this.mode !== "parts" || this.pickMode === "none") return;
    const id = this.pick(ev);
    if (id !== this.hoverId) {
      this.hoverId = id;
      if (this.renderer) this.renderer.domElement.style.cursor = id ? "pointer" : "";
      this.refreshEmphasis();
    }
  };

  private onPointerUp = (ev: PointerEvent) => {
    const d = this.drag;
    this.drag = null;
    if (this.renderer) this.renderer.domElement.style.cursor = this.hoverId ? "pointer" : "";
    if (!d || d.moved || this.mode !== "parts") return;
    const h = this.clickHit(ev);
    if (this.pickMode === "body" || this.pickMode === "none") {
      const id = (h?.object.userData.bodyId as string | undefined) ?? null;
      if (id) {
        this.hoverId = id;
        this.refreshEmphasis();
      }
      this.pickListener?.(id);
      this.pickHandler?.(id ? { body: id, face: null, point: null } : null);
      return;
    }
    const hit = h ? this.describeHit(h) : null;
    if (hit && h) this.showPickMark(hit, h);
    this.pickHandler?.(hit);
  };

  private onPointerLeave = () => {
    if (this.hoverId) {
      this.hoverId = null;
      this.refreshEmphasis();
    }
  };

  private onWheel = (ev: WheelEvent) => {
    if (this.mode !== "parts") return;
    ev.preventDefault();
    this.cancel(this.camTween);
    const { radius } = this.bounds();
    this.cam.dist = THREE.MathUtils.clamp(this.cam.dist * Math.exp(ev.deltaY * 0.0012), radius * 0.6, radius * 60);
    this.invalidate();
  };

  private onDoubleClick = () => {
    if (this.mode !== "parts") return;
    const p = this.lastPreset;
    this.preset(p.name, { body: p.body });
  };
}

/* ------------------------------------------------------------ markers */

const ICON_LOCK =
  '<svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.2"><rect x="2.5" y="5.5" width="7" height="5" rx="1.2"/><path d="M4 5.5V4a2 2 0 0 1 4 0v1.5"/></svg>';

function extentOf(b: StageBody): THREE.Vector3 {
  // a part from a file stands in its box wherever a size is needed (framing, nesting)
  return b.shape === "box" || b.shape === "mesh" ? new THREE.Vector3(b.hx, b.hy, b.hz) : b.shape === "tube" ? new THREE.Vector3(b.rmax, b.hh, b.rmax) : new THREE.Vector3(b.rmax, b.rmax, b.rmax);
}

let glowTexture: THREE.Texture | null = null;
function glow(): THREE.Texture {
  if (glowTexture) return glowTexture;
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d")!;
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,214,170,0.95)");
  r.addColorStop(0.35, "rgba(255,170,110,0.35)");
  r.addColorStop(1, "rgba(255,150,90,0)");
  g.fillStyle = r;
  g.fillRect(0, 0, 128, 128);
  glowTexture = new THREE.CanvasTexture(c);
  glowTexture.colorSpace = THREE.SRGBColorSpace;
  return glowTexture;
}

function arrow(from: THREE.Vector3, to: THREE.Vector3, head: number, pts: number[]) {
  pts.push(from.x, from.y, from.z, to.x, to.y, to.z);
  const dir = to.clone().sub(from).normalize();
  const side = new THREE.Vector3(0, 1, 0).cross(dir);
  if (side.lengthSq() < 1e-6) side.set(1, 0, 0);
  side.normalize();
  for (const s of [1, -1]) {
    const p = to.clone().addScaledVector(dir, -head).addScaledVector(side, (s * head) / 2);
    pts.push(to.x, to.y, to.z, p.x, p.y, p.z);
  }
}

/** Build one marker in stage space, next to its body. */
function buildMarker(m: Marker, b: StageBody): THREE.Object3D | null {
  const e = extentOf(b);
  const c = new THREE.Vector3(...b.pos);
  const r = Math.max(e.x, e.y, e.z);
  const root = new THREE.Group();
  root.userData.marker = m.kind;
  if (m.kind === "lock" || m.kind === "label") {
    const el = document.createElement("div");
    el.className = `stage-marker stage-marker-${m.kind}`;
    if (m.kind === "lock") el.innerHTML = ICON_LOCK;
    if (m.text) {
      const s = document.createElement("span");
      s.textContent = m.text;
      el.append(s);
    }
    const o = new CSS2DObject(el);
    o.position.copy(c).add(new THREE.Vector3(0, e.y + r * 0.28, 0));
    root.add(o);
    return root;
  }
  if (m.kind === "heat") {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glow(), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.75 * (m.strength ?? 1) }));
    s.position.copy(c);
    s.scale.setScalar(r * 2.6);
    s.renderOrder = 3;
    root.add(s);
    return root;
  }
  if (m.kind === "point" && m.at) {
    const [x, y, z] = m.at;
    const p = new THREE.Vector3(x, z, -y);
    const dot = new THREE.Mesh(new THREE.SphereGeometry(r * 0.035, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffffff, depthTest: false, transparent: true }));
    dot.position.copy(p);
    dot.renderOrder = 6;
    root.add(dot);
    if (m.text) {
      const el = document.createElement("div");
      el.className = "stage-marker stage-marker-label";
      el.textContent = m.text;
      const o = new CSS2DObject(el);
      o.position.copy(p).add(new THREE.Vector3(0, r * 0.15, 0));
      root.add(o);
    }
    return root;
  }
  const pts: number[] = [];
  if (m.kind === "flow") {
    // thin arrows passing the body along x (stage), at three heights
    const len = e.x * 2 + r * 0.9;
    for (const k of [-0.5, 0, 0.5]) {
      const y = c.y + k * e.y;
      const z = c.z + e.z + r * 0.25;
      arrow(new THREE.Vector3(c.x - len / 2, y, z), new THREE.Vector3(c.x + len / 2, y, z), r * 0.12, pts);
    }
  } else if (m.kind === "opposed") {
    // opposed arrows on the two x faces: pointing in (compression) or out (tension)
    const out = m.sense === "tension";
    const gap = r * 0.12;
    const len = r * 0.55;
    for (const s of [1, -1]) {
      const face = c.x + s * (e.x + gap);
      const far = face + s * len;
      if (out) arrow(new THREE.Vector3(face, c.y, c.z), new THREE.Vector3(far, c.y, c.z), r * 0.12, pts);
      else arrow(new THREE.Vector3(far, c.y, c.z), new THREE.Vector3(face, c.y, c.z), r * 0.12, pts);
    }
  } else return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  const ls = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7, depthWrite: false }));
  ls.renderOrder = 4;
  root.add(ls);
  return root;
}

function clearMarkers(g: THREE.Object3D) {
  for (const c of [...g.children]) {
    g.remove(c);
    c.traverse((o) => {
      if (o instanceof CSS2DObject) o.element.remove();
      const mesh = o as THREE.Mesh;
      if (mesh.geometry) mesh.geometry.dispose();
      const mat = mesh.material as THREE.Material | undefined;
      mat?.dispose?.(); // the shared glow texture is not disposed with its material
    });
  }
}

/* ------------------------------------------------------------ a part's profile */

function hexRgb(hex: string): [number, number, number] {
  const h = /^#[0-9a-f]{6}$/i.test(hex) ? hex : "#ffffff";
  return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255) as [number, number, number];
}

/**
 * Where a profile runs in the part's own frame: by radius only (a cylinder's from its axis, a
 * sphere's from its centre; inner_face from the bore), its cells outward (from_end "low").
 * A slab is always one colour: the model does not know which way round a box sits, so the
 * service never names its end (from_end null); nothing is guessed.
 */
function profileMode(pf: BodyProfile, b: StageBody): { mode: number; axis: THREE.Vector3; lo: number; hi: number } | null {
  if (pf.along === "radial_cyl" || pf.along === "radial_sph") {
    if (pf.fromEnd !== undefined && pf.fromEnd !== null && pf.fromEnd !== "low") return null;
    const e = extentOf(b);
    const r1 = b.shape === "box" ? Math.min(e.x, pf.along === "radial_cyl" ? e.z : Math.min(e.y, e.z)) : b.rmax;
    const r0 = pf.from === "inner_face" ? b.rmin : 0;
    if (!(r1 > r0)) return null;
    return { mode: pf.along === "radial_cyl" ? 2 : 3, axis: new THREE.Vector3(0, 1, 0), lo: r0, hi: r1 };
  }
  return null;
}

/** the profile's cells as scale colours in a 1-D texture, linear between cell centres, held past the end ones */
function profileTexture(pf: BodyProfile, norm: (x: number) => number): THREE.DataTexture {
  const total = pf.widths.reduce((a, w) => a + Math.max(0, w), 0) || 1;
  const centres: number[] = [];
  let at = 0;
  for (const w of pf.widths) {
    const f = Math.max(0, w) / total;
    centres.push(at + f / 2);
    at += f;
  }
  const pts = centres.map((c, i) => [c, pf.values[i]] as const).filter((p): p is readonly [number, number] => typeof p[1] === "number" && Number.isFinite(p[1]));
  const data = new Uint8Array(PROFILE_TEXELS * 4);
  for (let i = 0; i < PROFILE_TEXELS; i++) {
    const s = (i + 0.5) / PROFILE_TEXELS;
    let v = pts.length ? pts[0][1] : 0;
    if (pts.length > 1) {
      if (s >= pts[pts.length - 1][0]) v = pts[pts.length - 1][1];
      else if (s > pts[0][0]) {
        const j = pts.findIndex((p) => p[0] >= s);
        const [c0, v0] = pts[j - 1];
        const [c1, v1] = pts[j];
        v = v0 + ((v1 - v0) * (s - c0)) / (c1 - c0 || 1);
      }
    }
    const [r, g, b] = scaleRgb(norm(v));
    data.set([r, g, b, 255], i * 4);
  }
  const tex = new THREE.DataTexture(data, PROFILE_TEXELS, 1, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.colorSpace = THREE.NoColorSpace;
  tex.needsUpdate = true;
  return tex;
}

/* ------------------------------------------------------------ geometry helpers */

function bodyGeometries(b: StageBody): THREE.BufferGeometry[] {
  if (b.shape === "mesh") {
    // a part from a file: the service's triangles (g4cad.surface), for drawing only
    const g = new THREE.BufferGeometry();
    if (b.mesh) {
      g.setAttribute("position", new THREE.BufferAttribute(b.mesh.positions, 3));
      g.setIndex(new THREE.BufferAttribute(b.mesh.index, 1));
      g.computeVertexNormals();
    }
    return [g];
  }
  if (b.shape === "box") return [new THREE.BoxGeometry(b.hx * 2, b.hy * 2, b.hz * 2)];
  if (b.shape === "tube") {
    if (b.rmin > 0 && b.rmin < b.rmax) {
      const shape = new THREE.Shape();
      shape.absarc(0, 0, b.rmax, 0, Math.PI * 2, false);
      const hole = new THREE.Path();
      hole.absarc(0, 0, b.rmin, 0, Math.PI * 2, true);
      shape.holes.push(hole);
      const g = new THREE.ExtrudeGeometry(shape, { depth: b.hh * 2, bevelEnabled: false, curveSegments: 72 });
      g.translate(0, 0, -b.hh);
      g.rotateX(-Math.PI / 2);
      return [g];
    }
    return [new THREE.CylinderGeometry(b.rmax, b.rmax, b.hh * 2, 96, 1)];
  }
  const out: THREE.BufferGeometry[] = [new THREE.SphereGeometry(b.rmax, 72, 48)];
  if (b.rmin > 0 && b.rmin < b.rmax) out.push(new THREE.SphereGeometry(b.rmin, 56, 36));
  return out;
}

/**
 * The face names a face outline takes, as the service says them (PROTOCOL "Card 2: effects"):
 * box x- x+ y- y+ z- z+ (study axes; also xmin..zmax as a face pick says them), tube outer (side),
 * inner, end- / end+ (z- / z+, bottom / top), sphere outer (surface), inner.
 */
const BOX_FACE: Record<string, { axis: 0 | 1 | 2; sign: 1 | -1 }> = {
  // stage axes: study x -> x, study y -> -z, study z -> y
  "x-": { axis: 0, sign: -1 },
  "x+": { axis: 0, sign: 1 },
  "y-": { axis: 2, sign: 1 },
  "y+": { axis: 2, sign: -1 },
  "z-": { axis: 1, sign: -1 },
  "z+": { axis: 1, sign: 1 },
  xmin: { axis: 0, sign: -1 },
  xmax: { axis: 0, sign: 1 },
  ymin: { axis: 2, sign: 1 },
  ymax: { axis: 2, sign: -1 },
  zmin: { axis: 1, sign: -1 },
  zmax: { axis: 1, sign: 1 },
};
const RIM_OPACITY = 0.95;
const FILL_OPACITY = 0.14;

/** one face of a body: its rim (white, over the glass) and a faint white fill; null for a face it has not */
function faceMarkFor(b: StageBody, face: string): THREE.Group | null {
  if (b.shape === "mesh") return null; // a file part's faces are named on the part, not drawn from a box's names
  const rimPts: number[] = [];
  const seg = (a: number[], z: number[]) => rimPts.push(...a, ...z);
  const ring = (r: number, y: number) => {
    const k = 96;
    for (let i = 0; i < k; i++) {
      const a0 = (i / k) * Math.PI * 2;
      const a1 = ((i + 1) / k) * Math.PI * 2;
      seg([Math.cos(a0) * r, y, Math.sin(a0) * r], [Math.cos(a1) * r, y, Math.sin(a1) * r]);
    }
  };
  const grow = 1.004; // just outside the glass, so the fill never fights it for depth
  let fill: THREE.BufferGeometry | null = null;
  const f = face.trim();
  if (b.shape === "box") {
    const spec = BOX_FACE[f];
    if (!spec) return null;
    const half = [b.hx, b.hy, b.hz].map((x) => x * grow);
    const [u, w] = ([0, 1, 2] as const).filter((i) => i !== spec.axis);
    const corner = (cu: number, cw: number) => {
      const q = [0, 0, 0];
      q[spec.axis] = spec.sign * half[spec.axis];
      q[u] = cu * half[u];
      q[w] = cw * half[w];
      return q;
    };
    const c = [corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)];
    for (let i = 0; i < 4; i++) seg(c[i], c[(i + 1) % 4]);
    // a second rim just inside the first: a line is one pixel wide, two read as the brighter edge
    const k = 0.985;
    const inner = [corner(-k, -k), corner(k, -k), corner(k, k), corner(-k, k)];
    for (let i = 0; i < 4; i++) seg(inner[i], inner[(i + 1) % 4]);
    fill = new THREE.BufferGeometry();
    fill.setAttribute("position", new THREE.Float32BufferAttribute([...c[0], ...c[1], ...c[2], ...c[0], ...c[2], ...c[3]], 3));
  } else if (b.shape === "tube") {
    const end = f === "end+" || f === "z+" || f === "top" ? 1 : f === "end-" || f === "z-" || f === "bottom" ? -1 : 0;
    if (end) {
      const y = end * b.hh * grow;
      ring(b.rmax * grow, y);
      if (b.rmin > 0) ring(b.rmin, y);
      fill = new THREE.RingGeometry(b.rmin > 0 ? b.rmin : 0, b.rmax * grow, 96, 1);
      fill.rotateX(-Math.PI / 2);
      fill.translate(0, y, 0);
    } else if (f === "outer" || f === "side" || (f === "inner" && b.rmin > 0)) {
      const r = f === "inner" ? b.rmin / grow : b.rmax * grow;
      ring(r, b.hh);
      ring(r, -b.hh);
      for (const a of [0, Math.PI / 2, Math.PI, (3 * Math.PI) / 2]) seg([Math.cos(a) * r, -b.hh, Math.sin(a) * r], [Math.cos(a) * r, b.hh, Math.sin(a) * r]);
      fill = new THREE.CylinderGeometry(r, r, b.hh * 2, 96, 1, true);
    } else return null;
  } else {
    if (!(f === "outer" || f === "surface" || (f === "inner" && b.rmin > 0))) return null;
    const r = f === "inner" ? b.rmin / grow : b.rmax * grow;
    ring(r, 0);
    // two meridians: the sphere reads as a surface, not a ring
    const k = 96;
    for (const plane of ["xy", "yz"] as const)
      for (let i = 0; i < k; i++) {
        const a0 = (i / k) * Math.PI * 2;
        const a1 = ((i + 1) / k) * Math.PI * 2;
        const p = (a: number) => (plane === "xy" ? [Math.cos(a) * r, Math.sin(a) * r, 0] : [0, Math.cos(a) * r, Math.sin(a) * r]);
        seg(p(a0), p(a1));
      }
    fill = new THREE.SphereGeometry(r, 64, 40);
  }
  const g = new THREE.Group();
  g.name = "face-outline";
  const rimGeo = new THREE.BufferGeometry();
  rimGeo.setAttribute("position", new THREE.Float32BufferAttribute(rimPts, 3));
  const rimMat = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: RIM_OPACITY, depthTest: false, depthWrite: false });
  rimMat.userData.base = RIM_OPACITY;
  const rim = new THREE.LineSegments(rimGeo, rimMat);
  rim.renderOrder = 7;
  g.add(rim);
  if (fill) {
    const fillMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: FILL_OPACITY, depthWrite: false, side: THREE.DoubleSide });
    fillMat.userData.base = FILL_OPACITY;
    const mesh = new THREE.Mesh(fill, fillMat);
    mesh.renderOrder = 6;
    g.add(mesh);
  }
  return g;
}

function edgesFor(b: StageBody, g: THREE.BufferGeometry): THREE.BufferGeometry {
  if (b.shape !== "sphere") return new THREE.EdgesGeometry(g, 24);
  const pts: number[] = [];
  const ring = (r: number) => {
    const n = 128;
    for (let i = 0; i < n; i++) {
      const a0 = (i / n) * Math.PI * 2;
      const a1 = ((i + 1) / n) * Math.PI * 2;
      pts.push(Math.cos(a0) * r, 0, Math.sin(a0) * r, Math.cos(a1) * r, 0, Math.sin(a1) * r);
    }
  };
  ring(b.rmax);
  if (b.rmin > 0) ring(b.rmin);
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  return out;
}

function disposeGroup(g: THREE.Object3D) {
  g.traverse((o) => {
    if (o instanceof CSS2DObject) o.element.remove();
    const m = o as THREE.Mesh;
    if (m.geometry) m.geometry.dispose();
    const mat = m.material as THREE.Material | THREE.Material[] | undefined;
    if (Array.isArray(mat)) mat.forEach((x) => x.dispose());
    else mat?.dispose();
  });
}

/** two rooms' overlap; the second alone when they barely meet */
function meetRooms(a: NonNullable<Framing["room"]>, b: NonNullable<Framing["room"]>): NonNullable<Framing["room"]> {
  const r = { left: Math.max(a.left, b.left), top: Math.max(a.top, b.top), right: Math.min(a.right, b.right), bottom: Math.min(a.bottom, b.bottom) };
  return r.right - r.left < 80 || r.bottom - r.top < 80 ? b : r;
}

/** where the witness's centre sits (fraction of the width): the middle of the room right of a question card */
/** how much farther the camera stands so the system fits the room a wide card leaves (1 on a large window) */
function roomScale(w: number): number {
  if (!(w > 0)) return 1;
  const clamp = (lo: number, v: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const right = clamp(152, 0.11 * w, 220) + clamp(600, 0.42 * w, 820); // --content-left + --card-q
  const room = (w - 40 - right) / w;
  return clamp(1, 0.45 / Math.max(0.2, room), 1.6);
}

function witnessX(w: number): number {
  if (!(w > 0)) return 0.8;
  const clamp = (lo: number, v: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const right = clamp(152, 0.11 * w, 220) + clamp(600, 0.42 * w, 820); // --content-left + --card-q
  return clamp(0.66, (right + (w - 40)) / 2 / w, 0.82);
}

/** 1, 2, 5 × 10^k metres */
function niceCell(target: number): number {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(target, 1e-6))));
  const m = target / p;
  return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
}

function formatLength(m: number): string {
  if (m >= 1) return `${num(+m.toPrecision(3))} m`;
  return `${num(+(m * 1000).toPrecision(3))} mm`;
}

/** the window's language, as the settings set it on <html lang> */
const localeTag = () => (typeof document !== "undefined" && document.documentElement.lang === "tr" ? "tr-TR" : "en-US");
const num = (x: number) => new Intl.NumberFormat(localeTag(), { maximumSignificantDigits: 6, useGrouping: false }).format(x);
const decimalMark = () => (localeTag() === "tr-TR" ? "," : ".");

export const stage = new Stage();

declare global {
  interface Window {
    __stage?: Stage;
  }
}
if (typeof window !== "undefined") window.__stage = stage;
