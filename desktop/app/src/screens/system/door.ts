/**
 * How a side door (layered, turn, repeat) runs inside the A2 card: the A2
 * screen keeps the bottom row (one primary: Continue, Enter); the door tells it
 * whether it can go on, what the button says, and what going on does.
 */
import { useEffect, useRef, useState } from "react";
import type { Part } from "./parts";

export interface DoorControl {
  can: boolean;
  label: string;
  submit(): void;
}

export interface DoorProps {
  /** the part the door is on (turn, repeat); none for a new layered part */
  part: Part | null;
  parts: Part[];
  control(c: DoorControl | null): void;
  /** kept: back to the list, the named parts brought forward */
  onDone(focus?: string[]): void;
}

/** register this door's Continue with the A2 screen (latest submit, can and label) */
export function useDoorControl(control: DoorProps["control"], c: DoorControl) {
  const latest = useRef(c);
  latest.current = c;
  useEffect(() => {
    control({ can: c.can, label: c.label, submit: () => latest.current.submit() });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c.can, c.label]);
  useEffect(() => () => control(null), []); // eslint-disable-line react-hooks/exhaustive-deps
}

/** run a camera move once typing pauses, and once at the start */
export function useSettled(key: string, fn: () => void, ms = 380) {
  const f = useRef(fn);
  f.current = fn;
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      f.current();
      return;
    }
    const id = window.setTimeout(() => f.current(), ms);
    return () => window.clearTimeout(id);
  }, [key, ms]);
}

/** busy for longer than a blink: only then is a loading line worth showing */
export function useSlow(busy: boolean, ms = 260): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!busy) {
      setSlow(false);
      return;
    }
    const id = window.setTimeout(() => setSlow(true), ms);
    return () => window.clearTimeout(id);
  }, [busy, ms]);
  return slow;
}

/** "12,5" / "12.5 cm" -> number in `unit`, or null */
export function num(text: string): number | null {
  const m = /^\s*([-+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:e[-+]?\d+)?)\s*$/i.exec(text);
  if (!m) return null;
  const v = Number(m[1].replace(",", "."));
  return Number.isFinite(v) ? v : null;
}

export function numText(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "";
  return String(+n.toPrecision(6));
}
