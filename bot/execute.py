"""Orders, exits, trims and reconciliation with the Alpaca paper account."""
from __future__ import annotations

import time
from datetime import date, timedelta

from . import learn, risk
from .alpaca import Alpaca, AlpacaError
from .config import settings
from .timeutil import ET, exit_deadline, now_utc, parse_ts, today_et


def spy_price(alp: Alpaca) -> float | None:
    try:
        return alp.last_price("SPY")
    except Exception:  # noqa: BLE001
        return None


def trading_days(alp: Alpaca, start: date, days: int = 20) -> list[date]:
    cal = alp.calendar(start, start + timedelta(days=days))
    return [date.fromisoformat(c["date"]) for c in cal]


def enter(db, alp: Alpaca, *, symbol: str, sizing: risk.Sizing, reason: str, urls: list[str],
          source_key: str, confidence: float, score: float, rules: dict, rules_version: int,
          decision_id: int) -> int:
    deadline = exit_deadline(today_et(), trading_days(alp, today_et()), rules["max_hold_days"])
    trade_id = db.insert("trades", {
        "symbol": symbol, "qty": sizing.qty, "status": "dry_run" if settings.dry_run else "pending",
        "take_profit": sizing.take_profit, "stop_loss": sizing.stop_loss, "exit_deadline": deadline,
        "reason": reason, "news_urls": urls, "source_key": source_key, "confidence": confidence,
        "score": score, "rules_version": rules_version, "decision_id": decision_id,
        "dry_run": settings.dry_run, "entry_submitted_at": now_utc(),
    })
    if settings.dry_run:
        return trade_id
    payload = {
        "symbol": symbol, "qty": str(sizing.qty), "side": "buy", "type": "market",
        "time_in_force": "gtc", "order_class": "bracket",
        "take_profit": {"limit_price": f"{sizing.take_profit:.2f}"},
        "stop_loss": {"stop_price": f"{sizing.stop_loss:.2f}"},
        "client_order_id": f"anch-{trade_id}-entry-{int(time.time())}",
    }
    try:
        order, rid = alp.submit(payload)
    except AlpacaError as e:
        db.update("trades", trade_id, {"status": "cancelled", "exit_reason": f"order rejected: {e.body[:200]}",
                                       "entry_request_id": e.request_id})
        db.insert("orders", {"trade_id": trade_id, "request_id": e.request_id, "kind": "entry", "symbol": symbol,
                             "side": "buy", "qty": sizing.qty, "payload": payload, "status": "rejected"})
        return trade_id
    db.update("trades", trade_id, {"entry_order_id": order["id"], "entry_request_id": rid})
    db.insert("orders", {"trade_id": trade_id, "alpaca_order_id": order["id"], "request_id": rid, "kind": "entry",
                         "symbol": symbol, "side": "buy", "qty": sizing.qty, "payload": payload,
                         "status": order.get("status")})
    return trade_id


def close_trade(db, alp: Alpaca, trade: dict, reason: str) -> bool:
    if settings.dry_run or trade.get("dry_run"):
        return False
    try:
        order, rid = alp.close_position(trade["symbol"])
    except AlpacaError as e:
        if e.status == 404:  # position already gone (e.g. stop-loss filled)
            return False
        raise
    db.update("trades", trade["id"], {"exit_order_id": order.get("id"), "exit_reason": reason})
    db.insert("orders", {"trade_id": trade["id"], "alpaca_order_id": order.get("id"), "request_id": rid,
                         "kind": "exit", "symbol": trade["symbol"], "side": "sell", "qty": order.get("qty"),
                         "payload": {"reason": reason}, "status": order.get("status")})
    return True


def _exit_reason_from_legs(alp: Alpaca, trade: dict, db=None) -> str:
    if trade.get("exit_reason"):
        return trade["exit_reason"]
    if db is not None and db.val("select 1 from orders where trade_id = %s and kind = 'trail' limit 1", trade["id"]):
        return "trailing_stop"
    try:
        parent = alp.order(trade["entry_order_id"])
    except AlpacaError:
        return "external"
    for leg in parent.get("legs") or []:
        if leg.get("status") == "filled":
            return "take_profit" if leg.get("type") == "limit" else "stop_loss"
    return "protective_order"


