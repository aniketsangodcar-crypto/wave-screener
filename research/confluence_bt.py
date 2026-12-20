"""Backtest of confluence tiers (Phase 3, 20 Dec 2026). Research only: never touches the paper books.

Question: do stocks with more positive pillars actually do better afterwards? If 3-pillar stocks do not beat 2-pillar
ones out of sample, the engine is reweighted - and this file says so in plain words.

What can be tested honestly on free data
  Trend, Structure (Elliott + Darvas) and the volume part of Catalyst are rebuilt point-in-time from prices: on each
  rebalance date only bars up to that date are used.
  Quality and Valuation can NOT be backtested: Yahoo gives today's fundamentals only, so any test would use future
  knowledge. They are excluded from the tier count here and that is stated on the page.
Mechanics
  Every 5 sessions, each stock's technical tier = number of positive technical pillars (0-3), and the verdict-style
  extension cap is applied (RSI > 75 or > 25% above the 50-DMA = no entry). Entry at the NEXT session's open plus
  slippage, exit after 20 sessions at the open (or at the plan stop if the low crosses it), round-trip costs from
  screener.costs and 20% short-term capital-gains tax on gains. First half of dates = in-sample, second = out-of-sample.
Survivorship
  The universe is today's list, so stocks that were delisted or dropped are missing. That flatters every tier by a
  similar amount; the comparison BETWEEN tiers is the point. Disclosed on the page.
"""
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import confluence as CF, elliott  # noqa: E402
from screener import config as C, costs, indicators as I  # noqa: E402
from screener.render import no_nan  # noqa: E402

STEP, HOLD, WARMUP = 5, 20, 210
STCG = 0.20
TECH = ("trend", "structure", "catalyst_volume")


def _tech_view(fr, i, rs_pct, h, lo, c):
    r = fr.iloc[i]
    t = {"close": r["close"], "s50": r["sma50"], "s150": r["sma150"], "s200": r["sma200"], "rs": rs_pct,
         "ext50": (r["close"] / r["sma50"] - 1) * 100 if r["sma50"] else None,
         "trend_ok": bool(r["close"] > r["sma50"] > r["sma150"] > r["sma200"] and r["sma200_slope"] > 0),
         "breakout": bool(r["close"] > r["hi20"]) if r["hi20"] == r["hi20"] else False,
         "vol_x": r["vol_x"], "atr": r["atr"]}
    m = {"rsi": r["rsi"], "adx": r["adx"]}
    row = {"t": t, "m": m}
    tr = CF.trend(row)[0]
    wave = elliott.count(h[:i + 1], lo[:i + 1], c[:i + 1])
    box = CF.darvas(h[:i + 1], lo[:i + 1], c[:i + 1])
    st = CF.structure(wave, box)[0]
    cv = 1 if (t["breakout"] and (t["vol_x"] or 0) >= 1.5) else 0
    extended = (m["rsi"] or 0) > CF.EXT_RSI or (t["ext50"] or 0) > CF.EXT_PCT
    return {"trend": tr, "structure": st, "catalyst_volume": cv, "extended": extended, "atr": t["atr"],
            "s50": t["s50"], "close": t["close"]}


