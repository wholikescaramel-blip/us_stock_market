"""The evening email to Karthik, sent before the US open (brief: what was bought or sold, why, what
happened to earlier trades; on a quiet day, that nothing was done and why). Built from the database,
not written by the AI, so every number is exact."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import mailer
from .alpaca import Alpaca, price_from_snapshot
from .config import settings
from .inbox import REPORT_PREFIX, SIGNATURE
from .timeutil import ET, now_et, now_utc

LABEL = {"take_profit": "hit its profit target", "stop_loss": "hit its stop-loss",
         "time_limit": "reached the 3-day holding limit", "pilot_end": "closed for the pilot's end",
         "negative_news": "sold on negative news", "rule_change": "sold after a rule change",
         "protective_order": "protective order filled", "external": "closed"}


def _money(x: float) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f}%"


def _short(s: str | None, n: int = 220) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def build(db, alp: Alpaca) -> tuple[str, str]:
    since = db.kv_get("last_report_at")
    since_dt = datetime.fromisoformat(since) if since else now_utc() - timedelta(days=1)
    acct = alp.account()
    equity, cash = float(acct["equity"]), float(acct["cash"])
    start = float(db.kv_get("start_equity", 100000))
    last_eq = float(acct.get("last_equity") or equity)
    positions = {p["symbol"]: p for p in alp.positions()}
    completed = db.val("select count(*) from trades where status = 'closed' and not dry_run") or 0

    bought = db.all("select * from trades where not dry_run and status in ('open','closed') "
                    "and entry_time >= %s order by entry_time", since_dt)
    sold = db.all("select * from trades where not dry_run and status = 'closed' and exit_time >= %s "
                  "order by exit_time", since_dt)
    still_open = db.all("select * from trades where not dry_run and status = 'open' order by entry_time")
    skipped = db.all("select symbol, skip_reason, primary_url from decisions where action = 'skip' "
                     "and stage in ('decide','risk') and created_at >= %s order by score desc nulls last limit 5",
                     since_dt)
    rule_changes = db.all("select version, changed from rules where source = 'email' and created_at >= %s "
                          "order by version", since_dt)
    mails = db.all("select subject, action from emails where direction = 'in' and created_at >= %s "
                   "and action is not null order by id", since_dt)
    trust = db.all("select h.source_key, s.name, h.trust, h.outcome from source_trust_history h "
                   "join sources s on s.key = h.source_key where h.at >= %s and h.outcome != 'prior' "
                   "order by h.at", since_dt)
    runs = db.one("select count(*) filter (where ok) as ok, count(*) filter (where not ok) as failed "
                  "from job_runs where started_at >= now() - interval '24 hours'")
    cost = db.one("select count(*) as calls, coalesce(sum(input_tokens + output_tokens), 0) as tokens, "
                  "coalesce(sum(cost_usd), 0) as usd from llm_calls where at >= now() - interval '24 hours'")
    watch = db.all("select * from (select distinct on (triage->>'symbol') triage->>'symbol' as symbol, title, url, "
                   "(triage->>'strength')::float as strength from news_items where status = 'material' "
                   "and triage->>'direction' = 'up' and published_at > now() - interval '20 hours' "
                   "order by triage->>'symbol', (triage->>'strength')::float desc) w "
                   "order by strength desc limit 15")
    # Only stocks the pilot could actually buy: a US price at or above the minimum share price.
    min_price = float((db.val("select rules->>'min_price' from rules order by version desc limit 1") or 5))
    try:
        snaps = alp.snapshots([w["symbol"] for w in watch]) if watch else {}
        watch = [w for w in watch if (price_from_snapshot(snaps.get(w["symbol"]) or {}) or 0) >= min_price][:5]
    except Exception:  # noqa: BLE001  (a quote hiccup must not stop the report)
        watch = []
    news = db.one("select count(*) as read, count(*) filter (where status = 'filtered') as ruled_out, "
                  "count(*) filter (where status in ('triaged_out','material','decided')) as screened, "
                  "count(*) filter (where status in ('material','decided')) as material "
                  "from news_items where fetched_at >= %s", since_dt)

    day = now_et().strftime("%a %d %b %Y")
    L: list[str] = []
    L.append(f"Portfolio {_money(equity)}  ·  {_pct((equity / start - 1) * 100)} since start  ·  "
             f"{_pct((equity / last_eq - 1) * 100)} last session")
    L.append(f"Cash {cash / equity * 100:.0f}%  ·  {len(positions)} open positions  ·  "
             f"completed trades {completed} / 20")

    L.append("\nBOUGHT")
    if bought:
        for t in bought:
            L.append(f"• {t['symbol']}: {float(t['qty']):g} shares at ${float(t['entry_price']):,.2f}. "
                     f"{_short(t['reason'])}\n  News: {(t['news_urls'] or [''])[0]}")
    else:
        L.append("• Nothing bought since the last report.")

    L.append("\nSOLD")
    if sold:
        for t in sold:
            L.append(f"• {t['symbol']}: {_pct(t['return_pct'])} ({_money(float(t['pnl'] or 0))}), "
                     f"{LABEL.get(t['exit_reason'], t['exit_reason'] or 'closed')}. "
                     f"S&P 500 over the same period: {_pct(t['spy_return_pct'])}.")
    else:
        L.append("• Nothing sold since the last report.")

    L.append("\nSTILL OPEN")
    if still_open:
        for t in still_open:
            p = positions.get(t["symbol"])
            pl = float(p["unrealized_plpc"]) * 100 if p else None
            L.append(f"• {t['symbol']}: {_pct(pl)} so far, sells by {t['exit_deadline']:%a %d %b} at the latest.")
    else:
        L.append("• No open positions.")

    if not bought:
        L.append("\nWHY NO NEW TRADES")
        if skipped:
            for d in skipped:
                L.append(f"• {d['symbol']}: {_short(d['skip_reason'], 160)}")
        else:
            L.append(f"• {news['read']} news items read: {news['ruled_out']} ruled out by basic checks (no US stock, "
                     f"price under ${min_price:g}, round-ups), {news['screened']} screened by AI, "
                     f"{news['material']} judged a material company event.")
            L.append("• None of the material events was clearly positive for a US stock we could buy, "
                     "so nothing was bought. A trade without a good reason is worse than no trade.")
    elif skipped:
        L.append("\nLOOKED AT AND SKIPPED")
        for d in skipped[:3]:
            L.append(f"• {d['symbol']}: {_short(d['skip_reason'], 160)}")

    if rule_changes or mails:
        L.append("\nEMAILS AND RULE CHANGES")
        for r in rule_changes:
            for line in (r["changed"] or {}).get("lines", []):
                L.append(f"• Applied (v{r['version']}): {line}")
        for m in mails:
            L.append(f"• \"{_short(m['subject'], 60)}\": {m['action'].replace('_', ' ')}")

    if trust:
        L.append("\nSOURCE TRUST")
        for t in trust:
            L.append(f"• {t['name']}: {t['outcome']} → trust now {float(t['trust']):.2f}")

    if watch:
        L.append("\nON THE WATCHLIST FOR TODAY")
        for w in watch:
            L.append(f"• {w['symbol']}: {_short(w['title'], 120)}")

    L.append(f"\nSYSTEM  ·  {runs['ok']} runs OK, {runs['failed']} failed in 24h  ·  "
             f"{cost['calls']} AI calls, {int(cost['tokens']):,} tokens  ·  cost $0.00 "
             f"(${float(cost['usd']):.2f} at paid rates)")
    if settings.dashboard_url:
        L.append(f"Dashboard: {settings.dashboard_url}")
    L.append("\n" + SIGNATURE)
    return f"{REPORT_PREFIX} · {day}", "\n".join(L)


def send_daily(db, alp: Alpaca) -> str | None:
    today = now_et().date().isoformat()
    if db.kv_get("last_report_date") == today:
        return None
    subject, body = build(db, alp)
    if not settings.email_enabled:
        db.kv_set("last_report_preview", {"subject": subject, "body": body})
        db.kv_set("last_report_date", today)
        return "preview only (email not configured)"
    msg_id = mailer.send(settings.report_to, subject, body)
    db.insert("emails", {"direction": "out", "message_id": msg_id, "from_addr": settings.mail_address,
                         "to_addr": settings.report_to, "subject": subject, "body": body, "status": "sent",
                         "action": "daily_report", "received_at": now_utc()})
    db.kv_set("last_report_date", today)
    db.kv_set("last_report_at", now_utc().isoformat())
    return subject
