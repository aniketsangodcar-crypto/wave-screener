# Claude + Gemini India Portfolio

Rs 10 lakh of paper money, compared daily with a Nifty 50 ETF. It never places real orders.

Once a month:

1. Claude searches the web and writes an India outlook.
2. Claude and Gemini each score every liquid Nifty 200 stock without seeing the other's marks. The two rankings are averaged.
3. Claude builds a 15-asset portfolio from the top 30 stocks and a list of Indian ETFs.
4. Gemini reads three months of red-flag headlines for each pick and may veto it, but only by citing one of them. It cannot add or
   reweight anything, and more than 5 vetoes cancels the rebalance.
5. Code enforces the ticker list, 10% per asset, 25% per sector and about 10% cash.

If a step fails, the old portfolio stays and the next run resumes with the work already paid for.

Secrets: `ANTHROPIC_API_KEY` (console, starts with `sk-ant-`; a Claude subscription is not an API key) and `GEMINI_API_KEY`.
Optional environment settings: `CLAUDE_MODEL` (default `claude-sonnet-5-6`), `GEMINI_MODEL`. Tests: `python test_portfolio.py`.

Adapted from the public Grok Portfolio white paper. Agreement between two AIs is not evidence that a stock will do well.
