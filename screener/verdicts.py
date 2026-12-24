"""Runs the confluence engine over every row, publishes docs/verdicts.json and tracks verdict changes (Phases 1/3/6).

docs/verdicts.json is the single source of truth for "what is the call on this stock": the Wave site, Ticker Analyst
and the Telegram alerts all read it. data/verdicts_prev.json keeps the previous session's calls so the site can show
the change since yesterday and alerts fire only on real changes.
"""
import json
import os
import statistics
import time
import urllib.request
from datetime import datetime

from core import confluence as CF
from core import elliott
from . import config as C

TA_WATCHLIST_URL = os.getenv("TA_WATCHLIST_URL",
                             "https://aniketsangodcar-crypto.github.io/wave-screener/ticker/data/watchlist.json")


def ta_feed(url=TA_WATCHLIST_URL, timeout=10):
    """Ticker Analyst's deterministic 10-question checks per symbol: {sym: {"passed", "answered", "symbol"}}.
    Never raises; an unreachable feed just means the Quality pillar runs without it."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            w = json.load(r)
    except Exception as ex:                       # noqa: BLE001
        print("[verdicts] Ticker Analyst feed unavailable:", type(ex).__name__)
        return {}
    out = {}
    for s in w.get("stocks", []):
        ch = s.get("checks") or {}
        if ch.get("answered"):
            out[s["symbol"]] = {"passed": ch["passed"], "answered": ch["answered"]}
    return out


def ta_symbols(url=TA_WATCHLIST_URL, timeout=10):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return [s["symbol"] for s in json.load(r).get("stocks", [])]
    except Exception:                             # noqa: BLE001
        return []


def sector_npm(rows):
    by = {}
    for r in rows:
        m = (r.get("fund") or r.get("f") or {}).get("profitMargins", (r.get("f") or {}).get("npm"))
        if m is not None and -0.5 < m < 0.6:
            by.setdefault(r.get("industry") or "Other", []).append(m)
    return {k: round(statistics.median(v), 4) for k, v in by.items() if len(v) >= 3}


def _ohlc(df, bars=elliott.WINDOW):
    if df is None or not len(df) or not {"High", "Low", "Close"} <= set(df.columns):
        return None
    d = df.tail(bars).dropna(subset=["High", "Low", "Close"])
    return {"h": d["High"].astype(float).tolist(), "l": d["Low"].astype(float).tolist(),
            "c": d["Close"].astype(float).tolist(), "dates": [str(x.date()) for x in d.index]}


def build(published_rows, prices, block_buy=False, session_date=None, sector_pe=None, ta=None, now=None):
    """published_rows: slim()-format rows. Returns {symbol: verdict dict}."""
    npm = sector_npm(published_rows)
    now_ts = (now or datetime.now()).timestamp()
    out = {}
    for r in published_rows:
        s = r["symbol"]
        asof = (r.get("f") or {}).get("asof")
        ctx = {"block_buy": block_buy, "session_date": session_date, "sector_pe": sector_pe or {}, "sector_npm": npm,
               "fund_age_days": None if not asof else (now_ts - asof) / 86400, "ta": (ta or {}).get(s)}
        v = CF.evaluate(r, _ohlc(prices.get(s)), ctx)
        v["fund_asof"] = None if not asof else datetime.fromtimestamp(asof).strftime("%Y-%m-%d")
        out[s] = v
    return out


def load_prev(path=None):
    path = path or os.path.join(C.DATA_DIR, "verdicts_prev.json")
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def changes(prev_doc, verdicts, session_date):
    """Verdict change vs the last DIFFERENT session (re-runs on the same session compare to the same baseline)."""
    base = prev_doc.get("baseline") if prev_doc.get("session") == session_date else prev_doc.get("current")
    base = base or {}
    out = {}
    for s, v in verdicts.items():
        was = (base.get(s) or {}).get("verdict")
        if was and was != v["verdict"]:
            out[s] = {"from": was, "to": v["verdict"],
                      "dir": "up" if CF.RANK[v["verdict"]] < CF.RANK.get(was, 99) else "down"}
    return out, base


def save_prev(verdicts, session_date, prev_doc, path=None):
    path = path or os.path.join(C.DATA_DIR, "verdicts_prev.json")
    base = prev_doc.get("baseline") if prev_doc.get("session") == session_date else prev_doc.get("current")
    slim = {s: {"verdict": v["verdict"], "positive": v["positive"],
                "invalidation": (v.get("plan") or {}).get("invalidation")} for s, v in verdicts.items()}
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump({"session": session_date, "baseline": base or {}, "current": slim, "saved": time.time()}, f,
                  separators=(",", ":"))


def publish(verdicts, chg, meta, path=None):
    """docs/verdicts.json: compact per-symbol calls + run metadata (freshness strip, methodology version)."""
    path = path or os.path.join(C.DOCS_DIR, "verdicts.json")
    doc = {"meta": meta, "verdicts": {
        s: {"verdict": v["verdict"], "price": v.get("price"), "dots": v["dots"], "positive": v["positive"], "reason": v["reason"],
            "caps": v["caps"], "plan": v["plan"], "change": chg.get(s), "fund_asof": v.get("fund_asof"),
            "wave": (v.get("wave") or {}).get("label"), "invalidation": (v.get("plan") or {}).get("invalidation")}
        for s, v in verdicts.items()}}
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(doc, f, separators=(",", ":"), allow_nan=False, default=str)
    return doc


def inline(v):
    """What every row in data.json carries (kept small: ~0.25 KB a row). The full breakdown is in verdict_detail.json."""
    m = {k: v.get(k) for k in ("verdict", "dots", "positive", "total", "reason", "change", "fund_asof")}
    m["caps"] = (v.get("caps") or [])[:3]
    if v.get("plan"):
        m["plan"] = v["plan"]
    return m


def publish_detail(verdicts, path=None):
    """docs/verdict_detail.json: pillars with reasons, wave view, valuation working, Darvas box - fetched by the stock
    page only when a stock is opened, so the main page stays light on phones."""
    path = path or os.path.join(C.DOCS_DIR, "verdict_detail.json")
    keys = ("verdict", "pillars", "caps", "plan", "reason", "wave", "darvas", "valuation", "fund_asof", "change", "positive",
            "dots", "price")
    with open(path, "w") as f:
        json.dump({s: {k: v.get(k) for k in keys} for s, v in verdicts.items()}, f, separators=(",", ":"),
                  allow_nan=False, default=str)
