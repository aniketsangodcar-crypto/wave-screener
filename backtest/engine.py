"""Event-driven daily portfolio backtest.

Day t:  (1) fill orders queued at t-1's close at t's OPEN  (2) run stops/targets on t's bar
        (3) mark equity at t's close  (4) score at t's close and queue orders for t+1.
Signals only see data up to t. Regime is the regime AS OF t. Costs and slippage on every fill.
"""
import contextlib

import pandas as pd

from screener import config as C
from screener import execution as E
from screener import regime as R
from screener import risk, scoring, strategy


@contextlib.contextmanager
def params(**kw):
    old = {k: getattr(C, k) for k in kw}
    for k, v in kw.items():
        setattr(C, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(C, k, v)


def prepare(frames, reg, bench):
    scored = scoring.score(strategy.panel(frames), bench)
    days = {d: g.droplevel(0) for d, g in scored[scored["score"] >= C.SCORE_WATCH].groupby(level=0)}
    bars = {s: f[["open", "high", "low", "close"]].dropna().to_dict("index") for s, f in frames.items()}
    dates = [d for d in sorted(set(scored.index.get_level_values(0))) if d in reg.index]
    return {"days": days, "bars": bars, "dates": dates, "reg": reg}


def run(prep, capital=None, start=None, end=None):
    capital = capital or C.PAPER_CAPITAL
    cash, positions, pending, cooldown = capital, {}, [], {}
    trades, skipped, curve = [], [], []
    dates = [d for d in prep["dates"] if (start is None or d >= start) and (end is None or d <= end)]
    for i, d in enumerate(dates):
        ds = str(d.date())
        for o in pending:                                    # 1) next-session open fills
            bar = prep["bars"][o["symbol"]].get(d)
            if bar is None:
                skipped.append({"symbol": o["symbol"], "date": ds, "why": "no bar on entry day"}); continue
            pos, why = E.open_position(o, bar, ds)
            if pos is None:
                skipped.append({"symbol": o["symbol"], "date": ds, "why": why}); continue
            need = pos["capital"] + pos["costs"]
            if need > cash:
                skipped.append({"symbol": o["symbol"], "date": ds, "why": "insufficient cash"}); continue
            cash -= need
            positions[o["symbol"]] = pos
        pending = []
        for s in list(positions):                            # 2) manage open trades on today's bar
            bar = prep["bars"][s].get(d)
            if bar is None:
                continue
            pos = positions[s]
            p0, c0 = pos["proceeds"], pos["costs"]
            E.step(pos, bar, ds)
            cash += (pos["proceeds"] - p0) - (pos["costs"] - c0)
            if pos["status"] == "closed":
                trades.append(_rec(pos)); cooldown[s] = i; del positions[s]
        mtm = sum(p["qty_open"] * p.get("last_price", p["entry_price"]) for p in positions.values())
        equity = cash + mtm
        state = prep["reg"].at[d, "state"]
        curve.append({"date": d, "equity": equity, "exposure": mtm / equity if equity else 0, "regime": state})
        if i == len(dates) - 1:
            break
        day = prep["days"].get(d)                            # 4) signals at today's close -> tomorrow's orders
        if day is None:
            continue
        rules = R.rules(state)
        buys, _ = strategy.pick(day, state)
        max_pos = int(C.MAX_POSITIONS * rules["slots"])
        expo = mtm
        for b in buys:
            s = b["symbol"]
            if s in positions or (s in cooldown and i - cooldown[s] < C.COOLDOWN):
                continue
            if len(positions) + len(pending) >= max_pos:
                break
            pl = b["plan"]
            qty = risk.size(equity, pl["entry"], pl["stop"], rules["size"])
            room = C.MAX_EXPOSURE * equity - expo
            qty = min(qty, int(room // pl["entry"])) if room > 0 else 0
            if qty < 1:
                continue
            expo += qty * pl["entry"]
            pending.append({"symbol": s, "signal_date": ds, "signal_close": pl["entry"], "stop": pl["stop"],
                            "qty": qty, "max_risk": qty * (pl["entry"] - pl["stop"]) * 1.25, "atr": b["atr"],
                            "score": b["score"], "regime": state, "band": b["band"], "setup": b.get("setup")})
    for s, pos in positions.items():                         # open at the end: marked, flagged
        r = _rec(pos); r["exit_reason"] = "open at end of test"; trades.append(r)
    eq = pd.DataFrame(curve).set_index("date") if curve else pd.DataFrame(columns=["equity"])
    return {"trades": trades, "equity": eq, "skipped": skipped, "capital": capital}


def _rec(p):
    return {k: p.get(k) for k in ("symbol", "signal_date", "entry_date", "exit_date", "entry_price", "exit_price",
                                  "qty", "capital", "max_risk", "pnl", "pnl_pct", "sessions", "exit_reason",
                                  "regime", "score", "band", "costs", "setup")}
