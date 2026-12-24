"""Send Telegram messages and read /add /remove /list commands."""
from __future__ import annotations

import html

import requests

from . import config

API = "https://api.telegram.org/bot{}/{}"


def send(text: str) -> bool:
    if not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID):
        print("[telegram] (dry run)\n" + text)
        return False
    for chunk in [text[i:i + 3900] for i in range(0, len(text), 3900)]:
        try:
            response = requests.post(API.format(config.TELEGRAM_TOKEN, "sendMessage"),
                                     json={"chat_id": config.TELEGRAM_CHAT_ID, "text": chunk, "parse_mode": "HTML",
                                           "disable_web_page_preview": True}, timeout=20)
            response.raise_for_status()
            if not response.json().get("ok"):
                print("[telegram] API rejected sendMessage")
                return False
        except requests.RequestException as e:
            print(f"[telegram] {e}")
            return False
    return True


def esc(s) -> str:
    return html.escape(str(s or ""))


def commands(offset: int) -> tuple[list[tuple[str, list[str]]], int]:
    """Return ([(cmd, args)], new_offset). Only accepts messages from your own chat id."""
    if not config.TELEGRAM_TOKEN:
        return [], offset
    try:
        r = requests.get(API.format(config.TELEGRAM_TOKEN, "getUpdates"),
                         params={"offset": offset + 1, "timeout": 0}, timeout=20).json()
    except (requests.RequestException, ValueError):
        return [], offset
    out = []
    for u in r.get("result", []):
        offset = max(offset, u["update_id"])
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != str(config.TELEGRAM_CHAT_ID):
            continue
        parts = (m.get("text") or "").strip().split()
        if parts and parts[0].startswith("/"):
            out.append((parts[0].split("@")[0].lower(), [p.upper().replace(".NS", "") for p in parts[1:]]))
    return out, offset
