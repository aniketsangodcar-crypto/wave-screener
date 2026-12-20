"""Step 2 data-layer fixes: calendar freshness, NSE patch, sanity filters, gate status, sector valuation,
book reconciliation, news filter. Run: python -m tests.test_data_layer (or pytest)."""
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd

from core import calendar as cal, freshness, news_filter, reconcile, sanity, valuation as V
from screener import quality, signals

IST = cal.IST


def _df(end, n=260, px=100.0):
    idx = pd.bdate_range(end=pd.Timestamp(end), periods=n)
    c = np.linspace(px * 0.8, px, n)
    return pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e5}, index=idx)


# ---------------------------------------------------------------- calendar
def test_expected_session():
    assert cal.expected_session(datetime(2026, 12, 19, 0, 35, tzinfo=IST)) == date(2026, 12, 18)   # Sat night
    assert cal.expected_session(datetime(2026, 12, 18, 12, 30, tzinfo=IST)) == date(2026, 12, 17)  # midday
    assert cal.expected_session(datetime(2026, 12, 18, 16, 0, tzinfo=IST)) == date(2026, 12, 18)   # post-close
    assert cal.expected_session(datetime(2026, 12, 25, 17, 0, tzinfo=IST)) == date(2026, 12, 24)   # Christmas
    assert cal.expected_session(datetime(2026, 12, 28, 8, 30, tzinfo=IST)) == date(2026, 12, 24)   # Mon pre-market
    assert cal.sessions_between(date(2026, 12, 23), date(2026, 12, 28)) == 2                       # 24th, 28th
    assert cal.calendar_known(date(2026, 6, 1)) and not cal.calendar_known(date(2027, 3, 1))


# ---------------------------------------------------------------- freshness (the 19 Dec defect)
def test_market_wide_missing_day_is_stale_and_blocks_buy():
    prices = {s: _df("2026-12-17") for s in ("AAA", "BBB", "CCC")}
    fr = freshness.check(prices, datetime(2026, 12, 19, 0, 35, tzinfo=IST))
    assert fr["status"] == "stale" and fr["block_buy"] and fr["expected_session"] == "2026-12-18"
    assert "BUY signals are blocked" in fr["message"]
    dq = quality.check(prices, datetime(2026, 12, 19, 0, 35, tzinfo=IST))   # old check called all of these "ok"
    assert all(v["status"] == "stale" for v in dq["per"].values())


def test_partial_day_and_patch_from_bhavcopy():
    prices = {"AAA": _df("2026-12-18"), "BBB": _df("2026-12-17"), "CCC": _df("2026-12-17")}
    now = datetime(2026, 12, 18, 16, 0, tzinfo=IST)
    assert freshness.check(prices, now)["status"] == "stale"          # 1 of 3 on time
    csv = ("TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n"
           "BBB,EQ,100,104,99,103.5,12345\nCCC,EQ,100,101,98,99.0,500\nZZZ,SM,1,1,1,1,1\n")
    bhav = freshness.parse_bhavcopy(csv)
    assert list(bhav.index) == ["BBB", "CCC"]                          # SME series excluded
    patched = freshness.patch_from_bhavcopy(prices, bhav, date(2026, 12, 18))
    assert sorted(patched) == ["BBB", "CCC"] and prices["BBB"]["Close"].iloc[-1] == 103.5
    fr = freshness.check(prices, now)
    assert fr["status"] == "fresh" and not fr["block_buy"]
    assert freshness.patch_from_bhavcopy(prices, bhav, date(2026, 12, 18)) == []   # idempotent


def test_sec_bhavdata_fallback_parses():
    txt = (" SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE,"
           " TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER\n"
           "BBB, EQ, 18-Dec-2026, 100, 100.5, 104, 99, 103, 103.5, 102, 12345, 10, 5, 100, 50\n"
           "ZZZ, SM, 18-Dec-2026, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -, -\n")
    b = freshness.parse_sec_bhavdata(txt)
    assert list(b.index) == ["BBB"] and b.loc["BBB", "Close"] == 103.5 and b.loc["BBB", "Volume"] == 12345
    prices = {"BBB": _df("2026-12-17")}
    assert freshness.patch_from_bhavcopy(prices, b, date(2026, 12, 18)) == ["BBB"]


