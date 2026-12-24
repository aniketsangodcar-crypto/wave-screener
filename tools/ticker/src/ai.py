"""Gemini layer: plain-English answers, unit economics, report debriefs. Rule-based fallback if no key."""
from __future__ import annotations

import json
import re
import time

import requests

from . import config

SKEPTIC = ("You are a skeptical institutional investor analysing an NSE-listed Indian company. "
           "Use hard numbers. Every answer max 2 short sentences, plain simple English a non-finance person "
           "understands. No intro, no outro, no disclaimers. Use ₹ and crore. If a number is not in the data "
           "given and you are not sure of it, write it with the prefix 'UNVERIFIED:'. Never invent precise figures.")


LAST_ERROR = ""
_MODEL = None
BASE = "https://generativelanguage.googleapis.com/v1beta"


def pick_model() -> str:
    """Use GEMINI_MODEL if set and alive, else the newest 'flash' model the key can use (names change often)."""
    global _MODEL
    if _MODEL:
        return _MODEL
    names = []
    try:
        r = requests.get(f"{BASE}/models", params={"key": config.GEMINI_KEY, "pageSize": 200}, timeout=30)
        names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception as e:  # noqa: BLE001
        print(f"[gemini] list models failed: {e}")
    if config.GEMINI_MODEL in names or not names:
        _MODEL = config.GEMINI_MODEL
    else:
        def rank(n):
            nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)", n)[:1]] or [0]
            bad = any(w in n for w in ("preview", "exp", "tts", "image", "live", "audio", "embedding", "thinking"))
            return (not bad, "lite" not in n, nums[0])
        flash = [n for n in names if "flash" in n] or names
        _MODEL = sorted(flash, key=rank)[-1]
    print(f"[gemini] using model {_MODEL}")
    return _MODEL


def _alt_models():
    """Backup models to try when the main one is overloaded (503/429)."""
    try:
        r = requests.get(f"{BASE}/models", params={"key": config.GEMINI_KEY, "pageSize": 200}, timeout=30)
        names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception:  # noqa: BLE001
        names = []
    pref = [n for n in names if "flash" in n and not any(w in n for w in ("tts", "image", "live", "audio"))]
    return [n for n in pref if n != pick_model()][:3]


def gemini(prompt: str, as_json=True, temperature=0.2) -> dict | str | None:
    global LAST_ERROR
    if not config.GEMINI_KEY:
        LAST_ERROR = "GEMINI_API_KEY is not configured"
        return None
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature,
                                 **({"responseMimeType": "application/json"} if as_json else {})}}
    models, tried_alts = [pick_model()], False
    deadline = time.time() + 150
    while models:
        model = models.pop(0)
        for wait in (0, 5, 15):
            if time.time() + wait > deadline:
                break
            time.sleep(wait)
            try:
                left = max(20, min(75, deadline - time.time()))
                r = requests.post(f"{BASE}/models/{model}:generateContent", params={"key": config.GEMINI_KEY},
                                  json=body, timeout=left)
                if r.status_code in (429, 500, 503):
                    LAST_ERROR = f"{r.status_code} from {model} (busy)"
                    continue
                r.raise_for_status()
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                if not as_json:
                    return txt
                txt = re.sub(r"^```(json)?|```$", "", txt.strip())
                return json.loads(txt)
            except Exception as e:  # noqa: BLE001
                LAST_ERROR = str(e).split("?key=")[0][:160]
                break
        print(f"[gemini] {model} failed: {LAST_ERROR}")
        if time.time() > deadline:
            LAST_ERROR = LAST_ERROR or "timed out"
            break
        if not models and not tried_alts:
            models, tried_alts = _alt_models(), True
    return None


def _unit_hint(info):
    s = f"{info.get('sector', '')} {info.get('industry', '')}".lower()
    hits = [v for k, v in config.INDUSTRY_UNIT_METRICS.items() if any(w in s for w in k.split())]
    return "; ".join(hits) or "the KPI this industry uses to measure cost per unit produced/sold"


def analyse(symbol, info, nums, tech, filings_text="", news=None, peers=None) -> dict:
    compact = {k: v for k, v in nums.items() if k != "snowflake"}
    for k in ("q4", "q7", "q10"):
        compact[k] = {a: b for a, b in compact[k].items() if not a.endswith("series") and a not in ("pe_history", "ev_fcf_history")}
    prompt = f"""{SKEPTIC}

Company: {info.get('name')} (NSE:{symbol}) | Sector: {info.get('sector')} / {info.get('industry')}
Business summary: {info.get('summary', '')[:1500]}
Computed numbers (trust these over memory): {json.dumps(compact, default=str)[:9000]}
Technicals: {json.dumps({k: v for k, v in tech.items() if k != 'chart'}, default=str)[:1500]}
Peers: {json.dumps(peers or [], default=str)[:2000]}
Recent headlines: {json.dumps([n['title'] for n in (news or [])][:8])}
Latest investor document text (may be empty): {filings_text[:25000]}

Industry unit-cost metric hint: {_unit_hint(info)}

Return JSON with exactly these keys:
"q1".."q10": strings answering
 1 How does it make money (segments with % of revenue)?
 2 Moat and pricing power?
 3 Is the industry growing next 5 years (give a growth rate)?
 4 Are 5y revenue and EPS growing consistently?
 5 Is ROIC beating cost of capital?
 6 Balance sheet safety (Net debt/EBITDA, cash)?
 7 Does net income turn into free cash flow?
 8 Insider/promoter alignment?
 9 How smartly is excess cash spent?
 10 Is valuation (P/E, EV/FCF) cheap vs history, and the #1 bear risk?
"unit_economics": list (1-4 items) of {{"metric": industry metric name, "value": number with unit, "plain": one simple sentence like 'They spend ₹4,300 to make one tonne of cement and sell it for ₹5,400', "source": "investor presentation"|"computed"|"UNVERIFIED"}}. If the company has several products/segments give one per segment.
"industry_metric": the main cost-per-unit metric name for this industry,
"bull": one sentence, "bear": one sentence, "verdict": one sentence ending with BUY-WATCH / HOLD-WATCH / AVOID,
"peer_note": one sentence comparing unit cost/margins vs peers,
"flags": list of data you could not verify.
"""
    out = gemini(prompt)
    if isinstance(out, dict) and "q1" in out:
        return out
    fb = fallback(info, nums)
    if config.GEMINI_KEY:
        fb["flags"] = [f"AI call failed: {LAST_ERROR or 'bad response'} — questions 1-3, unit costs and verdict missing"]
        fb["verdict"] = "Numbers only — AI call failed this run."
    return fb


