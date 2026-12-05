"""Wave Screener: Buffett gate -> trend timing -> AI veto -> dashboard + alerts.

python run.py                      # normal run
python run.py --refresh-fundamentals
"""
import argparse
import os
from datetime import datetime, timedelta, timezone

import json

import pandas as pd

from screener import ai, alerts, book, data, holdings, market, news, paper, private, quality, regime, render, scoring, signals, strategy
from screener import config as C

IST = timezone(timedelta(hours=5, minutes=30))


def _fund_quality(f, industry):
    """0-1 fundamental factor for the score. Missing fundamentals score 0 (and block a BUY)."""
    if not f:
        return 0.0
    ok, _ = signals.buffett_gate(f, industry)
    q = signals.quality_score(f) / 100
    return 0.4 + 0.6 * q if ok else 0.2 * q


def v2_engine(prices, idx, n500, meta, funds, now):
    """Momentum engine v2: completed candles -> data checks -> regime -> score -> top signals."""
    comp, live = quality.completed({**prices, "_N50": idx, "_N500": n500}, now)
    n50c, n500c = comp.pop("_N50", None), comp.pop("_N500", None)
    dq = quality.check({s: df for s, df in comp.items() if s in meta}, now)
    dq.update(live)
    ok = [s for s, v in dq["per"].items() if v["status"] == "ok"]
    frames = strategy.frames_for({s: comp[s] for s in ok})
    if n50c is None or not frames:
        return None
    reg = regime.series(n50c, n500c, regime.breadth_series(frames))
    snap = regime.snapshot(reg)
    p = strategy.panel(frames, last_only=True)
    fq = pd.Series([_fund_quality(funds.get(s), getattr(meta.get(s), "industry", "")) for _, s in p.index], index=p.index)
    scored = scoring.score(p, strategy.bench(n50c, n500c), fq).droplevel(0)
    buys, watch = strategy.pick(scored, snap["state"])
    for it in buys + watch:
        m = meta.get(it["symbol"])
        f = funds.get(it["symbol"]) or {}
        it.update(name=f.get("longName") or getattr(m, "name", it["symbol"]), industry=getattr(m, "industry", ""),
                  regime=snap["state"], fund=f)
    keep = []
    for it in buys:                                # never BUY on incomplete fundamentals / too small
        f = it["fund"]
        if not f or (f.get("marketCap") or 0) < C.MIN_MCAP:
            it["reason"] = "fundamentals missing" if not f else "market cap below minimum"
            watch.insert(0, it)
        else:
            keep.append(it)
    scores = {s: {"score": float(r["score"]), "band": scoring.band(r["score"]), "rsi": round(float(r["rsi"]), 1),
                  "adx": round(float(r["adx"]), 1)} for s, r in scored.iterrows() if r["elig"]}
    return {"buys": keep, "watch": watch, "regime": snap, "dq": dq, "comp": comp, "n50": n50c,
            "session": dq["session_date"], "scores": scores}


