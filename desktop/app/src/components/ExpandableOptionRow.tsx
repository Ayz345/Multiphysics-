/**
 * An option that opens its sub-options in place when chosen (B1: five families,
 * each with 2-5 kinds). No new screen; the row grows.
 */
import { AnimatePresence, motion } from "motion/react";
import type { ReactNode } from "react";
import { useMotionPresets } from "../design/motion";
import { OptionRow } from "./OptionRow";

interface Props {
  index: number;
  label: ReactNode;
  hint?: ReactNode;
  aside?: ReactNode;
  open: boolean;
  onSelect(): void;
  children: ReactNode;
}

export function ExpandableOptionRow({ index, label, hint, aside, open, onSelect, children }: Props) {
  const m = useMotionPresets();
  return (
    <div className={`expandable ${open ? "is-open" : ""}`}>
      <OptionRow index={index} label={label} hint={hint} aside={aside} selected={open} onSelect={onSelect} />
      <AnimatePresence initial={false}>
        {open ? (
          <motion.div
            className="expandable-body"
            initial={m.reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
            animate={m.reduce ? { opacity: 1 } : { height: "auto", opacity: 1 }}
            exit={m.reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
            transition={m.reduce ? m.react : { type: "spring", stiffness: 420, damping: 40 }}
          >
            <div className="expandable-inner">{children}</div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

/** a sub-option inside an expanded row */
export function SubOption({ label, hint, selected, disabled, reason, onSelect, aside }: { label: ReactNode; hint?: ReactNode; selected?: boolean; disabled?: boolean; reason?: ReactNode; onSelect(): void; aside?: ReactNode }) {
  return (
    <button type="button" role="radio" aria-checked={!!selected} aria-disabled={disabled || undefined} className={`sub-option ${selected ? "is-selected" : ""} ${disabled ? "is-disabled" : ""}`} onClick={() => !disabled && onSelect()}>
      <span className="sub-dot" aria-hidden="true" />
      <span className="option-text">
        <span className="option-label">{label}</span>
        {disabled && reason ? <span className="option-reason">{reason}</span> : hint ? <span className="option-hint">{hint}</span> : null}
      </span>
      {aside ? <span className="option-aside">{aside}</span> : null}
    </button>
  );
}
