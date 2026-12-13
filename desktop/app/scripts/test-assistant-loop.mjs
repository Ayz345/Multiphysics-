// The host side of the assistant's turn (src/assistant/loop.ts) against a recorded wire, with a fake
// transport and a fake service: no helper, no service, no model, no network.
//   node scripts/test-assistant-loop.mjs
// The two pure modules (loop.ts, claims.ts) are compiled into a temporary folder with the project's own tsc
// (CommonJS) and required from there; nothing is written in the project.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const app = resolve(here, "..");
const out = mkdtempSync(join(tmpdir(), "assistant-loop-"));
const tsc = resolve(app, "node_modules/typescript/bin/tsc");
execFileSync(process.execPath, [tsc, "--outDir", out, "--module", "commonjs", "--target", "es2020", "--skipLibCheck", "--strict", resolve(app, "src/assistant/loop.ts"), resolve(app, "src/assistant/claims.ts")], { stdio: "inherit" });
const require = createRequire(import.meta.url);
const { TurnLoop } = require(join(out, "loop.js"));

let pass = 0;
let fail = 0;
const check = (ok, what) => {
  console.log(`${ok ? "PASS" : "FAIL"} ${what}`);
  ok ? pass++ : fail++;
};

/** a fake host: what the loop sends, what the service is asked, what the panel is told */
function rig(opts = {}) {
  const sent = [];
  const calls = [];
  const ui = { phases: [], notices: [], asked: null, mapping: null, redirects: [], ended: null };
  let reloads = 0;
  let restored = null;
  const deps = {
    send: async (m) => void sent.push(m),
    call: async (method, params) => {
      calls.push({ method, params });
      if (method === "assistant.apply") {
        if (opts.applyMissing) throw Object.assign(new Error("method not found"), { code: -32601 });
        if (params.tool === "part.edit" && params.input?.changes?.size?.x === 99) return { ok: false, refused: { code: "lock.stated.not_quoted", field: "part:A/size" }, digest: { card: "system" } };
        return { ok: true, digest: { card: "system", rows: 1 }, marks: { "part:A": { action: null } } };
      }
      if (method === "assistant.ask")
        return {
          questions: (params.questions ?? []).filter((q) => !q.fields.some((f) => f.startsWith("goal:"))).map((q, i) => ({ id: `q${i + 1}`, fields: q.fields, kind: "size" })),
          refused: (params.questions ?? []).flatMap((q, i) => q.fields.filter((f) => f.startsWith("goal:")).map((f) => ({ question: i + 1, field: f, text: { key: "assistant.ask.unknown_field" } }))),
        };
      return {};
    },
    missing: (e) => e?.code === -32601,
    snapshot: async () => "s1",
    restore: async (id) => ((restored = id), true),
    digests: async () => ({ system: { card: "system" } }),
    tools: async () => [{ name: "part.edit" }],
    reload: () => void reloads++,
    write: async (q, a) => (a[0].startsWith("say ") ? { status: "given", value: a[0].slice(4) } : { status: a[0] === "refuse" ? "refused" : "applied" }),
    language: () => "tr",
    ui: {
      phase: (p) => ui.phases.push(p),
      notice: (k, v) => ui.notices.push(k ? `${k}${v?.detail ? `|${v.detail}` : ""}` : null),
      asked: (qs, refused) => (ui.asked = { qs, refused }),
      mapping: (rows) => (ui.mapping = rows),
      redirect: (r) => ui.redirects.push(r),
      ended: (info) => (ui.ended = info),
    },
  };
  return { loop: new TurnLoop(deps), sent, calls, ui, reloads: () => reloads, restored: () => restored };
}
const L = (o) => JSON.stringify(o);

