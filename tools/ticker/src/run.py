"""Entry point.  python -m src.run analyse | scan | commands | one SYMBOL"""
from __future__ import annotations

import json
import re
import sys
import traceback
from datetime import datetime, timezone, timedelta

from . import ai, config, data, metrics, nse, technicals, wave
from .telegram import esc, send, commands as tg_commands

IST = timezone(timedelta(hours=5, minutes=30))


def now():
    return datetime.now(IST)


# ---------- storage ----------
def load(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return default


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str, ensure_ascii=False))


def watchlist():
    return load(config.WATCHLIST, {"tickers": []})


def state():
    s = load(config.STATE, {})
    for k, d in (("sent", {}), ("seen_news", []), ("seen_docs", []), ("status", {}), ("tg_offset", 0)):
        s.setdefault(k, d)
    return s


def once(st, key) -> bool:
    """True the first time a key is seen (dedupes alerts)."""
    if key in st["sent"]:
        return False
    st["sent"][key] = now().isoformat()
    return True


def link(sym):
    return f'\n<a href="{config.PAGES_URL}/stock.html?s={sym}">Open page</a>' if config.PAGES_URL else ""


# ---------- red flags ----------
def red_flags(sym, nums, anns, insiders, pledge_pct):
    flags = []
    for a in anns or []:
        for f in a["red_flags"]:
            flags.append({"type": f, "detail": a["subject"][:140], "date": a["date"], "severity": "high"})
    if insiders and insiders["sell_cr"] > max(1.0, insiders["buy_cr"] * 2):
        flags.append({"type": "Insider selling", "severity": "medium",
                      "detail": f"Promoters/directors sold ₹{insiders['sell_cr']} cr vs bought ₹{insiders['buy_cr']} cr in {insiders['days']}d"})
    if pledge_pct is not None and pledge_pct > 10:
        flags.append({"type": "Promoter pledge", "severity": "high" if pledge_pct > 25 else "medium",
                      "detail": f"{pledge_pct}% of promoter shares pledged"})
    q6, q7 = nums["q6"], nums["q7"]
    if q6["net_debt_ebitda"] is not None and q6["net_debt_ebitda"] > 3:
        flags.append({"type": "High leverage", "severity": "medium", "detail": f"Net debt/EBITDA {q6['net_debt_ebitda']}x"})
    if q6["interest_cover"] is not None and q6["interest_cover"] < 2:
        flags.append({"type": "Weak interest cover", "severity": "high", "detail": f"EBIT covers interest only {q6['interest_cover']}x"})
    if q7["fcf_conversion"] is not None and q7["fcf_conversion"] < 50:
        flags.append({"type": "Poor cash conversion", "severity": "medium", "detail": f"Only {q7['fcf_conversion']}% of profit became free cash"})
    return flags


# ---------- peers ----------
def peer_row(sym):
    try:
        d = data.fetch(sym)
        info, fin = d["info"], d["fin"]
        n = metrics.analyse_numbers(info, fin)
        i = len(fin["years"]) - 1
        rev, ebitda = (fin["revenue"][i], fin["ebitda"][i]) if i >= 0 else (None, None)
        cogs = next((x["per_100"] for x in n["cost_per_100"]["items"] if x["label"].startswith("Raw")), None)
        return {"symbol": sym, "name": info["name"], "revenue_cr": metrics.cr(rev),
                "ebitda_margin": round(ebitda / rev * 100, 1) if (rev and ebitda) else None,
                "direct_cost_per_100": cogs, "revenue_cagr": n["q4"]["revenue_cagr"], "roic": n["q5"]["roic"],
                "net_debt_ebitda": n["q6"]["net_debt_ebitda"], "pe": n["q10"]["pe"]}
    except Exception as e:  # noqa: BLE001
        print(f"[peer {sym}] {e}")
        return {"symbol": sym, "error": "data unavailable"}


