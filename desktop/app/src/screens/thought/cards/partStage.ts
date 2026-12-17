/**
 * Card 1's open part on the stage, as the old A2 had it (screens/system: drag.ts, ghosts.ts, TurnDoor,
 * RepeatDoor, LayeredDoor):
 *
 *   drag      with the part's row open the part slides on the ground plane under the pointer; its copies
 *             (a repeated part) move with it, the position the card shows follows, and the edit is sent
 *             once, on release (part.edit {position, pos_unit})
 *   ghosts    while the turn or the repeat pill is open, the part turned or its copies stand as ghosts
 *             from the numbers as typed; while a layer's thickness is typed, the layered part's half
 *             section with that layer lit. Nothing is sent by a ghost.
 *
 * The stage stays render-on-demand: every change asks for one frame (scenePreview, Ghosts).
 */
import { useEffect, useRef, useState } from "react";
import type { Json } from "../../../api/types";
import { useFlow } from "../../../app/flow";
import { scenePreview } from "../../../stage/SceneSync";
import { stage } from "../../../stage/Stage";
import { useGroundDrag } from "../../system/drag";
import { Ghosts } from "../../system/ghosts";
import { partsOf, ruleOffsets, stageIds, type Part, type RepeatRule } from "../../system/parts";

const TO_M: Record<string, number> = { mm: 0.001, cm: 0.01, m: 1 };
/** the position's grain while dragging, in its own unit */
const GRAIN: Record<string, number> = { mm: 1, cm: 0.1, m: 0.001 };
const AXIS: Record<string, [number, number, number]> = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1] };

type Vec = Record<string, number>;

export interface PartStage {
  /** the position as dragged, in the position field's unit, while a drag lasts */
  dragging: Vec | null;
  /** a pill's numbers as typed: turn {axis, angle}, repeat (a grid rule), null ends the ghost */
  preview(kind: "turn" | "repeat", value: Json | null, unit?: string | null): void;
  /** a layer's thickness as typed (index from the inside), null ends the half section */
  layer(index: number, thickness: number | null, unit?: string | null): void;
  /** the part's body on the stage (its first copy for a repeated part) */
  bodyId: string | null;
  /** a click on another part on the stage chooses it (the "inside" pill open); null stops listening */
  pickMother(onPick: ((name: string) => void) | null): void;
}

