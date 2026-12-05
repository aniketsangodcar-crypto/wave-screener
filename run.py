"""Wave Screener: Buffett gate -> trend timing -> AI veto -> dashboard + alerts.

python run.py                      # normal run
python run.py --refresh-fundamentals
"""
import argparse
import os
from datetime import datetime, timedelta, timezone

from screener import ai, alerts, data, holdings, market, news, paper, private, render, signals
from screener import config as C

IST = timezone(timedelta(hours=5, minutes=30))


def main(refresh=False):
    uni = data.load_universe()
    meta = {r.symbol: r for r in uni.itertuples()}
    syms = list(meta)

    port = holdings.load()
    for s in port.get("symbol", []):          # always track what you own, even outside Nifty 500
        s = str(s).strip().upper()
        if s not in meta:
            syms.append(s)

    book = paper.load()
    for p in book["open"]:                     # keep pricing paper positions even if they leave the index
        if p["symbol"] not in syms:
            syms.append(p["symbol"])

    prices = data.load_prices(syms)
    funds = data.load_fundamentals(syms, force=refresh)
    idx = prices.pop("^NSEI", None)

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

    # News + AI only for the shortlist (keeps free-tier usage tiny)
    by_sym = {r["symbol"]: r for r in rows}
    owned = [by_sym[str(s).strip().upper()] for s in port.get("symbol", []) if str(s).strip().upper() in by_sym]
    seen, shortlist = set(), []
    for r in owned + mom + core[:5] + watch:
        if r["symbol"] not in seen:
            seen.add(r["symbol"]); shortlist.append(r)
    shortlist = shortlist[:C.NEWS_TOP_N + len(owned)]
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

    now = datetime.now(IST)
    nifty_close = round(float(idx["Close"].iloc[-1]), 2) if idx is not None and len(idx) else None
    if paper.should_update(now):
        book = paper.update(book, by_sym, mom, core, nifty_close, now)
        paper.save(book)
        print(f"[paper] {len(book['open'])} open, {len(book['closed'])} closed")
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
    paper_syms = [p["symbol"] for p in book["open"]] + [p["symbol"] for p in book["closed"][-30:]]
    mkt_ctx = market.context(rows, idx)
    spe = market.sector_pe(rows)
    fins = market.financials(detail)
    if idx is not None:
        prices["NIFTY"] = idx
    price_series = render.series(prices, list(dict.fromkeys(detail + paper_syms + ["NIFTY"])))

    result = {
        "market": mkt_ctx, "sector_pe": spe, "financials": fins,
        "run_at_ist": run_at,
        "private_enc": priv_enc, "private_state": priv_state,
        "is_close_run": now.hour >= 15,
        "market_mood": review.get("market_mood", ""),
        "ai_model": review.get("model"),
        "stats": {"universe": len(rows), "gate": sum(r["gate"] for r in rows),
                  "trend": sum(r["gate"] and r["tech"]["trend_ok"] for r in rows)},
        "momentum": mom, "core": core, "watch": watch,
        "holdings": hold_review,
        "paper": {"summary": paper.summary(book), "open": book["open"], "closed": book["closed"][-100:],
                  "history": book["history"], "analytics": paper.analytics(book, by_sym)},
    }
    render.write(result, sorted(rows, key=lambda r: (-r["gate"], -r["tech"]["rs"])), price_series)
    alerts.send(result, os.getenv("DASHBOARD_URL", ""))
    print(f"[done] {result['stats']} | breakouts {len(mom)} | core {len(core)} | on deck {len(watch)}")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-fundamentals", action="store_true")
    main(ap.parse_args().refresh_fundamentals)
