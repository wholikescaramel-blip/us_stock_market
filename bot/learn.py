"""Source trust learning (brief: a source that keeps leading it wrong counts for less over time).

Each source keeps a Beta(alpha, beta) count. A closed trade is a success for its source if the
stock beat the S&P 500 (SPY) over the holding period, otherwise a failure. trust = a / (a + b).
"""
from __future__ import annotations


def outcome(return_pct: float | None, spy_return_pct: float | None) -> str | None:
    if return_pct is None:
        return None
    excess = return_pct - (spy_return_pct or 0.0)
    return "success" if excess > 0 else "failure"


def update_trust(db, trade: dict) -> dict | None:
    src = trade.get("source_key")
    res = outcome(trade.get("return_pct"), trade.get("spy_return_pct"))
    if not src or not res:
        return None
    row = db.one("select alpha, beta from sources where key = %s", src)
    if not row:
        return None
    a = float(row["alpha"]) + (1 if res == "success" else 0)
    b = float(row["beta"]) + (1 if res == "failure" else 0)
    trust = round(a / (a + b), 4)
    db.run("update sources set alpha = %s, beta = %s, trust = %s, updated_at = now() where key = %s", a, b, trust, src)
    db.insert("source_trust_history", {"source_key": src, "trust": trust, "alpha": a, "beta": b,
                                       "trade_id": trade["id"], "outcome": res})
    return {"source": src, "outcome": res, "trust": trust}


def trust_map(db) -> dict[str, float]:
    return {r["key"]: float(r["trust"]) for r in db.all("select key, trust from sources")}
