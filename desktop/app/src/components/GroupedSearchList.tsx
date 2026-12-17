/**
 * One search field over a grouped list (B2.1 quantities, A3 materials): the
 * suggested few on top; the whole list, grouped, only on "show all" or a search.
 */
import { useMemo, useState, type ReactNode } from "react";
import { useSettings } from "../app/settings";
import { SearchBox } from "./SearchBox";

export interface SearchItem {
  id: string;
  label: string;
  hint?: string;
  meta?: ReactNode;
  disabled?: boolean;
}

export interface SearchGroup {
  id: string;
  label: string;
  items: SearchItem[];
}

interface Props {
  label: string;
  groups: SearchGroup[];
  suggested?: string[];
  value: string | null;
  onPick(id: string): void;
  /** rows shown before "show all" when there is no search */
  max?: number;
}

export function GroupedSearchList({ label, groups, suggested = [], value, onPick, max = 6 }: Props) {
  const { t } = useSettings();
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const flat = useMemo(() => groups.flatMap((g) => g.items.map((it) => ({ ...it, group: g.label }))), [groups]);
  const total = flat.length;

  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (s) {
      const hits = flat.filter((it) => it.label.toLowerCase().includes(s) || it.id.toLowerCase().includes(s) || (it.hint ?? "").toLowerCase().includes(s));
      return groups.map((g) => ({ ...g, items: hits.filter((h) => h.group === g.label) })).filter((g) => g.items.length);
    }
    if (all) return groups;
    const top = suggested.map((id) => flat.find((it) => it.id === id)).filter(Boolean) as SearchItem[];
    const rest = flat.filter((it) => !suggested.includes(it.id)).slice(0, Math.max(0, max - top.length));
    return [{ id: "__top", label: "", items: [...top, ...rest] }];
  }, [q, all, groups, flat, suggested, max]);

  const count = shown.reduce((n, g) => n + g.items.length, 0);
  return (
    <div className="gsl">
      <SearchBox label={label} value={q} onValue={setQ} placeholder={t("generic.search")} />
      <div className="gsl-list" role="listbox" aria-label={label}>
        {shown.map((g) => (
          <div key={g.id} className="gsl-group" role="group" aria-label={g.label || undefined}>
            {g.label ? <p className="gsl-group-label">{g.label}</p> : null}
            {g.items.map((it) => (
              <button
                key={it.id}
                type="button"
                role="option"
                aria-selected={it.id === value}
                aria-disabled={it.disabled || undefined}
                className={`gsl-row ${it.id === value ? "is-selected" : ""} ${suggested.includes(it.id) && !q && !all ? "is-suggested" : ""}`}
                onClick={() => !it.disabled && onPick(it.id)}
              >
                <span className="option-text">
                  <span className="option-label">{it.label}</span>
                  {it.hint ? <span className="option-hint">{it.hint}</span> : null}
                </span>
                {it.meta ? <span className="option-aside">{it.meta}</span> : null}
              </button>
            ))}
          </div>
        ))}
        {count === 0 ? <p className="gsl-empty">{t("search.no_match", { q })}</p> : null}
      </div>
      {!q && !all && total > count ? (
        <button type="button" className="btn btn-quiet gsl-all" onClick={() => setAll(true)}>
          {t("generic.show_all", { n: total })}
        </button>
      ) : null}
    </div>
  );
}
