"""One 'tick': wake up, see what time it is in the market, do whatever is due, go back to sleep.
Runs every ~15 minutes. A missed or late run simply catches up on the next one."""
from __future__ import annotations

import traceback
from datetime import timedelta

from . import decide, execute, inbox, learn, news, passes, report, risk
from .alpaca import Alpaca, price_from_snapshot
from .config import settings
from .db import DB
from .llm import BudgetExceeded, Gemini, LLMError
from .timeutil import now_et, now_utc, session_bounds, today_et

FAMILIES = [  # fictional client families and their share of the pooled portfolio (sums to 100%)
    ("krishnan", "Krishnan family", 12.0), ("raman", "Raman family", 10.0),
    ("sundaram", "Sundaram family", 9.5), ("natarajan", "Natarajan family", 9.0),
    ("venkatesh", "Venkatesh family", 8.5), ("raghavan", "Raghavan family", 8.0),
    ("subramanian", "Subramanian family", 7.5), ("murugan", "Murugan family", 7.0),
    ("shanmugam", "Shanmugam family", 6.5), ("balaji", "Balaji family", 6.0),
    ("mohan", "Mohan family", 5.0), ("srinivasan", "Srinivasan family", 4.5),
    ("prakash", "Prakash family", 3.5), ("kumar", "Kumar family", 3.0),
]
SCHEMA_VERSION = 3


def setup(db: DB, alp: Alpaca, configure_account: bool = False) -> dict:
    db.migrate()
    news.seed_sources(db)
    for slug, name, share in FAMILIES:
        db.run("insert into families (slug, name, share_pct) values (%s,%s,%s) on conflict (slug) do nothing",
               slug, name, share)
    inbox.current_rules(db)
    inbox.since_date(db)
    acct = alp.account()
    if db.kv_get("start_equity") is None:
        db.kv_set("start_equity", float(acct["equity"]))
        db.kv_set("start_date", today_et().isoformat())
    out = {"account": acct["account_number"][:2] + "…", "equity": acct["equity"]}
    if configure_account:
        cfg = alp.make_cash_only()
        out["configured"] = {"no_shorting": cfg.get("no_shorting"),
                             "max_margin_multiplier": cfg.get("max_margin_multiplier")}
    db.kv_set("schema_version", SCHEMA_VERSION)
    return out


def _sell_now(db: DB, alp: Alpaca):
    def closer(symbols: list[str]) -> list[str]:
        sold = []
        for t in db.all("select * from trades where status = 'open' and not dry_run"):
            if "ALL" in symbols or t["symbol"] in symbols:
                if execute.close_trade(db, alp, t, "rule_change"):
                    sold.append(t["symbol"])
        return sold
    return closer


def trade_ideas(db: DB, alp: Alpaca, llm: Gemini, rules: dict, version: int, acct: dict) -> dict:
    out = {"bought": [], "skipped": 0, "exited": []}
    trust = learn.trust_map(db)
    held = decide._held_symbols(db)
    cands = decide.candidates(db, trust)

    # Negative news on something we hold: sell rather than wait for the stop-loss.
    for c in cands:
        if c["symbol"] in held and c["downs"]:
            strongest = max(c["downs"], key=lambda i: float(i["triage"].get("strength", 0)))
            if float(strongest["triage"].get("strength", 0)) >= 0.6 and \
                    trust.get(strongest["source_key"], 0.5) >= rules["min_source_trust"]:
                t = db.one("select * from trades where status = 'open' and symbol = %s", c["symbol"])
                if t and execute.close_trade(db, alp, t, "negative_news"):
                    db.insert("decisions", {"symbol": c["symbol"], "news_ids": [strongest["id"]],
                                            "primary_url": strongest["url"], "source_key": strongest["source_key"],
                                            "action": "sell", "stage": "exit", "reason": strongest["triage"].get("why"),
                                            "rules_version": version, "trade_id": t["id"], "dry_run": settings.dry_run})
                    out["exited"].append(c["symbol"])
            decide.mark_decided(db, c)

    keep, dropped = decide.prefilter(alp, cands, held, rules)
    for c, why in dropped:
        _skip(db, c, "triage", why, version, trust)
    if not keep:
        return out

    snaps = alp.snapshots([c["symbol"] for c in keep])
    positions = {p["symbol"]: float(p["market_value"]) for p in alp.positions()}
    today_rows = db.all("select symbol from trades where not dry_run and status != 'cancelled' and "
                        "(created_at at time zone 'America/New_York')::date = %s", today_et())
    pf = risk.Portfolio(equity=float(acct["equity"]), cash=float(acct["cash"]), positions=positions,
                        new_trades_today=len(today_rows), traded_today={r["symbol"] for r in today_rows})

    for c in keep:
        snap = snaps.get(c["symbol"]) or {}
        price = price_from_snapshot(snap)
        if not price:
            _skip(db, c, "risk", "no live price available", version, trust)
            continue
        if price < rules["min_price"]:
            _skip(db, c, "risk", f"price below ${rules['min_price']:g}", version, trust)
            continue
        try:
            j = decide.judge(llm, c, snap, rules)
        except (BudgetExceeded, LLMError):
            break  # leave the news as 'material'; next tick tries again
        src = max(c["items"], key=lambda i: trust.get(i["source_key"], 0.5))["source_key"]
        sc = risk.score(float(j.get("confidence", 0)), c["trust"])
        urls = decide.news_urls(c, trust)
        base = {"symbol": c["symbol"], "news_ids": [i["id"] for i in c["items"]], "primary_url": urls[0],
                "source_key": src, "confidence": j.get("confidence"), "source_trust": c["trust"], "score": sc,
                "expected_move_pct": j.get("expected_move_pct"), "reason": j.get("reason"),
                "model": j.get("_model"), "rules_version": version, "dry_run": settings.dry_run}
        if j.get("action") != "buy":
            db.insert("decisions", {**base, "action": "skip", "stage": "decide",
                                    "skip_reason": j.get("skip_reason") or "AI judged it not worth trading"})
            decide.mark_decided(db, c)
            out["skipped"] += 1
            continue
        sizing = risk.check_buy(c["symbol"], price, sc, c["trust"], rules, pf, today_et(), now_et().hour)
        if not sizing.ok:
            db.insert("decisions", {**base, "action": "skip", "stage": "risk", "skip_reason": sizing.why_not})
            decide.mark_decided(db, c)
            out["skipped"] += 1
            continue
        decision_id = db.insert("decisions", {**base, "action": "buy", "stage": "decide"})
        trade_id = execute.enter(db, alp, symbol=c["symbol"], sizing=sizing, reason=j.get("reason") or "",
                                 urls=urls, source_key=src, confidence=float(j.get("confidence", 0)), score=sc,
                                 rules=rules, rules_version=version, decision_id=decision_id)
        db.update("decisions", decision_id, {"trade_id": trade_id})
        decide.mark_decided(db, c)
        pf.positions[c["symbol"]] = sizing.qty * price
        pf.cash -= sizing.qty * price
        pf.new_trades_today += 1
        pf.traded_today.add(c["symbol"])
        out["bought"].append(f"{c['symbol']} x{sizing.qty}")
    return out


