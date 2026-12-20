"""Confluence engine: ONE verdict per stock (Phases 1 + 3, 20 Dec 2026).

Replaces the old BAND (momentum score only) and SIGNAL (gate + trend only) pair, which could disagree on the same row
(SUNPHARMA: BAND = BUY while SIGNAL = fails gate, RSI 78).

Five independent pillars, each -2..+2 with a one-line reason:
  1 Quality    gate result, ROE, cash conversion, leverage, growth sanity (+ Ticker Analyst's 10 questions when present)
  2 Valuation  sector-appropriate fair value (core.valuation.fair_value) vs price, and the street gap
  3 Trend      price vs 50/150/200-DMA, RS rating, ADX. RSI / MACD / volume are ONE momentum family = one vote.
               Extension is a timing penalty, never extra bullishness.
  4 Structure  rules-based Elliott count (core.elliott) + Darvas box position
  5 Catalyst   results trend, analyst stance, breakout volume

Caps beat averages (applied in this order, every applied cap is listed in `caps`):
  data not usable            -> INSUFFICIENT DATA (no plan)
  quality fails the gate     -> AVOID (no plan)
  any other pillar at -2     -> at best WATCH
  wave count invalidated     -> at best WATCH
  RSI > 75 or > 25% above 50-DMA -> EXTENDED-WAIT (if it would otherwise be WATCH or better and positive)
  news red flag (AI-read)    -> at best WATCH (the AI can hold a call back; it never creates one or a number)
  stale session              -> no BUY / ACCUMULATE (shown as WATCH with the reason)
BUY needs >= 3 pillars positive, none at -2, Quality and Trend positive and a timing trigger (breakout on volume today,
or a constructive wave position). Numbers are computed here; the AI layer may only explain them.
"""
import math

from core import elliott, valuation

VERDICTS = ("BUY", "ACCUMULATE", "CORE-HOLD", "WATCH", "EXTENDED-WAIT", "AVOID", "INSUFFICIENT DATA")
RANK = {v: i for i, v in enumerate(VERDICTS)}           # lower = more bullish
PILLARS = ("quality", "valuation", "trend", "structure", "catalyst")
EXT_RSI, EXT_PCT, WARM_RSI = 75.0, 25.0, 70.0
MIN_COVERAGE = 60
CAPITAL, RISK_PCT, MAX_POS_PCT, MAX_STOP = 500000, 0.01, 0.15, 0.08


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _bool(x):
    """The published rows carried 'extended': "False" (a string, truthy in JS). Accept both."""
    if isinstance(x, str):
        return x.strip().lower() == "true"
    return bool(x)


def _clamp(x, lo=-2, hi=2):
    return int(max(lo, min(hi, round(x))))


# ------------------------------------------------------------------ pillars
def quality(row, ta=None):
    gs, fails, f = row.get("gate_status"), row.get("gate_fails") or [], row.get("f") or {}
    if gs == "fail":
        return -2, "fails gate: " + "; ".join(x for x in fails if not x.startswith("insufficient"))[:120]
    if gs != "pass":
        return 0, "gate not decidable: " + ("; ".join(fails)[:120] or "no fundamentals")
    s, bits = 1, ["gate ✓"]
    roe, de, fcf, npm = _num(f.get("roe")), _num(f.get("de")), _num(f.get("fcf")), _num(f.get("npm"))
    if roe is not None and roe >= 0.20 and (de is None or de < 50) and (fcf is None or fcf > 0):
        s, bits = 2, bits + [f"ROE {roe:.0%}"]
    if fcf is not None and fcf < 0 and (npm or 0) > 0:
        s -= 1
        bits.append("negative free cash flow despite profit")
    if row.get("unverified"):
        s = min(s, 1)
        bits.append(f"{len(row['unverified'])} input(s) unverified")
    if ta and ta.get("answered"):
        ratio = ta["passed"] / ta["answered"]
        s += 1 if ratio >= 0.7 else -1 if ratio <= 0.4 else 0
        bits.append(f"TA {ta['passed']}/{ta['answered']} questions pass")
    return _clamp(s), " · ".join(bits)


