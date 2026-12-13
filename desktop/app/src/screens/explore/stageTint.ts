/**
 * The stage for a saved run: the run's own bodies (result.scene, the shape of
 * geometry.scene), tinted by a quantity at the clock's time with the value the
 * service reads there (Result.at), on one value scale whose range is the whole
 * run's (result.scene's range). The last asked time wins; a request is in
 * flight at most once. On leaving, the stage goes back to the open study.
 */
import { useEffect, useRef, useState } from "react";
import { useFlow } from "../../app/flow";
import { stage } from "../../stage/Stage";
import { stageBodies } from "../../stage/SceneSync";
import { useStageLayer } from "../../stage/layers";
import { call, type SceneResult, type TintBody } from "./data";
import { shownUnit, toShown } from "./format";

declare global {
  interface Window {
    __explore?: Record<string, unknown>;
  }
}

export function frameBodies(bodies: TintBody[]) {
  if (!bodies.length) return;
  let lo = [Infinity, Infinity, Infinity];
  let hi = [-Infinity, -Infinity, -Infinity];
  for (const b of bodies) {
    const c = b.centre_m ?? [0, 0, 0];
    const e = b.extent_m ?? [0.05, 0.05, 0.05];
    lo = lo.map((v, i) => Math.min(v, c[i] - e[i]));
    hi = hi.map((v, i) => Math.max(v, c[i] + e[i]));
  }
  const centre = lo.map((v, i) => (v + hi[i]) / 2) as [number, number, number];
  const r = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2;
  return { centre, r };
}

/**
 * `unit` is the catalogue's; the stage's scale and legend read in the unit a
 * person reads (°C for a temperature). `reduce`: the goal's reduction, so
 * the service says where its extreme sits (a point on the body).
 */
export function useRunStage(folder: string, quantity: string | null, time: number, label: string, unit: string, none: string, reduce?: string, offsetX = 0.47, zoom = 1.6) {
  const flow = useFlow();
  const L = useStageLayer("explore");
  const [scene, setScene] = useState<SceneResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inflight = useRef(false);
  const want = useRef<{ q: string; t: number } | null>(null);
  const framed = useRef(false);
  const flowRef = useRef(flow);
  flowRef.current = flow;

  // ask for the scene at the latest time; one request at a time
  useEffect(() => {
    if (!quantity) return;
    want.current = { q: quantity, t: time };
    const pump = () => {
      if (inflight.current || !want.current) return;
      const ask = want.current;
      want.current = null;
      inflight.current = true;
      call<SceneResult>(folder, "result.scene", reduce ? { quantity: ask.q, time: ask.t, reduce } : { quantity: ask.q, time: ask.t }).then(
        (r) => {
          inflight.current = false;
          setScene(r);
          setError(null);
          pump();
        },
        (e) => {
          inflight.current = false;
          setError(e instanceof Error ? e.message : String(e));
          pump();
        },
      );
    };
    pump();
  }, [folder, quantity, time, reduce]);

  // bodies once, then the tint on every answer
  useEffect(() => {
    if (!scene) return;
    const bodies = scene.scene.bodies;
    stage.setBodies(stageBodies(bodies, {}));
    if (!framed.current) {
      framed.current = true;
      if (stage.getMode() !== "parts") stage.setMode("parts", { instant: true });
      stage.setFrameOffset(offsetX);
      const f = frameBodies(bodies);
      if (f) stage.frameSphere(f.centre, f.r * zoom, { instant: true });
    }
    // the place of the goal's extreme, where the service gives one
    L.markers([
      ...bodies.map((b) => ({ body: b.name, kind: "label" as const, text: b.name })),
      ...bodies.flatMap((b) => (b.tint?.extreme?.at_m ? [{ body: b.name, kind: "point" as const, at: b.tint.extreme.at_m }] : [])),
    ]);
    const conv = toShown(unit);
    const { min, max } = scene.range;
    stage.setValueScale(min !== null && max !== null ? { min: conv(min), max: max > min ? conv(max) : conv(min) + 1e-9, unit: shownUnit(unit, none), label } : null);
    const styles: Record<string, { value?: number | null; emphasis?: number; filled?: boolean }> = {};
    const tint: Record<string, { value: number | null; t: number | null; signal: string | null }> = {};
    for (const b of bodies) {
      const v = b.tint?.value ?? null;
      styles[b.name] = v === null ? { emphasis: 0.4, value: null } : { value: conv(v) };
      tint[b.name] = { value: v, t: b.tint?.t ?? null, signal: b.tint?.signal ?? null };
    }
    L.style(styles);
    window.__explore = { ...(window.__explore ?? {}), tint, tintQuantity: scene.quantity, tintTime: scene.t, tintReduce: reduce ?? null, range: scene.range };
  }, [scene, L, unit, none, label, offsetX, zoom, reduce]);

  // leaving: the stage returns to the open study (or is emptied)
  useEffect(
    () => () => {
      stage.setValueScale(null);
      stage.setFrameOffset(0.7);
      const f = flowRef.current;
      stage.setBodies(f.hasStudy ? stageBodies(f.scene?.bodies ?? [], {}) : []);
    },
    [],
  );

  return { scene, error };
}
