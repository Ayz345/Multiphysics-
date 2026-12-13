/**
 * A field on a mesh: listed, never drawn here (the app writes no 3D field
 * viewer; camera, colour map and streamlines belong to ParaView). Its READ AS
 * choices are the ones the run offers, no more, and one click writes the
 * ParaView files (result.export "paraview") into the run's own exports folder.
 */
import { useState } from "react";
import { useSettings } from "../../app/settings";
import { Button } from "../../components";
import { joinPath } from "../../api/transport";
import { call, txtOf, type FieldInfo, type RunData } from "./data";
import type { Say } from "./say";

export function FieldCard({ run, field, say }: { run: RunData; field: FieldInfo; say: Say }) {
  const { t, tx, expert } = useSettings();
  const offered = field.read_as?.length ? field.read_as : [];
  const [readAs, setReadAs] = useState(offered[0] ?? null);
  const [state, setState] = useState<{ busy: boolean; written?: string[]; error?: string }>({ busy: false });
  const out = joinPath(run.open.run_folder ?? run.folder, "exports");
  const comps = Array.isArray(field.components) ? field.components.length : Number(field.components ?? 1);
  const tf = say.tf;
  const exportIt = async () => {
    setState({ busy: true });
    try {
      const r = await call<{ written: string[] }>(run.folder, "result.export", { out, what: "paraview" });
      setState({ busy: false, written: r.written });
    } catch (e) {
      const tt = txtOf(e);
      setState({ busy: false, error: tt ? tx(tt) : String(e) });
    }
  };
  const where = field.location === "point" ? t("explore.field.at_points") : field.location === "cell" ? t("explore.field.at_cells") : (field.location ?? "");
  return (
    <section className="ex-view ex-field" data-field={field.name}>
      <header className="ex-view-head">
        <span className="ex-view-title">{t("explore.profile.row", { q: say.quantity(field.quantity), body: field.body ?? "" })}</span>
        {expert ? <span className="ex-view-sub num">{field.name}</span> : null}
      </header>
      <dl className="ex-facts">
        <div>
          <dt>{t("explore.field.mesh")}</dt>
          <dd className="num">{t("explore.field.mesh_is", { cells: field.cells ?? 0, points: field.points ?? 0, type: field.cell_type ?? "" })}</dd>
        </div>
        <div>
          <dt>{t("explore.field.on")}</dt>
          <dd>{t("explore.field.values_are", { where, n: comps })}</dd>
        </div>
        <div>
          <dt>{t("explore.field.times")}</dt>
          <dd className="num">
            {t("explore.field.samples", { n: field.samples })}
            {field.times.length ? ` · ${tf.full(field.times[0])} – ${tf.full(field.times[field.times.length - 1])}` : ""}
          </dd>
        </div>
        <div>
          <dt>{t("explore.field.faces")}</dt>
          <dd className="num">{field.faces?.length ? field.faces.join(", ") : t("explore.none")}</dd>
        </div>
      </dl>
      <p className="ex-k">{t("explore.field.read_as")}</p>
      {offered.length ? (
        <div className="ex-chips" role="radiogroup" aria-label={t("explore.field.read_as")}>
          {offered.map((r) => (
            <button key={r} type="button" role="radio" aria-checked={r === readAs} className={`ex-chip ${r === readAs ? "is-on" : ""}`} onClick={() => setReadAs(r)}>
              {r === "value" ? t("explore.field.as_value") : r}
            </button>
          ))}
        </div>
      ) : (
        <p className="ex-quiet">{t("explore.none")}</p>
      )}
      <p className="ex-said">{offered.length > 1 ? t("explore.field.line", { what: readAs === "value" ? t("explore.field.as_value") : (readAs ?? "") }) : t("explore.field.line_one")}</p>
      <div className="ex-actions">
        <Button variant="secondary" busy={state.busy} onClick={() => void exportIt()}>
          {t("explore.field.export")}
        </Button>
        <span className="ex-quiet num" title={out}>
          {out}
        </span>
      </div>
      {state.error ? <p className="refusal">{state.error}</p> : null}
      {state.written ? (
        <ul className="ex-written num" data-written={state.written.length}>
          {state.written.length ? state.written.map((p) => <li key={p}>{p}</li>) : <li>{t("explore.export.nothing")}</li>}
        </ul>
      ) : null}
    </section>
  );
}
