"""Strategy Lab: runs the production rotation (CONTROL) and its variants, walk-forward tests and regime splits,
and writes docs/lab.json for the Strategy Lab tab. Production books are never read or written here.

python -m research.lab                         # full grid (about 10 years of Yahoo data)
python -m research.lab --exp '{"n": 15, "rebalance": "Q"}' --name "15 stocks quarterly"
    -> docs/lab/exp_<id>.json, listed in docs/lab/index.json (reproducible: params + data cutoff + code version)
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screener import config as C  # noqa: E402
from screener import rotation as R  # noqa: E402
from research import engine as E, metrics as M  # noqa: E402
from screener.render import no_nan  # noqa: E402

VARIANTS = [
    ("Lookback", "3-month momentum", {"lookbacks": [3]}),
    ("Lookback", "6-month momentum", {"lookbacks": [6]}),
    ("Lookback", "9-month momentum", {"lookbacks": [9]}),
    ("Lookback", "12-month momentum", {"lookbacks": [12]}),
    ("Lookback", "3 + 6 + 12 months", {"lookbacks": [3, 6, 12]}),
    ("Score", "Raw returns (no volatility adjustment)", {"vol_adjust": False}),
    ("Score", "Skip the latest month (12-1 style)", {"skip_month": True}),
    ("Score", "Relative strength vs Nifty 500", {"rs_bench": "n500"}),
    ("Trend", "No 200-DMA filter", {"trend": "none"}),
    ("Trend", "Close > 50-DMA > 200-DMA", {"trend": "stack"}),
    ("Holdings", "Top 10", {"n": 10}),
    ("Holdings", "Top 15", {"n": 15}),
    ("Holdings", "Top 30", {"n": 30}),
    ("Retention", "Keep while rank <= 30", {"retain": 30}),
    ("Rebalance", "Quarterly rebalance", {"rebalance": "Q"}),
    ("Liquidity", "Turnover >= Rs 2 cr", {"min_turnover": 2}),
    ("Liquidity", "Turnover >= Rs 25 cr", {"min_turnover": 25}),
    ("Regime", "No regime filter", {"regime": "none"}),
    ("Regime", "Regime on Nifty 500", {"regime": "n500"}),
    ("Regime", "Bear: go fully to cash", {"bear_invest": 0.0}),
    ("Weighting", "Inverse-volatility weights", {"weighting": "invvol"}),
    ("Stress", "Costs: +0.3% slippage per side", {"extra_slip": 0.003}),
]
CAVEATS = [
    "Survivor universe: only stocks listed today are tested. Delisted and merged companies are missing, which flatters every "
    "variant equally. 'Bias-stressed CAGR' removes the best 5% of trades and assumes 2% of holdings a year exit at -50%.",
    "Benchmarks: Nifty 50 and Nifty 500 are price indices; '+TR' adds 1.3%/yr as a dividend proxy because the strategy's "
    "prices are dividend-adjusted. Momentum 30 uses the first free source that responded.",
    "Fills at the next open after the signal, 0.1% slippage, full Indian delivery costs, tax paid each April, idle cash "
    "at 6.5%: the same accounting as the live book.",
    "Walk-forward: each year the variant with the best Sharpe over the previous 3 years is traded for the next 12 months. "
    "Only that out-of-sample result says whether choosing variants adds value.",
    "Quality/value screens use today's fundamentals only. They cannot be backtested on free data and are never shown "
    "with historical returns.",
]


def _git():
    return os.getenv("GITHUB_SHA", "")[:7] or "local"


def _exp_id(params, cutoff):
    return hashlib.sha1(json.dumps({"p": params, "c": cutoff}, sort_keys=True).encode()).hexdigest()[:10]


def load(period="11y"):
    from screener import data
    uni = data.load_universe()
    prices = data.load_prices(list(uni["symbol"]), period=period)
    n50, n500 = prices.pop(C.INDEX_TICKER, None), prices.pop(C.NIFTY500_TICKER, None)
    m30t, m30 = data.load_benchmark(C.MOM30_TICKERS, period=period)
    ind = dict(zip(uni["symbol"], uni["industry"]))
    funds = {}
    try:
        funds = data.load_fundamentals([], force=False)
        from core import validate                  # defect 3: the quality screen sees the same cleaned figures
        funds, _ = validate.clean_all(funds, industry_of=ind)
    except Exception:  # noqa: BLE001
        pass
    return prices, n50, n500, (m30t, m30), ind, funds


def _bench_curves(index, start, n50, n500, m30):
    yrs = lambda ix: np.array([(d - ix[0]).days / 365.25 for d in ix])  # noqa: E731
    out = {}
    for key, df, tr in (("nifty50_tr", n50, True), ("nifty500_tr", n500, True), ("mom30", m30, False)):
        if df is None or not len(df):
            continue
        s = df["Close"].reindex(index).ffill().loc[start:].dropna()
        if len(s) < 60:
            continue
        if tr:
            s = s * np.exp(M.TR_PROXY * yrs(s.index))
        out[key] = s
    return out


def run_variant(panels, n50, n500, params, start):
    res = E.simulate(panels, n50, params, start=start, n500=n500)
    e = res["equity"]
    return res, {**M.curve_stats(e["equity"]), **M.trade_stats(res["trades"], res["ledger"], e),
                 "bias_stressed_cagr": M.survivorship_stress(res, res["params"]["n"])}


def walk_forward(curves, train_years=3):
    """curves: {name: equity Series}. Pick the best trailing-3y Sharpe each year, hold it 12 months."""
    rets = pd.DataFrame({k: v.pct_change() for k, v in curves.items()}).dropna(how="all")
    if rets.empty:
        return None
    first = rets.index[0] + pd.DateOffset(years=train_years)
    years = pd.date_range(first, rets.index[-1], freq="12MS")
    oos, picks = [], []
    for a in years:
        b = a + pd.DateOffset(years=1)
        tr = rets.loc[a - pd.DateOffset(years=train_years):a - pd.Timedelta(days=1)]
        sh = (tr.mean() / tr.std()).dropna()
        if sh.empty:
            continue
        best = sh.idxmax()
        seg = rets.loc[a:b - pd.Timedelta(days=1), best].dropna()
        if seg.empty:
            continue
        oos.append(seg)
        picks.append({"from": str(seg.index[0].date()), "to": str(seg.index[-1].date()), "picked": best,
                      "oos_return": round(float((1 + seg).prod() - 1) * 100, 1),
                      "control_return": round(float((1 + rets.loc[seg.index, "CONTROL"].fillna(0)).prod() - 1) * 100, 1)})
    if not oos:
        return None
    s = pd.concat(oos)
    eq = (1 + s).cumprod()
    ctrl = (1 + rets.loc[s.index, "CONTROL"].fillna(0)).cumprod()
    return {"train_years": train_years, "windows": picks, "oos": M.curve_stats(eq), "control_same_period": M.curve_stats(ctrl),
            "control_picked": sum(p["picked"] == "CONTROL" for p in picks), "n_windows": len(picks),
            "verdict": ("Choosing variants by recent results BEAT simply running the control out-of-sample"
                        if (M.curve_stats(eq).get("cagr") or 0) > (M.curve_stats(ctrl).get("cagr") or 0)
                        else "Choosing variants by recent results did NOT beat the control out-of-sample: keep the rules")}


# ------------------------------------------------------------- current quality/value screen (no backtest possible)
def _kind(f, industry):
    name = f"{f.get('longName') or ''} {f.get('industry') or ''} {industry or ''}".lower()
    if "bank" in name and "financial" in (industry or "").lower() + name:
        return "Bank"
    if any(w in name for w in ("finance", "financial services", "nbfc", "credit", "capital markets", "insurance")):
        return "NBFC / financial"
    if any(w in name for w in ("information technology", "software", "it services", "it - ")):
        return "IT"
    if any(w in name for w in ("capital goods", "automobile", "auto ", "chemical", "industrial", "machinery",
                               "electrical", "construction materials", "textile", "metal fabrication", "manufactur")):
        return "Manufacturing"
    return "Other"


RULES = {   # (metric, test, label); a missing metric never passes
    "Bank": [("returnOnEquity", lambda v: v >= 0.14, "ROE >= 14%"), ("priceToBook", lambda v: v <= 3, "P/B <= 3"),
             ("earningsGrowth", lambda v: v >= 0.10, "profit growth >= 10%")],
    "NBFC / financial": [("returnOnEquity", lambda v: v >= 0.15, "ROE >= 15%"), ("priceToBook", lambda v: v <= 4, "P/B <= 4"),
                         ("earningsGrowth", lambda v: v >= 0.12, "profit growth >= 12%")],
    "IT": [("returnOnEquity", lambda v: v >= 0.20, "ROE >= 20%"), ("operatingMargins", lambda v: v >= 0.15, "op. margin >= 15%"),
           ("debtToEquity", lambda v: v <= 20, "debt <= 0.2x")],
    "Manufacturing": [("returnOnEquity", lambda v: v >= 0.15, "ROE >= 15%"), ("debtToEquity", lambda v: v <= 50, "debt <= 0.5x"),
                      ("freeCashflow", lambda v: v > 0, "free cash flow > 0"), ("profitMargins", lambda v: v >= 0.08, "net margin >= 8%")],
    "Other": [("returnOnEquity", lambda v: v >= 0.15, "ROE >= 15%"), ("debtToEquity", lambda v: v <= 80, "debt <= 0.8x"),
              ("profitMargins", lambda v: v >= 0.06, "net margin >= 6%")],
}


def quality_screen(funds, industry, mom_rank, sector_pe):
    rows = []
    for s, f in funds.items():
        if not f:
            continue
        k = _kind(f, industry.get(s))
        passed, failed, missing = [], [], []
        for key, test, label in RULES[k]:
            v = f.get(key)
            if v is None:
                missing.append(label)
            elif test(v):
                passed.append(label)
            else:
                failed.append(label)
        pe, spe = f.get("trailingPE"), sector_pe.get(industry.get(s) or "Other")
        cheap = bool(pe and spe and 0 < pe <= spe)
        if failed or missing or not cheap:
            continue
        rows.append({"symbol": s, "name": f.get("longName") or s, "kind": k, "industry": industry.get(s),
                     "pe": round(pe, 1), "sector_pe": round(spe, 1), "momentum_rank": mom_rank.get(s),
                     "rules": passed, "as_of": datetime.fromtimestamp(f["_t"], timezone.utc).strftime("%Y-%m-%d") if f.get("_t") else None})
    rows.sort(key=lambda r: (r["momentum_rank"] is None, r["momentum_rank"] or 0))
    return rows[:40]


def _detail(res, e, benches, labels, industry, close):
    w, s = M.weekly(e)
    curve = [{"d": str(d.date()), "s": v} for d, v in zip(w.index, s)]
    for k, b in benches.items():
        bw = b.resample("W").last().reindex(w.index).ffill()
        base = bw.dropna()
        for c, d in zip(curve, w.index):
            v = bw.get(d)
            c[k] = round(float(v / base.iloc[0] - 1) * 100, 1) if len(base) and pd.notna(v) else None
    ddw = (w / w.cummax() - 1) * 100
    return {"curve": curve, "drawdown": [round(float(x), 1) for x in ddw.values],
            "monthly": M.monthly_table(e), "rolling12": M.rolling_12m(e, benches.get("nifty50_tr")),
            "regimes": M.regime_attribution(e, labels, benches.get("nifty50_tr")),
            "sectors": M.sector_attribution(res["trades"], res["holdings"], close.iloc[-1], industry)[:15],
            "yearly": _yearly(e, benches.get("nifty50_tr"))}


def _yearly(e, b):
    ye = pd.concat([e.iloc[:1], e.resample("YE").last()])
    yb = pd.concat([b.iloc[:1], b.resample("YE").last()]) if b is not None else None
    out = []
    for i in range(1, len(ye)):
        row = {"year": str(ye.index[i].year), "s": round(float(ye.iloc[i] / ye.iloc[i - 1] - 1) * 100, 1)}
        if yb is not None and i < len(yb):
            row["b"] = round(float(yb.iloc[i] / yb.iloc[i - 1] - 1) * 100, 1)
        out.append(row)
    return out


def build(loaded, out_dir=None, variants=VARIANTS):
    prices, n50, n500, (m30t, m30), industry, funds = loaded
    prices = {s: df for s, df in prices.items() if df is not None and len(df) > 260}
    panels = R.panels(prices)
    close = panels[0]
    sc0 = R.scores(close, panels[2])
    start = sc0.dropna(how="all").index[0] + pd.Timedelta(days=5)
    cutoff = str(close.index[-1].date())
    benches = _bench_curves(close.index, start, n50, n500, m30)
    labels = M.regimes(n50["Close"])
    bench_stats = {k: M.curve_stats(v) for k, v in benches.items()}

    ctrl_res, ctrl = run_variant(panels, n50, n500, {}, start)
    e0 = ctrl_res["equity"]["equity"]
    curves = {"CONTROL": e0}
    rows = []
    best_name, best = None, None
    for fam, name, params in variants:
        res, st = run_variant(panels, n50, n500, params, start)
        e = res["equity"]["equity"]
        if fam != "Stress":
            curves[name] = e
        w, s = M.weekly(e)
        rows.append({"id": _exp_id(params, cutoff), "family": fam, "name": name, "params": params, **st,
                     "vs_control_cagr": round((st.get("cagr") or 0) - (ctrl.get("cagr") or 0), 2),
                     "curve": s[::2]})
        if fam != "Stress" and (best is None or (st.get("sharpe") or -9) > (best[1].get("sharpe") or -9)):
            best_name, best = name, (res, st)
    mid = e0.index[len(e0) // 2]
    halves = [{"from": str(a.date()), "to": str(b.date()), "control": M.curve_stats(e0.loc[a:b]).get("cagr"),
               "nifty50_tr": M.curve_stats(benches["nifty50_tr"].loc[a:b]).get("cagr") if "nifty50_tr" in benches else None}
              for a, b in ((e0.index[0], mid), (mid, e0.index[-1]))]
    last = sc0.loc[close.index[-1]].dropna().sort_values(ascending=False)
    mom_rank = {s: i + 1 for i, s in enumerate(last.index)}
    pes = pd.DataFrame([{"ind": industry.get(s) or "Other", "pe": f.get("trailingPE")} for s, f in funds.items() if f])
    spe = pes[(pes.pe > 0) & (pes.pe < 200)].groupby("ind").pe.median().to_dict() if len(pes) else {}
    w0, s0 = M.weekly(e0)
    out = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"), "data_cutoff": cutoff,
           "range": [str(e0.index[0].date()), cutoff], "universe": int(close.shape[1]), "code_version": _git(),
           "caveats": CAVEATS, "control_params": E.resolve({}),
           "control": {**ctrl, **_detail(ctrl_res, e0, benches, labels, industry, close)},
           "benchmarks": {**bench_stats, "mom30_source": m30t},
           "variants": rows, "variant_dates": [str(d.date()) for d in w0.index[::2]],
           "best_in_sample": {"name": best_name, **_detail(best[0], best[0]["equity"]["equity"], benches, labels, industry, close)} if best else None,
           "walk_forward": walk_forward(curves), "halves": halves,
           "regime_months": {k: sum(1 for v in labels.values() if v == k) for k in ("bull", "sideways", "bear")},
           "quality_screen": quality_screen(funds, industry, mom_rank, spe)}
    out_dir = out_dir or C.DOCS_DIR
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "lab.json"), "w") as f:
        json.dump(no_nan(out), f, default=str, separators=(",", ":"), allow_nan=False)
    wf = out["walk_forward"] or {}
    print(f"[lab] control CAGR {ctrl.get('cagr')}% | {len(rows)} variants | walk-forward OOS {wf.get('oos', {}).get('cagr')}% "
          f"vs control {wf.get('control_same_period', {}).get('cagr')}% | cutoff {cutoff}")
    return out


def experiment(loaded, params, name, out_dir=None):
    prices, n50, n500, (m30t, m30), industry, _ = loaded
    prices = {s: df for s, df in prices.items() if df is not None and len(df) > 260}
    panels = R.panels(prices)
    sc0 = R.scores(panels[0], panels[2])
    start = sc0.dropna(how="all").index[0] + pd.Timedelta(days=5)
    cutoff = str(panels[0].index[-1].date())
    benches = _bench_curves(panels[0].index, start, n50, n500, m30)
    res, st = run_variant(panels, n50, n500, params, start)
    _, ctrl = run_variant(panels, n50, n500, {}, start)
    eid = _exp_id(params, cutoff)
    rec = {"id": eid, "name": name or eid, "params": params, "resolved": res["params"], "data_cutoff": cutoff,
           "code_version": _git(), "created": datetime.now(timezone.utc).isoformat(timespec="minutes"),
           "metrics": st, "control": ctrl,
           **_detail(res, res["equity"]["equity"], benches, M.regimes(n50["Close"]), industry, panels[0])}
    d = os.path.join(out_dir or C.DOCS_DIR, "lab")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"exp_{eid}.json"), "w") as f:
        json.dump(no_nan(rec), f, default=str, separators=(",", ":"), allow_nan=False)
    idx_p = os.path.join(d, "index.json")
    idx = json.load(open(idx_p)) if os.path.exists(idx_p) else []
    idx = [x for x in idx if x["id"] != eid] + [{"id": eid, "name": rec["name"], "params": params, "data_cutoff": cutoff,
                                                  "created": rec["created"], "cagr": st.get("cagr"), "max_dd": st.get("max_dd"),
                                                  "sharpe": st.get("sharpe"), "control_cagr": ctrl.get("cagr")}]
    with open(idx_p, "w") as f:
        json.dump(idx, f, indent=1)
    print(f"[lab] experiment {eid} '{rec['name']}': CAGR {st.get('cagr')}% vs control {ctrl.get('cagr')}%")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="")
    ap.add_argument("--name", default="")
    a = ap.parse_args()
    loaded = load()
    if a.exp.strip():
        params = json.loads(a.exp)
        bad = set(params) - set(E.CONTROL)
        if bad:
            raise SystemExit(f"unknown parameter(s): {sorted(bad)}; allowed: {sorted(E.CONTROL)}")
        experiment(loaded, params, a.name)
    else:
        build(loaded)


if __name__ == "__main__":
    main()
