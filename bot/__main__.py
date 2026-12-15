"""Command line: python -m bot <command>

  setup [--configure-account]   create tables, seed sources/families/rules; optionally make the
                                Alpaca account cash-only (no margin, no shorting)
  tick                          one scheduled run (what GitHub Actions calls)
  report --preview              print the daily report without sending it
  status                        quick health check
  reset-db --yes                wipe trading records (before the real window starts)
"""
from __future__ import annotations

import json
import sys

from .alpaca import Alpaca
from .config import settings
from .db import DB


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "tick"
    if cmd == "tick":
        from .tick import tick
        print(json.dumps(tick(), default=str, indent=1))
        return 0
    settings.check()
    db = DB()
    alp = Alpaca(db)
    if cmd == "setup":
        from .tick import setup
        print(json.dumps(setup(db, alp, configure_account="--configure-account" in argv), default=str, indent=1))
    elif cmd == "report":
        from . import report
        if "--preview" in argv:
            subject, body = report.build(db, alp)
            print(subject + "\n\n" + body)
        else:
            print(report.send_daily(db, alp))
    elif cmd == "status":
        acct = alp.account()
        cfg = alp.configurations()
        print(json.dumps({
            "paper": acct["account_number"].startswith("PA"), "equity": acct["equity"], "cash": acct["cash"],
            "multiplier": acct.get("multiplier"), "no_shorting": cfg.get("no_shorting"),
            "trades": db.all("select status, count(*) from trades group by status"),
            "last_runs": db.all("select started_at, ok, error from job_runs order by id desc limit 3"),
            "email_enabled": settings.email_enabled, "dry_run": settings.dry_run,
        }, default=str, indent=1))
    elif cmd == "reset-db":
        if "--yes" not in argv:
            print("Refusing without --yes")
            return 1
        db.run("truncate decisions, trades, orders, api_calls, equity_snapshots, emails, llm_calls, job_runs, "
               "news_items, source_trust_history restart identity")
        db.run("delete from rules")
        db.run("delete from sources")
        db.run("delete from kv")
        print("Trading records wiped. Run `python -m bot setup` next.")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
