"""Short plain-English descriptions for the companies we cover ("Makes phones for brands").
Written by Gemini from the company's own profile, once per company, then kept in db/desc.json.
Code checks every answer; anything too long or empty falls back to the industry name."""
import json
import os
import re

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
MODELS = ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.0-flash"]
MAX_CHARS, MAX_WORDS, PER_RUN = 32, 6, 60
PROMPT = """For each Indian listed company below, write what it does in 2 to 5 plain words, like
"Makes phones for brands", "Medicine ingredients", "Food and Instamart", "Bromine and lithium".
No company name, no adjectives like leading or largest, no numbers. Use only the profile given.
Return JSON only: {{"SYMBOL": "description", ...}}

{items}
"""


def clean(text):
    t = re.sub(r"\s+", " ", (text or "")).strip().strip(".\"'")
    if not t or len(t) > MAX_CHARS or len(t.split()) > MAX_WORDS or re.search(r"\d", t):
        return None
    return t[0].upper() + t[1:]


def describe(want, have, fallback):
    """want: {symbol: (name, about)}. have: existing descriptions. Returns the merged dict; never raises."""
    out = dict(have)
    todo = {s: v for s, v in want.items() if s not in out and v[1]}
    key = os.getenv("GEMINI_API_KEY")
    if todo and key:
        batch = dict(list(todo.items())[:PER_RUN])
        items = "\n".join(f"{s} ({n}): {a[:400]}" for s, (n, a) in batch.items())
        body = {"contents": [{"parts": [{"text": PROMPT.format(items=items)}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}
        for m in MODELS:
            try:
                r = requests.post(URL.format(m=m), params={"key": key}, json=body, timeout=90)
                if not r.ok:
                    continue
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                got = json.loads(txt)
                for s in batch:
                    c = clean(got.get(s))
                    if c:
                        out[s] = c
                break
            except Exception as e:  # noqa: BLE001
                print(f"[describe] {m}: {e}")
    return {s: out.get(s) or fallback.get(s) for s in set(want) | set(out)}, {s for s in want if s in out}