/* ---------------------------------------------------------------- a turn: calls, the mapping, its end */
{
  const r = rig();
  await r.loop.begin("Yan yana üç hücre");
  const start = r.sent[0];
  check(start?.type === "turn.start" && start.text === "Yan yana üç hücre" && start.language === "tr" && start.turn === "t1" && Array.isArray(start.tools) && start.digests?.system, `turn.start carries the turn, text, language, digests and tools: ${L(start)}`);
  await r.loop.line(L({ type: "tool.call", id: "c1", tool: "part.add", input: { shape: "box", name: "A", source: "stated", quotes: { name: "hücre" } } }));
  const apply = r.calls.find((c) => c.method === "assistant.apply");
  check(apply?.params.tool === "part.add" && apply.params.turn === "s1" && apply.params.text === "Yan yana üç hücre" && apply.params.input.quotes?.name === "hücre", `a tool call goes to the ONE guarded entry with the conversation's text: ${L(apply?.params)}`);
  const res = r.sent[1];
  check(res?.type === "tool.result" && res.id === "c1" && res.ok === true && res.digest?.card === "system" && res.marks, `tool.result {id, ok, digest, marks}: ${L(res)}`);
  check(r.reloads() >= 1, `the card that changed is read again`);
  await r.loop.line(L({ type: "tool.call", id: "c2", tool: "part.edit", input: { part: "A", changes: { size: { x: 99 } }, source: "stated" } }));
  const res2 = r.sent[2];
  check(res2?.ok === false && res2.refused?.code === "lock.stated.not_quoted", `a refusal from the service goes back as it came: ${L(res2)}`);
  await r.loop.line(L({ type: "say", kind: "mapping", rows: [{ words: "üç hücre", to: "part:A/name", status: "went" }, { words: "99", to: "part:A/size", status: "refused", code: "lock.stated.not_quoted" }, { words: null, to: ["part:A/size"], status: "asked" }] }));
  check(r.ui.mapping?.length === 3 && r.ui.mapping[1].status === "refused" && r.ui.mapping[2].status === "asked", `say mapping: the rows as sent (went, refused, asked)`);
  await r.loop.line(L({ type: "turn.end", turn: "t1", summary: { stop: "no_calls", calls: 2 } }));
  check(r.ui.ended?.stop === "no_calls" && r.ui.ended.restored === false && r.ui.ended.snapshot === "s1" && r.restored() === null, `turn.end: the strip from the snapshot (s1), nothing restored: ${L(r.ui.ended)}`);
  check(!r.loop.running && r.ui.phases.at(-1) === "idle", `the turn is over`);
  // the conversation is kept for the next turn's assistant.apply (memory only)
  await r.loop.begin("Bariyer 3 mm");
  await r.loop.line(L({ type: "tool.call", id: "c3", tool: "part.edit", input: { part: "B" } }));
  const apply2 = r.calls.filter((c) => c.method === "assistant.apply").at(-1);
  check(apply2?.params.text === "Yan yana üç hücre\n\nBariyer 3 mm" && apply2.params.turn === "s1", `the second turn's text is everything the person wrote so far: ${L(apply2?.params.text)}`);
}

/* ---------------------------------------------------------------- an answer in words is the person's too */
{
  const r = rig();
  await r.loop.begin("bir delik aç");
  await r.loop.line(L({ type: "ask", id: "a1", fields: [], questions: [{ fields: ["words"], prompt: "Çapı?", words: true }] }));
  await r.loop.answer({ q1: ["say 4 mm"] });
  const given = r.sent.find((m) => m.type === "person.answer");
  check(given?.answers[0].status === "given" && given.answers[0].value === "4 mm", `an answer in words goes back as given: ${L(given?.answers)}`);
  await r.loop.line(L({ type: "tool.call", id: "c9", tool: "part.step_add", input: {} }));
  const quoted = r.calls.filter((c) => c.method === "assistant.apply").at(-1);
  check(quoted?.params.text === "bir delik aç\n\n4 mm", `and a later call may quote it: ${L(quoted?.params.text)}`);
}

/* ---------------------------------------------------------------- ask -> the person's answers */
{
  const r = rig();
  await r.loop.begin("üç hücre");
  await r.loop.line(L({ type: "ask", id: "a1", fields: ["part:A/size", "part:B/size", "goal:g1/limit"], questions: [{ fields: ["part:A/size"], prompt: "A?" }, { fields: ["part:B/size"], prompt: "B?" }, { fields: ["goal:g1/limit"], prompt: "limit?" }] }));
  const ask = r.calls.find((c) => c.method === "assistant.ask");
  check(ask?.params.questions.length === 3, `ask goes to assistant.ask with its questions`);
  check(r.ui.asked?.qs.length === 2 && r.ui.asked.refused.length === 1 && r.ui.phases.at(-1) === "asking" && r.loop.asking, `the panel asks what the service could ask; one field not asked`);
  await r.loop.answer({ q1: ["6,2", "12,5", "15"], q2: [] });
  const ans = r.sent.find((m) => m.type === "person.answer");
  check(ans?.id === "a1" && ans.answers.length === 3, `person.answer answers the ask by its id: ${L(ans)}`);
  check(ans?.answers[0].status === "applied" && ans.answers[1].status === "left" && ans.answers[2].status === "not_asked" && ans.answers[2].fields[0] === "goal:g1/limit", `statuses: applied, left, not_asked`);
  check(!!ans?.digests && !r.loop.asking && r.ui.phases.at(-1) === "running", `the digests go with it; the turn runs on`);
  await r.loop.line(L({ type: "ask", id: "a2", fields: ["part:C/size"], questions: [{ fields: ["part:C/size"], prompt: "C?" }] }));
  await r.loop.answer({ q1: ["refuse"] });
  const ans2 = r.sent.filter((m) => m.type === "person.answer").at(-1);
  check(ans2?.answers[0].status === "refused", `an answer the card refused is said so`);
}

