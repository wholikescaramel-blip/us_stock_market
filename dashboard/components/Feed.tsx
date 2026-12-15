import type { FeedItem } from "@/lib/data";

const TONE: Record<string, string> = { Bought: "up", Positive: "", Passed: "", Negative: "down", Unclear: "" };

function ago(t: string) {
  const m = Math.round((Date.now() - new Date(t).getTime()) / 60000);
  if (m < 60) return `${Math.max(m, 1)}m`;
  if (m < 60 * 24) return `${Math.round(m / 60)}h`;
  return `${Math.round(m / 1440)}d`;
}

export function Feed({ items }: { items: FeedItem[] }) {
  if (!items.length) return <div className="small" style={{ padding: "18px 0" }}>The feed fills once the first news has been screened.</div>;
  return (
    <div className="feed">
      {items.map((f) => (
        <div className="feed-item" key={f.id}>
          <span className="sym">{f.symbol}</span>
          <a className="why" href={f.url} target="_blank" rel="noreferrer" title={f.title || f.why}>{f.why}</a>
          <span style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
            <span className={`chip ${TONE[f.verdict] ?? ""}`} style={{ fontSize: 11.5, padding: "1px 8px" }}>{f.verdict}</span>
            <span className="when">{ago(f.at)}</span>
          </span>
        </div>
      ))}
    </div>
  );
}
