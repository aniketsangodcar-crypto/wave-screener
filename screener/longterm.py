"""Rs 5 lakh LONG-TERM book: great businesses bought cheap, held for years. Persisted in data/longterm_book.json.

Pick   : quality gate (high ROE, low debt, growing, decent margins) AND cheap (P/E at or below its sector's
         median, or PEG <= 1) AND not a falling knife (within 15% of its 200-day average).
         Ranked by quality 50% + cheapness 35% + promoter holding 15%. Skips cyclicals (metals, mining,
         oil & gas, power, shipping) and state-run lenders; at most 2 holdings per industry.
Size   : LT_N equal slots (Rs 50,000 each on Rs 5 lakh). Winners are never trimmed: multibaggers are allowed to grow.
Review : slots are filled on the first run and then only at the quarterly review (first trading day of
         Jan / Apr / Jul / Oct). Cash waiting for a slot earns the liquid-fund rate.
Sell   : only when the thesis breaks, decided at a close and done at the next open:
         (1) quality broken on LT_FAIL_SESSIONS sessions in a row (ROE < 12%, debt > 1x, or profits shrinking > 15%),
         (2) wildly expensive (P/E above max(60, 2.5x sector P/E)) on the same number of sessions: take the profit,
         (3) safety net: 40% below the purchase price.
No backtest: free data only has today's fundamentals, so any back-test would use future knowledge.
"""
import json
import os

import pandas as pd

from . import config as C
from . import corpactions, integrity
from . import rotation as R
from .signals import _is_fin, quality_score

PATH = lambda: os.path.join(C.DATA_DIR, "longterm_book.json")  # noqa: E731
REVIEW_MONTHS = (1, 4, 7, 10)
# Low P/E here usually means peak-cycle earnings, not a bargain: skip commodity and shipping businesses
CYCLICAL_INDUSTRIES = ("Metals & Mining", "Oil Gas & Consumable Fuels", "Power", "Energy", "Utilities")
CYCLICAL_WORDS = ("shipping", "steel", "mining", "coal", "sugar", "aluminum", "copper", "oil & gas", "metals")
MAX_PER_INDUSTRY = 2


def load():
    if os.path.exists(PATH()):
        with open(PATH()) as f:
            return integrity.backfill_interest(json.load(f))
    return R.new_state(C.LT_CAPITAL) | {"strikes": {}}


def save(st):
    """Validated save with a dated backup (audit D-04)."""
    return integrity.safe_save(st, PATH())


# ---------------------------------------------------------------- screen
def _peg(f):
    """P/E divided by growth, with growth capped at 30%: one quarter's jump off a low base is not a trend."""
    pe, eg = f.get("trailingPE"), f.get("earningsGrowth")
    return pe / (min(eg, 0.30) * 100) if pe and eg and eg > 0 else None


def _psu_fin(f, industry):
    """State-run banks / insurers: Yahoo reports the government stake as insider holding."""
    name = (f.get("longName") or "").lower()
    return (_is_fin(f, industry) and (f.get("heldPercentInsiders") or 0) >= 0.50
            and any(w in name for w in ("bank", "insurance", "life")))


def entry_check(f, industry, tech, sector_pe):
    """(passes, reasons-failed, facts) for buying."""
    if not f:
        return False, ["no fundamentals"], {}
    fin = _is_fin(f, industry)
    roe, de, eg, rg = f.get("returnOnEquity"), f.get("debtToEquity"), f.get("earningsGrowth"), f.get("revenueGrowth")
    pm, pe, mcap = f.get("profitMargins"), f.get("trailingPE"), f.get("marketCap")
    spe, peg = sector_pe.get(industry or "Other"), _peg(f)
    bad = []
    name = f"{f.get('longName') or ''} {f.get('industry') or ''}".lower()       # Yahoo's finer industry label too
    if industry in CYCLICAL_INDUSTRIES or any(w in name for w in CYCLICAL_WORDS):
        bad.append("cyclical: low P/E is usually peak earnings")
    if _psu_fin(f, industry):
        bad.append("state-run lender")
    if roe is None or roe < (C.LT_MIN_ROE_FIN if fin else C.LT_MIN_ROE):
        bad.append("ROE too low")
    if not fin and de is not None and de > C.LT_MAX_DE:
        bad.append("too much debt")
    if not ((eg is not None and eg >= 0.10) or (rg is not None and rg >= 0.12 and (eg is None or eg >= 0))):
        bad.append("not growing")
    if not fin and (pm is None or pm < 0.08):
        bad.append("thin margins")
    if mcap is None or mcap < C.LT_MIN_MCAP:
        bad.append("too small")
    cheap = pe is not None and 0 < pe <= C.LT_MAX_PE and ((spe and pe <= spe) or (peg is not None and peg <= 1.0))
    if not cheap:
        bad.append("not cheap")
    if tech and tech.get("s200") and tech["close"] < tech["s200"] * 0.85:
        bad.append("falling knife (>15% under 200-DMA)")
    facts = {"pe": pe, "sector_pe": spe, "peg": round(peg, 2) if peg else None, "roe": roe, "de": de, "eg": eg,
             "rg": rg, "pm": pm, "promoter": f.get("heldPercentInsiders"), "mcap": mcap}
    return not bad, bad, facts


