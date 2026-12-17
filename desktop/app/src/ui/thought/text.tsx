/**
 * The card's sentences: assumptions, the add line, the small grey info line with mono numbers
 * and an in-place link, the hairline divider, and the model's contract.
 */
import { useId, useState, type CSSProperties, type MouseEvent, type ReactNode } from "react";

/** What the card assumes, said as a sentence after a small dot. `first`: right under the note. */
export function Assumption({ children, first }: { children: ReactNode; first?: boolean }) {
  return <p className={`tc-assume ${first ? "is-first" : ""}`}>{children}</p>;
}

interface AddLineProps {
  /** a leading label ("Add an effect") */
  label?: ReactNode;
  /** right-aligned words at the line's end ("from 16 fixed libraries · see") */
  aside?: ReactNode;
  /** 8 px above instead of 14 (right under a row) */
  tight?: boolean;
  className?: string;
  style?: CSSProperties;
  /** AddButtons, and a PillMenu for "other …" */
  children: ReactNode;
}

/** The "+ something" line under the rows. */
export function AddLine({ label, aside, tight, className = "", style, children }: AddLineProps) {
  return (
    <div className={`tc-add ${tight ? "is-tight" : ""} ${className}`} style={style}>
      {label ? <span className="tc-add-label">{label}</span> : null}
      {children}
      {aside ? <span className="tc-add-aside">{aside}</span> : null}
    </div>
  );
}

/**
 * One "+ x" button of the add line. `why`: the add is not offered here (available false): faint, not
 * pressed, still in the Tab order, its reason said on focus or hover (B7).
 */
export function AddButton({ children, onClick, disabled, why }: { children: ReactNode; onClick?(e: MouseEvent<HTMLButtonElement>): void; disabled?: boolean; why?: ReactNode }) {
  const [say, setSay] = useState(false);
  const id = useId();
  if (why === undefined)
    return (
      <button type="button" className="tc-plus" onClick={onClick} disabled={disabled}>
        {children}
      </button>
    );
  return (
    <span className="tc-plus-wrap" onPointerEnter={() => setSay(true)} onPointerLeave={() => setSay(false)}>
      <button type="button" className="tc-plus is-off" aria-disabled="true" aria-describedby={id} onClick={() => setSay(true)} onFocus={() => setSay(true)} onBlur={() => setSay(false)}>
        {children}
      </button>
      <span id={id} role="status" className={`tc-plus-why ${say ? "is-said" : ""}`}>
        {say ? why : null}
      </span>
    </span>
  );
}

/** The small grey line (13 px): numbers inside go in <Num>, an in-place action in <InfoLink>. */
export function InfoLine({ children, className = "", style }: { children: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <p className={`tc-info ${className}`} style={style}>
      {children}
    </p>
  );
}

/** A number in a sentence: the sans face with tabular figures, a step brighter than the words around it (mono is for boxes). */
export function Num({ children }: { children: ReactNode }) {
  return <span className="tc-num">{children}</span>;
}

/** An underlined in-place link ("Change a property with your own measurement"); a button. */
export function InfoLink({ children, onClick, className = "" }: { children: ReactNode; onClick?(e: MouseEvent<HTMLButtonElement>): void; className?: string }) {
  return (
    <button type="button" className={`tc-link ${className}`} onClick={onClick}>
      {children}
    </button>
  );
}

/** The hairline between groups of rows, or between parts of an open row. */
export function Divider() {
  return <div className="tc-divider" aria-hidden="true" />;
}

/** The model's contract: a short list of term + sentence ("Answers", "Rests on", "Will not say"). */
export function Contract({ children }: { children: ReactNode }) {
  return <dl className="tc-contract">{children}</dl>;
}

export function ContractLine({ term, children }: { term: ReactNode; children: ReactNode }) {
  return (
    <div className="tc-contract-line">
      <dt>{term}</dt>
      <dd>{children}</dd>
    </div>
  );
}
