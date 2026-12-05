"""Paper portfolio: every new recommendation gets a notional Rs 10,000 position and is tracked to exit.

Stored in data/paper.json so the full history builds up run after run.
Book updates only on the after-close run, weekends or manual runs, so entries/exits use closing prices.
"""
import json
import os
from datetime import datetime, timedelta, timezone

from . import config as C

IST = timezone(timedelta(hours=5, minutes=30))
PATH = lambda: os.path.join(C.DATA_DIR, "paper.json")  # noqa: E731
TICKET = float(os.getenv("PAPER_TICKET", 10000))
TARGET = float(os.getenv("PAPER_TARGET", 0.05))   # book profit at +5%, free the money for the next signal


def load():
    if os.path.exists(PATH()):
        with open(PATH()) as f:
            return json.load(f)
    return {"open": [], "closed": [], "history": []}


def save(book):
    os.makedirs(C.DATA_DIR, exist_ok=True)
    with open(PATH(), "w") as f:
        json.dump(book, f, indent=1)


def should_update(now=None):
    now = now or datetime.now(IST)
    manual = os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
    return manual or now.weekday() >= 5 or now.hour >= 15


def _exit_reason(p, r):
    """Same rules the screener uses for real holdings."""
    t = r["tech"]
    if t["close"] >= p.get("target", float("inf")):
        return f"target hit +{TARGET:.0%}"
    if p["strategy"] == "wave":
        if t["close"] <= p["stop"]:
            return "stop hit"
        if t["close"] < t["s50"] * 0.98:
            return "closed below 50DMA"
    else:
        if t["close"] < t["s200"]:
            return "closed below 200DMA"
        if not r["gate"]:
            return "failed quality gate"
    if (r.get("ai") or {}).get("red_flag"):
        return "AI red flag: " + r["ai"].get("flag_reason", "")
    return None


