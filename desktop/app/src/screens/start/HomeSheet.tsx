/**
 * Home's sheet ("Cam Dizin"): one sheet of glass with "Continue" (runs and unfinished
 * studies) and "Examples" as rows of text, each with its state at the right, and the plaque
 * that says what the pointed row is. Every word and number comes from a service call.
 *
 *   a finished run    its sentence; its value (in the unit shown) and the verdict in its colour
 *   a live run        its sentence; "running, 12 min" and the five stations (the run's breathes)
 *   a stopped / failed run   its sentence; "stopped" / "did not finish" (no colour) and when
 *   a study           its sentence (else "Untitled study"); where it stopped and the five stations
 *   an example        its title; "n parts"; one that does not run here stays faint and says so
 */
import { forwardRef, useLayoutEffect, useRef } from "react";
import type { Example, RunStatus, Station } from "../../api";
import type { RecentStudy } from "../../app/recent";
import { useSettings } from "../../app/settings";
import { formatValue, ScaleLines, Sparkline, StationDots, type Spark } from "../../components";
import type { MessageKey } from "../../i18n";
import type { Headline } from "./homeData";
import { exampleText } from "../../i18n/examples";

export type Item =
  | { kind: "run"; key: string; run: RunStatus; sentence: string; live: boolean; headline: Headline | null; spark: (Spark & { unit: string | null }) | null; at: number }
  | { kind: "study"; key: string; ref: RecentStudy & { alike: number }; sentence: string; station: Station | null; at: number }
  | { kind: "example"; key: string; ex: Example; check?: Pick<Example, "runs_here" | "kind" | "kind_words" | "switch"> | null };

type T = (k: MessageKey, v?: Record<string, string | number>) => string;

/** an example that will not run on this machine as things are */
export const wontRun = (it: Item) => it.kind === "example" && ["missing", "not_wired", "switch_on"].includes(it.check?.kind ?? "");

/** a value in the unit shown (kelvin read as degrees Celsius, as every card of the app does) */
export function shownValue(h: Headline, locale: string): string {
  if (h.value === null) return "";
  const kelvin = h.unit === "K";
  return `${formatValue(kelvin ? h.value - 273.15 : h.value, locale, 4)}${kelvin ? " °C" : h.unit ? ` ${h.unit}` : ""}`;
}

/** "12 min" in a row; "for 12 minutes" (TR "12 dakikadır") in the plaque */
export function since(iso: string | null | undefined, locale: string, long: boolean): string {
  const t0 = Date.parse(iso ?? "");
  if (!Number.isFinite(t0)) return "";
  const s = Math.max(0, (Date.now() - t0) / 1000);
  const tr = locale === "tr";
  const [n, u] = s < 60 ? [Math.round(s), 0] : s < 3600 ? [Math.round(s / 60), 1] : s < 86400 ? [Math.round(s / 3600), 2] : [Math.round(s / 86400), 3];
  if (!long) return `${n} ${tr ? ["sn", "dk", "sa", "gün"][u] : ["s", "min", "h", "d"][u]}`;
  if (tr) return `${n} ${["saniyedir", "dakikadır", "saattir", "gündür"][u]}`;
  return `for ${n} ${["second", "minute", "hour", "day"][u]}${n === 1 ? "" : "s"}`;
}

/** "yesterday 14:20", "today 09:05", else "28 Nov, 14:20" */
export function clockWhen(iso: string | null | undefined, locale: string, t: T): string {
  const d = new Date(iso ?? "");
  if (!Number.isFinite(d.getTime())) return "";
  const tag = locale === "tr" ? "tr-TR" : "en-GB";
  const hm = new Intl.DateTimeFormat(tag, { hour: "2-digit", minute: "2-digit" }).format(d);
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(new Date()) - day(d)) / 86400000);
  if (diff === 0) return `${t("start.v3.today")} ${hm}`;
  if (diff === 1) return `${t("start.v3.yesterday")} ${hm}`;
  return `${new Intl.DateTimeFormat(tag, { day: "numeric", month: "short" }).format(d)}, ${hm}`;
}

