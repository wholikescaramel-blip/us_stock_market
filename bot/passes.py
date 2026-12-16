"""Pass tracking: what happened to every idea the system judged, bought or not.

For each buy and each idea skipped at the decide or risk step, replay the stock on real 5-minute
prices from the moment of the decision to the end of its 3-trading-day window, with the same
take-profit and stop-loss a real trade would carry. This only measures: it places no orders and
changes no rules. It shows whether the skip reasons are saving money or missing winners, and it
feeds the daily report and the dashboard.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .alpaca import Alpaca
from .execute import trading_days
from .timeutil import ET, exit_deadline, now_utc

GROUPS = {
    "bought": "Bought",
    "blocked": "AI said buy, score bar blocked it",
    "ai_skip": "AI read the news and said skip",
    "under_price": "Under the minimum share price",
    "risk_other": "Blocked by another risk limit",
}


def group_of(d: dict) -> str | None:
    if d["action"] == "buy":
        return "bought"
    why = d.get("skip_reason") or ""
    if d["stage"] == "decide":
        return "ai_skip"
    if d["stage"] == "risk":
        if why.startswith("score"):
            return "blocked"
        if why.startswith("price below"):
            return "under_price"
        if why.startswith("no live price"):
            return None
        return "risk_other"
    return None


def _bars(alp: Alpaca, symbols: list[str], start: datetime, end: datetime) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for i in range(0, len(symbols), 30):
        token = None
        for _ in range(40):
            params = {"symbols": ",".join(symbols[i:i + 30]), "timeframe": "5Min", "feed": "iex",
                      "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "limit": 10000}
            if token:
                params["page_token"] = token
            page = alp.data_get("/v2/stocks/bars", **params) or {}
            for s, b in (page.get("bars") or {}).items():
                out.setdefault(s, []).extend(b)
            token = page.get("next_page_token")
            if not token:
                break
    return out


def _regular(t: str) -> bool:
    """Regular session only (9:30-16:00 New York); thin after-hours prints would distort the replay."""
    et = datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(ET)
    return (9, 30) <= (et.hour, et.minute) < (16, 0)


def replay(bars: list[dict], t0: str, t1: str, entry: float | None, tp: float, sl: float) -> dict | None:
    """Walk 5-minute bars from t0 to t1 (ISO strings). Stop is checked before target in a bar,
    the cautious reading when both are touched."""
    b = [x for x in bars if t0 <= x["t"] <= t1 and _regular(x["t"])]
    if not b:
        return None
    e = entry or b[0]["o"]
    hi = max(x["h"] for x in b)
    lo = min(x["l"] for x in b)
    out = {"entry": e, "best": (hi / e - 1) * 100, "worst": (lo / e - 1) * 100}
    for x in b:
        if x["l"] <= e * (1 - sl):
            return {**out, "ret": -sl * 100, "how": "stop", "at": x["t"]}
        if x["h"] >= e * (1 + tp):
            return {**out, "ret": tp * 100, "how": "target", "at": x["t"]}
    return {**out, "ret": (b[-1]["c"] / e - 1) * 100, "how": "time", "at": b[-1]["t"]}


def update(db, alp: Alpaca, rules: dict, days_back: int = 10) -> dict:
    """Refresh outcomes for ideas from the last `days_back` days that are not final yet."""
    rows = db.all(
        "select d.id, d.created_at, d.symbol, d.action, d.stage, d.skip_reason, d.confidence, d.score, "
        "t.entry_price from decisions d left join trades t on t.id = d.trade_id "
        "left join pass_outcomes p on p.decision_id = d.id "
        "where not d.dry_run and d.created_at > now() - make_interval(days => %s) "
        "and (d.action = 'buy' or d.stage in ('decide', 'risk')) and coalesce(p.final, false) = false "
        "order by d.id", days_back)
    todo = [(r, g) for r in rows if (g := group_of(r))]
    if not todo:
        return {"updated": 0, "final": 0}
    first = min(r["created_at"] for r, _ in todo).astimezone(ET).date()
    days = trading_days(alp, first, 20)
    cal = {c["date"]: c for c in alp.calendar(first, first + timedelta(days=20))}
    tp, sl, hold = float(rules["take_profit_pct"]), float(rules["stop_loss_pct"]), int(rules["max_hold_days"])
    now = now_utc()
    bars = _bars(alp, sorted({r["symbol"] for r, _ in todo} | {"SPY"}),
                 min(r["created_at"] for r, _ in todo) - timedelta(minutes=5), now)
    updated = final_n = 0
    for r, g in todo:
        start = r["created_at"].astimezone(ET)
        deadline = exit_deadline(start.date(), days, hold)
        c = cal.get(deadline.isoformat())
        close_et = datetime.fromisoformat(f"{deadline.isoformat()}T{(c or {}).get('close', '16:00')}:00").replace(tzinfo=ET)
        end = min(close_et.astimezone(timezone.utc), now)
        t0 = r["created_at"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        t1 = end.strftime("%Y-%m-%dT%H:%M:%SZ")
        x = replay(bars.get(r["symbol"], []), t0, t1, float(r["entry_price"]) if r["entry_price"] else None, tp, sl)
        if not x:
            continue
        spy = replay(bars.get("SPY", []), t0, x["at"], None, 1.0, 1.0)  # SPY over the same span, no bracket
        final = x["how"] != "time" or now >= close_et.astimezone(timezone.utc)
        db.run(
            "insert into pass_outcomes (decision_id, symbol, grp, decided_at, deadline, entry_price, ret_pct, "
            "spy_ret_pct, best_pct, worst_pct, result, final, updated_at) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now()) on conflict (decision_id) do update set "
            "ret_pct = excluded.ret_pct, spy_ret_pct = excluded.spy_ret_pct, best_pct = excluded.best_pct, "
            "worst_pct = excluded.worst_pct, result = excluded.result, final = excluded.final, updated_at = now()",
            r["id"], r["symbol"], g, r["created_at"], deadline, round(x["entry"], 4), round(x["ret"], 3),
            round(spy["ret"], 3) if spy else None, round(x["best"], 3), round(x["worst"], 3),
            x["how"] if x["how"] != "time" else ("held to deadline" if final else "still running"), final)
        updated += 1
        final_n += int(final)
    return {"updated": updated, "final": final_n}


def summary(db, days_back: int = 30) -> list[dict]:
    """Average outcome per group, for the report and the dashboard."""
    return db.all(
        "select grp, count(*) as n, avg(ret_pct) as avg_ret, avg(ret_pct - coalesce(spy_ret_pct, 0)) as avg_vs_spy, "
        "count(*) filter (where ret_pct > coalesce(spy_ret_pct, 0)) as beat, "
        "count(*) filter (where result = 'target') as targets, count(*) filter (where result = 'stop') as stops "
        "from pass_outcomes where decided_at > now() - make_interval(days => %s) group by grp", days_back)
