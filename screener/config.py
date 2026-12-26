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
MIN_CFO_PAT = _f("MIN_CFO_PAT", 0.7)    # trailing operating cash flow / net profit; profits must turn into cash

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

# Phase 6: Telegram sends only the four verdict alerts (screener/verdict_alerts.py). Set LEGACY_ALERTS=1 to bring
# back the old daily summary / warnings / signal alerts. Ledger-integrity failures are always sent.
LEGACY_ALERTS = os.getenv("LEGACY_ALERTS", "0") == "1"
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
MIN_RR = _f("MIN_RR", 0.0)                       # no fixed target any more, so no reward/risk floor by default
SETUPS = os.getenv("SETUPS", "both")             # breakout | pullback | both
PULLBACK_MIN_SCORE = _f("PULLBACK_MIN_SCORE", 65)  # pullbacks score lower on volume/breakout factors by design
TARGET_R = _f("TARGET_R", 2.0)                   # first objective shown on the site (2R); NOT an exit
PARTIAL_PCT = _f("PARTIAL_PCT", 0.0)             # 0 = let winners run (no profit booking at the objective)
BREAKEVEN_R = _f("BREAKEVEN_R", 1.0)             # stop to entry once the close is +1R
TRAIL_START_R = _f("TRAIL_START_R", 1.5)         # start trailing once the close is +1.5R
TRAIL_ATR = _f("TRAIL_ATR", 3.0)                 # trail = highest close - 3 ATR (chandelier)
STALE_SESSIONS = int(_f("STALE_SESSIONS", 20))   # exit if still below +1R after 20 sessions (no follow-through)
MAX_HOLD = int(_f("MAX_HOLD", 120))              # hard cap, ~6 months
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
# ---- Core (Buffett) book: hold quality for as long as the quality lasts ----
CORE_CAPITAL = _f("CORE_CAPITAL", 1000000)       # notional
CORE_POSITIONS = int(_f("CORE_POSITIONS", 10))   # equal weight, 10% each
CORE_FAIL_SESSIONS = int(_f("CORE_FAIL_SESSIONS", 3))  # quality must fail on 3 consecutive sessions before exit (data noise guard)
CORE_MAX_DD = _f("CORE_MAX_DD", 0.30)            # safety net: exit if 30% below the highest close since entry (0 = off)
# ---- Monthly momentum rotation ----
ROT_CAPITAL = _f("ROT_CAPITAL", 500000)          # the fixed kitty: Rs 5 lakh, no top-ups, gains reinvested
ROT_N = int(_f("ROT_N", 20))                     # stocks held, equal weight
ROT_BUFFER = _f("ROT_BUFFER", 2.0)               # keep a holding while it ranks inside 2 x N (cuts churn)
ROT_BEAR_INVEST = _f("ROT_BEAR_INVEST", 0.5)     # invest 50% when Nifty 50 is below its 200-day average
ROT_CASH_RATE = _f("ROT_CASH_RATE", 0.065)       # idle cash earns a liquid-fund rate
ROT_APPLY_TAX = os.getenv("ROT_APPLY_TAX", "1") == "1"
TAX_STCG = _f("TAX_STCG", 0.20)                  # listed equity, held <= 12 months (rates as of the July 2024 budget)
TAX_LTCG = _f("TAX_LTCG", 0.125)                 # held > 12 months
TAX_LTCG_EXEMPT = _f("TAX_LTCG_EXEMPT", 125000)  # yearly LTCG exemption
# Audit fixes that would change future book decisions: OFF until approved (see AUDIT.md "Gated fixes")
_on = lambda k: os.getenv(k, "0") == "1"  # noqa: E731
ROT_DQ_GATE = _on("ROT_DQ_GATE")                  # A-02 rotation never newly buys a stock whose data failed checks
ROT_STRICT_FILLS = _on("ROT_STRICT_FILLS")        # A-05 no sell at an unavailable price; retry next open
TAX_CARRY_FORWARD = _on("TAX_CARRY_FORWARD")      # A-08 capital losses carried forward 8 years
LT_STRIKE_ON_NEW_DATA = _on("LT_STRIKE_ON_NEW_DATA")  # B-01 a thesis strike needs fresh fundamentals
LT_PROMOTER_NEUTRAL = _on("LT_PROMOTER_NEUTRAL")  # B-03 missing promoter holding scores neutral, not zero
ROT_INDEX_CALENDAR = _on("ROT_INDEX_CALENDAR")    # D-03 lookbacks on the exchange calendar
MARK_FFILL_DAYS = int(_f("MARK_FFILL_DAYS", 5))   # A-04 value a holding at its last close up to N sessions old
# Off-the-shelf benchmark: Nifty200 Momentum 30. Tried in order; the first with data is used (ETFs have shorter history).
# Every entry must track that index: MOMENTUM50.NS was removed because it tracks Nifty500 Momentum 50.
# The live rotation book keeps the source it started with (rotation.bench_tickers), as each has its own price level.
MOM30_TICKERS = [t.strip() for t in os.getenv("MOM30_TICKERS", "NIFTY200MOMENTM30.NS,^NIFTY200MOMENTM30,MOM30IETF.NS,MOMENTUM.NS").split(",") if t.strip()]
# The site runs ONE strategy: the Rs 5 lakh monthly rotation. The older 10-lakh swing and core paper books are off.
SWING_BOOK = os.getenv("SWING_BOOK", "0") == "1"
CORE_BOOK = os.getenv("CORE_BOOK", "0") == "1"
# Rs 5 lakh long-term book: great businesses bought cheap, held for years (see screener/longterm.py)
LT_CAPITAL = _f("LT_CAPITAL", 500000)
LT_N = int(_f("LT_N", 10))                         # 10 slots of Rs 50,000; winners are never trimmed
LT_MIN_ROE = _f("LT_MIN_ROE", 0.18)
LT_MIN_ROE_FIN = _f("LT_MIN_ROE_FIN", 0.14)        # banks / NBFCs
LT_MAX_DE = _f("LT_MAX_DE", 50)                    # Yahoo % units: 50 = 0.5x
LT_MIN_MCAP = _f("LT_MIN_MCAP", 1.5e10)            # Rs 1,500 cr: small enough to still multiply
LT_MAX_PE = _f("LT_MAX_PE", 45)
LT_FAIL_SESSIONS = int(_f("LT_FAIL_SESSIONS", 3))
LT_STOP = _f("LT_STOP", 0.40)
# Universe: "all" = every NSE EQ-series stock (about 2,000+), "nifty500" = the index only
UNIVERSE = os.getenv("UNIVERSE", "all")
FUND_MAX_PER_RUN = int(_f("FUND_MAX_PER_RUN", 900))   # Yahoo fundamentals fetched per run; the rest fill on later runs
HIST_NEWS_DAYS = int(_f("HIST_NEWS_DAYS", 4))       # non-priority stocks get fresh headlines every N days
HIST_FIN_PER_RUN = int(_f("HIST_FIN_PER_RUN", 700))  # yearly financials fetched per history run (oldest first)
