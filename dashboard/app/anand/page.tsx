import { NumberTicker } from "@/components/NumberTicker";
import { ReturnChart } from "@/components/ReturnChart";
import { Shell } from "@/components/Shell";
import { Spark } from "@/components/Spark";
import { portfolio, trades, tradeStats } from "@/lib/data";
import { EXIT_LABEL, day, pct, signedMoney, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";
export const metadata = { title: "Summary · Anchorline" };

function headline(ret: number, spy: number | null, completed: number) {
  const dir = ret > 0.005 ? `up ${pct(ret).slice(1)}` : ret < -0.005 ? `down ${pct(ret).slice(1)}` : "flat";
  const vs = spy === null ? "" : Math.abs(ret - spy) < 0.05 ? ", in line with the S&P 500" : ret > spy ? ", ahead of the S&P 500" : ", behind the S&P 500";
  return `The portfolio is ${dir} since the system started${vs}. ${completed} of 20 trades completed.`;
}

export default async function Anand() {
  const [p, all] = await Promise.all([portfolio(), trades()]);
  const st = tradeStats(all);
  const latest = all.slice(0, 5);
  return (
    <Shell active="anand" updated={p.updated}>
      <section className="lead">
        <div className="card rise">
          <div className="card-head"><span className="k">Summary for Mr Anand</span><span className="small">{signedMoney(p.equity - p.start)}</span></div>
          <div className="hero-num"><NumberTicker value={p.equity} /></div>
          <p className="serif" style={{ fontSize: 18, lineHeight: 1.45, margin: "14px 0 0", color: "var(--ink-2)" }}>
            {headline(p.ret, p.spyRet, st.completed)}
          </p>
          <div className="spark"><Spark points={p.points} /></div>
        </div>
        <div className="card rise" style={{ ["--d" as string]: 1 }}>
          <div className="card-head"><h2>Latest trades</h2><span className="k">Newest first</span></div>
          <div className="feed">
            {latest.length ? latest.map((t) => (
              <div className="feed-item" key={t.id} style={{ gridTemplateColumns: "54px 1fr auto" }}>
                <span className="sym">{t.symbol}</span>
                <span className="why">{t.status === "closed" ? `${EXIT_LABEL[t.exit_reason ?? ""] ?? "Closed"} · ${day(t.exit_time)}` : `Holding since ${day(t.entry_time)}`}</span>
                <span className={tone(t.return_pct)}>{t.status === "closed" ? pct(t.return_pct) : "Open"}</span>
              </div>
            )) : <div className="small" style={{ padding: "18px 0" }}>No trades yet. Each one appears here with its result.</div>}
          </div>
        </div>
      </section>

      <section className="tiles rise" style={{ ["--d" as string]: 2 }}>
        <div className="tile"><div className="k">Return</div><div className={`v ${tone(p.ret)}`}>{pct(p.ret)}</div></div>
        <div className="tile"><div className="k">S&amp;P 500</div><div className="v">{pct(p.spyRet)}</div></div>
        <div className="tile"><div className="k">Made on completed trades</div><div className={`v ${tone(st.realized)}`}>{st.completed ? signedMoney(st.realized) : "—"}</div></div>
        <div className="tile"><div className="k">Best trade</div><div className="v">{st.best ? <>{st.best.symbol}<small className={tone(st.best.return_pct)}>{pct(st.best.return_pct)}</small></> : "—"}</div></div>
      </section>

      <section className="card section rise" style={{ ["--d" as string]: 3 }}>
        <div className="section-head"><h2>Return since start</h2></div>
        <ReturnChart points={p.points} />
      </section>
    </Shell>
  );
}
