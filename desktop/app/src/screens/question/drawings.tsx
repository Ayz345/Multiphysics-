/**
 * Small monochrome drawings for station B (colour is data: these are line
 * drawings in currentColor only).
 *
 *   AnswerDrawing  B1: what a study type will hand back at the end
 *   ReduceDrawing  B2.3: which value of a part (hottest point, mean, a face...)
 *   LoadGlyph      B5: one glyph per load
 */
import type { ReactNode } from "react";

const svg = (w: number, h: number, children: ReactNode, cls = "") => (
  <svg className={`q-draw ${cls}`} width={w} height={h} viewBox={`0 0 ${w} ${h}`} fill="none" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {children}
  </svg>
);

/* ------------------------------------------------------------ B1: what each type produces */

const AX = <path d="M6 6 V40 H70" opacity="0.38" />;

export function AnswerDrawing({ type }: { type: string }) {
  const W = 76;
  const H = 46;
  switch (type) {
    case "transient": // a history over time
      return svg(W, H, <>{AX}<path d="M8 36 C20 34 24 14 36 14 S52 22 68 12" /></>);
    case "steady_state": // it settles: one operating point
      return svg(W, H, <>{AX}<path d="M8 36 C18 20 26 15 40 14 H68" strokeDasharray="0" /><circle cx="64" cy="14" r="2.6" fill="currentColor" /></>);
    case "event": // a curve crosses a line: when
      return svg(W, H, <>{AX}<path d="M10 20 H68" strokeDasharray="3 3" opacity="0.7" /><path d="M8 38 C22 36 30 30 38 20 S54 8 66 6" /><circle cx="38" cy="20" r="2.6" fill="currentColor" /><path d="M38 23 V40" opacity="0.5" /></>);
    case "lifetime": // how long until it fails
      return svg(W, H, <>{AX}<path d="M8 10 C24 11 40 16 52 28 L58 36" /><path d="M10 36 H68" strokeDasharray="3 3" opacity="0.7" /><path d="M55 31 L61 37 M61 31 L55 37" /></>);
    case "design_point": // the value that meets the target
      return svg(W, H, <>{AX}<path d="M8 38 C22 34 40 18 68 10" /><path d="M8 22 H40 V40" strokeDasharray="3 3" opacity="0.7" /><circle cx="40" cy="22" r="2.6" fill="currentColor" /></>);
    case "optimise": // the best one: a valley's bottom
      return svg(W, H, <>{AX}<path d="M8 10 C20 40 46 40 68 12" /><circle cx="36" cy="32" r="2.6" fill="currentColor" /></>);
    case "calibrate": // points, and the curve fitted through them
      return svg(W, H, <>{AX}<path d="M8 36 C24 30 40 18 68 12" />{[[14, 31], [24, 30], [33, 22], [45, 21], [56, 13], [64, 14]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="1.6" fill="currentColor" stroke="none" />)}</>);
    case "map": // a grid of answers
      return svg(W, H, <>{[0, 1, 2, 3].map((i) => [0, 1, 2].map((j) => <rect key={`${i}${j}`} x={14 + i * 13} y={6 + j * 12} width="11" height="10" rx="1.5" opacity={0.25 + ((i + j) % 4) * 0.22} fill="currentColor" stroke="none" />))}</>);
    case "sensitivity": // a tornado: what matters most
      return svg(W, H, <><path d="M38 4 V42" opacity="0.38" />{[30, 22, 15, 9, 5].map((w, i) => <rect key={i} x={38 - w} y={6 + i * 7.4} width={w * 2 * (i % 2 ? 0.9 : 1)} height="5" rx="1" fill="currentColor" stroke="none" opacity={0.9 - i * 0.12} />)}</>);
    case "uncertainty": // a histogram: how sure
      return svg(W, H, <>{AX}{[4, 9, 17, 25, 30, 26, 18, 10, 5].map((h, i) => <rect key={i} x={10 + i * 6.4} y={40 - h} width="5" height={h} rx="0.8" fill="currentColor" stroke="none" opacity="0.8" />)}</>);
    case "bound": // the worst case of an envelope
      return svg(W, H, <>{AX}<path d="M8 30 C24 24 40 26 68 16 L68 30 C40 36 24 36 8 38 Z" fill="currentColor" opacity="0.18" stroke="none" /><path d="M8 30 C24 24 40 26 68 16" /><circle cx="68" cy="16" r="2.6" fill="currentColor" /></>);
    case "compare": // two runs side by side
      return svg(W, H, <>{AX}<path d="M8 34 C22 30 36 18 68 14" /><path d="M8 38 C24 36 40 28 68 24" strokeDasharray="3 3" /></>);
    case "converge": // finer and finer: settles on a value
      return svg(W, H, <>{AX}<path d="M10 18 H68" strokeDasharray="3 3" opacity="0.6" />{[[14, 36], [28, 10], [42, 23], [56, 16], [66, 18.6]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="2" fill="currentColor" stroke="none" />)}<path d="M14 36 L28 10 L42 23 L56 16 L66 18.6" opacity="0.5" /></>);
    case "screen": // ranked: what to include
      return svg(W, H, <>{[36, 27, 18, 11, 6].map((w, i) => <rect key={i} x="10" y={6 + i * 7.4} width={w * 1.5} height="5" rx="1" fill="currentColor" stroke="none" opacity={0.9 - i * 0.14} />)}</>);
    case "regression": // the same run again: did anything move
      return svg(W, H, <>{AX}<path d="M8 34 C22 30 36 18 68 14" /><path d="M8 34 C22 30 36 18 68 14" strokeDasharray="2 4" transform="translate(0 3)" opacity="0.6" /><path d="M56 34 L60 38 L68 28" /></>);
    default:
      return svg(W, H, <>{AX}<path d="M8 36 L68 12" /></>);
  }
}