def exit_check(f, industry, sector_pe):
    """None = no data (neither pass nor fail); else list of thesis breaks (empty = fine)."""
    if not f or f.get("returnOnEquity") is None:
        return None
    fin = _is_fin(f, industry)
    roe, de, eg, pe = f.get("returnOnEquity"), f.get("debtToEquity"), f.get("earningsGrowth"), f.get("trailingPE")
    out = []
    if roe < 0.12:
        out.append(f"ROE fell to {roe:.0%}")
    if not fin and de is not None and de > 100:
        out.append(f"debt rose to {de / 100:.1f}x")
    if eg is not None and eg < -0.15:
        out.append(f"profits down {abs(eg):.0%}")
    spe = sector_pe.get(industry or "Other")
    if pe and pe > max(60, 2.5 * (spe or 24)):
        out.append(f"very expensive (P/E {pe:.0f})")
    return out


def rank(rows, sector_pe):
    """Candidates that pass the entry screen, best first."""
    out = []
    for r in rows:
        ok, _, facts = entry_check(r.get("fund"), r.get("industry", ""), r.get("tech"), sector_pe)
        if not ok:
            continue
        q = quality_score(r["fund"]) / 100
        ey = 1 / facts["pe"]                                           # earnings yield
        val = min(ey / 0.08, 1) * 0.6 + (min(max(1.5 - facts["peg"], 0) / 1.5, 1) * 0.4 if facts["peg"] else 0.2)
        if facts["promoter"] is None and C.LT_PROMOTER_NEUTRAL:      # audit B-03: missing is not zero
            prom = 0.5
        else:
            prom = min((facts["promoter"] or 0) / 0.60, 1)
        out.append({"symbol": r["symbol"], "name": r.get("name", r["symbol"]), "industry": r.get("industry", ""),
                    "close": r["tech"]["close"], "score": round(100 * (0.5 * q + 0.35 * val + 0.15 * prom), 1),
                    **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in facts.items()}})
    out.sort(key=lambda x: -x["score"])
    return out


# ---------------------------------------------------------------- book
def _bar(df, d):
    try:
        r = df.loc[pd.Timestamp(d)]
    except (KeyError, AttributeError, TypeError):
        return None
    if isinstance(r, pd.DataFrame):
        r = r.iloc[-1]
    return None if pd.isna(r["Open"]) or pd.isna(r["Close"]) else r


def _execute(st, prices, d):
    o = st.get("pending")
    if not o:
        return
    ds = str(pd.Timestamp(d).date())
    for s in o["orders"]["sell"]:
        b = _bar(prices.get(s["symbol"]), d)
        if b is not None and s["symbol"] in st["pos"]:
            R._sell(st, s["symbol"], float(b["Open"]), ds, s["why"], sig=o["signal_date"])
            st["strikes"].pop(s["symbol"], None)
    slot = st["capital"] / C.LT_N
    for x in o["orders"]["buy"]:
        b = _bar(prices.get(x["symbol"]), d)
        if b is None or x["symbol"] in st["pos"] or len(st["pos"]) >= C.LT_N:
            continue
        R._buy(st, x["symbol"], float(b["Open"]), ds, min(slot, st["cash"] / 1.003), x["why"], sig=o["signal_date"])
    st["rebalances"] = st.get("rebalances", []) + [{"signal_date": o["signal_date"], "executed": ds,
                                                    "sold": [s["symbol"] for s in o["orders"]["sell"]],
                                                    "bought": [x["symbol"] for x in o["orders"]["buy"] if x["symbol"] in st["pos"]]}]
    st["pending"] = None


def _close_row(prices, d, ffill=0):
    """Closes on day d; with ffill > 0 a missing bar falls back to the last close up to ffill sessions old (audit A-04)."""
    out = {}
    for s in prices:
        b = _bar(prices.get(s), d)
        if b is not None:
            out[s] = float(b["Close"])
        elif ffill and prices.get(s) is not None:
            c = prices[s]["Close"].loc[:pd.Timestamp(d)].dropna()
            if len(c) and len(prices[s].loc[c.index[-1]:pd.Timestamp(d)]) <= ffill + 1:
                out[s] = float(c.iloc[-1])
    return pd.Series(out, dtype=float)


