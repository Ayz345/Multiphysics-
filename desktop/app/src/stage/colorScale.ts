/**
 * The one value scale: perceptually uniform, readable on a near-
 * black ground. Plasma, cut at both ends so its darkest blue never sinks into
 * the void and its last yellow does not glare. Used for every value tint.
 */
const STOPS: [number, number, number][] = [
  [0x3a, 0x04, 0x9a], // 0.00  (plasma 0.12)
  [0x6a, 0x00, 0xa8],
  [0x8f, 0x0d, 0xa4],
  [0xb1, 0x2a, 0x90],
  [0xcc, 0x47, 0x78],
  [0xe1, 0x64, 0x62],
  [0xf2, 0x84, 0x4b],
  [0xfc, 0xa6, 0x36],
  [0xfc, 0xce, 0x25],
  [0xf0, 0xf9, 0x21], // 1.00  (plasma 0.98)
];

export function scaleRgb(t: number): [number, number, number] {
  const x = Math.min(1, Math.max(0, Number.isFinite(t) ? t : 0)) * (STOPS.length - 1);
  const i = Math.min(STOPS.length - 2, Math.floor(x));
  const f = x - i;
  const a = STOPS[i];
  const b = STOPS[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

export function scaleHex(t: number): string {
  return "#" + scaleRgb(t).map((c) => Math.round(c).toString(16).padStart(2, "0")).join("");
}

/** CSS linear-gradient of the scale, left (low) to right (high) */
export function scaleGradient(direction = "90deg"): string {
  return `linear-gradient(${direction}, ${STOPS.map((_, i) => `${scaleHex(i / (STOPS.length - 1))} ${(100 * i) / (STOPS.length - 1)}%`).join(", ")})`;
}
