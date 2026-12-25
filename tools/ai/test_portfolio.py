"""Offline tests with made-up prices and fake Claude and Gemini replies."""
import json, os, sys, tempfile
from pathlib import Path
from unittest import mock
import numpy as np, pandas as pd
import portfolio as P

tmp = Path(tempfile.mkdtemp()); P.STATE, P.PAGE = tmp/"data/state.json", tmp/"docs/index.html"
days = pd.bdate_range("2025-01-01", "2026-12-22"); rng = np.random.default_rng(1)
uni = {f"S{i}.NS": (f"Co {i}", f"Sec{i%6}") for i in range(60)}

def frame(p0=500):
    c = p0*np.exp(np.cumsum(rng.normal(.0005, .015, len(days))))
    return pd.DataFrame({"Open": c*.999, "Close": c, "Volume": 5e6, "Dividends": 0.0, "Stock Splits": 0.0}, index=days)
full = {t: frame() for t in [*uni, *P.ETFS]}
upto = lambda n: {t: d.iloc[:n].copy() for t, d in full.items()}

class Resp:
    ok, status_code, text = True, 200, ""
    def __init__(s, body): s.b = body
    def json(s): return s.b
calls, VETOES = [], []
def post(url, **k):
    b = k["json"]; ai = "claude" if "anthropic" in url else "gemini"
    if ai == "claude": schema, q = b["output_config"]["format"]["schema"], b["messages"][0]["content"]
    else: schema, q = b["generationConfig"]["responseFormat"]["text"]["schema"], b["contents"][0]["parts"][0]["text"]
    kind = next(iter(schema["properties"])); calls.append((ai, kind, "tools" in b))
    if kind == "answer": a = dict(answer="ok")
    elif kind == "summary":
        a = dict(summary="s", report="r", events=[dict(date="d", event="e", why_it_matters="w")],
                 forecasts=[dict(item="Repo", next_month="1", next_quarter="2", market_expects="3")])
    elif kind == "scores":
        cs = json.loads(q.split("COMPANIES: ")[1]); assert len(cs) <= P.BATCH[ai] and "prices" in cs[0]
        mark = lambda n: 30+n if ai == "claude" else 1+n/2          # Gemini marks far lower but ranks the same
        a = dict(scores=[dict(ticker=c["ticker"], news="n", financials="f", valuation="v", outlook="o", score=mark(int(c["ticker"][1:-3]))) for c in cs]
                 + [dict(ticker="FAKE.NS", news="", financials="", valuation="", outlook="", score=100)])
    elif kind == "vetoes": a = dict(vetoes=VETOES)
    else:
        c = json.loads(q.split("STOCKS: ")[1].split("\nETFS: ")[0]); etf = json.loads(q.split("\nETFS: ")[1]); assert len(c) >= 30 and etf
        assert min(x["claude"] for x in c[:30]) == 60      # exactly the 30 best of 60
        w = dict(thesis="<script>x</script>", edge="e", risk="r")
        a = dict(portfolio_view="ok", picks=[dict(ticker="FAKE.NS", weight_pct=50, **w), dict(ticker="GOLDBEES", weight_pct=5, **w)] +
                 [dict(ticker=x["ticker"], weight_pct=40 if n == 0 else 5, **w) for n, x in enumerate(c[:14])])
    t = json.dumps(a)
    if ai == "gemini": return Resp({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": t}]}}]})
    if kind == "summary" and len(b["messages"]) == 1:      # a long search pauses once and must be continued
        return Resp({"stop_reason": "pause_turn", "content": [{"type": "server_tool_use", "id": "x", "name": "web_search", "input": {}}]})
    return Resp({"stop_reason": "end_turn", "content": [{"type": "text", "text": "Let me search."}, {"type": "text", "text": t}]})

def run(n, poster=post, key="sk-ant-k", args=()):
    env = {"GEMINI_API_KEY": "g", **({"ANTHROPIC_API_KEY": key} if key else {})}
    with mock.patch.object(P, "universe", lambda: uni), mock.patch.object(P, "prices", lambda _: upto(n)), \
         mock.patch.object(P, "fundamentals", lambda t: {"beta": 1}), mock.patch.object(P, "headlines", lambda c: ["h"]), mock.patch.object(P, "red_flags", lambda c: [dict(id=0, title="SEBI <b>bars</b> firm", date="d", url="https://x.in")]), mock.patch.object(P.time, "sleep", lambda x: None), mock.patch.object(P.requests, "post", poster), \
         mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "argv", ["p", *args]):
        try: P.main()
        except SystemExit as e: code = e.code
    return code, json.loads(P.STATE.read_text())

N = len(days)
# no key: fails loudly, still saves
code, s = run(N-30, key=None); assert code == 1 and "ANTHROPIC_API_KEY is not set" in s["error"] and s["cash"] == P.CAPITAL
code, s = run(N-30, key="ANTHROPIC_API_KEY=sk-ant-k"); assert code == 1 and "does not look like" in s["error"]
# picks are queued, nothing bought on the same day
calls.clear()
code, s = run(N-30); assert code == 0 and s["pending"] and not s["holdings"] and s["error"] is None
w = s["pending"]["picks"]; assert "FAKE.NS" not in w and len(w) == 15 and w["GOLDBEES.NS"]["sector"] == "Gold"
assert calls == [("claude", "answer", True), ("gemini", "answer", False)] + [("claude", "summary", True)]*2 + [("claude", "scores", False)]*3 \
    + [("gemini", "scores", False)]*2 + [("claude", "portfolio_view", True), ("gemini", "vetoes", False)] and len(s["scores"]) == 30 and s["draft"] is None
assert max(p["weight"] for p in w.values()) <= P.MAX_WEIGHT+1e-6 and sum(p["weight"] for p in w.values()) <= .9+1e-6
sec = {}
for p in w.values(): sec[p["sector"]] = sec.get(p["sector"], 0)+p["weight"]
assert max(sec.values()) <= P.MAX_SECTOR+1e-6
# rerun same day changes nothing
assert run(N-30)[1] == s
# next session: filled at open, whole shares, cash positive, value reconciles
code, s = run(N-29); d = days[N-30]
assert not s["pending"] and s["cash"] > 0 and len(s["holdings"]) == 15
assert all(abs(t["price"]-full[t["ticker"]].at[d, "Open"]) < .01 and t["date"] == str(d.date()) for t in s["trades"])
spent = sum(t["shares"]*full[t["ticker"]].at[d, "Open"]*(1+P.COST) for t in s["trades"])
assert abs(P.CAPITAL-spent-s["cash"]) < 1
assert abs(s["bench"]/P.CAPITAL - full[P.BENCH].at[d, "Close"]/full[P.BENCH].at[d, "Open"]) < 1e-9
# split + dividend + several missed days replay
t = next(iter(s["holdings"])); sh, cash = s["holdings"][t]["shares"], s["cash"]
full[t].loc[days[N-28], "Stock Splits"] = 2.0; full[t].loc[days[N-27], "Dividends"] = 3.0
code, s2 = run(N-26)
assert s2["holdings"][t]["shares"] == sh*2 and abs(s2["cash"]-cash-sh*2*3) < 1e-6
assert len(s2["history"]) == len(s["history"])+3
# month change with the AIs down: old portfolio kept, error shown, then recovers
bad = lambda *a, **k: type("R", (), dict(ok=False, status_code=500, text="down"))()
code, s3 = run(N-5, bad); assert code == 1 and set(s3["holdings"]) == set(s2["holdings"]) and "500" in s3["error"]
code, s4 = run(N-4); assert code == 0 and s4["pending"] and s4["last_rebalance"].startswith("2026-12")
code, s5 = run(N); assert not s5["pending"] and s5["cash"] >= 0
v = sum(x["shares"]*x["last"] for x in s5["holdings"].values())+s5["cash"]; assert abs(v-s5["history"][-1]["value"]) < .02
assert "<script>" not in P.PAGE.read_text()
# Gemini fails part-way: old portfolio kept, finished work saved, next run pays only for what is missing
def half(url, **k):
    b = k["json"]
    if "googleapis" in url and "COMPANIES: " in b["contents"][0]["parts"][0]["text"] and '"S20.NS"' in b["contents"][0]["parts"][0]["text"]: return bad()
    return post(url, **k)
code, s6 = run(N, half, args=("--rebalance",)); assert code == 1 and "Gemini scored only 20 of 60" in s6["error"] and not s6["pending"] and s6["holdings"] == s5["holdings"]
calls.clear(); VETOES[:] = [dict(ticker="S59.NS", reason="SEBI order", headline_id=0), dict(ticker="S58.NS", reason="made up", headline_id=7),
                            dict(ticker="GOLDBEES.NS", reason="r", headline_id=0)]
code, s7 = run(N, args=("--rebalance",)); w = s7["pending"]["picks"]
assert code == 0 and [c for c in calls if c[1] in ("scores", "summary")] == [("gemini", "scores", False)]
assert "S59.NS" not in w and "GOLDBEES.NS" in w and len(w) == 14 and [v["ticker"] for v in s7["vetoes"]] == ["S59.NS"]
assert "Vetoed by Gemini" in P.PAGE.read_text() and "<b>bars" not in P.PAGE.read_text()
# a used-up daily limit is not retried, and says so plainly
tries = []
def spent(url, **k): tries.append(url); return type("R", (), dict(ok=False, status_code=429, text="GenerateRequestsPerDayPerProjectPerModel-FreeTier"))()
with mock.patch.object(P.requests, "post", spent), mock.patch.dict(os.environ, {"GEMINI_API_KEY": "g"}):
    try: P.gemini(P.obj(answer=P.STR), "x"); assert False
    except RuntimeError as ex: assert "free daily limit" in str(ex) and len(tries) == len(P.GEMINI)
print("all passed", P.PAGE)
