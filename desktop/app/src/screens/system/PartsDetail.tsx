/**
 * The Detail drawer on A2: the numbers as the study file stores them
 * (model.geometry.volumes[]): half sizes and radii in `unit`, `pos` in
 * `pos_unit`, `mother`, `rotation`, `repeat`. This is where the
 * implementation detail belongs; the card speaks in full sizes and diameters.
 */
import { useEffect, useState } from "react";
import { api, type Json, type Txt } from "../../api";
import { useSettings } from "../../app/settings";
import type { Part, RepeatRule } from "./parts";
import { SaidLines } from "./SaidLines";

/** geometry.contacts: the core's find_interfaces (bodies with matter) and the stated interfaces */
interface Contacts {
  found: { between: string[]; area_m2: number; distance_m: number }[];
  stated: Json[];
  by_body: Record<string, { found: number[]; stated: number[] }>;
  words: Txt;
  refused: Txt | null;
  found_by: string;
}

const n6 = (v: number) => String(+Number(v).toPrecision(6));

export function PartsDetail({ parts, current, sceneKey }: { parts: Part[]; current: string | null; sceneKey: string }) {
  const { t, tx, locale } = useSettings();
  // the contacts as the core finds them now (asked when the drawer shows, and again when the parts change)
  const [contacts, setContacts] = useState<Contacts | null | "failed">(null);
  useEffect(() => {
    let live = true;
    api.call<Contacts>("geometry.contacts").then(
      (c) => live && setContacts(c),
      () => live && setContacts("failed"),
    );
    return () => {
      live = false;
    };
  }, [sceneKey]);
  const c = contacts && contacts !== "failed" ? contacts : null;
  const area = (m2: number) => (m2 >= 1e-2 ? `${fmt(m2, locale)} m²` : `${fmt(m2 * 1e4, locale)} cm²`);
  const dist = (m: number) => (m >= 1 ? `${fmt(m, locale)} m` : m >= 1e-2 ? `${fmt(m * 100, locale)} cm` : `${fmt(m * 1000, locale)} mm`);
  const copies = parts.reduce((a, p) => a + p.copies.length, 0);
  const ordered = current ? [...parts.filter((p) => p.name === current), ...parts.filter((p) => p.name !== current)] : parts;
  return (
    <section className="facts-section sys-detail" aria-label={t("a2.detail.title")}>
      <p className="sys-detail-head">
        <span>{t("a2.detail.count", { n: parts.length })}</span>
        {copies ? <span>{t("a2.detail.copies", { n: copies })}</span> : null}
      </p>
      <div className="sys-contacts" aria-label={t("a2.contacts.title")}>
        <p className="sys-contacts-head">
          <span>{t("a2.contacts.title")}</span>
          <span className="sys-contacts-words">{c ? tx(c.words) : contacts === "failed" ? t("a2.contacts.failed") : t("a2.contacts.asking")}</span>
        </p>
        {c?.refused ? <p className="sys-warn">{tx(c.refused)}</p> : null}
        {c && c.found.length ? (
          <ul className="sys-contacts-list">
            {c.found.map((f, i) => (
              <li key={i} className={current && f.between.includes(current) ? "is-current" : undefined}>
                <span className="sys-contacts-who">{f.between.join(" · ")}</span>
                <span className="num">{t("a2.contacts.row", { area: area(f.area_m2), gap: dist(f.distance_m) })}</span>
              </li>
            ))}
          </ul>
        ) : null}
        {c ? <p className="sys-detail-note">{c.stated.length ? t("a2.contacts.stated", { n: c.stated.length }) : t("a2.contacts.stated.none")}</p> : null}
        {c && c.stated.length ? (
          <ul className="sys-contacts-list num">
            {c.stated.map((s, i) => (
              <li key={i}>{statedText(s)}</li>
            ))}
          </ul>
        ) : null}
        {c ? <p className="sys-detail-note">{t("a2.contacts.how")}</p> : null}
      </div>
      <p className="sys-detail-note">{t("a2.detail.note")}</p>
      <ul className="parts-table">
        {ordered.map((p) => {
          const v = p.body;
          return (
            <li key={p.name} className={p.name === current ? "is-draft" : undefined}>
              <div className="pt-head">
                <span className="pt-name">{p.name}</span>
                <span className="pt-shape num">{String(v.shape)}</span>
              </div>
              <div className="pt-params num">
                {Object.entries(v.params ?? {}).map(([k, x]) => (
                  <span key={k}>
                    <span className="pt-k">{k}</span> {n6(x)}
                  </span>
                ))}
                <span>
                  <span className="pt-k">unit</span> {v.unit}
                </span>
                <span>
                  <span className="pt-k">pos</span> [{n6(v.position.x)}, {n6(v.position.y)}, {n6(v.position.z)}]
                </span>
                <span>
                  <span className="pt-k">pos_unit</span> {v.position.unit}
                </span>
                <span>
                  <span className="pt-k">mother</span> {v.mother}
                </span>
                {v.rotation ? (
                  <span>
                    <span className="pt-k">rotation</span> axis [{v.rotation.axis.join(", ")}] angle {n6(v.rotation.angle)}
                  </span>
                ) : null}
                {p.rule ? (
                  <span>
                    <span className="pt-k">repeat</span> {ruleText(p.rule)} → {p.copies.length} ({p.copies[0]?.name} …)
                  </span>
                ) : null}
                {v.volume_m3 ? (
                  <span>
                    <span className="pt-k">m³</span> {+v.volume_m3.toPrecision(4)}
                  </span>
                ) : null}
              </div>
              {p.said.length ? <SaidLines said={p.said} /> : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function ruleText(r: RepeatRule): string {
  if (r.kind === "grid") return `grid counts [${r.counts.join(", ")}] pitch [${r.pitch.map(n6).join(", ")}]`;
  if (r.kind === "ring") return `ring count ${r.count} radius ${n6(r.radius)} axis ${JSON.stringify(r.axis)}${r.start_angle ? ` start_angle ${n6(r.start_angle)}` : ""}${r.face_outward ? " face_outward" : ""}`;
  return `list ${r.places.length} places`;
}

function fmt(v: number, locale: string): string {
  return (+v.toPrecision(3)).toLocaleString(locale === "tr" ? "tr-TR" : "en-GB");
}

/** a stated interface (geometry.interfaces) as the file holds it */
function statedText(s: Json): string {
  if (!s || typeof s !== "object" || Array.isArray(s)) return JSON.stringify(s);
  const o = s as Record<string, Json>;
  const who = Array.isArray(o.between) ? o.between.join(" · ") : [o.a, o.b].filter(Boolean).join(" · ");
  const rest = Object.entries(o)
    .filter(([k]) => !["between", "a", "b"].includes(k))
    .map(([k, v]) => `${k} ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(", ");
  return who ? `${who}${rest ? "  " + rest : ""}` : rest;
}
