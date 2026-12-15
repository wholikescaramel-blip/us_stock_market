import Link from "next/link";
import { Shell } from "@/components/Shell";
import { portfolio } from "@/lib/data";
import { money, pct, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";

const DOORS = [
  { href: "/karthik", who: "Karthik", role: "Investment head", line: "Every trade, its reason, the inbox and the daily cost." },
  { href: "/family/krishnan", who: "Families", role: "Client view", line: "One family's share of the portfolio." },
  { href: "/anand", who: "Mr Anand", role: "Owner", line: "How the portfolio is doing, at a glance." },
];

export default async function Home() {
  const p = await portfolio();
  return (
    <Shell updated={p.updated}>
      <section className="rise">
        <div className="eyebrow">News-driven pilot · paper portfolio</div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 18, flexWrap: "wrap", marginTop: 14 }}>
          <h1 className="hero-num">{money(p.equity)}</h1>
          <span className={`delta ${tone(p.ret)}`}>{pct(p.ret)} since start</span>
        </div>
      </section>
      <section className="doors">
        {DOORS.map((d, i) => (
          <Link key={d.href} href={d.href} className="door rise" style={{ ["--d" as string]: i + 2 }}>
            <div>
              <div className="eyebrow">{d.role}</div>
              <div className="who" style={{ marginTop: 10 }}>{d.who}</div>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "end", gap: 12 }}>
              <span className="sub" style={{ fontSize: 14 }}>{d.line}</span>
              <span className="arrow" aria-hidden>→</span>
            </div>
          </Link>
        ))}
      </section>
    </Shell>
  );
}