# ---------- full analysis ----------
def analyse_one(entry, st, notify=True):
    sym = entry["symbol"]
    print(f"== {sym}")
    d = data.fetch(sym)
    info, fin = d["info"], d["fin"]
    anns = nse.announcements(sym, days=60)
    insiders = nse.insider_trades(sym)
    pledge_pct = nse.pledge(sym)
    results = nse.next_results_date(sym)
    m = re.search(r"\d{4}-\d{2}-\d{2}", d["calendar"].get("Earnings Date", ""))
    if not results and m:
        days = (datetime.fromisoformat(m.group()).date() - now().date()).days
        results = {"date": m.group(), "purpose": "Earnings (Yahoo)", "days_away": days} if days >= 0 else None
    nums = metrics.analyse_numbers(info, fin, {"pledge_pct": pledge_pct})
    tech = technicals.analyse(d["history"])

    peers = entry.get("peers") or ai.suggest_peers(sym, info)
    peer_rows = [peer_row(p) for p in peers[:3]]
    latest_doc = next((a for a in (anns or []) if a["investor_doc"] and a["url"].lower().endswith(".pdf")), None)
    doc_text = nse.pdf_text(latest_doc["url"]) if latest_doc else ""
    news = nse.news(info["name"], sym)
    answers = ai.analyse(sym, info, nums, tech, doc_text, news, peer_rows)
    flags = red_flags(sym, nums, anns, insiders, pledge_pct)

    data_flags = []
    for k in ("q4", "q5", "q6", "q7", "q8", "q9", "q10", "cost_per_100"):
        data_flags += nums[k].get("flags", [])
    data_flags += nums["dcf"].get("flags", [])
    data_flags += answers.get("flags", [])
    if anns is None:
        data_flags.append("NSE filings unreachable this run (cloud IP blocked) — reports/red flags may be incomplete")

    prev = load(config.STOCK_DIR / f"{sym}.json", {})
    record = {
        "symbol": sym, "updated": now().isoformat(timespec="minutes"), "added": entry.get("added"),
        "info": info, "numbers": nums, "technicals": tech, "answers": answers, "peers": peer_rows,
        "red_flags": flags, "results_date": results, "insiders": insiders, "news": news,
        "announcements": (anns or [])[:15], "reports": prev.get("reports", []), "data_flags": sorted(set(data_flags)),
    }
    record["verdict"] = wave.verdict_for(sym)
    _gate_plan(record)
    save(config.STOCK_DIR / f"{sym}.json", record)
    st["status"][sym] = {"darvas": tech.get("darvas", {}).get("status"), "close": tech.get("close"),
                         "setup": tech.get("swing", {}).get("setup")}
    if notify and once(st, f"added:{sym}"):
        send(digest(record))
    return summary(record)


def _gate_plan(rec):
    """Phase 2: an AVOID (or no-data) verdict gets no buy-above plan anywhere - page, index or Telegram."""
    v = rec.get("verdict") or {}
    sw = (rec.get("technicals") or {}).get("swing")
    if sw is not None and not wave.allows_plan(v):
        rec["technicals"]["swing"] = {"setup": "avoid", "note": f"Verdict {v.get('verdict')}: no buy plan "
                                      f"({'; '.join(v.get('caps') or [])[:140] or v.get('reason', '')})"}


def summary(r):
    t, a = r["technicals"], r["answers"]
    v = wave.verdict_for(r["symbol"])
    return {"symbol": r["symbol"], "name": r["info"]["name"], "sector": r["info"]["sector"], "added": r.get("added"),
            "price": t.get("close"), "pct_from_52w_high": t.get("pct_from_52w_high"),
            "darvas": (t.get("darvas") or {}).get("status"), "setup": (t.get("swing") or {}).get("setup"),
            "trigger": (t.get("swing") or {}).get("entry") if wave.allows_plan(v) else None,
            "snowflake": r["numbers"]["snowflake"],
            "verdict": v["verdict"], "verdict_reason": v.get("reason"), "verdict_caps": v.get("caps"),
            "verdict_plan": v.get("plan"), "verdict_source": v.get("source"), "ai_view": a.get("verdict", ""),
            "checks": {k: r["numbers"].get("checks", {}).get(k) for k in ("passed", "answered")},
            "valuation_method": r["numbers"]["dcf"].get("method_label"), "pe": r["numbers"]["q10"]["pe"],
            "fair_value": r["numbers"]["dcf"].get("base"), "upside": r["numbers"]["dcf"].get("upside_base"),
            "red_flags": len(r["red_flags"]), "results": (r.get("results_date") or {}).get("date"),
            "updated": r["updated"]}


