"""VENDORED from wave-screener core/valuation.py (20 Dec 2026). Do not edit here: change it in wave-screener and
copy it over, so both sites value a stock the same way. tests/test_valuation.py pins the shared behaviour."""
"""Fair value by the method that fits the business (defect 2, 19 Dec 2026).

- Banks, NBFCs, insurers: two-stage residual income (book value + returns above the cost of equity). A cash-flow DCF is meaningless for a
  lender: deposits and loans swamp "free cash flow" (HDFC Bank showed Rs 3,026 / +245% from a 25%-growth DCF).
- Capital-market firms (brokers, AMCs, exchanges, depositories): P/E on through-cycle earnings, because
  their profits swing with market volumes and a peak year must not be capitalised.
- Everyone else: FCF DCF, growth capped at 15% and faded to the terminal rate over 10 years.
A negative or non-computable answer is reported as "not meaningful" with the reason, never as a price."""
import re
import statistics

RISK_FREE = 0.068        # 10-year G-Sec, approx
EQUITY_PREMIUM = 0.055
COE_MIN, COE_MAX = 0.11, 0.14
G_LONG = 0.06            # long-run nominal growth of the excess return after year 10
ROE_CAP = 0.25           # sustainable ROE never assumed above 25%
BOOK_GROWTH_CAP = 0.15
DEFAULT_PAYOUT = 0.25
TC_PE = (18.0, 24.0, 30.0)   # bear / base / bull P/E on through-cycle earnings
DCF_DISCOUNT = 0.12
DCF_TERMINAL = 0.05
DCF_GROWTH_CAP = 0.15
DCF_GROWTH_FLOOR = 0.03
TV_SHARE_WARN = 0.80     # terminal value above 80% of the total: flag it

_BANK = re.compile(r"\b(bank|nbfc|non[- ]banking|credit services|mortgage|housing financ|lending|microfinance|"
                   r"insurance|financial services|financial conglomerate|finance)\b", re.I)
_CAPMKT = re.compile(r"\b(capital markets?|asset management|brokerage|broker|stock exchange|exchanges?|"
                     r"depositor(y|ies)|wealth management|investment banking|financial data)\b", re.I)


def method_for(sector="", industry="", name=""):
    text = f"{sector or ''} | {industry or ''} | {name or ''}"
    if _CAPMKT.search(text):
        return "through_cycle_pe"
    if _BANK.search(text):
        return "pb_roe"
    return "fcf_dcf"


LABELS = {"pb_roe": "P/B justified by ROE (residual income)",
          "through_cycle_pe": "P/E on through-cycle earnings",
          "fcf_dcf": "Free-cash-flow DCF (growth capped, faded)"}


def value(x):
    """x: price, sector, industry, name, bvps, roe_hist [fractions, oldest first], eps_hist [oldest first],
    fcf_hist [oldest first], shares, net_debt, rev_cagr. Returns a dict with method, fair range or reason."""
    m = method_for(x.get("sector"), x.get("industry"), x.get("name"))
    out = {"pb_roe": _pb_roe, "through_cycle_pe": _tc_pe, "fcf_dcf": _dcf}[m](x)
    out["method"], out["method_label"] = m, LABELS[m]
    px = x.get("price")
    if out.get("meaningful") and px:
        out["upside_base_pct"] = round((out["fair"]["base"] / px - 1) * 100, 1)
    return out


def _nm(reason, **kw):
    return {"meaningful": False, "fair": None, "reason": reason, **kw}


def _range(bear, base, bull, **kw):
    if base is None or base <= 0:
        return _nm("model gives a value at or below zero", **kw)
    return {"meaningful": True, "fair": {"bear": round(max(bear, 0), 0), "base": round(base, 0), "bull": round(bull, 0)},
            "reason": None, **kw}


def _cost_of_equity(beta):
    b = 1.0 if beta is None or not (0.2 <= beta <= 2.5) else beta
    return min(max(RISK_FREE + b * EQUITY_PREMIUM, COE_MIN), COE_MAX)


def _residual_income(bv, roe, coe, payout):
    """Value per share = book + present value of returns above the cost of equity.
    Book grows at ROE x retention (capped); ROE fades halfway to the cost of equity over 10 years,
    then the excess return grows at G_LONG forever."""
    pv, b = 0.0, bv
    for yr in range(1, 11):
        r = roe - (roe - coe) * 0.5 * (yr - 1) / 9
        pv += (r - coe) * b / (1 + coe) ** yr
        b *= 1 + min(max(r * (1 - payout), 0.0), BOOK_GROWTH_CAP)
    r_end = roe - (roe - coe) * 0.5
    pv += (r_end - coe) * b / (coe - G_LONG) / (1 + coe) ** 10
    return bv + pv


