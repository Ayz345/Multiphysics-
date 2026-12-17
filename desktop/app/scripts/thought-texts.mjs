// The thought cards' own sentences (source "app"), English and Turkish, from the contract.
//   node scripts/thought-texts.mjs           check only
//   node scripts/thought-texts.mjs --write   rewrite src/i18n/{en,tr}/thoughtService.ts
// Reads ../protocol/fixtures/thought_keys.json (PROTOCOL.md "Thought cards"). Checks: every key has
// both templates, the Turkish one names no {placeholder} the English one lacks, no key the service's
// own table (en/service.ts) already holds with a different template. Exit 1 on any.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const KEYS = resolve(here, "../../protocol/fixtures/thought_keys.json");
const SERVICE_EN = resolve(here, "../src/i18n/en/service.ts");
const EN = resolve(here, "../src/i18n/en/thoughtService.ts");
const TR = resolve(here, "../src/i18n/tr/thoughtService.ts");

const table = JSON.parse(readFileSync(KEYS, "utf8"));
const keys = table.keys;
const problems = [];
const ph = (s) => new Set([...s.matchAll(/\{([^{}]+)\}/g)].map((m) => m[1]));
const service = readFileSync(SERVICE_EN, "utf8");

for (const [k, v] of Object.entries(keys)) {
  if (typeof v?.en !== "string" || typeof v?.tr !== "string") problems.push(`${k}: no English or no Turkish template`);
  else {
    const en = ph(v.en);
    for (const p of ph(v.tr)) if (!en.has(p)) problems.push(`${k}: Turkish {${p}} is not in the English template`);
  }
  const m = service.match(new RegExp(`^  ${JSON.stringify(k).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}: (".*"),$`, "m"));
  if (m && JSON.parse(m[1]) !== v.en) problems.push(`${k}: en/service.ts holds another English template`);
}

const body = (lang) =>
  Object.entries(keys)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([k, v]) => `  ${JSON.stringify(k)}: ${JSON.stringify(v[lang])},`)
    .join("\n");

const head = (lang, name) => `/**
 * The thought cards' sentences (source "app"), ${lang === "en" ? "English" : "Turkish"} templates, keyed as the service
 * sends them. Generated from protocol/fixtures/thought_keys.json by
 * \`node scripts/thought-texts.mjs --write\`: do not edit by hand. i18n/text.ts reads these
 * beside service.ts; a sentence's args fill the template of the window's language.
 */
export const ${name}: Record<string, string> = {
`;

if (process.argv.includes("--write")) {
  writeFileSync(EN, head("en", "thoughtServiceEn") + body("en") + "\n};\n");
  writeFileSync(TR, head("tr", "thoughtServiceTr") + body("tr") + "\n};\n");
  console.log(`wrote ${Object.keys(keys).length} keys to en/ and tr/thoughtService.ts`);
}
console.log(`${Object.keys(keys).length} keys; reused from the service's table: ${(table.existing_keys_reused ?? []).join(", ") || "none"}`);
if (problems.length) {
  console.log(problems.join("\n"));
  process.exitCode = 1;
} else console.log("no problems");
