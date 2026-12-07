# Wave Screener — Code & Strategy Audit (Phase 1)

Audit date: 2026-12-08 · Code at commit `scan 2026-12-07_1712` · Books live since 2026-12-04.

Severity: **CRITICAL** (can corrupt a book or produce a wrong trade) · **HIGH** (materially wrong number or broken
stated rule) · **MEDIUM** (biased research / misleading display) · **LOW** (small inaccuracy, hygiene).

Status: **FIXED** (in this upgrade, does not change any existing trade or P&L) · **GATED** (fix written but OFF until you
approve, because it would change future book decisions) · **DISCLOSED** (cannot be fixed on free data; now labelled).

Ledger check on the live state (run before any change):

| Book | Cash in file | Cash rebuilt from ledger | Difference | Explanation |
|---|---|---|---|---|
| Rotation | ₹103.11 | −₹155.75 | ₹258.86 | Liquid-fund interest on ₹5L for 4–7 Dec, never written to the ledger (A-03) |
| Long-term | ₹1,214.26 | ₹955.39 | ₹258.87 | Same interest |

No duplicate orders, no missed fills, positions match the ledger. Both books are correct apart from the unrecorded interest.

---

## A. Accounting & execution

**A-01 · CRITICAL · Splits and bonuses are not handled in the rotation or long-term books** — `screener/rotation.py:135-137`,
`screener/longterm.py:164-195`. Yahoo back-adjusts history after a split/bonus. The old swing book rescales for this
(`screener/book.py:46`), but the two live books keep pre-split quantities. After a 1:5 split a holding would show a fake
−80% loss, the long-term 40% safety net would sell it, and the rotation would sell the old quantity at the new price.
*Fix:* `screener/corpactions.py` spots a split/bonus by comparing each holding's stored reference close with Yahoo's
re-adjusted close for the same day, then scales quantity up and price down by the same ratio. Cost basis is unchanged,
the original entry price and quantity are kept in `orig_price`/`orig_qty`, and an event is logged.
*Test:* `test_split_rescale_preserves_value` (1:5 split, value and cost basis identical, no sell). **FIXED** (no holding has split so far, so no current outcome changes).

**A-02 · HIGH · The rotation buys stocks whose data failed the quality check** — `run.py:379` uses `v2["comp"]` (every
stock), while `screener/quality.py:2` states "a stock whose data is stale, incomplete or suspect can never produce a
BUY". The long-term book respects this (`run.py:324`); the rotation does not.
*Fix:* new buys need data status `ok`. Holdings are still scored, so a data glitch can never force a sale.
*Test:* `test_rotation_dq_gate`. **GATED** — `ROT_DQ_GATE=1` turns it on. It changes which stocks can enter, so it needs your approval. Today 0 of 20 holdings and 0 of the top 40 ranks are flagged.

**A-03 · MEDIUM · Interest on idle cash is not in the ledger** — `screener/rotation.py:207-211`. Cash grows every day but
nothing records it, so cash cannot be reconciled from the ledger (table above).
*Fix:* a running `interest` total and a per-month `interest_log` (kept out of the order ledger so order counts are unchanged); the validator reconciles to the rupee.
*Test:* `test_ledger_reconciles`. **FIXED** (the amount is unchanged, it is only recorded).

**A-04 · MEDIUM · A holding with no price today is valued at its entry price** — `screener/rotation.py:135-137`,
`:153`. A one-day gap in Yahoo data revalues the stock at what was paid, so equity and drawdown jump.
*Fix:* value it at the last known close (up to 5 sessions back), then flag it as stale.
*Test:* `test_mark_uses_last_close`. **FIXED** (marks only, not trades).

**A-05 · MEDIUM · A sell with no opening price fills at the previous close** — `screener/rotation.py:149-152`. A suspended
stock gets a fill that was never available.
*Fix:* keep the position and retry at the next open, flagged `sell_pending`. **GATED** (changes trade timing). `ROT_STRICT_FILLS=1`.

**A-06 · LOW · The cash guard on buys can leave cash slightly negative** — `screener/rotation.py:120` uses a fixed 0.15%
cost buffer, but `order_cost` adds a flat amount (brokerage cap, DP).
*Fix:* check against `order_cost()` itself. **FIXED** (future orders only; a replay of 130 live sessions and two 5-year backtests gave identical trades).

**A-07 · LOW · Holding period for long-term tax is `days > 365`** — `screener/rotation.py:102`. "More than 12 months" is
366 days when a 29 February falls inside the period.
*Fix:* compare calendar dates (`exit > entry + 12 months`). **FIXED** (no sell has happened yet).

**A-08 · LOW · Capital losses are not carried forward** — `screener/rotation.py:212-222`. Net losses expire each year.
Indian rules allow an 8-year carry-forward, so tax can be overstated after a losing year. **GATED** (changes the tax a
backtest pays). `TAX_CARRY_FORWARD=1`.

**A-09 · LOW · Unrealised P&L ignores selling costs** — `run.py:400`. It is labelled as P&L but excludes the ~0.12% exit
cost. *Fix:* show "net if sold today" beside it in the portfolio intelligence panel. **FIXED** (display only).

## B. Strategy rules & signal logic

**B-01 · MEDIUM · The long-term "3 failing sessions" rule counts one data point three times** — `screener/longterm.py:198`.
Fundamentals refresh about once a week (`FUND_CACHE_DAYS`), so three sessions usually re-read the same Yahoo snapshot.
The rule does not wait for confirmation as intended.
*Fix:* count a strike only when the fundamentals timestamp `_t` is new. **GATED** (changes exit timing). `LT_STRIKE_ON_NEW_DATA=1`.

