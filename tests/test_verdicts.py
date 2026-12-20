"""Acceptance tests for the single-verdict system (Phases 1-4 and 6, 20 Dec 2026).

The live-snapshot tests replay the published docs/data.json + docs/series.json (a read-only copy) through the new
engine, so every defect found in the 20 Dec live recheck is pinned by a test that fails if it comes back.
"""
import json
import math
import os

import numpy as np
import pytest

from core import confluence as CF, elliott, sanity, validate, valuation as V
from screener import verdict_alerts, verdicts as VE

COVERAGE = "HDFCBANK DATAPATTNS GROWW PETRONET HFCL ARIES NESTLEIND NUVAMA BHARTIARTL INFY SUNPHARMA MUTHOOTFIN".split()
BULLISH = ("BUY", "ACCUMULATE", "CORE-HOLD")


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _replay(rows, series, block_buy):
    out = {}
    for r in rows:
        o = series.get(r["symbol"])
        out[r["symbol"]] = CF.evaluate(r, {"h": o["h"], "l": o["l"], "c": o["c"]} if o else None, {"block_buy": block_buy})
    return out


@pytest.fixture(scope="module")
def live():
    """Frozen 19 Dec 2026 snapshot (the rows from the live recheck). Named-stock expectations run here, so they never
    break when tomorrow's data changes; engine invariants also run on today's published file (see `today`)."""
    snap = json.load(open(os.path.join(ROOT, "tests", "fixtures", "snapshot_2026-12-19.json")))
    rows = {r["symbol"]: r for r in snap["rows"]}
    return {"rows": rows, "v": _replay(snap["rows"], snap["series"], snap["freshness"]["block_buy"]), "snap": snap}


@pytest.fixture(scope="module")
def today():
    """Whatever docs/data.json holds right now - only invariants are tested on it."""
    d = json.load(open(os.path.join(ROOT, "docs", "data.json")))
    try:
        s = json.load(open(os.path.join(ROOT, "docs", "series.json")))
    except (OSError, ValueError):
        s = {}
    rows = {r["symbol"]: r for r in d["stocks"]}
    return {"rows": rows, "v": _replay(d["stocks"], s, (d.get("freshness") or {}).get("block_buy"))}


# ---------------------------------------------------------------- defect 1: one verdict, no contradictions
@pytest.mark.parametrize("src", ["live", "today"])
def test_no_bullish_verdict_on_failed_gate_or_missing_data(src, request):
    x = request.getfixturevalue(src)
    bad = [s for s, v in x["v"].items() if v["verdict"] in BULLISH and
           (x["rows"][s]["gate_status"] != "pass" or (x["rows"][s].get("dq") or {}).get("status", "ok") != "ok")]
    assert not bad, f"bullish verdict despite failed gate / bad data: {bad[:10]}"


def test_sunpharma_centum_akums_no_longer_buy(live):
    assert live["v"]["SUNPHARMA"]["verdict"] == "AVOID"                       # fails gate, RSI 78
    for s in ("CENTUM", "AKUMS"):                                           # BAND=BUY + insufficient data
        assert live["v"][s]["verdict"] == "INSUFFICIENT DATA" and live["v"][s]["plan"] is None


def test_every_verdict_is_from_the_allowed_set(live):
    assert {v["verdict"] for v in live["v"].values()} <= set(CF.VERDICTS)


# ---------------------------------------------------------------- defect 2: extension
@pytest.mark.parametrize("src", ["live", "today"])
def test_extended_rows_never_get_a_fresh_buy(src, request):
    x = request.getfixturevalue(src)
    for s, v in x["v"].items():
        m, t = x["rows"][s].get("m") or {}, x["rows"][s]["t"]
        if (m.get("rsi") or 0) > 75 or (t.get("ext50") or 0) > 25:
            assert v["verdict"] not in ("BUY", "ACCUMULATE", "CORE-HOLD", "WATCH"), (s, v["verdict"])


def test_warm_rsi_is_a_trend_penalty():
    row = {"t": {"close": 120, "s50": 110, "s150": 100, "s200": 95, "trend_ok": True, "rs": 90}, "m": {"rsi": 72, "adx": 30}}
    s, why = CF.trend(row)
    assert s == 1 and "timing penalty" in why                                # 2 for the stack, -1 for RSI 72
    row["m"]["rsi"] = 60
    assert CF.trend(row)[0] == 2