def digest(r):
    a, t, n = r["answers"], r["technicals"], r["numbers"]
    sw = t.get("swing", {})
    lines = [f"<b>🔍 {esc(r['info']['name'])} ({r['symbol']}) — added to watchlist</b>", ""]
    for i in range(1, 11):
        lines.append(f"<b>{i}.</b> {esc(a.get(f'q{i}', ''))}")
    if a.get("unit_economics"):
        lines += ["", "<b>💰 Cost per unit</b>"] + [f"• {esc(u.get('plain'))} <i>({esc(u.get('source'))})</i>" for u in a["unit_economics"]]
    c100 = n["cost_per_100"]["items"]
    if c100:
        lines += ["", "<b>Of every ₹100 of sales</b>"] + [f"• {esc(x['label'])}: ₹{x['per_100']}" for x in c100]
    dcf = n["dcf"]
    if "base" in dcf:
        lines += ["", f"<b>Fair value ({esc(dcf.get('method_label', 'model'))})</b> ₹{dcf['bear']:,.0f} / ₹{dcf['base']:,.0f} / ₹{dcf['bull']:,.0f} (bear/base/bull) — base {dcf['upside_base']}% vs price"]
    lines += ["", f"<b>📦 Box:</b> {esc(t.get('darvas', {}).get('status'))}  <b>Trend:</b> {esc(t.get('trend'))}",
              f"<b>Breakout zones:</b> {', '.join(f'₹{x}' for x in t.get('breakout_zones', [])) or 'n/a'}",
              f"<b>Support:</b> {', '.join(f'₹{x}' for x in t.get('support_zones', [])) or 'n/a'}"]
    if sw.get("entry"):
        lines.append(f"<b>Swing ({esc(sw['setup'])}):</b> buy &gt; ₹{sw['entry']} · SL ₹{sw['stop']} · T ₹{sw['target']} ({sw['risk_pct']}% risk)")
    if r["red_flags"]:
        lines += ["", "<b>🚩 Red flags</b>"] + [f"• {esc(f['type'])}: {esc(f['detail'])}" for f in r["red_flags"][:5]]
    lines += ["", f"🐂 {esc(a.get('bull'))}", f"🐻 {esc(a.get('bear'))}", f"⚖️ <b>{esc(a.get('verdict'))}</b>"]
    if r["data_flags"]:
        lines += ["", "<i>⚠️ Unverified: " + esc("; ".join(r["data_flags"][:4])) + "</i>"]
    return "\n".join(lines) + link(r["symbol"])


def write_index(rows=None):
    """Always rebuild the page list from the watchlist + saved stock files, so nothing can drop off."""
    rows = []
    for e in watchlist()["tickers"]:
        rec = load(config.STOCK_DIR / f"{e['symbol']}.json", None)
        if rec:
            rows.append(summary(rec))
    save(config.DOCS_DATA / "watchlist.json", {"updated": now().isoformat(timespec="minutes"), "stocks": rows})


def cmd_analyse():
    cmd_commands()   # pick up any /add first, in case the bot schedule was skipped
    wl, st = watchlist(), state()
    rows = []
    for e in wl["tickers"]:
        try:
            rows.append(analyse_one(e, st))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    write_index(rows)
    save(config.STATE, st)


# ---------- intraday scan: breakouts, news, filings, flags, results ----------
def cmd_scan():
    cmd_commands()   # pick up any /add first, in case the bot schedule was skipped
    wl, st = watchlist(), state()
    import yfinance as yf
    rows = []
    for e in wl["tickers"]:
        sym = e["symbol"]
        rec = load(config.STOCK_DIR / f"{sym}.json", None)
        if rec is None:
            try:
                rows.append(analyse_one(e, st))
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            continue
        try:
            hist = yf.Ticker(f"{sym}.NS").history(period="2y", interval="1d", auto_adjust=False)
            tech = technicals.analyse(hist)
            prev = st["status"].get(sym, {})
            rec["technicals"] = tech
            rec["verdict"] = wave.verdict_for(sym)
            _gate_plan(rec)
            tech = rec["technicals"]
            check_breakout(sym, rec, tech, prev, st)
            st["status"][sym] = {"darvas": tech["darvas"]["status"], "close": tech["close"], "setup": tech["swing"]["setup"]}
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        check_news(sym, rec, st)
        check_filings(sym, rec, st)
        check_results(sym, rec, st)
        rec["updated"] = now().isoformat(timespec="minutes")
        save(config.STOCK_DIR / f"{sym}.json", rec)
        rows.append(summary(rec))
    write_index(rows)
    save(config.STATE, st)


