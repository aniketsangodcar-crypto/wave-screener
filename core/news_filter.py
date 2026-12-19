"""Keep only recent headlines that are really about the company (defect 5, 19 Dec 2026).
Rejected: undated items, anything older than MAX_AGE_DAYS, headlines that don't name the company, short
ticker-only matches ("RBA" also means the Reserve Bank of Australia), and generic share-price pages."""
import re
from datetime import datetime, timezone

MAX_AGE_DAYS = 90
SHORT_SYMBOL = 4          # symbols this short or shorter never count on their own
GENERIC = {"limited", "ltd", "ltd.", "india", "indian", "the", "and", "&", "co", "company", "corporation", "corp",
           "industries", "industry", "enterprises", "group", "holdings", "services", "solutions", "of", "private"}
PRICE_PAGE = re.compile(r"(share|stock) price (today|live)|live (share|stock) price|price chart|"
                        r"\bnse:\s*\w+\b.*\bprice\b|stock price, news|share price, news|quote & news", re.I)


def name_tokens(name):
    words = [w for w in re.split(r"[^\w&.]+", name or "") if w]
    keep = [w for w in words if w.lower() not in GENERIC]
    return keep[:2]


def mentions(title, name, symbol):
    toks = name_tokens(name)
    if toks and all(re.search(rf"\b{re.escape(t)}\b", title, re.I) for t in toks):
        return True
    if symbol and len(symbol) > SHORT_SYMBOL and re.search(rf"\b{re.escape(symbol)}\b", title):
        return True
    return False


def keep(item, name, symbol, now=None, max_age_days=MAX_AGE_DAYS):
    """item: {"title", "iso" (YYYY-MM-DD) or "dt" (datetime)}. Returns (keep, reason)."""
    now = now or datetime.now(timezone.utc)
    title = item.get("title") or ""
    dt = item.get("dt")
    if dt is None and item.get("iso"):
        try:
            dt = datetime.fromisoformat(item["iso"]).replace(tzinfo=timezone.utc)
        except ValueError:
            dt = None
    if dt is None:
        return False, "no publication date"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if (now - dt).days > max_age_days:
        return False, f"older than {max_age_days} days"
    if PRICE_PAGE.search(title):
        return False, "generic share-price page"
    if not mentions(title, name, symbol):
        return False, "does not name the company"
    return True, ""


def filter_items(items, name, symbol, now=None):
    out = []
    for it in items or []:
        ok, _ = keep(it, name, symbol, now)
        if ok:
            out.append(it)
    return out
