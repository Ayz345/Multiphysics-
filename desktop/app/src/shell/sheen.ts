/**
 * The pointer's sheen on clickable glass:
 * the rim's highlight follows the pointer over a `.glass.is-click` element
 * (--mx, --my in % of its box). One passive listener; it writes two custom
 * properties and never asks for a frame of its own. With reduced motion it is
 * not installed and the highlight stays where the recipe puts it.
 */
export function installSheen(): () => void {
  if (document.documentElement.dataset.reduceMotion === "true") return () => undefined;
  const move = (e: PointerEvent) => {
    const el = (e.target as Element | null)?.closest?.(".glass.is-click") as HTMLElement | null;
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--mx", `${(((e.clientX - r.left) / Math.max(1, r.width)) * 100).toFixed(1)}%`);
    el.style.setProperty("--my", `${(((e.clientY - r.top) / Math.max(1, r.height)) * 100).toFixed(1)}%`);
  };
  window.addEventListener("pointermove", move, { passive: true });
  return () => window.removeEventListener("pointermove", move);
}
