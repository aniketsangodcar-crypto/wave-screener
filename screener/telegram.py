"""Telegram messages for the two paper books. Needs the TELEGRAM_TOKEN and TELEGRAM_CHAT_ID secrets; silent without them.

What is sent:
  - rotation rebalance orders and long-term buy/sell orders, as soon as they are queued (for the next open)
  - holding alerts (results, dividends, 52-week highs/lows, big moves, thesis weakening) - see screener/watch.py
  - new RED / AMBER early warnings from the Risk & Quality monitor (each warning once)
  - a ledger-check failure, immediately
  - one summary a day after the close (ALERTS runs only)
data/tg_sent.json remembers what went out, so nothing repeats. Never sends a trade instruction for real money.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from html import escape as e

from . import config as C

IST = timezone(timedelta(hours=5, minutes=30))
PATH = lambda: os.path.join(C.DATA_DIR, "tg_sent.json")  # noqa: E731
LIMIT = 3900                                   # Telegram allows 4096 characters per message


def enabled():
    return bool(os.getenv("TELEGRAM_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def _chunks(text):
    out, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > LIMIT and cur:
            out.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        out.append(cur)
    return out


def send(text):
    """Send HTML text (split if long). Returns True when every part was delivered."""
    if not enabled():
        return False
    import requests
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    ok = True
    for part in _chunks(text):
        for attempt in range(3):
            try:
                r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                  json={"chat_id": chat, "text": part, "parse_mode": "HTML",
                                        "disable_web_page_preview": True}, timeout=20)
                if r.status_code == 200:
                    break
                if r.status_code == 429:
                    time.sleep(int((r.json().get("parameters") or {}).get("retry_after", 3)))
                    continue
                print(f"[telegram] HTTP {r.status_code}: {r.text[:200]}")
            except Exception as ex:  # noqa: BLE001
                print(f"[telegram] {type(ex).__name__}")      # never print the URL: it contains the token
            time.sleep(2)
        else:
            ok = False
    return ok


def _load():
    if os.path.exists(PATH()):
        try:
            with open(PATH()) as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return {}
    return {}


def _save(sent):
    cut = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()
    sent = {k: v for k, v in sent.items() if v >= cut}
    os.makedirs(C.DATA_DIR, exist_ok=True)
    with open(PATH(), "w") as f:
        json.dump(sent, f, indent=0)


def _once(key, text):
    """Send text unless `key` already went out."""
    if not enabled():
        return False
    sent = _load()
    if key in sent:
        return False
    if send(text):
        sent[key] = datetime.now(timezone.utc).isoformat()
        _save(sent)
        return True
    return False


def _link(url, tab):
    return f"\n<a href='{e(url)}#{tab}'>Open dashboard</a>" if url else ""


def _rs(x):
    return f"Rs {x:,.0f}" if isinstance(x, (int, float)) else "n/a"


# ------------------------------------------------------------------ messages
def rotation_orders(pending, summary, names, url=""):
    o = pending.get("orders") or {}
    lines = [f"🔄 <b>Rotation rebalance</b> (signal {e(pending.get('signal_date', ''))}, fills at the next open)"]
    if pending.get("bear"):
        lines.append(f"⚠️ Nifty below its 200-day average: investing {pending.get('invest', 1) * 100:.0f}%")
    for x in o.get("sell", []):
        lines.append(f"🔴 SELL {e(x['symbol'])} x{x['qty']} - {e(x.get('why', ''))}")
    for x in o.get("trim", []):
        lines.append(f"🟠 TRIM {e(x['symbol'])} x{x['qty']}")
    for x in o.get("buy", []):
        lines.append(f"🟢 BUY {e(x['symbol'])} x{x['qty']} ~{_rs(x.get('amount'))} <i>{e(names.get(x['symbol'], ''))[:30]}</i>")
    if o.get("keep"):
        lines.append(f"⚪ Keep {len(o['keep'])}: {e(', '.join(o['keep'][:20]))}")
    if summary:
        lines.append(f"\nBook {_rs(summary.get('equity'))} ({summary.get('return_pct', 0):+.2f}%)")
    lines.append("<i>Paper book, research only.</i>" + _link(url, "rot"))
    return _once(f"rot|{pending.get('signal_date')}", "\n".join(lines))


def longterm_orders(pending, url=""):
    o = pending.get("orders") or {}
    lines = [f"🏦 <b>Long-term book</b> (signal {e(pending.get('signal_date', ''))}, fills at the next open)"]
    for x in o.get("sell", []):
        lines.append(f"🔴 SELL {e(x['symbol'])} - {e(x.get('why', ''))}")
    for x in o.get("buy", []):
        lines.append(f"🟢 BUY {e(x['symbol'])} ~{_rs(C.LT_CAPITAL / C.LT_N)} - {e(x.get('why', ''))}")
    lines.append("<i>Paper book, research only.</i>" + _link(url, "lt"))
    key = f"lt|{pending.get('signal_date')}|" + ",".join(sorted(x["symbol"] for x in o.get("sell", []) + o.get("buy", [])))
    return _once(key, "\n".join(lines))


def holding_alerts(items, url=""):
    """items from watch.collect (already filtered to new ones). Returns True when delivered."""
    if not items or not enabled():
        return False
    icon = {"Results soon": "📅", "Dividend soon": "💰", "New 52-week high": "🚀", "New 52-week low": "📉", "Big move": "⚡",
            "News red flag": "🚩", "Long-term thesis weakening": "⚠️", "Near the long-term safety net": "🛑", "Rotation will sell": "🔻"}
    lines = [f"🔔 <b>{len(items)} new alert{'s' if len(items) > 1 else ''}</b> ({datetime.now(IST):%d %b})"]
    for a in items:
        lines.append(f"{icon.get(a['kind'], '•')} <b>{e(a['symbol'])}</b> {e(a['kind'])}: {e(a['text'])} <i>({e(a['book'])})</i>")
    lines.append(_link(url, "risk").strip())
    return send("\n".join(lines))


def warnings(intel, url=""):
    """New RED / AMBER warnings from the Risk & Quality monitor, each once."""
    if not intel or not enabled() or os.getenv("ALERTS", "0") != "1":
        return 0
    sent = _load()
    new = []
    for h in intel.get("holdings", []):
        for w in h.get("warnings", []):
            if w["code"] in ("stale_fundamentals", "results_due"):      # stale data is shown on the site; results go via alerts
                continue
            k = f"warn|{h['symbol']}|{w['code']}|{w.get('as_of')}"
            if k not in sent:
                new.append((h, w, k))
    if not new:
        return 0
    new.sort(key=lambda x: (x[1]["level"] != "RED", x[0]["symbol"]))
    bn = {"rotation": "Rotation", "longterm": "Long term"}
    lines = [f"🚦 <b>{len(new)} new warning{'s' if len(new) > 1 else ''}</b> on holdings"]
    for h, w, _ in new[:40]:
        lines.append(f"{'🔴' if w['level'] == 'RED' else '🟠'} <b>{e(h['symbol'])}</b> ({bn.get(h['book'], h['book'])}): "
                     f"{e(w['text'])} <i>- {e(w['source'])}</i>")
    if len(new) > 40:
        lines.append(f"... and {len(new) - 40} more on the dashboard")
    lines.append(_link(url, "risk").strip())
    if send("\n".join(lines)):
        now = datetime.now(timezone.utc).isoformat()
        for _, _, k in new:
            sent[k] = now
        _save(sent)
        return len(new)
    return 0


def integrity_failure(book, errors):
    if not errors:
        return False
    day = datetime.now(IST).strftime("%Y-%m-%d")
    return _once(f"integrity|{book}|{day}", f"❗ <b>Ledger check failed: {e(book)}</b>\nThe save was refused and the previous "
                                           f"file kept.\n" + "\n".join(f"• {e(x)}" for x in errors[:5]))


def daily_summary(v2_out, intel, url=""):
    """One message per session, sent on the after-close (ALERTS) run."""
    if not enabled() or os.getenv("ALERTS", "0") != "1" or not v2_out:
        return False
    session = v2_out.get("session_date") or (intel or {}).get("session")
    rot, lt = v2_out.get("rotation") or {}, v2_out.get("longterm") or {}
    rs, ls = rot.get("summary") or {}, lt.get("summary") or {}
    lines = [f"📊 <b>Wave Screener - {e(str(session))}</b>"]
    if rs:
        lines.append(f"🔄 Rotation {_rs(rs.get('equity'))} ({rs.get('return_pct', 0):+.2f}%) | Nifty {rs.get('nifty_pct') or 0:+.2f}%"
                     f" | {rs.get('holdings', 0)} stocks, cash {_rs(rs.get('cash'))}")
    if ls:
        lines.append(f"🏦 Long term {_rs(ls.get('equity'))} ({ls.get('return_pct', 0):+.2f}%) | {ls.get('holdings', 0)} stocks, "
                     f"cash {_rs(ls.get('cash'))}")
    if intel:
        c = intel.get("combined") or {}
        lines.append(f"💼 Combined {_rs(c.get('equity'))} ({c.get('return_pct', 0):+.2f}%) | "
                     f"🔴 {intel['counts']['RED']} 🟠 {intel['counts']['AMBER']} 🟢 {intel['counts']['GREEN']}")
        movers = sorted((h for h in intel.get("holdings", []) if h.get("pnl_pct") is not None), key=lambda h: h["pnl_pct"])
        if movers:
            best, worst = movers[-1], movers[0]
            lines.append(f"Best {e(best['symbol'])} {best['pnl_pct']:+.1f}% · worst {e(worst['symbol'])} {worst['pnl_pct']:+.1f}% (since purchase)")
    for name, b in (("Rotation", rot), ("Long term", lt)):
        p = b.get("pending")
        if p:
            o = p.get("orders") or {}
            lines.append(f"⏭ {name}: {len(o.get('sell', []))} sell, {len(o.get('buy', []))} buy queued for the next open")
    regime = (v2_out.get("regime") or {}).get("state")
    if regime:
        lines.append(f"Market regime: {e(str(regime))}")
    lines.append("<i>Paper books, research only, not advice.</i>" + _link(url, "overview"))
    return _once(f"daily|{session}", "\n".join(lines))
