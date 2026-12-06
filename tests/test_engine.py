"""Unit tests for indicators, costs, sizing, execution, scoring (no look-ahead) and the paper book.
Run: python -m tests.test_engine"""
import os
import tempfile
from datetime import datetime, timezone

os.environ["DATA_DIR"] = tempfile.mkdtemp()
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from screener import book, corebook, costs, rotation, execution as E, indicators as I, risk, scoring, strategy  # noqa: E402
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
    assert 98.0 <= pl["stop"] <= 98.5 and abs(pl["target"] - (100 + 2 * (100 - pl["stop"]))) < 0.02 and pl["rr"] == 2.0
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
    pos, _ = E.open_position(_order(), {"open": 100}, "d1")    # winner keeps running past the 2R objective
    for i in range(1, 40):
        c = 100 + i * 0.6
        E.step(pos, {"open": c - 0.2, "high": c + 0.5, "low": c - 0.8, "close": c}, f"d{i}")
    assert pos["status"] == "open" and pos["stop_kind"] == "trailing" and pos["last_price"] > pos["target"]
    E.step(pos, {"open": 120, "high": 120, "low": 110, "close": 111}, "dx")
    assert pos["exit_reason"] == "trailing stop" and pos["pnl_pct"] > 15
    pos, _ = E.open_position(_order(), {"open": 100}, "d1")    # dead money exits
    for i in range(1, 40):
        E.step(pos, {"open": 100.5, "high": 101, "low": 99.5, "close": 100.6}, f"d{i}")
        if pos["status"] == "closed":
            break
    assert pos["exit_reason"].startswith("no follow-through") and pos["sessions"] == C.STALE_SESSIONS


def test_pullback_trigger():
    row = pd.Series({"score": 70, "bo20": False, "close": 104, "open": 102, "sma50": 98, "ema20": 102.5, "ema50": 99,
                     "sma200": 90, "sma200_slope": 0.03, "lo3": 101.8, "rsi": 52, "phigh": 103.5, "close_pos": 0.8,
                     "stretch": 0.015, "vol_x": 0.9})
    ok, why, setup = scoring.trigger_ok(row, False, C.SCORE_BUY)
    assert ok and setup == "pullback", why
    ok, why, _ = scoring.trigger_ok(row.copy().replace({103.5: 105.0}), False, C.SCORE_BUY)
    assert not ok and "reversal" in why
    bo = row.copy(); bo["bo20"] = True; bo["score"] = 80; bo["vol_x"] = 2.0
    assert scoring.trigger_ok(bo, False, C.SCORE_BUY)[2] == "breakout"


def test_corebook():
    p, n50, _ = market(n=300, n_stocks=3, seed=9)
    cal = list(n50.index)
    d = [str(x.date()) for x in cal]
    good = {"S00": True}
    q = lambda s: (good.get(s, True), [] if good.get(s, True) else ["ROE 9% < 15%"])  # noqa: E731
    b = corebook.load()
    b = corebook.update(b, p, cal[:-5], [{"symbol": "S00", "name": "S00", "close": 100}], q, d[-6])
    assert len(b["pending"]) == 1
    b = corebook.update(b, p, cal[:-4], [], q, d[-5])
    assert b["open"] and b["open"][0]["entry_date"] == d[-5]
    good["S00"] = False
    for k in (-3, -2, -1):
        b = corebook.update(b, p, cal[:k], [], q, d[k - 1])
    assert b["open"][0]["fails"] == 3 and b["open"][0]["exit_pending"].startswith("quality failed")
    b = corebook.update(b, p, cal, [], q, d[-1])
    assert b["closed"] and b["closed"][0]["exit_date"] == d[-1]   # executed at the next open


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


