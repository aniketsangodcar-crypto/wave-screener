"""Layer 3: Gemini reads headlines + numbers and can only VETO or annotate, never promote.

One API call per run (all stocks batched) keeps us far inside the free tier.
"""
import json
import os

import requests

from . import config as C

DEFAULT_MODELS = ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.0-flash"]
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"

PROMPT = """You are a sceptical Indian equity analyst. For each NSE stock below you get fundamentals,
technical state and recent headlines. Judge ONLY from what is given; do not invent facts.

Flag red_flag=true for things that should stop a buy: fraud/governance issues, auditor resignation,
promoter pledge or large promoter selling, regulatory action (SEBI/RBI/USFDA), guidance cut,
big earnings miss, or a price move clearly driven by a one-off rumour.

Return JSON only, exactly this shape:
{{"market_mood": "one short line on today's market from the market headlines",
  "stocks": {{"SYMBOL": {{"sentiment": -2..2, "red_flag": true/false, "flag_reason": "",
              "catalyst": "what is driving the move, or ''", "one_line": "max 20 words"}}}}}}

MARKET HEADLINES:
{market}

STOCKS:
{stocks}
"""


def _stock_block(r):
    f, t = r["fund"] or {}, r["tech"]
    heads = "\n".join(f"   - {n['date']}: {n['title']}" for n in r.get("news", [])) or "   - (no recent news)"
    return (f"{r['symbol']} ({r.get('name', '')}): ROE {f.get('returnOnEquity')}, "
            f"D/E {f.get('debtToEquity')}, EPS growth {f.get('earningsGrowth')}, "
            f"Rev growth {f.get('revenueGrowth')}, PE {f.get('trailingPE')} | "
            f"RS {t.get('rs')}, {t['from_high']}% from 52w high, 3m {t['ret_3m']}%, "
            f"vol {t['vol_x']}x, signal: {r.get('signal', 'core')}\n{heads}")


def review(rows, market_news):
    key = os.getenv("GEMINI_API_KEY")
    if not key or not rows:
        print("[ai] skipped (no GEMINI_API_KEY or nothing to review)")
        return {"market_mood": "", "stocks": {}}
    prompt = PROMPT.format(
        market="\n".join(f"- {h['title']}" for h in market_news) or "- (none)",
        stocks="\n\n".join(_stock_block(r) for r in rows),
    )
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}
    models = [C.GEMINI_MODEL] if C.GEMINI_MODEL else DEFAULT_MODELS
    for m in models:
        try:
            r = requests.post(URL.format(m=m), params={"key": key}, json=body, timeout=90)
            if r.status_code == 404:
                continue  # model name retired, try next
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            out = json.loads(text)
            print(f"[ai] reviewed {len(out.get('stocks', {}))} stocks with {m}")
            out["model"] = m
            return out
        except Exception as e:  # noqa: BLE001
            print(f"[ai] {m} failed: {e}")
    return {"market_mood": "", "stocks": {}}


def call_json(prompt):
    """One Gemini call returning parsed JSON, or None."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}
    for m in ([C.GEMINI_MODEL] if C.GEMINI_MODEL else DEFAULT_MODELS):
        try:
            r = requests.post(URL.format(m=m), params={"key": key}, json=body, timeout=120)
            if r.status_code == 404:
                continue
            r.raise_for_status()
            return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:  # noqa: BLE001
            print(f"[ai] {m} failed: {e}")
    return None


def apply(rows, ai):
    """Attach AI notes; a red flag downgrades a BUY to AVOID. AI never upgrades."""
    for r in rows:
        note = ai.get("stocks", {}).get(r["symbol"])
        if not note:
            continue
        r["ai"] = note
        if note.get("red_flag") and r.get("signal", "").startswith(("BUY", "WATCH")):
            r["signal"] = "AVOID - AI red flag"


EXPLAIN = """You are an equity research assistant. Explain why each NSE stock below was shortlisted by a
rules-based momentum screener. Use ONLY the numbers and headlines given. Never invent indicator values,
prices, targets or news, and never upgrade or downgrade the signal: the rules already decided it.
If something is not provided, say "not available".

Return JSON only: {{"SYMBOL": {{"why": "", "setup": "", "momentum": "", "volume": "", "fundamentals": "",
"news": "", "risks": "", "invalidation": ""}}}}  Each field max 30 words. "invalidation" must reference the
given stop price or the given conditions.

STOCKS:
{stocks}
"""


def explain(items):
    """One Gemini call that narrates computed data for the day's BUY candidates. Returns {symbol: notes}."""
    if not items:
        return {}
    blocks = []
    for s in items:
        f, pl = s.get("fund") or {}, s["plan"]
        heads = "; ".join(n["title"] for n in s.get("news", [])[:5]) or "none"
        blocks.append(
            f"{s['symbol']} ({s.get('name', '')}, {s.get('industry', '')}): score {s['score']}/100 "
            f"(factors {s['factors']}), close {s['close']}, entry ~{pl['entry']}, stop {pl['stop']} ({pl['stop_pct']}%), "
            f"target {pl['target']} (+{pl['target_pct']}%), R:R {pl['rr']}, RSI {s['rsi']}, ADX {s['adx']}, "
            f"MACD hist {s['macd_hist']}, volume {s['vol_x']}x 20-day avg, RS rank {s['rs']}/99, beats Nifty50 "
            f"{s['beats_n50']}, 20d breakout {s['bo20']}, 55d breakout {s['bo55']}, {s['from_high']}% from 52w high, "
            f"{s['stretch']}% above 20EMA | ROE {f.get('returnOnEquity')}, D/E {f.get('debtToEquity')}, "
            f"rev growth {f.get('revenueGrowth')}, EPS growth {f.get('earningsGrowth')}, PE {f.get('trailingPE')} | "
            f"market regime {s.get('regime')} | headlines: {heads}")
    out = call_json(EXPLAIN.format(stocks="\n\n".join(blocks)))
    return out if isinstance(out, dict) else {}
