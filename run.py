"""Wave Screener: Buffett gate -> trend timing -> AI veto -> dashboard + alerts.

python run.py                      # normal run
python run.py --refresh-fundamentals
"""
import argparse
import os
from datetime import datetime, timedelta, timezone

import json

import pandas as pd

from screener import verdicts as verdict_engine, verdict_alerts, ai, alerts, book, corebook, data, intel, longterm, notify, telegram, watch as alertwatch, rotation, holdings, market, news, private, quality, regime, render, scoring, signals, strategy
from screener import config as C
from core import freshness, reconcile, sanity, validate

IST = timezone(timedelta(hours=5, minutes=30))
# always scored or explicitly explained (build-time coverage check, defect 4)
COVERAGE_SYMBOLS = tuple(x.strip() for x in os.getenv(
    "COVERAGE_SYMBOLS", "HDFCBANK,DATAPATTNS,GROWW,PETRONET,HFCL,ARIES,NESTLEIND,NUVAMA,BHARTIARTL,INFY,SUNPHARMA,"
                        "MUTHOOTFIN").split(",") if x.strip())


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
    scores = {s: {"score": float(r["score"]), "rsi": round(float(r["rsi"]), 1),
                  "adx": round(float(r["adx"]), 1)} for s, r in scored.iterrows() if r["elig"]}
    unscored = {}                                  # defect 4: every unscored stock says why
    for s_, v_ in dq["per"].items():
        if v_["status"] != "ok":
            unscored[s_] = f"price data {v_['status']}" + (f" ({v_.get('note')})" if v_.get("note") else "")
    for s_, r_ in scored.iterrows():
        if not r_["elig"]:
            why = []
            if not (r_["close"] >= C.MIN_PRICE):
                why.append(f"price below Rs {C.MIN_PRICE:.0f}")
            if not (r_["turnover_cr"] >= C.MIN_TURNOVER_CR):
                why.append(f"median turnover below Rs {C.MIN_TURNOVER_CR:.0f} Cr/day")
            if r_["sma200"] != r_["sma200"] or r_["hi55"] != r_["hi55"]:
                why.append("less than 200 days of history")
            unscored[s_] = "not eligible for the momentum engine: " + (", ".join(why) or "filters")
    return {"buys": keep, "watch": watch, "regime": snap, "dq": dq, "comp": comp, "n50": n50c,
            "session": dq["session_date"], "scores": scores,
            "unscored": unscored}


