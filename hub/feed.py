"""One shared data store for every tool in this repo.

Tools keep calling yfinance / requests exactly as they always did. install() puts this store in front of those
libraries, so the first tool to need a price, a company page or an NSE file fetches it once and everyone else reads
the same copy. Rules and tool code stay untouched.

  bars     6 years of raw daily candles + dividends/splits, one file per ticker. A refresh downloads only the last few
           sessions; a stock with a new split, dividend or restated price is downloaded again in full.
  objects  Yahoo company info and statements, kept for 20 hours.
  web      NSE/BSE files, Screener.in pages and news feeds, kept for the times in WEB_RULES.
Anything the store does not cover (5-minute bars, monthly bars, more than 6 years) goes straight to the source.
"""
from __future__ import annotations

import io
import os
import pickle
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
STORE = Path(os.getenv("DESK_STORE", ROOT / "store"))
SITE = "https://aniketsangodcar-crypto.github.io/wave-screener/"
YEARS = 6
MAX_AGE = float(os.getenv("DESK_BARS_MAX_AGE_H", "3")) * 3600      # older bars are topped up before use
OBJECT_TTL = 20 * 3600
DEAD_FOR = 3 * 86400                                               # leave unknown tickers alone for 3 days
COLS = ["Open", "High", "Low", "Close", "Adj Close", "Volume", "Dividends", "Stock Splits"]
H = 3600
WEB_RULES = [(re.compile(p), ttl) for p, ttl in (
    (r"^https://(nse)?archives\.nseindia\.com/content/(equities|indices)/", 20 * H),
    (r"^https://nsearchives\.nseindia\.com/.*(BhavCopy_NSE|sec_bhavdata_full)_", 30 * 24 * H),   # dated, never change
    (r"^https://www\.niftyindices\.com/IndexConstituent/", 20 * H),
    (r"^https://www\.nseindia\.com/api/report(ASM|GSM)", 20 * H),
    (r"^https://api\.bseindia\.com/BseIndiaAPI/api/List[Oo]fScrip", 20 * H),
    (r"^https://www\.screener\.in/company/", 156 * H),
    (r"^https://news\.google\.com/rss/", 0.75 * H),
)]
STATS = {"bars_store": 0, "bars_full": 0, "bars_topup": 0, "obj_hit": 0, "obj_miss": 0, "web_hit": 0, "web_miss": 0,
         "local": 0, "direct": 0}
_lock = threading.RLock()
_skip = threading.local()
_real: dict = {}


# ------------------------------------------------------------------ small key/value store
def _db():
    STORE.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(STORE / "store.db", timeout=60)
    c.execute("CREATE TABLE IF NOT EXISTS kv (kind TEXT, key TEXT, ts REAL, val BLOB, PRIMARY KEY (kind, key))")
    c.execute("CREATE TABLE IF NOT EXISTS bars (t TEXT PRIMARY KEY, fetched REAL, used REAL, dead_until REAL)")
    return c


def _sql(q, args=(), many=False):
    with _lock:
        c = _db()
        try:
            with c:
                return (c.executemany(q, args) if many else c.execute(q, args)).fetchall()
        finally:
            c.close()


def kv_get(kind, key, ttl):
    r = _sql("SELECT ts, val FROM kv WHERE kind=? AND key=?", (kind, key))
    return pickle.loads(zlib.decompress(r[0][1])) if r and time.time() - r[0][0] < ttl else None


def kv_put(kind, key, val):
    _sql("INSERT OR REPLACE INTO kv VALUES (?,?,?,?)", (kind, key, time.time(), zlib.compress(pickle.dumps(val), 6)))


# ------------------------------------------------------------------ daily bars
def _file(t):
    return STORE / "bars" / (urllib.parse.quote(t, safe=".") + ".parquet")


def _read(t):
    try:
        return pd.read_parquet(_file(t))
    except (OSError, ValueError):
        return None


def _write(t, df):
    f = _file(t)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    df.to_parquet(tmp, compression="zstd")
    tmp.replace(f)


def _split(raw, tickers):
    """yfinance's combined frame -> {ticker: tidy daily frame}."""
    out = {}
    if raw is None or raw.empty:
        return out
    for t in tickers:
        try:
            d = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
        except KeyError:
            continue
        d = d.reindex(columns=COLS).dropna(subset=["Close"])
        if d.empty:
            continue
        d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
        d.index.name, d.columns.name = "Date", None
        d["Dividends"], d["Stock Splits"] = d["Dividends"].fillna(0.0), d["Stock Splits"].fillna(0.0)
        d["Adj Close"] = d["Adj Close"].fillna(d["Close"])
        out[t] = d[~d.index.duplicated(keep="last")].sort_index().astype(float)
    return out


