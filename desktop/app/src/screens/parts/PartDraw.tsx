/**
 * The settings line of the drawing tools: choosing where to draw, the
 * open drawing, a pulled or turned drawing, rounded or bevelled edges.
 */
import type { MessageKey } from "../../i18n";
import { Box, Num, Seg } from "./fields";
import { Icon } from "./icons";
import { straightPieces, type Check, type SketchShape } from "./sketch";
import type { Step } from "./steps";

type Say = (key: MessageKey, vars?: Record<string, string | number>) => string;

export function ChooseBar({ t, where }: { t: Say; where: string | null }) {
  return (
    <div className="ps-set glass" data-bar="choose">
      <span className="ps-title">
        <Icon name="sketch" /> {t("part.cmd.sketch")}
      </span>
      <i />
      <span className="ps-said">{where ? <b className="ps-where">{where}</b> : t("part.plane.pick")}</span>
    </div>
  );
}

export type DrawTool = "pick" | "line" | "arc" | "rect" | "circle";

export function DrawBar(p: {
  t: Say;
  num(v: number): string;
  where: string;
  shape: SketchShape | null;
  check: Check;
  hint: string | null;
  onShape(next: SketchShape): void;
  onRemoveShape(): void;
  onMake(kind: "pull" | "turn"): void;
  onJoin(): void;
}) {
  const { t, num, shape: g, check: c } = p;
  const said: Record<string, MessageKey> = { open: "part.draw.open", crossing: "part.draw.crossing", outside: "part.draw.outside", nested: "part.draw.nested" };
  const bad = c.state !== "sound" && c.state !== "empty" && !p.hint;
  return (
    <div className={`ps-set glass ${bad ? "is-refused" : ""}`} data-bar="draw" role={bad ? "alert" : undefined}>
      <span className="ps-title">
        <Icon name="sketch" /> <span className="ps-where">{p.where}</span>
      </span>
      <i />
      {g ? (
        <>
          <span className="ps-label">{t(g.kind === "rect" ? "part.draw.rect" : g.kind === "circle" ? "part.draw.circle" : "part.draw.path")}</span>
          <span className="ps-boxes">
            {g.kind === "rect" ? (
              <>
                <Box name="x">
                  <Num label={`${t("part.draw.rect")} x`} value={g.w} onCommit={(v) => v > 0 && p.onShape({ ...g, w: v })} />
                </Box>
                <Box name="y" unit="mm">
                  <Num label={`${t("part.draw.rect")} y`} value={g.h} onCommit={(v) => v > 0 && p.onShape({ ...g, h: v })} />
                </Box>
              </>
            ) : g.kind === "circle" ? (
              <Box name="Ø" unit="mm">
                <Num label="Ø" value={g.r * 2} onCommit={(v) => v > 0 && p.onShape({ ...g, r: v / 2 })} />
              </Box>
            ) : null}
            {g.kind !== "path" ? (
              <>
                <Box name="x">
                  <Num label={`${t("part.set.place")} x`} value={g.x} onCommit={(v) => p.onShape({ ...g, x: v })} />
                </Box>
                <Box name="y" unit="mm">
                  <Num label={`${t("part.set.place")} y`} value={g.y} onCommit={(v) => p.onShape({ ...g, y: v })} />
                </Box>
              </>
            ) : null}
          </span>
          <button type="button" className="ps-small" data-do="remove-shape" title={t("part.draw.remove")} aria-label={t("part.draw.remove")} onClick={p.onRemoveShape}>
            <Icon name="remove" />
          </button>
          <i />
        </>
      ) : null}
      {p.hint ? (
        <span className="ps-said">{p.hint}</span>
      ) : c.state === "sound" ? (
        <>
          <span className="ps-said">
            {t("part.draw.closed")}
            {c.holes.length ? `, ${c.holes.length === 1 ? t("part.draw.hole") : t("part.draw.holes", { n: c.holes.length })}` : ""}
            <b className="num ps-right">{num(Number(c.area.toFixed(1)))} mm²</b>
          </span>
          <i />
          <button type="button" className="ps-main" data-do="extrude" onClick={() => p.onMake("pull")}>
            <Icon name="extrude" />
            {t("part.cmd.extrude")}
          </button>
          <button type="button" className="ps-side" data-do="revolve" onClick={() => p.onMake("turn")}>
            <Icon name="revolve" />
            {t("part.cmd.revolve")}
          </button>
        </>
      ) : c.state === "empty" ? (
        <span className="ps-said">{t("part.draw.tool")}</span>
      ) : (
        <>
          <span>{c.state === "crossing" && c.two ? t("part.draw.two") : t(said[c.state])}</span>
          {c.state === "open" ? (
            <>
              <i />
              <button type="button" className="ps-link" data-do="join" onClick={p.onJoin}>
                {t("part.draw.join")}
              </button>
            </>
          ) : null}
        </>
      )}
    </div>
  );
}