def reconcile(db, alp: Alpaca) -> dict:
    """Bring the trades table in line with what actually happened at the broker."""
    changed = {"opened": 0, "closed": 0, "cancelled": 0, "learned": []}
    held = {p["symbol"]: p for p in alp.positions()}

    for t in db.all("select * from trades where status = 'pending' and entry_order_id is not null"):
        o = alp.order(t["entry_order_id"])
        filled = float(o.get("filled_qty") or 0)
        if o["status"] == "filled" or (o["status"] in ("canceled", "expired") and filled > 0):
            db.update("trades", t["id"], {
                "status": "open", "qty": filled, "entry_price": float(o["filled_avg_price"]),
                "entry_time": parse_ts(o.get("filled_at")), "spy_entry": spy_price(alp)})
            changed["opened"] += 1
        elif o["status"] in ("canceled", "expired", "rejected"):
            db.update("trades", t["id"], {"status": "cancelled", "exit_reason": f"entry {o['status']}"})
            changed["cancelled"] += 1

    for t in db.all("select * from trades where status = 'open'"):
        if t["symbol"] in held:
            continue
        sells = _sell_fills(alp, t)
        if not sells:
            continue  # fills not visible yet; try next tick
        qty = sum(q for q, _, _ in sells)
        exit_price = sum(q * p for q, p, _ in sells) / qty
        entry = float(t["entry_price"])
        ret = (exit_price / entry - 1) * 100
        spy_exit = spy_price(alp)
        spy_ret = ((spy_exit / float(t["spy_entry"]) - 1) * 100) if spy_exit and t["spy_entry"] else None
        db.update("trades", t["id"], {
            "status": "closed", "exit_price": round(exit_price, 4), "exit_time": max(ts for _, _, ts in sells),
            "exit_reason": _exit_reason_from_legs(alp, t, db),
            "pnl": round(sum(q * p for q, p, _ in sells) - float(t["qty"]) * entry, 2),
            "return_pct": round(ret, 3), "spy_exit": spy_exit,
            "spy_return_pct": round(spy_ret, 3) if spy_ret is not None else None,
        })
        changed["closed"] += 1
        res = learn.update_trust(db, db.one("select * from trades where id = %s", t["id"]))
        if res:
            changed["learned"].append(res)
    return changed


def _sell_fills(alp: Alpaca, t: dict) -> list[tuple[float, float, object]]:
    after = (t["entry_time"] - timedelta(seconds=1)).isoformat() if t["entry_time"] else None
    need = float(t["qty"])
    out = []
    for f in alp.fills(after=after):
        if f.get("symbol") != t["symbol"] or f.get("side") not in ("sell", "sell_short"):
            continue
        q = min(float(f["qty"]), need)
        out.append((q, float(f["price"]), parse_ts(f.get("transaction_time"))))
        need -= q
        if need <= 1e-9:
            break
    return out if need <= 1e-9 else []


def forced_exits(db, alp: Alpaca, rules: dict) -> list[str]:
    """Run near the close: sell anything at its holding limit, or everything at the pilot's end."""
    today = today_et()
    days = trading_days(alp, today - timedelta(days=14), 30)
    end = rules.get("pilot_end_date")
    closed = []
    for t in db.all("select * from trades where status = 'open'"):
        entry_day = (t["entry_time"] or t["entry_submitted_at"]).astimezone(ET).date()
        deadline = min(exit_deadline(entry_day, days, rules["max_hold_days"]), t["exit_deadline"] or date.max)
        reason = None
        if end and today >= date.fromisoformat(end):
            reason = "pilot_end"
        elif today >= deadline:
            reason = "time_limit"
        if reason and close_trade(db, alp, t, reason):
            closed.append(f"{t['symbol']} ({reason})")
    return closed


