/**
 * A run's course in 78 x 22: the first goal's real samples
 * (run.list `spark`), white; the limit judging it, when there is one, as a
 * dashed line in rgba(248,113,113,.35). Nothing is drawn without samples.
 */
export interface Spark {
  t: number[];
  v: (number | null)[];
  limit?: number | null;
}

export function Sparkline({ spark, width = 78, height = 22, fill = false, limitColour = "rgba(248,113,113,0.35)" }: { spark: Spark; width?: number; height?: number; /** as wide as its box (the plaque's) */ fill?: boolean; limitColour?: string }) {
  const pts = spark.t.map((t, i) => [t, spark.v[i]] as const).filter((p): p is readonly [number, number] => typeof p[1] === "number" && Number.isFinite(p[1]) && Number.isFinite(p[0]));
  if (pts.length < 2) return null;
  const lim = typeof spark.limit === "number" && Number.isFinite(spark.limit) ? spark.limit : null;
  const t0 = pts[0][0];
  const t1 = pts[pts.length - 1][0];
  let lo = Math.min(...pts.map((p) => p[1]));
  let hi = Math.max(...pts.map((p) => p[1]));
  if (lim !== null) {
    lo = Math.min(lo, lim);
    hi = Math.max(hi, lim);
  }
  const span = hi - lo || Math.abs(hi) || 1;
  const pad = 2;
  const x = (t: number) => pad + ((t - t0) / (t1 - t0 || 1)) * (width - 2 * pad);
  const y = (v: number) => height - pad - ((v - lo) / span) * (height - 2 * pad);
  const line = pts.map((p) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
  return (
    <svg className="sparkline" width={fill ? "100%" : width} height={height} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio={fill ? "none" : undefined} fill="none" aria-hidden="true">
      {lim !== null ? <line x1={pad} x2={width - pad} y1={y(lim)} y2={y(lim)} stroke={limitColour} strokeDasharray={fill ? "3 3" : "2 2"} vectorEffect="non-scaling-stroke" /> : null}
      <polyline points={line} stroke={fill ? "#f4f4f5" : "#fff"} strokeWidth={fill ? 1.5 : 1.4} strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
