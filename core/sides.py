"""Five sides of a stock (Value, Past, Health, Dividend, Momentum), six fixed rules each.

Every rule is a plain yes/no on numbers we already hold. A rule whose numbers are missing is "not checked" (None)
and is never counted as a pass: a side shows "x of 6", or "x of n checked" when some rules lack data."""

LENDER_NA = "n/a"


def _has(x):
    return isinstance(x, (int, float)) and x == x


def _rs(x):
    return f"₹{x:,.0f}" if _has(x) else "–"


def _cr(x):
    return f"₹{x:,.0f} Cr" if _has(x) else "–"


def _pct(x, d=1):
    return f"{x:.{d}f}%" if _has(x) else "–"


def _sgn(x, d=1):
    return ("+" if x > 0 else "−" if x < 0 else "") + f"{abs(x):.{d}f}%" if _has(x) else "–"


def _cmp(a, b, ok):
    return None if not (_has(a) and _has(b)) else bool(ok(a, b))


def _back(series, n=3):
    """(first, last) over the last n years, or (None, None) when the history is shorter."""
    s = [x for x in (series or [])]
    if len(s) <= n or not _has(s[-1]) or not _has(s[-1 - n]):
        return None, None
    return s[-1 - n], s[-1]


def sides(rec, acc=None, market=None, rs=None, fund=None):
    """rec: the stock's page record (s/SYM.json); acc: its yearly accounts (f/SYM.json); market: list.json market;
    rs: relative strength 0-100; fund: the raw fundamentals record (for dividend payout history)."""
    acc, market, fund = acc or {}, market or {}, fund or {}
    n, px, an, fair = rec.get("num") or {}, rec.get("px"), rec.get("an") or {}, rec.get("fair") or {}
    dp = rec.get("dp") or {}
    ck = {c[0]: c for c in dp.get("ck") or []}
    checks = {c[0]: c[1] for c in rec.get("checks") or []}
    ret = rec.get("ret") or {}
    lender = (ck.get("debt") or [None, None])[1] == LENDER_NA

    def r(label, ok, value):
        return [label, None if ok is None else (1 if ok else 0), value]

    price_ck = ck.get("price")
    value = [
        r("P/E below its sector's", _cmp(n.get("pe"), n.get("spe"), lambda a, b: 0 < a < b), f"{n.get('pe', '–')} vs {n.get('spe', '–')}"),
        r("P/E within 25% of close peers", None if not price_ck or price_ck[1] in (None, LENDER_NA) else price_ck[1], (price_ck or [0, 0, 0, ""])[3] or "–"),
        r("P/E below 15", None if not _has(n.get("pe")) else 0 < n["pe"] < 15, str(n.get("pe", "–"))),
        r("Price to book below 3", None if not _has(n.get("pb")) else n["pb"] < 3, str(n.get("pb", "–"))),
        r("Price below our cash-flow value", _cmp(px, fair.get("base"), lambda a, b: a < b), f"{_rs(px)} vs {_rs(fair.get('base'))}"),
        r("Price below the analyst average", _cmp(px, an.get("mid"), lambda a, b: a < b), f"{_rs(px)} vs {_rs(an.get('mid'))}"),
    ]

    p0, p1 = _back(acc.get("profit"))
    s0, s1 = _back(acc.get("sales"))
    m0, m1 = _back(acc.get("margin"))
    q = dp.get("q") or {}
    past = [
        r("Return on capital 15% or more", None if not _has(n.get("roce")) else n["roce"] >= 15, _pct(n.get("roce"))),
        r("Return on equity 15% or more", None if not _has(n.get("roe")) else n["roe"] >= 15, _pct(n.get("roe"))),
        r("Profit up over 3 years", None if p0 is None else p1 > p0, f"{_cr(p0)} → {_cr(p1)}"),
        r("Sales up over 3 years", None if s0 is None else s1 > s0, f"{_cr(s0)} → {_cr(s1)}"),
        r("Operating margin up over 3 years", None if lender or m0 is None else m1 > m0, "not used for lenders" if lender else f"{_pct(m0, 0)} → {_pct(m1, 0)}"),
        r("Latest quarter's profit up on a year ago", None if not _has(q.get("profit_yoy")) else q["profit_yoy"] > 0,
          (_sgn(q.get("profit_yoy")) + (f" ({q['label']})" if q.get("label") else "")) if _has(q.get("profit_yoy")) else "–"),
    ]

    d0, d1 = _back(acc.get("debt"))
    o0, o1 = _back(acc.get("owner"))
    cash, pledge = ck.get("cash"), ck.get("pledge")
    health = [
        r("Debt below equity", None if lender or not _has(n.get("de")) else n["de"] < 1, "not used for lenders" if lender else f"{n.get('de', '–')}×"),
        r("Current assets 1.5× current liabilities", None if lender or not _has(n.get("cr")) else n["cr"] >= 1.5,
          "not used for lenders" if lender else f"{n.get('cr', '–')}×"),
        r("Cash from operations at least 0.8× profit, 3 years", None if not cash or cash[1] in (None, LENDER_NA) else cash[1],
          f"{cash[2]:.2f}×" if cash and _has(cash[2]) else "–"),
        r("Borrowings falling over 3 years", None if lender or d0 is None else (d1 < d0 or d0 == d1 == 0), "not used for lenders" if lender else f"{_cr(d0)} → {_cr(d1)}"),
        r("No promoter shares pledged", None if not pledge or pledge[1] in (None, LENDER_NA) else pledge[1],
          "none reported" if pledge and pledge[1] is True and not _has(pledge[2]) else _pct(pledge[2]) if pledge else "–"),
        r("Promoter stake steady or rising", None if o0 is None else o1 >= o0 - 1, f"{_pct(o0)} → {_pct(o1)}"),
    ]

    dy = n.get("dy")
    pay = [x for x in (fund.get("payout") or []) if x is None or _has(x)]
    last3 = pay[-3:] if len(pay) >= 3 and all(_has(x) for x in pay[-3:]) else None
    dividend = [
        r("Yield above 1%", None if not _has(dy) else dy > 1, _pct(dy, 2)),
        r("Yield above 2%", None if not _has(dy) else dy > 2, _pct(dy, 2)),
        r("Paid a dividend in each of the last 3 years", None if last3 is None else all(x > 0 for x in last3), " · ".join(_pct(x, 0) for x in last3) + " paid out" if last3 else "–"),
        r("Pays out no more than 75% of profit", None if last3 is None else 0 < last3[-1] <= 75, _pct(last3[-1], 0) if last3 else "–"),
    ]

    y1, ny1, m3, hi = ret.get("1Y"), market.get("y1"), ret.get("3M"), rec.get("hi")
    momentum = [
        r("Above its 50- and 200-day averages", None if checks.get("Trend") is None else checks["Trend"] == 1, "rising" if checks.get("Trend") == 1 else "no"),
        r("Near a price breakout", None if checks.get("Breakout") is None else checks["Breakout"] == 1, "yes" if checks.get("Breakout") == 1 else "no"),
        r("Stronger than 70% of stocks", None if not _has(rs) or rs == 0 else rs >= 70, f"{rs:.0f}th percentile" if _has(rs) and rs else "–"),
        r("Beat the Nifty over 1 year", _cmp(y1, ny1, lambda a, b: a > b), f"{_sgn(y1)} vs {_sgn(ny1)}"),
        r("Up over 3 months", None if not _has(m3) else m3 > 0, _sgn(m3)),
        r("Within 10% of its 52-week high", _cmp(px, hi, lambda a, b: a >= 0.9 * b), f"{_rs(px)} vs {_rs(hi)}"),
    ]
    out = []
    for name, rules in (("Value", value), ("Past", past), ("Health", health), ("Dividend", dividend), ("Momentum", momentum)):
        out.append([name, sum(1 for x in rules if x[1] == 1), sum(1 for x in rules if x[1] is not None), len(rules), rules])
    return out


STRONG = {"pass_share": 0.83, "min_checked": 7, "value_min": 3, "mcap_min": 1000}


def strong(sd, warn=None, mcap=None):
    """'Strong business' whatever the price trend: Past + Health pass at least 83% of the checks we could run
    (10 of 12, or 6 of 7 for lenders), Value at least 3 of 6, no red flags, market value of ₹1,000 Cr or more."""
    s = {x[0]: x for x in sd or []}
    if not s or warn or not _has(mcap) or mcap < STRONG["mcap_min"]:
        return False
    passed, checked = s["Past"][1] + s["Health"][1], s["Past"][2] + s["Health"][2]
    return checked >= STRONG["min_checked"] and passed >= STRONG["pass_share"] * checked and s["Value"][1] >= STRONG["value_min"]


def ph(sd):
    """Past + Health checks passed and run, as passed + run/100 (11.12 = 11 of 12), shown beside a strong business."""
    s = {x[0]: x for x in sd or []}
    return round(s["Past"][1] + s["Health"][1] + (s["Past"][2] + s["Health"][2]) / 100, 2) if "Past" in s and "Health" in s else 0
