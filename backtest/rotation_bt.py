"""Backtest of the monthly momentum rotation against the Nifty 50. Writes docs/rotation.json.

python -m backtest.rotation_bt          # ~10 years of daily data via yfinance
Same score, rebalance, regime, cost and tax code as the live rotation book.
"""
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screener import config as C  # noqa: E402
from screener import data, rotation as R  # noqa: E402

VARIANTS = [{"ROT_N": n, "ROT_BEAR_INVEST": b} for n in (15, 20, 30) for b in (1.0, 0.5, 0.0)]
CAVEATS = [
    "Universe is today's Nifty 500: stocks that left the index or delisted are missing (survivorship bias, flatters results).",
    "Nifty 50 benchmark is the price index (no dividends), while the strategy's prices are dividend-adjusted, so the strategy's edge is flattered by roughly 1-1.5% a year. The Strategy Lab adds a total-return proxy to the benchmark.",
    "Fills at the next open after the signal + 0.1% slippage; STT, exchange, SEBI, stamp duty, GST, DP and brokerage included.",
    "Tax: 20% on short-term and 12.5% on long-term gains above Rs 1.25 lakh a year (rates as of the July 2024 budget), paid each April.",
    "Idle cash earns 6.5% a year (liquid fund). Results are a simulation, not a promise of future returns.",
]


def run(close, opn, sc, nifty, start, tax=True, **kw):
    old = {k: getattr(C, k) for k in list(kw) + ["ROT_APPLY_TAX"]}
    for k, v in kw.items():
        setattr(C, k, v)
    C.ROT_APPLY_TAX = tax
    try:
        st = R.new_state(C.ROT_CAPITAL)
        dates = [d for d in close.index if d >= start]
        sig = R.signal_days(dates)
        prev, curve = None, []
        for i, d in enumerate(dates):
            R.accrue_and_tax(st, d, prev)
            if st["pending"]:
                R.execute(st, opn.loc[d], d, close.iloc[close.index.get_loc(d) - 1])
            eq = R.equity(st, close.loc[d])
            curve.append((d, eq, (eq - st["cash"]) / eq if eq else 0))
            if d in sig and i < len(dates) - 1:
                is_bear = R.bear(nifty["Close"], d)
                tg, _ = R.targets(sc.loc[d], list(st["pos"]))
                st["pending"] = {"signal_date": str(d.date()), "targets": tg,
                                 "invest": C.ROT_BEAR_INVEST if is_bear else 1.0, "bear": is_bear}
            prev = d
        eq = pd.DataFrame(curve, columns=["date", "equity", "invested"]).set_index("date")
        return {"equity": eq, "trades": st["trades"], "taxes": st["taxes"], "bought": st.get("bought", 0.0),
                "holdings": st["pos"]}
    finally:
        for k, v in old.items():
            setattr(C, k, v)


