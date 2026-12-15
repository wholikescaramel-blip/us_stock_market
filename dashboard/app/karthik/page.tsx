import { NumberTicker } from "@/components/NumberTicker";
import { ReturnChart } from "@/components/ReturnChart";
import { Shell } from "@/components/Shell";
import { TradeList } from "@/components/Trades";
import { Feed } from "@/components/Feed";
import { Spark } from "@/components/Spark";
import { Orders } from "@/components/Orders";
import Link from "next/link";
import { brokerOrders, costs, decisions, families, health, inbox, newsFeed, portfolio, rules, sources, trades, tradeStats } from "@/lib/data";
import { SOURCE_LABEL, dateOnly, day, host, money, pct, signedMoney, time, tone } from "@/lib/fmt";

export const dynamic = "force-dynamic";
export const metadata = { title: "Karthik · Anchorline" };

const RULE_LABELS: [string, string, (v: unknown) => string][] = [
  ["trading_enabled", "New trades", (v) => (v ? "On" : "Paused")],
  ["hard_cap_pct", "Cap per stock", (v) => `${Number(v) * 100}%`],
  ["max_position_pct", "Size per new position", (v) => `up to ${Number(v) * 100}%`],
  ["min_cash_pct", "Cash always kept", (v) => `${Number(v) * 100}%`],
  ["max_hold_days", "Holding limit", (v) => `${v} trading days`],
  ["stop_loss_pct", "Stop-loss / target", (v) => `−${Number(v) * 100}%`],
  ["max_new_trades_per_day", "New trades per day", (v) => `max ${v}`],
  ["pilot_end_date", "End date (set by email)", (v) => dateOnly(String(v))],
];

const ACTION: Record<string, string> = {
  apply: "Applied", ask_identity: "Asked: is this Karthik?", confirm: "Applied after confirmation",
  decline_not_karthik: "Declined: not Karthik", decline_trade: "Declined: no news behind it",
  security: "Flagged", answer: "Answered", log_only: "Logged", drop_pending: "Dropped",
};

