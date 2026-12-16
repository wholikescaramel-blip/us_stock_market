"use client";

import { useState } from "react";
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
  if (o.type === "trailing_stop") return "Trailing stop";
  if (o.order_class === "oco") return "Target + stop";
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

type Tab = "waiting" | "done" | "cancelled";
const TABS: [Tab, string, string][] = [
  ["waiting", "Waiting", "Open at the broker now: buys not yet filled, and each position's stop-loss, target or trailing stop"],
  ["done", "Completed", "Filled orders: buys and sells that went through"],
  ["cancelled", "Cancelled", "Not needed any more, e.g. the other half of a stop/target pair once one side filled"],
];
const tabOf = (s: string): Tab =>
  s === "filled" ? "done" : ["canceled", "expired", "rejected", "replaced", "done_for_day"].includes(s) ? "cancelled" : "waiting";

/** The broker's order list in tabs: waiting, completed and cancelled. */
// One US session runs about 8 pm to 2:30 am IST, so orders are grouped by US trading day (New York date).
const usDay = (t: string | null) => (t ? new Date(t).toLocaleDateString("en-CA", { timeZone: "America/New_York" }) : "");
const dayLabel = (d: string) =>
  new Date(`${d}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });

export function Orders({ orders: everything }: { orders: BrokerOrder[] }) {
  const days = [...new Set(everything.map((o) => usDay(o.submitted_at)).filter(Boolean))].sort().reverse();
  const [day, setDay] = useState(days[0] ?? "");
  // Orders still waiting at the broker are shown under every day they are still open, so a stop-loss
  // placed yesterday is not hidden today.
  const all = everything.filter((o) => usDay(o.submitted_at) === day || (day === days[0] && tabOf(o.status) === "waiting"));
  const groups: Record<Tab, BrokerOrder[]> = { waiting: [], done: [], cancelled: [] };
  for (const o of all) groups[tabOf(o.status)].push(o);
  const [tab, setTab] = useState<Tab>(groups.waiting.length ? "waiting" : "done");
  const orders = groups[tab];
  return (
    <>
    <div className="tabs" role="tablist">
      {TABS.map(([k, label]) => (
        <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
          {label}<span className="count">{groups[k].length}</span>
        </button>
      ))}
      <label className="small" style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 6 }}>
        US session
        <select className="day-pick" value={day} onChange={(e) => setDay(e.target.value)}>
          {days.map((d, i) => <option key={d} value={d}>{dayLabel(d)}{i === 0 ? " (latest)" : ""}</option>)}
        </select>
      </label>
    </div>
    <div className="small" style={{ margin: "-6px 0 12px" }}>{TABS.find(([k]) => k === tab)?.[2]}</div>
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
      }) : <div className="empty">{tab === "waiting" ? "Nothing waiting at the broker." : tab === "done" ? "No filled orders yet." : "No cancelled orders."}</div>}
    </div>
    </>
  );
}
