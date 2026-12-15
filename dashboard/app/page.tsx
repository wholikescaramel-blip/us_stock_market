import Link from "next/link";
import { Feed } from "@/components/Feed";
import { Shell } from "@/components/Shell";
import { Spark } from "@/components/Spark";
import { families, newsFeed, portfolio, trades, tradeStats } from "@/lib/data";
import { money, pct, signedMoney, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";

export default async function Home() {
  const [p, all, feed, fams] = await Promise.all([portfolio(), trades(), newsFeed(5), families()]);
  const st = tradeStats(all);
  const doors = [
    { href: "/karthik", who: "Karthik", role: "Investment head", stat: `${st.completed} of 20 trades`, line: "Every trade, its reason, the inbox and the daily cost." },
    { href: `/family/${fams[0]?.slug ?? "krishnan"}`, who: "Families", role: "Client view", stat: `${fams.length} families`, line: "One family's share of the portfolio." },
    { href: "/anand", who: "Mr Anand", role: "Owner", stat: `${pct(p.ret)} since start`, line: "How the portfolio is doing, at a glance." },
  ];
  return (
    <Shell updated={p.updated}>
      <section className="lead">
        <div className="card rise">
          <div className="card-head"><span className="k">News-driven pilot · paper portfolio</span><span className="small">S&amp;P 500 {pct(p.spyRet)}</span></div>
          <div className="hero-num">{money(p.equity)}</div>
          <div className="delta">
            <span className={tone(p.ret)}>{pct(p.ret)}</span>
            <span className="small">{signedMoney(p.equity - p.start)} since start</span>
          </div>
          <div className="spark"><Spark points={p.points} /></div>
        </div>
        <div className="card rise" style={{ ["--d" as string]: 1 }}>
          <div className="card-head"><h2>Latest news</h2><span className="k">Screened by AI</span></div>
          <Feed items={feed} />
        </div>
      </section>
      <section className="doors" style={{ marginTop: 16 }}>
        {doors.map((d, i) => (
          <Link key={d.who} href={d.href} className="door rise" style={{ ["--d" as string]: i + 2, minHeight: 190 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start" }}>
              <div>
                <div className="eyebrow">{d.role}</div>
                <div className="who" style={{ marginTop: 8 }}>{d.who}</div>
              </div>
              <span className="chip">{d.stat}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "end", gap: 12 }}>
              <span className="sub" style={{ fontSize: 13.5 }}>{d.line}</span>
              <span className="arrow" aria-hidden>→</span>
            </div>
          </Link>
        ))}
      </section>
    </Shell>
  );
}