def main(refresh=False):
    uni = data.load_universe()
    meta = {r.symbol: r for r in uni.itertuples()}
    syms = list(meta)

    port = holdings.load()
    for s in port.get("symbol", []):          # always track what you own, even outside Nifty 500
        s = str(s).strip().upper()
        if s not in meta:
            syms.append(s)

    for s in list(COVERAGE_SYMBOLS) + verdict_engine.ta_symbols():       # Ticker Analyst's watchlist gets the same verdict engine
        if s not in meta and s not in syms:
            syms.append(s)

    b2, cb, rb, lt = book.load(), corebook.load(), rotation.load(), longterm.load()
    for p in b2["open"] + b2["pending"] + cb["open"] + cb["pending"] + [{"symbol": s} for s in list(rb["pos"]) + list(lt["pos"])]:
        if p["symbol"] not in syms:                # paper positions must keep getting candles
            syms.append(p["symbol"])

    prices = data.load_prices(syms)
    funds = data.load_fundamentals(syms, force=refresh)
    for s_, m_ in list(meta.items()):          # stocks outside the Nifty 500: Yahoo's sector as the industry label
        if (getattr(m_, "industry", "") in ("", "Other") or getattr(m_, "industry", "") != getattr(m_, "industry", "")) \
                and (funds.get(s_) or {}).get("sector"):
            meta[s_] = m_._replace(industry=funds[s_]["sector"])
    idx = prices.pop("^NSEI", None)
    n500 = prices.pop(C.NIFTY500_TICKER, None)
    now = datetime.fromisoformat(os.environ["AS_OF"]).astimezone(IST) if os.getenv("AS_OF") else datetime.now(IST)
    fresh = _freshness(prices, now)   # AS_OF: replay a past session (tests, reruns)
    prev_funds = _load_json(os.path.join(C.DATA_DIR, "fund_prev.json"))

    rows = []
    for s in syms:
        t = signals.technicals(prices.get(s))
        if not t:
            continue
        m = meta.get(s)
        industry = getattr(m, "industry", "") if m is not None else ""
        chk = sanity.check(funds.get(s), price=t["close"], prev=prev_funds.get(s),
                           financial=signals._is_fin(funds.get(s), industry))
        f = chk["clean"] if funds.get(s) else None        # suspect Yahoo fields never reach the gate or score
        if s in fresh["price_mismatch"]:
            mm = fresh["price_mismatch"][s]
            chk["unverified"]["price"] = f"Yahoo close {mm['yahoo']} vs NSE {mm['nse']} ({mm['diff_pct']:+.1f}%)"
        gstat, fails = signals.gate_status(f, industry)
        rows.append({"symbol": s, "name": (f or {}).get("longName") or getattr(m, "name", s),
                     "industry": industry, "fund": f or {}, "tech": t, "gate": gstat == "pass", "gate_status": gstat,
                     "gate_fails": fails, "unverified": chk["unverified"], "coverage": chk["coverage"],
                     "signal": ""})
    _save_prev_funds(funds, rows)
    # defect 3: from here on EVERY consumer (momentum score, books, Risk, intel, Strategy Lab) sees cleaned figures
    funds_raw = funds
    funds, _ = validate.clean_all(funds_raw, {r["symbol"]: r["tech"]["close"] for r in rows}, prev_funds,
                                  {s_: getattr(m_, "industry", "") for s_, m_ in meta.items()})
    for s_, f_ in funds.items():                   # names/sectors are never "implausible": keep them for labels
        if f_ is not None and funds_raw.get(s_):
            f_.setdefault("longName", funds_raw[s_].get("longName"))
    signals.add_rs_rating(rows, idx)
    for r in rows:
        r["signal"] = r["signal"] or {"pass": "PASS gate", "fail": "fails gate",
                                      "insufficient": "insufficient data"}[r["gate_status"]]
    mom, core, watch = signals.classify(rows)
    if fresh["block_buy"]:                       # defect 1: no BUY on stale prices
        for r in mom:
            r["signal"] = "WATCH - BUY blocked: prices not from the latest session"
        watch, mom = mom + watch, []
    blocked = [r for r in mom if "price" in r.get("unverified", {})]   # defect 3: price disagrees with NSE
    for r in blocked:
        r["signal"] = "WATCH - BUY blocked: price differs from NSE"
    watch, mom = blocked + watch, [r for r in mom if r not in blocked]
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

    v2_out = None
    if v2:
        if C.SWING_BOOK:
            v2_out = _finish_v2(v2, by_sym)
        else:                                      # only what the rotation and the site still need
            v2_out = {"session_date": v2["session"], "regime": v2["regime"],
                      "data_quality": {k: v for k, v in v2["dq"].items() if k != "per"} | {
                          "universe": data.UNIVERSE_SOURCE, "fetch": data.LAST_FETCH}}
        if C.CORE_BOOK:
            v2_out["core"] = _core_book(v2, core, funds, meta)
        v2_out["rotation"] = _rotation(v2, meta, funds)
        v2_out["longterm"] = _longterm(v2, rows, meta, funds)
        intel_out = None
        try:                                       # read-only portfolio intelligence + early warnings (docs/intel.json)
            intel_out = intel.build(v2_out, v2["comp"], v2["n50"], funds, meta, v2["dq"]["per"], rotation.load(),
                                    longterm.load(), v2["session"])
        except Exception as ex:                    # never breaks the scan
            print("[intel] skipped:", ex)
        try:                                       # Telegram: ledger failures, new warnings, daily summary
            url = os.getenv("DASHBOARD_URL", "")
            for bk, b in ((intel_out or {}).get("books") or {}).items():
                telegram.integrity_failure(bk, ((b or {}).get("integrity") or {}).get("errors"))
            if C.LEGACY_ALERTS:                        # Phase 6: off by default - verdict_alerts owns Telegram
                telegram.warnings(intel_out, url)
                telegram.daily_summary(v2_out, intel_out, url)
        except Exception as ex:
            print("[telegram] skipped:", type(ex).__name__)
        try:
            alertwatch.run(v2_out, rows, os.getenv("DASHBOARD_URL", ""))   # e-mail; its Telegram copy is gated
        except Exception as ex:                    # alerts must never break the scan
            print("[alerts] skipped:", ex)
    run_at = now.strftime("%a %d %b %Y, %H:%M IST")
    hold_review = holdings.review(port, by_sym)

    # Private portfolio deep-dive (encrypted on the page, emailed every other day)
    priv_enc, priv_state = None, "no_password"
    if len(port):
        cands = mom + core + [w for w in watch if w["signal"].startswith("WATCH")]
        books_view, vs = _books_view(port, v2_out, by_sym, v2, funds, meta)
        items = private.analyse(port, by_sym, cands, hold_review, books_view)
        note = private.ai_review(items)
        priv_html = private.section_html(items, note, run_at, vs)
        pw = os.getenv("PRIVATE_PASSWORD")
        if pw:
            priv_enc, priv_state = private.encrypt(priv_html, pw), "ok"
        if private.should_email():
            private.send_email(items, note, run_at, os.getenv("DASHBOARD_URL", ""))
    else:
        priv_state = "no_holdings"

    # Market context, sector valuations, 4-year financials and price history for the website
    detail = list(dict.fromkeys(r["symbol"] for r in mom + core + watch))
    paper_syms = [p["symbol"] for p in (v2_out or {}).get("core", {}).get("book", {}).get("open", [])]
    paper_syms += [h["symbol"] for h in (v2_out or {}).get("rotation", {}).get("holdings", [])]
    paper_syms += [h["symbol"] for h in ((v2_out or {}).get("longterm") or {}).get("holdings", [])]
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
        "freshness": {k: v for k, v in fresh.items() if k != "behind"} | {"behind_count": len(fresh["behind"])},
        "private_enc": priv_enc, "private_state": priv_state,
        "is_close_run": now.hour >= 15,
        "market_mood": review.get("market_mood", ""),
        "ai_model": review.get("model"),
        "stats": {"universe": len(rows), "gate": sum(r["gate"] for r in rows),
                  "trend": sum(r["gate"] and r["tech"]["trend_ok"] for r in rows)},
        "momentum": mom, "core": core, "watch": watch, "v2": v2_out,
        "holdings": hold_review,
    }
    for r in rows:
        r["m"] = (v2 or {}).get("scores", {}).get(r["symbol"])
        r["dq"] = (v2 or {}).get("dq", {}).get("per", {}).get(r["symbol"])
        r["unscored_reason"] = (v2 or {}).get("unscored", {}).get(r["symbol"])
    # ONE verdict per stock (confluence engine). BAND is gone; SIGNAL becomes "<VERDICT> - <setup note>".
    session = (v2 or {}).get("session") or fresh.get("expected_session")
    pub = [render.slim(r, spe) for r in rows]
    for p_, r_ in zip(pub, rows):
        p_["unscored_reason"] = r_.get("unscored_reason")
    ta = verdict_engine.ta_feed()
    verdicts = verdict_engine.build(pub, prices, block_buy=fresh["block_buy"], session_date=session, sector_pe=spe,
                                    ta=ta, now=now)
    missing = [s_ for s_ in COVERAGE_SYMBOLS if s_ not in verdicts]
    unexplained = [s_ for s_ in COVERAGE_SYMBOLS if s_ in verdicts and verdicts[s_]["verdict"] in
                   ("AVOID", "INSUFFICIENT DATA") and not verdicts[s_]["caps"] and verdicts[s_]["total"] >= 0]
    if missing or unexplained:                     # fail loudly rather than publish a silent gap
        raise RuntimeError(f"coverage check failed: missing {missing}, unexplained {unexplained}")
    prev_doc = verdict_engine.load_prev()
    chg, _base = verdict_engine.changes(prev_doc, verdicts, session)
    for r in rows:
        v_ = verdicts.get(r["symbol"])
        if v_:
            v_["change"] = chg.get(r["symbol"])
            r["verdict"] = verdict_engine.inline(v_)
    # full wave/valuation detail only where someone will open it; everything else keeps the compact call
    keep = {s_ for s_, v_ in verdicts.items() if v_["verdict"] in ("BUY", "ACCUMULATE", "CORE-HOLD", "WATCH",
                                                                     "EXTENDED-WAIT")}
    keep |= {str(x).strip().upper() for x in port.get("symbol", [])} | set(ta) | set(COVERAGE_SYMBOLS)
    keep |= {h["symbol"] for b in ("rotation", "longterm") for h in ((v2_out or {}).get(b) or {}).get("holdings", [])}
    for s_, v_ in verdicts.items():
        if s_ not in keep:
            if v_.get("wave"):
                v_["wave"] = {k: v_["wave"].get(k) for k in ("status", "score", "label", "invalidation", "reason")}
            if v_.get("valuation"):
                v_["valuation"].pop("inputs", None)
    extra_series = render.series(prices, sorted(keep - set(price_series)))
    price_series.update(extra_series)
    lab_to = (_load_json(os.path.join(C.DOCS_DIR, "lab.json")) or {}).get("data_cutoff")
    vmeta = {"session_date": session, "built_at": now.isoformat(timespec="minutes"),
             "fundamentals_date": max((v_.get("fund_asof") or "" for v_ in verdicts.values()), default=None) or None,
             "stale": bool(fresh["block_buy"]), "freshness_message": fresh.get("message"), "lab_data_to": lab_to,
             "engine": "confluence v1 (5 pillars, vetoes)", "ta_symbols": sorted(ta)}
    result["verdict_meta"] = vmeta
    verdict_engine.publish(verdicts, chg, vmeta)
    verdict_engine.publish_detail(verdicts)
    try:
        verdict_alerts.run(verdicts, chg, prev_doc, port, session, vmeta, os.getenv("DASHBOARD_URL", ""))
    except Exception as ex:                        # alerts must never break the scan
        print("[verdict alerts] skipped:", ex)
    verdict_engine.save_prev(verdicts, session, prev_doc)
    render.write(result, sorted(rows, key=lambda r: (-(r.get("m") or {}).get("score", 0), -r["tech"]["rs"])), price_series)
    if C.LEGACY_ALERTS:
        alerts.send(result, os.getenv("DASHBOARD_URL", ""))
    print(f"[done] {result['stats']} | breakouts {len(mom)} | core {len(core)} | on deck {len(watch)}")
    return result


