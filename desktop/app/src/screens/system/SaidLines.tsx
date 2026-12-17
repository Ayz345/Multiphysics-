/**
 * What the core says of a part's place (geometry said / said_here): a
 * sentence the compile refuses (two parts overlapping in their mother) or a
 * note beside the answer (a child's space cut out of its mother). The core's
 * own words, with the service's line on what it means. A warning, never a
 * refusal: the change is kept.
 */
import { useSettings } from "../../app/settings";
import type { Said } from "./parts";

export function SaidLines({ said, here = false }: { said: Said[]; here?: boolean }) {
  const { t, tx } = useSettings();
  if (!said.length) return null;
  return (
    <div className={`sys-said ${here ? "is-here" : ""}`} role="status">
      <ul>
        {said.map((s, i) => (
          <li key={i} className={s.kind === "refused_at_compile" ? "is-warn" : "is-note"}>
            <span className="sys-said-mark" aria-hidden="true" />
            <span className="sys-said-body">
              <span className="sys-said-text">{tx(s.text)}</span>
              {s.means ? <span className="sys-said-means">{tx(s.means)}</span> : null}
            </span>
          </li>
        ))}
      </ul>
      {here ? <p className="sys-said-go">{t("a2.said.go")}</p> : null}
    </div>
  );
}