**B-02 · LOW · Long-term thesis checks run once per run, not once per session** — `screener/longterm.py:186-202`. A
catch-up run covering 3 sessions adds 1 strike. Harmless once B-01 is on. **DISCLOSED**.

**B-03 · LOW · Missing promoter holding scores as 0%** — `screener/longterm.py:123`. *Fix:* missing → neutral 0.5 plus a
missing-data flag. **GATED** (changes ranking).

**B-04 · LOW · Price/turnover filters use dividend-adjusted closes** — `screener/data.py:147` (`auto_adjust=True`).
Older prices are lowered by later dividends, so the ₹ minimum-price filter is slightly forward-looking in backtests.
Negligible live. **DISCLOSED**.

## C. Backtest & research validity

**C-01 · HIGH · Survivorship bias** — `backtest/rotation_bt.py:94`. Only stocks listed today are tested; companies that
were delisted or merged are missing, which flatters results. There is no free point-in-time constituent history.
*Fix:* the Strategy Lab labels every result "survivor universe" and adds a stress test that removes the best 5% of
trades and assumes a −50% exit for 2% of positions each year, as a crude delisting proxy. **DISCLOSED + stress test**.

**C-02 · HIGH · Strategy vs benchmark is not like-for-like** — `screener/data.py:147`, `backtest/rotation_bt.py:21-22`.
Stock prices are dividend-adjusted, so the strategy quietly earns dividends, while `^NSEI` is the price index without
dividends. The caveat says the reverse ("the strategy also ignores dividends"). This flatters the edge by about 1–1.5%
a year.
*Fix:* the Lab adds 1.3%/yr to the benchmark as a total-return proxy, labelled as such, and the caveat text is corrected.
**FIXED** (research output only).

**C-03 · MEDIUM · Parameters chosen on the full period (data snooping)** — `backtest/rotation_bt.py:19,111`. 9 variants
were compared over the whole history and the production setting came from that comparison. The "halves" table is not
out-of-sample. *Fix:* the Lab runs walk-forward tests (pick the best on a 3-year window, trade the next year, roll) and
reports the out-of-sample result next to the in-sample one. **FIXED (Lab)**.

**C-04 · MEDIUM · The backtest changes global config** — `backtest/rotation_bt.py:30-33`. `setattr(C, …)` is not safe
for parallel runs, and a crash mid-variant could leave the settings changed. *Fix:* the Lab passes parameters explicitly
and never touches `config`. **FIXED (Lab)**.

**C-05 · MEDIUM · Fundamentals cannot be backtested** — free data has only today's fundamentals (correctly noted at
`screener/longterm.py:14`). *Fix:* the Lab tests quality/value only as a *current* screen. Any historical
quality-momentum test is refused and marked "needs point-in-time fundamentals". **DISCLOSED**.

**C-06 · LOW · Sharpe uses calendar cash rate / 252** — `backtest/rotation_bt.py:63`. Minor. The Lab computes Sharpe,
Sortino and Calmar from daily excess returns. **FIXED (Lab)**.

## D. Data reliability

**D-01 · MEDIUM · Fundamentals carry no as-of date in the UI** — `screener/data.py:181` stores `_t`, but the site never
shows it. A 7-day-old P/E looks current. *Fix:* the stock page and quality monitor show the "as of" date and colour it
when older than 10 days. **FIXED**.

**D-02 · MEDIUM · Yearly financials cover only 55 stocks; there is no quarterly history** — `data/financials.json`.
*Fix:* the quality monitor shows trends only where at least 2 years exist and says "insufficient history" otherwise.
It never shows a 0. **DISCLOSED**.

**D-03 · LOW · Spurious calendar rows** — `screener/rotation.py:27`. The close panel is the union of every stock's dates.
One stray bar (for example a Muhurat session) adds a row that shifts the 126/252-day lookbacks for everyone by a day.
*Fix:* build the panels on the Nifty 50 calendar. **GATED** (can move a rank by one place). `ROT_INDEX_CALENDAR=1`.

**D-04 · LOW · There is no backup before state is overwritten** — `screener/rotation.py:233`, `screener/longterm.py:40`.
*Fix:* `screener/integrity.py` validates every book before saving and keeps dated copies in `data/backups/` (last 30). If
validation fails, the save is refused and the old file is kept. **FIXED**.

## E. Performance

**E-01 · LOW · `run.py` recomputes the rotation panels twice per run** (`live_update` and again at `run.py:385`). ~2 s.
Left as is. **DISCLOSED**.

**E-02 · LOW · `docs/data.json` is 2.1 MB** and loads on every visit. The Lab and intelligence data go into separate
files (`lab.json`, `intel.json`) so the main payload does not grow. **FIXED (no growth)**.

---

### Gated fixes waiting for your approval

| Flag | Fix | What changes |
|---|---|---|
| `ROT_DQ_GATE=1` | A-02 | The rotation cannot newly buy a stock with stale or suspect data |
| `ROT_STRICT_FILLS=1` | A-05 | No sell at an unavailable price; retry at the next open |
| `TAX_CARRY_FORWARD=1` | A-08 | Losses offset gains for up to 8 years |
| `LT_STRIKE_ON_NEW_DATA=1` | B-01 | A thesis strike needs fresh fundamentals |
| `LT_PROMOTER_NEUTRAL=1` | B-03 | Missing promoter data scores neutral, not zero |
| `ROT_INDEX_CALENDAR=1` | D-03 | Lookbacks use the exchange calendar |

To turn one on, add it under `env:` in `.github/workflows/screener.yml`. All are off by default, so production behaves exactly as before.
