"""Paper trading v2: realistic simulated execution, persisted in data/book.json.

Signal at the close of day T -> order queued -> filled at T+1 OPEN (skipped if it gaps beyond the entry
zone or below the stop) -> managed bar by bar with the same engine the backtest uses. Only completed daily
candles are processed, and each one only once, so re-running the job never double-counts.
"""
import json
import os

import pandas as pd

from . import config as C
from . import execution as E
from . import regime as R
from . import risk

PATH = lambda: os.path.join(C.DATA_DIR, "book.json")  # noqa: E731


def load():
    if os.path.exists(PATH()):
        with open(PATH()) as f:
            return json.load(f)
    return {"version": 2, "capital": C.PAPER_CAPITAL, "cash": C.PAPER_CAPITAL, "pending": [], "open": [],
            "closed": [], "skipped": [], "history": [], "last_bar": None, "signal_ids": [], "exits": {}}


def save(b):
    os.makedirs(C.DATA_DIR, exist_ok=True)
    with open(PATH(), "w") as f:
        json.dump(b, f, indent=1, default=str)


def _bar(df, d):
    try:
        r = df.loc[pd.Timestamp(d)]
    except KeyError:
        return None
    if isinstance(r, pd.DataFrame):
        r = r.iloc[-1]
    if r[["Open", "High", "Low", "Close"]].isna().any():
        return None
    return {"open": float(r["Open"]), "high": float(r["High"]), "low": float(r["Low"]), "close": float(r["Close"])}


def _adjust_for_actions(p, df):
    """Yahoo back-adjusts history after a split/bonus; rescale our stored prices to match."""
    ref = p.get("ref")
    if not ref:
        return
    bar = _bar(df, ref["date"])
    if not bar or not ref.get("close"):
        return
    r = bar["close"] / ref["close"]
    if abs(r - 1) > 0.02:
        for k in ("entry_price", "stop", "init_stop", "target", "peak", "last_price"):
            if p.get(k) is not None:
                p[k] = round(p[k] * r, 2)
        p["qty"], p["qty_open"] = round(p["qty"] / r), round(p["qty_open"] / r)
        for f in p["fills"]:
            f["price"], f["qty"] = round(f["price"] * r, 2), round(f["qty"] / r)
        p.setdefault("events", []).append(f"price history rescaled x{r:.4f} on {ref['date']} (split/bonus)")


def _equity(b):
    return b["cash"] + sum(p["qty_open"] * p.get("last_price", p["entry_price"]) for p in b["open"])


def update(b, prices, calendar, buys, regime_state, session_date, names=None):
    """prices: completed daily OHLCV per symbol. calendar: trading dates (index of Nifty). buys: today's signals."""
    names = names or {}
    days = [d for d in calendar if (b["last_bar"] is None or str(d.date()) > b["last_bar"]) and str(d.date()) <= session_date]
    if b["last_bar"] is None:
        days = days[-1:]                       # brand-new book starts today, no back-filling
    for d in days:
        ds = str(d.date())
        if b["last_bar"] is not None:          # (a) fill orders queued at the previous close
            for o in b["pending"]:
                df = prices.get(o["symbol"])
                bar = _bar(df, ds) if df is not None else None
                if bar is None:
                    b["skipped"].append({"symbol": o["symbol"], "date": ds, "why": "no candle on entry day"}); continue
                pos, why = E.open_position(o, bar, ds)
                if pos is None:
                    b["skipped"].append({"symbol": o["symbol"], "signal_date": o["signal_date"], "date": ds, "why": why}); continue
                if pos["capital"] + pos["costs"] > b["cash"]:
                    b["skipped"].append({"symbol": o["symbol"], "date": ds, "why": "insufficient cash"}); continue
                b["cash"] -= pos["capital"] + pos["costs"]
                b["open"].append(pos)
            b["pending"] = []
        still = []                             # (b) manage open positions on this bar
        for p in b["open"]:
            df = prices.get(p["symbol"])
            if df is not None:
                _adjust_for_actions(p, df)
            bar = _bar(df, ds) if df is not None else None
            if bar is None:
                still.append(p); continue
            p0, c0 = p["proceeds"], p["costs"]
            E.step(p, bar, ds)
            b["cash"] += (p["proceeds"] - p0) - (p["costs"] - c0)
            p["ref"] = {"date": ds, "close": bar["close"]}
            if p["status"] == "closed":
                b["closed"].append(p); b["exits"][p["symbol"]] = ds
            else:
                still.append(p)
        b["open"] = still
        eq = _equity(b)
        mtm = eq - b["cash"]
        b["history"] = [h for h in b["history"] if h["date"] != ds] + [
            {"date": ds, "equity": round(eq, 2), "cash": round(b["cash"], 2), "exposure": round(mtm / eq * 100, 1) if eq else 0,
             "positions": len(b["open"]), "regime": regime_state}]
        b["last_bar"] = ds
    _queue(b, buys, regime_state, session_date, calendar, names)
    b["skipped"] = b["skipped"][-200:]
    return b


