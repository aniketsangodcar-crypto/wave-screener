"""Monthly momentum rotation: hold the strongest N stocks, rebalance once a month, stay invested.

Score (NSE momentum-index style): 6- and 12-month price returns, each divided by 1-year volatility,
z-scored across eligible stocks and averaged. Eligible = price >= MIN_PRICE, median turnover >= MIN_TURNOVER_CR,
close above its 200-day average, 12 months of history.

Rebalance: signal at the close of the first trading day of each month, executed at the next open.
Hold the top ROT_N; a current holding is kept while it ranks inside ROT_BUFFER x ROT_N (cuts churn).
Regime: if the Nifty 50 closes below its 200-day average on the signal day, invest only ROT_BEAR_INVEST
of equity (the rest earns the liquid-fund rate). The same functions run the backtest and the live book.
"""
import json
import math
import os

import numpy as np
import pandas as pd

from . import config as C
from . import corpactions, integrity
from .costs import fill_price, order_cost

PATH = lambda: os.path.join(C.DATA_DIR, "rotation_book.json")  # noqa: E731


def panels(prices, calendar=None):
    """Close, open and turnover (Rs crore, 20-day median) panels, dates x symbols.
    calendar (optional, audit D-03): build on the exchange calendar so one stray bar cannot shift every lookback."""
    close = pd.DataFrame({s: df["Close"] for s, df in prices.items()}).sort_index()
    if calendar is not None:
        close = close.reindex(pd.DatetimeIndex(calendar).sort_values())
    opn = pd.DataFrame({s: df["Open"] for s, df in prices.items()}).reindex(close.index)
    vol = pd.DataFrame({s: df["Volume"] for s, df in prices.items()}).reindex(close.index)
    turn = (close * vol).rolling(20, min_periods=15).median() / 1e7
    return close, opn, turn


def scores(close, turn):
    """Momentum score per date and stock (NaN = not eligible). Uses only data up to each date."""
    r6, r12 = close / close.shift(126) - 1, close / close.shift(252) - 1
    vol = np.log(close).diff().rolling(252, min_periods=200).std() * math.sqrt(252)
    sma200 = close.rolling(200, min_periods=200).mean()
    elig = (close >= C.MIN_PRICE) & (turn >= C.MIN_TURNOVER_CR) & (close > sma200) & r12.notna() & vol.notna()

    def z(x):
        x = x.where(elig)
        return x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1), axis=0)
    return (0.5 * z(r6 / vol) + 0.5 * z(r12 / vol)).where(elig)


def targets(score_row, held, n=None, buffer=None, buyable=None):
    """Top-n names, keeping current holdings that still rank within buffer x n.
    buyable (optional, audit A-02): new entries only from this set; holdings are never forced out by it."""
    n, buffer = n or C.ROT_N, buffer or C.ROT_BUFFER
    ranked = score_row.dropna().sort_values(ascending=False)
    rank = {s: i + 1 for i, s in enumerate(ranked.index)}
    keep = [s for s in held if rank.get(s, 10 ** 9) <= buffer * n]
    keep = sorted(keep, key=lambda s: rank[s])[:n]
    for s in ranked.index:
        if len(keep) >= n:
            break
        if s not in keep and (buyable is None or s in buyable):
            keep.append(s)
    return keep, rank


def bear(nifty_close, d):
    s = nifty_close.loc[:d]
    if len(s) < 200:
        return False
    return bool(s.iloc[-1] < s.iloc[-200:].mean())


def signal_days(dates):
    """First trading day of each month."""
    out, last = [], None
    for d in dates:
        if (d.year, d.month) != last:
            out.append(d)
            last = (d.year, d.month)
    return set(out)


# ---------------------------------------------------------------- portfolio state (shared by backtest and live)
def new_state(capital):
    return {"capital": capital, "cash": capital, "pos": {}, "trades": [], "history": [], "pending": None,
            "fy_gains": {}, "taxes": [], "last_signal": None, "interest": 0.0}


def is_long_term(entry, exit_):
    """Listed equity is long-term when held MORE than 12 months (calendar months, so leap years count; audit A-07)."""
    return pd.Timestamp(exit_) > pd.Timestamp(entry) + pd.DateOffset(years=1)


def _fy(d):
    d = pd.Timestamp(d)
    return d.year if d.month >= 4 else d.year - 1


