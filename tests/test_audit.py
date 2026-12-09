"""Regression tests for the AUDIT.md findings. python -m tests.test_audit"""
import copy
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screener import config as C, corpactions, integrity, rotation  # noqa: E402
from tests.synth import market  # noqa: E402


def _flag(name, val):
    old = getattr(C, name)
    setattr(C, name, val)
    return old


def _run_rotation(p, n50, upto):
    old = _flag("MIN_TURNOVER_CR", 0)
    try:
        cal = [str(d.date()) for d in n50.index]
        st = rotation.new_state(1_000_000)
        for i in range(-upto, 0):
            sub = {k: v[v.index <= n50.index[i]] for k, v in p.items()}
            st, _ = rotation.live_update(st, sub, n50[n50.index <= n50.index[i]], cal[i])
            st.pop("_new_signal", None)
        return st
    finally:
        C.MIN_TURNOVER_CR = old


def test_split_rescale_preserves_value():
    """A-01: a 1:5 split re-adjusts Yahoo history; the book scales quantity, keeps cost basis, does not sell."""
    st = {"pos": {"AAA": {"qty": 10, "price": 1000.0, "date": "2026-12-01", "cost_basis": 10015.0,
                          "ref": {"date": "2026-12-05", "close": 1100.0}}}}
    ev = corpactions.adjust(st, lambda s, d: 220.0, "2026-12-08")
    p = st["pos"]["AAA"]
    assert ev and p["qty"] == 50 and abs(p["price"] - 200.0) < 1e-9 and p["cost_basis"] == 10015.0
    assert p["orig_qty"] == 10 and p["orig_price"] == 1000.0
    assert abs(50 * 220.0 - 10 * 1100.0) < 1e-6                    # value identical before and after
    st2 = {"pos": {"BBB": {"qty": 9, "price": 300.0, "date": "x", "cost_basis": 2700.0, "ref": {"date": "d", "close": 300.0}}}}
    corpactions.adjust(st2, lambda s, d: 200.0, "t")              # bonus 1:2 -> 9 becomes 13.5 -> 14 (rounded)
    assert st2["pos"]["BBB"]["qty"] == 14
    st3 = {"pos": {"CCC": {"qty": 9, "price": 300.0, "date": "x", "cost_basis": 2700.0, "ref": {"date": "d", "close": 300.0}}}}
    assert not corpactions.adjust(st3, lambda s, d: 294.0, "t") and st3["pos"]["CCC"]["qty"] == 9   # 2% dividend adj: ignored
    assert not corpactions.adjust(st3, lambda s, d: 255.0, "t")   # -15%: not a split/bonus ratio -> ignored


def test_split_in_live_book_does_not_sell():
    p, n50, _ = market(n=420, n_stocks=12, seed=4)
    st = _run_rotation(p, n50, 3)
    sym = next(iter(st["pos"]))
    q, cb = st["pos"][sym]["qty"], st["pos"][sym]["cost_basis"]
    p2 = dict(p)
    df = p[sym].copy()
    df[["Open", "High", "Low", "Close"]] /= 5                         # Yahoo back-adjusts the whole history
    p2[sym] = df
    old = _flag("MIN_TURNOVER_CR", 0)
    try:
        st, _ = rotation.live_update(st, p2, n50, str(n50.index[-1].date()))
    finally:
        C.MIN_TURNOVER_CR = old
    assert st["pos"][sym]["qty"] == q * 5 and st["pos"][sym]["cost_basis"] == cb
    assert st["corp_actions"][-1]["symbol"] == sym
    assert not integrity.validate(st)[0]


def test_rotation_dq_gate():
    """A-02: with the gate on, a flagged stock cannot newly enter; a holding is never forced out by it."""
    row = pd.Series({"A": 3.0, "B": 2.5, "C": 2.0, "D": 1.5})
    tg, _ = rotation.targets(row, [], n=2, buyable={"B", "C", "D"})
    assert tg == ["B", "C"]
    tg, _ = rotation.targets(row, ["A"], n=2, buyable={"B"})
    assert tg == ["A", "B"]
    tg, _ = rotation.targets(row, [], n=2)                         # default: unchanged behaviour
    assert tg == ["A", "B"]


