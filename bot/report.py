"""The email to Karthik, sent before the US open (brief: what was bought or sold, why, what
happened to earlier trades; on a quiet day, that nothing was done and why). Built from the database,
not written by the AI, so every number is exact.

`gather` collects the facts once; `render_text` and `render_html` lay out the same facts, so the
plain-text fallback and the formatted email never disagree."""
from __future__ import annotations

from datetime import datetime, timedelta
from html import escape

from . import mailer
from .alpaca import Alpaca, price_from_snapshot
from .config import settings
from .inbox import REPORT_PREFIX, SIGNATURE
from .timeutil import now_et, now_utc

LABEL = {"take_profit": "hit its profit target", "stop_loss": "hit its stop-loss",
         "time_limit": "reached its holding limit",
         "trailing_stop": "sold on its trailing stop after a gain", "pilot_end": "closed for the pilot's end",
         "negative_news": "sold on negative news", "rule_change": "sold after a rule change",
         "protective_order": "protective order filled", "external": "closed"}

PASS_LABEL = {"bought": "Ideas we bought", "blocked": "AI said buy, score bar blocked",
              "ai_skip": "AI read the news and said skip", "under_price": "Under the $5 minimum price",
              "risk_other": "Blocked by another risk limit"}
PASS_ORDER = ["bought", "blocked", "ai_skip", "under_price", "risk_other"]


def _money(x: float) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f}%"


def _short(s: str | None, n: int = 220) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def _skip_text(why: str | None, score=None) -> str:
    why = why or ""
    if why.startswith("score"):
        bar = why.rsplit("bar of ", 1)[-1]
        sc = f"{int(float(score) * 1000) / 1000:.3f}" if score is not None else why.split()[1]
        return f"AI said buy, but its signal score {sc} was under the {bar} bar (AI confidence × source trust)"
    return why


# ---- facts ----------------------------------------------------------------

