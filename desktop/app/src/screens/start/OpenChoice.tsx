/**
 * A study file from elsewhere: how shall we work on it? Asked once, on a small
 * card. "Work on a copy" is the default (Enter): the copy is saved into the
 * drafts and the file is never written. "Edit this file" saves every answer
 * into it; a file that cannot be written (inside the physics core) only
 * offers the copy, with the service's reason.
 */
import { useEffect, useRef } from "react";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDigits } from "../../app/shell";
import { CardHeader, ErrorState, GlassCard, OptionList, OptionRow } from "../../components";
import { useStage } from "../../stage/StageView";
import type { ScreenProps } from "../types";

export function OpenChoiceScreen(_: ScreenProps) {
  const flow = useFlow();
  const { t, tx } = useSettings();
  const stage = useStage();
  const choice = flow.openChoice;
  const cardRef = useRef<HTMLElement>(null);
  const canEdit = !!choice?.writable;

  useEffect(() => {
    stage.setMode("void");
    cardRef.current?.focus({ preventScroll: true });
  }, [stage]);

  const pick = (how: "copy" | "edit") => {
    if (flow.busy) return;
    if (how === "edit" && !canEdit) return;
    void flow.chooseOpen(how);
  };
  useDigits((n) => (n === 1 ? pick("copy") : n === 2 ? pick("edit") : undefined));
  useBottom({ showBack: true, showContinue: true, canContinue: !flow.busy, busy: flow.busy, hints: ["choose", "back"], onContinue: () => pick("copy"), onBack: () => flow.goHome() });

  if (!choice) return null;
  return (
    <div className="open-choice">
      <GlassCard ref={cardRef} tabIndex={-1} width="narrow" className="open-card" aria-labelledby="oc-q">
        <CardHeader id="oc-q" prompt={t("shell.open.prompt")} why={t("shell.open.why", { name: choice.name })} size="s" />
        <p className="open-path num" title={choice.path}>
          {choice.path}
        </p>
        <OptionList label={t("shell.open.prompt")}>
          <OptionRow index={1} label={t("shell.open.copy")} hint={t("shell.open.copy.hint")} selected onSelect={() => pick("copy")} />
          <OptionRow index={2} label={t("shell.open.edit")} hint={t("shell.open.edit.hint")} disabled={!canEdit} reason={choice.because ? tx(choice.because) : undefined} onSelect={() => pick("edit")} />
        </OptionList>
        {flow.error ? (
          <div className="a2-error">
            <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
          </div>
        ) : null}
      </GlassCard>
    </div>
  );
}
