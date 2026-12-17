import { useSettings } from "../app/settings";
import { HINT_KEYS, useShell } from "../app/shell";
import { thoughtCursor, useFlow } from "../app/flow";
import { RunCount } from "../assistant";
import { Button } from "../components";
import { Pill } from "../ui/thought";

/** Bottom: Back · Continue (Enter), and faint key hints. The screen on stage fills it via useBottom. */
export function BottomRow() {
  const { bottom } = useShell();
  const { t } = useSettings();
  // after changing an answer from the sentence bar, Continue takes the person back to where they were
  const { canReturn, cursor } = useFlow();
  // Enter is shown inside the Continue button; the hint row lists only the other keys
  const hints = (bottom.hints ?? []).filter((h) => h !== "continue");
  return (
    <div className="bottom-row">
      <div className="bottom-actions">
        {bottom.showBack ? (
          <Button variant="quiet" onClick={() => bottom.onBack?.()} className="bottom-back" icon={<BackGlyph />}>
            {t("bottom.back")}
          </Button>
        ) : null}
        {bottom.showContinue ? (
          <Button
            variant="primary"
            size="l"
            kbd="Enter"
            disabled={!bottom.canContinue}
            busy={bottom.busy}
            onClick={() => bottom.onContinue?.()}
            className="bottom-continue"
          >
            {canReturn ? t("bottom.return") : (bottom.continueLabel ?? t("bottom.continue"))}
          </Button>
        ) : null}
        {bottom.aside ? (
          <Button variant="quiet" onClick={() => bottom.onAside?.()} className="bottom-aside">
            {bottom.aside}
          </Button>
        ) : null}
        {bottom.chip ? (
          bottom.onChip ? (
            <Pill className="bottom-chip" style={{ height: 36 }} onClick={() => bottom.onChip?.()}>
              {bottom.chip}
            </Pill>
          ) : (
            <Pill plain style={{ height: 36 }}>
              {bottom.chip}
            </Pill>
          )
        ) : null}
        {/* the assistant's count beside Run: values waiting for the person's confirmation */}
        <RunCount show={cursor === thoughtCursor("model")} />
      </div>
      {hints.length ? (
        <ul className="key-hints" aria-label="Keyboard">
          {hints.map((h) => (
            <li key={h}>
              <kbd>{HINT_KEYS[h].key}</kbd>
              <span>{t(HINT_KEYS[h].label)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function BackGlyph() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
      <path d="M7.5 2.5 L4 6 L7.5 9.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
