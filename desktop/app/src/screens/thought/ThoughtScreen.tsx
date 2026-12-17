/**
 * The frame every thought card uses (PROTOCOL.md "Thought cards"). It reads the card, keeps the one
 * open row (`open: {row, section}` goes with every read and edit, so the reply comes back with the
 * row still open), draws the rows (the card's own bodies plug in per Row.kind, ./cards.ts), says a
 * refusal on its row in the sentence it carries, says the assumptions and the add line, lights the
 * open row's parts on the stage, and hands Back / Continue to the shell. A card not built yet
 * shows its title and note and a plain line, never a crash.
 *
 * Keys: Up / Down move between rows, Enter opens or closes one (in a box: commits and closes),
 * Escape closes without the half-typed value; with no row in focus, Enter is Continue and Escape
 * is Back (the shell's).
 */
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Txt } from "../../api/types";
import { isThoughtCursor, thoughtCursor, thoughtPlace, useFlow } from "../../app/flow";
import { useBottom } from "../../app/shell";
import { useSettings } from "../../app/settings";
import { ErrorState, LoadingState } from "../../components";
import { useStageLayer, type BodyStyle } from "../../stage/layers";
import { stage } from "../../stage/Stage";
import { AddButton, AddLine, Assumption, Divider, InfoLine, Pill, PillMenu, RowItem, RowList, ThoughtCard as CardFrame, useOneOpen, type RowFocus } from "../../ui/thought";
import { cardDef, takeArrival, type CardCtx } from "./cards";
import { thought } from "./client";
import { seedMockScene } from "./mock";
import { setThoughtFlow } from "./store";
import { Said } from "./text";
import { rowMarkOf, TurnStrip, useAssistantTurn, useAssistantWhere, withRowMark } from "../../assistant";
import { THOUGHT_CARDS, type OpenRowRef, type Row, type ThoughtCardId, type ThoughtReply } from "./types";

type Load = { status: "loading" } | { status: "ready" } | { status: "error"; message: string };