def test_ledger_reconciles():
    """A-03: cash == capital - buys + sells - taxes + interest, every session."""
    p, n50, _ = market(n=520, n_stocks=15, seed=11)
    st = _run_rotation(p, n50, 60)
    assert st["ledger"] and st["interest"] > 0
    e, _ = integrity.validate(st)
    assert not e, e
    assert abs(integrity.ledger_cash(st) + st["interest"] - st["cash"]) < 1


def test_backfill_interest_existing_book():
    st = {"capital": 1000.0, "cash": 101.0, "pos": {}, "ledger": [
        {"date": "2026-12-07", "side": "BUY", "symbol": "X", "qty": 1, "price": 899, "value": 899.0, "costs": 1.0}]}
    st["pos"]["X"] = {"qty": 1}
    integrity.backfill_interest(st)
    assert abs(st["interest"] - 1.0) < 1e-9 and not integrity.validate(st)[0]


def test_mark_uses_last_close():
    """A-04: a missing bar values the holding at its last close, not at its entry price."""
    p, n50, _ = market(n=420, n_stocks=12, seed=4)
    st = _run_rotation(p, n50, 3)
    sym = next(iter(st["pos"]))
    p2 = dict(p)
    p2[sym] = p[sym].iloc[:-1]                                       # Yahoo drops today's bar for one stock
    st["history"].pop()
    old = _flag("MIN_TURNOVER_CR", 0)
    try:
        st, _ = rotation.live_update(st, p2, n50, str(n50.index[-1].date()))
    finally:
        C.MIN_TURNOVER_CR = old
    want = st["cash"] + sum(q["qty"] * float((p2[s]["Close"].iloc[-1])) for s, q in st["pos"].items())
    assert abs(st["history"][-1]["equity"] - want) < 1


def test_long_term_holding_leap_year():
    """A-07: more than 12 calendar months, so 2027-03-01 -> 2028-02-29 (366 days) is still short-term."""
    assert not rotation.is_long_term("2027-03-01", "2028-02-29")
    assert not rotation.is_long_term("2027-03-01", "2028-03-01")
    assert rotation.is_long_term("2027-03-01", "2028-03-02")
    assert rotation.is_long_term("2026-01-10", "2027-01-11")


def test_tax_default_unchanged_and_carry_forward():
    """A-08: default = old rule; with the flag, a loss year is carried forward and offsets next year's gain."""
    def year(st, fy, stg, ltg):
        st["fy_gains"][str(fy)] = {"st": stg, "lt": ltg}
        rotation.accrue_and_tax(st, pd.Timestamp(f"{fy + 1}-04-01"), pd.Timestamp(f"{fy + 1}-03-31"))
    old_cash = _flag("ROT_CASH_RATE", 0.0)
    try:
        st = rotation.new_state(1_000_000)
        year(st, 2026, 100000, 0)
        assert st["taxes"][-1]["tax"] == 20000
        year(st, 2027, -50000, 300000)                               # ST loss offsets LT gain first
        assert st["taxes"][-1]["tax"] == round(0.125 * (250000 - 125000))
        year(st, 2028, -80000, 0)
        year(st, 2029, 100000, 0)
        assert st["taxes"][-1]["tax"] == 20000                       # default: the 2028 loss is lost
        old = _flag("TAX_CARRY_FORWARD", True)
        try:
            st = rotation.new_state(1_000_000)
            year(st, 2028, -80000, 0)
            year(st, 2029, 100000, 0)
            assert st["taxes"][-1]["tax"] == 4000                    # (100000 - 80000) x 20%
            assert not st.get("carry")
            year(st, 2030, 0, -50000)                                # LT loss carries, offsets only LT
            year(st, 2031, 10000, 0)
            assert st["taxes"][-1]["tax"] == 2000 and st["carry"][0]["lt"] == 50000
        finally:
            C.TAX_CARRY_FORWARD = old
    finally:
        C.ROT_CASH_RATE = old_cash


