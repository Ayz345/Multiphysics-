/**
 * Pills: the quiet trigger with a small caret, and the pill that opens a short list in place.
 */
import { forwardRef, useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type HTMLAttributes, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useFieldLabel } from "./fields";

export interface PillProps extends Omit<HTMLAttributes<HTMLElement>, "onClick"> {
  children: ReactNode;
  /** lit: the choice made, or a part in the set */
  selected?: boolean;
  /** no caret: a value, not a trigger */
  plain?: boolean;
  /** a choice that does not apply here (faint, still 4.5:1) */
  muted?: boolean;
  /** a toggle pill (aria-pressed): lit when true */
  pressed?: boolean;
  onClick?(e: MouseEvent<HTMLButtonElement>): void;
  disabled?: boolean;
}

/**
 * A small pill. With onClick (or pressed) it is a button; without, a passive span (inside a
 * closed row, which is itself the button).
 */
export const Pill = forwardRef<HTMLElement, PillProps>(function Pill({ children, selected, plain, muted, pressed, onClick, disabled, className = "", ...rest }, ref) {
  const labelId = useFieldLabel();
  const selfId = useId();
  const cls = `tc-pill ${plain ? "tc-pill--plain" : ""} ${muted ? "tc-pill--muted" : ""} ${selected || pressed ? "is-selected" : ""} ${className}`;
  if (onClick || pressed !== undefined) {
    return (
      <button
        ref={ref as React.Ref<HTMLButtonElement>}
        id={selfId}
        type="button"
        className={cls}
        aria-pressed={pressed}
        aria-labelledby={labelId ? `${labelId} ${selfId}` : undefined}
        disabled={disabled}
        onClick={onClick}
        {...rest}
      >
        {children}
      </button>
    );
  }
  return (
    <span ref={ref as React.Ref<HTMLSpanElement>} className={cls} {...rest}>
      {children}
    </span>
  );
});

/** A wrap of pills (the parts a reaction happens in). */
export function PillSet({ children, label }: { children: ReactNode; label?: string }) {
  const labelId = useFieldLabel();
  return (
    <div className="tc-pillset" role="group" aria-label={label} aria-labelledby={label ? undefined : (labelId ?? undefined)}>
      {children}
    </div>
  );
}

export interface MenuOption<T extends string = string> {
  id: T;
  label: string;
  /** a second, fainter line */
  detail?: string;
  /** shown, not chosen: its `detail` says why */
  disabled?: boolean;
}

export interface PillMenuProps<T extends string> {
  value: T | null;
  options: readonly MenuOption<T>[];
  onChange(id: NoInfer<T>): void;
  /** the pill's words; default: the chosen option's label */
  label?: ReactNode;
  selected?: boolean;
  plain?: boolean;
  /** an accessible name outside a Field */
  "aria-label"?: string;
  className?: string;
  style?: CSSProperties;
}

/**
 * A pill that opens its short list of choices right under it. Keyboard: Enter / Space / Down
 * open; Up / Down / Home / End move; Enter or Space chooses; Escape or Tab closes (Escape does
 * not close the row around it). The list is a flat dark surface (no third blur).
 */
