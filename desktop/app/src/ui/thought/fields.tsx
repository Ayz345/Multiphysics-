/**
 * Fields inside an open row: a wrap-row of fields, one field (label over its control), the
 * number box (number + unit, mono digits) and the text box.
 *
 * NumberBox reads what is typed with the app's one parser (system/units.ts parseNumberWithUnit,
 * as NumberUnitInput does): "12,5 cm" gives {value: 12.5, unit: "cm"} when "cm" is in `units`;
 * the screen decides what a typed unit does (switch the row's unit, convert, refuse).
 */
import { createContext, forwardRef, useContext, useId, useRef, type CSSProperties, type FocusEvent, type KeyboardEvent, type ReactNode } from "react";
import { parseNumberWithUnit, type ParsedValue } from "../../system/units";

const FieldCtx = createContext<string | null>(null);

/** the id of the label of the Field around a control, for aria-labelledby */
export const useFieldLabel = () => useContext(FieldCtx);

interface LineProps {
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}

/** A wrap-row of fields, aligned on their bottoms (boxes and pills line up whatever their labels). */
export function FieldLine({ className = "", style, children }: LineProps) {
  return (
    <div className={`tc-line ${className}`} style={style}>
      {children}
    </div>
  );
}

interface FieldProps {
  /** the small grey label over the control; "" keeps the line's alignment with no words */
  label: ReactNode;
  /** take the rest of the line (a text box, a wide choice) */
  grow?: boolean;
  /** the whole line */
  full?: boolean;
  /** the field's id, as data-field (a screen focuses or describes a field by it) */
  fieldId?: string;
  className?: string;
  children: ReactNode;
}

/** A label over its control. A click on the label focuses the control. */
export function Field({ label, grow, full, fieldId, className = "", children }: FieldProps) {
  const id = useId();
  const ref = useRef<HTMLDivElement>(null);
  const focusFirst = () => ref.current?.querySelector<HTMLElement>("input, button, [tabindex]:not([tabindex='-1'])")?.focus();
  return (
    <FieldCtx.Provider value={id}>
      <div ref={ref} className={`tc-field ${grow ? "is-grow" : ""} ${full ? "is-full" : ""} ${className}`} data-field={fieldId}>
        <span id={id} className="tc-field-label" onClick={focusFirst}>
          {label === "" ? " " : label}
        </span>
        {children}
      </div>
    </FieldCtx.Provider>
  );
}

/** Words at the right end of a FieldLine ("14 more settings" as an InfoLink). */
export function LineEnd({ children }: { children: ReactNode }) {
  return <span className="tc-line-end">{children}</span>;
}

/** The "×" between the boxes of a size (10 × 10 × 10). */
export function Times() {
  return (
    <span className="tc-times" aria-hidden="true">
      ×
    </span>
  );
}

/** a click on the box's padding or its unit lands in the input */
const toInput = (e: React.MouseEvent<HTMLElement>) => {
  const input = e.currentTarget.querySelector("input");
  if (input && e.target !== input) {
    e.preventDefault();
    input.focus();
  }
};

export interface NumberBoxProps {
  /** the text as typed ("12,5", "800 C") */
  value: string;
  onText(text: string, parsed: ParsedValue): void;
  /** the unit shown after the number (the row's unit, unless the text names another of `units`) */
  unit?: string;
  /** units the person may type after the number; default [unit] */
  units?: readonly string[];
  /** the narrow box (a count, a short duration) */
  short?: boolean;
  invalid?: boolean;
  /** an accessible name when the box is not inside a Field (e.g. the 2nd and 3rd size) */
  label?: string;
  id?: string;
  autoFocus?: boolean;
  placeholder?: string;
  onKeyDown?(e: KeyboardEvent<HTMLInputElement>): void;
  onFocus?(e: FocusEvent<HTMLInputElement>): void;
  onBlur?(e: FocusEvent<HTMLInputElement>): void;
}

/** A number with its unit: mono, tabular digits, the unit muted; the ring of the mockup on focus. */
export const NumberBox = forwardRef<HTMLInputElement, NumberBoxProps>(function NumberBox(
  { value, onText, unit, units, short, invalid, label, id, autoFocus, placeholder, onKeyDown, onFocus, onBlur },
  ref,
) {
  const labelId = useFieldLabel();
  const allowed = units ?? (unit ? [unit] : []);
  const shownUnit = parseNumberWithUnit(value, allowed).unit ?? unit;
  // mono digits: one ch per character, so the box hugs its number as the mockup's does
  const width = `calc(${Math.max(1, (value || placeholder || "").length)}ch + 1px)`;
  return (
    <span className={`tc-box tc-box--num ${short ? "tc-box--short" : ""} ${invalid ? "is-invalid" : ""}`} onMouseDown={toInput}>
      <input
        ref={ref}
        id={id}
        inputMode="decimal"
        spellCheck={false}
        autoComplete="off"
        value={value}
        placeholder={placeholder}
        autoFocus={autoFocus}
        aria-label={label}
        aria-labelledby={label ? undefined : (labelId ?? undefined)}
        aria-invalid={invalid || undefined}
        style={{ width }}
        onChange={(e) => onText(e.target.value, parseNumberWithUnit(e.target.value, allowed))}
        onKeyDown={onKeyDown}
        onFocus={onFocus}
        onBlur={onBlur}
      />
      {shownUnit ? <em className="tc-box-unit">{shownUnit}</em> : null}
    </span>
  );
});

export interface TextBoxProps {
  value: string;
  onChange(text: string): void;
  placeholder?: string;
  /** faint words at the box's right end ("optional") */
  trailing?: ReactNode;
  label?: string;
  id?: string;
  autoFocus?: boolean;
  readOnly?: boolean;
  onKeyDown?(e: KeyboardEvent<HTMLInputElement>): void;
  onFocus?(e: FocusEvent<HTMLInputElement>): void;
  onBlur?(e: FocusEvent<HTMLInputElement>): void;
  /** a datalist's id: its options offered as the box is typed in (a recipe's substances) */
  list?: string;
}

/** A line of text in a box (a material, the question's sentence). Fills its Field. */
export const TextBox = forwardRef<HTMLInputElement, TextBoxProps>(function TextBox(
  { value, onChange, placeholder, trailing, label, id, autoFocus, readOnly, onKeyDown, onFocus, onBlur, list },
  ref,
) {
  const labelId = useFieldLabel();
  return (
    <span className="tc-box tc-box--text" onMouseDown={toInput}>
      <input
        ref={ref}
        id={id}
        type="text"
        spellCheck={false}
        autoComplete="off"
        value={value}
        placeholder={placeholder}
        autoFocus={autoFocus}
        readOnly={readOnly}
        list={list}
        aria-label={label}
        aria-labelledby={label ? undefined : (labelId ?? undefined)}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        onFocus={onFocus}
        onBlur={onBlur}
      />
      {trailing ? <em className="tc-box-unit">{trailing}</em> : null}
    </span>
  );
});
