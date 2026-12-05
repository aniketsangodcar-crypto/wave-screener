"""Turns indicator frames into ranked, risk-planned signals. Shared by live runs and the backtest."""
import pandas as pd

from . import config as C
from . import regime as R
from . import risk, scoring
from .indicators import frame, weighted_return

PANEL_COLS = ["open", "high", "low", "close", "ema9", "ema20", "ema50", "sma50", "sma100", "sma150", "sma200",
              "sma200_slope", "atr", "atr_pct", "rsi", "macd", "macd_sig", "macd_hist", "adx", "pdi", "mdi",
              "vol_x", "turnover_cr", "hi20", "hi55", "lo10", "lo3", "phigh", "hi252", "from_high", "close_pos", "ret_1m",
              "ret_3m", "rs_raw"]


def frames_for(prices):
    out = {}
    for s, df in prices.items():
        if df is not None and len(df) >= 210:
            out[s] = frame(df)
    return out


def panel(frames, last_only=False):
    parts = []
    for s, f in frames.items():
        d = f[PANEL_COLS].tail(1) if last_only else f[PANEL_COLS]
        d = d.copy()
        d["symbol"] = s
        parts.append(d)
    p = pd.concat(parts)
    p.index.name = "date"
    return p.set_index("symbol", append=True).sort_index()


def bench(n50, n500=None):
    b = pd.DataFrame({"n50": weighted_return(n50["Close"])})
    b["n500"] = weighted_return(n500["Close"]).reindex(b.index).ffill() if n500 is not None and len(n500) else b["n50"]
    return b


def pick(day, state, equity=None):
    """day: scored rows for ONE date indexed by symbol. Returns (buys, watch) lists of dicts, best first."""
    rules = R.rules(state)
    min_score = C.SCORE_STRONG if rules["min_score"] == "strong" else C.SCORE_BUY
    buys, watch = [], []
    floor = min(C.SCORE_WATCH, C.PULLBACK_MIN_SCORE)
    for sym, r in day[day["score"] >= floor].sort_values("score", ascending=False).iterrows():
        ok, why, setup = scoring.trigger_ok(r, rules["strict"], min_score)
        sup = r["lo3"] if setup == "pullback" else r["lo10"]
        pl = risk.plan(float(r["close"]), float(r["atr"]), float(sup) if sup == sup else None)
        item = {"symbol": sym, "score": float(r["score"]), "band": scoring.band(r["score"]), "plan": pl,
                "factors": {k: round(float(r[f"f_{k}"]) * w, 1) for k, w in scoring.WEIGHTS.items()},
                "close": float(r["close"]), "atr": float(r["atr"]), "rsi": round(float(r["rsi"]), 1),
                "adx": round(float(r["adx"]), 1), "vol_x": round(float(r["vol_x"]), 2), "rs": int(r["rs_pct"]),
                "beats_n50": bool(r["beats_n50"]), "beats_n500": bool(r["beats_n500"]),
                "bo20": bool(r["bo20"]), "bo55": bool(r["bo55"]), "macd_hist": round(float(r["macd_hist"]), 3),
                "from_high": round(float(r["from_high"]) * 100, 1), "stretch": round(float(r["stretch"]) * 100, 1)}
        item["setup"] = setup
        if ok and pl["rr"] < C.MIN_RR:
            ok, why = False, f"reward/risk {pl['rr']} < {C.MIN_RR}"
        if ok and not rules["allow"]:
            ok, why = False, f"regime {state}: no new longs"
        item["reason"] = why
        (buys if ok else watch).append(item)
    for extra in buys[C.MAX_SIGNALS:]:
        extra["reason"] = f"ranked below top {C.MAX_SIGNALS}"
        watch.insert(0, extra)
    return buys[:C.MAX_SIGNALS], watch
