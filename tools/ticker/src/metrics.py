"""Hard-number answers for questions 4-10, the ₹100 cost breakdown, DCF and snowflake.

Every function returns plain dicts. Missing data -> value None + a flag string, never a guess.
"""
from __future__ import annotations

from statistics import median

from . import config


# ---------- helpers ----------
def _valid(xs):
    return [x for x in xs if x is not None]


def _last(xs):
    v = _valid(xs)
    return v[-1] if v else None


def cagr(first, last, years):
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1 / years) - 1


def _pairs(years, xs):
    return [(y, x) for y, x in zip(years, xs) if x is not None]


def growth_record(years, xs):
    """CAGR + how many year-on-year steps were up."""
    p = _pairs(years, xs)
    if len(p) < 2:
        return {"cagr": None, "up_years": 0, "steps": 0, "series": p}
    ups = sum(1 for a, b in zip(p, p[1:]) if b[1] > a[1])
    return {"cagr": cagr(p[0][1], p[-1][1], p[-1][0] - p[0][0]),
            "up_years": ups, "steps": len(p) - 1, "series": p}


def pct(x, d=1):
    return None if x is None else round(x * 100, d)


def cr(x):
    """Rupees -> ₹ crore."""
    return None if x is None else round(x / 1e7, 1)


# ---------- Q4 growth ----------
def q4_growth(fin):
    rev = growth_record(fin["years"], fin["revenue"])
    eps = growth_record(fin["years"], fin["eps"])
    flags = []
    if rev["steps"] < 4:
        flags.append(f"Only {rev['steps'] + 1} years of statements available (Yahoo gives ~4); 5-year view not verifiable")
    consistent = rev["steps"] and rev["up_years"] == rev["steps"] and eps["up_years"] >= eps["steps"] - 1
    return {"revenue_cagr": pct(rev["cagr"]), "eps_cagr": pct(eps["cagr"]),
            "revenue_up_years": f"{rev['up_years']}/{rev['steps']}",
            "eps_up_years": f"{eps['up_years']}/{eps['steps']}",
            "consistent": bool(consistent), "flags": flags,
            "revenue_series_cr": [(y, cr(v)) for y, v in rev["series"]],
            "eps_series": eps["series"]}


# ---------- Q5 ROIC vs WACC ----------
def wacc(info, fin):
    beta = info.get("beta") or 1.0
    ke = config.RISK_FREE + beta * config.EQUITY_RISK_PREMIUM
    debt, interest = _last(fin["total_debt"]) or 0, _last(fin["interest"])
    kd = (abs(interest) / debt) if (interest and debt) else config.RISK_FREE + 0.02
    kd = min(max(kd, 0.06), 0.16)
    e = info.get("market_cap") or _last(fin["equity"]) or 0
    v = e + debt
    if v <= 0:
        return None
    return e / v * ke + debt / v * kd * (1 - config.TAX_RATE)


def roic_series(fin):
    out = []
    for i, y in enumerate(fin["years"]):
        ebit, eq = fin["ebit"][i], fin["equity"][i]
        debt, cash = fin["total_debt"][i] or 0, fin["cash"][i] or 0
        if ebit is None or eq is None:
            continue
        tax_rate = config.TAX_RATE
        if fin["tax"][i] and fin["pretax"][i] and fin["pretax"][i] > 0:
            tax_rate = min(max(fin["tax"][i] / fin["pretax"][i], 0), 0.4)
        invested = eq + debt - cash
        if invested <= 0:
            continue
        out.append((y, ebit * (1 - tax_rate) / invested))
    return out


