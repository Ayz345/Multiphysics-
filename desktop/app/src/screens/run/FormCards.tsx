/**
 * The answer in the form the person asked for (./forms.ts):
 *   ThroughPart  the quantity through the part: a time scrubber that tints the
 *                system on the stage at that moment, the profile at that
 *                moment beside it, and the carpet for the whole duration
 *                (result.profile); where the run kept nothing through the
 *                part, it says why, plainly
 *   AllData      what the run kept, first-class on every Answer: open it all
 *                (Explore), or take it with you (result.export)
 * The curve (over_time) is Figure's trace, drawn large.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, Refused, type Txt } from "../../api";
import { useSettings } from "../../app/settings";
import { Button, ErrorState, GlassCard, HeatMap, LineChart, LoadingState, formatValue, type Series } from "../../components";
import { useMotionPresets } from "../../design/motion";
import type { MessageKey } from "../../i18n";
import { moment } from "./format";
import type { AllData, Views } from "./answerForms";
import { handoff } from "../../app/transitions";
import { requestExplore } from "./handoff";
import { unitOf } from "./sentence";
import type { GoalAnswer, Opened } from "./types";
import { shown, timeUnit, toShown } from "./units";
import { qname } from "./names";

interface ProfileOut {
  steps: { t: number; edges: number[]; widths: number[]; values: (number | null)[]; axis?: string; body?: string }[];
  carpet: { times: number[]; edges: number[] | null; values: (number | null)[][]; edges_vary: boolean };
  of: number;
}

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; p: ProfileOut };

/* ------------------------------------------------------------ through the part */

/** the service's why-not by its key, filled from its args (the run package's own words in both languages) */
function whyNotWords(w: Txt, t: (k: MessageKey, v?: Record<string, string | number>) => string, tx: (x: Txt) => string): string {
  const args = (w as Txt & { args?: Record<string, string | number> }).args ?? {};
  const key = w.key === "result.through_part.none" ? "run.e1.through.svc.none" : w.key === "result.through_part.global" ? "run.e1.through.svc.global" : null;
  if (!key) return tx(w);
  // the quantity by its id (args.quantity_id) through the app's own names; the English name only when no id came
  const q = typeof args.quantity_id === "string" && args.quantity_id ? qname(args.quantity_id) : typeof args.quantity === "string" ? qname(args.quantity) : String(args.quantity ?? "");
  return t(key, { ...args, quantity: q, body: String(args.body ?? args.where ?? "") });
}