def run(prices, step=STEP, hold=HOLD, warmup=WARMUP):
    frames = {s: I.frame(df) for s, df in prices.items() if df is not None and len(df) > warmup + hold + 5}
    if not frames:
        return {"ok": False, "reason": f"no stock has more than {warmup + hold + 5} bars"}
    cal = sorted(set().union(*[set(f.index) for f in frames.values()]))
    rs_raw = pd.DataFrame({s: f["rs_raw"] for s, f in frames.items()}).reindex(cal)
    rs_pct = rs_raw.rank(axis=1, pct=True) * 99
    trades = []
    dates = cal[warmup::step]
    for s, fr in frames.items():
        df = prices[s].reindex(fr.index)
        h, lo, c, o = (df[k].astype(float).tolist() for k in ("High", "Low", "Close", "Open"))
        pos = {d: i for i, d in enumerate(fr.index)}
        for d in dates:
            i = pos.get(d)
            if i is None or i + hold + 1 >= len(fr) or i < warmup:
                continue
            v = _tech_view(fr, i, rs_pct.at[d, s], h, lo, c)
            if any(x != x for x in (v["atr"], v["s50"])) or v["extended"]:
                continue
            tier = sum(1 for k in TECH if v[k] > 0)
            neg2 = any(v[k] <= -2 for k in ("trend", "structure"))
            entry = costs.fill_price(o[i + 1], "buy")
            stop = max(v["s50"] * 0.99, entry - 2 * v["atr"], entry * (1 - CF.MAX_STOP))
            stop = min(stop, entry * 0.97)
            exit_px, why = None, "time"
            for j in range(i + 1, i + 1 + hold):
                if lo[j] <= stop:
                    exit_px, why = costs.fill_price(min(o[j], stop) if o[j] < stop else stop, "sell"), "stop"
                    break
            if exit_px is None:
                exit_px = costs.fill_price(o[i + 1 + hold], "sell")
            val = 100000.0
            qty = val / entry
            gross = qty * (exit_px - entry)
            cst = costs.order_cost(val, "buy") + costs.order_cost(qty * exit_px, "sell")
            net = gross - cst
            net -= max(net, 0) * STCG
            trades.append({"symbol": s, "date": str(d.date()), "tier": tier, "veto": neg2, "ret": net / val * 100,
                           "why": why})
    if not trades:
        return {"ok": False, "reason": "no trades"}
    t = pd.DataFrame(trades)
    mid = sorted(t["date"].unique())[len(t["date"].unique()) // 2]
    out = {"ok": True, "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
           "data_from": min(t["date"]), "data_to": max(t["date"]), "split": mid, "stocks": len(frames),
           "trades": int(len(t)), "params": {"step": step, "hold": hold, "stcg": STCG, "slippage": C.SLIPPAGE},
           "tiers": {}, "veto": {}}
    for half, sub in (("in_sample", t[t["date"] < mid]), ("out_of_sample", t[t["date"] >= mid]), ("all", t)):
        g = sub[~sub["veto"]].groupby("tier")["ret"]
        out["tiers"][half] = {int(k): {"n": int(len(v)), "avg_net_pct": round(float(v.mean()), 2),
                                       "median_net_pct": round(float(v.median()), 2),
                                       "hit_rate_pct": round(float((v > 0).mean() * 100), 1)} for k, v in g}
        vv = sub[sub["veto"]]["ret"]
        out["veto"][half] = {"n": int(len(vv)), "avg_net_pct": None if not len(vv) else round(float(vv.mean()), 2)}
    out["verdict"] = _verdict(out)
    return out


def _verdict(out):
    oos = out["tiers"].get("out_of_sample") or {}
    hi = [oos[k] for k in (3,) if k in oos and oos[k]["n"] >= 30]
    mid = oos.get(2) if oos.get(2, {}).get("n", 0) >= 30 else None
    if not hi or not mid:
        return {"works": None, "text": "Not enough out-of-sample trades in the top tiers to judge (need 30+ each). "
                                       "Treat confluence tiers as unproven."}
    edge = hi[0]["avg_net_pct"] - mid["avg_net_pct"]
    if edge > 0.25 and hi[0]["hit_rate_pct"] >= mid["hit_rate_pct"]:
        return {"works": True, "edge_pct": round(edge, 2),
                "text": f"3-pillar setups beat 2-pillar ones out of sample by {edge:+.2f}% per 20-day trade after costs "
                        f"and tax. Keep the >=3-pillar BUY rule."}
    return {"works": False, "edge_pct": round(edge, 2),
            "text": f"3-pillar setups did NOT beat 2-pillar ones out of sample ({edge:+.2f}% per trade). The extra "
                    "technical pillar is not earning its place: reweight (e.g. require Quality + Valuation for BUY, "
                    "drop the Structure vote to half weight) and re-test before trusting tier counts."}


def main(out_dir=None):
    from screener import data
    uni = data.load_universe()
    prices = data.load_prices(list(uni["symbol"]), period="3y")
    res = run({s: df for s, df in prices.items() if not s.startswith("^")})
    out_dir = out_dir or C.DOCS_DIR
    with open(os.path.join(out_dir, "confluence_bt.json"), "w") as f:
        json.dump(no_nan(res), f, separators=(",", ":"), allow_nan=False, default=str)
    print("[confluence-bt]", res.get("verdict", res.get("reason")))
    return res


if __name__ == "__main__":
    main()
