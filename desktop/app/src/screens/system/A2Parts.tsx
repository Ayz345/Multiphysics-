/**
 * A2 Parts, on the real service (card A2.parts + geometry.*).
 *
 * The stage leads: faint grid, scale bar. A narrow card on the left. Picking a
 * shape adds the part at once (geometry.add_body, a default size and a name
 * of its own) so it appears on the stage as glass; name, size and position are
 * then asked one after another in the same card (geometry.edit_body), the
 * shape growing live while sizes are typed, with dimension lines. Position is
 * typed or dragged on the ground; "inside of" is picked on the stage or from
 * the list. A refusal is said under the field that caused it.
 *
 * The list holds many parts (search, folding, a repeated part as one row).
 * Side doors run inside the same card: Layered (from the shape step), Turn and
 * Repeat (on a chosen part). Esc steps back through the card's own steps
 * first; leaving the name step of a part just added removes it again.
 *
 * Arrival from A1: the grid fades in (stage mode "parts"). Leaving for A3: the
 * camera goes to the first part still without a material.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api, Refused, type LengthUnit, type SceneBody, type ShapeOption } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail, useDigits, useShell, type HintKind } from "../../app/shell";
import { Button, CardHeader, Chip, EmptyState, ErrorState, GlassCard, LoadingState, NumberUnitInput, OptionList, OptionRow, SearchBox, ShapeDrawing, TextInput, Tile, UnitSwitch } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { scenePreview } from "../../stage/SceneSync";
import { useStageLayer } from "../../stage/layers";
import { SIZE_KEYS, UNIT_TO_M, defaultSize, formatNumber, isBasicShape, type BasicShape } from "../../system/geometry";
import { parseNumberWithUnit } from "../../system/units";
import type { MessageKey } from "../../i18n";
import type { ScreenProps } from "../types";
import { numText, useSlow, type DoorControl } from "./door";
import { useGroundDrag } from "./drag";
import { MiniShape, PlusGlyph } from "./glyphs";
import { LayeredDoor } from "./LayeredDoor";
import { boundsOf, freshName, insideOf, partNameOf, partsOf, stageIds, stemOf, takenNames, LENGTH_UNITS as UNITS, type Part, type PlacedBody, type PlacedScene, type Said } from "./parts";
import { SaidLines } from "./SaidLines";
import { PartsDetail } from "./PartsDetail";
import { PartsList } from "./PartsList";
import { RepeatDoor } from "./RepeatDoor";
import { TurnDoor } from "./TurnDoor";
import "./system.css";

type Mode = "add" | "edit";
type Step =
  | { kind: "list" }
  | { kind: "shape" }
  | { kind: "name"; body: string; mode: Mode }
  | { kind: "size"; body: string; mode: Mode }
  | { kind: "position"; body: string; mode: Mode }
  | { kind: "layered" }
  | { kind: "turn"; body: string }
  | { kind: "repeat"; body: string };

type Fields = { unit: LengthUnit; text: Record<string, string>; mother: string };

const STEP_KINDS = ["name", "size", "position"] as const;
const MOTHER_SEARCH_ABOVE = 6;

function stepKey(s: Step) {
  return "body" in s ? `${s.kind}:${s.body}` : s.kind;
}

/** which field a size/position refusal belongs to: the service names it first ("outer diameter must be above 0.") */
function refusalField(text: string, keys: string[]): string | null {
  const lower = text.toLowerCase();
  if (lower.includes("inner diameter must be smaller")) return "inner_diameter";
  for (const k of keys) if (lower.startsWith(k.replace(/_/g, " ").toLowerCase())) return k;
  if (/cannot sit inside|mother|nobody's mother/.test(lower)) return "mother";
  return null;
}

/** the A2 camera's direction from what it looks at, study axes (azimuth 36°, elevation 24°) */
const VIEW = [0.537, -0.739, 0.407];
const SIGHT = Array.from({ length: 15 }, (_, i) => i * 0.5);

/** the drag's grain: whole mm, tenths of a cm, mm in metres */
const GRAIN: Record<LengthUnit, number> = { mm: 1, cm: 0.1, m: 0.001 };

export function A2Screen({ card: given }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const shell = useShell();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const scene = (flow.scene ?? card.scene ?? null) as PlacedScene | null;
  const bodies: SceneBody[] = scene?.bodies ?? [];
  const parts = useMemo(() => partsOf(scene), [scene]);
  const options = (card.options ?? []) as ShapeOption[];
  const cardRef = useRef<HTMLElement>(null);
  const enterDelay = useRef(shell.flight ? 0.5 : 0.18).current;
  const L = useStageLayer("system");

  const [steps, setSteps] = useState<Step[]>(() => [parts.length ? { kind: "list" } : { kind: "shape" }]);
  const step = steps[steps.length - 1];
  const [dir, setDir] = useState<1 | -1>(1);
  const [refusal, setRefusal] = useState<{ text: string; field: string | null } | null>(null);
  const [confirm, setConfirm] = useState<{ id: string; label: string; target: Part | Part[] } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [reveal, setReveal] = useState<string | null>(null);
  const [lastUnit, setLastUnit] = useState<LengthUnit>(() => (bodies[bodies.length - 1]?.unit as LengthUnit) ?? "cm");
  const [door, setDoor] = useState<{ can: boolean; label: string } | null>(null);
  const doorSubmit = useRef<(() => void) | null>(null);
  const [pendingFocus, setPendingFocus] = useState<string[] | null>(null);
  const slow = useSlow(flow.busy);

  const push = (s: Step) => {
    setDir(1);
    setRefusal(null);
    setConfirm(null);
    setSteps((p) => [...p, s]);
  };
  const replaceTop = (s: Step) => {
    setDir(1);
    setRefusal(null);
    setSteps((p) => [...p.slice(0, -1), s]);
  };
  const toList = () => {
    setDir(1);
    setRefusal(null);
    setSteps([{ kind: "list" }]);
  };

  const partOf = (name: string) => parts.find((p) => p.name === name) ?? null;
  const cur = "body" in step ? partOf(step.body) : null;
  const current = cur?.body ?? null;

  /* ---------------- field state for name / size / position ---------------- */

  const [nameText, setNameText] = useState("");
  const [fields, setFields] = useState<Fields>({ unit: "cm", text: {}, mother: "World" });
  const [activeField, setActiveField] = useState<string | null>(null);
  const [motherQ, setMotherQ] = useState("");
  const [motherNote, setMotherNote] = useState<string | null>(null);
  const dragging = useRef(false);

  useEffect(() => {
    const b = current;
    if (!b) return;
    if (step.kind === "name") setNameText(b.name);
    if (step.kind === "size") setFields({ unit: b.unit, text: Object.fromEntries(Object.entries(b.size ?? {}).map(([k, v]) => [k, numText(v)])), mother: b.mother });
    if (step.kind === "position") setFields({ unit: b.position.unit, text: { x: numText(b.position.x), y: numText(b.position.y), z: numText(b.position.z) }, mother: b.mother || "World" });
    setActiveField(null);
    setMotherQ("");
    setMotherNote(null);
    // only when the step changes, not on every scene update
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stepKey(step)]);

  /* ---------------- stage ---------------- */

  useEffect(() => {
    stage.setFrameOffset(0.7);
    // A1 -> A2: the grid fades in (the stage tweens it; reduce motion: 150 ms)
    if (stage.getMode() !== "parts") stage.setMode("parts");
  }, []);

  const typed = (k: string) => {
    const p = parseNumberWithUnit(fields.text[k] ?? "", UNITS);
    if (p.value === null) return null;
    return p.value * UNIT_TO_M[(p.unit as LengthUnit | null) ?? fields.unit];
  };
  const motherCentre = (mo: string): [number, number, number] => (mo && mo !== "World" ? (partOf(mo)?.body.centre_m ?? [0, 0, 0]) : [0, 0, 0]);
  /** where the part would stand with the typed place (study m) */
  const targetCentre = (): [number, number, number] | null => {
    if (!current) return null;
    const mc = motherCentre(fields.mother || "World");
    return (["x", "y", "z"] as const).map((ax, i) => {
      const v = typed(ax);
      return v === null ? current.centre_m[i] : mc[i] + v;
    }) as [number, number, number];
  };

  // live preview while typing a size or a position (every copy of a repeated part)
  useEffect(() => {
    if (!cur || !current) return;
    const ids = stageIds(cur);
    const base = (id: string) => (cur.copies.find((c) => c.name === id) ?? current).centre_m;
    if (step.kind === "size" && isBasicShape(String(current.shape))) {
      const sizeM: Record<string, number> = { ...(current.size_m ?? {}) };
      for (const k of SIZE_KEYS[current.shape as BasicShape]) {
        const v = typed(k);
        if (v !== null && v >= 0) sizeM[k] = v;
      }
      ids.forEach((id) => scenePreview.set(id, { sizeM, draft: true }));
    } else if (step.kind === "position") {
      const c = targetCentre()!;
      const d = [0, 1, 2].map((i) => c[i] - current.centre_m[i]);
      ids.forEach((id) => scenePreview.set(id, { centreM: base(id).map((v, i) => v + d[i]) as [number, number, number], draft: true }));
    } else if (step.kind === "name") ids.forEach((id) => scenePreview.set(id, { draft: true }));
    return () => ids.forEach((id) => scenePreview.set(id, null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cur, step.kind, fields]);

  // dimension lines while sizing
  useEffect(() => {
    if (step.kind !== "size" || !cur || !current) {
      stage.setDimensions(null);
      return;
    }
    stage.setDimensions({
      bodyId: stageIds(cur)[0],
      items:
        SIZE_KEYS[current.shape as BasicShape]?.map((k) => {
          const p = parseNumberWithUnit(fields.text[k] ?? "", UNITS);
          return { key: k, text: p.value === null ? "–" : formatNumber(p.value, locale), unit: p.unit ?? fields.unit, active: k === activeField };
        }) ?? [],
    });
  }, [step.kind, cur, current, fields, activeField, locale]);
  useEffect(() => () => stage.setDimensions(null), []);

  /** bring parts forward on the stage: one body, a repeated part's copies, a group */
  const hiddenIds = useRef(new Set<string>());
  const bringForward = (list: Part[] | null) => {
    hiddenIds.current = new Set();
    if (!list || !list.length) {
      L.style(null);
      stage.frameAll();
      return;
    }
    const ids = list.flatMap(stageIds);
    const keep = new Set(ids);
    const bb = boundsOf(bodies.filter((b) => keep.has(b.name)));
    // parts much larger than the chosen one and around it (a shield round a core) step out of
    // the way, so the camera can come close without looking through them
    const around = bb
      ? bodies.filter((b) => {
          if (keep.has(b.name) || !b.extent_m) return false;
          const e = b.extent_m;
          if (Math.max(...e) < bb.radius * 3) return false;
          // on the way from the part to where the camera will stand (A2's view, about 7 radii out)
          return SIGHT.some((k) => [0, 1, 2].every((i) => Math.abs(bb.centre[i] + VIEW[i] * k * bb.radius - b.centre_m[i]) < e[i]));
        })
      : [];
    hiddenIds.current = new Set(around.map((b) => b.name));
    const style: Record<string, { emphasis?: number; hidden?: boolean }> = {};
    for (const b of bodies) if (!keep.has(b.name)) style[b.name] = hiddenIds.current.has(b.name) ? { hidden: true } : ids.length > 1 ? { emphasis: 0.22 } : {};
    L.style(style);
    if (ids.length === 1) stage.focusBody(ids[0]);
    else if (bb) stage.frameSphere(bb.centre, bb.radius * 1.1);
  };

  // camera per step: the part being named or sized comes forward; otherwise the whole system
  const isDoor = step.kind === "layered" || step.kind === "turn" || step.kind === "repeat";
  const focusPart = (step.kind === "name" || step.kind === "size") && cur && parts.length > 1 ? cur : null;
  const camKey = `${parts.length}|${stepKey(step)}`;
  useEffect(() => {
    if (isDoor) return; // a door frames what it shows
    if (step.kind !== "list") setSelected(null);
    if (focusPart) bringForward([focusPart]);
    else if (step.kind === "list" && selected) return;
    else bringForward(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camKey]);
  // and when typing pauses, so a growing part stays in frame (not while dragging)
  const typingKey = step.kind === "size" || step.kind === "position" ? JSON.stringify(fields) : "";
  useEffect(() => {
    if (!typingKey || dragging.current) return;
    const id = window.setTimeout(() => (focusPart ? bringForward([focusPart]) : stage.frameAll()), 420);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typingKey]);

  // after a door: bring what it made or changed forward once the scene has it
  useEffect(() => {
    if (!pendingFocus || step.kind !== "list") return;
    const list = parts.filter((p) => pendingFocus.includes(p.name));
    if (!list.length) return;
    setPendingFocus(null);
    bringForward(list);
    if (list.length === 1) {
      setSelected(list[0].name);
      setReveal(list[0].name);
    } else {
      // a layered part just made: its folded row is the chosen one (what the core said of it shows there)
      const s = stemOf(list[0].name);
      const mo = list[0].body.mother && partOf(list[0].body.mother) ? list[0].body.mother : "World";
      if (s?.layered && list.every((p) => stemOf(p.name)?.stem === s.stem)) setSelected(`${mo}/L:${s.stem}`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingFocus, parts, step.kind]);

  /* ---------------- clicks on the stage ---------------- */

  const partNameOfId = (id: string) => {
    const b = bodies.find((x) => x.name === id) as PlacedBody | undefined;
    return b ? partNameOf(b) : id;
  };
  const inside = cur ? insideOf(parts, cur.name) : new Set<string>();
  const motherChoices = cur ? parts.filter((p) => !inside.has(p.name) && !p.copies.length) : [];
  const repeatedOut = cur ? parts.filter((p) => !inside.has(p.name) && p.copies.length).map((p) => p.name) : [];

  const chooseMother = (mo: string) => {
    setMotherNote(null);
    setRefusal(null);
    setFields((s) => {
      if ((s.mother || "World") === mo || !current) return s;
      // the part keeps its place when the new mother holds it; otherwise it goes to her middle
      const k = UNIT_TO_M[s.unit];
      const mcOld = motherCentre(s.mother || "World");
      const abs = (["x", "y", "z"] as const).map((ax, i) => {
        const p = parseNumberWithUnit(s.text[ax] ?? "", UNITS);
        return p.value === null ? current.centre_m[i] : mcOld[i] + p.value * UNIT_TO_M[(p.unit as LengthUnit) ?? s.unit];
      });
      const mb = mo === "World" ? null : partOf(mo)?.body;
      const mc = motherCentre(mo);
      const holds = !mb || abs.every((v, i) => Math.abs(v - mc[i]) <= (mb.extent_m?.[i] ?? 0));
      const rel = holds ? abs.map((v, i) => (v - mc[i]) / k) : [0, 0, 0];
      return { ...s, mother: mo, text: { x: numText(+rel[0].toPrecision(6)), y: numText(+rel[1].toPrecision(6)), z: numText(+rel[2].toPrecision(6)) } };
    });
  };

  useEffect(() => {
    stage.pickListener = (id) => {
      const s = latestStep.current;
      if (s.kind === "position") {
        if (!id) return;
        const name = partNameOfIdRef.current(id);
        pickMotherRef.current(name);
        return;
      }
      if (s.kind === "layered") {
        // the layered door: a part clicked is where the layers sit
        if (id) layeredPick.current?.(partNameOfIdRef.current(id));
        return;
      }
      if (s.kind !== "list") {
        if (id) stage.focusBody(id);
        else stage.frameAll();
        return;
      }
      if (!id) {
        setSelected(null);
        L.style(null);
        stage.frameAll();
        return;
      }
      if (hiddenIds.current.has(id)) return;
      const name = partNameOfIdRef.current(id);
      setSelected(name);
      setReveal(name);
      const p = partsRef.current.find((x) => x.name === name);
      if (p) bringForwardRef.current([p]);
    };
    return () => {
      stage.pickListener = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const latestStep = useRef(step);
  latestStep.current = step;
  const partsRef = useRef(parts);
  partsRef.current = parts;
  const partNameOfIdRef = useRef(partNameOfId);
  partNameOfIdRef.current = partNameOfId;
  const bringForwardRef = useRef(bringForward);
  bringForwardRef.current = bringForward;
  const layeredPick = useRef<((what: string | number) => void) | null>(null);
  const pickMotherRef = useRef<(name: string) => void>(() => undefined);
  pickMotherRef.current = (name: string) => {
    if (!cur) return;
    if (name === cur.name) return;
    if (name === fields.mother) return chooseMother("World");
    if (motherChoices.some((p) => p.name === name)) return chooseMother(name);
    if (repeatedOut.includes(name)) return setMotherNote(t("a2.mother.repeated", { name }));
    if (inside.has(name)) return setMotherNote(t("a2.mother.circular", { name, part: cur.name }));
  };

  // drag the part on the ground while asking where it sits
  useGroundDrag({
    ids: step.kind === "position" && cur ? stageIds(cur) : null,
    centre: targetCentre,
    onStart: () => {
      dragging.current = true;
      setRefusal(null);
    },
    onMove: (c) => {
      setFields((s) => {
        const k = UNIT_TO_M[s.unit];
        const g = GRAIN[s.unit];
        const mc = motherCentre(s.mother || "World");
        const r = (v: number) => numText(+(Math.round(v / g) * g).toFixed(4));
        return { ...s, text: { ...s.text, x: r((c[0] - mc[0]) / k), y: r((c[1] - mc[1]) / k) } };
      });
    },
    onEnd: () => {
      dragging.current = false;
    },
  });

  // keyboard: on steps without a text field, park focus on the card so Tab starts there
  useEffect(() => {
    if (step.kind === "shape" || step.kind === "list") cardRef.current?.focus({ preventScroll: true });
  }, [step.kind]);

  // the part was removed elsewhere (or renamed away): fall back to the list
  useEffect(() => {
    if ("body" in step && !cur && !flow.busy) toList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cur, flow.busy]);

  /* ---------------- service calls ---------------- */

  const callR = async (fn: () => Promise<unknown>, keys: string[] = []): Promise<{ said_here?: Said[] } | null> => {
    try {
      const r = await flow.geometry(fn as never);
      setRefusal(null);
      return (r ?? {}) as { said_here?: Said[] };
    } catch (e) {
      if (e instanceof Refused) setRefusal({ text: tx(e.text), field: refusalField(e.text.text, keys) });
      return null;
    }
  };
  const call = async (fn: () => Promise<unknown>, keys: string[] = []): Promise<boolean> => (await callR(fn, keys)) !== null;

  /**
   * What the core says of this part's place at the edit (said_here: two parts
   * overlapping in their mother, a child sticking out). A warning, not a
   * refusal: the edit is kept, the core refuses only at the compile. It is said
   * under the fields that caused it, and the step waits for one more Continue.
   */
  const [said, setSaid] = useState<{ key: string; sig: string; items: Said[] } | null>(null);
  const fieldsSig = JSON.stringify([fields.unit, fields.text, fields.mother]);
  const saidNow = said && "body" in step && said.key === stepKey(step) && said.sig === fieldsSig ? said.items : null;
  /** true: stay on the step to show what the core said */
  const holdFor = (r: { said_here?: Said[] } | null): boolean => {
    const here = r?.said_here ?? [];
    if (!here.length || saidNow) return false;
    setSaid({ key: stepKey(step), sig: fieldsSig, items: here });
    return true;
  };

  const pickShape = async (shape: string) => {
    if (flow.busy || !isBasicShape(shape)) return;
    const name = freshName(t(`a2.word.${shape}` as MessageKey), takenNames(bodies));
    try {
      const r = await flow.geometry(() => api.addBody({ shape, name, size: defaultSize(shape, lastUnit) as never, unit: lastUnit }));
      push({ kind: "name", body: r.name, mode: "add" });
    } catch (e) {
      if (e instanceof Refused) setRefusal({ text: tx(e.text), field: null });
    }
  };

  const submitName = async () => {
    if (step.kind !== "name" || !current) return;
    const nn = nameText.trim();
    let name = current.name;
    if (nn && nn !== current.name) {
      try {
        const r = await flow.geometry(() => api.editBody(current.name, { name: nn }));
        name = r.name;
      } catch (e) {
        if (e instanceof Refused) setRefusal({ text: tx(e.text), field: "name" });
        return;
      }
    } else if (!nn) {
      setRefusal({ text: t("a2.name.missing"), field: "name" });
      return;
    }
    replaceTop({ kind: "size", body: name, mode: step.mode });
  };

  const collect = (keys: string[]): Record<string, number> | null => {
    const out: Record<string, number> = {};
    for (const k of keys) {
      const p = parseNumberWithUnit(fields.text[k] ?? "", UNITS);
      if (p.unknownUnit) {
        setRefusal({ text: t("unit.unknown", { u: p.unknownUnit, list: UNITS.join(", ") }), field: k });
        return null;
      }
      if (p.value === null) {
        out[k] = Number.NaN;
        continue;
      }
      out[k] = +((p.value * UNIT_TO_M[(p.unit as LengthUnit | null) ?? fields.unit]) / UNIT_TO_M[fields.unit]).toPrecision(10);
    }
    return out;
  };

  const submitSize = async () => {
    if (step.kind !== "size" || !current || !isBasicShape(String(current.shape))) return;
    const keys = SIZE_KEYS[current.shape as BasicShape];
    const size = collect(keys);
    if (!size) return;
    // an empty field goes as missing; the service says it in its words
    const clean = Object.fromEntries(Object.entries(size).map(([k, v]) => [k, Number.isNaN(v) ? null : v]));
    const r = await callR(() => api.editBody(current.name, { size: clean as never, unit: fields.unit }), keys);
    if (r) {
      setLastUnit(fields.unit);
      if (holdFor(r)) return;
      replaceTop({ kind: "position", body: current.name, mode: step.mode });
    }
  };

  const submitPosition = async () => {
    if (step.kind !== "position" || !current) return;
    const pos = collect(["x", "y", "z"]);
    if (!pos) return;
    const position = { x: pos.x || 0, y: pos.y || 0, z: pos.z || 0 };
    const changes: Record<string, unknown> = { position, pos_unit: fields.unit };
    if ((fields.mother || "World") !== (current.mother || "World")) changes.mother = fields.mother;
    const r = await callR(() => api.editBody(current.name, changes as never), ["x", "y", "z"]);
    if (r) {
      if (holdFor(r)) return;
      setPendingFocus([current.name]);
      toList();
    }
  };

  const removeNow = async (target: Part | Part[]) => {
    setConfirm(null);
    if (Array.isArray(target)) {
      // a layered part: its rings, outermost first
      for (const p of [...target].reverse()) if (!(await call(() => api.removeBody(p.name)))) return;
    } else await call(() => api.removeBody(target.name, target.copies.length > 0));
    setSelected(null);
  };

  /* ---------------- moving ---------------- */

  const onBack = async () => {
    if (flow.busy) return;
    if (confirm) return setConfirm(null);
    if (steps.length <= 1) {
      flow.back();
      return;
    }
    // leaving the name step of a part just added takes the part back out
    if (step.kind === "name" && step.mode === "add") await call(() => api.removeBody(step.body));
    setDir(-1);
    setRefusal(null);
    setSteps((p) => p.slice(0, -1));
  };

  const leave = () => {
    // A2 -> A3: the camera goes to the first part still without a material
    const empty = parts.find((p) => !(p.copies[0] ?? p.body).filled);
    L.style(null);
    if (empty) stage.focusBody(stageIds(empty)[0]);
    void flow.accept("A2.parts");
  };

  const onContinue = () => {
    if (flow.busy) return;
    switch (step.kind) {
      case "name":
        return void submitName();
      case "size":
        return void submitSize();
      case "position":
        return void submitPosition();
      case "list":
        if (parts.length) leave();
        return;
      case "layered":
      case "turn":
      case "repeat":
        return doorSubmit.current?.();
      default:
        return;
    }
  };

  const doorControl = (c: DoorControl | null) => {
    doorSubmit.current = c ? c.submit : null;
    setDoor(c ? { can: c.can, label: c.label } : null);
  };
  const doorDone = (focus?: string[]) => {
    setPendingFocus(focus ?? null);
    toList();
  };

  const tiles = options.filter((o) => o.id === "box" || o.id === "tube" || o.id === "sphere");
  const layeredOpt = options.find((o) => o.id === "layered");
  const shownMothers = motherQ.trim() ? motherChoices.filter((p) => p.name.toLowerCase().includes(motherQ.trim().toLowerCase())) : motherChoices;
  const motherRows = ["World", ...shownMothers.map((p) => p.name)];
  if (fields.mother && fields.mother !== "World" && !motherRows.includes(fields.mother)) motherRows.splice(1, 0, fields.mother);

  useDigits((n) => {
    if (step.kind === "shape") {
      const o = tiles[n - 1];
      if (o?.available) void pickShape(o.id);
      else if (n === tiles.length + 1 && layeredOpt?.available) push({ kind: "layered" });
    } else if (step.kind === "list" && n === 1) push({ kind: "shape" });
    else if (step.kind === "layered") layeredPick.current?.(n);
    else if (step.kind === "position") {
      const mo = motherRows[n - 1];
      if (mo) chooseMother(mo);
    }
  });

  const hints: HintKind[] = step.kind === "shape" || step.kind === "list" ? ["choose", "back"] : step.kind === "size" || isDoor ? ["next", "back"] : step.kind === "position" ? ["choose", "back"] : ["back"];
  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && (step.kind === "list" ? parts.length > 0 : isDoor ? !!door?.can : step.kind !== "shape"),
    continueLabel: isDoor ? door?.label : undefined,
    busy: flow.busy,
    hints,
    onContinue,
    onBack: () => void onBack(),
  });

  const detailCurrent = "body" in step ? step.body : selected && partOf(selected) ? selected : null;
  const sceneKey = JSON.stringify(scene);
  useDetail(<PartsDetail parts={parts} current={detailCurrent} sceneKey={sceneKey} />, `${sceneKey}|${detailCurrent}`);

  /* ---------------- render ---------------- */

  const stepIndex = STEP_KINDS.indexOf(step.kind as (typeof STEP_KINDS)[number]);
  const shapeLabel = current ? tx(options.find((o) => o.id === current.shape)?.label) : "";
  const header = (() => {
    switch (step.kind) {
      case "shape":
        return parts.length ? { prompt: t("a2.shape.prompt"), why: t("a2.shape.why") } : { prompt: tx(card.prompt), why: tx(card.why) };
      case "name":
        return { prompt: t("a2.name.prompt"), why: t("a2.name.why") };
      case "size":
        return { prompt: t("a2.size.prompt"), why: t("a2.size.why") };
      case "position":
        return { prompt: t("a2.pos.prompt"), why: t("a2.pos.why") };
      case "layered":
        return { prompt: t("a2.layered.title"), why: t("a2.layered.why") };
      case "turn":
        return { prompt: t("a2.turn.title", { name: step.body }), why: t("a2.turn.why") };
      case "repeat":
        return { prompt: t("a2.repeat.title", { name: step.body }), why: t("a2.repeat.why") };
      default:
        return { prompt: tx(card.prompt), why: parts.length ? t("a2.list.why") : tx(card.why) };
    }
  })();
  const loadingLabel = step.kind === "shape" ? t("a2.loading.add") : step.kind === "list" ? t("a2.loading.change") : isDoor ? t("a2.loading.door") : t("a2.loading.change");
  // the parts under the card: a layered part's rings as one chip, a repeated part with its count
  const folded: { key: string; label: string; shape: string; mine: boolean }[] = [];
  for (const p of parts) {
    const s = stemOf(p.name);
    const mine = !!cur && p.name === cur.name;
    if (s?.layered) {
      const f = folded.find((x) => x.key === `L:${s.stem}`);
      if (f) {
        f.label = t("a2.group.layers", { name: s.stem, n: Number(/_L(\d+)$/.exec(p.name)![1]) });
        continue;
      }
      folded.push({ key: `L:${s.stem}`, label: s.stem, shape: "layered", mine });
    } else folded.push({ key: p.name, label: p.copies.length ? `${p.name} × ${p.copies.length}` : p.name, shape: String(p.body.shape), mine });
  }
  const chips = folded.slice(0, 8);

  return (
    <div className="a2">
      <motion.div
        className="a2-card-wrap"
        initial={m.reduce ? { opacity: 0 } : { opacity: 0, x: -24 }}
        animate={{ opacity: 1, x: 0, transition: m.reduce ? m.react : { type: "spring", stiffness: 260, damping: 32, delay: enterDelay } }}
        exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, x: -16, transition: { duration: 0.2 } }}
      >
        <GlassCard ref={cardRef} tabIndex={-1} width="narrow" className="a2-card" aria-labelledby="a2-q" aria-busy={flow.busy || undefined}>
          {stepIndex >= 0 && current ? (
            <div className="a2-steps" aria-label={t("mode" in step && step.mode === "edit" ? "a2.changing" : "a2.adding")}>
              <span className="a2-steps-title">
                {t("mode" in step && step.mode === "edit" ? "a2.changing" : "a2.adding")}
                <span className="a2-steps-shape">{cur?.copies.length ? `${shapeLabel} × ${cur.copies.length}` : shapeLabel}</span>
              </span>
              <ol className="steps">
                {STEP_KINDS.map((s, i) => (
                  <li key={s} className={`step ${i < stepIndex ? "is-done" : i === stepIndex ? "is-current" : ""}`} aria-current={i === stepIndex ? "step" : undefined}>
                    <span className="step-bar" />
                    <span className="step-label">{t(`a2.step.${s}` as MessageKey)}</span>
                  </li>
                ))}
              </ol>
            </div>
          ) : isDoor ? (
            <div className="a2-steps">
              <span className="a2-steps-title">
                {t("a2.door.side")}
                <span className="a2-steps-shape">{step.kind === "layered" ? t("a2.layered.short") : "body" in step ? step.body : ""}</span>
              </span>
            </div>
          ) : null}

          <div className="a2-slide">
            <AnimatePresence mode="popLayout" custom={dir} initial={false}>
              <motion.div key={stepKey(step)} className="a2-step" custom={dir} variants={m.card} initial="enter" animate="center" exit="exit">
                <CardHeader id="a2-q" prompt={header.prompt} why={header.why} size="s" />

                {step.kind === "shape" ? (
                  <>
                    {!parts.length ? <EmptyState text={t("a2.empty")} /> : null}
                    <div className="tiles tiles-3" role="radiogroup" aria-labelledby="a2-q">
                      {tiles.map((o, i) => (
                        <Tile
                          key={o.id}
                          index={i + 1}
                          label={tx(o.label)}
                          hint={t(`a2.shape.${o.id}.hint` as MessageKey)}
                          disabled={!o.available}
                          reason={o.note ? tx(o.note) : undefined}
                          drawing={<ShapeDrawing shape={o.id} />}
                          onSelect={() => void pickShape(o.id)}
                        />
                      ))}
                    </div>
                    <ul className="a2-doors">
                      {layeredOpt ? (
                        <li>
                          {layeredOpt.available ? (
                            <button type="button" className="door" onClick={() => push({ kind: "layered" })}>
                              <span className="door-label">{tx(layeredOpt.label)}</span>
                              <span className="door-hint">{t("a2.shape.layered.hint")}</span>
                              <kbd>{tiles.length + 1}</kbd>
                            </button>
                          ) : (
                            <p className="door is-off">
                              <span className="door-label">{tx(layeredOpt.label)}</span>
                              <span className="door-hint">{layeredOpt.note ? tx(layeredOpt.note) : ""}</span>
                            </p>
                          )}
                        </li>
                      ) : null}
                      <li>
                        <p className="door is-off" aria-disabled="true">
                          <span className="door-label">{t("a2.file.label")}</span>
                          <span className="door-hint">{t("a2.file.later")}</span>
                        </p>
                      </li>
                    </ul>
                  </>
                ) : null}

                {step.kind === "layered" ? <LayeredDoor part={null} parts={parts} control={doorControl} onDone={doorDone} lastUnit={lastUnit} pickRef={layeredPick} /> : null}
                {step.kind === "turn" && cur ? <TurnDoor part={cur} parts={parts} control={doorControl} onDone={doorDone} /> : null}
                {step.kind === "repeat" && cur ? <RepeatDoor part={cur} parts={parts} control={doorControl} onDone={doorDone} /> : null}

                {step.kind === "name" && current ? (
                  <TextInput
                    label={t("a2.name.prompt")}
                    hideLabel
                    size="l"
                    value={nameText}
                    onChange={(e) => {
                      setNameText(e.target.value);
                      setRefusal(null);
                    }}
                    autoFocus
                    onFocus={(e) => e.currentTarget.select()}
                    maxLength={60}
                    error={refusal?.text ?? null}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        void submitName();
                      }
                    }}
                  />
                ) : null}

                {(step.kind === "size" || step.kind === "position") && current ? (
                  <FieldsStep
                    kind={step.kind}
                    body={current}
                    fields={fields}
                    setFields={setFields}
                    setActiveField={setActiveField}
                    refusal={refusal}
                    said={saidNow}
                    clearRefusal={() => setRefusal(null)}
                    onSubmit={() => void (step.kind === "size" ? submitSize() : submitPosition())}
                  />
                ) : null}

                {step.kind === "position" && current ? (
                  <div className="mother">
                    <span className="unit-row-label">{t("a2.inside")}</span>
                    {motherChoices.length > MOTHER_SEARCH_ABOVE ? <SearchBox value={motherQ} onValue={setMotherQ} label={t("a2.mother.search")} placeholder={t("a2.mother.search")} className="sys-search sys-search-s" /> : null}
                    {motherChoices.length || fields.mother !== "World" ? (
                      <div className={`sys-mothers ${motherChoices.length > MOTHER_SEARCH_ABOVE ? "is-long" : ""}`}>
                        <OptionList label={t("a2.inside")}>
                          {motherRows.map((mo, i) => (
                            <OptionRow
                              key={mo}
                              index={i + 1}
                              label={mo === "World" ? t("a2.mother.world") : t("a2.mother.inside", { name: mo })}
                              selected={(fields.mother || "World") === mo}
                              onSelect={() => chooseMother(mo)}
                            />
                          ))}
                        </OptionList>
                        {motherQ && !shownMothers.length ? <EmptyState text={t("a2.search.none", { q: motherQ.trim() })} /> : null}
                      </div>
                    ) : (
                      <p className="sys-note">{t("a2.mother.none")}</p>
                    )}
                    {refusal?.field === "mother" ? (
                      <p className="refusal" role="alert">
                        {refusal.text}
                      </p>
                    ) : null}
                    {motherNote ? (
                      <p className="sys-warn" role="status">
                        {motherNote}
                      </p>
                    ) : repeatedOut.length ? (
                      <p className="sys-note">{t("a2.mother.repeated.rule")}</p>
                    ) : null}
                  </div>
                ) : null}

                {step.kind === "list" ? (
                  <>
                    {parts.length ? (
                      <PartsList
                        parts={parts}
                        selected={selected}
                        reveal={reveal}
                        onSelect={(sel, id) => {
                          setSelected(id);
                          setConfirm(null);
                          bringForward(sel ? (sel.part ? [sel.part] : (sel.group ?? null)) : null);
                        }}
                        onEdit={(p) => push({ kind: "name", body: p.name, mode: "edit" })}
                        onRemove={(target, id) => setConfirm({ id, label: id, target })}
                        onDoor={(d, p) => push({ kind: d, body: p.name })}
                        confirm={confirm}
                        onConfirm={(yes) => (yes && confirm ? void removeNow(confirm.target) : setConfirm(null))}
                      />
                    ) : (
                      <EmptyState text={t("a2.empty")} />
                    )}
                    {refusal ? (
                      <p className="refusal" role="alert">
                        {refusal.text}
                      </p>
                    ) : null}
                    <Button variant="secondary" kbd="1" onClick={() => push({ kind: "shape" })} icon={<PlusGlyph />} className="a2-add">
                      {t("a2.add")}
                    </Button>
                  </>
                ) : null}

                {step.kind === "shape" && refusal ? (
                  <p className="refusal" role="alert">
                    {refusal.text}
                  </p>
                ) : null}
              </motion.div>
            </AnimatePresence>
          </div>

          {slow && !flow.error ? (
            <div className="sys-loading">
              <LoadingState label={loadingLabel} />
            </div>
          ) : null}

          {flow.error ? (
            <div className="a2-error">
              <ErrorState title={t("state.error.title")} body={t("a2.error.body")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
            </div>
          ) : null}

          {step.kind !== "list" && !isDoor && parts.length ? (
            <footer className="a2-parts" aria-label={t("a2.parts")}>
              {chips.map((c) => (
                <Chip key={c.key} glyph={<MiniShape shape={c.shape} />} label={c.label} dashed={c.mine} />
              ))}
              {folded.length > chips.length ? <span className="chip sys-more num">{t("a2.more", { n: folded.length - chips.length })}</span> : null}
            </footer>
          ) : null}
        </GlassCard>
      </motion.div>
    </div>
  );
}

/* ---------------- size / position fields ---------------- */

interface FieldsProps {
  kind: "size" | "position";
  body: SceneBody;
  fields: Fields;
  setFields: React.Dispatch<React.SetStateAction<Fields>>;
  setActiveField(k: string | null): void;
  refusal: { text: string; field: string | null } | null;
  said: Said[] | null;
  clearRefusal(): void;
  onSubmit(): void;
}

function FieldsStep({ kind, body, fields, setFields, setActiveField, refusal, said, clearRefusal, onSubmit }: FieldsProps) {
  const { t } = useSettings();
  const keys = kind === "size" ? (SIZE_KEYS[body.shape as BasicShape] ?? []) : ["x", "y", "z"];
  const isPos = kind === "position";
  const label = (k: string) => (isPos ? k : t(`a2.field.${k}` as MessageKey));

  /** a typed unit becomes the card's unit when the field is left: other numbers convert, the shape keeps its size */
  const commitUnit = (key: string) =>
    setFields((s) => {
      const p = parseNumberWithUnit(s.text[key] ?? "", UNITS);
      if (!p.unit || p.value === null) return s;
      const nu = p.unit as LengthUnit;
      const text: Record<string, string> = {};
      for (const [k, v] of Object.entries(s.text)) {
        if (k === key) text[k] = numText(p.value);
        else {
          const q = parseNumberWithUnit(v, UNITS);
          text[k] = q.value === null ? v : numText((q.value * UNIT_TO_M[(q.unit as LengthUnit) ?? s.unit]) / UNIT_TO_M[nu]);
        }
      }
      return { ...s, unit: nu, text };
    });
  const switchUnit = (nu: LengthUnit) =>
    setFields((s) => {
      const text: Record<string, string> = {};
      for (const [k, v] of Object.entries(s.text)) {
        const q = parseNumberWithUnit(v, UNITS);
        text[k] = q.value === null ? v : numText((q.value * UNIT_TO_M[(q.unit as LengthUnit) ?? s.unit]) / UNIT_TO_M[nu]);
      }
      return { ...s, unit: nu, text };
    });

  const onKey = (i: number) => (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    commitUnit(keys[i]);
    if (!isPos && i < keys.length - 1) document.getElementById(`f-${kind}-${keys[i + 1]}`)?.focus();
    else window.setTimeout(onSubmit, 0);
  };

  return (
    <>
      <div className="unit-row">
        <span className="unit-row-label">{t("a2.unit")}</span>
        <UnitSwitch units={UNITS} value={fields.unit} onChange={(u) => switchUnit(u as LengthUnit)} label={t("a2.unit")} />
      </div>
      <div className={isPos ? "fields fields-row" : "fields"}>
        {keys.map((k, i) => (
          <NumberUnitInput
            key={k}
            id={`f-${kind}-${k}`}
            label={label(k)}
            text={fields.text[k] ?? ""}
            unit={fields.unit}
            units={UNITS}
            hint={k === "inner_diameter" ? t("a2.field.inner.hint") : null}
            size={isPos ? "m" : "l"}
            autoFocus={i === 0}
            error={refusal && refusal.field === k ? refusal.text : null}
            onText={(text) => {
              clearRefusal();
              setFields((s) => ({ ...s, text: { ...s.text, [k]: text } }));
            }}
            onKeyDown={onKey(i)}
            onFocus={(e) => {
              setActiveField(k);
              e.currentTarget.select();
            }}
            onBlur={() => {
              commitUnit(k);
              setActiveField(null);
            }}
          />
        ))}
      </div>
      {said?.length ? <SaidLines said={said} here /> : null}
      {isPos && !said?.length ? <p className="sys-note sys-drag-hint">{t("a2.pos.drag")}</p> : null}
      {refusal && refusal.field !== "mother" && !keys.includes(refusal.field ?? "") ? (
        <p className="refusal" role="alert">
          {refusal.text}
        </p>
      ) : null}
    </>
  );
}
