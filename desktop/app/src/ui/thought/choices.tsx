/**
 * Choices that stand in the open row: the segment, the shape tiles, the face list and the
 * method list. Each is a radio group: one Tab stop, the arrows move and choose (as the native
 * radio does), Home / End go to the ends.
 */
import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { useFieldLabel } from "./fields";

/** the index the arrows lead to in a grid of `cols` columns, or null for another key */
function step(e: KeyboardEvent, i: number, n: number, cols: number): number | null {
  switch (e.key) {
    case "ArrowRight":
      return (i + 1) % n;
    case "ArrowLeft":
      return (i - 1 + n) % n;
    case "ArrowDown":
      return cols > 1 ? Math.min(n - 1, i + cols) : (i + 1) % n;
    case "ArrowUp":
      return cols > 1 ? Math.max(0, i - cols) : (i - 1 + n) % n;
    case "Home":
      return 0;
    case "End":
      return n - 1;
    default:
      return null;
  }
}

/** a radio group's keys: choose and focus the next item */
function useRadio<T extends string>(ids: readonly T[], value: T | null, onChange: (id: T) => void, cols = 1) {
  const ref = useRef<HTMLDivElement>(null);
  const at = Math.max(0, ids.indexOf(value as T));
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const j = step(e, at, ids.length, cols);
    if (j === null) return;
    e.preventDefault();
    onChange(ids[j]);
    ref.current?.querySelectorAll<HTMLElement>("[role=radio]")[j]?.focus();
  };
  const tabIndex = (i: number) => (i === at ? 0 : -1);
  return { ref, onKeyDown, tabIndex };
}

interface GroupLabel {
  /** an accessible name outside a Field */
  label?: string;
}

/* ---------------------------------------------------------------- the segment */

export interface SegOption<T extends string> {
  id: T;
  label: ReactNode;
}

/** The 2-5 choice segment (units, a schedule's form, a limit's sense, a question's kind). */
export function Segmented<T extends string>({ options, value, onChange, label }: GroupLabel & { options: readonly SegOption<T>[]; value: T | null; onChange(id: NoInfer<T>): void }) {
  const labelId = useFieldLabel();
  const r = useRadio(
    options.map((o) => o.id),
    value,
    onChange,
  );
  return (
    <div ref={r.ref} className="tc-seg" role="radiogroup" aria-label={label} aria-labelledby={label ? undefined : (labelId ?? undefined)} onKeyDown={r.onKeyDown}>
      {options.map((o, i) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} tabIndex={r.tabIndex(i)} className={`tc-seg-item ${o.id === value ? "is-on" : ""}`} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- the shape tiles */

export type TileShape = "box" | "cylinder" | "sphere" | "layered";

/** the line drawings of sistem.html (30 × 30) */
export function TileDrawing({ shape }: { shape: TileShape }) {
  return (
    <svg viewBox="0 0 30 30" aria-hidden="true">
      {shape === "box" ? <path d="M4 10l11-5 11 5v11l-11 5-11-5z M4 10l11 5 11-5 M15 15v11" /> : null}
      {shape === "cylinder" ? (
        <>
          <ellipse cx="15" cy="8" rx="9" ry="3.5" />
          <path d="M6 8v14c0 2 4 3.5 9 3.5s9-1.5 9-3.5V8" />
        </>
      ) : null}
      {shape === "sphere" ? (
        <>
          <circle cx="15" cy="15" r="10" />
          <ellipse cx="15" cy="15" rx="10" ry="3.6" />
        </>
      ) : null}
      {shape === "layered" ? (
        <>
          <circle cx="15" cy="15" r="10" />
          <circle cx="15" cy="15" r="6.5" />
          <circle cx="15" cy="15" r="3" />
        </>
      ) : null}
    </svg>
  );
}

export interface TileItem<T extends string> {
  id: T;
  label: ReactNode;
  shape: TileShape;
  /** a faint second line */
  detail?: ReactNode;
}

/** The four shape tiles, each with its line drawing. */
export function Tiles<T extends string>({ items, value, onChange, label }: GroupLabel & { items: readonly TileItem<T>[]; value: T | null; onChange(id: NoInfer<T>): void }) {
  const labelId = useFieldLabel();
  const r = useRadio(
    items.map((o) => o.id),
    value,
    onChange,
  );
  return (
    <div ref={r.ref} className="tc-tiles" role="radiogroup" aria-label={label} aria-labelledby={label ? undefined : (labelId ?? undefined)} onKeyDown={r.onKeyDown}>
      {items.map((o, i) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} tabIndex={r.tabIndex(i)} className={`tc-tile ${o.id === value ? "is-on" : ""}`} onClick={() => onChange(o.id)}>
          <TileDrawing shape={o.shape} />
          <span>
            {o.label}
            {o.detail ? (
              <>
                <br />
                <small>{o.detail}</small>
              </>
            ) : null}
          </span>
        </button>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- the face list */

export interface GridItem<T extends string> {
  id: T;
  label: ReactNode;
}

/** A list of short choices in columns (a part's faces: three columns). */
export function ChoiceGrid<T extends string>({ items, value, onChange, columns = 3, label }: GroupLabel & { items: readonly GridItem<T>[]; value: T | null; onChange(id: NoInfer<T>): void; columns?: number }) {
  const labelId = useFieldLabel();
  const r = useRadio(
    items.map((o) => o.id),
    value,
    onChange,
    columns,
  );
  return (
    <div
      ref={r.ref}
      className="tc-grid"
      style={{ ["--tc-cols" as string]: columns }}
      role="radiogroup"
      aria-label={label}
      aria-labelledby={label ? undefined : (labelId ?? undefined)}
      onKeyDown={r.onKeyDown}
    >
      {items.map((o, i) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} tabIndex={r.tabIndex(i)} className={`tc-grid-item ${o.id === value ? "is-on" : ""}`} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- the method list */

export interface MethodItem<T extends string> {
  id: T;
  /** plain words: "Solve through the thickness" */
  title: ReactNode;
  /** what it does, with the real solver's name */
  detail?: ReactNode;
  /** the faint mono words at the right: "study · seconds" */
  meta?: ReactNode;
}

/** A column of rich choices (how a physics is solved): title, plain words, cost at the right. */
export function MethodList<T extends string>({ items, value, onChange, label }: GroupLabel & { items: readonly MethodItem<T>[]; value: T | null; onChange(id: NoInfer<T>): void }) {
  const labelId = useFieldLabel();
  const r = useRadio(
    items.map((o) => o.id),
    value,
    onChange,
  );
  return (
    <div ref={r.ref} className="tc-methods" role="radiogroup" aria-label={label} aria-labelledby={label ? undefined : (labelId ?? undefined)} onKeyDown={r.onKeyDown}>
      {items.map((o, i) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} tabIndex={r.tabIndex(i)} className={`tc-method ${o.id === value ? "is-on" : ""}`} onClick={() => onChange(o.id)}>
          <span className="tc-method-text">
            <span className="tc-method-title">{o.title}</span>
            {o.detail ? <span className="tc-method-detail">{o.detail}</span> : null}
          </span>
          {o.meta ? <span className="tc-method-meta">{o.meta}</span> : null}
        </button>
      ))}
    </div>
  );
}
