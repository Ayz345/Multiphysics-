/**
 * Shell context: what the persistent skeleton needs from the screen that is on
 * stage right now (bottom row actions, digit keys, detail drawer content), plus
 * overlay state (drawer, expanded sentence bar, settings, the sentence flight).
 *
 * Screens register through hooks (useBottom, useDigits, useDetail). Each hook
 * carries an owner id, so a screen that is still animating out cannot clear
 * the slots of the screen that replaced it.
 */
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import type { MessageKey } from "../i18n";
import type { Station } from "../api/types";
import { useFlow } from "./flow";

/**
 * What a screen outside the study (a place: flow.enterPlace("app/...")) tells
 * the skeleton: the sentence the bar shows on a saved run (not expandable) and
 * the station the rail stands on. It lives on the flow's place, so it goes and
 * comes back with the place in the Back history.
 */
export interface ShellFrame {
  sentence: string;
  station: Station;
}

export type HintKind = "continue" | "choose" | "back" | "next" | "rows";

export interface BottomConfig {
  showBack?: boolean;
  showContinue?: boolean;
  canContinue?: boolean;
  continueLabel?: string;
  busy?: boolean;
  hints?: HintKind[];
  onContinue?: () => void;
  /** Enter while Continue cannot go on: the screen says why (never silent) */
  onBlocked?: () => void;
  onBack?: () => void;
  /** a quiet chip after Continue (the model card's run folder, "Folder: local runs") */
  chip?: string;
  /** the chip pressed (the run folder chosen in place); without it the chip is words only */
  onChip?: () => void;
  /** a quiet second way on, after Continue (an example's "Look through it from the start") */
  aside?: string;
  onAside?: () => void;
  /** Escape that no field or row took: the screen closes what it has open (true) before Back is asked (S20) */
  onEscape?: () => boolean;
}

export interface Flight {
  text: string;
  from: DOMRect;
  fontSize: number;
}

interface Slot<T> {
  owner: string;
  value: T;
}

interface ShellApi {
  bottom: BottomConfig;
  drawerOpen: boolean;
  setDrawerOpen(v: boolean): void;
  barOpen: boolean;
  setBarOpen(v: boolean): void;
  settingsOpen: boolean;
  setSettingsOpen(v: boolean): void;
  detail: ReactNode;
  flight: Flight | null;
  startFlight(f: Flight): void;
  endFlight(): void;
  barTextEl: React.MutableRefObject<HTMLElement | null>;
  /* slot plumbing */
  setSlot(name: SlotName, owner: string, value: unknown): void;
  clearSlot(name: SlotName, owner: string): void;
  digitRef: React.MutableRefObject<Slot<(n: number) => void> | null>;
  bottomRef: React.MutableRefObject<Slot<BottomConfig> | null>;
}

type SlotName = "bottom" | "digits" | "detail";

const Ctx = createContext<ShellApi | null>(null);

