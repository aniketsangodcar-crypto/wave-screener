"""HOLD / REVIEW / EXIT for what you own.

Holdings come from the PORTFOLIO_CSV secret (so they stay private), or a local portfolio.csv.
Columns: symbol,qty,buy_price,bucket,buy_date   (bucket = core or momentum, date = YYYY-MM-DD)
"""
import io
import os
from datetime import date, datetime

import pandas as pd

from . import config as C


def load():
    text = os.getenv("PORTFOLIO_CSV")
    if text:
        return pd.read_csv(io.StringIO(text))
    if os.path.exists("portfolio.csv"):
        return pd.read_csv("portfolio.csv")
    return pd.DataFrame(columns=["symbol", "qty", "buy_price", "bucket", "buy_date"])


def review(port, by_sym):
    out = []
    for _, h in port.iterrows():
        sym = str(h["symbol"]).strip().upper()
        r = by_sym.get(sym)
        if not r or not r.get("tech"):
            out.append({"symbol": sym, "action": "REVIEW", "why": "no price data"})
            continue
        t = r["tech"]
        buy, qty = float(h["buy_price"]), float(h["qty"])
        bucket = str(h.get("bucket") or "core").lower()
        bucket = "core" if bucket in ("nan", "", "none") else bucket
        pnl = (t["close"] / buy - 1) * 100
        held = None
        try:
            held = (date.today() - datetime.strptime(str(h["buy_date"]), "%Y-%m-%d").date()).days
        except Exception:  # noqa: BLE001
            pass

        why = []
        if bucket == "core":
            if not r["gate"] and t["close"] < t["s200"]:
                action = "EXIT"; why.append("business quality slipped AND below 200DMA")
            elif not r["gate"]:
                action = "REVIEW"; why.append("fails quality gate: " + "; ".join(r["gate_fails"]))
            elif t["close"] < t["s200"]:
                action = "REVIEW"; why.append("below 200DMA")
            else:
                action = "HOLD"; why.append("quality intact, long-term trend up")
        else:
            hard_stop = buy * (1 - C.MAX_STOP)
            if t["close"] < hard_stop:
                action = "EXIT"; why.append(f"hit {C.MAX_STOP:.0%} stop")
            elif t["close"] < t["s50"] * 0.98:
                action = "EXIT"; why.append("closed below 50DMA - wave over")
            elif t.get("rs", 99) < 70 or not r["gate"]:
                action = "REVIEW"; why.append(f"RS weakening ({t.get('rs')})" if r["gate"] else "fails quality gate")
            else:
                action = "HOLD"; why.append(f"trend intact, trail stop ~{t['s50']:.0f} (50DMA)")

        # Tax nudge: 20% STCG vs 12.5% LTCG once held > 12 months
        if held is not None and pnl > 0 and 300 <= held <= 365 and action != "HOLD":
            why.append(f"LTCG in {366 - held} days - consider waiting if not urgent")
        if (r.get("ai") or {}).get("red_flag"):
            why.append("AI flag: " + (r.get("ai") or {}).get("flag_reason", ""))
            if action == "HOLD":
                action = "REVIEW"
        out.append({"symbol": sym, "bucket": bucket, "action": action, "why": "; ".join(why),
                    "close": t["close"], "pnl_pct": round(pnl, 1), "value": round(qty * t["close"]),
                    "held_days": held})
    order = {"EXIT": 0, "REVIEW": 1, "HOLD": 2}
    return sorted(out, key=lambda x: order.get(x["action"], 3))
