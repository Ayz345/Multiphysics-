/**
 * A number as these screens say it: rounded to what it supports, a
 * temperature in °C with its K beside (small), ±1σ where the run carries
 * noise, and on hover where it came from and its every digit.
 */
import { useSettings } from "../../app/settings";
import { Readout } from "../../components";
import { exact, shown } from "./format";

interface Props {
  v: number;
  unit: string | null | undefined;
  sigma?: number | null;
  prov: { source: string; detail?: string };
  size?: "s" | "m" | "l";
}

export function Value({ v, unit, sigma, prov, size = "s" }: Props) {
  const { t, locale } = useSettings();
  const s = shown(v, unit, locale, t("explore.unit.none"), sigma);
  const every = t("explore.exact", { v: exact(v, locale), unit: unit ?? "" }).trim();
  return (
    <span className="ex-value">
      <Readout value={s.v} unit={s.unit} sigma={sigma ?? null} digits={s.digits} size={size} provenance={{ source: prov.source, detail: [prov.detail, every].filter(Boolean).join(" · ") }} />
      {s.alt ? <span className="ex-alt num">{s.alt}</span> : null}
    </span>
  );
}