def _load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_prev_funds(funds, rows):
    """Market cap + price per stock from this run, so the next run can spot a share-count jump."""
    px = {r["symbol"]: r["tech"]["close"] for r in rows}
    keep = {s: {"marketCap": (f or {}).get("marketCap"), "_price": px.get(s)} for s, f in funds.items()
            if (f or {}).get("marketCap") and px.get(s)}
    with open(os.path.join(C.DATA_DIR, "fund_prev.json"), "w") as f:
        json.dump(keep, f)


def _freshness(prices, now):
    """Check the last candle against the exchange calendar; fill a missing session from NSE's bhavcopy."""
    fr = freshness.check(prices, now)
    exp = datetime.fromisoformat(fr["expected_session"]).date()
    bhav = freshness.fetch_bhavcopy(exp)              # one small zip; also the price cross-check (defect 3)
    mismatch = freshness.cross_check(prices, bhav, exp) if bhav is not None else {}
    patched = freshness.patch_from_bhavcopy(prices, bhav, exp) if fr["status"] != "fresh" else []
    if patched:
        fr = freshness.check(prices, now)
    fr.update(patched=len(patched), patch_source="NSE bhavcopy" if patched else None, price_mismatch=mismatch,
              nse_crosscheck="done" if bhav is not None else "NSE bhavcopy unavailable: prices UNVERIFIED against NSE")
    print(f"[freshness] {fr['message']} | NSE {'ok' if bhav is not None else 'unavailable'} {freshness.LAST_FETCH} | "
          f"patched {len(patched)} | price mismatches {len(mismatch)}")
    return fr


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
           "config": {k: getattr(C, k) for k in ("SETUPS", "TARGET_R", "STOP_ATR_MIN", "STOP_ATR_MAX", "BREAKEVEN_R",
                                                 "TRAIL_START_R", "TRAIL_ATR", "STALE_SESSIONS", "MAX_HOLD", "MAX_GAP_UP",
                                                 "PORT_RISK", "MAX_EXPOSURE", "MAX_POSITIONS", "MAX_SIGNALS", "PULLBACK_MIN_SCORE",
                                                 "SCORE_STRONG", "SCORE_BUY", "SCORE_WATCH", "PAPER_CAPITAL")}}
    if v2["session"]:
        os.makedirs(os.path.join(C.DATA_DIR, "signals"), exist_ok=True)
        with open(os.path.join(C.DATA_DIR, "signals", f"{v2['session']}.json"), "w") as f:
            json.dump({k: out[k] for k in ("session_date", "regime", "signals", "watchlist", "config")}
                      | {"data_quality": out["data_quality"]}, f, default=str, indent=1)
    print(f"[v2] {v2['regime']['state']} | signals {[i['symbol'] for i in final]} | book {out['book']['summary']}")
    return out


