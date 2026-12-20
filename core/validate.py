"""One validation layer for every page (Phase 1, defect 3, 20 Dec 2026).

Before: core.sanity cleaned fundamentals only for the screener rows; the momentum score, both paper books, the Risk
page, portfolio intelligence and the Strategy Lab quality screen all read raw Yahoo figures, so KIRIINDUS still showed
P/E 0.5 / ROE 115% / net margin 561% on LT and Risk. Now every consumer gets the output of clean_all().
An implausible figure becomes None (= "insufficient data") with an UNVERIFIED reason, never a number."""
from core import sanity

FIN_HINTS = ("bank", "financ", "nbfc", "insurance", "credit", "lending", "capital markets", "asset management")


def is_financial(f, industry=""):
    text = f"{(f or {}).get('sector', '')} {(f or {}).get('industry', '')} {industry or ''}".lower()
    return any(h in text for h in FIN_HINTS)


def clean_all(funds, last_price=None, prev=None, industry_of=None):
    """funds: {symbol: raw Yahoo dict}. Returns (clean {symbol: dict|None}, unverified {symbol: {field: reason}})."""
    last_price, prev, industry_of = last_price or {}, prev or {}, industry_of or {}
    clean, unv = {}, {}
    for s, f in (funds or {}).items():
        if not f or not isinstance(f, dict):
            clean[s] = f if isinstance(f, dict) or f is None else None
            continue
        chk = sanity.check(f, price=last_price.get(s), prev=prev.get(s), financial=is_financial(f, industry_of.get(s)))
        clean[s] = chk["clean"]
        if chk["unverified"]:
            unv[s] = chk["unverified"]
    return clean, unv


def growth(prev, cur):
    """Year-on-year growth that refuses to divide by a tiny or negative base. Returns (value|None, reason|None)."""
    if prev is None or cur is None:
        return None, "missing"
    if prev <= 0:
        return None, "not meaningful (zero or negative base)"
    g = cur / prev - 1
    if abs(prev) < 0.05 * abs(cur) or g > 3.0:
        return None, f"not meaningful ({g:+.0%} off a tiny base)"
    return g, None
