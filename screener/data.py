"""Free data: NSE index constituents + Yahoo Finance prices and fundamentals, with caching."""
import io
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd
import requests

from . import config as C

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
UNIVERSE_URLS = [
    "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
    "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv",
]
# Last-resort fallback if NSE blocks the download and there is no cached list yet
FALLBACK = ("RELIANCE TCS HDFCBANK ICICIBANK INFY BHARTIARTL ITC SBIN LT HINDUNILVR KOTAKBANK "
            "AXISBANK BAJFINANCE MARUTI SUNPHARMA HCLTECH TITAN ULTRACEMCO NTPC POWERGRID ONGC "
            "ASIANPAINT NESTLEIND ADANIPORTS COALINDIA JSWSTEEL TATASTEEL BAJAJFINSV WIPRO TECHM "
            "GRASIM HINDALCO CIPLA DRREDDY EICHERMOT HEROMOTOCO BRITANNIA APOLLOHOSP TATACONSUM "
            "BEL TRENT BAJAJ-AUTO DIVISLAB PIDILITIND HAVELLS POLYCAB PERSISTENT DIXON").split()


def _path(name):
    os.makedirs(C.DATA_DIR, exist_ok=True)
    return os.path.join(C.DATA_DIR, name)


LAST_FETCH = {}
UNIVERSE_SOURCE = {"source": "unknown"}


def load_benchmark(tickers, period="14mo"):
    """First ticker that returns >= 60 daily bars. Returns (ticker, DataFrame) or (None, None); never fabricates data."""
    for t in tickers:
        try:
            df = load_prices([], period=period, extra=[t]).get(t.replace(".NS", ""))
        except Exception as e:  # noqa: BLE001
            print(f"[bench] {t}: {e}")
            df = None
        if df is not None and len(df) >= 60:
            print(f"[bench] using {t} ({len(df)} bars from {df.index[0].date()})")
            return t, df
        print(f"[bench] {t}: no data")
    return None, None


def load_universe():
    """Returns DataFrame[symbol, name, industry]. Tries NSE, then cache, then fallback list."""
    cache = _path("universe.csv")
    for url in UNIVERSE_URLS:
        try:
            r = requests.get(url, headers=UA, timeout=20)
            if r.ok and "Symbol" in r.text[:500]:
                df = pd.read_csv(io.StringIO(r.text))
                df = df.rename(columns={"Symbol": "symbol", "Company Name": "name", "Industry": "industry"})
                df = df[["symbol", "name", "industry"]]
                df.to_csv(cache, index=False)
                print(f"[universe] {len(df)} stocks from {url}")
                UNIVERSE_SOURCE.update(source="NSE live", url=url, n=len(df))
                return df
        except Exception as e:  # noqa: BLE001
            print(f"[universe] {url} failed: {e}")
    if os.path.exists(cache):
        print("[universe] using cached list")
        UNIVERSE_SOURCE.update(source="cached list (NSE download failed)", n=None)
        return pd.read_csv(cache)
    print("[universe] using fallback list")
    UNIVERSE_SOURCE.update(source="FALLBACK 48-stock list (NSE download failed, no cache)", n=len(FALLBACK))
    return pd.DataFrame({"symbol": FALLBACK, "name": FALLBACK, "industry": ""})


def load_prices(symbols, period="14mo", extra=None):
    """Daily OHLCV for each symbol (+ Nifty, + any extra index tickers). Returns dict symbol -> DataFrame.
    Failed chunks are recorded in LAST_FETCH so the site can show what is missing."""
    import yfinance as yf

    tickers = [f"{s}.NS" for s in symbols] + (extra if extra is not None else [C.INDEX_TICKER, C.NIFTY500_TICKER])
    out = {}
    LAST_FETCH.update(requested=len(tickers), failed_chunks=0)
    for i in range(0, len(tickers), 100):
        chunk = tickers[i:i + 100]
        for attempt in range(3):
            try:
                raw = yf.download(chunk, period=period, interval="1d", group_by="ticker",
                                  auto_adjust=True, threads=True, progress=False)
                break
            except Exception as e:  # noqa: BLE001
                print(f"[prices] chunk {i} attempt {attempt + 1} failed: {e}")
                time.sleep(5)
        else:
            LAST_FETCH["failed_chunks"] += 1
            continue
        for t in chunk:
            try:
                df = raw[t].dropna(how="all")
            except KeyError:
                continue
            if len(df) > 0:
                out[t.replace(".NS", "")] = df[["Open", "High", "Low", "Close", "Volume"]]
    LAST_FETCH["received"] = len(out)
    LAST_FETCH["missing"] = sorted(t.replace(".NS", "") for t in tickers if t.replace(".NS", "") not in out)[:50]
    print(f"[prices] got {len(out)} of {len(tickers)}")
    return out


FIELDS = ["longName", "sector", "returnOnEquity", "debtToEquity", "earningsGrowth", "revenueGrowth",
          "profitMargins", "marketCap", "trailingPE", "heldPercentInsiders", "heldPercentInstitutions",
          "trailingEps", "bookValue", "targetMeanPrice", "targetHighPrice", "targetLowPrice",
          "numberOfAnalystOpinions", "recommendationKey", "dividendRate", "exDividendDate",
          "forwardPE", "priceToBook", "operatingMargins", "returnOnAssets", "beta", "enterpriseToEbitda",
          "currentRatio", "totalRevenue", "freeCashflow", "earningsTimestamp"]
FIELDS_VERSION = 3


def _one_fund(sym):
    import yfinance as yf
    for attempt in range(2):
        try:
            info = yf.Ticker(f"{sym}.NS").info or {}
            row = {k: info.get(k) for k in FIELDS}
            row["_v"] = FIELDS_VERSION
            return sym, row
        except Exception:  # noqa: BLE001
            time.sleep(2)
    return sym, None


def load_fundamentals(symbols, force=False):
    """Fundamentals change slowly, so they are cached for FUND_CACHE_DAYS."""
    cache = _path("fundamentals.json")
    data = {}
    if os.path.exists(cache):
        with open(cache) as f:
            data = json.load(f)
    age_days = (time.time() - data.get("_ts", 0)) / 86400
    missing = [s for s in symbols if s not in data or data[s].get("_v") != FIELDS_VERSION]
    todo = symbols if (force or age_days > C.FUND_CACHE_DAYS) else missing
    if todo:
        print(f"[fundamentals] fetching {len(todo)} (cache age {age_days:.1f}d)")
        with ThreadPoolExecutor(max_workers=8) as ex:
            for sym, row in ex.map(_one_fund, todo):
                if row:
                    data[sym] = row
        data["_ts"] = time.time()
        data["_updated"] = datetime.now(timezone.utc).isoformat()
        with open(cache, "w") as f:
            json.dump(data, f)
    return {k: v for k, v in data.items() if not k.startswith("_")}
