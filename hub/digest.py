"""What changed since the last trading day. The page shows it; Telegram gets one message, and none on a quiet day."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import date
from html import escape as e

from hub.feed import ROOT, SITE

DB = ROOT / "docs/db"
STATE = DB / "digest.json"


def load(p, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def snapshot():
    d = load(DB / "list.json", {})
    rows = {r[0]: dict(zip(d["cols"], r)) for r in d["rows"]}
    books = load(DB / "books.json", [])
    mine = {t["symbol"] for t in load(ROOT / "tools/ticker/watchlist.json", {"tickers": []})["tickers"]}
    held = {b["name"]: {h[0]: h[1] for h in b.get("holdings", [])} for b in books}
    watch = {s: [rows[s]["v"], rows[s]["warn"]] for s in sorted(mine | {s for h in held.values() for s in h}) if s in rows}
    return {"session": d["session"], "best": [s for s, r in rows.items() if r["best"]], "watch": watch, "held": held}, rows, books, d["market"]


def compare(old, new, rows):
    name = lambda s: rows[s]["n"] if s in rows else s
    was, now = set(old["best"]), set(new["best"])
    out = {"added": [[s, name(s), rows[s]["v"]] for s in new["best"] if s not in was],
           "dropped": [[s, name(s), rows[s]["v"] if s in rows else "Gone"] for s in old["best"] if s not in now], "watch": [], "trades": []}
    for s, (v, w) in new["watch"].items():
        if s in old["watch"]:
            v0, w0 = old["watch"][s]
            if v != v0:
                out["watch"].append([s, name(s), f"{v0} to {v}"])
            elif w > w0:
                out["watch"].append([s, name(s), "new warning"])
    for b, h in new["held"].items():
        if b in old["held"]:
            out["trades"] += [[s, n, f"bought by {b}"] for s, n in h.items() if s not in old["held"][b]]
            out["trades"] += [[s, n, f"sold by {b}"] for s, n in old["held"][b].items() if s not in h]
    return out


def message(ch, new, books, market, failed):
    link = lambda s, n: f'<a href="{SITE}#{urllib.parse.quote(s)}">{e(n)}</a>'
    part = lambda title, items: [f"\n<b>{title}</b>"] + [f"{link(s, n)}: {e(t)}" for s, n, t in items[:10]] + ([f"and {len(items) - 10} more"] if len(items) > 10 else []) if items else []
    body = part("New on the shortlist", ch["added"]) + part("Left the shortlist", ch["dropped"]) + part("Your watchlist and holdings", ch["watch"]) + part("Paper trades", ch["trades"])
    if date.fromisoformat(new["session"]).weekday() == 4:
        body += ["\n<b>Paper portfolios against the Nifty 50</b>"] + [f"{e(b['name'])}: {b.get('ret', 0):+.1f}% against {b.get('nifty') or 0:+.1f}%" for b in books]
    if failed:
        body += ["\n<b>Did not run</b>", e(", ".join(failed))]
    if not body:
        return ""
    return "\n".join([f"<b>Wave Desk, {date.fromisoformat(new['session']):%d %B}</b>", f"Nifty 50 {market['nifty']:,.0f} ({market['chg']:+.1f}%)"] + body)


def send(text):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not (text and token and chat):
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000] if len(text) <= 4000 else text[:text.rfind("\n", 0, 3900)],
                                   "parse_mode": "HTML", "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data), timeout=20) as r:
            return bool(json.load(r).get("ok"))
    except Exception as ex:  # noqa: BLE001 - never print the exception text, it could hold the token
        print("[digest] Telegram failed:", type(ex).__name__)
        return False


def main(failed=()):
    new, rows, books, market = snapshot()
    old = load(STATE, {})
    if old.get("session") == new["session"]:        # a repeat run for the same day: say nothing twice
        return
    ch = compare(old, new, rows) if old else {"added": [], "dropped": [], "watch": [], "trades": []}
    text = message(ch, new, books, market, list(failed)) if old else ""
    print("[digest]", {k: len(v) for k, v in ch.items()}, "sent" if send(text) else "not sent")
    STATE.write_text(json.dumps({**new, "since": old.get("session"), "changes": ch}, ensure_ascii=False, separators=(",", ":")))