def test_rotation():
    row = pd.Series({"A": 3.0, "B": 2.5, "C": 2.0, "D": 1.5, "E": 1.0, "F": np.nan})
    tg, rank = rotation.targets(row, ["E"], n=2, buffer=2.0)
    assert tg == ["A", "B"] and rank["E"] == 5          # E ranks 5 > 2x2 -> dropped
    tg, _ = rotation.targets(row, ["D"], n=2, buffer=2.0)
    assert tg == ["D", "A"]                               # D ranks 4 <= 4 -> kept (less churn)
    p, n50, _ = market(n=400, n_stocks=12, seed=4)
    old = C.MIN_TURNOVER_CR; C.MIN_TURNOVER_CR = 0
    try:
        cal = [str(d.date()) for d in n50.index]
        st = rotation.new_state(1_000_000)
        sub = {k: v[v.index <= n50.index[-3]] for k, v in p.items()}
        st, _ = rotation.live_update(st, sub, n50, cal[-3])
        assert st["pending"] and not st["pos"]                 # queued at the close, nothing bought yet
        assert st["_new_signal"] and st["pending"]["orders"]["buy"]   # explicit order list for the email
        st, _ = rotation.live_update(st, p, n50, cal[-1])
        assert st["pos"] and st["pending"] is None and all(v["date"] == cal[-2] for v in st["pos"].values())
        led = st["ledger"]
        assert led and all(x["side"] == "BUY" and x["signal_date"] == cal[-3] and x["date"] == cal[-2] for x in led)
        assert len(st["rebalances"]) == 1 and st["rebalances"][0]["bought"]
        h = len(st["history"])
        st, _ = rotation.live_update(st, p, n50, cal[-1])     # idempotent re-run
        assert len(st["history"]) == h
    finally:
        C.MIN_TURNOVER_CR = old


def test_longterm_book():
    from screener import longterm
    from types import SimpleNamespace as NS
    p, n50, _ = market(n=300, n_stocks=6, seed=7)
    syms = list(p)
    cal = [str(d.date()) for d in n50.index]
    good = {"returnOnEquity": 0.25, "debtToEquity": 10, "earningsGrowth": 0.2, "revenueGrowth": 0.15,
            "profitMargins": 0.15, "marketCap": 5e10, "trailingPE": 18, "heldPercentInsiders": 0.5}
    funds = {s: dict(good) for s in syms}
    funds[syms[1]]["trailingPE"] = 90                       # expensive -> not a buy
    funds[syms[2]]["debtToEquity"] = 200                    # leveraged -> not a buy
    meta = {s: NS(industry="Tools", name=s) for s in syms}
    old_cap = longterm.MAX_PER_INDUSTRY; longterm.MAX_PER_INDUSTRY = 99
    spe = {"Tools": 25}
    rows = [{"symbol": s, "fund": funds[s], "industry": "Tools", "tech": {"close": 100, "s200": 95}} for s in syms]
    cands = longterm.rank(rows, spe)
    names = [c["symbol"] for c in cands]
    assert syms[1] not in names and syms[2] not in names and len(names) == 4
    cyc = [{**rows[0], "industry": "Metals & Mining"}, {**rows[0], "symbol": "PSB", "industry": "Financial Services",
           "fund": {**good, "heldPercentInsiders": 0.8, "longName": "Some State Bank"}}]
    assert longterm.rank(cyc, {"Metals & Mining": 25, "Financial Services": 25}) == []   # cyclicals and state-run lenders skipped
    st = longterm.R.new_state(500000) | {"strikes": {}}
    sub = {k: v[v.index <= n50.index[-3]] for k, v in p.items()}
    st = longterm.live_update(st, sub, n50[n50.index <= n50.index[-3]], cal[-3], cands, funds, meta, spe)
    assert st["_new_signal"] and len(st["pending"]["orders"]["buy"]) == 4 and not st["pos"]
    st = longterm.live_update(st, p, n50[n50.index <= n50.index[-2]], cal[-2], cands, funds, meta, spe)
    assert len(st["pos"]) == 4 and st["pending"] is None    # bought at the next open, no refill outside a review
    assert all(x["side"] == "BUY" for x in st["ledger"])
    victim = names[0]
    funds[victim]["returnOnEquity"] = 0.05                  # thesis breaks; needs repeated sessions, not one bad read
    st = longterm.live_update(st, p, n50, cal[-1], cands, funds, meta, spe)
    assert st["strikes"][victim] == 1 and not st.get("pending")
    old = C.LT_FAIL_SESSIONS; C.LT_FAIL_SESSIONS = 1
    try:
        st["history"].pop(); st = longterm.live_update(st, p, n50, cal[-1], cands, funds, meta, spe)
        assert st["pending"] and st["pending"]["orders"]["sell"][0]["symbol"] == victim
    finally:
        C.LT_FAIL_SESSIONS = old
        longterm.MAX_PER_INDUSTRY = old_cap


