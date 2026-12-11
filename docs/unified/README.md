# Quant / India — Unified Research Terminal

A single front-end workspace combining three existing Indian-equity research engines:

- Wave: momentum, rotation, long-term quality and market context.
- Darvas: box breakouts, pre-breakouts, retests, relative strength and trade plans.
- Daily: institutional fundamental + technical approval dashboard.

## Current deployment architecture

The application is a static GitHub Pages front-end in the wave-screener repository at docs/unified/. It reads the published Wave and Darvas JSON feeds and embeds the existing Daily Scanner HTML dashboard. The three original repositories and their scheduled workflows remain unchanged.

## Data sources

- Wave: ../data.json (relative to this application).
- Darvas: https://aniketsangodcar-crypto.github.io/darvas-scanner/data/latest.json.
- Daily: https://aniketsangodcar-crypto.github.io/Daily-Scanner/ (HTML embed; no structured JSON export is currently published).

The Daily Scanner publisher currently copies final_trader.html, optional approval HTML and CSV/PDF exports to Pages. It does not currently publish a stable machine-readable JSON contract. The unified terminal therefore embeds the published dashboard rather than pretending its internal tables are structured data.

## Run locally

Serve the repository docs directory over HTTP (do not open the HTML as a file:// URL), then visit /unified/.

## Important

This is a research interface, not an execution system. It does not place trades, does not combine strategy scores into a fabricated consensus, and does not guarantee that source feeds are current. Always inspect feed timestamps and source data quality.
