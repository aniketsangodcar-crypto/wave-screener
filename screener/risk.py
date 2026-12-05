"""Trade plan and position sizing.  Position size = rupee risk / (entry - stop), capped by exposure rules."""
import math

from . import config as C


def plan(entry, atr, support=None):
    """Stop 1.5-2 ATR below entry, placed just under support when support sits inside that band.
    target = the TARGET_R objective shown to the user; winners are not sold there (trailing stop exits)."""
    lo, hi = entry - C.STOP_ATR_MAX * atr, entry - C.STOP_ATR_MIN * atr
    stop = hi
    if support and lo <= support * 0.995 <= hi:
        stop = support * 0.995
    stop = max(lo, min(stop, hi))
    stop = min(max(stop, entry * (1 - C.MAX_STOP_PCT)), entry * (1 - C.MIN_STOP_PCT))
    risk = entry - stop
    target = entry + C.TARGET_R * risk
    return {"entry": round(entry, 2), "stop": round(stop, 2), "target": round(target, 2),
            "stop_pct": round(risk / entry * 100, 2), "target_pct": round((target / entry - 1) * 100, 2),
            "rr": round((target - entry) / risk, 2) if risk > 0 else 0}


def size(equity, entry, stop, size_mult=1.0):
    risk_ps = entry - stop
    if risk_ps <= 0 or size_mult <= 0:
        return 0
    by_risk = equity * C.PORT_RISK * size_mult / risk_ps
    by_cap = equity * C.MAX_POS_PCT / entry
    return max(0, math.floor(min(by_risk, by_cap)))
