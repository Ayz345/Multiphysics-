/**
 * E3 Record: a plain, calm page. Mismatches first, by
 * name, the two numbers side by side; then who answered, the record's
 * identity and file hashes, the solver calls on a time line (each opening its
 * request, response and log), what the run ran on, the limits each goal was
 * judged by, and the exports into a folder the person names. The core's own
 * sentences behind these are in the Detail drawer.
 */
import { useEffect, useMemo, useState } from "react";
import { useSettings } from "../../app/settings";
import { useDetail } from "../../app/shell";
import { Button, TextInput } from "../../components";
import { joinPath } from "../../api/transport";
import type { Txt } from "../../api";
import { call, txtOf, useAsk, useRun, type CallFile, type EngineCall, type EngineCalls, type Integrity, type RunData, type TodaySide } from "./data";
import { RunFacts } from "./ExploreScreen";
import { fmtNum, fmtStamp, shown } from "./format";
import { RunStateCard, useExploreShell } from "./RunGate";
import { Value } from "./Value";
import type { MessageKey } from "../../i18n";

export function RecordScreen({ folder, onBack }: { folder: string; onBack?: () => void }) {
  const load = useRun(folder);
  useExploreShell(load.state === "ready" ? load.run.sentence : null, onBack, "e3");
  if (load.state !== "ready") return <RunStateCard load={load} folder={folder} />;
  return <Record run={load.run} />;
}

const KNOWN_KEYS = ["solver", "build", "data_library", "library", "case", "fields", "version"];

