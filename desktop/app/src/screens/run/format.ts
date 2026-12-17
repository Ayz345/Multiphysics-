/** Numbers as the Run and Answer screens say them: durations, bytes, clocks. */
import { formatValue } from "../../components";
import type { Json, Txt } from "../../api";

export const isTxt = (x: unknown): x is Txt => !!x && typeof x === "object" && "text" in (x as object) && "source" in (x as object);

export function txts(x: Json | undefined): Txt[] {
  if (!x) return [];
  if (Array.isArray(x)) return x.filter(isTxt) as unknown as Txt[];
  return isTxt(x) ? [x as unknown as Txt] : [];
}

/** a run clock: 0:07, 3:41, 1:02:09 */
export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/** a moment in the study's clock (seconds), the way a person reads it */
export function moment(seconds: number, locale: string): string {
  const tr = locale === "tr";
  const f = (v: number) => formatValue(v, locale, 3);
  const a = Math.abs(seconds);
  if (a < 120) return `${f(seconds)} ${tr ? "sn" : "s"}`;
  if (a < 7200) return `${f(seconds / 60)} ${tr ? "dk" : "min"}`;
  if (a < 2 * 86400) return `${f(seconds / 3600)} ${tr ? "sa" : "h"}`;
  if (a < 2 * 365.25 * 86400) return `${f(seconds / 86400)} ${tr ? "gün" : "d"}`;
  return `${f(seconds / (365.25 * 86400))} ${tr ? "yıl" : "y"}`;
}

export function bytes(n: number | null | undefined, locale: string): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "–";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let i = 0;
  while (v >= 1000 && i < units.length - 1) {
    v /= 1000;
    i++;
  }
  return `${formatValue(v, locale, 3)} ${units[i]}`;
}

/** an ISO time as a short local time of day (and date when not today) */
export function when(iso: string | undefined, locale: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const loc = locale === "tr" ? "tr-TR" : "en-GB";
  const today = new Date().toDateString() === d.toDateString();
  return today ? d.toLocaleTimeString(loc, { hour: "2-digit", minute: "2-digit" }) : d.toLocaleString(loc, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

/** the last part of a path, for rows; the whole path goes in the title */
export function tail(path: string, parts = 2): string {
  const sep = path.includes("\\") ? "\\" : "/";
  const p = path.split(/[\\/]/).filter(Boolean);
  return p.length > parts ? `…${sep}${p.slice(-parts).join(sep)}` : path;
}

/** a target as people read it: "loads.heat_load" -> "heat_load" */
export const targetName = (target: string) => target.split(".").pop() ?? target;

/** exact enough to compare a reported number with the one the sentence uses */
export const same = (a: number | null | undefined, b: number | null | undefined) =>
  a !== null && a !== undefined && b !== null && b !== undefined && Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b));