def _core_book(v2, core, funds, meta):
    """Buffett core: hold quality while it lasts (forward paper book, data/core_book.json)."""
    def quality_of(sym):
        f = funds.get(sym)
        if not f:
            return None, []
        ind = getattr(meta.get(sym), "industry", "")
        ok, fails = signals.buffett_gate(f, ind)
        strong = signals.is_core_quality(f, ind)
        reasons = list(fails) + ([] if strong else [f"ROE/debt below core bar (ROE >= {C.CORE_MIN_ROE:.0%})"])
        return ok and strong, reasons
    okd = {s for s, v in v2["dq"]["per"].items() if v["status"] == "ok"}
    cands = [{"symbol": r["symbol"], "name": r["name"], "industry": r.get("industry", ""), "qscore": r.get("qscore"),
              "close": r["tech"]["close"], "rs": r["tech"]["rs"], "roe": r["fund"].get("returnOnEquity"),
              "de": r["fund"].get("debtToEquity"), "pe": r["fund"].get("trailingPE"),
              "eps_g": r["fund"].get("earningsGrowth"), "ai": (r.get("ai") or {}).get("one_line", "")}
             for r in core if r["symbol"] in okd]
    cb = corebook.load()
    if v2["session"]:
        cb = corebook.update(cb, v2["comp"], list(v2["n50"].index), cands, quality_of, v2["session"])
        corebook.save(cb)
    print(f"[core] {corebook.summary(cb)}")
    return {"candidates": cands, "book": {"summary": corebook.summary(cb), "open": cb["open"], "pending": cb["pending"],
                                          "closed": cb["closed"][-100:], "history": cb["history"]},
            "rules": {k: getattr(C, k) for k in ("CORE_CAPITAL", "CORE_POSITIONS", "CORE_FAIL_SESSIONS", "CORE_MAX_DD",
                                                 "CORE_MIN_ROE", "CORE_MAX_DE")}}


