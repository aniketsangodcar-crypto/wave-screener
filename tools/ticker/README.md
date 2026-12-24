# Ticker Analyst (NSE)

A white, clean GitHub Pages watchlist. Every stock gets grilled with 10 skeptical-investor questions, then watched 4× a day. Everything is pushed to Telegram.

**What it does**
- **10 questions** with hard numbers (Pass/Fail is computed from the data; plain-English text from Gemini). Anything it can't check is tagged `UNVERIFIED`.
- **Cost per unit**: the yardstick each industry uses (₹/tonne for cement, CASK for airlines, cost of funds for banks…), one line per segment. Also "of every ₹100 of sales": raw material, staff, interest, tax, profit.
- **Simply Wall St–style** snowflake (Value / Future / Past / Health / Dividend), DCF fair-value range, P/E vs its own history, peers table.
- **Darvas box + breakout zones + swing plan** (entry, stop, 2R target). Telegram alerts on breakout, breakdown, near-trigger, setup ready.
- **New investor reports**: NSE filings are checked 4× a day; presentations, results and transcripts get a Gemini debrief sent to Telegram.
- **Red flags**: auditor/CFO resignations, pledges, insider selling, regulatory action, weak cash conversion, high leverage. Missing sources are marked unverified.
- **Portal stock intake**: enter an NSE symbol on the portal; a GitHub issue securely queues background analysis, and the stock appears when processing completes.
- **AI layer**: Gemini only, with automatic fallback across available Gemini Flash models when the selected model is busy or unavailable. Python remains the source of truth for metrics and scores.
- **Results-date alert** 2 days before the board meeting. **News** with a one-line impact note.

## Setup (about 10 minutes)
1. Create a new **public** GitHub repo (GitHub Pages is free on public repos) and upload these files.
2. **Settings → Secrets and variables → Actions**
   - Secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GEMINI_API_KEY` (Google AI Studio)
   - Variable: `PAGES_URL` = `https://<your-username>.github.io/<repo-name>`
3. **Settings → Pages** → Deploy from branch → `main` / `/docs`.
4. **Settings → Actions → General** → Workflow permissions → *Read and write*.
5. Send `/start` to your bot, then `/add ULTRACEMCO` (or `/add ULTRACEMCO SHREECEM AMBUJACEM DALBHARAT` to choose peers). The bot checks commands every ~15 min (or run the *Telegram commands* workflow by hand).

Telegram bot: use a **new** bot from @BotFather, so this doesn't clash with your other scanners (only one program can read a bot's commands).

## Schedules (IST, Mon–Fri)
| Workflow | When | Does |
|---|---|---|
| Intraday scan | 09:45, 11:30, 13:30, 15:10 | box/breakout alerts, news, new filings + debriefs, red flags, results dates |
| Daily deep analysis | 19:10 | refreshes all 10 answers, DCF, peers, page |
| Telegram commands | every 15 min | `/add` `/remove` `/list` `/refresh` `/help` |

## Limits to know
- Yahoo gives ~4 years of annual statements, so "5-year" growth is flagged when only 4 exist.
- NSE sometimes blocks GitHub's servers. When that happens the run says so and filings/pledge/insider data are marked unverified for that run.
- Banks/NBFCs: ROIC and cost-per-₹100 don't fit; the AI uses cost of funds / credit cost instead.
- Not investment advice.

## Local run
```
pip install -r requirements.txt
python -m pytest -q          # offline tests
python -m src.run one TCS    # analyse one stock, writes docs/data/stocks/TCS.json
python -m http.server -d docs
```
