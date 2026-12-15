"""Market time helpers. All trading times are US/Eastern; never hard-code IST."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_et() -> datetime:
    return now_utc().astimezone(ET)


def today_et() -> date:
    return now_et().date()


def parse_ts(s: str | None) -> datetime | None:
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    # Alpaca sometimes returns nanoseconds; trim to microseconds.
    if "." in s:
        head, rest = s.split(".", 1)
        frac = "".join(ch for ch in rest if ch.isdigit())
        tz = rest[len(frac):]
        s = f"{head}.{frac[:6]}{tz}"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def session_bounds(cal_day: dict) -> tuple[datetime, datetime]:
    """Open/close datetimes for one Alpaca calendar entry ({date, open, close} in ET)."""
    d = date.fromisoformat(cal_day["date"])
    o_h, o_m = map(int, cal_day["open"].split(":")[:2])
    c_h, c_m = map(int, cal_day["close"].split(":")[:2])
    return (datetime(d.year, d.month, d.day, o_h, o_m, tzinfo=ET),
            datetime(d.year, d.month, d.day, c_h, c_m, tzinfo=ET))


def exit_deadline(entry_day: date, trading_days: list[date], max_hold_days: int) -> date:
    """Last trading day a position may be held. The entry day counts as day 1 (brief: 'sold within
    three trading days'; we take the cautious reading, flag F3 in DESIGN.md)."""
    future = sorted(d for d in trading_days if d >= entry_day)
    if not future or future[0] != entry_day:
        future = [entry_day] + future
    idx = max(1, max_hold_days) - 1
    return future[min(idx, len(future) - 1)]


def minutes_between(a: datetime, b: datetime) -> float:
    return (b - a) / timedelta(minutes=1)