def test_integrity_refuses_bad_state():
    """D-04: a corrupted book is not written; the previous file stays, a dated backup exists."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "rotation_book.json")
        st = rotation.new_state(1000.0)
        ok, e, _ = integrity.safe_save(st, path)
        assert ok and not e
        bad = copy.deepcopy(st)
        bad["cash"] = 5000.0                                         # cash out of thin air
        ok, e, _ = integrity.safe_save(bad, path)
        assert not ok and e and "reconcile" in e[0]
        assert integrity.validate(integrity.backfill_interest(__import__("json").load(open(path))))[0] == []
        ok, e, _ = integrity.safe_save(st, path)
        assert ok and os.listdir(os.path.join(d, "backups"))


def test_strict_fills_retry():
    """A-05 (gated): no open price -> the sell waits for the next open instead of using yesterday's close."""
    st = rotation.new_state(100000.0)
    st["pos"]["X"] = {"qty": 10, "price": 100.0, "date": "2026-11-01", "cost_basis": 1001.0}
    st["cash"] = 100000.0 - 1001.0
    st["pending"] = {"signal_date": "2026-12-01", "targets": ["Y"], "invest": 1.0}
    old = _flag("ROT_STRICT_FILLS", True)
    try:
        rotation.execute(st, pd.Series({"X": np.nan, "Y": 50.0}), "2026-12-02", pd.Series({"X": 99.0, "Y": 49.0}))
        assert "X" in st["pos"] and st["pending"] and st["pending"]["retry"]
        rotation.execute(st, pd.Series({"X": 98.0, "Y": 51.0}), "2026-12-03", pd.Series({"X": 97.0, "Y": 50.0}))
        assert "X" not in st["pos"] and st["pending"] is None
    finally:
        C.ROT_STRICT_FILLS = old


def test_lt_strike_needs_new_data():
    """B-01 (gated): the same fundamentals snapshot cannot count as three failing sessions."""
    from types import SimpleNamespace as NS
    from screener import longterm
    p, n50, _ = market(n=300, n_stocks=3, seed=7)
    s0 = list(p)[0]
    st = longterm.R.new_state(500000) | {"strikes": {}}
    st["pos"][s0] = {"qty": 10, "price": float(p[s0]["Close"].iloc[-6]), "date": "2026-11-01", "cost_basis": 1.0}
    funds = {s0: {"returnOnEquity": 0.05, "_t": 111}}
    meta = {s0: NS(industry="Tools")}
    old = _flag("LT_STRIKE_ON_NEW_DATA", True)
    try:
        for i in (-3, -2, -1):
            st = longterm.live_update(st, p, n50[n50.index <= n50.index[i]], str(n50.index[i].date()), [], funds, meta, {})
        assert st["strikes"][s0] == 1
        funds[s0]["_t"] = 222
        st["history"].pop()
        st = longterm.live_update(st, p, n50, str(n50.index[-1].date()), [], funds, meta, {})
        assert st["strikes"][s0] == 2
    finally:
        C.LT_STRIKE_ON_NEW_DATA = old


def test_intel_warnings_and_risk():
    """Phase 5/6: every warning has a source and timestamp; missing fundamentals never give GREEN; risk computes."""
    import time
    from screener import intel
    p, n50, _ = market(n=420, n_stocks=6, seed=9)
    syms = list(p)
    fresh = time.time()
    funds = {syms[0]: {"returnOnEquity": 0.08, "debtToEquity": 30, "profitMargins": 0.1, "totalRevenue": 1e9,
                       "freeCashflow": -5e7, "earningsGrowth": 0.1, "_t": fresh},
             syms[1]: {"returnOnEquity": 0.25, "debtToEquity": 10, "profitMargins": 0.12, "totalRevenue": 1e9,
                       "freeCashflow": 2e8, "earningsGrowth": 0.2, "_t": fresh}}
    q0 = intel.quality_row(syms[0], funds[syms[0]], [], None)
    assert q0["cash_vs_profit"].startswith("red") and not q0["stale"]
    st0, w0 = intel.warnings_for({"symbol": syms[0], "pnl_pct": -5}, "longterm", q0, {"status": "ok"}, p[syms[0]], None, "d")
    assert st0 == "RED" and all(x["source"] and x["as_of"] is not None for x in w0)
    q2 = intel.quality_row(syms[2], {}, [], None)                 # no fundamentals at all
    st2, _ = intel.warnings_for({"symbol": syms[2], "pnl_pct": 1}, "longterm", q2, {"status": "ok"}, p[syms[2]], None, "d")
    assert st2 != "GREEN" and q2["stale"] and "ROE" in q2["missing"]
    risk = intel.portfolio_risk([{"symbol": s, "value": 1000.0} for s in syms[:4]], p, n50, 4000.0)
    assert risk["vol_pct"] > 0 and risk["beta"] is not None and abs(sum(r["risk_pct"] for r in risk["risk_contrib"]) - 100) < 1
    snaps = [{"t": 1, "roe": 0.20, "npm": 0.10, "opm": 0.15, "de": 40}, {"t": 2, "roe": 0.14, "npm": 0.07, "opm": 0.11, "de": 90}]
    assert intel._trend(snaps, None)[0] == "deteriorating"


