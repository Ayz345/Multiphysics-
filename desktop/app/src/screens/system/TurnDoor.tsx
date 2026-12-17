/**
 * Turn a part (geometry.set_rotation: {axis, angle} in degrees, about the
 * part's own centre). A small door on a part, never in the main line.
 * The stage shows the turned part as a ghost over the part as it stands
 * (dimmed) until the turn is kept; the service's refusal is said under the angle.
 */
import { useEffect, useRef, useState } from "react";
import { api, Refused } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Button, NumberUnitInput } from "../../components";
import { useStageLayer } from "../../stage/layers";
import { stage } from "../../stage/Stage";
import { num, numText, useDoorControl, useSettled, type DoorProps } from "./door";
import { Ghosts } from "./ghosts";
import { boundsOf, stageIds } from "./parts";

type Axis = "x" | "y" | "z" | "own";
const AXES: Record<Exclude<Axis, "own">, [number, number, number]> = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1] };

function axisOf(v: [number, number, number] | undefined): Axis {
  if (!v) return "z";
  const nz = v.map((n) => (n ? 1 : 0)).reduce<number>((a, b) => a + b, 0);
  if (nz !== 1) return "own";
  return v[0] ? "x" : v[1] ? "y" : "z";
}

export function TurnDoor({ part, control, onDone }: DoorProps) {
  const flow = useFlow();
  const { t, tx } = useSettings();
  const L = useStageLayer("system-turn");
  const p = part!;
  const had = p.body.rotation;
  const [axis, setAxis] = useState<Axis>(() => axisOf(had?.axis));
  const [angle, setAngle] = useState(() => numText(had?.angle ?? 90));
  const [refusal, setRefusal] = useState<string | null>(null);
  const vec = axis === "own" ? (had?.axis ?? [0, 0, 1]) : AXES[axis];
  const a = num(angle);

  /* stage: the part dimmed, the turned part as a ghost */
  const ghosts = useRef<Ghosts | null>(null);
  useEffect(() => {
    ghosts.current = new Ghosts();
    return () => ghosts.current?.destroy();
  }, []);
  useEffect(() => {
    L.style(Object.fromEntries(stageIds(p).map((id) => [id, { emphasis: 0.15 }])));
  }, [L, p]);
  useEffect(() => {
    const list = (p.copies.length ? p.copies : [p.body]).filter((b) => b.size_m && (b.shape === "box" || b.shape === "tube" || b.shape === "sphere"));
    ghosts.current?.bodies(list.map((b) => ({ shape: b.shape as "box", sizeM: b.size_m!, centreM: b.centre_m, turn: a === null ? null : { axis: vec, angle: a } })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [axis, a, p]);
  useSettled(p.name, () => {
    const b = boundsOf(p.copies.length ? p.copies : [p.body]);
    if (b) stage.frameSphere(b.centre, b.radius * 1.5);
  });

  const send = async (turn: { axis: [number, number, number]; angle: number } | null) => {
    try {
      await flow.geometry(() => api.call("geometry.set_rotation", turn ? { name: p.name, axis: turn.axis, angle: turn.angle } : { name: p.name }) as never);
      ghosts.current?.clear();
      onDone([p.name]);
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };
  const submit = () => {
    if (a === null) return setRefusal(t("a2.turn.angle.missing"));
    void send(a === 0 ? null : { axis: vec, angle: a });
  };
  useDoorControl(control, { can: !flow.busy, label: t("a2.turn.keep"), submit });

  const axes: Axis[] = axis === "own" ? ["x", "y", "z", "own"] : ["x", "y", "z"];
  return (
    <div className="turn">
      <div className="unit-row">
        <span className="unit-row-label">{t("a2.turn.axis")}</span>
        <div className="segmented" role="radiogroup" aria-label={t("a2.turn.axis")}>
          {axes.map((x) => (
            <button
              key={x}
              type="button"
              role="radio"
              aria-checked={axis === x}
              className={`seg num ${axis === x ? "is-on" : ""}`}
              onClick={() => {
                setRefusal(null);
                setAxis(x);
              }}
            >
              {x === "own" ? `[${(had?.axis ?? []).join(", ")}]` : x}
            </button>
          ))}
        </div>
      </div>
      <p className="sys-note">{t(`a2.turn.axis.${axis}`)}</p>
      <div className="fields">
        <NumberUnitInput
          id="turn-angle"
          label={t("a2.turn.angle")}
          text={angle}
          unit="°"
          units={["°"]}
          size="l"
          autoFocus
          error={refusal}
          onText={(text) => {
            setRefusal(null);
            setAngle(text);
          }}
          onFocus={(e) => e.currentTarget.select()}
        />
      </div>
      <div className="sys-chips" role="group" aria-label={t("a2.turn.quick")}>
        {[15, 45, 90, 180].map((d) => (
          <button key={d} type="button" className={`sys-chip num ${a === d ? "is-on" : ""}`} onClick={() => setAngle(String(d))}>
            {d}°
          </button>
        ))}
      </div>
      {had ? (
        <Button variant="quiet" className="sys-off" onClick={() => void send(null)}>
          {t("a2.turn.off")}
        </Button>
      ) : null}
    </div>
  );
}