def test_price_cross_check_against_nse():
    prices = {"AAA": _df("2026-12-18", px=100.0), "BBB": _df("2026-12-18", px=200.0)}
    bhav = freshness.parse_bhavcopy("TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n"
                                    "AAA,EQ,1,1,1,100.5,1\nBBB,EQ,1,1,1,180,1\n")
    mm = freshness.cross_check(prices, bhav, date(2026, 12, 18))
    assert list(mm) == ["BBB"] and mm["BBB"]["diff_pct"] > 10


# ---------------------------------------------------------------- paper-book reconciliation
def test_marks_use_carried_forward_close_not_a_mostly_empty_row():
    close = pd.DataFrame({"AAA": [100.0, 110.0, np.nan], "BBB": [50.0, 55.0, 56.0]},
                         index=pd.to_datetime(["2026-12-16", "2026-12-17", "2026-12-18"]))
    raw = close.iloc[-1]                                               # what the holdings table used to read
    assert np.isnan(raw["AAA"])                                        # -> fell back to entry price (-0.15%)
    m = reconcile.marks(close, ffill_days=3)
    assert m["AAA"] == 110.0 and m["BBB"] == 56.0
    eq = reconcile.assert_balanced(10 * 110 + 20 * 56 + 5, {"AAA": 10, "BBB": 20}, m, 5)
    assert eq == 10 * 110 + 20 * 56 + 5
    try:
        reconcile.assert_balanced(999999, {"AAA": 10}, m, 5)
        raise AssertionError("mismatch not caught")
    except reconcile.BookMismatch as e:
        assert "stated equity" in str(e)
    try:
        reconcile.assert_balanced(0, {"ZZZ": 1}, m, 0)
        raise AssertionError("unmarked holding not caught")
    except reconcile.BookMismatch as e:
        assert "no price" in str(e)


# ---------------------------------------------------------------- sanity filters
def test_implausible_margin_is_unverified_not_used():          # Kiri Industries: net margin 561%
    c = sanity.check({"profitMargins": 5.61, "returnOnEquity": 0.12, "marketCap": 3e10, "totalRevenue": 4e10,
                      "debtToEquity": 20, "earningsGrowth": 0.1})
    assert "profitMargins" in c["unverified"] and c["clean"]["profitMargins"] is None
    # Phase 1 (20 Dec): figures built on the same distorted profit go too - KIRIINDUS's ROE 115% and P/E 0.5 were
    # still displayed on LT/Risk because only the margin was removed.
    assert c["clean"]["returnOnEquity"] is None and "distorted" in c["unverified"]["returnOnEquity"]
    assert c["clean"]["debtToEquity"] == 20 and c["clean"]["marketCap"] == 3e10   # unrelated fields survive


def test_wrong_market_cap_takes_pe_and_pb_with_it():          # Cupid: P/E 365, mcap Rs 57,948 Cr
    c = sanity.check({"marketCap": 5.7948e11, "totalRevenue": 3.0e9, "trailingPE": 365.0, "priceToBook": 40,
                      "returnOnEquity": 0.2}, price=95.0)
    for k in ("marketCap", "trailingPE", "priceToBook"):
        assert k in c["unverified"] and c["clean"][k] is None
    assert "revenue" in c["unverified"]["marketCap"]


def test_share_count_jump_and_pe_mismatch():
    c = sanity.check({"marketCap": 2e11, "trailingPE": 20.0, "trailingEps": 10.0, "totalRevenue": 1e11},
                     price=100.0, prev={"marketCap": 1e11, "_price": 100.0})
    assert "implied share count" in c["unverified"]["marketCap"]
    c2 = sanity.check({"trailingPE": 60.0, "trailingEps": 10.0}, price=100.0)
    assert "does not match" in c2["unverified"]["trailingPE"]


def test_clean_data_passes_and_coverage():
    f = {"returnOnEquity": 0.2, "debtToEquity": 30, "earningsGrowth": 0.15, "marketCap": 5e10, "totalRevenue": 2e10,
         "profitMargins": 0.1, "netIncomeToCommon": 2e9, "operatingCashflow": 2.4e9, "trailingPE": 25.0}
    c = sanity.check(f, price=100.0)
    assert c["unverified"] == {} and c["coverage"] == 100 and c["missing"] == []
    c3 = sanity.check({"returnOnEquity": 0.2, "marketCap": 5e10})
    assert c3["coverage"] == 40 and set(c3["missing"]) == {"debtToEquity", "growth", "cash_conversion"}


