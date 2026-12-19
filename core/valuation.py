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