def _pb_roe(x):
    bv, roes = x.get("bvps"), [r for r in (x.get("roe_hist") or []) if r is not None]
    if not bv or bv <= 0:
        return _nm("book value per share unavailable")
    if not roes:
        return _nm("ROE history unavailable")
    roe = min(statistics.mean(roes[-3:]), ROE_CAP)
    coe = _cost_of_equity(x.get("beta"))
    payout = x.get("payout") if x.get("payout") is not None and 0 <= x["payout"] <= 0.9 else DEFAULT_PAYOUT
    base = _residual_income(bv, roe, coe, payout)
    return _range(_residual_income(bv, roe - 0.02, coe + 0.01, payout), base,
                  _residual_income(bv, min(roe + 0.02, ROE_CAP), coe - 0.005, payout),
                  inputs={"bvps": round(bv, 2), "roe_used_pct": round(roe * 100, 1), "coe_pct": round(coe * 100, 1),
                          "payout_pct": round(payout * 100), "fair_pb": round(base / bv, 2)})


def _tc_pe(x):
    eps = [e for e in (x.get("eps_hist") or []) if e is not None]
    if len(eps) < 3:
        return _nm(f"need at least 3 years of EPS for a through-cycle view (have {len(eps)})")
    tc = statistics.median(eps[-5:])
    if tc <= 0:
        return _nm("through-cycle earnings are not positive")
    return _range(tc * TC_PE[0], tc * TC_PE[1], tc * TC_PE[2],
                  inputs={"through_cycle_eps": round(tc, 2), "years_used": len(eps[-5:]), "pe_range": list(TC_PE),
                          "latest_eps": round(eps[-1], 2)})


def _dcf(x):
    fcf = [f for f in (x.get("fcf_hist") or []) if f is not None]
    sh = x.get("shares")
    if not fcf or not sh:
        return _nm("free cash flow or share count unavailable")
    base = statistics.mean(fcf[-3:])
    if base <= 0:
        return _nm(f"average free cash flow over the last {len(fcf[-3:])} years is negative")
    hist = x.get("rev_cagr")
    g = DCF_GROWTH_FLOOR if hist is None else min(max(hist, DCF_GROWTH_FLOOR), DCF_GROWTH_CAP)
    nd = x.get("net_debt") or 0

    def run(gr, r):
        f, pv = base, 0.0
        for yr in range(1, 11):
            f *= 1 + gr - (gr - DCF_TERMINAL) * (yr - 1) / 9
            pv += f / (1 + r) ** yr
        tv = f * (1 + DCF_TERMINAL) / (r - DCF_TERMINAL) / (1 + r) ** 10
        return (pv + tv - nd) / sh, tv / (pv + tv)
    base_v, tv_share = run(g, DCF_DISCOUNT)
    flags = []
    if hist is not None and hist > DCF_GROWTH_CAP:
        flags.append(f"historical growth {hist:.0%} capped at {DCF_GROWTH_CAP:.0%}")
    if tv_share > TV_SHARE_WARN:
        flags.append(f"terminal value is {tv_share:.0%} of the total: highly sensitive to assumptions")
    if base_v <= 0:
        return _nm(f"net debt (Rs {nd / 1e7:,.0f} Cr) exceeds the value of projected cash flows", flags=flags)
    return _range(run(g * 0.6, DCF_DISCOUNT + 0.01)[0], base_v, run(min(g * 1.3, 0.20), DCF_DISCOUNT - 0.01)[0],
                  flags=flags, inputs={"base_fcf": round(base), "growth_pct": round(g * 100, 1),
                                       "discount_pct": DCF_DISCOUNT * 100, "terminal_pct": DCF_TERMINAL * 100})


# ====================================================================================================================
# Phase 2 (20 Dec 2026): sector-appropriate models for the confluence engine and Ticker Analyst.
# fair_value() routes every stock to ONE model that fits how the business earns money, and always returns:
# model + label, key assumptions, bear/base/bull, street consensus and the gap to it, and UNVERIFIED tags for any
# proxy or stale input. Never a number the model cannot support: "not meaningful" + reason instead.
# ====================================================================================================================
_CYCLICAL = re.compile(r"\b(steel|metals?|mining|aluminium|aluminum|copper|zinc|cement|chemicals?|oil|gas|refin\w*|"
                       r"petro\w*|coal|commodit\w*|paper|sugar|fertili[sz]er\w*|textiles?|auto(mobile|motive)?s?|"
                       r"auto (parts|components)|basic materials|building materials|construction materials|energy|"
                       r"shipping|airlines?|tyres?|tires?)\b", re.I)
