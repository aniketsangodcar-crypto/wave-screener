"""Bar-by-bar trade simulation shared by the backtest and the paper book.

Let winners run. Rules per daily bar (O, H, L, C), checked in this order so we never assume the best case:
 1. open at/below stop                -> exit at the open (gap-down risk)
 2. low at/below stop                 -> exit at the stop
 3. (optional, PARTIAL_PCT > 0)       -> book part at the TARGET_R objective
 4. close >= entry + BREAKEVEN_R x R  -> stop to entry (R = entry - initial stop)
 5. close >= entry + TRAIL_START_R x R -> trail the stop at highest close - TRAIL_ATR x ATR
 6. STALE_SESSIONS without reaching +1R -> exit at the close (no follow-through)
 7. MAX_HOLD sessions                 -> exit at the close
Stops moved in 4-5 apply from the next bar. All fills include slippage and full Indian costs.
"""
from . import config as C
from .costs import fill_price, order_cost


def open_position(order, bar, date):
    """Fill a pending order at this bar's open, or return (None, reason) if the open makes it unfillable."""
    o = bar["open"]
    if o > order["signal_close"] * (1 + C.MAX_GAP_UP):
        return None, f"skipped: gapped up {o / order['signal_close'] - 1:.1%} above entry zone"
    if o <= order["stop"]:
        return None, "skipped: opened below stop"
    px = fill_price(o, "buy")
    risk_ps = px - order["stop"]
    qty = min(order["qty"], int(order["max_risk"] // risk_ps)) if risk_ps > 0 else 0
    if qty < 1:
        return None, "skipped: size rounds to zero"
    cost = order_cost(qty * px, "buy")
    pos = {k: order.get(k) for k in ("symbol", "name", "signal_date", "score", "regime", "band", "setup")}
    pos.update(entry_date=date, entry_price=round(px, 2), qty=qty, qty_open=qty, stop=order["stop"],
               init_stop=order["stop"], stop_kind="initial", target=round(px + C.TARGET_R * risk_ps, 2), r=round(risk_ps, 4),
               atr=order["atr"], capital=round(qty * px, 2), max_risk=round(qty * risk_ps, 2),
               costs=cost, proceeds=0.0, sessions=0, peak=px, partial=False, fills=[], status="open")
    return pos, None


def _sell(pos, qty, px, date, why):
    px = fill_price(px, "sell")
    val = qty * px
    c = order_cost(val, "sell")
    pos["qty_open"] -= qty
    pos["proceeds"] += val
    pos["costs"] += c
    pos["fills"].append({"date": date, "qty": qty, "price": round(px, 2), "why": why})
    if pos["qty_open"] <= 0:
        _close(pos, date, why)


def _close(pos, date, why):
    sold = sum(f["qty"] for f in pos["fills"])
    pos.update(status="closed", exit_date=date, exit_reason=why,
               exit_price=round(pos["proceeds"] / sold, 2) if sold else None)
    finalize(pos, None)


def finalize(pos, mark):
    """Realised + unrealised P&L net of all costs so far. mark = latest close for the open quantity."""
    sold_frac = 1 - pos["qty_open"] / pos["qty"]
    pos["realised"] = round(pos["proceeds"] - pos["capital"] * sold_frac - pos["costs"], 2)
    if pos["status"] == "closed":
        pos["unrealised"] = 0.0
    else:
        m = mark if mark is not None else pos.get("last_price", pos["entry_price"])
        pos["unrealised"] = round(pos["qty_open"] * m - pos["capital"] * (1 - sold_frac), 2)
        pos["last_price"] = round(m, 2)
    pos["pnl"] = round(pos["realised"] + pos["unrealised"], 2)
    pos["pnl_pct"] = round(pos["pnl"] / pos["capital"] * 100, 2)
    return pos


def step(pos, bar, date):
    """Advance an open position by one daily bar. Mutates and returns pos."""
    if pos["status"] != "open":
        return pos
    o, h, l, c = bar["open"], bar["high"], bar["low"], bar["close"]
    R = pos.get("r") or (pos["entry_price"] - pos["init_stop"])
    pos["sessions"] += 1
    if pos["sessions"] > 1 and o <= pos["stop"]:
        _sell(pos, pos["qty_open"], o, date, f"gap below {pos['stop_kind']} stop")
        return pos
    if l <= pos["stop"]:
        _sell(pos, pos["qty_open"], pos["stop"], date, f"{pos['stop_kind']} stop")
        return pos
    if C.PARTIAL_PCT > 0 and not pos["partial"] and h >= pos["target"]:
        px = max(o, pos["target"]) if pos["sessions"] > 1 else pos["target"]
        part = int(pos["qty_open"] * C.PARTIAL_PCT)
        if C.PARTIAL_PCT >= 1 or part >= pos["qty_open"]:
            _sell(pos, pos["qty_open"], px, date, "objective")
            return pos
        if part >= 1:
            _sell(pos, part, px, date, "partial at objective")
        pos["partial"] = True
    pos["peak"] = max(pos["peak"], c)
    if pos["stop"] < pos["entry_price"] and c >= pos["entry_price"] + C.BREAKEVEN_R * R:
        pos["stop"], pos["stop_kind"] = pos["entry_price"], "break-even"
    if pos.get("atr") and pos["peak"] >= pos["entry_price"] + C.TRAIL_START_R * R:
        trail = pos["peak"] - C.TRAIL_ATR * pos["atr"]
        if trail > pos["stop"]:
            pos["stop"], pos["stop_kind"] = round(trail, 2), "trailing"
    if pos["sessions"] >= C.STALE_SESSIONS and pos["peak"] < pos["entry_price"] + R and pos["stop_kind"] == "initial":
        _sell(pos, pos["qty_open"], c, date, f"no follow-through ({C.STALE_SESSIONS} sessions)")
        return pos
    if pos["sessions"] >= C.MAX_HOLD:
        _sell(pos, pos["qty_open"], c, date, f"time exit ({C.MAX_HOLD} sessions)")
        return pos
    finalize(pos, c)
    return pos