export function ThroughPart({ opened, goal, views, onTime, lead }: { opened: Opened; goal: GoalAnswer; views: Views; onTime(t: number | null): void; lead: boolean }) {
  const { t, tx, locale } = useSettings();
  const tp = views.through_part;
  const ref = tp.profiles[0] ?? null;
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [i, setI] = useState(0);
  const du = useMemo(() => unitOf(goal), [goal]);
  const folder = opened.run_folder ?? opened.folder;

  const read = useCallback(async () => {
    if (!ref) return;
    setLoad({ state: "loading" });
    try {
      const p = await api.call<ProfileOut>("result.profile", { folder, signal: ref.signal, max_steps: 80 });
      setLoad({ state: "ready", p });
      // start at the moment of the extreme (the last sample where there is none)
      const body = goal.bodies.find((b) => b.body === ref.body) ?? goal.bodies[0];
      const at = goal.limit.judged?.compare === "min" ? body?.min_at_s : body?.max_at_s;
      const k = at === undefined ? p.steps.length - 1 : p.steps.reduce((best, s, j) => (Math.abs(s.t - at) < Math.abs(p.steps[best].t - at) ? j : best), 0);
      setI(k);
    } catch (e) {
      setLoad({ state: "error", message: e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e) });
    }
  }, [folder, ref?.signal]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    void read();
  }, [read]);

  // the system on the stage follows the scrubber (a call per settled move, no loop)
  const step = load.state === "ready" ? load.p.steps[i] : null;
  useEffect(() => {
    if (!step) return;
    const id = window.setTimeout(() => onTime(step.t), 120);
    return () => window.clearTimeout(id);
  }, [step?.t]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => onTime(null), []); // eslint-disable-line react-hooks/exhaustive-deps

  const profile: Series[] = useMemo(() => {
    if (!step) return [];
    const x = step.values.map((_, k) => step.edges[k] + (step.widths[k] ?? 0) / 2);
    return [{ label: ref?.body ?? "", t: x, v: step.values.map((v) => (v === null ? null : toShown(v, du))) }];
  }, [step, du, ref?.body]);
  const limit = useMemo(() => (goal.limit.judged ? { value: toShown(goal.limit.judged.value, du), sense: goal.limit.judged.compare === "min" ? ("not_below" as const) : ("not_above" as const) } : null), [goal, du]);
  const carpet = useMemo(() => {
    if (load.state !== "ready") return null;
    const c = load.p.carpet;
    const cells = c.values[0]?.length ?? 0;
    // rows are places through the part (bottom: the start of the axis), columns are moments
    return Array.from({ length: cells }, (_, r) => c.values.map((col) => (col[r] === null || col[r] === undefined ? null : toShown(col[r] as number, du))));
  }, [load, du]);

  if (!tp.available || !ref) {
    return (
      <GlassCard width="auto" pad="none" className="run-form-card run-form-through" aria-label={t("run.e1.through.title")}>
        <p className="run-form-k">{t("run.e1.through.title")}</p>
        <p className="run-form-why">
          {tp.why_not ? whyNotWords(tp.why_not, t, tx) : tp.fields.length ? t("run.e1.through.mesh_only", { quantity: qname(goal.quantity), fields: t(tp.fields.length === 1 ? "run.e1.all.field" : "run.e1.all.fields", { n: tp.fields.length }) }) : t("run.e1.through.none")}
        </p>
      </GlassCard>
    );
  }
  const tu = timeUnit(load.state === "ready" ? load.p.carpet.times[load.p.carpet.times.length - 1] : opened.t_end_s);
  const axis = step?.axis === "radius" ? t("run.e1.through.radius") : t("run.e1.through.depth");
  return (
    <GlassCard width="auto" pad="none" className={`run-form-card run-form-through ${lead ? "is-lead" : ""}`} aria-label={t("run.e1.through.title")}>
      <p className="run-form-k">{t("run.e1.through.of", { quantity: qname(goal.quantity), body: ref.body ?? "" })}</p>
      {load.state === "loading" ? <LoadingState label={t("run.e1.through.loading")} /> : null}
      {load.state === "error" ? <ErrorState title={t("run.e1.through.error")} detail={load.message} retryLabel={t("state.retry")} onRetry={() => void read()} /> : null}
      {load.state === "ready" && step ? (
        <>
          <div className="run-scrub">
            <label className="run-scrub-k" htmlFor="run-scrub">
              {t("run.e1.through.at")}
            </label>
            <input
              id="run-scrub"
              type="range"
              min={0}
              max={load.p.steps.length - 1}
              step={1}
              value={i}
              onChange={(e) => setI(Number(e.target.value))}
              aria-valuetext={moment(step.t, locale)}
            />
            <span className="run-scrub-v num">{moment(step.t, locale)}</span>
          </div>
          <div className="run-through-grid">
            <div>
              <LineChart series={profile} limit={limit} unit={du.unit} xLabel={axis} height={150} />
              <p className="run-fig-legend">
                <span>{t("run.e1.through.range", { lo: shown(Math.min(...(step.values.filter((v) => v !== null) as number[])), du, locale), hi: shown(Math.max(...(step.values.filter((v) => v !== null) as number[])), du, locale) })}</span>
                <span className="run-fig-flag">{t("run.e1.through.cells", { n: step.values.length })}</span>
              </p>
            </div>
            {carpet && carpet.length ? (
              <div>
                <HeatMap z={carpet} xLabel={t("run.e1.through.carpet_x", { from: "0", to: `${formatValue(load.p.carpet.times[load.p.carpet.times.length - 1] / tu.seconds, locale, 3)} ${t(`run.t.${tu.unit}` as MessageKey)}` })} yLabel={axis} unit={du.unit} height={lead ? 118 : 96} />
              </div>
            ) : null}
          </div>
          {tp.fields.length ? <p className="run-sub">{t("run.e1.through.mesh", { n: tp.fields.length })}</p> : null}
        </>
      ) : null}
    </GlassCard>
  );
}

/* ------------------------------------------------------------ all the data */

