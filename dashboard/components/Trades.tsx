import type { Trade } from "@/lib/data";
import { EXIT_LABEL, SOURCE_LABEL, dateOnly, day, host, money, pct, tone } from "@/lib/fmt";

function Status({ t }: { t: Trade }) {
  if (t.status === "closed") {
    return <span className={`chip ${tone(t.return_pct)}`}>{EXIT_LABEL[t.exit_reason ?? ""] ?? "Closed"}</span>;
  }
  if (t.status === "pending") return <span className="chip amber">Order placed</span>;
  return <span className="chip">Open · sells by {dateOnly(t.exit_deadline)}</span>;
}

const COLS = "84px 1fr 120px 110px 24px";

export function TradeList({ trades, detailed = true }: { trades: Trade[]; detailed?: boolean }) {
  if (!trades.length) return <div className="rows"><div className="empty">No trades yet. Every trade will appear here with its reason and news.</div></div>;
  return (
    <div className="rows trades">
      <div className="row head" style={{ gridTemplateColumns: COLS }}>
        <span>Stock</span>
        <span>Status</span>
        <span className="num hide-sm">Opened</span>
        <span className="num">Result</span>
        <span />
      </div>
      {trades.map((t) => (
        <details className="trade" key={t.id}>
          <summary className="row" style={{ gridTemplateColumns: COLS }}>
            <span className="sym">{t.symbol}</span>
            <span><Status t={t} /></span>
            <span className="num small hide-sm">{day(t.entry_time)}</span>
            <span className={`num ${tone(t.return_pct)}`}>{t.status === "closed" ? pct(t.return_pct) : "—"}</span>
            <span className="chev" aria-hidden>›</span>
          </summary>
          <div className="trade-body">
            <div>
              <div className="eyebrow" style={{ marginBottom: 8 }}>Why it was bought</div>
              <p className="reason" style={{ margin: 0 }}>{t.reason}</p>
              <div className="links">
                {t.news_urls.map((u) => (
                  <a key={u} href={u} target="_blank" rel="noreferrer">{host(u)} ↗</a>
                ))}
              </div>
            </div>
            {detailed && (
              <dl className="kv">
                <dt>Shares</dt><dd>{t.qty}</dd>
                <dt>Bought at</dt><dd>{t.entry_price ? money(t.entry_price, 2) : "—"}</dd>
                <dt>Sold at</dt><dd>{t.exit_price ? money(t.exit_price, 2) : "—"}</dd>
                <dt>Profit / loss</dt><dd className={tone(t.pnl)}>{t.pnl !== null ? money(t.pnl) : "—"}</dd>
                <dt>S&amp;P 500 same period</dt><dd>{pct(t.spy_return_pct)}</dd>
                <dt>Target / stop</dt><dd>{t.take_profit ? `${money(t.take_profit, 2)} / ${money(t.stop_loss ?? 0, 2)}` : "—"}</dd>
                <dt>Source</dt><dd>{SOURCE_LABEL[t.source_key ?? ""] ?? t.source_key ?? "—"}</dd>
                <dt>AI confidence · score</dt><dd>{t.confidence?.toFixed(2) ?? "—"} · {t.score?.toFixed(2) ?? "—"}</dd>
                <dt>Rules version</dt><dd>v{t.rules_version ?? "—"}</dd>
              </dl>
            )}
          </div>
        </details>
      ))}
    </div>
  );
}