def test_string_false_is_not_extended():
    assert CF._bool("False") is False and CF._bool("True") is True


# ---------------------------------------------------------------- defect 3: one validation layer
def test_kiri_one_off_profit_is_removed_everywhere():
    raw = {"KIRIINDUS": {"profitMargins": 5.61, "returnOnEquity": 1.15, "trailingPE": 0.5057, "trailingEps": 900,
                         "marketCap": 3.03e10, "totalRevenue": 1.4e10, "revenueGrowth": 0.399}}
    clean, unv = validate.clean_all(raw, {"KIRIINDUS": 473.75})
    for k in ("profitMargins", "returnOnEquity", "trailingPE", "trailingEps"):
        assert clean["KIRIINDUS"][k] is None and k in unv["KIRIINDUS"]
    assert clean["KIRIINDUS"]["revenueGrowth"] == 0.399


def test_growth_outliers_are_not_meaningful():
    c = sanity.check({"revenueGrowth": 2118.95, "earningsGrowth": 116.0})                 # SIGMAADV, STLTECH
    assert c["clean"]["revenueGrowth"] is None and "not meaningful" in c["unverified"]["revenueGrowth"]
    assert c["clean"]["earningsGrowth"] is None
    assert validate.growth(1e5, 2.1e9)[0] is None and validate.growth(-3, 5)[0] is None
    assert validate.growth(100, 120)[0] == pytest.approx(0.2)


def test_live_fundamentals_file_has_no_implausible_value_after_cleaning():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    funds = json.load(open(os.path.join(root, "data", "fundamentals.json")))
    clean, _ = validate.clean_all(funds)
    for s, f in clean.items():
        if not f:
            continue
        for k, (lo, hi, _label) in sanity.RANGES.items():
            v = f.get(k)
            assert v is None or lo <= v <= hi, (s, k, v)


# ---------------------------------------------------------------- defect 4: coverage
def test_coverage_symbols_scored_or_explained(live):
    for s in COVERAGE:
        assert s in live["v"], f"{s} missing from the universe"
        v = live["v"][s]
        assert v["verdict"] in CF.VERDICTS
        if not live["rows"][s].get("m"):                                     # unscored must say why
            assert any("momentum score" in c or "data" in c for c in v["caps"]), (s, v["caps"])
        if v["verdict"] in ("AVOID", "INSUFFICIENT DATA"):
            assert v["caps"] or v["total"] < 0, (s, "no reason given")


def test_aries_unscored_reason():
    row = {"symbol": "ARIES", "gate_status": "fail", "gate_fails": ["too small / illiquid"], "coverage": 100,
           "f": {}, "t": {"close": 300}, "m": None, "unscored_reason": "not eligible: median turnover below Rs 10 Cr/day"}
    v = CF.evaluate(row)
    assert v["verdict"] == "AVOID" and any("turnover" in c for c in v["caps"])


# ---------------------------------------------------------------- defect 5: missing fundamentals never GREEN
def test_missing_fundamentals_is_insufficient_not_green():
    row = {"symbol": "X", "gate_status": "insufficient", "gate_fails": ["insufficient data: no fundamentals"],
           "coverage": 0, "f": {}, "t": {"close": 100, "s50": 90, "s150": 85, "s200": 80, "trend_ok": True, "rs": 95,
                                         "atr": 2}, "m": {"score": 90, "rsi": 60, "adx": 30}}
    assert CF.evaluate(row)["verdict"] == "INSUFFICIENT DATA"


def test_longterm_note_unverified_when_no_data():
    from screener import longterm
    src = open(longterm.__file__).read()
    assert "UNVERIFIED: fundamentals missing" in src


# ---------------------------------------------------------------- defect 6: freshness
def test_stale_session_blocks_buy():
    row = _strong_row()
    assert CF.evaluate(row, _impulse())["verdict"] == "BUY"
    v = CF.evaluate(row, _impulse(), {"block_buy": True})
    assert v["verdict"] == "WATCH" and any("stale" in c for c in v["caps"])


