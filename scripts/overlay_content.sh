#!/usr/bin/env bash
# The bots run code from the `live` branch, which CI moves forward only after every check passes on main.
# Content that isn't code still comes straight from main, so it is never held back by a failing check:
# nightly prices and backtests, the event calendar, Claude's nightly pick (validated in code), and reports.
set -euo pipefail
git fetch -q --depth=1 origin main
for p in data/history data/backtest data/events.json config/claude_pick.json reports; do
  if git cat-file -e "FETCH_HEAD:$p" 2>/dev/null; then git checkout -q FETCH_HEAD -- "$p"; fi
done
echo "code: $(git rev-parse --short HEAD) (live); content: $(git rev-parse --short FETCH_HEAD) (main)"
