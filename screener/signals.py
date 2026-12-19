"""Layer 1 (Buffett gate) + Layer 2 (technical timing) + position sizing."""
import math

import numpy as np
import pandas as pd

from . import config as C

FINANCIAL_WORDS = ("financial", "bank", "insurance", "nbfc")


def _is_fin(fund, industry=""):
    text = f"{(fund or {}).get('sector') or ''} {industry or ''}".lower()
    return any(w in text for w in FINANCIAL_WORDS)


INSUFFICIENT = "insufficient data"


def gate_status(fund, industry=""):
    """'pass' | 'fail' | 'insufficient' plus reasons. A missing field is never counted as a failure:
    a small cap with no Yahoo data gets 'insufficient', not 'fails gate' (defect 4)."""
    ok, fails = buffett_gate(fund, industry)
    if ok:
        return "pass", []
    real = [f for f in fails if not f.startswith(INSUFFICIENT)]
    return ("fail", real) if real else ("insufficient", fails)


def buffett_gate(fund, industry=""):
    """Pass/fail on business quality. Returns (passed, reasons_failed).
    Missing inputs are reported as 'insufficient data: ...' rather than as a failed check."""
    if not fund:
        return False, [f"{INSUFFICIENT}: no fundamentals"]
    fails, gaps = [], []
    roe, de = fund.get("returnOnEquity"), fund.get("debtToEquity")
    eg, rg, mcap = fund.get("earningsGrowth"), fund.get("revenueGrowth"), fund.get("marketCap")
    if roe is None:
        gaps.append("ROE")
    elif roe < C.MIN_ROE:
        fails.append(f"ROE {_pct(roe)} < {C.MIN_ROE:.0%}")
    # Debt/equity is meaningless for banks/NBFCs (deposits & borrowings are their raw material)
    if not _is_fin(fund, industry) and de is not None and de > C.MAX_DE:
        fails.append(f"D/E {de / 100:.1f}x too high")
    if eg is None and rg is None:
        gaps.append("growth")
    elif not ((eg is not None and eg > 0) or (rg is not None and rg >= C.MIN_REV_GROWTH)):
        fails.append("no profit/revenue growth")
    if mcap is None:
        gaps.append("market cap")
    elif mcap < C.MIN_MCAP:
        fails.append("too small / illiquid")
    cp = cfo_pat(fund)
    if not _is_fin(fund, industry) and cp is not None and cp < C.MIN_CFO_PAT:
        fails.append(f"cash conversion {cp:.2f}x < {C.MIN_CFO_PAT:.1f}x (profit not turning into cash)")
    if gaps:
        fails.append(f"{INSUFFICIENT}: {', '.join(gaps)} unavailable")
    return len(fails) == 0, fails


def cfo_pat(fund):
    """Trailing operating cash flow / net profit. None when unknown or profit <= 0 (not judged here)."""
    ocf, ni = fund.get("operatingCashflow"), fund.get("netIncomeToCommon")
    if ocf is None or ni is None or ni <= 0:
        return None
    return ocf / ni


def is_core_quality(fund, industry=""):
    roe, de = fund.get("returnOnEquity") or 0, fund.get("debtToEquity")
    de_ok = _is_fin(fund, industry) or de is None or de <= C.CORE_MAX_DE
    return roe >= C.CORE_MIN_ROE and de_ok


def quality_score(fund):
    """0-100 blend used only to rank core candidates."""
    roe = min((fund.get("returnOnEquity") or 0) / 0.40, 1)
    pm = min(max(fund.get("profitMargins") or 0, 0) / 0.25, 1)
    g = min(max(fund.get("earningsGrowth") or fund.get("revenueGrowth") or 0, 0) / 0.30, 1)
    de = fund.get("debtToEquity")
    debt = 1.0 if de is None else max(0, 1 - de / 150)
    return round(100 * (0.4 * roe + 0.2 * pm + 0.25 * g + 0.15 * debt), 1)


def _ret(c, n):
    return c.iloc[-1] / c.iloc[-n - 1] - 1 if len(c) > n else np.nan


def _rs_raw(c):
    # O'Neil-style weighting: recent quarter counts double
    r = [_ret(c, n) for n in (63, 126, 189, 252)]
    r = [x if not np.isnan(x) else 0 for x in r]
    return 0.4 * r[0] + 0.2 * r[1] + 0.2 * r[2] + 0.2 * r[3]


