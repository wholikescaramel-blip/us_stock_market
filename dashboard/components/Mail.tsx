"use client";

import { useState } from "react";
import type { MailItem } from "@/lib/data";

const ACTION: Record<string, [string, string]> = {
  apply: ["Applied", "up"], confirm: ["Applied after confirmation", "up"], ask_identity: ["Asked: is this Karthik?", "amber"],
  decline_not_karthik: ["Declined: not Karthik", "down"], decline_trade: ["Declined: no news behind it", "down"],
  security: ["Flagged", "down"], answer: ["Answered", ""], log_only: ["Logged", ""], drop_pending: ["Dropped", ""],
  daily_report: ["Daily report", "up"], decline_other_squad: ["Declined politely: another squad", ""],
};

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-US", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) + " IST";

/** Mail in two tabs: what the bot read (only squad_1@ is acted on) and what it sent (only ever to squad_1@). */
export function Mail({ sent, received }: { sent: MailItem[]; received: MailItem[] }) {
  const [tab, setTab] = useState<"received" | "sent">(sent.length && !received.length ? "sent" : "received");
  const items = tab === "sent" ? sent : received;
  return (
    <>
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "received"} className={tab === "received" ? "on" : ""} onClick={() => setTab("received")}>
          Received<span className="count">{received.length}</span>
        </button>
        <button role="tab" aria-selected={tab === "sent"} className={tab === "sent" ? "on" : ""} onClick={() => setTab("sent")}>
          Sent<span className="count">{sent.length}</span>
        </button>
        <span className="small" style={{ marginLeft: "auto" }}>
          {tab === "sent" ? "To squad_1@ (Karthik); other squads only get a polite, fixed decline" : "Only mail from squad_1@ is acted on"}
        </span>
      </div>
      <div className="rows">
        {items.length ? items.map((m, i) => {
          const [label, tone] = ACTION[m.action ?? ""] ?? [m.action ?? (tab === "sent" ? "Reply" : "Received"), ""];
          return (
            <details className="report" key={m.id} open={tab === "sent" && i === 0}>
              <summary>
                <span className="mail-subj">
                  <span style={{ display: "block" }}>{m.subject}</span>
                  <span className="small">{m.summary ?? (tab === "sent" ? `To ${m.who}` : `From ${m.who}`)}</span>
                </span>
                <span className="mail-meta">
                  <span className={`chip ${tone}`}>{label}</span>
                  <span className="small">{when(m.at)}</span>
                </span>
              </summary>
              <pre>{m.body || "(empty)"}</pre>
            </details>
          );
        }) : <div className="empty">{tab === "sent" ? "Nothing sent yet. The daily report goes out before each US open." : "No emails received yet."}</div>}
      </div>
    </>
  );
}
