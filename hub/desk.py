"""The one scheduled job. Pull the data once, then run every tool that is due, then publish.

GitHub often starts scheduled runs late or skips them, so nothing depends on which run this is: each tool lists the
times (IST) it should have run by, and runs if it has not run since the latest of them.
    python -m hub.desk                 whatever is due
    python -m hub.desk --only wave,darvas     just these, now
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from hub import site
from hub.feed import ROOT, SITE

IST = timezone(timedelta(hours=5, minutes=30))
STATUS = ROOT / "docs" / "status.json"
WEEKDAYS, EVERY, SAT, SUN = (0, 1, 2, 3, 4), range(7), (5,), (6,)
OLD_TICKER = "https://raw.githubusercontent.com/aniketsangodcar-crypto/ticker-analyst/main/"
L = [sys.executable, "-u", "-m", "hub.launch"]


def T(name, times, cmds, days=WEEKDAYS, dates=None, lookback=1, limit=45, env=None, title=None):
    return dict(name=name, times=times, cmds=[L + c.split() for c in cmds], days=days, dates=dates, lookback=lookback,
                limit=limit, env=env or {}, title=title or name)


TOOLS = [
    T("wave_full", ["19:00"], ["wave run.py --refresh-fundamentals", "wave screener.integrity"], limit=75, env={"ALERTS": "1"},
      title="Wave Screener (with company data)"),
    T("wave", ["08:20", "12:25", "16:00"], ["wave run.py", "wave screener.integrity"], limit=60, title="Wave Screener"),
    T("darvas", ["09:45", "12:00", "14:15", "16:00"], ["darvas scanner.run --mode auto"], title="Darvas Scanner"),
    T("darvas_watch", ["08:45"], ["darvas scanner.ai_watch"], limit=15, title="Darvas AI watchlist"),
    T("ticker_scan", ["09:45", "11:30", "13:30", "15:10"], ["ticker src.run scan"], limit=25, title="Ticker Analyst scan"),
    T("radar_paper", ["11:45", "16:40"], ["radar scripts/paper.py", "radar scripts/daily_prices.py"], limit=15,
      title="Radar paper portfolio"),
    T("radar_v2_paper", ["16:40"], ["radar scripts/radar_v2_paper.py"], limit=15, title="Radar v2 paper portfolio"),
    T("ai", ["17:15"], ["ai portfolio.py"], limit=85, title="Claude + Gemini Portfolio"),
    T("ticker", ["19:00"], ["ticker src.run analyse"], limit=45, title="Ticker Analyst"),
    T("daily", ["19:00"], ["daily institutional_screener.py"], limit=120, title="Daily Scanner"),
    T("history", ["16:00"], ["HISTORY"], limit=40, title="5-year price history"),
    T("lab", ["20:00"], ["wave research.lab"], limit=60, title="Strategy Lab"),
    T("value", ["08:20"], ["value scripts/daily_screen.py --max-fetch 900", "value scripts/telegram_bot.py"], days=EVERY,
      limit=100, title="Value Screener"),
    T("radar", ["02:00"], ["radar scripts/radar.py --limit 0 --budget-min 90 --telegram"], days=EVERY, dates=(2, 17),
      lookback=6, limit=130, title="Multibagger Radar"),
    T("radar_v2", ["10:00"], ["radar scripts/radar_v2.py --scan", "radar scripts/radar_v2_paper.py --review --control"],
      days=EVERY, dates=(2, 17), lookback=6, limit=100, title="Radar version 2"),
    T("wave_backtest", ["07:00"], ["wave backtest.rotation_bt", "wave research.confluence_bt"], days=SUN, limit=90,
      title="Wave backtests"),
    T("darvas_backtest", ["06:00"], ["darvas scanner.backtest_run"], days=SAT, lookback=2, limit=150, title="Darvas backtest"),
]


def last_due(tool, now):
    """The latest moment this tool should have run by, or None."""
    for back in range(tool["lookback"]):
        d = now - timedelta(days=back)
        if d.weekday() not in tool["days"] or (tool["dates"] and d.day not in tool["dates"]):
            continue
        for t in reversed(tool["times"]):
            at = d.replace(hour=int(t[:2]), minute=int(t[3:]), second=0, microsecond=0)
            if at <= now:
                return at
    return None


def due(now, status):
    ran = {k: datetime.fromisoformat(v["tried"]) for k, v in status.get("tools", {}).items() if v.get("tried")}
    out = [t for t in TOOLS if (at := last_due(t, now)) and (t["name"] not in ran or ran[t["name"]] < at)]
    names = {t["name"] for t in out}
    if "wave_full" in names:                        # the full run does everything the plain one does
        out = [t for t in out if t["name"] != "wave"]
    if "radar_v2" in names:
        out = [t for t in out if t["name"] != "radar_v2_paper"]
    return out


def sh(cmd, limit, env=None):
    try:
        return subprocess.run(cmd, cwd=ROOT, env={**os.environ, **(env or {})}, timeout=limit * 60).returncode == 0
    except subprocess.TimeoutExpired:
        print(f"::warning::stopped after {limit} minutes")
        return False


def history(limit):
    """5-year candles live on their own single-commit branch, read by the Wave site."""
    repo = f"https://x-access-token:{os.environ['GH_TOKEN']}@github.com/{os.environ['GITHUB_REPOSITORY']}.git"
    for d in ("/tmp/prev", "/tmp/hist"):
        shutil.rmtree(d, ignore_errors=True)
    if subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "history", repo, "/tmp/prev"]).returncode:
        os.makedirs("/tmp/prev", exist_ok=True)
    if not sh(L + ["wave", "screener.history", "/tmp/hist", "/tmp/prev"], limit):
        return False
    if os.getenv("GITHUB_REF_NAME") != "main":
        return True                                 # test runs never touch the live branch
    g = ["git", "-C", "/tmp/hist"]
    who = ["-c", "user.name=desk-bot", "-c", "user.email=desk-bot@users.noreply.github.com"]
    return all(subprocess.run(c).returncode == 0 for c in (
        g + ["init", "-q", "-b", "history"], g + ["add", "-A"], g + who + ["commit", "-qm", "history"],
        g + ["push", "-qf", repo, "history"]))


def daily_site():
    """Keep only the Daily Scanner's data; the website shows it, so its own 9 MB page is not published."""
    src, dst = ROOT / "tools/daily/screener_output", ROOT / "docs/daily"
    data = src / "daily.json"
    if not data.exists() or not data.stat().st_size:
        return False
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(parents=True)
    shutil.copy(data, dst / "daily.json")
    (dst / "index.html").write_text("<!doctype html><title>Moved</title><body></body>")
    return True


