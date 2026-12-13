/**
 * The model card's add line: "+ Something else also happens" and, only when the service's card
 * offers anything under it, "+ Connect a solver". Either opens a short list in place under the line:
 * the entries the service offers (an unavailable one faded with its reason, never chosen); an entry
 * that can live on some parts only then asks which parts (all of its parts lit to begin with) and
 * is added with "Add". Escape closes the list and gives focus back to its button.
 */
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useSettings } from "../../../../app/settings";
import { AddButton, AddLine, InfoLink } from "../../../../ui/thought";
import { PartsPick } from "./LeadInputs";
import type { AddChoice } from "./types";
import "./model.css";

type Kind = "phenomenon" | "solver";

export interface ModelAddProps {
  phenomena: AddChoice[];
  /** empty: "+ Connect a solver" is not drawn */
  solvers: AddChoice[];
  onAdd(kind: Kind, choice: AddChoice, parts: string[]): void;
  /** the buttons' words when the service gives them (model.add); default the app's */
  labels?: { phenomenon?: ReactNode; solver?: ReactNode };
  tight?: boolean;
  style?: React.CSSProperties;
  /** the list open at first (the dev page shows it so) */
  initialOpen?: Kind | null;
  /** a list shown as it is, nothing in it chosen here (a form for it is not designed yet) */
  readOnly?: Kind[];
}

export function ModelAdd({ phenomena, solvers, onAdd, labels, tight, style, initialOpen = null, readOnly = [] }: ModelAddProps) {
  const { t, tx } = useSettings();
  const [open, setOpen] = useState<Kind | null>(initialOpen);
  const [picked, setPicked] = useState<AddChoice | null>(null);
  const [parts, setParts] = useState<string[]>([]);
  const panel = useRef<HTMLDivElement>(null);
  const buttons = useRef<HTMLDivElement>(null);
  const list = open === "solver" ? solvers : phenomena;

  // focus moves into the list only when the person opened it (not on a list open from the start)
  const asked = useRef(false);
  useEffect(() => {
    if (!open || !asked.current) return;
    // into the list's first choice; a list shown as it is keeps focus in its panel (Escape closes it)
    const first = panel.current?.querySelector<HTMLElement>("button:not([disabled])");
    if (first) first.focus();
    else panel.current?.focus();
  }, [open, picked]);

  const close = () => {
    const was = open;
    setOpen(null);
    setPicked(null);
    requestAnimationFrame(() => buttons.current?.querySelectorAll<HTMLElement>(".tc-plus")[was === "solver" ? 1 : 0]?.focus());
  };
  const choose = (c: AddChoice) => {
    if (!c.available || !open) return;
    if (c.form) {
      onAdd(open, c, []);
      close();
      return;
    }
    const ps = c.parts ?? [];
    if (ps.length > 1) {
      asked.current = true;
      setPicked(c);
      setParts(ps);
      return;
    }
    onAdd(open, c, ps);
    close();
  };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    }
  };
  const toggle = (k: Kind) => {
    asked.current = true;
    setPicked(null);
    setOpen((o) => (o === k ? null : k));
  };

  return (
    <>
      <div ref={buttons} style={{ display: "contents" }}>
        <AddLine tight={tight} style={style}>
          <AddButton onClick={() => toggle("phenomenon")}>{labels?.phenomenon ?? t("thought.model.add.phenomenon")}</AddButton>
          {solvers.length ? <AddButton onClick={() => toggle("solver")}>{labels?.solver ?? t("thought.model.add.solver")}</AddButton> : null}
        </AddLine>
      </div>
      {open ? (
        <div ref={panel} className="tc-m-addlist" tabIndex={-1} onKeyDown={onKeyDown}>
          {picked ? (
            <>
              <p className="tc-m-add-head">{tx(picked.label)}</p>
              <PartsPick parts={picked.parts ?? []} on={parts} onChange={setParts} />
              <div className="tc-m-add-foot">
                <AddButton
                  onClick={() => {
                    onAdd(open, picked, parts);
                    close();
                  }}
                >
                  {t("thought.model.add.confirm")}
                </AddButton>
                <InfoLink onClick={close}>{t("thought.model.add.cancel")}</InfoLink>
              </div>
            </>
          ) : (
            <ul className="tc-m-picks" aria-label={t("thought.model.add.which")}>
              {list.map((c) =>
                open && readOnly.includes(open) ? (
                  <li key={c.id} className={`tc-m-pick is-static ${c.available ? "" : "is-off"}`}>
                    <strong>{tx(c.label)}</strong>
                    {!c.available && c.why_not ? <small>{tx(c.why_not)}</small> : c.detail ? <small>{tx(c.detail)}</small> : null}
                  </li>
                ) : (
                <li key={c.id}>
                  <button type="button" className={`tc-m-pick ${c.available ? "" : "is-off"}`} disabled={!c.available} aria-disabled={!c.available || undefined} onClick={() => choose(c)}>
                    <strong>{tx(c.label)}</strong>
                    {!c.available && c.why_not ? <small>{tx(c.why_not)}</small> : c.detail ? <small>{tx(c.detail)}</small> : null}
                  </button>
                </li>
                ),
              )}
            </ul>
          )}
        </div>
      ) : null}
    </>
  );
}