def q5_roic(info, fin):
    sector = f"{info.get('sector') or ''} {info.get('industry') or ''}".lower()
    financial = any(k in sector for k in ("financial", "bank", "nbfc", "insurance", "capital markets"))
    if financial:
        equity, net_income = _last(fin["equity"]), _last(fin["net_income"])
        roe = net_income / equity if (net_income is not None and equity and equity > 0) else None
        return {"roic": None, "wacc": None, "spread": None, "beats": None, "roe": pct(roe),
                "roic_series": [], "assumption": "ROIC/WACC is not comparable for banks, NBFCs, insurers or capital-market firms.",
                "flags": ["Use ROE as context; separately assess asset quality, capital adequacy, NIM, credit cost and leverage."] +
                         ([] if roe is not None else ["ROE not computable from available statements"])}
    s, w = roic_series(fin), wacc(info, fin)
    r = s[-1][1] if s else None
    return {"roic": pct(r), "wacc": pct(w), "spread": pct(r - w) if (r is not None and w) else None,
            "beats": (r is not None and w is not None and r > w), "roe": None,
            "roic_series": [(y, pct(v)) for y, v in s],
            "assumption": f"WACC = CAPM (Rf {config.RISK_FREE:.1%}, ERP {config.EQUITY_RISK_PREMIUM:.1%}, beta {info.get('beta') or 1.0})",
            "flags": [] if s else ["ROIC not computable (missing EBIT/equity)"]}


# ---------- Q6 balance sheet ----------
def q6_balance(fin):
    debt, cash, ebitda = _last(fin["total_debt"]), _last(fin["cash"]), _last(fin["ebitda"])
    nd = None if debt is None or cash is None else debt - cash
    lev = nd / ebitda if (nd is not None and ebitda and ebitda > 0) else None
    ebit, interest = _last(fin["ebit"]), _last(fin["interest"])
    cover = ebit / abs(interest) if (ebit and interest) else None
    verdict = None
    if lev is not None:
        verdict = "net cash" if lev < 0 else "safe" if lev < 1.5 else "watch" if lev < 3 else "stretched"
    return {"net_debt_cr": cr(nd), "cash_cr": cr(cash), "debt_cr": cr(debt),
            "net_debt_ebitda": None if lev is None else round(lev, 2),
            "interest_cover": None if cover is None else round(cover, 1), "verdict": verdict,
            "flags": [] if lev is not None else ["Net Debt/EBITDA not computable from available data"]}


# ---------- Q7 cash conversion ----------
def fcf_series(fin):
    out = []
    for i, y in enumerate(fin["years"]):
        cfo, capex = fin["cfo"][i], fin["capex"][i]
        if cfo is None or capex is None:
            continue
        out.append((y, cfo - abs(capex)))
    return out


def q7_cash(fin):
    fcf = dict(fcf_series(fin))
    ni = dict(_pairs(fin["years"], fin["net_income"]))
    common = [y for y in fcf if y in ni]
    tot_fcf, tot_ni = sum(fcf[y] for y in common), sum(ni[y] for y in common)
    conv = tot_fcf / tot_ni if tot_ni > 0 else None
    return {"fcf_conversion": pct(conv, 0), "years": len(common),
            "fcf_cr": [(y, cr(fcf[y])) for y in common], "net_income_cr": [(y, cr(ni[y])) for y in common],
            "verdict": None if conv is None else "strong" if conv >= 0.9 else "ok" if conv >= 0.6 else "weak",
            "flags": [] if common else ["Cash-flow statement missing"]}


# ---------- Q8 insiders ----------
def q8_insiders(info, red_flags=None):
    promoter = info.get("promoter_pct")
    yahoo_insiders = info.get("yahoo_insiders_pct")
    flags = ["Promoter shareholding not verified from an NSE shareholding-pattern source"]
    if yahoo_insiders is not None:
        flags.append("Yahoo insider ownership is not a substitute for Indian promoter shareholding")
    pledge = (red_flags or {}).get("pledge_pct")
    if pledge is None:
        flags.append("Promoter pledge not verified")
    return {"insider_pct": pct(promoter), "institution_pct": pct(info.get("institutions_pct")),
            "pledge_pct": pledge, "aligned": None, "flags": flags}


# ---------- Q9 capital allocation ----------
def q9_allocation(fin):
    keys = ["capex", "dividends", "buybacks", "acquisitions", "debt_repaid"]
    totals = {k: sum(abs(x) for x in _valid(fin[k])) for k in keys}
    cfo = sum(_valid(fin["cfo"]))
    split = {k: (pct(v / cfo, 0) if cfo > 0 else None) for k, v in totals.items()}
    return {"cfo_total_cr": cr(cfo), "uses_cr": {k: cr(v) for k, v in totals.items()},
            "uses_pct_of_cfo": split, "years": len(_valid(fin["cfo"])),
            "flags": [] if cfo else ["Cash-flow uses not available"]}


