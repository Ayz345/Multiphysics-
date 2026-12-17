/**
 * The right column: the chosen outputs, in the order chosen. Signals sharing a
 * unit are overlaid (unless overlay is off), others stacked; a profile shows its
 * steps and carpet; a field on a mesh shows its card. Each chart reads its
 * value at the clock off the nearest sample the service sent - the number
 * shown is that sample, with its own time. Temperatures are drawn in °C.
 */
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { useSettings } from "../../app/settings";
import { Switch } from "../../components";
import { extremes, nearestIndex, sigmaOf, useSeries, type FieldInfo, type RunData, type SeriesData, type SignalInfo } from "./data";
import { FieldCard } from "./FieldCard";
import { digitsFor, shownUnit, toShown } from "./format";
import { ProfileView } from "./ProfileView";
import type { Say } from "./say";
import { TraceChart, TONES, type TraceLine } from "./TraceChart";
import { Value } from "./Value";
import type { Clock } from "./clock";

interface Props {
  run: RunData;
  clock: Clock;
  chosen: string[];
  overlay: boolean;
  onOverlay(v: boolean): void;
  say: Say;
  /** back to the run's contents */
  onContents?: () => void;
}

type View =
  | { kind: "chart"; key: string; unit: string | null; names: string[] }
  | { kind: "withheld"; key: string; sig: SignalInfo }
  | { kind: "profile"; key: string; field: FieldInfo }
  | { kind: "mesh"; key: string; field: FieldInfo };

export function TracePanel({ run, clock, chosen, overlay, onOverlay, say, onContents }: Props) {
  const { t, tx } = useSettings();
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const byName = useMemo(() => new Map(run.signals.map((s) => [s.name, s])), [run.signals]);
  const fieldBy = useMemo(() => new Map(run.fields.map((f) => [f.name, f])), [run.fields]);

  const views = useMemo<View[]>(() => {
    const out: View[] = [];
    const unitChart = new Map<string, View & { kind: "chart" }>();
    for (const name of chosen) {
      const f = fieldBy.get(name);
      const s = byName.get(name);
      if (f && f.on === "profile" && f.rank === "profile") out.push({ kind: "profile", key: name, field: f });
      else if (f && f.on === "mesh") out.push({ kind: "mesh", key: name, field: f });
      else if (s && s.recorded === false) out.push({ kind: "withheld", key: name, sig: s });
      else if (s) {
        const unit = say.unit(s);
        const existing = overlay && unit ? unitChart.get(unit) : undefined;
        if (existing) existing.names.push(name);
        else {
          const v: View & { kind: "chart" } = { kind: "chart", key: name, unit, names: [name] };
          if (unit) unitChart.set(unit, v);
          out.push(v);
        }
      }
    }
    return out;
  }, [chosen, overlay, byName, fieldBy, say]);

  // the service thins long series to the width we draw: ask for the plot's pixel width
  const plotW = Math.max(0, Math.round((size.w - 72) / 10) * 10);
  const seriesNames = views.flatMap((v) => (v.kind === "chart" ? v.names : []));
  const got = useSeries(run.folder, seriesNames, plotW);

  const charts = views.filter((v) => v.kind === "chart").length;
  const fixed = views.reduce((a, v) => a + (v.kind === "chart" ? 34 + 24 * v.names.length : v.kind === "profile" ? 250 : v.kind === "mesh" ? 300 : 70), 0);
  const chartH = charts ? Math.max(120, Math.min(340, Math.floor((size.h - 54 - fixed) / charts))) : 0;

  const goalOf = (name: string) => run.open.goals.find((g) => g.bodies.some((b) => b.signal === name));
  const crossings = run.open.goals.flatMap((g) => (g.crossing && "at_s" in g.crossing ? [{ t: g.crossing.at_s, label: g.crossing.body }] : []));

  return (
    <div className="ex-panel" ref={box}>
      <header className="ex-panel-head">
        <span className="ex-panel-title">{t("explore.traces")}</span>
        {onContents ? (
          <button type="button" className="btn btn-quiet ex-to-all" onClick={onContents}>
            {t("explore.all.open")}
          </button>
        ) : null}
        <Switch id="ex-overlay" checked={overlay} onChange={onOverlay} label={t("explore.overlay")} />
      </header>
      <div className="ex-panel-scroll">
        {!views.length ? <p className="ex-quiet ex-pad">{t("explore.choose")}</p> : null}
        {views.map((v) => {
          if (v.kind === "withheld")
            return (
              <section key={v.key} className="ex-view ex-withheld" data-withheld={v.sig.name}>
                <header className="ex-view-head">
                  <span className="ex-view-title">{say.words(v.sig)}</span>
                  <span className="ex-flag ex-flag-warn">{t("explore.flag.withheld")}</span>
                </header>
                <p className="ex-said">{t("explore.withheld.said", { why: tx(v.sig.withheld) })}</p>
              </section>
            );
          if (v.kind === "profile")
            return (
              <ProfileView
                key={v.key}
                folder={run.folder}
                name={v.field.name}
                label={t("explore.profile.row", { q: say.quantity(v.field.quantity), body: v.field.body ?? "" })}
                t0={clock.t0}
                t1={clock.t1}
                time={clock.t}
                tf={say.tf}
                onTime={(x) => {
                  clock.pause();
                  clock.set(x);
                }}
                prov={(at) => say.prov(v.field.name, at)}
              />
            );
          if (v.kind === "mesh") return <FieldCard key={v.key} run={run} field={v.field} say={say} />;
          return <ChartView key={v.key} run={run} clock={clock} names={v.names} unit={v.unit} got={got} height={chartH} goalOf={goalOf} crossings={crossings} say={say} />;
        })}
      </div>
    </div>
  );
}

