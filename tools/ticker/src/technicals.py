"""Darvas box, breakout/support zones and a simple swing plan from daily OHLCV."""
from __future__ import annotations

import pandas as pd

from . import config


def atr(df: pd.DataFrame, n=config.ATR_PERIOD) -> float | None:
    if len(df) < n + 1:
        return None
    pc = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - pc).abs(), (df["Low"] - pc).abs()], axis=1).max(axis=1)
    return float(tr.rolling(n).mean().iloc[-1])


def darvas(df: pd.DataFrame, confirm=3, lookback=config.DARVAS_LOOKBACK) -> dict:
    """Classic Darvas: a top is a high not beaten for `confirm` days; bottom is the lowest low
    after the top not undercut for `confirm` days. Walks the whole series, returns the latest box."""
    h, l, c = df["High"].values, df["Low"].values, df["Close"].values
    n = len(df)
    box = None          # (top, bottom, formed_idx)
    last_break = None   # (idx, 'breakout'|'breakdown', level)
    state, top, top_i, bot, bot_i = "seek_top", None, None, None, None
    i = lookback
    while i < n:
        if state == "seek_top":
            window_high = h[max(0, i - lookback):i + 1].max()
            if h[i] >= window_high:
                top, top_i = h[i], i
            if top is not None and i - top_i >= confirm and h[top_i + 1:i + 1].max() < top:
                state, bot, bot_i = "seek_bot", l[top_i + 1:i + 1].min(), None
                bot_i = top_i + 1 + int(l[top_i + 1:i + 1].argmin())
        elif state == "seek_bot":
            if h[i] > top:                       # top broken before box formed -> restart
                state, top, top_i = "seek_top", h[i], i
            elif l[i] < bot:
                bot, bot_i = l[i], i
            elif i - bot_i >= confirm:
                box, state = (float(top), float(bot), i), "boxed"
        elif state == "boxed":
            if c[i] > box[0]:
                last_break = (i, "breakout", box[0])
                state, top, top_i = "seek_top", h[i], i
            elif c[i] < box[1]:
                last_break = (i, "breakdown", box[1])
                state, top, top_i, box = "seek_top", None, None, None
        i += 1

    idx = df.index
    res = {"status": "forming", "top": None, "bottom": None, "days_in_box": None, "last_break": None}
    if last_break:
        res["last_break"] = {"date": str(idx[last_break[0]].date()), "type": last_break[1],
                             "level": round(float(last_break[2]), 2), "bars_ago": n - 1 - last_break[0]}
    if state == "boxed" and box:
        res.update(status="in box", top=round(box[0], 2), bottom=round(box[1], 2), days_in_box=n - 1 - box[2])
    elif last_break and last_break[1] == "breakout" and n - 1 - last_break[0] <= 5:
        res["status"] = "fresh breakout"
        res["top"] = round(float(last_break[2]), 2)
    elif last_break and last_break[1] == "breakdown" and n - 1 - last_break[0] <= 5:
        res["status"] = "breakdown"
    return res


def pivots(df: pd.DataFrame, k=5):
    hs, ls = [], []
    h, l = df["High"].values, df["Low"].values
    for i in range(k, len(df) - k):
        if h[i] == h[i - k:i + k + 1].max():
            hs.append(float(h[i]))
        if l[i] == l[i - k:i + k + 1].min():
            ls.append(float(l[i]))
    return hs, ls


def _dedupe(levels, tol=0.015):
    out = []
    for lv in sorted(levels):
        if not out or abs(lv / out[-1] - 1) > tol:
            out.append(lv)
    return out


def analyse(df: pd.DataFrame) -> dict:
    if df is None or len(df) < 60:
        return {"flags": ["Not enough price history"]}
    df = df.tail(400)
    close = float(df["Close"].iloc[-1])
    a = atr(df)
    dma50 = float(df["Close"].rolling(50).mean().iloc[-1])
    dma200 = float(df["Close"].rolling(200).mean().iloc[-1]) if len(df) >= 200 else None
    hi52 = float(df["High"].tail(250).max())
    vol_ratio = float(df["Volume"].iloc[-1] / df["Volume"].tail(50).mean()) if df["Volume"].tail(50).mean() else None
    box = darvas(df)
    ph, pl = pivots(df.tail(250))
    res = _dedupe([x for x in ph + [hi52] + ([box["top"]] if box["top"] else []) if x > close * 1.002])[:3]
    sup = _dedupe([x for x in pl + [dma50] + ([dma200] if dma200 else []) + ([box["bottom"]] if box["bottom"] else [])
                   if x < close * 0.998])[::-1][:3]

    trend = "up" if (dma200 and close > dma50 > dma200) else "down" if (dma200 and close < dma50 < dma200) else "sideways"
    plan = {"setup": "wait", "note": ""}
    trigger = box["top"] if box["top"] else (res[0] if res else None)
    if trend == "down":
        plan.update(setup="avoid", note="Below 50 & 200 DMA — no long swing")
    elif trigger and a:
        entry = round(trigger * 1.005, 2)
        stop_box = box["bottom"] if box["bottom"] and entry / box["bottom"] - 1 < 0.10 else None
        dist = (trigger / close - 1) * 100
        if box["status"] == "fresh breakout" and close <= trigger * 1.03:
            plan.update(setup="ready", note="Fresh Darvas breakout — buy near box top, not chasing >3% above")
            entry = round(max(close, trigger * 1.005), 2)
        elif box["status"] == "in box" and dist <= 3:
            plan.update(setup="ready", note=f"In box, {dist:.1f}% below top — buy only on close above trigger")
            entry = round(trigger * 1.005, 2)
        else:
            plan.update(setup="wait", note=f"Trigger {dist:.1f}% away")
            entry = round(trigger * 1.005, 2)
        stop_box = box["bottom"] if box["bottom"] and entry / box["bottom"] - 1 < 0.10 else None
        stop = round(stop_box if stop_box else entry - 2 * a, 2)
        risk = max(entry - stop, 0)
        target = round(entry + config.SWING_RR * risk, 2)
        plan.update(entry=entry, stop=stop, target=target, risk_pct=round(risk / entry * 100, 1),
                    next_resistance=res[1] if len(res) > 1 else None)
    delta = df["Close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))
    ema12, ema26 = df["Close"].ewm(span=12, adjust=False).mean(), df["Close"].ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9, adjust=False).mean()
    return {"close": round(close, 2), "rsi14": round(float(rsi.iloc[-1]), 1) if pd.notna(rsi.iloc[-1]) else None,
            "macd": round(float(macd_line.iloc[-1]), 2), "macd_signal": round(float(signal_line.iloc[-1]), 2),
            "macd_histogram": round(float((macd_line-signal_line).iloc[-1]), 2),
            "atr": round(a, 2) if a else None, "dma50": round(dma50, 2),
            "dma200": round(dma200, 2) if dma200 else None, "high_52w": round(hi52, 2),
            "pct_from_52w_high": round((close / hi52 - 1) * 100, 1), "volume_vs_avg": round(vol_ratio, 2) if vol_ratio else None,
            "trend": trend, "darvas": box, "breakout_zones": [round(x, 2) for x in res],
            "support_zones": [round(x, 2) for x in sup], "swing": plan,
            "chart": [{"d": str(i.date()), "c": round(float(v), 2)} for i, v in df["Close"].tail(250).items()]}
