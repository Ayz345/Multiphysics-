/**
 * What lies behind E1's quiet links, as places: the explore package's E2
 * Explore, E3 Record and E4 Side by side, given the current run's folder.
 * Back returns through the history (to E1, or to Home from a dev link). The
 * screens set their own sentence and station (useShellFrame, on the place).
 */
import { useEffect } from "react";
import { useFlow } from "../../app/flow";
import { stage } from "../../stage/Stage";
import { useStageLayer } from "../../stage/layers";
import { CompareScreen, ExploreScreen, RecordScreen } from "../explore";
import type { ScreenProps } from "../types";
import { runStore, useCurrentRun } from "./store";

/** Record and Side by side are pages, not the system: the system leaves the stage behind them (E1 brings it back) */
function useNoSystem() {
  const flow = useFlow();
  const L = useStageLayer("run-beyond");
  // a layer, not setBodies([]): the shell's scene sync may set the study's bodies again behind this page
  const names = [...new Set([...stage.bodyIds(), ...(flow.scene?.bodies ?? []).map((b) => b.name)])].join("|");
  useEffect(() => {
    const hide: Record<string, { hidden: boolean }> = {};
    for (const n of names.split("|").filter(Boolean)) hide[n] = { hidden: true };
    L.style(hide);
    stage.setValueScale(null);
  }, [names]); // eslint-disable-line react-hooks/exhaustive-deps
}

function useBack() {
  const flow = useFlow();
  return () => (flow.history.length ? flow.back() : flow.goHome());
}

export function ExplorePlace(_: ScreenProps) {
  const run = useCurrentRun();
  const back = useBack();
  return <ExploreScreen folder={run.folder ?? ""} onBack={back} start={run.exploreStart ?? undefined} />;
}

export function RecordPlace(_: ScreenProps) {
  useNoSystem();
  const run = useCurrentRun();
  const back = useBack();
  return <RecordScreen folder={run.folder ?? ""} onBack={back} />;
}

export function ComparePlace(_: ScreenProps) {
  useNoSystem();
  const run = useCurrentRun();
  const back = useBack();
  return <CompareScreen folders={run.compare} onBack={back} onPick={(folders) => runStore.set({ compare: folders })} />;
}
