"""Phase 2 (20 Dec 2026): sector-appropriate valuation, deterministic checks, one verdict from Wave."""
from src import metrics, run, valuation as V, wave
from tests.test_core import fake_fin


def test_bank_never_gets_fcf_dcf():
    info = {"name": "HDFC Bank", "sector": "Financial Services", "industry": "Banks - Regional", "price": 876.45,
            "beta": 0.34, "shares_out": 1e8, "target_mean": 973, "analysts": 40}
    d = metrics.analyse_numbers(info, fake_fin())["dcf"]
    assert d["method"] == "pb_roe" and d["base"] < 1500 and d["street"]["gap_pct"] > 0
    assert any("credit cost" in f for f in d["flags"])


def test_pharma_uses_own_pe_history():
    info = {"name": "P", "sector": "Healthcare", "industry": "Drug Manufacturers", "price": 400, "shares_out": 1e8}
    d = metrics.analyse_numbers(info, fake_fin())["dcf"]
    assert d["method"] == "pe_band" and d["inputs"]["pe_anchor_source"].startswith("own")
    assert {"bear", "base", "bull"} <= set(d)


def test_routing_matches_wave():
    for sec, ind, m in (("Financial Services", "Asset Management", "pe_history"), ("Basic Materials", "Steel", "mid_cycle"),
                        ("Technology", "Software - Application", "pe_band")):
        assert V.method_v2(sec, ind) == m


def test_checks_are_deterministic_counts():
    info = {"name": "X", "sector": "Industrials", "industry": "Machinery", "price": 300, "shares_out": 1e8}
    c = metrics.analyse_numbers(info, fake_fin())["checks"]
    assert 0 < c["answered"] <= 7 and 0 <= c["passed"] <= c["answered"]


def test_avoid_gets_no_buy_plan():
    rec = {"verdict": {"verdict": "AVOID", "caps": ["quality veto: fails gate: ROE 9% < 15%"]},
           "technicals": {"swing": {"setup": "ready", "entry": 100, "stop": 95, "target": 110}}}
    run._gate_plan(rec)
    assert rec["technicals"]["swing"]["setup"] == "avoid" and "entry" not in rec["technicals"]["swing"]
    rec = {"verdict": {"verdict": "BUY"}, "technicals": {"swing": {"setup": "ready", "entry": 100}}}
    run._gate_plan(rec)
    assert rec["technicals"]["swing"]["entry"] == 100


def test_missing_wave_verdict_is_insufficient_data():
    v = wave.verdict_for("ZZZ", {"verdicts": {}, "meta": {}})
    assert v["verdict"] == "INSUFFICIENT DATA" and not wave.allows_plan(v)
    v = wave.verdict_for("AAA", {"verdicts": {"AAA": {"verdict": "WATCH", "plan": None}}, "meta": {"session_date": "2026-12-19"}})
    assert v["verdict"] == "WATCH" and v["source"]["session_date"] == "2026-12-19"


def test_vendored_valuation_matches_wave_copy():
    import hashlib, os
    wave_copy = os.path.join(os.path.dirname(__file__), "..", "..", "wave-screener", "core", "valuation.py")
    if not os.path.exists(wave_copy):           # CI runs this repo alone
        return
    body = open(os.path.join(os.path.dirname(__file__), "..", "src", "valuation.py")).read().split('"""', 2)[2].lstrip("\n")
    assert hashlib.sha1(body.encode()).hexdigest() == hashlib.sha1(open(wave_copy).read().encode()).hexdigest()