def _yahoo(tickers, period, chunk=150):
    out = {}
    for threads in (True, 3):                       # second, gentler pass: Yahoo drops a few names in big batches
        todo = [t for t in tickers if t not in out]
        if not todo or (threads == 3 and len(todo) > 400 and not out):
            break
        for i in range(0, len(todo), chunk):
            part = todo[i:i + chunk]
            try:
                raw = _real["download"](part, period=period, interval="1d", group_by="ticker", auto_adjust=False,
                                        actions=True, threads=threads, progress=False, timeout=30)
            except Exception as e:  # noqa: BLE001 - one bad batch must not stop the rest
                print(f"[feed] Yahoo batch failed: {type(e).__name__}: {e}")
                continue
            out.update(_split(raw, part))
    return out


def _needs_full(old, new):
    """A new dividend/split, or a past close Yahoo has restated, makes the stored history out of date."""
    both = old.index.intersection(new.index)
    if not len(both):
        return True                                 # gap between the store and the top-up
    act = new[["Dividends", "Stock Splits"]]
    if (act.ne(0) & old[["Dividends", "Stock Splits"]].reindex(new.index).fillna(0).ne(act)).any().any():
        return True
    done = both[both < old.index[-1]]               # the last stored candle may have been unfinished
    return bool(len(done) and ((new.loc[done, "Close"] / old.loc[done, "Close"] - 1).abs() > 0.002).any())


def ensure(tickers, max_age=MAX_AGE):
    """Make sure the store holds recent bars for these tickers. One batched download, whatever the tool."""
    tickers = list(dict.fromkeys(tickers))
    with _lock:
        now = time.time()
        meta = {r[0]: r[1:] for r in _sql("SELECT t, fetched, dead_until FROM bars")}
        have = {t for t in tickers if t in meta and _file(t).exists()}
        full = [t for t in tickers if t not in have and (t not in meta or (meta[t][1] or 0) < now)]
        stale = [t for t in tickers if t in have and now - meta[t][0] > max_age]
        tops = {}
        for period, lo, hi in (("5d", -1, 3 * 86400), ("1mo", 3 * 86400, 20 * 86400)):
            part = [t for t in stale if lo < now - meta[t][0] <= hi]
            if part:
                tops.update(_yahoo(part, period))
        full += [t for t in stale if now - meta[t][0] > 20 * 86400]
        for t, new in tops.items():
            old = _read(t)
            if old is None or _needs_full(old, new):
                full.append(t)
                continue
            _write(t, pd.concat([old[~old.index.isin(new.index)], new]).sort_index())
            STATS["bars_topup"] += 1
        got = _yahoo(full, f"{YEARS}y") if full else {}
        for t, d in got.items():
            _write(t, d)
            STATS["bars_full"] += 1
        ok = set(tops) - set(full) | set(got)
        _sql("INSERT OR REPLACE INTO bars VALUES (?,?,?,0)", [(t, now, now) for t in ok], many=True)
        if got or len(full) < 20:                   # a total failure means Yahoo is down, not that tickers are dead
            _sql("INSERT OR IGNORE INTO bars VALUES (?,0,?,?)", [(t, now, now + DEAD_FOR) for t in full if t not in got], many=True)
            _sql("UPDATE bars SET dead_until=? WHERE t=? AND fetched=0", [(now + DEAD_FOR, t) for t in full if t not in got], many=True)
        _sql("UPDATE bars SET used=? WHERE t=?", [(now, t) for t in tickers], many=True)
        return ok


def _start(period, start):
    today = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).normalize()
    if start is not None:
        s = pd.Timestamp(start)
        return (s.tz_convert("Asia/Kolkata").tz_localize(None) if s.tzinfo else s).normalize()
    m = re.fullmatch(r"(\d+)(d|wk|mo|y)", period or "1mo")
    if not m:
        return None
    k = int(m[1])
    if m[2] == "d":
        return ("rows", k)
    return today - pd.DateOffset(**{{"wk": "weeks", "mo": "months", "y": "years"}[m[2]]: k})


def _covered(tickers, interval, period, start):
    """The window start if the store can answer this request, else None."""
    if interval != "1d":
        return None
    s = _start(period, start)
    if s is None:
        return None
    if isinstance(s, tuple):
        return s
    limit = pd.Timestamp.now().normalize() - pd.DateOffset(years=YEARS)
    return s if s >= limit - pd.Timedelta(days=3) else None


def _window(d, s, end):
    d = d.tail(s[1]) if isinstance(s, tuple) else d[d.index >= s]
    return d[d.index < pd.Timestamp(end).tz_localize(None).normalize()] if end is not None else d


