"""One Telegram bot for every tool.  `poll` answers from published data; `apply` runs watchlist changes."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from hub.feed import ROOT, SITE

QUEUE = Path(os.getenv("RUNNER_TEMP", "/tmp")) / "ticker_commands.json"
TICKER = ("/add", "/remove", "/refresh", "/list")
HELP = ("/status - market and paper portfolios\n/holdings - what the paper portfolios hold\n/warnings - news warnings\n"
        "/list - Ticker Analyst watchlist\n/add SYMBOL - analyse and watch a stock\n/remove SYMBOL\n/refresh SYMBOL\n"
        f"All tools: {SITE}unified/")


def parse(text):
    p = (text or "").strip().split()
    return (p[0].split("@")[0].lower(), [x.upper().replace(".NS", "") for x in p[1:]]) if p else ("", [])


def poll():
    import requests
    from screener import telegram, tgbot
    token, chat = os.getenv("TELEGRAM_TOKEN"), (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not (token and chat):
        print("[bot] TELEGRAM_TOKEN / TELEGRAM_CHAT_ID not set")
        return []
    api = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        ups = requests.get(api, params={"timeout": 0, "allowed_updates": '["message"]'}, timeout=20).json().get("result", [])
    except Exception as e:  # noqa: BLE001 - never print the exception text, it contains the token
        print("[bot] getUpdates failed:", type(e).__name__)
        return []
    queue, d, intel = [], tgbot._load("data.json"), tgbot._load("intel.json")
    for u in ups:
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) != chat:
            continue                                # only the owner's chat
        cmd, args = parse(m.get("text"))
        if cmd in TICKER and (args or cmd == "/list"):
            queue.append([cmd, args])
        elif cmd.lstrip("/") in ("status", "holdings", "warnings"):
            telegram.send(tgbot.reply_for(cmd, d, intel))
        else:
            telegram.send(HELP)
    if ups:
        try:
            requests.get(api, params={"offset": ups[-1]["update_id"] + 1, "timeout": 0}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("[bot] acknowledge failed:", type(e).__name__)
    print(f"[bot] {len(ups)} messages, {len(queue)} watchlist commands")
    return queue


def apply(cmds):
    from hub import feed
    os.chdir(ROOT / "tools/ticker")
    sys.path[:] = [str(ROOT / "tools/ticker")] + [p for p in sys.path if p not in ("", str(ROOT))]
    feed.install()
    from src import run
    run.tg_commands = lambda offset: ([(c, a) for c, a in cmds], offset)
    before = {e["symbol"] for e in run.watchlist()["tickers"]}
    run.cmd_commands()
    after = {e["symbol"] for e in run.watchlist()["tickers"]}
    failed = [a[0] for c, a in cmds if c == "/add" and a and a[0] not in after]
    print("[bot] added", sorted(after - before), "removed", sorted(before - after), "failed", failed)
    return not failed


if __name__ == "__main__":
    if sys.argv[1] == "poll":
        q = poll()
        QUEUE.write_text(json.dumps(q))
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"work={'true' if q else 'false'}\n")
    elif sys.argv[1] == "apply":
        sys.exit(0 if apply(json.loads(QUEUE.read_text())) else 1)
    elif sys.argv[1] == "issue":                    # "Add stock: TCS peers INFY WIPRO" from the website's button
        import re
        words = re.findall(r"[A-Z0-9&-]+", os.environ["ISSUE_TITLE"].split(":", 1)[1].upper())
        words = [w for w in words if w not in ("PEERS", "PEER")][:4]
        sys.exit(0 if words and apply([["/add", words]]) else 1)
