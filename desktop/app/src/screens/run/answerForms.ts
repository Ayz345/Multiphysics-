/**
 * The form a person asked the answer in, and what the run kept.
 *
 * result.open is gaining (service contract, in progress):
 *   goals[].forms  subset of "number" | "over_time" | "through_part" | "everything" (old runs: ["number"])
 *   goals[].views  {over_time: {signals: [{body, signal}]},
 *                   through_part: {available, profiles: [{body, signal}], fields: [...], why_not}}
 *   all_data       {signals, profiles, fields, engine_calls, exports: [{id, label}]}
 *   lead           "answer" | "all_data"
 *
 * The service sends them (f5eeb4a); for a saved run that predates them the
 * same shape is filled from result.signals / result.fields /
 * result.engine_calls, with forms ["number"]. A dev link
 * (?forms=over_time,through_part) asks any run for other forms.
 */
import type { Txt } from "../../api";
import type { GoalAnswer, Opened, SignalInfo } from "./types";
import { qname } from "./names";

export type Form = "number" | "over_time" | "through_part" | "everything";
export const FORMS: Form[] = ["number", "over_time", "through_part", "everything"];

export interface SignalRef {
  body: string | null;
  signal: string;
}

export interface FieldInfo {
  name: string;
  quantity: string;
  body: string | null;
  rank: string;
  on: "profile" | "mesh" | string;
  samples?: number;
  cells?: number;
}

export interface Views {
  over_time: { signals: SignalRef[] };
  through_part: { available: boolean; profiles: SignalRef[]; fields: SignalRef[]; why_not: Txt | null };
}

export interface AllData {
  signals: number;
  profiles: number;
  fields: number;
  engine_calls: number;
  exports: { id: string; label: Txt | string }[];
}

export interface Shaped {
  forms: Form[];
  views: Views;
}

/** the forms asked for, from the service, else the dev link, else a number */
export function formsOf(g: GoalAnswer & { forms?: string[] }): Form[] {
  // development: ?forms= asks any run (an old one too) for a form
  const q = typeof location !== "undefined" ? new URLSearchParams(location.search).get("forms") : null;
  const dev = (q ?? "").split(",").map((s) => s.trim()).filter((f): f is Form => (FORMS as string[]).includes(f));
  if (dev.length) return dev;
  const given = (g.forms ?? []).filter((f): f is Form => (FORMS as string[]).includes(f));
  return given.length ? given : ["number"];
}

/** the views a goal's forms draw from: the service's, else read off the run's signals and fields */
export function viewsOf(g: GoalAnswer & { views?: Partial<Views> }, fields: FieldInfo[] | null, whyNot: (q: string, where: string) => string): Views {
  const own = g.views ?? {};
  const where = new Set(g.where.length ? g.where : g.bodies.map((b) => b.body));
  const overTime = own.over_time ?? { signals: g.bodies.filter((b) => b.signal).map((b) => ({ body: b.body, signal: b.signal as string })) };
  let through = own.through_part;
  if (!through) {
    const mine = (fields ?? []).filter((f) => f.quantity === g.quantity && (!f.body || where.has(f.body)));
    // a profile is the field through a body's thickness; the named ".profile" signal first
    const profiles = mine.filter((f) => f.on === "profile").sort((a, b) => Number(b.name.includes(".profile")) - Number(a.name.includes(".profile")));
    const byBody = new Map<string, FieldInfo>();
    for (const f of profiles) if (!byBody.has(f.body ?? "")) byBody.set(f.body ?? "", f);
    const meshes = mine.filter((f) => f.on === "mesh");
    const available = byBody.size > 0 || meshes.length > 0;
    through = {
      available,
      profiles: [...byBody.values()].map((f) => ({ body: f.body, signal: f.name })),
      fields: meshes.map((f) => ({ body: f.body, signal: f.name })),
      why_not: available ? null : { key: null, text: whyNot(qname(g.quantity), [...where].join(", ")), source: "app" },
    };
  }
  return { over_time: overTime, through_part: through };
}

/** what the run kept: the service's count, else counted from today's calls */
export function allDataOf(o: Opened & { all_data?: AllData }, signals: SignalInfo[] | null, fields: FieldInfo[] | null, calls: number | null): AllData | null {
  if (o.all_data) return o.all_data;
  if (!signals || !fields) return null;
  return {
    signals: signals.filter((s) => !s.internal && s.kind !== "withheld").length,
    profiles: fields.filter((f) => f.on === "profile" && f.rank === "profile").length || fields.filter((f) => f.on === "profile").length,
    fields: fields.filter((f) => f.on === "mesh").length,
    engine_calls: calls ?? 0,
    exports: [
      { id: "report", label: "report" },
      { id: "csv", label: "csv" },
      { id: "paraview", label: "paraview" },
    ],
  };
}

/** what the page opens on: the service's, else all data where the first form asked is "everything" */
export function leadOf(o: Opened & { lead?: string }, firstGoalForms: Form[]): "answer" | "all_data" {
  if (o.lead === "answer" || o.lead === "all_data") return o.lead;
  return firstGoalForms[0] === "everything" ? "all_data" : "answer";
}
