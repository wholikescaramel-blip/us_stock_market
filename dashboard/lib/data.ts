import "server-only";
import { neon } from "@neondatabase/serverless";
import { DEMO, demoFeed, demoOrders, demoPortfolio, demoSkipped, demoTrades } from "./demo";

const sql = neon(process.env.DATABASE_URL ?? "");

const n = (v: unknown) => (v === null || v === undefined ? null : Number(v));

export type Point = { t: string; p: number; s: number | null };
export type Position = {
  symbol: string;
  qty: number;
  market_value: number;
  avg_entry_price: number;
  current_price: number;
  unrealized_pl: number;
  unrealized_plpc: number;
};

export type Trade = {
  id: number;
  symbol: string;
  qty: number;
  status: string;
  entry_time: string | null;
  entry_price: number | null;
  exit_time: string | null;
  exit_price: number | null;
  exit_reason: string | null;
  exit_deadline: string | null;
  pnl: number | null;
  return_pct: number | null;
  spy_return_pct: number | null;
  reason: string;
  news_urls: string[];
  source_key: string | null;
  confidence: number | null;
  score: number | null;
  rules_version: number | null;
  take_profit: number | null;
  stop_loss: number | null;
};

export async function portfolio() {
  if (DEMO) return demoPortfolio();
  const [kv, snaps] = await Promise.all([
    sql`select key, value from kv where key in ('start_equity', 'start_date')`,
    sql`select at, equity, cash, spy_price, positions from equity_snapshots order by at`,
  ]);
  const start = Number(kv.find((r) => r.key === "start_equity")?.value ?? 100000);
  const startDate = (kv.find((r) => r.key === "start_date")?.value as string) ?? null;
  const spy0 = n(snaps.find((r) => r.spy_price !== null)?.spy_price);
  let points: Point[] = snaps.map((r) => ({
    t: new Date(r.at).toISOString(),
    p: (Number(r.equity) / start - 1) * 100,
    s: spy0 && r.spy_price ? (Number(r.spy_price) / spy0 - 1) * 100 : null,
  }));
  if (points.length > 400) {
    const step = Math.ceil(points.length / 400);
    points = points.filter((_, i) => i % step === 0 || i === points.length - 1);
  }
  const last = snaps[snaps.length - 1];
  const equity = last ? Number(last.equity) : start;
  const cash = last ? Number(last.cash) : start;
  const positions: Position[] = ((last?.positions as { items?: Position[] })?.items ?? []).map((p) => ({
    ...p,
    qty: Number(p.qty),
    market_value: Number(p.market_value),
  }));
  const ret = (equity / start - 1) * 100;
  const spyRet = points.length ? points[points.length - 1].s : null;
  return { start, startDate, equity, cash, positions, points, ret, spyRet, updated: last?.at ?? null };
}

export async function trades(): Promise<Trade[]> {
  if (DEMO) return demoTrades();
  const rows = await sql`select * from trades where not dry_run and status in ('pending', 'open', 'closed')
    order by coalesce(entry_time, created_at) desc`;
  return rows.map((r) => ({
    id: r.id,
    symbol: r.symbol,
    qty: Number(r.qty),
    status: r.status,
    entry_time: r.entry_time,
    entry_price: n(r.entry_price),
    exit_time: r.exit_time,
    exit_price: n(r.exit_price),
    exit_reason: r.exit_reason,
    exit_deadline: r.exit_deadline,
    pnl: n(r.pnl),
    return_pct: n(r.return_pct),
    spy_return_pct: n(r.spy_return_pct),
    reason: r.reason,
    news_urls: r.news_urls ?? [],
    source_key: r.source_key,
    confidence: n(r.confidence),
    score: n(r.score),
    rules_version: r.rules_version,
    take_profit: n(r.take_profit),
    stop_loss: n(r.stop_loss),
  }));
}

export function tradeStats(all: Trade[]) {
  const closed = all.filter((t) => t.status === "closed");
  const wins = closed.filter((t) => (t.return_pct ?? 0) > 0);
  const best = [...closed].sort((a, b) => (b.return_pct ?? 0) - (a.return_pct ?? 0))[0] ?? null;
  const worst = [...closed].sort((a, b) => (a.return_pct ?? 0) - (b.return_pct ?? 0))[0] ?? null;
  const realized = closed.reduce((s, t) => s + (t.pnl ?? 0), 0);
  return {
    completed: closed.length,
    open: all.filter((t) => t.status === "open" || t.status === "pending").length,
    winRate: closed.length ? (wins.length / closed.length) * 100 : null,
    best,
    worst,
    realized,
  };
}

