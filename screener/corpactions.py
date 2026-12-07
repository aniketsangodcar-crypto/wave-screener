"""Split / bonus handling for the live books (rotation and long-term).

Yahoo back-adjusts a stock's whole price history after a split or bonus. A book that keeps the old quantity would
then show a fake crash (and the long-term 40% safety net would sell it). Each position stores a reference close
(`ref` = {date, close}) every run. On the next run the same day's close is looked up again: if Yahoo has rescaled it by
a split/bonus ratio, quantity is scaled up and price down by that ratio. Cost basis (rupees paid) never changes; the
original entry price and quantity are kept in orig_price / orig_qty, and the event is logged in st["corp_actions"].
A small change that is not a split/bonus ratio (dividend adjustment) only re-bases the reference.
"""
from fractions import Fraction

import pandas as pd


def _ratios():
    """Share multipliers seen on NSE: splits 1:2/3/4/5/10 and bonus issues up to 4:1 (b new for every a held)."""
    out = {Fraction(n, 1) for n in (2, 3, 4, 5, 10)}
    for a in (1, 2, 3, 4, 5, 10):
        for b in (1, 2, 3, 4):
            f = Fraction(a + b, a)
            if f >= Fraction(11, 10):
                out.add(f)
    return sorted(out)


RATIOS = _ratios()


def match_ratio(r, tol=0.015):
    """r = new_close / old_close for the same day. Returns the share multiplier (Fraction) or None."""
    if not r or r <= 0 or r > 0.92:
        return None
    m = 1 / r
    best = min(RATIOS, key=lambda f: abs(float(f) - m))
    return best if abs(float(best) - m) / m <= tol else None


def adjust(st, close_on, today):
    """close_on(sym, date_str) -> float | None (Yahoo's current, re-adjusted close for that day)."""
    events = []
    for sym, p in st.get("pos", {}).items():
        ref = p.get("ref")
        if not ref or not ref.get("close"):
            continue
        now = close_on(sym, ref["date"])
        if now is None or now != now:
            continue
        f = match_ratio(now / ref["close"])
        if f is None:
            continue
        mult = float(f)
        old_q, old_p = p["qty"], p["price"]
        p.setdefault("orig_qty", old_q)
        p.setdefault("orig_price", old_p)
        p["qty"] = int(round(old_q * mult))
        p["price"] = old_p / mult
        p["ref"] = {"date": ref["date"], "close": now}
        ev = {"date": today, "symbol": sym, "ratio": f"{f.numerator}:{f.denominator}", "multiplier": round(mult, 6),
              "qty_before": old_q, "qty_after": p["qty"], "price_before": round(old_p, 4), "price_after": round(p["price"], 4),
              "note": "split/bonus detected from Yahoo re-adjusted history; cost basis unchanged"}
        st.setdefault("corp_actions", []).append(ev)
        events.append(ev)
    return events


def set_refs(st, last_close):
    """last_close(sym) -> (date_str, close) | None. Stores today's reference for the next run."""
    for sym, p in st.get("pos", {}).items():
        lc = last_close(sym)
        if lc and lc[1] == lc[1] and lc[1]:
            p["ref"] = {"date": lc[0], "close": round(float(lc[1]), 4)}


def from_panel(close):
    """Lookup helpers over a dates x symbols close panel."""
    def close_on(sym, ds):
        if sym not in close:
            return None
        try:
            v = close.at[pd.Timestamp(ds), sym]
        except KeyError:
            return None
        return float(v) if pd.notna(v) else None

    def last_close(sym):
        if sym not in close:
            return None
        s = close[sym].dropna()
        return (str(s.index[-1].date()), float(s.iloc[-1])) if len(s) else None
    return close_on, last_close


def from_frames(prices):
    """Lookup helpers over {sym: OHLC DataFrame}."""
    def close_on(sym, ds):
        df = prices.get(sym)
        if df is None:
            return None
        try:
            v = df.loc[pd.Timestamp(ds), "Close"]
        except KeyError:
            return None
        if isinstance(v, pd.Series):
            v = v.iloc[-1]
        return float(v) if pd.notna(v) else None

    def last_close(sym):
        df = prices.get(sym)
        if df is None or not len(df):
            return None
        s = df["Close"].dropna()
        return (str(s.index[-1].date()), float(s.iloc[-1])) if len(s) else None
    return close_on, last_close