def _shape(d, auto_adjust, actions):
    if auto_adjust:
        k = d["Adj Close"] / d["Close"]
        d = d.assign(Open=d["Open"] * k, High=d["High"] * k, Low=d["Low"] * k, Close=d["Adj Close"]).drop(columns="Adj Close")
    return d if actions else d.drop(columns=["Dividends", "Stock Splits"])


def download(tickers, start=None, end=None, actions=False, threads=True, ignore_tz=None, group_by="column",
             auto_adjust=True, back_adjust=False, repair=False, keepna=False, progress=True, period=None, interval="1d",
             prepost=False, rounding=False, timeout=10, session=None, multi_level_index=True, **kw):
    names = tickers.replace(",", " ").split() if isinstance(tickers, str) else list(tickers)
    names = list(dict.fromkeys(str(t).upper() for t in names))
    s = _covered(names, interval, period, start)
    if s is None or back_adjust or repair or kw:
        STATS["direct"] += 1
        extra = {} if period is None else {"period": period}
        return _real["download"](tickers, start=start, end=end, actions=actions, threads=threads, ignore_tz=ignore_tz,
                                 group_by=group_by, auto_adjust=auto_adjust, back_adjust=back_adjust, repair=repair,
                                 keepna=keepna, progress=progress, interval=interval, prepost=prepost, rounding=rounding,
                                 timeout=timeout, session=session, multi_level_index=multi_level_index, **extra, **kw)
    ensure(names)
    frames = {}
    for t in names:
        d = _read(t)
        d = pd.DataFrame(columns=COLS, index=pd.DatetimeIndex([], name="Date"), dtype=float) if d is None else _window(d, s, end)
        frames[t] = _shape(d, auto_adjust, actions)
        STATS["bars_store"] += 1
    out = pd.concat(frames.values(), axis=1, sort=True, keys=frames.keys(), names=["Ticker", "Price"])
    if group_by == "column":
        out.columns = out.columns.swaplevel(0, 1)
        out = out.sort_index(level=0, axis=1)
    if not multi_level_index and len(names) == 1:
        out = out.droplevel(0 if group_by == "ticker" else 1, axis=1).rename_axis(None, axis=1)
    return out


# ------------------------------------------------------------------ yfinance.Ticker
OBJECTS = ["info", "income_stmt", "balance_sheet", "cashflow", "quarterly_income_stmt", "quarterly_balance_sheet",
           "quarterly_cashflow", "quarterly_financials", "financials", "calendar"]
PRICE_FIELDS = ["currentPrice", "regularMarketPrice", "marketCap", "trailingPE", "forwardPE", "priceToBook"]


def _reprice(info, ticker):
    """Company info may be some hours old; move its price fields to the newest close in the store."""
    old, d = info.get("currentPrice") or info.get("regularMarketPrice"), _read(ticker)
    if not old or d is None or d.empty:
        return info
    k = float(d["Close"].iloc[-1]) / old
    if not 0.7 < k < 1.4:                           # a split or a different quote: leave it alone
        return info
    return {**info, **{f: info[f] * k for f in PRICE_FIELDS if isinstance(info.get(f), (int, float))}}


def _make_ticker(base):
    class Ticker(base):
        def history(self, period=None, interval="1d", start=None, end=None, auto_adjust=True, actions=True, **kw):
            t = self.ticker
            s = _covered([t], interval, period, start) if re.search(r"\.(NS|BO)$", t) and not kw else None
            if s is None:
                STATS["direct"] += 1
                args = {k: v for k, v in dict(period=period, start=start, end=end).items() if v is not None}
                return base.history(self, interval=interval, auto_adjust=auto_adjust, actions=actions, **args, **kw)
            ensure([t])
            d = _read(t)
            STATS["bars_store"] += 1
            if d is None:
                return pd.DataFrame(columns=COLS)
            d = _shape(_window(d, s, end), auto_adjust, actions)
            return d.set_axis(d.index.tz_localize("Asia/Kolkata").rename("Date"))

    def shared(name):
        def get(self):
            key = f"{self.ticker}|{name}"
            val = kv_get("obj", key, OBJECT_TTL)
            if val is None:
                val = getattr(base, name).__get__(self)
                STATS["obj_miss"] += 1
                if val is not None and len(val) > (5 if name == "info" else 0):      # never keep an empty answer
                    kv_put("obj", key, val)
            else:
                STATS["obj_hit"] += 1
            return _reprice(val, self.ticker) if name == "info" and isinstance(val, dict) else val
        return property(get)

    for name in OBJECTS:
        if hasattr(base, name):
            setattr(Ticker, name, shared(name))
    return Ticker


# ------------------------------------------------------------------ web pages and files
def _ttl(url):
    return next((ttl for rx, ttl in WEB_RULES if rx.match(url)), None)