def gather(db, alp: Alpaca) -> dict:
    since = db.kv_get("last_report_at")
    since_dt = datetime.fromisoformat(since) if since else now_utc() - timedelta(days=1)
    acct = alp.account()
    equity, cash = float(acct["equity"]), float(acct["cash"])
    start = float(db.kv_get("start_equity", 100000))
    last_eq = float(acct.get("last_equity") or equity)
    positions = {p["symbol"]: p for p in alp.positions()}
    min_price = float(db.val("select rules->>'min_price' from rules order by version desc limit 1") or 5)

    # S&P 500 (SPY) since the first snapshot and over the last session, for context.
    spy_since = spy_session = None
    try:
        snap = alp.snapshots(["SPY"]).get("SPY") or {}
        spy_now = price_from_snapshot(snap)
        prev = (snap.get("prevDailyBar") or {}).get("c")
        last = (snap.get("dailyBar") or {}).get("c")
        spy_session = (last / prev - 1) * 100 if last and prev else None
        spy0 = db.val("select spy_price from equity_snapshots where spy_price is not null order by at limit 1")
        spy_since = (spy_now / float(spy0) - 1) * 100 if spy_now and spy0 else None
    except Exception:  # noqa: BLE001  (context only; never stops the report)
        pass

    watch = db.all("select * from (select distinct on (triage->>'symbol') triage->>'symbol' as symbol, title, url, "
                   "(triage->>'strength')::float as strength from news_items where status = 'material' "
                   "and triage->>'direction' = 'up' and published_at > now() - interval '20 hours' "
                   "order by triage->>'symbol', (triage->>'strength')::float desc) w "
                   "order by strength desc limit 15")
    try:  # only stocks the pilot could actually buy
        snaps = alp.snapshots([w["symbol"] for w in watch]) if watch else {}
        watch = [w for w in watch if (price_from_snapshot(snaps.get(w["symbol"]) or {}) or 0) >= min_price][:5]
    except Exception:  # noqa: BLE001
        watch = []

    try:
        passes = db.all("select grp, count(*) as n, avg(ret_pct) as avg, "
                        "avg(ret_pct - coalesce(spy_ret_pct, 0)) as vs, "
                        "count(*) filter (where result = 'target') as targets, "
                        "count(*) filter (where result = 'stop') as stops from pass_outcomes group by grp")
        best_miss = db.one("select p.symbol, p.ret_pct, d.skip_reason, p.grp from pass_outcomes p "
                           "join decisions d on d.id = p.decision_id where p.grp in ('ai_skip','blocked') "
                           "and p.ret_pct > 0 order by p.ret_pct desc limit 1")
    except Exception:  # noqa: BLE001  (table not created yet)
        passes, best_miss = [], None

    return {
        "day": now_et().strftime("%a %d %b %Y"),
        "equity": equity, "cash": cash, "start": start, "last_eq": last_eq,
        "since_pct": (equity / start - 1) * 100, "session_pct": (equity / last_eq - 1) * 100,
        "spy_since": spy_since, "spy_session": spy_session, "min_price": min_price,
        "positions": positions,
        "max_open": int(db.val("select rules->>'max_open_positions' from rules order by version desc limit 1") or 10),
        "completed": db.val("select count(*) from trades where status = 'closed' and not dry_run") or 0,
        "realized": float(db.val("select coalesce(sum(pnl), 0) from trades where status = 'closed' and not dry_run") or 0),
        "bought": db.all("select * from trades where not dry_run and status in ('open','closed') "
                         "and entry_time >= %s order by entry_time", since_dt),
        "sold": db.all("select * from trades where not dry_run and status = 'closed' and exit_time >= %s "
                       "order by exit_time", since_dt),
        "still_open": db.all("select * from trades where not dry_run and status = 'open' order by entry_time"),
        "skipped": db.all("select symbol, skip_reason, score, primary_url from decisions where action = 'skip' "
                          "and not dry_run and stage in ('decide','risk') and created_at >= %s "
                          "and coalesce(skip_reason, '') not like 'price below%%' "
                          "order by score desc nulls last limit 5", since_dt),
        "news": db.one("select count(*) as read, count(*) filter (where status = 'filtered') as ruled_out, "
                       "count(*) filter (where status in ('triaged_out','material','decided')) as screened, "
                       "count(*) filter (where status in ('material','decided')) as material "
                       "from news_items where fetched_at >= %s", since_dt),
        "rule_changes": db.all("select version, changed, source from rules where source in ('email', 'operator') "
                               "and created_at >= %s "
                               "order by version", since_dt),
        "mails": db.all("select subject, action from emails where direction = 'in' and created_at >= %s "
                        "and action is not null order by id", since_dt),
        "trust": db.all("select h.source_key, s.name, h.trust, h.outcome from source_trust_history h "
                        "join sources s on s.key = h.source_key where h.at >= %s and h.outcome != 'prior' "
                        "order by h.at", since_dt),
        "runs": db.one("select count(*) filter (where ok) as ok, count(*) filter (where not ok) as failed "
                       "from job_runs where started_at >= now() - interval '24 hours'"),
        "cost": db.one("select count(*) filter (where ok) as calls, "
                       "coalesce(sum(input_tokens + output_tokens), 0) as tokens, "
                       "coalesce(sum(cost_usd), 0) as usd from llm_calls where at >= now() - interval '24 hours'"),
        "watch": watch,
        "passes": sorted(passes, key=lambda g: PASS_ORDER.index(g["grp"]) if g["grp"] in PASS_ORDER else 9),
        "best_miss": best_miss,
    }


def headline(d: dict) -> str:
    nb, ns = len(d["bought"]), len(d["sold"])
    acts = []
    if nb:
        acts.append(f"bought {nb} stock{'s' if nb > 1 else ''} on fresh company news")
    if ns:
        acts.append(f"sold {ns}")
    did = ("We " + " and ".join(acts) + ".") if acts else "No new trades since the last report."
    perf = f" The portfolio is {_pct(d['since_pct'])} since the start"
    if d["spy_since"] is not None:
        gap = d["since_pct"] - d["spy_since"]
        perf += f", against {_pct(d['spy_since'])} for the S&P 500"
        if abs(gap) >= 0.05:
            perf += f": {abs(gap):.2f} points {'ahead of' if gap > 0 else 'behind'} the market"
    return did + perf + "."