def check_breakout(sym, rec, tech, prev, st):
    name, today = rec["info"]["name"], now().date().isoformat()
    sw, box, close = tech["swing"], tech["darvas"], tech["close"]
    ok = wave.allows_plan(rec.get("verdict"))    # AVOID / no data: breakout alerts would be a buy signal in disguise
    if ok and box["status"] == "fresh breakout" and prev.get("darvas") != "fresh breakout" and once(st, f"bo:{sym}:{today}"):
        send(f"🚀 <b>{esc(name)} ({sym}) broke out of its Darvas box</b>\nClose ₹{close} above box top ₹{box['top']} · "
             f"volume {tech.get('volume_vs_avg')}x avg\nPlan: entry ₹{sw.get('entry')} · SL ₹{sw.get('stop')} · T ₹{sw.get('target')}{link(sym)}")
    elif box["status"] == "breakdown" and prev.get("darvas") != "breakdown" and once(st, f"bd:{sym}:{today}"):
        send(f"⚠️ <b>{esc(name)} ({sym}) broke DOWN out of its box</b> — close ₹{close}. Exit/avoid longs.{link(sym)}")
    for z in tech["breakout_zones"][:1]:
        pc = prev.get("close")
        if ok and pc and pc < z * 0.985 <= close and once(st, f"near:{sym}:{z}:{today}"):
            send(f"👀 <b>{esc(name)} ({sym})</b> is {round((z / close - 1) * 100, 1)}% from breakout zone ₹{z} (close ₹{close}).{link(sym)}")
    if ok and sw.get("setup") == "ready" and prev.get("setup") != "ready" and once(st, f"ready:{sym}:{today}"):
        send(f"✅ <b>Swing setup ready: {esc(name)} ({sym})</b>\n{esc(sw['note'])}\nBuy &gt; ₹{sw['entry']} · SL ₹{sw['stop']} · "
             f"T ₹{sw['target']} ({sw['risk_pct']}% risk){link(sym)}")


def check_news(sym, rec, st):
    items = nse.news(rec["info"]["name"], sym)
    new = [n for n in items if n["id"] not in st["seen_news"]]
    st["seen_news"] = (st["seen_news"] + [n["id"] for n in new])[-1500:]
    if new and rec.get("news"):  # skip the very first fill to avoid spam
        lines = [f"📰 <b>{esc(rec['info']['name'])} ({sym}) — news</b>"]
        take = ai.gemini(f"For an investor in {rec['info']['name']}, rate each headline's price impact in under 12 words. "
                         f'Return JSON {{"items":[{{"t":headline,"impact":"+/-/0 short note"}}]}}. Headlines: '
                         f"{json.dumps([n['title'] for n in new[:5]])}")
        notes = {i.get("t"): i.get("impact") for i in (take or {}).get("items", [])} if isinstance(take, dict) else {}
        for n in new[:5]:
            lines.append(f"• <a href=\"{n['link']}\">{esc(n['title'])}</a>" + (f"\n  <i>{esc(notes.get(n['title']))}</i>" if notes.get(n["title"]) else ""))
        send("\n".join(lines))
    rec["news"] = (new + rec.get("news", []))[:15]


def check_filings(sym, rec, st):
    anns = nse.announcements(sym, days=7)
    if anns is None:
        return
    for a in anns:
        if a["id"] in st["seen_docs"]:
            continue
        st["seen_docs"].append(a["id"])
        if a["red_flags"]:
            send(f"🚩 <b>{esc(rec['info']['name'])} ({sym}) — {esc(', '.join(a['red_flags']))}</b>\n{esc(a['subject'])}\n{a['url']}")
            rec["red_flags"] = [{"type": f, "detail": a["subject"][:140], "date": a["date"], "severity": "high"}
                                for f in a["red_flags"]] + rec.get("red_flags", [])
        if a["investor_doc"]:
            text = nse.pdf_text(a["url"])
            db = ai.debrief(sym, rec["info"]["name"], a["subject"], text, rec["numbers"])
            report = {"date": a["date"], "subject": a["subject"], "url": a["url"], "debrief": db}
            rec["reports"] = ([report] + rec.get("reports", []))[:12]
            if db:
                msg = [f"📑 <b>New report: {esc(rec['info']['name'])} ({sym})</b>", esc(a["subject"]), "",
                       f"<b>{esc(db.get('headline'))}</b>"] + [f"• {esc(k)}" for k in db.get("key_numbers", [])] + \
                      [f"• {esc(u)}" for u in db.get("unit_metrics", [])] + \
                      [f"Guidance: {esc(db.get('guidance'))}", f"Changed: {esc(db.get('changes'))}",
                       f"Impact: <b>{esc(db.get('impact'))}</b> — {esc(db.get('action'))}"]
                if db.get("red_flags"):
                    msg.append("🚩 " + esc("; ".join(db["red_flags"])))
                send("\n".join(msg) + f"\n{a['url']}")
            else:
                send(f"📑 <b>New filing: {esc(rec['info']['name'])} ({sym})</b>\n{esc(a['subject'])}\n{a['url']}")
    st["seen_docs"] = st["seen_docs"][-3000:]


