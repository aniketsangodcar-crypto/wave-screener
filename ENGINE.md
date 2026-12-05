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
4. **Triggers** (`strategy.py`): a BUY also needs a 20-day breakout today, close above the 50-day SMA,
   no more than 8% above the 20-day EMA, and reward/risk ≥ `MIN_RR`. Only the top `MAX_SIGNALS` (3) are taken.
5. **Regime** (`regime.py`): 5 states from Nifty 50 and Nifty 500 trend points plus breadth (% above
   50 DMA), computed as of each date. Sideways needs 1.5x volume and trades 75% size; bearish needs a
   score of 85+ at half size and half the slots; strong bearish allows no new longs.
6. **Risk** (`risk.py`): stop 1.5-2 ATR below entry (at support when it sits in that band), kept between
   1.5% and 6%. Target +3.5%. Size = 1% of equity ÷ (entry − stop), capped at 15% of equity per position,
   70% total exposure and 8 positions. No averaging down: one position per stock, 5-session cool-down.
7. **Execution** (`execution.py`, `costs.py`): fill at the next open + 0.1% slippage, skipped if the open
   is more than 2% above the signal close or below the stop. Each bar: gap below stop → exit at the open;
   low touches stop → exit at the stop (checked before the target); target → book half and move the stop
   to break-even; +2% close → break-even; then trail at the highest close − 1.5 ATR; exit after 15
   sessions. Costs: STT 0.1% each side, NSE fees, SEBI fee, stamp duty, GST, DP charge, brokerage.
8. **AI** (`ai.py`): Gemini can veto on red-flag news (as before) and writes a research note for each BUY
   from the computed numbers only. It cannot create or upgrade a signal.
9. **Paper trading** (`book.py`, `data/book.json`): the same execution engine, run on each completed candle
   exactly once, so re-running the job never double-counts. The old ₹10K book is archived (it filled at the
   signal-day close without costs).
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