def test_lab_control_matches_production():
    """Phase 3: the Lab's CONTROL is the production rotation, trade for trade."""
    from backtest import rotation_bt as BT
    from research import engine as RE
    p, n50, _ = market(n=900, n_stocks=30, seed=21)
    old = _flag("MIN_TURNOVER_CR", 0)
    try:
        pan = rotation.panels(p)
        sc = rotation.scores(pan[0], pan[2])
        start = sc.dropna(how="all").index[0]
        a = BT.run(pan[0], pan[1], sc, n50, start)
        b = RE.simulate(pan, n50, {}, start=start)
        assert abs(a["equity"]["equity"].iloc[-1] - b["equity"]["equity"].iloc[-1]) < 1e-6
        assert [t["symbol"] for t in a["trades"]] == [t["symbol"] for t in b["trades"]]
        assert np.allclose(sc.fillna(-9).values, RE.score(pan[0], pan[2], RE.resolve({}))[0].fillna(-9).values)
    finally:
        C.MIN_TURNOVER_CR = old


def test_telegram_messages():
    """Telegram: orders, warnings and the daily summary are sent once each; silent without secrets; long text split."""
    import requests
    from screener import telegram
    sent = []

    class R:
        status_code = 200
        text = "ok"

        def json(self):
            return {}
    real = requests.post
    requests.post = lambda url, json=None, timeout=None: (sent.append(json["text"]), R())[1]
    env = {k: os.environ.get(k) for k in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "ALERTS", "DATA_DIR")}
    d = tempfile.mkdtemp()
    old_dir = C.DATA_DIR
    try:
        C.DATA_DIR = d
        os.environ.pop("TELEGRAM_TOKEN", None)
        assert not telegram.send("x") and not sent                       # no secrets -> silent
        os.environ.update(TELEGRAM_TOKEN="t", TELEGRAM_CHAT_ID="1", ALERTS="1")
        pend = {"signal_date": "2027-01-01", "invest": 1.0, "orders": {"sell": [{"symbol": "AAA", "qty": 3, "why": "dropped"}],
                "buy": [{"symbol": "BBB", "qty": 5, "amount": 25000}], "trim": [], "keep": ["CCC"]}}
        assert telegram.rotation_orders(pend, {"equity": 510000, "return_pct": 2.0}, {"BBB": "Bee & Co <Ltd>"})
        assert not telegram.rotation_orders(pend, {}, {})                # same signal: not repeated
        assert "SELL AAA x3" in sent[0] and "BUY BBB x5" in sent[0] and "&lt;Ltd&gt;" in sent[0]
        intel = {"session": "2027-01-04", "counts": {"RED": 1, "AMBER": 0, "GREEN": 0}, "combined": {"equity": 1e6, "return_pct": 0},
                 "holdings": [{"symbol": "AAA", "book": "longterm", "pnl_pct": -31, "warnings": [
                     {"level": "RED", "code": "near_stop", "text": "-31% from purchase", "source": "Yahoo", "as_of": "2027-01-04"},
                     {"level": "AMBER", "code": "stale_fundamentals", "text": "zzstale", "source": "Yahoo", "as_of": None}]}]}
        assert telegram.warnings(intel) == 1 and telegram.warnings(intel) == 0
        assert "near_stop" not in sent[-1] and "-31% from purchase" in sent[-1] and "zzstale" not in sent[-1]
        v2 = {"session_date": "2027-01-04", "rotation": {"summary": {"equity": 5e5, "return_pct": 0, "holdings": 20, "cash": 100}},
              "longterm": {"summary": {"equity": 5e5, "return_pct": 0, "holdings": 10, "cash": 100}}}
        assert telegram.daily_summary(v2, intel) and not telegram.daily_summary(v2, intel)
        n = len(sent)
        assert telegram.send("line\n" * 2000) and len(sent) - n >= 2 and all(len(x) <= 4096 for x in sent[n:])
        os.environ["ALERTS"] = "0"
        assert not telegram.daily_summary({**v2, "session_date": "2027-01-05"}, intel)   # only on the after-close run
    finally:
        requests.post = real
        C.DATA_DIR = old_dir
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_tgbot_commands():
    """/status, /holdings, /warnings answered only for the owner's chat; messages acknowledged afterwards."""
    import requests
    from screener import tgbot
    sent, acks = [], []

    class R:
        def __init__(self, body):
            self.status_code, self._b, self.text = 200, body, "ok"

        def json(self):
            return self._b
    ups = [{"update_id": 7, "message": {"chat": {"id": 42}, "text": "/status"}},
           {"update_id": 8, "message": {"chat": {"id": 99}, "text": "/holdings"}},       # stranger: ignored
           {"update_id": 9, "message": {"chat": {"id": 42}, "text": "/warnings@WaveBot"}}]

    def get(url, params=None, timeout=None):
        if params and "offset" in params:
            acks.append(params["offset"])
            return R({"result": []})
        return R({"result": ups})
    real_get, real_post = requests.get, requests.post
    requests.get = get
    requests.post = lambda url, json=None, timeout=None: (sent.append(json["text"]), R({}))[1]
    env = {k: os.environ.get(k) for k in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID")}
    old_docs = C.DOCS_DIR
    d = tempfile.mkdtemp()
    try:
        C.DOCS_DIR = d
        import json as _j
        _j.dump({"run_at": "Mon", "v2": {"rotation": {"summary": {"equity": 5e5, "return_pct": 1, "holdings": 1},
                 "holdings": [{"symbol": "AAA", "qty": 1, "entry_price": 1, "last": 2, "value": 2, "pnl_pct": 100, "rank": 3}]},
                 "longterm": {"summary": {}, "holdings": []}}}, open(os.path.join(d, "data.json"), "w"))
        _j.dump({"generated_at": "now", "holdings": [{"symbol": "AAA", "book": "rotation", "status": "RED",
                 "warnings": [{"code": "rank_exit", "text": "rank 45", "source": "ranking"}]}]}, open(os.path.join(d, "intel.json"), "w"))
        os.environ.update(TELEGRAM_TOKEN="t", TELEGRAM_CHAT_ID="42")
        assert tgbot.poll() == 2 and acks == [10]
        assert "Rotation Rs 500,000" in sent[0] and "rank 45" in sent[1] and len(sent) == 2
        assert "AAA" in tgbot.reply_for("/holdings", _j.load(open(os.path.join(d, "data.json"))), None)
        assert "/status" in tgbot.reply_for("hello", None, None)
    finally:
        requests.get, requests.post = real_get, real_post
        C.DOCS_DIR = old_docs
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_json_never_has_nan():
    """Site outage 2026-12-08: Yahoo's empty pre-open row put NaN into data.json; browsers then reject the file."""
    import json as _j
    from screener.render import no_nan
    import numpy as _np
    x = {"a": float("nan"), "b": [1.0, float("inf"), _np.float64("nan"), _np.int64(3)], "c": {"d": -float("inf")}}
    s = _j.dumps(no_nan(x), allow_nan=False)
    assert "NaN" not in s and "Infinity" not in s and _j.loads(s) == {"a": None, "b": [1.0, None, None, 3], "c": {"d": None}}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok ", name)
    print("ALL AUDIT TESTS PASSED")