export function ShellProvider({ children }: { children: ReactNode }) {
  const [bottomSlot, setBottomSlot] = useState<Slot<BottomConfig> | null>(null);
  const [detailSlot, setDetailSlot] = useState<Slot<ReactNode> | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [barOpen, setBarOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [flight, setFlight] = useState<Flight | null>(null);
  const digitRef = useRef<Slot<(n: number) => void> | null>(null);
  const bottomRef = useRef<Slot<BottomConfig> | null>(null);
  const barTextEl = useRef<HTMLElement | null>(null);

  const setSlot = useCallback((name: SlotName, owner: string, value: unknown) => {
    if (name === "bottom") {
      bottomRef.current = { owner, value: value as BottomConfig };
      setBottomSlot(bottomRef.current);
    } else if (name === "digits") digitRef.current = { owner, value: value as (n: number) => void };
    else setDetailSlot({ owner, value: value as ReactNode });
  }, []);

  const clearSlot = useCallback((name: SlotName, owner: string) => {
    if (name === "bottom") {
      if (bottomRef.current?.owner === owner) {
        bottomRef.current = null;
        setBottomSlot(null);
      }
    } else if (name === "digits") {
      if (digitRef.current?.owner === owner) digitRef.current = null;
    } else setDetailSlot((p) => (p?.owner === owner ? null : p));
  }, []);

  const value = useMemo<ShellApi>(
    () => ({
      bottom: bottomSlot?.value ?? {},
      drawerOpen,
      setDrawerOpen,
      barOpen,
      setBarOpen,
      settingsOpen,
      setSettingsOpen,
      detail: detailSlot?.value ?? null,
      flight,
      startFlight: (f: Flight) => setFlight(f),
      endFlight: () => setFlight(null),
      barTextEl,
      setSlot,
      clearSlot,
      digitRef,
      bottomRef,
    }),
    [bottomSlot, detailSlot, drawerOpen, barOpen, settingsOpen, flight, setSlot, clearSlot],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useShell(): ShellApi {
  const v = useContext(Ctx);
  if (!v) throw new Error("useShell outside ShellProvider");
  return v;
}

/**
 * Register the bottom row for this screen. Handlers may change every render;
 * only the visible fields trigger a re-render of the bottom row.
 */
export function useBottom(cfg: BottomConfig) {
  const shell = useShell();
  const owner = useId();
  const latest = useRef(cfg);
  latest.current = cfg;
  const visible = JSON.stringify([cfg.showBack, cfg.showContinue, cfg.canContinue, cfg.continueLabel, cfg.busy, cfg.hints, cfg.chip, !!cfg.onChip, cfg.aside]);
  useEffect(() => {
    shell.setSlot("bottom", owner, {
      showBack: cfg.showBack,
      showContinue: cfg.showContinue,
      canContinue: cfg.canContinue,
      continueLabel: cfg.continueLabel,
      busy: cfg.busy,
      hints: cfg.hints,
      chip: cfg.chip,
      onContinue: () => latest.current.onContinue?.(),
      onBlocked: () => latest.current.onBlocked?.(),
      onBack: () => latest.current.onBack?.(),
      onChip: cfg.onChip ? () => latest.current.onChip?.() : undefined,
      onEscape: () => latest.current.onEscape?.() ?? false,
      aside: cfg.aside,
      onAside: cfg.aside ? () => latest.current.onAside?.() : undefined,
    } satisfies BottomConfig);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible, owner]);
  useEffect(() => () => shell.clearSlot("bottom", owner), [owner]); // eslint-disable-line react-hooks/exhaustive-deps
}

/** Digit keys 1–9 pick options on this screen (ignored while typing in a field). */
export function useDigits(handler: ((n: number) => void) | null) {
  const shell = useShell();
  const owner = useId();
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => {
    shell.setSlot("digits", owner, (n: number) => latest.current?.(n));
    return () => shell.clearSlot("digits", owner);
  }, [owner]); // eslint-disable-line react-hooks/exhaustive-deps
}

/** Content of the Detail drawer for this screen. Pass a stable key to avoid churn. */
export function useDetail(node: ReactNode, key: string) {
  const shell = useShell();
  const owner = useId();
  useEffect(() => {
    shell.setSlot("detail", owner, node);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, owner]);
  useEffect(() => () => shell.clearSlot("detail", owner), [owner]); // eslint-disable-line react-hooks/exhaustive-deps
}

/**
 * A place (an app-side screen) says its sentence and station: written onto
 * the flow's place, which the bar, the rail and the Detail handle read. Off a
 * place it does nothing. (null: nothing known yet.)
 */
export function useShellFrame(frame: ShellFrame | null) {
  const flow = useFlow();
  const key = frame ? `${frame.station}|${frame.sentence}` : "";
  useEffect(() => {
    if (frame && flow.place) flow.framePlace({ station: frame.station, sentence: frame.sentence });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, !!flow.place]);
}

export const HINT_KEYS: Record<HintKind, { key: string; label: MessageKey }> = {
  continue: { key: "Enter", label: "hint.continue" },
  choose: { key: "1–9", label: "hint.choose" },
  back: { key: "Esc", label: "hint.back" },
  next: { key: "Tab", label: "hint.next" },
  // the thought cards: Up / Down between rows, Enter opens and closes one
  rows: { key: "↑ ↓", label: "hint.rows" },
};
