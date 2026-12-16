"""The pilot's conditions as data. Karthik's emails change these values; code enforces them.

Each rule has a type, safe bounds and a 'risk direction' so we know whether a change makes the
pilot riskier (needs a clear Karthik) or safer (can be applied at once).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

DEFAULT_RULES: dict[str, Any] = {
    "trading_enabled": True,
    "max_position_pct": 0.08,      # size at entry (scaled down for weaker ideas)
    "hard_cap_pct": 0.10,          # brief: no single stock above 10% of the portfolio
    "trim_above_pct": 0.095,       # trim back if a position drifts above this
    "min_cash_pct": 0.15,          # always keep this much cash: brief says never run out of cash
    "max_open_positions": 10,
    "max_new_trades_per_day": 8,
    "stop_loss_pct": 0.04,
    "take_profit_pct": 0.06,
    "trail_start_pct": 0.0,        # once a position is up this much, swap its stop for a trailing stop (0 = off)
    "trail_pct": 0.01,             # the trailing stop sits this far below the highest price since then
    "max_hold_days": 3,            # brief: sold within three trading days (entry day = day 1)
    "min_price": 5.0,
    "min_score": 0.45,             # confidence x source trust needed to buy
    "min_source_trust": 0.35,
    "blocked_symbols": [],
    "allowed_symbols": [],         # empty = any
    "pilot_end_date": None,                # no end date is assumed; only set if Karthik emails one (YYYY-MM-DD)
    "extra_instructions": [],      # free-text conditions from Karthik, given to the AI on every decision
}


@dataclass(frozen=True)
class Spec:
    kind: str                 # pct | int | float | bool | date | symbols | text_list
    lo: float | None = None
    hi: float | None = None
    riskier_when: str = "up"  # up | down | n/a
    label: str = ""


SPECS: dict[str, Spec] = {
    "trading_enabled": Spec("bool", riskier_when="up", label="new trades allowed"),
    "max_position_pct": Spec("pct", 0.005, 0.25, "up", "max size per new position"),
    "hard_cap_pct": Spec("pct", 0.01, 0.50, "up", "hard cap per stock"),
    "trim_above_pct": Spec("pct", 0.01, 0.50, "up", "trim positions above"),
    "min_cash_pct": Spec("pct", 0.02, 0.95, "down", "minimum cash kept"),
    "max_open_positions": Spec("int", 0, 30, "up", "max open positions"),
    "max_new_trades_per_day": Spec("int", 0, 30, "up", "max new trades per day"),
    "stop_loss_pct": Spec("pct", 0.005, 0.25, "up", "stop-loss distance"),
    "take_profit_pct": Spec("pct", 0.005, 0.50, "n/a", "take-profit distance"),
    "trail_start_pct": Spec("pct", 0.0, 0.25, "n/a", "trailing stop starts once up"),
    "trail_pct": Spec("pct", 0.002, 0.10, "up", "trailing stop distance below the peak"),
    "max_hold_days": Spec("int", 1, 10, "up", "max holding period (trading days)"),
    "min_price": Spec("float", 0.5, 1000, "down", "minimum share price"),
    "min_score": Spec("float", 0.0, 1.0, "down", "minimum score to buy"),
    "min_source_trust": Spec("float", 0.0, 1.0, "down", "minimum source trust"),
    "blocked_symbols": Spec("symbols", riskier_when="down", label="blocked stocks"),
    "allowed_symbols": Spec("symbols", riskier_when="n/a", label="allowed stocks only"),
    "pilot_end_date": Spec("date", riskier_when="n/a", label="pilot end date"),
    "extra_instructions": Spec("text_list", riskier_when="n/a", label="extra conditions"),
}

_SYMBOL_RE = re.compile(r"^[A-Z][A-Z.]{0,5}$")


class RuleError(ValueError):
    pass


def parse_value(key: str, raw: Any) -> Any:
    """Turn a value from an email (often a string like '5%') into the rule's type, within bounds."""
    if key not in SPECS:
        raise RuleError(f"unknown rule '{key}'")
    spec = SPECS[key]
    if spec.kind == "bool":
        if isinstance(raw, bool):
            return raw
        s = str(raw).strip().lower()
        if s in ("true", "yes", "on", "1", "enable", "enabled", "resume"):
            return True
        if s in ("false", "no", "off", "0", "disable", "disabled", "stop", "pause"):
            return False
        raise RuleError(f"{key}: can't read '{raw}' as yes/no")
    if spec.kind in ("pct", "float", "int"):
        s = str(raw).strip().replace(",", "").replace("$", "")
        is_pct_text = s.endswith("%")
        try:
            num = float(s.rstrip("%").strip())
        except ValueError as e:
            raise RuleError(f"{key}: can't read '{raw}' as a number") from e
        if spec.kind == "pct" and (is_pct_text or num > 1):
            num = num / 100.0
        if spec.kind == "int":
            if num != int(num):
                raise RuleError(f"{key}: must be a whole number")
            num = int(num)
        if spec.lo is not None and num < spec.lo or spec.hi is not None and num > spec.hi:
            raise RuleError(f"{key}: {num} is outside the allowed range {spec.lo}–{spec.hi}")
        return num
    if spec.kind == "date":
        if raw in (None, "", "none", "null"):
            return None
        try:
            return date.fromisoformat(str(raw).strip()[:10]).isoformat()
        except ValueError as e:
            raise RuleError(f"{key}: '{raw}' is not a date (YYYY-MM-DD)") from e
    if spec.kind == "symbols":
        items = raw if isinstance(raw, list) else re.split(r"[,\s]+", str(raw))
        syms = sorted({str(x).strip().upper().lstrip("$") for x in items if str(x).strip()})
        bad = [s for s in syms if not _SYMBOL_RE.match(s)]
        if bad:
            raise RuleError(f"{key}: not ticker symbols: {', '.join(bad)}")
        return syms
    if spec.kind == "text_list":
        items = raw if isinstance(raw, list) else [raw]
        return [str(x).strip()[:300] for x in items if str(x).strip()]
    raise RuleError(f"{key}: unsupported kind")


