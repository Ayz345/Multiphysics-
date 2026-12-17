/**
 * Rows of a thought card: one open at a time.
 *
 *   const rows = useOneOpen({ initial: "cell-b" });
 *   <RowList ctl={rows} label="Parts">
 *     <RowItem id="cell-a" name="Cell A" summary={<>Box, … <b>steel</b></>}>{…the open body…}</RowItem>
 *     <Divider />
 *     <RowItem id="contacts" name="Contacts" summary="…">{…}</RowItem>
 *   </RowList>
 *
 * Keyboard (focus on a row): Up / Down / Home / End move between rows (one Tab stop for all of
 * them), Enter or Space opens and closes. Opening moves focus to the row's first field; Tab
 * walks the fields. Escape anywhere in the open row closes it, and so does Enter in a text box
 * (a handler of the box's own that calls preventDefault keeps it open); focus then returns to
 * the row. A closed row and an open row's head are buttons, so the pointer does the same.
 * Both keys are taken from the shell (preventDefault), so Esc does not go Back.
 */
import { animate } from "motion/react";
import {
  createContext,
  forwardRef,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type KeyboardEvent,
  type MutableRefObject,
  type ReactNode,
} from "react";
import { useSettings } from "../../app/settings";
import { useMotionPresets } from "../../design/motion";

/**
 * where focus goes after a row opens or closes: its first field, its head, nowhere, or the first
 * field inside the element a selector finds in the open body (a section: [data-section="time"])
 */
export type RowFocus = "first" | "head" | "none" | { selector: string };

export interface OneOpen {
  /** the open row's id, or null */
  open: string | null;
  /** open one row (closing the other), or close with null. focus: "first" field (default on open), "head" (default on close), "none" */
  setOpen(id: string | null, focus?: RowFocus): void;
  /** open this row, or close it if it is the open one */
  toggle(id: string, focus?: RowFocus): void;
  /** where focus goes when this row opens next (a screen that opens a row after its form arrives) */
  focusOnOpen(id: string, focus: RowFocus): void;
  /** @internal focus to place after the next commit */
  pending: MutableRefObject<{ id: string; target: RowFocus } | null>;
  /** @internal the row that holds the Tab stop */
  current: MutableRefObject<string | null>;
}

export interface OneOpenOptions {
  /** the row open at first (uncontrolled) */
  initial?: string | null;
  /** controlled: the open row; pair with onChange */
  open?: string | null;
  /** every change of the open row (e.g. to light the part on the stage) */
  onChange?(id: string | null): void;
}

/** The controller: which row is open. At most one; opening one closes the other. */
export function useOneOpen(opts: OneOpenOptions = {}): OneOpen {
  const controlled = opts.open !== undefined;
  const [own, setOwn] = useState<string | null>(opts.initial ?? null);
  const open = controlled ? (opts.open ?? null) : own;
  const openRef = useRef(open);
  openRef.current = open;
  const onChange = useRef(opts.onChange);
  onChange.current = opts.onChange;
  const pending = useRef<{ id: string; target: RowFocus } | null>(null);
  const current = useRef<string | null>(null);

  const setOpen = useCallback(
    (id: string | null, focus?: RowFocus) => {
      const prev = openRef.current;
      if (id === prev) return;
      if (id) pending.current = { id, target: focus ?? "first" };
      else pending.current = prev ? { id: prev, target: focus ?? "head" } : null;
      if (id) current.current = id;
      openRef.current = id;
      if (!controlled) setOwn(id);
      onChange.current?.(id);
    },
    [controlled],
  );
  const toggle = useCallback((id: string, focus?: RowFocus) => setOpen(openRef.current === id ? null : id, focus), [setOpen]);
  const focusOnOpen = useCallback((id: string, focus: RowFocus) => {
    pending.current = { id, target: focus };
  }, []);

  return useMemo(() => ({ open, setOpen, toggle, focusOnOpen, pending, current }), [open, setOpen, toggle, focusOnOpen]);
}

const RowsCtx = createContext<OneOpen | null>(null);

function heads(list: HTMLElement): HTMLElement[] {
  return [...list.querySelectorAll<HTMLElement>("[data-tc-head]")].filter((h) => h.closest("[data-tc-rows]") === list);
}

