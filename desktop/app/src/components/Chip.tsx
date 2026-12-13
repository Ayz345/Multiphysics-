import type { ReactNode } from "react";

interface Props {
  label: ReactNode;
  /** the value, in mono when numeric */
  detail?: ReactNode;
  glyph?: ReactNode;
  active?: boolean;
  dashed?: boolean;
  onClick?: () => void;
  title?: string;
}

/** An answered thing: a body, a goal, a load. Clicking it goes to it. */
export function Chip({ label, detail, glyph, active, dashed, onClick, title }: Props) {
  const content = (
    <>
      {glyph ? <span className="chip-glyph">{glyph}</span> : null}
      <span className="chip-label">{label}</span>
      {detail ? <span className="chip-detail">{detail}</span> : null}
    </>
  );
  const cls = `chip ${active ? "is-active" : ""} ${dashed ? "is-dashed" : ""}`;
  if (!onClick) return <span className={cls}>{content}</span>;
  return (
    <button type="button" className={cls} onClick={onClick} title={title} aria-label={title}>
      {content}
    </button>
  );
}
