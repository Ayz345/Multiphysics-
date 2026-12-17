/**
 * The trust strip: one line under the figure,
 * always visible - conservation, coupling, steps, Monte Carlo noise, what the
 * run reported - each fine / look / bad ONLY where the service gives a state
 * (the core flagged it); a number without a state stays a number, uncoloured.
 * Every flagged item is on the line; the whole list opens in the Detail drawer.
 */
import type { Json, Txt } from "../../api";
import { useSettings } from "../../app/settings";
import { formatValue } from "../../components";
import type { MessageKey } from "../../i18n";
import type { Trust, TrustItem } from "./types";

const STATE: Record<string, MessageKey> = { fine: "run.trust.fine", look: "run.trust.look", bad: "run.trust.bad" };
type Item = TrustItem & { reason?: string; reason_words?: Txt | null; depth?: string; expert_fields?: string[] };
/** a state the run measured: "not reported" (nothing was checked) is said quietly, never in yellow (5d8f01b) */
const stateOf = (i: Item): string | null => (i.reason === "not_reported" ? null : i.state);
/** a field Expert alone shows */
const expertOnly = (i: Item, field: string) => !!i.expert_fields?.includes(field);
const ALWAYS = ["balances", "coupling", "steps", "noise"];
/** the strip's own short names; the drawer uses the service's labels */
const SHORT: Record<string, MessageKey> = {
  balances: "run.trust.s.balances",
  coupling: "run.trust.s.coupling",
  windows: "run.trust.s.windows",
  steps: "run.trust.s.steps",
  stiff: "run.trust.s.stiff",
  cancelled: "run.trust.s.cancelled",
  noise: "run.trust.s.noise",
  invalid: "run.trust.s.invalid",
  withheld: "run.trust.s.withheld",
};

/** a short reading of an item's value, for the strip */
export function shortValue(item: TrustItem, t: (k: MessageKey, v?: Record<string, string | number>) => string, locale: string, compact = false): string {
  const v = item.value as Record<string, Json> | Json[] | Json;
  if (typeof v === "boolean") return t(v ? "run.trust.flagged" : "run.trust.not_flagged");
  const f = (x: Json | undefined, d = 3) => (typeof x === "number" ? formatValue(x, locale, d) : "–");
  switch (item.id) {
    case "balances": {
      const vals = Object.values((v ?? {}) as Record<string, Json>).filter((x): x is number => typeof x === "number");
      return vals.length ? t("run.trust.balances.worst", { n: vals.length, worst: f(Math.max(...vals.map(Math.abs)), 2) }) : t("run.trust.balances.none");
    }
    case "coupling": {
      const c = v as Record<string, Json>;
      return compact ? f(c.exchanges, 6) : t("run.trust.coupling.v", { n: f(c.exchanges, 6), sweeps: f(c.worst_sweeps, 4) });
    }
    case "windows": {
      const c = v as Record<string, Json>;
      return t("run.trust.windows.v", { engine: String(c.engine), n: f(c.windows, 6), bad: f(c.not_converged, 6) });
    }
    case "steps": {
      const c = v as Record<string, Json>;
      if (compact) return c.rejected ? t("run.trust.steps.short", { n: f(c.steps, 8), rejected: f(c.rejected, 8) }) : f(c.steps, 8);
      return t("run.trust.steps.v", { n: f(c.steps, 8), rejected: f(c.rejected, 8) });
    }
    case "noise": {
      const list = (v ?? []) as Json[];
      return list.length ? t("run.trust.noise.v", { n: list.length }) : t("run.trust.noise.none");
    }
    case "sweep_balances":
      return f(v as number, 6);
    case "withheld":
      return String(v);
    default:
      return "";
  }
}

