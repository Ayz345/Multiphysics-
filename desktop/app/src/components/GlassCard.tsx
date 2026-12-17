import { forwardRef, type HTMLAttributes } from "react";

interface Props extends HTMLAttributes<HTMLElement> {
  /** "wide" (<= 640 px) for question cards, "narrow" (~432 px) when the stage is the main actor */
  width?: "wide" | "narrow" | "auto";
  /** "none" drops the inner padding (lists that run to the edge) */
  pad?: "card" | "none" | "small";
  as?: "section" | "div" | "aside";
}

/**
 * The glass recipe: blur 28 px + saturate 140 %, 24 px radius,
 * 1 px light edge from the top-left, a fine sheen on top, a wide soft shadow,
 * and a >= 60 % dark scrim behind text. A GlassCard is a first glass layer; at
 * most one more glass layer may sit over it. Inside it, use flat surfaces.
 */
export const GlassCard = forwardRef<HTMLElement, Props>(function GlassCard(
  { width = "wide", pad = "card", as: Tag = "section", className = "", children, ...rest },
  ref,
) {
  return (
    <Tag ref={ref as never} className={`glass card card-${width} pad-${pad} ${className}`} {...rest}>
      {children}
    </Tag>
  );
});
