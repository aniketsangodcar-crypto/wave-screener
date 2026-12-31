"""What works and what doesn't: test each rule, and each list, on what happened afterwards.

For each start date we use only what was known then: yearly accounts up to FY2026 (March 2026, published by
the end of May) and prices up to that day. Then we measure each stock's price change from that day to the latest
close, and compare stocks that passed a rule with stocks that failed it.

Limits (said plainly in the output): today's list of stocks (firms that delisted are missing), accounts as they
read now (rare restatements), no trading costs or dividends, a few months of data, so one market mood.
    python -m hub.check            -> docs/db/check.json and a table in the log"""
from __future__ import annotations

import gzip
import json
import re
import statistics as st
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import deeper as DP  # noqa: E402
from hub import feed  # noqa: E402
from hub.build import accounts  # noqa: E402

STARTS = ["2026-06-01", "2026-09-01"]
OUT = ROOT / "docs" / "db" / "check.json"


def series(sym):
    d = feed._read(sym)
    if d is None or not len(d):
        return None
    c = d["Close"].dropna()
    return [(t.date().isoformat(), float(x)) for t, x in c.items()]


def at(s, day):
    """Index of the last close on or before day."""
    i = None
    for j, (d, _) in enumerate(s):
        if d <= day:
            i = j
        else:
            break
    return i


def known_accounts(acc):
    """Keep only full years up to FY2026; drop TTM and anything later."""
    keep = [i for i, y in enumerate(acc["y"]) if re.fullmatch(r"\d{4}", str(y)) and int(y) <= 2026]
    return {k: ([v[i] for i in keep] if isinstance(v, list) else v) for k, v in acc.items()}


def _up3(xs):
    xs = [x for x in xs or []]
    if len(xs) < 4 or xs[-1] is None or xs[-4] is None:
        return None
    return xs[-1] > xs[-4]


def rules_then(acc, s, i, nifty_ret1y, rs_pct, sector_pe, pe):
    """The rules we can rebuild for a past day, with the same thresholds as the live page."""
    cl = [x for _, x in s[: i + 1]]
    px = cl[-1]
    ma = lambda n: st.fmean(cl[-n:]) if len(cl) >= n else None  # noqa: E731
    r1y = (px / cl[-253] - 1) * 100 if len(cl) > 252 else None
    r3m = (px / cl[-64] - 1) * 100 if len(cl) > 63 else None
    hi = max(cl[-252:]) if len(cl) >= 252 else None
    prof, cash, debt, own = acc.get("profit") or [], acc.get("cash") or [], acc.get("debt") or [], acc.get("owner") or []
    cp = None
    if len(prof) >= 3 and len(cash) >= 3 and all(x is not None for x in prof[-3:] + cash[-3:]) and sum(prof[-3:]) > 0:
        cp = sum(cash[-3:]) / sum(prof[-3:]) >= 0.8
    dfall = None
    if len(debt) >= 4 and debt[-1] is not None and debt[-4] is not None:
        dfall = debt[-1] < debt[-4] or debt[-1] == debt[-4] == 0
    roce = (acc.get("roce") or [None])[-1]
    return {
        "Past: return on capital 15% or more": None if roce is None else roce >= 15,
        "Past: profit up over 3 years": _up3(prof),
        "Past: sales up over 3 years": _up3(acc.get("sales")),
        "Past: operating margin up over 3 years": _up3(acc.get("margin")),
        "Health: cash from operations at least 0.8× profit, 3 years": cp,
        "Health: borrowings falling over 3 years": dfall,
        "Health: promoter stake steady or rising": None if len(own) < 4 or own[-1] is None or own[-4] is None else own[-1] >= own[-4] - 1,
        "Value: P/E below 15": None if pe is None else 0 < pe < 15,
        "Value: P/E below its sector's": None if pe is None or sector_pe is None else 0 < pe < sector_pe,
        "Momentum: above its 50- and 200-day averages": None if ma(200) is None else px > ma(50) and px > ma(200),
        "Momentum: stronger than 70% of stocks": None if rs_pct is None else rs_pct >= 70,
        "Momentum: beat the Nifty over 1 year": None if r1y is None or nifty_ret1y is None else r1y > nifty_ret1y,
        "Momentum: up over 3 months": None if r3m is None else r3m > 0,
        "Momentum: within 10% of its 52-week high": None if hi is None else px >= 0.9 * hi,
    }


def summary(rets):
    if not rets:
        return None
    return {"n": len(rets), "median": round(st.median(rets), 1), "mean": round(st.fmean(rets), 1)}


