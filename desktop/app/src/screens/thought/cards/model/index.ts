/**
 * Card 4, Model ("This is how it will be computed"): the pieces model2.html adds to the thought
 * card's building blocks (src/ui/thought). No data is fetched here; every word comes as the service's
 * Text. Styles: ./model.css ("tc-m-*"). See them in the four mockup states at ?model-demo (dev only).
 *
 *   <ChainStrip chain lit onLight onOpen/>        the solvers and what passes between them (2+ solvers)
 *   <LevelList levels onChoose onSwitch/>         how an open phenomenon is computed
 *   <PartsPick parts on onChange/>                which parts it lives on
 *   <LeadInputs lead others more note onCommit/>  its 2-4 lead inputs, "Other n settings" in place
 *   <LinkList links unprovenNote/>                what passes between them, opened
 *   <LoopSettings loop onSet/>                    in turn once | repeat until they agree, and its numbers
 *   <Verdict verdict onSwitch/>                   "Cannot run on this machine." and why
 *   <ModelAdd phenomena solvers onAdd/>           "+ Something else also happens", "+ Connect a solver"
 */
export { ChainStrip, type ChainStripProps } from "./ChainStrip";
export { LevelList, type LevelListProps } from "./LevelList";
export { LeadInputs, PartsPick, type LeadInputsProps, type PartsPickProps } from "./LeadInputs";
export { LinkList, type LinkListProps } from "./LinkList";
export { LoopSettings, LOOP_PARAM, type LoopSettingsProps } from "./LoopSettings";
export { Verdict } from "./Verdict";
export { ModelAdd, type ModelAddProps } from "./ModelAdd";
export type * from "./types";