/** a pulled or turned drawing, picked */
export function SketchBar(p: { t: Say; num(v: number): string; step: Step; area: number | null; away: { text: string; go: (() => void) | null } | null; onPatch(patch: Partial<Step>): void; onEdit(): void; onRemove(): void; base: boolean }) {
  const { t, num, step: s } = p;
  const sk = s.sketch!;
  const make = sk.make;
  const cut = s.op === "cut";
  const lines = straightPieces(sk.shapes);
  const own = make.kind === "turn" && typeof make.axis === "object" ? make.axis : null;
  const setMake = (m: typeof make) => p.onPatch({ sketch: { ...sk, make: m } });
  return (
    <div className={`ps-set glass ${p.away ? "is-refused" : ""}`} data-bar={make.kind}>
      <span className="ps-title">
        <Icon name={make.kind === "turn" ? "revolve" : "extrude"} />
        {s.name}
      </span>
      <i />
      {make.kind === "pull" ? (
        <>
          {cut ? (
            <Seg
              data="through"
              value={s.through ? "through" : "depth"}
              options={[
                { id: "through", label: t("part.set.through") },
                { id: "depth", label: t("part.set.depth") },
              ]}
              onPick={(v) => v !== (s.through ? "through" : "depth") && p.onPatch({ through: v === "through" })}
            />
          ) : (
            <span className="ps-label">{t("part.set.length")}</span>
          )}
          {cut && s.through ? null : (
            <Box unit="mm">
              <Num label={t("part.set.length")} value={make.length} onCommit={(v) => v > 0 && setMake({ ...make, length: v })} />
            </Box>
          )}
        </>
      ) : (
        <>
          <span className="ps-label">{t("part.set.axis")}</span>
          <span className="ps-seg" data-seg="axis">
            {(["v", "u"] as const).map((k) => (
              <button key={k} type="button" data-id={k} aria-pressed={make.axis === k} className={make.axis === k ? "is-on" : ""} onClick={() => setMake({ ...make, axis: k })}>
                {t(`part.set.axis.${k}`)}
              </button>
            ))}
            {lines.length ? (
              <button type="button" data-id="line" aria-pressed={!!own} className={own ? "is-on" : ""} onClick={() => !own && setMake({ ...make, axis: { shape: lines[0][0], piece: lines[0][1] } })}>
                {t("part.set.axis.line")}
              </button>
            ) : null}
          </span>
          <i />
          <span className="ps-label">{t("part.set.angle_of")}</span>
          <Box unit="°">
            <Num label={t("part.set.angle_of")} value={make.angle} onCommit={(v) => v > 0 && setMake({ ...make, angle: Math.min(360, v) })} />
          </Box>
          <span className="ps-pair">
            {[360, 180].map((a) => (
              <button key={a} type="button" className={`ps-chip ${make.angle === a ? "is-on" : ""}`} data-angle={a} onClick={() => setMake({ ...make, angle: a })}>
                {a}°
              </button>
            ))}
          </span>
        </>
      )}
      <i />
      {p.area !== null ? (
        <span className="ps-said">
          <b className="num">{num(Number(p.area.toFixed(1)))}</b> mm²
        </span>
      ) : null}
      <button type="button" className="ps-side" data-do="edit" onClick={p.onEdit}>
        <Icon name="sketch" />
        {t("part.draw.edit")}
      </button>
      {!p.base ? (
        <button type="button" className="ps-small" data-do="remove" title={t("part.set.remove")} aria-label={t("part.set.remove")} onClick={p.onRemove}>
          <Icon name="remove" />
        </button>
      ) : null}
      {p.away ? (
        <>
          <i />
          <span className="ps-said">{p.away.text}</span>
          {p.away.go ? (
            <button type="button" className="ps-link" onClick={p.away.go}>
              {t("part.tool.pick")}
            </button>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

/** rounded or bevelled edges: picking them, the size */
export function EdgeBar(p: { t: Say; kind: "round" | "bevel"; r: number; count: number; onR(v: number): void; onParallel: (() => void) | null; onRemove: (() => void) | null }) {
  const { t } = p;
  return (
    <div className="ps-set glass" data-bar={p.kind}>
      <span className="ps-title">
        <Icon name={p.kind === "round" ? "fillet" : "chamfer"} />
        {t(p.kind === "round" ? "part.cmd.fillet" : "part.cmd.chamfer")}
      </span>
      <i />
      {!p.count ? (
        <>
          <span className="ps-said">{t("part.edges.pick")}</span>
          <i />
        </>
      ) : null}
      <span className="ps-label">{t(p.kind === "round" ? "part.set.radius" : "part.set.distance")}</span>
      <Box unit="mm">
        <Num label={t(p.kind === "round" ? "part.set.radius" : "part.set.distance")} value={p.r} onCommit={(v) => v > 0 && p.onR(v)} />
      </Box>
      {p.count ? (
        <>
          <i />
          <span className="ps-said">
            <b className="num">{t("part.set.edges", { n: p.count })}</b>
          </span>
          {p.onParallel ? (
            <button type="button" className="ps-side" data-do="parallel" onClick={p.onParallel}>
              <Icon name="parallel" />
              {t("part.set.parallel")}
            </button>
          ) : null}
        </>
      ) : null}
      {p.onRemove ? (
        <>
          <i />
          <button type="button" className="ps-small" data-do="remove" title={t("part.set.remove")} aria-label={t("part.set.remove")} onClick={p.onRemove}>
            <Icon name="remove" />
          </button>
        </>
      ) : null}
    </div>
  );
}
