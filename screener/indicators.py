"""Vectorised indicators on a daily OHLCV DataFrame. Same code serves live signals and the backtest,
so a value on date d only ever uses bars up to and including d (no look-ahead)."""
import numpy as np
import pandas as pd


def ema(s, n):
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def sma(s, n):
    return s.rolling(n, min_periods=n).mean()


def _wilder(s, n):
    """Wilder's smoothing (RMA), seeded with the simple average of the first n values, as in standard charting."""
    v = s.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    ok = np.flatnonzero(~np.isnan(v))
    if len(ok) == 0 or len(v) - ok[0] < n:
        return pd.Series(out, index=s.index)
    i0 = ok[0]
    prev = np.nanmean(v[i0:i0 + n])
    out[i0 + n - 1] = prev
    for k in range(i0 + n, len(v)):
        x = v[k]
        if x == x:
            prev = prev + (x - prev) / n
        out[k] = prev
    return pd.Series(out, index=s.index)


def atr(df, n=14):
    c = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - c).abs(), (df["Low"] - c).abs()], axis=1).max(axis=1)
    return _wilder(tr, n)


def rsi(s, n=14):
    d = s.diff()
    up, dn = _wilder(d.clip(lower=0), n), _wilder(-d.clip(upper=0), n)
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100.0).where(dn.notna())


def macd(s, fast=12, slow=26, sig=9):
    line = ema(s, fast) - ema(s, slow)
    signal = line.ewm(span=sig, adjust=False, min_periods=sig).mean()
    return line, signal, line - signal


def adx(df, n=14):
    h, l = df["High"], df["Low"]
    up, dn = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    a = atr(df, n)
    pdi, mdi = 100 * _wilder(pdm, n) / a, 100 * _wilder(mdm, n) / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return _wilder(dx, n), pdi, mdi


def weighted_return(c):
    """O'Neil-style 12-month strength, recent quarter double-weighted."""
    r = lambda n: c / c.shift(n) - 1  # noqa: E731
    return 0.4 * r(63) + 0.2 * r(126).fillna(0) + 0.2 * r(189).fillna(0) + 0.2 * r(252).fillna(0)


def frame(df):
    """All indicators for one stock, one row per date."""
    c, v = df["Close"], df["Volume"]
    out = pd.DataFrame(index=df.index)
    out["open"], out["high"], out["low"], out["close"] = df["Open"], df["High"], df["Low"], c
    for n in (9, 20, 50):
        out[f"ema{n}"] = ema(c, n)
    for n in (50, 100, 150, 200):
        out[f"sma{n}"] = sma(c, n)
    out["sma200_slope"] = out["sma200"] / out["sma200"].shift(20) - 1
    out["atr"] = atr(df)
    out["atr_pct"] = out["atr"] / c
    out["rsi"] = rsi(c)
    out["macd"], out["macd_sig"], out["macd_hist"] = macd(c)
    out["adx"], out["pdi"], out["mdi"] = adx(df)
    out["vol20"] = v.shift(1).rolling(20, min_periods=15).mean()     # prior 20 sessions, excludes today
    out["vol_x"] = v / out["vol20"]
    out["turnover_cr"] = (c * v).rolling(20, min_periods=15).median() / 1e7
    out["hi20"] = df["High"].shift(1).rolling(20, min_periods=20).max()   # prior highs: today must exceed them
    out["hi55"] = df["High"].shift(1).rolling(55, min_periods=55).max()
    out["lo10"] = df["Low"].rolling(10, min_periods=10).min()
    out["lo3"] = df["Low"].rolling(3, min_periods=3).min()           # recent swing low (pullback support)
    out["phigh"] = df["High"].shift(1)                                # yesterday's high (reversal trigger)
    out["hi252"] = df["High"].rolling(252, min_periods=120).max()
    out["from_high"] = c / out["hi252"] - 1
    rng = (df["High"] - df["Low"]).replace(0, np.nan)
    out["close_pos"] = ((c - df["Low"]) / rng).fillna(0.5)            # 1 = closed at the high of the day
    out["ret_1m"], out["ret_3m"] = c / c.shift(21) - 1, c / c.shift(63) - 1
    out["rs_raw"] = weighted_return(c)
    return out
