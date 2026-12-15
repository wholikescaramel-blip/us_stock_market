import Link from "next/link";
import { notFound } from "next/navigation";
import { NumberTicker } from "@/components/NumberTicker";
import { ReturnChart } from "@/components/ReturnChart";
import { Shell } from "@/components/Shell";
import { Spark } from "@/components/Spark";
import { families, portfolio, trades, tradeStats } from "@/lib/data";
import { EXIT_LABEL, day, money, pct, signedMoney, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";

export default async function Family({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const [fams, p, all] = await Promise.all([families(), portfolio(), trades()]);
  const fam = fams.find((f) => f.slug === slug);
  if (!fam) notFound();
  const share = fam.share / 100;
  const value = p.equity * share;
  const gain = (p.equity - p.start) * share;
  const st = tradeStats(all);
  const recent = all.filter((t) => t.status === "closed").slice(0, 6);

  return (
    <Shell active="family" updated={p.updated}>
      <section className="rise" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap", marginBottom: 18 }}>
        <div>
          <Link href="/family" className="view-tag">← All families</Link>
          <h1 className="serif" style={{ fontSize: 30, marginTop: 2 }}>{fam.name}</h1>
        </div>
        <span className="chip">Family view · {fam.share}% of the portfolio</span>
      </section>

      <section className="lead">
        <div className="card rise" style={{ ["--d" as string]: 1 }}>
          <div className="card-head"><span className="k">Your share of the portfolio</span><span className="small">{fam.share}% stake</span></div>
          <div className="hero-num"><NumberTicker value={value} /></div>
          <div className="delta">
            <span className={tone(gain)}>{signedMoney(gain)}</span>
            <span className="small">{pct(p.ret)} since the system started</span>
          </div>
          <div className="spark"><Spark points={p.points} benchmark={false} /></div>
        </div>
        <div className="card rise" style={{ ["--d" as string]: 2 }}>
          <div className="card-head"><h2>What your share holds</h2><span className="k">Right now</span></div>
          <div className="feed">
            {p.positions.length ? p.positions.map((x) => (
              <div className="feed-item" key={x.symbol} style={{ gridTemplateColumns: "54px 1fr auto" }}>
                <span className="sym">{x.symbol}</span>
                <span className="why">{money(x.market_value * share)}</span>
                <span className={tone(x.unrealized_plpc)}>{pct(x.unrealized_plpc * 100)}</span>
              </div>
            )) : null}
            <div className="feed-item" style={{ gridTemplateColumns: "54px 1fr auto" }}>
              <span className="sym" style={{ fontWeight: 500 }}>Cash</span>
              <span className="why">{money(p.cash * share)}</span>
              <span className="small">{((p.cash / p.equity) * 100).toFixed(0)}%</span>
            </div>
          </div>
        </div>
      </section>

      <section className="tiles rise" style={{ ["--d" as string]: 3 }}>
        <div className="tile"><div className="k">Started with</div><div className="v">{money(p.start * share)}</div></div>
        <div className="tile"><div className="k">Trades completed</div><div className="v">{st.completed}</div></div>
        <div className="tile"><div className="k">Winning trades</div><div className="v">{st.winRate === null ? "—" : `${st.winRate.toFixed(0)}%`}</div></div>
        <div className="tile"><div className="k">S&amp;P 500, same period</div><div className="v">{pct(p.spyRet)}</div></div>
      </section>

      <section className="section grid-2">
        <div className="card">
          <div className="section-head"><h2>How your share has moved</h2></div>
          <ReturnChart points={p.points} benchmark={false} label="Your share" height={220} />
        </div>
        <div>
          <div className="section-head" style={{ marginTop: 4 }}><h2>Recent results</h2></div>
          <div className="rows">
            {recent.length ? recent.map((t) => (
              <div className="row" key={t.id} style={{ gridTemplateColumns: "64px 1fr 80px" }}>
                <span className="sym">{t.symbol}</span>
                <span className="small">{EXIT_LABEL[t.exit_reason ?? ""] ?? "Closed"} · {day(t.exit_time)}</span>
                <span className={`num ${tone(t.return_pct)}`}>{pct(t.return_pct)}</span>
              </div>
            )) : <div className="empty">No completed trades yet.</div>}
          </div>
          <p className="small" style={{ marginTop: 12 }}>Your share is {fam.share}% of one pooled portfolio, so it moves with the portfolio.</p>
        </div>
      </section>
    </Shell>
  );
}