/* ------------------------------------------------------------ B2.3: which value of a part */

/** A part as a rounded slab, seen a little from above. */
function Part({ children }: { children?: ReactNode }) {
  return (
    <>
      <path d="M10 20 L36 10 L62 20 L36 30 Z" opacity="0.55" />
      <path d="M10 20 V44 L36 54 V30 M36 54 L62 44 V20" opacity="0.55" />
      {children}
    </>
  );
}

export function ReduceDrawing({ op }: { op: string }) {
  const W = 72;
  const H = 60;
  switch (op) {
    case "max": // the hottest point marked
      return svg(W, H, <Part><circle cx="47" cy="27" r="7" fill="currentColor" opacity="0.16" stroke="none" /><circle cx="47" cy="27" r="2.8" fill="currentColor" stroke="none" /><path d="M47 20 V14 M44 16 L47 13 L50 16" /></Part>);
    case "min": // the coldest point marked
      return svg(W, H, <Part><circle cx="22" cy="40" r="2.8" fill="none" /><path d="M22 47 V53 M19 51 L22 54 L25 51" /></Part>);
    case "volume_mean":
    case "mean": // the mean: the whole body hatched evenly
      return svg(W, H, (
        <Part>
          <path d="M14 26 L20 23.6 M14 32 L26 27.4 M14 38 L32 31.2 M14 44 L34 36.6 M20 48.4 L34 43 M26 50.8 L34 47.6" opacity="0.8" />
          <path d="M40 29 L44 30.6 M38.5 35 L56 41.6 M38.5 41 L58 47.6 M38.5 47 L50 51.4 M44 28.6 L58 34" opacity="0.8" />
        </Part>
      ));
    case "surface_mean": // one face lit
      return svg(W, H, <Part><path d="M36 30 L62 20 V44 L36 54 Z" fill="currentColor" opacity="0.32" stroke="currentColor" /></Part>);
    case "probe": // a point inside
      return svg(W, H, <Part><path d="M30 33 L40 37" strokeDasharray="2 2" opacity="0.7" /><circle cx="40" cy="37" r="3" fill="currentColor" stroke="none" /><path d="M40 37 L54 8" opacity="0.5" /><circle cx="54" cy="8" r="1.4" fill="currentColor" stroke="none" /></Part>);
    case "sum": // the total: the part gathered into one
      return svg(W, H, <Part><path d="M36 38 m-5 0 h10 M36 33 v10" strokeWidth="1.6" /></Part>);
    case "own": // the part's own number: the part as one thing, no mark
      return svg(W, H, <Part><path d="M10 20 L36 10 L62 20 L36 30 Z" fill="currentColor" opacity="0.12" stroke="none" /></Part>);
    case "fraction_above":
    case "volume_above": // the share above a line
      return svg(W, H, <Part><path d="M10 30 L36 40 L62 30" strokeDasharray="3 2" /><path d="M36 30 L62 20 V30 L36 40 Z" fill="currentColor" opacity="0.22" stroke="none" /></Part>);
    default:
      return svg(W, H, <Part />);
  }
}

/* ------------------------------------------------------------ B2.form: what the answer shows */

/**
 * The form itself, small: one value (a single mark against a limit line), a
 * curve over time, a part shaded across its width with its profile over it, a
 * stack of rows (everything the run keeps).
 */