def _local(url):
    """Pages of this very site are read from disk: always this run's version, never yesterday's published copy."""
    if not url.startswith(SITE):
        return None
    f = (ROOT / "docs" / urllib.parse.unquote(url[len(SITE):].split("?")[0])).resolve()
    if f.is_file() and (ROOT / "docs").resolve() in f.parents:
        STATS["local"] += 1
        return f.read_bytes()
    return None


def _response(url, body, ctype=None):
    import requests
    r = requests.Response()
    r.status_code, r._content, r.url, r.reason = 200, body, url, "OK"
    r.headers["Content-Type"] = ctype or "application/octet-stream"
    r.encoding = requests.utils.get_encoding_from_headers(r.headers)
    return r


def _last_good(url, ttl):
    """Exchange lists (stocks, surveillance, index members) change slowly: a copy up to 3 weeks old beats none."""
    if ttl != 20 * H:
        return None
    hit = kv_get("web", url, 21 * 24 * H)
    if hit:
        print("[feed] unavailable, using the last good copy:", url[:90])
        STATS["web_stale"] = STATS.get("web_stale", 0) + 1
        return _response(url, *hit)
    return None


def _request(self, method, url, **kw):
    import requests
    real = _real["request"]
    if method.upper() != "GET" or not isinstance(url, str):
        return real(self, method, url, **kw)
    full = requests.Request("GET", url, params=kw.get("params")).prepare().url
    body = _local(full)
    if body is not None:
        return _response(full, body, "application/json; charset=utf-8" if ".json" in full else None)
    ttl = _ttl(full)
    if ttl is None:
        return real(self, method, url, **kw)
    hit = kv_get("web", full, ttl)
    if hit:
        STATS["web_hit"] += 1
        _skip.on = "screener.in" in full
        return _response(full, *hit)
    try:
        r = real(self, method, url, **kw)
    except Exception:  # noqa: BLE001 - a list that cannot be reached is replaced by its last good copy
        old = _last_good(full, ttl)
        if old is None:
            raise
        return old
    STATS["web_miss"] += 1
    if r.status_code != 200 or len(r.content) <= 200:
        return _last_good(full, ttl) or r
    if r.status_code == 200 and len(r.content) > 200 and "/login/" not in r.url:
        kv_put("web", full, (r.content, r.headers.get("Content-Type")))
    return r


class _Reply(io.BytesIO):
    status = code = 200


def _urlopen(req, *a, **kw):
    url = req if isinstance(req, str) else req.full_url
    if (isinstance(req, str) or req.get_method() == "GET") and not (a and a[0]):
        body = _local(url)
        if body is not None:
            return _Reply(body)
        ttl = _ttl(url)
        if ttl:
            hit = kv_get("web", url, ttl)
            if not hit:
                with _real["urlopen"](req, *a, **kw) as r:
                    hit = (r.read(), r.headers.get("Content-Type"))
                STATS["web_miss"] += 1
                if len(hit[0]) > 200:
                    kv_put("web", url, hit)
            else:
                STATS["web_hit"] += 1
            return _Reply(hit[0])
    return _real["urlopen"](req, *a, **kw)


def _sleep(secs):
    """The polite pause between Screener.in pages is pointless when the page came from the store."""
    if getattr(_skip, "on", False) and secs <= 6:
        _skip.on = False
        return
    _real["sleep"](secs)


def install():
    if _real:
        return
    import requests
    import yfinance as yf
    _real.update(download=yf.download, ticker=yf.Ticker, request=requests.sessions.Session.request,
                 urlopen=urllib.request.urlopen, sleep=time.sleep)
    yf.download, yf.Ticker = download, _make_ticker(yf.Ticker)
    requests.sessions.Session.request = _request
    urllib.request.urlopen = _urlopen
    time.sleep = _sleep
    try:
        import feedparser
        parse = feedparser.parse

        def shared_parse(src, *a, **kw):
            if isinstance(src, str) and src.startswith("http") and _ttl(src):
                try:
                    src = requests.get(src, timeout=20, headers={"User-Agent": "Mozilla/5.0"}).content
                except requests.RequestException:
                    pass
            return parse(src, *a, **kw)
        feedparser.parse = shared_parse
    except ImportError:
        pass


def tidy():
    """Drop what nobody has asked for lately."""
    now = time.time()
    for (t,) in _sql("SELECT t FROM bars WHERE used < ?", (now - 30 * 86400,)):
        _file(t).unlink(missing_ok=True)
    _sql("DELETE FROM bars WHERE used < ?", (now - 30 * 86400,))
    _sql("DELETE FROM kv WHERE (kind='obj' AND ts < ?) OR (key LIKE 'https://news.%' AND ts < ?) OR ts < ?",
         (now - 2 * 86400, now - 86400, now - 21 * 86400))
    with _lock:
        c = _db()
        c.execute("VACUUM")
        c.close()
