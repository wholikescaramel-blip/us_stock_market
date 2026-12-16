import type { PassGroup, PassRow } from "@/lib/data";
import { pct, tone } from "@/lib/fmt";

const LABEL: Record<string, string> = {
  bought: "Bought",
  blocked: "AI said buy, score bar blocked it",
  ai_skip: "AI read the news and said skip",
  under_price: "Under the $5 minimum price",
  risk_other: "Blocked by another risk limit",
};
const ORDER = ["bought", "blocked", "ai_skip", "under_price", "risk_other"];

/** Every judged idea replayed on real prices over its 3-day window, same target and stop as a trade. */
export function Passes({ groups, rows }: { groups: PassGroup[]; rows: PassRow[] }) {
  if (!groups.length) return <div className="rows"><div className="empty">Nothing tracked yet. Outcomes are refreshed after each US close.</div></div>;
  const sorted = [...groups].sort((a, b) => ORDER.indexOf(a.grp) - ORDER.indexOf(b.grp));
  const missed = rows.filter((r) => r.grp !== "bought" && r.ret > 0).sort((a, b) => b.ret - a.ret).slice(0, 5);
  const saved = rows.filter((r) => r.grp !== "bought" && r.ret < 0).sort((a, b) => a.ret - b.ret).slice(0, 5);
  return (
    <>
      <div className="rows">
        <div className="row head pass-grid"><span>Group</span><span className="num">Ideas</span><span className="num">Average</span><span className="num">vs S&amp;P 500</span><span className="num hide-sm">Beat S&amp;P</span><span className="num hide-sm">Target / stop</span></div>
        {sorted.map((g) => (
          <div className="row pass-grid" key={g.grp}>
            <span>{LABEL[g.grp] ?? g.grp}</span>
            <span className="num">{g.n}</span>
            <span className={`num ${tone(g.avg)}`}>{pct(g.avg)}</span>
            <span className={`num ${tone(g.vsSpy)}`}>{g.vsSpy >= 0 ? "+" : ""}{g.vsSpy.toFixed(2)} pts</span>
            <span className="num hide-sm">{g.beat} of {g.n}</span>
            <span className="num hide-sm">{g.targets} / {g.stops}</span>
          </div>
        ))}
      </div>
      <div className="grid-2" style={{ marginTop: 16 }}>
        <PassList title="Passed on, then rose" items={missed} empty="No passed idea has risen yet." />
        <PassList title="Passed on, then fell (losses avoided)" items={saved} empty="No passed idea has fallen yet." />
      </div>
    </>
  );
}

function PassList({ title, items, empty }: { title: string; items: PassRow[]; empty: string }) {
  return (
    <div className="card">
      <div className="card-head"><h2 style={{ fontSize: 17 }}>{title}</h2></div>
      {items.length ? items.map((r) => (
        <div className="why-row" key={`${r.symbol}-${r.at}`}>
          <span><b className="sym">{r.symbol}</b> <span className="small">{r.grp === "ai_skip" ? "AI said skip" : r.grp === "blocked" ? "AI said buy, score bar blocked" : (r.why ?? LABEL[r.grp])}</span></span>
          <span className={`num ${tone(r.ret)}`}>{pct(r.ret)}{r.result === "target" ? " · hit target" : r.result === "stop" ? " · hit stop" : ""}</span>
        </div>
      )) : <div className="empty">{empty}</div>}
    </div>
  );
}
