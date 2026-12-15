import { notFound } from "next/navigation";
import { FamilyPicker } from "@/components/FamilyPicker";
import { NumberTicker } from "@/components/NumberTicker";
import { ReturnChart } from "@/components/ReturnChart";
import { Shell } from "@/components/Shell";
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
      <section className="rise" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap", marginBottom: 28 }}>
        <div>
          <div className="eyebrow">Family view</div>
          <h1 className="serif" style={{ fontSize: 40, marginTop: 6 }}>{fam.name}</h1>
        </div>
        <FamilyPicker families={fams} current={slug} />
      </section>

      <section className="hero">
        <div className="rise" style={{ ["--d" as string]: 1 }}>
          <div className="eyebrow">Your share of the portfolio</div>
          <div className="hero-num" style={{ marginTop: 12 }}><NumberTicker value={value} /></div>
          <div className="delta">
            <span className={tone(gain)}>{signedMoney(gain)}</span>
            <span className={`small ${tone(p.ret)}`}>({pct(p.ret)})</span>
            <span className="small">since the pilot began</span>
          </div>
        </div>
        <div className="hero-side rise" style={{ ["--d" as string]: 2 }}>
          <div className="stat"><div className="eyebrow">Your stake</div><div className="v">{fam.share}%</div></div>
          <div className="stat"><div className="eyebrow">Started with</div><div className="v">{money(p.start * share)}</div></div>
          <div className="stat"><div className="eyebrow">Held in cash</div><div className="v">{money(p.cash * share)}</div></div>
          <div className="stat"><div className="eyebrow">Trades completed</div><div className="v">{st.completed}</div></div>
        </div>
      </section>

      <section className="card rise" style={{ ["--d" as string]: 3 }}>
        <div className="section-head"><h2>How your share has moved</h2></div>
        <ReturnChart points={p.points} benchmark={false} label="Your share" height={240} />
      </section>

      <section className="section grid-2">
        <div>
          <div className="section-head"><h2>What your share holds</h2></div>
          <div className="rows">
            {p.positions.length ? p.positions.map((x) => (
              <div className="row" key={x.symbol} style={{ gridTemplateColumns: "84px 1fr 1fr" }}>
                <span className="sym">{x.symbol}</span>
                <span className="num">{money(x.market_value * share)}</span>
                <span className={`num ${tone(x.unrealized_plpc)}`}>{pct(x.unrealized_plpc * 100)}</span>
              </div>
            )) : <div className="empty">All in cash right now.</div>}
          </div>
        </div>
        <div>
          <div className="section-head"><h2>Recent results</h2></div>
          <div className="rows">
            {recent.length ? recent.map((t) => (
              <div className="row" key={t.id} style={{ gridTemplateColumns: "84px 1fr 90px" }}>
                <span className="sym">{t.symbol}</span>
                <span className="small">{EXIT_LABEL[t.exit_reason ?? ""] ?? "Closed"} · {day(t.exit_time)}</span>
                <span className={`num ${tone(t.return_pct)}`}>{pct(t.return_pct)}</span>
              </div>
            )) : <div className="empty">No completed trades yet.</div>}
          </div>
        </div>
      </section>
      <p className="small" style={{ marginTop: 20 }}>
        Your share is {fam.share}% of one pooled portfolio, so it moves exactly with the portfolio.
      </p>
    </Shell>
  );
}
