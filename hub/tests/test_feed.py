import importlib
import time

import numpy as np
import pandas as pd
import pytest


def bars(days, close=100.0, div=None):
    ix = pd.bdate_range(end=pd.Timestamp.now().normalize(), periods=days, name="Date")
    d = pd.DataFrame({c: close + np.arange(days) * 0.1 for c in ("Open", "High", "Low", "Close")}, index=ix)
    d["Adj Close"], d["Volume"], d["Dividends"], d["Stock Splits"] = d["Close"] * 0.9, 1000.0, 0.0, 0.0
    if div:
        d.loc[ix[-1], "Dividends"] = div
    return d


class Yahoo:
    def __init__(self):
        self.data, self.calls = {"A.NS": bars(1500), "B.NS": bars(1500, 50)}, []

    def download(self, tickers, period=None, **kw):
        self.calls.append((tuple(tickers), period))
        n = {"5d": 5, "1mo": 21}.get(period, 5000)
        f = {t: self.data[t].tail(n) for t in tickers if t in self.data}
        return pd.concat(f.values(), axis=1, keys=f.keys(), names=["Ticker", "Price"]) if f else pd.DataFrame()


@pytest.fixture
def feed(tmp_path, monkeypatch):
    monkeypatch.setenv("DESK_STORE", str(tmp_path))
    import hub.feed as m
    m = importlib.reload(m)
    y = Yahoo()
    m._real.update(download=y.download, sleep=time.sleep)
    m.y = y
    return m


def test_second_tool_reuses_the_first_download(feed):
    a = feed.download(["A.NS", "B.NS"], period="2y", group_by="ticker", auto_adjust=False)
    n = len(feed.y.calls)
    b = feed.download("A.NS", period="1y", auto_adjust=True)
    assert len(feed.y.calls) == n
    assert a["A.NS"]["Close"].iloc[-1] == feed.y.data["A.NS"]["Close"].iloc[-1]
    assert b[("Close", "A.NS")].iloc[-1] == pytest.approx(feed.y.data["A.NS"]["Adj Close"].iloc[-1])
    assert "Adj Close" not in b.columns.get_level_values(0) and "Dividends" not in b.columns.get_level_values(0)
    assert 240 < len(b) < 270 and len(a) > 500


def test_top_up_is_small_and_new_dividend_reloads_history(feed):
    feed.ensure(["A.NS", "B.NS"])
    feed.y.calls.clear()
    feed.y.data["B.NS"] = bars(1500, 50, div=2.0)
    time.sleep(0.01)
    feed.ensure(["A.NS", "B.NS"], max_age=0)
    assert feed.y.calls[0][1] == "5d"
    assert feed.y.calls[1:] == [(("B.NS",), "6y")]
    assert feed._read("B.NS")["Dividends"].iloc[-1] == 2.0


def test_restated_price_reloads_history(feed):
    feed.ensure(["A.NS"])
    feed.y.data["A.NS"] = bars(1500, 50)
    time.sleep(0.01)
    feed.ensure(["A.NS"], max_age=0)
    assert feed.y.calls[-1][1] == "6y" and feed._read("A.NS")["Close"].iloc[0] == 50


def test_unknown_ticker_is_blank_and_not_retried(feed):
    out = feed.download(["A.NS", "NOPE.NS"], period="1y", group_by="ticker")
    assert out["NOPE.NS"].dropna(how="all").empty and not out["A.NS"].dropna().empty
    n = len(feed.y.calls)
    feed.download(["NOPE.NS"], period="1y")
    assert len(feed.y.calls) == n


def test_yahoo_outage_does_not_mark_everything_dead(feed):
    feed.y.data = {}
    feed.ensure([f"S{i}.NS" for i in range(50)])
    assert feed._sql("SELECT count(*) FROM bars") == [(0,)]


def test_long_and_intraday_requests_go_to_the_source(feed):
    assert feed._covered(["A.NS"], "5m", "1d", None) is None
    assert feed._covered(["A.NS"], "1d", "10y", None) is None
    assert feed._covered(["A.NS"], "1mo", None, "2013-01-01") is None
    assert feed._covered(["A.NS"], "1d", "6y", None) is not None


def test_company_page_fetched_once_and_errors_not_kept(feed):
    import requests
    seen = []

    def real(self, method, url, **kw):
        seen.append(url)
        r = feed._response(url, b"x" * 500, "text/html; charset=utf-8")
        r.status_code = 404 if "BAD" in url else 200
        return r
    feed._real["request"] = real
    s = requests.Session()
    for sym in ("TCS", "TCS", "BAD", "BAD"):
        feed._request(s, "GET", f"https://www.screener.in/company/{sym}/")
    assert [u.split("/")[-2] for u in seen] == ["TCS", "BAD", "BAD"]
    feed._request(s, "GET", "https://api.telegram.org/botX/getUpdates")
    feed._request(s, "GET", "https://api.telegram.org/botX/getUpdates")
    assert len(seen) == 5


def test_own_site_is_read_from_disk_and_cannot_escape_docs(feed):
    assert feed._local(feed.SITE + "data.json?v=1") == (feed.ROOT / "docs/data.json").read_bytes()
    assert feed._local(feed.SITE + "../README.md") is None
    assert feed._local("https://example.com/data.json") is None


def test_info_price_moves_with_the_store(feed):
    feed.ensure(["A.NS"])
    last = feed._read("A.NS")["Close"].iloc[-1]
    out = feed._reprice({"currentPrice": last / 1.1, "marketCap": 100.0, "beta": 1.2}, "A.NS")
    assert out["currentPrice"] == pytest.approx(last) and out["marketCap"] == pytest.approx(110) and out["beta"] == 1.2


def test_unreachable_exchange_list_uses_last_good_copy(feed, monkeypatch):
    import requests
    url, up = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", [True]

    def real(self, method, u, **kw):
        if up[0] is None:
            raise requests.ConnectionError("down")
        r = feed._response(u, b"SYMBOL,NAME" * 50)
        r.status_code = 200 if up[0] else 503
        return r
    feed._real["request"] = real
    s = requests.Session()
    assert feed._request(s, "GET", url).ok
    feed._sql("UPDATE kv SET ts = ts - 100000")                       # the copy is now a day old
    for state in (False, None):
        up[0] = state
        r = feed._request(s, "GET", url)
        assert r.status_code == 200 and r.content.startswith(b"SYMBOL")
    assert feed._request.__globals__["_last_good"]("https://www.screener.in/company/X/", 156 * 3600) is None
