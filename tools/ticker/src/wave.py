"""Wave Screener's single verdict for each watchlist stock (Phase 1/3, 20 Dec 2026).

ONE system, ONE verdict: Ticker Analyst does not compute its own BUY/AVOID call any more. It reads Wave's
docs/verdicts.json (the confluence engine, which also uses this repo's deterministic 10-question checks for its Quality
pillar). Wave adds every Ticker Analyst symbol to its universe, so each one gets a call; if Wave is unreachable the
stock shows INSUFFICIENT DATA, never a guess.
"""
import json
import os
import urllib.request

URL = os.getenv("WAVE_VERDICTS_URL", "https://aniketsangodcar-crypto.github.io/wave-screener/verdicts.json")
_CACHE = {}
NO_PLAN = ("AVOID", "INSUFFICIENT DATA")


def verdicts(url=URL, timeout=15):
    if url in _CACHE:
        return _CACHE[url]
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            doc = json.load(r)
    except Exception as ex:                     # noqa: BLE001
        print("[wave] verdicts unavailable:", type(ex).__name__)
        doc = {}
    _CACHE[url] = doc
    return doc


def verdict_for(sym, doc=None):
    doc = verdicts() if doc is None else doc
    v = (doc.get("verdicts") or {}).get(sym)
    meta = doc.get("meta") or {}
    if not v:
        return {"verdict": "INSUFFICIENT DATA", "reason": "no Wave verdict for this symbol in the latest build",
                "caps": ["Wave verdict unavailable"], "plan": None, "source": None}
    return {**v, "source": {"session_date": meta.get("session_date"), "built_at": meta.get("built_at"),
                            "engine": meta.get("engine")}}


def allows_plan(v):
    return (v or {}).get("verdict") not in NO_PLAN
