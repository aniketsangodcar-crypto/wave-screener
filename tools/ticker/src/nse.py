"""NSE public endpoints: announcements, board meetings (results dates), insider trades, pledges.
Plus Google News RSS. NSE sometimes blocks cloud IPs — every call fails soft and returns a flag."""
from __future__ import annotations

import io
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
      "Referer": "https://www.nseindia.com/"}

_session = None


def session():
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update(UA)
        try:
            s.get("https://www.nseindia.com/", timeout=15)
            s.get("https://www.nseindia.com/companies-listing/corporate-filings-announcements", timeout=15)
        except requests.RequestException:
            pass
        _session = s
    return _session


def _get(path, **params):
    for attempt in range(2):
        try:
            r = session().get(f"https://www.nseindia.com/api/{path}", params=params, timeout=20)
            if r.ok:
                return r.json()
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1.5)
    return None


# ---------- announcements & investor documents ----------
INVESTOR_DOC = re.compile(r"investor presentation|analyst|institutional investor|transcript|earnings call|"
                          r"financial result|annual report|press release", re.I)
RED_FLAG = {
    "Auditor resigned": re.compile(r"resign\w*.{0,40}auditor|auditor.{0,40}resign", re.I),
    "Key exec resigned (CFO/CEO/MD)": re.compile(r"resign\w*.{0,60}(chief financial|cfo|chief executive|ceo|managing director)", re.I),
    "Pledge created/invoked": re.compile(r"pledge|encumbrance|invocation", re.I),
    "Regulatory action": re.compile(r"sebi order|show cause|penalty|enforcement directorate|income tax search|raid", re.I),
    "Default / rating cut": re.compile(r"default|downgrad", re.I),
    "Fraud / forensic": re.compile(r"fraud|forensic|qualified opinion|adverse opinion", re.I),
}


def announcements(symbol: str, days=30) -> list[dict] | None:
    to = datetime.now()
    data = _get("corporate-announcements", index="equities", symbol=symbol,
                from_date=(to - timedelta(days=days)).strftime("%d-%m-%Y"), to_date=to.strftime("%d-%m-%Y"))
    if data is None:
        return None
    rows = data if isinstance(data, list) else data.get("data", [])
    out = []
    for a in rows:
        text = f"{a.get('desc', '')} {a.get('attchmntText', '')}"
        out.append({"id": a.get("seq_id") or a.get("attchmntFile") or text[:80],
                    "date": a.get("an_dt") or a.get("sort_date", ""), "subject": a.get("desc", ""),
                    "text": (a.get("attchmntText") or "")[:500], "url": a.get("attchmntFile", ""),
                    "investor_doc": bool(INVESTOR_DOC.search(text)),
                    "red_flags": [k for k, rx in RED_FLAG.items() if rx.search(text)]})
    return out


def pdf_text(url: str, max_pages=30, max_chars=60000) -> str:
    if not url or not url.lower().endswith(".pdf"):
        return ""
    try:
        r = session().get(url, timeout=40)
        if not r.ok:
            return ""
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(r.content))
        txt = "\n".join((p.extract_text() or "") for p in reader.pages[:max_pages])
        return txt[:max_chars]
    except Exception:
        return ""


# ---------- results date ----------
def next_results_date(symbol: str) -> dict | None:
    data = _get("corporate-board-meetings", index="equities", symbol=symbol)
    if not data:
        return None
    rows = data if isinstance(data, list) else data.get("data", [])
    today = datetime.now().date()
    upcoming = []
    for b in rows:
        try:
            d = datetime.strptime(b.get("bm_date", ""), "%d-%b-%Y").date()
        except ValueError:
            continue
        purpose = f"{b.get('bm_purpose', '')} {b.get('bm_desc', '')}"
        if d >= today and re.search(r"result", purpose, re.I):
            upcoming.append((d, purpose.strip()[:120]))
    if not upcoming:
        return None
    d, p = min(upcoming)
    return {"date": d.isoformat(), "purpose": p, "days_away": (d - today).days}


# ---------- insider / promoter trades ----------
def insider_trades(symbol: str, days=90) -> dict | None:
    to = datetime.now()
    data = _get("corporates-pit", index="equities", symbol=symbol,
                from_date=(to - timedelta(days=days)).strftime("%d-%m-%Y"), to_date=to.strftime("%d-%m-%Y"))
    if data is None:
        return None
    rows = data if isinstance(data, list) else data.get("data", [])
    buy = sell = 0.0
    for t in rows:
        cat = (t.get("personCategory") or "").lower()
        if not any(k in cat for k in ("promoter", "director", "key managerial")):
            continue
        val = float(t.get("secVal") or 0)
        kind = (t.get("tdpTransactionType") or t.get("acqMode") or "").lower()
        if "sell" in kind or "dispos" in kind:
            sell += val
        elif "buy" in kind or "acqui" in kind:
            buy += val
    return {"buy_cr": round(buy / 1e7, 2), "sell_cr": round(sell / 1e7, 2), "days": days}


def pledge(symbol: str) -> float | None:
    data = _get("corporate-pledgedata", index="equities", symbol=symbol)
    rows = (data or {}).get("data", []) if isinstance(data, dict) else (data or [])
    if not rows:
        return None
    latest = rows[0]
    for k in ("per3", "percPromoterShares", "per2"):  # % of promoter holding pledged (field varies)
        try:
            return round(float(latest.get(k)), 2)
        except (TypeError, ValueError):
            continue
    return None


# ---------- news ----------
def news(name: str, symbol: str, limit=8) -> list[dict]:
    try:
        import feedparser
    except ImportError:
        return []
    q = quote(f'"{name}" OR "{symbol}" share')
    feed = feedparser.parse(f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en")
    out = []
    for e in feed.entries[:limit]:
        out.append({"id": e.get("id") or e.get("link"), "title": e.get("title", ""), "link": e.get("link", ""),
                    "date": e.get("published", ""), "source": (e.get("source") or {}).get("title", "")})
    return out