/** one Tab stop: the row that last had focus, else the open one, else the first */
function rove(list: HTMLElement, want: string | null) {
  const hs = heads(list);
  const on = hs.find((h) => h.dataset.tcHead === want) ?? hs[0];
  for (const h of hs) h.tabIndex = h === on ? 0 : -1;
}

interface RowListProps {
  ctl: OneOpen;
  /** what the rows are, for a screen reader ("Parts", "Effects") */
  label?: string;
  className?: string;
  children: ReactNode;
}

/**
 * The rows of a card and anything between them (dividers, add lines, assumptions): Up / Down
 * move across every row inside it, in the order they stand.
 */
export function RowList({ ctl, label, className = "", children }: RowListProps) {
  const ref = useRef<HTMLDivElement>(null);
  const { t } = useSettings();
  useLayoutEffect(() => {
    // the open row's head is the Tab stop (Shift+Tab from a new part's shape reaches its head)
    if (ref.current) rove(ref.current, ctl.open ?? ctl.current.current);
  });
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const el = e.target as HTMLElement;
    if (e.defaultPrevented || !el.matches("[data-tc-head]") || e.altKey || e.ctrlKey || e.metaKey) return;
    if (!["ArrowUp", "ArrowDown", "Home", "End"].includes(e.key)) return;
    const hs = heads(ref.current!);
    const i = hs.indexOf(el);
    const j = e.key === "Home" ? 0 : e.key === "End" ? hs.length - 1 : Math.min(hs.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)));
    e.preventDefault();
    hs[j]?.focus();
  };
  const onFocus = (e: React.FocusEvent<HTMLDivElement>) => {
    const h = (e.target as HTMLElement).closest<HTMLElement>("[data-tc-head]");
    if (!h || h.closest("[data-tc-rows]") !== ref.current) return;
    ctl.current.current = h.dataset.tcHead ?? null;
    rove(ref.current!, ctl.current.current);
  };
  return (
    <RowsCtx.Provider value={ctl}>
      <div ref={ref} className={`tc-rows ${className}`} data-tc-rows="" role="group" aria-label={label ?? t("thought.rows")} onKeyDown={onKeyDown} onFocus={onFocus}>
        {children}
      </div>
    </RowsCtx.Provider>
  );
}

/* ---------------------------------------------------------------- the closed row */

export interface RowProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children" | "name"> {
  /** the row's name: "Cell B", "Heating" */
  name: ReactNode;
  /** the one-line summary; <b> marks the words that matter (white) */
  summary?: ReactNode;
  /** small things at the right end: <Pill>s (passive here: the row is the button) */
  trailing?: ReactNode;
  /** the chevron at the end (default true) */
  chevron?: boolean;
  /** the RowList id (set by RowItem; Up / Down find the row by it) */
  rowId?: string;
}

/** A closed row: one line. Presentational; RowItem draws it for you. */
export const Row = forwardRef<HTMLButtonElement, RowProps>(function Row({ name, summary, trailing, chevron = true, rowId, className = "", ...rest }, ref) {
  return (
    <button ref={ref} type="button" className={`tc-row ${className}`} data-tc-head={rowId} {...rest}>
      <span className="tc-row-name">{name}</span>
      {summary !== undefined ? <span className="tc-row-sum">{summary}</span> : null}
      {trailing || chevron ? (
        <span className="tc-row-end">
          {trailing}
          {chevron ? <i className="tc-chev" aria-hidden="true" /> : null}
        </span>
      ) : null}
    </button>
  );
});

/* ---------------------------------------------------------------- the open row */

export interface RowRename {
  /** the name as plain text, for the box */
  text: string;
  /** the new name (Enter); Escape keeps the old one */
  commit(name: string): void;
  /** the box's accessible name ("Name of the part") */
  label: string;
}

export interface OpenRowProps {
  name: ReactNode;
  /** the name can be changed in place: a click on it, or F2 on the head */
  rename?: RowRename;
  /** the faint words at the head's right: true for "Enter to close", or your own ("Arrhenius · Enter to close") */
  hint?: ReactNode | boolean;
  /** close the row (head click, Escape, Enter in a text box). Without it the head is plain text. */
  onClose?(): void;
  /** the RowList id (set by RowItem) */
  rowId?: string;
  headRef?: React.Ref<HTMLButtonElement>;
  bodyRef?: React.Ref<HTMLDivElement>;
  className?: string;
  children: ReactNode;
}

