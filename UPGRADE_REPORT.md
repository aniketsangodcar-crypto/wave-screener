# Next-generation upgrade — phase report (2026-12-08)

Production safety: neither portfolio was reset, no transaction, entry price or P&L was rewritten, and no investment
rule changed. Every fix that would alter future book decisions is behind an off-by-default flag (see `AUDIT.md`).

**Proof that production outcomes are unchanged.** The new code was replayed against the pre-upgrade code on the same
data with default settings. Every case below matched exactly:
- rotation: 130 live sessions, plus two 5-year backtests with 95 and 33 trades;
- long-term: 120 sessions, including a thesis-break sale;
- compared fields: cash, positions, every ledger line and every equity point.

The live books reconcile to the rupee: rotation ₹103.11, long-term ₹1,214.26.

| Phase | Implemented | Files | Tests | Limitations |
|---|---|---|---|---|
| 1 Audit | 25 findings with file:line, severity, fix and test | `AUDIT.md` | — | — |
| 2 Data & calculation fixes | Split/bonus rescale for both books; interest recorded; marks use the last close (≤5 sessions); exact cash guard; calendar-month long-term tax test; validated saves with 30 dated backups; 6 gated fixes | `screener/corpactions.py` (new), `screener/integrity.py` (new), `screener/rotation.py`, `screener/longterm.py`, `screener/config.py`, `run.py` | `tests/test_audit.py`: 13 tests, all pass | Gated fixes need your approval |
| 3 Research engine | Parameterised engine; the CONTROL reproduces production trade for trade; 22 variants (lookbacks 3/6/9/12, volatility adjustment, skip-month, relative strength vs Nifty 500, trend filters, top 10/15/20/30, retention 30 vs 40, quarterly rebalancing, liquidity, regime, inverse-volatility weights, cost stress); walk-forward; bull/bear/sideways split; bias stress test; industry-specific quality/value screen (today only) | `research/engine.py`, `research/metrics.py`, `research/lab.py`, `.github/workflows/lab.yml` | `test_lab_control_matches_production` | Survivor universe (no free delisted data); fundamentals cannot be backtested |
| 4 Strategy Lab tab | Control vs Nifty 50/500 +TR and Momentum 30; full metric set; equity curve with up to 4 variant overlays; drawdown; rolling 12-month returns; monthly heatmap; years; regime and sector attribution; walk-forward verdict; custom experiments saved with parameters, data cutoff and code version | `docs/lab.js`, `docs/index.html`, `docs/app.css` | Rendered with Playwright, 0 JS errors | Experiments run in GitHub Actions (~10 min), not in the browser |
| 5 Portfolio intelligence | Combined value, return, cost, cash, unrealised/realised P&L and net-if-sold; industry and stock concentration; shared exposures; beta, volatility, correlation, back-cast drawdown, risk contribution | `screener/intel.py` → `docs/intel.json` | `test_intel_warnings_and_risk`, offline run | Risk is ex-ante (today's weights on the last year of prices) |
| 6 Quality monitor & early warnings | Per holding: ROE, ROCE, debt, margins, growth, free cash flow vs profit, promoter holding, fetch date, trend; GREEN/AMBER/RED with source and timestamp; snapshot history recorded from now on | `screener/intel.py`, `data/fund_history.json` | as above | No free quarterly history or pledging data, so both are shown as unavailable |
| 7 Stock page | 20/50/100/200 DMA, RSI, MACD, ADX, volatility, distance from 52-week high, 1-year drawdown; plain-English research verdict; "insufficient data" when history is short; fundamentals fetch date shown; stale fundamentals excluded from the verdict | `docs/lab.js`, `docs/app.js`, `screener/render.py` | Rendered | The existing terminal theme was kept and extended (no feature removed) |
| 8 Testing & deployment | `test_audit` and an integrity step added to the scan workflow; new Lab workflow | `.github/workflows/screener.yml`, `.github/workflows/lab.yml`, `tests/test_offline.py` | engine, audit, offline: all pass | First real Lab results appear after the first Lab workflow run |

**Next steps**
1. Run Actions → Strategy Lab once.
2. Review the walk-forward verdict.
3. Decide which gated fixes to approve.
