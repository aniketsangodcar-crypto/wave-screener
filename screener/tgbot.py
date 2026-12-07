"""Telegram commands: /status, /holdings, /warnings, /help.

GitHub Pages has no server, so a small workflow (.github/workflows/tgbot.yml) runs this every ~15 minutes: it reads new
messages with getUpdates, answers from the latest published docs/data.json and docs/intel.json, then acknowledges
the messages (Telegram forgets them), so nothing is committed and nothing is answered twice.
Only messages from TELEGRAM_CHAT_ID are answered; anyone else is ignored.

python -m screener.tgbot
"""
import json
import os
from html import escape as e

from . import config as C
from . import telegram

HELP = ("<b>Wave Screener bot</b>\n/status - both books, returns vs Nifty, queued orders\n/holdings - every holding with P&amp;L\n"
        "/warnings - red and amber flags with their source\n<i>Replies come within about 15 minutes (the bot checks on a schedule).</i>")


def _load(name):
    p = os.path.join(C.DOCS_DIR, name)
    if not os.path.exists(p):
        return None
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def _rs(x):
    return f"Rs {x:,.0f}" if isinstance(x, (int, float)) else "n/a"


def _pct(x):
    return f"{x:+.2f}%" if isinstance(x, (int, float)) else "n/a"


def status(d, intel):
    if not d:
        return "No data published yet."
    v2 = d.get("v2") or {}
    rot, lt = v2.get("rotation") or {}, v2.get("longterm") or {}
    rs, ls = rot.get("summary") or {}, lt.get("summary") or {}
    lines = [f"📊 <b>Status</b> - data from {e(d.get('run_at', '?'))}"]
    if rs:
        lines.append(f"🔄 Rotation {_rs(rs.get('equity'))} ({_pct(rs.get('return_pct'))}) | Nifty {_pct(rs.get('nifty_pct'))}"
                     f" | {rs.get('holdings', 0)} stocks | cash {_rs(rs.get('cash'))} | since {e(str(rs.get('since')))}")
    if ls:
        lines.append(f"🏦 Long term {_rs(ls.get('equity'))} ({_pct(ls.get('return_pct'))}) | {ls.get('holdings', 0)} stocks"
                     f" | cash {_rs(ls.get('cash'))}")
    if intel:
        c = intel.get("combined") or {}
        k = intel.get("counts") or {}
        lines.append(f"💼 Combined {_rs(c.get('equity'))} ({_pct(c.get('return_pct'))}) | unrealised {_rs(c.get('unrealised'))}"
                     f" | 🔴 {k.get('RED', 0)} 🟠 {k.get('AMBER', 0)} 🟢 {k.get('GREEN', 0)}")
    for name, b in (("Rotation", rot), ("Long term", lt)):
        p = b.get("pending")
        if p:
            o = p.get("orders") or {}
            lines.append(f"⏭ {name}: {len(o.get('sell', []))} sell, {len(o.get('buy', []))} buy at the next open")
    reg = v2.get("regime") or {}
    if reg.get("state"):
        lines.append(f"Market: {e(str(reg['state']))} (score {reg.get('score', '?')})")
    return "\n".join(lines)


def holdings(d):
    if not d:
        return "No data published yet."
    v2 = d.get("v2") or {}
    lines = [f"📋 <b>Holdings</b> - prices from {e(d.get('run_at', '?'))}"]
    for name, key in (("🔄 Rotation", "rotation"), ("🏦 Long term", "longterm")):
        hs = sorted((v2.get(key) or {}).get("holdings") or [], key=lambda h: -(h.get("pnl_pct") or 0))
        lines.append(f"\n<b>{name}</b> ({len(hs)})")
        for h in hs:
            extra = f" · rank {h['rank']}" if key == "rotation" and h.get("rank") else ""
            if key == "longterm" and h.get("strikes"):
                extra = f" · ⚠️ {h['strikes']} strike(s)"
            lines.append(f"{'🟢' if (h.get('pnl_pct') or 0) >= 0 else '🔴'} <b>{e(h['symbol'])}</b> {h.get('qty')} @ {h.get('entry_price')}"
                         f" → {h.get('last')} | {_rs(h.get('value'))} ({_pct(h.get('pnl_pct'))}){extra}")
    return "\n".join(lines)


def warnings(intel):
    if not intel:
        return "No warnings data yet (it appears after the next scan)."
    bn = {"rotation": "Rotation", "longterm": "Long term"}
    rows = [h for h in intel.get("holdings", []) if h.get("status") in ("RED", "AMBER")]
    if not rows:
        return "🟢 No warnings: every holding is green."
    lines = [f"🚦 <b>Warnings</b> - built {e(intel.get('generated_at', '?'))}"]
    for h in rows:
        ws = [w for w in h.get("warnings", []) if w["code"] != "stale_fundamentals"] or h.get("warnings", [])
        lines.append(f"\n{'🔴' if h['status'] == 'RED' else '🟠'} <b>{e(h['symbol'])}</b> ({bn.get(h['book'], h['book'])})")
        for w in ws[:4]:
            lines.append(f"  • {e(w['text'])} <i>- {e(w['source'])}</i>")
    return "\n".join(lines)


def reply_for(text, d, intel):
    cmd = (text or "").strip().split()[0].split("@")[0].lower() if (text or "").strip() else ""
    if cmd in ("/status", "status"):
        return status(d, intel)
    if cmd in ("/holdings", "holdings"):
        return holdings(d)
    if cmd in ("/warnings", "warnings"):
        return warnings(intel)
    return HELP


def poll():
    """Answer new messages from the owner's chat, then acknowledge them. Returns the number answered."""
    if not telegram.enabled():
        print("[tgbot] TELEGRAM_TOKEN / TELEGRAM_CHAT_ID not set")
        return 0
    import requests
    token, chat = os.getenv("TELEGRAM_TOKEN"), str(os.getenv("TELEGRAM_CHAT_ID")).strip()
    base = f"https://api.telegram.org/bot{token}"
    try:
        r = requests.get(f"{base}/getUpdates", params={"timeout": 0, "allowed_updates": json.dumps(["message"])}, timeout=20)
        ups = r.json().get("result", []) if r.status_code == 200 else []
    except Exception as ex:  # noqa: BLE001
        print(f"[tgbot] getUpdates failed: {type(ex).__name__}")
        return 0
    if not ups:
        print("[tgbot] no new messages")
        return 0
    d, intel = _load("data.json"), _load("intel.json")
    answered = 0
    for u in ups:
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) != chat:
            continue                                   # only the owner's chat
        telegram.send(reply_for(m.get("text"), d, intel))
        answered += 1
    try:                                               # acknowledge: Telegram drops everything up to this id
        requests.get(f"{base}/getUpdates", params={"offset": ups[-1]["update_id"] + 1, "timeout": 0}, timeout=20)
    except Exception as ex:  # noqa: BLE001
        print(f"[tgbot] acknowledge failed: {type(ex).__name__}")
    print(f"[tgbot] answered {answered} of {len(ups)} message(s)")
    return answered


if __name__ == "__main__":
    poll()