def trims(db, alp: Alpaca, rules: dict, equity: float) -> list[str]:
    """If a winner grows above the cap, sell the excess and re-protect the rest (brief: no stock > 10%)."""
    done = []
    if settings.dry_run:
        return done
    for p in alp.positions():
        mv, price = float(p["market_value"]), float(p["current_price"])
        n = risk.trim_qty(mv, price, equity, rules)
        if n <= 0:
            continue
        t = db.one("select * from trades where status = 'open' and symbol = %s", p["symbol"])
        alp.cancel_open_orders(p["symbol"])
        o, rid = alp.submit({"symbol": p["symbol"], "qty": str(n), "side": "sell", "type": "market",
                             "time_in_force": "day"})
        db.insert("orders", {"trade_id": t["id"] if t else None, "alpaca_order_id": o["id"], "request_id": rid,
                             "kind": "trim", "symbol": p["symbol"], "side": "sell", "qty": n,
                             "payload": {"reason": "above per-stock cap"}, "status": o.get("status")})
        done.append(f"{p['symbol']} -{n}")
    if done:
        time.sleep(2)
        ensure_protection(db, alp)
    return done


def trail_decision(entry: float, price: float, peak: float, start_pct: float, trail_pct: float) -> str:
    """'wait' until the position has been up start_pct; then 'trail' (hand it to a trailing stop), or
    'sell' if it has already fallen trail_pct from its peak between two runs and is still above the entry
    price (a trailing stop only ever locks in a gain; a position back below entry keeps its fixed stop)."""
    if not start_pct or not trail_pct or entry <= 0:
        return "wait"
    peak = max(peak, price)
    if peak < entry * (1 + start_pct):
        return "wait"
    if price <= peak * (1 - trail_pct):
        return "sell" if price > entry else "wait"
    return "trail"


def _peak_since(alp: Alpaca, symbol: str, since) -> float:
    try:
        r = alp.data_get("/v2/stocks/bars", symbols=symbol, timeframe="1Min", feed="iex", limit=10000,
                         start=since.strftime("%Y-%m-%dT%H:%M:%SZ"))
        return max((b["h"] for b in (r.get("bars") or {}).get(symbol, [])), default=0.0)
    except Exception:  # noqa: BLE001
        return 0.0


def trail_winners(db, alp: Alpaca, rules: dict) -> list[str]:
    """Once a position is up trail_start_pct, replace its fixed stop and target with a broker-side
    trailing stop trail_pct below the peak: it keeps rising with the price and sells when it turns."""
    start, trail = float(rules.get("trail_start_pct") or 0), float(rules.get("trail_pct") or 0)
    done = []
    if settings.dry_run or not start or not trail:
        return done
    held = {p["symbol"]: p for p in alp.positions()}
    for t in db.all("select * from trades where status = 'open' and entry_price is not null"):
        p = held.get(t["symbol"])
        if not p:
            continue
        sells = [o for o in alp.orders("open", symbols=t["symbol"], nested=False) if o["side"] == "sell"]
        if any(o.get("type") == "trailing_stop" for o in sells):
            continue
        entry, price = float(t["entry_price"]), float(p["current_price"])
        peak = max(price, _peak_since(alp, t["symbol"], t["entry_time"] or t["entry_submitted_at"]))
        what = trail_decision(entry, price, peak, start, trail)
        if what == "wait":
            continue
        if what == "sell":
            if close_trade(db, alp, t, "trailing_stop"):
                db.insert("orders", {"trade_id": t["id"], "kind": "trail", "symbol": t["symbol"], "side": "sell",
                                     "payload": {"peak": peak, "price": price, "sold_at_once": True}})
                done.append(f"{t['symbol']} sold ({(price / entry - 1) * 100:+.2f}%, peak {(peak / entry - 1) * 100:+.2f}%)")
            continue
        qty = int(float(p["qty"]))
        alp.cancel_open_orders(t["symbol"])
        payload = {"symbol": t["symbol"], "qty": str(qty), "side": "sell", "type": "trailing_stop",
                   "trail_percent": f"{trail * 100:g}", "time_in_force": "gtc"}
        for attempt in range(4):
            try:
                o, rid = alp.submit(payload)
                break
            except AlpacaError as e:
                if e.status in (403, 422) and attempt < 3:  # shares still held by the cancelling orders
                    time.sleep(1.5)
                    continue
                o = None  # leave it: ensure_protection puts the fixed stop and target back this run
                break
        if not o:
            continue
        db.insert("orders", {"trade_id": t["id"], "alpaca_order_id": o["id"], "request_id": rid, "kind": "trail",
                             "symbol": t["symbol"], "side": "sell", "qty": qty,
                             "payload": {**payload, "peak": peak, "price": price}, "status": o.get("status")})
        done.append(f"{t['symbol']} trailing ({(price / entry - 1) * 100:+.2f}%)")
    return done


