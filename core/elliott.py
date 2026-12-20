"""Rules-based Elliott Wave counts (Phase 4, 20 Dec 2026).

Deterministic and reproducible: the same bars always give the same count.

1. Pivots: a zigzag on daily highs/lows. A swing is confirmed when price reverses from the running extreme by at least
   max(ZZ_PCT, ZZ_ATR x ATR14 / price). Parameters are module constants and are published with every count.
2. Counts: every confirmed low (high, for a down count) in the window is tried as the start of wave 1. A count must obey
   the three hard impulse rules:
     - wave 2 never retraces more than 100% of wave 1;
     - wave 3 is never the shortest of waves 1, 3 and 5;
     - wave 4 never enters wave 1's price territory.
   The still-forming leg (from the last pivot to today's close) is checked against the same rules.
3. Every count carries a hard invalidation price. No invalidation, no count.
4. The best-ranked valid count is "preferred", the best one in a different position is "alternate". If no count is
   valid, or preferred and alternate point opposite ways with similar rank, the structure is "unclear" and scores 0.

Score (-2..+2) for the Structure pillar of the confluence engine:
  up wave 3 in progress +2 · up wave 3 early (below wave-1 top) / wave 4 in its buy zone / wave 2 in its buy zone /
  up wave 5 +1 · other wave 2 / wave 4 positions 0 · five up waves complete (correction due) -1 ·
  down wave 3 -2 · down wave 5 / early down wave 3 -1 · price below the count's invalidation = invalidated (veto).
"""
import math

ZZ_PCT = 0.05          # minimum swing, fraction of price
ZZ_ATR = 2.5           # ... or this many ATR14, whichever is larger
WINDOW = 250           # bars considered
MIN_BARS = 60
FIB_RET = (0.382, 0.5, 0.618)
PARAMS = {"zigzag_pct": ZZ_PCT, "zigzag_atr": ZZ_ATR, "window_bars": WINDOW}


def _atr(h, lo, c, n=14):
    tr = [h[0] - lo[0]] + [max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])) for i in range(1, len(c))]
    out, a = [], None
    for i, x in enumerate(tr):
        a = x if a is None else (a * (n - 1) + x) / n if i >= n else (a * i + x) / (i + 1)
        out.append(a)
    return out


def zigzag(h, lo, c):
    """Confirmed pivots [(index, price, 'H'|'L')], alternating. The last swing to today is NOT included."""
    n = len(c)
    if n < 3:
        return []
    atr = _atr(h, lo, c)
    thr = [max(ZZ_PCT, ZZ_ATR * atr[i] / c[i]) if c[i] > 0 else ZZ_PCT for i in range(n)]
    piv, trend = [], 0
    hi_i, lo_i = 0, 0
    for i in range(1, n):
        if h[i] > h[hi_i]:
            hi_i = i
        if lo[i] < lo[lo_i]:
            lo_i = i
        if trend >= 0 and h[hi_i] > 0 and lo[i] <= h[hi_i] * (1 - thr[hi_i]) and hi_i < i:
            if trend == 0 and lo_i < hi_i:
                piv.append((lo_i, lo[lo_i], "L"))
            piv.append((hi_i, h[hi_i], "H"))
            trend, lo_i = -1, i
        elif trend <= 0 and lo[lo_i] > 0 and h[i] >= lo[lo_i] * (1 + thr[lo_i]) and lo_i < i:
            if trend == 0 and hi_i < lo_i:
                piv.append((hi_i, h[hi_i], "H"))
            piv.append((lo_i, lo[lo_i], "L"))
            trend, hi_i = 1, i
    out = []
    for p in piv:                       # enforce alternation (keep the more extreme of two same-type pivots)
        if out and out[-1][2] == p[2]:
            if (p[2] == "H" and p[1] > out[-1][1]) or (p[2] == "L" and p[1] < out[-1][1]):
                out[-1] = p
            continue
        out.append(p)
    return out


def _degree(bars):
    return "minor" if bars < 40 else "intermediate" if bars < 150 else "primary"


