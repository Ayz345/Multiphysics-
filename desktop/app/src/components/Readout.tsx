/**
 * A number as the app says numbers: the figure prominent (mono, tabular), its
 * unit muted, ±1σ beside it when known, and where it came from on hover/focus.
 */
import { useId, useState } from "react";
import { useSettings } from "../app/settings";

interface Props {
  value: number | null;
  unit?: string;
  sigma?: number | null;
  /** where the number came from: a source word and a detail line */
  provenance?: { source: string; detail?: string } | null;
  size?: "s" | "m" | "l";
  digits?: number;
}

export function formatValue(n: number, locale: string, digits = 4): string {
  if (!Number.isFinite(n)) return "–";
  const a = Math.abs(n);
  if (a !== 0 && (a >= 1e7 || a < 1e-3)) {
    const [m, e] = n.toExponential(Math.max(0, digits - 1)).split("e");
    const sup = String(Number(e)).replace(/[-0-9]/g, (ch) => "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"[ch === "-" ? 0 : Number(ch) + 1]);
    return `${new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: digits }).format(Number(m))} × 10${sup}`;
  }
  return new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: digits }).format(n);
}

export function Readout({ value, unit, sigma, provenance, size = "m", digits = 4 }: Props) {
  const { t, locale } = useSettings();
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span
      className={`readout readout-${size}`}
      tabIndex={provenance ? 0 : undefined}
      aria-describedby={provenance ? id : undefined}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      <span className="readout-n num">{value === null ? "–" : formatValue(value, locale, digits)}</span>
      {unit ? <span className="readout-u">{unit}</span> : null}
      {sigma ? (
        <span className="readout-s num" title={t("readout.sigma")}>
          ±{formatValue(sigma, locale, 2)}
        </span>
      ) : null}
      {provenance ? (
        <span id={id} role="tooltip" className={`readout-tip ${open ? "is-open" : ""}`}>
          <span className="readout-tip-k">{t("readout.from")}</span> {provenance.source}
          {provenance.detail ? <span className="readout-tip-d">{provenance.detail}</span> : null}
        </span>
      ) : null}
    </span>
  );
}