def update(book, by_sym, momentum, core, nifty_close, now=None):
    now = now or datetime.now(IST)
    today = now.strftime("%Y-%m-%d")
    seen, uniq = set(), []
    for p in book["open"]:          # one ticket per stock (older books may hold the same stock twice)
        if p["symbol"] not in seen:
            seen.add(p["symbol"]); uniq.append(p)
    book["open"] = uniq
    for p in book["open"]:          # upgrade older tickets: whole shares + a profit target
        if "target" not in p:
            p["target"] = round(p["entry_price"] * (1 + TARGET), 2)
        if p["qty"] != int(p["qty"]):
            p["qty"] = max(1, int(TICKET // p["entry_price"]))
            p["invested"] = round(p["qty"] * p["entry_price"], 2)

    # 1) mark open positions to market, close the ones that broke
    still_open = []
    for p in book["open"]:
        r = by_sym.get(p["symbol"])
        if not r or not r.get("tech"):
            still_open.append(p)
            continue
        px = r["tech"]["close"]
        p["last_price"], p["last_date"] = px, today
        p["peak"] = max(p.get("peak", px), px)
        reason = _exit_reason(p, r)
        if reason:
            p.update(exit_date=today, exit_price=px, reason=reason, nifty_exit=nifty_close)
            _stats(p, nifty_close)
            book["closed"].append(p)
        else:
            _stats(p, nifty_close)
            still_open.append(p)
    book["open"] = still_open

    # 2) open a notional ticket for each new recommendation (one open position per symbol+strategy)
    held = {p["symbol"] for p in book["open"]}
    new = [(r, "wave") for r in momentum] + [(r, "core") for r in core]
    for r, strat in new:
        if r["symbol"] in held:
            continue
        px = r["tech"]["close"]
        stop = r.get("plan", {}).get("stop") if strat == "wave" else round(r["tech"]["s200"], 2)
        p = {"symbol": r["symbol"], "name": r.get("name", ""), "strategy": strat,
             "entry_date": today, "entry_price": px, "qty": max(1, int(TICKET // px)),
             "invested": round(max(1, int(TICKET // px)) * px, 2), "target": round(px * (1 + TARGET), 2),
             "stop": stop, "nifty_entry": nifty_close, "last_price": px, "last_date": today, "peak": px}
        _stats(p, nifty_close)
        book["open"].append(p)
        held.add(r["symbol"])

    # 3) daily equity snapshot (one per day, last run of the day wins)
    s = summary(book)
    snap = {"date": today, "invested": s["total_invested"], "value": s["value_open"],
            "realized": s["realized"], "total_pnl": s["total_pnl"], "nifty": nifty_close}
    book["history"] = [h for h in book["history"] if h["date"] != today] + [snap]
    return book


def _stats(p, nifty_now):
    px = p.get("exit_price", p["last_price"])
    p["value"] = round(p["qty"] * px, 2)
    p["pnl"] = round(p["value"] - p["invested"], 2)
    p["pnl_pct"] = round((px / p["entry_price"] - 1) * 100, 2)
    end = p.get("exit_date") or p["last_date"]
    p["days"] = (datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(p["entry_date"], "%Y-%m-%d")).days
    ne = p.get("nifty_exit", nifty_now)
    if p.get("nifty_entry") and ne:
        p["nifty_pct"] = round((ne / p["nifty_entry"] - 1) * 100, 2)
        p["alpha"] = round(p["pnl_pct"] - p["nifty_pct"], 2)


def summary(book):
    o, c = book["open"], book["closed"]
    inv_o = sum(p["invested"] for p in o)
    val_o = sum(p.get("value", p["invested"]) for p in o)
    realized = sum(p.get("pnl", 0) for p in c)
    wins = [p for p in c if p.get("pnl", 0) > 0]
    losses = [p for p in c if p.get("pnl", 0) <= 0]
    total_inv = inv_o + sum(p["invested"] for p in c)
    total_pnl = (val_o - inv_o) + realized
    alphas = [p["alpha"] for p in o + c if "alpha" in p]

    def by(strat):
        ps = [p for p in o + c if p["strategy"] == strat]
        inv = sum(p["invested"] for p in ps)
        pnl = sum(p.get("pnl", 0) for p in ps)
        return {"n": len(ps), "pnl": round(pnl), "ret": round(pnl / inv * 100, 2) if inv else 0}

    return {
        "open": len(o), "closed": len(c),
        "invested_open": round(inv_o), "value_open": round(val_o),
        "unrealized": round(val_o - inv_o), "realized": round(realized),
        "total_pnl": round(total_pnl), "total_ret": round(total_pnl / total_inv * 100, 2) if total_inv else 0,
        "win_rate": round(len(wins) / len(c) * 100) if c else None,
        "avg_win": round(sum(p["pnl_pct"] for p in wins) / len(wins), 1) if wins else None,
        "avg_loss": round(sum(p["pnl_pct"] for p in losses) / len(losses), 1) if losses else None,
        "avg_alpha": round(sum(alphas) / len(alphas), 2) if alphas else None,
        "wave": by("wave"), "core": by("core"),
        "total_invested": round(total_inv),
        "since": min([p["entry_date"] for p in o + c], default=None),
    }


def analytics(book, by_sym):
    """Monthly returns, breakdown by strategy and sector, best/worst trades, equity curve."""
    o, c = book["open"], book["closed"]
    for p in o + c:
        if not p.get("industry"):
            p["industry"] = (by_sym.get(p["symbol"]) or {}).get("industry", "") or "Other"
    months = {}
    for p in c:
        m = (p.get("exit_date") or "")[:7]
        d = months.setdefault(m, {"month": m, "trades": 0, "wins": 0, "pnl": 0.0, "invested": 0.0})
        d["trades"] += 1; d["wins"] += p.get("pnl", 0) > 0
        d["pnl"] += p.get("pnl", 0); d["invested"] += p["invested"]
    monthly = [dict(v, pnl=round(v["pnl"]), ret=round(v["pnl"] / v["invested"] * 100, 2) if v["invested"] else 0)
               for k, v in sorted(months.items())]

    def group(key):
        g = {}
        for p in o + c:
            k = p.get(key) or "Other"
            d = g.setdefault(k, {"name": k, "n": 0, "closed": 0, "wins": 0, "pnl": 0.0, "invested": 0.0})
            d["n"] += 1; d["pnl"] += p.get("pnl", 0); d["invested"] += p["invested"]
            if p in c:
                d["closed"] += 1; d["wins"] += p.get("pnl", 0) > 0
        return sorted([dict(v, pnl=round(v["pnl"]), ret=round(v["pnl"] / v["invested"] * 100, 2) if v["invested"] else 0,
                            win_rate=round(v["wins"] / v["closed"] * 100) if v["closed"] else None)
                       for v in g.values()], key=lambda x: -x["pnl"])

    allp = [dict(p, status="closed") for p in c] + [dict(p, status="open") for p in o]
    ranked = sorted(allp, key=lambda p: -p.get("pnl_pct", 0))
    slim = lambda p: {k: p.get(k) for k in ("symbol", "strategy", "status", "entry_date", "exit_date",  # noqa: E731
                                            "pnl", "pnl_pct", "days", "reason")}
    curve = []
    for h in book["history"]:
        n0 = (book["history"][0].get("nifty") or 1)
        curve.append({"date": h["date"], "book": round(h["total_pnl"] / h["invested"] * 100, 2) if h["invested"] else 0,
                      "nifty": round(((h.get("nifty") or n0) / n0 - 1) * 100, 2)})
    holds = [p["days"] for p in c if p.get("days") is not None]
    return {"monthly": monthly, "by_strategy": group("strategy"), "by_sector": group("industry"),
            "best": [slim(p) for p in ranked[:5]], "worst": [slim(p) for p in ranked[::-1][:5]],
            "curve": curve, "avg_hold": round(sum(holds) / len(holds), 1) if holds else None}
