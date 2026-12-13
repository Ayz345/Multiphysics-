/**
 * Shape sizes as the service takes them (geometry.add_body): full lengths and
 * diameters, in one unit. Used by A2 and by the live preview on the stage.
 */
import type { LengthUnit, SceneBody } from "../api/types";

export type BasicShape = "box" | "tube" | "sphere";

export const SIZE_KEYS: Record<BasicShape, string[]> = {
  box: ["x", "y", "z"],
  tube: ["outer_diameter", "inner_diameter", "length"],
  sphere: ["outer_diameter", "inner_diameter"],
};

/** a new part's size, in cm */
export const DEFAULT_SIZE_CM: Record<BasicShape, Record<string, number>> = {
  box: { x: 10, y: 10, z: 10 },
  tube: { outer_diameter: 5, inner_diameter: 0, length: 10 },
  sphere: { outer_diameter: 10, inner_diameter: 0 },
};

export const UNIT_TO_M: Record<LengthUnit, number> = { mm: 0.001, cm: 0.01, m: 1 };

export function isBasicShape(s: string): s is BasicShape {
  return s === "box" || s === "tube" || s === "sphere";
}

export function defaultSize(shape: BasicShape, unit: LengthUnit): Record<string, number> {
  const k = UNIT_TO_M.cm / UNIT_TO_M[unit];
  return Object.fromEntries(Object.entries(DEFAULT_SIZE_CM[shape]).map(([a, v]) => [a, +(v * k).toPrecision(6)]));
}

/** "200 × 100 × 50 mm", "⌀70/50 × 320 mm" */
export function sizeDisplay(b: Pick<SceneBody, "shape" | "size" | "unit">, locale: string): string {
  const s = b.size ?? {};
  const f = (n: number) => formatNumber(n, locale);
  switch (b.shape) {
    case "box":
      return `${f(s.x)} × ${f(s.y)} × ${f(s.z)} ${b.unit}`;
    case "tube":
      return s.inner_diameter > 0 ? `⌀${f(s.outer_diameter)}/${f(s.inner_diameter)} × ${f(s.length)} ${b.unit}` : `⌀${f(s.outer_diameter)} × ${f(s.length)} ${b.unit}`;
    case "sphere":
      return s.inner_diameter > 0 ? `⌀${f(s.outer_diameter)}/${f(s.inner_diameter)} ${b.unit}` : `⌀${f(s.outer_diameter)} ${b.unit}`;
    default:
      return String(b.shape);
  }
}

export function formatNumber(n: number, locale: string): string {
  if (!Number.isFinite(n)) return "–";
  const abs = Math.abs(n);
  const digits = abs >= 100 ? 0 : abs >= 10 ? 1 : abs >= 1 ? 2 : 3;
  return new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumFractionDigits: digits, useGrouping: abs >= 10000 }).format(n);
}
