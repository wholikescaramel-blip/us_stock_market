const TZ = "America/New_York";

export const money = (n: number, digits = 0) =>
  (n < 0 ? "−$" : "$") +
  Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const signedMoney = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "") + money(Math.abs(n));

export const pct = (n: number | null | undefined, digits = 2) =>
  n === null || n === undefined || Number.isNaN(n)
    ? "—"
    : `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n).toFixed(digits)}%`;

export const tone = (n: number | null | undefined) =>
  n === null || n === undefined || Math.abs(n) < 1e-9 ? "flat" : n > 0 ? "up" : "down";

export const day = (d: string | Date | null) =>
  d
    ? new Date(d).toLocaleDateString("en-US", { timeZone: TZ, weekday: "short", day: "numeric", month: "short" })
    : "—";

export const dateOnly = (d: string | null) =>
  d ? new Date(`${String(d).slice(0, 10)}T12:00:00Z`).toLocaleDateString("en-US", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }) : "—";

export const time = (d: string | Date | null) =>
  d
    ? new Date(d).toLocaleString("en-US", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) + " IST"
    : "—";

export const host = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

export const EXIT_LABEL: Record<string, string> = {
  take_profit: "Profit target",
  stop_loss: "Stop-loss",
  time_limit: "Holding limit",
  trailing_stop: "Trailing stop",
  pilot_end: "Pilot end",
  negative_news: "Negative news",
  rule_change: "Rule change",
  protective_order: "Protective order",
  external: "Closed",
};

export const SOURCE_LABEL: Record<string, string> = {
  sec_8k: "SEC 8-K filings",
  prnewswire: "PR Newswire",
  benzinga: "Benzinga",
};
