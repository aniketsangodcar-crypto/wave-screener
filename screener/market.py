"""Market context: Nifty trend, breadth, sector heatmap, FII/DII headlines, and 4-year financials."""
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from . import config as C
from . import news


def context(rows, idx):
    n = len(rows) or 1
    t = [r["tech"] for r in rows]
    breadth = {
        "above50": round(sum(x["close"] > x["s50"] for x in t) / n * 100),
        "above200": round(sum(x["close"] > x["s200"] for x in t) / n * 100),
        "adv": sum(x["chg_1d"] > 0 for x in t), "dec": sum(x["chg_1d"] < 0 for x in t),
        "highs": sum(x["from_high"] >= -1 for x in t),
        "lows": sum(x["close"] <= x["lo52"] * 1.01 for x in t),
        "n": len(rows),
    }
    sectors = {}
    for r in rows:
        k = r.get("industry") or "Other"
        sectors.setdefault(k, []).append(r["tech"])
    sec = [{"name": k, "n": len(v),
            "d1": round(statistics.mean(x["chg_1d"] for x in v), 2),
            "m1": round(statistics.mean(x.get("ret_1m", 0) for x in v), 1),
            "m3": round(statistics.mean(x["ret_3m"] for x in v), 1),
            "up200": round(sum(x["close"] > x["s200"] for x in v) / len(v) * 100)}
           for k, v in sectors.items() if len(v) >= 3]
    sec.sort(key=lambda s: -s["m1"])
    nifty = {}
    if idx is not None and len(idx) > 200:
        c = idx["Close"]
        last, prev = float(c.iloc[-1]), float(c.iloc[-2])
        s50, s200 = float(c.rolling(50).mean().iloc[-1]), float(c.rolling(200).mean().iloc[-1])
        nifty = {"close": round(last, 2), "chg": round((last / prev - 1) * 100, 2),
                 "m1": round((last / float(c.iloc[-22]) - 1) * 100, 1),
                 "y1": round((last / float(c.iloc[-min(len(c), 250)]) - 1) * 100, 1),
                 "s50": round(s50, 1), "s200": round(s200, 1),
                 "trend": "Uptrend" if last > s50 > s200 else "Downtrend" if last < s50 < s200 else "Sideways"}
    flows = news.headlines("FII DII net buying selling equities", days=3, limit=6)
    return {"breadth": breadth, "sectors": sec, "nifty": nifty, "flows": flows}


def sector_pe(rows):
    by = {}
    for r in rows:
        pe = (r.get("fund") or {}).get("trailingPE")
        if pe and 0 < pe < 300:
            by.setdefault(r.get("industry") or "Other", []).append(pe)
    return {k: round(statistics.median(v), 1) for k, v in by.items() if len(v) >= 3}


# ---------- 4-year financials (only for the stocks we show in detail) ----------
def _pick(df, names):
    for n in names:
        if df is not None and n in df.index:
            return df.loc[n]
    return None


def _one_fin(sym):
    import yfinance as yf
    try:
        t = yf.Ticker(f"{sym}.NS")
        inc, bal = t.income_stmt, t.balance_sheet
        rev = _pick(inc, ["Total Revenue", "Operating Revenue"])
        ni = _pick(inc, ["Net Income", "Net Income Common Stockholders"])
        ebit = _pick(inc, ["EBIT", "Operating Income"])
        ta = _pick(bal, ["Total Assets"])
        cl = _pick(bal, ["Current Liabilities", "Total Current Liabilities"])
        if rev is None:
            return sym, None
        cols = sorted(rev.index)[-4:]
        def val(s, c):
            try:
                v = float(s[c])
                return None if v != v else v
            except Exception:  # noqa: BLE001
                return None
        out = {"years": [str(c)[:4] for c in cols],
               "revenue": [val(rev, c) for c in cols],
               "profit": [val(ni, c) if ni is not None else None for c in cols], "roce": []}
        for c in cols:
            e, a, l = (val(ebit, c) if ebit is not None else None, val(ta, c) if ta is not None else None,
                       val(cl, c) if cl is not None else None)
            out["roce"].append(round(e / (a - l) * 100, 1) if e and a and l is not None and a - l > 0 else None)
        return sym, out
    except Exception:  # noqa: BLE001
        return sym, None


def financials(symbols, max_age_days=14):
    path = os.path.join(C.DATA_DIR, "financials.json")
    data = {}
    if os.path.exists(path):
        with open(path) as f:
            data = json.load(f)
    now = time.time()
    todo = [s for s in symbols if s not in data or now - data[s].get("_ts", 0) > max_age_days * 86400]
    if todo:
        print(f"[financials] fetching {len(todo)}")
        with ThreadPoolExecutor(max_workers=6) as ex:
            for sym, row in ex.map(_one_fin, todo):
                data[sym] = dict(row or {}, _ts=now)
        os.makedirs(C.DATA_DIR, exist_ok=True)
        with open(path, "w") as f:
            json.dump(data, f)
    return {s: {k: v for k, v in data.get(s, {}).items() if k != "_ts"} for s in symbols}