def debrief(symbol, name, doc_subject, text, nums) -> dict | None:
    if not text:
        return None
    prompt = f"""{SKEPTIC}
Debrief this new filing for {name} (NSE:{symbol}). Subject: {doc_subject}
Current computed numbers for context: {json.dumps({k: nums.get(k) for k in ('q4', 'q6', 'q10')}, default=str)[:3000]}
Document text: {text[:50000]}

Return JSON: {{"headline": one line, "key_numbers": list of up to 6 short strings with numbers (revenue, margin, volumes, unit cost),
"unit_metrics": list of strings like 'Cost per tonne ₹4,310 (vs ₹4,450 last qtr)',
"guidance": one sentence or "none given", "changes": what changed vs before (1 sentence),
"red_flags": list (empty if none), "impact": "positive"|"neutral"|"negative", "action": one sentence for a swing/long investor}}"""
    out = gemini(prompt)
    return out if isinstance(out, dict) else None


def suggest_peers(symbol, info) -> list[str]:
    out = gemini(f"List the 3 closest listed NSE peers of {info.get('name')} (NSE:{symbol}, {info.get('industry')}). "
                 f'Return JSON {{"peers": ["SYMBOL1","SYMBOL2","SYMBOL3"]}} using NSE trading symbols only.')
    return (out or {}).get("peers", [])[:3] if isinstance(out, dict) else []


# ---------- no-AI fallback ----------
def _f(x, suf=""):
    return "n/a" if x is None else f"{x}{suf}"


def fallback(info, n) -> dict:
    q4, q5, q6, q7, q8, q9, q10 = (n[k] for k in ("q4", "q5", "q6", "q7", "q8", "q9", "q10"))
    uses = q9["uses_pct_of_cfo"]
    top_use = max(((k, v) for k, v in uses.items() if v), key=lambda kv: kv[1], default=(None, None))
    return {
        "q1": (info.get("summary", "")[:220] + "…") if info.get("summary") else "UNVERIFIED: no business summary available.",
        "q2": "UNVERIFIED: needs AI layer (add GEMINI_API_KEY) or investor presentation.",
        "q3": "UNVERIFIED: needs AI layer (add GEMINI_API_KEY).",
        "q4": f"Revenue CAGR {_f(q4['revenue_cagr'], '%')}, up {q4['revenue_up_years']} years; EPS CAGR {_f(q4['eps_cagr'], '%')}, up {q4['eps_up_years']}. "
              f"{'Consistent.' if q4['consistent'] else 'Not consistent.'}",
        "q5": (f"ROE {_f(q5.get('roe'), '%')} for this financial-sector company; ROIC/WACC is not comparable."
               if q5.get("beats") is None else
               f"ROIC {_f(q5['roic'], '%')} vs cost of capital {_f(q5['wacc'], '%')}. "
               f"{'Creates value.' if q5['beats'] else 'Does not clearly beat it.'}"),
        "q6": f"Net debt ₹{_f(q6['net_debt_cr'])} cr = {_f(q6['net_debt_ebitda'])}x EBITDA; cash ₹{_f(q6['cash_cr'])} cr. Verdict: {_f(q6['verdict'])}.",
        "q7": f"{_f(q7['fcf_conversion'], '%')} of net income became free cash over {q7['years']} years. Verdict: {_f(q7['verdict'])}.",
        "q8": f"Insiders/promoters hold {_f(q8['insider_pct'], '%')}, institutions {_f(q8['institution_pct'], '%')}. Pledge: {_f(q8['pledge_pct'], '%')}.",
        "q9": f"Of ₹{_f(q9['cfo_total_cr'])} cr operating cash, biggest use was {top_use[0] or 'n/a'} ({_f(top_use[1], '%')}).",
        "q10": f"P/E {_f(q10['pe'])} vs {_f(q10['pe_hist_median'])} median; EV/FCF {_f(q10['ev_fcf'])}. {(q10['verdict'] or '').capitalize()}. Bear risk: UNVERIFIED.",
        "unit_economics": [], "industry_metric": _unit_hint(info),
        "bull": "Needs AI layer.", "bear": "Needs AI layer.", "verdict": "Numbers only — add GEMINI_API_KEY for a verdict.",
        "peer_note": "", "flags": ["AI layer off: questions 1-3, unit costs and verdict not generated"],
    }
