"""Free headlines from Google News RSS (no key needed)."""
import email.utils
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import requests

from .data import UA


def headlines(query, days=4, limit=6):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + "&hl=en-IN&gl=IN&ceid=IN:en")
    try:
        r = requests.get(url, headers=UA, timeout=15)
        root = ET.fromstring(r.content)
    except Exception as e:  # noqa: BLE001
        print(f"[news] {query}: {e}")
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        pub = item.findtext("pubDate")
        try:
            dt = email.utils.parsedate_to_datetime(pub)
        except Exception:  # noqa: BLE001
            dt = None
        if dt and dt < cutoff:
            continue
        out.append({"title": title, "link": item.findtext("link"),
                    "date": dt.strftime("%d %b") if dt else "", "iso": dt.strftime("%Y-%m-%d") if dt else ""})
        if len(out) >= limit:
            break
    return out


def news_for(rows):
    """Attach headlines to each shortlisted row (in place)."""
    for r in rows:
        name = (r.get("name") or r["symbol"]).replace("Limited", "").replace("Ltd.", "").strip()
        r["news"] = headlines(f'"{name}" share')
        time.sleep(0.6)  # be polite to Google


def market_headlines():
    return headlines("Nifty Sensex stock market today", days=1, limit=8)
