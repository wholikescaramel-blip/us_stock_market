"""The risk engine. Pure functions, no AI, no network: easy to test and impossible to talk around."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date


@dataclass
class Portfolio:
    equity: float
    cash: float
    positions: dict[str, float]          # symbol -> market value
    new_trades_today: int
    traded_today: set[str]


@dataclass
class Sizing:
    ok: bool
    qty: int = 0
    pct: float = 0.0
    take_profit: float = 0.0
    stop_loss: float = 0.0
    why_not: str = ""


SLIPPAGE = 1.01  # assume we may pay up to 1% above the last price


def score(confidence: float, source_trust: float) -> float:
    """AI confidence, discounted by how much we trust the source. A perfectly trusted source keeps the
    full confidence; an untrusted one halves it. (A plain product made almost every idea fail the bar,
    because trust values sit around 0.5-0.75.)"""
    c = max(0.0, min(1.0, confidence))
    t = max(0.0, min(1.0, source_trust))
    return round(c * (0.5 + 0.5 * t), 4)


LAST_DAY_CUTOFF_HOUR_ET = 12


def check_buy(symbol: str, price: float, idea_score: float, source_trust: float, rules: dict,
              pf: Portfolio, today: date, hour_et: int = 0) -> Sizing:
    """Every committee rule is checked here before any buy order is sent."""
    if not rules.get("trading_enabled", True):
        return Sizing(False, why_not="new trades are paused")
    end = rules.get("pilot_end_date")
    if end:
        end_day = date.fromisoformat(end)
        # On the last day, buys are still allowed until noon ET: they are sold before the close and
        # count as completed trades. After that, nothing new is opened.
        if today > end_day or (today == end_day and hour_et >= LAST_DAY_CUTOFF_HOUR_ET):
            return Sizing(False, why_not="the pilot is ending: no new positions")
    if symbol in (rules.get("blocked_symbols") or []):
        return Sizing(False, why_not="stock is on the blocked list")
    allowed = rules.get("allowed_symbols") or []
    if allowed and symbol not in allowed:
        return Sizing(False, why_not="stock is not on the allowed list")
    if symbol in pf.positions:
        return Sizing(False, why_not="already holding this stock")
    if symbol in pf.traded_today:
        return Sizing(False, why_not="already traded this stock today")
    if len(pf.positions) >= rules["max_open_positions"]:
        return Sizing(False, why_not="maximum number of open positions reached")
    if pf.new_trades_today >= rules["max_new_trades_per_day"]:
        return Sizing(False, why_not="daily limit on new trades reached")
    if price < rules["min_price"]:
        return Sizing(False, why_not=f"price below ${rules['min_price']:g}")
    if source_trust < rules["min_source_trust"]:
        return Sizing(False, why_not="source trust too low to act on alone")
    if idea_score < rules["min_score"]:
        return Sizing(False, why_not=f"score {int(idea_score * 1000) / 1000:.3f} below the bar of {rules['min_score']:g}")
    if pf.equity <= 0:
        return Sizing(False, why_not="no equity")

    # Size: weaker ideas get half size, the strongest get the full max_position_pct.
    max_pct = min(rules["max_position_pct"], rules["hard_cap_pct"])
    lo = max_pct / 2
    span = max(1e-9, 1 - rules["min_score"])
    strength = max(0.0, min(1.0, (idea_score - rules["min_score"]) / span))
    pct = lo + (max_pct - lo) * strength
    notional = pf.equity * pct

    # Never touch the cash floor: brief says the account must never run out of cash.
    spendable = pf.cash - pf.equity * rules["min_cash_pct"]
    if spendable <= 0:
        return Sizing(False, why_not="cash is at the minimum buffer")
    notional = min(notional, spendable)

    qty = math.floor(notional / (price * SLIPPAGE))
    if qty < 1:
        return Sizing(False, why_not="position would be smaller than one share")
    # Hard cap check with slippage included.
    while qty > 0 and qty * price * SLIPPAGE > pf.equity * rules["hard_cap_pct"]:
        qty -= 1
    if qty < 1:
        return Sizing(False, why_not="one share would exceed the per-stock cap")

    tp = round(price * (1 + rules["take_profit_pct"]), 2)
    sl = round(price * (1 - rules["stop_loss_pct"]), 2)
    return Sizing(True, qty=qty, pct=round(qty * price / pf.equity, 4), take_profit=tp, stop_loss=sl)


def trim_qty(market_value: float, price: float, equity: float, rules: dict) -> int:
    """Shares to sell so a position that drifted up goes back under the cap."""
    if equity <= 0 or price <= 0:
        return 0
    if market_value <= equity * rules["trim_above_pct"]:
        return 0
    target = equity * rules["max_position_pct"]
    return max(1, math.ceil((market_value - target) / price))
