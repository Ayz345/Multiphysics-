/** Small line glyphs of the parts list (currentColor, aria-hidden). */

export function MiniShape({ shape }: { shape: string }) {
  const s = { width: 14, height: 14, viewBox: "0 0 14 14", fill: "none", stroke: "currentColor", strokeWidth: 1.1, "aria-hidden": true } as const;
  if (shape === "box")
    return (
      <svg {...s}>
        <path d="M2.5 4.5 L7 2.5 L11.5 4.5 L7 6.5 Z M2.5 4.5 V9.5 L7 11.5 V6.5 M7 11.5 L11.5 9.5 V4.5" strokeLinejoin="round" />
      </svg>
    );
  if (shape === "tube")
    return (
      <svg {...s}>
        <ellipse cx="7" cy="3.5" rx="4.5" ry="1.6" />
        <path d="M2.5 3.5 V10.5 A4.5 1.6 0 0 0 11.5 10.5 V3.5" />
      </svg>
    );
  if (shape === "layered")
    return (
      <svg {...s}>
        <circle cx="7" cy="7" r="5" />
        <circle cx="7" cy="7" r="3" />
        <circle cx="7" cy="7" r="1.2" />
      </svg>
    );
  return (
    <svg {...s}>
      <circle cx="7" cy="7" r="4.8" />
      <path d="M2.2 7 A4.8 1.6 0 0 0 11.8 7" />
    </svg>
  );
}

export const PlusGlyph = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
    <path d="M6 2 V10 M2 6 H10" strokeLinecap="round" />
  </svg>
);
export const PencilGlyph = () => (
  <svg width="13" height="13" viewBox="0 0 13 13" fill="none" stroke="currentColor" strokeWidth="1.15" aria-hidden="true">
    <path d="M8.6 2.4 L10.6 4.4 L4.6 10.4 L2.2 10.8 L2.6 8.4 Z" strokeLinejoin="round" />
  </svg>
);
export const CrossGlyph = () => (
  <svg width="11" height="11" viewBox="0 0 11 11" stroke="currentColor" strokeWidth="1.15" aria-hidden="true">
    <path d="M2 2 L9 9 M9 2 L2 9" strokeLinecap="round" />
  </svg>
);
export const Chevron = ({ open }: { open: boolean }) => (
  <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true" style={{ transform: open ? "rotate(90deg)" : undefined, transition: "transform 150ms" }}>
    <path d="M3.5 2 L6.5 5 L3.5 8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
