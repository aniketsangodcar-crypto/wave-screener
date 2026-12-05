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
