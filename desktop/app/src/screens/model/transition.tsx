/**
 * "The model is being built", as one function another package can play around a
 * slow call (the flow controller's transition hook, when it exists):
 *
 *   await playModelTransition(ms, { openBar, flow, scene, reduce, label })
 *
 * For `ms` milliseconds the sentence bar is opened (through `openBar`, the
 * shell's own), its chips are joined and reach the parts on the stage with
 * thin lines that light one by one - the same drawing as the Building screen
 * (./Building.tsx Wires) - and a quiet status line says what is happening.
 * Then the lines fade and the bar closes. Under SHOW_AFTER ms nothing is drawn
 * at all (a transition under about a second is skipped); with reduce
 * motion only the status line shows. No loop runs: the lines light on a timer
 * that ends with the transition.
 */
import { createRoot } from "react-dom/client";
import type { Flow, Scene } from "../../api";
import { SHOW_AFTER, Wires } from "./Building";

export interface TransitionContext {
  /** the shell's sentence bar: open while the lines are drawn */
  openBar(open: boolean): void;
  /** the flow and scene the chips and parts come from */
  flow: Flow | null;
  scene: Scene | null;
  /** reduce motion: no lines, the status line only */
  reduce?: boolean;
  /** the status line, in the person's language (model.build.working) */
  label?: string;
}

const wait = (ms: number) => new Promise<void>((res) => window.setTimeout(res, ms));

export async function playModelTransition(durationMs: number, ctx: TransitionContext): Promise<void> {
  if (!(durationMs >= SHOW_AFTER)) {
    if (durationMs > 0) await wait(durationMs);
    return;
  }
  const host = document.createElement("div");
  host.className = "mdl-transition";
  document.body.appendChild(host);
  const root = createRoot(host);
  if (!ctx.reduce) ctx.openBar(true);
  root.render(
    <>
      {!ctx.reduce ? <Wires flow={ctx.flow} scene={ctx.scene} /> : null}
      {ctx.label ? (
        <p className="mdl-build-line mdl-transition-line text-scrim" role="status" aria-live="polite">
          {ctx.label}
        </p>
      ) : null}
    </>,
  );
  try {
    await wait(durationMs);
  } finally {
    host.classList.add("is-leaving");
    document.querySelector(".mdl-wires")?.classList.add("is-leaving");
    if (!ctx.reduce) ctx.openBar(false);
    await wait(ctx.reduce ? 150 : 300);
    root.unmount();
    host.remove();
  }
}