def _tax_rules():
    return {"stcg": C.TAX_STCG, "ltcg": C.TAX_LTCG, "ltcg_exempt": C.TAX_LTCG_EXEMPT}


def _books_view(port, v2_out, by_sym, v2, funds, meta):
    """For the Private tab: what each paper book thinks of every stock you own, and your holdings' return over the
    same period as each book (same start date, today's quantities)."""
    v2_out = v2_out or {}
    rot, lt = v2_out.get("rotation") or {}, v2_out.get("longterm") or {}
    rank = {x["symbol"]: i + 1 for i, x in enumerate(rot.get("ranking", []))}
    rot_h, lt_h = {x["symbol"] for x in rot.get("holdings", [])}, {x["symbol"] for x in lt.get("holdings", [])}
    spe = market.sector_pe(list(by_sym.values()))
    view = {}
    for s in [str(x).strip().upper() for x in port.get("symbol", [])]:
        r = by_sym.get(s) or {}
        ok, bad, _ = longterm.entry_check(r.get("fund"), r.get("industry", ""), r.get("tech"), spe)
        view[s] = {"rot_rank": rank.get(s), "rot_eligible": rot.get("eligible"), "lt_pass": ok, "lt_fails": bad,
                   "in_rot": s in rot_h, "in_lt": s in lt_h}
    vs = []
    comp = (v2 or {}).get("comp") or {}
    for name, L in (("Rs 5L momentum rotation", rot), ("Rs 5L long-term book", lt)):
        sm = L.get("summary") or {}
        if not sm.get("since"):
            continue
        start, then, now_ = pd.Timestamp(sm["since"]), 0.0, 0.0
        for _, h in port.iterrows():
            df = comp.get(str(h["symbol"]).strip().upper())
            if df is None or not len(df):
                continue
            c = df["Close"].dropna()
            before = c[c.index <= start]
            if not len(before):
                continue
            then += float(h["qty"]) * float(before.iloc[-1])
            now_ += float(h["qty"]) * float(c.iloc[-1])
        vs.append({"book": name, "since": sm["since"], "book_pct": sm.get("return_pct"), "nifty_pct": sm.get("nifty_pct"),
                   "yours_pct": round((now_ / then - 1) * 100, 2) if then else None})
    return view, vs


