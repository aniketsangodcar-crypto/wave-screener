"""Synthetic OHLCV for offline tests (never used in production)."""
import numpy as np
import pandas as pd


def market(n=1500, seed=1, n_stocks=60, end="2026-12-04"):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=end, periods=n)
    phase = np.sin(np.linspace(0, 6 * np.pi, n)) * 0.0009        # alternating bull / bear stretches
    mret = phase + rng.normal(0.0002, 0.009, n)
    def ohlc(rets, base, vol_base):
        c = base * np.exp(np.cumsum(rets))
        o = c * np.exp(rng.normal(0, 0.004, len(c)))
        h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, len(c))))
        l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, len(c))))
        v = vol_base * np.exp(rng.normal(0, 0.35, len(c))) * (1 + 3 * (rets > 0.025))
        return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v}, index=idx)
    n50 = ohlc(mret, 15000, 1e8)
    n500 = ohlc(mret * 1.1 + rng.normal(0, 0.002, n), 13000, 1e8)
    prices = {}
    for i in range(n_stocks):
        beta = rng.uniform(0.6, 1.4)
        drift = rng.normal(0.0003, 0.0006)
        r = beta * mret + drift + rng.normal(0, rng.uniform(0.008, 0.016), n)
        prices[f"S{i:02d}"] = ohlc(r, rng.uniform(100, 3000), rng.uniform(5e5, 3e6))
    return prices, n50, n500
