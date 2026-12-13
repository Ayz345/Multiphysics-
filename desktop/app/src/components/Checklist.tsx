/** Several of a list (A4.fixed, B2.where): check rows, digit keys toggle. */
import type { ReactNode } from "react";

export interface CheckItem {
  id: string;
  label: ReactNode;
  hint?: ReactNode;
  disabled?: boolean;
}

interface Props {
  label: string;
  items: CheckItem[];
  value: string[];
  onChange(v: string[]): void;
  /** an extra first row meaning "none of them" (value []) */
  noneLabel?: ReactNode;
}

export function Checklist({ label, items, value, onChange, noneLabel }: Props) {
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  const rows = noneLabel ? [{ id: "__none", label: noneLabel } as CheckItem, ...items] : items;
  return (
    <div className="checklist" role="group" aria-label={label}>
      {rows.map((it, i) => {
        const on = it.id === "__none" ? value.length === 0 : value.includes(it.id);
        return (
          <button
            key={it.id}
            type="button"
            role="checkbox"
            aria-checked={on}
            aria-disabled={it.disabled || undefined}
            className={`check-row ${on ? "is-on" : ""} ${it.disabled ? "is-disabled" : ""}`}
            onClick={() => !it.disabled && (it.id === "__none" ? onChange([]) : toggle(it.id))}
            data-index={i + 1}
          >
            <span className="check-box" aria-hidden="true">
              <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.6">
                <path d="M2 5.2 L4.2 7.4 L8 2.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
            <span className="option-text">
              <span className="option-label">{it.label}</span>
              {it.hint ? <span className="option-hint">{it.hint}</span> : null}
            </span>
            <kbd className="option-key" aria-hidden="true">
              {i + 1}
            </kbd>
          </button>
        );
      })}
    </div>
  );
}

/** digit n toggles row n (call from useDigits) */
export function toggleByDigit(n: number, items: CheckItem[], value: string[], onChange: (v: string[]) => void, hasNone: boolean) {
  if (hasNone && n === 1) return onChange([]);
  const it = items[n - (hasNone ? 2 : 1)];
  if (!it || it.disabled) return;
  onChange(value.includes(it.id) ? value.filter((x) => x !== it.id) : [...value, it.id]);
}