def _longterm(v2, rows, meta, funds):
    """Rs 5L long-term book: great businesses bought cheap (data/longterm_book.json)."""
    if not v2["session"]:
        return None
    st = longterm.load()
    if st["capital"] != C.LT_CAPITAL and not st.get("ledger") and not st["pos"]:
        st = longterm.R.new_state(C.LT_CAPITAL) | {"strikes": {}}
    spe = market.sector_pe(rows)
    okd = {s for s, v in v2["dq"]["per"].items() if v["status"] == "ok"}
    flagged = {r["symbol"] for r in rows if (r.get("ai") or {}).get("red_flag")}
    cands = [c for c in longterm.rank(rows, spe) if c["symbol"] in okd and c["symbol"] not in flagged]
    st = longterm.live_update(st, v2["comp"], v2["n50"], v2["session"], cands, funds, meta, spe)
    new_signal = st.pop("_new_signal", False)
    longterm.save(st)
    name = lambda s: (funds.get(s) or {}).get("longName") or getattr(meta.get(s), "name", s)  # noqa: E731
    last = {}
    for s in st["pos"]:
        df = v2["comp"].get(s)
        if df is not None and len(df):
            last[s] = float(df["Close"].dropna().iloc[-1])
    hold = []
    for s, p in st["pos"].items():
        c = last.get(s, p["price"])
        v = p["qty"] * c
        f = funds.get(s) or {}
        hold.append({"symbol": s, "name": name(s), "industry": getattr(meta.get(s), "industry", ""), "qty": p["qty"],
                     "entry_price": round(p["price"], 2), "entry_date": p["date"], "last": round(c, 2), "value": round(v),
                     "pnl": round(v - p["cost_basis"]), "pnl_pct": round((v / p["cost_basis"] - 1) * 100, 2),
                     "pe": f.get("trailingPE"), "roe": f.get("returnOnEquity"),
                     "note": p.get("note") or "not checked yet",
                     "strikes": st["strikes"].get(s, 0),
                     # defect 5: missing fundamentals => AMBER at best, and the fetch date is always shown
                     "status": "AMBER" if (not f or f.get("returnOnEquity") is None or str(p.get("note", "")).startswith(
                         "UNVERIFIED")) else ("RED" if st["strikes"].get(s, 0) else "GREEN"),
                     "fund_asof": (datetime.fromtimestamp(f["_t"], IST).strftime("%Y-%m-%d") if f.get("_t") else None)})
    hold.sort(key=lambda h: -h["value"])
    led = st.get("ledger", [])
    summ = longterm.summary(st, pd.Series(last))
    reconcile.assert_balanced(rotation.equity(st, pd.Series(last)), {s: p["qty"] for s, p in st["pos"].items()},
                              pd.Series(last), st["cash"], "long-term book")
    if abs(sum(h["value"] for h in hold) + st["cash"] - summ["equity"]) > len(hold) + 1:
        raise reconcile.BookMismatch("long-term book: holdings table does not add up to the stated value")
    out = {"summary": summ, "holdings": hold, "candidates": cands[:30],
           "eligible": len(cands), "pending": st.get("pending"), "history": st["history"][-1500:],
           "ledger": list(reversed(led))[:300], "rebalances": list(reversed(st.get("rebalances", [])))[:40],
           "taxes": st["taxes"], "realised": round(sum(t["pnl"] for t in st["trades"])),
           "trades": st["trades"][-500:], "fy_gains": st.get("fy_gains", {}), "tax_rules": _tax_rules(),
           "charges": round(sum(x["costs"] for x in led)), "taxes_paid": round(sum(t["tax"] for t in st["taxes"])),
           "rules": {"capital": C.LT_CAPITAL, "slots": C.LT_N, "min_roe": C.LT_MIN_ROE, "max_de": C.LT_MAX_DE / 100,
                     "max_pe": C.LT_MAX_PE, "min_mcap_cr": C.LT_MIN_MCAP / 1e7, "stop": C.LT_STOP,
                     "fail_sessions": C.LT_FAIL_SESSIONS}}
    if new_signal and st.get("pending"):
        o = st["pending"]["orders"]
        print(f"[longterm] orders for next open: sell {[x['symbol'] for x in o['sell']]} buy {[x['symbol'] for x in o['buy']]}")
        try:
            rows_html = "".join(f"<li><b>SELL {x['symbol']}</b> — {x['why']}</li>" for x in o["sell"]) + \
                        "".join(f"<li><b>BUY {x['symbol']}</b> (~Rs {C.LT_CAPITAL / C.LT_N:,.0f}) — {x['why']}</li>" for x in o["buy"])
            notify.send(f"Long-term book: sell {len(o['sell'])}, buy {len(o['buy'])} at next open",
                        f"<p>Rs 5L long-term book — orders for the next market open (paper):</p><ul>{rows_html}</ul>"
                        f"<p>{os.getenv('DASHBOARD_URL', '')}#lt</p>")
        except Exception as e:                    # email is best-effort
            print("[longterm] email skipped:", e)
        try:
            telegram.longterm_orders(st["pending"], os.getenv("DASHBOARD_URL", ""))
        except Exception as e:
            print("[longterm] telegram skipped:", type(e).__name__)
    print(f"[longterm] {out['summary']} | eligible {len(cands)}")
    return out