def test_published_books_still_reconcile(live):
    from screener import integrity
    b = live["snap"]["books"]                                  # the 19 Dec figures from the live recheck
    assert b["rotation"]["equity"] == 514227 and b["rotation"]["return_pct"] == 2.85
    assert b["longterm"]["equity"] == 483108 and b["longterm"]["return_pct"] == -3.38
    for name in ("rotation_book", "longterm_book"):            # today's books: ledger must reconcile to the rupee
        errors, _ = integrity.validate(json.load(open(os.path.join(ROOT, "data", f"{name}.json"))))
        assert not errors, (name, errors)


# ---------------------------------------------------------------- Phase 2: valuation
def test_bank_is_never_valued_by_fcf_dcf():
    v = V.fair_value({"price": 876.45, "sector": "Financial Services", "industry": "Banks - Regional", "bvps": 394.8,
                      "roe": 0.11, "street": {"mean": 973, "n": 40}})
    assert v["method"] == "pb_roe" and v["fair"]["base"] < 1500                 # was Rs 3,026 from a DCF
    assert any("credit cost" in u for u in v["unverified"]) and v["street"]["gap_pct"] == pytest.approx(11.0, abs=0.1)


@pytest.mark.parametrize("sector,industry,method", [
    ("Financial Services", "Asset Management", "pe_history"), ("Healthcare", "Drug Manufacturers", "pe_band"),
    ("Technology", "Information Technology Services", "pe_band"), ("Basic Materials", "Steel", "mid_cycle"),
    ("Industrials", "Aerospace & Defense", "pe_band"), ("Communication Services", "Telecom Services", "pe_band")])
def test_sector_routing(sector, industry, method):
    assert V.method_v2(sector, industry) == method


def test_every_fair_value_shows_its_working():
    v = V.fair_value({"price": 2170.8, "sector": "Healthcare", "industry": "Drug Manufacturers", "eps": 46.6,
                      "fwd_eps": 65.2, "rev_growth": 0.12, "sector_pe": 38.3, "street": {"mean": 2107, "n": 33}})
    assert v["meaningful"] and {"bear", "base", "bull"} <= set(v["fair"]) and v["inputs"]["pe_anchor_source"]
    assert v["street"]["model_vs_street_pct"] is not None and v["unverified"]


def test_avoid_gets_no_plan():
    row = _strong_row()
    row["gate_status"], row["gate_fails"] = "fail", ["ROE 9% < 15%"]
    v = CF.evaluate(row, _impulse())
    assert v["verdict"] == "AVOID" and v["plan"] is None


# ---------------------------------------------------------------- Phase 3: confluence rules
def test_buy_needs_three_pillars_and_no_minus_two():
    row = _strong_row()
    v = CF.evaluate(row, _impulse())
    assert v["verdict"] == "BUY" and v["positive"] >= 3 and min(v["dots"]) > -2
    p = v["plan"]
    for k in ("entry", "stop", "target1", "target2", "risk_pct", "size_hint_qty", "invalidation"):
        assert p[k] is not None
    assert p["stop"] < p["entry"] < p["target1"] <= p["target2"]


def test_veto_beats_average():
    row = _strong_row()
    row["f"].update(eps=1.0, target=None, analysts=None)   # fair value ~Rs 46 vs price 160: extreme valuation
    v = CF.evaluate(row, _impulse())
    assert v["pillars"]["valuation"]["score"] == -2 and v["positive"] >= 3
    assert v["verdict"] == "WATCH" and any("valuation at -2" in c for c in v["caps"])


def test_correlated_momentum_counts_once():
    a = _strong_row()
    b = _strong_row()
    b["t"]["vol_x"] = 9.0                                    # more volume must not add a second trend vote
    assert CF.trend(a)[0] == CF.trend(b)[0]


# ---------------------------------------------------------------- Phase 4: Elliott
def test_elliott_finds_wave_three_with_invalidation():
    v = elliott.count(*_impulse_arrays())
    assert v["status"] == "clear" and v["preferred"]["direction"] == "up"
    assert v["invalidation"] is not None and v["preferred"]["waves"]


def test_no_count_without_invalidation_and_unclear_scores_zero():
    flat = [100 + math.sin(i / 3) for i in range(200)]
    v = elliott.count([x + 0.2 for x in flat], [x - 0.2 for x in flat], flat)
    assert v["status"] == "unclear" and v["score"] == 0
    for sym_v in (elliott.count(*_impulse_arrays()),):
        if sym_v["status"] == "clear":
            assert sym_v["preferred"]["invalidation"] is not None


