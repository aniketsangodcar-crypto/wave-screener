"""Catch implausible Yahoo fundamentals before they reach the gate or the score (defect 3, 19 Dec 2026).
A suspect field is not clipped and used: it is set aside as UNVERIFIED with a reason, and the gate treats
it as missing ("insufficient data"), never as a pass or a fail."""

# field: (low, high, what it is) - outside the range = implausible for a listed Indian company
RANGES = {
    "profitMargins": (-1.0, 0.60, "net margin"),
    "operatingMargins": (-1.0, 0.75, "operating margin"),
    "returnOnEquity": (-1.0, 1.0, "ROE"),
    "returnOnAssets": (-0.5, 0.5, "ROA"),
    "trailingPE": (2.0, 300.0, "P/E"),            # P/E below 2 = a one-off gain or a wrong share count
    "forwardPE": (0.0, 300.0, "forward P/E"),
    "priceToBook": (0.0, 100.0, "P/B"),
    "debtToEquity": (0.0, 1000.0, "debt/equity (%)"),
    "earningsGrowth": (-1.0, 3.0, "profit growth"),   # > +300%: off a tiny/negative base = not meaningful
    "revenueGrowth": (-0.95, 3.0, "revenue growth"),
}
MAX_PRICE_TO_SALES = 100      # market cap above 100x revenue: almost always a wrong share count
MCAP_JUMP = 0.40              # implied share count moving > 40% between fetches without a corporate action
PE_MISMATCH = 0.25            # stated P/E vs price / EPS
DEPENDS_ON_MCAP = ("marketCap", "trailingPE", "priceToBook")
EARNINGS_DERIVED = ("trailingPE", "returnOnEquity", "returnOnAssets", "profitMargins", "earningsGrowth", "trailingEps")

# Fields the quality gate needs; coverage % is measured over these.
GATE_FIELDS = ("returnOnEquity", "debtToEquity", "growth", "marketCap", "cash_conversion")


def check(fund, price=None, prev=None, financial=False):
    """Returns {"clean": fund with suspect fields removed, "unverified": {field: reason}, "coverage": 0-100,
    "missing": [gate fields absent]}. prev = the previous fetch of the same stock (for jump checks)."""
    fund = dict(fund or {})
    bad = {}
    for k, (lo, hi, label) in RANGES.items():
        v = fund.get(k)
        if v is not None and not (lo <= v <= hi):
            bad[k] = f"{label} {_fmt(k, v)} is outside the plausible range"
    rev, mcap = fund.get("totalRevenue"), fund.get("marketCap")
    if mcap and rev and rev > 0 and mcap / rev > MAX_PRICE_TO_SALES:
        for k in DEPENDS_ON_MCAP:
            bad.setdefault(k, f"market cap is {mcap / rev:.0f}x revenue (likely a wrong share count)")
    if mcap and price and prev and prev.get("marketCap") and prev.get("_price"):
        now_sh, then_sh = mcap / price, prev["marketCap"] / prev["_price"]
        if then_sh > 0 and abs(now_sh / then_sh - 1) > MCAP_JUMP:
            for k in DEPENDS_ON_MCAP:
                bad.setdefault(k, f"implied share count moved {now_sh / then_sh - 1:+.0%} since the last fetch")
    pe, eps = fund.get("trailingPE"), fund.get("trailingEps")
    if pe and eps and eps > 0 and price and "trailingPE" not in bad:
        calc = price / eps
        if abs(pe / calc - 1) > PE_MISMATCH:
            bad["trailingPE"] = f"P/E {pe:.1f} does not match price / EPS = {calc:.1f}"
    ni = fund.get("netIncomeToCommon")
    if ni is not None and rev and rev > 0 and fund.get("profitMargins") is not None and "profitMargins" not in bad:
        if abs(fund["profitMargins"] - ni / rev) > 0.10:
            bad["profitMargins"] = f"net margin {fund['profitMargins']:.0%} does not match profit / revenue = {ni / rev:.0%}"
    for k in ("earningsGrowth", "revenueGrowth"):
        if k in bad and (fund.get(k) or 0) > 0:
            bad[k] = f"{RANGES[k][2]} {_fmt(k, fund[k])} is not meaningful (off a tiny or negative base)"
    if "profitMargins" in bad or ("trailingPE" in bad and (fund.get("trailingPE") or 99) < 2):
        why = "profit looks distorted (one-off gain or inconsistent figure): " + (bad.get("profitMargins") or bad["trailingPE"])
        for k in EARNINGS_DERIVED:                  # every figure built on that profit is unreliable too
            if fund.get(k) is not None:
                bad.setdefault(k, why)
    clean = {k: (None if k in bad else v) for k, v in fund.items()}
    missing = missing_gate_fields(clean, financial)
    need = [f for f in GATE_FIELDS if not (financial and f in ("debtToEquity", "cash_conversion"))]
    return {"clean": clean, "unverified": bad, "missing": missing,
            "coverage": round(100 * (len(need) - len(missing)) / len(need))}


def missing_gate_fields(f, financial=False):
    out = []
    if f.get("returnOnEquity") is None:
        out.append("returnOnEquity")
    if not financial and f.get("debtToEquity") is None:
        out.append("debtToEquity")
    if f.get("earningsGrowth") is None and f.get("revenueGrowth") is None:
        out.append("growth")
    if f.get("marketCap") is None:
        out.append("marketCap")
    if not financial and (f.get("operatingCashflow") is None or f.get("netIncomeToCommon") is None):
        out.append("cash_conversion")
    return out


def _fmt(k, v):
    return f"{v:.1f}" if k in ("trailingPE", "forwardPE", "priceToBook", "debtToEquity") else f"{v:.0%}"
