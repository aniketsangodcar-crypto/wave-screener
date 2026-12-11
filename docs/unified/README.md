# Quant / India — Unified Research Terminal

A single front-end workspace combining three existing Indian-equity research engines:

- Wave: momentum, rotation, long-term quality and market context.
- Darvas: box breakouts, pre-breakouts, retests, relative strength and trade plans.
- Daily: institutional fundamental + technical approval dashboard.

## Current deployment architecture

The application is a static GitHub Pages front-end in the wave-screener repository at docs/unified/. It reads the published Wave, Darvas and Daily JSON feeds. The original Daily Scanner HTML dashboard remains available as a fallback. The original scoring pipelines and schedules remain intact. The Daily Scanner publisher has been extended to emit the additional JSON feed.

## Data sources

- Wave: ../data.json (relative to this application).
- Darvas: https://aniketsangodcar-crypto.github.io/darvas-scanner/data/latest.json.
- Daily: https://aniketsangodcar-crypto.github.io/Daily-Scanner/daily.json (versioned JSON feed); the HTML dashboard remains the fallback while the first feed deployment is pending.

The Daily Scanner now publishes a versioned daily.json export built from the same scored rows used by its full CSV. The unified terminal consumes this structured feed for searchable stock-level data, conviction, dual-approval status, technical scores and trade-plan levels. It falls back to the published HTML dashboard until the first successful feed deployment.

## Run locally

Serve the repository docs directory over HTTP (do not open the HTML as a file:// URL), then visit /unified/.

## Important

This is a research interface, not an execution system. It does not place trades, does not combine strategy scores into a fabricated consensus, and does not guarantee that source feeds are current. Always inspect feed timestamps and source data quality.
