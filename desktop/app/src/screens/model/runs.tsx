/**
 * How many runs the study type's executor will actually make
 * (model.executor_runs), not the core's product of the vary entries
 * (Study.run_count): a type that searches (design_point, optimise, calibrate)
 * has only an upper bound, said as "at most N".
 */
import { useEffect, useState } from "react";
import { api } from "../../api";
import { useSettings } from "../../app/settings";

export interface ExecutorRuns {
  core_run_count: number;
  trials: number | null;
  exact: boolean;
  at_most: number | null;
  extra_model_runs: number;
  differs_from_core: boolean;
  ladders_refused?: string[];
  from: string;
}

export type RunsLoad = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: ExecutorRuns };

/** model.executor_runs, asked again whenever `key` changes (the study's vary, samples, type) */
export function useExecutorRuns(key: string): RunsLoad {
  const [s, setS] = useState<RunsLoad>({ state: "loading" });
  useEffect(() => {
    let live = true;
    api.call<ExecutorRuns>("model.executor_runs").then(
      (data) => live && setS({ state: "ready", data }),
      (e) => live && setS({ state: "error", message: e instanceof Error ? e.message : String(e) }),
    );
    return () => {
      live = false;
    };
  }, [key]);
  return s;
}

/** the runs the executor makes, as a person reads it: "12 runs", "at most 14 runs" */
export function runsText(r: ExecutorRuns, t: ReturnType<typeof useSettings>["t"]): string {
  if (!r.exact && r.at_most !== null) return t("model.runs.at_most", { n: r.at_most });
  const n = (r.trials ?? r.core_run_count) + (r.extra_model_runs ?? 0);
  return t(n === 1 ? "model.runs.one" : "model.runs.many", { n });
}

export function RunCount({ runs, fallback }: { runs: RunsLoad; fallback?: number | null }) {
  const { t } = useSettings();
  if (runs.state === "ready") return <>{runsText(runs.data, t)}</>;
  if (runs.state === "loading") return <>{t("model.runs.counting")}</>;
  return <>{fallback !== null && fallback !== undefined ? t(fallback === 1 ? "model.runs.one" : "model.runs.many", { n: fallback }) : t("model.runs.unknown")}</>;
}
