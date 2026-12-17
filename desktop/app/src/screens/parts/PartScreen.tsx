/**
 * The part screen: one part built step by step on a screen
 * of its own. The steps are held here; after every change the service works the copies out and OpenCASCADE builds
 * the solid (part.steps_preview), and "Finish part" writes it to the study (part.set_steps). A step that leaves no
 * one solid is said on the settings line, with the last solid on the stage.
 *
 * Keys: V pick, Y face, G move, R turn, S resize, M measure, F fit, Delete removes the step, Ctrl+Z / Ctrl+Y,
 * Escape lets go of what is picked. Shift while dragging: 0.1 mm, 1 degree.
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api } from "../../api";
import { Refused, type Txt } from "../../api/types";
import { thoughtCursor, thoughtPlace, useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom } from "../../app/shell";
import { dispatch, getAssistant, useAssistantWhere, viewFor, type DraftSide, type ProposalRow } from "../../assistant";
import type { MessageKey } from "../../i18n";
import { localeNumber } from "../../i18n/text";
import { parseNumberWithUnit } from "../../system/units";
import { arriveOpen } from "../thought/cards";
import { thought } from "../thought/client";
import { useThoughtFlow } from "../thought/store";
import { Icon, type IconName } from "./icons";
import { ChooseBar, DrawBar, EdgeBar, SketchBar, type DrawTool } from "./PartDraw";
import { PartStage, type PickedFace, type Placed, type PlaneOffer, type Tool, type View } from "./PartStage";
import { acrossAxis, alongAxis, arcCentre, arcPoints, axisOf as turnAxisOf, BASE_PLANES, check, faceplane, inPart, isStraight, middleOf, normalOf, pieces, ring, stretch, type EdgeSig, type Plane, type SketchShape, type UV, type V3 } from "./sketch";
import { at, AXES, axisOf, centred, extents, freshId, ghostCopies, isCylinder, isDrawn, isEdges, isSolidShape, kindOf, startSize, turnOf, uprightTo, type AddKind, type Axis, type Op, type Pattern, type Preview, type Shape, type Step } from "./steps";
import type { PartSurface } from "../../api/types";
import { partScreenAlone, partScreenTarget } from "./store";
import { Box, Num, Seg, StepName } from "./fields";
import "./parts.css";

type Say = (key: MessageKey, vars?: Record<string, string | number>) => string;

const copyOf = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;
const ADD: { kind: AddKind; icon: IconName }[] = [
  { kind: "box", icon: "box" },
  { kind: "cylinder", icon: "cylinder" },
  { kind: "tube", icon: "tube" },
  { kind: "sphere", icon: "sphere" },
];
const OPS: Op[] = ["fuse", "cut", "common"];
const DRAW_TOOLS: [DrawTool, IconName, MessageKey, string][] = [
  ["pick", "pick", "part.draw.pick", "V"],
  ["line", "line", "part.draw.line", "L"],
  ["arc", "arc", "part.draw.arc", "A"],
  ["rect", "rect", "part.draw.rect", "R"],
  ["circle", "circle", "part.draw.circle", "C"],
];
interface FileLook {
  name: string;
  needs_unit: boolean;
  solids: { name: string; size_mm: number[]; box_m: number[] }[];
}

const stepIcon = (s: Step): IconName =>
  s.shape === "round" ? "fillet" : s.shape === "bevel" ? "chamfer" : s.op && s.op !== "fuse" ? s.op : s.shape === "sketch" ? (s.sketch?.make.kind === "turn" ? "revolve" : "extrude") : (kindOf(s) as IconName);

/** an open drawing: its plane, its shapes, the tool, what the hand is in the middle of */
interface Drawing {
  plane: Plane;
  where: string;
  shapes: SketchShape[];
  tool: DrawTool;
  /** the path being drawn */
  path: number | null;
  /** a rectangle's first corner, a circle's centre */
  first: UV | null;
  /** an arc waits for the point it passes through; `closing`: and then the path is closed */
  mid: boolean;
  closing: boolean;
  selected: number | null;
  temp: UV[][];
  /** the step this drawing is of, when it is edited */
  step: string | null;
  span: number;
}

interface Asked {
  steps: Step[];
  selected: string | null;
  drawing?: Drawing | null;
}

const r6 = (v: number) => Math.round(v * 1e6) / 1e6;
const near = (a: EdgeSig, b: EdgeSig) => a.type === b.type && Math.abs(a.length - b.length) < 1e-9 && a.centre.every((c, i) => Math.abs(c - b.centre[i]) < 1e-9) && a.box.every((c, i) => Math.abs(c - b.box[i]) < 1e-9);

/** a plane's name: one of the part's own, or the way a face looks */
function planeName(t: Say, key: string, plane: Plane): string {
  if (key === "xy" || key === "xz" || key === "yz") return t(`part.plane.${key}` as MessageKey);
  const n = normalOf(plane);
  if (!n.some((x) => Math.abs(x) > 1 - 1e-9)) return t("part.plane.slanted");
  const i = n.findIndex((x) => Math.abs(x) > 0.5);
  const side = [["left", "right"], ["front", "back"], ["bottom", "top"]][i][n[i] > 0 ? 1 : 0];
  return t(`part.plane.${side}` as MessageKey);
}