def trend(row):
    t, m = row.get("t") or {}, row.get("m") or {}
    c, s50, s150, s200 = (_num(t.get(k)) for k in ("close", "s50", "s150", "s200"))
    rs, adx, rsi = _num(t.get("rs")), _num(m.get("adx")), _num(m.get("rsi"))
    if None in (c, s50, s200):
        return 0, "trend not measurable (short history)"
    if c < s50 < s200:
        s, why = -2, "below falling 50/200-DMA stack"
    elif c < s200:
        s, why = -1, "below the 200-DMA"
    elif _bool(t.get("trend_ok")):
        s, why = 1, "price > 50 > 150 > 200-DMA"
        if (rs or 0) >= 80 and (adx or 0) >= 20:
            s, why = 2, f"stacked uptrend, RS {rs:.0f}, ADX {adx:.0f}"
    else:
        s, why = 0, "above the 200-DMA, trend not stacked"
    # momentum family (RSI/MACD/volume) = one vote, only to confirm or dent the trend reading
    if rsi is not None:
        if s > 0 and rsi < 45:
            s, why = s - 1, why + f"; RSI {rsi:.0f} lagging"
        if WARM_RSI <= rsi <= EXT_RSI:
            s, why = s - 1, why + f"; RSI {rsi:.0f} warm (timing penalty)"
    return _clamp(s), why


def darvas(h, lo, c, look=20, skip=3):
    """Simple Darvas box from the bars before the last `skip`: top/bottom and where today's close sits."""
    if len(c) < look + skip + 1:
        return None
    top, bot = max(h[-(look + skip):-skip]), min(lo[-(look + skip):-skip])
    px = c[-1]
    pos = "above box" if px > top else "below box" if px < bot else ("upper half" if px >= (top + bot) / 2 else "lower half")
    return {"top": round(top, 2), "bottom": round(bot, 2), "position": pos}


def structure(wave, box):
    adj = {"above box": 1, "below box": -1}.get((box or {}).get("position"), 0)
    btxt = f"Darvas {box['position']}" if box else "no Darvas box"
    if not wave or wave.get("status") != "clear":
        why = "Wave unclear" + (f" ({wave.get('reason')})" if wave and wave.get("reason") else "")
        return _clamp(adj, -1, 1), f"{why}; {btxt}"
    s = wave["score"] + (adj if abs(wave["score"]) < 2 else 0)
    return _clamp(s), f"Wave {wave['label']} (invalid {'<' if wave['preferred']['direction'] == 'up' else '>'} " \
                      f"{wave['invalidation']}); {btxt}"


def catalyst(row):
    f, t = row.get("f") or {}, row.get("t") or {}
    s, bits = 0, []
    eg, rg = _num(f.get("eps_g")), _num(f.get("rev_g"))
    if eg is not None:
        if eg > 0.15:
            s, bits = s + 1, bits + [f"profit {eg:+.0%}"]
        elif eg < -0.10:
            s, bits = s - 1, bits + [f"profit {eg:+.0%}"]
    elif rg is not None:
        if rg > 0.15:
            s, bits = s + 1, bits + [f"revenue {rg:+.0%}"]
        elif rg < -0.05:
            s, bits = s - 1, bits + [f"revenue {rg:+.0%}"]
    rating = (f.get("rating") or "").lower()
    if rating in ("strong_buy",) and (f.get("analysts") or 0) >= 5:
        s, bits = s + 1, bits + ["street strong buy"]
    elif rating in ("sell", "underperform", "strong_sell"):
        s, bits = s - 1, bits + [f"street {rating}"]
    if _bool(t.get("breakout")) and (_num(t.get("vol_x")) or 0) >= 1.5:
        s, bits = s + 1, bits + [f"breakout on {t['vol_x']:.1f}x volume"]
    return _clamp(s), " · ".join(bits) or "no fresh catalyst"


# ------------------------------------------------------------------ data usability
def data_problem(row, scored):
    dq = (row.get("dq") or {})
    if dq.get("status") and dq["status"] != "ok":
        return f"price data {dq['status']}" + (f": {dq.get('note')}" if dq.get("note") else "")
    if row.get("gate_status") == "insufficient":
        return "fundamentals insufficient: " + "; ".join(row.get("gate_fails") or ["no fundamentals"])[:140]
    if (row.get("coverage") or 0) < MIN_COVERAGE and row.get("gate_status") != "fail":
        return f"only {row.get('coverage') or 0}% of the gate's fundamentals are available"
    if not scored:
        return "no momentum score: " + (row.get("unscored_reason") or "not eligible for the momentum engine")
    return None


