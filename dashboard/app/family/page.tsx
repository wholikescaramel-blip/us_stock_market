import Link from "next/link";
import { Shell } from "@/components/Shell";
import { families, portfolio } from "@/lib/data";
import { money, pct, signedMoney, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";

const COLS = "1fr 90px 140px 120px 24px";

export default async function Families() {
  const [fams, p] = await Promise.all([families(), portfolio()]);
  const total = fams.reduce((s, f) => s + f.share, 0);
  return (
    <Shell active="family" updated={p.updated}>
      <section className="rise" style={{ display: "flex", justifyContent: "space-between", alignItems: "end", gap: 16, flexWrap: "wrap", marginBottom: 18 }}>
        <div>
          <span className="view-tag">Client view</span>
          <h1 className="serif" style={{ fontSize: 30, marginTop: 2 }}>The {fams.length} families</h1>
        </div>
        <span className="chip" style={{ whiteSpace: "normal" }}>Each family sees its own share · {pct(p.ret)} since the system started</span>
      </section>

      <section className="tiles tiles-4 rise" style={{ ["--d" as string]: 1, margin: "0 0 16px" }}>
        <div className="tile"><div className="k">Families</div><div className="v">{fams.length}</div></div>
        <div className="tile"><div className="k">Pooled portfolio</div><div className="v">{money(p.equity)}</div></div>
        <div className="tile"><div className="k">Shares add up to</div><div className="v">{total}%</div></div>
        <div className="tile"><div className="k">Return so far</div><div className={`v ${tone(p.ret)}`}>{pct(p.ret)}</div></div>
      </section>

      <section className="rise" style={{ ["--d" as string]: 2 }}>
        <div className="rows">
          <div className="row head" style={{ gridTemplateColumns: COLS }}>
            <span>Family</span><span className="num">Stake</span><span className="num">Value now</span><span className="num hide-sm">Since start</span><span />
          </div>
          {fams.map((fm) => (
            <Link key={fm.slug} href={`/family/${fm.slug}`} className="row fam-row" style={{ gridTemplateColumns: COLS }}>
              <span>{fm.name}</span>
              <span className="num">{fm.share}%</span>
              <span className="num">{money((p.equity * fm.share) / 100)}</span>
              <span className={`num hide-sm ${tone(p.ret)}`}>{signedMoney(((p.equity - p.start) * fm.share) / 100)}</span>
              <span className="chev" aria-hidden>›</span>
            </Link>
          ))}
        </div>
        <p className="small" style={{ marginTop: 12 }}>Every family owns a fixed slice of one pooled portfolio, so each share moves with it. Open a family to see its own view.</p>
      </section>
    </Shell>
  );
}
