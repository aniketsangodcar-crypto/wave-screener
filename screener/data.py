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


ALL_EQ_URLS = [
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
]


def _yahoo_sectors():
    """Sector from the cached Yahoo fundamentals: industry label for stocks outside the Nifty 500 list."""
    p = _path("fundamentals.json")
    if not os.path.exists(p):
        return {}
    try:
        with open(p) as f:
            d = json.load(f)
    except Exception:  # noqa: BLE001
        return {}
    return {k: v.get("sector") for k, v in d.items() if not k.startswith("_") and isinstance(v, dict) and v.get("sector")}


def load_all_equities(n500):
    """Every NSE stock in the EQ series (about 2,000+). Nifty 500 names keep their NSE industry; the rest get
    Yahoo's sector once their fundamentals are cached. Falls back to the cached full list, then to the Nifty 500."""
    cache = _path("universe_all.csv")
    df = None
    for url in ALL_EQ_URLS:
        try:
            r = requests.get(url, headers=UA, timeout=25)
            if r.ok and "SYMBOL" in r.text[:300]:
                raw = pd.read_csv(io.StringIO(r.text))
                raw.columns = [c.strip().upper() for c in raw.columns]
                raw = raw[raw["SERIES"].astype(str).str.strip() == "EQ"]
                df = pd.DataFrame({"symbol": raw["SYMBOL"].astype(str).str.strip(),
                                   "name": raw["NAME OF COMPANY"].astype(str).str.strip()})
                df.to_csv(cache, index=False)
                print(f"[universe] {len(df)} NSE EQ stocks from {url}")
                break
        except Exception as e:  # noqa: BLE001
            print(f"[universe] {url} failed: {e}")
    if df is None and os.path.exists(cache):
        df = pd.read_csv(cache)
        print(f"[universe] using cached full list ({len(df)})")
    if df is None:
        print("[universe] full NSE list unavailable: Nifty 500 only")
        return n500
    ind = dict(zip(n500.symbol, n500.industry))
    sec = _yahoo_sectors()
    df["industry"] = [ind.get(s) or sec.get(s) or "Other" for s in df.symbol]
    extra = n500[~n500.symbol.isin(df.symbol)]           # keep index names even if the EQ file lacks them
    out = pd.concat([df, extra], ignore_index=True).drop_duplicates("symbol")
    UNIVERSE_SOURCE.update(source=UNIVERSE_SOURCE.get("source", "") + " + all NSE EQ", n=len(out), n500=len(n500))
    return out


def load_universe():
    """All NSE EQ stocks when C.UNIVERSE == 'all' (default), else the Nifty 500."""
    n500 = load_nifty500()
    return load_all_equities(n500) if C.UNIVERSE == "all" else n500


def load_nifty500():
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
                df = raw[t].dropna(how="all").dropna(subset=["Close"])   # Yahoo adds an empty pre-open row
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
          "currentRatio", "totalRevenue", "freeCashflow", "earningsTimestamp", "industry",
          "operatingCashflow", "netIncomeToCommon"]
FIELDS_VERSION = 4   # v4 adds operating cash flow + net income (cash-conversion check)


def _one_fund(sym):
    import yfinance as yf
    for attempt in range(2):
        try:
            info = yf.Ticker(f"{sym}.NS").info or {}
            row = {k: info.get(k) for k in FIELDS}
            row["_v"] = FIELDS_VERSION
            row["_t"] = time.time()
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
    now = time.time()
    # per-stock refresh: missing, old format, or older than FUND_CACHE_DAYS (entries without a stamp use the file's)
    stamp = lambda s: (data.get(s) or {}).get("_t", data.get("_ts", 0))  # noqa: E731
    todo = [s for s in symbols if force or s not in data or data[s].get("_v") != FIELDS_VERSION
            or now - stamp(s) > C.FUND_CACHE_DAYS * 86400]
    if len(todo) > C.FUND_MAX_PER_RUN:                 # Yahoo throttles bulk requests: spread big refreshes over runs
        todo = sorted(todo, key=lambda s: (s in data, stamp(s)))[:C.FUND_MAX_PER_RUN]   # never-fetched first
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