def _sell(st, sym, px, d, why, qty=None, sig=None):
    p = st["pos"][sym]
    qty = p["qty"] if qty is None or qty >= p["qty"] else qty
    frac = qty / p["qty"]
    basis = p["cost_basis"] * frac
    fp = fill_price(px, "sell")
    val = qty * fp
    cost = order_cost(val, "sell")
    st["cash"] += val - cost
    gain = val - cost - basis
    held = (pd.Timestamp(d) - pd.Timestamp(p["date"])).days
    g = st["fy_gains"].setdefault(str(_fy(d)), {"st": 0.0, "lt": 0.0})
    g["lt" if is_long_term(p["date"], d) else "st"] += gain
    st["trades"].append({"symbol": sym, "entry_date": p["date"], "exit_date": str(pd.Timestamp(d).date()),
                         "entry_price": round(p["price"], 2), "exit_price": round(fp, 2), "qty": qty,
                         "pnl": round(gain, 2), "pnl_pct": round(gain / basis * 100, 2), "days": held, "why": why,
                         "value": round(val, 2)})
    st.setdefault("ledger", []).append({"date": str(pd.Timestamp(d).date()), "side": "SELL", "symbol": sym, "qty": qty,
                                        "price": round(fp, 2), "value": round(val, 2), "costs": round(cost, 2),
                                        "pnl": round(gain, 2), "reason": why, "signal_date": sig})
    if qty == p["qty"]:
        del st["pos"][sym]
    else:
        p["qty"] -= qty
        p["cost_basis"] -= basis


def _buy(st, sym, px, d, amount, why="entered the top ranks", sig=None):
    fp = fill_price(px, "buy")
    qty = max(1, round(amount / fp))                 # nearest whole share (small slots + pricey shares)
    while qty >= 1 and qty * fp + order_cost(qty * fp, "buy") > st["cash"]:   # exact costs (audit A-06)
        qty -= 1
    if qty < 1 or qty * fp > amount * 1.6:           # never put more than ~1.6x a slot into one stock
        return
    val = qty * fp
    cost = order_cost(val, "buy")
    st["cash"] -= val + cost
    st["pos"][sym] = {"qty": qty, "price": fp, "date": str(pd.Timestamp(d).date()), "cost_basis": val + cost}
    st.setdefault("bought", 0.0)
    st["bought"] += val
    st.setdefault("ledger", []).append({"date": str(pd.Timestamp(d).date()), "side": "BUY", "symbol": sym, "qty": qty,
                                        "price": round(fp, 2), "value": round(val, 2), "costs": round(cost, 2),
                                        "pnl": None, "reason": why, "signal_date": sig})


def equity(st, prices_row):
    return st["cash"] + sum(p["qty"] * float(prices_row.get(s, p["price"]) if pd.notna(prices_row.get(s, np.nan)) else p["price"])
                            for s, p in st["pos"].items())


def execute(st, opens_row, d, closes_prev):  # noqa: C901
    """Run the pending rebalance at today's open."""
    order = st.get("pending")
    if not order:
        return
    tgt, sig = set(order["targets"]), order.get("signal_date")
    n_led = len(st.get("ledger", []))
    for s in list(st["pos"]):
        if s not in tgt:
            px = opens_row.get(s)
            if (px is None or pd.isna(px)) and C.ROT_STRICT_FILLS:     # audit A-05: no fill at a price that never traded
                st["pos"][s]["sell_pending"] = sig
                continue
            px = closes_prev.get(s) if px is None or pd.isna(px) else px
            if px is not None and pd.notna(px):
                _sell(st, s, float(px), d, "dropped out of the top ranks", sig=sig)
    eq = st["cash"] + sum(p["qty"] * float(opens_row.get(s) if pd.notna(opens_row.get(s, np.nan)) else p["price"])
                          for s, p in st["pos"].items())
    slot = eq * order["invest"] / max(1, len(order["targets"]))
    invested = eq - st["cash"]
    room = eq * order["invest"] - invested
    for s in order["targets"]:
        if s in st["pos"] or room < slot * 0.5:
            continue
        px = opens_row.get(s)
        if px is None or pd.isna(px):
            continue
        _buy(st, s, float(px), d, min(slot, room), "first build" if order.get("first") else "entered the top ranks", sig)
        room = eq * order["invest"] - (eq - st["cash"])
    if order["invest"] < 1:                       # bear regime: trim every holding down to its reduced slot
        for sym, p in list(st["pos"].items()):
            px = opens_row.get(sym)
            if px is None or pd.isna(px):
                continue
            over = p["qty"] * float(px) - slot
            if over > slot * 0.25:
                q = math.floor(over / float(px))
                if q > 0:
                    _sell(st, sym, float(px), d, "trim: Nifty below its 200-day average", q, sig)
    new = st.get("ledger", [])[n_led:]
    st.setdefault("rebalances", []).append({
        "signal_date": sig, "executed": str(pd.Timestamp(d).date()), "bear": order.get("bear"), "invest": order.get("invest"),
        "sold": [x["symbol"] for x in new if x["side"] == "SELL"], "bought": [x["symbol"] for x in new if x["side"] == "BUY"],
        "held": len(st["pos"]), "turnover": round(sum(x["value"] for x in new), 2)})
    st["pending"] = None
    if C.ROT_STRICT_FILLS and any(p.get("sell_pending") for p in st["pos"].values()):
        st["pending"] = {"signal_date": sig, "targets": [s for s in order["targets"] if s in st["pos"]], "invest": order["invest"],
                         "bear": order.get("bear"), "retry": True}