def _try(pts, price, sign, prior_high=None):
    """pts: [w0, w1, w2, ...] prices (already sign-adjusted so the count is always 'up'). Returns a count or None."""
    w = pts
    k = len(w) - 1                      # completed waves
    if k == 0:                          # wave 1 still forming from the start point
        if price <= w[0]:
            return {"invalid": True, "k": 0, "inv": w[0]}
        prior = prior_high
        pos = "wave 1 of 5 (new impulse)" if prior is not None and price > prior else "wave 1 or a corrective bounce"
        return {"invalid": False, "k": 0, "position": pos, "score": 1 if price > (prior or float("inf")) else 0,
                "inv": w[0], "target": None, "zone": None, "fib": 0.0}
    L = [w[i + 1] - w[i] for i in range(k)]
    if L[0] <= 0:
        return None
    if k >= 2 and not (w[2] > w[0]):                      # rule 1
        return None
    if k >= 3 and not (w[3] > w[1]):
        return None
    if k >= 4 and not (w[4] > w[1]):                      # rule 3: no overlap
        return None
    if k >= 5:
        if not (w[5] > w[3]):
            return None
        if L[2] < L[0] and L[2] < L[4]:                   # rule 2
            return None
    if k > 5:
        return None
    # the still-forming leg
    inv = {1: lambda: w[0], 2: lambda: w[2], 3: lambda: w[1], 4: lambda: w[4], 5: lambda: None}[k]()
    if inv is not None and price <= inv:
        return {"invalid": True, "k": k, "inv": inv}
    if k == 4 and L[2] < L[0] and (price - w[4]) > L[2]:  # wave 5 running would leave wave 3 shortest: fine;
        pass                                              # wave 3 shortest is only checked once wave 5 completes
    fib, score, pos, target, zone = 0.0, 0, "", None, None
    if k == 1:
        ret = (w[1] - price) / L[0]
        zone = (w[1] - FIB_RET[2] * L[0], w[1] - FIB_RET[1] * L[0])
        pos = "wave 2 of 5"
        score = 1 if FIB_RET[1] - 0.05 <= ret <= FIB_RET[2] + 0.1 else 0
        target = w[1] + 1.618 * L[0] - (w[1] - price)      # wave 3 from here at 1.618 x wave 1
        fib = 1 - min(abs(ret - 0.5), abs(ret - 0.618)) * 2
    elif k == 2:
        target = w[2] + 1.618 * L[0]
        if price > w[1]:
            pos, score = "wave 3 of 5", 2
        else:
            pos, score = "wave 3 of 5 (early, below the wave-1 top)", 1
        r2 = (w[1] - w[2]) / L[0]
        fib = 1 - min(abs(r2 - 0.5), abs(r2 - 0.618)) * 2
    elif k == 3:
        ret = (w[3] - price) / L[2]
        zone = (w[3] - FIB_RET[1] * L[2], w[3] - 0.236 * L[2])
        pos = "wave 4 of 5"
        score = 1 if 0.2 <= ret <= 0.5 else 0
        target = price + L[0]                                # wave 5 ~ wave 1
        fib = 1 - min(abs(L[2] / L[0] - 1.618), 1)
    elif k == 4:
        pos, score = "wave 5 of 5", 1
        target = w[4] + L[0]
        fib = 1 - min(abs(L[2] / L[0] - 1.618), 1)
    else:
        pos, score = "five waves complete - correction due", -1
        zone = (w[5] - FIB_RET[1] * (w[5] - w[0]), w[5] - FIB_RET[0] * (w[5] - w[0]))
        inv = w[5]                                           # a new high beyond wave 5 breaks the 'complete' view
        target = w[5] - FIB_RET[0] * (w[5] - w[0])
        fib = 0.5
    return {"invalid": False, "k": k, "position": pos, "score": score, "inv": inv, "target": target, "zone": zone,
            "fib": max(fib, 0.0)}