function ChartView({
  run,
  clock,
  names,
  unit,
  got,
  height,
  goalOf,
  crossings,
  say,
}: {
  run: RunData;
  clock: Clock;
  names: string[];
  unit: string | null;
  got: Record<string, SeriesData | { error: string }>;
  height: number;
  goalOf(name: string): RunData["open"]["goals"][number] | undefined;
  crossings: { t: number; label: string }[];
  say: Say;
}) {
  const { t, tx } = useSettings();
  const byName = new Map(run.signals.map((s) => [s.name, s]));
  const loaded = names.map((n) => got[n]).filter((s): s is SeriesData => !!s && "t" in s);
  const conv = toShown(unit);
  const none = t("explore.unit.none");
  const dispUnit = shownUnit(unit, none);

  const lines = useMemo<TraceLine[]>(
    () =>
      loaded
        .filter((s) => !s.refused && s.t.length)
        .map((s, i) => {
          const sig = byName.get(s.name);
          const ex = extremes(s);
          const c = (m: { t: number; v: number } | null) => (m ? { t: m.t, v: conv(m.v) } : null);
          return {
            key: s.name,
            label: sig ? say.words(sig) : s.name,
            t: s.t,
            v: s.v.map((x) => (x === null ? null : conv(x))),
            heldFrom: s.held_from_s,
            waitingUntil: s.waiting_until_s,
            tone: i,
            sigma: sigmaOf(sig, s),
            min: c(ex.min),
            max: c(ex.max),
          };
        }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [loaded.map((s) => `${s.name}:${s.points}`).join(","), say, unit],
  );
  const goal = names.length ? goalOf(names[0]) : undefined;
  const judged = goal?.limit.judged;
  const limit = useMemo(
    () => (judged && judged.unit === unit && names.every((n) => goalOf(n) === goal) ? { value: conv(judged.value), compare: judged.compare } : null),
    [judged?.value, judged?.compare, names.join(","), unit], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const events = useMemo(() => (goal ? crossings : []), [goal, crossings.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const words = useMemo(() => ({ max: t("explore.mark.max"), min: t("explore.mark.min") }), [t]);
  const tf = say.tf;
  const sample = lines[0]?.v.find((x) => x !== null);
  const digits = sample === undefined || sample === null ? 4 : Math.max(3, digitsFor(sample, unit, lines[0]?.sigma));

  // one quantity in several bodies: the quantity heads the chart, each line is named by its body
  const sigs = names.map((n) => byName.get(n));
  const q0 = sigs[0]?.quantity;
  const oneQuantity = names.length > 1 && !!q0 && sigs.every((x) => x?.quantity === q0 && x?.body);
  return (
    <section className="ex-view" data-chart={names.join("|")}>
      {oneQuantity ? <p className="ex-view-title ex-chart-title">{say.quantity(q0)}</p> : null}
      <div className="ex-reads">
        {names.map((n, i) => {
          const s = got[n];
          const sig = byName.get(n);
          const label = sig ? (oneQuantity ? (sig.body ?? say.words(sig)) : say.words(sig)) : n;
          const tone = TONES[i % TONES.length];
          if (!s) return <ReadRow key={n} tone={tone} label={label} body={<span className="ex-quiet">{t("explore.loading.series")}</span>} />;
          if ("error" in s) return <ReadRow key={n} tone={tone} label={label} body={<span className="ex-said">{s.error}</span>} />;
          if (s.refused) return <ReadRow key={n} tone={tone} label={label} body={<span className="ex-said">{tx(s.refused)}</span>} />;
          if (!s.t.length) return <ReadRow key={n} tone={tone} label={label} body={<span className="ex-flag">{t("explore.read.never", { n: s.waiting })}</span>} />;
          if (s.waiting_until_s !== null && clock.t < s.waiting_until_s)
            return <ReadRow key={n} tone={tone} label={label} body={<span className="ex-flag">{t("explore.read.waiting", { t: tf.full(s.waiting_until_s) })}</span>} />;
          const k = nearestIndex(s.t, clock.t);
          const v = k >= 0 ? s.v[k] : null;
          const held = s.held_from_s !== null && clock.t > s.held_from_s;
          return (
            <ReadRow
              key={n}
              tone={tone}
              label={label}
              data={{ "data-signal": n, "data-sample-t": k >= 0 ? String(s.t[k]) : "", "data-sample-v": v === null ? "null" : String(v), "data-sample-i": String(k) }}
              body={
                <>
                  {v === null ? <span className="ex-flag ex-flag-bad">{t("explore.read.nonfinite")}</span> : <Value v={v} unit={unit} sigma={sigmaOf(sig, s)} prov={say.prov(n, s.t[k])} />}
                  <span className="ex-read-at num" title={tf.exact(s.t[k])}>
                    {t("explore.read.at", { t: tf.full(s.t[k]) })}
                  </span>
                  {held ? <span className="ex-flag">{t("explore.read.held", { t: tf.full(s.held_from_s!) })}</span> : null}
                </>
              }
            />
          );
        })}
      </div>
      {lines.length ? (
        <TraceChart
          lines={lines}
          t0={clock.t0}
          t1={clock.t1}
          time={clock.t}
          unit={dispUnit}
          height={height}
          onTime={(x) => {
            clock.pause();
            clock.set(x);
          }}
          limit={limit}
          events={events}
          waitingLabel={t("explore.flag.waiting")}
          words={words}
          ariaLabel={lines.map((l) => l.label).join(", ")}
          tf={tf}
          digits={digits}
        />
      ) : loaded.length && loaded.every((s) => !s.refused && !s.t.length) ? (
        <p className="ex-said ex-allwait">{t("explore.read.never_long", { n: loaded[0].waiting })}</p>
      ) : null}
      <p className="ex-view-foot num">
        {loaded
          .filter((s) => !s.refused)
          .map((s) => (s.points < s.of ? t("explore.drawn", { n: s.points, of: s.of }) : t("explore.drawn_all", { of: s.of })))
          .filter((x, i, a) => a.indexOf(x) === i)
          .join(" · ")}
        {loaded.some((s) => byName.get(s.name)?.invalid) ? ` · ${t("explore.invalid.note")}` : ""}
      </p>
    </section>
  );
}

function ReadRow({ tone, label, body, data }: { tone: string; label: string; body: React.ReactNode; data?: Record<string, string> }) {
  return (
    <div className="ex-read" {...data}>
      <span className="ex-swatch" style={{ background: tone }} aria-hidden="true" />
      <span className="ex-read-label" title={label}>
        {label}
      </span>
      <span className="ex-read-body">{body}</span>
    </div>
  );
}
