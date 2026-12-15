import type { Point } from "@/lib/data";

/** Small portfolio vs S&P 500 line for the lead card; the full chart below carries axes and the table view. */
export function Spark({ points, benchmark = true, height = 64 }: { points: Point[]; benchmark?: boolean; height?: number }) {
  const W = 400;
  if (points.length < 2) {
    return <svg viewBox={`0 0 ${W} ${height}`} width="100%" height={height} aria-hidden><line x1="0" x2={W} y1={height / 2} y2={height / 2} stroke="#e5dfd2" strokeDasharray="3 5" /></svg>;
  }
  const vals = points.flatMap((p) => [p.p, ...(benchmark && p.s !== null ? [p.s] : [])]);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const y = (v: number) => 4 + (height - 8) * (1 - (v - lo) / (hi - lo || 1));
  const x = (i: number) => (i / (points.length - 1)) * W;
  const path = (k: "p" | "s") => points.map((p, i) => (p[k] === null ? "" : `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k] as number).toFixed(1)}`)).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${height}`} width="100%" height={height} preserveAspectRatio="none" aria-hidden>
      <line x1="0" x2={W} y1={y(0)} y2={y(0)} stroke="#e5dfd2" strokeDasharray="3 5" vectorEffect="non-scaling-stroke" />
      {benchmark && <path d={path("s")} fill="none" stroke="#7a7fd0" strokeWidth="1.75" vectorEffect="non-scaling-stroke" />}
      <path d={path("p")} fill="none" stroke="#167a58" strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