export function PartScreen() {
  const flow = useFlow();
  const tf = useThoughtFlow();
  const { t, tx, locale, reduceMotion } = useSettings();
  const part = useRef(partScreenTarget()).current;
  /** from Home: the screen on its own, its study saved nowhere until the part is put in it */
  const alone = useRef(partScreenAlone()).current;
  const opened = useRef<Step[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [tool, setTool] = useState<Tool>("move");
  const [adding, setAdding] = useState<{ step: Step; at: Placed | null } | null>(null);
  const [dragged, setDragged] = useState<Step | null>(null);
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const [seen, setSeen] = useState<Preview | null>(null);
  /** the last preview with a solid (the stage keeps it through a refusal) */
  const [good, setGood] = useState<{ seen: Preview; steps: Step[] } | null>(null);
  const [building, setBuilding] = useState(false);
  const [name, setName] = useState(() => part ?? "");
  const [section, setSection] = useState<{ axis: 0 | 1 | 2; at: number } | null>(null);
  const [clear, setClear] = useState(false);
  const [snap, setSnap] = useState(true);
  const [face, setFace] = useState<PickedFace | null>(null);
  const [points, setPoints] = useState<[number, number, number][]>([]);
  const [list, setList] = useState(false);
  const [asking, setAsking] = useState(false);
  const [said, setSaid] = useState<Txt | string | null>(null);
  const [busy, setBusy] = useState(false);
  /** what the helper proposes: the steps as they would be, the changed ones' ids */
  const [proposal, setProposal] = useState<{ steps: Step[]; changed: string[]; ghosts: Step[] } | null>(null);
  const past = useRef<Asked[]>([]);
  const future = useRef<Asked[]>([]);
  const [, redraw] = useState(0);
  /* choosing where to draw, the open drawing, edges being picked, the solid they are picked on */
  const [choosing, setChoosing] = useState(false);
  const [planeOver, setPlaneOver] = useState<{ key: string; face: PickedFace | null } | null>(null);
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [edgeWork, setEdgeWork] = useState<{ kind: "round" | "bevel"; r: number } | null>(null);
  const [edgeOver, setEdgeOver] = useState<number | null>(null);
  const [arrowOver, setArrowOver] = useState(false);
  const [pickable, setPickable] = useState<{ key: string; surface: PartSurface | null } | null>(null);
  const typed = useRef("");
  const pointer = useRef<{ at: UV; x: number; y: number } | null>(null);
  const grab = useRef<{ shape: number; corner: number | null; from: UV; was: SketchShape; moved: boolean } | null>(null);

  const now = useRef({ steps, selected, drawing });
  now.current = { steps, selected, drawing };

  /* ---------------- reading the part, and what the steps make */

  const seq = useRef(0);
  const build = useCallback(async (list: Step[]) => {
    const n = ++seq.current;
    if (!list.length) {
      setSeen(null);
      setGood(null);
      setBuilding(false);
      return;
    }
    setBuilding(true);
    try {
      const r = await api.call<Preview>("part.steps_preview", { steps: list });
      if (n !== seq.current) return;
      setSeen(r);
      setSaid(null);
      if (r.ok) setGood({ seen: r, steps: list });
    } catch (e) {
      if (n === seq.current) setSaid(e instanceof Refused ? e.text : e instanceof Error ? e.message : String(e));
    } finally {
      if (n === seq.current) setBuilding(false);
    }
  }, []);

  useEffect(() => {
    let live = true;
    if (!part) return;
    void api
      .call<{ steps: Step[] }>("part.steps", { part })
      .then((r) => {
        if (!live) return;
        // a step read from a recipe has no name: its shape's, in the window's language
        const named = r.steps.map((s, i) => (s.name ? s : { ...s, name: t(!i ? "part.kind.base" : s.op === "cut" && s.shape === "tube" ? "part.kind.hole" : (`part.kind.${kindOf(s)}` as MessageKey)) }));
        opened.current = named;
        setSteps(named);
        void build(named);
      })
      .catch((e: unknown) => live && setSaid(e instanceof Refused ? e.text : e instanceof Error ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [part, build]); // eslint-disable-line react-hooks/exhaustive-deps

  // a new part's name, in the window's language, free in the study
  useEffect(() => {
    if (part) return;
    const taken = new Set((flow.scene?.bodies ?? []).map((b) => b.name));
    let n = 1;
    while (taken.has(t("part.name.new", { n }))) n++;
    setName((x) => x || t("part.name.new", { n }));
  }, [part]); // eslint-disable-line react-hooks/exhaustive-deps

  /** a change: kept for Undo, shown at once, built by the service */
  const change = useCallback(
    (next: Step[], pick?: string | null) => {
      past.current.push(copyOf(now.current));
      if (past.current.length > 80) past.current.shift();
      future.current = [];
      setSteps(next);
      if (pick !== undefined) setSelected(pick);
      setFace(null);
      setPoints([]);
      // a hand's change lets an open proposal go: it was about the part as it was
      setProposal(null);
      dropProposal();
      void build(next);
    },
    [build],
  );
  const goTo = useCallback(
    (a: Asked) => {
      setSteps(a.steps);
      setSelected(a.selected && a.steps.some((s) => s.id === a.selected) ? a.selected : null);
      setFace(null);
      // within a drawing, Undo walks its shapes back; it never closes the drawing
      if (a.drawing && now.current.drawing) setDrawing({ ...a.drawing, path: null, first: null, mid: false, closing: false, temp: [] });
      void build(a.steps);
    },
    [build],
  );
  /** a change to the open drawing: kept for Undo with the steps as they are */
  const drawChange = useCallback((next: Drawing) => {
    past.current.push(copyOf(now.current));
    if (past.current.length > 80) past.current.shift();
    future.current = [];
    setDrawing(next);
  }, []);
  const undo = useCallback(() => {
    const d = now.current.drawing;
    if (d && d.path !== null) {
      // a path being drawn gives back its last point first
      const s = d.shapes[d.path] as Extract<SketchShape, { kind: "path" }>;
      const points = s.points.slice(0, -1);
      const shapes = points.length ? d.shapes.map((x, i) => (i === d.path ? { ...s, points, arcs: Object.fromEntries(Object.entries(s.arcs).filter(([k]) => Number(k) < points.length - 1)) } : x)) : d.shapes.filter((_, i) => i !== d.path);
      setDrawing({ ...d, shapes, path: points.length ? d.path : null, mid: false, closing: false, temp: [] });
      return;
    }
    const a = past.current.pop();
    if (!a) return;
    future.current.push(copyOf(now.current));
    goTo(a);
  }, [goTo]);
  const redo = useCallback(() => {
    const a = future.current.pop();
    if (!a) return;
    past.current.push(copyOf(now.current));
    goTo(a);
  }, [goTo]);

  const step = steps.find((s) => s.id === selected) ?? null;
  const shown = dragged && dragged.id === selected ? dragged : step;
  const base = steps[0] ?? null;
  const isBase = !!step && step.id === base?.id;
  const patch = useCallback(
    (id: string, p: Partial<Step>) => {
      const list = now.current.steps;
      change(list.map((s) => (s.id === id ? { ...s, ...p } : s)));
    },
    [change],
  );
  const remove = useCallback(
    (id: string) => {
      const list = now.current.steps;
      if (list[0]?.id === id && list.length > 1) return;
      change(list.filter((s) => s.id !== id), null);
    },
    [change],
  );

  /* ---------------- tools */

  const pickTool = useCallback((k: Tool) => {
    setTool(k);
    setAdding(null);
    setTip(null);
    setFace(null);
    setPoints([]);
  }, []);

  const startAdd = useCallback(
    (kind: AddKind) => {
      const list = now.current.steps;
      const shape: Shape = kind === "cylinder" ? "tube" : kind;
      if (!list.length) {
        // what the part starts from stands at the part's own origin: nothing to aim at yet
        const id = freshId(list);
        setTool("move");
        change([{ id, name: t("part.kind.base"), shape, op: null, size: startSize(kind, true), unit: "mm", position: { x: 0, y: 0, z: 0 }, rotation: null, through: false, pattern: null }], id);
        return;
      }
      setAdding((a) =>
        a && kindOf(a.step) === kind
          ? null
          : {
              step: { id: "", name: t(`part.kind.${kind}` as MessageKey), shape, op: a?.step.op ?? "fuse", size: startSize(kind, false), unit: "mm", position: { x: 0, y: 0, z: 0 }, rotation: null, through: false, pattern: null },
              at: null,
            },
      );
      setSelected(null);
      setFace(null);
      setPoints([]);
      setTool((x) => (x === "face" || x === "measure" || x === "pick" ? "move" : x));
    },
    [t, change],
  );

  /** a STEP file's one solid: the first step, or one more set on a face */
  const fileOffset = useRef<[number, number, number]>([0, 0, 0]);
  const addFile = useCallback(async () => {
    const path = await api.transport.pickOpen({ title: t("thought.part_file.pick"), name: t("thought.part_file.files"), extensions: ["step", "stp"] });
    if (!path) return;
    try {
      const look = await api.call<FileLook>("geometry.part_file_look", { path });
      const one = look.needs_unit ? null : look.solids.length === 1 ? look.solids[0] : null;
      if (!one) return setSaid(t("part.file.one"));
      const [x, y, z] = one.size_mm;
      const b = one.box_m;
      fileOffset.current = [0, 1, 2].map((i) => ((b[i] + b[i + 3]) / 2) * 1000) as [number, number, number];
      const list = now.current.steps;
      const s: Step = { id: "", name: look.name, shape: "file", op: list.length ? "fuse" : null, size: { x, y, z }, unit: "mm", position: { x: 0, y: 0, z: 0 }, rotation: null, through: false, pattern: null, file: { path, unit: null } };
      setTool("move");
      setFace(null);
      setPoints([]);
      if (!list.length) return change([{ ...s, id: freshId(list) }], null);
      setSelected(null);
      setAdding({ step: s, at: null });
    } catch (e) {
      setSaid(e instanceof Refused ? e.text : e instanceof Error ? e.message : String(e));
    }
  }, [t, change]);

  const place = useCallback(
    (s: Step, p: Placed) => {
      const list = now.current.steps;
      const id = freshId(list);
      const q = p.turn;
      const turned = Math.abs(q.w) < 1 - 1e-12;
      const a = 2 * Math.acos(Math.min(1, Math.max(-1, q.w)));
      const n = Math.sqrt(1 - q.w * q.w) || 1;
      const hole = s.op === "cut" && s.shape === "tube";
      const made: Step = {
        ...s,
        id,
        name: hole ? t("part.kind.hole") : s.name,
        // a file's solid is aimed by its box and stands by its file's origin
        position: { x: p.position[0] - (s.shape === "file" ? fileOffset.current[0] : 0), y: p.position[1] - (s.shape === "file" ? fileOffset.current[1] : 0), z: p.position[2] - (s.shape === "file" ? fileOffset.current[2] : 0) },
        rotation: turned ? { axis: [q.x / n, q.y / n, q.z / n], angle: (a * 180) / Math.PI } : null,
        through: hole,
      };
      setAdding(null);
      setTip(null);
      setTool("move");
      change([...list, made], id);
    },
    [change, t],
  );

  const setOp = useCallback(
    (op: Op) => {
      if (adding) {
        if (now.current.steps.length) setAdding({ ...adding, step: { ...adding.step, op } });
        return;
      }
      const s = now.current.steps.find((x) => x.id === now.current.selected);
      if (!s || s.id === now.current.steps[0]?.id || s.op === op || isEdges(s)) return;
      if (s.sketch) {
        // a drawing cut out is pulled into the part, right through until a depth is said
        const m = s.sketch.make;
        const pull = m.kind === "pull";
        return patch(s.id, { op, through: pull && op === "cut", sketch: { ...s.sketch, make: pull ? { ...m, side: op === "cut" ? -1 : 1 } : m } });
      }
      const hole = op === "cut" && s.shape === "tube";
      const named = [t("part.kind.cylinder"), t("part.kind.tube"), t("part.kind.hole")].includes(s.name);
      patch(s.id, { op, through: hole, ...(named ? { name: hole ? t("part.kind.hole") : t(`part.kind.${kindOf(s)}` as MessageKey) } : {}) });
    },
    [adding, patch, t],
  );

  const setPattern = useCallback(
    (kind: Pattern["kind"]) => {
      const s = now.current.steps.find((x) => x.id === now.current.selected);
      if (!s || s.id === now.current.steps[0]?.id) return;
      const p: Pattern | null = s.pattern?.kind === kind ? null : kind === "row" ? { kind, along: "x", count: 5, pitch: null } : kind === "ring" ? { kind, count: 6 } : { kind, x: true, y: false };
      patch(s.id, { pattern: p });
    },
    [patch],
  );

  /* ---------------- where to draw, the drawing, pulling and turning it, edges */

  const sizeNow = good?.seen.size_mm ?? (steps[0] && isSolidShape(steps[0]) ? extents(steps[0]) : null);
  const span0 = Math.max(40, ...(sizeNow ?? [80, 80, 80])) * 0.7;

  const openDrawing = useCallback((plane: Plane, where: string, shapes: SketchShape[], id: string | null, span: number) => {
    setChoosing(false);
    setPlaneOver(null);
    setEdgeWork(null);
    setFace(null);
    setPoints([]);
    setAdding(null);
    setSelected(null);
    typed.current = "";
    setDrawing({ plane, where, shapes: copyOf(shapes), tool: shapes.length ? "pick" : "line", path: null, first: null, mid: false, closing: false, selected: null, temp: [], step: id, span });
    stage.current?.lookAlong(plane, span);
  }, []);

  const closeDrawing = useCallback(() => {
    const d = now.current.drawing;
    setDrawing(null);
    setTip(null);
    stage.current?.leaveDrawing();
    if (d?.step) setSelected(d.step);
  }, []);

  const startChoose = useCallback(() => {
    if (now.current.drawing) return closeDrawing();
    setSelected(null);
    setAdding(null);
    setEdgeWork(null);
    setFace(null);
    setPoints([]);
    setPlaneOver(null);
    setChoosing((c) => !c);
  }, [closeDrawing]);

  const pickPlane = useCallback(
    (key: string, f: PickedFace | null) => {
      const plane = key === "face" && f ? faceplane(f.normal, f.centre) : BASE_PLANES[key as keyof typeof BASE_PLANES];
      if (!plane) return;
      openDrawing(plane, planeName(t, key, plane), [], null, f ? Math.max(30, ...f.size) * 0.7 : span0);
    },
    [openDrawing, t, span0],
  );

  const editDrawing = useCallback(
    (s: Step) => {
      const sk = s.sketch;
      if (!sk) return;
      const key = (Object.keys(BASE_PLANES) as (keyof typeof BASE_PLANES)[]).find((k) => JSON.stringify(BASE_PLANES[k]) === JSON.stringify(sk.plane)) ?? "face";
      const ext = check(sk.shapes);
      const half = ext.state === "sound" ? Math.max(...ext.outline.map((c) => Math.max(Math.abs(c[0]), Math.abs(c[1])))) * 1.4 : span0;
      openDrawing(sk.plane, planeName(t, key, sk.plane), sk.shapes, s.id, Math.max(30, half));
    },
    [openDrawing, t, span0],
  );

  /** the drawing pulled or turned: a new step, or the edited one made again */
  const makeFrom = useCallback(
    (kind: "pull" | "turn") => {
      const d = now.current.drawing;
      if (!d || check(d.shapes).state !== "sound") return;
      const list = now.current.steps;
      const shapes = copyOf(d.shapes);
      const was = d.step ? list.find((s) => s.id === d.step) : null;
      const named = { pull: t("part.kind.extrude"), turn: t("part.kind.revolve") };
      let id: string;
      let next: Step[];
      if (was?.sketch) {
        const m = was.sketch.make;
        let make: NonNullable<Step["sketch"]>["make"] = m.kind === kind ? m : kind === "pull" ? { kind: "pull", length: 20, side: was.op === "cut" ? -1 : 1 } : { kind: "turn", axis: "v", angle: 360 };
        // a turn about a piece that is no longer a straight line goes about the drawing's upright
        if (make.kind === "turn" && typeof make.axis === "object") {
          const g = shapes[make.axis.shape];
          if (!g || !isStraight(g, make.axis.piece) || make.axis.piece >= pieces(g).length) make = { ...make, axis: "v" };
        }
        id = was.id;
        const name = was.name === named.pull || was.name === named.turn ? named[kind] : was.name;
        next = list.map((s) => (s.id === was.id ? { ...s, name, through: make.kind === "pull" && s.through, sketch: { plane: d.plane, shapes, make } } : s));
      } else {
        id = freshId(list);
        const o = d.plane.origin;
        next = [
          ...list,
          { id, name: named[kind], shape: "sketch", op: list.length ? "fuse" : null, size: {}, unit: "mm", position: { x: o[0], y: o[1], z: o[2] }, rotation: null, through: false, pattern: null, sketch: { plane: d.plane, shapes, make: kind === "pull" ? { kind: "pull", length: 20, side: 1 } : { kind: "turn", axis: "v", angle: 360 } } },
        ];
      }
      setDrawing(null);
      setTip(null);
      stage.current?.leaveDrawing();
      change(next, id);
    },
    [change, t],
  );

  const snapUv = useCallback((p: UV, fine = false): UV => {
    const a = fine || !snap ? 0.1 : 1;
    return [r6(Math.round(p[0] / a) * a), r6(Math.round(p[1] / a) * a)];
  }, [snap]);
  const closeBy = () => Math.max(1.5, (stage.current?.perPx() ?? 0.1) * 9);

  /** a point of a line or an arc: starts a path, goes on with it, or closes it at its start */
  const putPoint = useCallback(
    (p: UV) => {
      const d = now.current.drawing;
      if (!d) return;
      if (d.path === null) {
        drawChange({ ...d, shapes: [...d.shapes, { kind: "path", points: [p], arcs: {}, closed: false }], path: d.shapes.length, selected: null, temp: [] });
        return;
      }
      const s = d.shapes[d.path] as Extract<SketchShape, { kind: "path" }>;
      const put = (g: SketchShape, extra: Partial<Drawing>) => drawChange({ ...d, shapes: d.shapes.map((x, i) => (i === d.path ? g : x)), temp: [], ...extra });
      const n = s.points.length;
      if (d.mid) {
        const arcs = { ...s.arcs, [String(d.closing ? n - 1 : n - 2)]: p };
        return put({ ...s, arcs, closed: d.closing || s.closed }, { mid: false, closing: false, path: d.closing ? null : d.path });
      }
      const start = s.points[0];
      const shut = n > (d.tool === "arc" ? 1 : 2) && Math.hypot(p[0] - start[0], p[1] - start[1]) < closeBy();
      if (d.tool === "arc") return put(shut ? s : { ...s, points: [...s.points, p] }, { mid: true, closing: shut });
      if (shut) {
        setTip(null);
        return put({ ...s, closed: true }, { path: null });
      }
      put({ ...s, points: [...s.points, p] }, {});
    },
    [drawChange],
  );

  /** the shape under a point of the plane (its outline within a few pixels), the later one first */
  const shapeAt = (u: UV, shapes: SketchShape[]): number | null => {
    const tol = (stage.current?.perPx() ?? 0.1) * 7;
    let best: number | null = null;
    let d0 = tol;
    shapes.forEach((g, i) => {
      for (const p of pieces(g))
        for (let j = 0; j + 1 < p.length; j++) {
          const [a, b] = [p[j], p[j + 1]];
          const L = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 || 1;
          const k = Math.max(0, Math.min(1, ((u[0] - a[0]) * (b[0] - a[0]) + (u[1] - a[1]) * (b[1] - a[1])) / L));
          const m = Math.hypot(u[0] - a[0] - k * (b[0] - a[0]), u[1] - a[1] - k * (b[1] - a[1]));
          if (m < d0) {
            d0 = m;
            best = i;
          }
        }
      if (g.kind === "circle" && Math.hypot(u[0] - g.x, u[1] - g.y) < tol) best = i;
    });
    return best;
  };

  const onDraw = {
    down: (raw: UV) => {
      const d = now.current.drawing;
      if (!d || d.tool !== "pick") return;
      const i = shapeAt(raw, d.shapes);
      if (i === null) return;
      const g = d.shapes[i];
      const tol = (stage.current?.perPx() ?? 0.1) * 8;
      const corner = g.kind === "path" ? g.points.findIndex((p) => Math.hypot(p[0] - raw[0], p[1] - raw[1]) < tol) : -1;
      grab.current = { shape: i, corner: corner >= 0 ? corner : null, from: raw, was: copyOf(g), moved: false };
      setDrawing({ ...d, selected: i });
    },
    move: (raw: UV, x: number, y: number) => {
      const d = now.current.drawing;
      if (!d) return;
      const g0 = grab.current;
      if (g0) {
        const [dx, dy] = snapUv([raw[0] - g0.from[0], raw[1] - g0.from[1]]);
        if (!dx && !dy && !g0.moved) return;
        if (!g0.moved) {
          g0.moved = true;
          drawChange(d);
        }
        const f = g0.was;
        const moved: SketchShape =
          f.kind === "path"
            ? g0.corner !== null
              ? { ...f, points: f.points.map((p, k) => (k === g0.corner ? [r6(p[0] + dx), r6(p[1] + dy)] : p)) }
              : { ...f, points: f.points.map((p) => [r6(p[0] + dx), r6(p[1] + dy)] as UV), arcs: Object.fromEntries(Object.entries(f.arcs).map(([k, p]) => [k, [r6(p[0] + dx), r6(p[1] + dy)] as UV])) }
            : { ...f, x: r6(f.x + dx), y: r6(f.y + dy) };
        setDrawing({ ...now.current.drawing!, shapes: d.shapes.map((s, i) => (i === g0.shape ? moved : s)) });
        return;
      }
      const u = snapUv(raw);
      pointer.current = { at: u, x, y };
      let temp: UV[][] = [];
      let text: string | null = null;
      if (d.path !== null) {
        const s = d.shapes[d.path] as Extract<SketchShape, { kind: "path" }>;
        const a = s.points[s.points.length - 1];
        if (d.mid) {
          const b = d.closing ? s.points[0] : a;
          const o = d.closing ? a : s.points[s.points.length - 2];
          temp = [arcPoints(o, u, b)];
        } else {
          temp = [[a, u]];
          const start = s.points[0];
          const shut = s.points.length > 2 && Math.hypot(u[0] - start[0], u[1] - start[1]) < closeBy();
          text = typed.current ? `${typed.current} mm` : shut ? t("part.draw.close") : `${num(Math.hypot(u[0] - a[0], u[1] - a[1]))} mm`;
        }
      } else if (d.first) {
        const a = d.first;
        if (d.tool === "rect") {
          temp = [[a, [u[0], a[1]], u, [a[0], u[1]], a]];
          text = `${num(Math.abs(u[0] - a[0]))} × ${num(Math.abs(u[1] - a[1]))} mm`;
        } else {
          const r = Math.hypot(u[0] - a[0], u[1] - a[1]);
          temp = pieces({ kind: "circle", x: a[0], y: a[1], r });
          text = `Ø ${num(r * 2)} mm`;
        }
      } else if (d.tool !== "pick") text = `${num(u[0])} · ${num(u[1])}`;
      setTip(text ? { x, y, text } : null);
      if (temp.length || d.temp.length) setDrawing({ ...d, temp });
    },
    up: (raw: UV, moved: boolean) => {
      const d = now.current.drawing;
      if (!d) return;
      if (grab.current) {
        grab.current = null;
        return;
      }
      if (moved) return;
      const u = snapUv(raw);
      if (d.tool === "line" || d.tool === "arc") {
        typed.current = "";
        return putPoint(u);
      }
      if (d.tool === "rect" || d.tool === "circle") {
        if (!d.first) return setDrawing({ ...d, first: u });
        const a = d.first;
        if (d.tool === "rect") {
          if (u[0] === a[0] || u[1] === a[1]) return setDrawing({ ...d, first: null, temp: [] });
          drawChange({ ...d, first: null, temp: [], shapes: [...d.shapes, { kind: "rect", x: r6((a[0] + u[0]) / 2), y: r6((a[1] + u[1]) / 2), w: r6(Math.abs(u[0] - a[0])), h: r6(Math.abs(u[1] - a[1])) }] });
        } else {
          const r = r6(Math.hypot(u[0] - a[0], u[1] - a[1]));
          if (!r) return setDrawing({ ...d, first: null, temp: [] });
          drawChange({ ...d, first: null, temp: [], shapes: [...d.shapes, { kind: "circle", x: a[0], y: a[1], r }] });
        }
        setTip(null);
        return;
      }
      setDrawing({ ...d, selected: shapeAt(raw, d.shapes) });
    },
  };

  /** a length typed while a line is drawn: the next point that far towards the pointer; Enter alone ends the path */
  const typedEnter = useCallback(() => {
    const d = now.current.drawing;
    if (!d || d.path === null) return;
    const n = parseNumberWithUnit(typed.current, []).value;
    typed.current = "";
    const p = pointer.current?.at;
    const s = d.shapes[d.path] as Extract<SketchShape, { kind: "path" }>;
    const a = s.points[s.points.length - 1];
    if (n && n > 0 && p) {
      const l = Math.hypot(p[0] - a[0], p[1] - a[1]) || 1;
      return putPoint([r6(a[0] + ((p[0] - a[0]) / l) * n), r6(a[1] + ((p[1] - a[1]) / l) * n)]);
    }
    setDrawing({ ...d, path: null, mid: false, closing: false, temp: [] });
    setTip(null);
  }, [putPoint]);

  const drawTool = useCallback((k: DrawTool) => {
    const d = now.current.drawing;
    if (!d) return;
    setDrawing({ ...d, tool: k, path: d.path !== null && (k === "line" || k === "arc") ? d.path : null, first: null, mid: false, closing: false, temp: [], selected: k === "pick" ? d.selected : null });
    setTip(null);
  }, []);

  /** Escape within a drawing: what is half drawn, then the tool, then the picked shape, then the drawing */
  const drawEscape = useCallback(() => {
    const d = now.current.drawing;
    if (!d) return false;
    if (d.path !== null || d.first) setDrawing({ ...d, path: null, first: null, mid: false, closing: false, temp: [] });
    else if (d.tool !== "pick") setDrawing({ ...d, tool: "pick" });
    else if (d.selected !== null) setDrawing({ ...d, selected: null });
    else closeDrawing();
    setTip(null);
    return true;
  }, [closeDrawing]);

  /* ---- edges */

  const edgeStep = step && isEdges(step) ? step : null;
  const edgeMode = !drawing && !choosing && (!!edgeWork || !!edgeStep);
  const pickSteps = useMemo(() => {
    if (choosing && steps.length && !good?.seen.surface) return steps;
    if (!edgeMode) return null;
    if (edgeStep) return steps.slice(0, steps.findIndex((s) => s.id === edgeStep.id));
    return steps;
  }, [choosing, edgeMode, edgeStep, steps, good]);
  const pickKey = pickSteps && pickSteps.length ? JSON.stringify(pickSteps) : null;
  useEffect(() => {
    if (!pickKey || pickable?.key === pickKey) return;
    let live = true;
    void api
      .call<Preview>("part.steps_preview", { steps: JSON.parse(pickKey) as Step[], edges: true })
      .then((r) => live && setPickable({ key: pickKey, surface: r.ok ? r.surface : null }))
      .catch(() => live && setPickable({ key: pickKey, surface: null }));
    return () => {
      live = false;
    };
  }, [pickKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const pickSurface = pickable && pickable.key === pickKey ? pickable.surface : null;
  const edgeLines = edgeMode ? pickSurface?.edges ?? null : null;

  const startEdges = useCallback(
    (kind: "round" | "bevel") => {
      if (!now.current.steps.length || now.current.drawing) return;
      setChoosing(false);
      setAdding(null);
      setFace(null);
      setPoints([]);
      setSelected(null);
      setEdgeWork((w) => (w && w.kind === kind ? null : { kind, r: w?.r ?? 3 }));
    },
    [],
  );

  const pickEdge = useCallback(
    (i: number | null) => {
      const list = now.current.steps;
      const s = list.find((x) => x.id === now.current.selected);
      const own = s && isEdges(s) ? s : null;
      const lines = edgeLines;
      if (i === null || !lines?.[i]) {
        // a click beside every edge lets the work go
        setEdgeWork(null);
        setSelected(null);
        return;
      }
      const sig = lines[i].signature as EdgeSig;
      if (own) {
        const had = (own.edges ?? []).some((e) => near(e, sig));
        const edges = had ? (own.edges ?? []).filter((e) => !near(e, sig)) : [...(own.edges ?? []), sig];
        if (!edges.length) {
          change(list.filter((x) => x.id !== own.id), null);
          setEdgeWork({ kind: own.shape as "round" | "bevel", r: own.size.r });
        } else patch(own.id, { edges });
        return;
      }
      const w = edgeWork;
      if (!w) return;
      const id = freshId(list);
      setEdgeWork(null);
      change([...list, { id, name: t(w.kind === "round" ? "part.kind.fillet" : "part.kind.chamfer"), shape: w.kind, op: null, size: { r: w.r }, unit: "mm", position: { x: 0, y: 0, z: 0 }, rotation: null, through: false, pattern: null, edges: [sig] }], id);
    },
    [edgeLines, edgeWork, change, patch, t],
  );

  /** the picked edge's like: every straight edge as long, running the same way */
  const parallel = useMemo(() => {
    if (!edgeStep?.edges?.length || !edgeLines) return null;
    const first = edgeLines.find((l) => near(l.signature as EdgeSig, edgeStep.edges![0]));
    if (!first || first.signature.type !== "Line") return null;
    const dir = (l: { points: number[][] }) => {
      const a = l.points[0];
      const b = l.points[l.points.length - 1];
      const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
      const n = Math.hypot(...d) || 1;
      return d.map((x) => x / n);
    };
    const d0 = dir(first);
    const like = edgeLines.filter((l) => !l.seam && l.signature.type === "Line" && Math.abs(l.signature.length - first.signature.length) < 1e-9 && Math.abs(dir(l).reduce((t, x, k) => t + x * d0[k], 0)) > 1 - 1e-9).map((l) => l.signature as EdgeSig);
    return like.length > edgeStep.edges.length ? like : null;
  }, [edgeStep, edgeLines]);

  /* ---- the pull's arrow */

  const pullFrom = useRef(0);
  const onArrow = {
    start: () => {
      const s = live.current.step;
      if (!s?.sketch || s.sketch.make.kind !== "pull") return;
      const worked = seen?.steps.find((x) => x.id === s.id)?.length_mm;
      pullFrom.current = s.through && worked ? worked : s.sketch.make.length;
      setDragged(copyOf(s));
    },
    drag: (by: number, x: number, y: number, fine: boolean) => {
      const s = live.current.step;
      if (!s?.sketch || s.sketch.make.kind !== "pull") return;
      const a = fine || !snap ? 0.1 : 1;
      const length = Math.max(0.5, r6(Math.round((pullFrom.current + by) / a) * a));
      setDragged({ ...s, through: false, sketch: { ...s.sketch, make: { ...s.sketch.make, length } } });
      setTip({ x, y, text: `${num(length)} mm` });
    },
  };

  /* ---------------- the stage */

  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<PartStage | null>(null);
  const cube = useRef<HTMLDivElement>(null);
  const labels = useRef(new Map<HTMLElement, [number, number, number]>());
  const live = useRef({ adding, place, step, steps, dragged, onDraw, onArrow, pickPlane, pickEdge });
  live.current = { adding, place, step, steps, dragged, onDraw, onArrow, pickPlane, pickEdge };

  useLayoutEffect(() => {
    if (!host.current) return;
    const s = new PartStage(host.current, {
      select: (id) => setSelected(id),
      dragStart: () => setDragged(copyOf(live.current.step)),
      drag: (d, words, x, y) => {
        setDragged(d);
        setTip(words ? { x, y, text: words } : null);
      },
      dragEnd: () => {
        const d = live.current.dragged;
        setTip(null);
        setDragged(null);
        if (d && JSON.stringify(d) !== JSON.stringify(live.current.step)) patch(d.id, d);
      },
      hover: (p, x, y) => {
        const a = live.current.adding;
        if (!a) return;
        setAdding({ ...a, at: p });
        setTip({ x, y, text: p ? p.position.map((v, i) => `${AXES[i]} ${localeNumber(v, locale)}`).slice(0, 2).join(" · ") + " mm" : t("part.add.hint") });
      },
      place: (p) => {
        const a = live.current.adding;
        if (a) live.current.place(a.step, p);
      },
      point: (p) => setPoints((l) => (l.length === 2 ? [p] : [...l, p])),
      face: (f) => {
        setFace(f);
        setSelected(null);
      },
      planeOver: (key, f) => {
        setPlaneOver((was) => (was?.key === key && JSON.stringify(was?.face?.centre) === JSON.stringify(f?.centre) ? was : key ? { key, face: f } : null));
        setFace((was) => (JSON.stringify(was?.centre) === JSON.stringify(f?.centre) ? was : f));
      },
      planePick: (key, f) => live.current.pickPlane(key, f),
      drawDown: (p) => live.current.onDraw.down(p),
      drawMove: (p, x, y) => live.current.onDraw.move(p, x, y),
      drawUp: (p, moved) => live.current.onDraw.up(p, moved),
      edgeOver: (i) => setEdgeOver(i),
      edgePick: (i) => live.current.pickEdge(i),
      arrowOver: (on) => setArrowOver(on),
      arrowStart: () => live.current.onArrow.start(),
      arrowDrag: (by, x, y, fine) => live.current.onArrow.drag(by, x, y, fine),
      arrowEnd: () => {
        const d = live.current.dragged;
        setTip(null);
        setDragged(null);
        if (d && JSON.stringify(d) !== JSON.stringify(live.current.step)) patch(d.id, d);
      },
      frame: () => {
        const st = stage.current;
        if (!st) return;
        if (cube.current) cube.current.style.transform = st.cubeMatrix();
        for (const [el, p] of labels.current) {
          const [x, y] = st.project(p);
          el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`;
        }
      },
    });
    stage.current = s;
    // the window walks aim at the stage through this, in the dev server only
    if (import.meta.env.DEV) (window as unknown as { __partStage?: PartStage }).__partStage = s;
    return () => {
      stage.current = null;
      s.dispose();
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const placed = useMemo(() => {
    const out: View["placed"] = {};
    const from = seen && seen.steps.length ? seen : good?.seen;
    for (const s of from?.steps ?? []) out[s.id] = { size: s.size, copies: s.pieces.map((p) => ({ position: at(p.position), turn: turnOf(p.rotation) })), offset: s.offset ?? [0, 0, 0] };
    return out;
  }, [seen, good]);
  // while the solid is not the steps' (a refusal, a build on its way), the stage keeps the last one
  const surface = good?.seen.surface ?? null;
  const onStage = good && !surface ? good.steps : steps;
  const middle = base && isSolidShape(base) ? centred(base, seen ?? good?.seen ?? null) : null;
  const dims = useMemo(() => dimensions(shown, middle, seen, adding || section || tool === "pick" || tool === "face" || tool === "measure" || !shown || !isSolidShape(shown) || (base ? !isSolidShape(base) : true) ? false : true), [shown, base, seen, good, adding, section, tool]); // eslint-disable-line react-hooks/exhaustive-deps

  /* what the drawing tools put on the stage */
  const drawCheck = drawing ? check(drawing.shapes) : null;
  const planes = useMemo((): PlaneOffer[] | null => {
    if (!choosing) return null;
    const [sx, sy, sz] = (sizeNow ?? [100, 60, 40]).map((v) => Math.max(v * 1.3, 60));
    return [
      { key: "xy", plane: BASE_PLANES.xy, w: sx, h: sy, open: true },
      { key: "xz", plane: BASE_PLANES.xz, w: sx, h: sz, open: true },
      { key: "yz", plane: BASE_PLANES.yz, w: sy, h: sz, open: true },
    ];
  }, [choosing, sizeNow?.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  const sketchView = useMemo(() => {
    if (!drawing || !drawCheck) return null;
    const c = drawCheck;
    const busy = drawing.path !== null || !!drawing.first;
    return {
      plane: drawing.plane,
      shapes: drawing.shapes,
      selected: drawing.selected,
      temp: drawing.temp,
      marks: !busy && (c.state === "open" || c.state === "crossing" || c.state === "outside" || c.state === "nested") ? c.points : [],
      gap: !busy && c.state === "open" && c.gap > 0.01 ? c.points : null,
      fill: c.state === "sound" ? { outline: c.outline, holes: c.holes } : null,
      span: drawing.span,
    };
  }, [drawing, drawCheck]);
  const shownSketch = shown && isDrawn(shown) && shown.sketch && !drawing ? shown.sketch : null;
  const shownCheck = shownSketch ? check(shownSketch.shapes) : null;
  const workedLength = shown ? seen?.steps.find((x) => x.id === shown.id)?.length_mm ?? null : null;
  const pullLength = shownSketch?.make.kind === "pull" ? (shown!.through && workedLength ? workedLength : shownSketch.make.length) : 0;
  const refusedHere = !!seen && !seen.ok && seen.refused?.step === shown?.id;
  const plan10 = useMemo(() => {
    const out: { arrow: View["arrow"]; dashed: V3[][] } = { arrow: null, dashed: [] };
    // a drawing the helper proposes: its outline where it is drawn, and where it is pulled to
    for (const g of proposal?.ghosts ?? []) {
      const c = g.sketch ? check(g.sketch.shapes) : null;
      if (!g.sketch || c?.state !== "sound") continue;
      const m = g.sketch.make;
      for (const r of [c.outline, ...c.holes])
        for (const w of m.kind === "pull" ? [0, m.side * m.length] : [0]) out.dashed.push([...r, r[0]].map((q) => inPart(g.sketch!.plane, q[0], q[1], w)));
    }
    const sk = shownSketch;
    if (!sk || shownCheck?.state !== "sound") return out;
    const n = normalOf(sk.plane);
    const cut = shown!.op === "cut";
    const loop = (w: number) => [...shownCheck.outline, shownCheck.outline[0]].map((c) => inPart(sk.plane, c[0], c[1], w));
    if (sk.make.kind === "pull") {
      if (cut || refusedHere) out.dashed.push(loop(0));
      if (cut) out.dashed.push(loop(-pullLength));
      if (!refusedHere) {
        const m = middleOf(shownCheck.outline);
        out.arrow = { at: inPart(sk.plane, m[0], m[1], cut ? 0 : pullLength), dir: (cut ? n.map((x) => -x) : n) as V3, over: arrowOver };
      }
    } else {
      const ax = turnAxisOf(sk);
      if (ax) {
        const reach = Math.max(...shownCheck.outline.map((c) => Math.hypot(c[0] - ax.at[0], c[1] - ax.at[1]))) * 1.25;
        out.dashed.push([inPart(sk.plane, ax.at[0] - ax.dir[0] * reach * 0.3, ax.at[1] - ax.dir[1] * reach * 0.3), inPart(sk.plane, ax.at[0] + ax.dir[0] * reach, ax.at[1] + ax.dir[1] * reach)]);
      }
    }
    return out;
  }, [shownSketch, shownCheck, shown, pullLength, refusedHere, arrowOver, proposal]);
  const edgesView = useMemo(() => {
    if (!edgeLines) return null;
    const own = edgeStep?.edges ?? [];
    return {
      lines: edgeLines.map((l) => ({ points: l.points.map((p) => [p[0] * 1000, p[1] * 1000, p[2] * 1000] as V3), seam: l.seam })),
      picked: edgeLines.map((l, i) => (own.some((e) => near(e, l.signature as EdgeSig)) ? i : -1)).filter((i) => i >= 0),
      over: edgeOver,
    };
  }, [edgeLines, edgeStep, edgeOver]);
  /** numbers on the stage for a drawing (each piece's length, a rectangle's sides, a circle's Ø, an arc's R, the gap
   * of an open one) and for a pulled or turned step (its length, its angle); typed, they change it */
  const drawLabels = useMemo(() => {
    const out: { key: string; p: V3; value: number; pre?: string; unit: string; set?: (v: number) => void }[] = [];
    const px = stage.current?.perPx() ?? 0.2;
    const off = px * 22;
    const d = drawing;
    if (d) {
      const P = d.plane;
      const at = (u: number, v: number) => inPart(P, u, v, px);
      const setShape = (i: number, g: SketchShape) => drawChange({ ...d, shapes: d.shapes.map((x, k) => (k === i ? g : x)) });
      d.shapes.forEach((g, i) => {
        if (d.shapes.length > 4 && i !== d.selected) return;
        if (i === d.path) return;
        if (g.kind === "rect") {
          out.push({ key: `${i}w`, p: at(g.x, g.y - g.h / 2 - off), value: g.w, unit: "mm", set: (v) => v > 0 && setShape(i, { ...g, w: v }) });
          out.push({ key: `${i}h`, p: at(g.x + g.w / 2 + off * 1.4, g.y), value: g.h, unit: "mm", set: (v) => v > 0 && setShape(i, { ...g, h: v }) });
        } else if (g.kind === "circle") out.push({ key: `${i}d`, p: at(g.x + g.r + off * 1.3, g.y), value: g.r * 2, pre: "Ø", unit: "mm", set: (v) => v > 0 && setShape(i, { ...g, r: v / 2 }) });
        else {
          const ccw = ring({ ...g, closed: true })[0] === pieces({ ...g, closed: true })[0][0];
          const seenR = new Set<string>();
          const seenL = new Set<string>();
          pieces(g).forEach((p, j) => {
            const a = p[0];
            const b = p[p.length - 1];
            const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
            const out1 = (ccw ? 1 : -1) * 1;
            const nn: UV = [((b[1] - a[1]) / l) * out1, (-(b[0] - a[0]) / l) * out1];
            if (!isStraight(g, j)) {
              const c = arcCentre(a, g.arcs[String(j)], b);
              const R = c ? Math.hypot(a[0] - c[0], a[1] - c[1]) : 0;
              const m = p[Math.floor(p.length / 2)];
              if (seenR.has(R.toFixed(3))) return;
              seenR.add(R.toFixed(3));
              out.push({ key: `${i}r${j}`, p: at(m[0] + nn[0] * off, m[1] + nn[1] * off), value: R, pre: "R", unit: "mm" });
              return;
            }
            const k = `${l.toFixed(3)}|${Math.abs(nn[0]).toFixed(3)}`;
            if (g.closed && seenL.has(k)) return;
            seenL.add(k);
            out.push({ key: `${i}l${j}`, p: at((a[0] + b[0]) / 2 + nn[0] * off, (a[1] + b[1]) / 2 + nn[1] * off), value: Math.hypot(b[0] - a[0], b[1] - a[1]), unit: "mm", set: (v) => v > 0 && setShape(i, stretch(g, j, v)) });
          });
        }
      });
      const c = drawCheck;
      if (c?.state === "open" && d.path === null && c.gap > 0.01) {
        const [a, b] = c.points;
        out.push({ key: "gap", p: at((a[0] + b[0]) / 2 - (off * Math.abs(a[1] - b[1])) / c.gap, (a[1] + b[1]) / 2 + (off * Math.abs(a[0] - b[0])) / c.gap), value: c.gap, unit: t("part.draw.gap") });
      }
      return out;
    }
    const sk = shownSketch;
    if (!sk || !shown || shownCheck?.state !== "sound" || refusedHere) return out;
    const setMake = (m: NonNullable<Step["sketch"]>["make"]) => patch(shown.id, { sketch: { ...sk, make: m }, ...(m.kind === "pull" ? { through: false } : {}) });
    if (sk.make.kind === "pull" && !(shown.op === "cut" && shown.through)) {
      const make = sk.make;
      const u = Math.max(...shownCheck.outline.map((c) => c[0])) + off * 1.4;
      out.push({ key: "length", p: inPart(sk.plane, u, middleOf(shownCheck.outline)[1], ((shown.op === "cut" ? -1 : 1) * pullLength) / 2), value: pullLength, unit: "mm", set: (v) => v > 0 && setMake({ ...make, length: v }) });
    } else if (sk.make.kind === "turn") {
      const make = sk.make;
      const ax = turnAxisOf(sk);
      if (ax) {
        const reach = Math.max(...shownCheck.outline.map((c) => Math.hypot(c[0] - ax.at[0], c[1] - ax.at[1])));
        out.push({ key: "angle", p: inPart(sk.plane, ax.at[0] + ax.dir[0] * reach * 1.1, ax.at[1] + ax.dir[1] * reach * 1.1), value: make.angle, unit: "°", set: (v) => v > 0 && setMake({ ...make, angle: Math.min(360, v) }) });
      }
    }
    return out;
  }, [drawing, drawCheck, shownSketch, shownCheck, shown, pullLength, refusedHere, drawChange, patch, t]);
  // choosing a plane, or picking edges of a part the window draws itself: the solid as the service built it
  const stageSurface = (choosing || edgeMode) && !surface ? pickSurface : surface;

  useEffect(() => {
    const st = stage.current;
    if (!st) return;
    st.update({
      steps: stageSurface ? steps : onStage,
      placed,
      surface: stageSurface,
      selected: drawing || choosing ? null : shown,
      tool,
      adding,
      proposed: proposal?.ghosts ?? [],
      dragging: !!dragged,
      section: drawing ? null : section,
      transparent: clear,
      snap,
      face,
      points,
      reduceMotion,
      planes,
      planeOver: planeOver?.key === "face" ? null : planeOver?.key ?? null,
      sketch: sketchView,
      edges: edgesView,
      arrow: drawing ? null : plan10.arrow,
      dashed: drawing ? [] : plan10.dashed,
    });
    if (dims.lines.length && !drawing) st.rule(dims.lines);
  }, [steps, placed, stageSurface, shown, tool, adding, dragged, section, clear, snap, face, points, reduceMotion, dims, onStage, proposal, planes, planeOver, sketchView, edgesView, plan10, drawing, choosing]);

  // where the axes' letters stand, at the handles' ends
  const axes = useMemo(() => {
    const st = stage.current;
    if (!st || !shown || adding || !["move", "size"].includes(tool) || dragged || !isSolidShape(shown) || drawing || choosing) return [];
    const p = at(shown.position);
    const u = st.reach(p);
    const e = extents(shown);
    return [0, 1, 2]
      .filter((i) => !(tool === "move" && shown.pattern?.kind === "row" && shown.pattern.pitch === null && AXES[i] === shown.pattern.along) && !(shown.through && i === 2))
      .map((i) => ({ axis: AXES[i], p: p.map((v, k) => (k === i ? v + (tool === "size" ? e[i] / 2 : 0) + u * 1.16 : v)) as [number, number, number] }));
  }, [shown, tool, adding, dragged, seen, drawing, choosing]);

  const label = (p: [number, number, number]) => (el: HTMLElement | null) => {
    if (el) {
      labels.current.set(el, p);
      for (const k of labels.current.keys()) if (!k.isConnected) labels.current.delete(k);
    }
  };

  /* ---------------- leaving and finishing */

  const dirty = useCallback(() => now.current.steps.length !== opened.current.length || now.current.steps.some((s, i) => !sameStep(s, opened.current[i])) || (!!part && name !== part), [part, name]);
  const toSystem = useCallback(() => flow.enterPlace(thoughtCursor("system"), thoughtPlace("system"), { back: true }), [flow]);
  // on its own, letting go goes Home: the study it stood in was never saved
  const leave = useCallback(() => (alone ? flow.goHome() : toSystem()), [flow, alone, toSystem]);
  const cancel = useCallback(() => {
    if (dirty() && now.current.steps.length) setAsking(true);
    else leave();
  }, [dirty, leave]);

  const refused = seen && !seen.ok ? seen.refused : null;
  const canFinish = !!steps.length && !building && !refused && !busy && !!good && good.steps === steps && !drawing && !choosing;
  const finish = useCallback(async () => {
    setBusy(true);
    try {
      if (part && !dirty()) return toSystem();
      const r = await thought.edit("system", "part.set_steps", { steps: now.current.steps, name, ...(part ? { part } : {}) }, null);
      if (r.refused) {
        setSaid(r.refused.text);
        return;
      }
      // on its own: the study it was in becomes a draft now, saved like any new study's
      if (alone) flow.keepStudy();
      await flow.afterEdit();
      const row = r.card.open?.row ?? `part:${name}`;
      arriveOpen("system", { row, section: null });
      // to the System card with the part on it (on its own, the card stands under this screen: newLoose)
      toSystem();
    } catch (e) {
      setSaid(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, [part, name, dirty, toSystem, flow, alone]);

  /** the part as a file of its own: STEP or STL, wherever the person puts it; the study is untouched */
  const [wrote, setWrote] = useState<{ name: string; at: number } | null>(null);
  const exportPart = useCallback(async () => {
    const plain = (name.trim() || t("part.name.new", { n: 1 })).replace(/[\\/:*?"<>|]+/g, "_");
    const path = await api.transport.pickSave(`${plain}.step`, {
      title: t("part.export.title"),
      kinds: [
        { name: t("part.export.step"), extensions: ["step", "stp"] },
        { name: t("part.export.stl"), extensions: ["stl"] },
      ],
    });
    if (!path) return;
    setBusy(true);
    try {
      const r = await api.call<{ path: string }>("part.export", { steps: now.current.steps, path });
      setSaid(null);
      setWrote({ name: r.path.split("/").pop() ?? r.path, at: Date.now() });
    } catch (e) {
      setSaid(e instanceof Refused ? e.text : e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, [name, t]);
  useEffect(() => {
    if (!wrote) return;
    const id = window.setTimeout(() => setWrote(null), 6000);
    return () => window.clearTimeout(id);
  }, [wrote]);

  // the shell's own row is out of the way; Escape lets go of what is in hand before it leaves
  const letGo = useCallback(() => {
    if (asking) setAsking(false);
    else if (now.current.drawing) drawEscape();
    else if (choosing) {
      setChoosing(false);
      setPlaneOver(null);
      setFace(null);
    } else if (edgeWork) {
      setEdgeWork(null);
      setEdgeOver(null);
    } else if (list) setList(false);
    else if (adding) {
      setAdding(null);
      setTip(null);
    } else if (face || points.length) {
      setFace(null);
      setPoints([]);
    } else if (now.current.selected) setSelected(null);
    else cancel();
    return true;
  }, [asking, list, adding, face, points, cancel, drawEscape, choosing, edgeWork]);
  useBottom({ showBack: false, showContinue: false, hints: [], onEscape: letGo });
  const side: DraftSide = {
    begin: async () => {
      setProposal(null);
      await api.call("part.draft_set", { steps: now.current.steps, part });
    },
    end: async (keep) => {
      const r = await api.call<{ draft: { steps: Step[]; sources: Record<string, { size?: string; position?: string }> } | null }>("part.draft_end", {});
      if (!keep || !r.draft) return [];
      const was = now.current.steps;
      // a step the helper made without a name of the person's is named in the window's language
      const own = (x: Step): Step => {
        if (was.some((y) => y.id === x.id) || !(isDrawn(x) || isEdges(x)) || !["Extrusion", "Revolution", "Fillet", "Chamfer", x.id].includes(x.name)) return x;
        const kind = x.shape === "round" ? "fillet" : x.shape === "bevel" ? "chamfer" : x.sketch?.make.kind === "turn" ? "revolve" : "extrude";
        return { ...x, name: t(`part.kind.${kind}` as MessageKey) };
      };
      const next = r.draft.steps.map(inMm).map(own);
      const changed = next.filter((x) => !sameStep(x, was.find((y) => y.id === x.id))).map((x) => x.id);
      const gone = was.filter((x) => !next.some((y) => y.id === x.id));
      if (!changed.length && !gone.length) return [];
      const seen = next.length ? await api.call<Preview>("part.steps_preview", { steps: next, solid: false }).catch(() => null) : null;
      // drawn as the service works them out (a cut right through has the length it found)
      const worked = (x: Step) => {
        const w = seen?.steps.find((y) => y.id === x.id);
        return w ? { ...x, size: w.size, position: w.position } : x;
      };
      setProposal({ steps: next, changed, ghosts: next.filter((x) => changed.includes(x.id)).map(worked) });
      setAdding(null);
      setSelected(null);
      return proposalRows(next.filter((x) => changed.includes(x.id)), gone, seen, r.draft.sources, t, (v) => localeNumber(Number(v.toFixed(3)), locale));
    },
    apply: () => {
      const p = proposalRef.current;
      if (p) change(p.steps, p.changed.at(-1) ?? null);
      setProposal(null);
    },
    drop: () => setProposal(null),
  };
  const proposalRef = useRef(proposal);
  proposalRef.current = proposal;
  useAssistantWhere({ kind: "part" }, undefined, undefined, side);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.partScreen = "";
    // the helper stands open on this screen (the approved mockup); focus stays where it is
    if (!getAssistant().open) dispatch({ type: "open", view: viewFor(getAssistant(), { kind: "part" }) });
    return () => {
      delete root.dataset.partScreen;
    };
  }, []);

  useEffect(() => {
    const keys: Record<string, Tool> = { v: "pick", y: "face", g: "move", r: "turn", s: "size", m: "measure" };
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.defaultPrevented || e.isComposing || e.altKey) return;
      const k = e.key.toLowerCase();
      // a box being typed in keeps its keys; an empty one has nothing of its own to undo
      const box = el?.closest<HTMLInputElement | HTMLTextAreaElement>("input, textarea, [contenteditable]");
      if (box && !((e.ctrlKey || e.metaKey) && box.value === "")) return;
      if (e.ctrlKey || e.metaKey) {
        if (k === "z" && !e.shiftKey) undo();
        else if (k === "y" || (k === "z" && e.shiftKey)) redo();
        else return;
        return e.preventDefault();
      }
      const d = now.current.drawing;
      if (d) {
        // a drawing's keys: its tools, a length typed while a line is drawn, Delete the picked shape
        const drawKeys: Record<string, DrawTool> = { v: "pick", l: "line", a: "arc", r: "rect", c: "circle" };
        if (d.path !== null && /^[0-9.,]$/.test(k)) {
          typed.current += k;
          const p = pointer.current;
          if (p) setTip({ x: p.x, y: p.y, text: `${typed.current} mm` });
        } else if (d.path !== null && k === "backspace") typed.current = typed.current.slice(0, -1);
        else if (k === "enter") typedEnter();
        else if (drawKeys[k]) drawTool(drawKeys[k]);
        else if (k === "f") stage.current?.fit();
        else if ((k === "delete" || k === "backspace") && d.selected !== null) drawChange({ ...d, shapes: d.shapes.filter((_, i) => i !== d.selected), selected: null });
        else return;
        return e.preventDefault();
      }
      if (keys[k]) pickTool(keys[k]);
      else if (k === "f") stage.current?.fit();
      else if ((k === "delete" || k === "backspace") && now.current.selected) remove(now.current.selected);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo, pickTool, remove, typedEnter, drawTool, drawChange]);

  // an undo, a redo: their buttons follow
  useEffect(() => redraw((n) => n + 1), [steps]);

  /* ---------------- drawing */

  const num = (v: number) => localeNumber(Number(v.toFixed(3)), locale);
  const op = adding ? adding.step.op : step && !isBase ? step.op : null;
  const canOp = adding ? !!steps.length : !!step && !isBase && !isEdges(step) && !drawing && !choosing;
  const tools: [Tool, IconName, MessageKey, string][] = [
    ["pick", "pick", "part.tool.pick", "V"],
    ["face", "face", "part.tool.face", "Y"],
    ["move", "move", "part.tool.move", "G"],
    ["turn", "turn", "part.tool.turn", "R"],
    ["size", "size", "part.tool.size", "S"],
    ["measure", "measure", "part.tool.measure", "M"],
  ];
  const drawHint = !drawing
    ? null
    : drawing.path !== null
      ? t(drawing.mid ? "part.draw.through" : "part.draw.next")
      : drawing.first
        ? t(drawing.tool === "rect" ? "part.draw.corner2" : "part.draw.radius")
        : drawCheck?.state === "empty"
          ? t(drawing.tool === "rect" ? "part.draw.corner" : drawing.tool === "circle" ? "part.draw.centre" : drawing.tool === "pick" ? "part.draw.tool" : "part.draw.start")
          : null;
  const volume = good?.seen.volume_cm3 ?? null;
  const span = good?.seen.size_mm ?? (base ? extents(base) : [100, 100, 100]);

  return (
    <div className="ps" data-part={part ?? ""} data-steps={steps.length} data-building={building || undefined}>
      <div ref={host} className="ps-stage" />
      <div className="ps-over" aria-hidden={false}>
        {axes.map((a) => (
          <span key={a.axis} ref={label(a.p)} className="ps-axis" aria-hidden="true">
            {a.axis}
          </span>
        ))}
        {dims.labels.map((d) => (
          <span key={d.key} ref={label(d.p)} className="ps-dim">
            {d.set ? <Num label={`${t("part.set.place")} ${d.key}`} value={d.value} onCommit={(v) => d.set && patch(shown!.id, d.set(v))} /> : num(d.value)}
            <em>mm</em>
          </span>
        ))}
        {drawLabels.map((d) => (
          <span key={`d${d.key}`} ref={label(d.p)} className="ps-dim" data-dim={d.key}>
            {d.pre ? <em>{d.pre}</em> : null}
            {d.set ? <Num label={d.pre ?? d.key} value={d.value} onCommit={(v) => d.set?.(v)} /> : num(d.value)}
            <em>{d.unit}</em>
          </span>
        ))}
        {face && !choosing ? (
          <span ref={label(face.centre)} className="ps-dim">
            {num(face.size[0])} × {num(face.size[1])}
            <em>mm</em>
          </span>
        ) : null}
        {points.length === 2 ? (
          <span ref={label([0, 1, 2].map((i) => (points[0][i] + points[1][i]) / 2) as [number, number, number])} className="ps-dim">
            {num(Math.hypot(...[0, 1, 2].map((i) => points[0][i] - points[1][i])))}
            <em>mm</em>
          </span>
        ) : null}
      </div>

      {/* the title bar lets the pointer through here: the window is still moved by its empty room */}
      <div className="ps-drag" data-tauri-drag-region />
      <div className="ps-head">
        <button type="button" className="ps-back" onClick={cancel}>
          ‹ {t("part.leave")}
        </button>
        {asking ? (
          <span className="ps-ask" role="alert">
            {t("part.leave.ask")}
            <button type="button" onClick={leave}>
              {t("part.leave.yes")}
            </button>
            <button type="button" onClick={() => setAsking(false)}>
              {t("part.leave.no")}
            </button>
          </span>
        ) : (
          <>
            <span className="ps-trail">
              {alone ? t("part.alone.trail") : (tf ? (typeof tf.title === "string" ? tf.title : tx(tf.title)) : "") || t("bar.untitled")}
              {"  ›"}
            </span>
            <input className="ps-name" aria-label={t("part.name")} value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => (e.key === "Enter" || e.key === "Escape") && (e.preventDefault(), e.stopPropagation(), e.currentTarget.blur())} />
          </>
        )}
      </div>
      {steps.length ? (
        <div className="ps-state" role="status">
          {building ? t("part.state.building") : refused ? t("part.state.last") : t("part.state.one")}
          {volume !== null && !building ? <b className="num">{num(Number(volume.toPrecision(4)))} cm³</b> : null}
          <i aria-hidden="true" />
          {/* a file just written says so here, for a while, in place of what reads the part */}
          {wrote ? (
            <span className="ps-wrote">{t("part.export.done", { name: wrote.name })}</span>
          ) : (
            <span>
              {t("part.state.reads")} · {steps.length > 1 || base?.shape === "file" ? <s>{t("part.state.reads.not")}</s> : t("part.state.reads.not")}
            </span>
          )}
        </div>
      ) : null}
      <div className="ps-ends">
        <button type="button" className="ps-export" disabled={!canFinish} title={t("part.export.hint")} onClick={() => void exportPart()}>
          <Icon name="export" />
          {t("part.export")}
        </button>
        <button type="button" className="ps-finish" disabled={!canFinish} onClick={() => void finish()}>
          {t(alone ? "part.finish.study" : "part.finish")}
        </button>
      </div>

      <div className="ps-commands glass" role="toolbar" aria-label={t("part.screen.open")}>
        <div className="ps-group">
          {ADD.map((a) => (
            <button key={a.kind} type="button" data-add={a.kind} disabled={!!drawing} className={adding && kindOf(adding.step) === a.kind ? "is-on" : ""} aria-pressed={!!adding && kindOf(adding.step) === a.kind} onClick={() => startAdd(a.kind)}>
              <Icon name={a.icon} />
              {t(`part.kind.${a.kind}` as MessageKey)}
            </button>
          ))}
          <button type="button" data-add="file" disabled={!!drawing} className={adding?.step.shape === "file" ? "is-on" : ""} aria-pressed={adding?.step.shape === "file"} onClick={() => (adding?.step.shape === "file" ? (setAdding(null), setTip(null)) : void addFile())}>
            <Icon name="file" />
            {t("part.kind.file")}
          </button>
        </div>
        <div className="ps-group">
          {OPS.map((o) => (
            <button key={o} type="button" data-op={o} disabled={!canOp} className={canOp && op === o ? "is-on" : ""} aria-pressed={canOp && op === o} onClick={() => setOp(o)}>
              <Icon name={o} />
              {t(`part.op.${o}` as MessageKey)}
            </button>
          ))}
        </div>
        <div className="ps-group">
          {(["row", "ring", "mirror"] as const).map((k) => (
            <button key={k} type="button" data-pattern={k} disabled={!step || isBase || !!adding || !isSolidShape(step) || !!drawing || (k === "mirror" && step.shape === "file")} className={step?.pattern?.kind === k ? "is-on" : ""} aria-pressed={step?.pattern?.kind === k} onClick={() => setPattern(k)}>
              <Icon name={k} />
              {t(`part.pattern.${k}` as MessageKey)}
            </button>
          ))}
        </div>
        <div className="ps-group" data-group="draw">
          <button type="button" data-cmd="sketch" className={drawing || choosing ? "is-on" : ""} aria-pressed={!!drawing || choosing} onClick={startChoose}>
            <Icon name="sketch" />
            {t("part.cmd.sketch")}
          </button>
          {(["pull", "turn"] as const).map((k) => {
            const on = !drawing && !!step?.sketch && step.sketch.make.kind === k;
            return (
              <button key={k} type="button" data-cmd={k === "pull" ? "extrude" : "revolve"} disabled={!!drawing && drawCheck?.state !== "sound"} className={on ? "is-on" : ""} aria-pressed={on} onClick={() => (drawing ? makeFrom(k) : startChoose())}>
                <Icon name={k === "pull" ? "extrude" : "revolve"} />
                {t(k === "pull" ? "part.cmd.extrude" : "part.cmd.revolve")}
              </button>
            );
          })}
          {(["round", "bevel"] as const).map((k) => {
            const on = edgeWork?.kind === k || (!drawing && step?.shape === k);
            return (
              <button key={k} type="button" data-cmd={k === "round" ? "fillet" : "chamfer"} disabled={!steps.length || !!drawing || choosing} className={on ? "is-on" : ""} aria-pressed={on} onClick={() => startEdges(k)}>
                <Icon name={k === "round" ? "fillet" : "chamfer"} />
                {t(k === "round" ? "part.cmd.fillet" : "part.cmd.chamfer")}
              </button>
            );
          })}
        </div>
      </div>

      {choosing ? (
        <ChooseBar t={t} where={planeOver ? planeName(t, planeOver.key, planeOver.key === "face" && planeOver.face ? faceplane(planeOver.face.normal, planeOver.face.centre) : BASE_PLANES[planeOver.key as keyof typeof BASE_PLANES]) : null} />
      ) : drawing && drawCheck ? (
        <DrawBar
          t={t}
          num={num}
          where={drawing.where}
          shape={drawing.selected !== null ? drawing.shapes[drawing.selected] ?? null : null}
          check={drawCheck}
          hint={drawHint}
          onShape={(g) => drawChange({ ...drawing, shapes: drawing.shapes.map((x, i) => (i === drawing.selected ? g : x)) })}
          onRemoveShape={() => drawChange({ ...drawing, shapes: drawing.shapes.filter((_, i) => i !== drawing.selected), selected: null })}
          onMake={makeFrom}
          onJoin={() => {
            const c = drawCheck;
            if (c.state === "open") drawChange({ ...drawing, shapes: drawing.shapes.map((x, i) => (i === c.shape && x.kind === "path" ? { ...x, closed: true } : x)), path: null, temp: [] });
          }}
        />
      ) : edgeMode && !(refused && step?.id === refused.step) ? (
        <EdgeBar
          t={t}
          kind={(edgeStep ? edgeStep.shape : edgeWork!.kind) as "round" | "bevel"}
          r={edgeStep ? edgeStep.size.r : edgeWork!.r}
          count={edgeStep?.edges?.length ?? 0}
          onR={(v) => (edgeStep ? patch(edgeStep.id, { size: { r: v } }) : setEdgeWork({ ...edgeWork!, r: v }))}
          onParallel={parallel && edgeStep ? () => patch(edgeStep.id, { edges: parallel }) : null}
          onRemove={edgeStep ? () => remove(edgeStep.id) : null}
        />
      ) : shown?.sketch && !(refused && step?.id === refused.step) ? (
        <SketchBar t={t} num={num} step={shown} area={shownCheck?.state === "sound" ? shownCheck.area : null} away={refused && !adding && step?.id !== refused.step ? { text: tx(refused.text), go: () => setSelected(refused.step) } : said ? { text: typeof said === "string" ? said : tx(said), go: null } : null} base={isBase} onPatch={(p) => patch(shown.id, p)} onEdit={() => editDrawing(shown)} onRemove={() => remove(shown.id)} />
      ) : (
      <Settings
        t={t}
        num={num}
        step={adding ? adding.step : shown}
        adding={!!adding}
        base={adding ? !steps.length : isBase}
        tool={tool}
        seen={seen}
        refused={refused && !adding && step?.id === refused.step ? (step.sketch && acrossAxis(step.sketch) ? t("part.draw.across") : tx(refused.text)) : null}
        away={refused && !adding && step?.id !== refused.step ? { text: tx(refused.text), go: () => setSelected(refused.step) } : said ? { text: typeof said === "string" ? said : tx(said), go: null } : null}
        detail={refused?.core ? tx(refused.core) : undefined}
        face={tool === "face" ? face : null}
        points={points}
        onPatch={(p) => (adding ? setAdding({ ...adding, step: { ...adding.step, ...p } }) : step && patch(step.id, p))}
        onRemove={() => step && remove(step.id)}
        onBack={() => {
          // the step as the last solid had it
          const was = good?.steps.find((s) => s.id === step?.id);
          if (was && step) patch(step.id, was);
          else if (step) remove(step.id);
        }}
        centre={(axis) => {
          if (!step || !middle) return;
          const own = placed[step.id]?.offset[AXES.indexOf(axis)] ?? 0;
          patch(step.id, { position: { ...step.position, [axis]: Math.round((middle.position[axis] - own) * 1e6) / 1e6 } });
        }}
        putHere={(kind) => {
          if (!face) return;
          const shape: Shape = kind === "cylinder" ? "tube" : kind;
          const size = startSize(kind, false);
          const i = face.normal.findIndex((v) => v !== 0);
          const sign = face.normal[i];
          const s: Step = { id: "", name: t(`part.kind.${kind}` as MessageKey), shape, op: "fuse", size, unit: "mm", position: { x: 0, y: 0, z: 0 }, rotation: null, through: false, pattern: null };
          const e = extents(s);
          const p = [...face.centre] as [number, number, number];
          if (!alongAxis(face.normal)) {
            // a slanted face: the shape stands on it, its z along the face's normal
            const reach = (shape === "tube" ? size.length : e[2]) / 2;
            place(s, { position: p.map((x, k) => x + face.normal[k] * reach) as [number, number, number], turn: uprightTo(face.normal) });
            return;
          }
          p[i] += (sign * (shape === "tube" ? size.length : e[i])) / 2;
          place(s, { position: p, turn: shape === "tube" ? uprightTo(face.normal) : uprightTo([0, 0, 1]) });
        }}
      />
      )}

      <div className="ps-tools glass" role="toolbar" aria-orientation="vertical" aria-label={t("part.tool.move")}>
        {drawing
          ? DRAW_TOOLS.map(([k, icon, key, kbd], i) => (
              <span key={k} style={{ display: "contents" }}>
                {i === 1 ? <hr aria-hidden="true" /> : null}
                <button type="button" data-draw={k} data-tip={t(key)} aria-label={t(key)} aria-keyshortcuts={kbd} aria-pressed={drawing.tool === k} className={drawing.tool === k ? "is-on" : ""} onClick={() => drawTool(k)}>
                  <Icon name={icon} />
                  <kbd aria-hidden="true">{kbd}</kbd>
                </button>
              </span>
            ))
          : null}
        {drawing ? null : tools.map(([k, icon, key, kbd], i) => (
          <span key={k} style={{ display: "contents" }}>
            {i === 2 || i === 5 ? <hr aria-hidden="true" /> : null}
            <button type="button" data-tool={k} data-tip={t(key)} aria-label={t(key)} aria-keyshortcuts={kbd} aria-pressed={tool === k && !adding} className={tool === k && !adding ? "is-on" : ""} onClick={() => pickTool(k)}>
              <Icon name={icon} />
              <kbd aria-hidden="true">{kbd}</kbd>
            </button>
          </span>
        ))}
        <hr aria-hidden="true" />
        <button type="button" data-tool="snap" data-tip={t("part.tool.snap")} aria-label={t("part.tool.snap")} aria-pressed={snap} className={snap ? "is-on" : ""} onClick={() => setSnap(!snap)}>
          <Icon name="snap" />
        </button>
        <button type="button" data-tool="undo" data-tip={`${t("part.tool.undo")} (Ctrl Z)`} aria-label={t("part.tool.undo")} disabled={!past.current.length} onClick={undo}>
          <Icon name="undo" />
        </button>
        <button type="button" data-tool="redo" data-tip={`${t("part.tool.redo")} (Ctrl Y)`} aria-label={t("part.tool.redo")} disabled={!future.current.length} onClick={redo}>
          <Icon name="redo" />
        </button>
      </div>

      <Cube t={t} inner={cube} onLook={(a, e) => stage.current?.look(a, e)} />
      <div className="ps-views glass">
        <button type="button" data-view="fit" data-tip={`${t("part.view.fit")} (F)`} aria-label={t("part.view.fit")} onClick={() => stage.current?.fit()}>
          <Icon name="fit" />
        </button>
        <button type="button" data-view="section" data-tip={t("part.view.section")} aria-label={t("part.view.section")} aria-pressed={!!section} className={section ? "is-on" : ""} disabled={!steps.length} onClick={() => setSection(section ? null : { axis: 1, at: middle?.position.y ?? 0 })}>
          <Icon name="section" />
        </button>
        <button type="button" data-view="clear" data-tip={t("part.view.clear")} aria-label={t("part.view.clear")} aria-pressed={clear} className={clear ? "is-on" : ""} onClick={() => setClear(!clear)}>
          <Icon name="clear" />
        </button>
      </div>
      {section ? (
        <div className="ps-section glass">
          {AXES.map((k, i) => (
            <button key={k} type="button" aria-pressed={section.axis === i} className={section.axis === i ? "is-on" : ""} onClick={() => setSection({ axis: i as 0 | 1 | 2, at: middle ? middle.position[k] : 0 })}>
              {k}
            </button>
          ))}
          <input type="range" aria-label={t("part.view.section.at")} min={(middle?.position[AXES[section.axis]] ?? 0) - span[section.axis]} max={(middle?.position[AXES[section.axis]] ?? 0) + span[section.axis]} step={Math.max(span[section.axis] / 200, 0.01)} value={section.at} onChange={(e) => setSection({ ...section, at: Number(e.target.value) })} />
        </div>
      ) : null}

      {steps.length || proposal || (drawing && !drawing.step) ? (
        <Steps t={t} steps={proposal ? proposal.steps : steps} proposed={proposal?.changed ?? []} seen={seen} selected={drawing ? drawing.step : selected} refused={refused?.step ?? null} list={list} setList={setList} drawing={drawing && !drawing.step ? t("part.cmd.sketch") : null}
          onPick={(id) => {
            if (now.current.drawing) return;
            setChoosing(false);
            setEdgeWork(null);
            setAdding(null);
            setFace(null);
            setPoints([]);
            setSelected(id);
            if (tool === "pick" || tool === "face" || tool === "measure") setTool("move");
          }}
        />
      ) : !adding && !choosing && !drawing ? (
        <div className="ps-empty">
          <h1>{t("part.empty.title")}</h1>
          <p>{t("part.empty.note")}</p>
        </div>
      ) : null}
      {tip ? (
        <span className="ps-tip" style={{ left: tip.x, top: tip.y }}>
          {tip.text}
        </span>
      ) : null}
    </div>
  );
}

/** the panel's proposal goes with the screen's (a hand's change came first) */
function dropProposal() {
  if (getAssistant().proposal) dispatch({ type: "seed", state: { proposal: null, turn: null, view: "invite" } });
}

const copiesOf = (s: Step) => (!s.pattern ? 1 : s.pattern.kind === "mirror" ? (s.pattern.x ? 2 : 1) * (s.pattern.y ? 2 : 1) : s.pattern.count);

/** the same step, whatever order its keys came in (the service names `file` on every step) */
function sameStep(a: Step, b: Step | undefined): boolean {
  const plain = (v: unknown): unknown => (Array.isArray(v) ? v.map(plain) : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).filter(([, x]) => x !== null && x !== undefined).sort(([x], [y]) => (x < y ? -1 : 1)).map(([k, x]) => [k, plain(x)])) : v);
  return !!b && JSON.stringify(plain(a)) === JSON.stringify(plain(b));
}

const MM: Record<string, number> = { mm: 1, cm: 10, m: 1000 };
/** a draft's step in the screen's own unit */
function inMm(s: Step): Step {
  const k = MM[s.unit as string] ?? 1;
  if (k === 1) return s;
  const times = <T extends Record<string, number>>(o: T) => Object.fromEntries(Object.entries(o).map(([n, v]) => [n, Math.round(v * k * 1e9) / 1e9])) as T;
  return { ...s, unit: "mm", size: times(s.size), position: times(s.position), pattern: s.pattern?.kind === "row" && s.pattern.pitch !== null ? { ...s.pattern, pitch: s.pattern.pitch * k } : s.pattern };
}

/** what the proposal says, a line for what each step is and one for what was worked out */
function proposalRows(steps: Step[], gone: Step[], seen: Preview | null, sources: Record<string, { size?: string; position?: string }>, t: Say, num: (v: number) => string): ProposalRow[] {
  const said = (x?: string): ProposalRow["source"] => (x === "rule" ? "rule" : x ? "said" : null);
  const out: ProposalRow[] = [];
  for (const s of steps) {
    const z = s.size;
    const worked = seen?.steps.find((x) => x.id === s.id);
    const count = worked?.count ?? copiesOf(s);
    if (!isSolidShape(s)) {
      const c = s.sketch ? check(s.sketch.shapes) : null;
      const m = s.sketch?.make;
      const text = isEdges(s) ? `${s.shape === "round" ? "R" : ""}${num(s.size.r)} mm, ${t("part.set.edges", { n: s.edges?.length ?? 0 })}` : `${c?.state === "sound" ? `${num(Number(c.area.toFixed(1)))} mm², ` : ""}${m?.kind === "turn" ? `${num(m.angle)}°` : m ? `${num(m.length)} mm` : ""}`;
      out.push({ icon: stepIcon(s), name: s.name, text, source: said(sources[s.id]?.size) });
      continue;
    }
    const size = s.shape === "box" || s.shape === "file" ? `${num(z.x)} × ${num(z.y)} × ${num(z.z)} mm` : `Ø${num(z.outer_diameter)}${z.inner_diameter > 0 ? ` / ${num(z.inner_diameter)}` : ""}${s.shape === "tube" && !s.through ? ` × ${num(z.length)}` : ""} mm${s.through ? `, ${t("part.proposal.through")}` : ""}`;
    out.push({ icon: stepIcon(s), name: s.name + (count > 1 ? ` ×${count}` : ""), text: size, source: said(sources[s.id]?.size) });
    if (s.op === null) continue;
    const where = worked?.gap_mm !== undefined ? t("part.set.gap", { gap: num(worked.gap_mm) }) : `x ${s.pattern?.kind === "mirror" && s.pattern.x ? "±" : ""}${num(s.position.x)} · y ${s.pattern?.kind === "mirror" && s.pattern.y ? "±" : ""}${num(s.position.y)} mm`;
    out.push({ icon: stepIcon(s), name: "", text: where, source: said(worked?.gap_mm !== undefined ? "rule" : sources[s.id]?.position) });
  }
  for (const s of gone) out.push({ icon: "remove", name: s.name, text: t("part.proposal.gone"), source: null });
  return out;
}

/* ---------------------------------------------------------------- the open step's numbers */

function Settings(p: {
  t: Say;
  num(v: number): string;
  step: Step | null;
  adding: boolean;
  base: boolean;
  tool: Tool;
  seen: Preview | null;
  refused: string | null;
  away: { text: string; go: (() => void) | null } | null;
  detail?: string;
  face: PickedFace | null;
  points: [number, number, number][];
  onPatch(patch: Partial<Step>): void;
  onRemove(): void;
  onBack(): void;
  centre(axis: Axis): void;
  putHere(kind: AddKind): void;
}) {
  const { t, num, step: s } = p;
  if (p.tool === "measure" && !p.adding)
    return (
      <div className="ps-set glass">
        <span className="ps-title">
          <Icon name="measure" /> {t("part.tool.measure")}
        </span>
        <i />
        <span className="ps-said">{p.points.length === 2 ? <b className="num">{num(Math.hypot(...[0, 1, 2].map((i) => p.points[0][i] - p.points[1][i])))} mm</b> : t(p.points.length ? "part.measure.second" : "part.measure.first")}</span>
      </div>
    );
  if (p.tool === "face" && !p.adding)
    return (
      <div className="ps-set glass">
        <span className="ps-title">
          <Icon name="face" /> {t(p.face ? "part.tool.face" : "part.face.hint")}
        </span>
        {p.face ? (
          <>
            <i />
            <span className="ps-said">
              <b className="num">
                {num(p.face.size[0])} × {num(p.face.size[1])}
              </b>{" "}
              mm
            </span>
            <i />
            {ADD.map((a) => (
              <button key={a.kind} type="button" className="ps-small" data-put={a.kind} title={t("part.set.put", { kind: t(`part.kind.${a.kind}` as MessageKey) })} aria-label={t("part.set.put", { kind: t(`part.kind.${a.kind}` as MessageKey) })} onClick={() => p.putHere(a.kind)}>
                <Icon name={a.icon} />
              </button>
            ))}
          </>
        ) : null}
      </div>
    );
  if (!s)
    return p.away ? (
      <div className="ps-set glass is-refused" role="alert">
        <span>{p.away.text}</span>
        {p.away.go ? (
          <button type="button" className="ps-link" onClick={p.away.go}>
            {t("part.tool.pick")}
          </button>
        ) : null}
      </div>
    ) : null;
  if (p.refused)
    return (
      <div className="ps-set glass is-refused" role="alert" title={p.detail}>
        <span className="ps-title">
          <Icon name={stepIcon(s)} /> {s.name}
        </span>
        <i />
        <span>
          {p.refused} <span className="ps-said">{t("part.refused.last")}</span>
        </span>
        <i />
        <button type="button" className="ps-link" data-do="back" onClick={p.onBack}>
          {t("part.refused.back")}
        </button>
        <button type="button" className="ps-link" data-do="remove" onClick={p.onRemove}>
          {t("part.refused.remove")}
        </button>
      </div>
    );
  const isFile = s.shape === "file";
  const size = (k: string, v: number) => v > 0 && p.onPatch({ size: { ...s.size, [k]: v } });
  const worked = p.seen?.steps.find((x) => x.id === s.id);
  const turn = axisOf(s.rotation);
  const pat = s.pattern;
  return (
    <div className={`ps-set glass ${p.away ? "is-refused" : ""}`}>
      <span className="ps-title">
        <Icon name={stepIcon(s)} />
        <StepName key={s.id} name={s.name} label={t("part.set.step")} onCommit={(v) => p.onPatch({ name: v })} />
        {worked && worked.count > 1 ? <span className="ps-said">×{worked.count}</span> : null}
      </span>
      <i />
      <span className="ps-label">{t("part.set.size")}</span>
      <span className="ps-boxes">
        {isFile ? (
          <span className="ps-said num">
            {num(s.size.x)} × {num(s.size.y)} × {num(s.size.z)} mm
          </span>
        ) : s.shape === "box" ? (
          AXES.map((k, i) => (
            <Box key={k} name={k} unit={i === 2 ? "mm" : undefined}>
              <Num label={`${t("part.set.size")} ${k}`} value={s.size[k]} onCommit={(v) => size(k, v)} />
            </Box>
          ))
        ) : (
          <>
            <Box name="Ø" unit={s.shape === "sphere" || s.through ? "mm" : undefined}>
              <Num label="Ø" value={s.size.outer_diameter} onCommit={(v) => size("outer_diameter", v)} />
            </Box>
            {s.shape === "tube" && !isCylinder(s) ? (
              <Box name={t("part.set.bore")}>
                <Num label={t("part.set.bore")} value={s.size.inner_diameter} onCommit={(v) => v >= 0 && p.onPatch({ size: { ...s.size, inner_diameter: v } })} />
              </Box>
            ) : null}
            {s.shape === "tube" && !s.through ? (
              <Box name={t("part.set.length")} unit="mm">
                <Num label={t("part.set.length")} value={s.size.length} onCommit={(v) => size("length", v)} />
              </Box>
            ) : null}
          </>
        )}
      </span>
      {s.op === "cut" && s.shape === "tube" && !p.adding ? (
        <Seg
          data="through"
          value={s.through ? "through" : "depth"}
          options={[
            { id: "through", label: t("part.set.through") },
            { id: "depth", label: t("part.set.depth") },
          ]}
          onPick={(v) => v !== (s.through ? "through" : "depth") && p.onPatch({ through: v === "through" })}
        />
      ) : null}
      {pat && !p.adding ? (
        <>
          <i />
          {pat.kind === "mirror" ? (
            <span className="ps-seg" data-seg="mirror">
              {(["x", "y"] as const).map((k) => (
                <button key={k} type="button" data-id={k} aria-pressed={pat[k]} className={pat[k] ? "is-on" : ""} onClick={() => (pat[k] && !pat[k === "x" ? "y" : "x"] ? undefined : p.onPatch({ pattern: { ...pat, [k]: !pat[k] } }))}>
                  {k}
                </button>
              ))}
            </span>
          ) : (
            <>
              {pat.kind === "row" ? <Seg data="along" value={pat.along} options={AXES.map((k) => ({ id: k, label: k }))} onPick={(k) => p.onPatch({ pattern: { ...pat, along: k } })} /> : null}
              <Box name={t("part.set.count")}>
                <Num label={t("part.set.count")} value={pat.count} onCommit={(v) => v >= 2 && p.onPatch({ pattern: { ...pat, count: Math.round(v) } })} />
              </Box>
              {pat.kind === "ring" ? (
                <span className="ps-said num">{t("part.set.angle", { angle: num(360 / pat.count) })}</span>
              ) : (
                <>
                  <Seg
                    data="pitch"
                    value={pat.pitch === null ? "even" : "pitch"}
                    options={[
                      { id: "even", label: t("part.set.even") },
                      { id: "pitch", label: t("part.set.pitch") },
                    ]}
                    onPick={(v) => v !== (pat.pitch === null ? "even" : "pitch") && p.onPatch({ pattern: { ...pat, pitch: v === "even" ? null : Number(Math.abs(worked?.pitch_mm ?? 10).toFixed(3)) } })}
                  />
                  {pat.pitch !== null ? (
                    <Box unit="mm">
                      <Num label={t("part.set.pitch")} value={pat.pitch} onCommit={(v) => v && p.onPatch({ pattern: { ...pat, pitch: v } })} />
                    </Box>
                  ) : worked?.gap_mm !== undefined ? (
                    <span className="ps-said num">{t("part.set.gap", { gap: num(worked.gap_mm) })}</span>
                  ) : null}
                </>
              )}
            </>
          )}
        </>
      ) : null}
      {p.tool === "turn" && !p.base && !p.adding ? (
        <>
          <i />
          <span className="ps-label">{t("part.set.turn")}</span>
          {turn ? (
            <>
              <Seg data="turn" value={turn.axis} options={AXES.map((k) => ({ id: k, label: k }))} onPick={(k) => p.onPatch({ rotation: { axis: AXES.map((a) => (a === k ? 1 : 0)), angle: turn.angle } })} />
              <Box unit="°">
                <Num label={t("part.set.turn")} value={turn.angle} onCommit={(v) => p.onPatch({ rotation: v ? { axis: AXES.map((a) => (a === turn.axis ? 1 : 0)), angle: v } : null })} />
              </Box>
            </>
          ) : (
            <>
              <span className="ps-said num">{num(s.rotation?.angle ?? 0)}°</span>
              <button type="button" className="ps-link" onClick={() => p.onPatch({ rotation: null })}>
                0°
              </button>
            </>
          )}
        </>
      ) : !p.base && !p.adding && !(pat?.kind === "row" && pat.pitch === null && p.tool !== "move") ? (
        <>
          <i />
          <span className="ps-label">{t("part.set.place")}</span>
          <span className="ps-boxes">
            {AXES.filter((k) => !(pat?.kind === "row" && pat.pitch === null && pat.along === k) && !(s.through && !s.rotation && k === "z")).map((k, i, all) => (
              <Box key={k} name={k} unit={i === all.length - 1 ? "mm" : undefined}>
                <Num label={`${t("part.set.place")} ${k}`} value={s.position[k]} onCommit={(v) => p.onPatch({ position: { ...s.position, [k]: v } })} />
              </Box>
            ))}
          </span>
          {!pat ? (
            <span style={{ display: "contents" }}>
              <button type="button" className="ps-small" data-do="centre-x" title={t("part.set.centre_x")} aria-label={t("part.set.centre_x")} onClick={() => p.centre("x")}>
                <Icon name="centreX" />
              </button>
              <button type="button" className="ps-small" data-do="centre-y" title={t("part.set.centre_y")} aria-label={t("part.set.centre_y")} onClick={() => p.centre("y")}>
                <Icon name="centreY" />
              </button>
            </span>
          ) : null}
        </>
      ) : null}
      {!p.adding && !p.base ? (
        <>
          <i />
          <button type="button" className="ps-small" data-do="remove" title={t("part.set.remove")} aria-label={t("part.set.remove")} onClick={p.onRemove}>
            <Icon name="remove" />
          </button>
        </>
      ) : null}
      {p.away ? (
        <>
          <i />
          <span className="ps-said">{p.away.text}</span>
          {p.away.go ? (
            <button type="button" className="ps-link" onClick={p.away.go}>
              {t("part.tool.pick")}
            </button>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

/* ---------------------------------------------------------------- the steps, along the bottom */

function Steps({ t, steps, proposed, seen, selected, refused, list, setList, onPick, drawing }: { t: Say; steps: Step[]; proposed: string[]; seen: Preview | null; selected: string | null; refused: string | null; list: boolean; setList(v: boolean): void; onPick(id: string): void; drawing: string | null }) {
  const row = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = row.current?.querySelector<HTMLElement>(".is-on");
    if (el && row.current) row.current.scrollLeft = el.offsetLeft - row.current.clientWidth / 2;
  }, [selected, steps.length]);
  const count = (s: Step) => (proposed.includes(s.id) ? undefined : seen?.steps.find((x) => x.id === s.id)?.count) ?? copiesOf(s);
  return (
    <>
      <nav className="ps-steps glass" aria-label={t("part.steps")}>
        <div ref={row} className="ps-steps-row">
          {steps.map((s, i) => (
            <span key={s.id} style={{ display: "contents" }}>
              {i ? <span className="ps-tie" aria-hidden="true" /> : null}
              <button type="button" data-step={s.id} title={t(s.op ? (`part.op.${s.op}` as MessageKey) : "part.op.first")} aria-pressed={s.id === selected} className={`ps-step ${s.id === selected ? "is-on" : ""} ${s.id === refused ? "is-refused" : ""} ${proposed.includes(s.id) ? "is-proposed" : ""}`} onClick={() => (proposed.length ? undefined : onPick(s.id))}>
                <Icon name={stepIcon(s)} />
                {s.name}
                {count(s) > 1 ? <em>×{count(s)}</em> : null}
              </button>
            </span>
          ))}
          {drawing ? (
            <>
              {steps.length ? <span className="ps-tie" aria-hidden="true" /> : null}
              <span className="ps-step is-proposed" data-step="drawing">
                <Icon name="sketch" />
                {drawing}
              </span>
            </>
          ) : null}
        </div>
        {steps.length > 6 ? (
          <button type="button" className="ps-all" aria-expanded={list} onClick={() => setList(!list)}>
            {t("part.steps.all", { n: steps.length })}
          </button>
        ) : null}
      </nav>
      {list && steps.length > 6 ? (
        <div className="ps-list glass">
          {steps.map((s, i) => (
            <button
              key={s.id}
              type="button"
              className={s.id === selected ? "is-on" : ""}
              onClick={() => {
                setList(false);
                onPick(s.id);
              }}
            >
              <em>{i + 1}</em>
              <Icon name={stepIcon(s)} />
              {s.name}
              {count(s) > 1 ? ` ×${count(s)}` : ""}
              <span>{t(s.op ? (`part.op.${s.op}` as MessageKey) : "part.op.first")}</span>
            </button>
          ))}
        </div>
      ) : null}
    </>
  );
}

/* ---------------------------------------------------------------- the view cube */

function Cube({ t, inner, onLook }: { t: Say; inner: React.RefObject<HTMLDivElement>; onLook(azim: number, elev: number): void }) {
  const out = useRef<HTMLDivElement>(null);
  const [half, setHalf] = useState(37);
  useLayoutEffect(() => {
    const read = () => setHalf((out.current?.clientWidth ?? 74) / 2);
    read();
    window.addEventListener("resize", read);
    return () => window.removeEventListener("resize", read);
  }, []);
  const sides: [string, string, number, number][] = [
    ["front", "", 0, 0.001],
    ["back", "rotateY(180deg)", Math.PI, 0.001],
    ["right", "rotateY(90deg)", Math.PI / 2, 0.001],
    ["left", "rotateY(-90deg)", -Math.PI / 2, 0.001],
    ["top", "rotateX(90deg)", 0, 1.5698],
    ["bottom", "rotateX(-90deg)", 0, -1.5698],
  ];
  return (
    <div ref={out} className="ps-cube">
      <div ref={inner}>
        {sides.map(([id, turn, a, e]) => (
          <button key={id} type="button" data-side={id} tabIndex={-1} style={{ transform: `${turn} translateZ(${half}px)` }} onClick={() => onLook(a, e)}>
            {t(`part.cube.${id}` as MessageKey)}
          </button>
        ))}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- what is measured on the stage */

interface Dim {
  key: string;
  p: [number, number, number];
  value: number;
  set: ((v: number) => Partial<Step>) | null;
}
type Line = [[number, number, number], [number, number, number]];

/**
 * The picked step's place against the first step: how far it stands from its nearer edge in x and in y, drawn
 * outside the part; a row's gap and its height. Typed, they move the step.
 */
function dimensions(s: Step | null, base: Step | null, seen: Preview | null, on: boolean): { lines: Line[]; labels: Dim[] } {
  if (!on || !s || !base || s.id === base.id) return { lines: [], labels: [] };
  const eb = extents(base);
  const b = at(base.position);
  const own = centred(s, seen);
  const p = at(own.position);
  const off = [0, 1].map((i) => p[i] - at(s.position)[i]);
  const top = b[2] + eb[2] / 2 + eb[2] * 0.02;
  const reach = Math.max(eb[0], eb[1]) * 0.1;
  const lines: Line[] = [];
  const labels: Dim[] = [];
  if (s.pattern?.kind === "row" && s.pattern.pitch === null && s.op !== "cut") {
    const copies = ghostCopies(s, base);
    const k = AXES.indexOf(s.pattern.along);
    if (k < 2 && copies.length > 1) {
      const e = extents(s);
      const o = k === 0 ? 1 : 0;
      const h = p[2] + e[2] / 2;
      const edge = p[o] - (e[o] / 2) * (o === 1 ? 1 : 1);
      const from = copies[0].position[k] + e[k] / 2;
      const to = copies[1].position[k] - e[k] / 2;
      const pt = (v: number, z: number) => [k === 0 ? v : edge, k === 0 ? edge : v, z] as [number, number, number];
      lines.push([pt(from, h + reach * 0.5), pt(to, h + reach * 0.5)], [pt(from, h), pt(from, h + reach * 0.7)], [pt(to, h), pt(to, h + reach * 0.7)]);
      labels.push({ key: "gap", p: pt((from + to) / 2, h + reach), value: seen?.steps.find((x) => x.id === s.id)?.gap_mm ?? to - from, set: null });
      if (s.shape === "box") {
        const side = b[k] + eb[k] / 2 + reach * 0.8;
        lines.push([pt(side, p[2] - e[2] / 2), pt(side, h)], [pt(side - reach * 0.7, h), pt(side + reach * 0.2, h)], [pt(side - reach * 0.7, p[2] - e[2] / 2), pt(side + reach * 0.2, p[2] - e[2] / 2)]);
        labels.push({ key: "z", p: pt(side, p[2]), value: e[2], set: (v) => (v > 0 ? { size: { ...s.size, z: v }, position: { ...s.position, z: p[2] - e[2] / 2 + v / 2 } } : {}) });
      }
    }
    return { lines, labels };
  }
  const near = [0, 1].map((i) => {
    const sign = p[i] >= b[i] ? 1 : -1;
    return { sign, edge: b[i] + (sign * eb[i]) / 2 };
  });
  const [ux, uy] = near;
  const dy = b[1] - eb[1] / 2 - reach * 1.1;
  const dx = b[0] + eb[0] / 2 + reach * 1.6;
  lines.push([[ux.edge, dy, top], [p[0], dy, top]], [[ux.edge, dy - reach * 0.2, top], [ux.edge, b[1] - eb[1] / 2, top]], [[p[0], dy - reach * 0.2, top], [p[0], p[1], top]]);
  lines.push([[dx, uy.edge, top], [dx, p[1], top]], [[dx + reach * 0.2, uy.edge, top], [b[0] + eb[0] / 2, uy.edge, top]], [[dx + reach * 0.2, p[1], top], [p[0], p[1], top]]);
  labels.push({ key: "x", p: [(ux.edge + p[0]) / 2, dy - reach * 0.9, top], value: ux.sign * (ux.edge - p[0]), set: (v) => ({ position: { ...s.position, x: ux.edge - ux.sign * v - off[0] } }) });
  labels.push({ key: "y", p: [dx + reach, (uy.edge + p[1]) / 2, top], value: uy.sign * (uy.edge - p[1]), set: (v) => ({ position: { ...s.position, y: uy.edge - uy.sign * v - off[1] } }) });
  return { lines, labels };
}
