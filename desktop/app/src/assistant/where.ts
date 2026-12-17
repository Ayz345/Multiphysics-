/**
 * How a screen puts the assistant beside itself: one line in the screen.
 *
 *   useAssistantWhere({ kind: "card", card: "system" }, (row, section) => ctx.openRow(row, section), reload);
 *   useAssistantWhere({ kind: "run" });
 *   useAssistantWhere({ kind: "answer" });
 *
 * The dock (mounted once by the shell) draws the panel or its button only while some screen of the
 * study has said where it stands; Home says nothing, so Home never shows it.
 */
import { useEffect, useId, useRef } from "react";
import { claimWhere, releaseWhere, type DraftSide, type Where } from "./state";

export function useAssistantWhere(where: Where | null, openRow?: (row: string, section?: string | null) => void, reload?: () => void, draft?: DraftSide) {
  const owner = useId();
  const opener = useRef(openRow);
  opener.current = openRow;
  const again = useRef(reload);
  again.current = reload;
  const side = useRef(draft);
  side.current = draft;
  const key = where ? (where.kind === "card" ? `card:${where.card}` : where.kind) : "";
  useEffect(() => {
    if (!where) return;
    claimWhere({ owner, where, openRow: (row, section) => opener.current?.(row, section), reload: () => again.current?.(),
      ...(side.current
        ? {
            draft: {
              begin: () => side.current!.begin(),
              end: (keep: boolean) => side.current!.end(keep),
              apply: () => side.current!.apply(),
              drop: () => side.current!.drop(),
            },
          }
        : {}),
    });
    return () => releaseWhere(owner);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
}
