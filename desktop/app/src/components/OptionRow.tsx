import type { ReactNode } from "react";

interface Props {
  /** 1-based; shown as the key that picks it */
  index: number;
  label: ReactNode;
  hint?: ReactNode;
  /** right-hand side: small tags or a drawing */
  aside?: ReactNode;
  selected?: boolean;
  disabled?: boolean;
  reason?: ReactNode;
  onSelect?: () => void;
  autoFocus?: boolean;
}

/** One option of a card. Digit keys pick it (the screen wires useDigits). */
export function OptionRow({ index, label, hint, aside, selected, disabled, reason, onSelect, autoFocus }: Props) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={!!selected}
      aria-disabled={disabled || undefined}
      className={`option-row ${selected ? "is-selected" : ""} ${disabled ? "is-disabled" : ""}`}
      onClick={() => !disabled && onSelect?.()}
      autoFocus={autoFocus}
      data-index={index}
    >
      <kbd className="option-key" aria-hidden="true">
        {index}
      </kbd>
      <span className="option-text">
        <span className="option-label">{label}</span>
        {disabled && reason ? <span className="option-reason">{reason}</span> : hint ? <span className="option-hint">{hint}</span> : null}
      </span>
      {aside ? <span className="option-aside">{aside}</span> : null}
    </button>
  );
}

export function OptionList({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="radiogroup" aria-label={label} className="option-list">
      {children}
    </div>
  );
}
