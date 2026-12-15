"use client";

import { useEffect, useMemo, useRef, useState } from "react";

type Point = { t: string; p: number; s: number | null };

const GREEN = "#167a58";
const PERI = "#7a7fd0";
const SURFACE = "#fbf9f4";

const fmt = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
const dayLabel = (t: string) =>
  new Date(t).toLocaleDateString("en-US", { timeZone: "America/New_York", day: "numeric", month: "short" });
const fullLabel = (t: string) =>
  new Date(t).toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) + " ET";

function niceTicks(min: number, max: number, count = 4) {
  const span = Math.max(max - min, 0.2);
  const raw = span / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const out: number[] = [];
  for (let v = lo; v <= hi + step / 2; v += step) out.push(Number(v.toFixed(6)));
  return out;
}

/** Return since the start of the pilot: portfolio vs S&P 500, on one shared % axis. */
export function ReturnChart({ points, benchmark = true, height = 280, label = "Portfolio" }: {
  points: Point[];
  benchmark?: boolean;
  height?: number;
  label?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(800);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(320, e.contentRect.width)));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);

  const showS = benchmark && points.some((p) => p.s !== null);
  const narrow = w < 560;
  const pad = { l: 48, r: narrow ? 66 : 128, t: 14, b: 30 };
  const iw = w - pad.l - pad.r;
  const ih = height - pad.t - pad.b;

  const { ticks, y, x, dayIdx } = useMemo(() => {
    const vals = points.flatMap((p) => [p.p, ...(showS && p.s !== null ? [p.s] : [])]);
    const ticks = niceTicks(Math.min(0, ...vals), Math.max(0, ...vals));
    const lo = ticks[0];
    const hi = ticks[ticks.length - 1];
    const y = (v: number) => pad.t + ih - ((v - lo) / (hi - lo || 1)) * ih;
    const x = (i: number) => pad.l + (points.length <= 1 ? iw / 2 : (i / (points.length - 1)) * iw);
    const seen = new Set<string>();
    const dayIdx: number[] = [];
    points.forEach((p, i) => {
      const d = dayLabel(p.t);
      if (!seen.has(d)) {
        seen.add(d);
        dayIdx.push(i);
      }
    });
    return { ticks, y, x, dayIdx };
  }, [points, showS, ih, iw, pad.l, pad.t]);

  if (points.length < 2) {
    return (
      <div className="empty" style={{ height: height * 0.6, display: "grid", placeItems: "center" }}>
        The chart starts once the first trading session has been recorded.
      </div>
    );
  }

  const path = (key: "p" | "s") =>
    points
      .map((p, i) => (p[key] === null ? null : `${x(i).toFixed(1)},${y(p[key] as number).toFixed(1)}`))
      .filter(Boolean)
      .map((c, i) => (i ? "L" : "M") + c)
      .join(" ");
  const area = `${path("p")} L${x(points.length - 1).toFixed(1)},${y(0).toFixed(1)} L${x(0).toFixed(1)},${y(0).toFixed(1)} Z`;

  const last = points[points.length - 1];
  let ly1 = y(last.p);
  let ly2 = showS && last.s !== null ? y(last.s) : null;
  if (ly2 !== null && Math.abs(ly1 - ly2) < 18) {
    const mid = (ly1 + ly2) / 2;
    const up = ly1 <= ly2;
    ly1 = mid + (up ? -10 : 10);
    ly2 = mid + (up ? 10 : -10);
  }
  const labelEvery = Math.ceil(dayIdx.length / Math.max(2, Math.floor(iw / 90)));

  const onMove = (e: React.MouseEvent<SVGRectElement>) => {
    const rect = (e.target as SVGRectElement).getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width;
    setHover(Math.max(0, Math.min(points.length - 1, Math.round(rel * (points.length - 1)))));
  };
  const h = hover !== null ? points[hover] : null;

  return (
    <div className="chart" ref={box}>
      {showS && (
        <div className="legend" style={{ marginBottom: 10 }}>
          <span><i style={{ background: GREEN }} />{label}</span>
          <span><i style={{ background: PERI }} />S&amp;P 500</span>
        </div>
      )}
      <svg width={w} height={height} role="img" aria-label={`${label} return since start ${fmt(last.p)}`}>
        <defs>
          <linearGradient id="fillG" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={GREEN} stopOpacity="0.14" />
            <stop offset="100%" stopColor={GREEN} stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={pad.l + iw} y1={y(t)} y2={y(t)} stroke={t === 0 ? "#cfc7b6" : "#ece6da"} strokeWidth={1}
              strokeDasharray={t === 0 ? undefined : "2 4"} />
            <text x={pad.l - 10} y={y(t) + 4} textAnchor="end" fontSize="11.5" fill="#858a83">{fmt(t).replace(".00", "")}</text>
          </g>
        ))}
        {dayIdx.map((i, k) => (k % labelEvery === 0 ? (
          <text key={i} x={x(i)} y={height - 8} fontSize="11.5" fill="#858a83" textAnchor={k === 0 ? "start" : "middle"}>
            {dayLabel(points[i].t)}
          </text>
        ) : null))}
        <path d={area} fill="url(#fillG)" />
        {showS && <path d={path("s")} fill="none" stroke={PERI} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
        <path d={path("p")} fill="none" stroke={GREEN} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />

        <circle cx={x(points.length - 1)} cy={y(last.p)} r={4} fill={GREEN} stroke={SURFACE} strokeWidth={2} />
        <text x={x(points.length - 1) + 12} y={ly1 + 4} fontSize="12.5" fill="#1d2721">{narrow ? "" : `${label} `}{fmt(last.p)}</text>
        {ly2 !== null && last.s !== null && (
          <>
            <circle cx={x(points.length - 1)} cy={y(last.s)} r={4} fill={PERI} stroke={SURFACE} strokeWidth={2} />
            <text x={x(points.length - 1) + 12} y={ly2 + 4} fontSize="12.5" fill="#4c554f">{narrow ? "" : "S&P 500 "}{fmt(last.s)}</text>
          </>
        )}

        {h && hover !== null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={pad.t + ih} stroke="#1d2721" strokeOpacity="0.25" />
            {showS && h.s !== null && <circle cx={x(hover)} cy={y(h.s)} r={5} fill={PERI} stroke={SURFACE} strokeWidth={2} />}
            <circle cx={x(hover)} cy={y(h.p)} r={5} fill={GREEN} stroke={SURFACE} strokeWidth={2} />
          </g>
        )}
        <rect x={pad.l} y={pad.t} width={iw} height={ih} fill="transparent" onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
      </svg>
      {h && hover !== null && (
        <div className="tip" style={{ left: x(hover), top: y(Math.max(h.p, h.s ?? h.p)) + (showS ? 30 : 0) }}>
          <div style={{ opacity: 0.7 }}>{fullLabel(h.t)}</div>
          <div>{label} {fmt(h.p)}</div>
          {showS && h.s !== null && <div>S&amp;P 500 {fmt(h.s)}</div>}
        </div>
      )}
      <details className="table-toggle">
        <summary>View as table</summary>
        <table>
          <thead><tr><th>Date</th><th>{label}</th>{showS && <th>S&amp;P 500</th>}</tr></thead>
          <tbody>
            {dayIdx.map((i, k) => {
              const end = (dayIdx[k + 1] ?? points.length) - 1;
              const p = points[end];
              return (
                <tr key={i}><td>{dayLabel(p.t)}</td><td>{fmt(p.p)}</td>{showS && <td>{p.s === null ? "—" : fmt(p.s)}</td>}</tr>
              );
            })}
          </tbody>
        </table>
      </details>
    </div>
  );
}
