# One verdict per stock: architecture note and change log (20 Dec 2026)

Paper only. No broker credentials, no order placement. Numbers are computed in code; the AI only explains them.

## Architecture

```
Yahoo / NSE ──► core/validate.clean_all ──► every consumer (score, gate, LT + rotation books, Risk, intel, Strategy Lab)
                     (core/sanity rules)
prices ──► core/elliott (zigzag counts) ─┐
row (gate, trend, f, t, m) ──────────────┼─► core/confluence.evaluate ──► ONE verdict + plan per stock
core/valuation.fair_value (sector model) ┤      5 pillars, vetoes, caps
Ticker Analyst checks (watchlist.json) ──┘
                                              │
            ┌─────────────────────────────────┼──────────────────────────────┐
     docs/data.json (row.verdict, light)  docs/verdicts.json (calls+meta)  docs/verdict_detail.json (lazy)
            │                                 │                              │
       Wave site (verdict-first UI)     Ticker Analyst + Telegram       stock page breakdown
```

* `core/confluence.py`: the only place a call is made. BAND is retired; the old SIGNAL text survives only as a
  setup note after the verdict ("WATCH - in uptrend, await breakout").
* `screener/verdicts.py`: runs the engine for all rows, publishes `verdicts.json`, keeps `data/verdicts_prev.json`
  for "change since yesterday".
* `screener/verdict_alerts.py`: the only Telegram sender by default (four triggers). `LEGACY_ALERTS=1` restores the old ones.
* Ticker Analyst vendors `core/valuation.py` (a test pins the two copies), publishes deterministic q4–q10 checks, and
  shows Wave's verdict instead of computing its own.

## Phase status

| Phase | What changed | Tests |
|---|---|---|
| 1 Data + validation | One cleaning layer for every page; P/E < 2 and >300% growth = not meaningful; a distorted profit takes ROE/P/E/EPS with it; unscored stocks say why; build fails if a coverage symbol is missing or unexplained; LT "thesis intact" never shown on missing data (AMBER + fetch date); freshness strip + stale cap; tests can no longer touch `data/` | `tests/test_verdicts.py` defect 1–6 tests, `tests/test_offline.py` end-to-end |
| 2 Valuation | Sector router: banks P/B–ROE (+credit cost), AMCs P/E-history (+AUM growth), pharma/FMCG/IT/telecom/defence P/E band, cyclicals mid-cycle, else capped DCF. Bear/base/bull, assumptions, street gap, UNVERIFIED tags. AVOID = no plan | `test_bank_is_never_valued_by_fcf_dcf`, routing, AVOID tests; TA `tests/test_valuation.py` |
| 3 Confluence | 5 pillars, correlated momentum counts once, vetoes, 7 verdicts, full plan; tier backtest `research/confluence_bt.py` (Sunday lab) | BUY rule, veto, correlation tests |
| 4 Elliott | Deterministic zigzag (max(5%, 2.5 ATR)), 3 hard rules, preferred + alternate, invalidation always, unclear = 0 | rule, determinism, invalidation tests |
| 5 UI | Verdict column first, score bar, dots + reason, actionable default, pinned portfolio, one detail card with SVG wave chart, mobile cards (no sideways scrolling on any tab), Method page | DOM checks + screenshots (desktop + mobile) |
| 6 Runs + alerts | 08:23 / 12:27 / 16:03 / 19:07 IST trading days (19:07 refreshes fundamentals); Strategy Lab daily; four alert kinds, once per session | `test_only_four_alert_kinds_and_once_per_session` |

## Honest limits

* Free data has no credit cost, AUM growth or own P/E history for the screener universe: those inputs are proxies,
  tagged UNVERIFIED, and a proxy-based valuation cannot veto when the street disagrees by > 40%.
* Estimate revisions are not tracked on free data; Catalyst = results trend + street stance + breakout volume.
* Quality and Valuation cannot be backtested (today's fundamentals only); the tier backtest covers the technical
  pillars, on today's universe (survivorship bias flatters every tier).
* Cleaned fundamentals now reach the long-term book too: a holding or candidate whose figures are implausible is no
  longer scored on them (no strike, no entry). That can change future long-term decisions, only where data was bad.
* Indicator code is still duplicated between this repo's research engine and Ticker Analyst's technicals; verdicts no
  longer depend on that duplication, but a later clean-up should share one module.
