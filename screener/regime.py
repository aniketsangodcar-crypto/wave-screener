"""Market regime from Nifty 50, Nifty 500 and breadth, computed per date (no hindsight)."""
import pandas as pd

from . import config as C
from .indicators import ema, sma

STATES = ["Strong bearish", "Bearish", "Sideways", "Bullish", "Strong bullish"]

# How the strategy adapts. size = multiplier on risk per trade; slots = share of MAX_POSITIONS usable.
RULES = {
    "Strong bullish": {"allow": True, "size": 1.0, "slots": 1.0, "min_score": None, "strict": False},
    "Bullish":        {"allow": True, "size": 1.0, "slots": 1.0, "min_score": None, "strict": False},
    "Sideways":       {"allow": True, "size": 0.75, "slots": 0.75, "min_score": None, "strict": True},
    "Bearish":        {"allow": True, "size": 0.5, "slots": 0.5, "min_score": "strong", "strict": True},
    "Strong bearish": {"allow": False, "size": 0.0, "slots": 0.0, "min_score": None, "strict": True},
}


def _index_points(c):
    """0-4 trend points for one index series."""
    e20, e50, s200 = ema(c, 20), ema(c, 50), sma(c, 200)
    pts = (c > e50).astype(int) + (c > s200).astype(int) + (s200 > s200.shift(20)).astype(int) + (e20 > e50).astype(int)
    return pts.where(s200.notna())


def series(nifty50, nifty500=None, breadth=None):
    """DataFrame indexed by date: score (-2..10), state, and the inputs used."""
    c50 = nifty50["Close"]
    p50 = _index_points(c50)
    if nifty500 is not None and len(nifty500) > 200:
        p500 = _index_points(nifty500["Close"]).reindex(p50.index).ffill()
        src = "Nifty 50 + Nifty 500"
    else:
        p500 = p50
        src = "Nifty 50 only (Nifty 500 unavailable)"
    b = breadth.reindex(p50.index).ffill() if breadth is not None else pd.Series(50.0, index=p50.index)
    bpts = pd.Series(0, index=p50.index)
    bpts = bpts.mask(b > 50, 1).mask(b > 65, 2).mask(b < 50, -1).mask(b < 35, -2)
    score = p50 + p500 + bpts
    state = pd.cut(score, bins=[-99, 0.5, 2.5, 5.5, 8.5, 99], labels=STATES).astype(object)
    out = pd.DataFrame({"score": score, "state": state, "n50_pts": p50, "n500_pts": p500, "breadth": b})
    out.attrs["source"] = src
    return out.dropna(subset=["score"])


def breadth_series(frames):
    """% of stocks above their 50-day SMA on each date, from per-stock indicator frames."""
    above = pd.DataFrame({s: (f["close"] > f["sma50"]).where(f["sma50"].notna()) for s, f in frames.items()})
    return (above.mean(axis=1) * 100).dropna()


def rules(state):
    return RULES.get(state, RULES["Sideways"])


def snapshot(reg):
    if reg is None or not len(reg):
        return {"state": "Unknown", "score": None}
    last = reg.iloc[-1]
    r = rules(last["state"])
    return {"state": last["state"], "score": int(last["score"]), "breadth": round(float(last["breadth"]), 1),
            "date": str(reg.index[-1].date()), "source": reg.attrs.get("source", ""),
            "allow_new": r["allow"], "size_mult": r["size"], "max_positions": int(C.MAX_POSITIONS * r["slots"]),
            "history": [{"d": str(i.date()), "s": int(v)} for i, v in reg["score"].tail(250).items()]}