def main(refresh=False):
    uni = data.load_universe()
    meta = {r.symbol: r for r in uni.itertuples()}
    syms = list(meta)

    port = holdings.load()
    for s in port.get("symbol", []):          # always track what you own, even outside Nifty 500
        s = str(s).strip().upper()
        if s not in meta:
            syms.append(s)

    legacy = paper.load()
    for p in legacy["open"]:                     # keep pricing paper positions even if they leave the index
        if p["symbol"] not in syms:
            syms.append(p["symbol"])
    b2 = book.load()
    for p in b2["open"] + b2["pending"]:          # v2 paper positions must keep getting candles
        if p["symbol"] not in syms:
            syms.append(p["symbol"])

    prices = data.load_prices(syms)
    funds = data.load_fundamentals(syms, force=refresh)
    idx = prices.pop("^NSEI", None)
    n500 = prices.pop(C.NIFTY500_TICKER, None)
    now = datetime.now(IST)

    rows = []
    for s in syms:
        t = signals.technicals(prices.get(s))
        if not t:
            continue
        m = meta.get(s)
        f = funds.get(s)
        industry = getattr(m, "industry", "") if m is not None else ""
        ok, fails = signals.buffett_gate(f, industry)
        rows.append({"symbol": s, "name": (f or {}).get("longName") or getattr(m, "name", s),
                     "industry": industry, "fund": f or {}, "tech": t, "gate": ok, "gate_fails": fails,
                     "signal": ""})
    signals.add_rs_rating(rows, idx)
    for r in rows:
        r["signal"] = r["signal"] or ("PASS gate" if r["gate"] else "fails gate")
    mom, core, watch = signals.classify(rows)
    v2 = v2_engine(prices, idx, n500, meta, funds, now)

    # News + AI only for the shortlist (keeps free-tier usage tiny)
    by_sym = {r["symbol"]: r for r in rows}
    owned = [by_sym[str(s).strip().upper()] for s in port.get("symbol", []) if str(s).strip().upper() in by_sym]
    seen, shortlist = set(), []
    v2_syms = [by_sym[it["symbol"]] for it in (v2["buys"] + v2["watch"][:5] if v2 else []) if it["symbol"] in by_sym]
    for r in owned + v2_syms + mom + core[:5] + watch:
        if r["symbol"] not in seen:
            seen.add(r["symbol"]); shortlist.append(r)
    shortlist = shortlist[:C.NEWS_TOP_N + len(owned) + len(v2_syms)]
    news.news_for(shortlist)
    mkt = news.market_headlines()
    review = ai.review(shortlist, mkt)
    for group in (shortlist, mom, core, watch):
        ai.apply(group, review)
    # copy AI notes onto core copies (core rows are shallow copies)
    for r in core:
        src = by_sym.get(r["symbol"], {})
        r["ai"], r["news"] = src.get("ai", r.get("ai")), src.get("news", r.get("news"))
    core = [r for r in core if not (r.get("ai") or {}).get("red_flag")]
    vetoed = [r for r in mom if r["signal"].startswith("AVOID")]
    mom = [r for r in mom if not r["signal"].startswith("AVOID")]
    watch = vetoed + watch

    # Legacy Rs 10K paper book is archived (it filled at the signal-day close, which is not executable).
    # Paper trading v2 below fills at the next open with costs. Old trades stay visible as an archive.
    v2_out = None
    if v2:
        v2_out = _finish_v2(v2, by_sym)
    run_at = now.strftime("%a %d %b %Y, %H:%M IST")
    hold_review = holdings.review(port, by_sym)

    # Private portfolio deep-dive (encrypted on the page, emailed every other day)
    priv_enc, priv_state = None, "no_password"
    if len(port):
        cands = mom + core + [w for w in watch if w["signal"].startswith("WATCH")]
        items = private.analyse(port, by_sym, cands, hold_review)
        note = private.ai_review(items)
        priv_html = private.section_html(items, note, run_at)
        pw = os.getenv("PRIVATE_PASSWORD")
        if pw:
            priv_enc, priv_state = private.encrypt(priv_html, pw), "ok"
        if private.should_email():
            private.send_email(items, note, run_at, os.getenv("DASHBOARD_URL", ""))
    else:
        priv_state = "no_holdings"

    # Market context, sector valuations, 4-year financials and price history for the website
    detail = list(dict.fromkeys(r["symbol"] for r in mom + core + watch))
    paper_syms = [p["symbol"] for p in legacy["open"]] + [p["symbol"] for p in legacy["closed"][-30:]]
    mkt_ctx = market.context(rows, idx)
    spe = market.sector_pe(rows)
    fins = market.financials(detail)
    if idx is not None:
        prices["NIFTY"] = idx
    v2_syms_all = [it["symbol"] for it in (v2_out or {}).get("signals", []) + (v2_out or {}).get("watchlist", [])[:15]]
    v2_syms_all += [p["symbol"] for p in (v2_out or {}).get("book", {}).get("open", [])]
    price_series = render.series(prices, list(dict.fromkeys(v2_syms_all + detail + paper_syms + ["NIFTY"])))

    result = {
        "market": mkt_ctx, "sector_pe": spe, "financials": fins,
        "run_at_ist": run_at,
        "private_enc": priv_enc, "private_state": priv_state,
        "is_close_run": now.hour >= 15,
        "market_mood": review.get("market_mood", ""),
        "ai_model": review.get("model"),
        "stats": {"universe": len(rows), "gate": sum(r["gate"] for r in rows),
                  "trend": sum(r["gate"] and r["tech"]["trend_ok"] for r in rows)},
        "momentum": mom, "core": core, "watch": watch, "v2": v2_out,
        "holdings": hold_review,
        "paper": {"summary": paper.summary(legacy), "open": legacy["open"], "closed": legacy["closed"][-100:],
                  "history": legacy["history"], "analytics": paper.analytics(legacy, by_sym), "archived": True},
    }
    for r in rows:
        r["m"] = (v2 or {}).get("scores", {}).get(r["symbol"])
        r["dq"] = (v2 or {}).get("dq", {}).get("per", {}).get(r["symbol"])
    render.write(result, sorted(rows, key=lambda r: (-(r.get("m") or {}).get("score", 0), -r["tech"]["rs"])), price_series)
    alerts.send(result, os.getenv("DASHBOARD_URL", ""))
    print(f"[done] {result['stats']} | breakouts {len(mom)} | core {len(core)} | on deck {len(watch)}")
    return result


