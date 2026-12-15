// Local design preview only (DEMO=1). Never used in production; every page shows a "Demo data" banner.
import type { BrokerOrder, FeedItem, Point, Position, Trade } from "./data";

export const DEMO = process.env.DEMO === "1";

function series(): Point[] {
  const out: Point[] = [];
  let p = 0;
  let s = 0;
  const start = Date.UTC(2026, 11, 14, 14, 45);
  for (let d = 0; d < 5; d++) {
    for (let k = 0; k < 26; k++) {
      p += Math.sin(d * 26 + k) * 0.06 + 0.012;
      s += Math.cos(d * 13 + k * 0.7) * 0.045 + 0.004;
      out.push({ t: new Date(start + (d + (d >= 5 ? 2 : 0)) * 864e5 + k * 15 * 6e4).toISOString(), p, s });
    }
  }
  return out;
}

export function demoPortfolio() {
  const points = series();
  const last = points[points.length - 1];
  const positions: Position[] = [
    { symbol: "WM", qty: 31, market_value: 7480, avg_entry_price: 239.1, current_price: 241.3, unrealized_pl: 68, unrealized_plpc: 0.0092 },
    { symbol: "NKE", qty: 98, market_value: 6950, avg_entry_price: 72.4, current_price: 70.9, unrealized_pl: -147, unrealized_plpc: -0.0207 },
  ];
  return {
    start: 100000, startDate: "2026-12-14", equity: 100000 * (1 + last.p / 100), cash: 100000 * 0.71, positions,
    points, ret: last.p, spyRet: last.s, updated: new Date().toISOString(),
  };
}

const t = (o: Partial<Trade>): Trade => ({
  id: 0, symbol: "", qty: 0, status: "closed", entry_time: null, entry_price: null, exit_time: null, exit_price: null,
  exit_reason: null, exit_deadline: null, pnl: null, return_pct: null, spy_return_pct: null, reason: "", news_urls: [],
  source_key: "benzinga", confidence: 0.7, score: 0.52, rules_version: 1, take_profit: null, stop_loss: null, ...o,
});

export function demoTrades(): Trade[] {
  return [
    t({ id: 6, symbol: "WM", status: "open", entry_time: "2026-12-17T14:40:00Z", entry_price: 239.1, qty: 31, exit_deadline: "2026-12-21",
      reason: "Waste Management announced a 9.3% dividend increase and a new $3 billion buyback. A capital return this large signals confidence in cash flow and tends to lift the stock over the following days. The main risk is a broad market sell-off.",
      news_urls: ["https://www.benzinga.com/news/demo"], take_profit: 253.45, stop_loss: 229.54 }),
    t({ id: 5, symbol: "NKE", status: "open", entry_time: "2026-12-17T15:10:00Z", entry_price: 72.4, qty: 98, exit_deadline: "2026-12-21",
      reason: "Nike raised its full-year guidance after stronger holiday orders in North America. Guidance raises often keep a stock moving for several days as analysts update models. Risk: China weakness noted in the same release.",
      news_urls: ["https://www.sec.gov/demo", "https://www.prnewswire.com/demo"], source_key: "sec_8k" }),
    t({ id: 4, symbol: "AVGO", entry_time: "2026-12-15T14:50:00Z", exit_time: "2026-12-16T18:20:00Z", entry_price: 401.2, exit_price: 425.3, qty: 19,
      pnl: 458, return_pct: 6.0, spy_return_pct: 0.4, exit_reason: "take_profit",
      reason: "Broadcom beat earnings expectations and guided AI revenue above estimates. The size of the beat makes further upward revisions likely.", news_urls: ["https://www.benzinga.com/news/demo2"] }),
    t({ id: 3, symbol: "LULU", entry_time: "2026-12-14T15:05:00Z", exit_time: "2026-12-16T20:30:00Z", entry_price: 180.0, exit_price: 176.1, qty: 44,
      pnl: -172, return_pct: -2.17, spy_return_pct: 0.6, exit_reason: "time_limit",
      reason: "Lululemon announced a $1 billion buyback. Buybacks support the price, but the company's growth concerns remain.", news_urls: ["https://www.prnewswire.com/demo2"], source_key: "prnewswire" }),
    t({ id: 2, symbol: "ADBE", entry_time: "2026-12-14T14:45:00Z", exit_time: "2026-12-15T16:00:00Z", entry_price: 520.0, exit_price: 499.2, qty: 14,
      pnl: -291, return_pct: -4.0, spy_return_pct: 0.2, exit_reason: "stop_loss",
      reason: "Adobe reported record revenue and raised its outlook. Positive, but the stock had already priced in much of it.", news_urls: ["https://www.benzinga.com/news/demo3"] }),
  ];
}