def live_update(st, prices, nifty, session_date, cands, funds, meta, sector_pe):
    """prices: {sym: OHLC df}; cands: rank() output. Returns st with st['_new_signal'] set when orders are queued."""
    st["_new_signal"] = False
    dates = [d for d in nifty.index if str(d.date()) <= session_date]
    last = st["history"][-1]["date"] if st["history"] else None
    new = [d for d in dates if last is None or str(d.date()) > last]
    if last is None:
        new = new[-1:]
    prev = pd.Timestamp(last) if last else None
    corpactions.adjust(st, corpactions.from_frames(prices)[0], session_date)    # audit A-01
    for d in new:
        R.accrue_and_tax(st, d, prev)
        _execute(st, prices, d)
        row = _close_row({s: prices.get(s) for s in st["pos"]}, d, C.MARK_FFILL_DAYS)
        st["history"].append({"date": str(d.date()), "equity": round(R.equity(st, row), 2), "cash": round(st["cash"], 2),
                              "n": len(st["pos"]), "nifty": round(float(nifty.loc[d, "Close"]), 2)})
        prev = d
    if not new:
        corpactions.set_refs(st, corpactions.from_frames(prices)[1])
        return st
    d = new[-1]
    ds = str(d.date())
    sells = []
    row = _close_row({s: prices.get(s) for s in st["pos"]}, d)
    for s, p in st["pos"].items():                  # thesis checks once per new session
        ind = getattr(meta.get(s), "industry", "")
        brk = exit_check(funds.get(s), ind, sector_pe)
        px = row.get(s)
        if px is not None and px <= p["price"] * (1 - C.LT_STOP):
            sells.append({"symbol": s, "why": f"safety net: {C.LT_STOP:.0%} below purchase price"}); continue
        if brk is None:                             # defect 5: no data is never "thesis intact" (no strike either)
            p["note"] = "UNVERIFIED: fundamentals missing or implausible - thesis cannot be checked"
            continue
        if C.LT_STRIKE_ON_NEW_DATA:                 # audit B-01: one fundamentals snapshot = one strike at most
            t = (funds.get(s) or {}).get("_t")
            seen = st.setdefault("strike_t", {})
            if brk and t is not None and seen.get(s) == t:
                brk_new = False
            else:
                brk_new = True
                seen[s] = t
            st["strikes"][s] = (st["strikes"].get(s, 0) + (1 if brk_new else 0)) if brk else 0
        else:
            st["strikes"][s] = st["strikes"].get(s, 0) + 1 if brk else 0
        p["note"] = "thesis intact" if not brk else "; ".join(brk)
        if st["strikes"][s] >= C.LT_FAIL_SESSIONS:
            tag = "take profit: " if all(b.startswith("very expensive") for b in brk) else "thesis broken: "
            sells.append({"symbol": s, "why": tag + "; ".join(brk)})
    review = st["last_signal"] is None or (d.month in REVIEW_MONTHS and (st["last_signal"] or "")[:7] != ds[:7])
    buys = []
    if review:
        free = C.LT_N - (len(st["pos"]) - len(sells))
        held = set(st["pos"])
        gone = {x["symbol"] for x in sells}
        ind = {}
        for s in held - gone:
            i = getattr(meta.get(s), "industry", "")
            ind[i] = ind.get(i, 0) + 1
        for c in cands:
            if free <= 0:
                break
            if c["symbol"] in held or ind.get(c["industry"], 0) >= MAX_PER_INDUSTRY:
                continue
            ind[c["industry"]] = ind.get(c["industry"], 0) + 1
            buys.append({"symbol": c["symbol"], "why": f"quality {c['score']:.0f}/100 at P/E {c['pe']:.0f}"
                         + (f" vs sector {c['sector_pe']:.0f}" if c.get("sector_pe") else "")})
            free -= 1
        st["last_signal"] = ds
    if sells or buys:
        st["pending"] = {"signal_date": ds, "review": review, "orders": {"sell": sells, "buy": buys}}
        st["_new_signal"] = True
    corpactions.set_refs(st, corpactions.from_frames(prices)[1])
    return st


def summary(st, close_row):
    eq = R.equity(st, close_row)
    h = pd.Series({x["date"]: x["equity"] for x in st["history"]})
    dd = float((h / h.cummax() - 1).min() * 100) if len(h) else 0.0
    n = [x["nifty"] for x in st["history"] if x.get("nifty")]
    return {"capital": st["capital"], "equity": round(eq), "cash": round(st["cash"]),
            "return_pct": round((eq / st["capital"] - 1) * 100, 2),
            "nifty_pct": round((n[-1] / n[0] - 1) * 100, 2) if len(n) > 1 else None,
            "invested_pct": round((eq - st["cash"]) / eq * 100, 1) if eq else 0, "holdings": len(st["pos"]),
            "max_dd": round(dd, 2), "since": st["history"][0]["date"] if st["history"] else None}