export function ThoughtScreen({ cardId }: { cardId: ThoughtCardId }) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const def = cardDef(cardId);
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [reply, setReply] = useState<ThoughtReply | null>(null);
  const [open, setOpenRow] = useState<OpenRowRef | null>(null);
  const [refused, setRefused] = useState<{ row: string; text: Txt } | null>(null);
  const [notes, setNotes] = useState<Txt[]>([]);
  const openRef = useRef(open);
  openRef.current = open;
  // replies are applied in the order the calls were made: an older read never overwrites a newer edit
  const seq = useRef(0);
  const applied = useRef(0);
  // the row ids of the card last applied (a renamed open row is followed by its new id)
  const rowIds = useRef<string[]>([]);
  const take = useCallback((r: ThoughtReply, n: number) => {
    if (n < applied.current) return false;
    applied.current = n;
    rowIds.current = r.card.rows.map((x) => x.id);
    setReply(r);
    setThoughtFlow(r.flow);
    return true;
  }, []);

  /* ---------------- reading */

  const read = useCallback(
    async (to: OpenRowRef | null) => {
      const n = ++seq.current;
      const r = await thought.card(cardId, to);
      take(r, n);
      return r;
    },
    [cardId, take],
  );

  const firstEdited = useRef(false);
  const first = useCallback(async () => {
    setLoad({ status: "loading" });
    try {
      const want = takeArrival(cardId);
      const r = await read(null);
      setLoad({ status: "ready" });
      // a new study's System card starts on its first part, open on the shape tiles (A4)
      // once per card visit (a development build runs the first read twice)
      const made = firstEdited.current ? null : def.firstEdit?.(r, { t });
      if (made) {
        firstEdited.current = true;
        void edit(made.method, made.params);
      }
      // a row another card asked to open here (arriveOpen), once the card is drawn
      if (want && [...r.card.rows, ...(r.card.pending ?? [])].some((x) => x.id === want.row))
        requestAnimationFrame(() => {
          pendingSection.current = want.section ?? null;
          rows.setOpen(want.row, want.section ? { selector: `[data-section="${want.section}"]` } : "first");
        });
      // where the person stands is part of the study: saved as an edit is (B6)
      void thought.stand(cardId).then(() => flow.afterStand(), () => undefined);
      // the mock has no geometry of its own: the stage is given the card's parts (mock only); the
      // service's scene is read again on arriving (another card may have changed it)
      if (thought.isMock && cardId === "system" && (await seedMockScene(r.card).catch(() => false))) await flow.afterEdit();
      else if (!thought.isMock) void flow.refreshScene();
      requestAnimationFrame(() => stage.preset("system-right"));
    } catch (e) {
      setLoad({ status: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, [read, cardId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void first();
  }, [first]);

  /* ---------------- the one open row */

  const pendingSection = useRef<string | null>(null);
  // the rows opened and closed on this visit (the first moment ends when its part has been closed)
  const closedRows = useRef(new Set<string>());
  const rows = useOneOpen({
    open: open?.row ?? null,
    onChange: (id) => {
      if (openRef.current) closedRows.current.add(openRef.current.row);
      if (!id) {
        setOpenRow(null);
        return;
      }
      const section = pendingSection.current;
      pendingSection.current = null;
      const to = { row: id, section };
      void read(to).then(
        (r) => {
          const row = r.card.rows.find((x) => x.id === id);
          const focus: RowFocus = section ? { selector: `[data-section="${section}"]` } : row?.form?.focus ? { selector: `[data-field="${row.form.focus}"]` } : "first";
          rows.focusOnOpen(id, focus);
          // a refusal stays said until the next edit (B7), not until another row opens
          setNotes([]);
          setOpenRow(to);
        },
        (e) => setLoad({ status: "error", message: e instanceof Error ? e.message : String(e) }),
      );
    },
  });

  /* ---------------- editing */

  const edit = useCallback(
    async (method: string, params: Record<string, unknown>, opts?: { open?: OpenRowRef | null }): Promise<ThoughtReply | null> => {
      const n = ++seq.current;
      try {
        const asked = opts && "open" in opts ? (opts.open ?? null) : openRef.current;
        const before = rowIds.current;
        const r = await thought.edit(cardId, method, params, asked);
        if (!take(r, n)) return r;
        // the open row renamed by this edit (a part named after its new shape: "Box 1" -> "Cylinder 1"),
        // and the reply names no row open: the row is followed by its new id, read again with its form
        let renamed: OpenRowRef | null = null;
        if (!r.card.open && openRef.current && !r.card.rows.some((x) => x.id === openRef.current!.row)) {
          const fresh = r.card.rows.filter((x) => !before.includes(x.id));
          if (fresh.length === 1 && before.length === r.card.rows.length) renamed = { row: fresh[0].id, section: openRef.current.section ?? null };
        }
        if (renamed) {
          const to = renamed;
          openRef.current = to;
          await read(to);
          setOpenRow(to);
          rows.focusOnOpen(to.row, "first");
        }
        // the service opened another row (part.add, effect.add, goal.add: the new row, open), or the
        // row took a new id (a part renamed): follow it; a row that is gone closes
        // (not when it only echoes the row this edit was sent with and the person has closed it since:
        // Enter in a box commits and closes)
        const said = r.card.open;
        if (renamed) {
          /* followed above */
        } else if (said && said.row !== openRef.current?.row && (said.row !== asked?.row || openRef.current !== null)) {
          const row = r.card.rows.find((x) => x.id === said.row);
          rows.focusOnOpen(said.row, said.section ? { selector: `[data-section="${said.section}"]` } : row?.form?.focus ? { selector: `[data-field="${row.form.focus}"]` } : "first");
          setOpenRow({ row: said.row, section: said.section ?? null });
        } else if (openRef.current && !r.card.rows.some((x) => x.id === openRef.current!.row)) {
          // the open row is gone (a part removed): focus stays on the rows, never on the page
          setOpenRow(null);
          requestAnimationFrame(() => document.querySelector<HTMLElement>('[data-tc-head][tabindex="0"]')?.focus());
        }
        if (r.refused) setRefused({ row: r.refused.row, text: r.refused.text });
        else setRefused(null);
        setNotes(r.notes ?? []);
        if (!r.refused) {
          if (thought.isMock && cardId === "system") await seedMockScene(r.card).catch(() => false);
          void flow.afterEdit();
        }
        return r;
      } catch (e) {
        setLoad({ status: "error", message: e instanceof Error ? e.message : String(e) });
        return null;
      }
    },
    [cardId, take, flow], // eslint-disable-line react-hooks/exhaustive-deps
  );

  const ask = useCallback(
    async (method: string, params: Record<string, unknown>, opts?: { open?: OpenRowRef | null }): Promise<ThoughtReply | null> => {
      try {
        return await thought.edit(cardId, method, params, opts && "open" in opts ? (opts.open ?? null) : openRef.current);
      } catch {
        return null;
      }
    },
    [cardId],
  );

  /* ---------------- the stage: the open row's parts lit, the others dimmed */

  const L = useStageLayer("thought");
  const card = reply?.card ?? null;
  // the rows drawn, in order (a card may put rows of its own before card.rows: the model's questions)
  const drawn = card ? (def.rowsOf ? def.rowsOf(card) : card.rows) : [];
  const openRow = card && open ? (drawn.find((r) => r.id === open.row) ?? null) : null;
  // a card may light other parts for a moment (the model card's strip); else the open row's
  const [hover, setHover] = useState<{ parts: string[]; row: string | null } | null>(null);
  const lit = hover?.parts ?? openRow?.highlight?.parts ?? [];
  const litKey = lit.join("|");
  useEffect(() => {
    if (!lit.length) {
      L.style({});
      return;
    }
    const style: Record<string, BodyStyle> = {};
    const all = flow.scene?.bodies.map((b) => b.name) ?? [];
    // the open row's parts glow; the others stay readable (the mockup keeps them as glass)
    for (const b of all) style[b] = lit.includes(b) ? { glow: 0.6 } : { emphasis: 0.5 };
    L.style(style);
    // a face (Card 2) is said on the row; the stage has no outline-by-name yet
  }, [litKey, flow.scene]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- dev check: what the open row received and did not draw (S2) */

  // a development build lists, for the open row, every form section and field the reply sent that the
  // card does not draw: a section a pill opens counts as drawn (it is one click away); the list is on
  // window.__thoughtUndrawn for the scripts and said once per row and list as a console warning
  const undrawnSaid = useRef("");
  useEffect(() => {
    if (!import.meta.env.DEV || !openRow?.form) return;
    const row = openRow;
    const id = window.setTimeout(() => {
      const el = document.querySelector(`[data-row="${CSS.escape(row.id)}"]`);
      if (!el) return;
      const missing: string[] = [];
      const purpose = ctxRef.current ? (def.onPurpose?.(row, ctxRef.current) ?? []) : [];
      for (const sec of row.form?.sections ?? []) {
        const drawn = !!el.querySelector(`[data-section="${CSS.escape(sec.id)}"]`);
        const byPill = row.pills.some((p) => p.opens === sec.id);
        if ((!drawn && byPill) || purpose.includes(sec.id)) continue;
        // a list with nothing in it draws nothing (no other part to share a material with)
        const fields = (sec.fields ?? []).filter((f) => !purpose.includes(`${sec.id}.${f.id}`) && !((f.kind === "parts" || f.kind === "checklist") && !(f.choices ?? []).length));
        if (!fields.length) {
          if (!drawn && !(sec.info ?? []).length) continue;
          if (!drawn) missing.push(sec.id);
          continue;
        }
        for (const f of fields) if (!el.querySelector(`[data-field="${CSS.escape(f.id)}"]`)) missing.push(`${sec.id}.${f.id}`);
      }
      const w = window as unknown as { __thoughtUndrawn?: Record<string, string[]> };
      w.__thoughtUndrawn = { ...(w.__thoughtUndrawn ?? {}), [`${cardId}/${row.id}`]: missing };
      const said = `${cardId}/${row.id}:${missing.join(",")}`;
      if (missing.length && undrawnSaid.current !== said) {
        undrawnSaid.current = said;
        console.warn(`[thought dev] ${cardId} / ${row.id}: received and not drawn: ${missing.join(", ")}`);
      }
    }, 700);
    return () => window.clearTimeout(id);
  }, [reply, open?.row, open?.section]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- Back / Continue */

  const i = THOUGHT_CARDS.indexOf(cardId);
  const next = THOUGHT_CARDS[i + 1] ?? null;
  const prev = THOUGHT_CARDS[i - 1] ?? null;
  /** another thought card: forward, or a step back (the rail, Back, an example's "from the start") */
  const go = (to: ThoughtCardId) => {
    if (to === cardId) return;
    flow.enterPlace(thoughtCursor(to), thoughtPlace(to), { back: THOUGHT_CARDS.indexOf(to) < i });
  };
  // a row opens when its card has a body for its kind (and the card does not keep it shut)
  const opens = (r: Row): boolean => !!def.bodies?.[r.kind] && (def.opens ? def.opens(r) : true);
  const openable = useMemo(() => drawn.filter((r) => opens(r)), [card]); // eslint-disable-line react-hooks/exhaustive-deps
  // a refusal whose row is not drawn (an add's own row id) is said where the add was made (B7)
  const refusedAway = refused && !drawn.some((r) => r.id === refused.row) ? refused.text : null;
  const ctx: CardCtx | null = card
    ? {
        refusedAway,
        go: (to) => go(to),
        card,
        cardId,
        open,
        edit,
        ask,
        firstMoment: def.firstMoment ? def.firstMoment(card, closedRows.current) : false,
        notes,
        close: () => rows.setOpen(null, "head"),
        light: setHover,
        lit: hover,
        openRow: (id, section) => {
          // the row already open, asked at another section ("Other n settings"): read it again there
          if (open?.row === id) {
            const to = { row: id, section: section ?? null };
            void read(to).then(() => {
              setOpenRow(to);
              if (section) rows.focusOnOpen(id, { selector: `[data-section="${section}"]` });
            });
            return;
          }
          pendingSection.current = section ?? null;
          rows.setOpen(id, section ? { selector: `[data-section="${section}"]` } : "first");
        },
      }
    : null;

  const ctxRef = useRef<CardCtx | null>(null);
  ctxRef.current = ctx;

  // the assistant stands beside this card (lower right); its check-up's Go opens a row here
  useAssistantWhere(
    { kind: "card", card: cardId },
    (row, section) => ctx?.openRow(row, section),
    // the open row may be gone (an assistant's edit removed it): read the card with nothing open then
    () => void read(openRef.current).catch(() => read(null).then(() => setOpenRow(null)).catch(() => undefined)),
  );
  const turn = useAssistantTurn();

  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !!next,
    hints: openable.length > 1 ? ["rows"] : [],
    onContinue: () => {
      if (next && isThoughtCursor(flow.cursor)) go(next);
    },
    // Escape with a row open closes it, wherever the focus is (S20); the row's own keys come first
    onEscape: () => {
      if (!openRef.current) return false;
      rows.setOpen(null, "head");
      return true;
    },
    // Back is the card before this one; Home only from System (B5)
    onBack: () => (prev ? go(prev) : flow.goHome()),
    // a card's own Continue (the model card's Run), over the frame's
    ...((ctx && reply && def.bottom?.(ctx, { t, tx, locale, flow: reply.flow, example: flow.example, go })) || {}),
  });

  /* ---------------- drawing */

  const flowCard = reply?.flow.cards.find((c) => c.id === cardId);
  if (!def.built || load.status === "error") {
    if (load.status === "error" && def.built)
      return (
        <CardFrame title={t("state.error.title")}>
          <ErrorState title={t("state.error.title")} body={t("state.error.body")} detail={load.message} retryLabel={t("state.retry")} onRetry={() => void first()} />
        </CardFrame>
      );
    return (
      <CardFrame dense="question" title={card ? tx(card.title) : flowCard ? tx(flowCard.title) : cardId} note={card ? tx(card.note) : undefined}>
        <InfoLine>{t("thought.not_built")}</InfoLine>
      </CardFrame>
    );
  }
  if (!card || !ctx)
    return (
      <CardFrame title={flowCard ? tx(flowCard.title) : ""}>
        <LoadingState label={t("state.loading")} />
      </CardFrame>
    );

  const rowRefusal = (r: Row): Txt | null => (refused?.row === r.id ? refused.text : def.refusal ? def.refusal(r) : r.refusal);
  const shown = card.add.filter((a) => (def.addFilter ? def.addFilter(a) : true));
  const others = shown.filter((a) => a.group === "other");
  const plain = shown.filter((a) => a.group !== "other");

  return (
    <CardFrame dense={def.dense ?? "question"} title={tx(card.title)} note={tx(card.note)} aside={def.aside?.(ctx)} strip={<TurnStrip card={cardId} />}>
      {def.above?.(ctx)}
      <RowList ctl={rows} label={tx(card.title)}>
        {drawn.map((r, n) => {
          const Inline = def.inline?.[r.kind];
          if (Inline)
            return (
              <Fragment key={r.id}>
                {def.dividerBefore?.(r, n, card.rows) ? <Divider /> : null}
                <Inline row={r} ctx={ctx} />
                {refused?.row === r.id ? (
                  <p className="tc-refusal" role="alert">
                    {tx(refused.text)}
                  </p>
                ) : null}
              </Fragment>
            );
          const Body = def.bodies?.[r.kind];
          const own = def.closed?.(r, ctx) ?? null;
          const canOpen = !!Body && opens(r);
          const refusal = rowRefusal(r);
          const tone = refusal && (r.status === "refused" || r.status === "blocked" || refused?.row === r.id) ? "refused" : refusal && r.status === "needs" ? "needs" : null;
          return (
            <Fragment key={r.id}>
              {def.dividerBefore?.(r, n, card.rows) ? <Divider /> : null}
              <RowItem
                id={r.id}
                className={def.rowClass?.(r, ctx)}
                name={tx(r.name)}
                summary={
                  tone ? (
                    tx(refusal)
                  ) : own?.summary !== undefined ? (
                    own.summary
                  ) : (
                    <>
                      <Said t={r.line} bold={def.boldArgs} mono={false} />
                      {/* a part that leans on a face says so (the service's place_line) */}
                      {r.place_line ? <> · {tx(r.place_line as Txt)}</> : null}
                    </>
                  )
                }
                summaryTone={tone}
                trailing={withRowMark(
                  rowMarkOf(r.marks, turn?.marks[`${cardId}/${r.id}`] ?? null, tx),
                  own?.trailing !== undefined
                    ? own.trailing
                    : r.pills.length
                      ? r.pills.map((p) => (
                          <Pill key={p.id} data-opens={p.opens ?? undefined} plain={!p.opens} selected={p.tone === "chosen"} muted={p.tone === "muted"}>
                            {tx(p.text)}
                          </Pill>
                        ))
                      : undefined,
                )}
                rename={(() => {
                  const rn = canOpen && open?.row === r.id ? def.rename?.(r, ctx) : null;
                  return rn ? { ...rn, label: rn.label || t("thought.rename.part") } : undefined;
                })()}
                chevron={canOpen && (def.chevron ? def.chevron(r) : !r.pills.length)}
                hint={!ctx.firstMoment}
                onActivate={canOpen ? undefined : (def.activate?.(r, ctx) ?? undefined)}
                onOpenAt={(section) => {
                  pendingSection.current = section;
                }}
              >
                {canOpen && Body ? (
                  <>
                    {refusal && open?.row === r.id ? (
                      <p className={tone === "needs" ? "tc-why" : "tc-refusal"} role="alert" style={tone === "needs" ? { margin: "0 0 12px" } : undefined}>
                        {tx(refusal)}
                      </p>
                    ) : null}
                    {r.form || r.kind === "contacts" ? <Body row={r} ctx={ctx} /> : null}
                    {notes.length && open?.row === r.id ? notes.map((x, k) => <InfoLine key={k}>{tx(x)}</InfoLine>) : null}
                  </>
                ) : null}
              </RowItem>
              {/* the service's words beyond the line (a goal split per part, a row's note) and the card's own */}
              {[...(Array.isArray(r.said) ? r.said : r.said ? [r.said] : []), ...(r.note ? [r.note] : [])].map((x, k) => (
                <p key={k} className="tc-why tc-row-said">
                  {tx(x)}
                </p>
              ))}
              {def.under?.(r, ctx)}
            </Fragment>
          );
        })}
      </RowList>
      {card.assumptions.map((a, k) => (
        <Assumption key={a.id} first={k === 0 && card.rows.length === 0}>
          {tx(a.text)}
          {a.core_note ? <> {tx(a.core_note)}</> : null}
        </Assumption>
      ))}
      {def.below?.(ctx)}
      {refusedAway && !def.refusalHere ? (
        <p className="tc-refusal tc-refusal-away" role="alert">
          {tx(refusedAway)}
        </p>
      ) : null}
      {def.addLine ? (
        def.addLine(ctx)
      ) : shown.length ? (
        <AddLine>
          {plain.map((a) => (
            <AddButton key={a.id} why={a.available === false ? (a.why_not ? tx(a.why_not) : t("thought.add.unavailable")) : undefined} onClick={() => def.onAdd?.(a, ctx, { t })}>
              {tx(a.label)}
            </AddButton>
          ))}
          {others.length ? (
            <PillMenu
              label={t("thought.other")}
              value={null}
              options={others.map((a) => ({ id: a.id, label: tx(a.label), disabled: a.available === false, detail: a.why_not ? tx(a.why_not) : undefined }))}
              onChange={(id) => {
                const a = others.find((x) => x.id === id);
                if (a) def.onAdd?.(a, ctx, { t });
              }}
            />
          ) : null}
        </AddLine>
      ) : null}
    </CardFrame>
  );
}