export function PillMenu<T extends string>({ value, options, onChange, label, selected, plain, className = "", style, ...aria }: PillMenuProps<T>) {
  const labelId = useFieldLabel();
  const selfId = useId();
  const listId = useId();
  const btn = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pos, setPos] = useState<CSSProperties>({});
  const chosen = options.find((o) => o.id === value);

  const show = (at?: number) => {
    const r = btn.current?.getBoundingClientRect();
    if (!r) return;
    const need = Math.min(280, options.length * 38 + 8);
    const below = window.innerHeight - r.bottom - 12 >= need || r.top < need + 12;
    setPos(below ? { left: r.left, top: r.bottom + 6, minWidth: r.width } : { left: r.left, bottom: window.innerHeight - r.top + 6, minWidth: r.width });
    const i = options.findIndex((o) => o.id === value);
    setActive(at ?? Math.max(0, i));
    setOpen(true);
  };
  const close = (refocus: boolean) => {
    setOpen(false);
    if (refocus) btn.current?.focus();
  };
  const choose = (i: number) => {
    const o = options[i];
    if (o?.disabled) return;
    if (o) onChange(o.id);
    close(true);
  };

  useLayoutEffect(() => {
    if (open) list.current?.focus();
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => {
      const t = e.target as Node;
      if (!btn.current?.contains(t) && !list.current?.contains(t)) setOpen(false);
    };
    const scroll = (e: Event) => {
      if (!list.current?.contains(e.target as Node)) setOpen(false);
    };
    const resize = () => setOpen(false);
    window.addEventListener("pointerdown", away, true);
    window.addEventListener("scroll", scroll, true);
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("pointerdown", away, true);
      window.removeEventListener("scroll", scroll, true);
      window.removeEventListener("resize", resize);
    };
  }, [open]);
  useEffect(() => {
    if (open) list.current?.querySelector(`[data-i="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  const onButtonKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      show();
    }
  };
  const onListKey = (e: KeyboardEvent<HTMLUListElement>) => {
    const n = options.length;
    let handled = true;
    if (e.key === "ArrowDown") setActive((a) => (a + 1) % n);
    else if (e.key === "ArrowUp") setActive((a) => (a - 1 + n) % n);
    else if (e.key === "Home") setActive(0);
    else if (e.key === "End") setActive(n - 1);
    else if (e.key === "Enter" || e.key === " ") choose(active);
    else if (e.key === "Escape") close(true);
    else if (e.key === "Tab") {
      close(false);
      btn.current?.focus();
      handled = false; // Tab then moves on from the pill
    } else handled = false;
    if (handled) e.preventDefault();
  };

  return (
    <span className={`tc-menu-wrap ${className}`} style={style}>
      <button
        ref={btn}
        id={selfId}
        type="button"
        className={`tc-pill ${plain ? "tc-pill--plain" : ""} ${selected ? "is-selected" : ""}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={aria["aria-label"]}
        aria-labelledby={aria["aria-label"] ? undefined : labelId ? `${labelId} ${selfId}` : undefined}
        onClick={() => (open ? close(true) : show())}
        onKeyDown={onButtonKey}
      >
        {label ?? chosen?.label ?? ""}
      </button>
      {open
        ? createPortal(
            <ul
              ref={list}
              id={listId}
              role="listbox"
              tabIndex={-1}
              className="tc-menu"
              style={pos}
              aria-labelledby={selfId}
              aria-activedescendant={`${listId}-${active}`}
              onKeyDown={onListKey}
            >
              {options.map((o, i) => (
                <li
                  key={o.id}
                  id={`${listId}-${i}`}
                  data-i={i}
                  role="option"
                  aria-selected={o.id === value}
                  aria-disabled={o.disabled || undefined}
                  className={`tc-menu-item ${i === active ? "is-active" : ""} ${o.disabled ? "is-disabled" : ""}`}
                  onPointerEnter={() => setActive(i)}
                  onClick={() => choose(i)}
                >
                  <span>{o.label}</span>
                  {o.detail ? <small>{o.detail}</small> : null}
                </li>
              ))}
            </ul>,
            document.body,
          )
        : null}
    </span>
  );
}

export interface PillChecksProps<T extends string> {
  values: readonly T[];
  options: readonly MenuOption<T>[];
  /** the new set, in the options' order */
  onChange(values: NoInfer<T>[]): void;
  /** the pill's words when nothing is chosen */
  empty: string;
  /** the pill's own words instead of the chosen names ("Number and curve") */
  label?: ReactNode;
  plain?: boolean;
  "aria-label"?: string;
}

/**
 * A pill naming the chosen few ("Hücre A, Hücre C") that opens its list in place; each choice
 * toggles (aria-multiselectable) and the list stays open until Escape, Tab or a click away.
 * Keyboard as PillMenu, Space or Enter toggles.
 */
export function PillChecks<T extends string>({ values, options, onChange, empty, label, plain = true, ...aria }: PillChecksProps<T>) {
  const labelId = useFieldLabel();
  const selfId = useId();
  const listId = useId();
  const btn = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pos, setPos] = useState<CSSProperties>({});
  const on = new Set(values);
  const words = options.filter((o) => on.has(o.id)).map((o) => o.label).join(", ") || empty;

  const show = () => {
    const r = btn.current?.getBoundingClientRect();
    if (!r) return;
    const need = Math.min(280, options.length * 38 + 8);
    const below = window.innerHeight - r.bottom - 12 >= need || r.top < need + 12;
    setPos(below ? { left: r.left, top: r.bottom + 6, minWidth: r.width } : { left: r.left, bottom: window.innerHeight - r.top + 6, minWidth: r.width });
    setActive(0);
    setOpen(true);
  };
  const close = (refocus: boolean) => {
    setOpen(false);
    if (refocus) btn.current?.focus();
  };
  const toggle = (i: number) => {
    const o = options[i];
    if (!o || o.disabled) return;
    const next = new Set(on);
    if (next.has(o.id)) next.delete(o.id);
    else next.add(o.id);
    onChange(options.filter((x) => next.has(x.id)).map((x) => x.id));
  };

  useLayoutEffect(() => {
    if (open) list.current?.focus();
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => {
      const t = e.target as Node;
      if (!btn.current?.contains(t) && !list.current?.contains(t)) setOpen(false);
    };
    const scroll = (e: Event) => {
      if (!list.current?.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener("pointerdown", away, true);
    window.addEventListener("scroll", scroll, true);
    window.addEventListener("resize", () => setOpen(false), { once: true });
    return () => {
      window.removeEventListener("pointerdown", away, true);
      window.removeEventListener("scroll", scroll, true);
    };
  }, [open]);

  const onListKey = (e: KeyboardEvent<HTMLUListElement>) => {
    const n = options.length;
    let handled = true;
    if (e.key === "ArrowDown") setActive((a) => (a + 1) % n);
    else if (e.key === "ArrowUp") setActive((a) => (a - 1 + n) % n);
    else if (e.key === "Home") setActive(0);
    else if (e.key === "End") setActive(n - 1);
    else if (e.key === "Enter" || e.key === " ") toggle(active);
    else if (e.key === "Escape") close(true);
    else if (e.key === "Tab") {
      close(false);
      btn.current?.focus();
      handled = false;
    } else handled = false;
    if (handled) e.preventDefault();
  };

  return (
    <span className="tc-menu-wrap">
      <button
        ref={btn}
        id={selfId}
        type="button"
        className={`tc-pill ${plain ? "tc-pill--plain" : ""}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={aria["aria-label"]}
        aria-labelledby={aria["aria-label"] ? undefined : labelId ? `${labelId} ${selfId}` : undefined}
        onClick={() => (open ? close(true) : show())}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            show();
          }
        }}
      >
        {label ?? words}
      </button>
      {open
        ? createPortal(
            <ul ref={list} id={listId} role="listbox" aria-multiselectable="true" tabIndex={-1} className="tc-menu" style={pos} aria-labelledby={selfId} aria-activedescendant={`${listId}-${active}`} onKeyDown={onListKey}>
              {options.map((o, i) => (
                <li key={o.id} id={`${listId}-${i}`} role="option" aria-selected={on.has(o.id)} aria-disabled={o.disabled || undefined} className={`tc-menu-item ${i === active ? "is-active" : ""} ${o.disabled ? "is-disabled" : ""}`} onPointerEnter={() => setActive(i)} onClick={() => toggle(i)}>
                  <span>
                    {on.has(o.id) ? "✓ " : ""}
                    {o.label}
                  </span>
                  {o.detail ? <small>{o.detail}</small> : null}
                </li>
              ))}
            </ul>,
            document.body,
          )
        : null}
    </span>
  );
}
