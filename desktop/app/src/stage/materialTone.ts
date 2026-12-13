/**
 * A material's colour on the stage: colour is data, so a
 * material is drawn at low saturation and the value scale stays the only
 * saturated colour. The service picks a colour per material (a named
 * material's own, else one of a fixed palette); this keeps its hue, caps its
 * saturation (0.18) and holds its lightness at 0.44-0.56, where a solid
 * reads on the dark ground without glaring through a glass card.
 */
export function materialTone(hex: string | null | undefined): string | null {
  if (!hex || !/^#[0-9a-f]{6}$/i.test(hex)) return hex ?? null;
  const r = parseInt(hex.slice(1, 3), 16) / 255;
  const g = parseInt(hex.slice(3, 5), 16) / 255;
  const b = parseInt(hex.slice(5, 7), 16) / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  const d = max - min;
  let h = 0;
  if (d > 1e-9) {
    if (max === r) h = ((g - b) / d) % 6;
    else if (max === g) h = (b - r) / d + 2;
    else h = (r - g) / d + 4;
    h *= 60;
    if (h < 0) h += 360;
  }
  const s0 = d < 1e-9 ? 0 : d / (1 - Math.abs(2 * l - 1));
  const s = Math.min(s0, 0.18);
  const L = Math.min(0.56, Math.max(0.44, l));
  return hsl(h, s, L);
}

function hsl(h: number, s: number, l: number): string {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
  const m = l - c / 2;
  const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x] : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
  return "#" + [r, g, b].map((v) => Math.round((v + m) * 255).toString(16).padStart(2, "0")).join("");
}

/**
 * A part's glass tint: its material tone lightened toward white, so the glass
 * keeps only a hint of the hue; a part without a material is the neutral #e8edf5.
 */
export function glassTone(hex: string | null | undefined): string {
  const tone = materialTone(hex);
  if (!tone || !/^#[0-9a-f]{6}$/i.test(tone)) return "#e8edf5";
  const mix = (i: number) => Math.round(parseInt(tone.slice(i, i + 2), 16) * 0.45 + 0xee * 0.55);
  return "#" + [1, 3, 5].map((i) => mix(i).toString(16).padStart(2, "0")).join("");
}

/** a colour lightened toward white by k (0..1): the edges of a tinted part */
export function lighten(hex: string, k: number): string {
  if (!/^#[0-9a-f]{6}$/i.test(hex)) return "#ffffff";
  return "#" + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - k) + 255 * k).toString(16).padStart(2, "0")).join("");
}
