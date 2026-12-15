import type { BrokerOrder } from "@/lib/data";
import { money } from "@/lib/fmt";

const STATUS: Record<string, [string, string]> = {
  filled: ["Filled", "up"], partially_filled: ["Part filled", "amber"], new: ["Waiting", ""], accepted: ["Waiting", ""],
  held: ["Waiting", ""], pending_new: ["Sent", ""], canceled: ["Cancelled", ""], expired: ["Expired", ""],
  rejected: ["Rejected", "down"], replaced: ["Replaced", ""],
};

function what(o: BrokerOrder) {
  if (o.parent) return o.type === "stop"
    ? <><span className="long">Stop-loss</span><span className="short">Stop</span></>
    : <><span className="long">Take-profit</span><span className="short">Target</span></>;
  if (o.order_class === "oco") return "Protection";
  return o.side === "buy" ? "Buy" : "Sell";
}

function price(o: BrokerOrder) {
  if (o.filled_avg_price) return money(o.filled_avg_price, 2);
  if (o.stop_price) return `at ${money(o.stop_price, 2)}`;
  if (o.limit_price) return `at ${money(o.limit_price, 2)}`;
  return "market";
}

const when = (t: string | null) =>
  t ? new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "—";

const COLS = "120px 70px 1fr 70px 110px 110px";

export function Orders({ orders }: { orders: BrokerOrder[] }) {
  return (
    <div className="rows orders">
      <div className="row head" style={{ gridTemplateColumns: COLS }}>
        <span className="hide-sm">Time (IST)</span><span>Stock</span><span>Order</span><span className="num hide-sm">Shares</span><span className="num">Price</span><span>Status</span>
      </div>
      {orders.length ? orders.map((o) => {
        const [label, tone] = STATUS[o.status] ?? [o.status, ""];
        return (
          <div className="row" key={o.id} style={{ gridTemplateColumns: COLS, paddingTop: o.parent ? 8 : undefined, paddingBottom: o.parent ? 8 : undefined }}>
            <span className="small hide-sm">{when(o.filled_at ?? o.submitted_at)}</span>
            <span className="sym" style={{ opacity: o.parent ? 0.55 : 1 }}>{o.symbol}</span>
            <span className={o.parent ? "leg" : ""} style={{ whiteSpace: "nowrap" }}>{what(o)}</span>
            <span className="num hide-sm">{o.filled_qty || o.qty || "—"}</span>
            <span className="num">{price(o)}</span>
            <span><span className={`chip ${tone}`} style={{ fontSize: 11.5, padding: "1px 8px" }}>{label}</span></span>
          </div>
        );
      }) : <div className="empty">No orders yet. Every order sent to Alpaca appears here, with its stop-loss and take-profit.</div>}
    </div>
  );
}
