/**
 * Motion and stage tokens for code. Mirrors src/styles/tokens.css.
 * Durations are in milliseconds.
 */
export const motionTokens = {
  react: 150,
  card: 350,
  camera: 900,
  station: 1200,
  reduced: 150,
} as const;

/** cubic-bezier control points */
export const easeOut: [number, number, number, number] = [0.22, 1, 0.36, 1];
export const easeInOut: [number, number, number, number] = [0.65, 0, 0.35, 1];

/** Card entry/exit spring: settles in ~350 ms with a whisper of overshoot. */
export const cardSpring = { type: "spring", stiffness: 380, damping: 34, mass: 0.9 } as const;

export const colors = {
  void: "#050506",
  text1: "#f4f4f5",
  text2: "#a1a1aa",
  text3: "#63636b",
  pass: "#4ade80",
  fail: "#f87171",
  warn: "#fbbf24",
} as const;

/** Standard ease-in-out used by the stage camera (matches easeInOut above). */
export function easeInOutCubic(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

export function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3);
}
