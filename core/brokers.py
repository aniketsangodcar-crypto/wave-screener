"""Broker target prices for 8 named brokers, read from Google News headlines (free, no key).

A headline counts only if it names the company, one of the 8 brokers, a rating word and a rupee target, and the
target is within a sane range of today's price. Nothing is guessed: a headline that doesn't say all of that is skipped,
and every kept call carries its headline, link and date. Calls older than MAX_AGE_DAYS are dropped."""
import re
from datetime import datetime, timedelta, timezone

from core.news_filter import mentions

MAX_AGE_DAYS = 183
BROKERS = [                                   # (short code for the icon, display name, ways headlines write it)
    ("MO", "Motilal Oswal", r"motilal(?:\s+oswal)?|\bMOFSL\b"),
    ("IS", "ICICI Securities", r"icici\s+sec(?:urities)?|\bI-?Sec\b|icici\s+direct|icicidirect"),
    ("HS", "HDFC Securities", r"hdfc\s+sec(?:urities)?"),
    ("KI", "Kotak Institutional Equities", r"kotak(?:\s+institutional)?(?:\s+equities)?|kotak\s+securities|\bKIE\b"),
    ("NU", "Nuvama", r"nuvama"),
    ("JF", "Jefferies", r"jefferies"),
    ("MS", "Morgan Stanley", r"morgan\s+stanley"),
    ("CL", "CLSA", r"\bCLSA\b"),
]
_BROKER = [(c, n, re.compile(p, re.I)) for c, n, p in BROKERS]

# rating words, mapped to one of three plain stances
RATINGS = [
    (r"\bstrong\s+buy\b|\bbuy\b|\boverweight\b|\boutperform\b|\badd\b|\baccumulate\b", "Buy"),
    (r"\bhold\b|\bneutral\b|\bequal[\s-]?weight\b|\bmarket\s*perform\b", "Hold"),
    (r"\bsell\b|\breduce\b|\bunderweight\b|\bunderperform\b", "Sell"),
]
_RATING = [(re.compile(p, re.I), s) for p, s in RATINGS]
_WORD = re.compile(r"strong\s+buy|buy|overweight|outperform|add|accumulate|hold|neutral|equal[\s-]?weight|market\s*perform|"
                   r"sell|reduce|underweight|underperform", re.I)
# "target ₹410", "target price of Rs 1,250", "TP Rs.410", "target at INR 410", "target to ₹410 from ₹380"
_TARGET = re.compile(r"\b(?:target(?:\s+price)?|TP|price\s+target)\b[^₹\d]{0,25}?(?:₹|Rs\.?|INR)\s?([\d,]+(?:\.\d+)?)", re.I)


def broker_of(title):
    found = [(c, n) for c, n, rx in _BROKER if rx.search(title)]
    return found[0] if len(found) == 1 else None          # two brokers in one headline: can't tell whose target it is


def rating_of(title):
    words = {w.lower() for w in _WORD.findall(title)}
    stances = {s for rx, s in _RATING if any(rx.fullmatch(w) or rx.search(w) for w in words)}
    return stances.pop() if len(stances) == 1 else None    # "upgrades to Buy from Hold": ambiguous, skipped


def _upgrade_to(title):
    """'upgrades X to Buy from Neutral' / 'downgrade to Sell': the rating after 'to' is the new one."""
    m = re.search(r"\b(?:upgrade[sd]?|downgrade[sd]?|raise[sd]?|cut[s]?)\b.*?\bto\s+(" + _WORD.pattern + r")\b", title, re.I)
    if not m:
        return None
    for rx, s in _RATING:
        if rx.search(m.group(1)):
            return s
    return None


_FROM_TO = re.compile(r"\bfrom\s+(?:₹|Rs\.?|INR)\s?[\d,]+(?:\.\d+)?\s+to\s+(?:₹|Rs\.?|INR)\s?([\d,]+(?:\.\d+)?)", re.I)


def target_of(title):
    m = _TARGET.search(title)
    if not m:
        return None
    ft = _FROM_TO.search(title, m.start())          # "target: from ₹1,973 to ₹2,820" -> the new figure
    if ft and ft.start() - m.end() < 30:
        m = ft
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return v if v > 0 else None


def parse(title, name, symbol, price=None):
    """One headline -> {code, broker, rating, target} or None, with the reason when None."""
    b = broker_of(title)
    if not b:
        return None, "no single named broker"
    rx = next(x for c, _, x in _BROKER if c == b[0])
    if not mentions(rx.sub(" ", title), name, symbol):   # the broker's own name ("ICICI Securities") is not the company
        return None, "not about this company"
    t = target_of(title)
    if t is None:
        return None, "no rupee target"
    if price and not (0.4 * price <= t <= 2.5 * price):
        return None, "target too far from the price to be this stock's"
    r = _upgrade_to(title) or rating_of(title)
    if not r:
        return None, "no clear rating"
    return {"code": b[0], "broker": b[1], "rating": r, "target": round(t, 2)}, ""


def latest_per_broker(calls, now=None, max_age_days=MAX_AGE_DAYS):
    """calls: dicts with 'code' and 'iso' (YYYY-MM-DD). Keeps each broker's newest call within the age limit."""
    now = now or datetime.now(timezone.utc)
    cut = (now - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
    best = {}
    for c in calls:
        if not c.get("iso") or c["iso"] < cut:
            continue
        if c["code"] not in best or c["iso"] > best[c["code"]]["iso"]:
            best[c["code"]] = c
    return sorted(best.values(), key=lambda c: c["target"])