def technicals(df):
    """Trend/strength snapshot for one stock. None if not enough history."""
    if df is None or len(df) < 210:
        return None
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    s50, s150, s200 = c.rolling(50).mean(), c.rolling(150).mean(), c.rolling(200).mean()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean().iloc[-1]
    close = float(c.iloc[-1])
    hi52, lo52 = float(h.iloc[-252:].max()), float(l.iloc[-252:].min())
    vol50 = float(v.iloc[-51:-1].mean())
    prior20_high = float(h.iloc[-21:-1].max())
    t = {
        "close": round(close, 2),
        "chg_1d": round(float(_ret(c, 1)) * 100, 2),
        "s50": float(s50.iloc[-1]), "s150": float(s150.iloc[-1]), "s200": float(s200.iloc[-1]),
        "atr": float(atr),
        "hi52": hi52, "lo52": lo52,
        "from_high": round((close / hi52 - 1) * 100, 1),
        "ext50": round((close / s50.iloc[-1] - 1) * 100, 1),
        "vol_x": round(float(v.iloc[-1]) / vol50, 2) if vol50 else 0,
        "rs_raw": _rs_raw(c),
        "ret_3m": round(float(_ret(c, 63)) * 100, 1),
        "ret_1w": round(float(_ret(c, 5)) * 100, 1),
        "ret_1m": round(float(_ret(c, 21)) * 100, 1),
    }
    t["trend_ok"] = bool(
        close > t["s50"] > t["s150"] > t["s200"]
        and s200.iloc[-1] > s200.iloc[-21]          # 200DMA rising for a month
        and close >= 1.30 * lo52                     # well off the lows
        and close >= 0.75 * hi52                     # near the highs
    )
    t["breakout"] = bool(close >= prior20_high and t["vol_x"] >= C.BREAKOUT_VOL)
    t["extended"] = t["ext50"] > C.EXTENDED_PCT * 100
    return t


def add_rs_rating(rows, index_df):
    """Percentile rank (1-99) of each stock's weighted return vs the whole universe."""
    idx_rs = _rs_raw(index_df["Close"]) if index_df is not None and len(index_df) > 252 else 0
    vals = pd.Series({r["symbol"]: r["tech"]["rs_raw"] for r in rows})
    ranks = vals.rank(pct=True)
    for r in rows:
        r["tech"]["rs"] = int(max(1, min(99, round(ranks[r["symbol"]] * 99))))
        r["tech"]["beats_nifty"] = r["tech"]["rs_raw"] > idx_rs


def size_momentum(t):
    """Stop = tighter of 50DMA / 2xATR, never wider than MAX_STOP. Qty = min(risk-based, slot cap)."""
    entry = t["close"]
    stop = max(t["s50"] * 0.99, entry - 2 * t["atr"], entry * (1 - C.MAX_STOP))
    stop = min(stop, entry * 0.97)  # at least 3% room so noise doesn't stop you out
    risk_ps = entry - stop
    slot = C.CAPITAL * C.MOM_PCT / C.MOM_SLOTS
    qty = math.floor(min(C.CAPITAL * C.RISK_PCT / risk_ps, slot / entry)) if risk_ps > 0 else 0
    target = entry + 2 * risk_ps
    return {"entry": round(entry, 2), "stop": round(stop, 2), "stop_pct": round((1 - stop / entry) * 100, 1),
            "target_2r": round(target, 2), "qty": qty, "value": round(qty * entry),
            "max_loss": round(qty * risk_ps)}


def size_core(t):
    slot = C.CAPITAL * C.CORE_PCT / C.CORE_SLOTS
    qty = math.floor(slot / t["close"])
    return {"entry": t["close"], "qty": qty, "value": round(qty * t["close"]),
            "review_below": round(t["s200"], 2)}


def classify(rows):
    """Splits gated stocks into momentum signals and core picks."""
    mom, core, watch = [], [], []
    for r in rows:
        t, f = r["tech"], r["fund"]
        if not r["gate"]:
            continue
        if t["trend_ok"] and t["rs"] >= C.MIN_RS:
            if t["extended"]:
                r["signal"] = "EXTENDED - wait for pullback"
                watch.append(r)
            elif t["breakout"]:
                r["signal"] = "BUY - breakout on volume"
                r["plan"] = size_momentum(t)
                mom.append(r)
            else:
                r["signal"] = "WATCH - in uptrend, await breakout"
                r["plan"] = size_momentum(t)
                watch.append(r)
        if is_core_quality(f, r.get("industry")) and t["close"] > t["s200"] and not t["extended"]:
            r2 = dict(r)
            r2["qscore"] = quality_score(f)
            r2["plan_core"] = size_core(t)
            core.append(r2)
    mom.sort(key=lambda r: -r["tech"]["rs"])
    watch.sort(key=lambda r: (-int(r["signal"].startswith("WATCH")), -r["tech"]["rs"]))
    core.sort(key=lambda r: -(r["qscore"] + r["tech"]["rs"] * 0.3))
    return mom, core[:10], watch[:20]


def _pct(x):
    return "n/a" if x is None else f"{x:.0%}"