def lesson(d: dict) -> str | None:
    by = {g["grp"]: g for g in d["passes"]}
    if "bought" not in by or len(by) < 2:
        return None
    b = by["bought"]
    parts = [f"the {b['n']} ideas we bought are {float(b['vs']):+.2f} pts against the S&P 500"]
    for k in ("blocked", "ai_skip"):
        if k in by:
            parts.append(f"the {by[k]['n']} {'blocked by the score bar' if k == 'blocked' else 'the AI skipped'} "
                         f"{float(by[k]['vs']):+.2f} pts")
    s = "So far " + ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] + "."
    m = d.get("best_miss")
    if m:
        s += f" Biggest miss: {m['symbol']} ({_pct(float(m['ret_pct']))}), which {'the AI skipped' if m['grp'] == 'ai_skip' else 'the score bar blocked'}."
    return s


# ---- plain text -------------------------------------------------------------

def render_text(d: dict) -> str:
    L: list[str] = [headline(d), ""]
    L.append(f"Portfolio {_money(d['equity'])}  ·  {_pct(d['since_pct'])} since start  ·  "
             f"{_pct(d['session_pct'])} last session")
    L.append(f"Cash {d['cash'] / d['equity'] * 100:.0f}%  ·  {len(d['positions'])} open positions  ·  "
             f"completed trades {d['completed']} / 20 ({'+' if d.get('realized', 0) > 0 else ''}{_money(d.get('realized', 0))} profit)")

    L.append("\nBOUGHT")
    for t in d["bought"] or []:
        L.append(f"• {t['symbol']}: {float(t['qty']):g} shares at ${float(t['entry_price']):,.2f}. "
                 f"{_short(t['reason'])}\n  News: {(t['news_urls'] or [''])[0]}")
    if not d["bought"]:
        L.append("• Nothing bought since the last report.")

    L.append("\nSOLD")
    for t in d["sold"] or []:
        L.append(f"• {t['symbol']}: {_pct(t['return_pct'])} ({_money(float(t['pnl'] or 0))}), "
                 f"{LABEL.get(t['exit_reason'], t['exit_reason'] or 'closed')}. "
                 f"S&P 500 over the same period: {_pct(t['spy_return_pct'])}.")
    if not d["sold"]:
        L.append("• Nothing sold since the last report.")

    L.append("\nSTILL OPEN")
    for t in d["still_open"] or []:
        p = d["positions"].get(t["symbol"])
        pl = float(p["unrealized_plpc"]) * 100 if p else None
        L.append(f"• {t['symbol']}: {_pct(pl)} so far, sells by {t['exit_deadline']:%a %d %b} at the latest.")
    if not d["still_open"]:
        L.append("• No open positions.")

    if not d["bought"]:
        L.append("\nWHY NO NEW TRADES")
        for x in d["skipped"]:
            L.append(f"• {x['symbol']}: {_short(_skip_text(x['skip_reason'], x['score']), 160)}")
        n = d["news"]
        L.append(f"• {n['read']} news items read: {n['ruled_out']} ruled out by basic checks, "
                 f"{n['screened']} screened by AI, {n['material']} judged a material company event.")
    elif d["skipped"]:
        L.append("\nLOOKED AT AND SKIPPED")
        for x in d["skipped"][:3]:
            L.append(f"• {x['symbol']}: {_short(_skip_text(x['skip_reason'], x['score']), 160)}")

    if lesson(d):
        L.append("\nWHAT WE ARE LEARNING")
        L.append("• " + lesson(d))

    if d["rule_changes"] or d["mails"]:
        L.append("\nEMAILS AND RULE CHANGES")
        for r in d["rule_changes"]:
            for line in (r["changed"] or {}).get("lines", []):
                L.append(f"• Applied (v{r['version']}{', operator change' if r.get('source') == 'operator' else ''}): {line}")
        for m in d["mails"]:
            L.append(f"• \"{_short(m['subject'], 60)}\": {m['action'].replace('_', ' ')}")

    if d["trust"]:
        L.append("\nSOURCE TRUST")
        for t in d["trust"]:
            L.append(f"• {t['name']}: {t['outcome']} → trust now {float(t['trust']):.2f}")

    if d["watch"]:
        L.append("\nON THE WATCHLIST FOR TODAY")
        for w in d["watch"]:
            L.append(f"• {w['symbol']}: {_short(w['title'], 120)}")

    L.append(f"\nSYSTEM  ·  {d['runs']['ok']} runs OK, {d['runs']['failed']} failed in 24h  ·  "
             f"{d['cost']['calls']} AI calls, {int(d['cost']['tokens']):,} tokens  ·  cost $0.00 "
             f"(${float(d['cost']['usd']):.2f} at paid rates)")
    if settings.dashboard_url:
        L.append(f"Dashboard: {settings.dashboard_url}")
    L.append("\n" + SIGNATURE)
    return "\n".join(L)


