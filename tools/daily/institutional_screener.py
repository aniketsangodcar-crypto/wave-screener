#!/usr/bin/env python3
"""
================================================================
  INDIA INSTITUTIONAL EQUITY SCREENER  v8.2
  ─────────────────────────────────────────────────────────────
  v8.2 — DUAL APPROVAL: FUNDAMENTALS + TECHNICALS
         • New Technical Engine (0-100): trend (50/200-DMA, 200-DMA
           slope, EMA20), momentum (RSI-14, MACD, ADX/DMI), volume
           (up/down volume, accumulation, delivery %), structure
           (52-week high, 55-day breakout, extension vs 50-DMA)
         • A stock is shortlisted only if it passes BOTH the
           fundamental gate and the technical gate
         • Entry signal per stock: BUY ZONE / WAIT FOR PULLBACK /
           WATCH / AVOID, with an ATR-based stop and 2R target
         • Holdings flagged REVIEW on a technical breakdown
         • Portfolio allocator removed
  v8.1 — optional Kronos 15-day forecast for shortlisted stocks
         (ft_kronos.py; display-only, logged and scored over time)
  v8.0 — SCORING REPAIR + MONTHLY PICK MODEL + NEW DASHBOARD
  ──────────────────────────────────────────────────────────
  Fixes
  • Missing interest coverage / D/E no longer read as 0 (debt-free
    companies were getting a HIGH red flag; missing D/E was being
    rewarded as "debt-free").
  • Cyclicality now measured on growth-rate dispersion, not on the
    level of revenue (steady growers were labelled "Cyclical").
  • Regime weights are actually applied to conviction.
  • Sector-relative valuation and earnings-consistency engines are
    now wired into conviction (they were defined but never called).
  • Banks / NBFCs / insurers scored with lender rules (ROE, ROA,
    profit consistency) instead of CFO/PAT, FCF and debt growth.
  • Relative strength is real: 3M / 6M / 12-1M returns ranked across
    the universe, plus 50/200-DMA trend, from the 1Y price batch.
  • Price targets no longer extrapolate one quarter at up to +60%.
  New
  • pick_score — the 1-month ranking used for the shortlist:
    momentum + latest-quarter earnings + quality + valuation,
    weights tilt with market regime, hard gates on trend, red
    flags, liquidity and data completeness.
  • data_quality per stock; liquidity pre-filter before the slow
    fundamentals fetch; stale cache used when Yahoo rate-limits.
  • NSE delivery % (official sec_bhavdata_full file), optional.
  • New dashboard (ft_dashboard.py) — actions first, 4-5x smaller.
  • Netlify token moved out of the source (env var NETLIFY_TOKEN).

  (v7.4 notes follow)
  ─────────────────────────────────────────────────────────────
  Purpose     : Institutional-grade NSE stock selection engine

  v7.4 SPEED PATCH
  ────────────────
  • Per-ticker fundamentals cache (screener_cache/fundamentals/,
    default 7-day TTL): annual statements + info are only re-
    downloaded when stale. Dead tickers are negative-cached for
    2 days so the run stops re-hammering delisted symbols.
  • Batched 1Y price download via yf.download (200 tickers per
    request) replaces thousands of individual t.history() calls.
  • Price-dependent ratios (PE / PB / mcap / div yield) stored at
    cache-time price and rescaled to the live price on every run,
    so cached fundamentals still yield today's valuations.
  • Net effect: first run unchanged (~5 HTTP calls/ticker → ~1),
    subsequent runs within the TTL need only the batch price
    download + cache reads — minutes instead of hours.
  • Config keys: run.fundamentals_cache_days, run.price_batch_size,
    run.failed_ticker_cache_days. Delete screener_cache/fundamentals/
    or lower the TTL to force a full refetch.

  v7.3 CLEANUP
  ────────────
  • Removed 3,180 lines of duplicated code: every engine
    (durability, cashflow, red flags, cyclicality, compounder,
    valuation, liquidity, sizing, earnings, insider, sector-rel,
    EV/EBITDA, Piotroski, PESTLE, conviction, RS ranks) was
    defined 3–4 times from repeated version merges. Python was
    silently using only the last copy, so behaviour is 100%
    identical — the file is just ~32% smaller and safely editable
    (previously, editing the wrong copy of an engine would have
    had no effect at runtime).
  • Fixed duplicate "roe" key in allocator js_pool dict.
  Philosophy  : "A disciplined long-term India-focused fund
                 manager seeking asymmetric compounders while
                 avoiding permanent capital destruction."

  ENGINES (new in v6)
  ───────────────────
  1.  Business Durability Engine         (ROCE, margin, FCF, BS)
  2.  Cash Flow Integrity Engine         (CFO/PAT, accrual quality)
  3.  Red Flag Engine                    (accounting, governance, debt)
  4.  Cyclicality Detection Engine       (stock classification)
  5.  Structural Compounder Engine       (probability score)
  6.  Regime-Aware Weighting             (BULL/BEAR/SIDEWAYS/RISK_OFF)
  7.  Valuation Normalisation Engine     (sector-relative, PEG, FCF yield)
  8.  Position Sizing Engine             (allocation framework)
  9.  Conviction Engine                  (fund-manager conviction score)
  10. Portfolio Construction Layer       (weighted portfolio builder)

  QUICK WINS (added in v7.0)
  ─────────────────────────
  QW1. Piotroski F-Score          (0-9, 9 accounting quality factors)
  QW2. Relative Strength Rank     (0-99 vs NSE universe, O'Neil style)
  QW3. EV/EBITDA sector-relative  (capital-structure-neutral valuation)
  QW4. Self-computed PAT/Rev CAGR (replaces unreliable Yahoo earningsGrowth)
  QW5. Data validation bounds     (sanity-checks all numeric fields)
  QW6. Hold/Review/Exit engine    (lock existing positions, reallocate free capital only)

  EXISTING (preserved from v6.0)
  ───────────────────────────────
  • Buffett 5-pillar scoring
  • Damani / MOSL-QGLP / Kedia-SMILE / Dolly Khanna scoring
  • Sector tailwind detection (10 themes)
  • Penny stocks with tailwinds
  • Earnings analysis (QoQ / YoY / acceleration)
  • Scenario price targets (Bear / Base / Bull)
  • Multi-framework convergence
  • Dark Bloomberg-style HTML dashboard (interactive)
  • Sortable / searchable / click-to-expand rows
  • PDF export (reportlab)

  SETUP
  ─────
  pip install yfinance pandas numpy requests reportlab
  python institutional_screener.py

  HOLDINGS — HOW TO MAINTAIN YOUR PORTFOLIO
  ──────────────────────────────────────────
  Put your Portfolio_Tracker.xlsx in the investment/ subfolder:
    <script folder>/investment/Portfolio_Tracker.xlsx

  The screener reads columns: A=Symbol  C=Qty  D=Avg Cost
  Every time you buy/sell: update Symbol, Qty, Avg Cost in Excel.
  Nothing else needed — LTP, P&L columns are ignored (screener
  fetches live prices from Yahoo Finance).

  The dashboard will then:
    HOLD   — conviction intact, no red flags → keep position
    REVIEW — conviction borderline → monitor before deciding
    EXIT   — conviction collapsed or HIGH red flag → sell
    NEW    — fresh picks from free capital only

  Fallback: if no Excel found, checks screener_cache/holdings.json
  (legacy JSON format for manual entry).

  CONFIG
  ──────
  Edit screener_config.json (generated next to this script)
  to change thresholds, weights, market regime, and position sizing.

  OUTPUT
  ──────
  screener_output/
    screener_nse_YYYYMMDD.html      Interactive dashboard
    screener_nse_YYYYMMDD.pdf       Curated PDF report
    screener_nse_YYYYMMDD_full.csv  Complete dataset (all scores)
    screener_nse_YYYYMMDD_penny.csv Penny candidates
    failed_YYYYMMDD.txt             Tickers that failed fetch

  ⚠  NOTE ON DATA AVAILABILITY
  ─────────────────────────────
  Fields requiring Screener.in / BSE filings:
    - Promoter pledge %
    - Auditor changes
    - Related-party details
    - FII/DII holding breakdown
  These are marked "Data N/A — requires Screener.in" in output.
  All other fields are computed from Yahoo Finance data.

  ⚠  NOT INVESTMENT ADVICE
================================================================
"""

# ── Standard library ──────────────────────────────────────────
import os, sys, io, json, time, math, random, logging, warnings
import traceback
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FutTimeout
from typing import Dict, List, Optional, Tuple, Any

# ── Third-party ───────────────────────────────────────────────
import yfinance as yf
import pandas as pd
import numpy as np
import requests

# ── macOS: raise the open-file limit ──────────────────────────
# macOS defaults to 256 open files per process; the threaded 200-ticker
# yf.download batches + worker pool can hit "Too many open files".
if sys.platform == "darwin":
    try:
        import resource
        _soft, _hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        _want = 8192 if _hard == resource.RLIM_INFINITY else min(8192, _hard)
        if _soft < _want:
            resource.setrlimit(resource.RLIMIT_NOFILE, (_want, _hard))
    except Exception:
        pass

warnings.filterwarnings("ignore")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("screener")

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                     Table, TableStyle, PageBreak)
    REPORTLAB_OK = True
except ImportError:
    REPORTLAB_OK = False

# ══════════════════════════════════════════════════════════════
#  CONFIG LOADER
# ══════════════════════════════════════════════════════════════

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "screener_config.json")

# ══════════════════════════════════════════════════════════════
#  PORTFOLIO EXCEL READER
#  Reads Symbol / Qty / Avg Cost from investment/Portfolio_Tracker.xlsx
#  You only need to maintain the Excel — no JSON file to edit.
#  The screener auto-populates holdings from the Excel on every run.
# ══════════════════════════════════════════════════════════════

def load_holdings_from_excel(
    script_dir: str,
    subfolder:  str = "investment",
    filename:   str = "Portfolio_Tracker.xlsx",
) -> list:
    """
    Parse Symbol / Qty / Avg Cost from Portfolio_Tracker.xlsx.
    Located at: <script_dir>/<subfolder>/<filename>

    Rules:
      • Reads Column A (Symbol), C (Qty), D (Avg Cost)
      • Skips header rows, title rows, TOTAL row, empty rows
      • Skips rows where Qty <= 0 or Avg Cost <= 0
      • LTP column in Excel is IGNORED — screener uses live Yahoo price
      • Returns [] if file not found (screener continues normally)
    """
    try:
        import openpyxl as _opxl
    except ImportError:
        log.warning("openpyxl not installed — cannot read Portfolio_Tracker.xlsx")
        log.warning("  Fix: run this once in your terminal:")
        log.warning("  pip install openpyxl")
        return []
    path = os.path.join(script_dir, subfolder, filename)

    # Always log the exact path being checked — helps diagnose location issues
    log.info(f"Looking for portfolio Excel at: {os.path.abspath(path)}")
    if not os.path.exists(path):
        log.warning(f"NOT FOUND: {os.path.abspath(path)}")
        log.warning(f"Script folder (SCRIPT_DIR): {script_dir}")
        log.warning(f"Expected subfolder: {os.path.join(script_dir, subfolder)}")
        log.warning(f"Make sure investment/ folder exists inside: {script_dir}")
        return []

    try:
        wb = _opxl.load_workbook(path, data_only=True, read_only=True)
    except Exception as e:
        log.warning(f"Could not open {filename}: {e}")
        return []

    # Find Portfolio sheet (case-insensitive)
    sheet = None
    for sname in wb.sheetnames:
        if "portfolio" in sname.lower():
            sheet = wb[sname]; break
    if sheet is None:
        sheet = wb.active

    holdings = []
    skipped  = 0
    for row in sheet.iter_rows(values_only=True):
        if not row or len(row) < 4:   # skip completely empty or short rows
            continue
        sym     = row[0]        # Column A: Symbol
        qty_raw = row[2] if len(row) > 2 else None   # Column C: Qty
        avg_raw = row[3] if len(row) > 3 else None   # Column D: Avg Cost

        if sym is None: continue
        sym_str = str(sym).strip().upper()
        if not sym_str: continue
        # Skip non-data rows
        if sym_str in ("SYMBOL", "TOTAL", "TICKER"): continue
        if any(sym_str.startswith(c) for c in ("📊","⚡","#","HOW","=")): continue

        try:
            qty = float(qty_raw)
            avg = float(avg_raw)
        except (TypeError, ValueError):
            skipped += 1; continue

        if qty <= 0 or avg <= 0:
            skipped += 1; continue

        holdings.append({
            "ticker":   sym_str,
            "qty":      qty,
            "avg_cost": round(avg, 2),
        })

    wb.close()
    if skipped:
        log.debug(f"  Excel: {skipped} rows skipped (non-numeric or zero values)")

    log.info(f"Holdings loaded from Excel: {len(holdings)} positions "
             f"(₹{sum(h['qty']*h['avg_cost'] for h in holdings):,.0f} invested)")
    return holdings

def _load_config() -> Dict:
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH) as f:
                return json.load(f)
        except Exception as e:
            log.warning(f"Config load failed ({e}). Using defaults.")
    return {}

CFG = _load_config()

def cfg(path: str, default=None):
    """Dot-path accessor: cfg('run.max_workers', 6)"""
    parts = path.split(".")
    node = CFG
    for p in parts:
        if not isinstance(node, dict): return default
        node = node.get(p, default)
        if node is None: return default
    return node

OUTPUT_DIR  = os.path.join(SCRIPT_DIR, "screener_output")
CACHE_DIR   = os.path.join(SCRIPT_DIR, "screener_cache")
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(CACHE_DIR,  exist_ok=True)

MAX_WORKERS        = cfg("run.max_workers", 6)
PER_TICKER_TIMEOUT = cfg("run.per_ticker_timeout_sec", 12)
RETRY_ATTEMPTS     = cfg("run.retry_attempts", 2)
RETRY_BACKOFF      = cfg("run.retry_backoff_base_sec", 1.5)
JITTER             = cfg("run.jitter_sec", 0.10)
PROGRESS_EVERY     = cfg("run.progress_every_n", 25)
HTML_CAP           = cfg("run.html_table_cap", 2000)
EARNINGS_LOOKBACK  = cfg("run.earnings_lookback_days", 90)
CACHE_DAYS         = cfg("run.cache_days", 30)   # monthly refresh
FUND_CACHE_DAYS    = cfg("run.fundamentals_cache_days", 7)   # per-ticker fundamentals cache
FAIL_CACHE_DAYS    = cfg("run.failed_ticker_cache_days", 2)  # skip recently-dead tickers
PRICE_BATCH_SIZE   = cfg("run.price_batch_size", 200)        # tickers per yf.download request
FUND_CACHE_DIR     = os.path.join(CACHE_DIR, "fundamentals")
os.makedirs(FUND_CACHE_DIR, exist_ok=True)
NSE_URL            = cfg("universe.nse_list_url",
                         "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv")
BSE_URL            = cfg("universe.bse_list_url",
                         "https://api.bseindia.com/BseIndiaAPI/api/ListOfScrips/w?Group=A%2CB%2CT&Status=Active")
TODAY_STR = datetime.now().strftime("%Y%m%d")

# ══════════════════════════════════════════════════════════════
#  AUTO MARKET REGIME DETECTION ENGINE
#  Runs at startup. Determines BULL/BEAR/SIDEWAYS/RISK_OFF from
#  live NSE + global data. No manual config change needed.
#  Config override: set "market_regime.override": true in JSON.
# ══════════════════════════════════════════════════════════════

def detect_market_regime() -> Dict:
    """
    Fetches live data for 7 instruments:
      ^NSEI     NIFTY 50            India benchmark
      ^NSEBANK  NIFTY BANK          Credit / risk appetite
      ^INDIAVIX India VIX           Fear gauge
      GC=F      Gold                Safe-haven demand
      CL=F      Crude oil           Inflation / geopolitical risk
      USDINR=X  USD/INR             Currency stress
      ^TNX      US 10Y Yield        Global risk-free rate pressure

    Returns full regime breakdown for Today / Weekly / Monthly.
    """
    TICKERS = {
        "nifty":  "^NSEI",
        "bank":   "^NSEBANK",
        "vix":    "^INDIAVIX",
        "gold":   "GC=F",
        "crude":  "CL=F",
        "usdinr": "USDINR=X",
        "us10y":  "^TNX",
    }

    log.info("Auto-detecting market regime from live data...")
    raw: Dict[str, pd.DataFrame] = {}
    for key, ticker in TICKERS.items():
        try:
            df = yf.download(ticker, period="1y", interval="1d",
                             progress=False, auto_adjust=True)
            if df is not None and not df.empty:
                raw[key] = df
        except Exception as e:
            log.debug(f"Regime fetch {ticker}: {e}")

    signals: List[str] = []
    detail:  Dict      = {}
    bull_pts = bear_pts = risk_pts = total_pts = 0

    def _flatten(df):
        """
        yfinance >=0.2 returns MultiIndex columns like ('Close','AAPL').
        Flatten to single-level and return the Close series as a plain Series.
        """
        if df is None or df.empty:
            return None
        # Flatten MultiIndex columns
        if isinstance(df.columns, pd.MultiIndex):
            df = df.copy()
            df.columns = [c[0] for c in df.columns]
        # Now pick Close column
        if "Close" in df.columns:
            s = df["Close"]
        else:
            s = df.iloc[:, 0]
        # If somehow still a DataFrame, take first column
        if isinstance(s, pd.DataFrame):
            s = s.iloc[:, 0]
        return s.dropna()

    def latest_close(key):
        s = _flatten(raw.get(key))
        if s is None or len(s) == 0: return None
        return float(s.iloc[-1])

    def period_ret(key, days):
        s = _flatten(raw.get(key))
        if s is None or len(s) < days + 1: return None
        start = float(s.iloc[-days-1])
        end   = float(s.iloc[-1])
        return round((end - start) / start * 100, 2) if start else None

    def above_ma(key, window):
        s = _flatten(raw.get(key))
        if s is None or len(s) < window: return None
        return float(s.iloc[-1]) > float(s.tail(window).mean())

    # 1. NIFTY 50 momentum
    n1d = period_ret("nifty", 1); n5d = period_ret("nifty", 5)
    n22d = period_ret("nifty", 22); n65d = period_ret("nifty", 65)
    above_50ma = above_ma("nifty", 50); above_200ma = above_ma("nifty", 200)
    detail["nifty"] = {"1d": n1d, "5d": n5d, "22d": n22d, "65d": n65d,
                       "above_50ma": above_50ma, "above_200ma": above_200ma}
    if n5d is not None:
        total_pts += 20
        if n5d > 1.5:   bull_pts += 20; signals.append(f"✅ Nifty +{n5d:.1f}% this week — positive momentum")
        elif n5d > 0:   bull_pts += 12; signals.append(f"🟡 Nifty marginally positive this week ({n5d:.1f}%)")
        elif n5d > -2:  bear_pts += 12; signals.append(f"🟠 Nifty weak this week ({n5d:.1f}%)")
        else:           bear_pts += 20; signals.append(f"🔴 Nifty {n5d:.1f}% this week — selling pressure")
    if n22d is not None:
        total_pts += 15
        if n22d > 3:    bull_pts += 15; signals.append(f"✅ Nifty +{n22d:.1f}% this month — uptrend intact")
        elif n22d > 0:  bull_pts += 8
        elif n22d > -5: bear_pts += 10; signals.append(f"🟠 Nifty {n22d:.1f}% this month — weak")
        else:           bear_pts += 15; signals.append(f"🔴 Nifty {n22d:.1f}% this month — bearish")
    if above_50ma is not None:
        total_pts += 10
        if above_50ma:  bull_pts += 10; signals.append("✅ Nifty above 50-day MA — structure intact")
        else:           bear_pts += 10; signals.append("🔴 Nifty below 50-day MA — structure broken")
    if above_200ma is not None:
        total_pts += 10
        if above_200ma: bull_pts += 10; signals.append("✅ Nifty above 200-day MA — long-term uptrend")
        else:           bear_pts += 10; risk_pts += 5; signals.append("🔴 Nifty below 200-day MA — long-term trend broken")

    # 2. India VIX (fear gauge)
    vix_now = latest_close("vix")
    detail["vix"] = {"current": vix_now}
    if vix_now is not None:
        total_pts += 15
        if vix_now < 13:   bull_pts += 15; signals.append(f"✅ India VIX {vix_now:.1f} — extreme calm")
        elif vix_now < 16: bull_pts += 10; signals.append(f"✅ India VIX {vix_now:.1f} — low fear")
        elif vix_now < 20: bull_pts += 5;  signals.append(f"🟡 India VIX {vix_now:.1f} — mild fear building")
        elif vix_now < 25: bear_pts += 10; risk_pts += 5; signals.append(f"🟠 India VIX {vix_now:.1f} — elevated fear, caution")
        else:              bear_pts += 15; risk_pts += 10; signals.append(f"🔴 India VIX {vix_now:.1f} — HIGH fear / panic")

    # 3. Bank Nifty vs Nifty (credit / risk appetite)
    bank_5d = period_ret("bank", 5)
    detail["banknifty"] = {"5d": bank_5d}
    if bank_5d is not None and n5d is not None:
        total_pts += 10
        if bank_5d > n5d + 0.5:   bull_pts += 10; signals.append(f"✅ Bank Nifty outperforming ({bank_5d:.1f}% vs {n5d:.1f}%) — risk-on")
        elif bank_5d < n5d - 1.0: bear_pts += 8;  risk_pts += 5; signals.append(f"🟠 Bank Nifty underperforming ({bank_5d:.1f}%) — credit stress")
        else:                      bull_pts += 5

    # 4. Gold (safe-haven demand)
    gold_5d = period_ret("gold", 5)
    detail["gold"] = {"5d": gold_5d}
    if gold_5d is not None:
        total_pts += 10
        if gold_5d > 2.0:   risk_pts += 8;  bear_pts += 5; signals.append(f"🟠 Gold +{gold_5d:.1f}% this week — safe-haven buying, risk-off signal")
        elif gold_5d > 0.5: risk_pts += 3;  signals.append(f"🟡 Gold +{gold_5d:.1f}% — mild safe-haven demand")
        else:                bull_pts += 8;  signals.append(f"✅ Gold flat/falling — no panic buying")

    # 5. Crude oil (inflation / geopolitical risk for India)
    crude_5d  = period_ret("crude", 5)
    crude_now = latest_close("crude")
    detail["crude"] = {"current": crude_now, "5d": crude_5d}
    if crude_5d is not None:
        total_pts += 10
        if crude_5d > 4:    risk_pts += 8;  bear_pts += 5; signals.append(f"🔴 Crude +{crude_5d:.1f}% — inflation risk, India import bill rising")
        elif crude_5d > 2:  risk_pts += 4;  signals.append(f"🟠 Crude +{crude_5d:.1f}% — watch oil import impact")
        elif crude_5d < -3: bull_pts += 8;  signals.append(f"✅ Crude {crude_5d:.1f}% — relief for India's CAD")
        else:                bull_pts += 5;  signals.append(f"✅ Crude stable ({crude_5d:.1f}%) — no commodity shock")

    # 6. USD/INR (currency stress)
    usdinr_now = latest_close("usdinr")
    usdinr_5d  = period_ret("usdinr", 5)
    detail["usdinr"] = {"current": usdinr_now, "5d": usdinr_5d}
    if usdinr_5d is not None:
        total_pts += 5
        if usdinr_5d > 1.0:   risk_pts += 6; bear_pts += 3; signals.append(f"🔴 INR weakening {usdinr_5d:+.2f}% — capital outflow / stress")
        elif usdinr_5d > 0.3: risk_pts += 2; signals.append(f"🟡 INR mildly weaker ({usdinr_5d:+.2f}%)")
        else:                  bull_pts += 5; signals.append(f"✅ INR stable ({usdinr_5d:+.2f}%)")

    # 7. US 10Y Yield (global cost of capital)
    us10y_now = latest_close("us10y")
    detail["us10y"] = {"current": us10y_now}
    if us10y_now is not None:
        total_pts += 5
        if us10y_now > 4.8:   risk_pts += 5; bear_pts += 3; signals.append(f"🔴 US 10Y yield {us10y_now:.2f}% — pulling capital from EM")
        elif us10y_now > 4.2: risk_pts += 2; signals.append(f"🟡 US 10Y yield {us10y_now:.2f}% — elevated, watching FII flows")
        else:                  bull_pts += 5; signals.append(f"✅ US 10Y yield {us10y_now:.2f}% — manageable for India")

    # Compute sentiment score 0-100
    sentiment_score = round(bull_pts / max(total_pts, 1) * 100)

    def classify(score, rp):
        if rp >= 20:    return "RISK_OFF"
        if score >= 65: return "BULL"
        if score >= 45: return "SIDEWAYS"
        return "BEAR"

    # Today = 1d + VIX
    b_today = b_bear_today = rp_today = 0
    if n1d is not None:
        if n1d > 0.5: b_today += 2
        elif n1d < -0.5: b_bear_today += 2
    if vix_now is not None:
        if vix_now > 22: b_bear_today += 3; rp_today = 4
        elif vix_now < 15: b_today += 3
    t_score = int(b_today / max(b_today + b_bear_today, 1) * 100) if (b_today + b_bear_today) else sentiment_score

    regime_today   = classify(t_score,         rp_today)
    regime_weekly  = classify(sentiment_score,  risk_pts)
    regime_monthly = classify(sentiment_score,  risk_pts)

    COLORS = {"BULL":"#16a34a","BEAR":"#dc2626","SIDEWAYS":"#eab308","RISK_OFF":"#a855f7"}
    ICONS  = {"BULL":"🟢","BEAR":"🔴","SIDEWAYS":"🟡","RISK_OFF":"🟣"}
    DESCS  = {
        "BULL":     "Risk-on. Momentum + quality growth stocks favoured.",
        "BEAR":     "Selling pressure. Capital preservation. Favour strong balance sheets.",
        "SIDEWAYS": "No clear direction. Valuation and stock-selection driven. Be selective.",
        "RISK_OFF": "Flight to safety. Geopolitical / macro stress. Defensives, gold, cash.",
    }
    log.info(f"Regime → Today: {regime_today} | Weekly: {regime_weekly} | Monthly: {regime_monthly} | Sentiment: {sentiment_score}/100")
    return {
        "regime_today": regime_today, "regime_weekly": regime_weekly,
        "regime_monthly": regime_monthly, "canonical": regime_weekly,
        "sentiment_score": sentiment_score,
        "bull_pts": bull_pts, "bear_pts": bear_pts, "risk_pts": risk_pts,
        "signals": signals, "detail": detail,
        "nifty_1d": n1d, "nifty_5d": n5d, "nifty_22d": n22d, "nifty_65d": n65d,
        "vix": vix_now, "crude": crude_now, "usdinr": usdinr_now,
        "us10y": us10y_now, "gold_5d": gold_5d,
        "colors": COLORS, "icons": ICONS, "descriptions": DESCS,
    }

# Run at import time — sets MARKET_REGIME before any scoring engine runs
try:
    if os.environ.get("FT_SKIP_REGIME"):
        raise RuntimeError("regime detection skipped (FT_SKIP_REGIME set)")
    _REGIME_DATA = detect_market_regime()
    MARKET_REGIME = _REGIME_DATA["canonical"]
    log.info(f"Auto-detected regime: {MARKET_REGIME} (sentiment {_REGIME_DATA['sentiment_score']}/100)")
except Exception as _re:
    log.warning(f"Regime auto-detect failed ({_re}), using config fallback")
    _REGIME_DATA = {
        "regime_today": "BULL", "regime_weekly": "BULL", "regime_monthly": "BULL",
        "canonical": "BULL", "sentiment_score": 50,
        "bull_pts": 0, "bear_pts": 0, "risk_pts": 0,
        "signals": ["⚠ Live data unavailable — using config default."],
        "detail": {}, "nifty_1d": None, "nifty_5d": None, "nifty_22d": None,
        "nifty_65d": None, "vix": None, "crude": None, "usdinr": None,
        "us10y": None, "gold_5d": None,
        "colors":  {"BULL":"#16a34a","BEAR":"#dc2626","SIDEWAYS":"#eab308","RISK_OFF":"#a855f7"},
        "icons":   {"BULL":"🟢","BEAR":"🔴","SIDEWAYS":"🟡","RISK_OFF":"🟣"},
        "descriptions": {"BULL":"Risk-on.","BEAR":"Risk-off.","SIDEWAYS":"Selective.","RISK_OFF":"Defensive."},
    }
    MARKET_REGIME = cfg("market_regime.current", "BULL")

REGIME_W = cfg(f"regime_weights.{MARKET_REGIME}",
               {"buffett":1.0,"damani":1.0,"mosl":1.0,"kedia":1.0,
                "dolly":1.0,"durability":1.0,"cashflow":1.0,"momentum_bonus":1.0})

# ══════════════════════════════════════════════════════════════
#  TAILWINDS
# ══════════════════════════════════════════════════════════════

TAILWINDS = [
    {"theme":"Defence Indigenisation","color":"#10b981",
     "thesis":"Make in India defence capex ₹4 lakh cr by 2030. Indigenisation list expanding.",
     "industry_keywords":["aerospace","defense","defence"],
     "ticker_hints":{"ZENTEC","IDEAFORGE","ASTRAMICRO","PARAS","BDL","MTARTECH",
                     "DATAPATTNS","BEL","HAL","MAZDOCK","BEML","GRSE","COCHINSHIP"}},
    {"theme":"Railways Modernisation","color":"#0ea5e9",
     "thesis":"Vande Bharat rollout, freight corridors, station redevelopment.",
     "industry_keywords":["railroad","railway"],
     "ticker_hints":{"IRCON","RVNL","RAILTEL","IRFC","TITAGARH","TEXRAIL","JWL","RITES","CONCOR"}},
    {"theme":"Renewable Energy & Green H2","color":"#22c55e",
     "thesis":"500 GW non-fossil by 2030. Green Hydrogen Mission. PLI for solar.",
     "industry_keywords":["solar","renewable","wind","utilit"],
     "ticker_hints":{"SUZLON","INOXWIND","BOROSIL","NHPC","SJVN","NLCINDIA",
                     "TATAPOWER","ADANIGREEN","JSWENERGY","TORNTPOWER","NTPCGREEN"}},
    {"theme":"Semiconductors & Electronics PLI","color":"#8b5cf6",
     "thesis":"India Semiconductor Mission $10 bn. ESDM PLI driving manufacturing.",
     "industry_keywords":["semiconductor","electronic","integrated circuit"],
     "ticker_hints":{"DIXON","AMBER","KAYNES","SYRMA","CYIENT","CDSL"}},
    {"theme":"EV & Auto Transition","color":"#f59e0b",
     "thesis":"FAME-III subsidies. Component suppliers benefit from BOM redesign.",
     "industry_keywords":["auto parts","auto component","electric vehicle"],
     "ticker_hints":{"OLECTRA","JBMA","MOTHERSON","ENDURANCE","SUNDRMFAST",
                     "BHARATFORG","GREAVESCOT","FIEMIND","TVSMOTOR","TIINDIA"}},
    {"theme":"Capex Cycle Revival","color":"#ef4444",
     "thesis":"Govt capex >₹11 lakh cr FY26. Capital goods, EPC, construction benefit.",
     "industry_keywords":["construction","engineering","capital goods","heavy electric"],
     "ticker_hints":{"LT","BHEL","SIEMENS","ABB","HCC","NBCC","HUDCO",
                     "IRB","POLYCAB","KEI","FINOLEXIND","THERMAX","CUMMINSIND"}},
    {"theme":"Specialty Chemicals (China+1)","color":"#06b6d4",
     "thesis":"Supply diversification from China. India agrochem + specialty chem export pipeline.",
     "industry_keywords":["specialty chemical","chemical","agrochemical","fluorochem"],
     "ticker_hints":{"AARTIIND","NAVINFLUOR","DEEPAKNTR","GUJFLUORO","VINATIORGA",
                     "ATUL","FINEORG","CLEAN","NOCIL","PIIND","SRF","TATACHEM",
                     "IONEXCHANG","UPL","COROMANDEL","DEEPAKFERT","CHAMBLFERT"}},
    {"theme":"PSU Re-rating","color":"#a855f7",
     "thesis":"Improving balance sheets, dividend payouts, Govt value-unlock focus.",
     "industry_keywords":[],
     "ticker_hints":{"BHEL","SAIL","NMDC","MOIL","HINDCOPPER","NATIONALUM","NBCC",
                     "HUDCO","IRCON","RVNL","IRFC","RAILTEL","RITES","BEL","HAL",
                     "BDL","MAZDOCK","GRSE","COCHINSHIP","BEML","PNB","CANBK",
                     "UCOBANK","IOB","BANKINDIA","MAHABANK","NHPC","SJVN","NLCINDIA",
                     "COALINDIA","ONGC","PFC","RECLTD","GAIL","OIL","HINDPETRO","IOC","BPCL"}},
    {"theme":"Ethanol Blending / Sugar","color":"#84cc16",
     "thesis":"E20 mandate 2025-26. Sugar mills monetising B-heavy molasses.",
     "industry_keywords":["sugar","confection"],
     "ticker_hints":{"BAJAJHIND","RENUKA","BALRAMCHIN","DALMIASUG","TRIVENI",
                     "DHAMPURSUG","DCMSHRIRAM"}},
    {"theme":"Real Estate Cycle","color":"#ec4899",
     "thesis":"Multi-year upcycle, premiumisation, listed-player consolidation.",
     "industry_keywords":["real estate","property"],
     "ticker_hints":{"DLF","GODREJPROP","OBEROIRLTY","SOBHA","SUNTECK",
                     "BRIGADE","MAHLIFE","ANANTRAJ","PRESTIGE","PHOENIXLTD"}},
]

INVESTOR_PROFILES = [
    {"id":"damani","name":"Radhakishan Damani","aka":'DMart founder · "Mr. White & White"',
     "style":"Long-term moat investor. Boring, predictable consumer & financial businesses. Zero debt. Holds forever.",
     "logic":"High ROE + near-zero debt + consistent op margins + positive FCF + consumer/financial sector.",
     "rationale_tagline":"Buys businesses that print cash and won't die.",
     "holdings_url":"https://trendlyne.com/superinvestor/4/radhakishan-damani/","color":"#22c55e"},
    {"id":"mosl","name":"Motilal Oswal","aka":"QGLP Framework · MOSL AMC",
     "style":"Quality × Growth × Longevity × Price. Best-in-class at reasonable valuation.",
     "logic":"Q: ROE ≥ 18%. G: EPS growth ≥ 15%. L: Moat proxy. P: PEG ≤ 1.5.",
     "rationale_tagline":'"Buy Right, Sit Tight" — quality compounders only.',
     "holdings_url":"https://www.motilaloswal.com/","color":"#3b82f6"},
    {"id":"kedia","name":"Vijay Kedia","aka":"Kedia Securities · SMILE Framework",
     "style":"Small in size, Large in aspiration. Hunts multibaggers in emerging small-caps.",
     "logic":"Mcap ₹500–7500cr + rev growth ≥ 20% + ROE ≥ 15% + scalable sector.",
     "rationale_tagline":"Catches future giants while they're still small.",
     "holdings_url":"https://trendlyne.com/superinvestor/13/vijay-kishanlal-kedia/","color":"#a855f7"},
    {"id":"dolly","name":"Dolly Khanna","aka":"Chennai-based · low-profile contrarian",
     "style":"Mid/small-cap value contrarian. Turnarounds in unfashionable sectors.",
     "logic":"Mcap ₹500–10000cr + P/E ≤ 25 + P/B ≤ 4 + sales growth ≥ 15%.",
     "rationale_tagline":"Cheap, unloved, and quietly turning the corner.",
     "holdings_url":"https://trendlyne.com/superinvestor/2/dolly-khanna/","color":"#f59e0b"},
]

DAMANI_SECTORS = {"Consumer Defensive","Consumer Cyclical","Financial Services"}
KEDIA_SECTORS  = {"Industrials","Technology","Communication Services","Consumer Cyclical"}
DOLLY_SECTORS  = {"Basic Materials","Consumer Cyclical","Industrials","Consumer Defensive"}

FALLBACK_SEED = [
    "RELIANCE","TCS","HDFCBANK","ICICIBANK","INFY","HINDUNILVR","ITC","SBIN","BHARTIARTL",
    "LT","KOTAKBANK","ASIANPAINT","MARUTI","AXISBANK","BAJFINANCE","HCLTECH","WIPRO",
    "ULTRACEMCO","TITAN","NESTLEIND","SUNPHARMA","POWERGRID","NTPC","TATAMOTORS","M&M",
    "TATASTEEL","JSWSTEEL","ONGC","TECHM","BAJAJFINSV","HINDALCO","GRASIM","DRREDDY",
    "CIPLA","BRITANNIA","DIVISLAB","EICHERMOT","COALINDIA","HEROMOTOCO","BAJAJ-AUTO",
    "INDUSINDBK","APOLLOHOSP","BPCL","TATACONSUM","ADANIPORTS","SHRIRAMFIN","LTIM",
    "MARICO","PIDILITIND","DABUR","GODREJCP","BERGEPAINT","COLPAL","HAVELLS","VOLTAS",
    "MUTHOOTFIN","PIIND","TRENT","PAGEIND","ABBOTINDIA","TORNTPHARM","MPHASIS",
    "PERSISTENT","COFORGE","POLYCAB","DLF","GODREJPROP","OBEROIRLTY","BHARATFORG",
    "MOTHERSON","BOSCHLTD","ASHOKLEY","TVSMOTOR","AUROPHARMA","LUPIN","BIOCON","ALKEM",
    "INDIGO","JUBLFOOD","NAUKRI","INDHOTEL","FEDERALBNK","IDFCFIRSTB","AUBANK",
    "BANDHANBNK","RECLTD","PFC","CHOLAFIN","SUNDARMFIN","MANAPPURAM","BEL","HAL","BDL",
    "MAZDOCK","ZENTEC","IDEAFORGE","ASTRAMICRO","DATAPATTNS","MTARTECH","IONEXCHANG",
    "KEI","FINOLEXIND","RATNAMANI","RADICO","VSTIND","BLUESTARCO","CROMPTON","RAILTEL",
    "RVNL","IRFC","TANLA","AFFLE","SUNDRMFAST","ENDURANCE","AARTIIND","NAVINFLUOR",
    "DEEPAKNTR","VINATIORGA","ATUL","FINEORG","CLEAN","NOCIL","TATACHEM","SRF",
    "SUZLON","INOXWIND","NHPC","SJVN","NLCINDIA","IRCON","NBCC","HUDCO","TITAGARH",
    "RITES","PNB","CANBK","BANKINDIA","BALRAMCHIN","TRIVENI","SAIL","NMDC","MOIL",
    "HINDCOPPER","NATIONALUM","BHEL","YESBANK","OLECTRA","JBMA","GRSE","COCHINSHIP",
    "SOBHA","SUNTECK","BRIGADE","TATAPOWER","ADANIGREEN","SIEMENS","ABB","DIXON",
    "AMBER","KAYNES","CDSL","BSE","MCX","CAMS","ZOMATO","KPITTECH","TATAELXSI",
    "ICICIGI","SBILIFE","HDFCLIFE","PNBHOUSING","LICHSGFIN","GAIL","IGL","MGL",
    "PETRONET","IOC","MRF","APOLLOTYRE","BALKRISIND","CEAT","TIINDIA","APLAPOLLO",
    "BANKBARODA","CONCOR","CUMMINSIND","THERMAX","DEEPAKFERT","CHAMBLFERT","COROMANDEL",
    "UPL","VEDL","ACC","AMBUJACEM","SHREECEM","JKCEMENT","ASTRAL","SUPREMEIND",
    "FINPIPE","PRINCEPIPE","AIAENG","ANGELONE","HDFCAMC","UTIAMC","KFINTECH",
    "LAURUSLABS","AJANTPHARM","NATCOPHARM","ALEMBICLTD","GLENMARK","ZYDUSLIFE",
    "IPCALAB","PFIZER","HONAUT","GICRE","STARHEALTH","JSWENERGY","TORNTPOWER",
    "HINDPETRO","ADANIPOWER","IDEA","BAJAJHIND","RENUKA","DALMIASUG","DCMSHRIRAM",
    "MEDPLUS","FORTIS","NARAYANHRD","KIMS","RAINBOW","STRIDES","TRIDENT","RAYMOND",
]

# ══════════════════════════════════════════════════════════════
#  NSE UNIVERSE LOADER
# ══════════════════════════════════════════════════════════════

def _cache_fresh(path: str, days: int = CACHE_DAYS) -> bool:
    """
    Return True if cache file exists AND is younger than `days` days.
    Respects force_refresh flag in config — if True, always returns False
    so the live fetch runs, then resets the flag.
    """
    if cfg("universe.force_refresh", False):
        log.info(f"force_refresh=true in config — bypassing cache for {os.path.basename(path)}")
        return False
    if not os.path.exists(path):
        return False
    age_days = (time.time() - os.path.getmtime(path)) / 86400
    return age_days < days


def _eq_series_only(df: pd.DataFrame, col: str) -> List[str]:
    """Keep ordinary equity (EQ / BE). Drops SME, debt and other series."""
    ser = next((c for c in df.columns if "SERIES" in c.upper()), None)
    if ser:
        keep = df[ser].astype(str).str.strip().str.upper().isin(["EQ", "BE"])
        if keep.sum() > 100:
            df = df[keep]
    return sorted(set(df[col].astype(str).str.strip().tolist()))


def _fetch_nse_symbols() -> List[str]:
    """
    Fetch NSE equity list from nsearchives.nseindia.com
    Returns list of plain symbols (no suffix).
    Cache: CACHE_DAYS (default 30 — monthly refresh).
    """
    cache_fp = os.path.join(CACHE_DIR, "nse_list.csv")
    if _cache_fresh(cache_fp):
        try:
            df  = pd.read_csv(cache_fp)
            col = next((c for c in df.columns if "SYMBOL" in c.upper()), None)
            if col:
                syms = _eq_series_only(df, col)
                age  = (time.time() - os.path.getmtime(cache_fp)) / 86400
                log.info(f"NSE list from cache ({age:.0f}d old, refreshes every {CACHE_DAYS}d): {len(syms)} symbols")
                return syms
        except Exception as e:
            log.warning(f"NSE cache read error: {e}")

    try:
        log.info("Fetching live NSE equity list from nsarchives.nseindia.com …")
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept":     "text/csv,application/csv,*/*",
            "Referer":    "https://www.nseindia.com/",
        }
        r = requests.get(NSE_URL, headers=headers, timeout=25)
        r.raise_for_status()
        df  = pd.read_csv(io.StringIO(r.text))
        col = next((c for c in df.columns if "SYMBOL" in c.upper()), None)
        if not col:
            raise ValueError("No SYMBOL column in NSE response")
        syms = _eq_series_only(df, col)
        df.to_csv(cache_fp, index=False)
        log.info(f"NSE list fetched & cached ({len(syms)} symbols). Next refresh in {CACHE_DAYS} days.")
        return syms
    except Exception as e:
        log.warning(f"NSE fetch failed: {e}")
        # Try reading stale cache rather than failing completely
        if os.path.exists(cache_fp):
            try:
                df  = pd.read_csv(cache_fp)
                col = next((c for c in df.columns if "SYMBOL" in c.upper()), None)
                if col:
                    syms = sorted(set(df[col].astype(str).str.strip().tolist()))
                    log.info(f"NSE: using stale cache ({len(syms)} symbols)")
                    return syms
            except Exception:
                pass
        log.warning("NSE: falling back to seed list")
        return FALLBACK_SEED


def _fetch_bse_symbols() -> List[str]:
    """
    Fetch BSE equity list from BSE India API.
    Returns list of plain symbols (no suffix).
    Groups A, B, T = main active listed stocks.
    Cache: CACHE_DAYS (monthly refresh).
    """
    cache_fp = os.path.join(CACHE_DIR, "bse_list.json")
    if _cache_fresh(cache_fp):
        try:
            with open(cache_fp) as f:
                data = json.load(f)
            syms = data.get("symbols", [])
            age  = (time.time() - os.path.getmtime(cache_fp)) / 86400
            log.info(f"BSE list from cache ({age:.0f}d old, refreshes every {CACHE_DAYS}d): {len(syms)} symbols")
            return syms
        except Exception as e:
            log.warning(f"BSE cache read error: {e}")

    try:
        log.info("Fetching live BSE equity list from bseindia.com …")
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer":    "https://www.bseindia.com/",
            "Accept":     "application/json, */*",
        }
        r = requests.get(BSE_URL, headers=headers, timeout=25)
        r.raise_for_status()
        raw  = r.json()

        # BSE returns a list of dicts with Security_Id (NSE-equivalent symbol)
        syms: List[str] = []
        for row in (raw if isinstance(raw, list) else raw.get("Table", [])):
            sid = (row.get("Security_Id") or row.get("scrip_cd") or "")
            if sid and isinstance(sid, str):
                sid = sid.strip().upper()
                # Skip if looks like a BSE scrip code (all digits) or too short
                if sid and not sid.isdigit() and len(sid) >= 2:
                    syms.append(sid)

        syms = sorted(set(syms))
        with open(cache_fp, "w") as f:
            json.dump({"symbols": syms, "fetched_at": datetime.now().isoformat()}, f)
        log.info(f"BSE list fetched & cached ({len(syms)} symbols). Next refresh in {CACHE_DAYS} days.")
        return syms
    except Exception as e:
        log.warning(f"BSE fetch failed: {e}")
        # Try stale cache
        if os.path.exists(cache_fp):
            try:
                with open(cache_fp) as f:
                    data = json.load(f)
                syms = data.get("symbols", [])
                if syms:
                    log.info(f"BSE: using stale cache ({len(syms)} symbols)")
                    return syms
            except Exception:
                pass
        log.warning("BSE fetch failed completely — BSE stocks excluded this run")
        return []


def fetch_nse_bse_tickers() -> List[str]:
    """
    Merge NSE + BSE equity universes.

    Strategy:
    - NSE symbols  → suffix .NS   (Yahoo Finance primary)
    - BSE-only     → suffix .BO   (for stocks on BSE but not NSE)

    Yahoo Finance data quality: .NS > .BO
    So NSE takes priority — if a symbol exists on both, we use .NS only.
    BSE-only names use .BO and may have sparser data.

    Cache: both lists cached independently for CACHE_DAYS (monthly).
    """
    nse_syms = _fetch_nse_symbols()
    # BSE-only names are thinly traded and the BSE list API fails most runs.
    # Off by default; set "universe.include_bse": true in the config to re-enable.
    bse_syms = _fetch_bse_symbols() if cfg("universe.include_bse", False) else []

    nse_set  = set(nse_syms)
    bse_only = [s for s in bse_syms if s not in nse_set]

    nse_tickers  = [f"{s}.NS" for s in nse_syms if s]
    bse_tickers  = [f"{s}.BO" for s in bse_only  if s]

    # Deduplicate (shouldn't be needed but safety net)
    all_tickers  = sorted(set(nse_tickers + bse_tickers))

    log.info(
        f"Universe built: {len(nse_tickers)} NSE (.NS) + "
        f"{len(bse_tickers)} BSE-only (.BO) = {len(all_tickers)} total tickers"
    )
    if bse_only:
        log.info(f"BSE-only sample: {bse_only[:10]} …")

    return all_tickers


# Keep old name as alias so nothing else breaks
def fetch_nse_tickers() -> List[str]:
    return fetch_nse_bse_tickers()


# ══════════════════════════════════════════════════════════════
#  RETRY WRAPPER
# ══════════════════════════════════════════════════════════════

def with_timeout(fn, *args, timeout=PER_TICKER_TIMEOUT, **kwargs):
    """Run fn in sub-executor with hard timeout. Returns None on timeout/error."""
    with ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(fn, *args, **kwargs)
        try:
            return fut.result(timeout=timeout)
        except (FutTimeout, Exception):
            fut.cancel()
            return None

def with_retry(fn, *args, **kwargs):
    last = None
    for attempt in range(RETRY_ATTEMPTS):
        try:
            time.sleep(random.uniform(0, JITTER))
            result = with_timeout(fn, *args, **kwargs)
            if result is not None:
                return result
        except Exception as e:
            last = e
        if attempt < RETRY_ATTEMPTS - 1:
            time.sleep(RETRY_BACKOFF * (2 ** attempt))
    return None


# ══════════════════════════════════════════════════════════════
#  MULTI-YEAR DATA FETCH  (the institutional difference)
# ══════════════════════════════════════════════════════════════

def _rd_pct(inc: pd.DataFrame, rev_s: pd.Series) -> Optional[float]:
    """R&D as % of revenue (latest year). Returns None if not reported."""
    try:
        rd_names = ["Research And Development", "ResearchAndDevelopment",
                    "Research Development", "R&D Expenses"]
        for n in rd_names:
            if n in inc.index:
                rd_latest = float(inc.loc[n].dropna().iloc[-1])
                rev_latest = float(rev_s.dropna().iloc[-1]) if not rev_s.empty else 0
                if rev_latest > 0:
                    return round(rd_latest / rev_latest * 100, 2)
    except Exception:
        pass
    return None


def _compute_pat_cagr(ni_s: pd.Series) -> Optional[float]:
    """3-year PAT CAGR from annual income statement — replaces Yahoo earningsGrowth."""
    try:
        vals = ni_s.sort_index().dropna()
        vals = [float(v) for v in vals if math.isfinite(float(v))]
        # Need at least 2 positive values for meaningful CAGR
        if len(vals) < 2:
            return None
        # Use up to last 4 years (3-year CAGR)
        vals = vals[-4:]
        start, end = vals[0], vals[-1]
        years = len(vals) - 1
        if start <= 0 or end <= 0 or years == 0:
            return None
        cagr_val = ((end / start) ** (1 / years) - 1) * 100
        # Clamp: anything outside -80% to +200% is likely a data artefact
        return round(max(-80.0, min(200.0, cagr_val)), 1)
    except Exception:
        return None

def _compute_rev_cagr(rev_s: pd.Series) -> Optional[float]:
    """3-year Revenue CAGR from annual income statement — replaces Yahoo revenueGrowth."""
    try:
        vals = rev_s.sort_index().dropna()
        vals = [float(v) for v in vals if math.isfinite(float(v)) and v > 0]
        if len(vals) < 2:
            return None
        vals = vals[-4:]
        start, end = vals[0], vals[-1]
        years = len(vals) - 1
        if start <= 0 or end <= 0 or years == 0:
            return None
        cagr_val = ((end / start) ** (1 / years) - 1) * 100
        return round(max(-80.0, min(200.0, cagr_val)), 1)
    except Exception:
        return None

def _compute_yoy(ni_s: pd.Series) -> Optional[float]:
    """Single-year YoY PAT growth — used as PEG numerator when CAGR unavailable."""
    try:
        vals = ni_s.sort_index().dropna()
        vals = [float(v) for v in vals if math.isfinite(float(v))]
        if len(vals) < 2:
            return None
        prev, curr = vals[-2], vals[-1]
        if prev == 0:
            return None
        yoy = (curr - prev) / abs(prev) * 100
        return round(max(-100.0, min(500.0, yoy)), 1)
    except Exception:
        return None

def _fetch_fundamentals(ticker: str) -> Optional[Dict]:
    """
    Fundamentals-only fetch (v7.4 — price history now comes from the
    batched download in fetch_price_batch):
    - Current fundamentals (info)
    - Annual income statement (4+ years for trend scoring)
    - Annual cash flow statement
    - Annual balance sheet
    The result is cached to screener_cache/fundamentals/<ticker>.json
    for FUND_CACHE_DAYS days — statements only change quarterly, so
    there is no reason to re-download them every run.
    Price-dependent ratios (PE / PB / mcap / div yield) are stored at
    the price prevailing at cache time (_cache_price) and rescaled to
    the live price in _assemble_record().
    Returns None if the ticker has no usable market data.
    """
    t = yf.Ticker(ticker)
    info = t.info
    if not info or info.get("regularMarketPrice") is None:
        return None
    cache_price = float(info["regularMarketPrice"])

    def m(k, f=1):
        v = info.get(k)
        return round(v * f, 2) if v is not None else None

    # ── Annual statements (up to 5 years) ──
    def safe_stmt(attr):
        try:
            s = getattr(t, attr)
            return s if s is not None and not s.empty else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    inc  = safe_stmt("income_stmt")
    cf   = safe_stmt("cashflow")
    bs   = safe_stmt("balance_sheet")

    def row_series(df: pd.DataFrame, names: List[str]) -> pd.Series:
        for n in names:
            if n in df.index:
                return df.loc[n].sort_index().dropna()
        return pd.Series(dtype=float)

    def latest(series: pd.Series):
        return float(series.iloc[-1]) if not series.empty else None

    def to_list(series: pd.Series, n=5) -> List[Optional[float]]:
        vals = series.tail(n).tolist()
        return [float(v) if pd.notna(v) else None for v in vals]

    # Income items
    rev_s   = row_series(inc, ["Total Revenue","TotalRevenue","Operating Revenue"])
    ebit_s  = row_series(inc, ["EBIT","Operating Income","OperatingIncome"])
    ebitda_s= row_series(inc, ["EBITDA","Normalized EBITDA"])
    ni_s    = row_series(inc, ["Net Income","NetIncome","Net Income Common Stockholders"])
    dep_s   = row_series(inc, ["Depreciation","DepreciationAndAmortization",
                                "Reconciled Depreciation"])
    int_s   = row_series(inc, ["Interest Expense","InterestExpense"])

    # Cash flow items
    cfo_s   = row_series(cf,  ["Operating Cash Flow","Cash From Operations",
                                "Total Cash From Operating Activities"])
    fcf_s   = row_series(cf,  ["Free Cash Flow","FreeCashFlow"])
    capex_s = row_series(cf,  ["Capital Expenditure","CapitalExpenditures"])
    shares_s= row_series(cf,  ["Common Stock Issued","Stock Based Compensation"])

    # Balance sheet items
    debt_s  = row_series(bs,  ["Total Debt","Long Term Debt","LongTermDebt"])
    cash_s  = row_series(bs,  ["Cash And Cash Equivalents","Cash Cash Equivalents And Short Term Investments"])
    equity_s= row_series(bs,  ["Stockholders Equity","Total Stockholder Equity","CommonStockEquity"])
    recv_s  = row_series(bs,  ["Net Receivables","Accounts Receivable"])
    inv_s   = row_series(bs,  ["Inventory","Inventories"])
    assets_s= row_series(bs,  ["Total Assets"])

    # Share count from info (fallback)
    shares_out = info.get("sharesOutstanding") or 0

    # Market cap: fall back to shares x price when Yahoo omits marketCap
    _mcap_raw = info.get("marketCap") or (shares_out * cache_price if shares_out else 0)

    # Dividend yield in %: Yahoo returns a fraction in some yfinance versions and
    # a percent in others. Derive it from the rupee dividend where possible.
    _div_rate = info.get("trailingAnnualDividendRate") or info.get("dividendRate")
    if _div_rate and cache_price > 0:
        _div_yield = round(float(_div_rate) / cache_price * 100, 2)
    else:
        _dy = info.get("dividendYield")
        _div_yield = 0 if _dy is None else round(_dy * 100, 2) if _dy < 0.25 else round(float(_dy), 2)

    # Compute ROCE per year:  EBIT / Capital Employed  (CE = Total Assets - Current Liabilities)
    cl_s = row_series(bs, ["Current Liabilities","Total Current Liabilities"])
    roce_list: List[Optional[float]] = []
    if not ebit_s.empty and not assets_s.empty:
        for col in sorted(set(ebit_s.index) & set(assets_s.index)):
            try:
                ce = float(assets_s[col]) - (float(cl_s[col]) if col in cl_s.index else 0)
                if ce > 0:
                    roce_list.append(round(float(ebit_s[col]) / ce * 100, 1))
            except Exception:
                pass

    # Op margin per year
    op_margin_list: List[Optional[float]] = []
    if not ebit_s.empty and not rev_s.empty:
        for col in sorted(set(ebit_s.index) & set(rev_s.index)):
            try:
                r = float(rev_s[col])
                if r > 0:
                    op_margin_list.append(round(float(ebit_s[col]) / r * 100, 1))
            except Exception:
                pass

    # EBITDA margin
    ebitda_margin_list: List[Optional[float]] = []
    if not ebitda_s.empty and not rev_s.empty:
        for col in sorted(set(ebitda_s.index) & set(rev_s.index)):
            try:
                r = float(rev_s[col])
                if r > 0:
                    ebitda_margin_list.append(round(float(ebitda_s[col]) / r * 100, 1))
            except Exception:
                pass

    # Revenue list
    rev_list = to_list(rev_s)

    # PAT list
    ni_list = to_list(ni_s)

    # CFO list
    cfo_list = to_list(cfo_s)

    # FCF list
    fcf_list = to_list(fcf_s)

    # Debt list
    debt_list = to_list(debt_s)

    # Equity list
    equity_list = to_list(equity_s)

    # Working capital proxy: Receivables / Revenue
    recv_list  = to_list(recv_s)
    inv_list   = to_list(inv_s)

    # Interest coverage
    int_exp = latest(int_s)
    ebit_lat = latest(ebit_s)
    interest_coverage = None
    if int_exp and ebit_lat and int_exp != 0:
        interest_coverage = round(abs(ebit_lat / int_exp), 1)

    return {
        # ── Identity ──
        "ticker":        ticker.replace(".NS", ""),
        "yticker":       ticker,
        "name":          (info.get("longName") or ticker)[:50],
        "sector":        info.get("sector", "N/A"),
        "industry":      info.get("industry", "N/A"),
        "biz_summary":   (info.get("longBusinessSummary") or "")[:400],
        # ── Cache metadata (stripped before scoring) ──
        "_cache_price":  round(cache_price, 4),
        "_cached_at":    datetime.now().isoformat(timespec="seconds"),
        # ── Price-dependent ratios AT CACHE-TIME PRICE ──
        #    (rescaled to the live price in _assemble_record)
        "mcap_cr":       round(_mcap_raw / 1e7, 0),
        "beta":          m("beta"),
        "pe":            m("trailingPE"),
        "forward_pe":    m("forwardPE"),
        "pb":            m("priceToBook"),
        "div_yield":     _div_yield,
        "cash_latest":   latest(cash_s),
        # ── Standard single-year fundamentals ──
        "roe":           m("returnOnEquity", 100),
        "roa":           m("returnOnAssets", 100),
        "de":            round(info["debtToEquity"] / 100, 2) if info.get("debtToEquity") else None,
        "current_ratio": m("currentRatio"),
        "op_margin":     m("operatingMargins", 100),
        "profit_margin": m("profitMargins", 100),
        # ── QUICK WIN #4: Self-computed PAT CAGR replaces unreliable Yahoo earningsGrowth
        # Yahoo earningsGrowth is missing for ~40% NSE stocks & distorted by one-time items
        "eps_growth":    _compute_pat_cagr(ni_s),    # self-computed 3Y PAT CAGR
        "rev_growth":    _compute_rev_cagr(rev_s),   # self-computed 3Y revenue CAGR
        "eps_growth_yoy": _compute_yoy(ni_s),        # single-year fallback for PEG
        "rev_growth_yoy": m("revenueGrowth", 100),   # kept for quick single-yr reference
        "fcf":           info.get("freeCashflow"),
        "interest_coverage": interest_coverage,
        "shares_out":    shares_out,
        # ── Multi-year series (lists, oldest→newest) ──
        "roce_list":          roce_list,
        "op_margin_list":     op_margin_list,
        "ebitda_margin_list": ebitda_margin_list,
        "rev_list":           rev_list,
        "ni_list":            ni_list,
        "cfo_list":           cfo_list,
        "fcf_list":           fcf_list,
        "debt_list":          debt_list,
        "equity_list":        equity_list,
        "recv_list":          recv_list,
        "inv_list":           inv_list,
        # ── Data-not-available fields (Screener.in needed) ──
        "promoter_pledge_pct":   None,   # N/A — requires Screener.in
        "promoter_stake_chg":    None,   # N/A — requires Screener.in
        "auditor_change":        None,   # N/A — requires Screener.in / BSE filing
        "related_party_concern": None,   # N/A — requires annual report analysis
        # ── New fields for four-engine upgrade ──
        "held_pct_insiders":       m("heldPercentInsiders", 100),
        "held_pct_institutions":   m("heldPercentInstitutions", 100),
        "payout_ratio":            m("payoutRatio", 100),
        "employees":               info.get("fullTimeEmployees"),
        "trailing_eps":            m("trailingEps"),
        "forward_eps":             m("forwardEps"),
        "eps_list":                to_list(ni_s),   # annual PAT as EPS proxy
        "capex_list":              to_list(capex_s),
        "rd_pct":                  _rd_pct(inc, rev_s),
    }


# ══════════════════════════════════════════════════════════════
#  v7.4 — FUNDAMENTALS CACHE  (screener_cache/fundamentals/)
#  Statements change quarterly; caching them for FUND_CACHE_DAYS
#  turns a multi-hour daily run into a batch price download plus
#  cache reads. Delete the folder (or lower the TTL in config)
#  to force a full refetch.
# ══════════════════════════════════════════════════════════════

def _fund_cache_path(ticker: str) -> str:
    return os.path.join(FUND_CACHE_DIR, ticker.replace(".", "_") + ".json")

def _load_cached_fundamentals(ticker: str) -> Tuple[Optional[Dict], str]:
    """
    Returns (fundamentals_dict | None, status):
      "hit"  — fresh cached fundamentals returned
      "dead" — ticker recently failed a full fetch; skip this run
      "miss" — no usable cache; caller must fetch
    """
    path = _fund_cache_path(ticker)
    if not os.path.exists(path):
        return None, "miss"
    age_days = (time.time() - os.path.getmtime(path)) / 86400
    try:
        with open(path, "r", encoding="utf-8") as fh:
            d = json.load(fh)
    except Exception:
        return None, "miss"
    if d.get("_dead"):
        return (None, "dead") if age_days < FAIL_CACHE_DAYS else (None, "miss")
    if age_days < FUND_CACHE_DAYS:
        return d, "hit"
    return None, "miss"

def _save_fund_cache(ticker: str, d: Dict) -> None:
    try:
        with open(_fund_cache_path(ticker), "w", encoding="utf-8") as fh:
            json.dump(d, fh)
    except Exception:
        pass  # cache is best-effort; never break a run over it

def _fetch_and_cache_fundamentals(ticker: str) -> Optional[Dict]:
    """v8: this is only called for tickers that have live prices, so a failed
    fetch is almost always Yahoo rate-limiting, not a dead symbol. Fall back to
    the last good cache (any age) and never overwrite it with a "dead" marker."""
    r = with_retry(_fetch_fundamentals, ticker)
    if r:
        _save_fund_cache(ticker, r)
        return r
    path = _fund_cache_path(ticker)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                old = json.load(fh)
            if not old.get("_dead"):
                old["_stale"] = True
                return old
        except Exception:
            pass
    else:
        _save_fund_cache(ticker, {"_dead": True})
    return None


# ══════════════════════════════════════════════════════════════
#  v7.4 — BATCHED PRICE DOWNLOAD
#  One yf.download per PRICE_BATCH_SIZE tickers replaces thousands
#  of individual t.history() calls. Prices are always live — only
#  fundamentals are cached.
# ══════════════════════════════════════════════════════════════

def _px_metrics(sub: pd.DataFrame) -> Dict:
    """Return / trend / risk / liquidity metrics from one ticker's daily bars."""
    out: Dict[str, Any] = {}
    try:
        cv_ = sub[["Close", "Volume"]].dropna()
        c = cv_["Close"].values.astype(float)
        v = cv_["Volume"].values.astype(float)
        n = len(c)
        if n < 2:
            return out
        last = c[-1]
        def ret(d):
            return round((last / c[-1 - d] - 1) * 100, 1) if n > d and c[-1 - d] > 0 else None
        out["r1m"], out["r3m"], out["r6m"] = ret(21), ret(63), ret(126)
        if n >= 230 and c[0] > 0:
            out["r12m"]  = round((last / c[0] - 1) * 100, 1)
            out["r12_1"] = round((c[-22] / c[0] - 1) * 100, 1)   # 12M return skipping the last month
        if n >= 50:
            out["dma50"] = round(float(c[-50:].mean()), 2)
        if n >= 200:
            out["dma200"] = round(float(c[-200:].mean()), 2)
            out["vs_dma200"] = round((last / out["dma200"] - 1) * 100, 1)
        if n >= 45:
            lr = np.diff(np.log(c[-64:]))
            out["vol_ann"] = round(float(np.std(lr) * math.sqrt(252) * 100), 1)
        tv = c[-20:] * v[-20:]
        out["traded_cr_20d"] = round(float(np.median(tv)) / 1e7, 2)
        out["history_days"] = n
        idx = np.linspace(0, n - 1, min(n, 32)).astype(int)
        out["spark"] = [round(float(c[i]), 2) for i in idx]
    except Exception:
        pass
    try:
        out["tech"] = _tech_indicators(sub)
    except Exception:
        out["tech"] = {}
    return out


def _ema(x: np.ndarray, span: int) -> np.ndarray:
    return pd.Series(x).ewm(span=span, adjust=False).mean().values


def _wilder(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(alpha=1.0 / n, adjust=False).mean().values


def _tech_indicators(sub: pd.DataFrame) -> Dict:
    """Raw technical indicators from one ticker's daily OHLCV bars (1Y)."""
    df = sub[["High", "Low", "Close", "Volume"]].dropna()
    t: Dict[str, Any] = {}
    n = len(df)
    if n < 60:
        return t
    h = df["High"].values.astype(float)
    l = df["Low"].values.astype(float)
    c = df["Close"].values.astype(float)
    v = df["Volume"].values.astype(float)
    last = c[-1]

    # Trend
    ema20 = _ema(c, 20)
    t["ema20"] = round(float(ema20[-1]), 2)
    t["ema20_rising"] = bool(ema20[-1] > ema20[-6])
    if n >= 50:
        d50 = pd.Series(c).rolling(50).mean().values
        t["dma50_rising"] = bool(d50[-1] > d50[-11])
    if n >= 220:
        d200 = pd.Series(c).rolling(200).mean().values
        t["dma200_slope"] = round(float((d200[-1] / d200[-21] - 1) * 100), 2)  # % over 20 sessions

    # RSI-14 (Wilder)
    diff = np.diff(c)
    up, dn = np.clip(diff, 0, None), np.clip(-diff, 0, None)
    au, ad = _wilder(up, 14)[-1], _wilder(dn, 14)[-1]
    t["rsi14"] = round(float(100.0 if ad == 0 else 100 - 100 / (1 + au / ad)), 1)

    # MACD 12/26/9
    macd = _ema(c, 12) - _ema(c, 26)
    sig = _ema(macd, 9)
    hist = macd - sig
    t["macd_above_signal"] = bool(hist[-1] > 0)
    t["macd_hist_rising"] = bool(hist[-1] > hist[-4])
    t["macd_above_zero"] = bool(macd[-1] > 0)

    # ATR-14 and ADX/DMI-14
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    atr = _wilder(tr, 14)
    t["atr14"] = round(float(atr[-1]), 2)
    t["atr_pct"] = round(float(atr[-1] / last * 100), 2) if last else None
    upm = np.diff(h, prepend=h[0]); dnm = -np.diff(l, prepend=l[0])
    pdm = np.where((upm > dnm) & (upm > 0), upm, 0.0)
    mdm = np.where((dnm > upm) & (dnm > 0), dnm, 0.0)
    atr_s = np.where(atr == 0, np.nan, atr)
    pdi = 100 * _wilder(pdm, 14) / atr_s
    mdi = 100 * _wilder(mdm, 14) / atr_s
    dx = 100 * np.abs(pdi - mdi) / np.where((pdi + mdi) == 0, np.nan, pdi + mdi)
    adx = pd.Series(dx).ewm(alpha=1 / 14, adjust=False).mean().values
    if not np.isnan(adx[-1]):
        t["adx14"] = round(float(adx[-1]), 1)
        t["plus_di_above"] = bool(pdi[-1] > mdi[-1])

    # Volume: up-day vs down-day volume (50 sessions), 20d vs 50d average
    w = min(50, n - 1)
    chg = np.diff(c[-w - 1:]); vv = v[-w:]
    upv, dnv = vv[chg > 0].sum(), vv[chg < 0].sum()
    t["updown_vol"] = round(float(upv / dnv), 2) if dnv > 0 else None
    v50 = v[-50:].mean()
    t["vol_20_50"] = round(float(v[-20:].mean() / v50), 2) if v50 > 0 else None

    # Structure: 55-day breakout, extension vs 50-DMA, 20-day swing low
    t["high_55d"] = round(float(h[-56:-1].max()), 2)
    t["near_55d_high"] = bool(last >= 0.98 * h[-56:-1].max())
    t["low_20d"] = round(float(l[-20:].min()), 2)
    if n >= 50 and atr[-1] > 0:
        t["ext_atr_50"] = round(float((last - c[-50:].mean()) / atr[-1]), 2)
    return t


def fetch_price_batch(tickers: List[str]) -> Dict[str, Dict]:
    """Returns {ticker: {price, high_52w, low_52w, avg_vol}} for every
    ticker with at least one valid close in the past year."""
    px: Dict[str, Dict] = {}
    if not tickers:
        return px
    n_chunks = math.ceil(len(tickers) / PRICE_BATCH_SIZE)
    for ci in range(n_chunks):
        chunk = tickers[ci * PRICE_BATCH_SIZE:(ci + 1) * PRICE_BATCH_SIZE]
        df = None
        for attempt in range(RETRY_ATTEMPTS):
            try:
                df = yf.download(chunk, period="1y", group_by="ticker",
                                 threads=True, progress=False,
                                 auto_adjust=False)
                if df is not None and not df.empty:
                    break
            except Exception:
                df = None
            if attempt < RETRY_ATTEMPTS - 1:
                time.sleep(RETRY_BACKOFF * (2 ** attempt))
        if df is None or df.empty:
            log.warning(f"  price batch {ci+1}/{n_chunks}: download failed — "
                        f"{len(chunk)} tickers skipped this run")
            continue
        multi = isinstance(df.columns, pd.MultiIndex)
        for tkr in chunk:
            try:
                sub = df[tkr] if multi else df
                closes = sub["Close"].dropna()
                if closes.empty:
                    continue
                highs = sub["High"].dropna()
                lows  = sub["Low"].dropna()
                vols  = sub["Volume"].dropna()
                if highs.empty or lows.empty:
                    continue
                px[tkr] = {
                    "price":    float(closes.iloc[-1]),
                    "high_52w": float(highs.max()),
                    "low_52w":  float(lows.min()),
                    "avg_vol":  float(vols.mean()) if not vols.empty else 0.0,
                }
                px[tkr].update(_px_metrics(sub))
            except Exception:
                continue
        log.info(f"  price batch {ci+1}/{n_chunks} done — "
                 f"{len(px)} tickers with data so far")
    return px


def _assemble_record(fund: Dict, px: Dict) -> Optional[Dict]:
    """
    Merge cached fundamentals with today's batch prices.
    Rescales price-dependent ratios from cache-time price to live
    price, so a 7-day-old cache still produces today's PE/PB/mcap:
        ratio = live / cache-time price
        PE, PB, forward PE, mcap  × ratio
        dividend yield            ÷ ratio
    """
    s = {k: v for k, v in fund.items() if not k.startswith("_")}
    s["stale_fundamentals"] = bool(fund.get("_stale"))
    price    = px["price"]
    high_52w = px["high_52w"]
    low_52w  = px["low_52w"]

    s["price"]           = round(price, 2)
    s["high_52w"]        = round(high_52w, 2)
    s["low_52w"]         = round(low_52w, 2)
    s["pct_from_low"]    = round((price - low_52w) / low_52w * 100, 1) if low_52w else 0
    s["pct_from_high"]   = round((high_52w - price) / high_52w * 100, 1) if high_52w else 0
    s["daily_traded_cr"] = round(px.get("avg_vol", 0.0) * price / 1e7, 1)
    for _k in ("r1m", "r3m", "r6m", "r12m", "r12_1", "dma50", "dma200", "vs_dma200",
               "vol_ann", "traded_cr_20d", "history_days", "spark", "tech"):
        s[_k] = px.get(_k)
    if s.get("traded_cr_20d") is not None:
        s["daily_traded_cr"] = s["traded_cr_20d"]     # 20-day median is harder to distort than a 1Y mean
    s["cached_at"] = fund.get("_cached_at")

    cache_price = fund.get("_cache_price")
    if cache_price and price and cache_price > 0:
        ratio = price / cache_price
        if abs(ratio - 1.0) > 0.001:          # skip no-op rescale
            for k in ("pe", "forward_pe", "pb"):
                if s.get(k) is not None:
                    s[k] = round(s[k] * ratio, 2)
            if s.get("mcap_cr"):
                s["mcap_cr"] = round(s["mcap_cr"] * ratio, 0)
            if s.get("div_yield"):
                s["div_yield"] = round(s["div_yield"] / ratio, 2)
    return s

# ══════════════════════════════════════════════════════════════
#  QUICK WIN #5: DATA VALIDATION BOUNDS CHECK
#  Prevents garbage Yahoo Finance values from corrupting scores.
#  Called on every fetched record before scoring begins.
# ══════════════════════════════════════════════════════════════

_VALIDATION_BOUNDS: Dict[str, tuple] = {
    # field: (min, max, replace_with_none_if_oob)
    "pe":            (0.1,   500,  True),
    "forward_pe":    (0.1,   500,  True),
    "pb":            (0.01,  200,  True),
    "roe":           (-60.0, 120.0, False),   # clamp, not None — negative ROE is valid
    "roa":           (-50.0, 80.0,  False),
    "op_margin":     (-100,  90,   False),
    "profit_margin": (-200,  90,   False),
    "eps_growth":    (-80,   200,  False),
    "rev_growth":    (-80,   200,  False),
    "de":            (0,     50,   True),     # D/E > 50 = data error, not real
    "current_ratio": (0.01,  50,   True),
    "div_yield":     (0,     30,   True),
    "beta":          (-3,    10,   False),
    "mcap_cr":       (0.01,  2000000, True),
}

_VALIDATION_FLAGS: Dict[str, int] = {}  # ticker → count of anomalies caught

def validate_stock_data(s: Dict) -> Dict:
    """
    Sanity-check all numeric fields against institutional bounds.
    Replaces out-of-range values with None (or clamps where appropriate).
    Logs anomalies for review without crashing.
    Returns the cleaned dict.
    """
    ticker = s.get("ticker", "UNK")
    anomalies = []

    for field, (lo, hi, use_none) in _VALIDATION_BOUNDS.items():
        val = s.get(field)
        if val is None:
            continue
        try:
            fval = float(val)
        except (TypeError, ValueError):
            s[field] = None
            continue

        if not math.isfinite(fval):
            s[field] = None
            anomalies.append(f"{field}=non-finite({val})")
            continue

        if fval < lo or fval > hi:
            if use_none:
                s[field] = None
                anomalies.append(f"{field}={fval:.2f} OOB[{lo},{hi}]→None")
            else:
                clamped = max(lo, min(hi, fval))
                s[field] = round(clamped, 2)
                anomalies.append(f"{field}={fval:.2f} OOB→clamped {clamped:.2f}")

    # Multi-year list validation: remove non-finite entries
    for list_field in ("roce_list", "op_margin_list", "rev_list", "ni_list",
                        "cfo_list", "fcf_list", "debt_list", "equity_list",
                        "recv_list", "inv_list", "capex_list", "eps_list"):
        lst = s.get(list_field)
        if lst is None:
            continue
        cleaned = []
        for v in lst:
            if v is None:
                cleaned.append(None)
            else:
                try:
                    fv = float(v)
                    cleaned.append(fv if math.isfinite(fv) else None)
                except (TypeError, ValueError):
                    cleaned.append(None)
        s[list_field] = cleaned

    if anomalies:
        _VALIDATION_FLAGS[ticker] = len(anomalies)
        log.debug(f"  VALIDATION [{ticker}]: {'; '.join(anomalies)}")

    return s

def fetch_one_stock(ticker: str) -> Optional[Dict]:
    """Single-ticker path (pre-flight check / debugging).
    Uses the same fundamentals cache; price via an individual
    history call since one ticker doesn't warrant a batch."""
    fund, status = _load_cached_fundamentals(ticker)
    if status == "dead":
        return None
    if fund is None:
        fund = _fetch_and_cache_fundamentals(ticker)
    if fund is None:
        return None

    def _hist():
        h = yf.Ticker(ticker).history(period="1y")
        return h if h is not None and not h.empty else None

    hist = with_retry(_hist)
    if hist is None:
        return None
    px = {
        "price":    float(hist["Close"].iloc[-1]),
        "high_52w": float(hist["High"].max()),
        "low_52w":  float(hist["Low"].min()),
        "avg_vol":  float(hist["Volume"].mean()),
    }
    return _assemble_record(fund, px)


def fetch_universe(tickers: List[str]) -> Tuple[List[Dict], List[str]]:
    """
    v7.4 two-phase fetch:
      Phase 1 — batched 1Y price download for the whole universe
                (defines which tickers are live; prices always fresh)
      Phase 2 — fundamentals from cache where fresh (≤FUND_CACHE_DAYS),
                network only for misses; dead tickers negative-cached
    Then assemble records (live price + cached fundamentals, ratios
    rescaled) and run QW#5 bounds validation — output shape is
    identical to the pre-v7.4 fetch.
    """
    out: List[Dict] = []
    failed: List[str] = []
    total = len(tickers)
    start = time.time()

    # ── Phase 1: batched price download ──────────────────────────
    log.info(f"Phase 1/2 — batched 1Y price download for {total} tickers "
             f"({PRICE_BATCH_SIZE}/request)…")
    px_map = fetch_price_batch(tickers)
    live  = [t for t in tickers if t in px_map]
    no_px = [t for t in tickers if t not in px_map]
    failed.extend(no_px)
    log.info(f"Prices OK for {len(live)}; {len(no_px)} without price data "
             f"({(time.time()-start)/60:.1f}m elapsed)")

    # ── Liquidity pre-filter: don't spend Yahoo calls on untradeable names ──
    min_tv  = cfg("universe.min_traded_cr", 0.5)
    min_px  = cfg("universe.min_price", 10)
    before  = len(live)
    live = [t for t in live
            if (px_map[t].get("traded_cr_20d") or 0) >= min_tv and px_map[t]["price"] >= min_px]
    log.info(f"Liquidity filter (≥₹{min_tv}cr/day median, price ≥₹{min_px}): "
             f"{len(live)} kept, {before - len(live)} dropped")

    # ── Phase 2: fundamentals — cache first, network for misses ──
    fund_map: Dict[str, Dict] = {}
    to_fetch: List[str] = []
    hits = dead = 0
    for t in live:
        f, status = _load_cached_fundamentals(t)
        if status == "hit":
            fund_map[t] = f
            hits += 1
        elif status == "dead":
            dead += 1
            failed.append(t)
        else:
            to_fetch.append(t)
    log.info(f"Phase 2/2 — fundamentals: {hits} from cache "
             f"(≤{FUND_CACHE_DAYS}d old), {dead} known-dead skipped, "
             f"{len(to_fetch)} to fetch "
             f"(×{MAX_WORKERS} workers, {PER_TICKER_TIMEOUT}s timeout)…")

    if to_fetch:
        p2_start = time.time()
        n_fetch = len(to_fetch)
        fetch_fail = 0
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            futs = {ex.submit(_fetch_and_cache_fundamentals, t): t
                    for t in to_fetch}
            done = 0
            for fu in as_completed(futs):
                done += 1
                t = futs[fu]
                try:
                    r = fu.result()
                    if r:
                        fund_map[t] = r
                    else:
                        failed.append(t)
                        fetch_fail += 1
                except Exception:
                    failed.append(t)
                    fetch_fail += 1
                if done % PROGRESS_EVERY == 0 or done == n_fetch:
                    elapsed = time.time() - p2_start
                    eta  = (elapsed / done) * (n_fetch - done) if done else 0
                    rate = done / elapsed * 60 if elapsed > 0 else 0
                    log.info(f"[{done:>4}/{n_fetch}]  ok={len(fund_map):>4}  "
                             f"fail={fetch_fail:>4}  {rate:.0f}/min  "
                             f"elapsed={elapsed/60:.1f}m  eta={eta/60:.1f}m")

    # ── Assemble: fresh batch prices + fundamentals ──────────────
    for t, fund in fund_map.items():
        try:
            rec = _assemble_record(fund, px_map[t])
            if rec:
                out.append(validate_stock_data(rec))   # QW#5: bounds validation
            else:
                failed.append(t)
        except Exception:
            failed.append(t)

    log.info(f"Fetch complete: {len(out)} ok, {len(failed)} failed in "
             f"{(time.time()-start)/60:.1f}m  "
             f"(fundamentals cache: {hits} hits, {len(to_fetch)} fetched, "
             f"{dead} dead-skipped)")
    return out, failed
# ══════════════════════════════════════════════════════════════

def valid(lst: List) -> List[float]:
    """Return non-None, finite values from a list."""
    return [float(x) for x in lst if x is not None and math.isfinite(float(x))]

def sn(x, default: float = 0.0) -> float:
    """
    Safe Number: converts any value to float, returning `default` for None/NaN.
    Use instead of `s.get("field", 0)` for fields that validate_stock_data
    can set to None (pe, roe, de, mcap_cr, eps_growth, etc.).
    Example: sn(s.get("pe")) instead of s.get("pe", 0)
    """
    if x is None:
        return default
    try:
        f = float(x)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default

def num(x) -> Optional[float]:
    """Like sn() but keeps "unknown" as None, so a missing value is never
    mistaken for a real zero (zero debt, zero interest cover...)."""
    if x is None:
        return None
    try:
        f = float(x)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None

_LENDER_WORDS = ("bank", "credit services", "mortgage", "insurance",
                 "financial conglomerate", "consumer finance", "lending")

def is_lender(s: Dict) -> bool:
    """Banks, NBFCs, housing finance, insurers: leverage and operating cash
    flow mean something different, so they get their own rules."""
    if (s.get("sector") or "") != "Financial Services":
        return False
    ind = (s.get("industry") or "").lower()
    return any(w in ind for w in _LENDER_WORDS)

def yoy_list(lst: List) -> List[float]:
    v = valid(lst)
    return [(v[i] - v[i-1]) / abs(v[i-1]) for i in range(1, len(v)) if v[i-1] not in (0, None)]

def growth_vol(lst: List, clip: float = 2.0) -> Optional[float]:
    """Std-dev of year-on-year growth. A steady 20% grower scores ~0; a
    company that swings between +60% and -30% scores high."""
    g = [max(-clip, min(clip, x)) for x in yoy_list(lst)]
    return round(float(np.std(g)), 3) if len(g) >= 2 else None

def data_quality(s: Dict) -> Tuple[int, List[str]]:
    """Share of the inputs the engines rely on that are actually present."""
    lender = is_lender(s)
    checks = [
        ("P/E", num(s.get("pe")) is not None),
        ("P/B", num(s.get("pb")) is not None),
        ("ROE", num(s.get("roe")) is not None),
        ("market cap", (num(s.get("mcap_cr")) or 0) > 0),
        ("3+ yrs revenue", len(valid(s.get("rev_list", []))) >= 3),
        ("3+ yrs profit", len(valid(s.get("ni_list", []))) >= 3),
        ("6M price history", s.get("r6m") is not None),
        ("200-DMA", s.get("dma200") is not None),
    ]
    if not lender:
        checks += [
            ("D/E", num(s.get("de")) is not None or len(valid(s.get("debt_list", []))) > 0),
            ("operating margin", num(s.get("op_margin")) is not None),
            ("3+ yrs cash flow", len(valid(s.get("cfo_list", []))) >= 3),
            ("ROCE history", len(valid(s.get("roce_list", []))) >= 2),
        ]
    missing = [name for name, ok in checks if not ok]
    score = round((len(checks) - len(missing)) / len(checks) * 100)
    if s.get("stale_fundamentals"):
        missing.append("fundamentals from an old cache")
        score = max(0, score - 10)
    return score, missing

def pct_change(lst: List) -> Optional[float]:
    v = valid(lst)
    if len(v) < 2 or v[0] == 0: return None
    return round((v[-1] - v[0]) / abs(v[0]) * 100, 1)

def cagr(lst: List) -> Optional[float]:
    v = valid(lst)
    if len(v) < 2 or v[0] <= 0 or v[-1] <= 0: return None
    years = len(v) - 1
    return round(((v[-1] / v[0]) ** (1 / years) - 1) * 100, 1)

def cv(lst: List) -> Optional[float]:
    """Coefficient of variation (std / mean). Lower = more stable."""
    v = valid(lst)
    if len(v) < 2: return None
    mn = np.mean(v)
    if mn == 0: return None
    return round(float(np.std(v) / abs(mn)), 3)

def trend_slope(lst: List) -> Optional[float]:
    """Linear regression slope, normalised by mean. Positive = improving trend."""
    v = valid(lst)
    if len(v) < 3: return None
    x = np.arange(len(v))
    slope = float(np.polyfit(x, v, 1)[0])
    mn = abs(np.mean(v))
    return round(slope / mn if mn else 0, 3)

def detect_tailwinds(s: Dict) -> List[Dict]:
    out = []
    industry = (s.get("industry") or "").lower()
    tk = s.get("ticker", "")
    for tw in TAILWINDS:
        if tk in tw["ticker_hints"]: out.append(tw); continue
        if any(kw in industry for kw in tw["industry_keywords"]): out.append(tw)
    return out

# ══════════════════════════════════════════════════════════════
#  ENGINE 1: BUSINESS DURABILITY SCORE  (0–100)
# ══════════════════════════════════════════════════════════════

def _lender_roe_series(s: Dict) -> List[float]:
    ni, eq = valid(s.get("ni_list", [])), valid(s.get("equity_list", []))
    k = min(len(ni), len(eq))
    return [ni[-k + i] / eq[-k + i] * 100 for i in range(k) if eq[-k + i] > 0] if k else []

def _lender_durability(s: Dict) -> Tuple[int, Dict]:
    """Durability for banks / NBFCs / insurers: return on equity, return on
    assets and profit consistency. ROCE, margins and FCF are not meaningful."""
    d: Dict[str, Any] = {"lender_mode": True, "roce_avg": None, "margin_avg": None,
                         "fcf_positive_years": None,
                         "promoter_pledge": "Data N/A — requires Screener.in",
                         "buyback_history": "Data N/A — requires Screener.in"}
    pts = 0
    roe_l = _lender_roe_series(s)
    roe_avg = float(np.mean(roe_l)) if roe_l else num(s.get("roe"))
    if roe_avg is not None:
        pts += 30 if roe_avg >= 16 else 23 if roe_avg >= 13 else 15 if roe_avg >= 10 else 7 if roe_avg >= 6 else 0
        d["roe_avg"] = round(roe_avg, 1)
    if len(roe_l) >= 3:
        tr = trend_slope(roe_l) or 0
        pts += 10 if tr > 0.03 else 6 if tr > -0.03 else 0
        d["roce_trend"] = "Improving" if tr > 0.03 else "Flat" if tr > -0.03 else "Declining"
        if (cv(roe_l) or 1) < 0.25: pts += 8
    roa = num(s.get("roa"))
    if roa is not None:
        pts += 17 if roa >= 1.8 else 13 if roa >= 1.2 else 8 if roa >= 0.8 else 3 if roa > 0 else 0
        d["roa"] = roa
    ni = valid(s.get("ni_list", []))
    if ni:
        pos = sum(1 for x in ni if x > 0)
        pts += 15 if pos == len(ni) else 8 if pos >= len(ni) - 1 else 0
        gv = growth_vol(ni)
        if gv is not None:
            pts += 12 if gv < 0.20 else 7 if gv < 0.40 else 2 if gv < 0.70 else 0
        d["profit_years"] = f"{pos}/{len(ni)}"
    div = sn(s.get("div_yield"))
    pts += 8 if div >= 1.5 else 4 if div > 0 else 0
    d["div_yield"] = div
    total = max(0, min(100, pts))
    d["total"] = total
    return total, d

def _lender_cashflow(s: Dict) -> Tuple[int, Dict]:
    """Earnings-quality proxy for lenders. Operating cash flow of a bank is
    dominated by loan growth, so CFO/PAT and FCF tests are skipped."""
    d: Dict[str, Any] = {"lender_mode": True, "cfo_pat_avg": None, "fcf_margin_avg": None,
                         "cfo_positive_pct": None, "accrual_ratio_avg": None,
                         "receivable_anomaly": None}
    flags: List[str] = []
    score = 0
    roa, roe = num(s.get("roa")), num(s.get("roe"))
    if roa is not None:
        score += 30 if roa >= 1.5 else 22 if roa >= 1.0 else 12 if roa >= 0.6 else 4 if roa > 0 else 0
        if roa < 0.4: flags.append("Return on assets below 0.4% — thin buffer against credit losses")
    if roe is not None:
        score += 30 if roe >= 15 else 22 if roe >= 12 else 12 if roe >= 8 else 0
    ni = valid(s.get("ni_list", []))
    if ni:
        pos = sum(1 for x in ni if x > 0)
        score += 20 if pos == len(ni) else 10 if pos >= len(ni) - 1 else 0
        if pos < len(ni): flags.append("Loss-making year in the last five")
        gv = growth_vol(ni)
        if gv is not None:
            score += 20 if gv < 0.25 else 12 if gv < 0.50 else 4
    score = max(0, min(100, score))
    d["total"] = score; d["flags"] = flags
    return score, d


def engine_durability(s: Dict) -> Tuple[int, Dict]:
    """
    Measures long-term business quality across 6 dimensions.
    Sources: multi-year annual statements from Yahoo Finance.
    """
    weights = cfg("durability_weights",
                  {"roce_quality":25,"margin_quality":20,"fcf_quality":20,
                   "balance_sheet":15,"working_capital":10,"shareholder_friendliness":10})
    detail = {}
    if is_lender(s):
        return _lender_durability(s)

    # A. ROCE QUALITY (25 pts)
    pts = 0
    roce = valid(s.get("roce_list", []))
    if roce:
        avg_roce = np.mean(roce)
        roce_cv  = cv(roce) or 1.0
        roce_trend = trend_slope(roce) or 0
        if avg_roce >= 20: pts += 12
        elif avg_roce >= 15: pts += 9
        elif avg_roce >= 10: pts += 5
        # Stability bonus (low CV = stable)
        if roce_cv < 0.15: pts += 7
        elif roce_cv < 0.30: pts += 4
        elif roce_cv < 0.50: pts += 2
        # Trend bonus
        if roce_trend > 0.05: pts += 6
        elif roce_trend > 0: pts += 3
        elif roce_trend < -0.1: pts -= 5   # collapsing ROCE penalty
        detail["roce_avg"] = round(float(avg_roce), 1)
        detail["roce_stability"] = "High" if roce_cv < 0.15 else "Medium" if roce_cv < 0.30 else "Low"
        detail["roce_trend"] = "Improving" if roce_trend > 0.05 else "Flat" if roce_trend > -0.05 else "Declining"
    else:
        detail["roce_avg"] = None
    score_roce = max(0, min(25, pts))
    detail["score_roce"] = score_roce

    # B. MARGIN QUALITY (20 pts)
    pts = 0
    margins = valid(s.get("ebitda_margin_list", []) or s.get("op_margin_list", []))
    if margins:
        avg_margin = np.mean(margins)
        margin_cv  = cv(margins) or 1.0
        margin_trend = trend_slope(margins) or 0
        if avg_margin >= 25: pts += 8
        elif avg_margin >= 15: pts += 6
        elif avg_margin >= 10: pts += 4
        elif avg_margin >= 5: pts += 2
        if margin_cv < 0.15: pts += 6
        elif margin_cv < 0.30: pts += 3
        if margin_trend > 0.05: pts += 6
        elif margin_trend > 0: pts += 3
        elif margin_trend < -0.10: pts -= 4
        detail["margin_avg"] = round(float(avg_margin), 1)
        detail["margin_stability"] = "High" if margin_cv < 0.15 else "Medium" if margin_cv < 0.30 else "Low"
        detail["margin_trend"] = "Expanding" if margin_trend > 0.05 else "Flat" if margin_trend > -0.05 else "Contracting"
    else:
        detail["margin_avg"] = None
    score_margin = max(0, min(20, pts))
    detail["score_margin"] = score_margin

    # C. FCF QUALITY (20 pts)
    pts = 0
    cfo_l = valid(s.get("cfo_list", []))
    fcf_l = valid(s.get("fcf_list", []))
    ni_l  = valid(s.get("ni_list", []))
    if cfo_l and ni_l:
        # CFO vs PAT — positive CFO / PAT ratio is key
        cfo_pat_pairs = [(cfo_l[i], ni_l[i]) for i in range(min(len(cfo_l), len(ni_l)))
                         if ni_l[i] and ni_l[i] != 0]
        if cfo_pat_pairs:
            ratios = [c / p for c, p in cfo_pat_pairs if p != 0]
            avg_ratio = np.mean(ratios)
            if avg_ratio >= 0.9: pts += 10
            elif avg_ratio >= 0.7: pts += 7
            elif avg_ratio >= 0.5: pts += 4
            elif avg_ratio < 0.3: pts -= 5   # aggressive accrual risk
            detail["cfo_pat_ratio_avg"] = round(float(avg_ratio), 2)
    if fcf_l:
        positive_fcf_yrs = sum(1 for x in fcf_l if x > 0)
        total_fcf_yrs = len(fcf_l)
        if positive_fcf_yrs == total_fcf_yrs: pts += 10
        elif positive_fcf_yrs >= total_fcf_yrs * 0.75: pts += 7
        elif positive_fcf_yrs >= total_fcf_yrs * 0.5: pts += 4
        detail["fcf_positive_years"] = f"{positive_fcf_yrs}/{total_fcf_yrs}"
        fcf_trend = trend_slope(fcf_l) or 0
        if fcf_trend > 0: pts += 3
        detail["fcf_trend"] = "Improving" if fcf_trend > 0 else "Declining"
    else:
        detail["fcf_positive_years"] = None
    score_fcf = max(0, min(20, pts))
    detail["score_fcf"] = score_fcf

    # D. BALANCE SHEET QUALITY (15 pts)
    pts = 0
    debt_l   = valid(s.get("debt_list", []))
    equity_l = valid(s.get("equity_list", []))
    if debt_l and equity_l:
        de_ratios = [d / e for d, e in zip(debt_l[-4:], equity_l[-4:]) if e > 0]
        if de_ratios:
            latest_de = de_ratios[-1]
            if latest_de < 0.3: pts += 8
            elif latest_de < 0.7: pts += 5
            elif latest_de < 1.5: pts += 2
            # Improving debt trend
            debt_trend = trend_slope(debt_l) or 0
            if debt_trend < -0.05: pts += 5   # debt reducing
            elif debt_trend < 0: pts += 3
            elif debt_trend > 0.15: pts -= 3  # rising debt
            detail["latest_de"] = round(latest_de, 2)
            detail["debt_trend"] = "Reducing" if debt_trend < -0.05 else "Stable" if abs(debt_trend) <= 0.05 else "Rising"
    ic = num(s.get("interest_coverage"))
    if ic is not None:
        if ic >= 8: pts += 2
        elif ic >= 4: pts += 1
        elif ic < 2: pts -= 3
        detail["interest_coverage"] = ic
    score_bs = max(0, min(15, pts))
    detail["score_balance_sheet"] = score_bs

    # E. WORKING CAPITAL EFFICIENCY (10 pts)
    pts = 0
    recv_l = valid(s.get("recv_list", []))
    inv_l  = valid(s.get("inv_list", []))
    rev_l  = valid(s.get("rev_list", []))
    if recv_l and rev_l:
        recv_days_list = [r / (rev / 365) for r, rev in zip(recv_l[-4:], rev_l[-4:]) if rev > 0]
        if recv_days_list:
            recv_trend = trend_slope(recv_days_list) or 0
            if recv_trend < -0.05: pts += 5  # improving receivables
            elif recv_trend < 0.05: pts += 3
            else: pts += 0  # rising receivables = potential problem
            detail["recv_days_trend"] = "Improving" if recv_trend < -0.05 else "Flat" if abs(recv_trend) <= 0.05 else "Worsening"
    if inv_l and rev_l:
        inv_days_list = [i / (rev / 365) for i, rev in zip(inv_l[-4:], rev_l[-4:]) if rev > 0]
        if inv_days_list:
            inv_trend = trend_slope(inv_days_list) or 0
            if inv_trend < 0: pts += 5
            elif inv_trend < 0.05: pts += 3
            detail["inv_days_trend"] = "Improving" if inv_trend < 0 else "Flat" if inv_trend < 0.05 else "Worsening"
    score_wc = max(0, min(10, pts))
    detail["score_working_capital"] = score_wc

    # F. SHAREHOLDER FRIENDLINESS (10 pts)
    pts = 0
    # Dilution detection via share count trend (if equity list available)
    if equity_l and len(equity_l) >= 3:
        equity_chg = pct_change(equity_l) or 0
        # Equity growing mostly through retained earnings (good) vs share issuance (check)
        if equity_chg > 0 and equity_chg < 100: pts += 5
        elif equity_chg >= 100: pts += 2   # aggressive dilution possible
    div = sn(s.get("div_yield")) or 0
    if div >= 2: pts += 3
    elif div >= 1: pts += 1
    # Note: buyback data unavailable from Yahoo — would need Screener.in
    detail["div_yield"] = div
    detail["promoter_pledge"] = "Data N/A — requires Screener.in"
    detail["buyback_history"]  = "Data N/A — requires Screener.in"
    score_sh = max(0, min(10, pts))
    detail["score_shareholder"] = score_sh

    # Weighted total
    total = (score_roce + score_margin + score_fcf +
             score_bs  + score_wc   + score_sh)
    total = max(0, min(100, total))
    detail["total"] = total
    return total, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE 2: CASH FLOW INTEGRITY SCORE  (0–100)
# ══════════════════════════════════════════════════════════════

def engine_cashflow_integrity(s: Dict) -> Tuple[int, Dict]:
    """Detects fake earnings, aggressive accounting, accrual manipulation."""
    weights = cfg("cashflow_weights",
                  {"cfo_pat_ratio":30,"fcf_margin":20,"ocf_consistency":20,
                   "accrual_quality":20,"wc_anomaly":10})
    detail = {}
    score = 0
    flags = []
    if is_lender(s):
        return _lender_cashflow(s)

    cfo_l  = valid(s.get("cfo_list", []))
    fcf_l  = valid(s.get("fcf_list", []))
    ni_l   = valid(s.get("ni_list", []))
    rev_l  = valid(s.get("rev_list", []))
    recv_l = valid(s.get("recv_list", []))

    # CFO / PAT ratio  (30 pts)
    if cfo_l and ni_l and len(ni_l) >= 2:
        pairs = list(zip(cfo_l[-4:], ni_l[-4:]))
        ratios = [c/p for c,p in pairs if p and p != 0]
        if ratios:
            avg_r = float(np.mean(ratios))
            if avg_r >= 1.0:   score += 30
            elif avg_r >= 0.8: score += 22
            elif avg_r >= 0.6: score += 15
            elif avg_r >= 0.4: score += 8
            else:
                score += 0
                flags.append("CFO << PAT — possible earnings manipulation")
            detail["cfo_pat_avg"] = round(avg_r, 2)
    else:
        detail["cfo_pat_avg"] = None

    # FCF margin  (20 pts)
    if fcf_l and rev_l:
        fcf_margins = [f/r*100 for f,r in zip(fcf_l[-4:], rev_l[-4:]) if r>0]
        if fcf_margins:
            avg_fm = float(np.mean(fcf_margins))
            if avg_fm >= 12:  score += 20
            elif avg_fm >= 7: score += 14
            elif avg_fm >= 3: score += 8
            elif avg_fm < 0:
                score += 0
                flags.append("Persistent negative FCF margin")
            detail["fcf_margin_avg"] = round(avg_fm, 1)
    else:
        detail["fcf_margin_avg"] = None

    # OCF consistency  (20 pts) — all positive years
    if cfo_l:
        pos_yrs = sum(1 for x in cfo_l if x > 0)
        pct_pos = pos_yrs / len(cfo_l)
        if pct_pos == 1.0:   score += 20
        elif pct_pos >= 0.8: score += 14
        elif pct_pos >= 0.6: score += 8
        else:
            score += 2
            flags.append("Inconsistent operating cash flow")
        detail["cfo_positive_pct"] = round(pct_pos * 100, 0)
    else:
        detail["cfo_positive_pct"] = None

    # Accrual quality  (20 pts) — Sloan accrual ratio proxy
    if cfo_l and ni_l and len(cfo_l) >= 2:
        accrual_ratios = [(ni - cfo) / max(abs(ni), 1)
                          for ni, cfo in zip(ni_l[-4:], cfo_l[-4:])]
        avg_accrual = float(np.mean(accrual_ratios))
        if avg_accrual < 0.05:   score += 20
        elif avg_accrual < 0.15: score += 13
        elif avg_accrual < 0.30: score += 7
        else:
            score += 0
            flags.append("High accrual ratio — aggressive earnings recognition risk")
        detail["accrual_ratio_avg"] = round(avg_accrual, 3)
    else:
        detail["accrual_ratio_avg"] = None

    # Working capital anomaly  (10 pts)
    if recv_l and rev_l and len(recv_l) >= 3:
        recv_growth = [(recv_l[i] - recv_l[i-1]) / max(abs(recv_l[i-1]), 1)
                       for i in range(1, len(recv_l))]
        rev_growth_list = [(rev_l[i] - rev_l[i-1]) / max(abs(rev_l[i-1]), 1)
                           for i in range(1, len(rev_l))]
        anomaly = False
        for rg, revg in zip(recv_growth[-3:], rev_growth_list[-3:]):
            if rg > revg + 0.25:  # receivables growing 25% faster than revenue
                anomaly = True
        if not anomaly:
            score += 10
        else:
            flags.append("Receivable growth outpacing revenue — channel stuffing risk")
        detail["receivable_anomaly"] = "Yes" if anomaly else "No"
    else:
        detail["receivable_anomaly"] = None

    score = max(0, min(100, score))
    detail["total"] = score
    detail["flags"] = flags
    return score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE 3: RED FLAG ENGINE
# ══════════════════════════════════════════════════════════════

RED_FLAG_SEVERITY = {"EXTREME": 4, "HIGH": 3, "MODERATE": 2, "LOW": 1, "NONE": 0}

def engine_red_flags(s: Dict, cf_detail: Dict) -> Tuple[str, int, List[str], Dict]:
    """
    Returns (severity_label, penalty_pts, flag_list, detail)
    penalty_pts: how many points to subtract from conviction score
    """
    flags: List[str] = []
    max_severity = 0
    thresholds = cfg("red_flag_thresholds", {
        "cfo_pat_ratio_danger": 0.5,
        "receivable_spike_pct": 30,
        "inventory_spike_pct":  30,
        "debt_spike_pct":       25,
        "interest_coverage_danger": 2.0,
        "share_dilution_pct":   10,
        "fcf_negative_years_danger": 3,
    })

    # ── A. PROMOTER RISK (data from Yahoo, where available) ──
    # Yahoo does not expose promoter pledging directly
    flags.append("Promoter pledge %: Data N/A — requires Screener.in")

    # ── B. ACCOUNTING RISK ──
    cfo_rat = cf_detail.get("cfo_pat_avg")
    if cfo_rat is not None:
        if cfo_rat < 0.2:
            flags.append(f"🔴 CFO/PAT ratio {cfo_rat:.2f} — reported profit is not turning into cash")
            max_severity = max(max_severity, RED_FLAG_SEVERITY["HIGH"])
        elif cfo_rat < thresholds["cfo_pat_ratio_danger"]:
            # A fast-growing business funding working capital sits here too — caution, not exclusion
            flags.append(f"🟠 CFO/PAT ratio {cfo_rat:.2f} < {thresholds['cfo_pat_ratio_danger']} — weak cash conversion")
            max_severity = max(max_severity, RED_FLAG_SEVERITY["MODERATE"])
    for _lf in cf_detail.get("flags", []) if cf_detail.get("lender_mode") else []:
        flags.append(f"🟠 {_lf}")
        max_severity = max(max_severity, RED_FLAG_SEVERITY["MODERATE"])

    recv_anomaly = cf_detail.get("receivable_anomaly")
    if recv_anomaly == "Yes":
        flags.append("🔴 Receivable growth >> Revenue — possible aggressive revenue recognition")
        max_severity = max(max_severity, RED_FLAG_SEVERITY["MODERATE"])

    accrual = cf_detail.get("accrual_ratio_avg")
    if accrual is not None and accrual > 0.30:
        flags.append(f"🟠 High accrual ratio {accrual:.2f} — watch for earnings reversal")
        max_severity = max(max_severity, RED_FLAG_SEVERITY["MODERATE"])

    # ── C. GOVERNANCE RISK ──
    flags.append("Auditor change history: Data N/A — requires Screener.in / BSE filing")
    flags.append("Related-party transactions: Data N/A — requires annual report")

    # Equity dilution check (proxy via equity list)
    equity_l = valid(s.get("equity_list", []))
    if len(equity_l) >= 3 and equity_l[0] > 0:
        # v8: only equity growth NOT explained by retained profit counts as dilution
        _ni = valid(s.get("ni_list", []))
        _retained = sum(x for x in _ni[-(len(equity_l) - 1):] if x > 0)
        equity_chg = (equity_l[-1] - equity_l[0] - _retained) / equity_l[0] * 100
        if equity_chg > thresholds["share_dilution_pct"] * 3:
            flags.append(f"🟠 Equity grew {equity_chg:.0f}% beyond retained profit — likely share issuance")
            max_severity = max(max_severity, RED_FLAG_SEVERITY["LOW"])

    # ── D. FINANCIAL RISK ──  (skipped for lenders: borrowing is their raw material)
    lender = is_lender(s)
    debt_l = valid(s.get("debt_list", []))
    _eq_last = equity_l[-1] if equity_l else 0
    _low_lev = bool(debt_l) and _eq_last > 0 and debt_l[-1] / _eq_last < 0.3   # growth off a tiny base is not stress
    if not lender and not _low_lev and len(debt_l) >= 3:
        debt_chg = pct_change(debt_l) or 0
        if debt_chg > thresholds["debt_spike_pct"] * 3:
            flags.append(f"🔴 Debt grew {debt_chg:.0f}% over period — balance sheet stress")
            max_severity = max(max_severity, RED_FLAG_SEVERITY["HIGH"])
        elif debt_chg > thresholds["debt_spike_pct"]:
            flags.append(f"🟠 Debt rising {debt_chg:.0f}%")
            max_severity = max(max_severity, RED_FLAG_SEVERITY["LOW"])

    ic = num(s.get("interest_coverage"))
    if not lender and ic is not None and ic < thresholds["interest_coverage_danger"]:
        flags.append(f"🔴 Interest coverage {ic:.1f}x — debt servicing stress")
        max_severity = max(max_severity, RED_FLAG_SEVERITY["HIGH"])

    fcf_l = valid(s.get("fcf_list", []))
    neg_fcf_yrs = sum(1 for x in fcf_l if x < 0)
    if not lender and neg_fcf_yrs >= thresholds["fcf_negative_years_danger"]:
        flags.append(f"🔴 {neg_fcf_yrs} years of negative FCF — capital destruction risk")
        max_severity = max(max_severity, RED_FLAG_SEVERITY["MODERATE"])

    # ── E. MARKET RISK ──
    daily_traded = sn(s.get("daily_traded_cr")) or 0
    mcap = sn(s.get("mcap_cr")) or 0
    if daily_traded < 0.5 and mcap < 500:
        flags.append("🟠 Very illiquid — low daily traded value")
        max_severity = max(max_severity, RED_FLAG_SEVERITY["LOW"])

    # Classify severity
    sev_map = {0: "NONE", 1: "LOW", 2: "MODERATE", 3: "HIGH", 4: "EXTREME"}
    severity = sev_map.get(max_severity, "NONE")

    # Penalty points for conviction score
    penalty_map = {"NONE": 0, "LOW": 5, "MODERATE": 15, "HIGH": 25, "EXTREME": 40}
    penalty = penalty_map[severity]

    detail = {"severity": severity, "penalty": penalty, "count": len(flags)}
    return severity, penalty, flags, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE 4: CYCLICALITY CLASSIFICATION
# ══════════════════════════════════════════════════════════════

STOCK_CLASSES = [
    "Structural Compounder", "Emerging Compounder", "Cyclical",
    "Deep Cyclical", "Turnaround", "Speculative", "Asset Play", "Momentum Only"
]

def engine_cyclicality(s: Dict) -> Tuple[str, int, Dict]:
    """
    Returns (classification, cyclicality_penalty, detail).
    v8: volatility is the dispersion of year-on-year GROWTH, not of the level.
    (CV of the level penalised every company that grows: 100→120→144→173 has a
    level-CV of 0.20 but perfectly steady 20% growth.)
    """
    rev_l = valid(s.get("rev_list", []))
    ni_l  = valid(s.get("ni_list", []))
    op_m  = valid(s.get("op_margin_list", []))
    detail: Dict[str, Any] = {}
    lender = is_lender(s)

    rev_vol = growth_vol(rev_l)
    ni_vol  = growth_vol(ni_l)
    margin_sd = float(np.std(op_m)) if len(op_m) >= 3 and not lender else None   # in margin points
    rev_cagr = cagr(rev_l)
    loss_years = sum(1 for x in ni_l if x < 0)

    cyc = cfg("cyclicality", {"earnings_volatility_high": 0.40,
                              "margin_volatility_high": 0.35,
                              "revenue_volatility_high": 0.30})
    detail.update({"revenue_cv": rev_vol, "earnings_cv": ni_vol,
                   "margin_cv": round(margin_sd, 1) if margin_sd is not None else None,
                   "loss_years": loss_years, "rev_cagr": rev_cagr})

    sector = (s.get("sector") or "").lower()
    is_commodity = any(x in sector for x in ["material", "energy", "mining", "metal", "steel", "oil", "gas"])
    mcap = sn(s.get("mcap_cr"))

    if rev_vol is None or ni_vol is None:
        classification, penalty = "Cyclical", 10
        detail["note"] = "Under 3 years of history — treated as unproven"
    elif (rev_vol < 0.12 and ni_vol < 0.30 and loss_years == 0
          and (rev_cagr or 0) >= cfg("compounder_thresholds.revenue_growth_min", 8)
          and (margin_sd is None or margin_sd < 5)):
        classification, penalty = "Structural Compounder", 0
    elif rev_vol < 0.20 and ni_vol < 0.50 and loss_years <= 1 and (rev_cagr or 0) >= 5:
        classification, penalty = "Emerging Compounder", 4
    elif loss_years >= 2:
        classification, penalty = "Turnaround", 20
    elif is_commodity and ni_vol > cyc["earnings_volatility_high"]:
        classification, penalty = "Deep Cyclical", 22
    elif mcap < 200 and (sn(s.get("rev_growth")) or 0) > 40:
        classification, penalty = "Speculative", 25
    elif ni_vol > cyc["earnings_volatility_high"] * 1.5 or rev_vol > cyc["revenue_volatility_high"]:
        classification, penalty = "Cyclical", 14
    else:
        classification, penalty = "Cyclical", 8

    detail["classification"] = classification
    detail["penalty"] = penalty
    return classification, penalty, detail


# ══════════════════════════════════════════════════════════════


#  ENGINE 5: STRUCTURAL COMPOUNDER PROBABILITY  (0–100)
# ══════════════════════════════════════════════════════════════

def engine_compounder_probability(s: Dict, durability_score: int,
                                  cashflow_score: int, classification: str) -> Tuple[int, Dict]:
    """
    Holistic probability that this is a true structural compounder.
    Think: will this business be larger and more profitable in 7 years?
    """
    thresholds = cfg("compounder_thresholds", {
        "roce_min_avg": 15, "margin_min_avg": 12,
        "fcf_positive_years_min": 3, "debt_equity_max": 0.7,
        "revenue_growth_min": 8, "earnings_consistency_min": 0.65,
    })

    score = 0
    detail = {}
    reasons = []

    # Durability quality (35 pts)
    if durability_score >= 70:   score += 35; reasons.append("Exceptional business durability")
    elif durability_score >= 55: score += 25; reasons.append("Strong business durability")
    elif durability_score >= 40: score += 15
    elif durability_score >= 25: score += 8

    # Cash flow quality (25 pts)
    if cashflow_score >= 75:   score += 25; reasons.append("Best-in-class cash conversion")
    elif cashflow_score >= 60: score += 18; reasons.append("Reliable cash flow")
    elif cashflow_score >= 45: score += 10
    elif cashflow_score >= 30: score += 5

    # Revenue consistency (20 pts)
    rev_l = valid(s.get("rev_list", []))
    if len(rev_l) >= 3:
        rev_cv_val = cv(rev_l) or 1.0
        rev_cagr = cagr(rev_l) or 0
        if rev_cagr >= 15 and rev_cv_val < 0.20:
            score += 20; reasons.append(f"Consistent revenue CAGR {rev_cagr:.0f}%")
        elif rev_cagr >= 10: score += 13
        elif rev_cagr >= 5:  score += 8
        detail["rev_cagr"] = rev_cagr

    # Moat proxies (10 pts)
    roe = sn(s.get("roe")) or 0
    op_m = sn(s.get("op_margin")) or 0
    if roe >= 20 and op_m >= 20:
        score += 10; reasons.append("High ROE + margins suggest moat")
    elif roe >= 15 or op_m >= 15: score += 5

    # Cyclicality bonus/penalty (10 pts)
    if classification == "Structural Compounder": score += 10
    elif classification == "Emerging Compounder": score += 6
    elif classification in ("Cyclical",): score += 0
    elif classification in ("Deep Cyclical","Speculative"): score -= 10

    score = max(0, min(100, score))
    detail["score"] = score
    detail["reasons"] = reasons

    if score >= 75:   label = "Very High"
    elif score >= 60: label = "High"
    elif score >= 45: label = "Moderate"
    elif score >= 30: label = "Low"
    else:             label = "Very Low"
    detail["label"] = label
    return score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE 6: VALUATION NORMALISATION  (0–100)
# ══════════════════════════════════════════════════════════════

def engine_valuation_norm(s: Dict, earnings: Optional[Dict]) -> Tuple[int, Dict]:
    """
    Institutional valuation — rewards cheap vs growth, penalises absurd premiums.
    Does NOT blindly reward P/E or penalise growth.
    """
    val_cfg = cfg("valuation", {
        "pe_cheap": 15, "pe_fair": 25, "pe_expensive": 40,
        "pb_cheap": 1.5, "pb_fair": 4.0,
        "peg_cheap": 1.0, "peg_fair": 1.5,
        "fcf_yield_attractive": 4.0,
    })

    score = 0
    detail = {}

    pe = sn(s.get("pe"))
    pb = sn(s.get("pb"))
    price = s.get("price") or 1
    mcap_cr = sn(s.get("mcap_cr")) or 0
    fcf = s.get("fcf")
    eps_g = sn(s.get("eps_growth")) or 0
    rev_g = sn(s.get("rev_growth")) or 0
    roe   = sn(s.get("roe")) or 0

    # PEG ratio  (30 pts)
    if pe and pe > 0 and eps_g and eps_g > 0:
        peg = pe / eps_g
        if peg <= val_cfg["peg_cheap"]:
            score += 30; detail["peg_signal"] = f"Cheap: PEG {peg:.2f}"
        elif peg <= val_cfg["peg_fair"]:
            score += 20; detail["peg_signal"] = f"Fair: PEG {peg:.2f}"
        elif peg <= 2.0:
            score += 10; detail["peg_signal"] = f"Moderate: PEG {peg:.2f}"
        else:
            score += 0; detail["peg_signal"] = f"Expensive: PEG {peg:.2f}"
        detail["peg"] = round(peg, 2)
    elif pe and pe > 0:
        # No growth data, use absolute P/E
        if pe <= val_cfg["pe_cheap"]:    score += 25
        elif pe <= val_cfg["pe_fair"]:   score += 16
        elif pe <= val_cfg["pe_expensive"]: score += 8
        else:                             score += 0
        detail["peg"] = None

    # FCF Yield  (25 pts)
    if fcf and mcap_cr and mcap_cr > 0:
        fcf_cr = fcf / 1e7
        fcf_yield = fcf_cr / mcap_cr * 100
        if fcf_yield >= val_cfg["fcf_yield_attractive"] * 1.5:
            score += 25; detail["fcf_yield_signal"] = f"Very attractive: {fcf_yield:.1f}%"
        elif fcf_yield >= val_cfg["fcf_yield_attractive"]:
            score += 18; detail["fcf_yield_signal"] = f"Attractive: {fcf_yield:.1f}%"
        elif fcf_yield >= 2.0:
            score += 10; detail["fcf_yield_signal"] = f"Moderate: {fcf_yield:.1f}%"
        elif fcf_yield < 0:
            detail["fcf_yield_signal"] = "Negative FCF yield"
        detail["fcf_yield"] = round(fcf_yield, 1)

    # P/B quality-adjusted  (20 pts) — high P/B is ok if ROE justifies it (Price = ROE/cost_of_equity × Book)
    if pb and pb > 0 and roe > 0:
        justified_pb = roe / 15   # justify P/B if ROE covers ~15% cost of equity
        pb_premium = pb / max(justified_pb, 0.1)
        if pb_premium <= 1.0:
            score += 20; detail["pb_signal"] = "P/B justified by ROE"
        elif pb_premium <= 1.5:
            score += 13; detail["pb_signal"] = "Modest P/B premium"
        elif pb_premium <= 2.5:
            score += 6; detail["pb_signal"] = "Moderate P/B premium"
        else:
            detail["pb_signal"] = "High P/B premium — expensive vs fundamentals"
        detail["pb"] = pb
        detail["justified_pb"] = round(justified_pb, 1)

    # Earnings trend bonus  (15 pts) — accelerating earnings at fair price
    if earnings and earnings.get("accelerating") and pe and pe <= val_cfg["pe_expensive"]:
        score += 15; detail["earnings_accel_bonus"] = "Accelerating earnings at non-extreme valuation"
    elif rev_g and rev_g >= 20 and pe and pe <= val_cfg["pe_fair"]:
        score += 10; detail["growth_val_bonus"] = "High growth at fair valuation"

    # Extreme overvaluation penalty
    if pe and pe > 100:
        score -= 15; detail["overval_penalty"] = f"P/E {pe:.0f} — extreme overvaluation"
    elif pe and pe > val_cfg["pe_expensive"] * 2:
        score -= 8; detail["overval_penalty"] = f"P/E {pe:.0f} — expensive"

    score = max(0, min(100, score))
    detail["total"] = score
    return score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE 7: LIQUIDITY & MARKET CAP CLASSIFICATION
# ══════════════════════════════════════════════════════════════

def engine_liquidity(s: Dict) -> Tuple[str, int, Dict]:
    """Returns (tier_label, liquidity_score, detail)"""
    tiers = cfg("market_cap_tiers", {
        "tier1_min_cr": 20000, "tier2_min_cr": 3000,
        "tier3_min_cr": 500,   "tier4_min_cr": 100
    })
    mcap = sn(s.get("mcap_cr")) or 0
    daily = sn(s.get("daily_traded_cr")) or 0

    if mcap >= tiers["tier1_min_cr"]:
        tier = "Tier 1 — Large Cap"
        liq_score = min(100, 60 + int(daily * 2))
    elif mcap >= tiers["tier2_min_cr"]:
        tier = "Tier 2 — Mid Cap"
        liq_score = min(80, 40 + int(daily * 4))
    elif mcap >= tiers["tier3_min_cr"]:
        tier = "Tier 3 — Small Cap"
        liq_score = min(60, 20 + int(daily * 8))
    elif mcap >= tiers["tier4_min_cr"]:
        tier = "Tier 4 — Micro Cap"
        liq_score = min(40, 10 + int(daily * 15))
    else:
        tier = "Tier 5 — Penny / Speculative"
        liq_score = max(0, int(daily * 20))

    liq_score = max(0, min(100, liq_score))
    detail = {"tier": tier, "mcap_cr": mcap,
              "daily_traded_cr": daily, "liquidity_score": liq_score}
    return tier, liq_score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE 8: POSITION SIZING
# ══════════════════════════════════════════════════════════════

def engine_position_sizing(conviction_label: str, classification: str,
                            liquidity_score: int, beta: Optional[float]) -> Dict:
    """Suggests allocation range based on conviction + risk profile."""
    ps_cfg = cfg("position_sizing", {
        "elite_compounder":  {"label": "Elite Compounder",  "min_pct": 6, "max_pct": 12},
        "emerging_leader":   {"label": "Emerging Leader",   "min_pct": 3, "max_pct": 6},
        "cyclical":          {"label": "Cyclical Tactical",  "min_pct": 1, "max_pct": 3},
        "watchlist":         {"label": "Watchlist",          "min_pct": 0, "max_pct": 2},
        "speculative":       {"label": "Speculative",        "min_pct": 0, "max_pct": 1},
        "avoid":             {"label": "Avoid",              "min_pct": 0, "max_pct": 0},
    })

    if conviction_label == "Institutional Conviction":
        bucket = "elite_compounder"
    elif conviction_label == "Tactical Opportunity":
        bucket = "emerging_leader"
    elif conviction_label == "Watchlist Candidate":
        bucket = "watchlist"
    elif conviction_label == "Speculative Momentum":
        bucket = "speculative"
    else:
        bucket = "avoid"

    # Downgrade if illiquid, high beta, or deeply cyclical
    if liquidity_score < 30 and bucket in ("elite_compounder", "emerging_leader"):
        bucket = "watchlist"
    if classification in ("Deep Cyclical", "Speculative") and bucket == "elite_compounder":
        bucket = "cyclical"
    if beta and beta > 2.0 and bucket == "elite_compounder":
        bucket = "emerging_leader"

    sizing = ps_cfg.get(bucket, ps_cfg["avoid"])
    return {
        "bucket": bucket,
        "label": sizing["label"],
        "min_pct": sizing["min_pct"],
        "max_pct": sizing["max_pct"],
        "range_str": f"{sizing['min_pct']}–{sizing['max_pct']}%",
    }


# ══════════════════════════════════════════════════════════════
#  ENGINE 9: CONVICTION SCORE + LABEL  (0–100)
# ══════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════
#  ENGINE A: EARNINGS CONSISTENCY  (0–100)
#  5-year EPS/PAT CAGR + stability (CV) + positive years ratio
#  The single biggest gap in most screeners — single-year growth
#  hides wild swings. This rewards steady compounders.
# ══════════════════════════════════════════════════════════════

def engine_earnings_consistency(s: Dict) -> Tuple[int, Dict]:
    detail: Dict = {}
    score = 0
    ni_l = valid(s.get("ni_list", []))

    if len(ni_l) < 2:
        detail["note"] = "Insufficient history (<2 years)"
        detail["total"] = 0
        return 0, detail

    # ── 5Y EPS/PAT CAGR (35 pts) ──────────────────────────────
    cagr_val = cagr(ni_l)
    detail["pat_cagr"] = cagr_val
    if cagr_val is not None:
        if   cagr_val >= 25: score += 35
        elif cagr_val >= 18: score += 28
        elif cagr_val >= 12: score += 20
        elif cagr_val >= 8:  score += 12
        elif cagr_val >= 0:  score += 5
        else:                score += 0   # negative CAGR = no credit

    # ── Growth stability — coefficient of variation (25 pts) ──
    # Low CV = consistent growth, High CV = lumpy/unreliable
    yoy_growths = []
    for i in range(1, len(ni_l)):
        if ni_l[i-1] and ni_l[i-1] != 0:
            yoy_growths.append((ni_l[i] - ni_l[i-1]) / abs(ni_l[i-1]))
    if yoy_growths:
        import numpy as _np
        cv_val = float(_np.std(yoy_growths) / max(abs(_np.mean(yoy_growths)), 0.01))
        detail["growth_cv"] = round(cv_val, 3)
        detail["growth_stability"] = (
            "High" if cv_val < 0.30 else
            "Medium" if cv_val < 0.60 else
            "Low"
        )
        if   cv_val < 0.20: score += 25
        elif cv_val < 0.30: score += 20
        elif cv_val < 0.45: score += 13
        elif cv_val < 0.60: score += 7
        else:               score += 0   # erratic growth = no stability credit

    # ── Positive earnings years (20 pts) ─────────────────────
    pos_yrs  = sum(1 for x in ni_l if x > 0)
    total_yrs = len(ni_l)
    pos_ratio = pos_yrs / total_yrs
    detail["positive_years"] = f"{pos_yrs}/{total_yrs}"
    if   pos_ratio == 1.0: score += 20
    elif pos_ratio >= 0.8: score += 14
    elif pos_ratio >= 0.6: score += 7
    else:                  score += 0

    # ── Acceleration bonus (20 pts) ───────────────────────────
    # Is recent growth faster than long-term average? (improving trajectory)
    if len(ni_l) >= 4:
        old_g = (ni_l[len(ni_l)//2] - ni_l[0]) / max(abs(ni_l[0]), 1)
        new_g = (ni_l[-1] - ni_l[len(ni_l)//2]) / max(abs(ni_l[len(ni_l)//2]), 1)
        if   new_g > old_g * 1.3:  score += 20; detail["trajectory"] = "Accelerating"
        elif new_g > old_g * 0.9:  score += 12; detail["trajectory"] = "Steady"
        elif new_g > 0:            score += 6;  detail["trajectory"] = "Decelerating"
        else:                      score += 0;  detail["trajectory"] = "Deteriorating"
    else:
        detail["trajectory"] = "N/A"

    score = max(0, min(100, score))
    detail["total"] = score

    # Human-readable label
    if   score >= 75: detail["label"] = "Elite Compounder"
    elif score >= 60: detail["label"] = "Consistent Grower"
    elif score >= 45: detail["label"] = "Moderate"
    elif score >= 30: detail["label"] = "Inconsistent"
    else:             detail["label"] = "Unreliable"

    return score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE B: INSIDER HOLDING & INSTITUTIONAL QUALITY  (0–100)
#  Uses Yahoo Finance fields:
#    heldPercentInsiders      — promoter/insider holding %
#    heldPercentInstitutions  — FII + DII holding %
#  Equity list trend as dilution proxy.
#  NOTE: Promoter pledge data still requires Screener.in.
# ══════════════════════════════════════════════════════════════

def engine_insider_holding(s: Dict) -> Tuple[int, Dict]:
    detail: Dict = {}
    score = 0

    ins_pct  = s.get("held_pct_insiders")    # % held by insiders/promoters
    inst_pct = s.get("held_pct_institutions") # % held by institutions (FII+DII)

    # ── Promoter / insider holding (50 pts) ──────────────────
    detail["insider_holding_pct"] = ins_pct
    if ins_pct is not None:
        if   ins_pct >= 60: score += 50; detail["insider_signal"] = "High promoter confidence"
        elif ins_pct >= 50: score += 40; detail["insider_signal"] = "Strong promoter stake"
        elif ins_pct >= 40: score += 30; detail["insider_signal"] = "Moderate promoter stake"
        elif ins_pct >= 25: score += 18; detail["insider_signal"] = "Low promoter stake — watch"
        else:               score += 5;  detail["insider_signal"] = "Very low promoter stake"
    else:
        detail["insider_signal"] = "Data N/A — requires Screener.in"

    # ── Institutional holding (30 pts) ───────────────────────
    # High institutional holding = quality validation from professionals
    # But >80% = limited retail liquidity
    detail["institutional_holding_pct"] = inst_pct
    if inst_pct is not None:
        if   15 <= inst_pct <= 60: score += 30; detail["inst_signal"] = "Healthy institutional ownership"
        elif inst_pct > 60:        score += 20; detail["inst_signal"] = "High institutional — limited retail float"
        elif inst_pct >= 5:        score += 12; detail["inst_signal"] = "Moderate institutional interest"
        else:                      score += 3;  detail["inst_signal"] = "Low institutional ownership"
    else:
        detail["inst_signal"] = "Data N/A"

    # ── Dilution risk proxy via equity list (20 pts) ─────────
    # Rapidly growing equity base = share issuance / dilution risk
    equity_l = valid(s.get("equity_list", []))
    detail["promoter_pledge"] = "Data N/A — requires Screener.in"
    if len(equity_l) >= 3:
        eq_cagr = cagr(equity_l) or 0
        detail["equity_cagr"] = round(eq_cagr, 1)
        if   eq_cagr < 5:   score += 20; detail["dilution_risk"] = "Low (minimal equity issuance)"
        elif eq_cagr < 12:  score += 14; detail["dilution_risk"] = "Moderate"
        elif eq_cagr < 25:  score += 7;  detail["dilution_risk"] = "Elevated (watch for dilution)"
        else:               score += 0;  detail["dilution_risk"] = "High dilution risk"
    else:
        detail["dilution_risk"] = "Insufficient history"

    score = max(0, min(100, score))
    detail["total"] = score
    return score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE C: SECTOR-RELATIVE VALUATION  (0–100)
#  Scores valuation vs sector peers, not in absolute terms.
#  PE of 25 is expensive for steel but cheap for FMCG.
#  Computed AFTER all stocks are scored — needs sector medians.
# ══════════════════════════════════════════════════════════════

def compute_sector_medians(scored_list: List[Dict]) -> Dict[str, Dict]:
    """
    Build sector median P/E, P/B, EV/EBITDA from the full scored universe.
    Called once after all stocks are fetched.
    Returns {sector: {pe_median, pb_median, roe_median}}
    """
    from collections import defaultdict
    import numpy as _np

    sector_data: Dict[str, Dict[str, List]] = defaultdict(lambda: {
        "pe": [], "pb": [], "roe": [], "op_margin": [], "rev_growth": []
    })

    for r in scored_list:
        d   = r["data"]
        sec = d.get("sector", "N/A")
        for field in ("pe", "pb", "roe", "op_margin", "rev_growth"):
            val = d.get(field)
            if val is not None and isinstance(val, (int, float)) and 0 < abs(val) < 10000:
                sector_data[sec][field].append(float(val))

    medians: Dict[str, Dict] = {}
    for sec, fields in sector_data.items():
        medians[sec] = {}
        for field, vals in fields.items():
            if vals:
                medians[sec][f"{field}_median"] = round(float(_np.median(vals)), 2)
                medians[sec][f"{field}_p25"]    = round(float(_np.percentile(vals, 25)), 2)
                medians[sec][f"{field}_p75"]    = round(float(_np.percentile(vals, 75)), 2)
    return medians


def engine_sector_relative_val(s: Dict, sector_medians: Dict) -> Tuple[int, Dict]:
    """
    Score valuation relative to sector peers.
    A stock trading at a discount to sector median gets rewarded.
    A stock at 2x sector median P/E gets penalised.
    """
    detail: Dict = {}
    score  = 0
    sec    = s.get("sector", "N/A")
    meds   = sector_medians.get(sec, {})

    if not meds:
        detail["note"] = f"No sector peers found for {sec}"
        detail["total"] = 50   # neutral if no peers
        return 50, detail

    detail["sector"] = sec

    # ── P/E relative to sector (40 pts) ──────────────────────
    pe      = sn(s.get("pe"))
    pe_med  = meds.get("pe_median")
    if pe and pe > 0 and pe_med and pe_med > 0:
        pe_ratio = pe / pe_med   # <1 = cheaper than sector, >1 = pricier
        detail["pe_vs_sector"] = round(pe_ratio, 2)
        detail["pe_sector_median"] = pe_med
        if   pe_ratio <= 0.65: score += 40; detail["pe_signal"] = "Deep discount to sector"
        elif pe_ratio <= 0.85: score += 32; detail["pe_signal"] = "Below sector median"
        elif pe_ratio <= 1.05: score += 22; detail["pe_signal"] = "In-line with sector"
        elif pe_ratio <= 1.30: score += 12; detail["pe_signal"] = "Premium to sector"
        elif pe_ratio <= 1.60: score += 5;  detail["pe_signal"] = "Significant premium"
        else:                  score += 0;  detail["pe_signal"] = "Extreme premium — expensive vs peers"
    else:
        detail["pe_vs_sector"] = None

    # ── P/B relative to sector (25 pts) ──────────────────────
    pb      = sn(s.get("pb"))
    pb_med  = meds.get("pb_median")
    if pb and pb > 0 and pb_med and pb_med > 0:
        pb_ratio = pb / pb_med
        detail["pb_vs_sector"] = round(pb_ratio, 2)
        detail["pb_sector_median"] = pb_med
        if   pb_ratio <= 0.70: score += 25
        elif pb_ratio <= 0.90: score += 18
        elif pb_ratio <= 1.10: score += 12
        elif pb_ratio <= 1.40: score += 6
        else:                  score += 0
    else:
        detail["pb_vs_sector"] = None

    # ── ROE relative to sector (20 pts) ──────────────────────
    # High ROE + low relative P/B = quality at discount (Buffett ideal)
    roe     = sn(s.get("roe"))
    roe_med = meds.get("roe_median")
    if roe and roe_med:
        roe_ratio = roe / max(roe_med, 0.01)
        detail["roe_vs_sector"] = round(roe_ratio, 2)
        detail["roe_sector_median"] = roe_med
        if   roe_ratio >= 1.5: score += 20; detail["roe_signal"] = "ROE well above sector"
        elif roe_ratio >= 1.1: score += 14; detail["roe_signal"] = "ROE above sector"
        elif roe_ratio >= 0.9: score += 8;  detail["roe_signal"] = "ROE in-line with sector"
        else:                  score += 0;  detail["roe_signal"] = "ROE below sector peers"
    else:
        detail["roe_vs_sector"] = None

    # ── Growth vs sector premium justified? (15 pts) ─────────
    rev_g      = sn(s.get("rev_growth")) or 0
    rev_g_med  = meds.get("rev_growth_median") or 0
    if rev_g > rev_g_med * 1.5 and (pe and pe_med and pe > pe_med):
        score += 15   # premium is justified by superior growth
        detail["growth_premium"] = "Premium P/E justified by superior revenue growth"
    elif rev_g > rev_g_med and (pe and pe_med and pe <= pe_med):
        score += 15   # growing faster than peers AND cheaper — rare and valuable
        detail["growth_premium"] = "Growing faster than peers at lower valuation — rare"
    elif rev_g >= rev_g_med:
        score += 8
        detail["growth_premium"] = "Growth in-line with sector"
    else:
        detail["growth_premium"] = "Growth below sector median"

    score = max(0, min(100, score))
    detail["total"] = score

    if   score >= 75: detail["label"] = "Cheap vs Peers"
    elif score >= 55: detail["label"] = "Fair vs Peers"
    elif score >= 35: detail["label"] = "Expensive vs Peers"
    else:             detail["label"] = "Overvalued vs Peers"

    return score, detail


# ══════════════════════════════════════════════════════════════
#  ENGINE D: PESTLE ANALYSIS  (rule-based, 6 factors)
#  Political / Economic / Social / Tech / Legal / Environmental
#  Each factor scores 0-16.7 → total 0-100
#  Based on sector classification + existing financial data.
#  Data limitations noted where Screener.in would improve accuracy.
# ══════════════════════════════════════════════════════════════

# Sector → PESTLE risk/opportunity mappings
_PESTLE_SECTOR_MAP = {
    # (P_score, E_score, S_score, T_score, L_score, Env_score)  all 0-10
    # Higher = more favorable on that dimension for this sector
    "Technology":          (7, 8, 8, 10, 6, 7),
    "Healthcare":          (6, 7, 9,  8, 5, 7),
    "Consumer Defensive":  (7, 6, 8,  6, 7, 6),
    "Consumer Cyclical":   (6, 5, 7,  6, 7, 5),
    "Financial Services":  (5, 7, 6,  7, 4, 6),
    "Industrials":         (7, 6, 6,  7, 6, 5),
    "Basic Materials":     (5, 5, 5,  5, 5, 3),
    "Energy":              (4, 5, 4,  5, 4, 2),
    "Utilities":           (6, 6, 6,  6, 5, 5),
    "Communication Services": (6, 7, 7, 8, 5, 6),
    "Real Estate":         (5, 6, 6,  4, 4, 5),
}

_TAILWIND_PESTLE_BOOST = {
    "Defence Indigenisation":        {"P": 4, "L": 2},
    "Railways Modernisation":        {"P": 4, "E": 2},
    "Renewable Energy & Green H2":   {"P": 3, "Env": 5},
    "Semiconductors & Electronics PLI": {"P": 4, "T": 4},
    "EV & Auto Transition":          {"P": 3, "T": 3, "Env": 3},
    "Capex Cycle Revival":           {"P": 3, "E": 3},
    "Specialty Chemicals (China+1)": {"E": 3, "T": 2},
    "PSU Re-rating":                 {"P": 3, "E": 2},
    "Ethanol Blending / Sugar":      {"P": 3, "Env": 2},
    "Real Estate Cycle":             {"E": 2, "S": 2},
}

# ══════════════════════════════════════════════════════════════
#  QUICK WIN #3: EV/EBITDA — CAPITAL-STRUCTURE-NEUTRAL VALUATION
#  The most widely used institutional valuation metric.
#  Computed from data already fetched — zero new API calls.
#  Sector-relative ranking done after full universe scores.
# ══════════════════════════════════════════════════════════════

def compute_ev_ebitda(s: Dict) -> Optional[float]:
    """
    Enterprise Value / EBITDA.
    EV = Market Cap + Total Debt - Cash & Equivalents
    EBITDA computed from: EBIT + Depreciation (from income statement)
    Returns None if insufficient data.
    """
    try:
        mcap_cr  = sn(s.get("mcap_cr")) or 0
        if mcap_cr <= 0:
            return None

        # Debt and cash from balance sheet lists (latest year)
        debt_l  = valid(s.get("debt_list", []))
        cash_l  = valid(s.get("recv_list", []))  # recv_list is closest proxy; use mcap ratio
        # Better: use info-level cash if available (stored in the data dict)
        # Total Debt in ₹Cr
        total_debt_cr = (debt_l[-1] / 1e7) if debt_l else 0

        # Cash: not directly stored — use 0 as conservative estimate
        # (results in slightly higher EV = conservative multiple)
        cash_cr = (num(s.get("cash_latest")) or 0) / 1e7

        ev_cr = mcap_cr + total_debt_cr - cash_cr
        if ev_cr <= 0:
            return None

        # EBITDA from margin × revenue
        ebitda_margins = valid(s.get("ebitda_margin_list", []))
        rev_list = valid(s.get("rev_list", []))

        if ebitda_margins and rev_list:
            # Use latest year's EBITDA margin × latest revenue
            latest_margin = ebitda_margins[-1] / 100.0
            latest_rev    = rev_list[-1] / 1e7   # convert to ₹Cr (from absolute)
            # NOTE: rev_list stores raw values from yfinance in the currency unit
            # yfinance returns Indian stock revenues in ₹ (not Cr), so divide by 1e7
            ebitda_cr = latest_rev * latest_margin
        else:
            # Fallback: op_margin × revenue
            op_m = sn(s.get("op_margin")) or 0
            if not op_m:
                return None
            # Approximate revenue from mcap / pe * (op_margin/profit_margin)
            # Too speculative — return None
            return None

        if ebitda_cr <= 0:
            return None

        ev_ebitda = ev_cr / ebitda_cr
        # Sanity clamp: 0–200x is a credible range for Indian markets
        if ev_ebitda < 0 or ev_ebitda > 200:
            return None
        return round(ev_ebitda, 1)
    except Exception:
        return None


def compute_ev_ebitda_ranks(scored_list: List[Dict]) -> Dict[str, Dict]:
    """
    Compute sector-relative EV/EBITDA ranks.
    Called after all stocks are scored (needs full universe for medians).
    Returns {ticker: {ev_ebitda, sector_median, relative_rank, signal}}
    """
    from collections import defaultdict
    import numpy as _np

    # Compute sector medians
    sector_vals: Dict[str, list] = defaultdict(list)
    ticker_ev: Dict[str, float] = {}

    for r in scored_list:
        d   = r["data"]
        ev  = compute_ev_ebitda(d)
        ticker_ev[d["ticker"]] = ev
        if ev is not None:
            sector_vals[d.get("sector", "N/A")].append(ev)

    sector_medians: Dict[str, float] = {}
    for sec, vals in sector_vals.items():
        if vals:
            sector_medians[sec] = float(_np.median(vals))

    result: Dict[str, Dict] = {}
    for r in scored_list:
        d      = r["data"]
        ticker = d["ticker"]
        ev     = ticker_ev.get(ticker)
        sector = d.get("sector", "N/A")
        med    = sector_medians.get(sector)

        if ev is None:
            result[ticker] = {"ev_ebitda": None, "sector_median": med,
                               "ev_signal": "N/A", "ev_color": "#7a8499"}
            continue

        if med and med > 0:
            ratio = ev / med
            if   ratio <= 0.60: signal = "Deep Discount"; color = "#16a34a"
            elif ratio <= 0.85: signal = "Cheap";         color = "#22c55e"
            elif ratio <= 1.10: signal = "Fair";          color = "#eab308"
            elif ratio <= 1.40: signal = "Premium";       color = "#f97316"
            else:               signal = "Expensive";     color = "#dc2626"
        else:
            signal = "N/A"; color = "#7a8499"; ratio = None

        result[ticker] = {
            "ev_ebitda":      ev,
            "sector_median":  round(med, 1) if med else None,
            "ev_vs_sector":   round(ratio, 2) if ratio else None,
            "ev_signal":      signal,
            "ev_color":       color,
        }

    return result

# ══════════════════════════════════════════════════════════════
#  QUICK WIN #1: PIOTROSKI F-SCORE  (0–9)
#  9-factor accounting quality screen — Sloan (1996), Piotroski (2000)
#  8-9 = Strong Buy quality signal  |  0-2 = Short / Avoid
#  Zero new API calls — uses data already fetched in _fetch_fundamentals()
# ══════════════════════════════════════════════════════════════

def engine_piotroski(s: Dict) -> Tuple[int, Dict]:
    """
    Piotroski F-Score: 9 binary signals across 3 dimensions.

    PROFITABILITY (4 pts):
      F1 — ROA positive this year
      F2 — CFO positive this year
      F3 — ROA increased YoY
      F4 — Accruals: CFO > Net Income (cash earnings quality)

    LEVERAGE / LIQUIDITY (3 pts):
      F5 — Long-term debt decreased YoY
      F6 — Current ratio improved or > 1
      F7 — No share dilution (equity base not growing > 5%)

    OPERATING EFFICIENCY (2 pts):
      F8 — Gross margin improved (revenue net of receivables proxy)
      F9 — Asset turnover improved (revenue / equity proxy)
    """
    score = 0
    detail: Dict = {}
    signals: Dict[str, bool] = {}

    ni_l    = valid(s.get("ni_list",    []))
    cfo_l   = valid(s.get("cfo_list",   []))
    debt_l  = valid(s.get("debt_list",  []))
    equity_l= valid(s.get("equity_list",[]))
    recv_l  = valid(s.get("recv_list",  []))
    rev_l   = valid(s.get("rev_list",   []))
    assets_l= valid(s.get("eps_list",   []))  # total assets proxy via equity trend

    roa = sn(s.get("roa")) or 0.0

    # ── PROFITABILITY ─────────────────────────────────────────
    # F1: ROA positive
    f1 = roa > 0
    if f1: score += 1
    signals["F1_roa_positive"] = f1

    # F2: CFO positive in latest year
    f2 = bool(cfo_l and cfo_l[-1] > 0)
    if f2: score += 1
    signals["F2_cfo_positive"] = f2

    # F3: ROA increasing (PAT trend as proxy, since multi-year ROA not stored)
    f3 = False
    if len(ni_l) >= 2 and len(equity_l) >= 2:
        roa_now = ni_l[-1] / max(abs(equity_l[-1]), 1)
        roa_prv = ni_l[-2] / max(abs(equity_l[-2]), 1)
        f3 = roa_now > roa_prv
    if f3: score += 1
    signals["F3_roa_increasing"] = f3

    # F4: Accrual quality — CFO > Net Income (cash-backed earnings)
    f4 = False
    if cfo_l and ni_l:
        f4 = cfo_l[-1] > ni_l[-1]
    if f4: score += 1
    signals["F4_accrual_quality"] = f4

    # ── LEVERAGE / LIQUIDITY ──────────────────────────────────
    # F5: Long-term debt decreased YoY
    f5 = False
    if len(debt_l) >= 2:
        f5 = debt_l[-1] < debt_l[-2]
    if f5: score += 1
    signals["F5_debt_decreased"] = f5

    # F6: Current ratio — check if it's acceptable (> 1)
    cr = sn(s.get("current_ratio")) or 0
    f6 = cr > 1.0
    if f6: score += 1
    signals["F6_liquidity_ok"] = f6

    # F7: No meaningful share dilution (equity base not ballooning)
    f7 = False
    if len(equity_l) >= 2 and equity_l[-2] > 0:
        # Equity growth NOT explained by this year's profit ≈ fresh share issuance
        _ni_last = ni_l[-1] if ni_l else 0
        unexplained = (equity_l[-1] - equity_l[-2] - max(_ni_last, 0)) / abs(equity_l[-2])
        f7 = unexplained <= 0.05
    if f7: score += 1
    signals["F7_no_dilution"] = f7

    # ── OPERATING EFFICIENCY ──────────────────────────────────
    # F8: Gross margin improvement proxy (revenue growth > receivable growth)
    f8 = False
    if len(rev_l) >= 2 and len(recv_l) >= 2 and rev_l[-2] > 0:
        rev_g  = (rev_l[-1]  - rev_l[-2])  / abs(rev_l[-2])
        recv_g = (recv_l[-1] - recv_l[-2]) / max(abs(recv_l[-2]), 1)
        # Good: revenue growing faster than receivables
        f8 = rev_g > recv_g
    if f8: score += 1
    signals["F8_margin_efficiency"] = f8

    # F9: Asset turnover improvement (revenue / equity proxy)
    f9 = False
    if len(rev_l) >= 2 and len(equity_l) >= 2:
        at_now = rev_l[-1] / max(abs(equity_l[-1]), 1)
        at_prv = rev_l[-2] / max(abs(equity_l[-2]), 1)
        f9 = at_now > at_prv
    if f9: score += 1
    signals["F9_asset_turnover"] = f9

    # ── Label ─────────────────────────────────────────────────
    if   score >= 8: label = "Strong (8-9)"
    elif score >= 5: label = "Neutral (5-7)"
    elif score >= 3: label = "Weak (3-4)"
    else:            label = "Distress (0-2)"

    label_color = {
        "Strong (8-9)":   "#16a34a",
        "Neutral (5-7)":  "#eab308",
        "Weak (3-4)":     "#f97316",
        "Distress (0-2)": "#dc2626",
    }.get(label, "#7a8499")

    detail = {
        "total":       score,
        "label":       label,
        "color":       label_color,
        "signals":     signals,
        "profitability":  sum(1 for k in ("F1_roa_positive","F2_cfo_positive",
                                           "F3_roa_increasing","F4_accrual_quality")
                              if signals.get(k)),
        "leverage":       sum(1 for k in ("F5_debt_decreased","F6_liquidity_ok",
                                           "F7_no_dilution")
                              if signals.get(k)),
        "efficiency":     sum(1 for k in ("F8_margin_efficiency","F9_asset_turnover")
                              if signals.get(k)),
    }
    return score, detail

def engine_pestle(s: Dict, tailwinds: List[Dict]) -> Tuple[int, Dict]:
    """
    Rule-based PESTLE score.
    Each of 6 pillars scored 0-16.7, total 0-100.

    P — Political   : govt policy alignment, regulatory risk
    E — Economic    : macro sensitivity, INR exposure, commodity link
    S — Social      : demographic demand, ESG sensitivity, brand
    T — Technological: disruption risk vs moat, R&D investment
    L — Legal       : regulatory body exposure, litigation sector risk
    Env — Environmental: carbon intensity, green transition alignment
    """
    sector   = s.get("sector", "N/A")
    industry = (s.get("industry") or "").lower()
    base     = _PESTLE_SECTOR_MAP.get(sector, (5, 5, 5, 5, 5, 5))
    P, E, S, T, L, Env = [float(x) for x in base]

    flags:   List[str] = []
    detail:  Dict      = {}

    # ── Tailwind boosts ───────────────────────────────────────
    for tw in tailwinds:
        boosts = _TAILWIND_PESTLE_BOOST.get(tw["theme"], {})
        P   += boosts.get("P",   0)
        E   += boosts.get("E",   0)
        S   += boosts.get("S",   0)
        T   += boosts.get("T",   0)
        L   += boosts.get("L",   0)
        Env += boosts.get("Env", 0)
        if boosts:
            flags.append(f"✅ Policy tailwind: {tw['theme']}")

    # ── P — Political adjustments ─────────────────────────────
    de = num(s.get("de")) or 0
    if de > 2.0: P -= 2; flags.append("⚠ High debt → vulnerable to rate policy changes")
    # Export revenue proxy: IT/Pharma are USD earners
    if any(x in sector for x in ["Technology", "Healthcare"]):
        P += 2; flags.append("✅ USD earnings → hedged against INR depreciation")
    # PSU flag (govt-owned = high political risk but low closure risk)
    if any(x in (s.get("name","")).upper() for x in
           ["NTPC","ONGC","BHEL","SAIL","NMDC","BEL","HAL","IOC","BPCL","GAIL",
            "COALINDIA","POWERGRID","IRFC","RVNL","RAILTEL","IRCON"]):
        P += 1; flags.append("🏛 PSU — policy-driven upside, execution risk")

    # ── E — Economic adjustments ──────────────────────────────
    beta = sn(s.get("beta")) or 1.0
    if beta > 1.5:   E -= 2; flags.append("⚠ High beta (>1.5x) — macro sensitive")
    elif beta < 0.7: E += 2; flags.append("✅ Low beta (<0.7x) — defensive against cycles")
    # Commodity linkage via sector
    if sector in ("Basic Materials", "Energy"):
        E -= 2; flags.append("⚠ Commodity sector — earnings linked to global prices")
    # FCF positive = resilient in downturns
    fcf = s.get("fcf") or 0
    if fcf > 0: E += 1; flags.append("✅ Positive FCF — economically resilient")

    # ── S — Social adjustments ────────────────────────────────
    # Consumer brands have social moats
    if sector in ("Consumer Defensive",):
        S += 2; flags.append("✅ Consumer brand → pricing power, social moat")
    # High employee growth vs revenue = good social signal (jobs + growth)
    employees = s.get("employees") or 0
    mcap_cr   = sn(s.get("mcap_cr")) or 1
    if employees > 0 and mcap_cr > 0:
        rev_per_emp = (mcap_cr * 1e7) / max(employees, 1)  # very rough proxy
        if rev_per_emp > 5e6:
            S += 1; flags.append("✅ High revenue per employee — lean/productive")

    # ── T — Technological adjustments ─────────────────────────
    rd_pct = s.get("rd_pct") or 0
    if rd_pct > 5:
        T += 3; flags.append(f"✅ R&D spend {rd_pct:.1f}% of revenue — innovation moat")
    elif rd_pct > 2:
        T += 1; flags.append(f"✅ R&D spend {rd_pct:.1f}% of revenue")
    # Tech disruption risk for legacy sectors
    if any(x in industry for x in ["telecom", "cable", "newspaper", "print"]):
        T -= 3; flags.append("⚠ Disruption risk — legacy media/telecom")
    if any(x in industry for x in ["software", "cloud", "semiconductor", "data"]):
        T += 2; flags.append("✅ Technology moat sector")

    # ── L — Legal adjustments ─────────────────────────────────
    # High regulatory scrutiny sectors
    if sector == "Financial Services":
        L -= 1; flags.append("⚠ Financial sector — RBI/SEBI regulatory risk")
    if "pharma" in industry or "drug" in industry:
        L -= 2; flags.append("⚠ Pharma — USFDA/CDSCO regulatory overhang")
    if "insurance" in industry:
        L -= 1; flags.append("⚠ Insurance — IRDAI rate regulation risk")
    # Low debt = lower covenant/legal risk
    if de < 0.3: L += 2; flags.append("✅ Near debt-free → minimal legal/covenant risk")

    # ── Env — Environmental adjustments ───────────────────────
    if sector in ("Basic Materials", "Energy"):
        Env -= 3; flags.append("⚠ Carbon-intensive sector — ESG divestment risk")
    if any(x in industry for x in ["solar", "wind", "renewable", "electric vehicle"]):
        Env += 4; flags.append("✅ Green sector — ESG inflow beneficiary")
    if any(x in industry for x in ["chemical", "pesticide", "fertilizer"]):
        Env -= 1; flags.append("⚠ Chemical sector — environmental compliance costs")
    if sector == "Utilities" and "renewable" not in industry:
        Env -= 1

    # ── Normalise each to 0-16.7 ─────────────────────────────
    def norm(raw: float) -> float:
        return max(0, min(16.7, raw / 10 * 16.7))

    p_s   = norm(P);   e_s = norm(E);   s_s = norm(S)
    t_s   = norm(T);   l_s = norm(L);   env_s = norm(Env)
    total = round(p_s + e_s + s_s + t_s + l_s + env_s)
    total = max(0, min(100, total))

    detail = {
        "P_raw":   round(P, 1),   "P_score":   round(p_s, 1),
        "E_raw":   round(E, 1),   "E_score":   round(e_s, 1),
        "S_raw":   round(S, 1),   "S_score":   round(s_s, 1),
        "T_raw":   round(T, 1),   "T_score":   round(t_s, 1),
        "L_raw":   round(L, 1),   "L_score":   round(l_s, 1),
        "Env_raw": round(Env, 1), "Env_score": round(env_s, 1),
        "flags":   flags,
        "total":   total,
    }
    if   total >= 75: detail["label"] = "Favourable macro environment"
    elif total >= 60: detail["label"] = "Moderately positive"
    elif total >= 45: detail["label"] = "Neutral"
    elif total >= 30: detail["label"] = "Some macro headwinds"
    else:             detail["label"] = "Significant external risks"

    return total, detail


def engine_conviction(buffett: int, damani: int, mosl: int, kedia: int, dolly: int,
                       durability: int, cashflow: int, valuation: int,
                       red_flag_penalty: int, liquidity_score: int,
                       compounder_prob: int, cyc_penalty: int,
                       earn_cons: Optional[int] = None) -> Tuple[int, str, Dict]:
    """
    Long-horizon business conviction (0-100). Used for HOLD / REVIEW / EXIT and
    as the quality input to pick_score.

    v8 changes
      • Regime weights now multiply the block weights (they were computed and
        discarded before), then weights are re-normalised to 100.
      • The framework block blends "how many frameworks pass" with the
        regime-weighted framework average.
      • Earnings consistency is a block of its own; liquidity is down-weighted
        (it is a tradability gate, not a quality signal).
    """
    cw = cfg("conviction_weights", {})
    rw = REGIME_W
    fw_avg = (buffett * rw.get("buffett", 1.0) + damani * rw.get("damani", 1.0) +
              mosl * rw.get("mosl", 1.0) + kedia * rw.get("kedia", 1.0) +
              dolly * rw.get("dolly", 1.0)) / max(
              rw.get("buffett", 1.0) + rw.get("damani", 1.0) + rw.get("mosl", 1.0) +
              rw.get("kedia", 1.0) + rw.get("dolly", 1.0), 0.01)
    passes = sum([buffett >= 60, damani >= 60, mosl >= 60, kedia >= 60, dolly >= 60])
    convergence_score = min(100, passes * 25)
    framework_block = 0.5 * convergence_score + 0.5 * min(100, fw_avg * 1.25)

    blocks = [
        (framework_block, cw.get("framework_convergence", 15), 1.0),
        (durability,      cw.get("durability", 25),            rw.get("durability", 1.0)),
        (cashflow,        cw.get("cashflow_integrity", 20),    rw.get("cashflow", 1.0)),
        (valuation,       cw.get("valuation_norm", 15),        1.0),
        (compounder_prob, cw.get("compounder_probability", 10), 1.0),
        (liquidity_score, cw.get("liquidity_score", 5),        1.0),
    ]
    if earn_cons is not None:
        blocks.append((earn_cons, cw.get("earnings_consistency", 10), 1.0))
    wsum = sum(w * m for _, w, m in blocks) or 1
    raw = sum(v * w * m for v, w, m in blocks) / wsum

    raw -= red_flag_penalty * 0.5
    raw -= cyc_penalty * 0.3
    raw = max(0, min(100, raw))

    if raw >= 70:   label = "Institutional Conviction"
    elif raw >= 56: label = "Tactical Opportunity"
    elif raw >= 42: label = "Watchlist Candidate"
    elif raw >= 25: label = "Speculative Momentum"
    else:           label = "Avoid"

    label_colors = {
        "Institutional Conviction": "#16a34a", "Tactical Opportunity": "#0891b2",
        "Watchlist Candidate": "#eab308", "Speculative Momentum": "#f97316", "Avoid": "#dc2626",
    }
    detail = {
        "raw": round(raw, 1), "framework_avg": round(fw_avg, 1),
        "convergence_score": convergence_score,
        "red_flag_penalty": red_flag_penalty, "cyc_penalty": cyc_penalty,
        "label": label, "color": label_colors.get(label, "#7a8499"),
        "regime": MARKET_REGIME,
    }
    return int(raw), label, detail


# ══════════════════════════════════════════════════════════════


#  EXISTING LEGACY SCORING ENGINES (preserved from v5.1)
# ══════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════
#  QUICK WIN #2: RELATIVE STRENGTH RANKING  (0–99)
#  O'Neil-style RS rank: compares each stock's price performance
#  against the full NSE universe. RS 80+ = top 20% momentum.
#  Uses price fields from the v7.4 batched download (fetch_price_batch).
#  Called ONCE after full universe fetch — ranks across all stocks.
# ══════════════════════════════════════════════════════════════

def compute_rs_ranks(raw: List[Dict]) -> Dict[str, Dict]:
    """
    Relative-strength percentile (0-99) across the scored universe.
    Composite return = 40% 12M-skip-1M + 30% 6M + 30% 3M, using real returns
    from the 1Y price batch. Stocks with under ~6 months of history get no rank.
    """
    log.info(f"Computing relative strength for {len(raw)} stocks…")
    comp: Dict[str, float] = {}
    for s in raw:
        r3, r6, r121 = s.get("r3m"), s.get("r6m"), s.get("r12_1")
        if r3 is None or r6 is None:
            continue
        if r121 is None:
            comp[s["ticker"]] = 0.5 * r6 + 0.5 * r3
        else:
            comp[s["ticker"]] = 0.4 * r121 + 0.3 * r6 + 0.3 * r3
    arr = np.array(sorted(comp.values()), dtype=float)
    result: Dict[str, Dict] = {}
    for s in raw:
        tk = s.get("ticker", "")
        if tk not in comp or len(arr) < 2:
            result[tk] = {"rs_rank": None, "rs_52w": None, "rs_label": "N/A", "rs_color": "#7a8499"}
            continue
        rank = int(np.searchsorted(arr, comp[tk], side="left") / len(arr) * 99)
        rank = max(0, min(99, rank))
        result[tk] = {
            "rs_rank": rank, "rs_52w": round(comp[tk], 1),
            "rs_label": ("Leader" if rank >= 80 else "Strong" if rank >= 60 else
                         "Average" if rank >= 40 else "Laggard" if rank >= 20 else "Distress"),
            "rs_color": ("#16a34a" if rank >= 80 else "#22c55e" if rank >= 60 else
                         "#eab308" if rank >= 40 else "#f97316" if rank >= 20 else "#dc2626"),
        }
    log.info(f"RS ranks computed for {len(comp)} stocks. Leaders (≥80): "
             f"{sum(1 for v in result.values() if (v['rs_rank'] or 0) >= 80)}")
    return result


def engine_momentum(s: Dict, rs_rank: Optional[int]) -> Tuple[int, Dict]:
    """
    Price-trend score (0-100) for a one-month holding period.
      55  relative-strength percentile
      15  price above its 200-day average
      10  50-day average above 200-day (trend aligned)
      10  within 15% of the 52-week high
      10  calm tape (lower volatility)
     -10  stretched: up 30%+ in a month or 45%+ above the 200-DMA
    """
    d: Dict[str, Any] = {}
    if rs_rank is None:
        d["note"] = "Under 6 months of price history"
        return 0, d
    sc = rs_rank / 99 * 55
    price, d50, d200 = s.get("price") or 0, s.get("dma50"), s.get("dma200")
    if d200:
        d["above_200"] = price > d200
        if price > d200: sc += 15
        if d50 and d50 > d200: sc += 10; d["aligned"] = True
    ph = sn(s.get("pct_from_high"), 100)
    if ph <= 15: sc += 10
    vol = s.get("vol_ann")
    if vol is not None:
        sc += 10 if vol < 28 else 6 if vol < 38 else 2 if vol < 50 else 0
    r1 = s.get("r1m")
    vs200 = s.get("vs_dma200")
    if (r1 is not None and r1 > 30) or (vs200 is not None and vs200 > 45):
        sc -= 10; d["stretched"] = True
    sc = int(max(0, min(100, round(sc))))
    d["total"] = sc
    return sc, d


def engine_technical(s: Dict, rs_rank: Optional[int]) -> Tuple[int, Dict]:
    """
    Technical score (0-100) and entry signal — the second approval, next to
    fundamentals. Built for a 1-3 month position, buying strength in an
    established uptrend, never catching a falling knife.

      TREND      35  price > 200-DMA (10), 50-DMA > 200-DMA (8),
                     200-DMA rising (7), price > 50-DMA (5), price > rising EMA20 (5)
      MOMENTUM   25  RSI-14 in 50-70 (10; 45-50 / 70-75 = 5), MACD above signal (8),
                     MACD histogram rising (3), ADX > 20 with +DI > -DI (4)
      VOLUME     20  up-day / down-day volume (12), volume expanding (4),
                     delivery % >= 50 (4)
      STRUCTURE  20  near 52-week high (10), at a 55-day breakout (6),
                     not extended — within 3 ATR of the 50-DMA (4)
      PENALTIES      RSI > 78 (-8), more than 5 ATR above the 50-DMA (-8),
                     RS rank under 50 (-5)

    Signal
      BUY ZONE           approved, not stretched — enter now
      WAIT FOR PULLBACK  approved but stretched — enter near EMA20 / 50-DMA
      WATCH              decent but not approved yet
      AVOID              downtrend or weak
    Stop = price - 2.5 x ATR (bounded 5-15%), target = 2R.
    """
    t = s.get("tech") or {}
    d: Dict[str, Any] = {}
    if not t or s.get("dma200") is None:
        d.update(score=0, signal="AVOID", ok=False,
                 fails=["Not enough price history for technicals"], parts={})
        return 0, d

    tc = cfg("technical", {}) or {}
    price = s.get("price") or 0
    d50, d200 = s.get("dma50"), s.get("dma200")
    rsi, adx = t.get("rsi14"), t.get("adx14")
    slope = t.get("dma200_slope")
    ext = t.get("ext_atr_50")

    trend = 0
    if price > d200: trend += 10
    if d50 and d50 > d200: trend += 8
    if slope is not None and slope > 0: trend += 7
    if d50 and price > d50: trend += 5
    if price > t.get("ema20", 1e18) and t.get("ema20_rising"): trend += 5

    mom = 0
    if rsi is not None:
        mom += 10 if 50 <= rsi <= 70 else 5 if (45 <= rsi < 50 or 70 < rsi <= 75) else 0
    if t.get("macd_above_signal"): mom += 8
    if t.get("macd_hist_rising"): mom += 3
    if adx is not None and adx > 20 and t.get("plus_di_above"): mom += 4

    vol = 0
    udv = t.get("updown_vol")
    if udv is not None:
        vol += 12 if udv >= 1.3 else 8 if udv >= 1.1 else 4 if udv >= 0.9 else 0
    if (t.get("vol_20_50") or 0) >= 1.1 and price > (d50 or 0): vol += 4
    if (s.get("delivery_pct") or 0) >= 50: vol += 4

    struct = 0
    ph = sn(s.get("pct_from_high"), 100)
    struct += 10 if ph <= 10 else 6 if ph <= 20 else 3 if ph <= 25 else 0
    if t.get("near_55d_high"): struct += 6
    if ext is not None and ext <= 3: struct += 4

    pen = 0
    if rsi is not None and rsi > 78: pen += 8
    if ext is not None and ext > 5: pen += 8
    if rs_rank is not None and rs_rank < 50: pen += 5

    score = int(max(0, min(100, trend + mom + vol + struct - pen)))
    parts = {"trend": trend, "momentum": mom, "volume": vol, "structure": struct, "penalty": -pen}

    # Technical gate
    min_sc = tc.get("min_score", 60)
    fails: List[str] = []
    if price < d200: fails.append("Price below 200-DMA (downtrend)")
    if slope is not None and slope < tc.get("min_dma200_slope", -0.5):
        fails.append("200-DMA is falling")
    if d50 and price < d50 * tc.get("max_below_50dma", 0.97):
        fails.append("More than 3% below the 50-DMA")
    if rsi is not None and rsi >= tc.get("max_rsi", 80):
        fails.append(f"RSI {rsi:.0f} — overbought")
    if score < min_sc:
        fails.append(f"Technical score {score} < {min_sc}")
    ok = not fails

    stretched = (rsi is not None and rsi > 72) or (ext is not None and ext > 3)
    if ok and not stretched:
        signal = "BUY ZONE"
    elif ok:
        signal = "WAIT FOR PULLBACK"
    elif score >= 45 and price >= d200:
        signal = "WATCH"
    else:
        signal = "AVOID"

    atr = t.get("atr14") or 0
    stop_pct = None
    if atr and price:
        stop_pct = round(max(5.0, min(15.0, 2.5 * atr / price * 100)), 1)
    entry = round(price, 2)
    if signal == "WAIT FOR PULLBACK":
        entry = round(max(t.get("ema20") or 0, d50 or 0), 2)
    stop = round(entry * (1 - stop_pct / 100), 2) if stop_pct else None
    target = round(entry + 2 * (entry - stop), 2) if stop else None

    d.update(score=score, parts=parts, ok=ok, fails=fails, signal=signal,
             stretched=stretched, rsi=rsi, adx=adx, macd_bull=t.get("macd_above_signal"),
             updown_vol=udv, dma200_slope=slope, ext_atr_50=ext,
             atr_pct=t.get("atr_pct"), entry=entry, stop=stop, stop_pct=stop_pct,
             target=target, breakout=t.get("near_55d_high"))
    return score, d


_PICK_W = {   # momentum, earnings, quality, valuation
    "BULL":     (40, 20, 25, 15),
    "SIDEWAYS": (30, 20, 30, 20),
    "BEAR":     (25, 15, 40, 20),
    "RISK_OFF": (20, 15, 45, 20),
}

def engine_pick_score(r: Dict, e: Optional[Dict]) -> Dict:
    """
    One-month ranking score. This — not conviction — orders the shortlist.

    Blocks (weights tilt with regime, see _PICK_W / config "pick_weights"):
      momentum   engine_momentum
      earnings   latest-quarter signal (YoY revenue & PAT, acceleration, recency);
                 45 if no quarterly data, so missing data is neither good nor bad
      quality    mean of durability, cash-flow integrity, earnings consistency
      valuation  mean of absolute and sector-relative valuation
    Then: minus 0.4 x red-flag penalty, minus 8 if data_quality < 70.

    Gates — a stock failing any of these is never shortlisted, whatever it scores.
    """
    s = r["data"]
    w = cfg(f"pick_weights.{MARKET_REGIME}", None) or _PICK_W.get(MARKET_REGIME, _PICK_W["SIDEWAYS"])
    wm, we, wq, wv = [float(x) for x in w]
    tot = wm + we + wq + wv

    # v8.2: momentum block = half RS/trend momentum, half technical engine
    m = round(0.5 * r.get("momentum", 0) + 0.5 * r.get("technical", 0))
    eq = min(100, e["signal_score"]) if e else 45
    q = round((r["durability"] + r["cashflow_integrity"] + r.get("earn_consistency", 0)) / 3)
    v = r.get("valuation_blend", r.get("valuation_norm", 0))
    parts = {"momentum": round(m * wm / tot, 1), "earnings": round(eq * we / tot, 1),
             "quality": round(q * wq / tot, 1), "valuation": round(v * wv / tot, 1)}
    score = sum(parts.values())
    pen = r["rf_detail"]["penalty"] * 0.4 + (8 if r.get("data_quality", 100) < 70 else 0)
    score = int(max(0, min(100, round(score - pen))))

    g = cfg("pick_gates", {})
    fg = cfg("fundamental_gates", {}) or {}
    fails: List[str] = []
    # ── Fundamental approval ──
    if r["conviction"] < fg.get("min_conviction", 42):
        fails.append(f"Fundamentals: conviction {r['conviction']} < {fg.get('min_conviction', 42)}")
    if q < fg.get("min_quality", 50):
        fails.append(f"Fundamentals: quality {q} < {fg.get('min_quality', 50)}")
    if r["red_flag_severity"] in ("HIGH", "EXTREME"):
        fails.append(f"{r['red_flag_severity'].title()} red flag")
    if r["conviction_label"] == "Avoid":
        fails.append("Business quality rated Avoid")
    if sn(s.get("mcap_cr")) < g.get("min_mcap_cr", 500):
        fails.append(f"Market cap under ₹{g.get('min_mcap_cr', 500)} cr")
    if sn(s.get("daily_traded_cr")) < g.get("min_traded_cr", 2):
        fails.append(f"Trades under ₹{g.get('min_traded_cr', 2)} cr a day")
    if r.get("data_quality", 0) < g.get("min_data_quality", 60):
        fails.append("Too much data missing")
    if r.get("rs_rank") is None:
        fails.append("Under 6 months of price history")
    if (s.get("dma200") and (s.get("price") or 0) < s["dma200"] and g.get("require_above_200dma", True)
            and not cfg("technical.required", True)):      # covered by the technical gate
        fails.append("Below its 200-day average")
    if s.get("r1m") is not None and s["r1m"] < g.get("max_1m_drop", -12):
        fails.append(f"Fell {abs(s['r1m']):.0f}% in the last month")
    if e and e.get("ni_yoy") is not None and e["ni_yoy"] < -25:
        fails.append(f"Latest quarter profit down {abs(e['ni_yoy']):.0f}% YoY")

    _px_fail = ("Under 6 months", "Below its 200-day", "Fell ")
    fund_ok = not [f for f in fails if not f.startswith(_px_fail)]
    # ── Technical approval ──
    td = r.get("tech_detail", {}) or {}
    tech_ok = bool(td.get("ok"))
    if cfg("technical.required", True):
        fails += ["Technicals: " + f for f in td.get("fails", [])]

    vol = s.get("vol_ann") or 35
    stop = td.get("stop_pct") or round(max(6.0, min(12.0, 1.2 * vol / math.sqrt(12))), 1)
    return {"score": score, "parts": parts, "weights": [wm, we, wq, wv],
            "inputs": {"momentum": m, "earnings": eq, "quality": q, "valuation": v},
            "penalty": round(pen, 1), "ok": not fails, "fails": fails,
            "fund_ok": fund_ok, "tech_ok": tech_ok,
            "signal": td.get("signal", "AVOID"),
            "entry": td.get("entry"), "stop": td.get("stop"), "target": td.get("target"),
            "stop_pct": stop, "has_earnings": bool(e)}


def pick_reasons(r: Dict, e: Optional[Dict]) -> Tuple[List[str], List[str]]:
    """Plain-English why / watch-out lines for the dashboard."""
    s = r["data"]; why: List[str] = []; risk: List[str] = []
    rs = r.get("rs_rank")
    if rs is not None and rs >= 70:
        why.append(f"Stronger price trend than {rs}% of the universe"
                   + (f" (6M {s['r6m']:+.0f}%)" if s.get("r6m") is not None else ""))
    if s.get("vs_dma200") is not None and s["vs_dma200"] > 0:
        why.append(f"{s['vs_dma200']:.0f}% above its 200-day average")
    if e:
        if e.get("ni_yoy") is not None and e["ni_yoy"] >= 15:
            why.append(f"Latest quarter ({e['latest_quarter']}) profit up {e['ni_yoy']:.0f}% YoY")
        elif e.get("rev_yoy") is not None and e["rev_yoy"] >= 15:
            why.append(f"Latest quarter ({e['latest_quarter']}) revenue up {e['rev_yoy']:.0f}% YoY")
        if e.get("accelerating"): why.append("Revenue growth accelerated versus the prior quarter")
        if e.get("days_since", 0) > 120: risk.append(f"Last reported quarter is {e['days_since']} days old")
    else:
        risk.append("No quarterly results available — earnings block scored neutral")
    dd, cf = r["durability_detail"], r["cf_detail"]
    if dd.get("roce_avg") is not None and dd["roce_avg"] >= 18:
        why.append(f"ROCE averaged {dd['roce_avg']:.0f}% over the available years")
    if dd.get("roe_avg") is not None and dd["roe_avg"] >= 14:
        why.append(f"ROE averaged {dd['roe_avg']:.0f}%")
    if cf.get("cfo_pat_avg") is not None and cf["cfo_pat_avg"] >= 0.9:
        why.append(f"Profit backed by cash (CFO/PAT {cf['cfo_pat_avg']:.2f})")
    sr = r.get("sector_rel_detail", {})
    if sr.get("pe_vs_sector") is not None and sr["pe_vs_sector"] <= 0.85:
        why.append(f"P/E {sn(s.get('pe')):.0f} vs sector median {sr['pe_sector_median']:.0f}")
    if r.get("tailwinds"):
        why.append("Policy tailwind: " + r["tailwinds"][0]["theme"])
    for f in r.get("red_flags", []):
        if "N/A" in f: continue
        risk.append(f.replace("🔴 ", "").replace("🟠 ", ""))
    td = r.get("tech_detail", {}) or {}
    if td.get("ok"):
        bits = []
        if td.get("rsi") is not None: bits.append(f"RSI {td['rsi']:.0f}")
        if td.get("macd_bull"): bits.append("MACD bullish")
        if td.get("updown_vol") and td["updown_vol"] >= 1.2: bits.append(f"up/down volume {td['updown_vol']:.1f}x")
        if td.get("breakout"): bits.append("at a 55-day breakout")
        why.insert(0, f"Technicals approved ({td['score']}/100): " + ", ".join(bits))
    if td.get("signal") == "WAIT FOR PULLBACK" and td.get("entry"):
        risk.insert(0, f"Stretched — better entry near ₹{td['entry']:,.0f} (EMA20 / 50-DMA)")
    elif r.get("mom_detail", {}).get("stretched"):
        risk.append("Price is stretched after a sharp run — pullback risk")
    if sr.get("pe_vs_sector") is not None and sr["pe_vs_sector"] >= 1.6:
        risk.append(f"P/E is {sr['pe_vs_sector']:.1f}x the sector median")
    if (s.get("vol_ann") or 0) >= 50:
        risk.append(f"Very volatile ({s['vol_ann']:.0f}% annualised)")
    if r.get("dq_missing"):
        risk.append("Missing data: " + ", ".join(r["dq_missing"][:3]))
    return why[:5], risk[:5]


def fetch_nse_delivery() -> Dict[str, float]:
    """Delivery % per symbol from NSE's official daily file
    (sec_bhavdata_full_DDMMYYYY.csv). Optional: returns {} on any failure."""
    if not cfg("data.nse_delivery", True):
        return {}
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Accept": "text/csv,*/*", "Referer": "https://www.nseindia.com/"}
    base = cfg("data.nse_delivery_url",
               "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d}.csv")
    day = datetime.now()
    for _ in range(6):                       # walk back over weekends / holidays
        if day.weekday() < 5:
            try:
                r = requests.get(base.format(d=day.strftime("%d%m%Y")), headers=hdr, timeout=20)
                if r.ok and len(r.text) > 5000:
                    df = pd.read_csv(io.StringIO(r.text))
                    df.columns = [c.strip().upper() for c in df.columns]
                    df = df[df["SERIES"].astype(str).str.strip().isin(["EQ", "BE"])]
                    out = {}
                    for sym, dp in zip(df["SYMBOL"], df["DELIV_PER"]):
                        try: out[str(sym).strip()] = float(str(dp).strip())
                        except ValueError: pass
                    log.info(f"NSE delivery data for {day:%d %b}: {len(out)} symbols")
                    return out
            except Exception as ex:
                log.debug(f"NSE delivery fetch {day:%d%m%Y}: {ex}")
        day -= timedelta(days=1)
    log.warning("NSE delivery file not reachable — delivery % left blank this run")
    return {}


def score_buffett(s: Dict) -> int:
    p = 0
    roe = sn(s.get("roe"))
    if roe is not None:
        p += 15 if roe>=25 else 12 if roe>=20 else 10 if roe>=15 else 5 if roe>=10 else 0
    om = sn(s.get("op_margin"))
    if om is not None:
        p += 10 if om>=25 else 8 if om>=15 else 5 if om>=10 else 0
    de = num(s.get("de"))
    if is_lender(s):
        p += 5            # leverage is the business model for a lender — neutral credit
    elif de is not None:
        p += 10 if de<=0.3 else 7 if de<=0.5 else 4 if de<=1.0 else 0
    cr = sn(s.get("current_ratio"))
    if cr is not None:
        p += 5 if cr>=2 else 3 if cr>=1.5 else 1 if cr>=1 else 0
    fcf = s.get("fcf")
    if fcf is not None and fcf > 0: p += 5
    eg = sn(s.get("eps_growth"))
    if eg is not None:
        p += 12 if eg>=20 else 9 if eg>=10 else 5 if eg>=5 else 0
    rg = sn(s.get("rev_growth"))
    if rg is not None:
        p += 8 if rg>=15 else 5 if rg>=10 else 2 if rg>=5 else 0
    pe = sn(s.get("pe"))
    if pe and pe > 0:
        p += 15 if pe<=15 else 12 if pe<=20 else 8 if pe<=25 else 4 if pe<=35 else 0
    pb = sn(s.get("pb"))
    if pb and pb > 0:
        p += 10 if pb<=1.5 else 7 if pb<=3 else 4 if pb<=5 else 0
    ph = (sn(s.get("pct_from_high")) or 0)
    p += 10 if ph>=35 else 8 if ph>=25 else 5 if ph>=15 else 2 if ph>=5 else 0
    return max(0, min(100, p))

def bucket_buffett(s: Dict, score: int) -> Tuple[str, str]:
    near_low = s.get("pct_from_low", 100) <= 15
    if score>=75: return ("STRONG BUY · 52W LOW","#0a8754") if near_low else ("STRONG BUY","#16a34a")
    if score>=60: return ("BUY · VALUE OPP","#0891b2") if near_low else ("BUY","#22c55e")
    if score>=45: return ("WATCH","#eab308")
    if score>=30: return ("HOLD / RESEARCH","#f97316")
    return ("AVOID","#dc2626")

def score_damani(s: Dict) -> Tuple[int, List[str]]:
    sc, rs = 0, []
    roe = sn(s.get("roe"))
    if roe is not None:
        if roe>=20: sc+=25; rs.append(f"Capital-efficient: ROE {roe:.1f}%")
        elif roe>=15: sc+=18
        elif roe>=10: sc+=8
    de = num(s.get("de"))
    if de is not None:
        if de<=0.2: sc+=20; rs.append(f"Virtually debt-free: D/E {de:.2f}")
        elif de<=0.5: sc+=12
    om = sn(s.get("op_margin"))
    if om is not None:
        if om>=25: sc+=15; rs.append(f"Pricing power: op margin {om:.1f}%")
        elif om>=15: sc+=10
    if s.get("fcf") and s["fcf"] > 0: sc+=15; rs.append("Positive free cash flow")
    if s.get("sector") in DAMANI_SECTORS: sc+=15; rs.append(f"Moat sector ({s.get('sector','')})")
    if (sn(s.get("mcap_cr")) or 0) >= 5000: sc+=10
    return sc, rs

def score_qglp(s: Dict) -> Tuple[int, List[str]]:
    sc, rs = 0, []
    roe = sn(s.get("roe"))
    if roe is not None:
        if roe>=18: sc+=20; rs.append(f"Q ✓ ROE {roe:.1f}%")
        elif roe>=12: sc+=10
    de = num(s.get("de"))
    if de is not None and de<=0.5: sc+=10
    om = sn(s.get("op_margin"))
    if om and om>=15: sc+=10
    eg = sn(s.get("eps_growth"))
    if eg is not None:
        if eg>=20: sc+=15; rs.append(f"G ✓ EPS +{eg:.1f}%")
        elif eg>=15: sc+=12
        elif eg>=10: sc+=6
    rg = sn(s.get("rev_growth"))
    if rg and rg>=15: sc+=10
    if (sn(s.get("mcap_cr")) or 0)>=5000: sc+=8
    if om and om>=20: sc+=7; rs.append("L ✓ Margin moat")
    pe = sn(s.get("pe")); eps_g = sn(s.get("eps_growth"))
    if pe and eps_g and eps_g > 0:
        peg = pe/eps_g
        if peg<=1: sc+=20; rs.append(f"P ✓ PEG {peg:.2f}")
        elif peg<=1.5: sc+=14
        elif peg<=2: sc+=7
    return sc, rs

def score_kedia(s: Dict) -> Tuple[int, List[str]]:
    sc, rs = 0, []
    mcap = sn(s.get("mcap_cr")) or 0
    if 500<=mcap<=7500: sc+=25; rs.append(f"S ✓ Mcap ₹{mcap:,.0f}cr")
    elif mcap<=15000: sc+=12
    rg = sn(s.get("rev_growth"))
    if rg:
        if rg>=25: sc+=25; rs.append(f"Aspiration ✓ Rev +{rg:.1f}%")
        elif rg>=15: sc+=15
    roe = sn(s.get("roe"))
    if roe:
        if roe>=18: sc+=20; rs.append(f"Execution ✓ ROE {roe:.1f}%")
        elif roe>=12: sc+=10
    if s.get("sector") in KEDIA_SECTORS: sc+=15; rs.append(f"Scalable sector ({s.get('sector','')})")
    eg = sn(s.get("eps_growth"))
    if eg:
        if eg>=25: sc+=15; rs.append(f"Rerating: EPS +{eg:.1f}%")
        elif eg>=15: sc+=8
    return sc, rs

def score_dolly(s: Dict) -> Tuple[int, List[str]]:
    sc, rs = 0, []
    mcap = sn(s.get("mcap_cr")) or 0
    if 500<=mcap<=10000: sc+=20; rs.append(f"Mid/small cap ₹{mcap:,.0f}cr")
    elif mcap<=20000: sc+=10
    pe = sn(s.get("pe"))
    if pe and pe > 0:
        if pe<=15: sc+=20; rs.append(f"Value ✓ P/E {pe:.1f}")
        elif pe<=25: sc+=12
    pb = sn(s.get("pb"))
    if pb and pb > 0:
        if pb<=2: sc+=15
        elif pb<=4: sc+=8
    rg = sn(s.get("rev_growth"))
    if rg:
        if rg>=20: sc+=20; rs.append(f"Momentum ✓ Sales +{rg:.1f}%")
        elif rg>=10: sc+=10
    if s.get("sector") in DOLLY_SECTORS: sc+=15; rs.append(f"Hunting ground ({s.get('sector','')})")
    if (sn(s.get("roe")) or 0)>=12: sc+=10
    return sc, rs

def score_penny(s: Dict, tw: List[Dict]) -> Tuple[int, List[str], bool]:
    price = s.get("price") or 0
    mcap  = sn(s.get("mcap_cr")) or 0
    pc = cfg("penny", {"max_price":150,"min_mcap_cr":200,"max_mcap_cr":15000})
    if not (price<=pc["max_price"] and pc["min_mcap_cr"]<=mcap<=pc["max_mcap_cr"]
            and sn(s.get("rev_growth")) is not None):
        return 0, [], False
    sc, rs = 0, []
    if tw:
        sc += min(40, 15 + 10*len(tw))
        rs.append(f"Tailwind: {', '.join(t['theme'] for t in tw)}")
    rg = sn(s.get("rev_growth")) or 0
    if rg>=25: sc+=15; rs.append(f"Strong topline +{rg:.1f}%")
    elif rg>=15: sc+=12; rs.append(f"Revenue accelerating +{rg:.1f}%")
    elif rg>=5: sc+=6
    eg = sn(s.get("eps_growth")) or 0
    if eg>=20: sc+=10; rs.append(f"EPS rerating +{eg:.1f}%")
    de = num(s.get("de"))
    if de is not None:
        if de<=0.5: sc+=10; rs.append(f"Manageable debt D/E {de:.2f}")
        elif de<=1.5: sc+=5
    if (sn(s.get("roe")) or 0)>0: sc+=5; rs.append("Profitable")
    if (sn(s.get("pct_from_low")) or 0)>=30: sc+=10; rs.append(f"Up {s['pct_from_low']:.0f}% from 52w low")
    elif (sn(s.get("pct_from_low")) or 0)>=15: sc+=5
    flags = []
    if de and de>2: flags.append("HIGH DEBT")
    if (sn(s.get("roe")) or 0)<0: flags.append("LOSS-MAKING")
    if (sn(s.get("pe")) or 0)>80: flags.append("EXTREME P/E")
    if mcap<500: flags.append("MICRO-CAP")
    return sc, rs + ([f"⚠ {' / '.join(flags)}"] if flags else []), True

def penny_bucket(sc: int) -> Tuple[str, str]:
    if sc>=65: return ("HIGH CONVICTION PENNY","#16a34a")
    if sc>=50: return ("WORTH TRACKING","#0891b2")
    if sc>=35: return ("SPECULATIVE","#eab308")
    return ("AVOID","#dc2626")

def qualitative_tags(s: Dict) -> List[str]:
    t = []
    de = num(s.get("de"))
    if de is not None and de<=0.1: t.append("Debt-free")
    om = sn(s.get("op_margin")) or 0
    if om>=25: t.append("Pricing power")
    if (s.get("fcf") or 0)>0 and om>=20: t.append("Cash machine")
    if (sn(s.get("rev_growth")) or 0)>=30: t.append("Hyper-growth")
    if (sn(s.get("roe")) or 0)>=25: t.append("Best-in-class ROE")
    mcap = sn(s.get("mcap_cr")) or 0
    if mcap<5000: t.append("Small-cap")
    elif mcap<20000: t.append("Mid-cap")
    else: t.append("Large-cap")
    if s.get("pct_from_low", 100)<=15: t.append("Near 52W low")
    if (sn(s.get("pct_from_high")) or 0)>=30: t.append("Margin of safety")
    if (sn(s.get("div_yield")) or 0)>=3: t.append("Dividend payer")
    pe = sn(s.get("pe")); eg = sn(s.get("eps_growth")) or 0
    if pe and eg>0 and pe/eg<=1: t.append("Low PEG")
    return t

# ══════════════════════════════════════════════════════════════
#  EARNINGS ANALYSIS
# ══════════════════════════════════════════════════════════════

def _earnings_inner(yticker: str) -> Optional[Dict]:
    t = yf.Ticker(yticker)
    q = t.quarterly_income_stmt
    if q is None or q.empty:
        q = t.quarterly_financials
    if q is None or q.empty: return None
    cols = sorted(q.columns, reverse=True)
    if len(cols) < 2: return None

    def gr(names):
        for n in names:
            if n in q.index: return q.loc[n]
        return None

    rev = gr(["Total Revenue","TotalRevenue","Operating Revenue"])
    ni  = gr(["Net Income","NetIncome","Net Income Common Stockholders"])
    if rev is None: return None

    rev_vals = [(c, float(rev[c])) for c in cols if c in rev.index and pd.notna(rev[c])]
    ni_vals  = [(c, float(ni[c]))  for c in cols if ni is not None and c in ni.index and pd.notna(ni[c])]
    if len(rev_vals) < 2: return None

    latest = rev_vals[0][0]
    if hasattr(latest, "to_pydatetime"): latest = latest.to_pydatetime()
    days_since = (datetime.now() - latest).days

    def pct(a, b):
        return (a-b)/abs(b)*100 if b and abs(b) > 1e-6 else None

    rev_qoq  = pct(rev_vals[0][1], rev_vals[1][1])
    rev_yoy  = pct(rev_vals[0][1], rev_vals[4][1]) if len(rev_vals)>=5 else None
    prev_qoq = pct(rev_vals[1][1], rev_vals[2][1]) if len(rev_vals)>=3 else None
    accel    = (rev_qoq is not None and prev_qoq is not None and rev_qoq > prev_qoq)
    ni_qoq   = pct(ni_vals[0][1], ni_vals[1][1]) if len(ni_vals)>=2 else None
    ni_yoy   = pct(ni_vals[0][1], ni_vals[4][1]) if len(ni_vals)>=5 else None

    rev_history = [(d.strftime("%b-%y"), v/1e7) for d, v in rev_vals[:5]]
    ni_history  = [(d.strftime("%b-%y"), v/1e7) for d, v in ni_vals[:5]] if ni_vals else []

    sig, reasons = 0, []
    if rev_yoy is not None:
        if rev_yoy >= 25:   sig += 30; reasons.append(f"Revenue YoY +{rev_yoy:.1f}%")
        elif rev_yoy >= 15: sig += 22; reasons.append(f"Revenue YoY +{rev_yoy:.1f}%")
        elif rev_yoy >= 8:  sig += 12
        elif rev_yoy < 0:   reasons.append(f"⚠ Revenue YoY {rev_yoy:.1f}%")
    if ni_yoy is not None:
        if ni_yoy >= 30:    sig += 25; reasons.append(f"PAT YoY +{ni_yoy:.1f}%")
        elif ni_yoy >= 15:  sig += 18; reasons.append(f"PAT YoY +{ni_yoy:.1f}%")
        elif ni_yoy >= 5:   sig += 10
        elif ni_yoy < 0:    reasons.append(f"⚠ PAT YoY {ni_yoy:.1f}%")
    if accel:   sig += 20; reasons.append("Growth ACCELERATING vs prev quarter")
    if rev_qoq and rev_qoq >= 5: sig += 10
    if days_since <= EARNINGS_LOOKBACK: sig += 15; reasons.append(f"Reported {days_since}d ago")

    if sig >= 70:   signal = ("STRONG BUY", "#16a34a")
    elif sig >= 50: signal = ("BUY",         "#22c55e")
    elif sig >= 30: signal = ("HOLD",        "#eab308")
    else:           signal = ("WEAK",        "#dc2626")

    return {
        "is_recent": days_since <= EARNINGS_LOOKBACK,
        "days_since": days_since,
        "latest_quarter": latest.strftime("%b %Y"),
        "rev_qoq": rev_qoq, "rev_yoy": rev_yoy,
        "ni_qoq":  ni_qoq,  "ni_yoy":  ni_yoy,
        "accelerating": accel,
        "signal_score": sig, "signal": signal,
        "reasons": reasons,
        "rev_history": rev_history,
        "ni_history": ni_history,
    }

def analyze_earnings(yticker: str) -> Optional[Dict]:
    return with_retry(_earnings_inner, yticker)

def fetch_earnings_batch(ytickers: List[str]) -> Dict[str, Dict]:
    out = {}
    start = time.time()
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs = {ex.submit(analyze_earnings, yt): yt for yt in ytickers}
        done = 0
        for f in as_completed(futs):
            done += 1
            yt = futs[f]; tk = yt.replace(".NS", "")
            try:
                res = f.result()
                if res: out[tk] = res
            except Exception: pass
            if done % PROGRESS_EVERY == 0 or done == len(futs):
                log.info(f"  Earnings [{done}/{len(futs)}] elapsed {(time.time()-start)/60:.1f}m")
    return out


# ══════════════════════════════════════════════════════════════
#  PRICE TARGETS
# ══════════════════════════════════════════════════════════════

def calculate_targets(s: Dict, earnings: Optional[Dict]) -> Optional[Dict]:
    pe = sn(s.get("pe")); fwd_pe = sn(s.get("forward_pe")); price = s.get("price")
    if not pe or pe <= 0 or pe > 200 or not price: return None
    eps = price / pe
    # v8: growth = the LOWER of 3Y PAT CAGR and latest-quarter YoY, capped at 25%.
    # A single strong quarter can no longer produce a +60% "base case".
    cands = [x for x in (num(s.get("eps_growth")),
                         earnings.get("ni_yoy") if earnings else None) if x is not None]
    g = (min(cands) if cands else 0) / 100
    g = max(min(g, 0.25), -0.20)
    fwd_eps = eps * (1 + g)
    bear_pe = pe * 0.80
    base_pe = fwd_pe if (fwd_pe and 0 < fwd_pe < 100) else pe
    bull_pe = pe * 1.20
    return {
        "current": price,
        "bear": round(bear_pe * eps, 2),
        "base": round(base_pe * fwd_eps, 2),
        "bull": round(bull_pe * fwd_eps, 2),
        "bear_upside": round((bear_pe*eps/price - 1)*100, 1),
        "base_upside": round((base_pe*fwd_eps/price - 1)*100, 1),
        "bull_upside": round((bull_pe*fwd_eps/price - 1)*100, 1),
        "method": f"Trailing EPS ₹{eps:.1f} → Fwd EPS ₹{fwd_eps:.1f} ({g*100:+.0f}%) × scenario P/E",
    }


# ══════════════════════════════════════════════════════════════
#  SVG CHARTS
# ══════════════════════════════════════════════════════════════

def svg_bar_chart(history: List[Tuple], title: str,
                  color="#22c55e", neg_color="#dc2626") -> str:
    if not history: return ""
    data = list(reversed(history))
    w, h, pad = 360, 130, 22
    cw = (w - 2*pad) / max(len(data), 1)
    vals = [v for _, v in data]
    vmax = max(vals + [0.01]); vmin = min(vals + [0])
    bh_max = h - 2*pad - 12
    bars = ""
    for i, (lbl, v) in enumerate(data):
        x = pad + i*cw + 2; bw = cw - 4
        if v >= 0:
            bh = (v/vmax)*bh_max if vmax > 0 else 0
            y = h - pad - bh; c = color
        else:
            bh = (abs(v)/max(abs(vmin), 0.01))*(bh_max*0.3)
            y = h - pad; c = neg_color
        bars += (f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{c}" rx="1"/>'
                 f'<text x="{x+bw/2:.1f}" y="{y-3:.1f}" fill="#d4d9e4" font-size="9" text-anchor="middle">{v:,.0f}</text>'
                 f'<text x="{x+bw/2:.1f}" y="{h-pad+12:.1f}" fill="#7a8499" font-size="9" text-anchor="middle">{lbl}</text>')
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{pad}" y="14" fill="#ff8c00" font-size="10" font-weight="700">{title}</text>'
            f'<line x1="{pad}" y1="{h-pad}" x2="{w-pad}" y2="{h-pad}" stroke="#1f2638"/>'
            f'{bars}</svg>')

def svg_trend_chart(values: List[Optional[float]], title: str,
                    color="#3b82f6", target_line: Optional[float] = None) -> str:
    """Line chart for multi-year trends (ROCE, margins, CFO/PAT, debt)."""
    v = [x for x in values if x is not None]
    if len(v) < 2: return ""
    w, h, pad = 300, 100, 20
    vmax = max(v); vmin = min(v)
    span = vmax - vmin or 1
    pts = []
    for i, val in enumerate(v):
        x = pad + i * (w - 2*pad) / max(len(v)-1, 1)
        y = h - pad - (val - vmin) / span * (h - 2*pad)
        pts.append(f"{x:.1f},{y:.1f}")
    polyline = " ".join(pts)
    tgt_line = ""
    if target_line is not None and vmin <= target_line <= vmax:
        ty = h - pad - (target_line - vmin) / span * (h - 2*pad)
        tgt_line = f'<line x1="{pad}" y1="{ty:.1f}" x2="{w-pad}" y2="{ty:.1f}" stroke="#ff8c00" stroke-dasharray="3,3" stroke-width="1"/>'
    dots = "".join(
        f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="3" fill="{color}"/>'
        for p in pts
    )
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{pad}" y="12" fill="#ff8c00" font-size="9" font-weight="700">{title}</text>'
            f'<polyline points="{polyline}" fill="none" stroke="{color}" stroke-width="2"/>'
            f'{dots}{tgt_line}</svg>')


# ══════════════════════════════════════════════════════════════
#  PDF GENERATOR
# ══════════════════════════════════════════════════════════════

def generate_pdf(scored: List[Dict], penny_scored: List[Dict],
                 earnings_map: Dict, targets_map: Dict,
                 failed: List[str], out_path: str) -> bool:
    if not REPORTLAB_OK:
        log.warning("reportlab not installed — skipping PDF. pip install reportlab")
        return False
    try:
        doc = SimpleDocTemplate(out_path, pagesize=A4,
                                leftMargin=14*mm, rightMargin=14*mm,
                                topMargin=14*mm, bottomMargin=14*mm)
        sty = getSampleStyleSheet()
        H1 = ParagraphStyle("H1", parent=sty["Heading1"], fontSize=15,
                             textColor=colors.HexColor("#ff8c00"),
                             spaceAfter=8, fontName="Helvetica-Bold")
        H2 = ParagraphStyle("H2", parent=sty["Heading2"], fontSize=11,
                             textColor=colors.HexColor("#ff8c00"),
                             spaceBefore=12, spaceAfter=6, fontName="Helvetica-Bold")
        body = ParagraphStyle("body", parent=sty["BodyText"], fontSize=9, leading=12)
        small = ParagraphStyle("small", parent=sty["BodyText"], fontSize=7.5,
                               textColor=colors.HexColor("#555555"))
        warn  = ParagraphStyle("warn", parent=sty["BodyText"], fontSize=8,
                               textColor=colors.HexColor("#dc2626"))

        story = []
        story.append(Paragraph("India Institutional Equity Screener — NSE Full Universe", H1))
        story.append(Paragraph(f"Curated Research Report · {datetime.now():%A, %d %B %Y · %H:%M}", small))
        story.append(Paragraph(f'Market Regime: <b>{MARKET_REGIME}</b>', body))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            f"<b>{len(scored)}</b> stocks analysed · <b>{len(penny_scored)}</b> penny candidates · "
            f"<b>{len(earnings_map)}</b> earnings reports · <b>{len(failed)}</b> failed after retries", body))
        story.append(Spacer(1, 10))

        def make_table(data, col_widths, header_color="#ff8c00"):
            t = Table(data, colWidths=col_widths)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,0), colors.HexColor(header_color)),
                ("TEXTCOLOR",  (0,0), (-1,0), colors.white),
                ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",   (0,0), (-1,-1), 7.5),
                ("GRID",       (0,0), (-1,-1), 0.25, colors.HexColor("#cccccc")),
                ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0,1), (-1,-1),
                 [colors.white, colors.HexColor("#f5f7fa")]),
            ]))
            return t

        # 1. Institutional Conviction — top picks
        story.append(Paragraph("◆ INSTITUTIONAL CONVICTION — TOP 30", H2))
        ic_top = [r for r in scored if r["conviction_label"] == "Institutional Conviction"]
        ic_top.sort(key=lambda x: -x["conviction"])
        data = [["Ticker","Sector","Conviction","Durability","CF Integrity","Compounder","Red Flag","Base Target"]]
        for r in ic_top[:30]:
            d = r["data"]
            tg = targets_map.get(d["ticker"])
            data.append([
                d["ticker"], d["sector"][:16], f"{r['conviction']:.0f}",
                str(r["durability"]), str(r["cashflow_integrity"]),
                r["compounder_detail"]["label"],
                r["red_flag_severity"],
                f"₹{tg['base']:,.0f} ({tg['base_upside']:+.1f}%)" if tg else "—"
            ])
        story.append(make_table(data, [18*mm,28*mm,16*mm,16*mm,16*mm,22*mm,18*mm,28*mm]))

        # 2. Structural Compounders
        story.append(PageBreak())
        story.append(Paragraph("◆ STRUCTURAL COMPOUNDERS", H2))
        story.append(Paragraph("<i>Businesses likely to be significantly larger and more profitable in 5–7 years.</i>", small))
        comp = [r for r in scored if r["classification"] == "Structural Compounder"]
        comp.sort(key=lambda x: -x["conviction"])
        data = [["Ticker","Sector","Conviction","ROCE avg","Margin avg","CFO/PAT","D/E","Mcap (₹Cr)"]]
        for r in comp[:25]:
            d = r["data"]; dd = r["durability_detail"]
            data.append([
                d["ticker"], d["sector"][:16], f"{r['conviction']:.0f}",
                f"{dd.get('roce_avg','—')}%" if dd.get("roce_avg") else "—",
                f"{dd.get('margin_avg','—')}%" if dd.get("margin_avg") else "—",
                str(r["cf_detail"].get("cfo_pat_avg", "—")),
                str(dd.get("latest_de", "—")),
                f"{d['mcap_cr']:,.0f}",
            ])
        story.append(make_table(data, [18*mm,28*mm,16*mm,18*mm,18*mm,16*mm,14*mm,24*mm], "#16a34a"))

        # 3. Red Flag Alerts
        story.append(PageBreak())
        story.append(Paragraph("◆ RED FLAG ALERTS — AVOID / CAUTION", H2))
        story.append(Paragraph("<font color='#dc2626'><b>These stocks have triggered institutional risk filters. Do not deploy capital without independent verification.</b></font>", body))
        story.append(Spacer(1, 4))
        rf_stocks = [r for r in scored if r["red_flag_severity"] in ("HIGH","EXTREME")]
        rf_stocks.sort(key=lambda x: -RED_FLAG_SEVERITY.get(x["red_flag_severity"], 0))
        data = [["Ticker","Sector","Severity","Conviction","Key Flags"]]
        for r in rf_stocks[:20]:
            d = r["data"]
            clean_flags = [f for f in r["red_flags"]
                           if "Data N/A" not in f and "requires" not in f][:2]
            data.append([
                d["ticker"], d["sector"][:16], r["red_flag_severity"],
                r["conviction_label"],
                ("; ".join(clean_flags))[:60] if clean_flags else "See dashboard"
            ])
        story.append(make_table(data, [18*mm,28*mm,18*mm,28*mm,70*mm], "#dc2626"))

        # 4. Earnings buy signals
        story.append(PageBreak())
        story.append(Paragraph("◆ RECENT EARNINGS — BUY / STRONG BUY SIGNALS", H2))
        recent_e = sorted(
            [(tk, e) for tk, e in earnings_map.items()
             if e.get("is_recent") and e["signal_score"] >= 50],
            key=lambda x: -x[1]["signal_score"]
        )
        data = [["Ticker","Signal","Score","Qtr","Rev YoY","PAT YoY","Accel?","Reason"]]
        for tk, e in recent_e[:25]:
            data.append([tk, e["signal"][0], str(e["signal_score"]), e["latest_quarter"],
                f"{e['rev_yoy']:+.1f}%" if e["rev_yoy"] is not None else "—",
                f"{e['ni_yoy']:+.1f}%" if e["ni_yoy"] is not None else "—",
                "YES" if e["accelerating"] else "—",
                ("; ".join(e["reasons"][:2]))[:50]])
        story.append(make_table(data, [18*mm,20*mm,12*mm,16*mm,16*mm,16*mm,12*mm,62*mm], "#22c55e"))

        # 5. Best Cash Flow Companies
        story.append(PageBreak())
        story.append(Paragraph("◆ BEST CASH FLOW QUALITY", H2))
        cf_top = sorted(scored, key=lambda x: -x["cashflow_integrity"])[:25]
        data = [["Ticker","Sector","CF Integrity","CFO/PAT avg","FCF Margin","OCF pos yrs","Accrual ratio","Conviction"]]
        for r in cf_top:
            d = r["data"]; cf = r["cf_detail"]
            data.append([
                d["ticker"], d["sector"][:16], str(r["cashflow_integrity"]),
                str(cf.get("cfo_pat_avg","—")),
                f"{cf.get('fcf_margin_avg','—')}%" if cf.get("fcf_margin_avg") is not None else "—",
                str(cf.get("cfo_positive_pct","—")),
                str(cf.get("accrual_ratio_avg","—")),
                r["conviction_label"],
            ])
        story.append(make_table(data, [18*mm,24*mm,16*mm,18*mm,16*mm,16*mm,18*mm,30*mm], "#3b82f6"))

        # 6. Penny stocks
        story.append(PageBreak())
        story.append(Paragraph("◆ PENNY STOCKS WITH TAILWINDS", H2))
        story.append(Paragraph(
            "<font color='#dc2626'><b>HIGH RISK</b></font> — manipulation, illiquidity, accounting opacity. "
            "Position-size ≤2% per name, ≤10% portfolio total.", small))
        story.append(Spacer(1, 4))
        data = [["Ticker","Price","Mcap (₹Cr)","Score","Bucket","Tailwind","Rationale"]]
        for r in sorted(penny_scored, key=lambda x: -x["penny"])[:25]:
            if r["penny"] < 35: continue
            d = r["data"]
            themes = ", ".join(tw["theme"] for tw in r["tailwinds"])[:30]
            data.append([
                d["ticker"], f"₹{d['price']:,.1f}", f"{d['mcap_cr']:,.0f}",
                str(r["penny"]), penny_bucket(r["penny"])[0][:15],
                themes, ("; ".join(r["penny_reasons"][:2]))[:60]
            ])
        story.append(make_table(data, [16*mm,16*mm,18*mm,12*mm,24*mm,30*mm,50*mm], "#f59e0b"))

        # 7. Per-investor picks
        story.append(PageBreak())
        for inv in INVESTOR_PROFILES:
            story.append(Paragraph(f"◆ {inv['name']} — Top Matches", H2))
            story.append(Paragraph(f"<i>{inv['style']}</i>", small))
            story.append(Spacer(1, 4))
            top = sorted(scored, key=lambda x: -x[inv["id"]])[:15]
            data = [["Ticker","Sector","Score","P/E","ROE","Mcap (₹Cr)","Why"]]
            for r in top:
                if r[inv["id"]] < 40: continue
                d = r["data"]
                data.append([
                    d["ticker"], d["sector"][:16], str(r[inv["id"]]),
                    f"{d['pe']:.1f}" if d["pe"] else "—",
                    f"{d['roe']:.1f}%" if d["roe"] else "—",
                    f"{d['mcap_cr']:,.0f}",
                    ("; ".join(r["reasons"][inv["id"]][:2]))[:55]
                ])
            if len(data) > 1:
                story.append(make_table(data,
                    [18*mm,26*mm,12*mm,12*mm,14*mm,20*mm,60*mm],
                    inv["color"]))
            story.append(Spacer(1, 8))

        # Footer
        story.append(Spacer(1, 12))
        story.append(Paragraph(
            f"<i>Disclaimer: Data sourced from Yahoo Finance. Scoring frameworks are interpretations of publicly "
            f"stated investment philosophies. Fields marked 'Data N/A' require Screener.in / BSE filings. "
            f"Price targets are model outputs, not analyst guidance. Market regime: {MARKET_REGIME}. "
            f"Not investment advice. Verify on Screener.in / NSE before deploying capital.</i>", small))
        story.append(Spacer(1, 4))
        story.append(Paragraph("Prepared by Aniket", small))

        doc.build(story)
        return True
    except Exception as e:
        log.error(f"PDF generation failed: {e}")
        return False


# ══════════════════════════════════════════════════════════════
#  HTML DASHBOARD
# ══════════════════════════════════════════════════════════════

def render_html(scored: List[Dict], penny_scored: List[Dict],
                earnings_map: Dict, targets_map: Dict,
                failed: List[str], out_path: str,
                universe_size: int) -> None:
    today = datetime.now().strftime("%A, %d %B %Y · %H:%M")
    scored.sort(key=lambda x: -x["conviction"])
    rendered_main = scored[:HTML_CAP]

    # ── Snapshot stats ──
    snap = {
        "analysed": len(scored),
        "universe": universe_size,
        "ic": sum(1 for r in scored if r["conviction_label"] == "Institutional Conviction"),
        "compounders": sum(1 for r in scored if r["classification"] == "Structural Compounder"),
        "red_flags_high": sum(1 for r in scored if r["red_flag_severity"] in ("HIGH","EXTREME")),
        "earnings_buy": sum(1 for e in earnings_map.values() if e and e["signal_score"] >= 50),
        "penny_strong": sum(1 for r in penny_scored if r["penny"] >= 65),
        "near_low": sum(1 for r in scored if (r["data"].get("pct_from_low") or 0) <= 15
                        and r["conviction"] >= 50),
    }

    # ── Regime panel HTML ──────────────────────────────────────
    rd = _REGIME_DATA
    r_colors = rd.get("colors", {})
    r_icons  = rd.get("icons",  {})
    r_descs  = rd.get("descriptions", {})
    sent     = rd.get("sentiment_score", 50)
    # Sentiment bar colour gradient
    def sent_color(s):
        if s >= 70: return "#16a34a"
        if s >= 55: return "#22c55e"
        if s >= 45: return "#eab308"
        if s >= 30: return "#f97316"
        return "#dc2626"
    def sent_label(s):
        if s >= 70: return "EXTREME GREED"
        if s >= 60: return "GREED"
        if s >= 50: return "NEUTRAL-POSITIVE"
        if s >= 40: return "NEUTRAL-CAUTIOUS"
        if s >= 30: return "FEAR"
        return "EXTREME FEAR"

    sc = sent_color(sent); sl = sent_label(sent)
    rt = rd.get("regime_today", "—");   rtc = r_colors.get(rt, "#7a8499"); rti = r_icons.get(rt, "")
    rw = rd.get("regime_weekly", "—");  rwc = r_colors.get(rw, "#7a8499"); rwi = r_icons.get(rw, "")
    rm = rd.get("regime_monthly", "—"); rmc = r_colors.get(rm, "#7a8499"); rmi = r_icons.get(rm, "")
    rd_desc = r_descs.get(rd.get("canonical","BULL"), "")

    def _fmt(v, suffix="", dec=1):
        if v is None: return "—"
        return f"{v:+.{dec}f}{suffix}" if isinstance(v, float) else str(v)

    nifty_row = (
        f'<span class="mkt-chip">Nifty 1D: <b class="{"pos" if (rd.get("nifty_1d") or 0) > 0 else "neg"}">'
        f'{_fmt(rd.get("nifty_1d"), "%")}</b></span>'
        f'<span class="mkt-chip">5D: <b class="{"pos" if (rd.get("nifty_5d") or 0) > 0 else "neg"}">'
        f'{_fmt(rd.get("nifty_5d"), "%")}</b></span>'
        f'<span class="mkt-chip">MTD: <b class="{"pos" if (rd.get("nifty_22d") or 0) > 0 else "neg"}">'
        f'{_fmt(rd.get("nifty_22d"), "%")}</b></span>'
        f'<span class="mkt-chip">VIX: <b style="color:#f59e0b">{_fmt(rd.get("vix"), "", 1)}</b></span>'
        f'<span class="mkt-chip">Crude: <b style="color:#f59e0b">${_fmt(rd.get("crude"), "", 1)}</b></span>'
        f'<span class="mkt-chip">₹/USD: <b style="color:#c9d1e0">{_fmt(rd.get("usdinr"), "", 2)}</b></span>'
        f'<span class="mkt-chip">US10Y: <b style="color:#c9d1e0">{_fmt(rd.get("us10y"), "%", 2)}</b></span>'
    )
    signals_html = "".join(
        f'<div class="regime-signal">{s}</div>'
        for s in rd.get("signals", [])
    )

    regime_panel = f"""<div class="regime-panel">
      <div class="regime-top">
        <div class="regime-block">
          <div class="regime-label">TODAY</div>
          <div class="regime-val" style="color:{rtc}">{rti} {rt}</div>
          <div class="regime-subdesc">{r_descs.get(rt, "")}</div>
        </div>
        <div class="regime-block">
          <div class="regime-label">THIS WEEK</div>
          <div class="regime-val" style="color:{rwc}">{rwi} {rw}</div>
          <div class="regime-subdesc">{r_descs.get(rw, "")}</div>
        </div>
        <div class="regime-block">
          <div class="regime-label">THIS MONTH</div>
          <div class="regime-val" style="color:{rmc}">{rmi} {rm}</div>
          <div class="regime-subdesc">{r_descs.get(rm, "")}</div>
        </div>
        <div class="regime-block regime-sent">
          <div class="regime-label">MARKET SENTIMENT</div>
          <div class="regime-sent-score" style="color:{sc}">{sent}/100</div>
          <div class="regime-sent-label" style="color:{sc}">{sl}</div>
          <div class="sent-bar-wrap">
            <div class="sent-bar" style="width:{sent}%;background:{sc}"></div>
          </div>
          <div class="sent-bar-ticks"><span>FEAR</span><span>NEUTRAL</span><span>GREED</span></div>
        </div>
      </div>
      <div class="regime-mktrow">{nifty_row}</div>
      <div class="regime-signals">{signals_html}</div>
      <div class="regime-weight-note">
        ⚙ Scoring weights auto-adjusted for <strong style="color:{rwc}">{rw}</strong> regime —
        {rd_desc}
      </div>
    </div>"""

    snapshot_html = f"""<div class="snapshot">
      <div class="snap-item"><div class="snap-num">{snap['analysed']:,}</div><div class="snap-lbl">Stocks Analysed ({snap['universe']:,} universe)</div></div>
      <div class="snap-item green"><div class="snap-num">{snap['ic']}</div><div class="snap-lbl">Institutional Conviction</div></div>
      <div class="snap-item cyan"><div class="snap-num">{snap['compounders']}</div><div class="snap-lbl">Structural Compounders</div></div>
      <div class="snap-item red"><div class="snap-num">{snap['red_flags_high']}</div><div class="snap-lbl">Red Flag Alerts (High/Extreme)</div></div>
      <div class="snap-item orange"><div class="snap-num">{snap['earnings_buy']}</div><div class="snap-lbl">Earnings Buy Signals</div></div>
      <div class="snap-item purple"><div class="snap-num">{snap['penny_strong']}</div><div class="snap-lbl">High-Conviction Pennys</div></div>
    </div>"""

    # ── Extras JSON for click-to-expand ──
    extras: Dict[str, Any] = {}
    for r in scored + penny_scored:
        d = r["data"]; tk = d["ticker"]
        e = earnings_map.get(tk); tg = targets_map.get(tk)
        dd = r.get("durability_detail", {})
        cf = r.get("cf_detail", {})
        extras[tk] = {
            "name": d["name"], "sector": d["sector"], "industry": d.get("industry",""),
            "biz": d.get("biz_summary","") or "No description available.",
            "price": d["price"], "mcap_cr": d["mcap_cr"],
            "pe": d["pe"], "pb": d["pb"], "roe": d["roe"], "de": d["de"],
            "op_margin": d["op_margin"], "rev_growth": d["rev_growth"],
            "eps_growth": d["eps_growth"], "div_yield": d["div_yield"],
            "high_52w": d["high_52w"], "low_52w": d["low_52w"],
            "pct_from_high": d["pct_from_high"], "pct_from_low": d["pct_from_low"],
            "daily_traded_cr": d.get("daily_traded_cr"),
            "interest_coverage": d.get("interest_coverage"),
            "tailwinds": [tw["theme"] for tw in detect_tailwinds(d)],
            "targets": tg, "earnings": e,
            # New institutional fields
            "conviction": r.get("conviction"), "conviction_label": r.get("conviction_label"),
            "conviction_color": r.get("conviction_detail", {}).get("color","#7a8499"),
            "durability": r.get("durability"),
            "cashflow_integrity": r.get("cashflow_integrity"),
            "compounder_prob": r.get("compounder_prob"),
            "compounder_label": r.get("compounder_detail", {}).get("label",""),
            "classification": r.get("classification",""),
            "red_flag_severity": r.get("red_flag_severity","NONE"),
            "red_flags": [f for f in r.get("red_flags",[]) if "Data N/A" not in f][:8],
            "liquidity_tier": r.get("liquidity_tier",""),
            "liquidity_score": r.get("liquidity_score",0),
            "position_sizing": r.get("position_sizing",{}),
            "roce_trend": dd.get("roce_trend",""),
            "roce_avg": dd.get("roce_avg",""),
            "margin_trend": dd.get("margin_trend",""),
            "fcf_positive_years": dd.get("fcf_positive_years",""),
            "cfo_pat_avg": cf.get("cfo_pat_avg",""),
            "recv_anomaly": cf.get("receivable_anomaly",""),
        }

    def cell(v, suffix="", fmt=".1f"):
        if v is None: return '<td class="num muted" data-v="">—</td>'
        if isinstance(v, str): return f'<td class="num" data-v="{v}">{v}</td>'
        return f'<td class="num" data-v="{v}">{v:{fmt}}{suffix}</td>'

    def conv_badge(label: str, color: str) -> str:
        return f'<span class="conv-label" style="background:{color}">{label}</span>'

    def stock_row(r: Dict) -> str:
        d      = r["data"]
        tw_str   = ",".join(tw["theme"] for tw in detect_tailwinds(d))
        cl       = r.get("conviction_label","")
        cc       = r.get("conviction_detail", {}).get("color","#22c55e")
        stab     = r.get("stability","")
        stab_col = r.get("stability_color","#374151")
        rf     = r.get("red_flag_severity","NONE")
        rf_col = {"NONE":"#6b7280","LOW":"#eab308","MODERATE":"#f97316",
                  "HIGH":"#dc2626","EXTREME":"#dc2626"}.get(rf,"#6b7280")
        rf_show = rf if rf != "NONE" else ""
        buf = r.get("buffett",0); dam = r.get("damani",0)
        mos = r.get("mosl",0);   ked = r.get("kedia",0); dol = r.get("dolly",0)
        dur = r.get("durability",0); cfi = r.get("cashflow_integrity",0)
        conv_n  = sum(1 for x in [buf,dam,mos,ked,dol] if x >= 50)
        conv_nc = "#22c55e" if conv_n>=4 else "#0ea5e9" if conv_n==3 else "#eab308" if conv_n==2 else "#6b7280"
        tg      = targets_map.get(d["ticker"])
        upside_str = f"{tg['base_upside']:+.1f}%" if tg else "—"
        upside_col = "#22c55e" if tg and tg["base_upside"]>5 else "#ef4444" if tg and tg["base_upside"]<0 else "#94a3b8"
        fw_avg  = int((buf+dam+mos+ked+dol)/5)
        conv_val= r.get("conviction",0)
        roe_val = d.get("roe") or 0
        pe_val  = d.get("pe")
        ph_val  = d.get("pct_from_high")
        # ── Quick Win #1,2,3 pre-computed display vars ──────────
        fscr_val   = r.get("piotroski", 0)
        fscr_det   = r.get("piotroski_detail", {})
        fscr_col   = fscr_det.get("color", "#7a8499")
        fscr_lbl   = fscr_det.get("label", "")[:7]
        rs_val     = r.get("rs_rank", 0)
        rs_col     = r.get("rs_color", "#7a8499")
        rs_lbl     = r.get("rs_label", "N/A")[:7]
        ev_det     = r.get("ev_data", {})
        ev_val     = ev_det.get("ev_ebitda")
        ev_str     = f"{ev_val:.1f}x" if ev_val else "—"
        ev_col     = ev_det.get("ev_color", "#7a8499")
        ev_sig_lbl = ev_det.get("ev_signal", "")[:8]
        def _bar(val, color):
            w = min(100, max(0, val))
            return (f'<div style="height:4px;background:#1e293b;border-radius:2px;overflow:hidden;width:46px">'
                    f'<div style="height:100%;width:{w}%;background:{color};border-radius:2px"></div></div>')
        qual_html = (
            f'<div style="display:flex;flex-direction:column;gap:3px">'
            f'<div style="display:flex;align-items:center;gap:4px">'
            f'<span style="font-size:8px;color:#374151;width:16px;flex-shrink:0">DUR</span>'
            f'{_bar(dur,"#0ea5e9")}'
            f'<span style="font-size:8px;color:#4b5563">{dur}</span></div>'
            f'<div style="display:flex;align-items:center;gap:4px">'
            f'<span style="font-size:8px;color:#374151;width:16px;flex-shrink:0">CF</span>'
            f'{_bar(cfi,"#a855f7")}'
            f'<span style="font-size:8px;color:#4b5563">{cfi}</span></div>'
            f'<div style="display:flex;align-items:center;gap:4px">'
            f'<span style="font-size:8px;color:#374151;width:16px;flex-shrink:0">FW</span>'
            f'{_bar(fw_avg,"#f59e0b")}'
            f'<span style="font-size:8px;color:#4b5563">{fw_avg}</span></div>'
            f'</div>'
        )
        rf_html = (f'<span style="color:{rf_col};font-size:9px;font-weight:700">⚠ {rf}</span>'
                   if rf_show else '<span style="color:#1e293b;font-size:9px">—</span>')
        _stab_badge = (
            '<span class="stab-badge" style="background:' + stab_col + '18;color:' + stab_col
            + ';border:1px solid ' + stab_col + '30">' + stab + '</span>'
            if stab and stab not in ("HELD", "BELOW_ENTRY") else "")
        return (
            f'<tr class="stock-row" data-tk="{d["ticker"]}" data-tw="{tw_str}" data-conv="{conv_val}" data-stab="{stab}">'
            f'<td class="tk">'
            f'<div class="tk-sym">{d["ticker"]} <span class="exp-toggle">&#9658;</span></div>'
            f'<div class="tk-name">{d["name"][:32]}</div>'
            f'<div style="margin-top:3px">'
            f'{_stab_badge}'
            f'</div>'
            f'</td>'
            f'<td style="padding:8px 6px"><span style="background:#1e293b;color:#94a3b8;font-size:9px;padding:2px 8px;border-radius:5px;white-space:nowrap">{d["sector"][:14]}</span></td>'
            f'<td style="padding:8px 6px;text-align:center" data-v="{conv_val}">'
            f'<span class="conviction-badge" style="background:{cc}">{conv_val:.0f}</span>'
            f'<div style="font-size:8px;color:{cc};margin-top:2px;letter-spacing:0.5px">{cl[:2] if cl else ""}</div>'
            f'</td>'
            f'<td class="delta-cell" data-tk="{d["ticker"]}" style="text-align:center;padding:8px 4px">'
            f'<span class="delta-val" style="font-size:10px;font-family:monospace;color:#374151">··</span>'
            f'</td>'
            f'<td style="padding:8px 6px">{qual_html}</td>'
            f'<td style="text-align:center;padding:8px 4px" data-v="{conv_n}">'
            f'<span style="font-size:13px;font-weight:800;color:{conv_nc}">{conv_n}/5</span>'
            f'</td>'
            f'<td style="padding:8px 6px;text-align:center">{rf_html}</td>'
            f'<td style="text-align:right;padding:8px 6px;font-family:monospace;font-size:11px;color:#e2e8f0">₹{d["price"]:,.2f}</td>'
            f'<td style="text-align:right;padding:8px 6px;font-family:monospace;font-size:12px;font-weight:700;color:{upside_col}" data-v="{tg["base_upside"] if tg else 0}">{upside_str}</td>'
            f'<td style="text-align:right;padding:8px 6px;font-family:monospace;font-size:11px;color:{"#22c55e" if roe_val>=15 else "#94a3b8"}">{roe_val:.1f}%</td>'
            f'<td style="text-align:right;padding:8px 6px;font-family:monospace;font-size:11px;color:#94a3b8">{f"{pe_val:.1f}" if pe_val else "—"}</td>'
            f'<td style="text-align:right;padding:8px 6px;font-family:monospace;font-size:11px;color:#64748b">{f"{ph_val:.1f}%" if ph_val else "—"}</td>'
            # ── Quick Win #1: Piotroski F-Score cell
            f'<td style="text-align:center;padding:8px 4px" data-v="{fscr_val}">'
            f'<span style="font-size:12px;font-weight:800;color:{fscr_col}">{fscr_val}/9</span>'
            f'<div style="font-size:8px;color:#4b5563;margin-top:1px">{fscr_lbl}</div>'
            f'</td>'
            # ── Quick Win #2: RS Rank cell
            f'<td style="text-align:center;padding:8px 4px" data-v="{rs_val}">'
            f'<span style="font-size:12px;font-weight:800;color:{rs_col}">{rs_val}</span>'
            f'<div style="font-size:8px;color:#4b5563;margin-top:1px">{rs_lbl}</div>'
            f'</td>'
            # ── Quick Win #3: EV/EBITDA cell
            f'<td style="text-align:right;padding:8px 6px;font-family:monospace;font-size:11px;color:{ev_col}">'
            f'{ev_str}'
            f'<div style="font-size:8px;color:#4b5563;margin-top:1px">{ev_sig_lbl}</div>'
            f'</td>'
            f'</tr>'
            f'<tr class="exp-row"><td colspan="15"><div class="exp-content"></div></td></tr>'
        )

    # Earnings cards
    earn_cards = ""
    se = sorted([(tk,e) for tk,e in earnings_map.items() if e and e["signal_score"]>=50],
                key=lambda x: -x[1]["signal_score"])
    for tk, e in se[:24]:
        x = extras.get(tk, {})
        sig_label, sig_color = e["signal"]
        rc = svg_bar_chart(e["rev_history"], "REVENUE (₹CR)")
        nc = svg_bar_chart(e["ni_history"], "NET PROFIT (₹CR)", "#3b82f6") if e["ni_history"] else ""
        reasons_html = "<br>".join(f"• {r}" for r in e["reasons"])
        ab = '<span class="badge-accel">ACCELERATING</span>' if e["accelerating"] else ""

        # ── Price + target strip ──────────────────────────────
        tg  = targets_map.get(tk)
        cmp = x.get("price")
        cmp_str  = f"₹{cmp:,.2f}" if cmp else "—"
        if tg:
            bear_str = f"₹{tg['bear']:,.0f}"
            base_str = f"₹{tg['base']:,.0f}"
            bull_str = f"₹{tg['bull']:,.0f}"
            bear_up  = tg['bear_upside']; base_up = tg['base_upside']; bull_up = tg['bull_upside']
            bear_cls = "pos" if bear_up >= 0 else "neg"
            base_cls = "pos" if base_up >= 0 else "neg"
            bull_cls = "pos"
            price_strip = f"""<div class="earn-price-strip">
              <div class="eps-cell eps-cmp">
                <span class="eps-lbl">CMP</span>
                <span class="eps-val">{cmp_str}</span>
              </div>
              <div class="eps-divider">→</div>
              <div class="eps-cell eps-bear">
                <span class="eps-lbl">BEAR</span>
                <span class="eps-val">{bear_str}</span>
                <span class="eps-up {bear_cls}">{bear_up:+.1f}%</span>
              </div>
              <div class="eps-cell eps-base">
                <span class="eps-lbl">BASE</span>
                <span class="eps-val">{base_str}</span>
                <span class="eps-up {base_cls}">{base_up:+.1f}%</span>
              </div>
              <div class="eps-cell eps-bull">
                <span class="eps-lbl">BULL</span>
                <span class="eps-val">{bull_str}</span>
                <span class="eps-up {bull_cls}">{bull_up:+.1f}%</span>
              </div>
            </div>"""
        else:
            price_strip = f"""<div class="earn-price-strip">
              <div class="eps-cell eps-cmp">
                <span class="eps-lbl">CMP</span>
                <span class="eps-val">{cmp_str}</span>
              </div>
              <div class="eps-divider" style="color:#4a5168">Target data unavailable (no P/E or EPS)</div>
            </div>"""

        earn_cards += f"""<div class="earn-card"><div class="earn-head">
          <div><div class="earn-tk">{tk}</div><div class="earn-name">{x.get('name','')}</div></div>
          <div class="earn-sig" style="background:{sig_color}">{sig_label} · {e['signal_score']}/100</div></div>
          <div class="earn-meta">Q ended {e['latest_quarter']} · {e['days_since']}d ago {ab}</div>
          {price_strip}
          <div class="earn-charts"><div class="earn-chart">{rc}</div><div class="earn-chart">{nc}</div></div>
          <div class="earn-metrics">
            <div><span class="m-lbl">Rev YoY</span><span class="m-val {'pos' if (e['rev_yoy'] or 0)>0 else 'neg'}">{e['rev_yoy']:+.1f}%</span></div>
            <div><span class="m-lbl">PAT YoY</span><span class="m-val {'pos' if (e['ni_yoy'] or 0)>0 else 'neg'}">{e['ni_yoy']:+.1f}%</span></div>
            <div><span class="m-lbl">Rev QoQ</span><span class="m-val">{e['rev_qoq']:+.1f}%</span></div>
            <div><span class="m-lbl">Accel?</span><span class="m-val {'pos' if e['accelerating'] else ''}">{'YES' if e['accelerating'] else 'NO'}</span></div>
          </div><div class="earn-reasons">{reasons_html}</div></div>"""
    if not earn_cards: earn_cards = '<div class="empty">No recent earnings with strong signals.</div>'

    # Structural compounders section
    comp_rows = ""
    compounders = [r for r in scored if r["classification"] == "Structural Compounder"]
    compounders.sort(key=lambda x: -x["conviction"])
    for r in compounders[:30]:
        d = r["data"]; dd = r["durability_detail"]; cf = r["cf_detail"]
        tg = targets_map.get(d["ticker"])
        comp_rows += f"""<tr class="stock-row" data-tk="{d['ticker']}">
          <td class="tk"><div class="tk-sym">{d['ticker']} <span class="exp-toggle">▸</span></div><div class="tk-name">{d['name']}</div></td>
          <td class="sect">{d['sector'][:16]}</td>
          <td class="scoremini">{r['conviction']:.0f}</td>
          <td class="scoremini">{r['durability']}</td>
          <td class="scoremini">{r['cashflow_integrity']}</td>
          <td class="small-label" style="color:#22c55e">{dd.get('roce_trend','—')}</td>
          <td class="small-label" style="color:#22c55e">{dd.get('margin_trend','—')}</td>
          {cell(d['pe'])}{cell(d['roe'],'%')}
          <td class="num target">{'₹'+f"{tg['base']:,.0f}" if tg else '—'}</td>
        </tr>
        <tr class="exp-row"><td colspan="10"><div class="exp-content"></div></td></tr>"""
    if not comp_rows: comp_rows = '<tr><td colspan="10" class="empty">No structural compounders identified.</td></tr>'

    # Red flag section
    rf_rows = ""
    rf_stocks = [r for r in scored if r["red_flag_severity"] in ("HIGH","EXTREME")]
    rf_stocks.sort(key=lambda x: -RED_FLAG_SEVERITY.get(x["red_flag_severity"], 0))
    for r in rf_stocks[:25]:
        d = r["data"]
        rf = r["red_flag_severity"]
        rf_color = "#dc2626" if rf in ("HIGH","EXTREME") else "#f97316"
        clean_flags = [f for f in r["red_flags"] if "Data N/A" not in f and "requires" not in f][:2]
        flag_str = " · ".join(clean_flags) if clean_flags else "See expanded view"
        rf_rows += f"""<tr class="stock-row" data-tk="{d['ticker']}">
          <td class="tk"><div class="tk-sym">{d['ticker']} <span class="exp-toggle">▸</span></div><div class="tk-name">{d['name']}</div></td>
          <td class="sect">{d['sector'][:16]}</td>
          <td style="color:{rf_color};font-weight:700;text-align:center">{rf}</td>
          <td class="small-label">{r['conviction_label']}</td>
          <td class="rationale" colspan="2">{flag_str}</td>
        </tr>
        <tr class="exp-row"><td colspan="6"><div class="exp-content"></div></td></tr>"""
    if not rf_rows: rf_rows = '<tr><td colspan="6" class="empty">No high-severity red flags detected.</td></tr>'

    # CF quality section
    cf_rows = ""
    cf_top = sorted(scored, key=lambda x: -x["cashflow_integrity"])[:25]
    for r in cf_top:
        d = r["data"]; cf = r["cf_detail"]
        cf_rows += f"""<tr class="stock-row" data-tk="{d['ticker']}">
          <td class="tk"><div class="tk-sym">{d['ticker']} <span class="exp-toggle">▸</span></div><div class="tk-name">{d['name']}</div></td>
          <td class="sect">{d['sector'][:16]}</td>
          <td class="scoremini">{r['cashflow_integrity']}</td>
          {cell(cf.get('cfo_pat_avg'),'','.2f')}
          {cell(cf.get('fcf_margin_avg'),'%')}
          <td class="num">{cf.get('cfo_positive_pct','—')}%</td>
          <td class="small-label" style="color:{'#dc2626' if cf.get('receivable_anomaly')=='Yes' else '#22c55e'}">{cf.get('receivable_anomaly','—')}</td>
          <td class="small-label">{r['conviction_label']}</td>
        </tr>
        <tr class="exp-row"><td colspan="8"><div class="exp-content"></div></td></tr>"""
    if not cf_rows: cf_rows = '<tr><td colspan="8" class="empty">No data.</td></tr>'

    # Investor cards
    inv_cards = ""
    for inv in INVESTOR_PROFILES:
        top = sorted(scored, key=lambda x: -x[inv["id"]])[:8]
        picks = ""
        for r in top:
            if r[inv["id"]] < 45: continue
            d = r["data"]; rsn = r["reasons"][inv["id"]]
            picks += f"""<div class="pick"><div class="pick-head">
              <span class="pick-tk">{d['ticker']}</span>
              <span class="pick-score" style="background:{inv['color']}">{r[inv['id']]}</span></div>
              <div class="pick-name">{d['name']}</div>
              <div class="pick-reasons">{' · '.join(rsn[:3]) if rsn else 'Quantitative fit.'}</div></div>"""
        if not picks: picks = '<div class="empty-pick">No matches.</div>'
        inv_cards += f"""<div class="inv-card" style="border-top-color:{inv['color']}">
          <div class="inv-name">{inv['name']}</div><div class="inv-aka">{inv['aka']}</div>
          <div class="inv-style">{inv['style']}</div>
          <div class="inv-logic"><strong>Screen:</strong> {inv['logic']}</div>
          <div class="inv-tagline">"{inv['rationale_tagline']}"</div>
          <a class="inv-link" href="{inv['holdings_url']}" target="_blank">→ Live holdings on Trendlyne</a>
          <div class="inv-picks-title">TOP 8 MATCHES</div>
          <div class="inv-picks">{picks}</div></div>"""

    # Tailwind chips + cards
    tw_chips = ""; tw_cards = ""
    for tw in TAILWINDS:
        all_st = scored + penny_scored
        matches = [r for r in all_st if any(t["theme"]==tw["theme"] for t in detect_tailwinds(r["data"]))]
        matches.sort(key=lambda x: -max(x.get("buffett",0), x.get("penny",0)))
        mh = ""
        for r in matches[:8]:
            d = r["data"]; sd = max(r.get("conviction",0), r.get("penny",0))
            mh += (f'<div class="tw-pick"><span class="tw-tk">{d["ticker"]}</span>'
                   f'<span class="tw-meta">₹{d["price"]:,.0f}</span>'
                   f'<span class="tw-score" style="background:{tw["color"]}">{sd:.0f}</span></div>')
        if not mh: mh = '<div class="empty-pick">No matches.</div>'
        tw_cards += (f'<div class="tw-card" style="border-left-color:{tw["color"]}">'
                     f'<div class="tw-theme">{tw["theme"]}</div>'
                     f'<div class="tw-thesis">{tw["thesis"]}</div>'
                     f'<div class="tw-picks">{mh}</div></div>')
        tw_chips += f'<button class="chip" data-tw="{tw["theme"]}" style="border-color:{tw["color"]};color:{tw["color"]}">{tw["theme"]}</button>'

    # Penny rows
    penny_scored.sort(key=lambda x: -x["penny"])
    penny_rows = ""
    for r in penny_scored:
        if r["penny"] < 35: continue
        d = r["data"]; label, pcolor = penny_bucket(r["penny"])
        themes = " · ".join(tw["theme"] for tw in r["tailwinds"]) if r["tailwinds"] else "—"
        penny_rows += f"""<tr class="stock-row" data-tk="{d['ticker']}">
          <td class="tk"><div class="tk-sym">{d['ticker']} <span class="exp-toggle">▸</span></div><div class="tk-name">{d['name']}</div></td>
          <td class="num"><strong>₹{d['price']:,.2f}</strong></td>
          <td class="num">{d['mcap_cr']:,.0f}</td>
          <td class="penny-score" style="background:{pcolor}">{r['penny']}</td>
          <td class="penny-bucket" style="color:{pcolor}">{label}</td>
          <td class="tw-themes">{themes}</td>
          <td class="rationale">{" · ".join(r['penny_reasons'][:4])}</td></tr>
        <tr class="exp-row"><td colspan="7"><div class="exp-content"></div></td></tr>"""
    if not penny_rows: penny_rows = '<tr><td colspan="7" class="empty">No penny stocks qualifying.</td></tr>'

    main_rows = "\n".join(stock_row(r) for r in rendered_main)

    # ── CONVERGENCE TABLE — stocks where 3+ frameworks agree ──
    conv_rows = ""
    conv_stocks = []
    for r in scored:
        buf = r.get("buffett",0); dam = r.get("damani",0)
        mos = r.get("mosl",0);   ked = r.get("kedia",0); dol = r.get("dolly",0)
        passes = sum(1 for x in [buf,dam,mos,ked,dol] if x >= 50)
        if passes >= 3:
            r["_conv_n"] = passes
            conv_stocks.append(r)
    conv_stocks.sort(key=lambda x: (-x["_conv_n"], -x.get("conviction",0)))
    for r in conv_stocks[:40]:
        d   = r["data"]
        tg  = targets_map.get(d["ticker"])
        buf = r.get("buffett",0); dam = r.get("damani",0)
        mos = r.get("mosl",0);   ked = r.get("kedia",0); dol = r.get("dolly",0)
        cn  = r["_conv_n"]
        cc  = "#16a34a" if cn>=4 else "#0891b2"
        def _fc(v): return "#22c55e" if v>=60 else "#c9d1e0" if v>=50 else "#4a5168"
        rf  = r.get("red_flag_severity","NONE")
        rfc = {"NONE":"#7a8499","LOW":"#eab308","MODERATE":"#f97316",
               "HIGH":"#dc2626","EXTREME":"#dc2626"}.get(rf,"#7a8499")
        conv_rows += f"""<tr class="stock-row" data-tk="{d['ticker']}">
          <td class="tk"><div class="tk-sym">{d['ticker']} <span class="exp-toggle">▸</span></div>
          <div class="tk-name">{d['name']}</div></td>
          <td class="sect">{d['sector'][:16]}</td>
          <td style="text-align:center;font-size:14px;font-weight:700;color:{cc}">{cn}/5</td>
          <td style="text-align:center;color:{_fc(buf)}">{buf}</td>
          <td style="text-align:center;color:{_fc(dam)}">{dam}</td>
          <td style="text-align:center;color:{_fc(mos)}">{mos}</td>
          <td style="text-align:center;color:{_fc(ked)}">{ked}</td>
          <td style="text-align:center;color:{_fc(dol)}">{dol}</td>
          <td style="text-align:center">{r.get('conviction',0):.0f}</td>
          <td class="num">₹{d['price']:,.2f}</td>
          <td style="color:{rfc};font-size:9px;font-weight:700;text-align:center">{rf}</td>
          <td class="num target">{'₹'+f"{tg['base']:,.0f} ({tg['base_upside']:+.1f}%)" if tg else '—'}</td>
        </tr>
        <tr class="exp-row"><td colspan="12"><div class="exp-content"></div></td></tr>"""
    if not conv_rows:
        conv_rows = '<tr><td colspan="12" class="empty">No stocks with 3+ framework agreement.</td></tr>'

    # ── THIS MONTH's TOP-40 tickers for month comparison ──────
    this_month_tickers = [r["data"]["ticker"] for r in scored[:40]]
    import json as _json
    this_month_json = _json.dumps({
        "date":    datetime.now().strftime("%B %Y"),
        "tickers": this_month_tickers,
        "details": {r["data"]["ticker"]: {
            "name":      r["data"]["name"],
            "sector":    r["data"]["sector"],
            "conviction":r.get("conviction",0),
            "label":     r.get("conviction_label",""),
            "buffett":   r.get("buffett",0),
            "damani":    r.get("damani",0),
            "mosl":      r.get("mosl",0),
            "kedia":     r.get("kedia",0),
            "dolly":     r.get("dolly",0),
        } for r in scored[:40]}
    })
    extras_json = json.dumps(extras)

    # JavaScript
    js = """<script>
const EXTRAS=""" + extras_json + """
const THIS_MONTH=""" + this_month_json + """;;
function attachExpand(){document.querySelectorAll('.stock-row').forEach(row=>{row.addEventListener('click',e=>{
  if(e.target.tagName==='A')return;const tk=row.dataset.tk;let next=row.nextElementSibling;
  while(next&&!next.classList.contains('exp-row'))next=next.nextElementSibling;if(!next)return;
  const open=next.classList.contains('open');
  if(open){next.classList.remove('open');const t=row.querySelector('.exp-toggle');if(t)t.textContent='▸';}
  else{renderExpanded(tk,next.querySelector('.exp-content'));next.classList.add('open');const t=row.querySelector('.exp-toggle');if(t)t.textContent='▾';}
});});}

function renderExpanded(tk,c){
  const x=EXTRAS[tk];if(!x)return;
  const tg=x.targets, e=x.earnings;
  const psz=x.position_sizing||{};
  const price=x.price||0;

  // ── PANEL 1: DECISION ─────────────────────────────────────
  // What should I actually do with this stock right now?
  let actionHtml='';
  if(tg){
    const bear=tg.bear, base=tg.base, bull=tg.bull;
    const curr=tg.current;
    // Determine where price sits relative to targets
    let zone='', zoneColor='', actions=[];
    if(curr<=bear){
      zone='BELOW BEAR TARGET'; zoneColor='#dc2626';
      actions=['Price is at or below the bear case — the market is pricing in bad outcomes.',
               'If you hold: review thesis. Exit if red flags are present.',
               'If you do not hold: wait for stabilisation before entering.'];
    } else if(curr<base){
      zone='BUY ZONE (between Bear and Base)'; zoneColor='#22c55e';
      actions=[`Entry here gives ${tg.base_upside?.toFixed(1)}% upside to base case, ${tg.bull_upside?.toFixed(1)}% to bull case.`,
               `Hard stop: exit if price falls to ₹${bear.toLocaleString('en-IN',{maximumFractionDigits:0})} (bear case).`,
               `Target: take partial profit at ₹${base.toLocaleString('en-IN',{maximumFractionDigits:0})} (base).`];
    } else if(curr<bull){
      zone='HOLD ZONE (between Base and Bull)'; zoneColor='#eab308';
      actions=['Price is between base and bull case — already in profit territory.',
               'Hold if conviction is still high. Do not add at this level.',
               `Exit target: ₹${bull.toLocaleString('en-IN',{maximumFractionDigits:0})} (bull case). Stop: ₹${base.toLocaleString('en-IN',{maximumFractionDigits:0})}.`];
    } else {
      zone='ABOVE BULL TARGET — REVIEW'; zoneColor='#f97316';
      actions=['Price has exceeded the bull case. The easy money is made.',
               'Consider reducing position size. Do not chase at this level.',
               'Wait for a pullback to base case before re-entering.'];
    }
    actionHtml=`
      <div style="background:#0d1117;border-radius:8px;padding:14px;margin-bottom:10px">
        <div style="font-size:9px;letter-spacing:1.5px;color:#4b5563;text-transform:uppercase;margin-bottom:8px">Current Position Zone</div>
        <div style="font-size:13px;font-weight:700;color:${zoneColor};margin-bottom:10px">${zone}</div>
        ${actions.map(a=>`<div style="font-size:11px;color:#9aa3b8;padding:4px 0;border-bottom:1px solid #0f172a;line-height:1.5">${a}</div>`).join('')}
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-bottom:10px">
        <div style="background:#1a0a0a;border:1px solid #dc262640;border-radius:6px;padding:8px;text-align:center">
          <div style="font-size:8px;color:#dc2626;letter-spacing:1px;margin-bottom:4px">STOP / BEAR</div>
          <div style="font-family:monospace;font-size:13px;font-weight:700;color:#e2e8f0">₹${bear.toLocaleString('en-IN',{maximumFractionDigits:0})}</div>
          <div style="font-size:9px;color:#dc2626">${tg.bear_upside>=0?'+':''}${tg.bear_upside?.toFixed(1)}%</div>
        </div>
        <div style="background:#1a140a;border:1px solid #f59e0b40;border-radius:6px;padding:8px;text-align:center">
          <div style="font-size:8px;color:#f59e0b;letter-spacing:1px;margin-bottom:4px">NOW</div>
          <div style="font-family:monospace;font-size:13px;font-weight:700;color:#f59e0b">₹${curr.toLocaleString('en-IN',{maximumFractionDigits:0})}</div>
          <div style="font-size:9px;color:#4b5563">today</div>
        </div>
        <div style="background:#0a1a0e;border:1px solid #22c55e40;border-radius:6px;padding:8px;text-align:center">
          <div style="font-size:8px;color:#22c55e;letter-spacing:1px;margin-bottom:4px">BASE TARGET</div>
          <div style="font-family:monospace;font-size:13px;font-weight:700;color:#e2e8f0">₹${base.toLocaleString('en-IN',{maximumFractionDigits:0})}</div>
          <div style="font-size:9px;color:#22c55e">${tg.base_upside>=0?'+':''}${tg.base_upside?.toFixed(1)}%</div>
        </div>
        <div style="background:#0a1a0e;border:1px solid #16a34a40;border-radius:6px;padding:8px;text-align:center">
          <div style="font-size:8px;color:#16a34a;letter-spacing:1px;margin-bottom:4px">BULL TARGET</div>
          <div style="font-family:monospace;font-size:13px;font-weight:700;color:#e2e8f0">₹${bull.toLocaleString('en-IN',{maximumFractionDigits:0})}</div>
          <div style="font-size:9px;color:#16a34a">${tg.bull_upside>=0?'+':''}${tg.bull_upside?.toFixed(1)}%</div>
        </div>
      </div>`;
  } else {
    actionHtml='<div style="color:#4b5563;font-size:11px;padding:12px 0">No price target data (P/E or EPS unavailable from Yahoo Finance for this stock).</div>';
  }

  // ── PANEL 2: WHY + QUALITY ─────────────────────────────────
  const rfColor=x.red_flag_severity==='HIGH'||x.red_flag_severity==='EXTREME'?'#dc2626':x.red_flag_severity==='MODERATE'?'#f97316':'#22c55e';
  const rfFlags=(x.red_flags||[]).filter(f=>!f.includes('Data N/A')).slice(0,5);

  // Framework summary — which investors like this and why
  const fwNames={buffett:'Buffett',damani:'Damani',mosl:'MOSL',kedia:'Kedia',dolly:'Dolly'};
  const fwScores=[
    {n:'Buffett', v:x.buffett||0, r:[]},
    {n:'Damani',  v:x.damani||0,  r:x.dam_r||[]},
    {n:'MOSL',    v:x.mosl||0,    r:x.mos_r||[]},
    {n:'Kedia',   v:x.kedia||0,   r:x.ked_r||[]},
    {n:'Dolly',   v:x.dolly||0,   r:x.dol_r||[]},
  ];
  const fwHtml=fwScores.map(fw=>{
    const col=fw.v>=60?'#22c55e':fw.v>=40?'#f59e0b':'#374151';
    const topReason=fw.r[0]||'';
    return `<div style="display:flex;align-items:flex-start;gap:8px;padding:5px 0;border-bottom:1px solid #0f172a">
      <span style="font-size:9px;color:#4b5563;width:46px;flex-shrink:0;padding-top:1px">${fw.n}</span>
      <div style="flex:1;height:4px;background:#0f172a;border-radius:2px;overflow:hidden;margin-top:5px">
        <div style="height:100%;width:${fw.v}%;background:${col};border-radius:2px"></div>
      </div>
      <span style="font-family:monospace;font-size:11px;font-weight:700;color:${col};width:24px;text-align:right;flex-shrink:0">${fw.v}</span>
      <span style="font-size:9px;color:#374151;flex:2;line-height:1.4">${topReason.slice(0,40)}</span>
    </div>`;
  }).join('');

  // Earnings signal
  let earnLine = '';
  if(e&&e.signal_score>=50){
    const sig=e.signal;
    earnLine=`<div style="margin-top:10px;padding:10px;background:#0d1629;border-radius:6px;border-left:3px solid ${sig[1]}">
      <div style="font-size:10px;font-weight:700;color:${sig[1]}">${sig[0]} · Q${e.latest_quarter}</div>
      <div style="font-size:10px;color:#9aa3b8;margin-top:4px">
        Rev YoY <b style="color:${(e.rev_yoy||0)>0?'#22c55e':'#ef4444'}">${e.rev_yoy?e.rev_yoy.toFixed(1)+'%':'—'}</b>
        &nbsp;·&nbsp; PAT YoY <b style="color:${(e.ni_yoy||0)>0?'#22c55e':'#ef4444'}">${e.ni_yoy?e.ni_yoy.toFixed(1)+'%':'—'}</b>
        ${e.accelerating?' &nbsp;·&nbsp; <b style="color:#22c55e">ACCELERATING</b>':''}
      </div>
    </div>`;
  }

  // Key numbers — only the ones that matter for the decision
  const keyNums=[
    {l:'ROE',         v:x.roe!=null?x.roe.toFixed(1)+'%':'—',      good:(x.roe||0)>=15},
    {l:'D/E Ratio',   v:x.de!=null?x.de.toFixed(2)+'x':'—',        good:(x.de||99)<0.7},
    {l:'Op Margin',   v:x.op_margin!=null?x.op_margin.toFixed(1)+'%':'—', good:(x.op_margin||0)>=15},
    {l:'Rev Growth',  v:x.rev_growth!=null?x.rev_growth.toFixed(1)+'%':'—', good:(x.rev_growth||0)>=10},
    {l:'CFO/PAT',     v:x.cfo_pat_avg!=null?x.cfo_pat_avg:'—',     good:parseFloat(x.cfo_pat_avg||0)>=0.7},
    {l:'ROCE Trend',  v:x.roce_trend||'—',                          good:x.roce_trend==='Improving'},
    {l:'FCF Yrs +ve', v:x.fcf_positive_years||'—',                  good:true},
    {l:'Allocation',  v:psz.range_str||'—',                          good:true},
  ].map(n=>`<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid #0f172a;font-size:11px">
    <span style="color:#4b5563">${n.l}</span>
    <b style="color:${n.good?'#e2e8f0':'#f97316'};font-family:monospace">${n.v}</b>
  </div>`).join('');

  c.innerHTML=`
  <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;padding:20px">

    <!-- COL 1: Decision -->
    <div>
      <div style="font-size:9px;letter-spacing:2px;color:#22c55e;margin-bottom:12px;text-transform:uppercase">&#9670; What to do</div>
      ${actionHtml}
      <div style="font-size:9px;color:#374151;font-style:italic;line-height:1.5">${tg?tg.method:''}</div>
    </div>

    <!-- COL 2: Why + Framework -->
    <div>
      <div style="font-size:9px;letter-spacing:2px;color:#22c55e;margin-bottom:12px;text-transform:uppercase">&#9670; Why it scores</div>
      <div style="margin-bottom:8px">
        <span style="background:${x.conviction_color||'#374151'};color:#fff;padding:3px 10px;border-radius:5px;font-size:11px;font-weight:700">${x.conviction_label||'—'} · ${(x.conviction||0).toFixed(0)}/100</span>
        <span style="font-size:10px;color:#4b5563;margin-left:8px">${x.classification||''}</span>
      </div>
      ${fwHtml}
      ${earnLine}
      ${rfFlags.length?`<div style="margin-top:10px;padding:10px;background:#1a0505;border-radius:6px;border-left:3px solid ${rfColor}">
        <div style="font-size:9px;font-weight:700;color:${rfColor};letter-spacing:1px;margin-bottom:6px">&#9888; ${x.red_flag_severity} RISK FLAGS</div>
        ${rfFlags.map(f=>`<div style="font-size:10px;color:#9aa3b8;padding:2px 0;line-height:1.5">${f}</div>`).join('')}
      </div>`:'<div style="margin-top:10px;font-size:10px;color:#22c55e">&#10003; No critical risk flags</div>'}
    </div>

    <!-- COL 3: Numbers that matter -->
    <div>
      <div style="font-size:9px;letter-spacing:2px;color:#22c55e;margin-bottom:12px;text-transform:uppercase">&#9670; Key numbers</div>
      ${keyNums}
      <div style="margin-top:12px;font-size:10px;color:#374151;line-height:1.6;padding:10px;background:#0d1117;border-radius:6px">${(x.biz||'').slice(0,200)}${(x.biz||'').length>200?'…':''}</div>
      ${(x.tailwinds||[]).length?`<div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:4px">${x.tailwinds.map(tw=>`<span style="font-size:8px;padding:2px 8px;background:#0d2010;border:1px solid #16a34a30;border-radius:12px;color:#22c55e">${tw}</span>`).join('')}</div>`:''}
    </div>

  </div>`;
}

function attachSort(){document.querySelectorAll('table.sortable th').forEach((th,idx)=>{th.style.cursor='pointer';
  th.addEventListener('click',()=>{const tb=th.closest('table').querySelector('tbody');const groups=[];
    tb.querySelectorAll('.stock-row').forEach(sr=>{const exp=sr.nextElementSibling&&sr.nextElementSibling.classList.contains('exp-row')?sr.nextElementSibling:null;groups.push({row:sr,exp});});
    const dir=th.dataset.dir==='asc'?'desc':'asc';th.dataset.dir=dir;
    groups.sort((a,b)=>{const av=a.row.children[idx]?.dataset?.v||a.row.children[idx]?.textContent||'';
      const bv=b.row.children[idx]?.dataset?.v||b.row.children[idx]?.textContent||'';
      const an=parseFloat(av),bn=parseFloat(bv);if(!isNaN(an)&&!isNaN(bn))return dir==='asc'?an-bn:bn-an;
      return dir==='asc'?av.localeCompare(bv):bv.localeCompare(av);});
    groups.forEach(g=>{tb.appendChild(g.row);if(g.exp)tb.appendChild(g.exp);});});});}

function attachSearch(){const inp=document.getElementById('search');if(!inp)return;
  let searchTimer=null;
  inp.addEventListener('input',()=>{
    clearTimeout(searchTimer);
    searchTimer=setTimeout(()=>{
      const q=inp.value.toLowerCase();
      const rows=document.querySelectorAll('.stock-row');
      // Batch DOM updates for performance with 2000+ rows
      const fragment=[];
      rows.forEach(r=>{
        const m=!q||r.dataset.tk.toLowerCase().includes(q)||r.textContent.toLowerCase().includes(q);
        r.style.display=m?'':'none';
        let n=r.nextElementSibling;
        if(n&&n.classList.contains('exp-row'))n.style.display=m?'':'none';
      });
    },150); // debounce 150ms for smooth typing
  });}

function attachChips(){document.querySelectorAll('.chip').forEach(c=>{c.addEventListener('click',()=>{c.classList.toggle('active');
  const act=Array.from(document.querySelectorAll('.chip.active')).map(x=>x.dataset.tw);
  document.querySelectorAll('.stock-row[data-tw]').forEach(r=>{const tws=(r.dataset.tw||'').split(',');
    const s=act.length===0||act.some(t=>tws.includes(t));r.style.display=s?'':'none';
    let n=r.nextElementSibling;if(n&&n.classList.contains('exp-row'))n.style.display=s?'':'none';});});});}

// ── STABILITY FILTERS ────────────────────────────────────────
function attachStabilityFilters(){
  // Compute and show summary counts
  function updateSummary(){
    const counts={HELD:0,NEW:0,GRACE:0,EXITING:0,BELOW_ENTRY:0};
    document.querySelectorAll('.stock-row[data-stab]').forEach(r=>{
      const s=r.dataset.stab||'';
      if(s in counts)counts[s]++;
    });
    const el=document.getElementById('stab-summary');
    if(el)el.textContent=
      `${counts.HELD} stable · ${counts.NEW} new · ${counts.GRACE} grace · ${counts.EXITING} exiting`;
  }

  // Filter rows by stability status
  function filterByStab(stab){
    document.querySelectorAll('.stock-row').forEach(r=>{
      const rs=r.dataset.stab||'';
      // When no filter: show all except BELOW_ENTRY (not in stable list at all)
      const show = !stab ? rs!=='BELOW_ENTRY' : rs===stab;
      r.style.display=show?'':'none';
      const n=r.nextElementSibling;
      if(n&&n.classList.contains('exp-row'))n.style.display=show?'':'none';
    });
  }

  document.querySelectorAll('.stab-filter').forEach(btn=>{
    btn.addEventListener('click',()=>{
      document.querySelectorAll('.stab-filter').forEach(b=>b.classList.remove('active'));
      btn.classList.add('active');
      filterByStab(btn.dataset.stab||'');
    });
  });

  // Default: hide BELOW_ENTRY rows on load (they are noise)
  filterByStab('');
  updateSummary();
}

// ── MONTH-ON-MONTH COMPARISON ───────────────────────────────
const MC_KEY = 'aniket_screener_monthly_snapshot';

function saveThisMonth() {
  try {
    const history = JSON.parse(localStorage.getItem(MC_KEY) || '[]');
    // Keep last 6 months only
    const filtered = history.filter(h => h.date !== THIS_MONTH.date);
    filtered.push(THIS_MONTH);
    if (filtered.length > 6) filtered.shift();
    localStorage.setItem(MC_KEY, JSON.stringify(filtered));
  } catch(e) { console.warn('Month save failed:', e); }
}

function renderMonthComparison() {
  const panel = document.getElementById('month-compare-panel');
  if (!panel) return;
  try {
    const history = JSON.parse(localStorage.getItem(MC_KEY) || '[]');
    const prev = history.filter(h => h.date !== THIS_MONTH.date).pop();

    if (!prev) {
      panel.innerHTML = `<div style="background:#0e1320;border:1px solid #1f2638;padding:18px;color:#7a8499;font-size:11px">
        <span style="color:#ff8c00;font-weight:700">First run detected.</span>
        This month's top-40 picks have been saved. Run the screener again next month to see what changed.
        <br><br><span style="color:#4a5168">Saved: ${THIS_MONTH.date} · ${THIS_MONTH.tickers.length} stocks tracked</span>
      </div>`;
      return;
    }

    const thisSet = new Set(THIS_MONTH.tickers);
    const prevSet = new Set(prev.tickers);
    const newIn   = THIS_MONTH.tickers.filter(t => !prevSet.has(t));
    const exited  = prev.tickers.filter(t => !thisSet.has(t));
    const stayed  = THIS_MONTH.tickers.filter(t => prevSet.has(t));

    function makeCard(tk, type) {
      const d = THIS_MONTH.details[tk] || prev.details[tk] || {};
      const col = type==='new'?'#22c55e':type==='exit'?'#dc2626':'#ff8c00';
      const lbl = type==='new'?'NEW ↑':type==='exit'?'OUT ↓':'HELD →';
      return `<div style="background:#0a0e1a;border:1px solid #1f2638;border-left:3px solid ${col};
        padding:10px 12px;display:flex;justify-content:space-between;align-items:center">
        <div>
          <span style="color:#fff;font-weight:700;font-size:12px">${tk}</span>
          <span style="color:#7a8499;font-size:9px;margin-left:8px">${(d.sector||'').slice(0,14)}</span>
          <div style="color:#9aa3b8;font-size:9px;margin-top:2px">${d.name||''}</div>
        </div>
        <div style="text-align:right">
          <div style="color:${col};font-size:9px;font-weight:700;letter-spacing:1px">${lbl}</div>
          <div style="color:#ff8c00;font-size:11px;font-weight:700">${d.conviction||0}</div>
          <div style="color:#4a5168;font-size:8px">${d.label||''}</div>
        </div>
      </div>`;
    }

    function makeSection(title, tickers, type, color) {
      if (!tickers.length) return '';
      return `<div style="margin-bottom:16px">
        <div style="color:${color};font-size:10px;font-weight:700;letter-spacing:2px;
          margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid #1f2638">
          ${title} (${tickers.length})
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px">
          ${tickers.map(t => makeCard(t, type)).join('')}
        </div>
      </div>`;
    }

    panel.innerHTML = `
      <div style="background:#0e1320;border:1px solid #1f2638;padding:20px">
        <div style="display:flex;justify-content:space-between;align-items:center;
          margin-bottom:16px;padding-bottom:10px;border-bottom:1px solid #1f2638">
          <div>
            <span style="color:#ff8c00;font-size:11px;letter-spacing:1px;font-weight:700">COMPARING:</span>
            <span style="color:#9aa3b8;font-size:11px;margin-left:8px">${prev.date}</span>
            <span style="color:#4a5168;font-size:11px;margin:0 8px">→</span>
            <span style="color:#fff;font-size:11px;font-weight:700">${THIS_MONTH.date}</span>
          </div>
          <div style="display:flex;gap:16px;font-size:10px">
            <span style="color:#22c55e">▲ ${newIn.length} new</span>
            <span style="color:#dc2626">▼ ${exited.length} exited</span>
            <span style="color:#ff8c00">→ ${stayed.length} held</span>
          </div>
        </div>
        ${makeSection('▲ NEW ENTRIES — entered top-40 this month', newIn, 'new', '#22c55e')}
        ${makeSection('▼ EXITED — dropped out of top-40', exited, 'exit', '#dc2626')}
        ${makeSection('→ HELD — in top-40 both months', stayed, 'stay', '#ff8c00')}
      </div>`;
  } catch(e) {
    panel.innerHTML = `<div style="color:#dc2626;padding:12px;font-size:10px">Month comparison error: ${e}</div>`;
  }
}

// ── SCORE DELTA ENGINE ──────────────────────────────────────
// Saves conviction scores each run. On next load, shows ±change.
const DELTA_KEY = 'aniket_score_history';
const RUN_DATE  = new Date().toDateString();

function saveScores() {
  try {
    const scores = {};
    document.querySelectorAll('.stock-row[data-tk][data-conv]').forEach(r => {
      scores[r.dataset.tk] = parseFloat(r.dataset.conv) || 0;
    });
    const history = JSON.parse(localStorage.getItem(DELTA_KEY) || '[]');
    // Keep last 7 entries, avoid duplicate same-day saves
    const filtered = history.filter(h => h.date !== RUN_DATE).slice(-6);
    filtered.push({ date: RUN_DATE, scores });
    localStorage.setItem(DELTA_KEY, JSON.stringify(filtered));
  } catch(e) {}
}

function renderDeltas() {
  try {
    const history = JSON.parse(localStorage.getItem(DELTA_KEY) || '[]');
    // Find previous run (not today)
    const prev = history.filter(h => h.date !== RUN_DATE).pop();
    if (!prev) {
      // First run — mark all as NEW
      document.querySelectorAll('.delta-cell').forEach(cell => {
        cell.querySelector('.delta-val').innerHTML =
          '<span class="delta-new">NEW</span>';
      });
      return;
    }
    const prevScores = prev.scores || {};
    const prevDate   = prev.date;
    document.querySelectorAll('.delta-cell').forEach(cell => {
      const tk   = cell.dataset.tk;
      const row  = cell.closest('.stock-row');
      const curr = parseFloat(row?.dataset.conv) || 0;
      const el   = cell.querySelector('.delta-val');
      if (!tk || !el) return;
      if (!(tk in prevScores)) {
        // Not in previous run — genuinely new entry
        el.innerHTML = '<span class="delta-new">&#9650; NEW</span>';
        el.title = 'First appearance in top picks';
      } else {
        const prev_s = prevScores[tk];
        const delta  = curr - prev_s;
        if (Math.abs(delta) < 1) {
          el.innerHTML = '<span class="delta-stbl">&#9135; STABLE</span>';
          el.title = `Score unchanged vs ${prevDate}`;
        } else if (delta > 0) {
          el.innerHTML = `<span class="delta-up">&#9650;${delta.toFixed(0)}</span>`;
          el.title = `Up ${delta.toFixed(1)} pts vs ${prevDate} (was ${prev_s})`;
        } else {
          el.innerHTML = `<span class="delta-dn">&#9660;${Math.abs(delta).toFixed(0)}</span>`;
          el.title = `Down ${Math.abs(delta).toFixed(1)} pts vs ${prevDate} (was ${prev_s})`;
        }
      }
    });
  } catch(e) { console.warn('Delta render failed:', e); }
}

document.addEventListener('DOMContentLoaded',()=>{
  // Progressive row reveal: show first 200 immediately, rest after paint
  // Prevents browser from freezing on 2000+ row tables
  const allRows=document.querySelectorAll('.stock-row,.exp-row');
  const INITIAL_SHOW=200;
  if(allRows.length>INITIAL_SHOW){
    let i=0;
    allRows.forEach(r=>{
      if(i>=INITIAL_SHOW) r.style.display='none';
      i++;
    });
    // Show a "load more" bar
    const tbl=document.querySelector('table.sortable tbody');
    if(tbl){
      const bar=document.createElement('tr');
      bar.id='load-more-bar';
      bar.innerHTML='<td colspan="14" style="text-align:center;padding:14px;background:#0e1320;cursor:pointer">'
        +'<span style="color:#ff8c00;font-size:11px;letter-spacing:1px" id="load-more-btn">'
        +'▼ SHOWING FIRST 200 — CLICK TO LOAD ALL '+(allRows.length/2)+' STOCKS</span></td>';
      tbl.appendChild(bar);
      let loaded=false;
      bar.addEventListener('click',()=>{
        if(loaded)return;
        loaded=true;
        allRows.forEach(r=>{ if(r.style.display==='none') r.style.display=''; });
        bar.style.display='none';
      });
    }
  }
  attachExpand();attachSort();attachSearch();attachChips();attachStabilityFilters();saveThisMonth();renderMonthComparison();saveScores();renderDeltas();
});
</script>"""

    # CSS
    css = """<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0a0e1a;color:#d4d9e4;font-family:'SF Mono','Monaco','Consolas',monospace;padding:24px}
.hdr{border-bottom:2px solid #ff8c00;padding-bottom:16px;margin-bottom:24px;display:flex;justify-content:space-between;align-items:end;flex-wrap:wrap;gap:12px}
.hdr h1{color:#ff8c00;font-size:22px;letter-spacing:2px}.hdr .sub{color:#7a8499;font-size:12px;margin-top:6px}
.regime-badge{display:inline-block;background:#1a2138;border:1px solid #ff8c00;color:#ff8c00;padding:3px 10px;font-size:10px;letter-spacing:1px;margin-top:6px}
/* ── REGIME PANEL ───────────────────────────────── */
.regime-panel{background:#0c1524;border:1px solid #1f2638;border-top:3px solid #ff8c00;padding:20px;margin-bottom:28px}
.regime-top{display:grid;grid-template-columns:1fr 1fr 1fr 1.4fr;gap:16px;margin-bottom:16px}
.regime-block{background:#0e1320;padding:14px;border-radius:2px;text-align:center}
.regime-label{color:#7a8499;font-size:9px;letter-spacing:2px;font-weight:600;margin-bottom:6px}
.regime-val{font-size:18px;font-weight:700;letter-spacing:1px}
.regime-subdesc{color:#7a8499;font-size:9px;margin-top:6px;line-height:1.4}
.regime-sent{background:#0e1320}
.regime-sent-score{font-size:28px;font-weight:700;letter-spacing:1px}
.regime-sent-label{font-size:9px;letter-spacing:2px;font-weight:700;margin-top:2px}
.sent-bar-wrap{background:#1a2138;height:6px;border-radius:3px;margin:8px 0 4px;overflow:hidden}
.sent-bar{height:100%;border-radius:3px;transition:width 0.3s}
.sent-bar-ticks{display:flex;justify-content:space-between;color:#4a5168;font-size:8px;letter-spacing:0.5px}
.regime-mktrow{display:flex;flex-wrap:wrap;gap:8px;padding:12px 0;border-top:1px solid #1f2638;border-bottom:1px solid #1f2638;margin-bottom:12px}
.mkt-chip{background:#0e1320;border:1px solid #1f2638;padding:4px 10px;font-size:10px;color:#9aa3b8;letter-spacing:0.3px}
.mkt-chip b{margin-left:3px}
.mkt-chip b.pos{color:#22c55e}.mkt-chip b.neg{color:#dc2626}
.regime-signals{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:4px;margin-bottom:12px}
.regime-signal{font-size:10px;color:#9aa3b8;padding:4px 6px;line-height:1.5}
.regime-weight-note{font-size:10px;color:#7a8499;padding:8px;background:#0e1320;border-left:3px solid #ff8c00}
.regime-weight-note strong{color:#ff8c00}
@media (max-width:768px){.regime-top{grid-template-columns:1fr 1fr}}
.btn{background:transparent;border:1px solid #ff8c00;color:#ff8c00;padding:6px 14px;font-size:11px;letter-spacing:1px;cursor:pointer;font-family:inherit}
.btn:hover{background:#ff8c00;color:#0a0e1a}
.section{margin-bottom:40px}.section h2{color:#ff8c00;font-size:13px;letter-spacing:2px;padding-bottom:8px;border-bottom:1px solid #1f2638;margin-bottom:16px}
.info-banner{background:#142036;border-left:3px solid #0ea5e9;padding:12px;color:#9aa3b8;font-size:11px;line-height:1.6;margin-bottom:16px}
.info-banner strong{color:#0ea5e9}
.snapshot{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:32px}
.snap-item{background:#0e1320;border-left:3px solid #ff8c00;padding:14px 16px}
.snap-item.green{border-left-color:#16a34a}.snap-item.cyan{border-left-color:#0891b2}
.snap-item.red{border-left-color:#dc2626}.snap-item.orange{border-left-color:#f97316}
.snap-item.purple{border-left-color:#a855f7}.snap-item.yellow{border-left-color:#eab308}
.snap-num{font-size:26px;color:#fff;font-weight:700}.snap-lbl{font-size:10px;color:#7a8499;letter-spacing:1px;margin-top:4px}
.controls{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:14px}
#search{background:#0e1320;border:1px solid #1f2638;color:#d4d9e4;padding:8px 12px;font-family:inherit;font-size:12px;width:260px;outline:none}
#search:focus{border-color:#ff8c00}
.chip{background:transparent;border:1px solid;padding:4px 10px;font-size:9px;letter-spacing:1px;cursor:pointer;font-family:inherit}.chip.active{background:#1f2638}
.risk-banner{background:#3f1f1f;border:1px solid #dc2626;padding:14px;color:#fca5a5;font-size:11px;line-height:1.6;margin-bottom:16px}
.risk-banner strong{color:#fca5a5;letter-spacing:1px}
.earn-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:18px}
.earn-card{background:#0e1320;border:1px solid #1f2638;border-top:3px solid #22c55e;padding:18px}
.earn-head{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px}
.earn-tk{color:#fff;font-size:18px;font-weight:700;letter-spacing:1px}.earn-name{color:#7a8499;font-size:10px;margin-top:2px}
.earn-sig{color:#fff;padding:4px 10px;font-size:11px;font-weight:700;letter-spacing:1px}
.earn-meta{color:#9aa3b8;font-size:10px;margin:8px 0;letter-spacing:0.5px}
.badge-accel{display:inline-block;background:#16a34a;color:#fff;padding:2px 6px;font-size:9px;margin-left:6px}
.earn-price-strip{display:flex;align-items:center;gap:8px;background:#0a1020;border:1px solid #1f2638;border-left:3px solid #ff8c00;padding:10px 12px;margin:10px 0;flex-wrap:wrap}
.eps-cell{display:flex;flex-direction:column;align-items:center;min-width:70px}
.eps-lbl{color:#7a8499;font-size:8px;letter-spacing:1.5px;font-weight:600}
.eps-val{color:#fff;font-size:14px;font-weight:700;margin-top:2px;letter-spacing:0.5px}
.eps-up{font-size:10px;font-weight:700;margin-top:1px}
.eps-up.pos{color:#22c55e}.eps-up.neg{color:#dc2626}
.eps-cmp .eps-val{color:#ff8c00;font-size:16px}
.eps-bear .eps-val{color:#fca5a5}.eps-base .eps-val{color:#7dd3fc}.eps-bull .eps-val{color:#86efac}
.eps-divider{color:#ff8c00;font-size:14px;font-weight:700;padding:0 4px;align-self:center}
.earn-charts{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:10px 0}.earn-chart{background:#08111c;padding:6px}
.earn-metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:10px 0;border-top:1px solid #1f2638;border-bottom:1px solid #1f2638}
.earn-metrics>div{display:flex;flex-direction:column;text-align:center}
.m-lbl{color:#7a8499;font-size:8px;letter-spacing:1px}.m-val{color:#d4d9e4;font-size:13px;font-weight:700;margin-top:2px}
.m-val.pos{color:#22c55e}.m-val.neg{color:#dc2626}.earn-reasons{color:#9aa3b8;font-size:10px;margin-top:10px;line-height:1.7}
.inv-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}
.inv-card{background:#0e1320;border-top:3px solid;padding:18px}
.inv-name{color:#fff;font-size:16px;font-weight:700;letter-spacing:1px}.inv-aka{color:#7a8499;font-size:10px;margin-top:2px;letter-spacing:1px}
.inv-style{color:#c9d1e0;font-size:11px;margin-top:10px;line-height:1.6}
.inv-logic{color:#9aa3b8;font-size:11px;margin-top:10px;line-height:1.5;padding:8px;background:#141929;border-left:2px solid #ff8c00}
.inv-logic strong{color:#ff8c00}.inv-tagline{color:#7a8499;font-style:italic;font-size:11px;margin-top:8px}
.inv-link{display:inline-block;color:#ff8c00;font-size:10px;margin-top:10px;text-decoration:none;border:1px solid #ff8c00;padding:4px 10px;letter-spacing:1px}
.inv-link:hover{background:#ff8c00;color:#0a0e1a}
.inv-picks-title{color:#ff8c00;font-size:9px;letter-spacing:2px;margin-top:14px;padding-top:10px;border-top:1px solid #1f2638}
.inv-picks{margin-top:8px}.pick{padding:10px 0;border-bottom:1px solid #161c2f}.pick:last-child{border-bottom:none}
.pick-head{display:flex;justify-content:space-between;align-items:center}.pick-tk{color:#fff;font-weight:700;font-size:12px}
.pick-score{color:#fff;padding:2px 8px;font-size:11px;font-weight:700}.pick-name{color:#7a8499;font-size:10px;margin-top:2px}
.pick-reasons{color:#c9d1e0;font-size:10px;margin-top:6px;line-height:1.5}.empty-pick{color:#7a8499;font-style:italic;font-size:11px;padding:8px 0}
.tw-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px}
.tw-card{background:#0e1320;border-left:3px solid;padding:14px}
.tw-theme{color:#fff;font-size:13px;font-weight:700;letter-spacing:1px}.tw-thesis{color:#9aa3b8;font-size:10px;margin-top:8px;line-height:1.6}
.tw-picks{margin-top:12px;border-top:1px solid #1f2638;padding-top:10px}
.tw-pick{display:flex;align-items:center;justify-content:space-between;padding:5px 0;font-size:11px}
.tw-tk{color:#fff;font-weight:700;flex:1}.tw-meta{color:#7a8499;font-size:9px;margin-right:10px}
.tw-score{color:#fff;padding:1px 8px;font-size:10px;font-weight:700;min-width:36px;text-align:center}
table{width:100%;border-collapse:collapse;background:#0e1320;font-size:11px}
th{background:#1a2138;color:#ff8c00;padding:8px 6px;text-align:right;font-weight:600;font-size:9px;letter-spacing:1px;border-bottom:1px solid #2a3354;user-select:none}
th:first-child,th:nth-child(2){text-align:left}th:hover{background:#252e48}
td{padding:10px 6px;border-bottom:1px solid #161c2f;vertical-align:top}
.stock-row{cursor:pointer;transition:background 0.1s}.stock-row:hover td{background:#141a2e}
.exp-toggle{color:#ff8c00;font-size:10px;margin-left:4px}.exp-row{display:none}.exp-row.open{display:table-row}
.tk-sym{color:#e2e8f0;font-weight:700;font-size:12px}.tk-name{color:#4b5563;font-size:9px;margin-top:2px}
.delta-up{color:#22c55e;font-weight:700}.delta-dn{color:#ef4444;font-weight:700}
.delta-new{color:#f59e0b;font-weight:600;font-size:8px;letter-spacing:0.5px;text-transform:uppercase}
.delta-stbl{color:#0ea5e9;font-size:9px}
.stab-badge{display:inline-block;font-size:8px;padding:1px 6px;border-radius:4px;
  font-weight:700;letter-spacing:0.5px;text-transform:uppercase;margin-top:2px}
.stab-filter{padding:5px 12px;border-radius:6px;border:1px solid #1f2638;
  background:#0e1320;color:#7a8499;font-size:10px;cursor:pointer;
  letter-spacing:0.5px;font-family:inherit;transition:all 0.15s}
.stab-filter:hover{border-color:var(--sf,#7a8499);color:var(--sf,#7a8499)}
.stab-filter.active{background:var(--sf,#374151)18;
  border-color:var(--sf,#374151);color:var(--sf,#d4d9e4)}
.exp-row td{padding:0;background:#08111c;border-bottom:2px solid #ff8c00}.exp-content{padding:20px}
.exp-cols{display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;margin-bottom:14px}
.exp-col h4{color:#ff8c00;font-size:10px;letter-spacing:2px;margin-bottom:10px}.exp-empty{color:#7a8499;font-style:italic;font-size:11px}
.tg-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}.tg-box{background:#0e1320;padding:10px 6px;text-align:center;border:1px solid #1f2638}
.tg-bear{border-color:#dc2626}.tg-current{border-color:#7a8499;background:#1a2138}.tg-base{border-color:#0891b2}.tg-bull{border-color:#16a34a}
.tg-lbl{color:#7a8499;font-size:8px;letter-spacing:1px}.tg-val{color:#fff;font-size:14px;font-weight:700;margin-top:4px}
.tg-up{font-size:10px;margin-top:2px;font-weight:600}.tg-up.pos{color:#22c55e}.tg-up.neg{color:#dc2626}
.tg-method{color:#7a8499;font-size:9px;font-style:italic;margin-top:10px;letter-spacing:0.3px}
.exp-earn-head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px}
.exp-earn-sig{color:#fff;padding:3px 8px;font-size:10px;font-weight:700;letter-spacing:1px}.exp-earn-meta{color:#9aa3b8;font-size:10px}
.exp-earn-metrics{display:flex;gap:14px;flex-wrap:wrap;font-size:11px;color:#9aa3b8;padding:8px 0;border-top:1px solid #1f2638;border-bottom:1px solid #1f2638}
.exp-earn-metrics b{color:#d4d9e4}.exp-earn-metrics b.pos{color:#22c55e}.exp-earn-metrics b.neg{color:#dc2626}
.exp-earn-reasons{margin-top:10px;padding-left:18px;color:#9aa3b8;font-size:10px;line-height:1.7}
.exp-metrics{display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:10px}
.exp-metrics>div{display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #161c2f}
.exp-metrics span{color:#7a8499}.exp-metrics b{color:#d4d9e4}
.exp-biz{color:#9aa3b8;font-size:10px;line-height:1.6;padding-top:14px;border-top:1px solid #1f2638}.exp-biz b{color:#ff8c00}
.tk{min-width:170px}.tk-sym{color:#fff;font-weight:700;font-size:12px}.tk-name{color:#7a8499;font-size:10px;margin-top:2px}
.tk-tags{margin-top:6px;display:flex;flex-wrap:wrap;gap:4px}.tag{background:#1f2638;color:#ff8c00;font-size:8px;padding:2px 6px;letter-spacing:0.5px}
.sect{color:#9aa3b8;font-size:10px}.num{text-align:right;color:#c9d1e0}.muted{color:#4a5168}
.scoremini{text-align:center;color:#fff;font-weight:600;font-size:10px;background:#1a2138;padding:2px 4px}
.small-label{font-size:9px;letter-spacing:0.5px;font-weight:600}
.conviction-badge{display:inline-block;color:#fff;padding:2px 8px;font-size:12px;font-weight:700;border-radius:2px}
.conv-label{display:inline-block;color:#fff;padding:3px 8px;font-size:9px;font-weight:700;border-radius:2px;letter-spacing:0.5px}
.target{color:#22c55e;font-weight:600}
.penny-score{text-align:center;color:#fff;font-weight:700;font-size:13px;padding:6px}
.penny-bucket{font-weight:700;font-size:10px;letter-spacing:0.5px}.tw-themes{color:#0ea5e9;font-size:10px;font-weight:600}
.rationale{color:#9aa3b8;font-size:10px;line-height:1.5;font-style:italic}
.empty{text-align:center;padding:24px;color:#7a8499;font-style:italic}
.footer{margin-top:32px;padding-top:16px;border-top:1px solid #1f2638;color:#4a5168;font-size:10px;line-height:1.7}
.footer strong{color:#ff8c00}
.prepared-by{text-align:right;color:#2a3354;font-size:8px;margin-top:16px;letter-spacing:0.5px}
@media (max-width:900px){.exp-cols{grid-template-columns:1fr}.earn-charts{grid-template-columns:1fr}}
@media (max-width:768px){body{padding:12px}.hdr h1{font-size:16px}table{font-size:9px}.tk{min-width:120px}.inv-grid,.tw-grid,.earn-grid{grid-template-columns:1fr}}
@media print{body{background:#fff;color:#000}.btn,#search,.chip,.exp-toggle{display:none}.exp-row.open{display:none}table{font-size:9px}th{background:#ff8c00;color:#fff}.stock-row td,.section,.earn-card,.inv-card{break-inside:avoid;background:#fff;color:#000}}

/* ── EDITORIAL THEME LAYER ─────────────────────────────────── */
:root{
  --page:#f4f1e9;--surface:#fffefa;--surface-2:#f8f6f0;--ink:#252820;
  --muted:#73766e;--line:#e4e0d6;--accent:#526b57;--accent-soft:#e8eee7;
  --green:#28734b;--red:#b84e45;--amber:#a66a24;--blue:#426b87;
  --shadow:0 3px 14px rgba(38,42,32,.045)
}
body{background:var(--page)!important;color:var(--ink)!important;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif!important;padding:28px clamp(14px,3vw,42px)!important;line-height:1.55!important}
body *{letter-spacing:normal}
.hdr{max-width:1600px;margin:0 auto 24px!important;border-bottom:1px solid var(--line)!important;padding:0 0 20px!important;align-items:center!important}
.hdr h1{color:var(--ink)!important;font-family:Georgia,"Times New Roman",serif!important;font-size:clamp(22px,2.2vw,32px)!important;font-weight:600!important;letter-spacing:-.7px!important}
.hdr .sub{color:var(--muted)!important;font-size:12px!important}
.regime-badge{background:var(--accent-soft)!important;border:1px solid #cbd7c9!important;color:var(--accent)!important;border-radius:20px!important;font-size:10px!important;letter-spacing:.6px!important;padding:5px 11px!important}
.btn{background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--ink)!important;border-radius:7px!important;padding:8px 13px!important;font-size:11px!important;letter-spacing:.2px!important;font-family:inherit!important}
.btn:hover{background:var(--accent)!important;border-color:var(--accent)!important;color:white!important}
.section{max-width:1600px;margin:0 auto 34px!important}
.section h2{color:var(--ink)!important;font-family:Georgia,"Times New Roman",serif!important;font-size:19px!important;font-weight:600!important;letter-spacing:-.25px!important;text-transform:none!important;border-bottom:1px solid var(--line)!important;padding:0 0 10px!important;margin:0 0 16px!important}
.info-banner{background:#edf2ed!important;border:1px solid #dce5dc!important;border-left:3px solid var(--accent)!important;border-radius:7px!important;color:#535d53!important;padding:13px 16px!important;font-size:12px!important}
.info-banner strong{color:var(--accent)!important}
.snapshot{max-width:1600px;margin:0 auto 28px!important;gap:12px!important}
.snap-item,.regime-block,.earn-card,.inv-card,.tw-card,.tw-grid .tw-card,.regime-panel{
 background:var(--surface)!important;border:1px solid var(--line)!important;border-radius:10px!important;box-shadow:var(--shadow)!important
}
.snap-item{border-left:3px solid var(--accent)!important;padding:16px 18px!important}
.snap-num{color:var(--ink)!important;font-size:27px!important;font-weight:650!important}
.snap-lbl,.regime-label,.regime-subdesc,.regime-sent-label{color:var(--muted)!important;font-size:10px!important;letter-spacing:.5px!important}
.regime-panel{background:var(--surface)!important;border-top:3px solid var(--accent)!important;padding:18px!important}
.regime-block,.regime-sent,.mkt-chip,.regime-weight-note{background:var(--surface-2)!important;border-color:var(--line)!important}
.regime-val,.regime-sent-score{color:var(--ink)!important}
.regime-mktrow{border-color:var(--line)!important}
.mkt-chip{color:var(--muted)!important;border-radius:6px!important}
.regime-signal{color:#62675f!important}
.regime-weight-note{color:var(--muted)!important;border-left-color:var(--accent)!important}
.regime-weight-note strong{color:var(--accent)!important}
.earn-card,.inv-card,.tw-card{padding:18px!important}
.earn-tk,.inv-name,.tw-theme,.pick-tk,.tw-tk{color:var(--ink)!important}
.earn-name,.earn-meta,.inv-aka,.inv-tagline,.tw-meta,.pick-name{color:var(--muted)!important}
.earn-price-strip,.earn-chart,.inv-logic,.tw-picks,.pick,.tw-pick{background:var(--surface-2)!important;border-color:var(--line)!important}
.eps-val,.m-val,.tg-val{color:var(--ink)!important}
.m-lbl,.eps-lbl,.tg-lbl{color:var(--muted)!important}
.earn-metrics,.exp-earn-metrics,.exp-biz{border-color:var(--line)!important}
.inv-logic{color:#5e655d!important;border-left-color:var(--accent)!important}
.inv-logic strong,.inv-link{color:var(--accent)!important}
.inv-link{border-color:#cbd7c9!important;border-radius:5px!important}
.inv-link:hover{background:var(--accent)!important;color:#fff!important}
.controls{gap:8px!important}
#search{background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--ink)!important;border-radius:7px!important;padding:10px 12px!important;font:inherit!important;font-size:12px!important;width:min(320px,100%)!important}
#search:focus{border-color:var(--accent)!important;box-shadow:0 0 0 3px rgba(82,107,87,.12)!important}
.stab-filter,.chip{background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--muted)!important;border-radius:20px!important;padding:6px 11px!important;font-size:10px!important}
.stab-filter.active,.chip.active{background:var(--accent-soft)!important;border-color:#cbd7c9!important;color:var(--accent)!important}
table{background:var(--surface)!important;border:1px solid var(--line)!important;border-radius:9px!important;overflow:hidden!important;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif!important;font-size:12px!important}
th{position:sticky;top:0;background:#eeece5!important;color:#565d53!important;padding:11px 9px!important;font-size:10px!important;letter-spacing:.35px!important;border-bottom:1px solid var(--line)!important;white-space:nowrap}
th:hover{background:#e6e9df!important}
td{color:#444940!important;padding:11px 9px!important;border-bottom:1px solid #eeece5!important}
.stock-row:hover td{background:#f4f6f0!important}
.tk-sym,.tk-sym,.tk-name{color:var(--ink)!important}
.sect,.num,.rationale,.exp-metrics span,.exp-metrics b,.exp-earn-metrics,.exp-earn-reasons{color:#535a51!important}
.exp-row td{background:#f8f6f0!important;border-bottom:2px solid var(--accent)!important}
.exp-content,.tg-box{background:var(--surface)!important}
.exp-col h4{color:var(--accent)!important}
.tag,.scoremini{background:#edf0e9!important;color:var(--accent)!important}
.footer{border-color:var(--line)!important;color:var(--muted)!important}
.footer strong{color:var(--accent)!important}
.risk-banner{background:#fbefec!important;border:1px solid #efd4cf!important;color:#8c4942!important;border-radius:7px!important}
.risk-banner strong{color:#9b433b!important}
@media(max-width:768px){
 body{padding:16px 10px!important}.hdr{align-items:flex-start!important}
 .section h2{font-size:17px!important}table{display:block;overflow-x:auto!important;white-space:nowrap}
 .snapshot{grid-template-columns:repeat(2,minmax(0,1fr))!important}
}
body.theme-dark{--page:#111713;--surface:#19221c;--surface-2:#202b23;--ink:#edf1e9;--muted:#a2ad9f;--line:#334036;--accent:#a5bd9b;--accent-soft:#29392d;--green:#75bd91;--red:#e28b80;--amber:#d8a45d;--blue:#8db6d1;--shadow:none}
body.theme-dark .info-banner{background:#202d24!important;border-color:#35463a!important;color:#c1cbbd!important}
body.theme-dark th{background:#253128!important;color:#c6d2c1!important;border-color:var(--line)!important}
body.theme-dark td,body.theme-dark .sect,body.theme-dark .num,body.theme-dark .rationale,body.theme-dark .exp-metrics span,body.theme-dark .exp-metrics b{color:#d1d9ce!important}
body.theme-dark .stock-row:hover td{background:#253128!important}
body.theme-dark .risk-banner{background:#392522!important;border-color:#65413a!important;color:#edb8ad!important}
body.theme-dark .exp-row td,body.theme-dark .exp-content,body.theme-dark .tg-box{background:#172019!important}
body.theme-dark .tag,body.theme-dark .scoremini{background:#29392d!important;color:#c2d4ba!important}
body.theme-dark .btn,body.theme-dark #search,body.theme-dark .stab-filter,body.theme-dark .chip{background:var(--surface)!important;color:var(--ink)!important;border-color:var(--line)!important}

</style>"""

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>India Institutional Screener · NSE · {datetime.now():%d %b %Y}</title>{css}</head><body>

<div class="hdr">
  <div>
    <h1>◆ INDIA INSTITUTIONAL EQUITY SCREENER · v6.0</h1>
    <div class="sub">{today} · {len(scored):,} of {universe_size:,} NSE stocks · {len(earnings_map)} earnings · regime: {MARKET_REGIME}</div>
    <div class="regime-badge">MARKET REGIME: {MARKET_REGIME}</div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap">
    <button class="btn" id="theme-toggle" type="button" onclick="toggleTheme()">◐ SWITCH TO DARK</button>
    <button class="btn" onclick="window.print()">PRINT / PDF</button>
  </div>
</div>

<div class="info-banner">
  <strong>Coverage:</strong> {len(scored):,} stocks analysed. Main table = top {HTML_CAP} by conviction score (browser limit). Full dataset in CSV. 
  Fields marked <em>'Data N/A — requires Screener.in'</em> in expanded rows = not available from Yahoo Finance.
  Change market regime in <code>screener_config.json</code> → <code>market_regime.current</code>.
</div>

{regime_panel}

{snapshot_html}

<div class="section">
  <h2>◆ RECENT EARNINGS — BUY / STRONG BUY SIGNALS</h2>
  <div class="earn-grid">{earn_cards}</div>
</div>

<div class="section">
  <h2>◆ STRUCTURAL COMPOUNDERS — LONG-TERM HOLD CANDIDATES (click row to expand)</h2>
  <table class="sortable"><thead><tr>
    <th>TICKER</th><th>SECTOR</th><th>CONVICTION</th><th>DURABILITY</th><th>CF INTEGRITY</th>
    <th>ROCE TREND</th><th>MARGIN TREND</th><th>P/E</th><th>ROE</th><th>BASE TARGET</th>
  </tr></thead><tbody>{comp_rows}</tbody></table>
</div>

<div class="section">
  <h2>◆ RED FLAG ALERTS — HIGH / EXTREME RISK</h2>
  <div class="risk-banner"><strong>⚠ CAUTION</strong> — These stocks have triggered institutional risk filters. Do not deploy capital without independent verification on Screener.in and BSE filings.</div>
  <table><thead><tr><th>TICKER</th><th>SECTOR</th><th>SEVERITY</th><th>CONVICTION</th><th colspan="2">KEY FLAGS</th></tr></thead>
  <tbody>{rf_rows}</tbody></table>
</div>

<div class="section">
  <h2>◆ BEST CASH FLOW QUALITY</h2>
  <table class="sortable"><thead><tr>
    <th>TICKER</th><th>SECTOR</th><th>CF SCORE</th><th>CFO/PAT avg</th>
    <th>FCF Margin</th><th>OCF +ve yrs</th><th>Recv Anomaly</th><th>CONVICTION</th>
  </tr></thead><tbody>{cf_rows}</tbody></table>
</div>

<div class="section">
  <h2>◆ MULTI-FRAMEWORK CONVERGENCE — WHERE ALL INVESTORS AGREE</h2>
  <div class="info-banner" style="border-color:#16a34a">
    <strong style="color:#16a34a">Strong signal:</strong> Stocks where 3 or more investor frameworks (Buffett / Damani / MOSL / Kedia / Dolly) all score ≥50.
    Convergence = independent validation from multiple philosophies. These are the highest-conviction names in the universe.
  </div>
  <table class="sortable"><thead><tr>
    <th>TICKER</th><th>SECTOR</th>
    <th style="text-align:center" title="How many of the 5 frameworks agree">AGREE</th>
    <th style="text-align:center" title="Buffett 5-Pillar">BUF</th>
    <th style="text-align:center" title="Radhakishan Damani">DAM</th>
    <th style="text-align:center" title="Motilal Oswal QGLP">MOS</th>
    <th style="text-align:center" title="Vijay Kedia SMILE">KED</th>
    <th style="text-align:center" title="Dolly Khanna">DOL</th>
    <th style="text-align:center">CONVICTION</th>
    <th class="num">PRICE</th>
    <th style="text-align:center">RED FLAG</th>
    <th class="num">BASE TARGET</th>
  </tr></thead><tbody>{conv_rows}</tbody></table>

  <h2>◆ THE INVESTORS · STYLE · CURRENT MATCHES</h2>
  <div class="inv-grid">{inv_cards}</div>
</div>

<div class="section">
  <h2>◆ SECTOR TAILWINDS — TODAY'S BENEFICIARIES</h2>
  <div class="controls"><span style="color:#7a8499;font-size:10px;letter-spacing:1px">FILTER MAIN TABLE BY THEME →</span>{tw_chips}</div>
  <div class="tw-grid">{tw_cards}</div>
</div>

<div class="section">
  <h2>◆ PENNY STOCKS WITH TAILWINDS</h2>
  <div class="risk-banner"><strong>⚠ HIGH RISK ZONE</strong> — Penny stocks carry elevated risk of manipulation, illiquidity, and accounting opacity. Position-size ≤2% per name, ≤10% portfolio total.</div>
  <table><thead><tr><th>TICKER</th><th>PRICE</th><th>MCAP (₹CR)</th><th>SCORE</th><th>BUCKET</th><th>TAILWIND</th><th>RATIONALE</th></tr></thead>
  <tbody>{penny_rows}</tbody></table>
</div>

<div class="section">
  <h2>◆ MONTH-ON-MONTH COMPARISON</h2>
  <div class="info-banner">
    <strong>How to use:</strong> Each time the screener runs, it saves this month's top-40 picks to your browser.
    Open next month's results and this panel shows: what's <span style="color:#22c55e">NEW</span> (entered the list),
    what <span style="color:#dc2626">EXITED</span> (dropped out), and what <span style="color:#ff8c00">STAYED</span>.
    Use this to decide what to buy, hold, or sell in your ₹2L monthly reset.
  </div>
  <div id="month-compare-panel">
    <div style="color:#7a8499;font-size:11px;padding:16px;background:#0e1320;border:1px solid #1f2638">
      Loading comparison… (saved automatically each run)
    </div>
  </div>

  <h2>◆ TOP {HTML_CAP} BY CONVICTION (click column to sort · click row to expand price targets + earnings + red flags)</h2>
  <div class="controls" style="flex-wrap:wrap;gap:8px">
    <input type="text" id="search" placeholder="Search ticker, sector, tag, conviction…">
    <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
      <button class="stab-filter active" data-stab="">ALL</button>
      <button class="stab-filter" data-stab="HELD" style="--sf:#22c55e">&#10003; STABLE</button>
      <button class="stab-filter" data-stab="NEW" style="--sf:#f59e0b">&#9650; NEW</button>
      <button class="stab-filter" data-stab="GRACE" style="--sf:#f97316">&#9888; GRACE</button>
      <button class="stab-filter" data-stab="EXITING" style="--sf:#dc2626">&#9660; EXITING</button>
      <span id="stab-summary" style="font-size:10px;color:#4a5168;font-family:monospace;margin-left:4px"></span>
    </div>
    <span style="color:#7a8499;font-size:10px;letter-spacing:1px">Click column to sort · CSV export below</span>
  </div>
  <table class="sortable"><thead><tr>
    <th>TICKER</th>
    <th>SECTOR</th>
    <th title="Overall conviction score 0-100">CONVICTION</th>
    <th title="Change vs last run (from browser history)">ΔTREND</th>
    <th title="Business Durability · Cash Flow · Framework convergence">QUALITY BARS</th>
    <th title="Frameworks agreeing (max 5)">CONV</th>
    <th>RED FLAG</th>
    <th title="Piotroski F-Score 0-9 (Quick Win #1)">F-SCORE</th>
    <th title="Relative Strength Rank 0-99 vs NSE universe (Quick Win #2)">RS RANK</th>
    <th title="EV/EBITDA vs sector median (Quick Win #3)">EV/EBITDA</th>
    <th>PRICE</th>
    <th title="Base case upside %">UPSIDE</th>
    <th>ROE</th><th>P/E</th><th>↓52H</th>
  </tr></thead><tbody>{main_rows}</tbody></table>
</div>

<div class="footer">
  <strong>Scoring methodology:</strong><br>
  Conviction (0-100) = Framework Convergence × 20% + Durability × 25% + CF Integrity × 20% + Valuation × 15% + Liquidity × 10% + Compounder Probability × 10% − Red Flag Penalty − Cyclicality Penalty<br>
  <strong>Durability</strong> = ROCE quality (25) + Margin quality (20) + FCF quality (20) + Balance sheet (15) + Working capital (10) + Shareholder friendliness (10)<br>
  <strong>CF Integrity</strong> = CFO/PAT ratio (30) + FCF margin (20) + OCF consistency (20) + Accrual quality (20) + Receivable anomaly (10)<br>
  <strong>Price targets:</strong> Bear = P/E×0.8 × trailing EPS · Base = Fwd P/E × Fwd EPS · Bull = P/E×1.2 × Fwd EPS<br>
  <strong>Market regime:</strong> {MARKET_REGIME} — affects framework weights (edit in screener_config.json)<br>
  <strong>Data N/A fields</strong> (promoter pledge, auditor change, related-party) require Screener.in / BSE filings.<br><br>
  Data: Yahoo Finance. <em>Not investment advice. Always cross-verify on Screener.in before deploying capital.</em>
</div>

<div class="prepared-by">prepared by aniket</div>

{js}
<script>
(function(){{
  const key='daily-scanner-theme';
  function apply(theme){{
    document.body.classList.toggle('theme-dark',theme==='dark');
    const b=document.getElementById('theme-toggle');
    if(b)b.textContent=theme==='dark'?'☼ SWITCH TO LIGHT':'◐ SWITCH TO DARK';
  }}
  window.toggleTheme=function(){{
    const next=document.body.classList.contains('theme-dark')?'light':'dark';
    try{{localStorage.setItem(key,next)}}catch(e){{}}
    apply(next);
  }};
  let saved='light';
  try{{saved=localStorage.getItem(key)||'light'}}catch(e){{}}
  apply(saved);
}})();
</script>
</body></html>"""

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    log.info(f"HTML written: {out_path}")


# ══════════════════════════════════════════════════════════════
#  HOLDINGS — HOLD / REVIEW / EXIT decision (used by the dashboard)
# ══════════════════════════════════════════════════════════════

def _hold_decision(
    holding: Dict, scored_lookup: Dict[str, Dict],
    hold_threshold: int = 45, conv_drop_exit: int = 20,
) -> Dict:
    """
    Classify an existing holding as HOLD / REVIEW / EXIT.

    Rules:
      EXIT  — ticker not in today's universe (data gap / delisting)
      EXIT  — red flag escalated to HIGH or EXTREME
      EXIT  — conviction < hold_threshold
      REVIEW— conviction in [hold_threshold, hold_threshold+10) OR red flag MODERATE
      HOLD  — everything else (conviction intact, no serious flags)

    Returns dict with: action, reason, color, badge
    """
    ticker = holding.get("ticker", "")
    r = scored_lookup.get(ticker)

    if not r:
        return dict(action="EXIT", badge="EXIT",
                    reason=f"{ticker} absent from today's universe — check ticker / possible data gap",
                    color="#ef4444")

    conv = r.get("conviction", 0)
    rf   = r.get("red_flag_severity", "NONE")

    if rf in ("HIGH", "EXTREME"):
        return dict(action="EXIT", badge="EXIT",
                    reason=f"Red flag escalated to {rf} — governance/accounting risk raised",
                    color="#ef4444")

    if conv < hold_threshold:
        return dict(action="EXIT", badge="EXIT",
                    reason=f"Conviction {conv}/100 fell below hold floor {hold_threshold} — fundamentals deteriorated",
                    color="#ef4444")

    s_ = r.get("data", {})
    px_, d200_ = s_.get("price") or 0, s_.get("dma200")
    slope_ = (r.get("tech_detail") or {}).get("dma200_slope")
    if d200_ and px_ < d200_ and slope_ is not None and slope_ < 0:
        return dict(action="REVIEW", badge="REVIEW",
                    reason=f"Technical breakdown: price below a falling 200-DMA (₹{d200_:,.0f}). "
                           f"Fundamentals OK (conviction {conv}) — tighten stop or trim.",
                    color="#f59e0b")

    review_zone = hold_threshold + 10
    if conv < review_zone or rf == "MODERATE":
        return dict(action="REVIEW", badge="REVIEW",
                    reason=f"Conviction {conv}/100 in watch zone ({hold_threshold}–{review_zone}). Monitor before next rebalance.",
                    color="#f59e0b")

    return dict(action="HOLD", badge="HOLD",
                reason=f"Conviction {conv}/100 intact. {('No red flags.' if rf == 'NONE' else 'Red flag: '+rf+' (within tolerance).')}",
                color="#22c55e")







# ══════════════════════════════════════════════════════════════
#  CRYPTO SCREENER  — Pure Alpha ₹10,000 Monthly
#  Standalone browser-side HTML. Calls CoinGecko free API live.
#  No API key needed. Refresh the page to get fresh data.
#
#  Strategy:
#    • Top 3 conviction picks from CoinGecko top-200
#    • ₹3,333 per pick (equal weight)
#    • Exit each position at +5% → log it → redeploy
#    • 5 scoring engines: Momentum, Network, Supply, Narrative, Risk
# ══════════════════════════════════════════════════════════════



# ══════════════════════════════════════════════════════════════
#  MAIN ORCHESTRATOR
# ══════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════
#  SCORE STABILITY — HYSTERESIS BAND
#  ─────────────────────────────────
#  Problem: stocks enter/exit the top list daily because a 1-2pt
#  score change from a live price move crosses a hard threshold.
#
#  Fix: two-threshold system
#    ENTRY  threshold: score >= ENTRY_THRESH  (default 70) to join
#    EXIT   threshold: score <  EXIT_THRESH   (default 55) to leave
#    GRACE  period:    stock stays for at least GRACE_RUNS runs
#             even if score drops below exit threshold
#
#  A stock that scored 72 yesterday but scores 68 today stays.
#  A stock that scored 72 yesterday but scores 52 today exits.
#  A genuinely new stock needs to score >= 70 to enter.
#
#  State is persisted in screener_cache/stability_state.json
# ══════════════════════════════════════════════════════════════

ENTRY_THRESH = cfg("stability.entry_threshold", 70)
EXIT_THRESH  = cfg("stability.exit_threshold",  55)
GRACE_RUNS   = cfg("stability.grace_runs",       2)
STABILITY_CACHE = os.path.join(CACHE_DIR, "stability_state.json")

def load_stability_state() -> Dict:
    """Load previous run's stable list from cache."""
    try:
        if os.path.exists(STABILITY_CACHE):
            with open(STABILITY_CACHE) as f:
                return json.load(f)
    except Exception as e:
        log.warning(f"Stability cache read failed: {e}")
    return {"stable_tickers": {}, "run_count": 0, "last_run": ""}

def save_stability_state(state: Dict) -> None:
    """Persist stable list for next run."""
    try:
        with open(STABILITY_CACHE, "w") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        log.warning(f"Stability cache write failed: {e}")

def apply_hysteresis(scored: List[Dict], state: Dict) -> Tuple[List[Dict], Dict, Dict]:
    """
    Apply two-threshold hysteresis to the scored list.

    Returns:
        stabilised  — reordered scored list with stability metadata added
        new_state   — updated state to save for next run
        change_log  — dict with new_entries / exits / held / grace for UI display
    """
    prev_stable: Dict = state.get("stable_tickers", {})
    # prev_stable = {ticker: {"score": float, "runs_in": int, "runs_below_exit": int}}

    new_stable:  Dict = {}
    change_log = {"new_entries": [], "exits": [], "held": [], "grace": []}

    for r in scored:
        tk    = r["data"]["ticker"]
        score = r["conviction"]
        prev  = prev_stable.get(tk)

        if prev is None:
            # Not in previous stable list
            if score >= ENTRY_THRESH:
                # High enough to enter fresh
                new_stable[tk] = {"score": score, "runs_in": 1, "runs_below_exit": 0}
                change_log["new_entries"].append(tk)
                r["stability"] = "NEW"
                r["stability_color"] = "#f59e0b"
            else:
                # Below entry threshold — not included in stable list
                r["stability"] = "BELOW_ENTRY"
                r["stability_color"] = "#374151"
        else:
            # Was in stable list — apply hysteresis
            runs_in = prev.get("runs_in", 1) + 1
            if score >= EXIT_THRESH:
                # Still above exit threshold — keep without question
                new_stable[tk] = {"score": score, "runs_in": runs_in, "runs_below_exit": 0}
                change_log["held"].append(tk)
                r["stability"] = "HELD"
                r["stability_color"] = "#22c55e"
            else:
                # Below exit threshold — check grace period
                runs_below = prev.get("runs_below_exit", 0) + 1
                if runs_below <= GRACE_RUNS:
                    # Still within grace — keep but flag
                    new_stable[tk] = {"score": score, "runs_in": runs_in,
                                      "runs_below_exit": runs_below}
                    change_log["grace"].append(tk)
                    r["stability"] = "GRACE"
                    r["stability_color"] = "#f97316"
                    log.info(f"  GRACE: {tk} score={score:.0f} (grace run {runs_below}/{GRACE_RUNS})")
                else:
                    # Grace exhausted — exits the stable list
                    change_log["exits"].append(tk)
                    r["stability"] = "EXITING"
                    r["stability_color"] = "#dc2626"
                    log.info(f"  EXIT: {tk} score={score:.0f} dropped below {EXIT_THRESH} for {runs_below} runs")

    # Build new state
    new_state = {
        "stable_tickers": new_stable,
        "run_count":       state.get("run_count", 0) + 1,
        "last_run":        datetime.now().strftime("%Y-%m-%d %H:%M"),
        "entry_threshold": ENTRY_THRESH,
        "exit_threshold":  EXIT_THRESH,
        "grace_runs":      GRACE_RUNS,
    }

    # Add stability info to stocks NOT in stable list (below entry)
    for r in scored:
        if "stability" not in r:
            r["stability"] = "BELOW_ENTRY"
            r["stability_color"] = "#374151"

    # Sort: stable stocks first (by conviction), then rest
    stable_set = set(new_stable.keys())
    stable_rows = [r for r in scored if r["data"]["ticker"] in stable_set]
    other_rows  = [r for r in scored if r["data"]["ticker"] not in stable_set]
    stable_rows.sort(key=lambda x: -x["conviction"])
    other_rows.sort(key=lambda x: -x["conviction"])
    stabilised = stable_rows + other_rows

    # Log summary
    log.info(
        f"Hysteresis applied: {len(stable_set)} stable stocks | "
        f"New: {len(change_log['new_entries'])} | "
        f"Held: {len(change_log['held'])} | "
        f"Grace: {len(change_log['grace'])} | "
        f"Exits: {len(change_log['exits'])}"
    )
    if change_log["new_entries"]:
        log.info(f"  NEW entries: {change_log['new_entries'][:10]}")
    if change_log["exits"]:
        log.info(f"  EXITS: {change_log['exits'][:10]}")

    return stabilised, new_state, change_log

# ══════════════════════════════════════════════════════════════
#  v8.2 — DUAL APPROVAL PAGE  (fundamentals + technicals)
#  screener_output/approved_YYYYMMDD.html  +  approved.html (latest)
# ══════════════════════════════════════════════════════════════

def render_approval_html(scored: List[Dict], earnings_map: Dict, out_path: str,
                         regime: Optional[Dict] = None, universe_size: int = 0,
                         mock: bool = False) -> None:
    import html as _h
    esc = lambda x: _h.escape(str(x)) if x is not None else ""
    regime = regime or {}
    reg = regime.get("regime", MARKET_REGIME) if isinstance(regime, dict) else MARKET_REGIME

    both  = [r for r in scored if r["pick"].get("ok")]
    fonly = [r for r in scored if r["pick"].get("fund_ok") and not r["pick"].get("tech_ok")]
    tonly = [r for r in scored if r["pick"].get("tech_ok") and not r["pick"].get("fund_ok")]
    n_f = sum(1 for r in scored if r["pick"].get("fund_ok"))
    n_t = sum(1 for r in scored if r["pick"].get("tech_ok"))
    sig_order = {"BUY ZONE": 0, "WAIT FOR PULLBACK": 1, "WATCH": 2, "AVOID": 3}
    both.sort(key=lambda r: (sig_order.get(r["pick"].get("signal"), 9), -r["pick"]["score"]))
    fonly.sort(key=lambda r: -r.get("technical", 0))
    n_buy = sum(1 for r in both if r["pick"].get("signal") == "BUY ZONE")
    n_wait = sum(1 for r in both if r["pick"].get("signal") == "WAIT FOR PULLBACK")

    SIG = {"BUY ZONE": ("#16a34a", "BUY ZONE"), "WAIT FOR PULLBACK": ("#d97706", "WAIT · PULLBACK"),
           "WATCH": ("#0891b2", "WATCH"), "AVOID": ("#6b7280", "AVOID")}

    def bar(v, mx, col):
        w = max(0, min(100, (v or 0) / mx * 100))
        return (f'<div class="bar"><div style="width:{w:.0f}%;background:{col}"></div></div>'
                f'<span class="bn">{v or 0}/{mx}</span>')

    def money(x):
        return f"₹{x:,.0f}" if isinstance(x, (int, float)) and x else "—"

    def row(r, show_fails=False):
        d, p, td = r["data"], r["pick"], r.get("tech_detail", {}) or {}
        tp = td.get("parts", {}) or {}
        col, lbl = SIG.get(p.get("signal", "AVOID"), SIG["AVOID"])
        q = (p.get("inputs") or {}).get("quality", 0)
        e = earnings_map.get(d["ticker"]) or {}
        rsi = td.get("rsi"); adx = td.get("adx"); udv = td.get("updown_vol")
        chk = lambda ok: '<span class="ok">✓</span>' if ok else '<span class="no">✗</span>'
        why = "".join(f"<li>{esc(w)}</li>" for w in r.get("why", []))
        risk = "".join(f"<li>{esc(w)}</li>" for w in r.get("risks", []))
        fails = "".join(f"<li>{esc(f)}</li>" for f in p.get("fails", []))
        stop_pct = p.get("stop_pct")
        return f'''
<tr class="main" onclick="this.nextElementSibling.classList.toggle('open')">
  <td><b>{esc(d["ticker"])}</b><div class="sub">{esc(d.get("name",""))[:28]}</div></td>
  <td class="sub">{esc(d.get("sector",""))[:16]}</td>
  <td class="num">{money(d.get("price"))}</td>
  <td class="c"><span class="sig" style="background:{col}">{lbl}</span></td>
  <td class="c">{chk(p.get("fund_ok"))}<div class="sub">Conv {r.get("conviction",0)} · Q {q}</div></td>
  <td class="c">{chk(p.get("tech_ok"))}<div class="sub">Tech {r.get("technical",0)}/100</div></td>
  <td class="num"><b>{p.get("score",0)}</b></td>
  <td class="num">{money(p.get("entry"))}</td>
  <td class="num red">{money(p.get("stop"))}<div class="sub">{f"-{stop_pct}%" if stop_pct else ""}</div></td>
  <td class="num grn">{money(p.get("target"))}</td>
</tr>
<tr class="det"><td colspan="10"><div class="grid">
  <div><h4>Technical score</h4>
    <div class="kv"><span>Trend</span>{bar(tp.get("trend"),35,"#ff8c00")}</div>
    <div class="kv"><span>Momentum</span>{bar(tp.get("momentum"),25,"#0891b2")}</div>
    <div class="kv"><span>Volume</span>{bar(tp.get("volume"),20,"#a855f7")}</div>
    <div class="kv"><span>Structure</span>{bar(tp.get("structure"),20,"#16a34a")}</div>
    <div class="kv"><span>Penalty</span><span class="bn">{tp.get("penalty",0)}</span></div>
    <div class="pills">
      <span>RSI {rsi if rsi is not None else "—"}</span><span>ADX {adx if adx is not None else "—"}</span>
      <span>MACD {"bull" if td.get("macd_bull") else "bear"}</span>
      <span>Up/Down vol {udv if udv is not None else "—"}x</span>
      <span>200-DMA slope {td.get("dma200_slope","—")}%</span>
      <span>ATR {td.get("atr_pct","—")}%</span>
      {"<span class='hl'>55-day breakout</span>" if td.get("breakout") else ""}
    </div></div>
  <div><h4>Fundamentals</h4>
    <div class="kv"><span>Conviction</span>{bar(r.get("conviction",0),100,"#ff8c00")}</div>
    <div class="kv"><span>Quality</span>{bar(q,100,"#16a34a")}</div>
    <div class="kv"><span>Valuation</span>{bar((p.get("inputs") or {}).get("valuation",0),100,"#0891b2")}</div>
    <div class="kv"><span>Earnings</span>{bar((p.get("inputs") or {}).get("earnings",0),100,"#a855f7")}</div>
    <div class="pills"><span>P/E {d.get("pe") or "—"}</span><span>ROE {d.get("roe") or "—"}%</span>
      <span>D/E {d.get("de") if d.get("de") is not None else "—"}</span>
      <span>Red flags {esc(r.get("red_flag_severity","—"))}</span>
      {f"<span>Qtr PAT {e['ni_yoy']:+.0f}% YoY</span>" if e.get("ni_yoy") is not None else ""}</div></div>
  <div><h4>Why</h4><ul class="why">{why or "<li>—</li>"}</ul>
    <h4>Watch out</h4><ul class="risk">{risk or "<li>—</li>"}</ul>
    {f"<h4>Not approved because</h4><ul class='risk'>{fails}</ul>" if show_fails and fails else ""}</div>
</div></td></tr>'''

    def table(rows, show_fails=False, empty="Nothing here today."):
        if not rows:
            return f'<div class="empty">{empty}</div>'
        head = ("<tr><th>Stock</th><th>Sector</th><th>Price</th><th>Signal</th><th>Fundamentals</th>"
                "<th>Technicals</th><th>Pick</th><th>Entry</th><th>Stop</th><th>Target 2R</th></tr>")
        return f'<table><thead>{head}</thead><tbody>{"".join(row(r, show_fails) for r in rows)}</tbody></table>'

    now = datetime.now().strftime("%d %b %Y, %H:%M")
    mock_banner = ('<div class="mock">MOCK DATA — layout preview only, numbers are illustrative</div>'
                   if mock else "")
    page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dual Approval · {now}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#0a0e1a;color:#d4d9e4;font:13px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:24px}}
h1{{color:#ff8c00;font-size:20px;letter-spacing:1px}} .top{{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px}}
.meta{{color:#7a8499;font-size:12px}} .mock{{background:#7c2d12;color:#fed7aa;padding:8px 12px;margin:12px 0;font-weight:600;border-radius:6px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:18px 0}}
.kpi{{background:#0e1320;border:1px solid #1f2638;border-radius:8px;padding:12px}}
.kpi .v{{font-size:24px;font-weight:700}} .kpi .l{{color:#7a8499;font-size:11px;margin-top:2px}}
.funnel{{display:flex;align-items:center;gap:6px;flex-wrap:wrap;color:#7a8499;font-size:12px;margin-bottom:18px}}
.funnel b{{color:#d4d9e4}}
.tabs{{display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap}}
.tab{{background:#0e1320;border:1px solid #1f2638;color:#9aa3b5;padding:8px 14px;border-radius:6px;cursor:pointer;font-size:12px}}
.tab.on{{border-color:#ff8c00;color:#ff8c00}} .pane{{display:none}} .pane.on{{display:block}}
table{{width:100%;border-collapse:collapse;background:#0e1320;border:1px solid #1f2638;border-radius:8px;overflow:hidden}}
th{{text-align:left;font-size:10px;letter-spacing:.5px;text-transform:uppercase;color:#7a8499;padding:10px 8px;border-bottom:1px solid #1f2638;background:#0c111c}}
td{{padding:10px 8px;border-bottom:1px solid #161c2b;vertical-align:middle}}
tr.main{{cursor:pointer}} tr.main:hover{{background:#121a2b}}
.sub{{color:#7a8499;font-size:11px;margin-top:2px}} .num{{text-align:right;font-variant-numeric:tabular-nums}} .c{{text-align:center}}
.red{{color:#f87171}} .grn{{color:#4ade80}} .ok{{color:#4ade80;font-weight:700;font-size:15px}} .no{{color:#f87171;font-weight:700;font-size:15px}}
.sig{{color:#fff;font-size:10px;font-weight:700;padding:4px 8px;border-radius:4px;white-space:nowrap}}
tr.det{{display:none}} tr.det.open{{display:table-row}} tr.det td{{background:#0b101b}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:20px;padding:8px 4px}}
h4{{color:#ff8c00;font-size:11px;letter-spacing:.5px;text-transform:uppercase;margin:4px 0 8px}}
.kv{{display:grid;grid-template-columns:80px 1fr 48px;align-items:center;gap:8px;margin-bottom:6px;font-size:12px}}
.bar{{height:6px;background:#1f2638;border-radius:3px;overflow:hidden}} .bar div{{height:100%}}
.bn{{color:#9aa3b5;font-size:11px;text-align:right}}
.pills{{display:flex;flex-wrap:wrap;gap:5px;margin-top:10px}} .pills span{{background:#151c2c;border:1px solid #1f2638;padding:3px 7px;border-radius:4px;font-size:11px;color:#b6bdcc}}
.pills .hl{{border-color:#16a34a;color:#4ade80}}
ul{{padding-left:16px;margin-bottom:10px}} li{{margin-bottom:4px;font-size:12px}} .why li::marker{{color:#4ade80}} .risk li::marker{{color:#f87171}}
.empty{{padding:30px;text-align:center;color:#7a8499;background:#0e1320;border:1px solid #1f2638;border-radius:8px}}
.legend{{color:#7a8499;font-size:11px;margin-top:14px;line-height:1.7}}
</style></head><body>
<div class="top"><h1>◆ DUAL APPROVAL — FUNDAMENTALS + TECHNICALS</h1>
<div class="meta">{now} · Regime <b>{esc(reg)}</b></div></div>
{mock_banner}
<div class="kpis">
 <div class="kpi"><div class="v" style="color:#4ade80">{len(both)}</div><div class="l">Approved by both</div></div>
 <div class="kpi"><div class="v" style="color:#16a34a">{n_buy}</div><div class="l">Buy zone now</div></div>
 <div class="kpi"><div class="v" style="color:#d97706">{n_wait}</div><div class="l">Wait for pullback</div></div>
 <div class="kpi"><div class="v" style="color:#0891b2">{len(fonly)}</div><div class="l">Good business, chart not ready</div></div>
</div>
<div class="funnel">Universe <b>{universe_size or len(scored):,}</b> → Scored <b>{len(scored):,}</b> →
 Fundamentals ✓ <b>{n_f:,}</b> · Technicals ✓ <b>{n_t:,}</b> → Both ✓ <b>{len(both):,}</b></div>
<div class="tabs">
 <div class="tab on" data-p="p1">Approved ({len(both)})</div>
 <div class="tab" data-p="p2">Fundamentals only — waiting for chart ({len(fonly)})</div>
 <div class="tab" data-p="p3">Technicals only — weak business ({len(tonly)})</div>
</div>
<div class="pane on" id="p1">{table(both, empty="No stock passes both checks today — sitting in cash is a position.")}</div>
<div class="pane" id="p2">{table(fonly[:60], show_fails=True)}</div>
<div class="pane" id="p3">{table(sorted(tonly, key=lambda r: -r.get("technical",0))[:40], show_fails=True)}</div>
<div class="legend">Click a row for details. <b>BUY ZONE</b> = both approved and not stretched.
 <b>WAIT · PULLBACK</b> = approved but extended — use the entry price shown (EMA20 / 50-DMA).
 Stop = 2.5 × ATR (5–15%), target = 2× risk. Not investment advice.</div>
<script>document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>{{
document.querySelectorAll('.tab,.pane').forEach(e=>e.classList.remove('on'));
t.classList.add('on');document.getElementById(t.dataset.p).classList.add('on');}});</script>
</body></html>'''
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)
    log.info(f"Dual-approval page written: {out_path}")


def main() -> None:
    run_start = time.time()
    print(f"\n{'='*62}")
    print(f"  INDIA INSTITUTIONAL EQUITY SCREENER  v8.2")
    print(f"  Started : {datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"  Regime  : {MARKET_REGIME}")
    print(f"{'='*62}\n")

    # ── 1. Universe ───────────────────────────────────────────
    log.info("Step 1/6 — Loading NSE + BSE ticker universe (cached monthly)…")
    tickers = fetch_nse_bse_tickers()
    universe_size = len(tickers)
    if not tickers:
        log.error("No tickers loaded. Aborting.")
        sys.exit(1)

    # Pre-flight check
    log.info(f"Pre-flight: testing one ticker…")
    test = fetch_one_stock(tickers[0])
    if test:
        log.info(f"Connectivity OK — sample: {test['ticker']} ₹{test['price']:.2f}")
    else:
        log.warning("First ticker failed — continuing (Yahoo can be flaky on individual names)")

    # ── 2. Full fundamental fetch ─────────────────────────────
    log.info(f"Step 2/6 — Fetching fundamentals for {universe_size} stocks…")
    raw, failed = fetch_universe(tickers)
    if not raw:
        log.error("All fetches failed. Check network / yfinance version.")
        log.error("Try: pip install --upgrade yfinance")
        sys.exit(1)

    # ── 3. Score all engines ──────────────────────────────────
    log.info(f"Step 3/6 — Scoring {len(raw)} stocks…")
    rs_rank_map = compute_rs_ranks(raw)
    delivery_map = fetch_nse_delivery()
    scored: List[Dict] = []
    penny_scored: List[Dict] = []

    for s in raw:
        s["delivery_pct"] = delivery_map.get(s.get("ticker", ""))
        buf = score_buffett(s)
        dam, dam_r = score_damani(s)
        mos, mos_r = score_qglp(s)
        ked, ked_r = score_kedia(s)
        dol, dol_r = score_dolly(s)

        dur, dur_detail = engine_durability(s)
        cf_sc, cf_detail = engine_cashflow_integrity(s)
        rf_sev, rf_pen, rf_flags, rf_detail = engine_red_flags(s, cf_detail)
        classif, cyc_pen, cyc_detail = engine_cyclicality(s)
        comp_prob, comp_detail = engine_compounder_probability(s, dur, cf_sc, classif)
        val_sc, val_detail = engine_valuation_norm(s, None)   # refined after earnings
        liq_tier, liq_sc, liq_detail = engine_liquidity(s)
        fscr, fscr_detail = engine_piotroski(s)
        ec_sc, ec_detail = engine_earnings_consistency(s)
        rs_data = rs_rank_map.get(s.get("ticker", ""),
                                  {"rs_rank": None, "rs_label": "N/A", "rs_color": "#7a8499"})
        mom_sc, mom_detail = engine_momentum(s, rs_data.get("rs_rank"))
        tech_sc, tech_detail = engine_technical(s, rs_data.get("rs_rank"))
        dq, dq_missing = data_quality(s)

        conv, conv_label, conv_detail = engine_conviction(
            buf, dam, mos, ked, dol, dur, cf_sc, val_sc,
            rf_pen, liq_sc, comp_prob, cyc_pen, earn_cons=ec_sc)
        pos_sz = engine_position_sizing(conv_label, classif, liq_sc, s.get("beta"))
        tw = detect_tailwinds(s)
        tags = qualitative_tags(s)

        scored.append({
            "data": s,
            "buffett": buf, "damani": dam, "mosl": mos, "kedia": ked, "dolly": dol,
            "reasons": {"damani": dam_r, "mosl": mos_r, "kedia": ked_r, "dolly": dol_r},
            "bucket": bucket_buffett(s, buf),
            "durability": dur, "durability_detail": dur_detail,
            "cashflow_integrity": cf_sc, "cf_detail": cf_detail,
            "red_flag_severity": rf_sev, "red_flags": rf_flags, "rf_detail": rf_detail,
            "classification": classif, "cyc_penalty": cyc_pen, "cyc_detail": cyc_detail,
            "compounder_prob": comp_prob, "compounder_detail": comp_detail,
            "valuation_norm": val_sc, "val_detail": val_detail,
            "liquidity_tier": liq_tier, "liquidity_score": liq_sc, "liq_detail": liq_detail,
            "conviction": conv, "conviction_label": conv_label, "conviction_detail": conv_detail,
            "position_sizing": pos_sz,
            "tags": tags, "tailwinds": tw,
            "piotroski": fscr, "piotroski_detail": fscr_detail,
            "rs_rank": rs_data.get("rs_rank"),
            "rs_label": rs_data.get("rs_label", "N/A"),
            "rs_color": rs_data.get("rs_color", "#7a8499"),
            "earn_consistency": ec_sc, "ec_detail": ec_detail,
            "momentum": mom_sc, "mom_detail": mom_detail,
            "technical": tech_sc, "tech_detail": tech_detail,
            "data_quality": dq, "dq_missing": dq_missing,
        })

        ps, pr, pq = score_penny(s, tw)
        if pq:
            penny_scored.append({
                "data": s, "penny": ps, "penny_reasons": pr,
                "tailwinds": tw, "buffett": buf, "conviction": conv,
                "conviction_label": conv_label, "tags": tags,
            })

    log.info(f"Scored {len(scored)} stocks, {len(penny_scored)} penny candidates")

    log.info("Computing EV/EBITDA and sector-relative valuation…")
    ev_rank_map = compute_ev_ebitda_ranks(scored)
    sector_medians = compute_sector_medians(scored)
    for r in scored:
        tk = r["data"]["ticker"]
        r["ev_data"] = ev_rank_map.get(tk, {"ev_ebitda": None, "ev_signal": "N/A", "ev_color": "#7a8499"})
        r["sector_rel"], r["sector_rel_detail"] = engine_sector_relative_val(r["data"], sector_medians)

    def _reconvict(r: Dict, e: Optional[Dict]) -> None:
        """Valuation (absolute + sector-relative), conviction, sizing, pick score."""
        if e:
            r["valuation_norm"], r["val_detail"] = engine_valuation_norm(r["data"], e)
        r["valuation_blend"] = round((r["valuation_norm"] + r["sector_rel"]) / 2)
        c, cl, cd = engine_conviction(
            r["buffett"], r["damani"], r["mosl"], r["kedia"], r["dolly"],
            r["durability"], r["cashflow_integrity"], r["valuation_blend"],
            r["rf_detail"]["penalty"], r["liquidity_score"],
            r["compounder_prob"], r["cyc_penalty"], earn_cons=r["earn_consistency"])
        r["conviction"], r["conviction_label"], r["conviction_detail"] = c, cl, cd
        r["position_sizing"] = engine_position_sizing(
            cl, r["classification"], r["liquidity_score"], r["data"].get("beta"))
        r["pick"] = engine_pick_score(r, e)
        r["why"], r["risks"] = pick_reasons(r, e)

    for r in scored:
        _reconvict(r, None)

    # ── 4. Earnings analysis ──────────────────────────────────
    # Quarterly results only for names that can make the shortlist (plus current
    # holdings): fewer Yahoo calls, so fewer rate-limit failures.
    log.info("Step 4/6 — Latest-quarter earnings for shortlist candidates…")
    top_n = cfg("pick.earnings_top_n", 300)
    cands = sorted((r for r in scored if r["pick"]["ok"]), key=lambda r: -r["pick"]["score"])[:top_n]
    earn_targets: set = {r["data"]["yticker"] for r in cands}
    try:
        _held = {h["ticker"] for h in load_holdings_from_excel(SCRIPT_DIR)}
    except Exception:
        _held = set()
    earn_targets |= {r["data"]["yticker"] for r in scored if r["data"]["ticker"] in _held}
    earn_targets |= {r["data"]["yticker"] for r in penny_scored if r["penny"] >= 60}
    log.info(f"  ({len(earn_targets)} stocks qualify)")
    earnings_map = fetch_earnings_batch(list(earn_targets))
    for r in scored:
        e = earnings_map.get(r["data"]["ticker"])
        if e:
            _reconvict(r, e)


    # ── 4b. Apply score stability (hysteresis band) ─────────────
    log.info("Step 4b/6 — Applying score stability (hysteresis band)…")
    stability_state = load_stability_state()
    if stability_state["run_count"] == 0:
        log.info("  First run — no previous state. All stocks above entry threshold will be marked NEW.")
    else:
        log.info(f"  Previous run: {stability_state['last_run']} | "
                 f"{len(stability_state['stable_tickers'])} stocks were stable")
    scored, new_stability_state, change_log = apply_hysteresis(scored, stability_state)
    save_stability_state(new_stability_state)

    # ── 4c. Kronos 15-day forecast for the shortlist (optional, display-only) ──
    kronos_meta: Dict = {"status": "off", "msg": "ft_kronos.py not found next to the screener.", "track": {"n": 0}}
    try:
        from ft_kronos import run_kronos
        kc = cfg("kronos", {}) or {}
        kc = {k: v for k, v in kc.items() if not k.startswith("_")}
        _short = sorted((r for r in scored if r["pick"]["ok"]), key=lambda r: -r["pick"]["score"])
        k_tickers = [r["data"]["ticker"] for r in _short[:kc.get("top_n", 15)]]
        k_tickers += [t for t in sorted(_held) if t not in k_tickers
                      and any(r["data"]["ticker"] == t for r in scored)]
        log.info(f"Step 4c — Kronos forecast for {len(k_tickers)} stocks…")
        k_map, kronos_meta = run_kronos(k_tickers, kc)
        for r in scored:
            r["kronos"] = k_map.get(r["data"]["ticker"])
        log.info(f"  Kronos: {kronos_meta['status']} — {len(k_map)} forecasts"
                 + (f" ({kronos_meta['msg']})" if kronos_meta.get("msg") else ""))
    except ImportError:
        pass
    except Exception as _ke:
        log.warning(f"Kronos step failed, continuing without it: {_ke}")
        kronos_meta = {"status": "missing", "msg": f"Kronos step failed: {_ke}", "track": {"n": 0}}

    # ── 5. Price targets ──────────────────────────────────────
    log.info("Step 5/6 — Computing price targets…")
    targets_map: Dict[str, Dict] = {}
    for r in scored + penny_scored:
        d = r["data"]
        tg = calculate_targets(d, earnings_map.get(d["ticker"]))
        if tg: targets_map[d["ticker"]] = tg
    log.info(f"  {len(targets_map)} targets computed")

    # ── 6. Outputs ────────────────────────────────────────────
    log.info("Step 6/6 — Generating outputs…")

    # Error log — written to disk so crash reasons survive cmd-window close
    error_log_path = os.path.join(OUTPUT_DIR, f"errors_{TODAY_STR}.txt")
    _output_errors: List[str] = []

    def _safe_output(label: str, fn, *args, **kwargs):
        """Run an output step; log errors without crashing the whole run."""
        try:
            fn(*args, **kwargs)
            log.info(f"  ✓ {label}")
        except Exception as _e:
            msg = f"✗ {label} FAILED: {type(_e).__name__}: {_e}"
            log.error(msg)
            import traceback as _tb
            tb_str = _tb.format_exc()
            _output_errors.append(msg + "\n" + tb_str)
            print(f"\n{'='*62}")
            print(f"  OUTPUT ERROR — {label}")
            print(f"  {type(_e).__name__}: {_e}")
            print(f"  Full traceback written to: {error_log_path}")
            print(f"  (Other outputs will still be attempted)")
            print(f"{'='*62}\n")

    # Full CSV
    csv_path = os.path.join(OUTPUT_DIR, f"screener_nse_{TODAY_STR}_full.csv")
    rows = []
    for r in scored:
        d = r["data"]
        tg = targets_map.get(d["ticker"])
        e  = earnings_map.get(d["ticker"])
        dd = r["durability_detail"]
        cf = r["cf_detail"]
        rows.append({
            "ticker": d["ticker"], "name": d["name"],
            "sector": d["sector"], "industry": d["industry"],
            # v8 monthly pick model
            "pick_score": r["pick"]["score"],
            "shortlist_eligible": "YES" if r["pick"]["ok"] else "",
            "gate_fails": "; ".join(r["pick"]["fails"]),
            "fundamentals_approved": "YES" if r["pick"].get("fund_ok") else "",
            "technicals_approved": "YES" if r["pick"].get("tech_ok") else "",
            "entry_signal": r["pick"].get("signal", ""),
            "entry_price": r["pick"].get("entry", ""),
            "stop_loss": r["pick"].get("stop", ""),
            "target_2r": r["pick"].get("target", ""),
            "technical_score": r.get("technical", ""),
            "rsi14": r.get("tech_detail", {}).get("rsi", ""),
            "adx14": r.get("tech_detail", {}).get("adx", ""),
            "macd_bullish": "YES" if r.get("tech_detail", {}).get("macd_bull") else "",
            "updown_volume": r.get("tech_detail", {}).get("updown_vol", ""),
            "dma200_slope_20d_pct": r.get("tech_detail", {}).get("dma200_slope", ""),
            "atr_pct": r.get("tech_detail", {}).get("atr_pct", ""),
            "breakout_55d": "YES" if r.get("tech_detail", {}).get("breakout") else "",
            "momentum_score": r["momentum"],
            "ret_1m": d.get("r1m"), "ret_3m": d.get("r3m"), "ret_6m": d.get("r6m"),
            "ret_12m": d.get("r12m"), "vs_200dma_pct": d.get("vs_dma200"),
            "volatility_ann": d.get("vol_ann"), "delivery_pct": d.get("delivery_pct"),
            "suggested_stop_pct": r["pick"]["stop_pct"],
            "kronos_15d_pct": (r.get("kronos") or {}).get("exp", ""),
            "kronos_prob_up": (r.get("kronos") or {}).get("pu", ""),
            "data_quality": r["data_quality"],
            "sector_relative_val": r["sector_rel"],
            "earnings_consistency": r["earn_consistency"],
            # Conviction engine
            "conviction": r["conviction"],
            "conviction_label": r["conviction_label"],
            "classification": r["classification"],
            "compounder_probability": r["compounder_prob"],
            "compounder_label": r["compounder_detail"].get("label",""),
            "red_flag_severity": r["red_flag_severity"],
            "red_flag_penalty": r["rf_detail"]["penalty"],
            # New engine scores
            "durability_score": r["durability"],
            "cashflow_integrity": r["cashflow_integrity"],
            "valuation_norm": r["valuation_norm"],
            "liquidity_score": r["liquidity_score"],
            "liquidity_tier": r["liquidity_tier"],
            "position_sizing_range": r["position_sizing"]["range_str"],
            "position_sizing_label": r["position_sizing"]["label"],
            # Legacy frameworks
            "buffett": r["buffett"],
            "buffett_bucket": r["bucket"][0],
            "damani": r["damani"],
            "mosl_qglp": r["mosl"],
            "kedia_smile": r["kedia"],
            "dolly_khanna": r["dolly"],
            # Durability detail
            "roce_avg": dd.get("roce_avg"),
            "roce_trend": dd.get("roce_trend"),
            "margin_avg": dd.get("margin_avg"),
            "margin_trend": dd.get("margin_trend"),
            "fcf_positive_years": dd.get("fcf_positive_years"),
            "cfo_pat_ratio": cf.get("cfo_pat_avg"),
            "fcf_margin_avg": cf.get("fcf_margin_avg"),
            "accrual_ratio": cf.get("accrual_ratio_avg"),
            "receivable_anomaly": cf.get("receivable_anomaly"),
            "debt_trend": dd.get("debt_trend"),
            "interest_coverage": d.get("interest_coverage"),
            # Earnings
            "earnings_signal": e["signal"][0] if e else "—",
            "earnings_score": e["signal_score"] if e else "",
            "rev_yoy": e.get("rev_yoy") if e else "",
            "pat_yoy": e.get("ni_yoy") if e else "",
            "accelerating": "YES" if e and e["accelerating"] else "",
            # Price targets
            "bear_target": tg["bear"] if tg else "",
            "base_target": tg["base"] if tg else "",
            "bull_target": tg["bull"] if tg else "",
            "base_upside_pct": tg["base_upside"] if tg else "",
            # Qualitative
            "tags": ", ".join(r["tags"]),
            "tailwinds": ", ".join(tw["theme"] for tw in r["tailwinds"]),
            # ── Quick Win additions ──────────────────────────
            "piotroski_f_score":    r.get("piotroski", ""),
            "piotroski_label":      r.get("piotroski_detail", {}).get("label", ""),
            "rs_rank":              r.get("rs_rank", ""),
            "rs_label":             r.get("rs_label", ""),
            "ev_ebitda":            r.get("ev_data", {}).get("ev_ebitda", ""),
            "ev_ebitda_vs_sector":  r.get("ev_data", {}).get("ev_signal", ""),
            "ev_sector_median":     r.get("ev_data", {}).get("sector_median", ""),
            "pat_cagr_3y":          d.get("eps_growth", ""),   # now self-computed
            "rev_cagr_3y":          d.get("rev_growth", ""),   # now self-computed
            # Raw fundamentals
            "price": d["price"], "mcap_cr": d["mcap_cr"],
            "daily_traded_cr": d.get("daily_traded_cr"),
            "pe": d["pe"], "pb": d["pb"],
            "roe": d["roe"], "de": d["de"],
            "op_margin": d["op_margin"],
            "eps_growth": d["eps_growth"],
            "rev_growth": d["rev_growth"],
            "pct_from_low": d["pct_from_low"],
            "pct_from_high": d["pct_from_high"],
            "div_yield": d["div_yield"],
            "beta": d.get("beta"),
        })
    def _write_csv():
        pd.DataFrame(rows).sort_values("pick_score", ascending=False).to_csv(csv_path, index=False)
        log.info(f"Full CSV ({len(rows)} rows): {csv_path}")
    _safe_output("Full CSV", _write_csv)

    # Machine-readable feed for the unified Quant / India research terminal.
    # Keep the complete scored universe and the same pick_score ordering as the CSV.
    def _write_json():
        import math
        def _clean_json(value):
            if isinstance(value, dict):
                return {str(k): _clean_json(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [_clean_json(v) for v in value]
            if hasattr(value, "item"):
                return _clean_json(value.item())
            if isinstance(value, float) and not math.isfinite(value):
                return None
            return value

        frame = pd.DataFrame(rows)
        records = (frame.sort_values("pick_score", ascending=False, na_position="last")
                   .to_dict(orient="records")) if not frame.empty else []
        payload = {
            "schema_version": 1,
            "run_at": datetime.now().strftime("%Y-%m-%d %H:%M IST"),
            "market_regime": str(MARKET_REGIME),
            "universe_size": int(universe_size),
            "summary": {
                "analysed": int(len(rows)),
                "shortlist_eligible": int(sum(1 for x in rows if x.get("shortlist_eligible") == "YES")),
                "fundamentals_approved": int(sum(1 for x in rows if x.get("fundamentals_approved") == "YES")),
                "technicals_approved": int(sum(1 for x in rows if x.get("technicals_approved") == "YES")),
                "buy_zone": int(sum(1 for x in rows if x.get("entry_signal") == "BUY ZONE")),
                "wait_for_pullback": int(sum(1 for x in rows if x.get("entry_signal") == "WAIT FOR PULLBACK")),
                "high_red_flags": int(sum(1 for x in rows if x.get("red_flag_severity") in ("HIGH", "EXTREME"))),
            },
            "stocks": _clean_json(records),
        }
        path = os.path.join(OUTPUT_DIR, "daily.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, allow_nan=False)
        log.info(f"Machine-readable JSON ({len(rows)} stocks): {path}")
    _safe_output("JSON data export", _write_json)

    # Penny CSV
    penny_csv = os.path.join(OUTPUT_DIR, f"screener_nse_{TODAY_STR}_penny.csv")
    p_rows = []
    for r in penny_scored:
        d = r["data"]
        p_rows.append({
            "ticker": d["ticker"], "name": d["name"],
            "price": d["price"], "mcap_cr": d["mcap_cr"],
            "penny_score": r["penny"],
            "bucket": penny_bucket(r["penny"])[0],
            "tailwinds": ", ".join(tw["theme"] for tw in r["tailwinds"]),
            "rationale": " | ".join(r["penny_reasons"]),
            "roe": d["roe"], "de": d["de"],
            "rev_growth": d["rev_growth"], "pe": d["pe"],
            "conviction": r.get("conviction", ""),
            "conviction_label": r.get("conviction_label", ""),
        })
    def _write_penny_csv():
        pd.DataFrame(p_rows).sort_values("penny_score", ascending=False).to_csv(penny_csv, index=False)
    _safe_output("Penny CSV", _write_penny_csv)

    # HTML — main dashboard
    html_path = os.path.join(OUTPUT_DIR, f"screener_nse_{TODAY_STR}.html")
    def _render_dashboard():
        try:
            from ft_dashboard import render_dashboard
        except ImportError:
            log.warning("ft_dashboard.py not found next to the screener — using the old dashboard")
            render_html(scored, penny_scored, earnings_map, targets_map, failed, html_path, universe_size)
            return
        try:
            holdings = load_holdings_from_excel(SCRIPT_DIR)
        except Exception:
            holdings = []
        lookup = {r["data"]["ticker"]: r for r in scored}
        decisions = []
        for h in holdings:
            dec = _hold_decision(h, lookup, cfg("portfolio.hold_threshold", 45))
            decisions.append({**h, "decision": dec})
        render_dashboard(
            scored=scored, earnings_map=earnings_map, targets_map=targets_map,
            regime=_REGIME_DATA, holdings=decisions, change_log=change_log,
            failed=failed, universe_size=universe_size, out_path=html_path,
            capital=cfg("portfolio.monthly_capital", 200000),
            max_positions=cfg("portfolio.max_positions", 12),
            fund_cache_days=FUND_CACHE_DAYS, kronos_meta=kronos_meta)
    _safe_output("Main HTML dashboard", _render_dashboard)

    # Single always-current file for the browser tab (atomic, so a refresh never
    # catches a half-written page)
    def _publish_single_file():
        import shutil
        stable = os.path.join(OUTPUT_DIR, "final_trader.html")
        tmp = stable + ".tmp"
        shutil.copyfile(html_path, tmp)
        for _i in range(5):
            try:
                os.replace(tmp, stable)
                break
            except PermissionError:
                time.sleep(1)
        else:
            raise PermissionError(f"could not replace {stable}")
    _safe_output("Single-file dashboard (final_trader.html)", _publish_single_file)

    # v8.2 Dual-approval page (fundamentals + technicals)
    approved_path = os.path.join(OUTPUT_DIR, f"approved_{TODAY_STR}.html")
    def _render_approved():
        import shutil
        render_approval_html(scored, earnings_map, approved_path,
                             regime=_REGIME_DATA, universe_size=universe_size)
        shutil.copyfile(approved_path, os.path.join(OUTPUT_DIR, "approved.html"))
    _safe_output("Dual-approval page (approved.html)", _render_approved)

    # PDF (off by default; set output.pdf=true in config)
    pdf_path = os.path.join(OUTPUT_DIR, f"screener_nse_{TODAY_STR}.pdf")
    pdf_ok = False
    def _gen_pdf():
        nonlocal pdf_ok
        pdf_ok = generate_pdf(scored, penny_scored, earnings_map, targets_map, failed, pdf_path)
    if cfg("output.pdf", False):
        _safe_output("PDF report", _gen_pdf)

    # Failure log
    if failed:
        fail_log = os.path.join(OUTPUT_DIR, f"failed_{TODAY_STR}.txt")
        with open(fail_log, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(t.replace(".NS","") for t in failed)))
        log.warning(f"Failed tickers → {fail_log} ({len(failed)} stocks)")

    # Write error log if any output steps failed
    if _output_errors:
        with open(error_log_path, "w", encoding="utf-8") as _ef:
            _ef.write("\n\n".join(_output_errors))
        log.warning(f"Output errors written to: {error_log_path}")

    # Console summary
    elapsed = time.time() - run_start
    print(f"\n{'='*62}")
    print(f"  COMPLETE in {elapsed/60:.1f} minutes")
    print(f"  Stocks analysed : {len(scored):,}")
    print(f"  Inst. Conviction: {sum(1 for r in scored if r['conviction_label']=='Institutional Conviction')}")
    print(f"  Struct. Compound: {sum(1 for r in scored if r['classification']=='Structural Compounder')}")
    print(f"  Red Flag (High+): {sum(1 for r in scored if r['red_flag_severity'] in ('HIGH','EXTREME'))}")
    print(f"{'='*62}")
    print(f"✓ HTML     : {html_path}")
    print(f"✓ Live file: {os.path.join(OUTPUT_DIR, 'final_trader.html')}")
    print(f"✓ Approved : {os.path.join(OUTPUT_DIR, 'approved.html')}")
    print(f"✓ Full CSV : {csv_path}")
    print(f"✓ Penny CSV: {penny_csv}")
    if pdf_ok:
        print(f"✓ PDF      : {pdf_path}")
    print()

    # Open the live dashboard in the default browser (set output.open_in_browser=false to disable)
    if cfg("output.open_in_browser", True) and sys.stdout.isatty():
        try:
            import webbrowser
            live = os.path.join(OUTPUT_DIR, "approved.html")
            if os.path.exists(live):
                webbrowser.open("file://" + os.path.abspath(live))
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════
#  NETLIFY AUTO-DEPLOY  (runs automatically after main())
#  Uploads screener outputs to your Netlify site.
#  No separate deploy_static.py needed.
# ══════════════════════════════════════════════════════════════

# v8: credentials come from environment variables — never from this file.
#   macOS: add to ~/.zshrc, then open a new Terminal window
#     export NETLIFY_SITE_ID="your-site-id"
#     export NETLIFY_TOKEN="nfp_..."
NETLIFY_SITE_ID = os.environ.get("NETLIFY_SITE_ID", "")
NETLIFY_TOKEN   = os.environ.get("NETLIFY_TOKEN", "")

DEPLOY_DIR = os.path.join(SCRIPT_DIR, "_deploy")
DEPLOY_LOG = os.path.join(SCRIPT_DIR, "deploy.log")

def _deploy_log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(DEPLOY_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def _find_latest(pattern: str) -> Optional[str]:
    import glob
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, pattern)),
                   key=os.path.getmtime, reverse=True)
    return files[0] if files else None

def _build_index_html(updated: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aniket · India Institutional Screener</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:#0a0e1a;color:#d4d9e4;font-family:"SF Mono","Monaco","Consolas",monospace;
        display:flex;flex-direction:column;min-height:100vh;justify-content:center;align-items:center;padding:24px}}
  .card{{background:#0e1320;border:1px solid #1f2638;border-top:3px solid #ff8c00;
         padding:40px 48px;max-width:560px;width:100%;text-align:center}}
  h1{{color:#ff8c00;font-size:22px;letter-spacing:2px;margin-bottom:8px}}
  .sub{{color:#7a8499;font-size:11px;margin-bottom:32px}}
  .btn{{display:block;background:transparent;border:1px solid #ff8c00;color:#ff8c00;
        padding:14px 24px;font-size:12px;letter-spacing:1px;text-decoration:none;
        margin-bottom:14px;transition:all 0.15s}}
  .btn:hover{{background:#ff8c00;color:#0a0e1a}}
  .btn.secondary{{border-color:#0891b2;color:#0891b2}}
  .btn.secondary:hover{{background:#0891b2;color:#fff}}
  .updated{{color:#4a5168;font-size:9px;letter-spacing:1px;margin-top:24px}}
  .badge{{display:inline-block;background:#16a34a;color:#fff;
          font-size:8px;padding:2px 8px;margin-left:8px;letter-spacing:1px}}
</style>
</head>
<body>
<div class="card">
  <h1>◆ INDIA INSTITUTIONAL SCREENER</h1>
  <div class="sub">NSE + BSE · Institutional-grade · Auto-updated daily</div>
  <a class="btn" href="screener.html">📊 MARKET SCREENER <span class="badge">LIVE</span></a>
  <div class="updated">Last updated: {updated}</div>
  <div class="updated" style="margin-top:6px">prepared by aniket</div>
</div>
</body>
</html>"""

def deploy_to_netlify() -> bool:
    """
    Automatically called after main() completes.
    Copies output files to _deploy/, then uploads to Netlify.
    """
    import hashlib, shutil, glob

    _deploy_log("=" * 50)
    _deploy_log("AUTO-DEPLOY TO NETLIFY — starting…")

    # ── Validate credentials ──────────────────────────────────
    if not NETLIFY_SITE_ID or not NETLIFY_TOKEN:
        _deploy_log("⚠ NETLIFY_SITE_ID or NETLIFY_TOKEN not set — skipping deploy.")
        return False

    # ── Prepare _deploy/ folder ───────────────────────────────
    if os.path.exists(DEPLOY_DIR):
        shutil.rmtree(DEPLOY_DIR)
    os.makedirs(DEPLOY_DIR)

    screener_src = _find_latest("screener_nse_*.html")
    if not screener_src:
        _deploy_log("⚠ No screener HTML found in screener_output/ — skipping deploy.")
        return False

    shutil.copy2(screener_src, os.path.join(DEPLOY_DIR, "screener.html"))
    _deploy_log(f"  Screener: {os.path.basename(screener_src)} → screener.html")

    csv_src = _find_latest("screener_nse_*_full.csv")
    if csv_src:
        shutil.copy2(csv_src, os.path.join(DEPLOY_DIR, "data.csv"))
        _deploy_log(f"  CSV: {os.path.basename(csv_src)} → data.csv")

    updated = datetime.now().strftime("%A, %d %B %Y at %H:%M IST")
    index_path = os.path.join(DEPLOY_DIR, "index.html")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(_build_index_html(updated))
    _deploy_log("  Generated index.html (landing page)")

    # ── Build file hash map for Netlify API ───────────────────
    _deploy_log("Computing file hashes…")
    file_map = {}
    for root, _, filenames in os.walk(DEPLOY_DIR):
        for fname in filenames:
            fp = os.path.join(root, fname)
            rel = "/" + os.path.relpath(fp, DEPLOY_DIR).replace("\\", "/")
            with open(fp, "rb") as f:
                sha = hashlib.sha1(f.read()).hexdigest()
            file_map[rel] = sha

    headers = {
        "Authorization": f"Bearer {NETLIFY_TOKEN}",
        "Content-Type":  "application/json",
    }

    # ── Step 1: Create deploy ─────────────────────────────────
    _deploy_log(f"Creating Netlify deploy for site {NETLIFY_SITE_ID[:8]}…")
    try:
        resp = requests.post(
            f"https://api.netlify.com/api/v1/sites/{NETLIFY_SITE_ID}/deploys",
            headers=headers,
            json={"files": file_map},
            timeout=30,
        )
    except Exception as e:
        _deploy_log(f"✗ Network error creating deploy: {e}")
        return False

    if not resp.ok:
        _deploy_log(f"✗ Deploy creation failed: {resp.status_code} {resp.text[:200]}")
        return False

    deploy_data = resp.json()
    deploy_id   = deploy_data["id"]
    required    = deploy_data.get("required", [])
    _deploy_log(f"  Deploy ID: {deploy_id} | Files to upload: {len(required)}")

    # ── Step 2: Upload required files ────────────────────────
    upload_headers = {
        "Authorization": f"Bearer {NETLIFY_TOKEN}",
        "Content-Type":  "application/octet-stream",
    }
    for sha in required:
        path = next((p for p, s in file_map.items() if s == sha), None)
        if not path:
            continue
        local = os.path.join(DEPLOY_DIR, path.lstrip("/"))
        size_kb = os.path.getsize(local) // 1024
        _deploy_log(f"  Uploading {path} ({size_kb}KB)…")
        try:
            with open(local, "rb") as f:
                up = requests.put(
                    f"https://api.netlify.com/api/v1/deploys/{deploy_id}/files{path}",
                    headers=upload_headers,
                    data=f,
                    timeout=120,
                )
            if not up.ok:
                _deploy_log(f"  ⚠ Upload failed for {path}: {up.status_code}")
        except Exception as e:
            _deploy_log(f"  ⚠ Upload error for {path}: {e}")

    # ── Step 3: Poll until live ───────────────────────────────
    _deploy_log("Waiting for Netlify to process deploy…")
    for _ in range(12):
        time.sleep(5)
        try:
            state_resp = requests.get(
                f"https://api.netlify.com/api/v1/deploys/{deploy_id}",
                headers=headers, timeout=15
            )
            state = state_resp.json()
        except Exception:
            continue
        s = state.get("state", "unknown")
        _deploy_log(f"  Deploy state: {s}")
        if s in ("ready", "current"):
            site_url = state.get("deploy_ssl_url") or state.get("deploy_url", "")
            _deploy_log(f"\n✓ DEPLOYED SUCCESSFULLY")
            _deploy_log(f"  Live:      {site_url}")
            _deploy_log(f"  Screener:  {site_url}/screener.html")
            return True
        if s in ("error", "failed"):
            _deploy_log(f"✗ Deploy failed: {state.get('error_message','')}")
            return False

    _deploy_log("⚠ Deploy taking longer than expected — check Netlify dashboard.")
    return True


# ══════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n✗ Interrupted by user (Ctrl+C). Cache preserved.")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ FATAL ERROR: {type(e).__name__}: {e}")
        traceback.print_exc()
        # Write crash to file so it's readable if the Terminal window closes
        crash_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "screener_crash.log")
        import traceback as _tb
        with open(crash_path, "w", encoding="utf-8") as _cf:
            _cf.write(f"CRASH: {type(e).__name__}: {e}\n\n")
            _cf.write(_tb.format_exc())
        print(f"\n  Crash log saved to: {crash_path}")
        if sys.stdin.isatty():          # don't block when run from cron/launchd
            print("  Press ENTER to close...")
            try: input()
            except Exception: pass
        sys.exit(1)

    # Deployment is handled by GitHub Actions / GitHub Pages.
    # Keep the legacy Netlify helper for local backwards compatibility,
    # but never invoke it automatically after a screener run.
    print("\n✓ Screener run complete. Publishing is handled by the configured host.")
