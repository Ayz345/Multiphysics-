/**
 * How solvers that feed each other agree within a step (model2.html ?dongu, under the links): the
 * choice "in turn, once | repeat until they agree" as a segment (the service's `coupling` field and
 * its words), then, when they repeat, max rounds, tolerance and relaxation as boxes, and the
 * service's help sentence. Fields are the loop's own (PROTOCOL `loops[].fields`): coupling,
 * coupling_iters, coupling_tol, coupling_relax; each commit is one `link.set` the card sends.
 */
import type { Json } from "../../../../api/types";
import { useSettings } from "../../../../app/settings";
import { FieldLine, InfoLine } from "../../../../ui/thought";
import { FieldControl } from "../../FieldControl";
import type { LoopView } from "./types";
import "./model.css";

/** the loop's field ids and the link.set param each one writes */
export const LOOP_PARAM: Record<string, "coupling" | "iters" | "tol" | "relax"> = {
  coupling: "coupling",
  coupling_iters: "iters",
  coupling_tol: "tol",
  coupling_relax: "relax",
};

export interface LoopSettingsProps {
  loop: LoopView;
  /** one value changed: `param` is link.set's name for it */
  onSet(param: "coupling" | "iters" | "tol" | "relax", value: Json): void;
  /** a field to focus when the row opens on it */
  autoFocus?: string;
}

export function LoopSettings({ loop, onSet, autoFocus }: LoopSettingsProps) {
  const { tx } = useSettings();
  const field = (id: string) => loop.fields.find((f) => f.id === id) ?? null;
  const coupling = field("coupling");
  // rounds, tolerance and relaxation mean something only while they repeat until they agree
  const repeats = !coupling || coupling.value !== "explicit";
  const rest = loop.fields.filter((f) => f.id !== "coupling");
  const commit = (id: string) => (v: Json) => {
    const p = LOOP_PARAM[id];
    if (p) onSet(p, v);
  };
  return (
    <div className="tc-m-loop" data-section="loop">
      {coupling ? (
        <FieldLine>
          <FieldControl field={coupling} as="segment" onCommit={commit("coupling")} autoFocus={autoFocus === "coupling"} />
        </FieldLine>
      ) : null}
      {repeats && rest.length ? (
        <FieldLine>
          {rest.map((f) => (
            <FieldControl key={f.id} field={f} onCommit={commit(f.id)} autoFocus={autoFocus === f.id} />
          ))}
        </FieldLine>
      ) : null}
      {loop.help || loop.noise ? <InfoLine>{[loop.help, loop.noise].filter(Boolean).map((x) => tx(x)).join(" ")}</InfoLine> : null}
    </div>
  );
}
