/**
 * A part made of others, as its open row shows it (field kind "part_recipe", read-only): each
 * piece on a line - its number, shape, size, where it stands in the part's own frame and where those values
 * came from - and under them the one operation with the solid's measured box and volume (the service's own
 * sentence). Copies a rule spread evenly (the same piece, the same sources, places stepping along one axis) are
 * one line: "2–6 ×5", with the gap between them.
 *
 * The numbers are the record's; the stage draws the
 * solid itself, so nothing here is drawn.
 */
import type { Json, Locale, Txt } from "../../../api/types";
import { useSettings } from "../../../app/settings";
import { FieldSource } from "../../../assistant";
import type { MessageKey } from "../../../i18n";
import { localeNumber, unitText } from "../../../i18n/text";
import { Said } from "../text";
import type { Field } from "../types";

type Sizes = Record<string, number>;
interface Operand {
  index: number;
  role: "of" | "with";
  /** what this piece does to the ones before it (a part of steps holds several) */
  op?: "cut" | "fuse" | "common" | null;
  shape: "box" | "tube" | "sphere" | string;
  size: Sizes | null;
  /** a piece from a file: its name; its size is its box */
  file?: string | null;
  unit: string;
  position: { x: number; y: number; z: number; unit: string };
  rotation: { axis: number[]; angle: number } | null;
  sources?: { size?: string; position?: string };
}
interface Recipe {
  op: "cut" | "fuse" | "common" | "mixed" | null;
  operands: Operand[];
  size_mm?: number[];
  volume_cm3?: number;
}

const M: Record<string, number> = { mm: 0.001, cm: 0.01, m: 1 };
const AXES = ["x", "y", "z"] as const;

/** a piece's extent along an axis, in metres (a tube's axis is z) */
function extentM(o: Operand, axis: number): number {
  const s = o.size ?? {};
  const k = M[o.unit] ?? 0.01;
  if (o.shape === "box") return (s[AXES[axis]] ?? 0) * k;
  if (o.shape === "tube") return (axis === 2 ? s.length ?? 0 : s.outer_diameter ?? 0) * k;
  return (s.outer_diameter ?? 0) * k;
}

function posM(o: Operand): number[] {
  const k = M[o.position.unit] ?? 0.01;
  return AXES.map((a) => o.position[a] * k);
}

interface Line {
  first: number;
  last: number;
  piece: Operand;
  /** copies spread along one axis: the gap between neighbours, in the piece's own unit */
  gap: number | null;
}

/** consecutive copies of one piece, stepping evenly along one axis, as one line */
function lines(ops: Operand[]): Line[] {
  const out: Line[] = [];
  let i = 0;
  while (i < ops.length) {
    const head = ops[i];
    let j = i;
    let axis = -1;
    let step = 0;
    const same = (a: Operand, b: Operand) =>
      a.role === b.role && a.op === b.op && a.shape === b.shape && JSON.stringify(a.size) === JSON.stringify(b.size) && a.unit === b.unit && !a.rotation && !b.rotation && JSON.stringify(a.sources ?? {}) === JSON.stringify(b.sources ?? {});
    while (j + 1 < ops.length && head.role === "with" && same(head, ops[j + 1])) {
      const d = posM(ops[j + 1]).map((v, n) => v - posM(ops[j])[n]);
      const moving = d.map((v, n) => (Math.abs(v) > 1e-9 ? n : -1)).filter((n) => n >= 0);
      if (moving.length !== 1) break;
      if (axis === -1) {
        axis = moving[0];
        step = d[axis];
      } else if (moving[0] !== axis || Math.abs(d[axis] - step) > 1e-9) break;
      j += 1;
    }
    const gap = j > i ? (Math.abs(step) - extentM(head, axis)) / (M[head.unit] ?? 0.01) : null;
    out.push({ first: i, last: j, piece: head, gap });
    i = j + 1;
  }
  return out;
}

export function PartRecipeView({ field }: { field: Field }) {
  const { t, tx, locale } = useSettings();
  const recipe = (field.value ?? null) as unknown as Recipe | null;
  const display = (field as Field & { display?: Txt | null }).display ?? null;
  if (!recipe || !Array.isArray(recipe.operands)) return display ? <span className="tc-file-line">{tx(display)}</span> : null;
  const n = (v: number | undefined) => (v === undefined || !Number.isFinite(v) ? "–" : localeNumber(Number(v.toPrecision(4)), locale as Locale));
  const unit = (u: string) => unitText(u, locale as Locale);
  const shapeWord = (o: Operand) =>
    o.file ??
    t((o.shape === "tube" && (o.size?.inner_diameter ?? 0) > 0 ? "thought.recipe.shape.tube_hollow" : `thought.recipe.shape.${o.shape}`) as MessageKey);
  const sizeText = (o: Operand) => {
    const s = o.size ?? {};
    if (o.shape === "cad") return `${n((s.x ?? 0) * 1000)} × ${n((s.y ?? 0) * 1000)} × ${n((s.z ?? 0) * 1000)} mm`;
    if (o.shape === "box") return `${n(s.x)} × ${n(s.y)} × ${n(s.z)} ${unit(o.unit)}`;
    if (o.shape === "tube")
      return (s.inner_diameter ?? 0) > 0 ? `⌀ ${n(s.outer_diameter)} / ${n(s.inner_diameter)} × ${n(s.length)} ${unit(o.unit)}` : `⌀ ${n(s.outer_diameter)} × ${n(s.length)} ${unit(o.unit)}`;
    return `⌀ ${n(s.outer_diameter)} ${unit(o.unit)}`;
  };
  const at = (o: Operand) => `${n(o.position.x)} · ${n(o.position.y)} · ${n(o.position.z)} ${unit(o.position.unit)}`;
  return (
    <div className="tc-recipe" role="list" aria-label={t("thought.recipe.label")}>
      {lines(recipe.operands).map((l) => {
        const o = l.piece;
        const count = l.last - l.first + 1;
        const label = count > 1 ? `${l.first + 1}–${l.last + 1}` : `${l.first + 1}`;
        const cut = (o.op ?? recipe.op) === "cut" && o.role === "with";
        const common = recipe.op === "mixed" && o.op === "common";
        return (
          <div key={l.first} className="tc-recipe-line" role="listitem">
            <span className="tc-recipe-no num">{label}</span>
            <span className="tc-recipe-what">
              <span className="tc-recipe-shape">
                {shapeWord(o)}
                {count > 1 ? <span className="num"> ×{count}</span> : null}
                {cut ? <span className="tc-recipe-cut"> · {t("thought.recipe.cut_out")}</span> : null}
                {common ? <span className="tc-recipe-cut"> · {t("thought.recipe.common")}</span> : null}
              </span>
              <span className="num"> {sizeText(o)}</span>
              <FieldSource source={o.sources?.size} />
              <span className="tc-recipe-at">
                {l.gap !== null
                  ? t("thought.recipe.gap", { gap: n(l.gap), unit: unit(o.unit) })
                  : t("thought.recipe.at", { at: at(o) })}
              </span>
              <FieldSource source={o.sources?.position} />
            </span>
          </div>
        );
      })}
      {display ? (
        <div className="tc-recipe-line tc-recipe-op" role="listitem">
          <span className="tc-recipe-no num">=</span>
          <span className="tc-recipe-what">
            <Said t={display} mono={false} />
          </span>
        </div>
      ) : null}
    </div>
  );
}

/** for tests: the grouping alone */
export const recipeLines = (ops: Json) => lines(ops as unknown as Operand[]).map((l) => ({ first: l.first, last: l.last, gap: l.gap }));
