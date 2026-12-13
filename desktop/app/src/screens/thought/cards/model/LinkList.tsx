/**
 * "What passes between them", opened (model2.html ?dongu): one line per link, the quantity in plain
 * words, from → to in the mono face, where · how often at the right. A link the service says is not
 * proven by the core's own studies (`proven: null`) carries a quiet mark, and the sentence
 * once under the list; a proven link says its proof under its line. A list, read in order; nothing in it is a control.
 */
import { useId } from "react";
import type { Txt } from "../../../../api/types";
import { useSettings } from "../../../../app/settings";
import type { LinkView } from "./types";
import "./model.css";

export interface LinkListProps {
  links: LinkView[];
  /** the service's sentence for a link not proven by the core's own studies */
  unprovenNote?: Txt | null;
  label?: string;
}

export function LinkList({ links, unprovenNote, label }: LinkListProps) {
  const { t, tx } = useSettings();
  const noteId = useId();
  const unproven = links.some((l) => !l.proven);
  const note = unprovenNote ? tx(unprovenNote) : t("thought.model.link.unproven");
  return (
    <>
      <ul className="tc-m-links" aria-label={label ?? t("thought.model.links")}>
        {links.map((l) => (
          <li key={l.id} className="tc-m-link">
            <span className="tc-m-link-what">
              {tx(l.quantity)}
              {l.proven ? null : (
                <span className="tc-m-unproven" role="img" aria-label={note} title={note}>
                  ◦
                </span>
              )}
            </span>
            <span className="tc-m-link-way">
              {tx(l.from)} → {tx(l.to)}
            </span>
            <span className="tc-m-link-how">
              {tx(l.where)} · {tx(l.cadence)}
            </span>
            {/* what proves it (S9): the service's line; a link not proven carries the mark and the note under the list */}
            {l.proven && l.proof ? <span className="tc-m-link-proof">{tx(l.proof)}</span> : null}
          </li>
        ))}
      </ul>
      {unproven ? (
        <p id={noteId} className="tc-m-links-note">
          <span aria-hidden="true">◦ </span>
          {note}
        </p>
      ) : null}
    </>
  );
}