def run(F, start):
    syms = [s for s in F if not str(s).isdigit()]
    nifty = series("^NSEI")
    ni, nj = (at(nifty, start), len(nifty) - 1) if nifty else (None, None)
    n_fwd = round((nifty[nj][1] / nifty[ni][1] - 1) * 100, 1) if nifty and ni is not None else None
    n_1y = (nifty[ni][1] / nifty[ni - 252][1] - 1) * 100 if nifty and ni and ni >= 252 else None
    base = {}
    for sym in syms:
        s = series(sym + ".NS")
        if not s:
            continue
        i = at(s, start)
        if i is None or i < 252 or s[-1][0] <= start:
            continue
        acc = accounts(F[sym])
        if not acc:
            continue
        acc = known_accounts(acc)
        eps = (acc.get("eps") or [None])[-1]
        px, now = s[i][1], s[-1][1]
        mcap_now = (F[sym].get("market_cap") or F[sym].get("mcap"))
        base[sym] = {"s": s, "i": i, "acc": acc, "fwd": (now / px - 1) * 100, "r1y": (px / s[i - 252][1] - 1) * 100,
                     "pe": px / eps if eps and eps > 0 else None, "sec": DP.sector_of(F[sym]),
                     "mcap": mcap_now * px / now if isinstance(mcap_now, (int, float)) else None}
    if not base:
        return None
    r1 = sorted(b["r1y"] for b in base.values())
    secs = {}
    for b in base.values():
        if b["pe"] and b["sec"]:
            secs.setdefault(b["sec"], []).append(b["pe"])
    spe = {k: st.median(v) for k, v in secs.items() if len(v) >= 5}
    rows = {}
    for sym, b in base.items():
        rs_pct = 100 * sum(1 for x in r1 if x < b["r1y"]) / len(r1)
        b["rules"] = rules_then(b["acc"], b["s"], b["i"], n_1y, rs_pct, spe.get(b["sec"]), b["pe"])
        rows[sym] = b
    allr = [b["fwd"] for b in rows.values()]
    med = st.median(allr)
    names = list(next(iter(rows.values()))["rules"])
    per_rule = []
    for name in names:
        yes = [b["fwd"] for b in rows.values() if b["rules"][name] is True]
        no = [b["fwd"] for b in rows.values() if b["rules"][name] is False]
        if len(yes) < 20 or len(no) < 20:
            continue
        hit = round(100 * sum(1 for x in yes if x > med) / len(yes))
        per_rule.append({"rule": name, "pass": summary(yes), "fail": summary(no), "edge": round(st.median(yes) - st.median(no), 1), "beat_median_pct": hit})
    per_rule.sort(key=lambda r: -r["edge"])

    def lane(test):
        return [b["fwd"] for b in rows.values() if test(b)]

    def strong(b):
        r = b["rules"]
        ph = [r[k] for k in r if k.startswith(("Past", "Health"))]
        checked = [x for x in ph if x is not None]
        val = [r[k] for k in r if k.startswith("Value")]
        return (len(checked) >= 6 and sum(checked) >= 0.83 * len(checked) and sum(1 for x in val if x) >= 1
                and (b["mcap"] or 0) >= 1000)

    def core(b):
        r = b["rules"]
        return bool(r["Past: return on capital 15% or more"] and r["Past: sales up over 3 years"]
                    and r["Health: cash from operations at least 0.8× profit, 3 years"] and (b["mcap"] or 0) >= 1000)

    def ready(b):
        r = b["rules"]
        return bool(r["Momentum: above its 50- and 200-day averages"] and r["Momentum: stronger than 70% of stocks"] and r["Momentum: within 10% of its 52-week high"])

    lanes = {"All stocks": summary(allr), "Strong businesses": summary(lane(strong)), "Ready now (momentum)": summary(lane(ready)),
             "Both": summary(lane(lambda b: strong(b) and ready(b))),
             "Strong businesses, falling price": summary(lane(lambda b: strong(b) and b["rules"]["Momentum: above its 50- and 200-day averages"] is False)),
             "Core quality (ROCE 15%+, sales up 3y, cash 0.8x)": summary(lane(core)),
             "Core quality, ₹5,000 Cr+": summary(lane(lambda b: core(b) and (b["mcap"] or 0) >= 5000)),
             "Core quality + near 52-week high": summary(lane(lambda b: core(b) and b["rules"]["Momentum: within 10% of its 52-week high"])),
             "Core quality + beat Nifty 1y": summary(lane(lambda b: core(b) and b["rules"]["Momentum: beat the Nifty over 1 year"])),
             "Ready now, ₹5,000 Cr+": summary(lane(lambda b: ready(b) and (b["mcap"] or 0) >= 5000)),
             "All stocks ₹5,000 Cr+": summary(lane(lambda b: (b["mcap"] or 0) >= 5000))}
    picks = sorted(((sym, round(b["fwd"], 1)) for sym, b in rows.items() if core(b) and (b["mcap"] or 0) >= 5000), key=lambda x: -x[1])
    return {"start": start, "end": max(b["s"][-1][0] for b in rows.values()), "stocks": len(rows), "nifty": n_fwd,
            "median_stock": round(med, 1), "lanes": lanes, "rules": per_rule, "strong_best": picks[:10], "strong_worst": picks[-10:]}


def main():
    with gzip.open(ROOT / "tools/value/data/cache/fundamentals.json.gz", "rt") as f:
        F = json.load(f)
    res = [r for r in (run(F, s) for s in STARTS) if r]
    out = {"made": date.today().isoformat(), "runs": res,
           "limits": "Today's list of stocks (delisted firms are missing); accounts as they read now; no costs or dividends; "
                     "a few months of one market. A guide to which rules help, not a promise."}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for r in res:
        print(f"\n=== From {r['start']} to {r['end']}: {r['stocks']} stocks · Nifty {r['nifty']}% · median stock {r['median_stock']}% ===")
        for k, v in r["lanes"].items():
            print(f"  {k:52s} " + (f"n={v['n']:5d}  median {v['median']:6.1f}%  mean {v['mean']:6.1f}%" if v else "none"))
        print("  Rules (median of passers minus failers):")
        for x in r["rules"]:
            print(f"   {x['edge']:+6.1f}  pass n={x['pass']['n']:4d} med {x['pass']['median']:6.1f}% | fail n={x['fail']['n']:4d} med {x['fail']['median']:6.1f}% | "
                  f"{x['beat_median_pct']}% beat median  {x['rule']}")
        print("  Strong, best:", r["strong_best"], "\n  Strong, worst:", r["strong_worst"])


if __name__ == "__main__":
    main()