def _skip(db: DB, c: dict, stage: str, why: str, version: int, trust: dict) -> None:
    db.insert("decisions", {"symbol": c["symbol"], "news_ids": [i["id"] for i in c["items"]],
                            "primary_url": c["primary"]["url"], "source_key": c["primary"]["source_key"],
                            "source_trust": c["trust"], "action": "skip", "stage": stage, "skip_reason": why,
                            "reason": c["primary"]["triage"].get("why"), "dry_run": settings.dry_run})
    decide.mark_decided(db, c)


def tick() -> dict:
    settings.check()
    db = DB()
    summary: dict = {"at": now_utc().isoformat(), "dry_run": settings.dry_run}
    with db.lock() as got:
        if not got:
            return {"skipped": "another run is in progress"}
        run_id = db.insert("job_runs", {"phase": "tick"})
        try:
            alp = Alpaca(db)
            llm = Gemini(db)
            if db.kv_get("schema_version") != SCHEMA_VERSION:
                summary["setup"] = setup(db, alp)

            # 1. Email first, so a rule change applies to this very run.
            try:
                summary["inbox"] = inbox.process(db, llm, closer=_sell_now(db, alp))
            except Exception as e:  # noqa: BLE001  (email trouble must not stop trading)
                summary["inbox_error"] = str(e)[:300]
            try:
                summary["other_squads"] = inbox.process_other_squads(db)
            except Exception as e:  # noqa: BLE001
                summary["other_squads_error"] = str(e)[:300]
            version, rules = inbox.current_rules(db)

            # 2. Read the news (any time of day).
            summary["news"] = news.ingest(db, alp)

            now = now_et()
            cal = alp.calendar(now.date(), now.date())
            if cal and cal[0]["date"] == now.date().isoformat():
                open_dt, close_dt = session_bounds(cal[0])
                if open_dt - timedelta(minutes=75) <= now <= close_dt:
                    try:
                        summary["price_screen"] = decide.price_screen(db, alp, rules)
                    except Exception as e:  # noqa: BLE001  (a quote hiccup must not stop screening)
                        summary["price_screen_error"] = str(e)[:300]
                    summary["triage"] = decide.triage(db, llm)
                if now >= open_dt - timedelta(minutes=35):
                    try:
                        summary["report"] = report.send_daily(db, alp)
                    except Exception as e:  # noqa: BLE001
                        summary["report_error"] = str(e)[:300]
                if alp.clock().get("is_open"):
                    summary["reconcile"] = execute.reconcile(db, alp)
                    acct = execute.snapshot_equity(db, alp)
                    if open_dt + timedelta(minutes=5) <= now < close_dt - timedelta(minutes=30):
                        summary["trade"] = trade_ideas(db, alp, llm, rules, version, acct)
                        summary["trims"] = execute.trims(db, alp, rules, float(acct["equity"]))
                        summary["trail"] = execute.trail_winners(db, alp, rules)
                        summary["protect"] = execute.ensure_protection(db, alp)
                    if now >= close_dt - timedelta(minutes=30):
                        summary["forced_exits"] = execute.forced_exits(db, alp, rules)
                elif now >= close_dt + timedelta(minutes=5) and db.kv_get("eod_date") != now.date().isoformat():
                    summary["eod"] = execute.reconcile(db, alp)
                    execute.snapshot_equity(db, alp)
                    try:
                        summary["passes"] = passes.update(db, alp, rules)
                    except Exception as e:  # noqa: BLE001  (measurement must not stop the run)
                        summary["passes_error"] = str(e)[:300]
                    db.kv_set("eod_date", now.date().isoformat())
            db.update("job_runs", run_id, {"finished_at": now_utc(), "ok": True, "summary": summary})
        except Exception as e:  # noqa: BLE001
            db.update("job_runs", run_id, {"finished_at": now_utc(), "ok": False, "summary": summary,
                                           "error": traceback.format_exc()[-1500:]})
            raise
    db.close()
    return summary