# ---------------------------------------------------------------- gate: fail vs insufficient data
def test_gate_separates_failure_from_missing_data():
    assert signals.gate_status({}, "")[0] == "insufficient"
    st, why = signals.gate_status({"returnOnEquity": None, "marketCap": None, "earningsGrowth": None}, "")
    assert st == "insufficient" and "ROE" in why[0]
    st, why = signals.gate_status({"returnOnEquity": 0.05, "marketCap": None, "earningsGrowth": 0.2}, "")
    assert st == "fail" and any("ROE" in w for w in why)             # a real failure outranks a gap
    good = {"returnOnEquity": 0.2, "debtToEquity": 20, "earningsGrowth": 0.2, "marketCap": 5e10}
    assert signals.gate_status(good, "")[0] == "pass"


# ---------------------------------------------------------------- valuation by sector
def test_bank_uses_residual_income_not_dcf():                   # HDFC Bank showed Rs 3,026 (+245%) from a DCF
    v = V.value({"price": 1000.0, "sector": "Financial Services", "industry": "Banks - Regional",
                 "bvps": 370.0, "roe_hist": [0.17, 0.16, 0.145], "beta": 0.8,
                 "fcf_hist": [9e11, 1.2e12, 1.5e12], "shares": 1.5e10, "rev_cagr": 0.25})
    assert v["method"] == "pb_roe" and v["meaningful"]
    assert abs(v["upside_base_pct"]) < 100 and 1.0 < v["inputs"]["fair_pb"] < 4.0
    assert v["fair"]["bear"] < v["fair"]["base"] < v["fair"]["bull"]


def test_capital_markets_use_through_cycle_earnings():
    v = V.value({"price": 1400.0, "sector": "Financial Services", "industry": "Capital Markets",
                 "eps_hist": [40, 62, 90, 120, 150]})
    assert v["method"] == "through_cycle_pe" and v["inputs"]["through_cycle_eps"] == 90   # not the peak 150
    assert V.value({"industry": "Capital Markets", "eps_hist": [10, 12]})["meaningful"] is False


def test_negative_dcf_says_not_meaningful():                    # Restaurant Brands Asia showed -Rs 14
    v = V.value({"price": 80.0, "industry": "Restaurants", "fcf_hist": [5e8, 8e8, -2e8], "shares": 5e8,
                 "net_debt": 2.6e10, "rev_cagr": 0.18})
    assert v["method"] == "fcf_dcf" and not v["meaningful"] and v["fair"] is None
    assert "net debt" in v["reason"] and "upside_base_pct" not in v
    neg = V.value({"price": 80.0, "industry": "Restaurants", "fcf_hist": [-5e8, -1e8], "shares": 5e8})
    assert not neg["meaningful"] and "negative" in neg["reason"]


def test_dcf_growth_is_capped_and_flagged():
    v = V.value({"price": 500.0, "industry": "Software", "fcf_hist": [1e9, 1.2e9, 1.5e9], "shares": 1e8,
                 "net_debt": -1e9, "rev_cagr": 0.40})
    assert v["meaningful"] and v["inputs"]["growth_pct"] == 15.0
    assert any("capped" in f for f in v["flags"])


# ---------------------------------------------------------------- news
def test_news_filter():
    now = datetime(2026, 12, 19, tzinfo=timezone.utc)
    name, sym = "Restaurant Brands Asia Limited", "RBA"
    keep = lambda t, iso="2026-12-10": news_filter.keep({"title": t, "iso": iso}, name, sym, now)[0]  # noqa: E731
    assert keep("Restaurant Brands Asia posts narrower Q2 loss")
    assert not keep("Restaurant Brands Asia posts narrower loss", "2021-05-03")          # stale
    assert not keep("RBA holds rates as Australian inflation cools")                      # wrong RBA
    assert not keep("Restaurant Brands Asia share price today live updates")             # price page
    assert not news_filter.keep({"title": "Restaurant Brands Asia news"}, name, sym, now)[0]   # undated
    assert news_filter.keep({"title": "DATAPATTNS order win", "iso": "2026-12-01"},
                            "Data Patterns (India) Limited", "DATAPATTNS", now)[0]          # long symbol counts


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok ", name)
    print("ALL DATA-LAYER TESTS PASSED")