# ---------- Q10 valuation ----------
def q10_valuation(info, fin):
    hist_pe = []
    for y, eps, px in zip(fin["years"], fin["eps"], fin["year_end_price"]):
        if eps and eps > 0 and px:
            hist_pe.append((y, round(px / eps, 1)))
    pe = info.get("pe")
    med = median([v for _, v in hist_pe]) if hist_pe else None
    mcap = info.get("market_cap")
    nd = (_last(fin["total_debt"]) or 0) - (_last(fin["cash"]) or 0)
    fcf = fcf_series(fin)
    ev_fcf = (mcap + nd) / fcf[-1][1] if (mcap and fcf and fcf[-1][1] > 0) else None
    if ev_fcf is not None and ev_fcf > 300:   # FCF near zero -> ratio is meaningless
        ev_fcf = None
    hist_evfcf = []
    for (y, f) in fcf:
        i = fin["years"].index(y)
        px, sh = fin["year_end_price"][i], fin["shares"][i]
        d, c = fin["total_debt"][i] or 0, fin["cash"][i] or 0
        if px and sh and f > 0 and (px * sh + d - c) / f <= 300:
            hist_evfcf.append((y, round((px * sh + d - c) / f, 1)))
    med_ev = median([v for _, v in hist_evfcf]) if hist_evfcf else None
    verdict = None
    if pe and med:
        verdict = "cheap vs history" if pe < med * 0.85 else "rich vs history" if pe > med * 1.15 else "in line with history"
    return {"pe": None if pe is None else round(pe, 1), "pe_hist_median": med, "pe_history": hist_pe,
            "ev_fcf": None if ev_fcf is None else round(ev_fcf, 1), "ev_fcf_hist_median": med_ev,
            "ev_fcf_history": hist_evfcf, "verdict": verdict,
            "flags": ([] if hist_pe else ["Historical P/E not computable"]) +
                     ([] if ev_fcf else ["EV/FCF n/a (free cash flow negative, near zero or missing)"])}


# ---------- "Of every ₹100 of sales" ----------
def cost_per_100(fin):
    """Simple: where each ₹100 of revenue goes, latest year. Works for every non-financial company."""
    i = len(fin["years"]) - 1
    rev = fin["revenue"][i] if i >= 0 else None
    if not rev:
        return {"items": [], "flags": ["Revenue missing"]}
    g = lambda k: abs(fin[k][i]) if fin[k][i] is not None else None
    cogs, sga, dna, interest, tax, ni = g("cogs"), g("sga"), g("dna"), g("interest"), g("tax"), fin["net_income"][i]
    ebit = fin["ebit"][i]
    items = []
    if cogs is not None:
        items.append(("Raw material / direct cost", cogs))
    if ebit is not None and cogs is not None:
        other_op = rev - cogs - ebit - (dna or 0)
        items.append(("Staff + other running costs", max(other_op, 0)))
    elif sga is not None:
        items.append(("Selling, staff & admin", sga))
    if dna is not None:
        items.append(("Wear & tear (depreciation)", dna))
    if interest is not None:
        items.append(("Interest to lenders", interest))
    if tax is not None:
        items.append(("Tax", tax))
    if ni is not None:
        items.append(("Profit kept for owners", ni))
    out = [{"label": k, "per_100": round(v / rev * 100, 1)} for k, v in items]
    s = sum(x["per_100"] for x in out)
    flags = [] if abs(s - 100) < 6 else [f"Breakdown adds to ₹{s:.0f}, not ₹100 (other income/one-offs)"]
    return {"year": fin["years"][i], "items": out, "flags": flags}


