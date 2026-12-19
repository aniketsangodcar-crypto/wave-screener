"""Data quality: completed candles only, freshness and gap checks, and a summary for the site.
Rule: a stock whose data is stale, incomplete or suspect can never produce a BUY."""
from collections import Counter
from datetime import datetime, time, timedelta, timezone

import numpy as np

IST = timezone(timedelta(hours=5, minutes=30))
CLOSE_DONE = time(15, 40)          # NSE closes 15:30; give the feed 10 minutes


def completed(prices, now=None):
    """Drop today's still-forming candle on runs during market hours, so signals use finished bars only."""
    now = now or datetime.now(IST)
    today = now.date()
    live = now.weekday() < 5 and now.time() < CLOSE_DONE
    out, dropped = {}, 0
    for s, df in prices.items():
        if df is None or not len(df):
            continue
        if live and df.index[-1].date() >= today:
            df = df.iloc[:-1]
            dropped += 1
        out[s] = df
    return out, {"intraday_run": live, "partial_bars_dropped": dropped}


def check(prices, now=None):
    """Per-stock status: ok / stale / incomplete / suspect."""
    now = now or datetime.now(IST)
    lasts = {s: df.index[-1].date() for s, df in prices.items() if df is not None and len(df)}
    session = Counter(lasts.values()).most_common(1)[0][0] if lasts else None
    from core import calendar as xcal                       # defect 1: a market-wide missing day is still stale
    expected = xcal.expected_session(now)
    ref = max(session, expected) if session else expected
    per = {}
    for s, df in prices.items():
        if df is None or not len(df):
            per[s] = {"status": "missing", "last_bar": None}
            continue
        tail = df.tail(60)
        last = df.index[-1].date()
        st, note = "ok", ""
        if last < ref:
            lag = xcal.sessions_between(last, ref)
            st, note = "stale", f"last candle {last} ({lag} session{'s' if lag != 1 else ''} behind {ref})"
        elif tail[["Open", "High", "Low", "Close"]].isna().any().any() or (tail["Volume"].fillna(0) <= 0).sum() > 3:
            st, note = "incomplete", "missing prices or zero-volume days in the last 60 sessions"
        elif len(df) < 210:
            st, note = "incomplete", f"only {len(df)} sessions of history"
        else:
            jump = (tail["Close"].pct_change().abs() > 0.35).any()
            if jump:
                st, note = "suspect", "a >35% one-day move in the last 60 sessions (possible unadjusted corporate action)"
        per[s] = {"status": st, "last_bar": str(last), "note": note}
    counts = Counter(v["status"] for v in per.values())
    return {"session_date": str(session) if session else None, "expected_session": str(expected), "checked_at": now.strftime("%Y-%m-%d %H:%M IST"),
            "counts": dict(counts), "per": per, "source": "Yahoo Finance (yfinance), daily, split/bonus adjusted"}
