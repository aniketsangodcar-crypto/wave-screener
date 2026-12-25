# Wave Desk: every stock tool in one place

One repo, one website, one data pull. Research and paper money only: nothing here places orders.

**[Open Wave Desk](https://aniketsangodcar-crypto.github.io/wave-screener/)**

One page: a list of every NSE stock, and for each one a verdict, five checks, price chart, trade levels, up to 12 years of accounts,
key numbers, warnings and news. The paper portfolios are on the second tab.

| Check | Comes from |
|---|---|
| Trend and the overall verdict | `screener/`, `core/` |
| Breakout | `tools/darvas/` |
| Quality | `tools/daily/` |
| Value | `tools/value/` |
| Early growth | `tools/radar/` |

`tools/ticker/` and `tools/ai/` are switched off; their code is kept.
`hub/build.py` turns all their results into `docs/db/`, the only data the page reads.

## How it runs

One run each trading day after the close (19:07 IST). Every portfolio decides on closing prices and trades at the next open,
so more runs would only add noise. Two later wake-ups do nothing unless that run was missed or something failed.

| What | How often |
|---|---|
| Prices, verdicts, quality and breakout checks, portfolios, charts, news | Every trading day after the close |
| Company accounts and the value check | Wednesday, Saturday, Sunday (each company about once a week) |
| Early growth check | 2nd and 17th of the month |

Each run pulls the data once (`hub/pull.py`), runs what is due (`TOOLS` in `hub/desk.py`), rebuilds the page's data and sends one
Telegram message with what changed (`hub/digest.py`). Quiet days send nothing. To run something now: Actions > Desk > Run workflow.

`hub/feed.py` is the shared store. It sits in front of yfinance and requests, so the tools' own code and rules did not
change: the first tool to need a price, a company page or an NSE file fetches it and the rest reuse it.

Tests: `bash hub/test_all.sh`

## Secrets (Settings > Secrets and variables > Actions)

`GEMINI_API_KEY`, `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`. Optional: `PORTFOLIO_CSV`,
`PRIVATE_PASSWORD`, `SMTP_*` and `EMAIL_TO` for the private portfolio email; `GOOGLE_CREDENTIALS` and `GSHEET_ID` for
the Value sheet.

Fixed rules: `tools/radar/rules/` and `tools/radar/scripts/radar_v2.py` are locked for the Radar paper tests. Changing
them restarts the test.

---

# Wave Screener

Runs in the cloud on GitHub Actions for free. It scans the Nifty 500 three times every trading day, then:

1. **Buffett gate**: a stock must have ROE ≥ 15%, D/E ≤ 1x, growth in profit or revenue, and market cap ≥ ₹2,000 cr.
2. **Trend timing**: the stock must be in an uptrend (price > 50 > 150 > 200 DMA, with the 200 DMA rising). RS rating must be ≥ 80, and a breakout on 1.5x volume triggers a BUY.
3. **AI veto (Gemini free tier)**: Gemini reads the news and the numbers. A red flag blocks the buy. The AI can never promote a stock on its own.
4. **Sizing**: ₹7.5L split as 50% core, 35% waves and 15% cash. Each wave trade risks at most 1% (₹7,500), with a stop no wider than 10%.
5. **Your holdings**: each one gets HOLD, REVIEW or EXIT, plus a note when it is close to qualifying for LTCG.

Output: a dashboard on GitHub Pages and alerts on Telegram.

## Schedule (IST, Mon–Fri)
- 09:30, 12:30 and 15:45 (15:45 is the main run, after the close)
- Sunday 08:30: fundamentals refresh

GitHub can start scheduled runs 5–30 minutes late.

## Setup (about 15 minutes)

1. **Create a repo.** Make a new **public** repo on GitHub (free Pages needs a public repo) and upload all these files, including the `.github` folder.
2. **Turn on Pages.** Go to Settings → Pages → Source: *Deploy from branch* → `main` / `docs`.
3. **Add secrets.** Go to Settings → Secrets and variables → Actions → *New repository secret*:

   | Secret | What |
   |---|---|
   | `GEMINI_API_KEY` | Free key from aistudio.google.com → Get API key |
   | `PORTFOLIO_CSV` | Your holdings in the format of `portfolio.example.csv` (paste the whole text). It stays private. |
   | `TELEGRAM_TOKEN` | Optional. Message @BotFather → /newbot |
   | `TELEGRAM_CHAT_ID` | Optional. Message your bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `chat.id` |

4. **Do the first run.** Go to Actions → Wave Screener → *Run workflow* and tick **Refresh fundamentals**. The first run takes about 10–15 minutes because it fetches fundamentals for 500 stocks; later runs take about 3 minutes.
5. **Open the dashboard** at `https://<your-username>.github.io/<repo-name>/`

## Privacy
The repo and dashboard are public. **Your holdings are not published.** They live in a secret and only go to your Telegram. To show them on the page as well, add a repository *variable* `PUBLISH_HOLDINGS=true`. Only do this if you're fine with the page being public.

## Tuning
Every threshold is in `screener/config.py`. To change capital, add a repository variable `CAPITAL`.

## Test locally
```
pip install -r requirements.txt
python -m tests.test_offline   # fake data, checks the logic end to end
python run.py                  # real run (needs internet)
```

## Limits
- All data is free. Yahoo doesn't give ROCE or promoter pledge, so the gate uses ROE + D/E, and the AI watches the news for pledge or selling.
- Yahoo sometimes rate-limits. Each fetch retries, and fundamentals are cached for 7 days.
- This is a rules-based screen, not investment advice.
