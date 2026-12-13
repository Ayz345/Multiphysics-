/**
 * B6 "Do you already have any data?" (-> have[]).
 * "No" large and selected. Measurements and a previous run are the two real
 * options (the model reads them); the other three kinds are smaller, with the
 * service's honest note that they are stored but not yet read. Adding one asks:
 * of what, where, the file, a note. Under the file field: what the core itself
 * would read from it (have.preview: the measured curve, or a baseline's final
 * values), or the core's refusal of the file.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { api, type Card, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Button, CardHeader, SearchBox, TextInput, formatValue } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { focusCard, headingId, useFace, useFly } from "./face";
import { goals, quantityLabel } from "./goals";
import { useQuantities } from "./quantities";

interface Kind {
  id: string;
  label: Txt;
  read_by_model: boolean;
  read_by_study_types: string[];
  status: Txt;
}
interface Have {
  kind: string;
  quantity: string;
  where: string[];
  path: string;
  note: string;
}

const REAL = ["measurement", "baseline"];

export function B6Face({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  useQuantities();
  const m = useMotionPresets();
  const kinds = (card.options?.kinds ?? []) as Kind[];
  const quantities = (card.options?.quantities ?? []) as string[];
  const bodies = (card.options?.bodies ?? []) as string[];
  const [list, setList] = useState<Have[]>(Array.isArray(card.value) ? (card.value as unknown as Have[]) : []);
  const [form, setForm] = useState<Have | null>(null);
  const [qSearch, setQSearch] = useState("");
  const [refusal, setRefusal] = useState<string | null>(null);
  const firstGoalQ = goals(flow.flow)[0]?.quantity ?? quantities[0] ?? "";
  const real = kinds.filter((k) => REAL.includes(k.id));
  const kept = kinds.filter((k) => !REAL.includes(k.id));
  const kindOf = (id: string) => kinds.find((k) => k.id === id);
  const required = !!card.required;

  const startAdd = (k: Kind) => {
    setForm({ kind: k.id, quantity: firstGoalQ, where: bodies.length === 1 ? [bodies[0]] : [], path: "", note: "" });
    setQSearch("");
    setRefusal(null);
  };
  const add = () => {
    if (!form) return;
    setList((l) => [...l, form]);
    setForm(null);
    focusCard();
  };
  const pickFile = async () => {
    const p = await api.transport.pickOpen();
    if (p && form) setForm({ ...form, path: p });
  };

  const submit = async () => {
    const out = form && (form.path || form.note) ? [...list, form] : list;
    if (form && out !== list) {
      setList(out);
      setForm(null);
    }
    fly(out.length ? out.map((h) => tx(kindOf(h.kind)?.label)).join(", ") : tx(card.options?.none));
    const r = await flow.answer(card.id, out as never);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => {
      if (n === 1 && !required) {
        setList([]);
        setForm(null);
      } else if (real[n - 2]) startAdd(real[n - 2]);
    },
    onBack: () => (form ? setForm(null) : flow.back()),
    detailKey: `${kinds.length}`,
    detail: <B6Detail kinds={kinds} />,
  });

  const qHits = useMemo(() => {
    const s = qSearch.trim().toLowerCase();
    const goalQs = goals(flow.flow).map((g) => g.quantity).filter(Boolean) as string[];
    const base = s ? quantities.filter((q) => q.includes(s.replace(/ /g, "_")) || quantityLabel(q, locale).toLowerCase().includes(s)) : [...new Set([...goalQs, ...quantities])];
    return base.slice(0, 5);
  }, [qSearch, quantities.length, locale]); // eslint-disable-line react-hooks/exhaustive-deps

  const noneOn = !list.length && !form;
  return (
    <div className="q-b6">
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      {!form ? (
      <>
      <div className="q-have" role="radiogroup" aria-label={tx(card.prompt)}>
        <button
          type="button"
          role="radio"
          aria-checked={noneOn}
          aria-disabled={required || undefined}
          className={`q-no ${noneOn ? "is-on" : ""} ${required ? "is-off" : ""}`}
          onClick={() => {
            if (required) return;
            setList([]);
            setForm(null);
            focusCard();
          }}
        >
          <kbd className="option-key" aria-hidden="true">
            1
          </kbd>
          <span className="q-no-label">{tx(card.options?.none)}</span>
          {required && card.refusal ? <span className="option-reason">{tx(card.refusal)}</span> : null}
        </button>
        {real.map((k, i) => (
          <button key={k.id} type="button" role="radio" aria-checked={false} className="option-row" onClick={() => startAdd(k)}>
            <kbd className="option-key" aria-hidden="true">
              {i + 2}
            </kbd>
            <span className="option-text">
              <span className="option-label">{tx(k.label)}</span>
              <span className="option-hint">{tx(k.status)}</span>
            </span>
            <span className="q-add-plus" aria-hidden="true">
              +
            </span>
          </button>
        ))}
      </div>
      {kept.length ? (
        <div className="q-kept">
          <span className="q-kept-k">{t("question.b6.kept")}</span>
          {kept.map((k) => (
            <button key={k.id} type="button" className="chip chip-preset q-kept-item" onClick={() => startAdd(k)} title={tx(k.status)}>
              {tx(k.label)}
            </button>
          ))}
          <span className="q-kept-note">{tx(kept[0].status)}</span>
        </div>
      ) : null}
      </>
      ) : null}

      {list.length ? (
        <ul className="q-havelist">
          {list.map((h, i) => (
            <li key={i}>
              <span className="q-have-kind">{tx(kindOf(h.kind)?.label)}</span>
              <span className="q-have-what num">
                {quantityLabel(h.quantity, locale)}
                {h.where.length ? ` · ${h.where.join(", ")}` : ""}
                {h.path ? ` · ${h.path.split(/[\\/]/).pop()}` : ""}
              </span>
              <button type="button" className="part-icon" aria-label={t("question.b6.remove")} onClick={() => setList((l) => l.filter((_, j) => j !== i))}>
                <svg width="11" height="11" viewBox="0 0 11 11" stroke="currentColor" strokeWidth="1.15" aria-hidden="true">
                  <path d="M2 2 L9 9 M9 2 L2 9" strokeLinecap="round" />
                </svg>
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      <AnimatePresence initial={false}>
        {form ? (
          <motion.div key={form.kind} className="q-haveform" {...m.pop}>
            <p className="q-haveform-title">{t("question.b6.adding", { kind: tx(kindOf(form.kind)?.label) })}</p>
            <div className="q-haveform-grid">
              <div className="q-hf-field">
                <span className="field-label">{t("question.b6.of_what")}</span>
                <SearchBox label={t("question.b6.of_what")} value={qSearch} onValue={setQSearch} placeholder={quantityLabel(form.quantity, locale)} />
                <div className="q-hf-chips">
                  {qHits.map((q) => (
                    <button key={q} type="button" className={`chip chip-preset ${form.quantity === q ? "is-active" : ""}`} onClick={() => setForm({ ...form, quantity: q })}>
                      {quantityLabel(q, locale)}
                    </button>
                  ))}
                </div>
              </div>
              <div className="q-hf-field">
                <span className="field-label">{t("question.b6.where")}</span>
                <div className="q-hf-chips">
                  <button type="button" className={`chip chip-preset ${form.where.length === 0 ? "is-active" : ""}`} onClick={() => setForm({ ...form, where: [] })}>
                    {t("question.b6.anywhere")}
                  </button>
                  {bodies.map((b) => (
                    <button key={b} type="button" className={`chip chip-preset ${form.where.includes(b) ? "is-active" : ""}`} onClick={() => setForm({ ...form, where: form.where.includes(b) ? form.where.filter((x) => x !== b) : [...form.where, b] })}>
                      {b}
                    </button>
                  ))}
                </div>
              </div>
              <div className="q-hf-file">
                <TextInput label={t("question.b6.file")} value={form.path} onChange={(e) => setForm({ ...form, path: e.target.value })} placeholder={t("question.b6.file_hint")} />
                <Button variant="secondary" onClick={() => void pickFile()}>
                  {t("question.b6.choose")}
                </Button>
              </div>
              <HavePreview path={form.path} kind={form.kind} />
              <TextInput label={t("question.b6.note")} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
            </div>
            <div className="q-haveform-actions">
              <Button variant="secondary" onClick={add}>
                {t("question.b6.add")}
              </Button>
              <Button variant="quiet" onClick={() => setForm(null)}>
                {t("question.b6.cancel")}
              </Button>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
      {refusal || (card.refusal && !required) ? (
        <p className="refusal" role="alert">
          {refusal ?? tx(card.refusal)}
        </p>
      ) : null}
    </div>
  );
}

function B6Detail({ kinds }: { kinds: Kind[] }) {
  const { tx } = useSettings();
  return (
    <section className="facts-section q-detail">
      <ul className="q-detail-list">
        {kinds.map((k) => (
          <li key={k.id}>
            <p className="q-detail-k">
              {tx(k.label)} <span className="num q-detail-code">{k.id}</span>
            </p>
            <p className={k.read_by_model ? "" : "q-detail-note"}>{tx(k.status)}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

interface Preview {
  ok: boolean;
  kind?: string;
  points?: number;
  t?: number[];
  v?: (number | null)[];
  final?: Record<string, number>;
  signals?: string[];
  refusal?: Txt | null;
  read_by?: string;
}

/** have.preview: the curve the core itself would read from the file, or its refusal, under the file field */
function HavePreview({ path, kind }: { path: string; kind: string }) {
  const { t, tx, locale } = useSettings();
  const [p, setP] = useState<{ path: string; data: Preview | null } | null>(null);
  useEffect(() => {
    const q = path.trim();
    if (!q) {
      setP(null);
      return;
    }
    let live = true;
    const id = window.setTimeout(() => {
      setP({ path: q, data: null });
      api.call<Preview>("have.preview", { path: q, kind, max_points: 200 }).then(
        (r) => live && setP({ path: q, data: r }),
        (e) => live && setP({ path: q, data: { ok: false, refusal: { key: null, text: e instanceof Error ? e.message : String(e), source: "app" } } }),
      );
    }, 400);
    return () => {
      live = false;
      window.clearTimeout(id);
    };
  }, [path, kind]);
  // what the core read is the point of the file field: bring it into view in the card
  useEffect(() => {
    if (p?.data) window.setTimeout(() => document.querySelector(".q-hf-preview, .q-hf-preview-refusal")?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 30);
  }, [p]);
  if (!p) return null;
  const d = p.data;
  if (!d) return <p className="q-hf-preview-note">{t("question.b6.preview.reading")}</p>;
  if (!d.ok)
    return (
      <p className="refusal q-hf-preview-refusal" role="alert">
        {d.refusal ? tx(d.refusal) : ""}
      </p>
    );
  if (d.t && d.v) {
    const pts = d.t.map((x, i) => [x, d.v![i]] as const).filter((q): q is readonly [number, number] => typeof q[1] === "number");
    const xs = pts.map((q) => q[0]);
    const ys = pts.map((q) => q[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const W = 240, H = 64;
    const sx = (x: number) => (x1 > x0 ? ((x - x0) / (x1 - x0)) * W : W / 2);
    const sy = (y: number) => (y1 > y0 ? H - ((y - y0) / (y1 - y0)) * (H - 8) - 4 : H / 2);
    return (
      <figure className="q-hf-preview">
        <figcaption>
          <span>{t("question.b6.preview.title")}</span>
          <span className="num">{t("question.b6.preview.points", { n: d.points ?? pts.length, t0: formatValue(x0, locale), t1: formatValue(x1, locale) })}</span>
        </figcaption>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("question.b6.preview.title")}>
          <polyline fill="none" stroke="rgba(255,255,255,0.85)" strokeWidth="1.4" points={pts.map((q) => `${sx(q[0]).toFixed(1)},${sy(q[1]).toFixed(1)}`).join(" ")} />
          {pts.length <= 40 ? pts.map((q, i) => <circle key={i} cx={sx(q[0])} cy={sy(q[1])} r="2" fill="#fff" />) : null}
        </svg>
        <p className="q-hf-preview-range num">
          {formatValue(y0, locale)} … {formatValue(y1, locale)}
        </p>
      </figure>
    );
  }
  const names = d.signals ?? Object.keys(d.final ?? {});
  return (
    <figure className="q-hf-preview">
      <figcaption>
        <span>{t("question.b6.preview.title")}</span>
        <span className="num">{t("question.b6.preview.signals", { n: names.length })}</span>
      </figcaption>
      <p className="q-hf-preview-range num">{names.slice(0, 6).join(", ")}{names.length > 6 ? " …" : ""}</p>
    </figure>
  );
}
