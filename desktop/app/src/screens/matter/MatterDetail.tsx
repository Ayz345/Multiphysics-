/**
 * The Detail drawer for a part's matter: every property the model would read
 * (matter.properties), its value and where it comes from - stated, measured,
 * derived, mixed, estimated, class - and "I measured this", which states a
 * value for that property (matter.state_property; an empty value takes it
 * back). The labels and source sentences are the core's own words.
 */
import { useCallback, useEffect, useState } from "react";
import { api, Refused, type Flow, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { EmptyState, ErrorState, LoadingState } from "../../components";
import type { MessageKey } from "../../i18n";
import { fmt, matterOf } from "./materials";

interface Prop {
  name: string;
  label?: string;
  value?: number | null;
  unit?: string;
  tier?: string | null;
  word?: string;
  source?: Txt | null;
  refused?: Txt;
}

const TIER: Record<string, MessageKey> = {
  stated: "matter.tier.stated",
  measured: "matter.tier.measured",
  derived: "matter.tier.derived",
  mixed: "matter.tier.mixed",
  estimated: "matter.tier.estimated",
  class: "matter.tier.class",
  "n/a": "matter.tier.na",
};

export function MatterDetail({ body }: { body: string }) {
  const flow = useFlow();
  const { t, tx, locale, expert } = useSettings();
  const b = flow.scene?.bodies.find((x) => x.name === body) ?? null;
  const mt = matterOf(b);
  const matterKey = JSON.stringify(b?.matter ?? null);
  const [s, setS] = useState<{ status: "loading" } | { status: "ready"; props: Prop[] } | { status: "error"; message: string }>({ status: "loading" });
  const [editing, setEditing] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [refusal, setRefusal] = useState<{ name: string; text: string } | null>(null);

  const load = useCallback(async () => {
    setS({ status: "loading" });
    try {
      const r = await api.call<{ body: string; properties: Prop[] }>("matter.properties", { body });
      setS({ status: "ready", props: r.properties });
    } catch (e) {
      setS({ status: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, [body]);
  useEffect(() => {
    if (mt) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [body, matterKey]);

  const state = async (name: string, value: number | null | string) => {
    setRefusal(null);
    try {
      const r = await flow.geometry(() => api.call<{ properties: Prop[]; flow: Flow }>("matter.state_property", { body, name, value }));
      setS({ status: "ready", props: r.properties });
      setEditing(null);
    } catch (e) {
      if (e instanceof Refused) setRefusal({ name, text: tx(e.text) });
    }
  };

  if (!b) return null;
  return (
    <section className="facts-section mt-detail" aria-label={t("matter.detail.title", { body })}>
      <h3 className="mt-detail-h">{t("matter.detail.title", { body })}</h3>
      {!mt ? (
        <EmptyState text={t("matter.detail.empty", { body })} />
      ) : (
        <>
          <p className="mt-detail-what">
            <span className="mt-detail-name">{mt.named_material ?? mt.label ?? t("matter.own_mix")}</span>
            <span className="mt-detail-reads num">{mt.describe}</span>
          </p>
          {s.status === "loading" ? (
            <LoadingState label={t("matter.detail.loading")} />
          ) : s.status === "error" ? (
            <ErrorState title={t("matter.detail.error")} detail={s.message} retryLabel={t("state.retry")} onRetry={() => void load()} />
          ) : (
            <ul className="mt-props-list">
              {s.props.map((p) => (
                <li key={p.name} className={`mt-p ${p.tier === "stated" ? "is-stated" : ""}`}>
                  <div className="mt-p-head">
                    <span className="mt-p-label">
                      {p.label ?? p.name}
                      {expert ? <span className="mt-p-code num">{p.name}</span> : null}
                    </span>
                    <span className="mt-p-value num">
                      {p.refused ? "–" : p.value === null || p.value === undefined ? t("matter.detail.not_known") : fmt(p.value, locale, 4)}
                      {p.unit && p.value !== null && p.value !== undefined ? <span className="mt-unit"> {p.unit}</span> : null}
                    </span>
                  </div>
                  <div className="mt-p-src">
                    <span className={`mt-tier tier-${(p.tier ?? "none").replace("/", "")}`}>{p.tier && TIER[p.tier] ? t(TIER[p.tier]) : t("matter.tier.none")}</span>
                    <span className="mt-p-from">{p.refused ? tx(p.refused) : p.source && !(p.tier && p.source.text.toLowerCase().startsWith(p.tier)) ? tx(p.source) : ""}</span>
                  </div>
                  {editing === p.name ? (
                    <form
                      className="mt-p-edit"
                      onSubmit={(e) => {
                        e.preventDefault();
                        const v = Number(text.replace(",", "."));
                        void state(p.name, text.trim() === "" ? null : Number.isFinite(v) ? v : text.trim());
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") {
                          e.preventDefault();
                          e.stopPropagation();
                          setEditing(null);
                        }
                      }}
                    >
                      <div className="nu-box">
                        <input
                          className="nu-input num"
                          autoFocus
                          inputMode="decimal"
                          value={text}
                          aria-label={t("matter.detail.measured_value", { label: p.label ?? p.name })}
                          onChange={(e) => setText(e.target.value)}
                          onKeyDown={(e) => {
                            // Enter states the value here, not "continue"
                            if (e.key === "Enter") e.stopPropagation();
                          }}
                        />
                        <span className="nu-unit">{p.unit}</span>
                      </div>
                      <button type="submit" className="mt-link">
                        {t("matter.detail.state")}
                      </button>
                    </form>
                  ) : (
                    <div className="mt-p-acts">
                      {!p.refused && p.tier !== "n/a" ? (
                        <button
                          type="button"
                          className="mt-link"
                          onClick={() => {
                            setEditing(p.name);
                            setText(p.tier === "stated" && p.value !== null && p.value !== undefined ? String(p.value) : "");
                            setRefusal(null);
                          }}
                        >
                          {t("matter.detail.measured")}
                        </button>
                      ) : null}
                      {p.tier === "stated" ? (
                        <button type="button" className="mt-link" onClick={() => void state(p.name, null)}>
                          {t("matter.detail.take_back")}
                        </button>
                      ) : null}
                    </div>
                  )}
                  {refusal?.name === p.name ? (
                    <p className="refusal" role="alert">
                      {refusal.text}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