export function TrustStrip({ trust, onOpen }: { trust: Trust; onOpen: () => void }) {
  const { t, tx, locale } = useSettings();
  const messages = trust.items.filter((i) => i.id === "message");
  const msgState = messages.some((m) => m.state === "bad") ? "bad" : messages.some((m) => m.state === "look") ? "look" : null;
  // the five the strip always names, then anything the core flagged (stiff, cancelled, invalid, withheld, windows)
  const shown = (trust.items as Item[]).filter((i) => i.shown !== false && (ALWAYS.includes(i.id) || (i.id !== "message" && stateOf(i))));
  return (
    <button type="button" className="run-trust" onClick={onOpen} aria-label={t("run.trust.open")}>
      {/* one line: what does not fit wraps out of sight (the flagged ones first, so a flag is never the one hidden); the drawer has all */}
      <span className="run-trust-items">
      {[...shown].sort((x, y) => Number(!!stateOf(y)) - Number(!!stateOf(x))).map((i, k) => {
        const st = stateOf(i);
        return (
          <span key={`${i.id}-${k}`} className={`run-trust-i ${st ? `is-${st}` : ""}`}>
            {st ? <span className="run-trust-dot" aria-hidden="true" /> : null}
            <span className="run-trust-k">{SHORT[i.id] ? t(SHORT[i.id]) : tx(i.label)}</span>
            <span className="run-trust-v num">{st ? t(STATE[st]) : i.reason === "not_reported" ? t("run.trust.not_reported") : shortValue(i, t, locale, true)}</span>
          </span>
        );
      })}
      <span className={`run-trust-i ${msgState ? `is-${msgState}` : ""}`}>
        {msgState ? <span className="run-trust-dot" aria-hidden="true" /> : null}
        <span className="run-trust-k">{t("run.trust.s.messages")}</span>
        <span className="run-trust-v num">{msgState ? t(STATE[msgState]) : String(messages.length)}</span>
      </span>
      </span>
      <span className="run-trust-more" aria-hidden="true">
        ›
      </span>
    </button>
  );
}

/** the whole list, for the Detail drawer */
export function TrustList({ trust }: { trust: Trust }) {
  const { t, tx, locale, expert } = useSettings();
  // an item the service puts at Expert depth, and the fields it names, show with Expert on only
  const items = (trust.items as Item[]).filter((i) => expert || i.depth !== "expert");
  const show = (i: Item, field: string) => expert || !expertOnly(i, field);
  return (
    <section className="facts-section run-dsec">
      <p className="facts-title">{t("run.trust.title")}</p>
      <ul className="run-trust-list">
        {items.map((i, k) => {
          const st = stateOf(i);
          return (
            <li key={`${i.id}-${k}`} className={st ? `is-${st}` : ""}>
              <p className="run-trust-row">
                <span className="run-trust-k">{tx(i.label)}</span>
                {st ? (
                  <span className="run-trust-state">
                    <span className="run-trust-dot" aria-hidden="true" />
                    {t(STATE[st])}
                  </span>
                ) : (
                  <span className="run-trust-none">{i.reason === "not_reported" ? t("run.trust.not_reported") : t("run.trust.no_state")}</span>
                )}
              </p>
              {i.reason !== "not_reported" && shortValue(i, t, locale) ? <p className="run-trust-val num">{shortValue(i, t, locale)}</p> : null}
              {i.reason_words ? <p className="run-trust-words">{tx(i.reason_words)}</p> : i.words ? <p className="run-trust-words">{tx(i.words)}</p> : null}
              {i.bands && show(i, "bands") ? <p className="run-trust-from num">{t("run.trust.bands", { fine: formatValue(i.bands.fine_at_or_below, locale), look: formatValue(i.bands.look_at_or_below, locale), from: i.bands.from })}</p> : null}
              {i.flagged_by && show(i, "flagged_by") ? <p className="run-trust-from num">{t("run.trust.flagged_by", { by: i.flagged_by })}</p> : null}
              {i.id === "steps" && i.value && typeof i.value === "object" && show(i, "value.jacobian") ? <p className="run-trust-from num">{compact(i.value)}</p> : null}
            </li>
          );
        })}
      </ul>
      <p className="facts-empty">{tx(trust.note)}</p>
    </section>
  );
}

function compact(v: Json): string {
  return JSON.stringify(v).replace(/[{}"]/g, "").replace(/,/g, ", ").replace(/:/g, ": ").slice(0, 400);
}