def _rotation(v2, meta, funds):
    """Monthly momentum rotation: live paper book (data/rotation_book.json)."""
    rb = rotation.load()
    if rb["capital"] != C.ROT_CAPITAL and not rb.get("ledger") and not rb["pos"]:
        print(f"[rotation] new kitty: Rs {C.ROT_CAPITAL:,.0f} (was {rb['capital']:,.0f}, no trades yet)")
        rb = rotation.new_state(C.ROT_CAPITAL)
    keep = set(meta) | set(rb["pos"])
    px = {s: df for s, df in v2["comp"].items() if s in keep and df is not None and len(df) > 60}
    if not v2["session"]:
        return None
    tick, m30 = data.load_benchmark(rotation.bench_tickers(rb, C.MOM30_TICKERS))
    if m30 is not None:
        m30, _ = quality.completed({"m": m30})
        m30 = m30.get("m")
    okd = {s for s, v in v2["dq"]["per"].items() if v["status"] == "ok"}
    rb, ranking = rotation.live_update(rb, px, v2["n50"], v2["session"], {"mom30": m30}, buyable=okd)
    rotation.fill_bench(rb, "mom30", m30)
    if tick and any(x.get("mom30") for x in rb["history"]):
        rb.setdefault("mom30_source", tick)
    new_signal = rb.pop("_new_signal", False)
    rotation.save(rb)
    close, _, _ = rotation.panels(px)
    last = reconcile.marks(close, C.MARK_FFILL_DAYS)   # defect 1: the raw last row is mostly NaN on partial days
    name = lambda s: (funds.get(s) or {}).get("longName") or getattr(meta.get(s), "name", s)  # noqa: E731
    hold = []
    for s, p in rb["pos"].items():
        c = float(last.get(s)) if s in last and last.get(s) == last.get(s) else p["price"]
        v = p["qty"] * c
        hold.append({"symbol": s, "name": name(s), "industry": getattr(meta.get(s), "industry", ""), "qty": p["qty"],
                     "entry_price": round(p["price"], 2), "entry_date": p["date"], "last": round(c, 2), "value": round(v),
                     "pnl": round(v - p["cost_basis"]), "pnl_pct": round((v / p["cost_basis"] - 1) * 100, 2),
                     "rank": int(list(ranking.index).index(s) + 1) if s in ranking.index else None})
    hold.sort(key=lambda h: -h["value"])
    top = [{"symbol": s, "name": name(s), "industry": getattr(meta.get(s), "industry", ""), "score": round(float(v), 2),
            "close": round(float(last.get(s)), 2), "held": s in rb["pos"]} for s, v in ranking.head(40).items()]
    summ = rotation.summary(rb, last)
    reconcile.assert_balanced(rotation.equity(rb, last), {s: p["qty"] for s, p in rb["pos"].items()}, last,
                              rb["cash"], "rotation book")
    if abs(sum(h["value"] for h in hold) + rb["cash"] - summ["equity"]) > len(hold) + 1:   # rounding only
        raise reconcile.BookMismatch("rotation book: holdings table does not add up to the stated value")
    out = {"summary": summ, "holdings": hold, "ranking": top, "pending": rb.get("pending"),
           "history": rb["history"][-400:], "trades": rb["trades"][-60:], "taxes": rb["taxes"],
           "rules": {k: getattr(C, k) for k in ("ROT_N", "ROT_BUFFER", "ROT_BEAR_INVEST", "ROT_CASH_RATE", "ROT_CAPITAL")},
           "mom30_source": tick or "unavailable (no free source responded this run)"}
    out["ledger"] = list(reversed(rb.get("ledger", [])))
    out["rebalances"] = list(reversed(rb.get("rebalances", [])))
    out["realised"] = round(sum(t["pnl"] for t in rb["trades"]))
    out["trades_all"] = rb["trades"][-1000:]
    out["fy_gains"] = rb.get("fy_gains", {})
    out["tax_rules"] = _tax_rules()
    out["charges"] = round(sum(x["costs"] for x in rb.get("ledger", [])))
    out["taxes_paid"] = round(sum(t["tax"] for t in rb.get("taxes", [])))
    out["eligible"] = int(len(ranking))
    if new_signal and rb.get("pending"):
        names = {s: name(s) for s in rb["pending"]["targets"] + list(rb["pos"])}
        notify.rebalance_email(rb["pending"], out["summary"], names, os.getenv("DASHBOARD_URL", ""))
        try:
            telegram.rotation_orders(rb["pending"], out["summary"], names, os.getenv("DASHBOARD_URL", ""))
        except Exception as e:
            print("[rotation] telegram skipped:", type(e).__name__)
    print(f"[rotation] {out['summary']}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-fundamentals", action="store_true")
    main(ap.parse_args().refresh_fundamentals)