export function usePartStage(part: string, position: { value: Json; unit: string | null } | null, send: (pos: Vec, unit: string) => void): PartStage {
  const flow = useFlow();
  const flowRef = useRef(flow);
  flowRef.current = flow;
  const picking = useRef<{ before: ((id: string | null) => void) | null } | null>(null);
  const parts = partsOf(flow.scene as never);
  const placed: Part | null = parts.find((p) => p.name === part) ?? null;
  const layers = parts.filter((p) => p.name.startsWith(`${part}_L`)).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));

  /* ---------------- drag */
  const [dragging, setDragging] = useState<Vec | null>(null);
  const start = useRef<{ centre: [number, number, number]; pos: Vec; unit: string; ids: string[]; bases: Record<string, [number, number, number]> } | null>(null);
  const last = useRef<Vec | null>(null);
  const ids = placed ? stageIds(placed) : null;
  useGroundDrag({
    ids: position ? ids : null,
    centre: () => {
      const s = start.current;
      if (s && last.current) {
        const k = TO_M[s.unit] ?? 0.01;
        return [s.centre[0] + (last.current.x - s.pos.x) * k, s.centre[1] + (last.current.y - s.pos.y) * k, s.centre[2]];
      }
      return placed?.body.centre_m ?? null;
    },
    onStart: () => {
      if (!placed || !position) return;
      const v = (position.value && typeof position.value === "object" && !Array.isArray(position.value) ? position.value : {}) as Record<string, Json>;
      const pos = { x: Number(v.x ?? 0), y: Number(v.y ?? 0), z: Number(v.z ?? 0) };
      const all = stageIds(placed);
      const bases = Object.fromEntries(all.map((id) => [id, ((placed.copies.find((c) => c.name === id) ?? placed.body).centre_m ?? [0, 0, 0]) as [number, number, number]]));
      start.current = { centre: placed.body.centre_m, pos, unit: position.unit ?? "cm", ids: all, bases };
      last.current = null;
    },
    onMove: (c) => {
      const s = start.current;
      if (!s) return;
      const k = TO_M[s.unit] ?? 0.01;
      const g = GRAIN[s.unit] ?? 0.1;
      const snap = (v: number) => +(Math.round(v / g) * g).toFixed(6);
      const pos = { x: snap(s.pos.x + (c[0] - s.centre[0]) / k), y: snap(s.pos.y + (c[1] - s.centre[1]) / k), z: s.pos.z };
      last.current = pos;
      setDragging(pos);
      const d = [(pos.x - s.pos.x) * k, (pos.y - s.pos.y) * k, 0];
      for (const id of s.ids) scenePreview.set(id, { centreM: s.bases[id].map((v, i) => v + d[i]) as [number, number, number], draft: true });
    },
    onEnd: () => {
      const s = start.current;
      const pos = last.current;
      start.current = null;
      last.current = null;
      if (!s || !pos || (pos.x === s.pos.x && pos.y === s.pos.y)) {
        s?.ids.forEach((id) => scenePreview.set(id, null));
        setDragging(null);
        return;
      }
      // the preview stays until the scene comes back with the part where it was let go
      send(pos, s.unit);
      window.setTimeout(() => {
        s.ids.forEach((id) => scenePreview.set(id, null));
        setDragging(null);
      }, 900);
    },
  });

  /* ---------------- ghosts */
  const ghosts = useRef<Ghosts | null>(null);
  const ghost = () => (ghosts.current ??= new Ghosts());
  useEffect(
    () => () => {
      ghosts.current?.destroy();
      ghosts.current = null;
      ids?.forEach((id) => scenePreview.set(id, null));
    },
    [], // eslint-disable-line react-hooks/exhaustive-deps
  );

  const solid = (b: Part["body"]) => !!b.size_m && (b.shape === "box" || b.shape === "tube" || b.shape === "sphere");
  const preview: PartStage["preview"] = (kind, value, unit) => {
    if (!placed || !solid(placed.body) || value === null || typeof value !== "object" || Array.isArray(value)) return void ghosts.current?.clear();
    const b = placed.body;
    if (kind === "turn") {
      const v = value as { axis?: string | number[]; angle?: number };
      const axis = Array.isArray(v.axis) ? (v.axis as [number, number, number]) : AXIS[String(v.axis ?? "z")] ?? AXIS.z;
      if (typeof v.angle !== "number") return void ghosts.current?.clear();
      const list = placed.copies.length ? placed.copies : [b];
      return void ghost().bodies(list.map((x) => ({ shape: x.shape as "box", sizeM: x.size_m!, centreM: x.centre_m, turn: { axis, angle: v.angle as number } })));
    }
    const k = TO_M[unit ?? b.unit] ?? 0.01;
    const offsets = ruleOffsets(value as unknown as RepeatRule);
    if (!offsets.length || offsets.length > 200) return void ghosts.current?.clear();
    ghost().bodies(offsets.map(({ offset, turn }) => ({ shape: b.shape as "box", sizeM: b.size_m!, centreM: [b.centre_m[0] + offset[0] * k, b.centre_m[1] + offset[1] * k, b.centre_m[2] + offset[2] * k], turn: turn ?? b.rotation })));
  };

  const framed = useRef(false);
  const layer: PartStage["layer"] = (index, thickness, unit) => {
    if (thickness === null || !layers.length) {
      framed.current = false;
      return void ghosts.current?.clear();
    }
    const first = layers[0].body;
    const shape = first.shape === "tube" ? "tube" : first.shape === "sphere" ? "sphere" : null;
    if (!shape) return;
    const radii = layers.map((p) => (p.body.size_m?.outer_diameter ?? 0) / 2);
    const inner = (layers[index]?.body.size_m?.inner_diameter ?? 0) / 2;
    const k = TO_M[unit ?? "cm"] ?? 0.01;
    const delta = inner + thickness * k - radii[index];
    const typed = radii.map((r, i) => (i >= index ? r + delta : r));
    ghost().section({ shape, centreM: first.centre_m, radii: typed, lengthM: first.size_m?.length, active: index });
    // a small part's half section is brought into view once a typing starts (as the old layered door did)
    if (!framed.current) {
      framed.current = true;
      const r = Math.max(...typed, first.shape === "tube" ? (first.size_m?.length ?? 0) / 2 : 0, 0.004);
      stage.frameSphere(first.centre_m, r * 1.7);
    }
  };

  const pickMother: PartStage["pickMother"] = (onPick) => {
    if (!onPick) {
      if (picking.current) stage.pickListener = picking.current.before;
      picking.current = null;
      return;
    }
    const before = picking.current ? picking.current.before : stage.pickListener;
    picking.current = { before };
    stage.pickListener = (id) => {
      if (!id) return;
      const owner = partsOf(flowRef.current.scene as never).find((p) => stageIds(p).includes(id) || p.name === id);
      if (owner && owner.name !== part && !owner.copies.length) onPick(owner.name);
    };
  };
  useEffect(() => () => pickMother(null), []); // eslint-disable-line react-hooks/exhaustive-deps

  return { dragging, preview, layer, bodyId: ids?.[0] ?? null, pickMother };
}
