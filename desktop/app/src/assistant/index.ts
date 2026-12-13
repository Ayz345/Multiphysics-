/**
 * The assistant ("Yardımcı"). No model is called here: the
 * model loop comes later in a separate helper process and plugs in through ./actions.
 *
 *   <AssistantDock/>                 the panel / its button, lower right; mounted once by the shell
 *   useAssistantWhere(where, open?)  a screen of the study says where it stands (cards, run, answer)
 *   <TurnStrip card/>                the turn's strip at the top of a card
 *   <RailCount station/>             the rail's counter beside a station the turn wrote to
 *   useRowMark / withRowMark         one mark on a closed row (waiting / proposed)
 *   <SourceMark source/>             a field's source in the open row
 *   <RunCount show/>                 "n awaiting confirmation" beside Run
 *   state: phaseOf, reduce, dispatch, useAssistant   the small state model and its store
 *   setAssistantHandlers             what Send, Apply, Undo, Confirm do (the loop; stage B; the demo)
 *
 * Dev only: ?assistant-demo=ilk|kucuk|soru|acik|son|kontrol|ayar rebuilds the mockup's seven states
 * (./demo, never in the production bundle).
 */
export { AssistantDock, AssistantSettingsLine, openAssistantSettings } from "./Dock";
export { useAssistantWhere } from "./where";
export { TurnStrip, RailCount, RunCount, RowMarkView, SourceMark, FieldSource, rowMarkOf, useRowMark, withRowMark, AssistantIcon } from "./marks";
export { dispatch, getAssistant, phaseOf, reduce, useAssistant, useAssistantTurn, viewFor, INITIAL, type AssistantState, type DraftSide, type ProposalRow, type Phase, type Where, type Turn, type Finding, type Question, type Phrase, type RowMark, type Source, type ModelPath } from "./state";
export { setAssistantHandlers, type AssistantHandlers } from "./actions";