def test_history_pack():
    import numpy as np
    from screener import history
    idx = pd.date_range("2021-12-01", periods=1250, freq="B", tz="Asia/Kolkata")
    df = pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.5, "Volume": 1000,
                       "Dividends": 0.0, "Stock Splits": 0.0}, index=idx)
    df.iloc[300, 5] = 4.5
    df.iloc[800, 6] = 2.0
    df.iloc[5, 0] = np.nan
    r = history.pack("T", df, {"exDividendDate": 1767225600}, [])
    assert len(r["t"]) == 1250 and r["t"][0] == 18962          # IST-midnight bars keep their own calendar day
    assert r["div"] == [[str(idx[300].date()), 4.5]] and r["spl"] == [[str(idx[800].date()), 2.0]]
    assert r["o"][5] == 100.5 and r["ev"]["ex_div"] == "2026-01-01"
    assert history.tag("XYZ declares 1:1 bonus issue") == "Bonus" and history.tag("Nothing here") is None


def test_history_build_carryover():
    import json as _json
    from screener import history
    idx = pd.date_range("2025-01-01", periods=30, freq="B", tz="Asia/Kolkata")
    df = pd.DataFrame({"Open": 10.0, "High": 11.0, "Low": 9.0, "Close": 10.5, "Volume": 5,
                       "Dividends": 0.0, "Stock Splits": 0.0}, index=idx)
    with tempfile.TemporaryDirectory() as td:
        prev, out = os.path.join(td, "prev"), os.path.join(td, "out")
        os.makedirs(os.path.join(prev, "h"))
        old_news = [{"title": "Old but recent", "iso": "2999-01-01", "date": "x"}, {"title": "Stale", "iso": "2000-01-01"}]
        with open(os.path.join(prev, "h", "BBB.json"), "w") as fh:
            _json.dump({"news": old_news, "fin": {"years": ["2025"], "revenue": [1], "_ts": 9e18}}, fh)
        saved = (history._prices_5y, history._news, history._fin, history._priority, C.HIST_NEWS_DAYS)
        history._prices_5y = lambda syms: {s: df for s in syms}
        history._news = lambda item: (item[0], [{"title": item[0] + " fresh", "iso": "2999-01-02"}])
        history._fin = lambda sym: (sym, {"years": ["2026"], "revenue": [2]})
        history._priority = lambda: ["AAA"]
        C.HIST_NEWS_DAYS = 10 ** 6                       # only priority stocks get fresh news today
        try:
            idx_ = history.build(out, symbols=["AAA", "BBB"], prev_dir=prev)
        finally:
            history._prices_5y, history._news, history._fin, history._priority, C.HIST_NEWS_DAYS = saved
        a = _json.load(open(os.path.join(out, "h", "AAA.json")))
        b = _json.load(open(os.path.join(out, "h", "BBB.json")))
        assert a["news"][0]["title"] == "AAA fresh" and a["fin"]["years"] == ["2026"]
        titles = [x["title"] for x in b["news"]]
        assert len(titles) <= 1 and "Stale" not in titles     # carried over yesterday's headlines, dropped old ones
        assert b["fin"]["years"] == ["2025"]                   # recent financials reused, not refetched
        assert idx_["AAA"]["fin"] and idx_["BBB"]["fin"]


def test_watch_alerts():
    from datetime import date
    from screener import watch
    v2 = {"rotation": {"holdings": [{"symbol": "AAA"}], "ranking": [{"symbol": "ZZZ"}] * 45 + [{"symbol": "AAA"}]},
          "longterm": {"holdings": [{"symbol": "BBB", "strikes": 1, "note": "ROE fell to 9%", "pnl_pct": -32}],
                       "rules": {"fail_sessions": 3}, "pending": {"orders": {"buy": [{"symbol": "CCC"}]}}}}
    res_ts = datetime(2026, 12, 9, 10, tzinfo=timezone.utc).timestamp()
    rows = [{"symbol": "AAA", "fund": {"earningsTimestamp": res_ts}, "tech": {"close": 100, "hi52": 100, "lo52": 50, "chg_1d": 6}},
            {"symbol": "BBB", "fund": {}, "tech": {"close": 60, "hi52": 100, "lo52": 60, "chg_1d": -1}},
            {"symbol": "CCC", "fund": {}, "tech": {"close": 10, "hi52": 20, "lo52": 5, "chg_1d": 0}}]
    kinds = {(a["symbol"], a["kind"]) for a in watch.collect(v2, rows, today=date(2026, 12, 7))}
    assert {("AAA", "Results soon"), ("AAA", "New 52-week high"), ("AAA", "Big move"), ("AAA", "Rotation will sell"),
            ("BBB", "New 52-week low"), ("BBB", "Long-term thesis weakening"), ("BBB", "Near the long-term safety net")} <= kinds
    assert not any(s == "CCC" for s, _ in kinds)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok ", name)
    print("ALL UNIT TESTS PASSED")
