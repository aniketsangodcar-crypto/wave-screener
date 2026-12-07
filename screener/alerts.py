"""Optional Telegram alerts. Set TELEGRAM_TOKEN and TELEGRAM_CHAT_ID secrets to enable."""
import os

import requests


def send(result, dashboard_url=""):
    from . import config as C
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat or not C.SWING_BOOK:   # old swing-breakout alerts; the live books use screener/telegram.py
        return
    lines = [f"<b>Wave Screener</b> - {result['run_at_ist']}"]
    if result.get("market_mood"):
        lines.append(f"<i>{result['market_mood']}</i>")
    acts = [h for h in result.get("holdings", []) if h["action"] != "HOLD"]
    if acts:
        lines.append("\n<b>Your holdings</b>")
        lines += [f"{'🔴' if h['action'] == 'EXIT' else '🟡'} {h['symbol']} {h['action']} - {h['why']}" for h in acts]
    if result["momentum"]:
        lines.append("\n<b>Breakouts (BUY)</b>")
        for r in result["momentum"][:6]:
            p = r["plan"]
            lines.append(f"🟢 {r['symbol']} @ {p['entry']} | stop {p['stop']} (-{p['stop_pct']}%) | "
                         f"qty {p['qty']} | RS {r['tech']['rs']}")
    flags = [r for r in result["watch"] + result["momentum"] if r.get("signal", "").startswith("AVOID")]
    if flags:
        lines.append("\n<b>AI vetoed</b>")
        lines += [f"⚠️ {r['symbol']}: {r['ai'].get('flag_reason', '')}" for r in flags]
    if len(lines) <= 2 and not result.get("is_close_run"):
        return  # nothing actionable mid-day; stay quiet
    if dashboard_url:
        lines.append(f"\n<a href='{dashboard_url}'>Open dashboard</a>")
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": "\n".join(lines), "parse_mode": "HTML",
                            "disable_web_page_preview": True}, timeout=20)
    except Exception as e:  # noqa: BLE001
        print(f"[telegram] {e}")
