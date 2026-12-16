def test_buffett_gate_cash_conversion():
    from screener import signals
    base = {"returnOnEquity": 0.25, "debtToEquity": 20, "earningsGrowth": 0.2, "revenueGrowth": 0.2,
            "marketCap": 5e10}
    assert signals.buffett_gate({**base, "operatingCashflow": 9e8, "netIncomeToCommon": 1e9})[0]
    ok, fails = signals.buffett_gate({**base, "operatingCashflow": 3e8, "netIncomeToCommon": 1e9})
    assert not ok and any("cash conversion" in f for f in fails)
    assert signals.buffett_gate(base)[0]   # unknown cash flow is not judged
    assert signals.buffett_gate({**base, "operatingCashflow": -1e9, "netIncomeToCommon": 1e9,
                                 "sector": "Financial Services"}, "Banks")[0]   # lenders exempt
