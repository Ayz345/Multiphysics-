/**
 * The thought card: one card on screen, left of the stage, in liquid glass. A title in large
 * light type, one line of note, then the rows (and whatever stands between them).
 */
import { forwardRef, useEffect, useId, useLayoutEffect, useRef, type ReactNode } from "react";

export interface ThoughtCardProps {
  /** "What is it made of?" */
  title: ReactNode;
  /** one line under the title */
  note?: ReactNode;
  /** at the title's right (the model card's rigour pill) */
  aside?: ReactNode;
  /** after everything else (the model's contract) */
  footer?: ReactNode;
  /** above the title (the assistant's turn strip: "Drafted from your words … · Undo") */
  strip?: ReactNode;
  /**
   * the compact rules on a small window (below 900 px high or 1400 px wide), as the mockups give
   * them: "question" (soru.html) or "model" (model.html, a step tighter). The system and effects
   * cards have none.
   */
  dense?: "question" | "model";
  /** align the shell's bottom row (Back · Continue) with the card's left edge; default true */
  alignBottom?: boolean;
  className?: string;
  children?: ReactNode;
}

/**
 * Stands fixed on the window (like the mockups): never scrolls the page. On a short window the
 * card's content scrolls inside the glass, its scrollbar hidden, and fades at the bottom while
 * there is more below (Home's sheet does the same). The ref is the glass (for a Motion entrance).
 */
export const ThoughtCard = forwardRef<HTMLElement, ThoughtCardProps>(function ThoughtCard(
  { title, note, aside, footer, strip, dense, alignBottom = true, className = "", children },
  ref,
) {
  const titleId = useId();
  const body = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!alignBottom) return;
    const root = document.documentElement;
    root.style.setProperty("--bottom-left", "var(--tc-left)");
    return () => {
      root.style.removeProperty("--bottom-left");
    };
  }, [alignBottom]);
  // "more below": set on scroll and on any change of size (a row opening), never in a loop
  useEffect(() => {
    const el = body.current;
    if (!el) return;
    const read = () => el.classList.toggle("is-more", el.scrollHeight - el.clientHeight - el.scrollTop > 2);
    read();
    el.addEventListener("scroll", read, { passive: true });
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(read);
    ro?.observe(el);
    for (const c of el.children) ro?.observe(c);
    const mo = new MutationObserver(() => {
      ro?.disconnect();
      ro?.observe(el);
      for (const c of el.children) ro?.observe(c);
      read();
    });
    mo.observe(el, { childList: true });
    return () => {
      el.removeEventListener("scroll", read);
      ro?.disconnect();
      mo.disconnect();
    };
  }, []);
  const h = (
    <h1 id={titleId} className="tc-title">
      {title}
    </h1>
  );
  const densCls = dense === "model" ? "tc-card--dense" : dense === "question" ? "tc-card--dense tc-card--dense-q" : "";
  return (
    <div className="tc-place">
      <section ref={ref} className={`tc-card glass ${densCls} ${className}`} aria-labelledby={titleId}>
        {/* the title line stays at the top of the card; only what is under it scrolls (A6) */}
        <div className="tc-card-top">
          {strip}
          {aside ? (
            <div className="tc-head">
              {h}
              {aside}
            </div>
          ) : (
            h
          )}
        </div>
        <div ref={body} className="tc-card-body">
          {note ? <p className="tc-note">{note}</p> : null}
          {children}
          {footer}
        </div>
      </section>
    </div>
  );
});
