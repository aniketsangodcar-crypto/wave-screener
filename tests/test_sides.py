from core import sides as SD

REC = {"px": 343.15, "hi": 353.4, "num": {"pe": 10.8, "spe": 13.9, "pb": 2.1, "roe": 18.6, "roce": 23.0, "de": 0.09, "cr": 4.29, "dy": 2.98},
       "an": {"mid": 332}, "fair": {"base": 201}, "ret": {"1Y": 25.3, "3M": 19.7},
       "checks": [["Trend", 1, ""], ["Breakout", 1, ""], ["Quality", 1, ""], ["Value", 1, ""], ["Early growth", 0, ""]],
       "dp": {"ck": [["roce", True, 23, ""], ["cash", True, 1.22, ""], ["debt", True, 0.09, ""], ["margin", True, 1, ""],
                     ["pledge", True, None, "none"], ["price", True, 1.03, "P/E 11.1 vs 10.8"]], "q": {"profit_yoy": 51.3, "label": "Sep 2026"}}}
ACC = {"y": ["2023", "2024", "2025", "2026"], "sales": [59899, 52729, 50982, 43495], "profit": [3326, 3652, 3973, 3913],
       "margin": [8, 10, 11, 12], "debt": [3345, 3008, 2657, 2341], "owner": [50, 50, 50, 50]}


def score(out):
    return {n: (p, c) for n, p, c, _, _ in out}


def test_petronet_scores():
    s = score(SD.sides(REC, ACC, {"y1": -3.4}, 87, {}))
    assert s == {"Value": (4, 6), "Past": (5, 6), "Health": (6, 6), "Dividend": (2, 2), "Momentum": (6, 6)}


def test_missing_data_is_not_a_pass():
    s = score(SD.sides({"px": 100, "num": {}}, {}, {}, None, {}))
    assert all(p == 0 and c == 0 for p, c in s.values())


def test_lenders_skip_debt_rules():
    rec = {**REC, "dp": {**REC["dp"], "ck": [["debt", "n/a", None, ""], ["cash", "n/a", None, ""]]}}
    health = next(x for x in SD.sides(rec, ACC, {}, 87, {}) if x[0] == "Health")
    assert [r[1] for r in health[4]][:4] == [None, None, None, None]


def test_dividend_history():
    div = next(x for x in SD.sides(REC, ACC, {}, 87, {"payout": [40, 45, 50, 90]}) if x[0] == "Dividend")
    assert [r[1] for r in div[4]] == [1, 1, 1, 0]


def test_strong_business():
    sd = SD.sides(REC, ACC, {"y1": -3.4}, 87, {})
    assert SD.strong(sd, [], 50286)                     # Petronet: 11 of 12, value 4
    assert not SD.strong(sd, ["Quality screen: high red flag"], 50286)
    assert not SD.strong(sd, [], 500)                   # too small
    weak = [[n, 2, 6, 6, []] if n in ("Past", "Health") else [n, 4, 6, 6, []] for n in ("Value", "Past", "Health", "Dividend", "Momentum")]
    assert not SD.strong(weak, [], 50286)


def test_ph_carries_checks_run():
    assert SD.ph(SD.sides(REC, ACC, {"y1": -3.4}, 87, {})) == 11.12
