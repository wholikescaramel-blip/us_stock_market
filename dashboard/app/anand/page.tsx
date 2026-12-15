import { NumberTicker } from "@/components/NumberTicker";
import { ReturnChart } from "@/components/ReturnChart";
import { Shell } from "@/components/Shell";
import { portfolio, trades, tradeStats } from "@/lib/data";
import { pct, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";
export const metadata = { title: "Summary · Anchorline" };

function headline(ret: number, spy: number | null, completed: number) {
  const dir = ret > 0.005 ? `up ${pct(ret).slice(1)}` : ret < -0.005 ? `down ${pct(ret).slice(1)}` : "flat";
  const vs = spy === null ? "" : ret >= spy ? ", ahead of the S&P 500" : ", behind the S&P 500";
  return `The portfolio is ${dir} since the pilot began${vs}. ${completed} of 20 trades completed.`;
}

export default async function Anand() {
  const [p, all] = await Promise.all([portfolio(), trades()]);
  const st = tradeStats(all);
  return (
    <Shell active="anand" updated={p.updated}>
      <section className="rise" style={{ maxWidth: 760 }}>
        <div className="eyebrow">Summary for Mr Anand</div>
        <div className="hero-num" style={{ marginTop: 14 }}><NumberTicker value={p.equity} /></div>
        <p className="serif" style={{ fontSize: 26, lineHeight: 1.35, margin: "22px 0 0" }}>
          {headline(p.ret, p.spyRet, st.completed)}
        </p>
      </section>

      <section className="hero-side tiles-4 rise" style={{ margin: "40px 0 28px", ["--d" as string]: 1 }}>
        <div className="stat"><div className="eyebrow">Return</div><div className={`v ${tone(p.ret)}`}>{pct(p.ret)}</div></div>
        <div className="stat"><div className="eyebrow">S&amp;P 500</div><div className="v">{pct(p.spyRet)}</div></div>
        <div className="stat"><div className="eyebrow">Winning trades</div><div className="v">{st.winRate === null ? "—" : `${st.winRate.toFixed(0)}%`}</div></div>
        <div className="stat"><div className="eyebrow">Best trade</div><div className="v">{st.best ? <>{st.best.symbol} <span className={`small ${tone(st.best.return_pct)}`}>{pct(st.best.return_pct)}</span></> : "—"}</div></div>
      </section>

      <section className="card rise" style={{ ["--d" as string]: 2 }}>
        <ReturnChart points={p.points} />
      </section>
    </Shell>
  );
}