export default async function Karthik() {
  const [p, all, skipped, src, r, mails, cost, hl, feed, orders, fams] = await Promise.all([
    portfolio(), trades(), decisions(), sources(), rules(), inbox(), costs(), health(), newsFeed(6), brokerOrders(), families(),
  ]);
  const todayET = new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });
  const today = cost.find((c) => c.d === todayET);
  const st = tradeStats(all);
  const cur = (r.current?.rules ?? {}) as Record<string, unknown>;

  return (
    <Shell active="karthik" updated={p.updated}>
      <section className="lead">
        <div className="card rise">
          <div className="card-head"><span className="k">Portfolio value</span><span className="small">S&amp;P 500 {pct(p.spyRet)}</span></div>
          <div className="hero-num"><NumberTicker value={p.equity} /></div>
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

      <section className="tiles rise" style={{ ["--d" as string]: 2 }}>
        <div className="tile"><div className="k">Completed trades</div><div className="v">{st.completed}<small>of 20</small></div></div>
        <div className="tile"><div className="k">Open positions</div><div className="v">{p.positions.length}<small>max 10</small></div></div>
        <div className="tile"><div className="k">Cash</div><div className="v">{((p.cash / p.equity) * 100).toFixed(0)}%<small>{money(p.cash)}</small></div></div>
        <div className="tile">
          <div className="k">Running cost today</div>
          <div className="v">$0.00<small>{today ? `≈ $${Number(today.usd).toFixed(3)} at paid rates` : "free tiers"}</small></div>
        </div>
      </section>

      <section className="card section rise" style={{ ["--d" as string]: 3 }}>
        <div className="section-head"><h2>Return since start</h2></div>
        <ReturnChart points={p.points} />
      </section>

      <section className="section">
        <div className="section-head"><h2>Open positions</h2><span className="small">Each has a stop-loss and profit target at the broker</span></div>
        <div className="rows">
          <div className="row head" style={{ gridTemplateColumns: "84px 1fr 1fr 1fr 1fr" }}>
            <span>Stock</span><span className="num">Shares</span><span className="num hide-sm">Value</span><span className="num">Weight</span><span className="num">So far</span>
          </div>
          {p.positions.length ? p.positions.map((x) => (
            <div className="row" key={x.symbol} style={{ gridTemplateColumns: "84px 1fr 1fr 1fr 1fr" }}>
              <span className="sym">{x.symbol}</span>
              <span className="num">{x.qty}</span>
              <span className="num hide-sm">{money(x.market_value)}</span>
              <span className="num">{((x.market_value / p.equity) * 100).toFixed(1)}%</span>
              <span className={`num ${tone(x.unrealized_plpc)}`}>{pct(x.unrealized_plpc * 100)}</span>
            </div>
          )) : <div className="empty">No open positions.</div>}
        </div>
      </section>

      <section className="section">
        <div className="section-head"><h2>Orders at the broker</h2><span className="small">Mirrors the Alpaca paper account</span></div>
        <Orders orders={orders.slice(0, 30)} />
      </section>

      <section className="section">
        <div className="section-head"><h2>Every trade</h2><span className="small">Open a row for the reason and the news behind it</span></div>
        <TradeList trades={all} />
      </section>

      <section className="section">
        <div className="section-head"><h2>Looked at, not traded</h2><span className="small">A trade without a good reason is worse than none</span></div>
        <div className="rows">
          {skipped.length ? skipped.slice(0, 12).map((d) => (
            <div className="row" key={d.id} style={{ gridTemplateColumns: "84px 1fr 120px" }}>
              <span className="sym">{d.symbol}</span>
              <span className="sub" style={{ fontSize: 14 }}>{d.skip_reason}</span>
              <span className="num small">{d.primary_url ? <a href={d.primary_url} target="_blank" rel="noreferrer">{host(d.primary_url)} ↗</a> : day(d.created_at)}</span>
            </div>
          )) : <div className="empty">Nothing yet.</div>}
        </div>
      </section>

      <section className="section grid-2">
        <div>
          <div className="section-head"><h2>Source trust</h2><span className="small">Learns from every closed trade</span></div>
          <div className="card" style={{ display: "grid", gap: 18 }}>
            {src.map((s) => (
              <div key={s.key}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 7, fontSize: 14 }}>
                  <span>{SOURCE_LABEL[s.key] ?? s.name}</span>
                  <span className="small">{Number(s.wins)} right · {Number(s.losses)} wrong · <b style={{ color: "var(--ink)", fontWeight: 500 }}>{Number(s.trust).toFixed(2)}</b></span>
                </div>
                <div className="bar"><i style={{ width: `${Number(s.trust) * 100}%` }} /></div>
              </div>
            ))}
          </div>
        </div>
        <div>
          <div className="section-head"><h2>Rules in force</h2><span className="small">v{r.current?.version ?? 1}</span></div>
          <div className="card">
            <dl className="kv" style={{ fontSize: 14, gap: "9px 16px" }}>
              {RULE_LABELS.filter(([k]) => k !== "pilot_end_date" || cur[k]).map(([k, label, f]) => (
                <div key={k} style={{ display: "contents" }}><dt>{label}</dt><dd>{k === "stop_loss_pct" ? `${f(cur[k])} / +${Number(cur.take_profit_pct) * 100}%` : f(cur[k])}</dd></div>
              ))}
              {(cur.extra_instructions as string[] | undefined)?.map((x) => (
                <div key={x} style={{ display: "contents" }}><dt>Condition</dt><dd>{x}</dd></div>
              ))}
            </dl>
            {r.history.length > 0 && (
              <div style={{ marginTop: 18, borderTop: "1px solid var(--line-2)", paddingTop: 14, display: "grid", gap: 8 }}>
                {r.history.map((h) => (
                  <div key={h.version} className="small">
                    <b style={{ color: "var(--ink)", fontWeight: 500 }}>v{h.version}</b> · {time(h.created_at)} · {((h.changed as { lines?: string[] })?.lines ?? []).join("; ")}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-head"><h2>Families</h2><span className="small">Each family has its own view of its share</span></div>
        <div className="rows">
          <div className="row head" style={{ gridTemplateColumns: "1fr 80px 130px 110px 24px" }}>
            <span>Family</span><span className="num">Stake</span><span className="num">Value now</span><span className="num">Since start</span><span />
          </div>
          {fams.map((fm) => (
            <Link key={fm.slug} href={`/family/${fm.slug}`} className="row" style={{ gridTemplateColumns: "1fr 80px 130px 110px 24px" }}>
              <span>{fm.name}</span>
              <span className="num">{fm.share}%</span>
              <span className="num">{money((p.equity * fm.share) / 100)}</span>
              <span className={`num ${tone(p.ret)}`}>{signedMoney(((p.equity - p.start) * fm.share) / 100)}</span>
              <span className="chev" aria-hidden>›</span>
            </Link>
          ))}
        </div>
      </section>

      <section className="section">
        <div className="section-head"><h2>Inbox</h2><span className="small">Only mail from squad_1@ is read; replies go only there</span></div>
        <div className="rows">
          {mails.length ? mails.map((m) => (
            <div className="row" key={m.id} style={{ gridTemplateColumns: "1fr 190px 130px" }}>
              <span>
                <span style={{ display: "block" }}>{m.subject || "(no subject)"}</span>
                <span className="small">{m.summary}</span>
              </span>
              <span><span className={`chip ${m.action === "apply" || m.action === "confirm" ? "up" : m.action?.startsWith("decline") || m.action === "security" ? "down" : ""}`}>{ACTION[m.action ?? ""] ?? m.action ?? "Received"}</span></span>
              <span className="num small">{time(m.received_at)}</span>
            </div>
          )) : <div className="empty">No emails yet.</div>}
        </div>
      </section>

      <section className="section card">
        <div className="small" style={{ marginBottom: 10 }}>
          Last successful run {time(hl?.last_ok ?? null)} · {Number(hl?.runs ?? 0)} runs and {Number(hl?.fails ?? 0)} failures in the last 24 hours
        </div>
        <details className="fold">
          <summary>Running cost by day</summary>
          <div className="rows" style={{ borderRadius: 12 }}>
            <div className="row head" style={{ gridTemplateColumns: "1fr 1fr 1fr 1fr" }}>
              <span>Day (US)</span><span className="num">AI calls</span><span className="num">Actual</span><span className="num">At paid rates</span>
            </div>
            {cost.length ? cost.map((c) => (
              <div className="row" key={c.d} style={{ gridTemplateColumns: "1fr 1fr 1fr 1fr" }}>
                <span>{dateOnly(c.d)}</span>
                <span className="num">{Number(c.calls)}</span>
                <span className="num">$0.00</span>
                <span className="num">${Number(c.usd).toFixed(3)}</span>
              </div>
            )) : <div className="empty">No AI calls yet.</div>}
          </div>
        </details>
      </section>
    </Shell>
  );
}
