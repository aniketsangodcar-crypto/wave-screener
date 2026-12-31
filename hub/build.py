"""One record per NSE stock, built from every tool's results. The website reads only docs/db/.

  db/list.json      one row per stock for the list, plus the market line
  db/s/SYMBOL.json  what the tools say today: verdict, five checks, trade levels, key numbers, warnings
  db/f/SYMBOL.json  up to 12 years of accounts (changes only when a company reports)
  db/books.json     the paper portfolios
The tools' own rules are not changed here. This file only gathers and words their answers.
"""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import shutil
from pathlib import Path

from core import deeper as DP
from core import sides as SD
from hub import feed

ROOT, DOCS = feed.ROOT, feed.ROOT / "docs"
DB = DOCS / "db"
HISTORY = Path(os.getenv("DESK_HISTORY", "/nonexistent"))     # local copy of the history branch, for development
CHECKS = ["Trend", "Breakout", "Quality", "Value", "Early growth"]
VERDICTS = {"BUY": "Buy", "ACCUMULATE": "Buy in parts", "CORE-HOLD": "Hold", "WATCH": "Watch", "EXTENDED-WAIT": "Wait for a dip",
            "AVOID": "Avoid", "INSUFFICIENT DATA": "Not rated"}
RANK = {"Buy": 5, "Buy in parts": 4, "Hold": 3, "Wait for a dip": 2, "Watch": 1, "Not rated": 0, "Avoid": -1}
SETUPS = {"BREAKOUT": (1, "Broke out of its price range on strong volume"), "PRE_BREAKOUT": (1, "Close to breaking out of its price range"),
          "RETEST": (1, "Broke out, came back to test the level, and held"), "CONTINUATION": (1, "Resuming its rise after a pause"),
          "MOMENTUM": (1, "Rising steadily near its yearly high"), "IN_BOX": (0, "Moving sideways inside a price range"),
          "FAILED_BREAKOUT": (-1, "A recent breakout failed")}
TESTS = {"T1_Profitability": "profitability", "T2_Valuation": "price", "T3_Moat": "lasting advantage", "T4_Growth": "growth",
         "T5_BalanceSheet": "balance sheet", "T6_CashFlow": "cash flow", "T7_Safety": "safety"}


def load(path, default=None):
    try:
        return json.loads((DOCS / path).read_text())
    except (OSError, ValueError):
        return default if default is not None else {}


