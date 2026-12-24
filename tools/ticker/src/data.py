"""Fetch raw data from Yahoo Finance (NSE = .NS) and normalise it into plain lists.

Everything downstream works on the normalised dict, so it can be tested with fake data.
"""
from __future__ import annotations

import math

import pandas as pd

ROWS = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    "cogs": ["Cost Of Revenue", "Reconciled Cost Of Revenue"],
    "sga": ["Selling General And Administration"],
    "opex": ["Operating Expense"],
    "ebit": ["EBIT", "Operating Income"],
    "ebitda": ["EBITDA", "Normalized EBITDA"],
    "interest": ["Interest Expense", "Interest Expense Non Operating"],
    "tax": ["Tax Provision"],
    "pretax": ["Pretax Income"],
    "net_income": ["Net Income", "Net Income Common Stockholders"],
    "eps": ["Diluted EPS", "Basic EPS"],
    "shares": ["Diluted Average Shares", "Basic Average Shares"],
    "dna": ["Reconciled Depreciation", "Depreciation And Amortization"],
    # balance sheet
    "total_debt": ["Total Debt"],
    "cash": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
    "equity": ["Stockholders Equity", "Common Stock Equity"],
    "total_assets": ["Total Assets"],
    # cash flow
    "cfo": ["Operating Cash Flow"],
    "capex": ["Capital Expenditure"],
    "dividends": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
    "buybacks": ["Repurchase Of Capital Stock", "Common Stock Payments"],
    "acquisitions": ["Purchase Of Business", "Net Business Purchase And Sale"],
    "debt_repaid": ["Repayment Of Debt"],
    "debt_issued": ["Issuance Of Debt"],
}


def _clean(v):
    try:
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _pick(df: pd.DataFrame, names: list[str], cols) -> list:
    if df is None or df.empty:
        return [None] * len(cols)
    for n in names:
        if n in df.index:
            return [_clean(df.at[n, c]) if c in df.columns else None for c in cols]
    return [None] * len(cols)


def normalise(income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame,
              history: pd.DataFrame | None = None) -> dict:
    """Turn yfinance statements (columns = period end dates) into ascending yearly lists."""
    cols = sorted(set(income.columns) if income is not None and not income.empty else [])
    fin = {"years": [c.year if hasattr(c, "year") else int(str(c)[:4]) for c in cols]}
    for key, names in ROWS.items():
        src = income
        if key in ("total_debt", "cash", "equity", "total_assets"):
            src = balance
        elif key in ("cfo", "capex", "dividends", "buybacks", "acquisitions", "debt_repaid", "debt_issued"):
            src = cashflow
        fin[key] = _pick(src, names, cols)
    # year-end price for historical P/E
    prices = []
    for c in cols:
        p = None
        if history is not None and not history.empty:
            h = history[history.index.tz_localize(None) <= pd.Timestamp(c).tz_localize(None)] \
                if history.index.tz is not None else history[history.index <= pd.Timestamp(c)]
            if not h.empty:
                p = _clean(h["Close"].iloc[-1])
        prices.append(p)
    fin["year_end_price"] = prices
    return fin


def fetch(symbol: str) -> dict:
    """Return {'info','fin','quarterly','history','calendar'} for an NSE symbol."""
    import yfinance as yf  # imported lazily so tests run without it

    t = yf.Ticker(f"{symbol}.NS")
    history = t.history(period="6y", interval="1d", auto_adjust=False)
    fin = normalise(t.income_stmt, t.balance_sheet, t.cashflow, history)
    qfin = normalise(t.quarterly_income_stmt, t.quarterly_balance_sheet, t.quarterly_cashflow)
    info = t.info or {}
    try:
        cal = t.calendar or {}
    except Exception:
        cal = {}
    return {
        "info": {
            "name": info.get("longName") or info.get("shortName") or symbol,
            "sector": info.get("sector", ""),
            "industry": info.get("industry", ""),
            "summary": info.get("longBusinessSummary", ""),
            "price": _clean(info.get("currentPrice") or info.get("regularMarketPrice")),
            "market_cap": _clean(info.get("marketCap")),
            "beta": _clean(info.get("beta")),
            "pe": _clean(info.get("trailingPE")),
            "forward_pe": _clean(info.get("forwardPE")),
            "yahoo_insiders_pct": _clean(info.get("heldPercentInsiders")),
            "promoter_pct": None,  # never infer promoter holding from Yahoo insider ownership
            "institutions_pct": _clean(info.get("heldPercentInstitutions")),
            "dividend_yield": _clean(info.get("trailingAnnualDividendYield")),  # fraction, 0.008 = 0.8%
            "shares_out": _clean(info.get("sharesOutstanding")),
            "employees": info.get("fullTimeEmployees"),
            "website": info.get("website", ""),
            # street consensus for "valuation vs street" (Phase 2)
            "target_mean": _clean(info.get("targetMeanPrice")), "target_low": _clean(info.get("targetLowPrice")),
            "target_high": _clean(info.get("targetHighPrice")), "analysts": info.get("numberOfAnalystOpinions"),
        },
        "fin": fin,
        "quarterly": qfin,
        "history": history,
        "calendar": {k: str(v) for k, v in cal.items()} if isinstance(cal, dict) else {},
    }
