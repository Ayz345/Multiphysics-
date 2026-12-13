/**
 * The doors into the Run and Answer stations, mounted once by the shell:
 *   - C4's Run (model/handoff onRunRequested) -> D1, with C4's boxes folding
 *   - C4's "This machine" (onMachineRequested) -> This machine
 *   - Home's run rows (start/runRows onRunOpened) -> D2, or E1 for a finished run
 *   - E1's Explore and Record (./handoff, unless another package takes them) -> E2, E3
 *   - dev links, entered as places like any other: ?run=<folder> (its D2 or E1;
 *     &at=answer forces E1), ?explore=<folder>, ?record=<folder>,
 *     ?compare=<a>,<b> (?compare= alone: the picker)
 */
import { useEffect, useRef } from "react";
import { api } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { onMachineRequested, onRunRequested } from "../model/handoff";
import { onRunOpened } from "../start/runRows";
import { onExploreRequested, onRecordRequested } from "./handoff";
import { CURSOR, openRun, toBeyond, toMachine } from "./nav";
import { runStore, type FoldBox } from "./store";
import type { Status } from "./types";

export function RunDoors() {
  const flow = useFlow();
  const { reduceMotion } = useSettings();
  const ref = useRef({ flow, reduceMotion });
  ref.current = { flow, reduceMotion };

  useEffect(
    () =>
      onRunRequested((r) => {
        const { flow: f, reduceMotion: reduce } = ref.current;
        const fold = reduce ? null : foldBoxes();
        const a1 = r.flow.cards.find((c) => c.id === "A1.sentence");
        runStore.reset({ contract: r.contract, ask: typeof a1?.value === "string" ? a1.value : null, fold });
        f.enterPlace(CURSOR.launch, { station: "run", detached: false });
      }),
    [],
  );

  useEffect(() => onMachineRequested(() => toMachine(ref.current.flow)), []);
  useEffect(() => onRunOpened((r) => openRun(ref.current.flow, r as Status, { detached: true })), []);
  useEffect(() => onExploreRequested((r) => toBeyond(ref.current.flow, "explore", r.folder, r.start ?? null)), []);
  useEffect(() => onRecordRequested((r) => toBeyond(ref.current.flow, "record", r.folder)), []);

  // dev and evidence links
  useEffect(() => {
    const q = new URLSearchParams(location.search);
    const f = ref.current.flow;
    const folder = q.get("run");
    if (folder) {
      void api.call<Status>("run.status", { folder }).then(
        (s) => openRun(ref.current.flow, q.get("at") === "answer" ? { ...s, state: "done" } : s, { detached: true }),
        () => undefined,
      );
      return;
    }
    for (const where of ["explore", "record"] as const) {
      const one = q.get(where);
      if (one !== null) {
        runStore.reset({ folder: one });
        f.enterPlace(CURSOR[where], { station: "answer", detached: true });
        return;
      }
    }
    const pair = q.get("compare");
    if (pair !== null) {
      runStore.reset({ compare: pair.split(",").map((s) => s.trim()).filter(Boolean) });
      f.enterPlace(CURSOR.compare, { station: "answer", detached: true });
    }
  }, []);

  return null;
}

/**
 * C4's three boxes where they stand, and their titles; the boxes themselves
 * are faded out at once so D1's folding copies take their place without a
 * double image while C4 leaves. (Reads the model package's DOM: .mdl-box.)
 */
function foldBoxes(): FoldBox[] | null {
  const host = document.querySelector<HTMLElement>('main[data-screen="C34"]');
  if (!host) return null;
  const boxes = [...host.querySelectorAll<HTMLElement>(".mdl-box")];
  if (boxes.length !== 3) return null;
  const out = boxes.map((b) => {
    const r = b.getBoundingClientRect();
    return { rect: { left: r.left, top: r.top, width: r.width, height: r.height }, title: b.querySelector(".mdl-box-t")?.textContent ?? "" };
  });
  for (const el of host.querySelectorAll<HTMLElement>(".mdl-boxes, .mdl-run, .mdl-c4-head")) {
    el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 120, fill: "forwards" });
  }
  return out;
}