def plan_orders(st, targets, invest, close_row):
    """Human-readable order list for the next open, estimated at today's close."""
    px = lambda s: float(close_row.get(s)) if pd.notna(close_row.get(s, np.nan)) else None  # noqa: E731
    eq = equity(st, close_row)
    slot = eq * invest / max(1, len(targets))
    sells = [{"symbol": s, "qty": p["qty"], "est_price": px(s), "why": "dropped out of the top ranks"}
             for s, p in st["pos"].items() if s not in targets]
    buys = []
    for s in targets:
        if s in st["pos"] or not px(s):
            continue
        q = max(1, round(slot / px(s)))
        if q * px(s) <= slot * 1.6:
            buys.append({"symbol": s, "qty": q, "est_price": round(px(s), 2), "amount": round(q * px(s))})
    trims = []
    if invest < 1:
        for s, p in st["pos"].items():
            if s in targets and px(s) and p["qty"] * px(s) - slot > slot * 0.25:
                trims.append({"symbol": s, "qty": math.floor((p["qty"] * px(s) - slot) / px(s)), "est_price": px(s)})
    keep = [s for s in targets if s in st["pos"]]
    return {"sell": sells, "trim": trims, "buy": buys, "keep": keep, "slot": round(slot)}


def accrue_and_tax(st, d, prev_d):
    """Idle cash earns the liquid-fund rate; capital-gains tax is paid at the start of each new FY."""
    if prev_d is not None:
        days = (pd.Timestamp(d) - pd.Timestamp(prev_d)).days
        before = st["cash"]
        st["cash"] *= (1 + C.ROT_CASH_RATE) ** (days / 365)
        earned = st["cash"] - before                     # recorded so cash reconciles with the ledger (audit A-03)
        st["interest"] = st.get("interest", 0.0) + earned
        mk = str(pd.Timestamp(d).date())[:7]
        log = st.setdefault("interest_log", {})
        log[mk] = round(log.get(mk, 0.0) + earned, 2)
        if _fy(d) != _fy(prev_d):
            g = st["fy_gains"].get(str(_fy(prev_d)), {"st": 0.0, "lt": 0.0})
            st_g, lt_g = g["st"], g["lt"]
            if C.TAX_CARRY_FORWARD:                      # audit A-08: older losses first, 8 years
                st_g, lt_g = _use_carry(st, _fy(prev_d), st_g, lt_g)
                if st_g < 0 < lt_g:
                    off = min(-st_g, lt_g)
                    st_g, lt_g = st_g + off, lt_g - off
                cf = {"fy": _fy(prev_d), "st": max(-st_g, 0.0), "lt": max(-lt_g, 0.0)}
                if cf["st"] or cf["lt"]:
                    st.setdefault("carry", []).append(cf)
                st_g, lt_g = max(st_g, 0.0), max(lt_g, 0.0)
            elif st_g < 0:
                lt_g += st_g
                st_g = 0.0
            tax = C.TAX_STCG * max(st_g, 0) + C.TAX_LTCG * max(lt_g - C.TAX_LTCG_EXEMPT, 0)
            paid = bool(C.ROT_APPLY_TAX and tax > 0)
            if paid:
                st["cash"] -= tax
            st["taxes"].append({"fy": f"FY{_fy(prev_d) + 1 - 2000}", "stcg": round(g["st"]), "ltcg": round(g["lt"]),
                                "tax": round(tax), "tax_exact": round(tax, 6), "paid": paid})


def _use_carry(st, fy, st_g, lt_g):
    """Set off carried-forward losses (oldest first, 8 years): short-term losses against any gain,
    long-term losses only against long-term gains."""
    keep = []
    for c in sorted(st.get("carry", []), key=lambda x: x["fy"]):
        if fy - c["fy"] > 8:
            continue
        if c["st"] > 0 and st_g > 0:
            u = min(c["st"], st_g); st_g -= u; c["st"] -= u          # noqa: E702
        if c["st"] > 0 and lt_g > 0:
            u = min(c["st"], lt_g); lt_g -= u; c["st"] -= u          # noqa: E702
        if c["lt"] > 0 and lt_g > 0:
            u = min(c["lt"], lt_g); lt_g -= u; c["lt"] -= u          # noqa: E702
        if c["st"] > 0.005 or c["lt"] > 0.005:
            keep.append(c)
    st["carry"] = keep
    return st_g, lt_g


