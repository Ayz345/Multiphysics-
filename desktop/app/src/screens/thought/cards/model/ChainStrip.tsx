/**
 * The chain strip (model2.html ?zincir, ?dongu): the solvers that work together, left to right in
 * the order the service gives, and between two neighbours one labelled arrow per thing that passes
 * (what above the arrow, how often under it), forward and backward stacked when they feed each
 * other. A solver that cannot be started on this machine is drawn with a dashed outline.
 *
 * It is a MAP, not a control: focus or the pointer on a node lights that solver (`onLight`: its
 * parts on the stage, its row marked); a click or Enter opens its row (`onOpen`). One Tab stop;
 * Left / Right / Home / End move between the nodes.
 *
 * Shown only with two or more solvers (the card decides; with one it returns nothing). Up to four
 * nodes stand on one line; more wrap to a second line, which starts with the arrow from the last
 * node above. An edge between two solvers that are not neighbours is said in a line under the strip.
 */
import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useSettings } from "../../../../app/settings";
import type { Chain, ChainEdge, ChainNode } from "./types";
import "./model.css";

export interface ChainStripProps {
  chain: Chain;
  /** the node lit from outside (the solver whose row is open) */
  lit?: string | null;
  /** focus or the pointer reached a node, or left the strip (null) */
  onLight?(node: ChainNode | null): void;
  /** a click, Enter or Space on a node: open its row */
  onOpen?(node: ChainNode): void;
}

/** lines of at most four nodes, balanced (5 -> 3 + 2, 7 -> 4 + 3) */
function lines<T>(xs: T[]): T[][] {
  if (xs.length <= 4) return [xs];
  const per = Math.ceil(xs.length / Math.ceil(xs.length / 4));
  const out: T[][] = [];
  for (let i = 0; i < xs.length; i += per) out.push(xs.slice(i, i + per));
  return out;
}

function Arrow({ back }: { back?: boolean }) {
  return (
    <svg className={back ? "is-back" : undefined} viewBox="0 0 100 8" preserveAspectRatio="none" fill="none" aria-hidden="true">
      <path d="M0 4 H97" stroke="rgba(255,255,255,.5)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
      <path d="M92 1 L98 4 L92 7" stroke="rgba(255,255,255,.7)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** the way from the end of one line back to the start of the next (a wrapped strip) */
function Return({ back }: { back?: boolean }) {
  // drawn in CSS (a stretched SVG would stretch its arrowhead with it): down from the right end,
  // across, down into the next line's first node; the head at the end it points to
  return (
    <span className={`tc-m-return ${back ? "is-back" : ""}`} aria-hidden="true">
      <i />
    </span>
  );
}

export function ChainStrip({ chain, lit, onLight, onOpen }: ChainStripProps) {
  const { t, tx } = useSettings();
  const ref = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState(0);
  const { nodes, edges } = chain;
  if (nodes.length < 2) return null;

  const index = new Map(nodes.map((n, i) => [n.id, i]));
  const name = (id: string) => {
    const n = nodes.find((x) => x.id === id);
    return n ? tx(n.name) : id;
  };
  const between = (a: string, b: string) => edges.filter((e) => e.from === a && e.to === b);
  // an edge whose ends are not neighbours in the order given: said under the strip
  const far = edges.filter((e) => {
    const i = index.get(e.from);
    const j = index.get(e.to);
    return i === undefined || j === undefined || Math.abs(i - j) !== 1;
  });
  const said = (e: ChainEdge) => t("thought.model.chain.passes", { quantity: tx(e.quantity), from: name(e.from), to: name(e.to), cadence: tx(e.cadence) });

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const n = nodes.length;
    const j = e.key === "ArrowRight" || e.key === "ArrowDown" ? Math.min(n - 1, at + 1) : e.key === "ArrowLeft" || e.key === "ArrowUp" ? Math.max(0, at - 1) : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : null;
    if (j === null) return;
    e.preventDefault();
    setAt(j);
    ref.current?.querySelectorAll<HTMLElement>("[data-node]")[j]?.focus();
  };

  const pass = (e: ChainEdge, back: boolean, carry: boolean) => (
    <p className="tc-m-pass" key={e.id}>
      <span className="sr-only">{said(e)}</span>
      <span aria-hidden="true">{tx(e.quantity)}</span>
      {carry ? <Return back={back} /> : <Arrow back={back} />}
      <em aria-hidden="true">{tx(e.cadence)}</em>
    </p>
  );
  /** between two neighbours on one line; `carry`: from the last node of a line to the first of the next */
  const gap = (a: ChainNode, b: ChainNode, carry: boolean) => {
    const fwd = between(a.id, b.id);
    const back = between(b.id, a.id);
    return (
      <div className={carry ? "tc-m-carry" : `tc-m-gap ${fwd.length + back.length ? "" : "is-empty"}`} key={`g-${a.id}-${b.id}`}>
        {fwd.map((e) => pass(e, false, carry))}
        {back.map((e) => pass(e, true, carry))}
      </div>
    );
  };

  const node = (n: ChainNode) => {
    const i = index.get(n.id) ?? 0;
    return (
      <button
        key={n.id}
        type="button"
        data-node={n.id}
        tabIndex={i === at ? 0 : -1}
        className={`tc-m-node ${n.runs_here ? "" : "is-not-here"} ${lit === n.id ? "is-lit" : ""}`}
        aria-description={n.runs_here ? undefined : t("thought.model.chain.not_here")}
        onFocus={() => {
          setAt(i);
          onLight?.(n);
        }}
        onBlur={(e) => {
          if (!ref.current?.contains(e.relatedTarget as Node | null)) onLight?.(null);
        }}
        onPointerEnter={() => onLight?.(n)}
        onClick={() => onOpen?.(n)}
      >
        <strong>{tx(n.name)}</strong>
        <span>{tx(n.plain)}</span>
        <small>{tx(n.where)}</small>
      </button>
    );
  };

  const ls = lines(nodes);
  // every line keeps the first line's columns, so a node is as wide on the second line as on the first
  const per = ls[0].length;
  const columns = Array.from({ length: per }, () => "minmax(0, 1fr)").join(" var(--tc-m-gapw) ");
  return (
    <div className="tc-m-chain" data-count={per}>
      <div
        ref={ref}
        className="tc-m-chain-lines"
        role="group"
        aria-label={t("thought.model.chain")}
        onKeyDown={onKeyDown}
        onPointerLeave={() => {
          if (!ref.current?.contains(document.activeElement)) onLight?.(null);
        }}
      >
        {ls.map((line, k) => {
          const prev = k > 0 ? ls[k - 1][ls[k - 1].length - 1] : null;
          const cells: ReactNode[] = [];
          line.forEach((n, i) => {
            cells.push(node(n));
            if (i < line.length - 1) cells.push(gap(n, line[i + 1], false));
          });
          return (
            <div className="tc-m-chain-row" key={k} style={{ ["--tc-m-per" as string]: per }}>
              {prev ? gap(prev, line[0], true) : null}
              <div className="tc-m-chain-line" style={{ gridTemplateColumns: columns }}>
                {cells}
              </div>
            </div>
          );
        })}
      </div>
      {far.length ? (
        <p className="tc-m-chain-far">
          {t("thought.model.chain.also")}: {far.map((e) => said(e)).join("; ")}
        </p>
      ) : null}
    </div>
  );
}
