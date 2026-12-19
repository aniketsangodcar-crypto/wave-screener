"""NSE trading calendar: which session's candle should exist right now."""
import json
import os
from datetime import date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
CLOSE_DONE = time(15, 40)      # NSE closes 15:30; the day's candle counts as final 10 minutes later
_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "nse_holidays.json")


def holidays(path=_PATH):
    """{year: {date: name}} from config/nse_holidays.json (keys starting with '_' are notes)."""
    with open(path) as f:
        raw = json.load(f)
    return {int(y): {date.fromisoformat(d): n for d, n in v.items()} for y, v in raw.items() if not y.startswith("_")}


def is_trading_day(d, hol=None):
    hol = holidays() if hol is None else hol
    return d.weekday() < 5 and d not in hol.get(d.year, {})


def calendar_known(d, hol=None):
    """False when the holiday list for d's year has not been added yet (weekdays-only fallback)."""
    hol = holidays() if hol is None else hol
    return d.year in hol


def previous_trading_day(d, hol=None):
    hol = holidays() if hol is None else hol
    d -= timedelta(days=1)
    while not is_trading_day(d, hol):
        d -= timedelta(days=1)
    return d


def expected_session(now=None, hol=None):
    """The latest session whose daily candle should be final at `now` (IST)."""
    hol = holidays() if hol is None else hol
    now = (now or datetime.now(IST)).astimezone(IST)
    d = now.date()
    if is_trading_day(d, hol) and now.time() >= CLOSE_DONE:
        return d
    return previous_trading_day(d, hol)


def sessions_between(a, b, hol=None):
    """Trading sessions after a, up to and including b (0 when a >= b)."""
    hol = holidays() if hol is None else hol
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        n += is_trading_day(d, hol)
    return n
