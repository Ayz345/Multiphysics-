/**
 * The parts list of A2: holds two parts or fifty.
 *
 * One row per part (a repeated part is one row: "Pin × 8, ring"). Children sit
 * under their mother; a layered part's rings and, in a long list, a numbered
 * series (HeatPipe0 … HeatPipe7) fold into one row that opens. Past seven parts
 * a search field filters the list flat. A row brings its part forward on the
 * stage; the chosen row shows its small doors (turn, repeat) and says plainly
 * what is not in this version. Change and Remove are on every editable row.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSettings } from "../../app/settings";
import { EmptyState, SearchBox } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { sizeDisplay } from "../../system/geometry";
import { rowsOf, saidKind, searchRows, type Part, type Row } from "./parts";
import { SaidLines } from "./SaidLines";
import { CrossGlyph, MiniShape, PencilGlyph, Chevron } from "./glyphs";

export const SEARCH_ABOVE = 7;

interface Props {
  parts: Part[];
  selected: string | null;
  /** a row chosen (a part name, or a group id), or null */
  onSelect(sel: { part?: Part; group?: Part[] } | null, id: string | null): void;
  onEdit(p: Part): void;
  onRemove(p: Part | Part[], label: string): void;
  onDoor(door: "turn" | "repeat", p: Part): void;
  confirm: { id: string; label: string } | null;
  onConfirm(yes: boolean): void;
  /** a part picked on the stage: open its group so its row can show */
  reveal: string | null;
}

