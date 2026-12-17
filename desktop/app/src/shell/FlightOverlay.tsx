import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { useShell } from "../app/shell";
import { easeInOut } from "../design/tokens";

const LH = 1.15;

/**
 * A1 -> A2: the sentence shrinks and flies up to become the sentence bar.
 * The A1 screen hands over the text and where it was; the
 * bar registers where it will be. Text is re-laid each frame (font size), not
 * scaled, so it stays crisp.
 */
export function FlightOverlay() {
  const shell = useShell();
  const f = shell.flight;
  const [to, setTo] = useState<{ left: number; cy: number; fontSize: number; clip: string } | null>(null);

  useEffect(() => {
    setTo(null);
    if (!f) return;
    let raf = 0;
    let tries = 0;
    const look = () => {
      const el = shell.barTextEl.current;
      if (el) {
        const r = el.getBoundingClientRect();
        if (r.width > 0) {
          // the pill holds the text at every frame: at the bar's height nothing shows outside the
          // pill's left edge and the text's own right edge (the close mark stays clear)
          const pill = (el.closest(".sentence-bar") as HTMLElement | null)?.getBoundingClientRect() ?? r;
          const x0 = Math.min(pill.left + 12, r.left);
          const x1 = r.right;
          const yb = pill.bottom;
          const clip = `polygon(${x0}px 0, ${x1}px 0, ${x1}px ${yb}px, 100% ${yb}px, 100% 100%, 0 100%, 0 ${yb}px, ${x0}px ${yb}px)`;
          setTo({ left: r.left, cy: r.top + r.height / 2, fontSize: parseFloat(getComputedStyle(el).fontSize) || 14, clip });
          return;
        }
      }
      if (++tries > 180) {
        shell.endFlight();
        return;
      }
      raf = requestAnimationFrame(look);
    };
    raf = requestAnimationFrame(look);
    return () => cancelAnimationFrame(raf);
  }, [f]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!f) return null;
  const fromCy = f.from.top + f.from.height / 2;
  // the text keeps its starting size and is scaled down from its left edge: fontSize itself was
  // never animated here (it stayed at the starting size and jumped at the end)
  const start = { left: f.from.left, top: fromCy - (f.fontSize * LH) / 2, scale: 1, fontWeight: 300, letterSpacing: "-0.035em" };
  return (
    <div className="flight-clip" aria-hidden="true" style={{ position: "fixed", inset: 0, zIndex: 80, pointerEvents: "none", clipPath: to?.clip }}>
    <motion.div
      className="flight"
      initial={start}
      animate={
        to
          ? { left: to.left, top: to.cy - (f.fontSize * LH) / 2, scale: to.fontSize / f.fontSize, fontWeight: 430, letterSpacing: "-0.005em" }
          : start
      }
      // the type reaches the bar's size well before the text reaches the bar, so the pill holds it
      // at every frame (a large sentence arriving at full size spilled out of it)
      transition={
        to
          ? { duration: 0.72, ease: easeInOut, scale: { duration: 0.42, ease: [0.22, 1, 0.36, 1] }, fontWeight: { duration: 0.42 }, letterSpacing: { duration: 0.42 } }
          : { duration: 0 }
      }
      onAnimationComplete={() => {
        if (to) shell.endFlight();
      }}
      style={{ lineHeight: LH, position: "absolute", fontSize: f.fontSize, transformOrigin: "0% 50%" }}
    >
      {f.text}
    </motion.div>
    </div>
  );
}