_PE_BAND = re.compile(r"\b(pharma\w*|drug\w*|healthcare|health care|biotech\w*|diagnostic\w*|hospitals?|fmcg|"
                      r"consumer defensive|household|personal (care|products)|packaged foods|beverages?|tobacco|"
                      r"confectioner\w*|software|information technology|it services|technology|telecom\w*|"
                      r"communication services|defen[cs]e|aerospace)\b", re.I)
LABELS_V2 = {"pb_roe": "P/B justified by ROE and credit cost (residual income)",
             "pe_history": "P/E vs history on through-cycle earnings, adjusted for AUM/revenue growth",
             "pe_band": "P/E band vs history/sector, adjusted for growth",
             "mid_cycle": "Mid-cycle earnings x through-cycle sector P/E",
             "fcf_dcf": "Free-cash-flow DCF (growth capped, faded)"}
STALE_DAYS = 45


def method_v2(sector="", industry="", name=""):
    text = f"{sector or ''} | {industry or ''} | {name or ''}"
    if _CAPMKT.search(text):
        return "pe_history"
    if _BANK.search(text):
        return "pb_roe"
    if _CYCLICAL.search(text):
        return "mid_cycle"
    if _PE_BAND.search(text):
        return "pe_band"
    return "fcf_dcf"


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _growth_mult(g, centre, lo, hi):
    return 1.0 if g is None else _clamp(1 + (g - centre), lo, hi)


def fair_value(x):
    """x keys (all optional except price): price, sector, industry, name, bvps, roe, roe_hist, beta, payout,
    credit_cost, eps, fwd_eps, eps_hist, eps_growth, rev_growth, aum_growth, pe_hist_median, sector_pe, npm,
    sector_npm, fcf_hist, shares, net_debt, rev_cagr, street {mean, lo, hi, n}, fund_age_days."""
    px = x.get("price")
    m = method_v2(x.get("sector"), x.get("industry"), x.get("name"))
    unv = []
    if m == "pb_roe":
        roes = [r for r in (x.get("roe_hist") or []) if r is not None] or ([x["roe"]] if x.get("roe") is not None else [])
        if len(roes) < 2 and roes:
            unv.append("ROE from one snapshot, not a multi-year average")
        cc = x.get("credit_cost")
        if cc is None:
            unv.append("credit cost not available on free data: bear case assumes 2 pts lower ROE")
        roe_adj = None if not roes else (statistics.mean(roes[-3:]) - (max(cc - 0.015, 0) if cc else 0))
        out = _pb_roe({**x, "roe_hist": [roe_adj] if roe_adj is not None else []})
        if out.get("meaningful"):
            out.setdefault("inputs", {})["credit_cost_pct"] = None if cc is None else round(cc * 100, 2)
    elif m in ("pe_history", "pe_band", "mid_cycle"):
        out = _pe_family(m, x, unv)
    else:
        fcf = [f for f in (x.get("fcf_hist") or []) if f is not None]
        if len(fcf) >= 2 and x.get("shares"):
            out = _dcf(x)
        else:                                       # no cash-flow history (screener snapshot): P/E band fallback
            unv.append("no multi-year free-cash-flow history: valued on a P/E band instead of a DCF")
            out = _pe_family("pe_band", x, unv)
            m = "pe_band"
    out["method"], out["method_label"] = m, LABELS_V2[m]
    if out.get("meaningful") and px:
        out["upside_base_pct"] = round((out["fair"]["base"] / px - 1) * 100, 1)
    st = x.get("street") or {}
    if st.get("mean") and px:
        out["street"] = {"mean": round(st["mean"], 1), "lo": st.get("lo"), "hi": st.get("hi"), "n": st.get("n"),
                         "gap_pct": round((st["mean"] / px - 1) * 100, 1)}
        if out.get("meaningful"):
            out["street"]["model_vs_street_pct"] = round((out["fair"]["base"] / st["mean"] - 1) * 100, 1)
        if (st.get("n") or 0) < 3:
            unv.append(f"street consensus from only {st.get('n') or 0} analyst(s)")
    else:
        out["street"] = None
    age = x.get("fund_age_days")
    if age is not None and age > STALE_DAYS:
        unv.append(f"fundamentals are {age:.0f} days old")
    out["unverified"] = unv
    return out


