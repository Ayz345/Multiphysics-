/**
 * B7 "What will you use this result for?" (-> study.rigor). The
 * four-step ladder: each step its use sentence and the method tier it implies.
 * As the step changes, a thin ring around the system on the right thickens -
 * "we look more carefully" - with no numbers.
 */
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import * as THREE from "three";
import type { Card, Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, Ladder } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { toStage } from "../../stage/types";
import { focusCard, headingId, useFace, useFly, usePresent } from "./face";

interface Level {
  id: string;
  label: Txt;
  hint: Txt | null;
  tier: string;
  tier_label: Txt | null;
}

export function B7Face({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { tx } = useSettings();
  const levels = (Array.isArray(card.options) ? card.options : []) as Level[];
  const [choice, setChoice] = useState<string>((card.value as string) || (card.default as string) || "design");
  const [refusal, setRefusal] = useState<string | null>(null);
  const idx = Math.max(0, levels.findIndex((l) => l.id === choice));
  const cur = levels[idx];

  const submit = async () => {
    fly(cur ? tx(cur.label) : choice);
    const r = await flow.answer(card.id, choice);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => {
      const l = levels[n - 1];
      if (l) setChoice(l.id);
    },
    detailKey: "b7",
    detail: <B7Detail levels={levels} />,
  });

  return (
    <div className="q-b7">
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <div className="q-ladder">
        <Ladder
          label={tx(card.prompt)}
          value={choice}
          onChange={(id) => {
            setChoice(id);
            focusCard();
          }}
          steps={levels.map((l) => ({ id: l.id, label: tx(l.label), hint: l.hint ? tx(l.hint) : undefined, meta: l.tier_label ? tx(l.tier_label).split(" - ")[0] : l.tier }))}
        />
      </div>
      {cur?.tier_label ? <p className="q-tier">{tx(cur.tier_label)}</p> : null}
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
      <SystemRing level={idx} of={levels.length} />
    </div>
  );
}

/**
 * A ring drawn around the system where the camera holds it (screen space, from
 * the stage's own camera, measured once after the camera settles and on
 * resize; no loop). Thicker for a more careful use.
 */
function SystemRing({ level, of }: { level: number; of: number }) {
  const flow = useFlow();
  const m = useMotionPresets();
  const present = usePresent();
  const [at, setAt] = useState<{ x: number; y: number; r: number } | null>(null);

  useEffect(() => {
    const measure = () => {
      const bodies = flow.scene?.bodies ?? [];
      if (!bodies.length) return setAt(null);
      const box = new THREE.Box3();
      for (const b of bodies) {
        const c = new THREE.Vector3(...toStage(b.centre_m as [number, number, number]));
        const e = b.extent_m ?? [0.01, 0.01, 0.01];
        const h = new THREE.Vector3(...toStage(e as [number, number, number])).set(Math.abs(e[0]), Math.abs(e[2]), Math.abs(e[1]));
        box.expandByPoint(c.clone().sub(h));
        box.expandByPoint(c.clone().add(h));
      }
      const s = new THREE.Sphere();
      box.getBoundingSphere(s);
      const cam = stage.camera;
      cam.updateMatrixWorld();
      const host = document.querySelector(".stage") as HTMLElement | null;
      const W = host?.clientWidth ?? window.innerWidth;
      const H = host?.clientHeight ?? window.innerHeight;
      const top = host?.getBoundingClientRect().top ?? 0;
      void top;
      const p = s.center.clone().project(cam);
      const up = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1).normalize();
      const q = s.center.clone().addScaledVector(up, s.radius).project(cam);
      const x = ((p.x + 1) / 2) * W;
      const y = ((1 - p.y) / 2) * H + top;
      const r = Math.hypot(((q.x - p.x) / 2) * W, ((q.y - p.y) / 2) * H);
      if (Number.isFinite(x) && Number.isFinite(y) && r > 4) setAt({ x, y, r });
    };
    // the camera is still settling when the card arrives: measure after it, once
    const id = window.setTimeout(measure, m.reduce ? 200 : 1000);
    let rid = 0;
    const onResize = () => {
      window.clearTimeout(rid);
      rid = window.setTimeout(measure, 250);
    };
    window.addEventListener("resize", onResize);
    return () => {
      window.clearTimeout(id);
      window.clearTimeout(rid);
      window.removeEventListener("resize", onResize);
    };
  }, [flow.scene, m.reduce]);

  if (!at || !present) return null;
  const k = of > 1 ? level / (of - 1) : 0;
  const width = 1 + k * 5;
  const pad = 22;
  const size = (at.r + pad) * 2;
  // fixed to the window, under the cards: a card's transform must not carry it
  return createPortal(
    <div className="q-ring" aria-hidden="true" style={{ left: at.x - size / 2, top: at.y - size / 2, width: size, height: size, borderWidth: width, opacity: 0.32 + k * 0.38 }} />,
    document.body,
  );
}

function B7Detail({ levels }: { levels: Level[] }) {
  const { tx } = useSettings();
  return (
    <section className="facts-section q-detail">
      <ul className="q-detail-list">
        {levels.map((l) => (
          <li key={l.id}>
            <p className="q-detail-k">
              {tx(l.label)} <span className="num q-detail-code">{l.id} · {l.tier}</span>
            </p>
            {l.hint ? <p>{tx(l.hint)}</p> : null}
            {l.tier_label ? <p className="q-detail-note">{tx(l.tier_label)}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