def merge(current: dict, changes: dict) -> dict:
    """Apply parsed changes. List rules (blocked/allowed symbols, extra instructions) are replaced
    by the full new list, so the classifier is always given the current list to edit."""
    new = dict(DEFAULT_RULES)
    new.update(current)
    new.update(changes)
    validate(new)
    return new


def validate(r: dict) -> None:
    if r["hard_cap_pct"] < r["max_position_pct"]:
        r["max_position_pct"] = r["hard_cap_pct"]
    if r["trim_above_pct"] > r["hard_cap_pct"]:
        r["trim_above_pct"] = r["hard_cap_pct"]
    if r["trim_above_pct"] < r["max_position_pct"]:
        r["trim_above_pct"] = min(r["hard_cap_pct"], r["max_position_pct"] + 0.01)
    # Never let positions plus the cash floor exceed the account: keeps "never run out of cash" true.
    if r["min_cash_pct"] < 0.02:
        raise RuleError("min_cash_pct below 2% would risk running out of cash")


def riskier_keys(old: dict, changes: dict) -> list[str]:
    """Which changes make the pilot riskier than it is now."""
    out = []
    for k, v in changes.items():
        spec = SPECS.get(k)
        if not spec or spec.riskier_when == "n/a":
            continue
        before = old.get(k)
        if spec.kind == "symbols":
            # removing symbols from the blocked list is riskier
            if k == "blocked_symbols" and set(before or []) - set(v):
                out.append(k)
            continue
        if spec.kind == "bool":
            if bool(v) and not bool(before):
                out.append(k)
            continue
        if before is None:
            continue
        if (spec.riskier_when == "up" and v > before) or (spec.riskier_when == "down" and v < before):
            out.append(k)
    return out


def describe_change(key: str, before: Any, after: Any) -> str:
    spec = SPECS.get(key, Spec("text_list"))
    label = spec.label or key

    def fmt(v: Any) -> str:
        if v is None or v == []:
            return "none"
        if spec.kind == "pct":
            return f"{v * 100:g}%"
        if spec.kind == "bool":
            return "yes" if v else "no"
        if isinstance(v, list):
            return ", ".join(map(str, v))
        return str(v)

    if spec.kind == "text_list":
        added = [x for x in (after or []) if x not in (before or [])]
        removed = [x for x in (before or []) if x not in (after or [])]
        parts = [f'added "{x}"' for x in added] + [f'removed "{x}"' for x in removed]
        return f"{label}: {'; '.join(parts) or 'no change'}"
    return f"{label}: {fmt(before)} → {fmt(after)}"