/** "3 hours ago" */
export function agoText(iso: string | null | undefined, locale: string): string {
  const t = Date.parse(iso ?? "");
  if (!Number.isFinite(t)) return "";
  const s = (t - Date.now()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(locale === "tr" ? "tr" : "en", { numeric: "auto" });
  const a = Math.abs(s);
  if (a < 60) return rtf.format(Math.round(s), "second");
  if (a < 3600) return rtf.format(Math.round(s / 60), "minute");
  if (a < 86400) return rtf.format(Math.round(s / 3600), "hour");
  return rtf.format(Math.round(s / 86400), "day");
}

function Meta({ it }: { it: Item }) {
  const { t, locale } = useSettings();
  if (it.kind === "run") {
    const r = it.run;
    if (it.live)
      return (
        <>
          <span>{t("start.v3.running", { d: since(r.started, locale, false) })}</span>
          <StationDots at="run" live />
        </>
      );
    if (r.state === "done") {
      const h = it.headline;
      if (!h || h.value === null) return null;
      return (
        <>
          <span className="num home-row-value">{shownValue(h, locale)}</span>
          {h.passed !== null ? <span className={h.passed ? "is-pass" : "is-fail"}>{t(h.passed ? "start.home.pass" : "start.home.fail")}</span> : null}
        </>
      );
    }
    const word = r.state === "failed" ? "start.v3.failed" : r.state === "cancelled" ? "start.v3.stopped" : "start.v3.interrupted";
    return (
      <>
        <span>{t(word as MessageKey)}</span>
        <span>{agoText(r.finished ?? r.heartbeat ?? r.started, locale)}</span>
      </>
    );
  }
  if (it.kind === "study")
    return (
      <>
        {it.ref.alike > 1 ? <span>{t("start.v3.alike", { n: it.ref.alike })}</span> : null}
        {it.station ? <span>{t(`start.v3.at.${it.station}` as MessageKey)}</span> : null}
        <StationDots at={it.station} />
      </>
    );
  if (wontRun(it)) return <span>{t("start.v3.wont")}</span>;
  return <span>{it.ex.bodies === 1 ? t("start.examples.parts.one") : t("start.examples.parts", { n: it.ex.bodies })}</span>;
}

interface RowProps {
  it: Item;
  on: boolean;
  digit: number | null;
  showEnter: boolean;
  onPoint: () => void;
  onOpen: () => void;
  /** the row's sentence does not fit: the plaque says it whole */
  onCut: (cut: boolean) => void;
}

export const Row = forwardRef<HTMLButtonElement, RowProps>(function Row({ it, on, digit, showEnter, onPoint, onOpen, onCut }, ref) {
  const name = useRef<HTMLSpanElement>(null);
  const { t, locale } = useSettings();
  const title = it.kind === "example" ? exampleText(it.ex, locale).title : it.sentence;
  useLayoutEffect(() => {
    const el = name.current;
    if (el) onCut(el.scrollWidth > el.clientWidth + 1);
  });
  return (
    <button
      ref={ref}
      type="button"
      className={`home-row ${on ? "is-on" : ""} ${wontRun(it) ? "is-faint" : ""}`}
      data-key={it.key}
      data-digit={digit ?? undefined}
      aria-current={on || undefined}
      onPointerEnter={onPoint}
      onFocus={onPoint}
      onClick={onOpen}
      title={it.kind === "run" ? it.run.folder : it.kind === "study" ? it.ref.path : it.ex.path}
    >
      <span ref={name} className="home-row-name">
        {title || t("start.v3.untitled")}
      </span>
      <span className="home-row-meta">
        <Meta it={it} />
        {showEnter && on ? <kbd className="home-row-enter">Enter</kbd> : null}
      </span>
    </button>
  );
});

/* ------------------------------------------------------------ the plaque */

export interface PlaqueData {
  kind: string;
  parts: number | null;
  /** the whole sentence, when the row had to cut it */
  sentence: string | null;
  line: string;
  /** a finished run's result: its value, its scale, its course */
  result: { value: string; title: string; min: string; max: string; unit: string; spark: Spark | null } | null;
  primary: { label: string; act: () => void };
  second: { label: string; act: () => void } | null;
}

export function Plaque({ p }: { p: PlaqueData }) {
  const { t } = useSettings();
  return (
    <aside className="home-plaque glass glass-plaque" aria-label={p.kind}>
      <p className="home-plaque-kind">
        <span>{p.kind}</span>
        {p.parts !== null ? <span className="num">{p.parts === 1 ? t("start.examples.parts.one") : t("start.examples.parts", { n: p.parts })}</span> : null}
      </p>
      {p.sentence ? <p className="home-plaque-line is-whole">{p.sentence}</p> : null}
      {p.line ? <p className={`home-plaque-line ${p.sentence ? "is-second" : ""}`}>{p.line}</p> : null}
      {p.result ? (
        <>
          <p className="home-plaque-res">
            <span className="num home-plaque-value">{p.result.value}</span>
            <ScaleLines title="" min={p.result.min} max={p.result.max} unit={p.result.unit} />
          </p>
          {p.result.spark ? <Sparkline spark={p.result.spark} width={300} height={44} fill limitColour="rgba(248,113,113,0.45)" /> : null}
        </>
      ) : null}
      <p className="home-plaque-go">
        <button type="button" className="home-q" onClick={p.primary.act}>
          {p.primary.label}
          <kbd>Enter</kbd>
        </button>
        {p.second ? (
          <button type="button" className="home-q is-second" onClick={p.second.act}>
            {p.second.label}
          </button>
        ) : null}
      </p>
    </aside>
  );
}