# ---- formatted email ----------------------------------------------------------
# Email clients ignore <style> blocks unevenly, so every style is inline and the layout is tables.

INK, INK2, MUTED, LINE, PAPER, CARD = "#1d2721", "#4c554f", "#858a83", "#e5dfd2", "#f4f1ea", "#fbf9f4"
GREEN, GREEN_SOFT, CLAY, CLAY_SOFT = "#167a58", "#e3efe8", "#b5553a", "#f6e6df"
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def _e(s) -> str:
    return escape(str(s if s is not None else ""), quote=True)


def _tone(x: float | None) -> str:
    return MUTED if x is None or abs(x) < 0.005 else (GREEN if x > 0 else CLAY)


def _sect(title: str, inner: str, note: str = "") -> str:
    note_html = f'<span style="font:400 12px {SANS};letter-spacing:0;text-transform:none;color:{MUTED};"> &nbsp;· &nbsp;{_e(note)}</span>' if note else ""
    return (f'<tr><td style="padding:26px 32px 0;">'
            f'<div style="font:600 11px {SANS};letter-spacing:.12em;text-transform:uppercase;color:{MUTED};'
            f'border-bottom:1px solid {LINE};padding-bottom:8px;margin-bottom:12px;">{_e(title)}{note_html}</div>'
            f'{inner}</td></tr>')


def _kpi(label: str, value: str, sub: str = "", color: str = INK) -> str:
    return (f'<td width="33%" valign="top" style="padding:12px 14px;background:{CARD};border:1px solid {LINE};'
            f'border-radius:10px;">'
            f'<div style="font:400 11.5px {SANS};color:{MUTED};">{_e(label)}</div>'
            f'<div style="font:400 22px {SERIF};color:{color};margin-top:3px;">{_e(value)}</div>'
            f'<div style="font:400 11.5px {SANS};color:{MUTED};margin-top:2px;">{_e(sub)}</div></td>')


def _chip(text: str, fg: str, bg: str) -> str:
    return (f'<span style="display:inline-block;font:600 11px {SANS};color:{fg};background:{bg};'
            f'border-radius:999px;padding:2px 9px;">{_e(text)}</span>')


def _p(text: str) -> str:
    return f'<p style="margin:0 0 8px;font:400 14px/1.6 {SANS};color:{INK2};">{text}</p>'


