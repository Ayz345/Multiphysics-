/**
 * A stepped choice (B7 rigor): each step a little higher than the one before,
 * with its use sentence and what it costs. The steps read as a staircase.
 */
import type { ReactNode } from "react";

export interface LadderStep {
  id: string;
  label: ReactNode;
  hint?: ReactNode;
  meta?: ReactNode;
}

interface Props {
  label: string;
  steps: LadderStep[];
  value: string | null;
  onChange(id: string): void;
}

export function Ladder({ label, steps, value, onChange }: Props) {
  return (
    <div className="ladder" role="radiogroup" aria-label={label}>
      {steps.map((s, i) => {
        const on = s.id === value;
        return (
          <button key={s.id} type="button" role="radio" aria-checked={on} className={`ladder-step ${on ? "is-on" : ""}`} onClick={() => onChange(s.id)} style={{ ["--rise" as string]: i }}>
            <span className="ladder-riser" aria-hidden="true">
              {steps.map((_, j) => (
                <span key={j} className={`ladder-bar ${j <= i ? "is-up" : ""}`} />
              ))}
            </span>
            <span className="option-text">
              <span className="option-label">{s.label}</span>
              {s.hint ? <span className="option-hint">{s.hint}</span> : null}
            </span>
            {s.meta ? <span className="ladder-meta">{s.meta}</span> : null}
            <kbd className="option-key" aria-hidden="true">
              {i + 1}
            </kbd>
          </button>
        );
      })}
    </div>
  );
}