export function PartsList({ parts, selected, onSelect, onEdit, onRemove, onDoor, confirm, onConfirm, reveal }: Props) {
  const { t, locale } = useSettings();
  const m = useMotionPresets();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<Set<string>>(() => new Set());
  const listRef = useRef<HTMLUListElement>(null);

  // a part picked on the stage: open the groups on its way, then show its row
  useEffect(() => {
    if (!reveal) return;
    setOpen((o) => {
      const n = new Set(o);
      // open every group holding it, at any depth (try until its row shows)
      for (let i = 0; i < 6; i++) {
        const rows = rowsOf(parts, n);
        if (rows.some((r) => r.kind === "part" && r.part.name === reveal)) break;
        for (const r of rows) if (r.kind === "group" && !n.has(r.id) && containsDeep(parts, r.parts, reveal)) n.add(r.id);
      }
      return n;
    });
    window.setTimeout(() => listRef.current?.querySelector(`[data-part="${CSS.escape(reveal)}"]`)?.scrollIntoView({ block: "nearest" }), 40);
  }, [reveal, parts]);

  const rows: Row[] = useMemo(() => (q.trim() ? searchRows(parts, q) : rowsOf(parts, open)), [parts, open, q]);

  const toggle = (id: string) =>
    setOpen((o) => {
      const n = new Set(o);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  /** the remove question on its own line under the row, so a long name never squeezes it */
  const confirmLine = (id: string, label: string) =>
    confirm?.id === id ? (
      <div className="part-confirm-line" role="group" aria-label={confirm.label}>
        <span className="part-confirm-q">{label}</span>
        <span className="part-confirm-acts">
          <button type="button" className="part-act is-danger" onClick={() => onConfirm(true)}>
            {t("a2.remove.yes")}
          </button>
          <button type="button" className="part-act" autoFocus onClick={() => onConfirm(false)}>
            {t("a2.remove.no")}
          </button>
        </span>
      </div>
    ) : null;

  return (
    <div className="sys-list-wrap">
      {parts.length > SEARCH_ABOVE ? (
        <SearchBox
          value={q}
          onValue={setQ}
          label={t("a2.search")}
          placeholder={t("a2.search.placeholder", { n: parts.length })}
          className="sys-search"
          onKeyDown={(e) => {
            if (e.key === "Escape" && q) {
              e.preventDefault();
              setQ("");
            }
          }}
        />
      ) : null}
      {rows.length === 0 ? <EmptyState text={t("a2.search.none", { q: q.trim() })} /> : null}
      <ul ref={listRef} className={`parts-list sys-list ${parts.length > SEARCH_ABOVE && rows.length ? "is-long" : ""}`} aria-label={t("a2.parts")}>
        {rows.map((r) => {
          if (r.kind === "group") {
            const isSel = selected === r.id;
            const first = r.parts[0].body;
            const label = r.layered ? t("a2.group.layers", { name: r.label, n: r.parts.length }) : t("a2.group.series", { name: r.label, n: r.parts.length });
            const gSaid = [...new Set(r.parts.flatMap((q) => q.said))];
            const gKind = saidKind(gSaid);
            return (
              <li key={r.id} className={`part-row sys-group ${isSel ? "is-focused" : ""}`} style={{ marginLeft: r.depth * 18 }}>
                <div className="part-line">
                  <button type="button" className="sys-fold" aria-expanded={r.open} aria-label={t(r.open ? "a2.group.close" : "a2.group.open", { name: r.label })} onClick={() => toggle(r.id)}>
                    <Chevron open={r.open} />
                  </button>
                  <button type="button" className="part-main" title={t("a2.focus", { name: r.label })} onClick={() => onSelect(isSel ? null : { group: r.parts }, isSel ? null : r.id)}>
                    <MiniShape shape={r.layered ? "layered" : String(first.shape)} />
                    <span className="part-name">{r.label}</span>
                    <span className={r.layered ? "part-tag" : "part-count num"}>{r.layered ? t("a2.group.layers.n", { n: r.parts.length }) : `× ${r.parts.length}`}</span>
                    {gKind ? <span className={`part-said is-${gKind === "refused_at_compile" ? "warn" : "note"}`} title={t(gKind === "refused_at_compile" ? "a2.said.mark.warn" : "a2.said.mark.note")} aria-label={t(gKind === "refused_at_compile" ? "a2.said.mark.warn" : "a2.said.mark.note")} /> : null}
                    <span className="part-size num">{sizeDisplay(r.layered ? outerOf(r.parts[r.parts.length - 1].body) : first, locale)}</span>
                  </button>
                  {confirm?.id === r.id ? null : r.layered ? (
                      <span className="part-actions">
                        <button type="button" className="part-icon" aria-label={t("a2.remove", { name: label })} title={t("a2.remove", { name: label })} onClick={() => onRemove(r.parts, r.id)}>
                          <CrossGlyph />
                        </button>
                      </span>
                    ) : null}
                </div>
                {confirmLine(r.id, t("a2.remove.group.confirm", { name: r.label, n: r.parts.length }))}
                {isSel && gSaid.length ? (
                  <div className="sys-doors">
                    <SaidLines said={gSaid} />
                  </div>
                ) : null}
              </li>
            );
          }
          const p = r.part;
          const isSel = selected === p.name;
          const b = p.body;
          const said = saidKind(p.said);
          return (
            <li key={p.name} data-part={p.name} className={`part-row ${isSel ? "is-focused" : ""}`} style={{ marginLeft: r.depth * 18 }}>
              <div className="part-line">
                <button type="button" className="part-main" aria-pressed={isSel} title={t("a2.focus", { name: p.name })} onClick={() => onSelect(isSel ? null : { part: p }, isSel ? null : p.name)}>
                  <MiniShape shape={String(b.shape)} />
                  <span className="part-name">{p.name}</span>
                  {p.copies.length ? <span className="part-count num">× {p.copies.length}</span> : null}
                  {b.rotation ? <span className="part-tag">{t("a2.tag.turned")}</span> : null}
                  {r.hint ? <span className="part-tag">{t("a2.mother.inside", { name: r.hint })}</span> : null}
                  {said ? <span className={`part-said is-${said === "refused_at_compile" ? "warn" : "note"}`} title={t(said === "refused_at_compile" ? "a2.said.mark.warn" : "a2.said.mark.note")} aria-label={t(said === "refused_at_compile" ? "a2.said.mark.warn" : "a2.said.mark.note")} /> : null}
                  <span className="part-size num">{sizeDisplay(b, locale)}</span>
                </button>
                {confirm?.id === p.name ? null : (
                  <span className="part-actions">
                    {b.editable ? (
                      <button type="button" className="part-icon" aria-label={t("a2.edit", { name: p.name })} title={t("a2.edit", { name: p.name })} onClick={() => onEdit(p)}>
                        <PencilGlyph />
                      </button>
                    ) : null}
                    <button type="button" className="part-icon" aria-label={t("a2.remove", { name: p.name })} title={t("a2.remove", { name: p.name })} onClick={() => onRemove(p, p.name)}>
                      <CrossGlyph />
                    </button>
                  </span>
                )}
              </div>
              {confirmLine(p.name, p.copies.length ? t("a2.remove.repeated.confirm", { name: p.name, n: p.copies.length }) : t("a2.remove.confirm", { name: p.name }))}
              <AnimatePresence initial={false}>
                {isSel && (b.editable || p.said.length) ? (
                  <motion.div
                    className="sys-doors"
                    initial={m.reduce ? { opacity: 0 } : { opacity: 0, height: 0 }}
                    animate={{ opacity: 1, height: "auto", transition: m.reduce ? m.react : { duration: 0.2 } }}
                    exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, height: 0, transition: { duration: 0.15 } }}
                  >
                    {p.said.length ? <SaidLines said={p.said} /> : null}
                    {b.editable ? (
                      <>
                        <button type="button" className="sys-door" onClick={() => onDoor("turn", p)}>
                          {b.rotation ? t("a2.door.turn.again") : t("a2.door.turn")}
                        </button>
                        <button type="button" className="sys-door" onClick={() => onDoor("repeat", p)}>
                          {p.copies.length ? t("a2.door.repeat.again") : t("a2.door.repeat")}
                        </button>
                        <span className="sys-later">{t("a2.door.later")}</span>
                      </>
                    ) : null}
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function containsDeep(all: Part[], group: Part[], name: string): boolean {
  const names = new Set(group.map((p) => p.name));
  if (names.has(name)) return true;
  // a child (at any depth) of one of the group's parts
  let cur = all.find((p) => p.name === name);
  for (let i = 0; cur && i < 20; i++) {
    if (names.has(cur.body.mother)) return true;
    cur = all.find((p) => p.name === cur!.body.mother);
  }
  return false;
}

/** a layered part reads as its outermost ring's outer size */
function outerOf(b: Part["body"]): Part["body"] {
  return { ...b, size: b.size ? { ...b.size, inner_diameter: 0 } : b.size };
}
