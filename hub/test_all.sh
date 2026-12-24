#!/usr/bin/env bash
# Every tool's own tests, each run from its own folder. Fails if a test touches published data.
cd "$(dirname "$0")/.." || exit 1
bad=0
t(){ echo "== $1"; (cd "$1" && shift && python3 -m pytest -q -p no:cacheprovider "$@") || bad=1; }
t . ; t tools/darvas ; t tools/ticker ; t tools/grok
t tools/value
t tools/radar --deselect tests/test_radar.py::test_radar_demo_finds_the_pattern   # rewrites docs/data with demo data
git diff --exit-code --stat -- docs data tools || { echo "tests changed published data"; bad=1; }
exit $bad
