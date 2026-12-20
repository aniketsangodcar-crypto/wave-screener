import json
"""Offline smoke test: fake prices/fundamentals/news, real pipeline. Run: python -m tests.test_offline"""
import os
import tempfile

import numpy as np
import pandas as pd

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DOCS_DIR"] = os.path.join(os.environ["DATA_DIR"], "docs")
os.makedirs(os.environ["DOCS_DIR"], exist_ok=True)
os.environ["PUBLISH_HOLDINGS"] = "true"
os.environ["COVERAGE_SYMBOLS"] = "WAVE1,FALL1"     # the synthetic universe's own coverage list
os.environ["TA_WATCHLIST_URL"] = "http://127.0.0.1:9/none"   # offline: feed unavailable
os.environ["AS_OF"] = "2026-12-04T18:00:00+05:30"   # the synthetic market ends on this session
os.environ["GITHUB_EVENT_NAME"] = "workflow_dispatch"
os.environ["MIN_TURNOVER_CR"] = "0"
os.environ["PRIVATE_PASSWORD"] = "test-pass-123"
os.environ["SEND_EMAIL"] = "1"
for k, v in {"SMTP_HOST": "smtp.test", "SMTP_USER": "me@test", "SMTP_PASS": "x", "EMAIL_TO": "me@test"}.items():
    os.environ[k] = v
import smtplib
SENT = []
class FakeSMTP:
    def __init__(self, *a, **k): pass
    def starttls(self): pass
    def login(self, u, p): pass
    def sendmail(self, f, t, m): SENT.append(m)
    def quit(self): pass
smtplib.SMTP = FakeSMTP
os.environ["ALERTS"] = "1"
os.environ["PORTFOLIO_CSV"] = ("symbol,qty,buy_price,bucket,buy_date\n"
                              "WAVE1,100,50,momentum,2026-10-01\nFALL1,50,900,momentum,2026-09-01\n"
                              "QUAL1,40,90,core,2026-01-15\n")

import importlib  # noqa: E402
from screener import config as _C  # noqa: E402
importlib.reload(_C)   # conftest imported config before the env above was set; re-read it
import run  # noqa: E402
from screener import ai, data, market, news  # noqa: E402
market.financials = lambda syms, max_age_days=14: {s: {"years": ["2023", "2024", "2025", "2026"], "revenue": [100e7, 120e7, 150e7, 180e7],
                                                     "profit": [10e7, 14e7, 18e7, 24e7], "roce": [18.0, 20.5, 22.1, 24.3]} for s in syms}
news.headlines = lambda *a, **k: [{"title": "FIIs net buyers for third day", "link": "#", "date": "04 Dec"}]

rng = np.random.default_rng(7)


def series(drift, n=300, start=100, breakout=False):
    r = rng.normal(drift, 0.015, n)
    c = start * np.exp(np.cumsum(r))
    v = rng.integers(1e5, 2e5, n).astype(float)
    if breakout:
        c[-1] = c[-21:-1].max() * 1.04
        v[-1] *= 3
    idx = pd.bdate_range(end="2026-12-04", periods=n)
    return pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": v}, index=idx)


SPEC = {  # symbol: (drift, breakout, roe, de, eg)
    "WAVE1": (0.003, True, 0.25, 20, 0.3), "WAVE2": (0.0028, True, 0.18, 60, 0.2),
    "WAVE3": (0.0025, False, 0.22, 10, 0.15), "QUAL1": (0.0012, False, 0.35, 5, 0.18),
    "JUNK1": (0.004, True, 0.05, 250, -0.1), "FALL1": (-0.002, False, 0.2, 30, 0.1),
    "FLAG1": (0.003, True, 0.24, 15, 0.25),
}
for i in range(40):
    SPEC[f"FILL{i}"] = (rng.normal(0.0005, 0.001), False, 0.12, 80, 0.05)

data.load_universe = lambda: pd.DataFrame({"symbol": list(SPEC), "name": list(SPEC), "industry": "Test"})
data.load_prices = lambda syms, period="14mo", extra=None: {
    **{s: series(SPEC[s][0], breakout=SPEC[s][1]) for s in syms if s in SPEC}, "^NSEI": series(0.0006), "^CRSLDX": series(0.0007)}
data.load_fundamentals = lambda syms, force=False: {
    s: {"longName": f"{s} Ltd", "sector": "Industrials", "returnOnEquity": SPEC[s][2], "debtToEquity": SPEC[s][3],
        "earningsGrowth": SPEC[s][4], "revenueGrowth": 0.1, "profitMargins": 0.15, "marketCap": 5e10,
        "trailingPE": 30} for s in syms if s in SPEC}
news.news_for = lambda rows: [r.setdefault("news", [{"title": f"{r['symbol']} wins order", "link": "#", "date": "04 Dec"}]) for r in rows]
news.market_headlines = lambda: []
ai.call_json = lambda prompt: {"portfolio_note": "Concentrated in test stocks.", "holdings": {
    "FALL1": {"verdict": "EXIT", "summary": "Broken trend.", "institutions": "no fresh data", "risks": "more downside", "switch": "WAVE2 is stronger"},
    "WAVE1": {"verdict": "HOLD", "summary": "Trend intact.", "institutions": "no fresh data", "risks": "valuation", "switch": ""}}}
