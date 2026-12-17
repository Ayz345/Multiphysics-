/**
 * Recent study files, kept app-side (per machine). The service keeps no list.
 *
 * Each entry may carry the system's parts as Home last saw them (`bodies`: the
 * few fields a drawing and the stage need, from geometry.scene), written when
 * the person comes back to Home from the study. Home draws its cards and its
 * stage from them until study.peek answers with the file's own.
 */
import type { SceneBody, StudyRef } from "../api/types";

const KEY = "mp.recent.v1";
const MAX = 12;
/** a drawing does not need more parts than this; the stage gets them all from study.peek */
const MAX_BODIES = 64;

/** the fields of geometry.scene's body that a drawing and the stage read */
export type MiniBody = Pick<SceneBody, "name" | "shape" | "size_m" | "centre_m" | "rotation" | "filled" | "colour" | "mother">;

export interface RecentStudy extends StudyRef {
  /** the system's parts when the person last left the study (may be absent) */
  bodies?: MiniBody[];
  /** how many parts it had then */
  parts?: number;
}

export function recentStudies(): RecentStudy[] {
  try {
    const raw = localStorage.getItem(KEY);
    const list = raw ? (JSON.parse(raw) as RecentStudy[]) : [];
    return Array.isArray(list) ? list.filter((r) => r && typeof r.path === "string") : [];
  } catch {
    return [];
  }
}

function write(list: RecentStudy[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list.slice(0, MAX)));
  } catch {
    /* storage unavailable or full: no list */
  }
}

/** Put a study first. What the entry knew before (its parts) stays unless given anew. */
export function rememberStudy(ref: StudyRef) {
  const list = recentStudies();
  const old = list.find((r) => samePath(r.path, ref.path));
  write([{ ...(old ?? {}), ...ref }, ...list.filter((r) => !samePath(r.path, ref.path))]);
}

/** Keep the system's parts with an entry (its place in the list does not change). */
export function rememberScene(path: string, bodies: SceneBody[]) {
  const list = recentStudies();
  const i = list.findIndex((r) => samePath(r.path, path));
  if (i < 0) return;
  list[i] = { ...list[i], bodies: miniBodies(bodies), parts: bodies.length };
  write(list);
}

export function miniBodies(bodies: SceneBody[]): MiniBody[] {
  return bodies.slice(0, MAX_BODIES).map((b) => ({
    name: b.name,
    shape: b.shape,
    size_m: b.size_m,
    centre_m: b.centre_m,
    rotation: b.rotation ?? null,
    filled: !!b.filled,
    colour: b.colour ?? null,
    mother: b.mother,
  }));
}

export function forgetStudy(path: string) {
  write(recentStudies().filter((r) => !samePath(r.path, path)));
}

/** the sentence an entry is known by */
export function sentenceOf(r: StudyRef): string {
  return (r.ask || r.title || fileName(r.path)).trim();
}

/**
 * An untouched draft: nothing asked beyond the sentence (no parts, still at the
 * system). Several of them with one sentence are one thing to the person.
 */
export function untouched(r: RecentStudy): boolean {
  return !!r.draft && (r.parts ?? r.bodies?.length ?? 0) === 0 && (r.answered ?? 0) <= 1 && (!r.station || r.station === "system");
}

/**
 * What makes two entries one thing to the person: the same sentence, the same
 * system (its parts, shapes and sizes as Home last saw them) and the same
 * station. Two drafts that differ only in when they were saved are one card.
 */
function sameThing(a: RecentStudy, b: RecentStudy): boolean {
  if (sentenceOf(a).toLowerCase() !== sentenceOf(b).toLowerCase()) return false;
  if ((a.station ?? "system") !== (b.station ?? "system")) return false;
  return systemKey(a) === systemKey(b);
}

/** the system as Home knows it: each part's shape and size (mm), else only how many parts */
function systemKey(r: RecentStudy): string {
  if (r.bodies?.length) return r.bodies.map((b) => `${b.shape}:${Object.entries(b.size_m ?? {}).sort().map(([k, x]) => `${k}${Math.round(x * 1000)}`).join("x")}`).sort().join("|");
  return `n${r.parts ?? 0}`;
}

/**
 * The list Home shows: newest first, entries that are the same thing (sameThing)
 * collapsed into their newest with how many there are, files known to be gone left out.
 */
export function shelfStudies(list: RecentStudy[], gone: (path: string) => boolean = () => false): (RecentStudy & { alike: number })[] {
  const out: (RecentStudy & { alike: number })[] = [];
  const sorted = [...list].sort((a, b) => (Date.parse(b.modified) || 0) - (Date.parse(a.modified) || 0));
  for (const r of sorted) {
    if (gone(r.path)) continue;
    const twin = out.find((o) => sameThing(o, r) && (untouched(o) === untouched(r)));
    if (twin) {
      twin.alike++;
      continue;
    }
    out.push({ ...r, alike: 1 });
  }
  return out;
}

/** Windows paths: one separator, no case */
export function normPath(p: string): string {
  return p.replace(/[\\/]+/g, "/").replace(/\/$/, "").toLowerCase();
}

export function samePath(a: string, b: string): boolean {
  return normPath(a) === normPath(b);
}

/** is `p` inside the folder `root` */
export function isUnder(p: string | null | undefined, root: string | null | undefined): boolean {
  if (!p || !root) return false;
  const r = normPath(root);
  return normPath(p).startsWith(r + "/");
}

/** "does-the-fuel-go-above-800-c" */
export function slug(title: string): string {
  const s = title
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/ı/g, "i")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  return s || "untitled";
}

export function stamp(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

export function fileName(p: string): string {
  return p.split(/[\\/]/).pop() ?? p;
}
