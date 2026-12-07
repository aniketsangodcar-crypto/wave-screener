"""Parameterised momentum research engine. Never touches screener.config or the live books.

The CONTROL variant reproduces the production rotation exactly (same score, eligibility, buffer, regime, costs,
tax and cash rate); every other variant changes one or two knobs. Accounting (fills, costs, tax, interest) is the
production code in screener.rotation, so results are comparable.

Params (all optional, defaults = production):
  lookbacks   months used in the score, e.g. [6, 12] (prod), [3], [12], [3, 6, 12]
  vol_adjust  divide each return by 1-year volatility (prod True)
  skip_month  measure returns up to one month ago (classic 12-1 momentum)
  rs_bench    "n500": score on return minus Nifty 500 return (relative strength)
  trend       "sma200" (prod) | "none" | "stack" (close > 50-DMA > 200-DMA)
  n           holdings (prod 20)          retain   keep a holding while rank <= retain (prod 40 = 2 x 20)
  rebalance   "M" (prod) | "Q"            min_turnover  Rs crore 20-day median (prod 5)
  regime      "n50" (prod) | "n500" | "none"            bear_invest  share invested in a bear regime (prod 0.5)
  weighting   "equal" (prod) | "invvol"   extra_slip   added slippage per side (stress test)
"""
import math

import numpy as np
import pandas as pd

from screener import config as C
from screener import rotation as R

CONTROL = {"lookbacks": [6, 12], "vol_adjust": True, "skip_month": False, "rs_bench": None, "trend": "sma200",
           "n": None, "retain": None, "rebalance": "M", "min_turnover": None, "regime": "n50", "bear_invest": None,
           "weighting": "equal", "extra_slip": 0.0}


def resolve(params):
    p = {**CONTROL, **(params or {})}
    p["n"] = int(p["n"] or C.ROT_N)
    p["retain"] = int(p["retain"] or round(C.ROT_BUFFER * p["n"]))
    p["min_turnover"] = C.MIN_TURNOVER_CR if p["min_turnover"] is None else float(p["min_turnover"])
    p["bear_invest"] = C.ROT_BEAR_INVEST if p["bear_invest"] is None else float(p["bear_invest"])
    p["lookbacks"] = sorted(int(m) for m in p["lookbacks"])
    return p


def score(close, turn, p, bench_close=None):
    """Score panel for a parameter set. Uses only data up to each date (rolling / shift only)."""
    skip = 21 if p["skip_month"] else 0
    lr = np.log(close).diff()
    vol = lr.rolling(252, min_periods=200).std() * math.sqrt(252)
    sma200 = close.rolling(200, min_periods=200).mean()
    longest = max(p["lookbacks"]) * 21 + skip
    elig = (close >= C.MIN_PRICE) & (turn >= p["min_turnover"]) & close.shift(longest).notna() & vol.notna()
    if p["trend"] == "sma200":
        elig &= close > sma200
    elif p["trend"] == "stack":
        elig &= (close > close.rolling(50, min_periods=50).mean()) & (close.rolling(50, min_periods=50).mean() > sma200)

    def z(x):
        x = x.where(elig)
        return x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1), axis=0)
    parts = []
    for m in p["lookbacks"]:
        k = m * 21                                   # 6 -> 126, 12 -> 252 sessions, as in production
        r = close.shift(skip) / close.shift(skip + k) - 1
        if p["rs_bench"] and bench_close is not None:
            b = bench_close.reindex(close.index).ffill()
            r = r.sub(b.shift(skip) / b.shift(skip + k) - 1, axis=0)
        parts.append(z(r / vol) if p["vol_adjust"] else z(r))
    return (sum(parts) / len(parts)).where(elig), vol


def rebalance_days(dates, freq):
    first = R.signal_days(dates)
    if freq == "Q":
        return {d for d in first if d.month in (1, 4, 7, 10)}
    return first


def _execute(st, opens_row, d, closes_prev, order, vol_row, p):
    """Production execute() plus optional inverse-volatility weights and extra slippage."""
    tgt = order["targets"]
    slip = p["extra_slip"]
    for s in list(st["pos"]):
        if s not in tgt:
            px = opens_row.get(s)
            px = closes_prev.get(s) if px is None or pd.isna(px) else px
            if px is not None and pd.notna(px):
                R._sell(st, s, float(px) * (1 - slip), d, "dropped out")
    op = lambda s, q: float(opens_row.get(s)) if pd.notna(opens_row.get(s, np.nan)) else q["price"]  # noqa: E731
    eq = st["cash"] + sum(q["qty"] * op(s, q) for s, q in st["pos"].items())
    budget = eq * order["invest"]
    if p["weighting"] == "invvol":
        iv = {s: 1 / vol_row.get(s) for s in tgt if pd.notna(vol_row.get(s, np.nan)) and vol_row.get(s) > 0}
        tot = sum(iv.values()) or 1
        w = {s: iv.get(s, 0) / tot for s in tgt}
    else:
        w = {s: 1 / max(1, len(tgt)) for s in tgt}
    room = budget - (eq - st["cash"])
    for s in tgt:
        slot = budget * w.get(s, 0)
        if s in st["pos"] or slot <= 0 or room < slot * 0.5:
            continue
        px = opens_row.get(s)
        if px is None or pd.isna(px):
            continue
        R._buy(st, s, float(px) * (1 + slip), d, min(slot, room), "entered")
        room = budget - (eq - st["cash"])
    if order["invest"] < 1:
        for s, q in list(st["pos"].items()):
            px = opens_row.get(s)
            slot = budget * w.get(s, 1 / max(1, len(tgt)))
            if px is None or pd.isna(px):
                continue
            over = q["qty"] * float(px) - slot
            if over > slot * 0.25 and math.floor(over / float(px)) > 0:
                R._sell(st, s, float(px) * (1 - slip), d, "bear trim", math.floor(over / float(px)))


def simulate(panels, n50, params=None, start=None, end=None, n500=None):
    """panels = (close, open, turnover). Returns dict(equity DataFrame, trades, ledger, taxes, params)."""
    p = resolve(params)
    close, opn, turn = panels
    sc, vol = score(close, turn, p, n500["Close"] if (p["rs_bench"] and n500 is not None) else None)
    regime_src = {"n50": n50, "n500": n500}.get(p["regime"])
    st = R.new_state(C.ROT_CAPITAL)
    dates = [d for d in close.index if (start is None or d >= start) and (end is None or d <= end)]
    sig = rebalance_days(dates, p["rebalance"])
    prev, curve, pending = None, [], None
    for i, d in enumerate(dates):
        R.accrue_and_tax(st, d, prev)
        if pending:
            _execute(st, opn.loc[d], d, close.iloc[close.index.get_loc(d) - 1], pending, vol.loc[d], p)
            pending = None
        eq = R.equity(st, close.loc[d])
        curve.append((d, eq, (eq - st["cash"]) / eq if eq else 0.0))
        if d in sig and i < len(dates) - 1:
            is_bear = bool(regime_src is not None and R.bear(regime_src["Close"], d))
            tg, _ = R.targets(sc.loc[d], list(st["pos"]), n=p["n"], buffer=p["retain"] / p["n"])
            pending = {"targets": tg, "invest": p["bear_invest"] if is_bear else 1.0}
        prev = d
    eq = pd.DataFrame(curve, columns=["date", "equity", "invested"]).set_index("date")
    return {"equity": eq, "trades": st["trades"], "ledger": st.get("ledger", []), "taxes": st["taxes"],
            "holdings": st["pos"], "params": p}
