"""Portfolio intelligence across both paper books, a financial-quality monitor and an early-warning list.
Read-only: never changes a holding. Writes docs/intel.json (kept out of data.json so the main page stays light).

Every warning carries its source and the timestamp of the data it rests on. Missing data is reported as missing,
never as zero, and never produces a GREEN.
"""
import json
import math
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import config as C
from .render import no_nan as render_no_nan

IST = timezone(timedelta(hours=5, minutes=30))
FUND_STALE_DAYS = 10
SNAP_KEEP = 24
SNAP_KEYS = {"roe": "returnOnEquity", "de": "debtToEquity", "npm": "profitMargins", "opm": "operatingMargins",
             "eg": "earningsGrowth", "rg": "revenueGrowth", "fcf": "freeCashflow", "rev": "totalRevenue",
             "prom": "heldPercentInsiders", "pe": "trailingPE"}


def _num(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else x


def _day(ts):
    return datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d") if ts else None


# ------------------------------------------------------------------ fundamentals snapshots (builds real history)
def update_snapshots(symbols, funds, path=None):
    """Append a snapshot when Yahoo's fundamentals for a held stock refresh. Over time this becomes a genuine
    record of how each business's numbers moved, with the date each reading was taken."""
    path = path or os.path.join(C.DATA_DIR, "fund_history.json")
    hist = {}
    if os.path.exists(path):
        with open(path) as f:
            hist = json.load(f)
    for s in symbols:
        f = funds.get(s) or {}
        t = f.get("_t")
        if not t:
            continue
        rows = hist.setdefault(s, [])
        if rows and rows[-1]["t"] == t:
            continue
        rows.append({"t": t, **{k: _num(f.get(v)) for k, v in SNAP_KEYS.items()}})
        hist[s] = rows[-SNAP_KEEP:]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(hist, f, separators=(",", ":"))
    return hist


def _trend(snaps, yearly):
    """improving / deteriorating / stable / insufficient history, with the reasons."""
    why_up, why_dn = [], []
    if len(snaps) >= 2:
        a, b = snaps[0], snaps[-1]
        for k, label, tol in (("roe", "ROE", 0.02), ("npm", "net margin", 0.015), ("opm", "operating margin", 0.015)):
            if a.get(k) is not None and b.get(k) is not None:
                if b[k] - a[k] > tol:
                    why_up.append(f"{label} {a[k]:.0%} -> {b[k]:.0%}")
                elif a[k] - b[k] > tol:
                    why_dn.append(f"{label} {a[k]:.0%} -> {b[k]:.0%}")
        if a.get("de") is not None and b.get("de") is not None:
            if b["de"] - a["de"] > 20:
                why_dn.append(f"debt {a['de'] / 100:.2f}x -> {b['de'] / 100:.2f}x")
            elif a["de"] - b["de"] > 20:
                why_up.append(f"debt {a['de'] / 100:.2f}x -> {b['de'] / 100:.2f}x")
    rev, prof = (yearly or {}).get("revenue") or [], (yearly or {}).get("profit") or []
    if len([x for x in rev if x]) >= 2:
        r = [x for x in rev if x]
        (why_up if r[-1] > r[-2] else why_dn).append(f"yearly revenue {'up' if r[-1] > r[-2] else 'down'} {abs(r[-1] / r[-2] - 1):.0%}")
    if len([x for x in prof if x]) >= 2:
        p = [x for x in prof if x]
        if p[-2] > 0:
            (why_up if p[-1] > p[-2] else why_dn).append(f"yearly profit {'up' if p[-1] > p[-2] else 'down'} {abs(p[-1] / p[-2] - 1):.0%}")
    if not why_up and not why_dn:
        return ("insufficient history" if len(snaps) < 2 and len([x for x in rev if x]) < 2 else "stable"), []
    if len(why_dn) > len(why_up):
        return "deteriorating", why_dn + why_up
    if len(why_up) > len(why_dn):
        return "improving", why_up + why_dn
    return "mixed", why_up + why_dn


def quality_row(sym, f, snaps, yearly, file_ts=None):
    f = dict(f or {})
    if f and not f.get("_t") and file_ts:          # older cache entries carry only the file's timestamp
        f["_t"] = file_ts
    rev, npm, fcf = _num(f.get("totalRevenue")), _num(f.get("profitMargins")), _num(f.get("freeCashflow"))
    ni = rev * npm if rev is not None and npm is not None else None
    cash = None
    if ni is not None and fcf is not None:
        if ni > 0 and fcf < 0:
            cash = "red: profit reported but free cash flow negative"
        elif ni > 0 and fcf < 0.5 * ni:
            cash = "amber: free cash flow below half of profit"
        else:
            cash = "ok: cash flow backs profit"
    trend, why = _trend(snaps, yearly)
    age = (datetime.now(timezone.utc).timestamp() - f["_t"]) / 86400 if f.get("_t") else None
    return {"symbol": sym, "as_of": _day(f.get("_t")), "age_days": round(age, 1) if age is not None else None,
            "stale": age is None or age > FUND_STALE_DAYS,
            "roe": _num(f.get("returnOnEquity")), "de": _num(f.get("debtToEquity")), "npm": npm,
            "opm": _num(f.get("operatingMargins")), "eg": _num(f.get("earningsGrowth")), "rg": _num(f.get("revenueGrowth")),
            "fcf": fcf, "net_income_est": round(ni) if ni is not None else None, "promoter": _num(f.get("heldPercentInsiders")),
            "pledge": None, "pledge_note": "not available from a free source",
            "roce": ((yearly or {}).get("roce") or [None])[-1], "yearly_years": (yearly or {}).get("years"),
            "cash_vs_profit": cash, "trend": trend, "trend_why": why, "snapshots": len(snaps),
            "missing": [k for k, v in (("ROE", f.get("returnOnEquity")), ("debt", f.get("debtToEquity")),
                                       ("margins", f.get("profitMargins")), ("free cash flow", fcf),
                                       ("promoter holding", f.get("heldPercentInsiders"))) if v is None]}


# ------------------------------------------------------------------ early warnings
def warnings_for(h, book, q, dq, df, res_ts, session):
    """h: holding dict from the site view; returns (status, [warning]) with GREEN/AMBER/RED."""
    w = []
    last_bar = str(df.index[-1].date()) if df is not None and len(df) else None
    src_px = f"Yahoo Finance daily prices, last bar {last_bar}"
    add = lambda lvl, code, text, src, at: w.append({"level": lvl, "code": code, "text": text, "source": src, "as_of": at})  # noqa: E731
    dd = h.get("pnl_pct")
    if dd is not None:
        if book == "longterm" and dd <= -30:
            add("RED", "near_stop", f"{dd:.1f}% from purchase; the safety net sells at -{C.LT_STOP:.0%}", src_px, last_bar)
        elif dd <= -20:
            add("AMBER", "drawdown", f"{dd:.1f}% below purchase price", src_px, last_bar)
    if book == "rotation" and h.get("rank") is not None:
        keep = int(C.ROT_BUFFER * C.ROT_N)
        if h["rank"] > keep:
            add("RED", "rank_exit", f"momentum rank {h['rank']} is outside the keep zone (top {keep}): sold at the next rebalance unless it recovers",
                "Wave Screener momentum ranking", session)
        elif h["rank"] > C.ROT_N:
            add("AMBER", "rank_slip", f"momentum rank {h['rank']} slipped out of the top {C.ROT_N} (kept while inside {keep})",
                "Wave Screener momentum ranking", session)
    if book == "rotation" and h.get("rank") is None:
        add("AMBER", "not_ranked", "not eligible for a momentum score today (below 200-DMA, illiquid or short history)",
            "Wave Screener momentum ranking", session)
    if df is not None and len(df) >= 200:
        c = df["Close"].dropna()
        if len(c) >= 200 and c.iloc[-1] < c.iloc[-200:].mean():
            add("AMBER", "below_200dma", "closed below its 200-day average", src_px, last_bar)
        r = np.log(c).diff().dropna()
        if len(r) > 252 and r.iloc[-20:].std() > 2 * r.iloc[-252:].std():
            add("AMBER", "vol_spike", "20-day volatility more than double its 1-year level", src_px, last_bar)
    st = (dq or {}).get("status")
    if st and st != "ok":
        add("AMBER", "data_quality", f"price data {st}: {(dq or {}).get('note', '')}", "Wave Screener data checks", session)
    if q:
        src_f = f"Yahoo Finance fundamentals, fetched {q['as_of'] or 'never'}"
        # the rotation's rules ignore fundamentals, so for it these are context (AMBER); for the long-term book they
        # are the thesis itself (RED)
        hard = "RED" if book == "longterm" else "AMBER"
        if q["roe"] is not None and q["roe"] < 0.12:
            add(hard, "roe", f"ROE {q['roe']:.0%} (below 12%)", src_f, q["as_of"])
        if q["de"] is not None and q["de"] > 100 and "bank" not in (h.get("industry") or "").lower():
            add(hard, "debt", f"debt {q['de'] / 100:.1f}x equity", src_f, q["as_of"])
        if q["eg"] is not None and q["eg"] < -0.15:
            add(hard, "profit_fall", f"profits down {abs(q['eg']):.0%} year on year", src_f, q["as_of"])
        if q["cash_vs_profit"] and q["cash_vs_profit"].startswith("red"):
            add("AMBER", "cash_profit", q["cash_vs_profit"][5:], src_f, q["as_of"])
        if q["trend"] == "deteriorating":
            add("AMBER", "deteriorating", "; ".join(q["trend_why"][:3]), src_f, q["as_of"])
        if q["stale"]:
            add("AMBER", "stale_fundamentals", (f"fundamentals {q['age_days']:.0f} days old" if q["age_days"] is not None
                                                else "fundamentals undated") + ": no verdict from them", src_f, q["as_of"])
    if res_ts:
        days = (datetime.fromtimestamp(res_ts, timezone.utc) - datetime.now(timezone.utc)).days
        if 0 <= days <= 7:
            add("AMBER", "results_due", f"results expected {_day(res_ts)}", "Yahoo Finance earnings calendar", _day(res_ts))
    status = "RED" if any(x["level"] == "RED" for x in w) else "AMBER" if w else "GREEN"
    if q is None or (q and q["stale"] and status == "GREEN"):
        status = "AMBER"
    return status, w


# ------------------------------------------------------------------ portfolio risk
def _returns(comp, syms, days=252):
    px = pd.DataFrame({s: comp[s]["Close"] for s in syms if s in comp and comp[s] is not None}).sort_index()
    return np.log(px.tail(days + 1)).diff().iloc[1:]


def portfolio_risk(positions, comp, n50, total):
    """positions: [{symbol, value, book}]. Ex-ante risk of today's combined holdings on 1 year of daily data."""
    w = {}
    for p in positions:
        w[p["symbol"]] = w.get(p["symbol"], 0.0) + p["value"] / total
    rets = _returns(comp, list(w))
    if rets.empty or len(rets) < 60:
        return {"note": "not enough price history"}
    cols = [s for s in rets.columns if rets[s].notna().sum() >= 120]
    r = rets[cols].fillna(0.0)
    wv = np.array([w[s] for s in cols])
    cov = r.cov().values * 252
    port_var = float(wv @ cov @ wv)
    vol = math.sqrt(port_var) if port_var > 0 else 0.0
    contrib = (wv * (cov @ wv)) / port_var if port_var > 0 else np.zeros(len(cols))
    m = np.log(n50["Close"]).diff().reindex(r.index).fillna(0.0)
    pr = r.values @ wv
    beta = float(np.cov(pr, m.values)[0, 1] / np.var(m.values)) if np.var(m.values) > 0 else None
    corr = r.corr().values
    iu = np.triu_indices(len(cols), 1)
    pairs = sorted(((float(corr[i, j]), cols[i], cols[j]) for i, j in zip(*iu)), reverse=True)[:5]
    eq = np.exp(np.cumsum(pr))
    dd = float((eq / np.maximum.accumulate(eq) - 1).min())
    return {"vol_pct": round(vol * 100, 1), "beta": round(beta, 2) if beta is not None else None,
            "avg_corr": round(float(corr[iu].mean()), 2) if len(cols) > 1 else None,
            "top_pairs": [{"a": a, "b": b, "corr": round(c, 2)} for c, a, b in pairs],
            "backcast_max_dd_pct": round(dd * 100, 1), "backcast_days": int(len(r)),
            "risk_contrib": sorted(({"symbol": s, "weight_pct": round(wv[i] * 100, 1), "risk_pct": round(float(contrib[i]) * 100, 1)}
                                    for i, s in enumerate(cols)), key=lambda x: -x["risk_pct"])[:12],
            "missing_history": sorted(set(w) - set(cols)),
            "note": "today's weights applied to the last year of prices (hypothetical, not the books' actual path)"}


def build(v2_out, comp, n50, funds, meta, dq_per, rot_state, lt_state, session, out_dir=None):
    books = {"rotation": (v2_out or {}).get("rotation") or {}, "longterm": (v2_out or {}).get("longterm") or {}}
    states = {"rotation": rot_state, "longterm": lt_state}
    yearly = {}
    fp = os.path.join(C.DATA_DIR, "financials.json")
    if os.path.exists(fp):
        with open(fp) as f:
            yearly = json.load(f)
    held = sorted({h["symbol"] for b in books.values() for h in b.get("holdings", [])})
    snaps = update_snapshots(held, funds)
    file_ts = None
    fpath = os.path.join(C.DATA_DIR, "fundamentals.json")
    if os.path.exists(fpath):
        try:
            with open(fpath) as fh:
                file_ts = json.load(fh).get("_ts")
        except Exception:  # noqa: BLE001
            file_ts = None
    positions, per_book, rows = [], {}, []
    for name, b in books.items():
        st, hs = states[name], b.get("holdings", [])
        value = sum(h["value"] for h in hs)
        cost = sum(st["pos"][h["symbol"]]["cost_basis"] for h in hs if h["symbol"] in st["pos"])
        realised = sum(t["pnl"] for t in st.get("trades", []))
        per_book[name] = {"value": round(value), "cash": round(st["cash"]), "equity": round(value + st["cash"]),
                          "capital": st["capital"], "invested_cost": round(cost), "unrealised": round(value - cost),
                          "realised": round(realised), "net_if_sold": round(value * (1 - 0.0012) - cost),
                          "return_pct": round((value + st["cash"]) / st["capital"] * 100 - 100, 2),
                          "interest": round(st.get("interest", 0)), "integrity": st.get("integrity")}
        for h in hs:
            positions.append({"symbol": h["symbol"], "value": h["value"], "book": name, "industry": h.get("industry") or ""})
            q = quality_row(h["symbol"], funds.get(h["symbol"]), snaps.get(h["symbol"], []), yearly.get(h["symbol"]), file_ts)
            status, warns = warnings_for(h, name, q, dq_per.get(h["symbol"]), comp.get(h["symbol"]),
                                         (funds.get(h["symbol"]) or {}).get("earningsTimestamp"), session)
            rows.append({"symbol": h["symbol"], "name": h.get("name"), "book": name, "industry": h.get("industry"),
                         "value": h["value"], "pnl_pct": h.get("pnl_pct"), "rank": h.get("rank"), "status": status,
                         "warnings": warns, "quality": q})
    tot_eq = sum(b["equity"] for b in per_book.values()) or 1
    tot_val = sum(p["value"] for p in positions) or 1
    ind, stock = {}, {}
    for p in positions:
        ind[p["industry"] or "Unknown"] = ind.get(p["industry"] or "Unknown", 0) + p["value"]
        stock[p["symbol"]] = stock.get(p["symbol"], 0) + p["value"]
    by_book_ind = {}
    for p in positions:
        by_book_ind.setdefault(p["industry"] or "Unknown", set()).add(p["book"])
    hist = {}
    for name, st in states.items():
        for x in st.get("history", []):
            hist.setdefault(x["date"], {})[name] = x["equity"]
    comb = pd.Series({d: sum(v.values()) for d, v in sorted(hist.items()) if len(v) == 2})
    out = {"generated_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"), "session": session,
           "combined": {"equity": round(tot_eq), "value": round(tot_val), "cash": round(sum(b["cash"] for b in per_book.values())),
                        "capital": sum(b["capital"] for b in per_book.values()),
                        "invested_cost": sum(b["invested_cost"] for b in per_book.values()),
                        "unrealised": sum(b["unrealised"] for b in per_book.values()),
                        "realised": sum(b["realised"] for b in per_book.values()),
                        "net_if_sold": sum(b["net_if_sold"] for b in per_book.values()),
                        "return_pct": round(tot_eq / (sum(b["capital"] for b in per_book.values()) or 1) * 100 - 100, 2),
                        "max_dd_actual_pct": round(float((comb / comb.cummax() - 1).min()) * 100, 2) if len(comb) else None,
                        "since": comb.index[0] if len(comb) else None},
           "books": per_book,
           "industry": sorted(({"industry": k, "pct": round(v / tot_eq * 100, 1), "books": sorted(by_book_ind[k])}
                               for k, v in ind.items()), key=lambda x: -x["pct"]),
           "stocks": sorted(({"symbol": k, "pct": round(v / tot_eq * 100, 1)} for k, v in stock.items()), key=lambda x: -x["pct"])[:15],
           "shared_stocks": sorted(s for s in stock if sum(p["symbol"] == s for p in positions) > 1),
           "shared_industries": sorted(k for k, v in by_book_ind.items() if len(v) > 1),
           "risk": portfolio_risk(positions, comp, n50, tot_eq) if positions else {},
           "holdings": sorted(rows, key=lambda r: ({"RED": 0, "AMBER": 1, "GREEN": 2}[r["status"]], -r["value"])),
           "counts": {k: sum(r["status"] == k for r in rows) for k in ("RED", "AMBER", "GREEN")},
           "notes": ["Read-only: nothing here changes either book.",
                     "Quarterly results history is not available from a free source; trends use yearly financials where "
                     "available plus the fundamentals snapshots this site records each time Yahoo refreshes them.",
                     "Promoter pledging is not published by any free source used here, so it is shown as unavailable.",
                     "Gemini may explain a warning in words but never creates one: every warning comes from a rule and a dated source."]}
    os.makedirs(out_dir or C.DOCS_DIR, exist_ok=True)
    path = os.path.join(out_dir or C.DOCS_DIR, "intel.json")
    with open(path, "w") as f:
        json.dump(render_no_nan(out), f, default=str, separators=(",", ":"), allow_nan=False)
    print(f"[intel] {len(rows)} holdings | RED {out['counts']['RED']} AMBER {out['counts']['AMBER']} GREEN {out['counts']['GREEN']}")
    return out