def test_wave_rules_reject_overlap():
    # wave 4 dipping below the wave-1 top is not an impulse
    assert elliott._try([100, 120, 110, 150, 115], 130, 1) is None
    assert elliott._try([100, 120, 110, 150, 125], 130, 1)["position"].startswith("wave 5")


def test_elliott_is_deterministic():
    a, b = elliott.count(*_impulse_arrays()), elliott.count(*_impulse_arrays())
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ---------------------------------------------------------------- Phase 6: alerts
def test_only_four_alert_kinds_and_once_per_session(tmp_path):
    v = {"AAA": {"verdict": "WATCH", "price": 100, "positive": 2, "dots": [1, 1, 0, 0, 0], "reason": "r", "caps": [],
                 "plan": None},
         "BBB": {"verdict": "BUY", "price": 50, "positive": 4, "dots": [1, 1, 1, 1, 0], "reason": "r", "caps": [],
                 "plan": {"entry": 50, "entry_type": "x", "stop": 47, "target1": 56, "target2": 59, "risk_pct": 6,
                          "invalidation": 47}},
         "CCC": {"verdict": "BUY", "price": 20, "positive": 3, "dots": [1, 1, 1, 0, 0], "reason": "r", "caps": [],
                 "plan": None},
         "DDD": {"verdict": "AVOID", "price": 9, "positive": 0, "dots": [-2, 0, 0, 0, 0], "reason": "r", "caps": [],
                 "plan": None}}
    prev = {"session": "2026-12-18", "current": {"AAA": {"verdict": "BUY"}, "DDD": {"verdict": "WATCH", "invalidation": 10},
                                                   "EEE": {"verdict": "AVOID"}}}
    chg, _ = VE.changes(prev, v, "2026-12-19")
    port = {"symbol": ["AAA", "DDD"], "bucket": ["momentum", "planned"]}
    msgs = verdict_alerts.build(v, chg, prev, port, "2026-12-19", {"stale": False})
    kinds = sorted(k.split(":")[0] for k, _ in msgs)
    assert kinds == ["buy", "chg", "chg", "inv"]                 # CCC (3 pillars) and EEE are silent
    sent = verdict_alerts.run(v, chg, prev, port, "2026-12-19", {"stale": False})
    again = verdict_alerts.run(v, chg, prev, port, "2026-12-19", {"stale": False})
    assert len(sent) == 4 and again == []


def test_first_run_seeds_silently():
    v = {"BBB": {"verdict": "BUY", "price": 50, "positive": 5, "dots": [1] * 5, "reason": "r", "caps": [], "plan": None}}
    assert verdict_alerts.build(v, {}, {}, {"symbol": []}, "2026-12-21", {"stale": False}) == []


# ---------------------------------------------------------------- helpers
def _impulse_arrays():
    legs = [(100, 130), (130, 115), (115, 175), (175, 155), (155, 160)]
    c = []
    for a, b in legs:
        c += list(np.linspace(a, b, 30))[1:] if c else list(np.linspace(a, b, 30))
    c = [float(x) for x in c] + [158.0] * 0
    return [x * 1.005 for x in c], [x * 0.995 for x in c], c


def _impulse():
    h, lo, c = _impulse_arrays()
    return {"h": h, "l": lo, "c": c}


def _strong_row():
    return {"symbol": "TEST", "name": "Test Ltd", "industry": "Healthcare", "gate_status": "pass", "gate_fails": [],
            "coverage": 100, "unverified": {},
            "f": {"roe": 0.25, "de": 10, "fcf": 1e9, "npm": 0.15, "eps": 5.0, "eps_g": 0.25, "rev_g": 0.2,
                  "target": 200, "analysts": 10, "rating": "strong_buy", "sector_pe": 40, "bv": 30},
            "t": {"close": 160.0, "s50": 150, "s150": 135, "s200": 125, "trend_ok": True, "rs": 92, "ext50": 6.7,
                  "breakout": True, "vol_x": 2.0, "atr": 3.0, "hi52": 176},
            "m": {"score": 88, "rsi": 63, "adx": 31}, "dq": {"status": "ok"}}