const isTextEntry = (el: EventTarget | null) => {
  const h = el as HTMLElement | null;
  if (!h) return false;
  if (h.tagName === "TEXTAREA" || h.isContentEditable) return false; // Enter is a new line there
  return h.tagName === "INPUT" && !["checkbox", "radio", "button", "submit", "range"].includes((h as HTMLInputElement).type);
};

/** An open row: a brighter inset panel with its head (name, close hint) and its fields. Presentational. */
export function OpenRow({ name, rename, hint, onClose, rowId, headRef, bodyRef, className = "", children }: OpenRowProps) {
  const { t } = useSettings();
  const bodyId = useId();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const startRename = () => {
    if (!rename) return;
    setDraft(rename.text);
    setEditing(true);
  };
  const endRename = (keep: boolean) => {
    setEditing(false);
    const v = draft.trim();
    if (keep && rename && v && v !== rename.text) rename.commit(v);
    // back on the head (a rename may give the row a new id: the screen re-focuses it then)
    requestAnimationFrame(() => (document.querySelector<HTMLElement>(`[data-tc-head="${rowId}"]`) ?? null)?.focus());
  };
  // the head says how to close and, where the name can change, the rename key
  const hintText = hint === true ? (rename ? `${t("thought.close")} · ${t("thought.rename.key")}` : t("thought.close")) : hint || null;
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.defaultPrevented || !onClose || e.nativeEvent.isComposing) return;
    if (e.key === "F2" && rename) {
      // F2 anywhere in the open row renames it
      e.preventDefault();
      startRename();
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "Enter" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey && isTextEntry(e.target)) {
      e.preventDefault();
      onClose();
    }
  };
  const head = (
    <>
      <span
        className={`tc-open-name ${rename ? "is-renamable" : ""}`}
        onClick={
          rename
            ? (e) => {
                // a click on the name renames; anywhere else on the head closes the row
                e.stopPropagation();
                e.preventDefault();
                startRename();
              }
            : undefined
        }
      >
        {name}
      </span>
      {hintText ? <span className="tc-open-hint">{hintText}</span> : null}
    </>
  );
  if (editing && rename)
    return (
      <div className={`tc-open ${className}`} onKeyDown={onKeyDown}>
        <div className="tc-open-head is-editing">
          <input
            className="tc-name-input"
            value={draft}
            autoFocus
            spellCheck={false}
            aria-label={rename.label}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                endRename(true);
              } else if (e.key === "Escape") {
                e.preventDefault();
                endRename(false);
              }
            }}
            onBlur={() => endRename(true)}
          />
          {hintText ? <span className="tc-open-hint">{hintText}</span> : null}
        </div>
        <div ref={bodyRef} id={bodyId} className="tc-open-body">
          {children}
        </div>
      </div>
    );
  return (
    <div className={`tc-open ${className}`} onKeyDown={onKeyDown}>
      {onClose ? (
        <button
          ref={headRef}
          type="button"
          className="tc-open-head"
          data-tc-head={rowId}
          aria-expanded="true"
          aria-controls={bodyId}
          onClick={onClose}
          onKeyDown={(e) => {
            if (e.key === "F2" && rename) {
              e.preventDefault();
              startRename();
            }
          }}
        >
          {head}
        </button>
      ) : (
        <div className="tc-open-head">{head}</div>
      )}
      <div ref={bodyRef} id={bodyId} className="tc-open-body">
        {children}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- a row in a RowList */

export interface RowItemProps {
  /** unique within the RowList */
  id: string;
  name: ReactNode;
  /** closed: the one-line summary */
  summary?: ReactNode;
  /** closed: pills at the right end */
  trailing?: ReactNode;
  /** closed: the chevron (default true) */
  chevron?: boolean;
  /** open: the head's hint (see OpenRow) */
  hint?: ReactNode | boolean;
  /** a row with no body does not open: Enter / click call onActivate instead */
  onActivate?(): void;
  /**
   * a click on an element of the closed line marked data-opens="<section>" (a trailing pill):
   * the row opens there. Called before the row opens; the screen focuses that section.
   */
  onOpenAt?(section: string): void;
  /** the closed line's summary as a refusal or a wait (a sentence instead of the line) */
  summaryTone?: "refused" | "needs" | null;
  /** the open row's name can be changed in place (see OpenRow) */
  rename?: RowRename;
  className?: string;
  /** the open body: FieldLines, InfoLine, Divider, … */
  children?: ReactNode;
}

const FOCUSABLE = 'input:not([disabled]), button:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * One row, connected to its RowList: draws the closed Row or the OpenRow, animates the height
 * between them (a fade only with reduced motion), and puts focus where the controller asks.
 */
export function RowItem({ id, name, summary, trailing, chevron, hint, onActivate, onOpenAt, summaryTone, rename, className = "", children }: RowItemProps) {
  const ctl = useContext(RowsCtx);
  if (!ctl) throw new Error("RowItem must stand inside a RowList");
  const m = useMotionPresets();
  const canOpen = children !== undefined && children !== null && children !== false;
  const isOpen = canOpen && ctl.open === id;
  const wrap = useRef<HTMLDivElement>(null);
  const head = useRef<HTMLButtonElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const lastH = useRef<number | null>(null);
  const moving = useRef(false);
  const mounted = useRef(false);

  // the height it had before this change (kept current while the open body changes)
  useEffect(() => {
    const el = wrap.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => {
      if (!moving.current) lastH.current = el.offsetHeight;
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useLayoutEffect(() => {
    const el = wrap.current;
    if (!el) return;
    // focus first: a closing row hands focus back to its line, an opening one to its first field
    const p = ctl.pending.current;
    if (p && p.id === id) {
      ctl.pending.current = null;
      if (p.target === "head") head.current?.focus();
      else if (p.target === "first") (body.current?.querySelector<HTMLElement>(FOCUSABLE) ?? head.current)?.focus();
      else if (typeof p.target === "object") {
        const at = body.current?.querySelector<HTMLElement>(p.target.selector);
        (at?.matches(FOCUSABLE) ? at : (at?.querySelector<HTMLElement>(FOCUSABLE) ?? body.current?.querySelector<HTMLElement>(FOCUSABLE) ?? head.current))?.focus();
      }
    }
    if (!mounted.current) {
      mounted.current = true;
      lastH.current = el.offsetHeight;
      return;
    }
    const from = lastH.current;
    const to = el.offsetHeight;
    lastH.current = to;
    const inner = el.firstElementChild as HTMLElement | null;
    if (m.reduce) {
      if (inner) void animate(inner, { opacity: [0, 1] }, { duration: 0.15, ease: "linear" });
      return;
    }
    if (from === null || Math.abs(from - to) < 1) return;
    moving.current = true;
    el.classList.add("is-moving");
    const grow = animate(el, { height: [`${from}px`, `${to}px`] }, { duration: 0.22, ease: [0.22, 1, 0.36, 1] });
    const fade = inner ? animate(inner, { opacity: [0, 1] }, { duration: 0.16, delay: 0.04, ease: "linear" }) : null;
    const done = (scroll: boolean) => {
      moving.current = false;
      el.style.height = "";
      el.classList.remove("is-moving");
      if (scroll && isOpen) el.scrollIntoView({ block: "nearest" });
    };
    let cancelled = false;
    void grow.then(() => {
      if (!cancelled) done(true);
    });
    return () => {
      cancelled = true;
      grow.stop();
      fade?.stop();
      if (inner) inner.style.opacity = "";
      done(false);
    };
  }, [isOpen]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div ref={wrap} className={`tc-item ${isOpen ? "is-open" : ""} ${className}`} data-row={id}>
      {isOpen ? (
        <OpenRow name={name} rename={rename} hint={hint} rowId={id} headRef={head} bodyRef={body} onClose={() => ctl.setOpen(null, "head")}>
          {children}
        </OpenRow>
      ) : (
        <Row
          ref={head}
          rowId={id}
          name={name}
          summary={summary}
          trailing={trailing}
          chevron={chevron}
          className={summaryTone ? `has-${summaryTone}` : ""}
          aria-expanded={canOpen ? false : undefined}
          onClick={(e) => {
            const at = (e.target as HTMLElement).closest<HTMLElement>("[data-opens]")?.dataset.opens;
            if (at && canOpen) {
              onOpenAt?.(at);
              ctl.setOpen(id, { selector: `[data-section="${at}"], [data-field="${at}"]` });
            } else if (canOpen) ctl.setOpen(id, "first");
            else onActivate?.();
          }}
        />
      )}
    </div>
  );
}
