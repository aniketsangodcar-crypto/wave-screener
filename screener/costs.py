"""Indian equity delivery costs (NSE). Rates are configurable; defaults as of late 2026.
STT 0.1% buy+sell, NSE txn 0.00297%, SEBI Rs10/cr, stamp 0.015% on buy, GST 18% on brokerage+txn+SEBI."""
from . import config as C

STT = 0.001
EXCH = 0.0000297
SEBI = 0.000001
STAMP = 0.00015
GST = 0.18


def order_cost(value, side):
    """Rupee cost of one order. side = 'buy' or 'sell'."""
    if value <= 0:
        return 0.0
    brok = min(value * C.BROKERAGE_PCT, C.BROKERAGE_CAP)
    exch, sebi = value * EXCH, value * SEBI
    cost = brok + value * STT + exch + sebi + GST * (brok + exch + sebi)
    if side == "buy":
        cost += value * STAMP
    else:
        cost += C.DP_CHARGE
    return round(cost, 2)


def fill_price(px, side):
    """Execution price after slippage (you pay up to buy, give up to sell)."""
    return px * (1 + C.SLIPPAGE) if side == "buy" else px * (1 - C.SLIPPAGE)
