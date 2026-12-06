# Momentum engine v2

What changed in Wave Screener 2.0, and how each part works. All parameters live in `screener/config.py`
and can be overridden with environment variables (or repository variables in the workflow).

## Flow

1. **Data** (`data.py`, `quality.py`): Nifty 500 from NSE, prices from Yahoo. During market hours the
   still-forming candle is dropped, so signals only use finished daily bars. Each stock gets a status:
   `ok`, `stale` (no candle for the latest session), `incomplete` (gaps, zero-volume days, short history)
   or `suspect` (a >35% one-day move, possibly an unadjusted corporate action). Only `ok` stocks can
   produce a BUY. The universe source (live, cached or fallback) and failed price chunks are shown on the site.
2. **Indicators** (`indicators.py`): EMA 9/20/50, SMA 50/100/150/200, RSI 14 and ADX 14 (Wilder),
   MACD 12/26/9, ATR 14, volume vs the prior 20 sessions, 20/55-day prior highs, distance from the
   52-week high, and weighted 12-month strength. Each value on date d uses bars up to d only.
3. **Score** (`scoring.py`): 0-100 = momentum 25 + relative strength 20 (vs the universe, Nifty 50 and
   Nifty 500) + volume 15 + trend 15 (alignment and ADX) + RSI/MACD 10 + breakout quality 10 +
   fundamentals 5. Bands: 85+ strong buy, 75+ buy, 60+ watch. Filters: price ≥ ₹50, median turnover
   ≥ ₹10 Cr/day, market cap ≥ ₹2,000 Cr.
4. **Triggers** (`scoring.py`, `strategy.py`), fluid: a stock qualifies on whichever setup its chart shows.
   *Breakout*: score ≥ 75, 20-day breakout today, close above the 50-day SMA, ≤ 8% above the 20-day EMA.
   *Pullback*: score ≥ 65, intact uptrend (20 EMA > 50 EMA > 200 SMA, 200 SMA rising), price dipped to the
   20-day EMA in the last 3 days and held it, RSI 40-65, and today closed above yesterday's high.
   `SETUPS` = breakout | pullback | both. Only the top `MAX_SIGNALS` (3) are taken.
5. **Regime** (`regime.py`): 5 states from Nifty 50 and Nifty 500 trend points plus breadth (% above
   50 DMA), computed as of each date. Sideways needs 1.5x volume and trades 75% size; bearish needs a
   score of 85+ at half size and half the slots; strong bearish allows no new longs.
6. **Risk** (`risk.py`): stop 1.5-2 ATR below entry (at the swing low for pullbacks, 10-day low for
   breakouts, when it sits in that band), kept between 1.5% and 6%. No fixed target: the 2R objective is shown
   for reference only. Size = 1% of equity ÷ (entry − stop), capped at 15% of equity per position,
   70% total exposure and 8 positions. No averaging down: one position per stock, 5-session cool-down.
7. **Execution** (`execution.py`, `costs.py`): fill at the next open + 0.1% slippage, skipped if the open
   is more than 2% above the signal close or below the stop. Let winners run. Each bar: gap below stop →
   exit at the open; low touches stop → exit at the stop; close ≥ +1R → stop to break-even; from +1.5R →
   trail at the highest close − 3 ATR; still below +1R after 20 sessions → exit (no follow-through);
   hard cap 120 sessions. Costs: STT 0.1% each side, NSE fees, SEBI fee, stamp duty, GST, DP charge, brokerage.
8. **AI** (`ai.py`): Gemini can veto on red-flag news (as before) and writes a research note for each BUY
   from the computed numbers only. It cannot create or upgrade a signal.
9. **Momentum paper book** (`book.py`, `data/book.json`): the same execution engine, run on each completed
   candle exactly once, so re-running the job never double-counts. The old ₹10K close-fill book was removed.
9b. **Core quality book** (`corebook.py`, `data/core_book.json`): Buffett-gate stocks above a rising
   200-day average, 10 equal-weight slots, bought at the next open and held with no target or time limit.
   Sold only when quality fails on 3 consecutive sessions, or by a safety net 30% below the peak close
   (`CORE_MAX_DD`, 0 disables). Tracked forward only: free data has no point-in-time fundamentals to backtest.
10. **Signal log** (`data/signals/YYYY-MM-DD.json`): every session's signals, watchlist, regime, data checks
    and parameters, so any day can be audited later.

## Backtest

`python -m backtest.run_backtest` (or GitHub Actions → Backtest → Run workflow; it also runs every
Sunday). It uses the same scoring, regime, risk and execution code as the live run. Output:
`docs/backtest.json`, shown on the Backtest tab with all 13 metrics, monthly returns, results by regime,
bull/sideways/bear and year, a parameter grid, and walk-forward out-of-sample results (each year traded with
parameters chosen only on the two years before it).

Known limits: the universe is today's Nifty 500 (survivorship bias); the fundamental factor is neutral in
the backtest (no free point-in-time data); daily bars can't show the order of stop and target within a day,
so the stop is assumed first; dividends are not added.

## Tests

`python -m tests.test_engine` covers indicators, costs, sizing, execution rules, no look-ahead and paper
book idempotency. `python -m tests.test_offline` runs the whole pipeline on synthetic data. Both run in CI
before every scan and backtest.

## Momentum rotation (monthly, fully invested)

`screener/rotation.py`, live book `data/rotation_book.json`, backtest `python -m backtest.rotation_bt` →
`docs/rotation.json` (runs in the weekly Backtest workflow, ~10 years of data).

- Score: 6- and 12-month returns, each divided by 1-year volatility, z-scored and averaged (NSE momentum-index style).
  Eligible: price ≥ ₹50, median turnover ≥ ₹10 Cr/day, above the 200-day average, 12 months of history.
- Hold the top `ROT_N` (20), equal weight. A holding is kept while it ranks inside `ROT_BUFFER` × N (40) to cut churn.
- Rebalance: signal at the close of the first trading day of each month, executed at the next open.
- Regime: if the Nifty 50 is below its 200-day average on the signal day, invest `ROT_BEAR_INVEST` (50%).
- Idle cash earns `ROT_CASH_RATE` (6.5%). Costs and slippage as above. Capital-gains tax (20% short-term,
  12.5% long-term above ₹1.25 lakh; July 2024 rates, configurable) is deducted each April in the backtest.
- The backtest reports after-tax and pre-tax returns against the Nifty 50, year by year, both halves of the period,
  and 9 parameter variants, so a result that only works for one setting is visible.
- Live book is a fixed ₹5 lakh kitty (`ROT_CAPITAL`): no top-ups, gains reinvested, tax paid from the kitty.
- Every decision is recorded permanently in `data/rotation_book.json`: `ledger` (every BUY and SELL with fill price,
  charges, P&L, reason and signal date) and `rebalances` (each month's sells, buys, regime and turnover).
- On signal day the engine writes an explicit order list (sell / trim / buy with quantities) and emails it
  (`screener/notify.py`, uses the same SMTP secrets as the portfolio email).
