"""Performance statistics. Returns are net of all costs and slippage."""
import math

import numpy as np
import pandas as pd

RF = 0.065   # annual risk-free (approx. Indian T-bill); idle cash earns 0 in the simulation


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def _streak(flags, val):
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f == val else 0
        best = max(best, cur)
    return best


def summary(res):
    t = [x for x in res["trades"] if x.get("pnl") is not None]
    eq = res["equity"]["equity"] if len(res["equity"]) else pd.Series(dtype=float)
    wins = [x for x in t if x["pnl"] > 0]
    loss = [x for x in t if x["pnl"] <= 0]
    gw, gl = sum(x["pnl"] for x in wins), -sum(x["pnl"] for x in loss)
    out = {"trades": len(t), "win_rate": _r(len(wins) / len(t) * 100, 1) if t else None,
           "avg_win_pct": _r(np.mean([x["pnl_pct"] for x in wins]), 2) if wins else None,
           "avg_loss_pct": _r(np.mean([x["pnl_pct"] for x in loss]), 2) if loss else None,
           "profit_factor": _r(gw / gl, 2) if gl > 0 else None,
           "expectancy_rs": _r(sum(x["pnl"] for x in t) / len(t), 0) if t else None,
           "expectancy_pct": _r(np.mean([x["pnl_pct"] for x in t]), 2) if t else None,
           "avg_hold": _r(np.mean([x["sessions"] for x in t]), 1) if t else None,
           "max_win_streak": _streak([x["pnl"] > 0 for x in t], True),
           "max_loss_streak": _streak([x["pnl"] > 0 for x in t], False),
           "costs_rs": _r(sum(x.get("costs") or 0 for x in t), 0)}
    if len(eq) > 20:
        r = eq.pct_change().dropna()
        years = (eq.index[-1] - eq.index[0]).days / 365.25
        dd = eq / eq.cummax() - 1
        ex = r - RF / 252
        down = ex[ex < 0]
        out.update(
            start=str(eq.index[0].date()), end=str(eq.index[-1].date()),
            total_return=_r((eq.iloc[-1] / eq.iloc[0] - 1) * 100, 2),
            cagr=_r(((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) * 100, 2) if years > 0 else None,
            max_dd=_r(dd.min() * 100, 2),
            sharpe=_r(ex.mean() / r.std() * math.sqrt(252), 2) if r.std() > 0 else None,
            sortino=_r(ex.mean() / math.sqrt((down ** 2).mean()) * math.sqrt(252), 2) if len(down) else None,
            avg_exposure=_r(res["equity"]["exposure"].mean() * 100, 1))
    return out


def monthly(res):
    eq = res["equity"]["equity"]
    if len(eq) < 2:
        return []
    m = eq.resample("ME").last()
    r = m.pct_change()
    r.iloc[0] = m.iloc[0] / eq.iloc[0] - 1
    return [{"month": d.strftime("%Y-%m"), "ret": _r(v * 100, 2)} for d, v in r.items()]


def by_group(trades, key):
    g = {}
    for x in trades:
        if x.get("pnl") is None:
            continue
        k = x.get(key) or "?"
        g.setdefault(k, []).append(x)
    rows = []
    for k, ts in g.items():
        w = [x for x in ts if x["pnl"] > 0]
        gl = -sum(x["pnl"] for x in ts if x["pnl"] <= 0)
        rows.append({"name": k, "trades": len(ts), "win_rate": _r(len(w) / len(ts) * 100, 1),
                     "expectancy_pct": _r(np.mean([x["pnl_pct"] for x in ts]), 2),
                     "profit_factor": _r(sum(x["pnl"] for x in w) / gl, 2) if gl > 0 else None,
                     "pnl": _r(sum(x["pnl"] for x in ts), 0)})
    return sorted(rows, key=lambda r: -r["trades"])