def _finish_v2(v2, by_sym):
    """AI veto + explanation, paper book v2, dated signal log."""
    buys, watch = v2["buys"], v2["watch"]
    for it in buys + watch:
        r = by_sym.get(it["symbol"]) or {}
        it["news"], it["ai_flag"] = r.get("news", []), (r.get("ai") or {})
    final = []
    for it in buys:
        if it["ai_flag"].get("red_flag"):
            it["reason"] = "AI red flag: " + it["ai_flag"].get("flag_reason", "")
            watch.insert(0, it)
        else:
            final.append(it)
    for it in [w for w in watch if w.get("reason", "").startswith("ranked below")]:
        if len(final) >= C.MAX_SIGNALS:
            break
        if not it["ai_flag"].get("red_flag"):
            watch.remove(it); it["reason"] = ""; final.append(it)
    notes = ai.explain(final)
    for it in final:
        it["explain"] = notes.get(it["symbol"])
    b = book.load()
    names = {it["symbol"]: it["name"] for it in final}
    if v2["session"]:
        b = book.update(b, v2["comp"], list(v2["n50"].index), final, v2["regime"]["state"], v2["session"], names)
        book.save(b)
    slim_it = lambda it: {k: v for k, v in it.items() if k not in ("fund",)}  # noqa: E731
    out = {"session_date": v2["session"], "regime": v2["regime"],
           "signals": [slim_it(i) for i in final], "watchlist": [slim_it(i) for i in watch[:30]],
           "data_quality": {k: v for k, v in v2["dq"].items() if k != "per"} | {
               "universe": data.UNIVERSE_SOURCE, "fetch": data.LAST_FETCH,
               "flagged": [{"symbol": s, **v} for s, v in v2["dq"]["per"].items() if v["status"] != "ok"][:60]},
           "book": {"summary": book.summary(b), "open": b["open"], "pending": b["pending"],
                    "closed": b["closed"][-150:], "history": b["history"], "skipped": b["skipped"][-40:]},
           "config": {k: getattr(C, k) for k in ("TARGET_PCT", "STOP_ATR_MIN", "STOP_ATR_MAX", "MIN_RR", "MAX_HOLD",
                                                 "PORT_RISK", "MAX_EXPOSURE", "MAX_POSITIONS", "MAX_SIGNALS",
                                                 "SCORE_STRONG", "SCORE_BUY", "SCORE_WATCH", "PAPER_CAPITAL")}}
    if v2["session"]:
        os.makedirs(os.path.join(C.DATA_DIR, "signals"), exist_ok=True)
        with open(os.path.join(C.DATA_DIR, "signals", f"{v2['session']}.json"), "w") as f:
            json.dump({k: out[k] for k in ("session_date", "regime", "signals", "watchlist", "config")}
                      | {"data_quality": out["data_quality"]}, f, default=str, indent=1)
    print(f"[v2] {v2['regime']['state']} | signals {[i['symbol'] for i in final]} | book {out['book']['summary']}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-fundamentals", action="store_true")
    main(ap.parse_args().refresh_fundamentals)
