"""Performance statistics for research results. Pure functions on an equity series and trade list."""
import math

import numpy as np
import pandas as pd

from screener import config as C

TR_PROXY = 0.013     # Nifty price index + ~1.3%/yr dividends = total-return proxy (audit C-02); labelled on the site


def _r(x, n=2):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), n)


def curve_stats(e):
    e = e.dropna()
    if len(e) < 30:
        return {}
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    r = e.pct_change().dropna()
    ex = r - C.ROT_CASH_RATE / 252
    down = ex[ex < 0]
    cagr = (e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1 if yrs > 0 else None
    dd = (e / e.cummax() - 1).min()
    return {"cagr": _r(cagr * 100), "total": _r((e.iloc[-1] / e.iloc[0] - 1) * 100, 1), "max_dd": _r(dd * 100, 1),
            "vol": _r(r.std() * math.sqrt(252) * 100, 1),
            "sharpe": _r(ex.mean() / r.std() * math.sqrt(252)) if r.std() > 0 else None,
            "sortino": _r(ex.mean() / math.sqrt((down ** 2).mean()) * math.sqrt(252)) if len(down) else None,
            "calmar": _r(cagr / abs(dd)) if dd < 0 and cagr is not None else None, "years": _r(yrs, 1)}


def trade_stats(trades, ledger, eq):
    e = eq["equity"]
    yrs = max((e.index[-1] - e.index[0]).days / 365.25, 1e-9)
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    loss = [t["pnl"] for t in trades if t["pnl"] <= 0]
    costs = sum(x.get("costs", 0) for x in ledger)
    traded = sum(x.get("value", 0) for x in ledger)
    return {"trades": len(trades), "win_rate": _r(len(wins) / len(trades) * 100, 1) if trades else None,
            "avg_win_pct": _r(np.mean([t["pnl_pct"] for t in trades if t["pnl"] > 0]), 1) if wins else None,
            "avg_loss_pct": _r(np.mean([t["pnl_pct"] for t in trades if t["pnl"] <= 0]), 1) if loss else None,
            "profit_factor": _r(sum(wins) / abs(sum(loss))) if loss and sum(loss) else None,
            "avg_hold_days": _r(np.mean([t["days"] for t in trades]), 0) if trades else None,
            "turnover": _r(traded / 2 / float(e.mean()) / yrs, 2),
            "cost_drag_pct_yr": _r(costs / float(e.mean()) / yrs * 100, 2),
            "invested_pct": _r(float(eq["invested"].mean()) * 100, 1)}


def survivorship_stress(res, n):
    """Crude bias proxy (audit C-01): drop the best 5% of trades and assume 2% of positions a year exit at -50%."""
    e, tr = res["equity"]["equity"], res["trades"]
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    if not tr or yrs <= 0:
        return None
    top = sorted((t["pnl"] for t in tr), reverse=True)[:max(1, len(tr) // 20)]
    slot = float(e.mean()) / n
    final = float(e.iloc[-1]) - sum(p for p in top if p > 0) - yrs * 0.02 * n * slot * 0.5
    return _r(((max(final, 1) / float(e.iloc[0])) ** (1 / yrs) - 1) * 100)


def monthly_table(e):
    m = e.resample("ME").last()
    m = pd.concat([e.iloc[:1], m])
    r = m.pct_change().dropna()
    out = {}
    for d, v in r.items():
        out.setdefault(str(d.year), [None] * 12)[d.month - 1] = _r(v * 100, 1)
    return out


def rolling_12m(e, b=None):
    m = e.resample("ME").last()
    rs = (m / m.shift(12) - 1).dropna()
    out = [{"d": str(d.date())[:7], "s": _r(v * 100, 1)} for d, v in rs.items()]
    if b is not None:
        bm = b.reindex(e.index).ffill().resample("ME").last()
        br = bm / bm.shift(12) - 1
        for o in out:
            v = br.get(pd.Timestamp(o["d"] + "-01") + pd.offsets.MonthEnd(0))
            o["b"] = _r(v * 100, 1) if v is not None and pd.notna(v) else None
    return out


def regimes(n50_close):
    """Month label from the Nifty 50 at each month end: bull (above 200-DMA, 3-month return > +3%), bear (below
    200-DMA, 3-month return < -3%), else sideways. Uses only data up to that month end."""
    c = n50_close.dropna()
    sma = c.rolling(200, min_periods=200).mean()
    m, ms = c.resample("ME").last(), sma.resample("ME").last()
    r3 = m / m.shift(3) - 1
    lab = {}
    for d in m.index:
        if pd.isna(ms.get(d)) or pd.isna(r3.get(d)):
            continue
        lab[d] = "bull" if m[d] > ms[d] and r3[d] > 0.03 else "bear" if m[d] < ms[d] and r3[d] < -0.03 else "sideways"
    return lab


def regime_attribution(e, labels, b=None):
    """Average monthly return of the strategy (and benchmark) by the regime at the START of the month."""
    m = e.resample("ME").last()
    r = m.pct_change()
    bm = b.reindex(e.index).ffill().resample("ME").last().pct_change() if b is not None else None
    keys = sorted(labels)
    out = {}
    for prev, cur in zip(keys, keys[1:]):
        if cur not in r.index or pd.isna(r.get(cur)):
            continue
        g = out.setdefault(labels[prev], {"months": 0, "s": [], "b": []})
        g["months"] += 1
        g["s"].append(r[cur])
        if bm is not None and pd.notna(bm.get(cur)):
            g["b"].append(bm[cur])
    return {k: {"months": v["months"], "avg_month_pct": _r(np.mean(v["s"]) * 100),
                "bench_avg_month_pct": _r(np.mean(v["b"]) * 100) if v["b"] else None,
                "hit_rate": _r(np.mean([x > 0 for x in v["s"]]) * 100, 0)} for k, v in out.items()}


def sector_attribution(trades, holdings, last_close, industry):
    """Realised + unrealised rupee P&L by industry."""
    out = {}
    for t in trades:
        k = industry.get(t["symbol"]) or "Unknown"
        out[k] = out.get(k, 0.0) + t["pnl"]
    for s, p in holdings.items():
        px = last_close.get(s)
        if px is not None and pd.notna(px):
            k = industry.get(s) or "Unknown"
            out[k] = out.get(k, 0.0) + p["qty"] * float(px) - p["cost_basis"]
    return sorted(({"industry": k, "pnl": round(v)} for k, v in out.items()), key=lambda x: -x["pnl"])


def weekly(e, base=None):
    w = e.resample("W").last().dropna()
    b0 = base if base is not None else float(w.iloc[0])
    return w, [round(float(v / b0 - 1) * 100, 1) for v in w.values]
