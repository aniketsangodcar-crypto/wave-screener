"""All tunable settings in one place. Override any of these with environment variables."""
import os


def _f(name, default):
    return float(os.getenv(name, default))


# ---- Money ----
CAPITAL = _f("CAPITAL", 750000)          # total capital in INR
CORE_PCT = _f("CORE_PCT", 0.50)          # Buffett-style long-term holds
MOM_PCT = _f("MOM_PCT", 0.35)            # momentum "waves"
CASH_PCT = _f("CASH_PCT", 0.15)          # dry powder
CORE_SLOTS = int(_f("CORE_SLOTS", 3))
MOM_SLOTS = int(_f("MOM_SLOTS", 4))
RISK_PCT = _f("RISK_PCT", 0.01)          # max loss per momentum trade (1% = Rs 7,500)
MAX_STOP = _f("MAX_STOP", 0.10)          # never accept a stop wider than 10%

# ---- Buffett gate (must pass to be buyable at all) ----
MIN_ROE = _f("MIN_ROE", 0.15)
MAX_DE = _f("MAX_DE", 100)               # Yahoo reports debt/equity in %, so 100 = 1.0x
MIN_MCAP = _f("MIN_MCAP", 2e10)          # Rs 2,000 cr
MIN_REV_GROWTH = _f("MIN_REV_GROWTH", 0.08)

# ---- Core (stricter quality) ----
CORE_MIN_ROE = _f("CORE_MIN_ROE", 0.20)
CORE_MAX_DE = _f("CORE_MAX_DE", 50)

# ---- Momentum ----
MIN_RS = _f("MIN_RS", 80)                # relative-strength rating 1-99
EXTENDED_PCT = _f("EXTENDED_PCT", 0.25)  # >25% above 50DMA = too late, don't chase
BREAKOUT_VOL = _f("BREAKOUT_VOL", 1.5)   # breakout volume vs 50-day average

# ---- Data / AI ----
FUND_CACHE_DAYS = int(_f("FUND_CACHE_DAYS", 7))
NEWS_TOP_N = int(_f("NEWS_TOP_N", 15))   # how many shortlisted stocks get news + AI review
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "")  # blank = try the defaults in ai.py
PUBLISH_HOLDINGS = os.getenv("PUBLISH_HOLDINGS", "false").lower() == "true"

DATA_DIR = os.getenv("DATA_DIR", "data")
DOCS_DIR = os.getenv("DOCS_DIR", "docs")
INDEX_TICKER = "^NSEI"

# ---- Momentum engine v2 (scoring, regime, risk). All overridable by env vars. ----
MIN_PRICE = _f("MIN_PRICE", 50)                  # skip penny stocks
MIN_TURNOVER_CR = _f("MIN_TURNOVER_CR", 10)      # median 20-day traded value, Rs crore
SCORE_STRONG = _f("SCORE_STRONG", 85)
SCORE_BUY = _f("SCORE_BUY", 75)
SCORE_WATCH = _f("SCORE_WATCH", 60)
MAX_SIGNALS = int(_f("MAX_SIGNALS", 3))          # quality over quantity: top N BUYs per day
TARGET_PCT = _f("TARGET_PCT", 0.035)             # 3-4% target band; 3.5% default
STOP_ATR_MIN = _f("STOP_ATR_MIN", 1.5)           # initial stop 1.5-2 ATR below entry, at support if it sits there
STOP_ATR_MAX = _f("STOP_ATR_MAX", 2.0)
MIN_STOP_PCT = _f("MIN_STOP_PCT", 0.015)
MAX_STOP_PCT = _f("MAX_STOP_PCT", 0.06)
MIN_RR = _f("MIN_RR", 1.0)                       # reward/risk floor (brief: 1.5 "where practical"; backtest compares)
PARTIAL_PCT = _f("PARTIAL_PCT", 0.5)             # book half at target, trail the rest
TRAIL_ATR = _f("TRAIL_ATR", 1.5)
BREAKEVEN_AT = _f("BREAKEVEN_AT", 0.02)          # move stop to entry once +2%
MAX_HOLD = int(_f("MAX_HOLD", 15))               # time exit after 15 sessions
MAX_GAP_UP = _f("MAX_GAP_UP", 0.02)              # skip entry if next open > signal close + 2%
COOLDOWN = int(_f("COOLDOWN", 5))                # sessions before re-entering a stock after exit
PORT_RISK = _f("PORT_RISK", 0.01)                # 1% of equity at risk per trade
MAX_EXPOSURE = _f("MAX_EXPOSURE", 0.70)
MAX_POSITIONS = int(_f("MAX_POSITIONS", 8))
MAX_POS_PCT = _f("MAX_POS_PCT", 0.15)            # no single position above 15% of equity
SLIPPAGE = _f("SLIPPAGE", 0.001)                 # 0.1% per side
PAPER_CAPITAL = _f("PAPER_CAPITAL", 1000000)     # notional paper/backtest equity
STALE_DAYS = int(_f("STALE_DAYS", 3))            # last candle older than this many sessions = stale
NIFTY500_TICKER = os.getenv("NIFTY500_TICKER", "^CRSLDX")
BROKERAGE_PCT = _f("BROKERAGE_PCT", 0.0003)      # per order, capped at BROKERAGE_CAP (set 0 for zero-brokerage delivery)
BROKERAGE_CAP = _f("BROKERAGE_CAP", 20)
DP_CHARGE = _f("DP_CHARGE", 15.93)               # per scrip per sell day (incl. GST)
