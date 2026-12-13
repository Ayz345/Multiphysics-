/**
 * The shapes Card 4's building blocks take, after PROTOCOL.md "Card 4: model" (solvers, links,
 * loops, the level section of an open phenomenon, contract.can_run) plus what the approved design
 * draws and the protocol does not carry yet: `chain {nodes, edges}`,
 * the words of a link (quantity, cadence, where as Text), `proven`, a level's `switch`.
 * Every word is a service Text (said with tx / <Said>); nothing here is the app's own wording.
 */
import type { Txt } from "../../../../api/types";
import type { Field } from "../../types";

/** what the service returns to lift the app's own safety setting (catalog.example_check `switch`) */
export interface Switch {
  method: string;
  params: Record<string, unknown>;
  /** the link's words ("Allow programs of this machine") and what it does, as the service says them */
  label?: Txt;
  says?: Txt;
}

/** a link or loop the core's own studies use (`by`: the study or test), else null */
export type Proven = { by: string } | null;

/* ---------------------------------------------------------------- the chain strip */

/** one solver in the strip, in the order the service gives */
export interface ChainNode {
  /** the solver's id (`solvers[].id`) */
  id: string;
  /** the solver's own name: "OpenMC", "Point kinetics", "meshfem" */
  name: Txt;
  /** what it computes, in plain words */
  plain: Txt;
  /** where and how often: "Fuel · every step", "once, before the start" */
  where: Txt;
  /** false: it cannot be started on this machine (drawn dashed) */
  runs_here: boolean;
  /** the parts it computes on (lit on the stage while the node has focus or the pointer) */
  parts: string[];
  /** the card row that is this solver (opened by a click on the node) */
  row: string | null;
}

/** one thing that passes from one solver to another */
export interface ChainEdge {
  id: string;
  /** node ids */
  from: string;
  to: string;
  /** what passes, in plain words: "power", "temperature" */
  quantity: Txt;
  /** how often: "every step", "held over a step", "once at the start" */
  cadence: Txt;
  proven?: Proven;
}

export interface Chain {
  nodes: ChainNode[];
  edges: ChainEdge[];
}

/* ---------------------------------------------------------------- an open phenomenon's levels */

/** one way the phenomenon can be computed for those parts (built-in method or solver) */
export interface Level {
  /** `<cap>/<method>` or `engine/<engine>` (phenomenon.set `level`) */
  id: string;
  /** plain words: "One temperature", "On a 3-D mesh" */
  plain: Txt;
  /** what it shows and what it does not, with the real name */
  help: Txt;
  /** the real name ("heat.lumped", "meshfem") when help does not already carry it */
  real?: string | null;
  /** why it does not run here, in the service's words (the fenced line says it when there is a switch) */
  runs_here_why?: Txt | null;
  /** the tier and the cost, as the service words them ("survey", "instant") */
  tier: Txt | null;
  cost: Txt | null;
  chosen: boolean;
  /** false: listed but not offered for those parts (faded); `why_not` says why */
  available: boolean;
  why_not: Txt | null;
  runs_here: boolean;
  blocked_here?: Txt[];
  /** the only obstacle is the app's own safety setting: the service's way to lift it */
  switch: Switch | null;
}

/* ---------------------------------------------------------------- links and loops */

/** one link of "what passes between them" (PROTOCOL `links[]`, with its words) */
export interface LinkView {
  id: string;
  /** what passes, in plain words */
  quantity: Txt;
  /** the two solvers' names (mono): "OpenMC", "OpenFOAM" */
  from: Txt;
  to: Txt;
  /** where it passes: the part(s) */
  where: Txt;
  /** how often */
  cadence: Txt;
  proven: Proven;
  /** the service's proof line ("Exercised by studies/28_coupled_pin.json."), said under the link (S9) */
  proof?: Txt | null;
}

/** the closed line of "what passes between them" and the loop's state */
export interface LoopView {
  id: string;
  /** the solvers that feed each other */
  solvers: string[];
  /** "coupling" (choice explicit|picard), "coupling_iters", "coupling_tol", "coupling_relax" */
  fields: Field[];
  /** the service's help sentence under the fields */
  help: Txt | null;
  /** a Monte Carlo member: the loop cannot agree below its noise (model.loop.mc_noise) */
  noise?: Txt | null;
}

/* ---------------------------------------------------------------- the verdict */

export interface VerdictView {
  /** the head, as the service says it ("It does not run on this machine as it is set up."); default the app's */
  text?: Txt | null;
  /** why, in the service's or the core's words: one per blocked solver, then the contract's */
  reasons: Txt[];
  /** the app's own safety setting is what stops it: the service's way to lift it */
  switch: Switch | null;
}

/* ---------------------------------------------------------------- the add line */

/** an entry of "+ Something else also happens" / "+ Connect a solver" (card.add[]) */
export interface AddChoice {
  id: string;
  label: Txt;
  /** a second, fainter line (what it is) */
  detail?: Txt | null;
  available: boolean;
  why_not?: Txt | null;
  /** the parts it can live on (asked in place); empty: it asks nothing */
  parts?: string[];
  /** the offer carries its own form (the reaction: parts, fuel, ...): chosen, the card asks it in place */
  form?: boolean;
}