export async function decisions() {
  if (DEMO) return demoSkipped;
  return sql`select id, created_at, symbol, action, stage, skip_reason, reason, primary_url, source_key, score
    from decisions where not dry_run and action = 'skip' order by created_at desc limit 30`;
}

export async function sources() {
  return sql`select s.key, s.name, s.prior, s.trust,
      count(h.*) filter (where h.outcome = 'success') as wins,
      count(h.*) filter (where h.outcome = 'failure') as losses
    from sources s left join source_trust_history h on h.source_key = s.key
    group by s.key order by s.trust desc`;
}

export async function rules() {
  const [current, history] = await Promise.all([
    sql`select version, rules, created_at from rules order by version desc limit 1`,
    sql`select version, changed, note, created_at from rules where source = 'email' order by version desc limit 20`,
  ]);
  return { current: current[0] ?? null, history };
}

export async function inbox() {
  return sql`select id, subject, action, status, received_at,
      classification->>'speaker' as speaker, classification->>'summary' as summary
    from emails where direction = 'in' order by id desc limit 20`;
}

export async function costs() {
  return sql`select to_char((at at time zone 'America/New_York')::date, 'YYYY-MM-DD') as d,
      count(*) as calls, coalesce(sum(input_tokens + output_tokens), 0) as tokens,
      coalesce(sum(cost_usd), 0) as usd
    from llm_calls group by 1 order by 1 desc limit 14`;
}

export async function health() {
  const r = await sql`select max(started_at) filter (where ok) as last_ok, max(started_at) as last_run,
      count(*) filter (where ok is false and started_at > now() - interval '24 hours') as fails,
      count(*) filter (where started_at > now() - interval '24 hours') as runs
    from job_runs`;
  return r[0];
}

export async function families() {
  const rows = await sql`select slug, name, share_pct from families order by share_pct desc`;
  return rows.map((r) => ({ slug: r.slug as string, name: r.name as string, share: Number(r.share_pct) }));
}

export type FeedItem = { id: number; at: string; symbol: string; why: string; title: string; url: string; verdict: string };

/** Latest news the AI judged material, with what the system did about it. */
export async function newsFeed(limit = 6): Promise<FeedItem[]> {
  if (DEMO) return demoFeed;
  const rows = await sql`select n.id, coalesce(n.published_at, n.fetched_at) as at, n.title, n.url,
      n.triage->>'symbol' as symbol, n.triage->>'why' as why, n.triage->>'direction' as direction,
      (select d.action from decisions d where n.id = any(d.news_ids) and not d.dry_run order by d.id desc limit 1) as action
    from news_items n where n.status in ('material', 'decided')
    order by coalesce(n.published_at, n.fetched_at) desc limit ${limit}`;
  return rows.map((r) => ({
    id: Number(r.id),
    at: new Date(r.at).toISOString(),
    symbol: (r.symbol as string) || "—",
    why: (r.why as string) || (r.title as string),
    title: r.title as string,
    url: r.url as string,
    verdict: r.action === "buy" ? "Bought" : r.action === "skip" ? "Passed"
      : r.direction === "up" ? "Positive" : r.direction === "down" ? "Negative" : "Unclear",
  }));
}

export type BrokerOrder = {
  id: string; parent: string | null; symbol: string; side: string; type: string; order_class: string;
  qty: number | null; filled_qty: number | null; limit_price: number | null; stop_price: number | null;
  filled_avg_price: number | null; status: string; submitted_at: string | null; filled_at: string | null;
};

/** Mirror of the Alpaca paper account's order list, saved by the bot at every snapshot. */
export async function brokerOrders(): Promise<BrokerOrder[]> {
  if (DEMO) return demoOrders;
  const r = await sql`select value from kv where key = 'broker_orders'`;
  return (r[0]?.value as BrokerOrder[]) ?? [];
}

