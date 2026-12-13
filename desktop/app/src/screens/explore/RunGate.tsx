/**
 * What every explore screen shows before (or instead of) a run: loading, a run
 * folder that is gone, a run that saved nothing, the service failing. It also
 * sets the skeleton's frame: the run's sentence in the bar, the rail on Answer.
 */
import { useEffect, type ReactNode } from "react";
import { useSettings } from "../../app/settings";
import { useBottom, useShellFrame } from "../../app/shell";
import { ErrorState, GlassCard, LoadingState } from "../../components";
import type { Json, Txt } from "../../api";
import type { MessageKey } from "../../i18n";
import type { RunLoad } from "./data";

export function baseName(folder: string): string {
  const parts = folder.split(/[\\/]+/).filter(Boolean);
  return parts[parts.length - 1] ?? folder;
}

export function useExploreShell(sentence: string | null, onBack: (() => void) | undefined, screen: "e2" | "e3" | "e4") {
  const { t } = useSettings();
  // scoped styles for the shared skeleton on these screens (legend placement, drawer scrim)
  useEffect(() => {
    document.documentElement.dataset.explore = screen;
    return () => {
      delete document.documentElement.dataset.explore;
    };
  }, [screen]);
  useShellFrame({ sentence: sentence ?? t("explore.untitled"), station: "answer" });
  useBottom({ showBack: true, showContinue: false, hints: ["back"], onBack: () => (onBack ? onBack() : history.length > 1 ? history.back() : undefined) });
}

export function RunStateCard({ load, folder }: { load: RunLoad; folder: string }): ReactNode {
  const { t, tx } = useSettings();
  if (load.state === "ready") return null;
  let body: ReactNode;
  if (load.state === "loading") body = <LoadingState label={t("explore.loading.run")} />;
  else if (load.state === "error") body = <ErrorState title={t("state.error.title")} body={t("state.error.body")} detail={load.message} retryLabel={t("state.retry")} onRetry={load.retry} />;
  else if (load.state === "gone")
    body = (
      <div className="ex-state" data-state="gone">
        <p className="ex-state-title">{t("explore.gone.title")}</p>
        <p className="ex-state-body">{t("explore.gone.body")}</p>
        <p className="ex-state-path num">{folder}</p>
        <p className="ex-said">{tx(load.why)}</p>
      </div>
    );
  else {
    const st = load.status;
    const reasons = Array.isArray(st.reasons) ? (st.reasons as unknown as Txt[]) : [];
    const err = st.error && typeof st.error === "object" ? (st.error as unknown as Txt) : null;
    body = (
      <div className="ex-state" data-state="nothing">
        <p className="ex-state-title">{t("explore.nothing.title")}</p>
        <p className="ex-state-body">{t("explore.nothing.body", { state: stateWord(t, st.state) })}</p>
        <p className="ex-state-path num">{folder}</p>
        {err ? <p className="ex-said">{tx(err)}</p> : null}
        {reasons.map((r, i) => (
          <p key={i} className="ex-said">
            {tx(r)}
          </p>
        ))}
      </div>
    );
  }
  return (
    <div className="ex-centre-state">
      <GlassCard width="narrow">{body}</GlassCard>
    </div>
  );
}

function stateWord(t: (k: MessageKey) => string, state: Json | undefined): string {
  const known = ["running", "done", "failed", "cancelled", "interrupted"];
  return typeof state === "string" && known.includes(state) ? t(`home.run.state.${state}` as MessageKey) : String(state ?? "");
}
