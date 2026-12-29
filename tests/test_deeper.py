"""One Level Deeper-style checks: six checks, gain breakdown, counting-on, multibagger, turnaround."""
import math

from core import deeper as D

Y = ["Mar 2021", "Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]
Q = ["Sep 2023", "Dec 2023", "Mar 2024", "Jun 2024", "Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025",
     "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]


def rec(**kw):
    r = {"symbol": "GOOD", "name": "Good Co", "industry": "Industrials / Capital Goods / Pumps", "price": 500.0,
         "mcap": 5000.0, "pe": 20.0, "roe_top": 22.0, "dividend_yield": 1.0, "pledge_pct": None,
         "pl": {"labels": Y, "sales": [400, 460, 500, 610, 700, 820], "net_profit": [40, 46, 50, 61, 70, 80],
                "opm": [18, 18.5, 19, 19.2, 19.5, 19.8], "op_profit": [72, 85, 100, 117, 136, 158],
                "pbt": [50, 58, 67, 78, 90, 103], "interest": [5, 5, 5, 4, 4, 4]},
         "cf": {"labels": Y, "cfo": [35, 40, 50, 60, 70, 80]},
         "bs": {"labels": Y, "equity_capital": [10] * 6, "reserves": [200, 240, 290, 350, 420, 500],
                "borrowings": [100, 100, 90, 80, 70, 60]},
         "roce_hist": {"labels": Y, "values": [20, 21, 22, 22, 23, 24]},
         "quarters": {"labels": Q, "sales": [140, 145, 150, 160, 165, 170, 180, 190, 200, 205, 210, 225, 240],
                      "op_profit": [26, 27, 28, 30, 31, 32, 34, 36, 38, 40, 42, 46, 50],
                      "opm": [18.6, 18.6, 18.7, 18.8, 18.8, 18.8, 18.9, 18.9, 19, 19.5, 20, 20.4, 20.8],
                      "net_profit": [14, 15, 15, 16, 16, 17, 18, 19, 20, 21, 22, 24, 26]},
         "promoter_hist": {"labels": Y, "values": [60] * 6}}
    for k, v in kw.items():
        r[k] = v
    return r


MED = {"Pumps": 25.0, "_large_cap": 24.0}


def test_six_checks_all_pass():
    s = D.six_checks(rec(), MED)
    assert (s["passed"], s["of"]) == (6, 6)
    ck = {c["key"]: c for c in s["checks"]}
    assert round(ck["cash"]["value"], 3) == round((60 + 70 + 80) / (61 + 70 + 80), 3)
    assert round(ck["debt"]["value"], 3) == round(60 / 510, 3)
    assert ck["price"]["value"] == 0.8 and "Pumps" in ck["price"]["note"]


def test_each_check_fails_on_its_own_rule():
    s = D.six_checks(rec(roce_hist={"labels": Y, "values": [20, 14.9]}, pe=32.0, pledge_pct=12.0,
                         pl={**rec()["pl"], "opm": [18, 19.5, 18.4]}), MED)
    ck = {c["key"]: c["pass"] for c in s["checks"]}
    assert ck == {"roce": False, "cash": True, "debt": True, "margin": False, "pledge": False, "price": False}


def test_missing_data_is_unknown_not_a_pass():
    s = D.six_checks(rec(roce_hist={"labels": [], "values": []}, cf={"labels": Y, "cfo": [None] * 6}), MED)
    assert set(s["unknown"]) == {"roce", "cash"} and s["of"] == 4


def test_lenders_skip_cash_and_debt_and_use_roe():
    s = D.six_checks(rec(industry="Financial Services / Finance / NBFC", fin_layout=True, roe_top=17.0), MED)
    ck = {c["key"]: c for c in s["checks"]}
    assert ck["cash"]["pass"] == "n/a" and ck["debt"]["pass"] == "n/a" and ck["roce"]["pass"] is True
    assert s["of"] == 4


def test_sector_median_needs_five_peers_else_large_caps():
    recs = [rec(symbol=f"P{i}", industry="A / B / Rare", pe=10.0 + i, mcap=100.0 + i) for i in range(4)]
    recs += [rec(symbol=f"Q{i}", industry="A / B / Common", pe=20.0 + i, mcap=10000.0 + i) for i in range(6)]
    med = D.pe_medians(recs)
    assert "Rare" not in med and med["Common"] == 22.5
    assert D.sector_pe_for(recs[0], med)[0] == med["B"]          # falls back to the broader segment


def test_gain_breakdown_splits_price_into_profit_and_pe():
    g = D.gain_breakdown(rec(), 30.0, "2025-12-29")
    now, then = 21 + 22 + 24 + 26, 17 + 18 + 19 + 20
    assert g["meaningful"] and g["profit_ttm"] == now and g["profit_ttm_prev"] == then
    gr = now / then - 1
    assert g["profit_growth_pct"] == round(gr * 100, 1)
    assert g["pe_change_pct"] == round((1.30 / (1 + gr) - 1) * 100, 1)
    assert math.isclose((1 + g["profit_growth_pct"] / 100) * (1 + g["pe_change_pct"] / 100), 1.30, abs_tol=0.002)
    assert "rose 30%" in g["summary"] and "Dividends added about 1.0%" in g["summary"]


def test_gain_breakdown_refuses_when_profit_negative_or_history_short():
    q = {**rec()["quarters"], "net_profit": [5, 5, 5, 5, 5, -1, -2, -3, -4, 5, 6, 7, 8]}
    g = D.gain_breakdown(rec(quarters=q), 10.0)
    assert not g["meaningful"] and "negative" in g["reason"]
    assert not D.gain_breakdown(rec(), None)["meaningful"]
    short = {**rec()["quarters"], "net_profit": [1, 2, 3]}
    assert "8 quarters" in D.gain_breakdown(rec(quarters=short), 5.0)["reason"]


def test_counting_on():
    c = D.counting_on(rec(pe=40.0))
    g = (40 * 1.12 ** 10 / 15) ** 0.1 - 1
    assert c["implied_growth_pct"] == round(g * 100, 1)
    assert c["hist_3y_profit_cagr_pct"] == round(((80 / 50) ** (1 / 3) - 1) * 100, 1)
    assert not D.counting_on(rec(pe=None))["meaningful"]


def test_multibagger_pass_band_and_tags():
    r = rec()
    e = D.evaluate(r, MED, 25.0)
    mb = e["multibagger"]
    q = e["quarter"]
    assert q["sales_yoy"] == round((240 / 200 - 1) * 100, 1) and q["profit_yoy"] == round((26 / 20 - 1) * 100, 1)
    assert mb["passed"] and mb["band"] == "under 30", mb["failed"]
    slow = rec(quarters={**r["quarters"], "sales": r["quarters"]["sales"][:-1] + [170]})
    assert "q_sales" in D.evaluate(slow, MED, 25.0)["multibagger"]["failed"]


def test_turnaround():
    pl = {**rec()["pl"], "pbt": [90, 95, 100, 98, 96, 40], "opm": [20, 20, 21, 20, 20, 12], "op_profit": [80, 82, 84, 83, 82, 40]}
    q = {"labels": Q, "sales": [100] * 8 + [100, 102, 104, 108, 112], "op_profit": [20] * 8 + [8, 9, 10, 12, 13],
         "opm": [20] * 8 + [8, 9, 10, 11, 11.6], "net_profit": [10] * 8 + [2, 3, 4, 5, 6]}
    r = rec(pl=pl, quarters=q, cf={"labels": Y, "cfo": [50, 50, 50, 50, 50, 20]})
    t = D.evaluate(r, MED, -18.0)["turnaround"]
    assert t["passed"], t["failed"]
    assert not D.evaluate(r, MED, 5.0)["turnaround"]["passed"]          # price not down -> not a turnaround


def test_build_page_and_fortnight_diff():
    recs = {"GOOD": rec(), "SLOW": rec(symbol="SLOW", quarters={**rec()["quarters"], "sales": [100] * 13}),
            "500123": rec(symbol="500123")}
    page = D.build(recs, {"GOOD": (25.0, "2025-12-29")}, "2026-12-29", {"date": "2026-12-15", "symbols": ["SLOW"]})
    assert [r["s"] for r in page["multibagger"]["rows"]] == ["GOOD"] and page["multibagger"]["rows"][0]["new"] is True
    assert page["multibagger"]["dropped"][0]["s"] == "SLOW" and "sales" in page["multibagger"]["dropped"][0]["why"]
    assert page["coverage"]["companies"] == 2 and page["coverage"]["with_12m_price"] == 1   # BSE code skipped


def test_track_record_of_picks():
    snaps = [{"date": "2026-12-28", "mb_px": {"AAA": 100.0, "BBB": 50.0}, "ta_px": {"TTT": 20.0}},
             {"date": "2027-01-11", "mb_px": {"AAA": 110.0, "CCC": 10.0}, "ta_px": {"TTT": 22.0}}]
    tr = D.track(snaps, {"AAA": 130.0, "BBB": 40.0, "CCC": 11.0, "TTT": 25.0}, {"AAA": "Aaa"})
    by = {(e["list"], e["s"]): e for e in tr}
    assert by[("multibagger", "AAA")]["p0"] == 100.0 and by[("multibagger", "AAA")]["ret"] == 30.0   # from first entry
    assert by[("multibagger", "BBB")]["dropped"] == "2027-01-11" and by[("multibagger", "BBB")]["ret"] == -20.0
    assert by[("multibagger", "CCC")]["added"] == "2027-01-11" and by[("multibagger", "CCC")]["ret"] == 10.0
    assert by[("turnaround", "TTT")]["ret"] == 25.0 and by[("multibagger", "AAA")]["n"] == "Aaa"
    assert [e["s"] for e in tr if e["dropped"]] == ["BBB"] and tr[-1]["s"] == "BBB"    # dropped listed last
    s = D.track_summary(tr)["multibagger"]
    assert s["selected_n"] == 2 and s["selected_avg"] == 20.0 and s["dropped_avg"] == -20.0


def test_screen_flags_and_coverage():
    r = rec(pledge_pct=None, dividend_yield=1.2, promoter_hist={"labels": Y, "values": [60, 59.9]},
            inst_hist={"labels": Q[-5:], "fii": [10, 10, 11, 11, 12], "dii": [5, 5, 5, 5, 4.5]})
    f = dict(zip([k for k, _ in D.FLAGS], D.screen_flags(r, MED)))
    assert f == {"low_debt": 1, "growing": 1, "dividend": 1, "founders": 1, "funds": 1, "cheaper": 1, "no_pledge": 1}
    f2 = dict(zip([k for k, _ in D.FLAGS], D.screen_flags(rec(pe=40.0, pledge_pct=5.0, dividend_yield=0.0,
                                                               promoter_hist={"labels": Y, "values": [60, 55]}), MED)))
    assert (f2["cheaper"], f2["no_pledge"], f2["dividend"], f2["founders"], f2["funds"]) == (0, 0, 0, 0, None)
    recs = {"A": rec(industry="Pharmaceuticals & Biotechnology / x", name="A Ltd"), "B": rec(industry="Healthcare Services / y"),
            "C": rec(industry="IT - Software / z")}
    cov = D.coverage(["A", "B", "C", "ZZZ"], recs, {"A": 10.0, "B": 50.0, "C": -5.0}, {"A": 900, "B": 100, "C": 5},
                     {"A": "Medicine ingredients"}, {"A": ["Holding"]})
    assert cov[0]["sector"] == "Healthcare" and [c["s"] for c in cov[0]["companies"]] == ["B", "A"]
    assert cov[0]["companies"][1]["largest"] is True and "largest" not in cov[1]["companies"][0]


def test_description_cleaning():
    from hub.describe import clean
    assert clean("makes phones for brands.") == "Makes phones for brands"
    assert clean("The leading manufacturer of very many different things") is None and clean("Top 3 maker") is None
