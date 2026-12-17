/**
 * A duration: one number and its unit, with the same time read back in full
 * ("1 262 400 000 s = 40 years") and preset chips.
 */
import { useEffect, useState } from "react";
import { useSettings } from "../app/settings";
import type { MessageKey } from "../i18n";
import { parseNumberWithUnit } from "../system/units";

export type TimeUnit = "s" | "min" | "h" | "day" | "year";
export const SECONDS: Record<TimeUnit, number> = { s: 1, min: 60, h: 3600, day: 86400, year: 365.25 * 86400 };

export interface DurationValue {
  value: number | null;
  unit: TimeUnit;
}

interface Props {
  id: string;
  label: string;
  value: DurationValue;
  units?: readonly TimeUnit[];
  presets?: { value: number; unit: TimeUnit }[];
  onChange(v: DurationValue): void;
  error?: string | null;
  autoFocus?: boolean;
}

const DEFAULT_PRESETS: { value: number; unit: TimeUnit }[] = [
  { value: 1, unit: "min" },
  { value: 1, unit: "h" },
  { value: 1, unit: "day" },
  { value: 1, unit: "year" },
  { value: 40, unit: "year" },
];

const ALIASES: Record<string, TimeUnit> = { s: "s", sn: "s", sec: "s", min: "min", dk: "min", h: "h", sa: "h", saat: "h", d: "day", day: "day", days: "day", gün: "day", gun: "day", y: "year", yr: "year", year: "year", years: "year", yıl: "year", yil: "year" };

/** "40 years" — the largest unit the time fills at least once */
export function readDuration(seconds: number, t: (k: MessageKey, v?: Record<string, string | number>) => string, locale: string): string {
  const order: TimeUnit[] = ["year", "day", "h", "min", "s"];
  const u = order.find((x) => seconds >= SECONDS[x]) ?? "s";
  const n = seconds / SECONDS[u];
  if (Math.abs(n - 1) < 1e-9) return t(`duration.one.${u}` as MessageKey);
  const nf = new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: 4 });
  return `${nf.format(n)} ${t(`duration.word.${u}` as MessageKey)}`;
}

export function groupDigits(n: number, locale: string): string {
  return new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumFractionDigits: 3 }).format(n).replace(/[,.](?=\d{3}(\D|$))/g, " ");
}

export function DurationInput({ id, label, value, units = ["s", "min", "h", "day", "year"], presets = DEFAULT_PRESETS, onChange, error, autoFocus }: Props) {
  const { t, locale } = useSettings();
  const seconds = value.value !== null ? value.value * SECONDS[value.unit] : null;
  const [text, setRaw] = useState(value.value === null ? "" : String(value.value));
  // a preset or the parent changed the value: show it
  useEffect(() => {
    const p = parseNumberWithUnit(text, []);
    if (p.value !== value.value) setRaw(value.value === null ? "" : String(value.value));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value.value]);
  const setText = (raw: string) => {
    setRaw(raw);
    const p = parseNumberWithUnit(raw, []);
    const typedUnit = p.unknownUnit ? ALIASES[p.unknownUnit.toLowerCase()] : undefined;
    onChange({ value: p.value, unit: typedUnit && units.includes(typedUnit) ? typedUnit : value.unit });
  };
  return (
    <div className={`duration ${error ? "has-error" : ""}`}>
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <div className="duration-row">
        <div className="nu-box duration-box">
          <input
            id={id}
            className="nu-input num"
            inputMode="decimal"
            autoComplete="off"
            spellCheck={false}
            autoFocus={autoFocus}
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-describedby={`${id}-reads`}
          />
        </div>
        <div className="segmented" role="radiogroup" aria-label={label}>
          {units.map((u) => (
            <button key={u} type="button" role="radio" aria-checked={u === value.unit} className={`seg ${u === value.unit ? "is-on" : ""}`} onClick={() => onChange({ ...value, unit: u })}>
              {t(`duration.unit.${u}` as MessageKey)}
            </button>
          ))}
        </div>
      </div>
      <p id={`${id}-reads`} className={error ? "refusal" : "duration-reads num"} role={error ? "alert" : undefined}>
        {error ?? (seconds !== null ? t("duration.reads", { seconds: groupDigits(seconds, locale), reading: readDuration(seconds, t, locale) }) : " ")}
      </p>
      <div className="preset-chips">
        {presets.map((p) => {
          const on = value.value === p.value && value.unit === p.unit;
          return (
            <button key={`${p.value}${p.unit}`} type="button" className={`chip chip-preset ${on ? "is-active" : ""}`} onClick={() => onChange(p)}>
              {readDuration(p.value * SECONDS[p.unit], t, locale)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