# ------------------------------------------------------------------ plan
def plan(verdict, row, wave, box):
    t = row.get("t") or {}
    c, s50, s200, atr = (_num(t.get(k)) for k in ("close", "s50", "s200", "atr"))
    if verdict in ("AVOID", "INSUFFICIENT DATA") or not c or not atr:
        return None
    pref = (wave or {}).get("preferred") if (wave or {}).get("status") == "clear" else None
    up_inv = pref["invalidation"] if pref and pref["direction"] == "up" and pref.get("invalidation") else None
    if verdict == "BUY":
        entry, kind = c, "buy at the next open (limit 1% above close)"
    elif verdict == "EXTENDED-WAIT":
        entry, kind = max((s50 or c) * 1.02, c - 2 * atr), "wait for a pullback to this level"
    elif verdict == "WATCH":
        trig = (box or {}).get("top")
        entry = trig * 1.005 if trig and trig > c else c + atr
        kind = "buy only on a daily close above this trigger"
    else:                                                 # ACCUMULATE / CORE-HOLD: scale in near support
        entry, kind = max(min(c, (s50 or c) * 1.03), c - atr), "accumulate in tranches at or below this level"
    stop = max((s50 or 0) * 0.99, entry - 2 * atr, entry * (1 - MAX_STOP))
    if up_inv and entry * (1 - MAX_STOP) <= up_inv < entry:
        stop = max(stop, up_inv * 0.995) if up_inv * 0.995 < entry * 0.97 else stop
    stop = min(stop, entry * 0.97)
    r = entry - stop
    t1 = entry + 2 * r
    tgt = pref["target"] if pref and pref["direction"] == "up" and pref.get("target") else None
    t2 = tgt if tgt and tgt > t1 * 1.02 else entry + 3 * r
    qty = math.floor(min(CAPITAL * RISK_PCT / r, CAPITAL * MAX_POS_PCT / entry)) if r > 0 else 0
    inv = up_inv if up_inv and up_inv < entry else (round(s200, 2) if s200 and s200 < entry else round(stop, 2))
    return {"entry": round(entry, 2), "entry_type": kind, "stop": round(stop, 2), "target1": round(t1, 2),
            "target2": round(t2, 2), "target2_basis": "Elliott projection" if t2 == tgt else "3R",
            "risk_pct": round(r / entry * 100, 1), "size_hint_qty": qty, "size_hint_value": round(qty * entry),
            "size_basis": f"1% of Rs {CAPITAL:,} at risk, max {MAX_POS_PCT:.0%} per stock",
            "invalidation": round(inv, 2),
            "invalidation_basis": "wave count" if inv == up_inv else "200-DMA" if s200 and inv == round(s200, 2) else "stop"}


# ------------------------------------------------------------------ verdict
def evaluate(row, ohlc=None, ctx=None):
    """row: a published stock row (keys f, t, m, gate_status, gate_fails, coverage, unverified, dq, industry, name).
    ohlc: dict with lists h, l, c (oldest first) and optional dates. ctx: block_buy, session_date, sector_pe,
    sector_npm, fund_age_days, ta (Ticker Analyst answers for this symbol)."""
    ctx = ctx or {}
    t, m, f = row.get("t") or {}, row.get("m") or {}, row.get("f") or {}
    price = _num(t.get("close"))
    wave = box = None
    if ohlc and ohlc.get("c"):
        wave = elliott.count(ohlc["h"], ohlc["l"], ohlc["c"], ohlc.get("dates"))
        box = darvas(ohlc["h"], ohlc["l"], ohlc["c"])
    val = valuation.fair_value(_val_inputs(row, ctx))
    p = {}
    p["quality"] = quality(row, ctx.get("ta"))
    p["valuation"] = valuation.pillar_score(val, price)
    p["trend"] = trend(row)
    p["structure"] = structure(wave, box)
    p["catalyst"] = catalyst(row)
    scores = {k: v[0] for k, v in p.items()}
    pos = sum(1 for v in scores.values() if v > 0)
    total = sum(scores.values())
    caps = []
    rsi, ext = _num(m.get("rsi")), _num(t.get("ext50"))
    extended = (rsi is not None and rsi > EXT_RSI) or (ext is not None and ext > EXT_PCT)
    trigger = (_bool(t.get("breakout")) and (_num(t.get("vol_x")) or 0) >= 1.5) or scores["structure"] >= 1
    # base verdict from the pillars
    if pos >= 3 and min(scores.values()) > -2 and scores["quality"] >= 1 and scores["trend"] >= 1:
        v = "BUY" if trigger else "ACCUMULATE"
    elif pos >= 2 and scores["quality"] >= 1 and scores["valuation"] >= 1 and scores["trend"] >= 0:
        v = "ACCUMULATE"
    elif scores["quality"] >= 1 and scores["trend"] >= 0 and price and _num(t.get("s200")) and price > t["s200"]:
        v = "CORE-HOLD"
    elif total >= 0:
        v = "WATCH"
    else:
        v = "AVOID"
    # caps, strongest first
    problem = data_problem(row, bool(m))
    if problem and row.get("gate_status") != "fail":
        v = "INSUFFICIENT DATA"
        caps.append(problem)
    elif scores["quality"] <= -2:
        v = "AVOID"
        caps.append("quality veto: " + p["quality"][1])
        if problem:
            caps.append(problem)
    else:
        neg2 = [k for k in PILLARS if k != "quality" and scores[k] <= -2]
        if neg2 and RANK[v] < RANK["WATCH"]:
            v = "WATCH"
            caps.append("veto: " + ", ".join(f"{k} at -2" for k in neg2))
        if wave and (wave.get("invalidated") or elliott.is_invalidated(wave, price)) and RANK[v] < RANK["WATCH"]:
            v = "WATCH"
            caps.append("wave count invalidated")
        if extended and v in ("BUY", "ACCUMULATE", "CORE-HOLD", "WATCH") and total > 0:
            v = "EXTENDED-WAIT"
            caps.append(f"extended: RSI {rsi:.0f}, {ext:.0f}% above 50-DMA" if rsi is not None and ext is not None
                        else "extended")
        ai = row.get("ai") or {}
        if ai.get("red_flag") and RANK[v] < RANK["WATCH"]:   # a news red flag can only hold a call back, never add one
            v = "WATCH"
            caps.append("news red flag (AI-read, verify): " + str(ai.get("flag_reason") or "")[:100])
        if ctx.get("block_buy") and v in ("BUY", "ACCUMULATE"):
            v = "WATCH"
            caps.append("stale session: BUY/ACCUMULATE blocked until prices are from the latest session")
    pl = plan(v, row, wave, box)
    reason = _reason_line(row, scores, wave, val, price)
    return {"verdict": v, "price": price, "pillars": {k: {"score": p[k][0], "why": p[k][1]} for k in PILLARS},
            "dots": [scores[k] for k in PILLARS], "positive": pos, "total": total, "caps": caps, "plan": pl,
            "reason": reason, "wave": _wave_compact(wave), "darvas": box, "valuation": _val_compact(val)}