# ---------------------------------------------------------------- live book
def load():
    if os.path.exists(PATH()):
        with open(PATH()) as f:
            return integrity.backfill_interest(json.load(f))
    return new_state(C.ROT_CAPITAL)


def save(st):
    """Validated save with a dated backup; a book that fails the checks is not written (audit D-04)."""
    return integrity.safe_save(st, PATH())


BENCH_START = "MOM30IETF.NS"      # what the book used before the source was recorded (4 Dec 2026 onwards)


def bench_tickers(st, tickers):
    """Benchmark sources this book may use. Once it has a benchmark price, only that same source: another fund or the
    index itself trades at a different level, and mixing them would show a jump that never happened."""
    if any(x.get("mom30") for x in st["history"]):
        st.setdefault("mom30_source", BENCH_START)
    return [st["mom30_source"]] if st.get("mom30_source") else list(tickers)


def fill_bench(st, name, bdf):
    """Fill sessions recorded while the source was unavailable, once it is back. Recorded prices are never changed."""
    if bdf is None:
        return
    px = {str(d.date()): c for d, c in bdf["Close"].items() if pd.notna(c)}
    for x in st["history"]:
        if x.get(name) is None and x["date"] in px:
            x[name] = round(float(px[x["date"]]), 2)


def live_update(st, prices, nifty, session_date, benches=None, buyable=None):
    """Process each completed session once: execute the pending rebalance at the open, mark, accrue, and
    on the first session of a new month queue the next rebalance."""
    st["_new_signal"] = False
    close, opn, turn = panels(prices, nifty.index if C.ROT_INDEX_CALENDAR else None)
    sc = scores(close, turn)
    corpactions.adjust(st, corpactions.from_panel(close)[0], session_date)     # audit A-01
    marks = close.ffill(limit=C.MARK_FFILL_DAYS)                                # audit A-04
    dates = [d for d in close.index if str(d.date()) <= session_date]
    last = st["history"][-1]["date"] if st["history"] else None
    new = [d for d in dates if last is None or str(d.date()) > last]
    if last is None:
        new = new[-1:]
    sig = signal_days(dates)
    prev = pd.Timestamp(last) if last else None
    for d in new:
        prev_close = close.loc[:d].iloc[-2] if len(close.loc[:d]) > 1 else close.loc[d]
        accrue_and_tax(st, d, prev)
        execute(st, opn.loc[d], str(d.date()), prev_close)
        eq = equity(st, marks.loc[d])
        rec = {"date": str(d.date()), "equity": round(eq, 2), "cash": round(st["cash"], 2), "n": len(st["pos"]),
               "nifty": round(float(nifty.loc[d, "Close"]), 2) if d in nifty.index else None}
        for name, bdf in (benches or {}).items():
            rec[name] = round(float(bdf.loc[d, "Close"]), 2) if bdf is not None and d in bdf.index else None
        st["history"].append(rec)
        first_run = st["last_signal"] is None
        if d in sig or first_run:
            is_bear = bear(nifty["Close"], d)
            tg, rank = targets(sc.loc[d], list(st["pos"]), buyable=buyable if C.ROT_DQ_GATE else None)
            inv = C.ROT_BEAR_INVEST if is_bear else 1.0
            st["pending"] = {"signal_date": str(d.date()), "targets": tg, "invest": inv, "bear": is_bear, "first": first_run,
                             "orders": plan_orders(st, tg, inv, close.loc[d])}
            st["_new_signal"] = True
            st["last_signal"] = str(d.date())
        prev = d
    if st.get("pending"):                            # keep the order list current until it executes
        pnd = st["pending"]
        pnd["orders"] = plan_orders(st, pnd["targets"], pnd["invest"], close.loc[dates[-1]])
    corpactions.set_refs(st, corpactions.from_panel(close)[1])
    row = sc.loc[dates[-1]].dropna().sort_values(ascending=False)
    return st, row


def summary(st, close_row):
    eq = equity(st, close_row)
    h = pd.Series({x["date"]: x["equity"] for x in st["history"]})
    dd = float((h / h.cummax() - 1).min() * 100) if len(h) else 0.0
    def chg(key):
        a = next((x[key] for x in st["history"] if x.get(key)), None)
        b = next((x[key] for x in reversed(st["history"]) if x.get(key)), None)
        return round((b / a - 1) * 100, 2) if a and b else None
    return {"mom30_pct": chg("mom30"),"capital": st["capital"], "equity": round(eq), "cash": round(st["cash"]),
            "return_pct": round((eq / st["capital"] - 1) * 100, 2),
            "nifty_pct": chg("nifty"),
            "invested_pct": round((eq - st["cash"]) / eq * 100, 1) if eq else 0, "holdings": len(st["pos"]),
            "max_dd": round(dd, 2), "since": st["history"][0]["date"] if st["history"] else None,
            "trades": len(st["trades"]), "next": st.get("pending")}