def environment(tool, now):
    e = {**tool["env"], "DASHBOARD_URL": SITE}
    if tool["name"].startswith("wave"):
        after_close = now.hour >= 16
        e.setdefault("ALERTS", "1" if after_close else "0")
        e["SEND_EMAIL"] = "1" if tool["name"] == "wave" and after_close and now.weekday() in (0, 2, 4) else "0"
    if tool["name"].startswith("darvas"):
        e["SITE_URL"] = SITE + "darvas/"
    if tool["name"].startswith("ticker"):
        e["PAGES_URL"] = SITE + "ticker"
    return e


def can_alert():
    """True only when Telegram confirms this bot can write to the owner's chat. Sends nothing. The old repos read the
    result from docs/status.json and switch themselves off once it is true."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not (token and chat):
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/getChat?" + urllib.parse.urlencode({"chat_id": chat})
        with urllib.request.urlopen(url, timeout=20) as r:
            return bool(json.load(r).get("ok"))
    except Exception as e:  # noqa: BLE001 - never print the exception text, it could hold the token
        print("[desk] Telegram check failed:", type(e).__name__)
        return False


def follow_old_watchlist():
    """Until this repo can send Telegram messages the old Ticker Analyst bot still takes /add and /remove. Copy its
    watchlist and memory across so nothing is lost at the switch."""
    for name in ("watchlist.json", "state.json"):
        try:
            with urllib.request.urlopen(OLD_TICKER + name, timeout=20) as r:
                body = r.read()
            json.loads(body)
            (ROOT / "tools/ticker" / name).write_bytes(body)
        except Exception as e:  # noqa: BLE001
            print(f"[desk] old {name} not copied: {type(e).__name__}")


def publish(message):
    if os.getenv("DESK_PUBLISH") != "1":
        return
    if not sh([sys.executable, "-m", "hub.build"], 10):
        print("::error::could not rebuild the website's database; the last good one stays")
    site.stamp()
    branch = os.environ["GITHUB_REF_NAME"]
    git = ["git", "-c", "user.name=desk-bot", "-c", "user.email=desk-bot@users.noreply.github.com"]
    subprocess.run(["git", "add", "-A", "docs", "data", "tools"], cwd=ROOT, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode:
        subprocess.run(git + ["commit", "-qm", message], cwd=ROOT, check=True)
    for wait in (0, 5, 15):
        time.sleep(wait)
        if subprocess.run(git + ["pull", "-q", "--rebase", "--autostash", "-X", "theirs", "origin", branch], cwd=ROOT).returncode:
            subprocess.run(["git", "rebase", "--abort"], cwd=ROOT)
            continue
        if subprocess.run(["git", "push", "-q", "origin", f"HEAD:{branch}"], cwd=ROOT).returncode == 0:
            break
    else:
        print("::error::could not publish the results")
        return
    if branch == "main":
        subprocess.run(["gh", "api", "-X", "POST", f"repos/{os.environ['GITHUB_REPOSITORY']}/pages/builds", "--silent"], cwd=ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    now = datetime.now(IST)
    status = json.loads(STATUS.read_text()) if STATUS.exists() else {"tools": {}}
    only = [x.strip() for x in a.only.split(",") if x.strip()]
    unknown = set(only) - {t["name"] for t in TOOLS}
    if unknown:
        sys.exit(f"Unknown tool: {', '.join(sorted(unknown))}. Choose from: {', '.join(t['name'] for t in TOOLS)}")
    todo = [t for t in TOOLS if t["name"] in only] if only else due(now, status)
    print("[desk]", now.strftime("%a %d %b %H:%M IST"), "->", ", ".join(t["name"] for t in todo) or "nothing due")
    if a.list or not todo:
        return 0
    alerts = can_alert()
    status["alerts"] = alerts
    status.setdefault("tools", {})
    if not alerts:
        follow_old_watchlist()

    print("::group::Data pull", flush=True)
    t0 = time.time()
    pulled = sh([sys.executable, "-u", "-m", "hub.pull"], 45)
    status["pull"] = {**status.get("pull", {}), "ok": pulled, "secs": round(time.time() - t0)}
    if pulled:
        status["pull"]["at"] = datetime.now(IST).isoformat(timespec="minutes")
    print("::endgroup::", flush=True)

    bad, last_push = [], time.time()
    for tool in todo:
        if status["tools"] and tool["limit"] >= 90 and time.time() - last_push > 60:
            publish("desk: before " + tool["title"])        # do not hold finished results back behind a long tool
            last_push = time.time()
        print(f"::group::{tool['title']}", flush=True)
        t0, started = time.time(), datetime.now(IST)
        env = environment(tool, started)
        ok = True
        for cmd in tool["cmds"]:
            ok = (history(tool["limit"]) if cmd[-1] == "HISTORY" else sh(cmd, tool["limit"], env)) and ok
        if tool["name"] == "daily":
            ok = ok and daily_site()
        rec = status.setdefault("tools", {}).setdefault(tool["name"], {})
        rec.update(title=tool["title"], tried=started.isoformat(timespec="minutes"), ok=ok, secs=round(time.time() - t0))
        if ok:
            rec["at"] = datetime.now(IST).isoformat(timespec="minutes")
        else:
            bad.append(tool["title"])
        STATUS.write_text(json.dumps(status, indent=1))
        print("::endgroup::", flush=True)
        print(f"[desk] {tool['title']}: {'ok' if ok else 'FAILED'} in {rec['secs']}s", flush=True)
        if time.time() - last_push > 300:
            publish(f"desk: {tool['title']}")
            last_push = time.time()
    publish("desk " + now.strftime("%Y-%m-%d %H:%M IST"))
    if bad:
        print("::error::Failed: " + ", ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