# ---------- DCF fair value range ----------
def dcf(info, fin, growth=None):
    fcf = [f for _, f in fcf_series(fin)]
    shares = info.get("shares_out") or _last(fin["shares"])
    w = wacc(info, fin)
    if not fcf or not shares or not w:
        return {"flags": ["DCF not computable (FCF/shares/WACC missing)"]}
    base_fcf = sum(fcf[-3:]) / len(fcf[-3:])  # smooth lumpy capex
    if base_fcf <= 0:
        return {"flags": ["Average FCF negative — DCF not meaningful"]}
    growth_source, growth_assumption = "historical revenue CAGR, capped to 3%-25%", None
    if growth is None:
        historical = growth_record(fin["years"], fin["revenue"])["cagr"]
        if historical is None:
            growth, growth_source = 0.08, "fallback assumption"
            growth_assumption = "Historical revenue CAGR unavailable; 8% growth is a model assumption."
        else:
            growth = min(max(historical, 0.03), 0.25)
            if growth != historical:
                growth_assumption = "Historical CAGR capped to the model's 3%-25% range."
    nd = (_last(fin["total_debt"]) or 0) - (_last(fin["cash"]) or 0)
    disc = max(w, config.TERMINAL_GROWTH + 0.03)

    def value(gr, r):
        f, pv = base_fcf, 0
        for yr in range(1, 11):
            g_yr = gr - (gr - config.TERMINAL_GROWTH) * (yr - 1) / 9  # fade to terminal
            f *= 1 + g_yr
            pv += f / (1 + r) ** yr
        tv = f * (1 + config.TERMINAL_GROWTH) / (r - config.TERMINAL_GROWTH)
        pv += tv / (1 + r) ** 10
        return (pv - nd) / shares

    out = {"bear": value(growth * 0.6, disc + 0.01), "base": value(growth, disc),
           "bull": value(growth * 1.3, disc - 0.005)}
    out = {k: round(v, 0) for k, v in out.items()}
    px = info.get("price")
    out.update({"growth_used": pct(growth), "growth_source": growth_source, "discount_rate": pct(disc), "price": px,
                "upside_base": pct(out["base"] / px - 1) if px else None,
                "flags": ["DCF is a range, not a target; sensitive to growth & discount rate"] +
                         ([growth_assumption] if growth_assumption else [])})
    return out


# ---------- Snowflake (0-6 each, Simply Wall St style) ----------
def snowflake(q):
    def clamp(x):
        return max(0, min(6, round(x)))

    v = q["q10"]
    value = 3
    if v.get("verdict") == "cheap vs history":
        value += 2
    elif v.get("verdict") == "rich vs history":
        value -= 2
    up = (q.get("dcf") or {}).get("upside_base")
    if up is not None:
        value += 1 if up > 15 else -1 if up < -15 else 0
    g = q["q4"]
    future = 3 + (1 if (g["revenue_cagr"] or 0) > 12 else 0) + (1 if (g["eps_cagr"] or 0) > 15 else 0) \
        - (1 if (g["revenue_cagr"] or 0) < 5 else 0)
    past = 2 + (2 if g["consistent"] else 0) + (1 if q["q5"]["beats"] else 0) + \
        (1 if (q["q7"]["fcf_conversion"] or 0) >= 80 else 0)
    b = q["q6"]
    health = {"net cash": 6, "safe": 5, "watch": 3, "stretched": 1}.get(b["verdict"], 3)
    if b["interest_cover"] is not None and b["interest_cover"] < 3:
        health -= 1
    dy = q.get("dividend_yield") or 0       # fraction
    dividend = clamp(dy * 100 * 2)          # 3% yield -> 6
    return {"value": clamp(value), "future": clamp(future), "past": clamp(past),
            "health": clamp(health), "dividend": dividend}


