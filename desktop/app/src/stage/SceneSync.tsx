/**
 * Keeps the stage showing the study's system on every screen after A1: the
 * bodies of geometry.scene (via the flow), with any live previews a screen
 * sets while a value is being typed, and a camera preset per station
 * (system: frame; question: the system settles to the right; model: frame).
 * Stage body ids are body names.
 *
 * A part from a file (shape "cad") is drawn from its triangles
 * (geometry.part_surface), asked once per file digest and kept for the window.
 */
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api } from "../api";
import { HOME, useFlow } from "../app/flow";
import type { PartSurface, SceneBody } from "../api/types";
import { stage } from "./Stage";
import { stageBodyFromPart, stageBodyFromScene, type StageBody } from "./types";

export interface BodyPreview {
  /** full sizes in metres, keys as geometry.scene size_m */
  sizeM?: Record<string, number>;
  /** absolute centre in metres, study axes */
  centreM?: [number, number, number];
  draft?: boolean;
}

/* a tiny store: screens set previews, SceneSync draws them */
let previews: Record<string, BodyPreview> = {};
const subs = new Set<() => void>();
export const scenePreview = {
  set(name: string, p: BodyPreview | null) {
    const next = { ...previews };
    if (p) next[name] = p;
    else delete next[name];
    previews = next;
    subs.forEach((f) => f());
  },
  clear() {
    previews = {};
    subs.forEach((f) => f());
  },
  subscribe(f: () => void) {
    subs.add(f);
    return () => subs.delete(f);
  },
  get: () => previews,
};

/** a file part's triangles by the service's surface key: one file's solids share a digest, and a BREP read in
 *  another unit is another size, so the key holds the digest, the unit and which solid */
const surfaces = new Map<string, PartSurface>();
const asked = new Set<string>();
const surfaceKey = (b: SceneBody) => (b.shape === "cad" ? b.part?.surface_key ?? null : null);

export function stageBodies(bodies: SceneBody[], pv: Record<string, BodyPreview>): StageBody[] {
  return bodies
    .map((b) => {
      const key = surfaceKey(b);
      if (key) {
        const s = surfaces.get(key);
        return s ? stageBodyFromPart(b, s, { id: b.name }) : null;
      }
      const p = pv[b.name];
      return stageBodyFromScene(b, { id: b.name, draft: p?.draft, sizeM: p?.sizeM, centreM: p?.centreM });
    })
    .filter((b): b is StageBody => !!b);
}

export function SceneSync() {
  const flow = useFlow();
  const pv = useSyncExternalStore(scenePreview.subscribe, scenePreview.get);
  const station = flow.card?.station ?? null;
  const lastStation = useRef<string | null>(null);
  const [got, setGot] = useState(0);
  // a file part drawn for the first time: the camera frames the system again, so it is not left off screen
  const frameNext = useRef(false);

  // a file part's surface, asked once per digest; drawn when it comes
  useEffect(() => {
    if (!flow.hasStudy) return;
    for (const b of flow.scene?.bodies ?? []) {
      const key = surfaceKey(b);
      if (!key || surfaces.has(key) || asked.has(key)) continue;
      asked.add(key);
      api
        .call<PartSurface>("geometry.part_surface", { name: b.name })
        .then((s) => {
          surfaces.set(key, s);
          frameNext.current = true;
          setGot((n) => n + 1);
        })
        .catch(() => asked.delete(key));
    }
  }, [flow.hasStudy, flow.scene]);

  useEffect(() => {
    if (!flow.hasStudy) return;
    stage.setBodies(stageBodies(flow.scene?.bodies ?? [], pv));
    if (frameNext.current && stage.getMode() === "parts") {
      frameNext.current = false;
      stage.frameAll();
    }
  }, [flow.hasStudy, flow.scene, pv, got]);

  // every screen after A1 shows the system; each station has its camera
  useEffect(() => {
    if (!flow.hasStudy || flow.cursor === HOME || flow.cursor === "A1.sentence") {
      lastStation.current = null;
      return;
    }
    if (stage.getMode() !== "parts") stage.setMode("parts");
    if (station && station !== lastStation.current) {
      lastStation.current = station;
      if (flow.cursor !== "A2.parts") stage.preset(station === "question" ? "system-right" : "frame");
    }
  }, [flow.hasStudy, flow.cursor, station]);

  // previews belong to the screen that set them
  useEffect(() => {
    if (flow.cursor !== "A2.parts") scenePreview.clear();
  }, [flow.cursor]);

  return null;
}
