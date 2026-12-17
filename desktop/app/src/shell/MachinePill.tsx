/**
 * The title bar's "This machine" pill: a neutral white dot and
 * the service's own counts ("69 built-in methods · 1/7 outside engines", from
 * machine.engines: a file lookup, no engine is started). A click opens a
 * 320 px glass summary: each engine on one line with the service's own word
 * for its state (found_words; where the service gives none, its found_state in
 * the app's words), then where runs are kept (service.settings) and a link to
 * the This machine page. No green dot: this is not a pass or a fail.
 * A failed call quiets the pill; nothing else waits on it.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { api, type Txt } from "../api";
import { useSettings } from "../app/settings";
import { useMotionPresets } from "../design/motion";
import { requestMachine } from "../screens/model/handoff";
import type { MessageKey } from "../i18n";

type FoundState = "found" | "partly" | "not_found" | "elsewhere" | "not_looked_up" | "not_checked" | "unusable";
interface EngineRow {
  id: string;
  label: Txt;
  found?: boolean | null;
  found_state?: FoundState | null;
  found_words?: Txt | null;
}
interface Engines {
  engines?: EngineRow[];
  builtin?: { methods_built?: number | null; text?: Txt | null } | null;
}

const stateOf = (e: EngineRow): FoundState => e.found_state ?? (e.found === true ? "found" : e.found === false ? "not_found" : "not_checked");

/** the machine's engines, read once per window (shared by the pill and anything else that asks) */
let cache: Promise<Engines> | null = null;
function engines(): Promise<Engines> {
  if (!cache) cache = api.call<Engines>("machine.engines").catch((e) => {
    cache = null;
    throw e;
  });
  return cache;
}

export function MachinePill() {
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const [data, setData] = useState<Engines | null>(null);
  const [open, setOpen] = useState(false);
  const [runsRoot, setRunsRoot] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let dead = false;
    engines().then(
      (r) => !dead && setData(r),
      () => undefined,
    );
    return () => {
      dead = true;
    };
  }, []);

  // where runs are kept: asked when the summary opens
  useEffect(() => {
    if (!open) return;
    let dead = false;
    api.call<{ settings?: { runs_root?: string } }>("service.settings").then(
      (r) => !dead && setRunsRoot(r.settings?.runs_root ?? null),
      () => undefined,
    );
    return () => {
      dead = true;
    };
  }, [open]);

  // Esc and a click outside close it (Esc is taken before the shell's Back)
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      setOpen(false);
      root.current?.querySelector<HTMLElement>(".machine-pill")?.focus();
    };
    const down = (e: PointerEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener("keydown", key, true);
    window.addEventListener("pointerdown", down);
    return () => {
      window.removeEventListener("keydown", key, true);
      window.removeEventListener("pointerdown", down);
    };
  }, [open]);

  const list = data?.engines ?? [];
  const built = typeof data?.builtin?.methods_built === "number" ? data.builtin.methods_built : null;
  if (!data || (!list.length && built === null)) return null;
  const found = list.filter((e) => stateOf(e) === "found").length;
  const parts: string[] = [];
  if (built !== null) parts.push(t(built === 1 ? "shell.machine.builtin.one" : "shell.machine.builtin", { n: built }));
  if (list.length) parts.push(t("shell.machine.engines", { found, total: list.length }));
  const worded = (s: FoundState) => (s === "found" || s === "not_found" || s === "unusable" ? s : "not_checked");
  const said = (e: EngineRow) => (e.found_words ? tx(e.found_words) : t(`shell.machine.state.${worded(stateOf(e))}` as MessageKey));

  return (
    <div className="machine" ref={root}>
      <button type="button" className={`machine-pill ${open ? "is-on" : ""}`} aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen((o) => !o)} title={t("shell.machine.title")}>
        <span className="machine-dot" aria-hidden="true" />
        <span className="num-free">{parts.join(", ")}</span>
      </button>
      <AnimatePresence>
        {open ? (
          <motion.div className="glass machine-pop" role="dialog" aria-label={t("shell.machine.title")} {...m.pop}>
            <p className="machine-pop-t">{t("shell.machine.title")}</p>
            {data.builtin?.text ? <p className="machine-pop-sub">{tx(data.builtin.text)}</p> : null}
            <ul className="machine-list">
              {list.map((e) => (
                <li key={e.id} className="machine-row">
                  <span className="machine-row-name" title={tx(e.label)}>
                    {tx(e.label).split(" - ")[0]}
                  </span>
                  <span className="machine-row-state">{said(e)}</span>
                </li>
              ))}
            </ul>
            <div className="machine-foot">
              <p className="machine-runs">
                <span className="machine-runs-k">{t("shell.machine.runs")}</span>
                <span className="machine-runs-v num" title={runsRoot ?? undefined}>
                  {runsRoot ? shortPath(runsRoot) : "…"}
                </span>
              </p>
              <button
                type="button"
                className="machine-link"
                onClick={() => {
                  setOpen(false);
                  requestMachine();
                }}
              >
                {t("shell.machine.page")}
              </button>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

/** a long folder by its last three parts (the whole one on hover) */
function shortPath(p: string): string {
  const sep = p.includes("\\") ? "\\" : "/";
  const parts = p.split(/[\\/]/);
  return parts.length > 4 ? `${parts[0]}${sep}…${sep}${parts.slice(-3).join(sep)}` : p;
}
