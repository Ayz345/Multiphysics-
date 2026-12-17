/**
 * E4 Side by side: two runs on one axis and one
 * clock, told apart by line style and a neutral pair of tones; their
 * difference on its own axis beneath; the two answers as two readouts; what
 * differs between the two studies, listed plainly. No sentence interprets the
 * difference.
 */
import { useEffect, useMemo, useState } from "react";
import { useSettings } from "../../app/settings";
import { useDetail } from "../../app/shell";
import { Button, LoadingState, Readout, SearchBox } from "../../components";
import { api, type Json, type RunStatus, type Txt } from "../../api";
import { stage } from "../../stage/Stage";
import type { MessageKey } from "../../i18n";
import { extremes, isPlain, nearestIndex, seriesOf, useAsk, useRun, type CompareResult, type CompareRow, type RunData, type RunStudy, type SeriesData } from "./data";
import { useClock } from "./clock";
import { digitsFor, exact, fmtNum, shownUnit, toShown } from "./format";
import { RunStateCard, baseName, useExploreShell } from "./RunGate";
import { useSay } from "./say";
import { TimeBar } from "./TimeBar";
import { TONES, TraceChart, type TraceLine } from "./TraceChart";
import { Value } from "./Value";

const FULL = 20000; // up to this many samples the two series come whole, so the difference is sample by sample

export function CompareScreen({ folders, onBack, onPick }: { folders: string[]; onBack?: () => void; onPick?: (folders: string[]) => void }) {
  const [picked, setPicked] = useState<string[]>(folders.filter(Boolean).slice(0, 2));
  useEffect(() => setPicked(folders.filter(Boolean).slice(0, 2)), [folders.join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (stage.getMode() === "home") stage.setMode("void");
  }, []);
  if (picked.length < 2)
    return (
      <Picker
        initial={picked}
        onBack={onBack}
        onDone={(f) => {
          setPicked(f);
          onPick?.(f);
        }}
      />
    );
  return <Pair a={picked[0]} b={picked[1]} onBack={onBack} onChange={() => setPicked([])} />;
}

/* ------------------------------------------------------------ choosing two runs (run.list) */