def ensure_protection(db, alp: Alpaca) -> list[str]:
    """Every open position must have a stop-loss and take-profit order at the broker."""
    fixed = []
    if settings.dry_run:
        return fixed
    held = {p["symbol"]: p for p in alp.positions()}
    for t in db.all("select * from trades where status = 'open'"):
        p = held.get(t["symbol"])
        if not p:
            continue
        open_sells = [o for o in alp.orders("open", symbols=t["symbol"], nested=False) if o["side"] == "sell"]
        if open_sells:
            continue
        qty = int(float(p["qty_available"] if p.get("qty_available") else p["qty"]))
        if qty <= 0:
            continue
        try:
            o, rid = alp.submit({
                "symbol": t["symbol"], "qty": str(qty), "side": "sell", "type": "limit",
                "time_in_force": "gtc", "order_class": "oco",
                "take_profit": {"limit_price": f"{float(t['take_profit']):.2f}"},
                "stop_loss": {"stop_price": f"{float(t['stop_loss']):.2f}"},
            })
            db.insert("orders", {"trade_id": t["id"], "alpaca_order_id": o["id"], "request_id": rid,
                                 "kind": "protect", "symbol": t["symbol"], "side": "sell", "qty": qty,
                                 "payload": {"oco": True}, "status": o.get("status")})
            fixed.append(t["symbol"])
        except AlpacaError as e:
            # price already beyond a level: close instead of leaving it unprotected
            if e.status == 422:
                close_trade(db, alp, t, "stop_loss" if float(p["current_price"]) <= float(t["stop_loss"]) else "take_profit")
                fixed.append(f"{t['symbol']} closed")
    return fixed


def snapshot_equity(db, alp: Alpaca) -> dict:
    acct = alp.account()
    positions = [{"symbol": p["symbol"], "qty": float(p["qty"]), "market_value": float(p["market_value"]),
                  "avg_entry_price": float(p["avg_entry_price"]), "current_price": float(p["current_price"]),
                  "unrealized_pl": float(p["unrealized_pl"]), "unrealized_plpc": float(p["unrealized_plpc"])}
                 for p in alp.positions()]
    row = {"equity": float(acct["equity"]), "cash": float(acct["cash"]),
           "long_value": float(acct.get("long_market_value") or 0), "spy_price": spy_price(alp),
           "positions": {"items": positions}}
    db.insert("equity_snapshots", row)
    try:
        db.kv_set("broker_orders", broker_orders(alp))
    except Exception as e:  # the mirror is for the dashboard only; never block a tick on it
        print("broker order mirror failed:", e)
    return acct


def _order_row(o: dict, parent: str | None = None) -> dict:
    num = lambda v: float(v) if v not in (None, "") else None
    return {
        "id": o["id"], "parent": parent, "symbol": o.get("symbol"), "side": o.get("side"),
        "type": o.get("type"), "order_class": o.get("order_class") or "simple",
        "qty": num(o.get("qty")), "filled_qty": num(o.get("filled_qty")),
        "limit_price": num(o.get("limit_price")), "stop_price": num(o.get("stop_price")),
        "filled_avg_price": num(o.get("filled_avg_price")), "status": o.get("status"),
        "submitted_at": o.get("submitted_at"), "filled_at": o.get("filled_at"),
        "client_order_id": o.get("client_order_id"),
    }


def broker_orders(alp: Alpaca, limit: int = 500) -> list[dict]:
    """Exactly what the paper account shows: every order (newest first), with bracket legs flattened."""
    out = []
    for o in alp.orders(status="all", nested=True, limit=limit):
        out.append(_order_row(o))
        for leg in o.get("legs") or []:
            out.append(_order_row(leg, parent=o["id"]))
    return out