# ---------- Phase 2 (20 Dec 2026): sector-appropriate fair value (replaces the one-size FCF DCF) ----------
def fair_value(info, fin, q10=None):
    """Routes banks/NBFCs to P/B-ROE, AMCs/brokers to P/E vs history, pharma/FMCG/IT/telecom/defence to P/E bands,
    cyclicals to mid-cycle earnings, the rest to a capped FCF DCF. HDFC Bank showed Rs 3,026 vs Rs 876 from a DCF."""
    from src import valuation as V
    shares = info.get("shares_out") or _last(fin["shares"])
    bvps = (_last(fin["equity"]) / shares) if _last(fin["equity"]) and shares else None
    roe_hist = [ni / e for ni, e in zip(fin["net_income"], fin["equity"]) if ni is not None and e and e > 0]
    fcf = [f for _, f in fcf_series(fin)]
    nd = (_last(fin["total_debt"]) or 0) - (_last(fin["cash"]) or 0)
    px, fpe = info.get("price"), info.get("forward_pe")
    out = V.fair_value({
        "price": px, "sector": info.get("sector"), "industry": info.get("industry"), "name": info.get("name"),
        "bvps": bvps, "roe_hist": roe_hist, "roe": roe_hist[-1] if roe_hist else None, "beta": info.get("beta"),
        "eps": _last(fin["eps"]), "fwd_eps": (px / fpe) if px and fpe and fpe > 0 else None,
        "eps_hist": [e for e in fin["eps"] if e is not None], "fcf_hist": fcf, "shares": shares, "net_debt": nd,
        "rev_cagr": growth_record(fin["years"], fin["revenue"])["cagr"],
        "rev_growth": growth_record(fin["years"], fin["revenue"])["cagr"],
        "eps_growth": growth_record(fin["years"], fin["eps"])["cagr"],
        "pe_hist_median": (q10 or {}).get("pe_hist_median"),
        "street": {"mean": info.get("target_mean"), "lo": info.get("target_low"), "hi": info.get("target_high"),
                   "n": info.get("analysts")}})
    f = out.get("fair") or {}
    # keep the keys the page and Telegram digest already read (bear/base/bull/upside_base/flags)
    if out.get("meaningful"):
        out.update({"bear": f["bear"], "base": f["base"], "bull": f["bull"], "upside_base": out.get("upside_base_pct")})
    out.update({"price": px,
                "flags": ([f"Not meaningful: {out['reason']}"] if not out.get("meaningful") else []) +
                         [f"UNVERIFIED: {u}" for u in out.get("unverified", [])] + list(out.get("flags") or [])})
    return out


# ---------- deterministic pass/fail for the numeric questions (feeds Wave's Quality pillar) ----------
def checks(q, info):
    """q4-q10 pass/fail from the numbers only. None = not answerable (not counted). q1-q3 are qualitative."""
    fin_co = any(k in f"{info.get('sector') or ''} {info.get('industry') or ''}".lower()
                 for k in ("bank", "financ", "nbfc", "insurance", "capital markets"))
    g, r, b, c, a, v = q["q4"], q["q5"], q["q6"], q["q7"], q["q8"], q["q10"]
    res = {
        "q4": None if g.get("revenue_cagr") is None else bool(g.get("consistent") or (g["revenue_cagr"] or 0) >= 10),
        "q5": None if r.get("beats") is None else bool(r["beats"]),
        "q6": None if fin_co or b.get("verdict") is None else b["verdict"] in ("net cash", "safe"),
        "q7": None if fin_co or c.get("fcf_conversion") is None else c["fcf_conversion"] >= 70,
        "q8": None if a.get("pledge_pct") is None else a["pledge_pct"] < 5,
        "q9": None,
        "q10": None if v.get("verdict") is None else v["verdict"] != "rich vs history",
    }
    alloc = (q.get("q9") or {}).get("uses_pct_of_cfo") or {}
    if alloc:
        res["q9"] = (alloc.get("acquisitions") or 0) < 50 and (alloc.get("buybacks") or 0) + (alloc.get("dividends") or 0) + \
            (alloc.get("capex") or 0) + (alloc.get("debt_repaid") or 0) > 0
    answered = [x for x in res.values() if x is not None]
    return {"items": res, "passed": sum(1 for x in answered if x), "answered": len(answered)}


def analyse_numbers(info, fin, red_flags=None):
    q = {"q4": q4_growth(fin), "q5": q5_roic(info, fin), "q6": q6_balance(fin), "q7": q7_cash(fin),
         "q8": q8_insiders(info, red_flags), "q9": q9_allocation(fin), "q10": q10_valuation(info, fin),
         "cost_per_100": cost_per_100(fin), "dividend_yield": info.get("dividend_yield")}
    q["dcf"] = fair_value(info, fin, q["q10"])     # key kept as "dcf" for the page; content is the sector model
    q["checks"] = checks(q, info)
    q["snowflake"] = snowflake(q)
    return q