def num(x, d=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if math.isfinite(x) else None


def pct(x, d=1):                                    # 0.1234 -> 12.3
    x = num(x, 6)
    return None if x is None else round(x * 100, d)


def drop(d):
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def write(path, data):
    """Only touch a file when its content changed, so the repo does not fill up with identical copies."""
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def candles(sym):
    """[(day number, o, h, l, c, v)] for the last year, from the shared store."""
    d = feed._read(sym + ".NS")
    if d is not None and len(d):
        d = d.tail(252)
        return [(int(t.value // 86_400_000_000_000), *(round(float(x), 2) for x in r)) for t, r in
                zip(d.index, d[["Open", "High", "Low", "Close", "Volume"]].itertuples(index=False))]
    try:
        h = json.loads((HISTORY / f"{sym}.json").read_text())
        return list(zip(h["t"], h["o"], h["h"], h["l"], h["c"], h["v"]))[-252:]
    except (OSError, ValueError, KeyError):
        return []


def spark(closes, n=28):
    """Six months of closes as a short string: one character per point, 0-9A-Za-z from low to high."""
    c = [x for x in closes[-126:] if x]
    if len(c) < n:
        return ""
    pts = [c[round(i * (len(c) - 1) / (n - 1))] for i in range(n)]
    lo, hi = min(pts), max(pts)
    abc = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    return "".join(abc[round((p - lo) / ((hi - lo) or 1) * 61)] for p in pts)


def accounts(rec):
    """The parts of a Screener.in record worth showing, in Rs crore, all lined up on the same years."""
    if not rec or not (rec.get("pl") or {}).get("labels"):
        return None
    pl, bs, cf = rec["pl"], rec.get("bs") or {}, rec.get("cf") or {}
    years = pl["labels"][-12:]

    def on(block, key):
        m = dict(zip(block.get("labels") or [], block.get(key) or []))
        return [num(m.get(y)) for y in years]
    out = {"y": [(re.search(r"(19|20)\d\d", y) or [y])[0] for y in years], "sales": on(pl, "sales"), "profit": on(pl, "net_profit"), "margin": on(pl, "opm"),
           "eps": on(pl, "eps"), "debt": on(bs, "borrowings"), "cash": on(cf, "cfo"), "roce": on(rec.get("roce_hist") or {}, "values"),
           "owner": on(rec.get("promoter_hist") or {}, "values")}
    return {k: v for k, v in out.items() if k == "y" or any(x is not None for x in v)}


def why(v, detail):
    """The verdict's reason in ordinary words."""
    caps = " ".join(v.get("caps") or [])
    m = re.search(r"quality veto: fails gate: (.*?)(?: no momentum score|$)", caps)
    if m:
        t = m[1].strip(" ;")
        t = t.replace("too small / illiquid", "too small or hard to trade")
        return "Fails the basic quality check: " + t[0].lower() * (not t[:3].isupper()) + t[(not t[:3].isupper()):] + "."
    m = re.search(r"extended: (.*)", caps)
    if m:
        return f"A good stock that has run too far, too fast ({m[1]})."
    p = detail.get("pillars") or {}
    good = [w for k, w in (("quality", "quality"), ("valuation", "price"), ("trend", "trend"), ("structure", "chart pattern"), ("catalyst", "recent results"))
            if (p.get(k) or {}).get("score", 0) > 0]
    bad = [w for k, w in (("quality", "quality"), ("valuation", "price"), ("trend", "trend"), ("structure", "chart pattern"), ("catalyst", "recent results"))
           if (p.get(k) or {}).get("score", 0) < 0]
    j = lambda a: a[0] if len(a) == 1 else ", ".join(a[:-1]) + " and " + a[-1]
    if caps and not good and not bad:
        return caps[0].upper() + caps[1:] + "."
    return " ".join(([f"In its favour: {j(good)}."] if good else []) + ([f"Against it: {j(bad)}."] if bad else []))


def trend(t, d):
    c, s50, s200, rs = num(t.get("close")), num(t.get("s50")), num(t.get("s200")), num(t.get("rs"), 0)
    if c is None or s200 is None:
        v = num(d.get("vs_200dma_pct"))
        return (None, "") if v is None else (1 if v > 5 else -1 if v < 0 else 0, f"{abs(v):.0f}% {'above' if v >= 0 else 'below'} its 200-day average")
    tail = f"; stronger than {rs:.0f}% of stocks" if rs is not None else ""
    if t.get("trend_ok"):
        return 1, "Rising: above its 50 and 200-day averages" + tail
    if c < s200:
        return -1, "Falling: below its 200-day average" + tail
    return 0, ("Mixed: above its 200-day average but not in a clean uptrend" if s50 is None or c >= s50 else "Mixed: slipped below its 50-day average") + tail


def quality(d, w):
    sev = (d.get("red_flag_severity") or "").upper()
    if d:
        bits = [f"return on capital averages {num(d.get('roce_avg'), 0):.0f}%"] if num(d.get("roce_avg")) is not None else []
        f = num(d.get("piotroski_f_score"), 0)
        if f is not None:
            bits.append(f"{f:.0f} of 9 on accounting health")
        text = "; ".join(bits)
        text = text[:1].upper() + text[1:]
        if sev == "HIGH":
            return -1, "Serious red flags in its numbers" + (f". {text}" if text else "")
        veto = [x for x in w.get("gate_fails") or [] if x]
        if d.get("fundamentals_approved") == "YES" and veto:
            return 0, f"One check likes it, another does not: {veto[0]}" + (f". {text}" if text else "")
        if d.get("fundamentals_approved") == "YES":
            return 1, text or "Passes the quality screen"
        return 0, "Does not clear the full quality screen" + (f". {text}" if text else "")
    if w.get("gate") is True:
        return 1, "Passes the basic quality check"
    if w.get("gate_fails"):
        t = "; ".join(w["gate_fails"][:3]).replace("too small / illiquid", "too small or hard to trade")
        return -1, t[:1].upper() + t[1:]
    return None, ""


def value(v):
    if not v:
        return None, ""
    fails = [n for k, n in TESTS.items() if v.get(k) == "FAIL"]
    n = int(num(v.get("Tests Passed"), 0) or 0)
    text = f"Passes {n} of 7 value tests" + (f"; misses {', '.join(fails)}" if fails and len(fails) < 5 else "")
    if v.get("Final Status") in ("Yellow", "Green") and not v.get("Red Flags") and not v.get("Young/SME"):
        return 1, text
    return (-1 if n <= 2 or v.get("Red Flags") else 0), text


def levels(w, v, dv, d, verdict):
    """One set of trade levels: the breakout plan when there is a live setup, else the verdict's own plan."""
    p = (dv or {}).get("plan") or {}
    if p.get("valid") and p.get("entry") and SETUPS.get(dv.get("signal"), (0,))[0] == 1 and verdict != "Avoid":
        t = p.get("targets") or []
        return drop({"entry": num(p["entry"]), "stop": num(p.get("stop")), "target": num(t[-1]["price"]) if t else None,
                     "note": "Buy only if it trades above the entry price. A short-term breakout trade."})
    p = v.get("plan") or {}
    if p.get("entry") and verdict in ("Buy", "Buy in parts", "Wait for a dip", "Watch", "Hold"):
        t = str(p.get("entry_type") or "").strip()
        return drop({"entry": num(p["entry"]), "stop": num(p.get("stop")), "target": num(p.get("target1")),
                     "note": t[:1].upper() + t[1:] + ("" if not t or t.endswith(".") else ".")})
    return {}


def curve(points, capital, bench):
    """History as [date, portfolio %, benchmark %] from a common start."""
    b0 = next((p[bench] for p in points if p.get(bench)), None)
    key = next((k for k in ("equity", "value", "portfolio", "v2") if points and k in points[0]), None)
    return [[p["date"], num((p[key] / capital - 1) * 100), num((p[bench] / b0 - 1) * 100) if b0 and p.get(bench) else None]
            for p in points if key and p.get(key)]


def books(wave):
    out, v2 = [], wave.get("v2") or {}

    def add(key, name, about, capital, holdings, hist, bench, note=""):
        c = curve(hist, capital, bench)
        out.append(drop({"key": key, "name": name, "about": about, "capital": capital, "ret": c[-1][1] if c else 0.0, "nifty": c[-1][2] if c else None,
                         "since": c[0][0] if c else None, "holdings": holdings, "curve": c[-250:], "note": note}))

    def rows(items):
        return sorted(([s, n, num(q, 0), num(cost), num(last), num((last / cost - 1) * 100) if cost else None] for s, n, q, cost, last in items),
                      key=lambda r: -(r[2] or 0) * (r[4] or 0))
    for key, name, about in (("rotation", "Momentum", "The 20 strongest risers, reviewed monthly"),
                             ("longterm", "Long term", "10 good companies at sensible prices")):
        b = v2.get(key) or {}
        s = b.get("summary") or {}
        if s:
            add(key, name, about, s["capital"], rows((h["symbol"], h["name"], h["qty"], h["entry_price"], h["last"]) for h in b.get("holdings", [])),
                b.get("history", []), "nifty")
    r, h = load("radar/data/paper/portfolio.json"), load("radar/data/paper/history.json", [])
    if r and h:
        add("radar", "Early growth", "The 10 smaller companies the radar liked most", 1_000_000,
            rows((x["symbol"], x["name"], x["qty"], x["buy_price"], x["last_price"]) for x in r["holdings"]), h, "Nifty 50")
    p = load("radar/data/v2/portfolio.json")
    if p:
        add("radar2", "Early growth, version 2", "25 cheaper, improving smaller companies; rules locked", p["capital"],
            rows((s, x["name"], x["qty"], x["cost"], x["last"]) for s, x in p["holdings"].items()), p.get("history", []), "Nifty 50")
    return out


def _day(t):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(int(t) * 86400, tz=timezone.utc).date().isoformat()


def feed_today():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


SNAP_EVERY_DAYS = 14   # a new multibagger list every fortnight; past lists are kept unchanged so they can be judged later


# your holdings and watchlist: always covered (same list Wave Screener always scores)
YOURS = tuple(x.strip() for x in os.getenv(
    "COVERAGE_SYMBOLS", "HDFCBANK,DATAPATTNS,GROWW,PETRONET,HFCL,ARIES,NESTLEIND,NUVAMA,BHARTIARTL,INFY,SUNPHARMA,"
                        "MUTHOOTFIN").split(",") if x.strip())


def deeper_lists(evs, date, rows, F, MED):
    """db/deeper.json: the multibagger and turnaround lists plus how every past pick has done since it was picked.
    db/mb/: one saved list per fortnight (both lists, with that day's price); old lists are never rewritten,
    so the track record can't be tidied up after the fact."""
    from datetime import date as _d
    from hub.describe import describe
    px = {r[0]: r[3] for r in rows}
    names = {r[0]: r[1] for r in rows}
    y1 = {r[0]: r[12] for r in rows}
    mcap = {r[0]: r[8] for r in rows}
    snap = DB / "mb"
    idx = load("db/mb/index.json", {"snapshots": []}) or {"snapshots": []}
    snaps = [s for s in (load(f"db/mb/{d}.json") for d in reversed(idx["snapshots"])) if s]
    last = snaps[-1] if snaps else None
    page = DP.lists(evs, date, last)
    page.pop("companies")
    mb_now = {r["s"]: px.get(r["s"]) for r in page["multibagger"]["rows"]}
    ta_now = {r["s"]: px.get(r["s"]) for r in page["turnaround"]["rows"] + page["turnaround"]["still_in_loss"]}
    due = not last or (_d.fromisoformat(date) - _d.fromisoformat(last["date"])).days >= SNAP_EVERY_DAYS
    if last and "ta_px" not in last:              # first list (28 Dec) was saved before the turnaround list was kept:
        # use the price Screener showed when that list was made, so the entry price matches the pick date
        last["ta_px"] = {r["s"]: r.get("p") or px.get(r["s"]) for r in page["turnaround"]["rows"] + page["turnaround"]["still_in_loss"]}
        last.setdefault("mb_px", {r["s"]: r.get("p") or px.get(r["s"]) for r in last.get("rows", [])})
        write(snap / f"{last['date']}.json", last)
    if due and (mb_now or ta_now):
        new = {"date": date, "symbols": list(mb_now), "rows": page["multibagger"]["rows"], "mb_px": mb_now, "ta_px": ta_now}
        write(snap / f"{date}.json", new)
        idx["snapshots"] = [date] + [d for d in idx["snapshots"] if d != date]
        write(snap / "index.json", idx)
        snaps.append(new)
    for s in snaps:                               # lists saved before prices were recorded fall back to Screener's price
        s.setdefault("mb_px", {r["s"]: r.get("p") for r in s.get("rows", [])})
    tr = DP.track(snaps, px, names)
    page["track"] = {"since": snaps[0]["date"] if snaps else None, "lists_saved": len(snaps),
                     "summary": DP.track_summary(tr),
                     "picks": [[e["list"], e["s"], e["n"], e["added"], e["p0"], e["dropped"], e["px"], e["ret"]] for e in tr]}
    # companies we cover: your list plus whatever the two lists pick today
    picks = [r["s"] for r in page["multibagger"]["rows"]] + [r["s"] for r in page["turnaround"]["rows"] + page["turnaround"]["still_in_loss"]]
    tags = {}
    for s in YOURS:
        tags.setdefault(s, []).append("Your list")
    for r in page["multibagger"]["rows"]:
        tags.setdefault(r["s"], []).append("Multibagger")
    for r in page["turnaround"]["rows"] + page["turnaround"]["still_in_loss"]:
        tags.setdefault(r["s"], []).append("Turnaround")
    cov_syms = list(dict.fromkeys([s for s in YOURS if s in F] + picks))
    old = (load("db/desc.json", {}) or {}).get("written", {})
    desc, real = describe({s: (F[s].get("name") or s, F[s].get("about")) for s in cov_syms}, old,
                          {s: ((F[s].get("industry") or "").split("/")[-1].strip() or DP.sector_of(F[s])) for s in cov_syms})
    written = {**old, **{s: desc[s] for s in real}}
    write(DB / "desc.json", {"written": written, "note": "Written by Gemini from each company's profile on Screener.in"})
    page["coverage_groups"] = DP.coverage(cov_syms, F, y1, mcap, desc, tags)
    page["ai_written"] = sorted(written)
    write(DB / "deeper.json", page)
    # screener: seven yes/no/unknown flags for every company with accounts
    flag_rows = []
    for s, r in F.items():
        if str(s).isdigit() or s not in px:
            continue
        try:
            flag_rows.append([s, names.get(s) or r.get("name"), DP.sector_of(r), px.get(s), y1.get(s), mcap.get(s),
                              r.get("pe")] + DP.screen_flags(r, MED))
        except Exception as e:  # noqa: BLE001
            print(f"[build] screen {s}: {e}")
    write(DB / "screen.json", {"flags": [[k, l, DP.FLAG_RULES[k]] for k, l in DP.FLAGS],
                               "cols": ["s", "n", "sec", "px", "y1", "mcap", "pe"] + [k for k, _ in DP.FLAGS], "rows": flag_rows})
    print(f"[build] deeper: {len(evs)} companies, multibagger {len(page['multibagger']['rows'])}, "
          f"turnaround {len(page['turnaround']['rows'])} (+{len(page['turnaround']['still_in_loss'])} still in loss), "
          f"{len(tr)} picks tracked since {page['track']['since']}")


def main():
    wave, darvas, daily, val, radar = (load(p) for p in ("data.json", "darvas/data/latest.json", "daily/daily.json", "value/data/latest.json", "radar/data/latest.json"))
    if not wave.get("stocks") or not val.get("rows"):
        raise SystemExit("Wave or Value results are missing; keeping the existing pages")
    W = {s["symbol"]: s for k in ("watch", "core", "momentum", "stocks") for s in wave.get(k, [])}
    detail = load("verdict_detail.json")
    DV = {s["symbol"]: s for s in darvas.get("stocks", [])}
    D = {s["ticker"].upper().removesuffix(".NS"): s for s in daily.get("stocks", [])}
    V = {str(r[1]): dict(zip(val["columns"], r)) for r in val["rows"]}
    R = {s["symbol"]: (i + 1, s) for i, s in enumerate(radar.get("radar", []))}
    c = (radar.get("all") or {}).get("columns", [])
    RA = {r[0]: i + 1 for i, r in enumerate((radar.get("all") or {}).get("rows", []))} if c else {}
    try:
        with gzip.open(ROOT / "tools/value/data/cache/fundamentals.json.gz", "rt") as f:
            F = json.load(f)
    except OSError:
        F = {}
    MED = DP.pe_medians([r for s, r in F.items() if not str(s).isdigit()])
    evs = []
    bk = books(wave)
    held = {}
    for b in bk:
        for h in b.get("holdings", []):
            held.setdefault(h[0], []).append(b["name"])

    rows, keep, out = [], set(), []
    for sym in sorted(set(W) | set(D) | set(DV) | {s for s in V if not s.isdigit()}):
        w, d, dv, v = W.get(sym, {}), D.get(sym, {}), DV.get(sym, {}), V.get(sym, {})
        t, f, vd, vx = w.get("t") or {}, w.get("f") or {}, w.get("verdict") or {}, detail.get(sym) or {}
        k = candles(sym)
        px = num(k[-1][4]) if k else num(t.get("close")) or num(d.get("price")) or num(v.get("Price"))
        if not px:
            continue
        chg = num((k[-1][4] / k[-2][4] - 1) * 100) if len(k) > 1 else num(t.get("chg_1d"))
        verdict = VERDICTS.get(vd.get("verdict"), "Not rated")
        cl = [x[4] for x in k]
        back = lambda n: num((px / cl[-1 - n] - 1) * 100, 1) if len(cl) > n and cl[-1 - n] else None
        rad = R.get(sym)
        checks = [trend(t, d), SETUPS.get(dv.get("signal"), (0, "No breakout pattern right now") if w or d else (None, "")), quality(d, w), value(v),
                  (1, f"Ranked {rad[0]} on the list of possible multibaggers" + (f": {', '.join(x[0].lower() + x[1:] for x in rad[1]['strengths'][:3])}" if rad[1].get("strengths") else ""))
                  if rad else (0, f"Eligible, but ranked only {RA[sym]} of {len(RA)}") if sym in RA else (0, "Outside the size, profit or debt limits for this check") if v else (None, "")]
        warn = [x for x in [v.get("Red Flags") or None,
                            {"HIGH": "Quality screen: high red flag", "MODERATE": "Quality screen: moderate red flag"}.get(d.get("red_flag_severity")),
                            "Receivables look unusual against sales" if d.get("receivable_anomaly") == "Yes" else None,
                            f"{v['Pledge %']:.0f}% of promoter shares are pledged" if num(v.get("Pledge %")) and v["Pledge %"] >= 5 else None,
                            "Listed for a short time, so there is little history" if v.get("Young/SME") else None,
                            "Hard to trade: very little changes hands each day" if num(d.get("daily_traded_cr")) is not None and d["daily_traded_cr"] < 1 else None] if x]
        fair = (vx.get("valuation") or {}).get("fair") or {}
        name = w.get("name") or v.get("Stock Name") or d.get("name") or sym
        name = re.sub(r"\s+(Limited|Ltd\.?)$", "", name)
        sector = d.get("industry") or v.get("Industry") or w.get("industry") or ""
        sector = str(sector).split(" / ")[-1]
        mcap = num(v.get("Mkt Cap"), 0) or num(d.get("mcap_cr"), 0) or num((f.get("mcap") or 0) / 1e7, 0) or None
        pe, roe = num(v.get("P/E"), 1) or num(f.get("pe"), 1), num(v.get("ROE"), 1) if v.get("ROE") is not None else pct(f.get("roe"))
        good = sum(s == 1 for s, _ in checks)
        rec = drop({
            "s": sym, "n": name, "sec": sector, "px": px, "chg": chg, "bar": k[-1] if k else None, "v": verdict, "why": why(vd, vx) if vd else "Too little data for an overall verdict.",
            "checks": [[c_, s, tx] for c_, (s, tx) in zip(CHECKS, checks)], "plan": levels(w, vd, dv, d, verdict),
            "fair": drop({a: num(fair.get(a), 0) for a in ("bear", "base", "bull")}), "warn": warn, "held": held.get(sym),
            "lo": num(min((x[3] for x in k), default=None) if k else t.get("lo52")), "hi": num(max((x[2] for x in k), default=None) if k else t.get("hi52")),
            "ret": drop({"1W": back(5), "1M": back(21), "3M": back(63), "6M": back(126), "1Y": back(251)}),
            "num": drop({"mcap": mcap, "pe": pe, "spe": num(f.get("sector_pe"), 1), "pb": num(v.get("P/B"), 1) or num(f.get("pb"), 1), "roe": roe,
                         "roce": num(v.get("ROCE"), 1), "de": num(v.get("D/E")), "sg": num(v.get("Sales CAGR"), 1), "pg": num(v.get("PAT CAGR"), 1),
                         "own": num(v.get("Promoter Holding"), 1) or pct(f.get("promoter")), "inst": pct(f.get("inst")), "dy": num(f.get("div_yield")),
                         "cr": num(f.get("current_ratio")), "beta": num(f.get("beta")), "tcr": num(d.get("daily_traded_cr"), 1), "dlv": num(d.get("delivery_pct"), 0)}),
            "an": drop({"n": num(f.get("analysts"), 0), "lo": num(f.get("target_lo"), 0), "mid": num(f.get("target"), 0), "hi": num(f.get("target_hi"), 0)}) if f.get("analysts") else None,
        })
        dp = None
        if F.get(sym):
            try:                                   # One Level Deeper-style checks, gain breakdown, lists
                ev = DP.evaluate(F[sym], MED, back(251), _day(k[-252][0]) if len(k) > 251 else None)
                evs.append(ev)
                dp = rec["dp"] = DP._compact(ev)
            except Exception as e:  # noqa: BLE001 - one odd record must not stop the page
                print(f"[build] deeper {sym}: {e}")
        acc = accounts(F.get(sym))
        try:                                       # five sides, six fixed rules each
            rec["sides"] = SD.sides(rec, acc, {"y1": num(((wave.get("market") or {}).get("nifty") or {}).get("y1"), 1)},
                                    num(t.get("rs"), 0), F.get(sym))
        except Exception as e:  # noqa: BLE001
            print(f"[build] sides {sym}: {e}")
        out.append((sym, rec, acc))
        keep.add(sym)
        g4 = good - (1 if checks[3][0] == 1 else 0)     # cheapness did not predict returns in our check: it no longer counts here
        rows.append([sym, name, sector, px, chg, verdict, "".join({1: "+", 0: "o", -1: "-", None: "."}[s] for s, _ in checks), good,
                     mcap, pe, roe, back(21), back(251), spark(cl), len(warn), 1 if held.get(sym) else 0, num(t.get("rs"), 0) or 0,
                     1 if (verdict in ("Buy", "Buy in parts", "Hold") and g4 >= 2) or (g4 >= 4 and verdict != "Avoid") else 0,
                     dp["sc"] if dp else None, dp["of"] if dp else None, 1 if (sb := SD.strong(rec.get("sides"), warn, mcap)) else 0, 1 if sb and SD.near_high(rec.get("sides")) else 0])
    before = len(load("db/list.json").get("rows", []))
    if len(rows) < 0.9 * before and not os.getenv("DESK_ALLOW_SHRINK"):
        raise SystemExit(f"Only {len(rows)} stocks, down from {before}: a source is broken. Keeping the existing page")
    for sym, rec, acc in out:
        write(DB / "s" / f"{sym}.json", rec)
        if acc:
            write(DB / "f" / f"{sym}.json", acc)
    rows.sort(key=lambda r: (r[5] != "Avoid", r[7], RANK[r[5]], r[16]), reverse=True)
    for sub in ("s", "f"):
        for old in (DB / sub).glob("*.json"):
            if old.stem not in keep:
                old.unlink()
    m = wave.get("market") or {}
    n, b = m.get("nifty") or {}, m.get("breadth") or {}
    write(DB / "books.json", bk)
    write(DB / "list.json", {
        "session": (wave.get("freshness") or {}).get("latest_seen"), "updated": darvas.get("generated_ist") if darvas.get("generated_ist", "") > "" else wave.get("run_at"),
        "market": drop({"nifty": num(n.get("close"), 0), "chg": num(n.get("chg")), "y1": num(n.get("y1"), 1), "above200": num(b.get("above200"), 0),
                        "adv": b.get("adv"), "dec": b.get("dec")}),
        "cols": ["s", "n", "sec", "px", "chg", "v", "c", "good", "mcap", "pe", "roe", "m1", "y1", "sp", "warn", "held", "rs", "best", "d6", "dof", "sb", "nh"], "rows": rows})
    deeper_lists(evs, (wave.get("freshness") or {}).get("latest_seen") or str(feed_today()), rows, F, MED)
    print(f"[build] {len(rows)} stocks, {sum(1 for _ in (DB / 'f').glob('*.json'))} with accounts, {len(bk)} portfolios")


if __name__ == "__main__":
    main()
