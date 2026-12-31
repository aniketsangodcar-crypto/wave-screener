"""Collect broker targets (8 brokers) from Google News for the shortlist and the covered companies.

Writes docs/db/brokers.json: {"updated", "brokers": [[code, name], ...], "s": {SYM: [call, ...]}}, where each call is
{code, broker, rating, target, iso, title, link}. Calls from earlier runs are kept until they are 6 months old, so the
list grows past what one Google News search returns.   python -m hub.brokers [SYM ...]"""
import email.utils
import json
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import brokers as B  # noqa: E402

DB = ROOT / "docs" / "db"
OUT = DB / "brokers.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def headlines(query):
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(query) + "&hl=en-IN&gl=IN&ceid=IN:en"
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        try:
            dt = email.utils.parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:  # noqa: BLE001
            continue                                 # undated: can't tell if it is current, so skipped
        title = (it.findtext("title") or "").strip()
        src = it.find("source")
        if src is not None and src.text and title.endswith(" - " + src.text.strip()):
            title = title[: -len(src.text.strip()) - 3]
        out.append({"title": title, "link": it.findtext("link"), "iso": dt.strftime("%Y-%m-%d")})
    return out


def symbols(rows):
    want = [r["s"] for r in rows if r.get("best")]
    try:
        dp = json.loads((DB / "deeper.json").read_text())
        want += [c["s"] for g in dp.get("coverage_groups", []) for c in g["companies"]]
    except (OSError, ValueError):
        pass
    return list(dict.fromkeys(want))


def main(argv):
    d = json.loads((DB / "list.json").read_text())
    rows = {r[0]: dict(zip(d["cols"], r)) for r in d["rows"]}
    old = {}
    try:
        old = json.loads(OUT.read_text()).get("s", {})
    except (OSError, ValueError):
        pass
    todo = [s for s in (argv or symbols(rows.values())) if s in rows]
    found = kept = failed = 0
    seen = {}
    for sym in todo:
        r = rows[sym]
        try:
            items = headlines(f'"{r["n"]}" target')
        except Exception as e:  # noqa: BLE001
            print(f"[brokers] {sym}: {e}")
            failed += 1
            seen[sym] = old.get(sym, [])           # keep what we had; a failed search proves nothing
            continue
        calls = []
        for it in old.get(sym, []) + items:              # old calls are re-checked too, so a rule fix cleans them out
            c, _ = B.parse(it["title"], r["n"], sym, r.get("px"))
            if c:
                found += it in items
                calls.append({**c, "title": it["title"], "link": it["link"], "iso": it["iso"]})
        uniq = {(c["code"], c["iso"], c["target"]): c for c in calls}
        seen[sym] = B.latest_per_broker(uniq.values())
        kept += len(seen[sym])
        time.sleep(0.7)                              # be polite to Google
    for sym, calls in old.items():                   # stocks not searched this run keep their calls, aged out as usual
        seen.setdefault(sym, B.latest_per_broker(calls))
    out = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "brokers": [[c, n] for c, n, _ in B.BROKERS], "s": {k: v for k, v in seen.items() if v}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"[brokers] searched {len(todo)} stocks ({failed} failed): {found} matching headlines, "
          f"{kept} current calls, {len(out['s'])} stocks with at least one")
    return 0 if failed < max(1, len(todo)) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