def _queue(b, buys, state, session_date, calendar, names):
    rules = R.rules(state)
    max_pos = int(C.MAX_POSITIONS * rules["slots"])
    eq = _equity(b)
    expo = eq - b["cash"] + sum(o["qty"] * o["signal_close"] for o in b["pending"])
    held = {p["symbol"] for p in b["open"]} | {o["symbol"] for o in b["pending"]}
    cal = [str(d.date()) for d in calendar]
    for s in buys:
        sid = f"{session_date}:{s['symbol']}"
        if sid in b["signal_ids"] or s["symbol"] in held:
            continue
        last_exit = b["exits"].get(s["symbol"])
        if last_exit and session_date in cal and last_exit in cal \
                and cal.index(session_date) - cal.index(last_exit) < C.COOLDOWN:
            b["skipped"].append({"symbol": s["symbol"], "date": session_date, "why": "cool-down after recent exit"}); continue
        if len(b["open"]) + len(b["pending"]) >= max_pos:
            b["skipped"].append({"symbol": s["symbol"], "date": session_date, "why": f"position limit ({max_pos}) for {state}"}); continue
        pl = s["plan"]
        qty = risk.size(eq, pl["entry"], pl["stop"], rules["size"])
        room = C.MAX_EXPOSURE * eq - expo
        qty = min(qty, int(room // pl["entry"])) if room > 0 else 0
        if qty < 1:
            b["skipped"].append({"symbol": s["symbol"], "date": session_date, "why": "exposure cap reached"}); continue
        expo += qty * pl["entry"]
        b["pending"].append({"symbol": s["symbol"], "name": names.get(s["symbol"], s["symbol"]), "signal_date": session_date,
                             "signal_close": pl["entry"], "stop": pl["stop"], "qty": qty,
                             "max_risk": round(qty * (pl["entry"] - pl["stop"]) * 1.25, 2), "atr": s["atr"],
                             "score": s["score"], "band": s["band"], "regime": state, "setup": s.get("setup")})
        b["signal_ids"].append(sid)
        held.add(s["symbol"])
    b["signal_ids"] = b["signal_ids"][-2000:]


def summary(b):
    c, o = b["closed"], b["open"]
    eq = _equity(b)
    wins = [p for p in c if p["pnl"] > 0]
    gl = -sum(p["pnl"] for p in c if p["pnl"] <= 0)
    curve = pd.Series({h["date"]: h["equity"] for h in b["history"]})
    dd = float((curve / curve.cummax() - 1).min() * 100) if len(curve) else 0.0
    return {"capital": b["capital"], "equity": round(eq), "cash": round(b["cash"]),
            "return_pct": round((eq / b["capital"] - 1) * 100, 2),
            "exposure_pct": round((eq - b["cash"]) / eq * 100, 1) if eq else 0,
            "open": len(o), "pending": len(b["pending"]), "closed": len(c),
            "win_rate": round(len(wins) / len(c) * 100, 1) if c else None,
            "profit_factor": round(sum(p["pnl"] for p in wins) / gl, 2) if gl > 0 else None,
            "realised": round(sum(p["pnl"] for p in c)), "unrealised": round(sum(p["unrealised"] for p in o)),
            "risk_open": round(sum(max(0, (p.get("last_price", p["entry_price"]) - p["stop"])) * p["qty_open"] for p in o)),
            "max_dd": round(dd, 2), "since": b["history"][0]["date"] if b["history"] else None,
            "avg_hold": round(sum(p["sessions"] for p in c) / len(c), 1) if c else None}
