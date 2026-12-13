import type { ReactNode } from "react";

/** The one question of a card and its "why" line. */
export function CardHeader({ prompt, why, size = "m", id }: { prompt: ReactNode; why?: ReactNode; size?: "s" | "m" | "l"; id?: string }) {
  return (
    <header className="card-header">
      <h1 id={id} className={`question question-${size}`}>
        {prompt}
      </h1>
      {why ? <p className="why">{why}</p> : null}
    </header>
  );
}
