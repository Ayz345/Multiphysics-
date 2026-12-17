import { forwardRef, type KeyboardEvent, type FocusEvent } from "react";
import { parseNumberWithUnit, type ParsedValue } from "../system/units";

interface Props {
  id: string;
  label: string;
  /** raw text as typed */
  text: string;
  /** the unit in force (the card's unit unless the text names one) */
  unit: string;
  units: readonly string[];
  onText(text: string, parsed: ParsedValue): void;
  hint?: string | null;
  error?: string | null;
  autoFocus?: boolean;
  onKeyDown?(e: KeyboardEvent<HTMLInputElement>): void;
  onFocus?(e: FocusEvent<HTMLInputElement>): void;
  onBlur?(e: FocusEvent<HTMLInputElement>): void;
  size?: "m" | "l";
}

/**
 * A number with its unit: the number prominent (mono, tabular), the unit muted.
 * Accepts a typed unit ("800 C", "12,5 cm"); the parent decides what to do with it.
 */
export const NumberUnitInput = forwardRef<HTMLInputElement, Props>(function NumberUnitInput(
  { id, label, text, unit, units, onText, hint, error, autoFocus, onKeyDown, onFocus, onBlur, size = "m" },
  ref,
) {
  const parsed = parseNumberWithUnit(text, units);
  const shownUnit = parsed.unit ?? unit;
  return (
    <div className={`nu-field nu-${size} ${error ? "has-error" : ""}`}>
      <label className="nu-label" htmlFor={id}>
        {label}
      </label>
      <div className="nu-box">
        <input
          ref={ref}
          id={id}
          className="nu-input num"
          inputMode="decimal"
          spellCheck={false}
          autoComplete="off"
          value={text}
          autoFocus={autoFocus}
          aria-invalid={!!error || undefined}
          aria-describedby={error || hint ? `${id}-note` : undefined}
          onChange={(e) => onText(e.target.value, parseNumberWithUnit(e.target.value, units))}
          onKeyDown={onKeyDown}
          onFocus={onFocus}
          onBlur={onBlur}
        />
        <span className="nu-unit" aria-label={shownUnit}>
          {shownUnit}
        </span>
      </div>
      {error || hint ? (
      <p id={`${id}-note`} className={error ? "refusal" : "nu-hint"} role={error ? "alert" : undefined}>
        {error ?? hint}
      </p>
      ) : null}
    </div>
  );
});

interface UnitSwitchProps {
  units: readonly string[];
  value: string;
  onChange(u: string): void;
  label: string;
}

/** Small segmented unit control (mm · cm · m) shared by a card's fields. */
export function UnitSwitch({ units, value, onChange, label }: UnitSwitchProps) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {units.map((u) => (
        <button key={u} type="button" role="radio" aria-checked={u === value} className={`seg ${u === value ? "is-on" : ""}`} onClick={() => onChange(u)}>
          {u}
        </button>
      ))}
    </div>
  );
}
