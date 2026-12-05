"""Offline smoke test: fake prices/fundamentals/news, real pipeline. Run: python -m tests.test_offline"""
import os
import tempfile

import numpy as np
import pandas as pd

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DOCS_DIR"] = os.path.join(os.environ["DATA_DIR"], "docs")
os.environ["PUBLISH_HOLDINGS"] = "true"
os.environ["PORTFOLIO_CSV"] = ("symbol,qty,buy_price,bucket,buy_date\n"
                              "WAVE1,100,50,momentum,2026-10-01\nFALL1,50,900,momentum,2026-09-01\n"
                              "QUAL1,40,90,core,2026-01-15\n")

import run  # noqa: E402
from screener import ai, data, news  # noqa: E402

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
data.load_prices = lambda syms, period="14mo": {
    **{s: series(SPEC[s][0], breakout=SPEC[s][1]) for s in syms if s in SPEC}, "^NSEI": series(0.0006)}
data.load_fundamentals = lambda syms, force=False: {
    s: {"longName": f"{s} Ltd", "sector": "Industrials", "returnOnEquity": SPEC[s][2], "debtToEquity": SPEC[s][3],
        "earningsGrowth": SPEC[s][4], "revenueGrowth": 0.1, "profitMargins": 0.15, "marketCap": 5e10,
        "trailingPE": 30} for s in syms if s in SPEC}
news.news_for = lambda rows: [r.setdefault("news", [{"title": f"{r['symbol']} wins order", "link": "#", "date": "04 Dec"}]) for r in rows]
news.market_headlines = lambda: []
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
assert os.path.exists(os.path.join(os.environ["DOCS_DIR"], "index.html"))
for r in res["momentum"]:
    assert r["plan"]["max_loss"] <= 7500 + 1, r["plan"]
assert "FLAG1" not in [r["symbol"] for r in res["core"]]
import shutil; shutil.copy(os.path.join(os.environ["DOCS_DIR"], "index.html"), "/tmp/preview.html")
print("ALL CHECKS PASSED ->", os.path.join(os.environ["DOCS_DIR"], "index.html"))