def _reason_line(row, s, wave, val, price):
    bits = ["Gate ✓" if row.get("gate_status") == "pass" else "Gate ✗" if row.get("gate_status") == "fail" else "Gate ?"]
    rsi = _num((row.get("m") or {}).get("rsi"))
    if rsi is not None:
        bits.append(f"RSI {rsi:.0f}")
    if wave and wave.get("status") == "clear":
        bits.append("Wave " + wave["label"].replace("up ", "").replace(" of 5", "/5").split(" (")[0])
    else:
        bits.append("Wave unclear")
    if val.get("upside_base_pct") is not None:
        bits.append(f"Value {val['upside_base_pct']:+.0f}%")
    return " · ".join(bits)


def _wave_compact(w):
    if not w:
        return None
    out = {k: w.get(k) for k in ("status", "score", "label", "invalidation", "reason")}
    if w.get("status") == "clear" or w.get("preferred"):
        pr = w.get("preferred") or {}
        out["preferred"] = {k: pr.get(k) for k in ("label", "direction", "invalidation", "target", "zone", "degree",
                                                    "waves")}
        al = w.get("alternate")
        out["alternate"] = {k: al.get(k) for k in ("label", "invalidation", "degree")} if al else None
    out["pivots"] = w.get("pivots")
    out["params"] = w.get("params")
    return out


def _val_compact(v):
    return {k: v.get(k) for k in ("method", "method_label", "meaningful", "fair", "reason", "inputs",
                                  "upside_base_pct", "street", "unverified", "flags") if v.get(k) is not None}


def _val_inputs(row, ctx):
    f, t = row.get("f") or {}, row.get("t") or {}
    px = _num(t.get("close"))
    fpe = _num(f.get("fpe"))
    ind = row.get("industry") or ""
    return {"price": px, "sector": f.get("sector") or ind, "industry": f.get("yf_industry") or ind,
            "name": row.get("name"), "bvps": _num(f.get("bv")), "roe": _num(f.get("roe")), "beta": _num(f.get("beta")),
            "eps": _num(f.get("eps")), "fwd_eps": (px / fpe) if px and fpe and fpe > 0 else None,
            "eps_growth": _num(f.get("eps_g")), "rev_growth": _num(f.get("rev_g")),
            "npm": _num(f.get("npm")), "sector_pe": (ctx.get("sector_pe") or {}).get(ind) or _num(f.get("sector_pe")),
            "sector_npm": (ctx.get("sector_npm") or {}).get(ind),
            "street": {"mean": _num(f.get("target")), "lo": _num(f.get("target_lo")), "hi": _num(f.get("target_hi")),
                       "n": f.get("analysts")},
            "fund_age_days": ctx.get("fund_age_days"), **(ctx.get("val_extra") or {})}


def actionable(v):
    return v in ("BUY", "ACCUMULATE", "CORE-HOLD")
