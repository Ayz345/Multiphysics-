/** The part screen's small fields: a number typed in place, a step's name, a labelled box, a segmented choice. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useSettings } from "../../app/settings";
import { localeNumber } from "../../i18n/text";
import { parseNumberWithUnit } from "../../system/units";

/* ---------------------------------------------------------------- a number typed in place */

export function Num({ value, onCommit, label }: { value: number; onCommit(v: number): void; label: string }) {
  const { locale } = useSettings();
  const shown = localeNumber(Number(value.toFixed(4)), locale);
  const [text, setText] = useState(shown);
  const escaped = useRef(false);
  useEffect(() => setText(shown), [shown]);
  const send = () => {
    if (escaped.current) {
      escaped.current = false;
      return setText(shown);
    }
    if (text === shown) return;
    const v = parseNumberWithUnit(text, []).value;
    if (v === null) setText(shown);
    else onCommit(v);
  };
  return (
    <input
      className="num"
      inputMode="decimal"
      aria-label={label}
      value={text}
      onFocus={(e) => e.currentTarget.select()}
      onChange={(e) => setText(e.target.value)}
      onBlur={send}
      onKeyDown={(e) => {
        if (e.key !== "Enter" && e.key !== "Escape") return;
        // the number is the field's: Enter never reaches the shell, Escape takes the typing back
        e.preventDefault();
        e.stopPropagation();
        escaped.current = e.key === "Escape";
        e.currentTarget.blur();
      }}
    />
  );
}

export function StepName({ name, label, onCommit }: { name: string; label: string; onCommit(v: string): void }) {
  const [text, setText] = useState(name);
  const escaped = useRef(false);
  useEffect(() => setText(name), [name]);
  return (
    <input
      aria-label={label}
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => {
        if (escaped.current || !text.trim()) setText(name);
        else if (text.trim() !== name) onCommit(text.trim());
        escaped.current = false;
      }}
      onKeyDown={(e) => {
        if (e.key !== "Enter" && e.key !== "Escape") return;
        e.preventDefault();
        e.stopPropagation();
        escaped.current = e.key === "Escape";
        e.currentTarget.blur();
      }}
    />
  );
}

export function Box({ name, unit, children }: { name?: string; unit?: string; children: ReactNode }) {
  return (
    <label className="ps-box">
      {name ? <b>{name}</b> : null}
      {children}
      {unit ? <em>{unit}</em> : null}
    </label>
  );
}

export function Seg<T extends string>({ options, value, onPick, data }: { options: { id: T; label: string }[]; value: T | null; onPick(v: T): void; data?: string }) {
  return (
    <span className="ps-seg" data-seg={data}>
      {options.map((o) => (
        <button key={o.id} type="button" data-id={o.id} aria-pressed={value === o.id} className={value === o.id ? "is-on" : ""} onClick={() => onPick(o.id)}>
          {o.label}
        </button>
      ))}
    </span>
  );
}
