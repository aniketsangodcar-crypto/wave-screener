"""Daily email alerts for what the two paper books hold (and are about to buy).

Each alert is sent once: data/alerts_sent.json remembers what went out. Runs only when ALERTS=1
(the after-close run and manual runs), so there is at most one alert email a day.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from html import escape as e

from . import config as C
from . import notify, telegram

PATH = lambda: os.path.join(C.DATA_DIR, "alerts_sent.json")  # noqa: E731
IST = timezone(timedelta(hours=5, minutes=30))


def _date(ts):
    try:
        return datetime.fromtimestamp(float(ts), IST).date() if ts else None
    except (TypeError, ValueError, OSError):
        return None


def collect(v2_out, rows, today=None):
    """List of {symbol, book, kind, key, text} for holdings and queued buys."""
    today = today or datetime.now(IST).date()
    by = {r["symbol"]: r for r in rows}
    rot, lt = (v2_out or {}).get("rotation") or {}, (v2_out or {}).get("longterm") or {}
    watch = {}
    for h in rot.get("holdings", []):
        watch.setdefault(h["symbol"], {})["rotation"] = h
    for h in lt.get("holdings", []):
        watch.setdefault(h["symbol"], {})["long-term"] = h
    for book, o in (("rotation", rot.get("pending")), ("long-term", lt.get("pending"))):
        for x in ((o or {}).get("orders") or {}).get("buy", []):
            watch.setdefault(x["symbol"], {}).setdefault(book + " (buying)", x)
    rank = {x["symbol"]: i + 1 for i, x in enumerate(rot.get("ranking", []))}
    out = []
    for sym, books in watch.items():
        r = by.get(sym) or {}
        f, t = r.get("fund") or {}, r.get("tech") or {}
        bk = ", ".join(books)
        add = lambda kind, key, text: out.append({"symbol": sym, "book": bk, "kind": kind, "key": str(key), "text": text})  # noqa: E731
        d = _date(f.get("earningsTimestamp"))
        if d and today <= d <= today + timedelta(days=7):
            add("Results soon", d, f"Quarterly results expected on {d:%d %b}. Prices often move sharply around results.")
        d = _date(f.get("exDividendDate"))
        if d and today <= d <= today + timedelta(days=7):
            add("Dividend soon", d, f"Ex-dividend on {d:%d %b}" + (f" (about Rs {f['dividendRate']:.2f} a share a year)." if f.get("dividendRate") else "."))
        c, hi, lo = t.get("close"), t.get("hi52"), t.get("lo52")
        if c and hi and c >= hi * 0.999:
            add("New 52-week high", today, f"Closed at Rs {c:,.2f}, a new 1-year high.")
        if c and lo and c <= lo * 1.001:
            add("New 52-week low", today, f"Closed at Rs {c:,.2f}, a new 1-year low.")
        ch = t.get("chg_1d")
        if ch is not None and abs(ch) >= 5:
            add("Big move", today, f"{'Up' if ch > 0 else 'Down'} {abs(ch):.1f}% today.")
        if (r.get("ai") or {}).get("red_flag"):
            add("News red flag", (r["ai"].get("flag_reason") or "")[:60], r["ai"].get("flag_reason") or "AI flagged negative news.")
        lh = books.get("long-term")
        if lh and lh.get("strikes"):
            add("Long-term thesis weakening", f"{lh['strikes']}:{lh.get('note')}",
                f"{lh.get('note')} ({lh['strikes']} of {lt.get('rules', {}).get('fail_sessions', 3)} sessions; sold if it continues).")
        if lh and (lh.get("pnl_pct") or 0) <= -30:
            add("Near the long-term safety net", today.isocalendar()[1],
                f"Down {abs(lh['pnl_pct']):.0f}% from purchase; the book sells at -{C.LT_STOP:.0%}.")
        rh = books.get("rotation")
        if rh:
            rk = rank.get(sym)
            if rk is None or rk > 40:
                add("Rotation will sell", today.strftime("%Y-%m"),
                    "Dropped out of the top 40 momentum ranking: sold at the next monthly rebalance unless it recovers."
                    if rk is None else f"Momentum rank fell to {rk}: sold at the next monthly rebalance unless it recovers to the top 40.")
    return out


def run(v2_out, rows, url=""):
    if os.getenv("ALERTS", "0") != "1":
        return []
    sent = {}
    if os.path.exists(PATH()):
        with open(PATH()) as fh:
            sent = json.load(fh)
    items = [a for a in collect(v2_out, rows) if f"{a['symbol']}|{a['kind']}|{a['key']}" not in sent]
    if not items:
        print("[alerts] nothing new")
        return []
    rows_html = "".join(
        f"<tr><td style='padding:6px 10px 6px 0;vertical-align:top'><b>{e(a['symbol'])}</b><br><span style='color:#888;font-size:12px'>{e(a['book'])}</span></td>"
        f"<td style='padding:6px 10px 6px 0;vertical-align:top'><b>{e(a['kind'])}</b><br>{e(a['text'])}</td></tr>" for a in items)
    html = (f"<div style='font-family:Arial,sans-serif;font-size:14px'><p>{len(items)} new alert{'s' if len(items) > 1 else ''} for the Rs 5L paper books:</p>"
            f"<table style='border-collapse:collapse'>{rows_html}</table>"
            f"<p style='color:#888;font-size:12px'>Paper portfolios, research only, not advice. Open the dashboard: {e(url)}</p></div>")
    mailed = notify.send(f"Wave alerts: {len(items)} new ({datetime.now(IST):%d %b})", html)
    pinged = telegram.holding_alerts(items, url) if C.LEGACY_ALERTS else 0   # Phase 6: verdict_alerts owns Telegram
    if mailed or pinged:
        now = datetime.now(timezone.utc).isoformat()
        for a in items:
            sent[f"{a['symbol']}|{a['kind']}|{a['key']}"] = now
        cut = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()   # forget very old entries
        sent = {k: v for k, v in sent.items() if v >= cut}
        os.makedirs(C.DATA_DIR, exist_ok=True)
        with open(PATH(), "w") as fh:
            json.dump(sent, fh, indent=0)
    return items