def check_results(sym, rec, st):
    r = nse.next_results_date(sym) or rec.get("results_date")
    if not r:
        return
    rec["results_date"] = r
    days = r.get("days_away")
    if days is not None and 0 <= days <= 2 and once(st, f"res:{sym}:{r['date']}"):
        send(f"📅 <b>{esc(rec['info']['name'])} ({sym}) results in {days} day(s)</b> — {r['date']}\n{esc(r.get('purpose'))}\n"
             f"Box: {rec['technicals'].get('darvas', {}).get('status')} · consider tightening stops before the number.")


# ---------- Telegram commands ----------
HELP = ("<b>Commands</b>\n/add SYMBOL [PEER1 PEER2 PEER3] — analyse & watch\n/remove SYMBOL\n/list — watchlist with setups\n"
        "/refresh SYMBOL — re-run full analysis\n/help")


def cmd_commands():
    wl, st = watchlist(), state()
    cmds, st["tg_offset"] = tg_commands(st["tg_offset"])
    changed = False
    syms = {e["symbol"] for e in wl["tickers"]}
    for c, args in cmds:
        if c == "/add" and args:
            sym, peers = args[0], args[1:4]
            if sym not in syms:
                entry = {"symbol": sym, "added": now().date().isoformat(), "peers": peers}
                wl["tickers"].append(entry)
                syms.add(sym)
                changed = True
                send(f"⏳ Analysing {sym}…")
                try:
                    analyse_one(entry, st)
                except Exception as e:  # noqa: BLE001
                    send(f"❌ Could not analyse {sym}: {esc(e)} — check the NSE symbol.")
                    wl["tickers"] = [x for x in wl["tickers"] if x["symbol"] != sym]
            else:
                send(f"{sym} is already on the watchlist.")
        elif c == "/remove" and args:
            wl["tickers"] = [e for e in wl["tickers"] if e["symbol"] != args[0]]
            (config.STOCK_DIR / f"{args[0]}.json").unlink(missing_ok=True)
            changed = True
            send(f"🗑 Removed {args[0]}.")
        elif c == "/refresh" and args:
            e = next((x for x in wl["tickers"] if x["symbol"] == args[0]), None)
            if e:
                st["sent"].pop(f"added:{e['symbol']}", None)
                analyse_one(e, st)
                changed = True
        elif c == "/list":
            idx = load(config.DOCS_DATA / "watchlist.json", {"stocks": []})["stocks"]
            send("<b>Watchlist</b>\n" + "\n".join(
                f"• {s['symbol']} ₹{s['price']} · box {s['darvas']} · {s['setup']}" + (f" &gt; ₹{s['trigger']}" if s.get("trigger") else "")
                for s in idx) if idx else "Watchlist is empty. /add SYMBOL")
        elif c in ("/help", "/start"):
            send(HELP)
    save(config.WATCHLIST, wl)
    save(config.STATE, st)
    if changed:
        rows = [summary(load(config.STOCK_DIR / f"{e['symbol']}.json", None)) for e in wl["tickers"]
                if (config.STOCK_DIR / f"{e['symbol']}.json").exists()]
        write_index(rows)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "analyse"
    if mode == "one":
        st = state()
        e = next((x for x in watchlist()["tickers"] if x["symbol"] == sys.argv[2]), {"symbol": sys.argv[2]})
        analyse_one(e, st, notify=False)
        save(config.STATE, st)
    else:
        {"analyse": cmd_analyse, "scan": cmd_scan, "commands": cmd_commands}[mode]()