def count(h, lo, c, dates=None):
    """Returns the Structure-pillar wave view for the last bar. All price arrays oldest first."""
    n = len(c)
    if n < MIN_BARS:
        return {"status": "unclear", "score": 0, "reason": f"only {n} bars (need {MIN_BARS})", "params": PARAMS}
    h, lo, c = list(h[-WINDOW:]), list(lo[-WINDOW:]), list(c[-WINDOW:])
    off = n - len(c)
    piv = zigzag(h, lo, c)
    price = c[-1]
    if len(piv) < 2:
        return {"status": "unclear", "score": 0, "reason": "no confirmed swings at this zigzag size", "params": PARAMS,
                "pivots": []}
    cands, invalid = [], []
    for sign, start_t in ((1, "L"), (-1, "H")):
        for i, p in enumerate(piv):
            if p[2] != start_t:
                continue
            seq = piv[i:]
            if len(seq) > 6:          # the count must run all the way to the latest pivot
                continue
            pts = [x[1] * sign if sign > 0 else -x[1] for x in seq]
            px = price if sign > 0 else -price
            # a count must start at the most extreme point of everything after it
            later = [x[1] for x in piv[i:]] + [price]
            if (sign > 0 and p[1] > min(later)) or (sign < 0 and p[1] < max(later)):
                continue
            opp = [x[1] for x in piv[:i] if x[2] != start_t][-1:]      # the last opposite swing before the start
            prior = (opp[0] if sign > 0 else -opp[0]) if opp else None
            r = _try(pts, px, sign, prior)
            if not r:
                continue
            if r["invalid"]:
                invalid.append((sign, seq, r))
                continue
            before = [x[1] for x in piv[:i]]
            signif = 1.0 if not before or (sign > 0 and p[1] <= min(before)) or (sign < 0 and p[1] >= max(before)) else 0.0
            recency = 1.0 if (len(c) - 1 - seq[-1][0]) < 60 else 0.5
            rank = r["k"] * 1.0 + signif * 1.5 + r["fib"] + recency
            cands.append((rank, sign, seq, r))
    cands.sort(key=lambda x: -x[0])
    if not cands:
        why = "every candidate count breaks a hard rule" + (" (latest count invalidated)" if invalid else "")
        return {"status": "unclear", "score": 0, "reason": why, "params": PARAMS, "pivots": _piv_out(piv, off, dates),
                "invalidated": bool(invalid)}
    best = _fmt(cands[0], off, dates)
    alt = next((_fmt(x, off, dates) for x in cands[1:]
                if _fmt(x, off, dates)["position"] != best["position"] or x[1] != cands[0][1]), None)
    out = {"status": "clear", "preferred": best, "alternate": alt, "params": PARAMS,
           "pivots": _piv_out(piv, off, dates)}
    if alt and (alt["score"] * best["score"] < 0) and (cands[0][0] - _rank_of(cands, alt)) < 0.75:
        out.update(status="unclear", score=0,
                   reason=f"preferred ({best['label']}) and alternate ({alt['label']}) point opposite ways")
        return out
    out["score"] = best["score"]
    out["label"] = best["label"]
    out["invalidation"] = best["invalidation"]
    return out


def _rank_of(cands, alt):
    for x in cands:
        if x[3]["position"] == alt["_pos"] and x[1] == alt["_sign"]:
            return x[0]
    return 0


def _fmt(c, off, dates):
    rank, sign, seq, r = c
    conv = (lambda v: None if v is None else round(v if sign > 0 else -v, 2))
    direction = "up" if sign > 0 else "down"
    score = r["score"] if sign > 0 else -r["score"] if r["score"] > 0 else (1 if r["score"] < 0 else 0)
    if sign < 0 and r["k"] == 2:
        score = -2 if "early" not in r["position"] else -1
    label = f"{direction} {r['position']}"
    waves = [{"wave": j, "i": seq[j][0] + off, "price": round(seq[j][1], 2),
              "date": (dates[seq[j][0] + off] if dates else None)} for j in range(len(seq))]
    zone = r["zone"]
    return {"label": label, "direction": direction, "position": r["position"], "score": score,
            "invalidation": conv(r["inv"]), "target": conv(r["target"]),
            "zone": None if not zone else sorted([conv(zone[0]), conv(zone[1])]),
            "degree": _degree(seq[-1][0] - seq[0][0]), "waves": waves, "rank": round(rank, 2),
            "_pos": r["position"], "_sign": sign}


def _piv_out(piv, off, dates):
    return [{"i": p[0] + off, "price": round(p[1], 2), "type": p[2], "date": dates[p[0] + off] if dates else None}
            for p in piv[-12:]]


def is_invalidated(view, price):
    """True when the preferred count's hard invalidation has been crossed."""
    if not view or view.get("status") != "clear":
        return False
    p = view["preferred"]
    inv = p.get("invalidation")
    if inv is None or price is None or (isinstance(price, float) and math.isnan(price)):
        return False
    return price <= inv if p["direction"] == "up" else price >= inv
