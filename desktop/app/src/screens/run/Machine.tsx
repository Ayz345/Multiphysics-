/**
 * This machine: the engines as cards, as
 * machine.engines lists them - what each is, what it needs, its cost class,
 * whether this study uses it. Whether an engine is found is not known here:
 * the service does not run the check (it can start WSL, Docker or the solver's
 * own Python) and says so; the card shows that, not a guess. What is known of
 * the machine itself (WSL and Docker on the PATH, the process fence) is said
 * once above the cards.
 */
import { motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import { api, type Json, type Txt } from "../../api";
import { openRun } from "./nav";
import type { Status } from "./types";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail } from "../../app/shell";
import { Button, ErrorState, LoadingState } from "../../components";
import type { MessageKey } from "../../i18n";
import { useMotionPresets } from "../../design/motion";
import type { ScreenProps } from "../types";
import { stage } from "../../stage/Stage";
import { useStageLayer } from "../../stage/layers";
import type { Engine, Machine } from "./types";

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; m: Machine };

export function MachineScreen(_: ScreenProps) {
  const flow = useFlow();
  // a page of cards: the system steps out from behind them
  const L = useStageLayer("run-machine");
  const names = [...new Set([...stage.bodyIds(), ...(flow.scene?.bodies ?? []).map((b) => b.name)])].join("|");
  useEffect(() => {
    const hide: Record<string, { hidden: boolean }> = {};
    for (const n of names.split("|").filter(Boolean)) hide[n] = { hidden: true };
    L.style(hide);
  }, [names]); // eslint-disable-line react-hooks/exhaustive-deps
  const { t, tx } = useSettings();
  const mp = useMotionPresets();
  const [load, setLoad] = useState<Load>({ state: "loading" });

  const read = useCallback(async () => {
    setLoad({ state: "loading" });
    try {
      setLoad({ state: "ready", m: await api.call<Machine>("machine.engines") });
    } catch (e) {
      setLoad({ state: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, []);
  useEffect(() => {
    void read();
  }, [read]);
  // the service's setting for which solvers it starts (service.settings fence_mode: all / native / off)
  const [fence, setFence] = useState<string | null>(null);
  // where runs are kept, in the service's words (it warns when the folder syncs to the cloud); another can be chosen for this session
  const [runsNote, setRunsNote] = useState<Txt | null>(null);
  const [runsRoot, setRunsRoot] = useState<string | null>(null);
  type Settings = { settings: { fence: unknown; fence_mode?: string; runs_root: string }; runs_root_note?: Txt };
  const readSettings = useCallback((r: Settings) => {
    setFence(r.settings.fence_mode ?? String(r.settings.fence));
    setRunsRoot(r.settings.runs_root);
    setRunsNote(r.runs_root_note ?? null);
  }, []);
  useEffect(() => {
    api.call<Settings>("service.settings").then(readSettings, () => undefined);
  }, [readSettings]);
  // runs kept before 3da6266 in the old folder (Documents\Multiphysics\runs): one quiet line when there are any, and their list on asking
  const [legacy, setLegacy] = useState<{ path: string; runs: number } | null>(null);
  const [legacyRuns, setLegacyRuns] = useState<Status[] | null>(null);
  useEffect(() => {
    api.call<{ legacy_root?: { path: string; exists: boolean; runs: number } }>("run.list").then(
      (r) => setLegacy(r.legacy_root && r.legacy_root.exists && r.legacy_root.runs > 0 ? { path: r.legacy_root.path, runs: r.legacy_root.runs } : null),
      () => undefined,
    );
  }, []);
  const showLegacy = async () => {
    if (!legacy) return;
    const r = await api.call<{ runs: Status[] }>("run.list", { root: legacy.path });
    setLegacyRuns(r.runs ?? []);
  };
  const chooseRuns = async () => {
    const p = await api.transport.pickFolder(runsRoot ?? undefined, t("run.d1.folder"));
    if (!p || p === runsRoot) return;
    await api.call("service.set_settings", { runs_root: p });
    readSettings(await api.call<Settings>("service.settings"));
  };

  useBottom({ showBack: true, showContinue: false, hints: ["back"], onBack: () => (flow.history.length ? flow.back() : flow.goHome()) });

  const m = load.state === "ready" ? load.m : null;
  const uses = new Set((m?.study_uses ?? []).map((u) => (typeof u === "string" ? u : String((u as Record<string, Json>)?.engine ?? (u as Record<string, Json>)?.id ?? ""))));
  useDetail(
    m ? (
      <section className="facts-section run-dsec">
        <p className="facts-title">{t("run.m.detail")}</p>
        <dl className="facts">
          <div className="fact">
            <dt>{t("run.m.fence")}</dt>
            <dd className="num fact-code">{m.fence.policy}</dd>
          </div>
          {Object.entries(m.on_path).map(([k, v]) => (
            <div key={k} className="fact">
              <dt>{t("run.m.on_path.k", { what: k })}</dt>
              <dd className="num fact-code">{String(v)}</dd>
            </div>
          ))}
          {m.engines.map((e) => (
            <div key={e.id} className="fact">
              <dt>{tx(e.label)}</dt>
              {e.note ? <dd>{tx(e.note)}</dd> : null}
              <dd className="num fact-code">{e.check.method}</dd>
            </div>
          ))}
        </dl>
      </section>
    ) : null,
    `machine-${load.state}`,
  );

  return (
    <div className="run run-machine">
      <motion.header className="run-m-head text-scrim" {...mp.fade}>
        <h1 className="question question-s">{t("run.m.q")}</h1>
        <p className="why">{t("run.m.why")}</p>
        {m?.fence && (m.fence as { words?: Txt }).words ? (
          <p className="run-m-fence">{tx((m.fence as { words?: Txt }).words!)}</p>
        ) : fence !== null ? (
          <p className="run-m-fence">{t(fenceWord(fence))}</p>
        ) : null}
        {legacy ? (
          <div className="run-m-fence">
            {t(legacy.runs === 1 ? "run.m.legacy.one" : "run.m.legacy", { n: legacy.runs, path: legacy.path })}{" "}
            {legacyRuns ? null : (
              <button type="button" className="run-link" onClick={() => void showLegacy()}>
                {t("run.m.legacy.show")}
              </button>
            )}
            {legacyRuns ? (
              <ul className="run-m-legacy">
                {legacyRuns.map((s) => (
                  <li key={s.folder}>
                    <button type="button" className="run-link" onClick={() => openRun(flow, s, { detached: true })}>
                      {typeof s.ask === "string" && s.ask ? s.ask : (s.title ?? s.folder)}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
        {runsNote ? (
          <p className="run-m-fence">
            {tx(runsNote)}{" "}
            <button type="button" className="run-link" onClick={() => void chooseRuns()}>
              {t("run.m.runs.choose")}
            </button>
          </p>
        ) : null}
      </motion.header>
      {load.state === "loading" ? (
        <div className="run-m-state">
          <LoadingState label={t("run.m.loading")} />
        </div>
      ) : null}
      {load.state === "error" ? (
        <div className="run-m-state">
          <ErrorState title={t("state.error.title")} detail={load.message} retryLabel={t("state.retry")} onRetry={() => void read()} />
        </div>
      ) : null}
      {m?.builtin?.text ? (
        <p className="run-m-builtin text-scrim" title={m.builtin.not_claimed ? tx(m.builtin.not_claimed) : undefined}>
          {tx(m.builtin.text)}
        </p>
      ) : null}
      {m ? (
        <ul className="run-engines">
          {m.engines.map((e, i) => (
            <motion.li key={e.id} initial={{ opacity: 0, y: mp.reduce ? 0 : 10 }} animate={{ opacity: 1, y: 0, transition: mp.reduce ? mp.react : { duration: 0.35, delay: 0.05 + i * 0.04 } }}>
              <EngineCard e={e} used={uses.has(e.id)} onListing={(next) => setLoad({ state: "ready", m: next })} />
            </motion.li>
          ))}
        </ul>
      ) : null}
      {m && !m.engines.length ? <p className="run-m-state">{t("run.m.none")}</p> : null}
      {m ? <p className="run-m-note">{t("run.m.note")}</p> : null}
    </div>
  );
}

type Check = { state: "idle" } | { state: "checking" } | { state: "done"; r: CheckResult } | { state: "error"; message: string };

interface CheckStep {
  step: "wsl" | "version" | "file" | "command";
  ok: boolean;
  said?: Txt | null;
  program?: string;
  key?: string;
  path?: string;
}

interface CheckResult {
  engine: string;
  checked: boolean;
  runs_where?: string | null;
  usable?: boolean | null;
  said?: Txt | null;
  why?: Txt | null;
  at?: string;
  steps?: CheckStep[];
}

/** where an engine runs, in words a person reads */
/** what checking it would start, as a name */
function startWords(w: string | null | undefined): string {
  return w === "docker" ? "Docker" : "WSL";
}

function whereWords(w: string | null | undefined, t: (k: MessageKey) => string): string {
  if (!w) return t("run.m.unknown");
  if (w === "native") return t("run.m.where.native");
  if (w === "wsl") return t("run.m.where.wsl");
  if (w === "docker") return t("run.m.where.docker");
  return w;
}

const FROM: Record<string, MessageKey> = {
  connection: "run.m.from.connection",
  path: "run.m.from.path",
  tools_solvers: "run.m.from.tools_solvers",
  engines_python: "run.m.from.engines_python",
  own_python: "run.m.from.own_python",
  g4build: "run.m.from.g4build",
};

const WHAT: Record<string, MessageKey> = {
  program: "run.m.what.program",
  package: "run.m.what.package",
  python: "run.m.what.python",
  geant4: "run.m.what.geant4",
};

/** what was looked for, each by its own kind and name (a package and a program may share one name) */
function missingNames(list: { what: string; name: string }[], t: (k: MessageKey, v?: Record<string, string>) => string): string {
  return list.map((m) => (WHAT[m.what] ? t(WHAT[m.what], { name: m.name }) : m.name)).join(", ");
}

/** a time the service stamped, as the clock on this computer shows it */
function shownTime(at: string | undefined, locale: string): string | null {
  if (!at) return null;
  const d = new Date(at);
  return Number.isNaN(d.getTime()) ? at : d.toLocaleString(locale === "tr" ? "tr-TR" : "en-GB", { dateStyle: "short", timeStyle: "short" });
}

/**
 * One engine, as three things kept apart: what is found on this computer by its files, what this
 * study's connection names (and what may be offered for it), and what a check the person pressed ran.
 * "Found" is never shown as "works": a file that is there has not been run.
 */
function EngineCard({ e, used, onListing }: { e: Engine; used: boolean; onListing: (m: Machine) => void }) {
  const { t, tx, locale } = useSettings();
  const [check, setCheck] = useState<Check>({ state: "idle" });
  const [declined, setDeclined] = useState<Set<string>>(new Set());
  const [taking, setTaking] = useState<string | null>(null);
  const [offerError, setOfferError] = useState<string | null>(null);
  const wheres = [...new Set((e.uses ?? []).map((u) => u.runs_where).filter((w): w is string => !!w))];
  const container = wheres.find((w) => w === "wsl" || w === "docker") ?? null;
  // a use that runs in WSL is checked there only on its own button; Docker never
  const wslUse = (e.uses ?? []).find((u) => u.runs_where === "wsl")?.use ?? null;
  const nativeUse = (e.uses ?? []).find((u) => u.runs_where === "native")?.use ?? null;
  const canCheck = !!e.check_here && !(e.check_here.native_only && container && !wheres.includes("native"));
  const last = check.state === "done" ? check.r : (e.check_here?.last as CheckResult | null | undefined) ?? null;
  const here = e.here ?? null;
  const conn = e.connection ?? null;
  const run = async (startWsl: boolean) => {
    setCheck({ state: "checking" });
    try {
      const use = startWsl ? wslUse : nativeUse ?? e.uses?.[0]?.use;
      const r = await api.call<CheckResult>("machine.check", { engine: e.id, ...(use ? { use } : {}), ...(startWsl ? { start_wsl: true } : {}) });
      setCheck({ state: "done", r });
    } catch (err) {
      setCheck({ state: "error", message: err instanceof Error ? err.message : String(err) });
    }
  };
  const take = async (offer: string) => {
    setTaking(offer);
    setOfferError(null);
    try {
      onListing(await api.call<Machine>("machine.accept_offer", { offer }));
    } catch (err) {
      setOfferError(err instanceof Error ? err.message : String(err));
    } finally {
      setTaking(null);
    }
  };
  const missingHere = (here?.missing ?? []).filter((m) => !m.runs_where);
  const missingThere = (here?.missing ?? []).filter((m) => !!m.runs_where);
  return (
    <article className="run-engine" aria-labelledby={`eng-${e.id}`}>
      <header className="run-engine-h">
        <h2 id={`eng-${e.id}`} className="run-engine-t">
          {tx(e.label)}
        </h2>
        {used ? <span className="tag">{t("run.m.used")}</span> : null}
      </header>

      <section className="run-engine-part" aria-label={t("run.m.here")}>
        <p className="run-engine-k">{t("run.m.here")}</p>
        {here ? (
          <>
            <p className={`run-engine-said run-found ${here.state === "found" ? "is-yes" : here.state === "not_found" ? "is-no" : ""}`}>{tx(here.words)}</p>
            {here.items.length ? (
              <ul className="run-engine-items">
                {here.items.map((i) => (
                  <li key={`${i.what}:${i.path}`} title={i.path}>
                    <span className="run-engine-item">
                      {i.name}
                      {i.version ? <span className="num"> {i.version}</span> : null}
                    </span>
                    <span className="run-sub"> {FROM[i.from] ? t(FROM[i.from]) : i.from}</span>
                    {i.base_missing ? <span className="refusal"> {t("run.m.base_missing", { path: i.base_missing })}</span> : null}
                    <span className="run-engine-path num">{i.path}</span>
                  </li>
                ))}
              </ul>
            ) : null}
            {missingHere.length ? <p className="run-sub">{t("run.m.missing", { names: missingNames(missingHere, t) })}</p> : null}
            {missingThere.length ? (
              <p className="run-sub">{t("run.m.missing.elsewhere", { where: whereWords(missingThere[0].runs_where, t), names: missingNames(missingThere, t) })}</p>
            ) : null}
          </>
        ) : (
          <p className="run-engine-said">{e.found_words ? tx(e.found_words) : t("run.m.not_checked")}</p>
        )}
      </section>

      {conn ? (
        <section className="run-engine-part" aria-label={t("run.m.conn")}>
          <p className="run-engine-k">{t("run.m.conn")}</p>
          {conn.words ? <p className="run-engine-said run-sub">{tx(conn.words)}</p> : null}
          {conn.uses.map((u) => (
            <div key={u.use} className="run-engine-use">
              <p className={`run-engine-said ${u.state === "complete" ? "" : "run-found is-no"}`}>{u.said ? tx(u.said) : u.state === "complete" ? t("run.m.conn.complete") : null}</p>
              {u.dead.map((d) => (
                <p key={d.field} className="run-engine-said refusal">
                  {tx(d.said)}
                </p>
              ))}
              {u.offers
                .filter((o) => !declined.has(o.id))
                .map((o) => (
                  <div key={o.id} className="run-engine-offer">
                    <p className="run-engine-said">
                      {tx(o.words)} <span className="run-sub">({FROM[o.from] ? t(FROM[o.from]) : o.from})</span>
                    </p>
                    <Button onClick={() => void take(o.id)} busy={taking === o.id} disabled={!!taking}>
                      {t("run.m.offer.use")}
                    </Button>
                    <button type="button" className="run-link" onClick={() => setDeclined(new Set([...declined, o.id]))}>
                      {t("run.m.offer.no")}
                    </button>
                  </div>
                ))}
            </div>
          ))}
          {offerError ? <p className="refusal">{offerError}</p> : null}
        </section>
      ) : null}

      <section className="run-engine-part" aria-label={t("run.m.checked")}>
        <p className="run-engine-k">{t("run.m.checked")}</p>
        <div className="run-engine-check">
          {wslUse ? (
            <>
              <Button onClick={() => void run(true)} busy={check.state === "checking"} disabled={check.state === "checking"}>
                {t("run.m.check.wsl")}
              </Button>
              <p className="run-sub">{t("run.m.check.wsl.note")}</p>
            </>
          ) : canCheck && here?.state !== "elsewhere" ? (
            <Button onClick={() => void run(false)} busy={check.state === "checking"} disabled={check.state === "checking"}>
              {t("run.m.check")}
            </Button>
          ) : here?.state === "elsewhere" && here.runs_where === "wsl" ? (
            <p className="run-sub">{t("run.m.check.wsl.no_use")}</p>
          ) : (
            <p className="run-sub">{t("run.m.not_checked_here", { where: startWords(container) })}</p>
          )}
          {check.state === "error" ? <p className="refusal">{check.message}</p> : null}
          {last ? (
            <div className="run-engine-said" role="status">
              <p className="run-engine-said">
                {last.checked ? (last.usable ? t("run.m.check.ready") : t("run.m.check.not_ready")) : t("run.m.not_checked_here", { where: startWords(last.runs_where ?? container) })}
                {last.said ? <span className="run-sub"> {tx(last.said)}</span> : null}
                {shownTime(last.at, locale) ? <span className="run-sub num"> · {t("run.m.check.at", { time: shownTime(last.at, locale)! })}</span> : null}
              </p>
              {last.steps?.length ? (
                <ul className="run-engine-items">
                  {last.steps.map((s, i) => (
                    <li key={i}>
                      <span className="run-engine-item">{t(`run.m.step.${s.step}` as MessageKey)}</span>{" "}
                      <span className={s.ok ? "run-found is-yes" : "run-found is-no"}>
                        {s.step === "file" ? t(s.ok ? "run.m.step.there" : "run.m.step.not_there") : t(s.ok ? "run.m.step.ok" : "run.m.step.no")}
                      </span>
                      {s.said ? <span className="run-sub"> {tx(s.said)}</span> : null}
                      {s.path ? <span className="run-engine-path num">{s.path}</span> : null}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : (
            <p className="run-sub">{t("run.m.check.none")}</p>
          )}
        </div>
      </section>

      <p className="run-engine-line">
        <span className="run-engine-k">{t("run.m.where")}</span>
        <span>{wheres.length ? wheres.map((w) => whereWords(w, t)).join(", ") : t("run.m.where.unknown")}</span>
      </p>
      <p className="run-engine-line">
        <span className="run-engine-k">{t("run.m.cost")}</span>
        <span>{e.cost}</span>
      </p>
      {e.needs.length ? (
        <p className="run-engine-line">
          <span className="run-engine-k">{t("run.m.needs")}</span>
          <span>{e.needs.join(", ")}</span>
        </p>
      ) : null}
      {e.note ? (
        <p className="run-engine-note" title={tx(e.note)}>
          {tx(e.note)}
        </p>
      ) : null}
    </article>
  );
}

/** the service's safety setting for the programs it starts, in plain words (the setting lasts while the service runs) */
function fenceWord(fence: string): "run.m.fence.all" | "run.m.fence.native" | "run.m.fence.off" {
  const p = fence.toLowerCase();
  if (p === "native") return "run.m.fence.native";
  if (p === "off" || p === "false") return "run.m.fence.off";
  return "run.m.fence.all";
}
