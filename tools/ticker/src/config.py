"""Central settings. Secrets come from GitHub Actions secrets (env vars)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST = ROOT / "watchlist.json"
STATE = ROOT / "state.json"
DOCS_DATA = ROOT / "docs" / "data"
STOCK_DIR = DOCS_DATA / "stocks"

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-flash-latest"
PAGES_URL = os.getenv("PAGES_URL", "")  # e.g. https://<user>.github.io/ticker-analyst

# Cost-of-capital assumptions for India (edit if rates change)
RISK_FREE = 0.068        # 10y G-Sec approx
EQUITY_RISK_PREMIUM = 0.065
TAX_RATE = 0.25
TERMINAL_GROWTH = 0.05   # nominal long-run India GDP-ish, conservative

# Swing / breakout settings
DARVAS_LOOKBACK = 20     # days a high must hold to form box top
ATR_PERIOD = 14
SWING_RR = 2.0           # target = entry + 2 x risk

# What each industry measures "cost per unit" in. Gemini uses this as a hint.
INDUSTRY_UNIT_METRICS = {
    "cement": "cost per tonne (₹/t), EBITDA per tonne",
    "steel": "cost per tonne, EBITDA per tonne",
    "auto": "cost per vehicle, EBITDA per vehicle, volumes",
    "bank": "cost of funds %, cost-to-income %, credit cost %",
    "nbfc": "cost of funds %, opex-to-AUM %, credit cost %",
    "insurance": "combined ratio %, expense ratio %",
    "it services": "revenue & cost per employee, utilisation %",
    "airline": "CASK (cost per available seat-km), RASK",
    "power": "cost per unit generated (₹/kWh), PLF %",
    "telecom": "ARPU, cost per subscriber",
    "fmcg": "gross margin %, ad spend % of sales",
    "pharma": "R&D % of sales, gross margin %",
    "hospital": "ARPOB, cost per occupied bed, occupancy %",
    "hotel": "ARR, RevPAR, cost per occupied room",
    "chemicals": "gross margin %, EBITDA per kg where disclosed",
    "retail": "revenue & cost per sq ft",
    "oil gas": "GRM $/bbl, cost per barrel",
    "real estate": "construction cost per sq ft, realisation per sq ft",
    "logistics": "cost per tonne-km / per shipment",
}
