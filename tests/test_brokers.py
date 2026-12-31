from datetime import datetime, timezone

from core import brokers as B

N, S, P = "Petronet LNG Ltd", "PETRONET", 343.15


def p(t, price=P):
    return B.parse(t, N, S, price)[0]


def test_plain_call():
    r = p("Motilal Oswal maintains Buy on Petronet LNG, target ₹410")
    assert r == {"code": "MO", "broker": "Motilal Oswal", "rating": "Buy", "target": 410.0}


def test_rs_and_commas():
    assert p("Jefferies sees upside in Petronet LNG; Buy, target price of Rs 1,250", 1000)["target"] == 1250.0
    assert p("Petronet LNG: Kotak Institutional Equities keeps Add, TP Rs.390")["rating"] == "Buy"


def test_upgrade_takes_new_rating():
    r = p("Morgan Stanley upgrades Petronet LNG to Overweight from Equal-weight; target ₹400")
    assert r["rating"] == "Buy" and r["code"] == "MS"
    assert p("CLSA downgrades Petronet LNG to Sell, cuts target to ₹260")["rating"] == "Sell"


def test_skips_what_it_cannot_be_sure_of():
    assert p("Petronet LNG shares rise 3% after Q2 results") is None                       # no broker
    assert p("Motilal Oswal and Jefferies split on Petronet LNG, target ₹400") is None     # two brokers
    assert p("Nuvama on Petronet LNG: strong quarter, Buy") is None                         # no target
    assert p("Jefferies on Petronet LNG, target ₹400") is None                              # no rating
    assert p("HDFC Securities Buy on GAIL, target ₹250") is None                            # another company
    assert p("ICICI Securities Buy on Petronet LNG, target ₹3,400") is None                 # 10x the price
    assert p("Goldman Sachs Buy on Petronet LNG, target ₹400") is None                      # not one of the 8


def test_aliases():
    assert p("I-Sec keeps Buy on Petronet LNG with target of ₹380")["code"] == "IS"
    assert p("Petronet LNG: HDFC Sec retains Reduce, target ₹280")["rating"] == "Sell"


def test_latest_per_broker():
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    calls = [{"code": "MO", "target": 380, "iso": "2026-08-01"}, {"code": "MO", "target": 410, "iso": "2026-11-01"},
             {"code": "CL", "target": 300, "iso": "2026-03-01"}, {"code": "JF", "target": 350, "iso": "2026-12-01"}]
    out = B.latest_per_broker(calls, now)
    assert [(c["code"], c["target"]) for c in out] == [("JF", 350), ("MO", 410)]            # CLSA is 10 months old
