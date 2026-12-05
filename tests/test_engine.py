"""Unit tests for indicators, costs, sizing, execution, scoring (no look-ahead) and the paper book.
Run: python -m tests.test_engine"""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp()
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from screener import book, costs, execution as E, indicators as I, risk, scoring, strategy  # noqa: E402
from screener import config as C  # noqa: E402
from tests.synth import market  # noqa: E402


def approx(a, b, tol=1e-6):
    assert abs(a - b) <= tol, (a, b)


def test_indicators():
    s = pd.Series([44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61,
                   46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64])
    r = I.rsi(s, 14)
    assert 60 < r.iloc[14] < 75, r.iloc[14]                    # Wilder's classic example ~70
    assert r.iloc[:13].isna().all()
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert I.rsi(up).iloc[-1] == 100
    df = pd.DataFrame({"High": [10, 11, 12.0] * 10, "Low": [9, 10, 11.0] * 10, "Close": [9.5, 10.5, 11.5] * 10})
    assert I.atr(df, 3).iloc[-1] > 0
    p, n50, n500 = market(n=400, n_stocks=3)
    f = I.frame(p["S00"])
    assert f["hi20"].iloc[-1] == p["S00"]["High"].iloc[-21:-1].max()   # prior 20 highs, excludes today
    assert (f["adx"].dropna() >= 0).all() and (f["adx"].dropna() <= 100).all()


def test_costs():
    b, s = costs.order_cost(100000, "buy"), costs.order_cost(100000, "sell")
    assert 110 < b < 150 and 120 < s < 160, (b, s)              # ~0.13% each side incl. STT
    assert costs.order_cost(0, "buy") == 0


def test_risk():
    pl = risk.plan(100, 1.0, support=98.5)
    assert 98.0 <= pl["stop"] <= 98.5 and pl["target"] == 103.5
    assert risk.plan(100, 10)["stop"] == 94.0                   # capped at MAX_STOP_PCT 6%
    q = risk.size(1_000_000, 100, 98)                           # 1% risk = 10,000 / 2 = 5,000 sh, capped 15% = 1,500
    assert q == 1500
    assert risk.size(1_000_000, 100, 90) == 1000                # risk-bound
    assert risk.size(1_000_000, 100, 101) == 0


def _order(**kw):
    o = {"symbol": "X", "signal_close": 100, "stop": 97, "qty": 100, "max_risk": 1000, "atr": 1.5, "signal_date": "d0"}
    o.update(kw)
    return o


def test_execution():
    pos, why = E.open_position(_order(), {"open": 103}, "d1")
    assert pos is None and "gapped up" in why                   # entry-zone rule
    pos, why = E.open_position(_order(), {"open": 96}, "d1")
    assert pos is None and "below stop" in why
    pos, _ = E.open_position(_order(), {"open": 100}, "d1")
    approx(pos["entry_price"], 100.1, 1e-9)                     # slippage on the buy
    E.step(pos, {"open": 100, "high": 104.5, "low": 96.5, "close": 101}, "d1")
    assert pos["status"] == "closed" and pos["exit_reason"] == "initial stop"   # stop before target, same bar
    pos, _ = E.open_position(_order(), {"open": 100}, "d1")
    E.step(pos, {"open": 100, "high": 101, "low": 99.5, "close": 100.5}, "d1")
    E.step(pos, {"open": 95, "high": 96, "low": 94, "close": 95}, "d2")
    assert pos["exit_reason"] == "gap below initial stop" and pos["fills"][-1]["price"] < 95   # filled at the gap
    pos, _ = E.open_position(_order(), {"open": 100}, "d1")
    E.step(pos, {"open": 100, "high": 103.7, "low": 99.6, "close": 103.0}, "d1")
    assert pos["partial"] and pos["qty_open"] == 50 and pos["stop"] >= pos["entry_price"]
    for i in range(2, 30):
        E.step(pos, {"open": 103, "high": 103.5, "low": 102.6, "close": 103.1}, f"d{i}")
        if pos["status"] == "closed":
            break
    assert pos["exit_reason"].startswith("time exit") and pos["sessions"] == C.MAX_HOLD
    assert pos["pnl"] > 0 and pos["costs"] > 0


def test_no_lookahead():
    p, n50, n500 = market(n=700, n_stocks=25, seed=3)
    full = strategy.frames_for(p)
    cut = p[next(iter(p))].index[600]
    part = strategy.frames_for({s: df[df.index <= cut] for s, df in p.items()})
    b1, b2 = strategy.bench(n50, n500), strategy.bench(n50[n50.index <= cut], n500[n500.index <= cut])
    s1 = scoring.score(strategy.panel(full), b1).xs(cut, level=0)["score"]
    s2 = scoring.score(strategy.panel(part), b2).xs(cut, level=0)["score"]
    assert (s1 - s2).abs().max() < 1e-9, "a score must not change when future bars are added"


def test_book():
    p, n50, n500 = market(n=300, n_stocks=5, seed=5)
    cal = list(n50.index)
    b = book.load()
    sig = [{"symbol": "S01", "plan": risk.plan(float(p["S01"]["Close"].iloc[-3]), 2.0), "atr": 2.0, "score": 90, "band": "STRONG BUY"}]
    d0, d1, d2 = (str(d.date()) for d in cal[-3:])
    sub = {s: df[df.index <= cal[-3]] for s, df in p.items()}
    b = book.update(b, sub, cal, sig, "Bullish", d0)
    assert len(b["pending"]) == 1 and not b["open"]             # signal day: queued, not filled
    b = book.update(b, sub, cal, sig, "Bullish", d0)
    assert len(b["pending"]) == 1, "same signal must not be queued twice"
    b = book.update(b, p, cal, [], "Bullish", d2)
    filled = b["open"] + b["closed"]
    skipped = [x for x in b["skipped"] if x["symbol"] == "S01"]
    assert filled or skipped
    if filled:
        assert filled[0]["entry_date"] == d1 and filled[0]["signal_date"] == d0     # next-session fill
    h = len(b["history"])
    eq = b["history"][-1]["equity"]
    b = book.update(b, p, cal, [], "Bullish", d2)               # re-run same day: idempotent
    assert len(b["history"]) == h and b["history"][-1]["equity"] == eq


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok ", name)
    print("ALL UNIT TESTS PASSED")