function Picker({ initial, onDone, onBack }: { initial: string[]; onDone(f: string[]): void; onBack?: () => void }) {
  const { t, locale } = useSettings();
  useExploreShell(t("explore.compare.pick_sentence"), onBack, "e4");
  const list = useAsk(() => api.runList(), []);
  const [chosen, setChosen] = useState<string[]>(initial);
  const [q, setQ] = useState("");
  const runs = (list.data?.runs ?? []).filter((r) => !q || `${r.title} ${r.folder}`.toLowerCase().includes(q.toLowerCase()));
  const toggle = (f: string) => setChosen((p) => (p.includes(f) ? p.filter((x) => x !== f) : [...p, f].slice(-2)));
  return (
    <div className="ex-e4-pick">
      <section className="ex-page glass ex-pick" aria-label={t("explore.compare.pick")}>
        <header className="ex-page-head">
          <h1 className="ex-page-title">{t("explore.compare.pick")}</h1>
          <span className="ex-quiet num">{list.data?.root}</span>
        </header>
        <SearchBox value={q} onValue={setQ} label={t("explore.compare.search")} placeholder={t("explore.compare.search")} />
        <div
          className="ex-page-scroll"
          onKeyDown={(e) => {
            if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
            const rows = [...e.currentTarget.querySelectorAll<HTMLElement>(".ex-run")].filter((r) => !(r as HTMLButtonElement).disabled);
            const i = rows.indexOf(document.activeElement as HTMLElement);
            const n = rows[Math.min(rows.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)))];
            if (n) {
              e.preventDefault();
              n.focus();
            }
          }}
        >
          {list.busy ? <LoadingState label={t("explore.loading.runs")} /> : null}
          {list.error ? <p className="refusal">{list.error}</p> : null}
          {list.data && !runs.length ? <p className="ex-quiet">{t("explore.compare.none")}</p> : null}
          <ul className="ex-rows">
            {runs.map((r: RunStatus) => {
              const f = String(r.folder ?? "");
              const ok = r.state === "done" && !!r.saved;
              const k = chosen.indexOf(f);
              return (
                <li key={f}>
                  <button type="button" className={`ex-row ex-run ${k >= 0 ? "is-on" : ""}`} aria-pressed={k >= 0} disabled={!ok} data-run={f} onClick={() => toggle(f)}>
                    <span className="ex-run-tag num" aria-hidden="true">
                      {k === 0 ? "A" : k === 1 ? "B" : ""}
                    </span>
                    <span className="ex-row-label">{r.title || baseName(f)}</span>
                    <span className="ex-row-unit num">
                      {r.started ? new Date(String(r.started)).toLocaleString(locale === "tr" ? "tr-TR" : "en-GB", { dateStyle: "short", timeStyle: "short" }) : ""}{ok ? "" : ` · ${t(`home.run.state.${r.state}` as MessageKey)}`}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
        <div className="ex-actions">
          <Button variant="primary" disabled={chosen.length !== 2} onClick={() => onDone(chosen)}>
            {t("explore.compare.go")}
          </Button>
          <span className="ex-quiet">{t("explore.compare.chosen", { n: chosen.length })}</span>
        </div>
      </section>
    </div>
  );
}

/* ------------------------------------------------------------ the pair */

function Pair({ a, b, onBack, onChange }: { a: string; b: string; onBack?: () => void; onChange(): void }) {
  const la = useRun(a);
  const lb = useRun(b);
  const { t } = useSettings();
  const both = la.state === "ready" && lb.state === "ready";
  useExploreShell(both ? (la.run.sentence === lb.run.sentence ? la.run.sentence : t("explore.compare.sentence", { a: la.run.sentence, b: lb.run.sentence })) : null, onBack, "e4");
  if (la.state !== "ready") return <RunStateCard load={la} folder={a} />;
  if (lb.state !== "ready") return <RunStateCard load={lb} folder={b} />;
  return <Beside A={la.run} B={lb.run} onChange={onChange} />;
}


function Beside({ A, B, onChange }: { A: RunData; B: RunData; onChange(): void }) {
  const { t, locale } = useSettings();
  const clock = useClock(Math.min(A.t0, B.t0), Math.max(A.t1, B.t1), Math.max(A.t1, B.t1));
  const sayA = useSay(A, clock.t0, clock.t1);
  const tf = sayA.tf;

  // signals both runs carry, with a unit
  const common = useMemo(() => {
    const inB = new Map(B.signals.map((s) => [s.name, s]));
    return A.signals.filter((s) => sayA.unit(s) !== null && s.kind === "scalar" && s.recorded !== false && inB.has(s.name) && (isPlain(s) || A.open.goals.some((g) => g.bodies.some((b) => b.signal === s.name))));
  }, [A, B, sayA]);
  const firstGoal = A.open.goals[0]?.bodies.find((x) => x.signal && common.some((c) => c.name === x.signal))?.signal;
  const [name, setName] = useState<string | null>(firstGoal ?? common[0]?.name ?? null);
  const [q, setQ] = useState("");
  const sig = common.find((s) => s.name === name);
  const unit = sayA.unit(sig);
  const conv = toShown(unit);
  const none = t("explore.unit.none");
  // a difference of temperatures is in K (a °C difference is the same number)
  const diffUnit = unit === null ? none : unit;

  const [pair, setPair] = useState<{ a: SeriesData; b: SeriesData } | { error: string } | null>(null);
  useEffect(() => {
    if (!name) return;
    let live = true;
    setPair(null);
    Promise.all([seriesOf(A.folder, name, FULL), seriesOf(B.folder, name, FULL)]).then(
      ([a, b]) => live && setPair({ a, b }),
      (e) => live && setPair({ error: String(e) }),
    );
    return () => {
      live = false;
    };
  }, [A.folder, B.folder, name]);

  const lines = useMemo<TraceLine[]>(() => {
    if (!pair || "error" in pair) return [];
    const c = (m: { t: number; v: number } | null) => (m ? { t: m.t, v: conv(m.v) } : null);
    const line = (s: SeriesData, key: string, tone: number, style: "solid" | "dotted"): TraceLine => {
      const ex = extremes(s);
      return { key, label: key, t: s.t, v: s.v.map((x) => (x === null ? null : conv(x))), heldFrom: s.held_from_s, waitingUntil: s.waiting_until_s, tone, style, min: c(ex.min), max: c(ex.max) };
    };
    return [line(pair.a, "A", 0, "solid"), line(pair.b, "B", 1, "dotted")];
  }, [pair]); // eslint-disable-line react-hooks/exhaustive-deps

  // B − A at A's samples; B read linearly between its samples where its times differ
  const diff = useMemo(() => {
    if (!pair || "error" in pair) return null;
    const { a, b } = pair;
    const same = a.t.length === b.t.length && a.t.every((x, i) => x === b.t[i]);
    const v = a.t.map((x, i) => {
      const va = a.v[i];
      if (va === null) return null;
      if (same) return b.v[i] === null ? null : (b.v[i] as number) - va;
      const j = nearestIndex(b.t, x);
      if (j < 0) return null;
      if (b.t[j] === x) return b.v[j] === null ? null : (b.v[j] as number) - va;
      const lo = b.t[j] < x ? j : j - 1;
      const hi = lo + 1;
      if (lo < 0 || hi >= b.t.length || b.v[lo] === null || b.v[hi] === null) return null;
      const f = (x - b.t[lo]) / (b.t[hi] - b.t[lo]);
      return (b.v[lo] as number) + ((b.v[hi] as number) - (b.v[lo] as number)) * f - va;
    });
    const fin = v.filter((x): x is number => x !== null);
    const mx = fin.length ? fin.reduce((p, x) => (Math.abs(x) > Math.abs(p) ? x : p), 0) : null;
    const at = mx === null ? null : a.t[v.indexOf(mx)];
    const line: TraceLine = { key: "d", label: "B − A", t: a.t, v, tone: 0, max: mx !== null && at !== null && mx > 0 ? { t: at, v: mx } : null, min: mx !== null && at !== null && mx < 0 ? { t: at, v: mx } : null };
    return { line, same, whole: a.points === a.of && b.points === b.of };
  }, [pair]);

  const cmp = useAsk(() => api.call<CompareResult>("result.compare", { a: A.open.run_folder ?? A.folder, b: B.open.run_folder ?? B.folder }), [A.folder, B.folder]);
  const words = useMemo(() => ({ max: t("explore.mark.max"), min: t("explore.mark.min") }), [t]);
  const dwords = useMemo(() => ({ max: t("explore.mark.largest"), min: t("explore.mark.largest") }), [t]);
  useDetail(<CompareFacts A={A} B={B} />, `compare:${A.folder}:${B.folder}:${locale}`);
  useEffect(() => {
    window.__explore = { ...(window.__explore ?? {}), time: clock.t };
  }, [clock.t]);

  const readAt = (s: { t: number[]; v: (number | null)[] } | undefined) => {
    if (!s) return null;
    const k = nearestIndex(s.t, clock.t);
    return k < 0 ? null : { t: s.t[k], v: s.v[k] };
  };
  const ok = pair && !("error" in pair) ? pair : null;
  const ra = ok ? readAt(ok.a) : null;
  const rb = ok ? readAt(ok.b) : null;
  const rd = diff && ok ? readAt({ t: ok.a.t, v: diff.line.v }) : null;
  const shownList = common.filter((s) => !q || `${sayA.words(s)} ${s.name}`.toLowerCase().includes(q.toLowerCase()));
  const sample = lines[0]?.v.find((x) => x !== null);
  const digits = sample === undefined || sample === null ? 4 : Math.max(3, digitsFor(sample, unit));

  return (
    <div className="ex-e4">
      <aside className="ex-left glass" aria-label={t("explore.compare.signal")}>
        <div className="ex-list">
          <div className="ex-pair">
            <PairRow tag="A" run={A} style="solid" />
            <PairRow tag="B" run={B} style="dotted" />
            <button type="button" className="btn btn-quiet ex-change" onClick={onChange}>
              {t("explore.compare.change")}
            </button>
          </div>
          <SearchBox value={q} onValue={setQ} label={t("explore.search")} placeholder={t("explore.compare.signal")} />
          <div
            className="ex-list-scroll"
            onKeyDown={(e) => {
              if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
              const rows = [...e.currentTarget.querySelectorAll<HTMLElement>(".ex-row")];
              const i = rows.indexOf(document.activeElement as HTMLElement);
              const n = rows[Math.min(rows.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)))];
              if (n) {
                e.preventDefault();
                n.focus();
              }
            }}
          >
            <ul className="ex-rows" role="radiogroup" aria-label={t("explore.compare.signal")}>
              {shownList.map((s) => (
                <li key={s.name}>
                  <button type="button" role="radio" aria-checked={s.name === name} className={`ex-row ${s.name === name ? "is-on" : ""}`} data-signal={s.name} title={sayA.words(s)} onClick={() => setName(s.name)}>
                    <span className="ex-row-tick" aria-hidden="true" />
                    <span className="ex-row-label">{sayA.words(s)}</span>
                    <span className="ex-row-unit num">{sayA.unit(s) === "" ? t("explore.unit.dimensionless") : shownUnit(sayA.unit(s), none)}</span>
                  </button>
                </li>
              ))}
            </ul>
            {!common.length ? <p className="ex-quiet">{t("explore.compare.no_common")}</p> : null}
          </div>
        </div>
      </aside>

      <section className="ex-wide glass" aria-label={t("explore.compare.title")}>
        <div className="ex-answers">
          {[A, B].map((r, i) => {
            const g = r.open.goals[0];
            return (
              <div key={i} className="ex-answer" data-answer={i ? "B" : "A"}>
                <span className="ex-answer-tag num">
                  <LineKey style={i ? "dotted" : "solid"} /> {i ? "B" : "A"} · {r.open.title}
                </span>
                {g && g.value !== null ? (
                  <>
                    <Value v={g.value} unit={g.unit} size="m" prov={{ source: t("explore.prov.goal"), detail: r.folder }} />
                    {g.value_body ? <span className="ex-quiet">{g.value_body}</span> : null}
                    {g.passed === true || g.passed === false ? <span className={`ex-verdict ${g.passed ? "is-pass" : "is-fail"}`}>{g.passed ? t("explore.pass") : t("explore.fail")}</span> : null}
                  </>
                ) : (
                  <span className="ex-quiet">{t("explore.compare.no_goal")}</span>
                )}
              </div>
            );
          })}
        </div>
        <div className="ex-reads ex-reads-3">
          {(
            [
              ["A", ra],
              ["B", rb],
            ] as const
          ).map(([tag, r]) => (
            <div key={tag} className="ex-read" data-read={tag} data-sample-t={r ? String(r.t) : ""} data-sample-v={r && r.v !== null ? String(r.v) : "null"}>
              <span className="ex-read-label num">{tag}</span>
              <span className="ex-read-body">
                {r && r.v !== null ? <Value v={r.v} unit={unit} prov={sayA.prov(name ?? "", r.t)} /> : <span className="ex-quiet">–</span>}
                {r ? <span className="ex-read-at num">{t("explore.read.at", { t: tf.full(r.t) })}</span> : null}
              </span>
            </div>
          ))}
          <div className="ex-read" data-read="B − A" data-sample-t={rd ? String(rd.t) : ""} data-sample-v={rd && rd.v !== null ? String(rd.v) : "null"}>
            <span className="ex-read-label num">B − A</span>
            <span className="ex-read-body">
              {rd && rd.v !== null ? (
                <Readout value={rd.v} unit={diffUnit} size="s" digits={digits} provenance={{ source: t("explore.prov.diff"), detail: t("explore.exact", { v: exact(rd.v, locale), unit: diffUnit }) }} />
              ) : (
                <span className="ex-quiet">–</span>
              )}
            </span>
          </div>
        </div>
        {!pair ? <p className="ex-quiet">{t("explore.loading.series")}</p> : "error" in pair ? <p className="refusal">{pair.error}</p> : null}
        {lines.length ? (
          <TraceChart lines={lines} t0={clock.t0} t1={clock.t1} time={clock.t} unit={shownUnit(unit, none)} height={210} onTime={(x) => (clock.pause(), clock.set(x))} words={words} waitingLabel={t("explore.flag.waiting")} ariaLabel="A, B" tf={tf} digits={digits} />
        ) : null}
        {diff ? (
          <>
            <p className="ex-k ex-diff-head">
              {t("explore.compare.diff")} <span className="ex-quiet">· {diff.same ? t("explore.compare.diff_same") : t("explore.compare.diff_interp")}</span>
              {!diff.whole ? <span className="ex-quiet"> · {t("explore.compare.diff_thinned")}</span> : null}
            </p>
            <TraceChart lines={[diff.line]} t0={clock.t0} t1={clock.t1} time={clock.t} unit={diffUnit} height={112} zero onTime={(x) => (clock.pause(), clock.set(x))} words={dwords} ariaLabel="B − A" tf={tf} digits={digits} />
          </>
        ) : null}
        <Differs cmp={cmp.data} error={cmp.error} busy={cmp.busy} studies={[A.study, B.study]} />
      </section>

      <div className="ex-bottom glass">
        <TimeBar clock={clock} marks={[]} regions={[]} tf={tf} />
      </div>
    </div>
  );
}