function Record({ run }: { run: RunData }) {
  const { t, tx, locale, expert } = useSettings();
  const integ = useAsk(() => call<Integrity>(run.folder, "result.integrity"), [run.folder]);
  const calls = useAsk(() => call<EngineCalls>(run.folder, "result.engine_calls"), [run.folder]);
  const i = integ.data;
  const pairs = i?.today_pairs ?? [];
  const todayTexts = new Set((i?.today_differs ?? []).map((s) => s.text));
  const otherSaid = [...(i?.said ?? []), ...run.open.said].filter((s, k, a) => !todayTexts.has(s.text) && a.findIndex((y) => y.text === s.text) === k);
  const mismatches = i?.mismatches ?? [];
  const blocks = Object.entries(run.provenance.provenance ?? {});
  const bodies = Object.entries(run.provenance.materials?.bodies ?? {});
  const app = i?.app ?? run.provenance.app;
  const keyWord = (k: string) => (KNOWN_KEYS.includes(k) ? t(`explore.record.key.${k}` as MessageKey) : k.replace(/_/g, " "));
  const side = (s: TodaySide) => (s.value === null ? t("explore.not_known") : `${fmtNum(s.value, locale, 6)} ${s.unit}`);

  useDetail(
    <>
      <RunFacts run={run} />
      <dl className="facts ex-drawer">
        {app?.said ? (
          <div className="fact">
            <dt>{t("explore.record.changed")}</dt>
            <dd>{app.said}</dd>
          </div>
        ) : null}
        {(i?.today_differs ?? []).map((s, k) => (
          <div key={k} className="fact">
            <dt>{t("explore.record.today")}</dt>
            <dd>{tx(s)}</dd>
          </div>
        ))}
        {calls.data ? (
          <div className="fact">
            <dt>{t("explore.record.calls")}</dt>
            <dd>{tx(calls.data.note)}</dd>
          </div>
        ) : null}
      </dl>
    </>,
    `record:${run.folder}:${locale}:${i ? 1 : 0}:${calls.data ? 1 : 0}`,
  );

  return (
    <div className="ex-e3">
      <article className="ex-page glass" aria-label={t("explore.record.title")}>
        <header className="ex-page-head">
          <h1 className="ex-page-title">{t("explore.record.title")}</h1>
          <span className="ex-quiet">{run.open.title}</span>
          {run.simulated ? <span className="ex-flag ex-flag-warn">{t("explore.simulated.short")}</span> : null}
        </header>
        <div className="ex-page-scroll">
          {integ.busy ? <p className="ex-quiet">{t("explore.loading.record")}</p> : null}
          {i && !i.readable ? (
            <section className="ex-mismatch" data-mismatch="unreadable">
              <h2 className="ex-h2">{t("explore.record.unreadable")}</h2>
              <p className="ex-said">{tx(i.refused)}</p>
            </section>
          ) : null}
          {mismatches.length || pairs.length || otherSaid.length ? (
            <section className="ex-mismatch" aria-label={t("explore.record.mismatches")}>
              <h2 className="ex-h2">{t("explore.record.mismatches")}</h2>
              {mismatches.map((m, k) => (
                <p key={`m${k}`} className="ex-said" data-mismatch="refused">
                  {tx(m)}
                </p>
              ))}
              {pairs.map((p, k) => {
                const at = p.at_K === null ? null : shown(p.at_K, "K", locale, "");
                return (
                  <div key={`d${k}`} className="ex-today" data-mismatch="today" data-saved={String(p.saved.value)} data-today={String(p.today.value)}>
                    <p className="ex-today-name">
                      {t("explore.record.pair", { body: p.body, property: p.property.replace(/_/g, " ") })}
                      {at ? <span className="ex-quiet"> · {t("explore.record.pair_at", { t: `${fmtNum(at.v, locale, at.digits)} °C` })}</span> : null}
                    </p>
                    <div className="ex-two">
                      {(
                        [
                          [t("explore.record.then"), p.saved],
                          [t("explore.record.now"), p.today],
                        ] as const
                      ).map(([k2, s]) => (
                        <div key={k2}>
                          <span className="ex-k">{k2}</span>
                          <span className="ex-two-n num" title={s.value === null ? undefined : String(s.value)}>
                            {side(s)}
                          </span>
                          <span className="ex-quiet">
                            {[s.word, s.source].filter(Boolean).join(" · ")}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
              {otherSaid.map((s, k) => (
                <p key={`s${k}`} className="ex-said" data-mismatch="said">
                  {tx(s)}
                </p>
              ))}
            </section>
          ) : i ? (
            <p className="ex-quiet" data-mismatch="none">
              {t("explore.record.no_mismatch")}
            </p>
          ) : null}

          <section className="ex-sec" data-who={blocks.length ? "solver" : "app"}>
            <h2 className="ex-h2">{t("explore.record.who")}</h2>
            {blocks.length ? (
              blocks.map(([b, p]) => {
                const entries = p && typeof p === "object" && !Array.isArray(p) ? Object.entries(p) : [["", p] as [string, unknown]];
                const solver = entries.find(([k]) => k === "solver");
                return (
                  <div key={b} className="ex-who">
                    <p className="ex-who-head">
                      <span className="ex-who-solver">{solver ? String(solver[1]) : t("explore.record.no_solver_named")}</span>
                      {expert ? <span className="ex-quiet num">{b}</span> : null}
                    </p>
                    <dl className="ex-facts">
                      {entries
                        .filter(([k]) => k !== "solver")
                        .map(([k, v]) => (
                          <div key={k}>
                            <dt>{keyWord(k)}</dt>
                            <dd className="num">{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
                          </div>
                        ))}
                      {["build", "data_library"]
                        .filter((k) => !entries.some(([e]) => e === k || (k === "data_library" && e === "library")))
                        .map((k) => (
                          <div key={k}>
                            <dt>{keyWord(k)}</dt>
                            <dd className="ex-quiet">{t("explore.record.not_recorded")}</dd>
                          </div>
                        ))}
                    </dl>
                  </div>
                );
              })
            ) : (
              <p className="ex-said">{t("explore.record.by_app")}</p>
            )}
          </section>

          <section className="ex-sec">
            <h2 className="ex-h2">{t("explore.record.calls")}</h2>
            <EngineTimeline folder={run.folder} calls={calls.data} error={calls.error} />
          </section>

          <section className="ex-sec">
            <h2 className="ex-h2">{t("explore.record.identity")}</h2>
            <dl className="ex-facts ex-facts-2">
              <div>
                <dt>{t("explore.record.commit")}</dt>
                <dd className="num ex-hash">{app?.commit ?? t("explore.not_known")}</dd>
              </div>
              <div>
                <dt>{t("explore.record.changed")}</dt>
                <dd>{app?.changed === null || app?.changed === undefined ? t("explore.not_known") : app.changed ? t("explore.yes") : t("explore.no")}</dd>
              </div>
              <div>
                <dt>{t("explore.record.digest")}</dt>
                <dd className="num ex-hash">{i?.study_digest ?? run.open.record.study_digest}</dd>
              </div>
              <div>
                <dt>{t("explore.record.saved")}</dt>
                <dd className="num">{fmtStamp(i?.saved_at ?? run.open.record.saved_at, locale)}</dd>
              </div>
              {(["run.json", "study.json", "fields.vtkhdf"] as const).map((f) => {
                const h = i?.sha256?.[f];
                return (
                  <div key={f} data-sha={f}>
                    <dt className="num">{f}</dt>
                    <dd className="num ex-hash" title={h?.path}>
                      {h ? (
                        <>
                          {h.sha256} <span className="ex-quiet">· {t("explore.record.bytes", { n: fmtNum(h.bytes, locale, 12) })}</span>
                        </>
                      ) : (
                        <span className="ex-quiet">{f === "fields.vtkhdf" ? t("explore.record.no_fields_file") : t("explore.not_known")}</span>
                      )}
                    </dd>
                  </div>
                );
              })}
            </dl>
          </section>

          <section className="ex-sec">
            <h2 className="ex-h2">{t("explore.record.ran_on")}</h2>
            {bodies.length ? (
              bodies.map(([name, b]) => (
                <div key={name} className="ex-ranon" data-ran-on={name}>
                  <p className="ex-ranon-head">
                    <span className="ex-ranon-name">{name}</span>
                    <span className="ex-quiet">{b.mixture?.label}</span>
                  </p>
                  <p className="ex-ranon-line">
                    <span>
                      <span className="ex-k">{t("explore.record.start_t")}</span> <Value v={b.temperature} unit="K" prov={{ source: t("explore.prov.record"), detail: name }} />
                    </span>
                    <span>
                      <span className="ex-k">{t("explore.record.density")}</span> <Value v={b.density} unit="g/cm³" prov={{ source: t("explore.prov.record"), detail: name }} />
                    </span>
                    <span>
                      <span className="ex-k">{t("explore.record.phase")}</span> {b.phase} <span className="ex-quiet">· {b.phase_by}</span>
                    </span>
                  </p>
                  <p className="ex-quiet ex-mix num">{(b.mixture?.components ?? []).map(([el, f]) => `${el} ${fmtNum(f * 100, locale, 3)}%`).join(" · ")}</p>
                  <table className="ex-table">
                    <thead>
                      <tr>
                        <th>{t("explore.record.property")}</th>
                        <th>{t("explore.record.value")}</th>
                        <th>{t("explore.record.tier")}</th>
                        <th>{t("explore.record.source")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {b.rows.map((r) => {
                        const at = shown(r.at, "K", locale, "");
                        return (
                          <tr key={r.property}>
                            <td>{r.property.replace(/_/g, " ")}</td>
                            <td className="num" title={r.value === null ? undefined : `${r.value} ${r.unit}`}>
                              {r.value === null ? t("explore.not_known") : `${fmtNum(r.value, locale, 4)} ${r.unit}`}
                              {r.curve ? <span className="ex-quiet"> · {t("explore.record.read_at", { t: `${fmtNum(at.v, locale, at.digits)} °C` })}</span> : null}
                            </td>
                            <td className="num">{r.word}</td>
                            <td>
                              {r.source}
                              {r.note ? <span className="ex-quiet ex-note"> {r.note}</span> : null}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              ))
            ) : (
              <p className="ex-quiet">{t("explore.record.no_materials")}</p>
            )}
          </section>

          <section className="ex-sec">
            <h2 className="ex-h2">{t("explore.record.limits")}</h2>
            {run.open.goals.map((g) => (
              <div key={g.goal} className="ex-limit">
                <p className="ex-limit-ask">{g.ask || run.sentence}</p>
                {g.limit.judged ? (
                  <p className="ex-said">
                    {tx(g.limit.judged.describe)} <span className="ex-quiet">· {tx(g.limit.source_words)}</span>
                  </p>
                ) : (
                  <p className="ex-quiet">{t("explore.record.no_limit")}</p>
                )}
                {g.limit.said ? <p className="ex-said">{tx(g.limit.said)}</p> : null}
                {g.limit.shown.map((s, k) => (
                  <p key={k} className="ex-quiet">
                    {s.source}: {tx(s.describe)}
                  </p>
                ))}
              </div>
            ))}
          </section>

          <Exports run={run} />
        </div>
      </article>
    </div>
  );
}


const MAIN_FILES = /^(request\.json|response\.json|solver\.log|worker\.log)$/;

function EngineTimeline({ folder, calls, error }: { folder: string; calls: EngineCalls | null; error: string | null }) {
  const { t, locale } = useSettings();
  const [open, setOpen] = useState<string | null>(null);
  if (error) return <p className="refusal">{error}</p>;
  if (!calls) return <p className="ex-quiet">{t("explore.loading.record")}</p>;
  if (!calls.calls.length)
    return (
      <div data-calls="none">
        <p className="ex-said">{t("explore.record.no_calls")}</p>
      </div>
    );
  return (
    <ol className="ex-timeline" data-calls={calls.calls.length}>
      {calls.calls.map((c) => (
        <li key={c.folder}>
          <button type="button" className="ex-call" aria-expanded={open === c.folder} data-call={c.name} onClick={() => setOpen(open === c.folder ? null : c.folder)}>
            <span className="ex-call-dot" aria-hidden="true" />
            <span className="num">{fmtStamp(c.time, locale)}</span>
            <span>{c.engine ?? t("explore.record.engine_unnamed")}</span>
            {c.usage ? <span className="ex-quiet">{usageWord(t, c.usage)}</span> : null}
            <span className="ex-quiet">{t("explore.record.files", { n: c.files.length })}</span>
          </button>
          {open === c.folder ? <CallFiles folder={folder} call={c} /> : null}
        </li>
      ))}
    </ol>
  );
}

function usageWord(t: (k: MessageKey) => string, usage: string): string {
  return usage === "per_step" ? t("explore.record.usage.per_step") : usage === "once" ? t("explore.record.usage.once") : usage.replace(/_/g, " ");
}

function CallFiles({ folder, call: c }: { folder: string; call: EngineCall }) {
  const { t, locale } = useSettings();
  const texts = [...(c.text_files ?? [])].sort((a, b) => Number(MAIN_FILES.test(b.file)) - Number(MAIN_FILES.test(a.file)));
  const textSet = new Set(texts.map((f) => f.file));
  const [file, setFile] = useState<string | null>(null);
  const read = useAsk(() => (file ? call<CallFile>(folder, "result.engine_call_file", { call: c.name, file, max_bytes: 65536 }) : Promise.resolve(null)), [folder, c.name, file]);
  return (
    <div className="ex-call-body">
      <div className="ex-chips" role="group" aria-label={t("explore.record.open_file")}>
        {texts.map((f) => (
          <button key={f.file} type="button" className={`ex-chip ${file === f.file ? "is-on" : ""}`} aria-pressed={file === f.file} data-file={f.file} onClick={() => setFile(file === f.file ? null : f.file)}>
            {f.file} <span className="ex-chip-n num">{fmtNum(f.bytes, locale, 12)} B</span>
          </button>
        ))}
      </div>
      {c.files.filter((f) => !textSet.has(f)).length ? (
        <p className="ex-quiet num">
          {t("explore.record.other_files")}: {c.files.filter((f) => !textSet.has(f)).join(" · ")}
        </p>
      ) : null}
      {file ? (
        read.error ? (
          <p className="refusal">{read.error}</p>
        ) : read.data ? (
          <>
            <pre className="ex-file num" data-file-open={file} tabIndex={0} aria-label={file}>
              {read.data.text}
            </pre>
            <p className="ex-quiet">
              {read.data.truncated ? t("explore.record.truncated", { n: fmtNum(read.data.returned, locale, 12), of: fmtNum(read.data.bytes, locale, 12) }) : t("explore.record.whole", { n: fmtNum(read.data.bytes, locale, 12) })}
            </p>
          </>
        ) : (
          <p className="ex-quiet">{t("explore.loading.record")}</p>
        )
      ) : null}
    </div>
  );
}

function Exports({ run }: { run: RunData }) {
  const { t, tx } = useSettings();
  const suggested = useMemo(() => joinPath(run.open.run_folder ?? run.folder, "exports"), [run]);
  const [out, setOut] = useState(suggested);
  const [state, setState] = useState<{ busy: string | null; written: string[]; error: string | null }>({ busy: null, written: [], error: null });
  useEffect(() => setOut(suggested), [suggested]);
  const absolute = /^([a-zA-Z]:[\\/]|\\\\|\/)/.test(out.trim());
  const write = async (what: string) => {
    setState((p) => ({ ...p, busy: what, error: null }));
    try {
      const r = await call<{ written: string[] }>(run.folder, "result.export", { out: out.trim(), what });
      setState((p) => ({ busy: null, written: [...p.written, ...r.written.filter((w) => !p.written.includes(w))], error: r.written.length ? null : t("explore.export.nothing") }));
    } catch (e) {
      const tt: Txt | null = txtOf(e);
      setState((p) => ({ ...p, busy: null, error: tt ? tx(tt) : String(e) }));
    }
  };
  return (
    <section className="ex-sec ex-exports">
      <h2 className="ex-h2">{t("explore.record.exports")}</h2>
      <TextInput id="ex-out" label={t("explore.export.folder")} value={out} onChange={(e) => setOut(e.target.value)} error={absolute ? null : t("explore.export.absolute")} />
      <div className="ex-actions">
        <Button variant="secondary" busy={state.busy === "report"} disabled={!absolute || !!state.busy} onClick={() => void write("report")}>
          {t("explore.export.report")}
        </Button>
        <Button variant="secondary" busy={state.busy === "csv"} disabled={!absolute || !!state.busy} onClick={() => void write("csv")}>
          {t("explore.export.csv")}
        </Button>
        <Button variant="secondary" busy={state.busy === "paraview"} disabled={!absolute || !!state.busy} onClick={() => void write("paraview")}>
          {t("explore.export.paraview")}
        </Button>
        <Button variant="primary" busy={state.busy === "all"} disabled={!absolute || !!state.busy} onClick={() => void write("all")}>
          {t("explore.export.all")}
        </Button>
      </div>
      {state.error ? <p className="refusal">{state.error}</p> : null}
      {state.written.length ? (
        <>
          <p className="ex-k">{t("explore.export.written")}</p>
          <ul className="ex-written num" data-written={state.written.length}>
            {state.written.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}
