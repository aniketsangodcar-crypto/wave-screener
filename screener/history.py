"""Per-stock history for the stock page: 5 years of daily candles, dividends, splits and recent news.

    python -m screener.history OUT_DIR

writes OUT_DIR/h/<SYMBOL>.json for every Nifty 500 stock (plus anything the paper books hold) and
OUT_DIR/h/_index.json. The workflow force-pushes OUT_DIR to the orphan `history` branch, so the files
are served from raw.githubusercontent.com without growing the main branch's history every day.

Prices are split-adjusted but NOT dividend-adjusted, so they match what the exchange showed on the day;
dividends and splits are listed separately and drawn as markers on the chart.
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import config as C
from . import data
from .news import headlines

SPECIAL = {  # headline keyword -> tag shown on the stock page
    "bonus": "Bonus", "split": "Split", "dividend": "Dividend", "buyback": "Buyback", "buy-back": "Buyback",
    "results": "Results", "q1": "Results", "q2": "Results", "q3": "Results", "q4": "Results", "profit": "Results",
    "merger": "M&A", "acquisition": "M&A", "acquire": "M&A", "demerger": "Demerger", "rights issue": "Rights issue",
    "order": "Order win", "contract": "Order win", "block deal": "Block deal", "bulk deal": "Block deal",
    "stake": "Stake change", "pledge": "Pledge", "sebi": "Regulator", "raid": "Regulator", "probe": "Regulator",
    "resign": "Management", "ceo": "Management", "md ": "Management", "downgrade": "Rating", "upgrade": "Rating",
    "fundrais": "Fund raise", "qip": "Fund raise", "ipo": "Fund raise", "default": "Credit", "insolvency": "Credit",
}


def tag(title):
    t = title.lower()
    return next((v for k, v in SPECIAL.items() if k in t), None)


def _days(ts):
    """Calendar day number (days since 1970-01-01) of the bar's own date, whatever its time zone."""
    return (ts.date() - datetime(1970, 1, 1).date()).days


def _prices_5y(symbols):
    import yfinance as yf
    out = {}
    tickers = [f"{s}.NS" for s in symbols]
    for i in range(0, len(tickers), 80):
        chunk = tickers[i:i + 80]
        raw = None
        for attempt in range(3):
            try:
                raw = yf.download(chunk, period="5y", interval="1d", group_by="ticker", auto_adjust=False,
                                  actions=True, threads=True, progress=False)
                break
            except Exception as e:  # noqa: BLE001
                print(f"[history] chunk {i} attempt {attempt + 1}: {e}")
                time.sleep(5)
        if raw is None:
            continue
        for t in chunk:
            try:
                df = raw[t].dropna(subset=["Close"])
            except KeyError:
                continue
            if len(df):
                out[t[:-3]] = df
    print(f"[history] prices for {len(out)} of {len(symbols)}")
    return out


def pack(sym, df, fund=None, news=None):
    """Compact JSON-able record for one stock."""
    r2 = lambda x: round(float(x), 2)  # noqa: E731
    d = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    for col in ("Open", "High", "Low"):
        d[col] = d[col].fillna(d["Close"])
    rec = {"s": sym, "u": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
           "t": [_days(x) for x in d.index], "o": [r2(x) for x in d["Open"]], "h": [r2(x) for x in d["High"]],
           "l": [r2(x) for x in d["Low"]], "c": [r2(x) for x in d["Close"]],
           "v": [int(x) if x == x else 0 for x in d["Volume"]], "div": [], "spl": []}
    if "Dividends" in df:
        rec["div"] = [[str(i.date()), r2(v)] for i, v in df["Dividends"].items() if v and v == v and v > 0]
    if "Stock Splits" in df:
        rec["spl"] = [[str(i.date()), round(float(v), 4)] for i, v in df["Stock Splits"].items() if v and v == v and v > 0]
    f = fund or {}
    ev = {}
    for k, name in (("exDividendDate", "ex_div"), ("earningsTimestamp", "results")):
        v = f.get(k)
        if isinstance(v, (int, float)) and v > 0:
            ev[name] = datetime.fromtimestamp(v, timezone.utc).strftime("%Y-%m-%d")
    if f.get("dividendRate"):
        ev["div_rate"] = f["dividendRate"]
    rec["ev"] = ev
    rec["news"] = news or []
    return rec


def _news(item):
    sym, name = item
    q = (name or sym).replace("Limited", "").replace("Ltd.", "").replace("Ltd", "").strip()
    rows = headlines(f'"{q}" share OR stock', days=45, limit=10)
    for x in rows:
        x["tag"] = tag(x["title"])
    rows.sort(key=lambda x: x.get("iso") or "", reverse=True)       # newest first
    time.sleep(0.4)
    return sym, rows


def build(out_dir, symbols=None, with_news=True):
    os.makedirs(os.path.join(out_dir, "h"), exist_ok=True)
    if symbols is None:
        uni = data.load_universe()
        symbols = list(uni.symbol)
        names = dict(zip(uni.symbol, uni.name)) if "name" in uni else {}
    else:
        names = {}
    for f in ("rotation_book.json", "longterm_book.json"):
        p = os.path.join(C.DATA_DIR, f)
        if os.path.exists(p):
            with open(p) as fh:
                symbols += [s for s in json.load(fh).get("pos", {}) if s not in symbols]
    funds = {}
    fp = os.path.join(C.DATA_DIR, "fundamentals.json")
    if os.path.exists(fp):
        with open(fp) as fh:
            funds = json.load(fh)
    prices = _prices_5y(symbols)
    news = {}
    if with_news:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for sym, rows in ex.map(_news, [(s, (funds.get(s) or {}).get("longName") or names.get(s)) for s in prices]):
                news[sym] = rows
    index = {}
    for sym, df in prices.items():
        rec = pack(sym, df, funds.get(sym), news.get(sym))
        with open(os.path.join(out_dir, "h", f"{sym}.json"), "w") as fh:
            json.dump(rec, fh, separators=(",", ":"))
        index[sym] = {"bars": len(rec["t"]), "div": len(rec["div"]), "spl": len(rec["spl"]),
                      "special": sum(1 for x in rec["news"] if x.get("tag"))}
    with open(os.path.join(out_dir, "h", "_index.json"), "w") as fh:
        json.dump({"updated": datetime.now(timezone.utc).isoformat(), "stocks": index}, fh, separators=(",", ":"))
    print(f"[history] wrote {len(index)} stocks to {out_dir}/h")
    return index


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "history_out")