const SECTIONS = ["study", "goals", "loads", "model.regions", "model.materials", "vary", "schedule", "domains", "engines", "model.geometry", "other"];

/** result.compare: where the two study snapshots differ, by section; no word over a difference */
function Differs({ cmp, error, busy, studies }: { cmp: CompareResult | null; error: string | null; busy: boolean; studies: (RunStudy | null)[] }) {
  const { t, tx, locale } = useSettings();
  // a load named by its words and bodies, as the run's own study says it, instead of its place in a list
  const whereOf = (r: CompareRow) => {
    const m = /^loads(?:\.|\[)(\d+)\]?(?:\.(\w+))?$/.exec(r.path);
    const l = m ? (studies[0]?.loads?.[Number(m[1])] ?? studies[1]?.loads?.[Number(m[1])]) : null;
    if (m && l) {
      const name = l.describe.text.split(":")[0];
      const where = l.where.length ? l.where.join(", ") : t("explore.cmp.every_body");
      return [name, where, m[2] && m[2] !== "value" ? m[2].replace(/_/g, " ") : null].filter(Boolean).join(" · ");
    }
    return r.where.replace(/_/g, " ");
  };
  const [more, setMore] = useState(false);
  const show = (x: Json, absent: boolean): string => {
    if (absent) return t("explore.compare.absent");
    if (x === null) return "–";
    if (typeof x === "number") return fmtNum(x, locale, 6);
    if (typeof x === "boolean") return x ? t("explore.yes") : t("explore.no");
    if (typeof x === "string") return x;
    if (Array.isArray(x)) return x.length ? x.map((y) => (y !== null && typeof y === "object" ? brief(y) : show(y, false))).join(", ") : t("explore.none");
    return brief(x);
  };
  const brief = (o: Json): string =>
    o !== null && typeof o === "object" && !Array.isArray(o)
      ? Object.entries(o)
          .filter(([, v]) => v !== "" && v !== null && !(Array.isArray(v) && !v.length))
          .map(([k, v]) => `${k.replace(/_/g, " ")} ${typeof v === "object" ? JSON.stringify(v) : typeof v === "number" ? fmtNum(v, locale, 6) : String(v)}`)
          .join(", ")
      : String(o);
  const sectionWord = (id: string, label?: Txt) => (SECTIONS.includes(id) ? t(`explore.cmp.${id.replace(".", "_")}` as MessageKey) : tx(label));
  const rows = cmp?.rows ?? [];
  const main = rows.filter((r) => r.section !== "other");
  const other = rows.filter((r) => r.section === "other");
  const bySection = SECTIONS.filter((s) => s !== "other")
    .map((s) => ({ id: s, label: cmp?.sections.find((x) => x.id === s)?.label, rows: main.filter((r) => r.section === s) }))
    .filter((g) => g.rows.length);
  const extra = main.filter((r) => !SECTIONS.includes(r.section));
  return (
    <section className="ex-differs" aria-label={t("explore.compare.differs")}>
      <h2 className="ex-h2">{t("explore.compare.differs")}</h2>
      {busy ? <p className="ex-quiet">{t("explore.loading.series")}</p> : null}
      {error ? <p className="refusal">{error}</p> : null}
      {cmp && !main.length ? <p className="ex-quiet">{t("explore.compare.nothing_differs")}</p> : null}
      {[...bySection, ...(extra.length ? [{ id: "x", label: undefined, rows: extra }] : [])].map((g) => (
        <div key={g.id} className="ex-cmp-sec" data-section={g.id}>
          <p className="ex-k ex-cmp-title">{g.id === "x" ? t("explore.cmp.other") : sectionWord(g.id, g.label)}</p>
          <table className="ex-table">
            <thead>
              <tr>
                <th />
                <th>A</th>
                <th>B</th>
              </tr>
            </thead>
            <tbody>
              {g.rows.map((r, i) => (
                <tr key={i} data-differs={r.path}>
                  <td className="ex-cmp-where">{whereOf(r)}</td>
                  <td className="num">{show(r.a, r.a_absent)}</td>
                  <td className="num">{show(r.b, r.b_absent)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      {other.length ? (
        <>
          <button type="button" className="ex-more" aria-expanded={more} onClick={() => setMore(!more)}>
            {t("explore.compare.bookkeeping", { n: other.length })}
          </button>
          {more ? (
            <table className="ex-table">
              <tbody>
                {other.map((r, i) => (
                  <tr key={i} data-differs={r.path}>
                    <td className="ex-cmp-where">{whereOf(r)}</td>
                    <td className="num">{show(r.a, r.a_absent)}</td>
                    <td className="num">{show(r.b, r.b_absent)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </>
      ) : null}
    </section>
  );
}

function LineKey({ style }: { style: "solid" | "dotted" }) {
  return (
    <svg width="22" height="8" viewBox="0 0 22 8" aria-hidden="true">
      <line x1="1" y1="4" x2="21" y2="4" stroke={style === "solid" ? TONES[0] : TONES[1]} strokeWidth="1.8" strokeLinecap="round" strokeDasharray={style === "dotted" ? "0.5 3.5" : undefined} />
    </svg>
  );
}

function PairRow({ tag, run, style }: { tag: string; run: RunData; style: "solid" | "dotted" }) {
  return (
    <p className="ex-pair-row" title={run.folder}>
      <span className="ex-run-tag num">{tag}</span>
      <LineKey style={style} />
      <span className="ex-pair-title">{run.open.title}</span>
    </p>
  );
}

function CompareFacts({ A, B }: { A: RunData; B: RunData }) {
  const { t } = useSettings();
  return (
    <dl className="facts ex-drawer">
      {[A, B].map((r, i) => (
        <div key={i} className="fact">
          <dt>{i ? "B" : "A"}</dt>
          <dd className="num fact-code">{r.folder}</dd>
        </div>
      ))}
      <div className="fact">
        <dt>{t("explore.compare.diff")}</dt>
        <dd>{t("explore.compare.how")}</dd>
      </div>
      <div className="fact">
        <dt>{t("explore.compare.differs")}</dt>
        <dd>{t("explore.compare.from")}</dd>
      </div>
    </dl>
  );
}
