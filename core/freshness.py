"""Is the price data from the latest trading session? If not, try to fill the gap from NSE's own bhavcopy,
and say plainly when it is still stale. Stale data blocks BUY signals (defect 1, 19 Dec 2026)."""
import io
import zipfile
from datetime import date, datetime

import pandas as pd

from core import calendar as cal

FRESH_SHARE = 0.90       # >= 90% of stocks on the expected session = fresh
PARTIAL_SHARE = 0.50     # 50-90% = partial (some stocks lag); below = stale
BHAV_URL = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
BHAV_SERIES = ("EQ", "BE", "BZ")


def last_bar(df):
    return df.index[-1].date() if df is not None and len(df) else None


def check(prices, now=None, hol=None):
    """Compare every symbol's last candle with the session the exchange calendar says should exist."""
    hol = cal.holidays() if hol is None else hol
    now = now or datetime.now(cal.IST)
    exp = cal.expected_session(now, hol)
    lasts = {s: last_bar(df) for s, df in prices.items()}
    have = {s: d for s, d in lasts.items() if d is not None}
    on_time = [s for s, d in have.items() if d >= exp]
    share = len(on_time) / len(have) if have else 0.0
    status = "fresh" if share >= FRESH_SHARE else "partial" if share >= PARTIAL_SHARE else "stale"
    latest = max(have.values()) if have else None
    behind = {s: cal.sessions_between(d, exp, hol) for s, d in have.items() if d < exp}
    msg = {"fresh": f"Prices are from the {exp:%d %b} session.",
           "partial": f"Only {share:.0%} of stocks have the {exp:%d %b} candle; the rest are marked stale.",
           "stale": f"Prices are stale: the {exp:%d %b} session is missing for {1 - share:.0%} of stocks "
                    f"(latest common candle {_mode(have):%d %b}). BUY signals are blocked until fresh."}[status] \
        if have else "No price data received."
    return {"expected_session": str(exp), "latest_seen": str(latest) if latest else None,
            "status": status if have else "stale", "share_fresh": round(share, 3), "behind": behind,
            "missing": sorted(s for s, d in lasts.items() if d is None),
            "block_buy": status != "fresh" or not have,
            "calendar_known": cal.calendar_known(exp, hol), "checked_at": now.strftime("%Y-%m-%d %H:%M IST"),
            "message": msg}


def _mode(have):
    return pd.Series(list(have.values())).mode().iloc[0]


def parse_bhavcopy(raw_csv):
    """NSE CM bhavcopy (UDiFF format) -> DataFrame indexed by symbol with Open/High/Low/Close/Volume."""
    df = pd.read_csv(io.BytesIO(raw_csv) if isinstance(raw_csv, bytes) else io.StringIO(raw_csv))
    df = df[df["SctySrs"].isin(BHAV_SERIES)]
    out = pd.DataFrame({"Open": df["OpnPric"].values, "High": df["HghPric"].values, "Low": df["LwPric"].values,
                        "Close": df["ClsPric"].values, "Volume": df["TtlTradgVol"].values},
                       index=df["TckrSymb"].astype(str).str.strip().values)
    return out[~out.index.duplicated()]


def fetch_bhavcopy(d: date, session=None):
    """Download one day's bhavcopy; None if NSE has not published it or blocks the request."""
    import requests
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36")
    try:
        r = s.get(BHAV_URL.format(d=d), timeout=30)
    except Exception:  # noqa: BLE001
        return None
    if not r.ok or not r.content.startswith(b"PK"):
        return None
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        return parse_bhavcopy(z.read(z.namelist()[0]))


def patch_from_bhavcopy(prices, bhav, session_date):
    """Append the missing session's candle from NSE's bhavcopy to every symbol one session behind.
    Only fills the exact session (never older gaps) and only where NSE has a full OHLC row.
    The newest day of an adjusted series equals the traded price, so no adjustment is needed."""
    if bhav is None or not len(bhav):
        return []
    ts = pd.Timestamp(session_date)
    patched = []
    for s, df in prices.items():
        if df is None or not len(df) or s not in bhav.index or df.index[-1] >= ts:
            continue
        row = bhav.loc[s]
        if row[["Open", "High", "Low", "Close"]].isna().any() or row["Close"] <= 0:
            continue
        idx = ts.tz_localize(df.index.tz) if df.index.tz is not None else ts
        add = pd.DataFrame([row[["Open", "High", "Low", "Close", "Volume"]].astype(float).values],
                           columns=["Open", "High", "Low", "Close", "Volume"], index=[idx])
        prices[s] = pd.concat([df[["Open", "High", "Low", "Close", "Volume"]], add])
        patched.append(s)
    return patched


def cross_check(prices, bhav, session_date, tol=0.02):
    """Symbols whose closing price differs from NSE's by more than tol on the same session."""
    out = {}
    if bhav is None:
        return out
    ts = pd.Timestamp(session_date)
    for s, df in prices.items():
        if df is None or not len(df) or s not in bhav.index:
            continue
        hit = df[df.index.normalize().tz_localize(None) == ts] if df.index.tz is not None else df[df.index.normalize() == ts]
        if not len(hit):
            continue
        y, n = float(hit["Close"].iloc[-1]), float(bhav.loc[s, "Close"])
        if n > 0 and abs(y / n - 1) > tol:
            out[s] = {"yahoo": round(y, 2), "nse": round(n, 2), "diff_pct": round((y / n - 1) * 100, 2)}
    return out