ai.review = lambda rows, m: {"market_mood": "Test mood: Nifty steady", "model": "fake",
                             "stocks": {"FLAG1": {"sentiment": -2, "red_flag": True, "flag_reason": "auditor resigned",
                                                  "catalyst": "", "one_line": "governance risk"},
                                        "WAVE1": {"sentiment": 2, "red_flag": False, "flag_reason": "",
                                                  "catalyst": "order win", "one_line": "strong order book"}}}

res = run.main()
mom = {r["symbol"] for r in res["momentum"]}
watch = {r["symbol"]: r["signal"] for r in res["watch"]}
hold = {h["symbol"]: h["action"] for h in res["holdings"]}
print("momentum:", mom, "\nwatch:", watch, "\ncore:", [r["symbol"] for r in res["core"]], "\nholdings:", hold)
assert "JUNK1" not in mom and "JUNK1" not in watch, "junk must fail the Buffett gate"
assert "FLAG1" not in mom and watch.get("FLAG1", "").startswith("AVOID"), "AI veto must block FLAG1"
assert hold["FALL1"] == "EXIT", "falling momentum holding must exit"
assert os.path.exists(os.path.join(os.environ["DOCS_DIR"], "series.json"))
for r in res["momentum"]:
    assert r["plan"]["max_loss"] <= 7500 + 1, r["plan"]
assert "FLAG1" not in [r["symbol"] for r in res["core"]]
import shutil
assert SENT and "Subject" in SENT[0], "email should be sent"
assert res["private_state"] == "ok" and res["private_enc"]["c"]
dj = open(os.path.join(os.environ["DOCS_DIR"], "data.json")).read()
assert "Concentrated in test stocks" not in dj, "private analysis must not be in plain text"
# --- one strategy: the Rs 5L rotation (swing and core books are off by default) ---
v2 = res["v2"]
assert "core" not in v2 and "book" not in v2 and "signals" not in v2, "10-lakh books must stay off"
assert "paper" not in res, "legacy book removed"
assert v2["data_quality"]["session_date"] == "2026-12-04"
# Phase 1/3: one verdict per row, BAND gone, verdicts.json published with run metadata
_pub = json.load(open(os.path.join(os.environ["DOCS_DIR"], "data.json")))
_vj = json.load(open(os.path.join(os.environ["DOCS_DIR"], "verdicts.json")))
assert _vj["meta"]["session_date"] == "2026-12-04" and _vj["meta"]["built_at"]
for _r in _pub["stocks"]:
    assert "band" not in (_r.get("m") or {}), _r["symbol"]
    assert _r["verdict"]["verdict"] in ("BUY", "ACCUMULATE", "CORE-HOLD", "WATCH", "EXTENDED-WAIT", "AVOID", "INSUFFICIENT DATA")
    assert _r["signal"].split(" - ")[0] == _r["verdict"]["verdict"], (_r["symbol"], _r["signal"])
    assert _vj["verdicts"][_r["symbol"]]["verdict"] == _r["verdict"]["verdict"]
    assert not isinstance(_r["t"].get("extended"), str)
assert _vj["verdicts"]["FLAG1"]["verdict"] not in ("BUY", "ACCUMULATE"), "AI red flag must cap the verdict"
print("verdicts:", {k: v["verdict"] for k, v in _vj["verdicts"].items() if not k.startswith("FILL")})
rot = v2["rotation"]
print("rotation:", rot["pending"]["targets"][:5], "| orders:", len(rot["pending"]["orders"]["buy"]), "| capital:", rot["summary"]["capital"])
assert rot["summary"]["capital"] == 500000
assert rot["pending"] and rot["pending"]["orders"]["buy"], "first run queues buys for the next open"
assert "charges" in rot and "eligible" in rot
assert '"rotation"' in open(os.path.join(os.environ["DOCS_DIR"], "data.json")).read()
assert SENT and any("Rotation: sell" in m for m in SENT), "rebalance email goes out on signal day"
assert any("Wave alerts" in m for m in SENT), "daily alert email for holdings / queued buys"
from screener import private as _pv
_html = _pv.section_html([{"symbol": "X", "missing": True}], "", "now", [{"book": "Rs 5L long-term book", "since": "2026-12-04", "book_pct": 1.0, "nifty_pct": 0.5, "yours_pct": 2.0}])
assert "Your holdings vs the paper books" in _html
intel = json.load(open(os.path.join(os.environ["DOCS_DIR"], "intel.json")))
assert "holdings" in intel and all(h["status"] in ("RED", "AMBER", "GREEN") for h in intel["holdings"])
assert all(w["source"] and "as_of" in w for h in intel["holdings"] for w in h["warnings"])   # every warning is sourced
assert intel["combined"]["capital"] > 0 and "risk" in intel
print("intel:", intel["counts"], "| risk:", {k: intel["risk"].get(k) for k in ("vol_pct", "beta", "avg_corr")})
print("ALL CHECKS PASSED ->", os.path.join(os.environ["DOCS_DIR"], "index.html"))
