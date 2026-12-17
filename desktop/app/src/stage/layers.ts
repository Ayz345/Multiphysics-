/**
 * The stage layer API: how a screen adds behaviour to the stage without
 * editing Stage.ts. A layer has an id (use your screen or package name); what
 * it sets is merged with the other layers and removed with `clear()` (the
 * React hook clears it when the screen unmounts).
 *
 *   const L = useStageLayer("matter");
 *   L.style({ "vol-0": { filled: true, color: "#9aa3ad" } });     // A3: solid with colour
 *   L.style({ "vol-1": { value: 812 } }); stage.setValueScale(...) // D2: tint by value
 *   L.markers([{ body: "vol-0", kind: "lock" }]);                  // A4: held temperature
 *   L.style({ "Hücre C": { face: "x+" } });                        // Card 2: one face outlined by name
 *   L.pick("face", (hit) => ...);                                  // B2.3 a surface
 *   stage.preset("system-right");                                  // station B
 *
 * Body ids are body names. A click on a part nested inside another takes the
 * outer one; clicking the same spot again takes the part behind it (pick-through).
 * In face mode the picked face is outlined.
 */
import { useEffect, useMemo } from "react";
import { stage } from "./Stage";

export interface BodyStyle {
  /** 0..1 multiplies visibility; focus-one-dim-others uses 0.22 for the others */
  emphasis?: number;
  /** 0..1 extra light (hover glow uses 0.6) */
  glow?: number;
  /** solid instead of glass (a material was chosen) */
  filled?: boolean;
  /** the solid colour (the material's, low saturation) */
  color?: string | null;
  /** a value on the current value scale: the body takes its colour */
  value?: number | null;
  /** an explicit data colour (a verdict), wins over value */
  tint?: string | null;
  /** the part's own profile of the tinted quantity (result.scene tint.profile): the colour runs along it */
  profile?: BodyProfile | null;
  hidden?: boolean;
  /**
   * one face outlined by name (a brighter rim and a faint fill, no colour): box x- x+ y- y+ z- z+ in
   * study axes, tube outer, inner, end- / end+ (z- / z+), sphere outer, inner; null: none
   */
  face?: string | null;
}

/**
 * A part's profile, as result.scene / run.scene give it (tint.profile), with its values already in
 * the value scale's unit. The first cell is at `from` (near_face: the low face along x/y/z; centre;
 * inner_face: a hollow part's bore). `along` null: the model gave the slab no direction, so the
 * part stays one colour.
 */
export interface BodyProfile {
  values: (number | null)[];
  /** fractions summing to 1 */
  widths: number[];
  along: "x" | "y" | "z" | "radial_cyl" | "radial_sph" | null;
  from?: string | null;
  /** the end the first cell is at: "low" (a radius, outward); null for a slab, which stays one colour */
  fromEnd?: string | null;
}

export type MarkerKind = "lock" | "heat" | "flow" | "opposed" | "label" | "point";

export interface Marker {
  /** stage body id */
  body: string;
  kind: MarkerKind;
  text?: string;
  /** opposed arrows: pointing in (compression, default) or out */
  sense?: "compression" | "tension";
  /** heat glow strength 0..1 */
  strength?: number;
  /** point marker: study coordinates in metres */
  at?: [number, number, number];
}

export interface ValueScale {
  min: number;
  max: number;
  unit: string;
  /** legend title, e.g. "Temperature" */
  label: string;
}

export type PickMode = "none" | "body" | "face" | "point";

export interface PickHit {
  body: string;
  /** box: xmin..zmax (study axes); tube: outer, inner, top, bottom; sphere: outer, inner */
  face: string | null;
  /** study coordinates of the hit, metres */
  point: [number, number, number] | null;
}

export type CameraPreset = "frame" | "system-right" | "centre" | "focus";

export interface StageLayer {
  style(styles: Record<string, BodyStyle> | null): void;
  markers(list: Marker[] | null): void;
  pick(mode: PickMode, handler: ((hit: PickHit | null) => void) | null): void;
  clear(): void;
}

export function layer(id: string): StageLayer {
  return {
    style: (s) => stage.setStyles(id, s),
    markers: (m) => stage.setMarkers(id, m),
    // each layer owns its own pick registration: clearing it never resets another layer's
    pick: (mode, handler) => (mode === "body" && !handler ? stage.releasePick(id) : stage.setPickFor(id, mode, handler)),
    clear: () => {
      stage.setStyles(id, null);
      stage.setMarkers(id, null);
      stage.releasePick(id);
    },
  };
}

/** A layer owned by a component: cleared when it unmounts. */
export function useStageLayer(id: string): StageLayer {
  const L = useMemo(() => layer(id), [id]);
  useEffect(() => () => L.clear(), [L]);
  return L;
}