export type NewsRow = {
  id: number; at: string; source: string; symbol: string; title: string; url: string;
  verdict: string; note: string; strength: number | null;
};
export type NewsShow = "all" | "picked" | "out" | "filtered" | "waiting";
export const NEWS_SHOW: Record<NewsShow, { label: string; statuses: string[] }> = {
  all: { label: "All", statuses: ["new", "filtered", "triaged_out", "material", "decided"] },
  picked: { label: "Picked up by AI", statuses: ["material", "decided"] },
  out: { label: "Not material", statuses: ["triaged_out"] },
  filtered: { label: "Filtered by rules", statuses: ["filtered"] },
  waiting: { label: "Waiting", statuses: ["new"] },
};
export const NEWS_PAGE = 50;

function newsVerdict(r: Record<string, unknown>): [string, string] {
  const t = (r.triage ?? {}) as Record<string, unknown>;
  switch (r.status) {
    case "decided":
      if (r.action === "buy") return ["Bought", (r.reason as string) || (t.why as string) || ""];
      if (r.action === "skip") return ["Passed", (r.skip_reason as string) || (t.why as string) || ""];
      if (r.action === "sell") return ["Sold", (t.why as string) || ""];
      return [t.direction === "down" ? "Negative" : "Positive", (t.why as string) || ""];
    case "material":
      return [t.direction === "up" ? "Positive" : t.direction === "down" ? "Negative" : "Unclear", (t.why as string) || ""];
    case "triaged_out": return ["Not material", (t.why as string) || ""];
    case "filtered": return ["Filtered", (t.filter as string) || "dropped by the news filters"];
    default: return ["Waiting", "queued for the AI screen"];
  }
}

/** Every news item from the past 3 days, with what the system did with it. */
export async function allNews(show: NewsShow, sort: "new" | "strong", page: number) {
  if (DEMO) {
    const rows: NewsRow[] = demoFeed.map((f) => ({ id: f.id, at: f.at, source: "benzinga", symbol: f.symbol, title: f.title,
      url: f.url, verdict: f.verdict, note: f.why, strength: 0.7 }));
    return { rows, counts: { all: rows.length, picked: rows.length, out: 0, filtered: 0, waiting: 0 } as Record<NewsShow, number>, total: rows.length };
  }
  const statuses = NEWS_SHOW[show].statuses;
  const offset = Math.max(0, page - 1) * NEWS_PAGE;
  const [rows, counts] = await Promise.all([
    sql`select n.id, coalesce(n.published_at, n.fetched_at) as at, n.source_key, n.symbols, n.title, n.url, n.status, n.triage,
          d.action, d.skip_reason, d.reason
        from news_items n
        left join lateral (select action, skip_reason, reason from decisions d
                           where n.id = any(d.news_ids) and not d.dry_run order by d.id desc limit 1) d on true
        where coalesce(n.published_at, n.fetched_at) > now() - interval '3 days' and n.status = any(${statuses})
        order by case when ${sort} = 'strong' then coalesce((n.triage->>'strength')::float, -1) end desc nulls last,
                 coalesce(n.published_at, n.fetched_at) desc
        limit ${NEWS_PAGE} offset ${offset}`,
    sql`select status, count(*)::int as n from news_items
        where coalesce(published_at, fetched_at) > now() - interval '3 days' group by status`,
  ]);
  const by: Record<string, number> = Object.fromEntries(counts.map((c) => [c.status as string, Number(c.n)]));
  const tally = {} as Record<NewsShow, number>;
  for (const k of Object.keys(NEWS_SHOW) as NewsShow[]) tally[k] = NEWS_SHOW[k].statuses.reduce((s, st) => s + (by[st] ?? 0), 0);
  return {
    rows: rows.map((r): NewsRow => {
      const t = (r.triage ?? {}) as Record<string, unknown>;
      const [verdict, note] = newsVerdict(r);
      return {
        id: Number(r.id), at: new Date(r.at).toISOString(), source: r.source_key as string,
        symbol: (t.symbol as string) || ((r.symbols as string[]) ?? [])[0] || "—",
        title: r.title as string, url: r.url as string, verdict, note,
        strength: typeof t.strength === "number" && (r.status === "material" || r.status === "decided") ? t.strength : null,
      };
    }),
    counts: tally,
    total: tally[show],
  };
}
