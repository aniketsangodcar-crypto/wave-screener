"""Writes the data the website reads: docs/data.json (everything) and docs/series.json (price history).

The site itself (docs/index.html, app.js, app.css) is static and renders from these files.
"""
import json
import math
import os

from . import config as C

FUND_KEYS = {"pe": "trailingPE", "fpe": "forwardPE", "pb": "priceToBook", "roe": "returnOnEquity",
             "roa": "returnOnAssets", "de": "debtToEquity", "opm": "operatingMargins", "npm": "profitMargins",
             "rev_g": "revenueGrowth", "eps_g": "earningsGrowth", "mcap": "marketCap", "promoter": "heldPercentInsiders",
             "inst": "heldPercentInstitutions", "target": "targetMeanPrice", "target_hi": "targetHighPrice",
             "target_lo": "targetLowPrice", "analysts": "numberOfAnalystOpinions", "rating": "recommendationKey",
             "beta": "beta", "ev_ebitda": "enterpriseToEbitda", "current_ratio": "currentRatio",
             "revenue": "totalRevenue", "fcf": "freeCashflow", "div": "dividendRate", "eps": "trailingEps",
             "bv": "bookValue", "res": "earningsTimestamp", "exd": "exDividendDate", "asof": "_t"}
TECH_KEYS = ("close", "chg_1d", "ret_1w", "ret_1m", "ret_3m", "rs", "from_high", "ext50", "vol_x", "trend_ok",
             "breakout", "extended", "s50", "s150", "s200", "hi52", "lo52", "atr")


def _clean(v):
    if hasattr(v, "item") and not isinstance(v, (list, dict, str)):   # numpy bool/float -> python (was "False")
        v = v.item()
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else round(v, 4)
    return v


def no_nan(x):
    """NaN/Infinity are not valid JSON (browsers refuse the whole file): turn them into null."""
    if isinstance(x, float):
        return None if math.isnan(x) or math.isinf(x) else x
    if isinstance(x, dict):
        return {k: no_nan(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [no_nan(v) for v in x]
    try:
        import numpy as np
        if isinstance(x, np.floating):
            return no_nan(float(x))
        if isinstance(x, np.integer):
            return int(x)
    except ImportError:
        pass
    return x


def slim(r, sector_pe=None, fin=None):
    f, t = r.get("fund") or {}, r.get("tech") or {}
    out = {"symbol": r["symbol"], "name": r.get("name") or r["symbol"], "industry": r.get("industry") or "",
           "signal": r.get("signal", ""), "gate": r.get("gate"), "gate_fails": r.get("gate_fails", []),
           "gate_status": r.get("gate_status"), "coverage": r.get("coverage"), "unverified": r.get("unverified") or {},
           "f": {k: _clean(f.get(v)) for k, v in FUND_KEYS.items()},
           "t": {k: _clean(t.get(k)) for k in TECH_KEYS}}
    px = t.get("close")
    if f.get("dividendRate") and px and px == px:
        out["f"]["div_yield"] = round(f["dividendRate"] / px * 100, 2)
    eps, bv = f.get("trailingEps"), f.get("bookValue")
    if eps and bv and eps > 0 and bv > 0:
        out["f"]["graham"] = round(math.sqrt(22.5 * eps * bv), 1)
    if sector_pe:
        out["f"]["sector_pe"] = sector_pe.get(r.get("industry") or "Other")
    for k in ("plan", "plan_core", "qscore", "ai", "news", "m", "dq", "verdict"):
        if r.get(k):
            out[k] = r[k]
    if out.get("m"):
        out["m"] = {k: v for k, v in out["m"].items() if k != "band"}      # BAND retired (Phase 1)
    v = r.get("verdict")
    if v:                                          # one call per row: the old signal text becomes a setup note
        note = (out["signal"] or "").split(" - ", 1)[-1] if " - " in (out["signal"] or "") else ""
        out["setup"] = note or None
        out["signal"] = v["verdict"] + (f" - {note}" if note and v["verdict"] not in ("AVOID", "INSUFFICIENT DATA") else "")
    if fin:
        out["fin"] = fin
    return out


def series(prices, symbols, bars=250):
    out = {}
    for s in symbols:
        df = prices.get(s)
        if df is None or not len(df):
            continue
        d = df.tail(bars)
        out[s] = {"t": [int(x.timestamp()) for x in d.index],
                  "o": [round(float(x), 2) for x in d["Open"]], "h": [round(float(x), 2) for x in d["High"]],
                  "l": [round(float(x), 2) for x in d["Low"]], "c": [round(float(x), 2) for x in d["Close"]],
                  "v": [int(x) if x == x else 0 for x in d["Volume"]]}
    return out


def write(result, all_rows, price_series=None):
    os.makedirs(C.DOCS_DIR, exist_ok=True)
    spe, fins = result.get("sector_pe") or {}, result.get("financials") or {}
    detail = {r["symbol"] for r in result["momentum"] + result["core"] + result["watch"]}
    v2 = result.get("v2") or {}
    detail |= {i["symbol"] for i in v2.get("signals", []) + v2.get("watchlist", [])}
    data = {
        "run_at": result["run_at_ist"], "freshness": result.get("freshness"), "market_mood": result.get("market_mood", ""),
        "ai_model": result.get("ai_model"), "stats": result["stats"], "market": result.get("market", {}),
        "config": {"ticket": 10000, "target_pct": 5, "risk_pct": C.RISK_PCT * 100, "max_stop": C.MAX_STOP * 100},
        "momentum": [slim(r, spe, fins.get(r["symbol"])) for r in result["momentum"]],
        "core": [slim(r, spe, fins.get(r["symbol"])) for r in result["core"]],
        "watch": [slim(r, spe, fins.get(r["symbol"])) for r in result["watch"]],
        "stocks": [slim(r, spe, fins.get(r["symbol"]) if r["symbol"] in detail else None) for r in all_rows],
        "v2": result.get("v2"),
        "private_state": result.get("private_state"), "private_enc": result.get("private_enc"),
    }
    if C.PUBLISH_HOLDINGS:
        data["holdings"] = result.get("holdings")
    with open(os.path.join(C.DOCS_DIR, "data.json"), "w") as f:
        json.dump(no_nan(data), f, default=str, separators=(",", ":"), allow_nan=False)
    with open(os.path.join(C.DOCS_DIR, "series.json"), "w") as f:
        json.dump(no_nan(price_series or {}), f, separators=(",", ":"), allow_nan=False)
