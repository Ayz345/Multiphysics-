/**
 * D1 Launch: a small card. Where the run is
 * saved (the runs root from service.settings, changeable for this session),
 * the free disk there as a bar, what will run (C4's run count and cost
 * classes, nothing invented: the core makes no time or disk estimate), and
 * one button. C -> D: C4's three boxes fold into this card.
 */
import { motion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, Refused } from "../../api";
import type { MessageKey } from "../../i18n";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { costWord } from "../../i18n/levels";
import { useBottom, useDetail } from "../../app/shell";
import { CardHeader, ErrorState, GlassCard, LoadingState } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { contractOf } from "../model/shapes";
import type { ScreenProps } from "../types";
import { bytes } from "./format";
import { backOut, CURSOR } from "./nav";
import { runStore, useCurrentRun, type FoldBox } from "./store";
import type { Disk, Status } from "./types";

type Where = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; root: string; disk: Disk | null };

export function D1Launch({ flow: data }: ScreenProps) {
  const flow = useFlow();
  const run = useCurrentRun();
  const { t, tx, txWith, locale } = useSettings();
  const m = useMotionPresets();
  const contract = run.contract ?? contractOf(data);
  const [where, setWhere] = useState<Where>({ state: "loading" });
  const [refusal, setRefusal] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const card = useRef<HTMLElement>(null);

  const read = useCallback(async (root?: string) => {
    setWhere({ state: "loading" });
    try {
      const s = root ? (await api.call<{ settings: { runs_root: string } }>("service.set_settings", { runs_root: root })).settings : (await api.call<{ settings: { runs_root: string } }>("service.settings")).settings;
      const listed = await api.call<{ root: string; disk: Disk | null }>("run.list", { root: s.runs_root });
      setWhere({ state: "ready", root: s.runs_root, disk: listed.disk ?? null });
    } catch (e) {
      if (e instanceof Refused) {
        setRefusal(tx(e.text));
        void read();
        return;
      }
      setWhere({ state: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, [tx]);

  useEffect(() => {
    void read();
  }, [read]);

  // the system stays where C4 left it, on the right of the card, at full strength
  useEffect(() => {
    stage.preset("frame");
  }, []);

  const start = async () => {
    if (busy || where.state !== "ready") return;
    setBusy(true);
    setRefusal(null);
    try {
      const r = await api.call<{ folder: string; status: Status }>("run.start", { root: where.root });
      runStore.set({ folder: r.folder, status: r.status, fold: null, arrival: null, opened: null });
      flow.enterPlace(CURSOR.live, { station: "run", detached: flow.place?.detached ?? false });
    } catch (e) {
      setBusy(false);
      setRefusal(e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e));
    }
  };

  // the system's folder dialog (a typed path in a plain browser); the choice holds for this session
  const changeFolder = async () => {
    if (where.state !== "ready") return;
    const p = await api.transport.pickFolder(where.root, t("run.d1.folder"));
    if (p && p !== where.root) {
      setRefusal(null);
      void read(p);
    }
  };

  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: where.state === "ready" && !busy,
    busy,
    continueLabel: t("run.d1.start"),
    hints: ["back"],
    onContinue: () => void start(),
    onBack: () => {
      stage.preset("frame");
      backOut(flow);
    },
  });

  useDetail(
    <section className="facts-section">
      <p className="facts-title">{t("run.d1.detail")}</p>
      <dl className="facts">
        <div className="fact">
          <dt>{t("run.d1.root")}</dt>
          <dd className="num fact-code">{where.state === "ready" ? where.root : "–"}</dd>
        </div>
        <div className="fact">
          <dt>{t("run.d1.layout")}</dt>
          <dd>{t("run.d1.layout.text")}</dd>
        </div>
      </dl>
    </section>,
    `d1-${where.state === "ready" ? where.root : where.state}`,
  );

  const disk = where.state === "ready" ? where.disk : null;
  const used = disk && disk.total_bytes && disk.free_bytes !== null ? 1 - disk.free_bytes / disk.total_bytes : null;
  const fold = run.fold;

  return (
    <div className="run run-d1">
      {fold ? <Fold boxes={fold} target={card} /> : null}
      <div className="run-col">
      <motion.div className="run-d1-col" initial={{ opacity: 0, y: m.reduce ? 0 : 10 }} animate={{ opacity: 1, y: 0, transition: m.reduce ? m.react : { duration: 0.42, delay: fold ? 0.38 : 0.05, ease: [0.22, 1, 0.36, 1] } }}>
        <GlassCard ref={card} width="narrow" className="run-card" aria-labelledby="d1-q">
          <CardHeader id="d1-q" prompt={t("run.d1.q")} why={t("run.d1.why")} size="s" />
          {where.state === "loading" ? <LoadingState label={t("run.d1.loading")} /> : null}
          {where.state === "error" ? <ErrorState title={t("state.error.title")} detail={where.message} retryLabel={t("state.retry")} onRetry={() => void read()} /> : null}
          {where.state === "ready" ? (
            <div className="run-d1-body">
              <div className="run-field">
                <p className="run-k">{t("run.d1.folder")}</p>
                <div className="run-folder">
                  <span className="run-path num" title={where.root}>
                    {where.root}
                  </span>
                  <button type="button" className="run-link" onClick={() => void changeFolder()}>
                    {t("run.d1.change")}
                  </button>
                </div>
                <p className="run-sub">{t("run.d1.new_folder")}</p>
              </div>
              <div className="run-field">
                <p className="run-k">{t("run.d1.disk")}</p>
                {disk && disk.free_bytes !== null ? (
                  <>
                    <div className="run-disk" role="img" aria-label={t("run.disk.free", { free: bytes(disk.free_bytes, locale), total: bytes(disk.total_bytes, locale), drive: disk.drive ?? "" })}>
                      <span style={{ width: `${Math.round((used ?? 0) * 1000) / 10}%` }} />
                    </div>
                    <p className="run-sub num">{t("run.disk.free", { free: bytes(disk.free_bytes, locale), total: bytes(disk.total_bytes, locale), drive: disk.drive ?? "" })}</p>
                  </>
                ) : (
                  <p className="run-sub">{t("run.disk.unknown")}</p>
                )}
              </div>
              <div className="run-field">
                <p className="run-k">{t("run.d1.what")}</p>
                {contract ? (
                  <>
                    <p className="run-what">
                      <span className="num run-what-n">{runsWords(contract.cost as RunCost, t)}</span>
                      <span className="run-what-s">{contract.cost.line ? txWith(contract.cost.line, { slowest: costWord(contract.cost.slowest, t) }) : tx(contract.cost.sentence)}</span>
                    </p>
                    {contract.cost.pieces.length ? (
                      <ul className="run-pieces">
                        {contract.cost.pieces.map((p, i) => (
                          <li key={i}>
                            <span>{tx(p.what)}</span>
                            <span className="tag">{costWord(p.cost, t)}</span>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    <p className="run-sub">{t("run.d1.no_estimate")}</p>
                  </>
                ) : (
                  <p className="run-sub">{t("run.d1.no_contract")}</p>
                )}
              </div>
              {refusal ? (
                <p className="refusal" role="alert">
                  {refusal}
                </p>
              ) : null}
            </div>
          ) : null}
        </GlassCard>
      </motion.div>
      </div>
    </div>
  );
}

/** C -> D: C4's three boxes fold into the launch card and are gone */
function Fold({ boxes, target }: { boxes: FoldBox[]; target: React.RefObject<HTMLElement> }) {
  const [to, setTo] = useState<DOMRect | null>(null);
  useLayoutEffect(() => {
    const el = target.current;
    if (el) setTo(el.getBoundingClientRect());
  }, [target]);
  return (
    <div className="run-fold" aria-hidden="true">
      {boxes.map((b, i) => (
        <motion.div
          key={i}
          className="run-fold-box"
          initial={{ left: b.rect.left, top: b.rect.top - 36, width: b.rect.width, height: b.rect.height, opacity: 1 }}
          animate={
            to
              ? {
                  left: to.left + 24 + i * 6,
                  top: to.top - 36 + 24 + i * 6,
                  width: to.width - 48 - i * 12,
                  height: Math.min(to.height - 48, 220) - i * 12,
                  opacity: [1, 1, 0],
                  transition: { duration: 0.72, delay: i * 0.05, ease: [0.65, 0, 0.35, 1], opacity: { duration: 0.72, delay: i * 0.05, times: [0, 0.6, 1] } },
                }
              : undefined
          }
          onAnimationComplete={() => i === boxes.length - 1 && runStore.set({ fold: null })}
        >
          <motion.span className="run-fold-t" animate={{ opacity: 0, transition: { duration: 0.22 } }}>
            {b.title}
          </motion.span>
        </motion.div>
      ))}
    </div>
  );
}

interface RunCost {
  runs: number;
  /** the runs the study type's own plan makes (the core's count can differ: a sensitivity's baseline, a search) */
  runs_executor?: number | null;
  runs_executor_is?: "exact" | "at_most" | string | null;
}

/** "3 runs", or "at most 14 runs" where only a bound exists */
function runsWords(c: RunCost, t: (k: MessageKey, v?: Record<string, string | number>) => string): string {
  const n = c.runs_executor ?? c.runs;
  if (c.runs_executor_is === "at_most") return t("run.runs.at_most", { n });
  return t(n === 1 ? "run.runs.one" : "run.runs.many", { n });
}
