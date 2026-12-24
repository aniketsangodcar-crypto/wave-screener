import numpy as np
import pandas as pd

from src import metrics, technicals


def fake_fin():
    return {
        "years": [2021, 2022, 2023, 2024, 2025],
        "revenue": [1000e7, 1150e7, 1300e7, 1500e7, 1700e7],
        "cogs": [550e7, 630e7, 700e7, 800e7, 900e7],
        "sga": [150e7] * 5, "opex": [None] * 5,
        "ebit": [200e7, 240e7, 290e7, 340e7, 400e7],
        "ebitda": [260e7, 305e7, 360e7, 415e7, 480e7],
        "interest": [20e7, 20e7, 18e7, 15e7, 12e7],
        "tax": [45e7, 55e7, 68e7, 80e7, 96e7],
        "pretax": [180e7, 220e7, 272e7, 325e7, 388e7],
        "net_income": [135e7, 165e7, 204e7, 245e7, 292e7],
        "eps": [13.5, 16.5, 20.4, 24.5, 29.2],
        "shares": [10e7] * 5,
        "dna": [60e7, 65e7, 70e7, 75e7, 80e7],
        "total_debt": [300e7, 280e7, 250e7, 200e7, 150e7],
        "cash": [100e7, 120e7, 150e7, 200e7, 260e7],
        "equity": [900e7, 1050e7, 1220e7, 1420e7, 1650e7],
        "total_assets": [1500e7] * 5,
        "cfo": [180e7, 210e7, 260e7, 300e7, 350e7],
        "capex": [-60e7, -70e7, -80e7, -90e7, -100e7],
        "dividends": [-30e7, -35e7, -40e7, -50e7, -60e7],
        "buybacks": [None, None, None, None, -20e7],
        "acquisitions": [None] * 5, "debt_repaid": [-20e7, -20e7, -30e7, -50e7, -50e7], "debt_issued": [None] * 5,
        "year_end_price": [300, 380, 420, 550, 700],
    }


INFO = {"name": "Test Co", "sector": "Industrials", "industry": "Cement", "price": 750, "market_cap": 750 * 10e7,
        "beta": 0.9, "pe": 25.7, "insiders_pct": 0.55, "institutions_pct": 0.25, "dividend_yield": 0.008,
        "shares_out": 10e7, "summary": "Makes cement."}


def test_financial_sector_does_not_score_roic():
    q = metrics.q5_roic(dict(INFO, sector="Financial Services", industry="Capital Markets"), fake_fin())
    assert q["roic"] is None and q["wacc"] is None and q["beats"] is None and q["roe"] is not None


def test_promoter_holding_is_not_inferred_from_yahoo_insiders():
    q = metrics.q8_insiders(dict(INFO, yahoo_insiders_pct=0.6), {})
    assert q["insider_pct"] is None
    assert any("not a substitute" in f for f in q["flags"])


def test_growth_and_roic():
    n = metrics.analyse_numbers(INFO, fake_fin())
    assert n["q4"]["consistent"] and 13 < n["q4"]["revenue_cagr"] < 15
    assert n["q5"]["beats"] and n["q5"]["roic"] > n["q5"]["wacc"]
    assert n["q6"]["verdict"] == "net cash"
    assert n["q7"]["fcf_conversion"] == 86 and n["q7"]["verdict"] == "ok"
    assert n["q10"]["pe_hist_median"] == 22.4


def test_cost_per_100_adds_up():
    c = metrics.cost_per_100(fake_fin())
    assert abs(sum(x["per_100"] for x in c["items"]) - 100) < 6
    assert c["items"][0]["per_100"] == round(900 / 1700 * 100, 1)


def test_dcf_order():
    d = metrics.dcf(INFO, fake_fin())
    assert d["bear"] < d["base"] < d["bull"]


def test_missing_data_flags_not_crash():
    fin = {k: [None] * 5 if k != "years" else [2021, 2022, 2023, 2024, 2025] for k in fake_fin()}
    n = metrics.analyse_numbers({"name": "X"}, fin)
    assert n["q6"]["flags"] and n["q7"]["flags"] and "base" not in n["dcf"]


def make_box_series():
    up = np.linspace(100, 150, 120)
    cycle = [147, 144, 140, 138, 140, 144, 147, 145, 141, 139, 141, 145]
    box = np.array((cycle * 4)[:40], dtype=float)  # range 138-147, lowest low first
    bo = np.array([150, 153, 155])
    close = np.concatenate([up, box, bo])
    idx = pd.bdate_range("2025-01-01", periods=len(close))
    df = pd.DataFrame({"Open": close, "High": close * 1.005, "Low": close * 0.995, "Close": close,
                       "Volume": np.r_[np.full(len(close) - 3, 1e5), [3e5, 2e5, 2e5]]}, index=idx)
    return df


def test_darvas_risk_and_target_use_final_entry():
    sw = technicals.analyse(make_box_series())["swing"]
    assert round((sw["entry"] - sw["stop"]) / sw["entry"] * 100, 1) == sw["risk_pct"]
    assert sw["target"] == round(sw["entry"] + 2 * (sw["entry"] - sw["stop"]), 2)


def test_darvas_breakout_detected():
    df = make_box_series()
    res = technicals.analyse(df)
    assert res["darvas"]["last_break"]["type"] == "breakout"
    assert res["darvas"]["status"] == "fresh breakout"
    assert res["swing"]["entry"] and res["swing"]["stop"] < res["swing"]["entry"] < res["swing"]["target"]


def test_in_box_before_breakout():
    df = make_box_series().iloc[:-3]
    res = technicals.analyse(df)
    assert res["darvas"]["status"] == "in box"
    assert res["darvas"]["bottom"] < res["close"] < res["darvas"]["top"] * 1.001


def test_snowflake_dividend_scale():
    n = metrics.analyse_numbers(INFO, fake_fin())
    assert n["snowflake"]["dividend"] == 2


def test_model_picker(monkeypatch):
    from src import ai, config
    class R:
        def json(self):
            return {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]}
                               for n in ["gemini-3.0-flash", "gemini-3.0-flash-lite", "gemini-3.1-flash-preview", "gemini-3.0-pro"]]}
    monkeypatch.setattr(ai.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(config, "GEMINI_KEY", "x")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-2.5-flash")
    ai._MODEL = None
    assert ai.pick_model() == "gemini-3.0-flash"
    ai._MODEL = None


def test_ev_fcf_near_zero_fcf_is_dropped():
    fin = fake_fin()
    fin["cfo"] = [100e7, 100e7, 100e7, 100e7, 100.1e7]
    fin["capex"] = [-99.9e7] * 5
    n = metrics.q10_valuation(INFO, fin)
    assert n["ev_fcf"] is None


def test_gemini_retries_then_falls_back(monkeypatch):
    from src import ai, config
    calls = []

    class Resp:
        def __init__(self, code, body=None):
            self.status_code, self._b = code, body
        def raise_for_status(self):
            pass
        def json(self):
            return self._b

    def post(url, **k):
        calls.append(url)
        if "main-flash" in url:
            return Resp(503)
        return Resp(200, {"candidates": [{"content": {"parts": [{"text": '{"q1": "ok"}'}]}}]})
    monkeypatch.setattr(ai.requests, "post", post)
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    monkeypatch.setattr(ai, "_alt_models", lambda: ["backup-flash"])
    monkeypatch.setattr(config, "GEMINI_KEY", "x")
    ai._MODEL = "main-flash"
    assert ai.gemini("hi") == {"q1": "ok"}
    assert sum("main-flash" in c for c in calls) == 3 and "backup-flash" in calls[-1]
    ai._MODEL = None