type Export = { state: "idle" } | { state: "choosing" } | { state: "writing"; out: string } | { state: "written"; out: string; n: number; report: string | null } | { state: "refused"; why: string };

// the same three words as Explore's own "Take it with you"
const EXPORT_LABEL: Record<string, MessageKey> = { csv: "run.e1.all.x.csv", paraview: "run.e1.all.x.paraview", report: "run.e1.all.x.report" };
const EXPORT_ORDER = ["csv", "paraview", "report"];

export function AllDataCard({ all, folder, detached, lead }: { all: AllData | null; folder: string; detached: boolean; lead: boolean }) {
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const [ex, setEx] = useState<Export>({ state: "idle" });
  const kept = all
    ? [
        all.signals ? t(all.signals === 1 ? "run.e1.all.signal" : "run.e1.all.signals", { n: all.signals }) : null,
        all.profiles ? t(all.profiles === 1 ? "run.e1.all.profile" : "run.e1.all.profiles", { n: all.profiles }) : null,
        all.fields ? t(all.fields === 1 ? "run.e1.all.field" : "run.e1.all.fields", { n: all.fields }) : null,
        all.engine_calls ? t(all.engine_calls === 1 ? "run.e1.all.call" : "run.e1.all.calls", { n: all.engine_calls }) : null,
      ].filter(Boolean)
    : [];
  const write = async (what: string) => {
    const suggested = `${folder}${folder.includes("\\") ? "\\" : "/"}${what === "report" ? "report" : "export"}`;
    const out = await api.transport.pickFolder(suggested, t("run.e1.all.where"));
    if (!out) return;
    setEx({ state: "writing", out });
    try {
      const r = await api.call<{ written: string[] }>("result.export", { folder, out, what });
      setEx({ state: "written", out, n: r.written.length, report: r.written.find((p) => p.endsWith(".html")) ?? null });
    } catch (e) {
      setEx({ state: "refused", why: e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e) });
    }
  };
  const offered = new Set((all?.exports?.length ? all.exports : [{ id: "report" }]).map((x) => x.id));
  const exports = EXPORT_ORDER.filter((id) => offered.has(id));
  return (
    // Answer -> All the data: Explore's contents panel grows out of this card (app/transitions allDataFrom)
    <div className="run-all-morph">
    <GlassCard width="auto" pad="none" className={`run-all glass-plaque ${lead ? "is-lead" : ""}`} aria-label={t("run.e1.all.title")}>
      <div className="run-all-row">
        <div className="run-all-text">
          <p className="run-all-t">{t("run.e1.all.title")}</p>
          <p className="run-all-kept">{all ? (kept.length ? t("run.e1.all.kept", { what: kept.join(", ") }) : t("run.e1.all.nothing")) : t("run.e1.all.counting")}</p>
        </div>
        <div className="run-all-actions">
          <Button
            onClick={(e) => {
              handoff.allDataFrom = m.reduce ? null : ((e.currentTarget as HTMLElement).closest(".run-all-morph")?.getBoundingClientRect() ?? null);
              requestExplore({ folder, detached, start: "contents" });
            }}
          >{t("run.e1.all.open")}</Button>
          <Button variant="quiet" aria-expanded={ex.state === "choosing"} onClick={() => setEx(ex.state === "choosing" ? { state: "idle" } : { state: "choosing" })}>
            {t("run.e1.all.take")}
          </Button>
        </div>
      </div>
      {ex.state === "choosing" ? (
        <div className="run-all-exports" role="group" aria-label={t("run.e1.all.take")}>
          {exports.map((id) => (
            <button key={id} type="button" className="run-link" onClick={() => void write(id)}>
              {EXPORT_LABEL[id] ? t(EXPORT_LABEL[id]) : id}
            </button>
          ))}
        </div>
      ) : null}
      {ex.state === "writing" ? <p className="run-sub run-written num">{t("run.e1.report.writing", { path: ex.out })}</p> : null}
      {ex.state === "written" ? (
        <p className="run-sub run-written num" role="status">
          {ex.report ? t("run.e1.report.written", { path: ex.report }) : t("run.e1.all.written", { n: ex.n, path: ex.out })}
        </p>
      ) : null}
      {ex.state === "refused" ? <p className="refusal run-written">{ex.why}</p> : null}
    </GlassCard>
    </div>
  );
}