def _pe_family(m, x, unv):
    anchor, src = x.get("pe_hist_median"), "own 5-year median P/E"
    if not anchor:
        anchor, src = x.get("sector_pe"), "sector median P/E (own P/E history unavailable)"
        unv.append("P/E anchor is the sector median, not the stock's own history")
    if not anchor or anchor <= 0:
        return _nm("no P/E anchor (neither own history nor a sector median)")
    eps_hist = [e for e in (x.get("eps_hist") or []) if e is not None]
    if m == "mid_cycle":
        if len(eps_hist) >= 3:
            eps, how = statistics.median(eps_hist[-5:]), f"median EPS of {len(eps_hist[-5:])} years"
        elif x.get("eps") and x.get("npm") and x.get("sector_npm") and x["npm"] > 0:
            ratio = _clamp(x["sector_npm"] / x["npm"], 0.5, 1.5)
            eps, how = x["eps"] * ratio, f"trailing EPS x sector-median margin / own margin ({ratio:.2f})"
            unv.append("mid-cycle margin proxied by the sector median margin")
        else:
            return _nm("need 3 years of EPS or a margin to estimate mid-cycle earnings")
        pe = anchor * 0.9
        bands, mult, g_used = (0.75, 1.0, 1.2), 1.0, None
    else:
        if m == "pe_history" and len(eps_hist) >= 3:
            eps, how = statistics.median(eps_hist[-5:]), "through-cycle (median) EPS"
        elif x.get("fwd_eps") and x["fwd_eps"] > 0:
            eps, how = x["fwd_eps"], "forward EPS (street)"
        else:
            eps, how = x.get("eps"), "trailing EPS"
        if m == "pe_history":
            g_used = x.get("aum_growth")
            if g_used is None:
                g_used = x.get("rev_growth")
                unv.append("AUM growth not available: revenue growth used as the proxy")
            mult = _growth_mult(g_used, 0.12, 0.8, 1.2)
        else:
            g_used = x.get("eps_growth") if x.get("eps_growth") is not None else x.get("rev_growth")
            mult = _growth_mult(g_used, 0.10, 0.75, 1.3)
        pe, bands = anchor, (0.8, 1.0, 1.2)
    if not eps or eps <= 0:
        return _nm("earnings are not positive")
    base = eps * pe * mult
    return _range(base * bands[0], base, base * bands[2],
                  inputs={"eps_used": round(eps, 2), "eps_basis": how, "pe_anchor": round(anchor, 1),
                          "pe_anchor_source": src, "pe_applied": round(pe * mult, 1),
                          "growth_used_pct": None if g_used is None else round(g_used * 100, 1),
                          "bands": list(bands)})


def pillar_score(v, price):
    """Valuation pillar -2..+2 with a one-line reason. -2 is the 'extreme valuation' veto."""
    st = v.get("street") or {}
    if v.get("meaningful") and price:
        up, bull = v["fair"]["base"] / price - 1, v["fair"]["bull"]
        s = 2 if up > 0.25 else 1 if up > 0.10 else 0 if up >= -0.10 else -1
        if up < -0.35 or price > bull * 1.15:
            s = -2
        gap = st.get("gap_pct")
        if s > 0 and gap is not None and gap < -10 and (st.get("n") or 0) >= 3:
            s -= 1                                          # model and street disagree: trust neither fully
        mvs = st.get("model_vs_street_pct")
        weak = v.get("unverified") and mvs is not None and abs(mvs) > 40 and (st.get("n") or 0) >= 5
        if weak:                                            # unverified inputs vs a broad street view: no veto either way
            s = _clamp(s, -1, 1)
        why = f"{v['method_label'].split(' (')[0]}: base Rs {v['fair']['base']:,.0f} vs Rs {price:,.0f} ({up:+.0%})"
        if weak:
            why += f"; model is {mvs:+.0f}% vs street on unverified inputs, so it cannot veto"
        if gap is not None:
            why += f"; street {gap:+.0f}%"
        return s, why
    gap, n = st.get("gap_pct"), st.get("n") or 0
    if gap is not None and n >= 5:
        s = 1 if gap > 20 else -1 if gap < -10 else 0
        return s, f"model not meaningful ({v.get('reason')}); street consensus {gap:+.0f}% from {n} analysts"
    return 0, f"not valued: {v.get('reason') or 'no inputs'}"
