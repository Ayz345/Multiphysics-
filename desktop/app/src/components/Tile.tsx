import type { ReactNode } from "react";

interface Props {
  index: number;
  label: ReactNode;
  hint?: ReactNode;
  drawing: ReactNode;
  selected?: boolean;
  disabled?: boolean;
  reason?: ReactNode;
  onSelect?: () => void;
  autoFocus?: boolean;
}

/** A square choice with a drawing (shape tiles, later load tiles). Digit keys pick it. */
export function Tile({ index, label, hint, drawing, selected, disabled, reason, onSelect, autoFocus }: Props) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={!!selected}
      aria-disabled={disabled || undefined}
      className={`tile ${selected ? "is-selected" : ""} ${disabled ? "is-disabled" : ""}`}
      onClick={() => !disabled && onSelect?.()}
      autoFocus={autoFocus}
      title={disabled && typeof reason === "string" ? reason : undefined}
    >
      <kbd className="tile-key" aria-hidden="true">
        {index}
      </kbd>
      <span className="tile-drawing">{drawing}</span>
      <span className="tile-label">{label}</span>
      <span className="tile-hint">{disabled ? reason : hint}</span>
    </button>
  );
}
