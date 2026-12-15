import Link from "next/link";
import { Shell } from "@/components/Shell";
import { NEWS_PAGE, NEWS_SHOW, type NewsShow, allNews, portfolio } from "@/lib/data";
import { SOURCE_LABEL } from "@/lib/fmt";

export const dynamic = "force-dynamic";

const TONE: Record<string, string> = { Bought: "up", Sold: "down", Negative: "down", Positive: "", Passed: "", Unclear: "",
  "Not material": "", Filtered: "", Waiting: "amber" };

const when = (t: string) =>
  new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

export default async function News({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const q = await searchParams;
  const show = (q.show && q.show in NEWS_SHOW ? q.show : "all") as NewsShow;
  const sort = q.sort === "strong" ? "strong" : "new";
  const page = Math.max(1, Number(q.page) || 1);
  const [{ rows, counts, total }, p] = await Promise.all([allNews(show, sort, page), portfolio()]);
  const pages = Math.max(1, Math.ceil(total / NEWS_PAGE));
  const href = (o: Partial<{ show: string; sort: string; page: number }>) => {
    const s = new URLSearchParams({ show: o.show ?? show, sort: o.sort ?? sort, page: String(o.page ?? 1) });
    return `/news?${s}`;
  };

  return (
    <Shell active="karthik" updated={p.updated}>
      <section className="rise" style={{ display: "flex", justifyContent: "space-between", alignItems: "end", gap: 16, flexWrap: "wrap", marginBottom: 16 }}>
        <div>
          <Link href="/karthik" className="view-tag">← Karthik&apos;s view</Link>
          <h1 className="serif" style={{ fontSize: 30, marginTop: 2 }}>All news, past 3 days</h1>
        </div>
        <span className="small">Every item the system fetched, and what it decided. Older news drops off after 3 days.</span>
      </section>

      <nav className="tabs rise" style={{ ["--d" as string]: 1 }} aria-label="Filter news">
        {(Object.keys(NEWS_SHOW) as NewsShow[]).map((k) => (
          <Link key={k} href={href({ show: k })} className={k === show ? "on" : ""}>
            {NEWS_SHOW[k].label} <span className="count">{counts[k] ?? 0}</span>
          </Link>
        ))}
        <span style={{ flex: 1 }} />
        <span className="small">Sort</span>
        <Link href={href({ sort: "new" })} className={sort === "new" ? "on" : ""}>Newest</Link>
        <Link href={href({ sort: "strong" })} className={sort === "strong" ? "on" : ""}>Strongest</Link>
      </nav>

      <section className="rows news-list rise" style={{ ["--d" as string]: 2 }}>
        <div className="row head news-row">
          <span>Stock</span><span>News and what the AI made of it</span><span className="hide-sm">Verdict</span>
        </div>
        {rows.length ? rows.map((n) => (
          <div className="row news-row" key={n.id}>
            <span className="sym">{n.symbol}</span>
            <span style={{ minWidth: 0 }}>
              <a href={n.url} target="_blank" rel="noreferrer" className="news-title">{n.title}</a>
              {n.note && <span className="news-note">{n.note}</span>}
              <span className="news-meta">{SOURCE_LABEL[n.source] ?? n.source} · {when(n.at)}{n.strength != null ? ` · signal strength ${n.strength.toFixed(2)}` : ""}</span>
            </span>
            <span className="news-verdict"><span className={`chip ${TONE[n.verdict] ?? ""}`} style={{ fontSize: 11.5, padding: "1px 8px" }}>{n.verdict}</span></span>
          </div>
        )) : <div className="empty">Nothing here in the past 3 days.</div>}
      </section>

      {pages > 1 && (
        <nav className="pager" aria-label="Pages">
          {page > 1 ? <Link href={href({ page: page - 1 })}>← Newer</Link> : <span />}
          <span className="small">Page {page} of {pages} · {total} items</span>
          {page < pages ? <Link href={href({ page: page + 1 })}>Older →</Link> : <span />}
        </nav>
      )}
    </Shell>
  );
}
