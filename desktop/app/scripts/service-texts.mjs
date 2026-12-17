// The service's own sentences, English and Turkish, against `text.table`.
//   node scripts/service-texts.mjs           check only
//   node scripts/service-texts.mjs --write   rewrite src/i18n/en/service.ts from the table
// Reads ../protocol/fixtures/examples/text.table.json (the captured text.table).
// Checks both tables for a key written twice (TS1117 broke the build once),
// keys the Turkish table lacks or has beyond the English one, and Turkish lines
// with a {placeholder} the English template does not have. Exit 1 on any.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const TABLE = resolve(here, "../../protocol/fixtures/examples/text.table.json");
const EN = resolve(here, "../src/i18n/en/service.ts");
const TR = resolve(here, "../src/i18n/tr/service.ts");
const texts = JSON.parse(readFileSync(TABLE, "utf8")).response.result.texts;

const HEAD = `/**
 * The service's own sentences (source "app"), English templates as \`text.table\`
 * returns them. Generated from protocol/fixtures/examples/text.table.json by
 * \`node scripts/service-texts.mjs --write\`; regenerate when the service adds
 * keys. Placeholders are the service's Python expressions; a sentence said with
 * values carries them in \`args\` (i18n/text.ts fills a template from them).
 * Counted sentences have a .one and an .other key besides the bare one.
 */
export const serviceEn: Record<string, string> = {
`;

if (process.argv.includes("--write")) {
  const body = Object.entries(texts)
    .map(([k, v]) => `  ${JSON.stringify(k)}: ${JSON.stringify(v)},`)
    .join("\n");
  writeFileSync(EN, `${HEAD}${body}\n};\n`);
  console.log(`wrote ${Object.keys(texts).length} keys to ${EN}`);
}

function entries(path) {
  const out = [];
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    const m = /^\s*("(?:[^"\\]|\\.)*"):\s*("(?:[^"\\]|\\.)*"),?\s*$/.exec(line);
    if (m) out.push([JSON.parse(m[1]), JSON.parse(m[2])]);
  }
  return out;
}
const names = (s) => new Set([...s.matchAll(/\{([^{}]+)\}/g)].map((m) => m[1]));
// a translation may leave a value out ("Bir temas bulundu"), never bring one the English has not
const placeholders = (s) => [...names(s)].sort().join("|");
const foreign = (tr, en) => [...names(tr)].filter((n) => !names(en).has(n));

let bad = 0;
const say = (...a) => {
  bad++;
  console.log(...a);
};
const en = entries(EN);
const tr = entries(TR);
for (const [name, list] of [["en", en], ["tr", tr]]) {
  const seen = new Set();
  for (const [k] of list) {
    if (seen.has(k)) say(`DUPLICATE ${name} ${k}`);
    seen.add(k);
  }
}
const enMap = new Map(en);
const trMap = new Map(tr);
for (const k of Object.keys(texts)) if (!enMap.has(k)) say(`NOT IN en ${k}`);
for (const [k, v] of enMap) if (k in texts && texts[k] !== v) say(`STALE en ${k}`);
for (const k of enMap.keys()) if (!trMap.has(k)) say(`NOT IN tr ${k}`);
for (const k of trMap.keys()) if (!enMap.has(k)) say(`ONLY IN tr ${k}`);
for (const [k, v] of trMap) {
  const e = enMap.get(k);
  if (e !== undefined && foreign(v, e).length) say(`PLACEHOLDERS ${k}: en {${placeholders(e)}} tr {${placeholders(v)}}`);
}
console.log(`table ${Object.keys(texts).length}, en ${en.length}, tr ${tr.length}: ${bad ? `${bad} problem(s)` : "ok"}`);
process.exit(bad ? 1 : 0);
