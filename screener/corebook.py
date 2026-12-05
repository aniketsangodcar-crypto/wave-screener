"""Core (Buffett) paper book: buy quality companies in a healthy trend and hold them for as long as
the quality lasts. Persisted in data/core_book.json.

Entry : a core candidate (quality gate + strong ROE/low debt + above the 200-day average, not extended)
        is bought at the next session's open, equal weight, up to CORE_POSITIONS names.
Exit  : (1) quality fails on CORE_FAIL_SESSIONS consecutive sessions (one bad Yahoo read can't force a sale), or
        (2) safety net: close CORE_MAX_DD below the highest close since entry (set 0 to disable).
        Exits are decided at a close and executed at the next open. No price target, no time limit.
"""
import json
import math
import os

import pandas as pd

from . import config as C
from .costs import fill_price, order_cost

PATH = lambda: os.path.join(C.DATA_DIR, "core_book.json")  # noqa: E731


def load():
    if os.path.exists(PATH()):
        with open(PATH()) as f:
            return json.load(f)
    return {"version": 1, "capital": C.CORE_CAPITAL, "cash": C.CORE_CAPITAL, "pending": [], "open": [],
            "closed": [], "history": [], "last_bar": None, "skipped": []}


def save(b):
    os.makedirs(C.DATA_DIR, exist_ok=True)
    with open(PATH(), "w") as f:
        json.dump(b, f, indent=1, default=str)


def _bar(df, d):
    if df is None:
        return None
    try:
        r = df.loc[pd.Timestamp(d)]
    except KeyError:
        return None
    if isinstance(r, pd.DataFrame):
        r = r.iloc[-1]
    if r[["Open", "Close"]].isna().any():
        return None
    return {"open": float(r["Open"]), "close": float(r["Close"])}


def _equity(b):
    return b["cash"] + sum(p["qty"] * p.get("last_price", p["entry_price"]) for p in b["open"])


def _mark(p, px):
    p["last_price"] = round(px, 2)
    p["value"] = round(p["qty"] * px, 2)
    p["pnl"] = round(p["value"] - p["capital"] - p["costs"], 2)
    p["pnl_pct"] = round(p["pnl"] / p["capital"] * 100, 2)


def update(b, prices, calendar, candidates, quality, session_date):
    """candidates: ranked core picks [{symbol, name, qscore, ...}]. quality(sym) -> (ok|None, reasons)."""
    days = [d for d in calendar if (b["last_bar"] is None or str(d.date()) > b["last_bar"]) and str(d.date()) <= session_date]
    if b["last_bar"] is None:
        days = days[-1:]
    for d in days:
        ds = str(d.date())
        if b["last_bar"] is not None:
            still = []
            for p in b["open"]:                         # exits decided at the previous close
                bar = _bar(prices.get(p["symbol"]), ds)
                if p.get("exit_pending") and bar:
                    px = fill_price(bar["open"], "sell")
                    val = p["qty"] * px
                    c = order_cost(val, "sell")
                    b["cash"] += val - c
                    p["costs"] += c
                    p.update(status="closed", exit_date=ds, exit_price=round(px, 2), exit_reason=p.pop("exit_pending"),
                             pnl=round(val - p["capital"] - p["costs"], 2))
                    p["pnl_pct"] = round(p["pnl"] / p["capital"] * 100, 2)
                    b["closed"].append(p)
                else:
                    still.append(p)
            b["open"] = still
            eq = _equity(b)
            for o in b["pending"]:                      # entries queued at the previous close
                bar = _bar(prices.get(o["symbol"]), ds)
                if bar is None:
                    b["skipped"].append({"symbol": o["symbol"], "date": ds, "why": "no candle on entry day"}); continue
                px = fill_price(bar["open"], "buy")
                alloc = min(eq / C.CORE_POSITIONS, b["cash"])
                qty = math.floor(alloc / (px * 1.002))
                if qty < 1:
                    b["skipped"].append({"symbol": o["symbol"], "date": ds, "why": "not enough cash"}); continue
                cost = order_cost(qty * px, "buy")
                b["cash"] -= qty * px + cost
                p = {**o, "entry_date": ds, "entry_price": round(px, 2), "qty": qty, "capital": round(qty * px, 2),
                     "costs": cost, "peak": px, "fails": 0, "status": "open"}
                b["open"].append(p)
            b["pending"] = []
        for p in b["open"]:                             # mark to the close, track the peak, check the safety net
            bar = _bar(prices.get(p["symbol"]), ds)
            if bar is None:
                continue
            p["peak"] = max(p["peak"], bar["close"])
            p["days"] = len([x for x in calendar if p["entry_date"] <= str(x.date()) <= ds])
            _mark(p, bar["close"])
            if C.CORE_MAX_DD > 0 and bar["close"] <= p["peak"] * (1 - C.CORE_MAX_DD) and not p.get("exit_pending"):
                p["exit_pending"] = f"safety net: {C.CORE_MAX_DD:.0%} below peak"
        eq = _equity(b)
        b["history"] = [h for h in b["history"] if h["date"] != ds] + [
            {"date": ds, "equity": round(eq, 2), "cash": round(b["cash"], 2), "positions": len(b["open"])}]
        b["last_bar"] = ds
    if days:                                            # one quality check per new session
        for p in b["open"]:
            ok, reasons = quality(p["symbol"])
            if ok is None:
                continue                                # fundamentals unavailable: neither pass nor fail
            p["fails"] = 0 if ok else p.get("fails", 0) + 1
            p["quality_note"] = "quality intact" if ok else "; ".join(reasons) or "quality check failed"
            if p["fails"] >= C.CORE_FAIL_SESSIONS and not p.get("exit_pending"):
                p["exit_pending"] = "quality failed: " + p["quality_note"]
    held = {p["symbol"] for p in b["open"]} | {o["symbol"] for o in b["pending"]}
    slots = C.CORE_POSITIONS - len(b["open"]) - len(b["pending"])
    for c in candidates:
        if slots <= 0:
            break
        if c["symbol"] in held:
            continue
        b["pending"].append({"symbol": c["symbol"], "name": c.get("name", c["symbol"]), "signal_date": session_date,
                             "signal_close": c.get("close"), "qscore": c.get("qscore")})
        held.add(c["symbol"])
        slots -= 1
    b["skipped"] = b["skipped"][-100:]
    return b


def summary(b):
    eq = _equity(b)
    c = b["closed"]
    wins = [p for p in c if p["pnl"] > 0]
    curve = pd.Series({h["date"]: h["equity"] for h in b["history"]})
    dd = float((curve / curve.cummax() - 1).min() * 100) if len(curve) else 0.0
    return {"capital": b["capital"], "equity": round(eq), "cash": round(b["cash"]),
            "return_pct": round((eq / b["capital"] - 1) * 100, 2),
            "invested_pct": round((eq - b["cash"]) / eq * 100, 1) if eq else 0,
            "open": len(b["open"]), "pending": len(b["pending"]), "closed": len(c),
            "win_rate": round(len(wins) / len(c) * 100, 1) if c else None,
            "realised": round(sum(p["pnl"] for p in c)), "unrealised": round(sum(p.get("pnl", 0) for p in b["open"])),
            "max_dd": round(dd, 2), "since": b["history"][0]["date"] if b["history"] else None}
