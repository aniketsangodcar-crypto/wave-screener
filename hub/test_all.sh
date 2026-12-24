#!/usr/bin/env bash
# Every tool's own tests, run in a throwaway copy: some of them overwrite docs/ with demo data.
cd "$(dirname "$0")/.." || exit 1
copy=$(mktemp -d); trap 'rm -rf "$copy"' EXIT
git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$copy"; cd "$copy" || exit 1
bad=0
for d in . tools/darvas tools/ticker tools/value tools/radar; do
  echo "== $d"; (cd "$d" && python3 -m pytest -q -p no:cacheprovider) || bad=1
done
echo "== tools/grok"; (cd tools/grok && python3 test_portfolio.py) || bad=1
exit $bad
