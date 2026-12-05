"""Walk-forward backtest of the momentum engine. Writes docs/backtest.json for the website.

python -m backtest.run_backtest            # downloads ~6 years of daily data via yfinance
Caveats (shown on the site): universe = TODAY's Nifty 500 (survivorship bias: stocks that dropped out or
delisted are missing, which flatters results); fundamentals scored neutral because free point-in-time
fundamentals don't exist; daily bars only, so intraday stop/target order is assumed worst-case.
"""
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screener import config as C  # noqa: E402
from screener import data, regime, strategy  # noqa: E402

from backtest import engine, metrics  # noqa: E402

GRID = [{"SETUPS": st, "TRAIL_ATR": t} for st in ("breakout", "pullback", "both") for t in (2.5, 3.5)]
CAVEATS = [
    "Exits: no fixed target. Break-even at +1R, trail at highest close - 3 ATR from +1.5R, exit if no +1R within 20 sessions.",
    "Universe is today's Nifty 500, so stocks that left the index or delisted are missing (survivorship bias, flatters results).",
    "Fundamental factor (5%) is held neutral in the backtest: free point-in-time fundamentals are not available.",
    "Daily bars: stops are checked against each day's low and only move up at the close; a gap below the stop fills at the open.",
    "Fills at next session open + 0.1% slippage; STT, exchange, SEBI, stamp duty, GST, DP and brokerage included.",
    "Prices are split/bonus adjusted by Yahoo; dividends are not added to returns.",
]


def load(period="6y"):
    uni = data.load_universe()
    syms = list(uni["symbol"])
    prices = data.load_prices(syms, period=period)
    n50 = prices.pop(C.INDEX_TICKER, None)
    n500 = prices.pop(C.NIFTY500_TICKER, None)
    return uni, prices, n50, n500


def build(prices, n50, n500):
    frames = strategy.frames_for(prices)
    reg = regime.series(n50, n500, regime.breadth_series(frames))
    return frames, reg, strategy.bench(n50, n500)


def _in(trades, a, b):
    return [t for t in trades if t.get("entry_date") and a <= t["entry_date"] <= b]


def walk_forward(runs, years):
    folds, oos_trades, oos_rets = [], [], []
    for y in years[2:]:
        a, b = f"{y - 2}-01-01", f"{y - 1}-12-31"
        best, best_e = None, None
        for key, res in runs.items():
            ts = _in(res["trades"], a, b)
            if len(ts) < 15:
                continue
            e = metrics.summary({"trades": ts, "equity": pd.DataFrame(columns=["equity"])})["expectancy_pct"]
            if best_e is None or e > best_e:
                best, best_e = key, e
        if best is None:
            continue
        res = runs[best]
        ts = _in(res["trades"], f"{y}-01-01", f"{y}-12-31")
        eq = res["equity"]["equity"]
        seg = eq[(eq.index >= f"{y - 1}-12-25") & (eq.index <= f"{y}-12-31")]
        oos_rets.append(seg.pct_change().dropna()[seg.index[1:] >= pd.Timestamp(f"{y}-01-01")])
        oos_trades += ts
        m = metrics.summary({"trades": ts, "equity": pd.DataFrame(columns=["equity"])})
        folds.append({"year": y, "chosen": best, "is_expectancy": best_e, "oos": m})
    out = {"folds": folds}
    if oos_rets:
        r = pd.concat(oos_rets)
        eq = (1 + r).cumprod() * C.PAPER_CAPITAL
        res = {"trades": oos_trades, "equity": pd.DataFrame({"equity": eq, "exposure": 0.0}), "capital": C.PAPER_CAPITAL}
        out["oos_summary"] = metrics.summary(res)
        out["oos_monthly"] = metrics.monthly(res)
    return out


def _curve(eq, n50):
    w = eq["equity"].resample("W").last().dropna()
    nn = n50["Close"].reindex(w.index, method="ffill")
    return [{"d": str(d.date()), "s": round((v / w.iloc[0] - 1) * 100, 2), "n": round((nn[d] / nn.iloc[0] - 1) * 100, 2)}
            for d, v in w.items()]


def main(out_path=None, loaded=None):
    uni, prices, n50, n500 = loaded or load()
    frames, reg, bench = build(prices, n50, n500)
    prep = engine.prepare(frames, reg, bench)
    last = prep["dates"][-1]
    full = engine.run(prep)
    windows = {}
    for yrs in (3, 5):
        start = last - pd.DateOffset(years=yrs)
        if prep["dates"][0] <= start:
            r = engine.run(prep, start=start)
            windows[f"last_{yrs}y"] = metrics.summary(r)
    runs = {}
    for g in GRID:
        with engine.params(**g):
            runs[f"{g['SETUPS']}, trail {g['TRAIL_ATR']} ATR"] = engine.run(prep)
    years = sorted({d.year for d in prep["dates"]})
    def _class(s):
        return "Bull" if "ullish" in (s or "") else "Bear" if "earish" in (s or "") else "Sideways"
    for t in full["trades"]:
        t["market"] = _class(t.get("regime"))
        t["year"] = (t.get("entry_date") or "")[:4]
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "universe": len(frames), "regime_source": reg.attrs.get("source"),
        "range": [str(prep["dates"][0].date()), str(last.date())], "caveats": CAVEATS,
        "config": {k: getattr(C, k) for k in ("SETUPS", "SCORE_BUY", "PULLBACK_MIN_SCORE", "STOP_ATR_MIN", "STOP_ATR_MAX",
                                              "BREAKEVEN_R", "TRAIL_START_R", "TRAIL_ATR", "STALE_SESSIONS", "MAX_HOLD",
                                              "PORT_RISK", "MAX_EXPOSURE", "MAX_POSITIONS", "SLIPPAGE", "MAX_SIGNALS",
                                              "PAPER_CAPITAL")},
        "full": metrics.summary(full), "windows": windows, "monthly": metrics.monthly(full),
        "by_regime": metrics.by_group(full["trades"], "regime"), "by_market": metrics.by_group(full["trades"], "market"),
        "by_year": sorted(metrics.by_group(full["trades"], "year"), key=lambda r: r["name"], reverse=True), "by_exit": metrics.by_group(full["trades"], "exit_reason"), "by_setup": metrics.by_group(full["trades"], "setup"),
        "grid": [{"params": k, **metrics.summary(v)} for k, v in runs.items()],
        "walk_forward": walk_forward(runs, years),
        "curve": _curve(full["equity"], n50) if len(full["equity"]) else [],
        "recent_trades": sorted(full["trades"], key=lambda t: t.get("entry_date") or "")[-60:],
        "skipped": len(full["skipped"]),
    }
    path = out_path or os.path.join(C.DOCS_DIR, "backtest.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(out, f, default=str, separators=(",", ":"))
    print(f"[backtest] {out['full'].get('trades')} trades, PF {out['full'].get('profit_factor')}, "
          f"CAGR {out['full'].get('cagr')}%, OOS {out['walk_forward'].get('oos_summary', {}).get('cagr')}%")
    return out


if __name__ == "__main__":
    main()