def stats(eq, bench=None, bought=0.0):
    e = eq["equity"]
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    r = e.pct_change().dropna()
    ex = r - C.ROT_CASH_RATE / 252
    out = {"cagr": round(float((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) * 100, 2),
           "total": round(float(e.iloc[-1] / e.iloc[0] - 1) * 100, 1),
           "max_dd": round(float((e / e.cummax() - 1).min()) * 100, 1),
           "vol": round(float(r.std() * math.sqrt(252)) * 100, 1),
           "sharpe": round(float(ex.mean() / r.std() * math.sqrt(252)), 2) if r.std() > 0 else None,
           "invested": round(float(eq["invested"].mean()) * 100, 1) if "invested" in eq else 100.0,
           "turnover": round(bought / float(e.mean()) / yrs, 2) if bought else None}
    if bench is not None:
        b = bench.reindex(e.index).ffill()
        m1, m2 = e.resample("ME").last(), b.resample("ME").last()
        roll = (m1 / m1.shift(12) - 1) - (m2 / m2.shift(12) - 1)
        out["beat_12m_pct"] = round(float((roll.dropna() > 0).mean()) * 100, 0) if roll.notna().any() else None
    return out


def yearly(e, b):
    ye, yb = e.resample("YE").last(), b.reindex(e.index).ffill().resample("YE").last()
    ye = pd.concat([e.iloc[:1], ye]); yb = pd.concat([b.reindex(e.index).ffill().iloc[:1], yb])
    rows = []
    for i in range(1, len(ye)):
        s, n = ye.iloc[i] / ye.iloc[i - 1] - 1, yb.iloc[i] / yb.iloc[i - 1] - 1
        rows.append({"year": str(ye.index[i].year), "strategy": round(float(s) * 100, 1), "nifty": round(float(n) * 100, 1),
                     "edge": round(float(s - n) * 100, 1)})
    return rows


def main(out_path=None, loaded=None, period="10y"):
    if loaded:
        prices, n50, n500 = loaded[:3]
    else:
        uni = data.load_universe()
        prices = data.load_prices(list(uni["symbol"]), period=period)
        n50, n500 = prices.pop(C.INDEX_TICKER, None), prices.pop(C.NIFTY500_TICKER, None)
        mom30_t, mom30 = data.load_benchmark(C.MOM30_TICKERS, period=period)
    if loaded:
        mom30_t, mom30 = (loaded[3] if len(loaded) > 3 else (None, None))
    prices = {s: df for s, df in prices.items() if df is not None and len(df) > 260}
    close, opn, turn = R.panels(prices)
    sc = R.scores(close, turn)
    start = sc.dropna(how="all").index[0] + pd.Timedelta(days=5)
    nb = n50["Close"]
    nifty_eq = pd.DataFrame({"equity": nb.reindex(close.index).ffill().loc[start:] * (C.ROT_CAPITAL / float(nb.reindex(close.index).ffill().loc[start:].iloc[0]))})
    bench = stats(nifty_eq)
    base = run(close, opn, sc, n50, start)
    pre = run(close, opn, sc, n50, start, tax=False)
    e = base["equity"]["equity"]
    variants = []
    for v in VARIANTS:
        r = run(close, opn, sc, n50, start, tax=True, **v)
        s = stats(r["equity"], nb, r["bought"])
        variants.append({"params": f"top {v['ROT_N']}, bear invest {int(v['ROT_BEAR_INVEST'] * 100)}%", **s,
                         "beats_nifty": bool(s["cagr"] > bench["cagr"])})
    mid = e.index[len(e) // 2]
    halves = []
    for a, b in ((e.index[0], mid), (mid, e.index[-1])):
        se, sn = e.loc[a:b], nifty_eq["equity"].loc[a:b]
        halves.append({"from": str(a.date()), "to": str(b.date()),
                       "strategy": stats(pd.DataFrame({"equity": se}))["cagr"], "nifty": stats(pd.DataFrame({"equity": sn}))["cagr"]})
    m30 = None
    if mom30 is not None and len(mom30) > 120:
        mc = mom30["Close"].reindex(e.index).ffill().dropna()
        if len(mc) > 120:
            a = mc.index[0]
            m30 = {"source": mom30_t, "from": str(a.date()),
                   "rotation": stats(pd.DataFrame({"equity": e.loc[a:]}))["cagr"],
                   "mom30": stats(pd.DataFrame({"equity": mc}))["cagr"],
                   "nifty": stats(pd.DataFrame({"equity": nifty_eq["equity"].loc[a:]}))["cagr"],
                   "rotation_dd": stats(pd.DataFrame({"equity": e.loc[a:]}))["max_dd"],
                   "mom30_dd": stats(pd.DataFrame({"equity": mc}))["max_dd"],
                   "yearly": {r["year"]: r["strategy"] for r in yearly(mc, mc)}}
    w = e.resample("W").last()
    nw = nifty_eq["equity"].resample("W").last().reindex(w.index).ffill()
    n5 = n500["Close"].reindex(w.index).ffill() if n500 is not None and len(n500) else None
    curve = [{"d": str(d.date()), "s": round(float(v / w.iloc[0] - 1) * 100, 1), "n": round(float(nw[d] / nw.iloc[0] - 1) * 100, 1),
              "n5": round(float(n5[d] / n5.dropna().iloc[0] - 1) * 100, 1) if n5 is not None and pd.notna(n5[d]) and n5.notna().any() else None}
             for d, v in w.items()]
    if m30:                                       # Momentum 30 line, started level with the rotation line on its first date
        mw = mom30["Close"].resample("W").last().reindex(w.index)
        first = mw.dropna().index[0]
        anchor = 1 + next(c["s"] for c in curve if c["d"] >= str(first.date())) / 100
        for c in curve:
            v = mw.get(pd.Timestamp(c["d"]))
            c["m"] = round(float(anchor * v / mw[first] - 1) * 100, 1) if v is not None and pd.notna(v) else None
    tr = base["trades"]
    out = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
           "range": [str(e.index[0].date()), str(e.index[-1].date())], "universe": int(close.shape[1]),
           "caveats": CAVEATS,
           "config": {k: getattr(C, k) for k in ("ROT_N", "ROT_BUFFER", "ROT_BEAR_INVEST", "ROT_CASH_RATE", "MIN_TURNOVER_CR",
                                                 "TAX_STCG", "TAX_LTCG", "TAX_LTCG_EXEMPT", "ROT_CAPITAL")},
           "strategy": stats(base["equity"], nb, base["bought"]), "strategy_pretax": stats(pre["equity"], nb, pre["bought"]),
           "nifty": bench, "yearly": yearly(e, nb), "mom30": m30 or {"source": None, "note": "no free Nifty200 Momentum 30 data source responded"}, "halves": halves, "variants": variants, "curve": curve,
           "taxes": base["taxes"],
           "trades": {"count": len(tr), "win_rate": round(float(np.mean([t["pnl"] > 0 for t in tr])) * 100, 1) if tr else None,
                      "avg_days": round(float(np.mean([t["days"] for t in tr])), 0) if tr else None,
                      "recent": tr[-40:]},
           "variants_beating_nifty": f"{sum(v['beats_nifty'] for v in variants)} of {len(variants)}"}
    path = out_path or os.path.join(C.DOCS_DIR, "rotation.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(out, f, default=str, separators=(",", ":"))
    print(f"[rotation] CAGR {out['strategy']['cagr']}% after tax ({out['strategy_pretax']['cagr']}% pre-tax) vs Nifty "
          f"{bench['cagr']}% | max DD {out['strategy']['max_dd']}% vs {bench['max_dd']}% | variants beating Nifty: "
          f"{out['variants_beating_nifty']}")
    return out


if __name__ == "__main__":
    main()