/* ---------------------------------------------------------------- Stop -> the snapshot back */
{
  const r = rig();
  await r.loop.begin("üç hücre");
  await r.loop.line(L({ type: "tool.call", id: "c1", tool: "part.add", input: {} }));
  await r.loop.cancel();
  check(r.sent.at(-1)?.type === "turn.cancel" && r.sent.at(-1).turn === "t1", `Stop sends turn.cancel`);
  await r.loop.line(L({ type: "turn.end", turn: "t1", summary: { stop: "cancelled" } }));
  check(r.restored() === "s1" && r.ui.ended?.restored === true, `the turn's snapshot is restored when it ends: ${L(r.ui.ended)}`);
}
{
  const r = rig();
  await r.loop.begin("üç hücre");
  await r.loop.lost();
  check(r.restored() === "s1" && r.ui.ended?.stop === "ended", `the helper gone mid-turn: the snapshot back`);
}

/* ---------------------------------------------------------------- no guarded entry: the turn stops */
{
  const r = rig({ applyMissing: true });
  await r.loop.begin("üç hücre");
  await r.loop.line(L({ type: "tool.call", id: "c1", tool: "part.add", input: {} }));
  check(r.ui.notices.includes("assistant.apply.missing") && r.sent.at(-1)?.type === "turn.cancel" && !r.calls.some((c) => c.method !== "assistant.apply"), `assistant.apply missing (-32601): one keyed line, turn.cancel, nothing written another way`);
  await r.loop.line(L({ type: "tool.call", id: "c2", tool: "part.add", input: {} }));
  check(r.calls.filter((c) => c.method === "assistant.apply").length === 1, `no further call is executed`);
}

/* ---------------------------------------------------------------- each error line */
{
  const r = rig();
  await r.loop.begin("x");
  const cases = [
    ["provider", "AuthenticationError", "assistant.provider.auth|AuthenticationError"],
    ["provider", "RateLimitError", "assistant.provider.rate|RateLimitError"],
    ["provider", "APIConnectionError", "assistant.provider.connection|APIConnectionError"],
    ["provider", "ModelDeclined", "assistant.provider.declined|ModelDeclined"],
    ["provider", "StepCutOff", "assistant.provider.cut_off|StepCutOff"],
    ["provider", "NoValidCall", "assistant.provider.no_call|NoValidCall"],
    ["provider", "ImportError", "assistant.provider.not_installed|ImportError"],
    ["provider", "ModuleNotFoundError", "assistant.provider.not_installed|ModuleNotFoundError"],
    ["provider", "SomethingElse", "assistant.error.provider|SomethingElse"],
    ["turn_limit", "", "assistant.error.turn_limit"],
    ["bad_line", "not json", "assistant.error.bad_line|not json"],
    ["bad_message", "x", "assistant.error.bad_message|x"],
    ["no_turn", "", "assistant.error.no_turn"],
    ["weird", "", "assistant.error.internal"],
  ];
  for (const [code, detail, want] of cases) {
    await r.loop.line(L({ type: "error", code, ...(detail ? { detail } : {}) }));
    const got = r.ui.notices.at(-1);
    check(got === want, `error ${code}${detail ? ` ${detail}` : ""} -> ${got}`);
  }
}

/* ---------------------------------------------------------------- the redirect and the claim-word drop */
{
  const r = rig();
  await r.loop.begin("x");
  await r.loop.line(L({ type: "say", kind: "refusal", key: "assistant.redirect", rows: [{ request: "OpenMC'yi canlı koş", limit: "Kartlar dış motoru canlı koşturamaz.", offer: "Isıyı yerleşik yöntemle kurabilirim." }] }));
  check(r.ui.redirects.at(-1)?.limit === "Kartlar dış motoru canlı koşturamaz.", `a redirect is shown as its three strings`);
  for (const bad of ["Sonuç doğrulandı.", "The result is verified", "It works now", "çünkü ısınıyor", "bit-for-bit the same"]) {
    const before = r.ui.redirects.length;
    await r.loop.line(L({ type: "say", kind: "refusal", rows: [{ request: "x", limit: "y", offer: bad }] }));
    check(r.ui.redirects.length === before, `a redirect holding a claim word is dropped: "${bad}"`);
  }
  const before = r.ui.redirects.length;
  await r.loop.line(L({ type: "say", kind: "note", text: "free words of the model" }));
  check(r.ui.redirects.length === before && !r.ui.notices.some((n) => n && n.includes("free words")), `a note's free words are not shown`);
}

/* ---------------------------------------------------------------- a bad line from the helper */
{
  const r = rig();
  await r.loop.line("{not json");
  await r.loop.line(L({ type: "tool.call", id: "c0", tool: "part.add", input: {} }));
  check(r.calls.length === 0 && r.sent.length === 0, `no turn open: a line is ignored, nothing executed`);
}

rmSync(out, { recursive: true, force: true });
console.log(`${pass} PASS, ${fail} FAIL`);
process.exit(fail ? 1 : 0);