export const demoSkipped = [
  { id: 1, created_at: "2026-12-17T15:00:00Z", symbol: "JNJ", skip_reason: "Phase 1 data for a niche drug is unlikely to move a company this large.", primary_url: "https://www.benzinga.com/x" },
  { id: 2, created_at: "2026-12-17T15:00:00Z", symbol: "AAPG", skip_reason: "Early-stage trial results; the score of 0.25 is below the bar of 0.45.", primary_url: "https://www.benzinga.com/y" },
  { id: 3, created_at: "2026-12-17T15:00:00Z", symbol: "CIIT", skip_reason: "News is not clearly positive (long-only pilot).", primary_url: "https://www.benzinga.com/z" },
];

export const demoFeed: FeedItem[] = [
  { id: 1, at: "2026-12-17T14:32:00Z", symbol: "WM", why: "Dividend up 9.3% and a new $3B buyback", title: "", url: "https://www.benzinga.com/x", verdict: "Bought" },
  { id: 2, at: "2026-12-17T14:05:00Z", symbol: "NKE", why: "Raised full-year guidance on holiday orders", title: "", url: "https://www.sec.gov/x", verdict: "Bought" },
  { id: 3, at: "2026-12-17T13:50:00Z", symbol: "JNJ", why: "Phase 1 data for a niche drug", title: "", url: "https://www.benzinga.com/y", verdict: "Passed" },
  { id: 4, at: "2026-12-17T13:20:00Z", symbol: "NIVF", why: "Registered direct offering, dilution", title: "", url: "https://www.benzinga.com/z", verdict: "Negative" },
  { id: 5, at: "2026-12-17T12:58:00Z", symbol: "CIIT", why: "Partnership terms not disclosed", title: "", url: "https://www.benzinga.com/w", verdict: "Unclear" },
];

const o = (x: Partial<BrokerOrder>): BrokerOrder => ({ id: Math.random().toString(36).slice(2), parent: null, symbol: "", side: "buy", type: "market",
  order_class: "bracket", qty: 0, filled_qty: 0, limit_price: null, stop_price: null, filled_avg_price: null, status: "filled",
  submitted_at: "2026-12-17T14:40:00Z", filled_at: "2026-12-17T14:40:01Z", ...x });
export const demoOrders: BrokerOrder[] = [
  o({ id: "a", symbol: "WM", qty: 31, filled_qty: 31, filled_avg_price: 239.1 }),
  o({ parent: "a", symbol: "WM", side: "sell", type: "limit", qty: 31, limit_price: 253.45, status: "new", filled_at: null }),
  o({ parent: "a", symbol: "WM", side: "sell", type: "stop", qty: 31, stop_price: 229.54, status: "held", filled_at: null }),
  o({ id: "b", symbol: "AVGO", qty: 19, filled_qty: 19, filled_avg_price: 401.2, submitted_at: "2026-12-15T14:50:00Z", filled_at: "2026-12-15T14:50:01Z" }),
  o({ parent: "b", symbol: "AVGO", side: "sell", type: "limit", qty: 19, filled_qty: 19, limit_price: 425.27, filled_avg_price: 425.3, submitted_at: "2026-12-15T14:50:00Z", filled_at: "2026-12-16T18:20:00Z" }),
  o({ parent: "b", symbol: "AVGO", side: "sell", type: "stop", qty: 19, stop_price: 385.15, status: "canceled", submitted_at: "2026-12-15T14:50:00Z", filled_at: null }),
];
