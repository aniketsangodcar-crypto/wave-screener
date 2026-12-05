"""Multi-factor momentum score (0-100) and BUY / WATCH / REJECT classification.

Works on a panel indexed by (date, symbol) so the identical code scores one live day or 5 years of
history. Cross-sectional ranks are taken within each date only, so no future information leaks in.
"""
import numpy as np
import pandas as pd

from . import config as C

WEIGHTS = {"momentum": 25, "rs": 20, "volume": 15, "trend": 15, "rsi_macd": 10, "breakout": 10, "fundamental": 5}


def _clip01(x):
    return np.clip(x, 0, 1)


def _rsi_curve(r):
    up = _clip01((r - 45) / 10)                  # 45 -> 0, 55 -> 1
    down = np.where(r > 72, _clip01(1 - (r - 72) / 12.5), 1)   # fades out by ~84
    return np.where(r > 84, 0, up * down)


def eligible(p):
    return (p["close"] >= C.MIN_PRICE) & (p["turnover_cr"] >= C.MIN_TURNOVER_CR) & p["sma200"].notna() \
        & p["atr"].notna() & p["hi55"].notna()


def score(p, bench_rs=None, fundamental=None):
    """p: panel with indicator columns. bench_rs: DataFrame indexed by date with columns n50, n500 (rs_raw of indices).
    fundamental: Series indexed like p with a 0-1 quality value; None = neutral 0.5 (backtest, no point-in-time data).
    Returns p with factor columns f_* (0-1), score (0-100) and elig."""
    p = p.copy()
    p["elig"] = eligible(p)
    rank = lambda col: p[col].where(p["elig"]).groupby(level=0).rank(pct=True)  # noqa: E731
    p["f_momentum"] = (0.5 * rank("ret_1m") + 0.5 * rank("ret_3m")).fillna(0)
    rs_pct = rank("rs_raw").fillna(0)
    p["rs_pct"] = (rs_pct * 99).round().clip(1, 99)
    if bench_rs is not None:
        d = p.index.get_level_values(0)
        n50 = bench_rs["n50"].reindex(d).to_numpy()
        n500 = bench_rs["n500"].reindex(d).to_numpy()
        p["beats_n50"] = p["rs_raw"].to_numpy() > np.nan_to_num(n50, nan=np.inf)
        p["beats_n500"] = p["rs_raw"].to_numpy() > np.nan_to_num(n500, nan=np.inf)
    else:
        p["beats_n50"] = p["beats_n500"] = False
    p["f_rs"] = 0.8 * rs_pct + 0.1 * p["beats_n50"] + 0.1 * p["beats_n500"]
    up_day = (p["close"] > p["open"]).astype(float)
    p["f_volume"] = _clip01((p["vol_x"].fillna(0) - 1) / 1.5) * (0.3 + 0.7 * up_day)
    align = ((p["close"] > p["ema20"]).astype(int) + (p["ema20"] > p["ema50"]).astype(int)
             + (p["ema50"] > p["sma200"]).astype(int) + (p["sma200_slope"] > 0).astype(int)) / 4
    adx_s = _clip01((p["adx"].fillna(0) - 15) / 20) * (p["pdi"] > p["mdi"])
    p["f_trend"] = 0.6 * align + 0.4 * adx_s
    macd_s = 0.5 * (p["macd_hist"] > 0) + 0.5 * (p["macd"] > 0)
    p["f_rsi_macd"] = 0.5 * _rsi_curve(p["rsi"].fillna(50).to_numpy()) + 0.5 * macd_s
    p["bo20"] = p["close"] > p["hi20"]
    p["bo55"] = p["close"] > p["hi55"]
    p["stretch"] = p["close"] / p["ema20"] - 1
    bq = 0.4 * p["bo20"] + 0.25 * p["bo55"] + 0.2 * p["close_pos"] + 0.15 * (p["from_high"] >= -0.05)
    p["f_breakout"] = bq * np.where(p["stretch"] > 0.08, 0.5, 1.0)
    p["f_fundamental"] = 0.5 if fundamental is None else fundamental.reindex(p.index).fillna(0.0)
    p["score"] = sum(WEIGHTS[k] * p[f"f_{k}"] for k in WEIGHTS).round(1)
    p.loc[~p["elig"], "score"] = 0.0
    return p


def band(s):
    if s >= C.SCORE_STRONG:
        return "STRONG BUY"
    if s >= C.SCORE_BUY:
        return "BUY"
    if s >= C.SCORE_WATCH:
        return "WATCH"
    return "REJECT"


def _breakout(row, strict):
    if not row["bo20"]:
        return False, "no 20-day breakout today"
    if row["close"] < row["sma50"]:
        return False, "below 50-day average"
    if row["stretch"] > 0.08:
        return False, f"extended {row['stretch']:.0%} above 20-day EMA"
    if strict and row["vol_x"] < C.BREAKOUT_VOL:
        return False, f"volume {row['vol_x']:.1f}x below {C.BREAKOUT_VOL}x (regime needs confirmation)"
    return True, ""


def _pullback(row, strict):
    """Uptrend intact, price dipped to the 20-day EMA, held it, and today turned back up."""
    if not (row["close"] > row["sma50"] and row["ema20"] > row["ema50"] > row["sma200"] and row["sma200_slope"] > 0):
        return False, "no intact uptrend for a pullback"
    if row["lo3"] > row["ema20"] * 1.01:
        return False, "has not pulled back to the 20-day EMA"
    if row["close"] < row["ema20"]:
        return False, "closed below the 20-day EMA"
    if not 40 <= row["rsi"] <= 65:
        return False, f"RSI {row['rsi']:.0f} outside the 40-65 pullback zone"
    if not (row["close"] > row["phigh"] and row["close"] > row["open"]):
        return False, "no reversal yet (needs a close above yesterday's high)"
    if strict and row["close_pos"] < 0.6:
        return False, "weak close (regime needs confirmation)"
    return True, ""


def trigger_ok(row, strict, min_score):
    """Hard entry conditions on top of the score. Returns (ok, reason_if_not, setup).
    Fluid: a stock qualifies on a breakout OR a pullback, whichever its chart shows today."""
    why = []
    if C.SETUPS in ("breakout", "both"):
        if row["score"] >= min_score:
            ok, w = _breakout(row, strict)
            if ok:
                return True, "", "breakout"
            why.append(w)
        else:
            why.append(f"score {row['score']:.0f} < {min_score:.0f}")
    if C.SETUPS in ("pullback", "both"):
        pmin = max(C.PULLBACK_MIN_SCORE, min_score - (C.SCORE_BUY - C.PULLBACK_MIN_SCORE))
        if row["score"] >= pmin:
            ok, w = _pullback(row, strict)
            if ok:
                return True, "", "pullback"
            why.append(w)
        elif not why or why[-1].startswith("score"):
            why = [f"score {row['score']:.0f} < {pmin:.0f}"]
    return False, "; ".join(dict.fromkeys(why)), None