export function FormDrawing({ form }: { form: string }) {
  const W = 64;
  const H = 34;
  switch (form) {
    case "number": // one figure, judged against a limit
      return svg(W, H, (
        <>
          <path d="M6 30 H58" opacity="0.38" />
          <path d="M6 8 H58" strokeDasharray="3 3" opacity="0.55" />
          <path d="M32 30 V17" opacity="0.6" />
          <circle cx="32" cy="15" r="3.4" fill="currentColor" stroke="none" />
        </>
      ));
    case "over_time": // its course from the start of the clock to its end
      return svg(W, H, (
        <>
          <path d="M6 3 V30 H58" opacity="0.38" />
          <path d="M8 27 C16 26 20 10 30 10 S44 17 56 6" />
        </>
      ));
    case "through_part": // the part, shaded across its width, and its profile
      return svg(W, H, (
        <>
          {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
            <rect key={i} x={8 + i * 6} y="17" width="6" height="13" fill="currentColor" stroke="none" opacity={[0.1, 0.2, 0.36, 0.55, 0.62, 0.48, 0.3, 0.16][i]} />
          ))}
          <rect x="8" y="17" width="48" height="13" rx="2" opacity="0.6" />
          <path d="M8 13 C18 12 24 4 32 4 S46 11 56 12" opacity="0.85" />
        </>
      ));
    case "everything": // every quantity, every part: a stack of rows
      return svg(W, H, (
        <>
          {[0, 1, 2, 3].map((i) => (
            <g key={i} opacity={0.9 - i * 0.18}>
              <rect x="8" y={4 + i * 7.2} width="5" height="4.6" rx="1" fill="currentColor" stroke="none" />
              <path d={`M17 ${6.3 + i * 7.2} H${[56, 48, 52, 42][i]}`} />
            </g>
          ))}
        </>
      ));
    default:
      return svg(W, H, <circle cx="32" cy="17" r="8" />);
  }
}

/* ------------------------------------------------------------ B5: one glyph per load */

export function LoadGlyph({ id }: { id: string }) {
  const W = 30;
  const H = 30;
  switch (id) {
    case "ambient_pressure": // pressing in from every side
      return svg(W, H, <><rect x="10" y="10" width="10" height="10" rx="2" opacity="0.6" /><path d="M15 2 V7 M13 5 L15 7 L17 5 M15 28 V23 M13 25 L15 23 L17 25 M2 15 H7 M5 13 L7 15 L5 17 M28 15 H23 M25 13 L23 15 L25 17" /></>);
    case "heat_load": // warmth rising
      return svg(W, H, <><path d="M9 24 C6 19 12 16 9 11 M15 24 C12 19 18 16 15 11 M21 24 C18 19 24 16 21 11" /><path d="M5 27 H25" opacity="0.5" /></>);
    case "dose_rate":
    case "niel_rate": // radiation into it
      return svg(W, H, <><circle cx="15" cy="15" r="2.4" fill="currentColor" stroke="none" /><path d="M15 15 L9 5 A11 11 0 0 1 21 5 Z M15 15 L26 20 A11 11 0 0 1 20 25.5 Z M15 15 L4 20 A11 11 0 0 0 10 25.5 Z" opacity={id === "niel_rate" ? 0.5 : 0.85} /></>);
    case "applied_stress": // opposed arrows on its faces
      return svg(W, H, <><rect x="11" y="9" width="8" height="12" rx="1.5" opacity="0.6" /><path d="M2 15 H9 M7 13 L9 15 L7 17 M28 15 H21 M23 13 L21 15 L23 17" /></>);
    case "applied_force": // a push on one side
      return svg(W, H, <><rect x="13" y="9" width="12" height="12" rx="1.5" opacity="0.6" /><path d="M2 15 H11 M8.5 12.5 L11 15 L8.5 17.5" strokeWidth="1.6" /></>);
    case "strain_rate": // pulled at a steady pace
      return svg(W, H, <><rect x="11" y="10" width="8" height="10" rx="1.5" opacity="0.6" /><path d="M9 15 H2 M4 13 L2 15 L4 17 M21 15 H28 M26 13 L28 15 L26 17" /><path d="M6 24 H24" strokeDasharray="2 2" opacity="0.6" /></>);
    case "neutron_flux": // particles streaming through
      return svg(W, H, <>{[[6, 8], [11, 15], [7, 22], [18, 10], [22, 19]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="1.6" fill="currentColor" stroke="none" />)}<path d="M3 8 H26 M3 15 H26 M3 22 H26" opacity="0.35" /></>);
    case "current": // a current through it
      return svg(W, H, <path d="M17 3 L9 16 H15 L12 27 L21 13 H15 Z" />);
    case "mass_flow": // coolant flowing past
      return svg(W, H, <><path d="M3 10 C8 7 12 13 17 10 S24 7 27 10 M3 16 C8 13 12 19 17 16 S24 13 27 16 M3 22 C8 19 12 25 17 22 S24 19 27 22" /></>);
    default:
      return svg(W, H, <circle cx="15" cy="15" r="8" />);
  }
}