def render_html(d: dict) -> str:
    eq, sp = d["equity"], d["spy_since"]
    rows: list[str] = []

    # Header
    rows.append(
        f'<tr><td style="background:{INK};padding:26px 32px 24px;border-radius:14px 14px 0 0;">'
        f'<div style="font:600 11px {SANS};letter-spacing:.18em;text-transform:uppercase;color:#a9b3ab;">'
        f'Anchorline Capital · News-driven pilot</div>'
        f'<div style="font:400 26px {SERIF};color:#ffffff;margin-top:8px;">Daily report</div>'
        f'<div style="font:400 13px {SANS};color:#c9d0ca;margin-top:4px;">{_e(d["day"])} · before the US open</div>'
        f'</td></tr>')

    # Headline
    rows.append(f'<tr><td style="padding:24px 32px 0;"><div style="font:400 18px/1.5 {SERIF};color:{INK};">'
                f'{_e(headline(d))}</div></td></tr>')

    # KPIs (two rows of three)
    cash_pct = d["cash"] / eq * 100 if eq else 0
    k1 = [_kpi("Portfolio value", _money(eq), f"started at {_money(d['start'])}"),
          _kpi("Since start", _pct(d["since_pct"]), f"S&P 500 {_pct(sp)}" if sp is not None else "",
               _tone(d["since_pct"])),
          _kpi("Last session", _pct(d["session_pct"]),
               f"S&P 500 {_pct(d['spy_session'])}" if d["spy_session"] is not None else "", _tone(d["session_pct"]))]
    k2 = [_kpi("Cash", f"{cash_pct:.0f}%", _money(d["cash"])),
          _kpi("Open positions", str(len(d["positions"])), f"max {d.get('max_open', 10)}, each under 10%"),
          _kpi("Completed trades", f"{d['completed']} / 20", ("+" if d.get("realized", 0) > 0 else "") + _money(d.get("realized", 0)) + " profit from them")]
    gap = '<td width="10" style="font-size:0;">&nbsp;</td>'
    rows.append(f'<tr><td style="padding:20px 32px 0;"><table role="presentation" width="100%" cellspacing="0" '
                f'cellpadding="0"><tr>{gap.join(k1)}</tr><tr><td colspan="5" height="10" style="font-size:0;">&nbsp;'
                f'</td></tr><tr>{gap.join(k2)}</tr></table></td></tr>')

    # Bought
    if d["bought"]:
        cards = []
        for t in d["bought"]:
            url = (t["news_urls"] or [""])[0]
            qty, price = float(t["qty"]), float(t["entry_price"])
            cards.append(
                f'<div style="border:1px solid {LINE};border-left:3px solid {GREEN};border-radius:10px;'
                f'padding:12px 14px;margin-bottom:10px;background:#ffffff;">'
                f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr>'
                f'<td style="font:700 15px {SANS};color:{INK};">{_e(t["symbol"])}</td>'
                f'<td align="right" style="font:400 12.5px {SANS};color:{MUTED};">{qty:g} shares at ${price:,.2f}'
                f' · {_money(qty * price)}</td></tr></table>'
                f'<div style="font:400 14px/1.55 {SANS};color:{INK2};margin-top:6px;">{_e(_short(t["reason"], 360))}</div>'
                + (f'<div style="margin-top:8px;"><a href="{_e(url)}" style="font:600 12.5px {SANS};color:{GREEN};'
                   f'text-decoration:none;">Read the news →</a></div>' if url else "")
                + '</div>')
        rows.append(_sect("Bought", "".join(cards), "each with a stop-loss and profit target at the broker"))
    else:
        rows.append(_sect("Bought", _p("Nothing bought since the last report.")))

    # Sold
    if d["sold"]:
        tr = []
        for t in d["sold"]:
            r = float(t["return_pct"]) if t["return_pct"] is not None else None
            tr.append(f'<tr><td style="padding:8px 0;border-bottom:1px solid {LINE};font:700 14px {SANS};color:{INK};">'
                      f'{_e(t["symbol"])}</td>'
                      f'<td style="padding:8px 0;border-bottom:1px solid {LINE};font:400 13px {SANS};color:{INK2};">'
                      f'{_e(LABEL.get(t["exit_reason"], t["exit_reason"] or "closed"))}</td>'
                      f'<td align="right" style="padding:8px 0;border-bottom:1px solid {LINE};font:600 14px {SANS};'
                      f'color:{_tone(r)};">{_pct(r)} <span style="font-weight:400;color:{MUTED};">'
                      f'({_money(float(t["pnl"] or 0))}) · S&amp;P {_pct(t["spy_return_pct"])}</span></td></tr>')
        rows.append(_sect("Sold", f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'
                                  f'{"".join(tr)}</table>'))
    else:
        rows.append(_sect("Sold", _p("Nothing sold since the last report.")))

    # Still open
    if d["still_open"]:
        right = 'align="right" '
        th = (f'<tr>' + "".join(
            f'<td {right if i else ""}style="font:600 11px {SANS};letter-spacing:.06em;'
            f'text-transform:uppercase;color:{MUTED};padding:0 0 6px;">{h}</td>'
            for i, h in enumerate(["Stock", "Bought at", "Now", "So far", "Sells by"])) + '</tr>')
        tr = []
        for t in d["still_open"]:
            p = d["positions"].get(t["symbol"])
            pl = float(p["unrealized_plpc"]) * 100 if p else None
            now_px = f'${float(p["current_price"]):,.2f}' if p else "n/a"
            cell = f'style="padding:8px 0;border-top:1px solid {LINE};font:400 13.5px {SANS};color:{INK2};"'
            tr.append(f'<tr><td style="padding:8px 0;border-top:1px solid {LINE};font:700 13.5px {SANS};color:{INK};">'
                      f'{_e(t["symbol"])}</td>'
                      f'<td align="right" {cell}>${float(t["entry_price"] or 0):,.2f}</td>'
                      f'<td align="right" {cell}>{now_px}</td>'
                      f'<td align="right" style="padding:8px 0;border-top:1px solid {LINE};font:600 13.5px {SANS};'
                      f'color:{_tone(pl)};">{_pct(pl)}</td>'
                      f'<td align="right" {cell}>{t["exit_deadline"]:%a %d %b}</td></tr>')
        rows.append(_sect("Still open", f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'
                                        f'{th}{"".join(tr)}</table>', "sold within 3 trading days at the latest"))

    # Why no trades / skipped
    if d["skipped"] or not d["bought"]:
        items = "".join(
            f'<tr><td valign="top" style="padding:6px 12px 6px 0;font:700 13.5px {SANS};color:{INK};white-space:nowrap;">'
            f'{_e(x["symbol"])}</td><td style="padding:6px 0;font:400 13.5px/1.5 {SANS};color:{INK2};">'
            f'{_e(_short(_skip_text(x["skip_reason"], x["score"]), 170))}</td></tr>' for x in d["skipped"][: 5 if not d["bought"] else 3])
        n = d["news"]
        funnel = (f'<div style="font:400 12.5px {SANS};color:{MUTED};margin-top:8px;">{n["read"]} news items read · '
                  f'{n["ruled_out"]} ruled out by basic checks · {n["screened"]} screened by AI · '
                  f'{n["material"]} material company events</div>')
        intro = "" if d["bought"] else _p("A trade without a good reason is worse than no trade. "
                                          "These were the closest calls:" if d["skipped"] else
                                          "None of the news was a clearly positive, material event for a US stock we could buy.")
        rows.append(_sect("Looked at and passed on" if d["bought"] else "Why no new trades",
                          intro + f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{items}</table>'
                          + funnel))

    # Learning
    if d["passes"]:
        trs = []
        for g in d["passes"]:
            vs = float(g["vs"] or 0)
            trs.append(f'<tr><td style="padding:7px 0;border-top:1px solid {LINE};font:400 13.5px {SANS};color:{INK2};">'
                       f'{_e(PASS_LABEL.get(g["grp"], g["grp"]))}</td>'
                       f'<td align="right" style="padding:7px 0;border-top:1px solid {LINE};font:400 13.5px {SANS};'
                       f'color:{MUTED};">{g["n"]} ideas</td>'
                       f'<td align="right" style="padding:7px 0;border-top:1px solid {LINE};font:600 13.5px {SANS};'
                       f'color:{_tone(vs)};">{vs:+.2f} pts vs S&amp;P</td></tr>')
        body = (_p(_e(lesson(d))) if lesson(d) else "") + (
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{"".join(trs)}</table>'
            f'<div style="font:400 12px {SANS};color:{MUTED};margin-top:8px;">Every judged idea, bought or not, is '
            f'replayed on real prices over its holding window with the same target and stop. Measurement only; '
            f'it never changes the rules by itself.</div>')
        rows.append(_sect("What we are learning", body))

    # Emails, rule changes, trust
    notes = []
    for r in d["rule_changes"]:
        for line in (r["changed"] or {}).get("lines", []):
            who = " (operator change)" if r.get("source") == "operator" else ""
            notes.append(f'{_chip("Rule v" + str(r["version"]), GREEN, GREEN_SOFT)} {_e(line)}{who}')
    for m in d["mails"]:
        notes.append(f'{_chip(m["action"].replace("_", " "), INK2, PAPER)} “{_e(_short(m["subject"], 70))}”')
    for t in d["trust"]:
        notes.append(f'{_chip("Source", INK2, PAPER)} {_e(t["name"])}: {_e(t["outcome"])}, trust now {float(t["trust"]):.2f}')
    if notes:
        rows.append(_sect("Emails, rules and sources",
                          "".join(f'<div style="font:400 13.5px/1.6 {SANS};color:{INK2};margin-bottom:6px;">{n}</div>'
                                  for n in notes)))

    # Watchlist
    if d["watch"]:
        rows.append(_sect("On the watchlist for today", "".join(
            f'<div style="font:400 13.5px/1.55 {SANS};color:{INK2};margin-bottom:6px;"><b style="color:{INK};">'
            f'{_e(w["symbol"])}</b> &nbsp;<a href="{_e(w["url"])}" style="color:{INK2};text-decoration:underline;">'
            f'{_e(_short(w["title"], 120))}</a></div>' for w in d["watch"]), "fresh positive news, not bought yet"))

    # Button + system footer
    url = settings.dashboard_url
    if url:
        rows.append(f'<tr><td align="center" style="padding:28px 32px 4px;"><a href="{_e(url)}" '
                    f'style="display:inline-block;background:{INK};color:#ffffff;font:600 14px {SANS};'
                    f'text-decoration:none;padding:12px 22px;border-radius:999px;">Open the live dashboard</a></td></tr>')
    rc, cost = d["runs"], d["cost"]
    rows.append(f'<tr><td style="padding:22px 32px 26px;font:400 12px/1.6 {SANS};color:{MUTED};" align="center">'
                f'System: {rc["ok"]} runs OK, {rc["failed"]} failed in the last 24 hours · {cost["calls"]} AI calls · '
                f'running cost $0.00 (≈ ${float(cost["usd"]):.2f} at paid rates)<br>'
                f'Paper trading on Alpaca. No real money. Not investment advice.<br>{_e(SIGNATURE)}</td></tr>')

    preheader = _e(f"{_money(eq)} · {_pct(d['since_pct'])} since start · {len(d['bought'])} bought, "
                   f"{len(d['sold'])} sold")
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{_e(REPORT_PREFIX)}</title></head>'
            f'<body style="margin:0;padding:0;background:{PAPER};">'
            f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{preheader}</div>'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{PAPER};">'
            f'<tr><td align="center" style="padding:24px 12px;">'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            f'style="max-width:640px;background:{CARD};border:1px solid {LINE};border-radius:14px;">'
            f'{"".join(rows)}</table></td></tr></table></body></html>')


def build(db, alp: Alpaca) -> tuple[str, str, str]:
    d = gather(db, alp)
    return f"{REPORT_PREFIX} · {d['day']}", render_text(d), render_html(d)


def send_daily(db, alp: Alpaca) -> str | None:
    today = now_et().date().isoformat()
    if db.kv_get("last_report_date") == today:
        return None
    subject, body, html = build(db, alp)
    if not settings.email_enabled:
        db.kv_set("last_report_preview", {"subject": subject, "body": body})
        db.kv_set("last_report_date", today)
        return "preview only (email not configured)"
    msg_id = mailer.send(settings.report_to, subject, body, html=html)
    db.insert("emails", {"direction": "out", "message_id": msg_id, "from_addr": settings.mail_address,
                         "to_addr": settings.report_to, "subject": subject, "body": body, "status": "sent",
                         "action": "daily_report", "received_at": now_utc()})
    db.kv_set("last_report_date", today)
    db.kv_set("last_report_at", now_utc().isoformat())
    return subject
