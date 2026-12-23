#!/usr/bin/env bash
# The bots run code from the `live` branch, which CI moves forward only after every check passes on main.
# Content that isn't code still comes straight from main, so it is never held back by a failing check:
# nightly prices and backtests, the event calendar, Claude's nightly pick (validated in code), and reports.
# Those files skip CI, so any JSON file from main that doesn't parse is put back to the live copy (or left out
# if live has none), with a log line, instead of reaching the tick (architecture review M2, Dec 23).
set -euo pipefail
paths=(data/history data/backtest data/events.json config/claude_pick.json reports)
git fetch -q --depth=1 origin main
for p in "${paths[@]}"; do
  if git cat-file -e "FETCH_HEAD:$p" 2>/dev/null; then git checkout -q FETCH_HEAD -- "$p"; fi
done
# One Python run checks every JSON file under those paths and prints the ones that don't parse.
bad=$(python3 - "${paths[@]}" <<'PY'
import json, pathlib, sys
for arg in sys.argv[1:]:
    p = pathlib.Path(arg)
    for f in ([p] if p.is_file() else sorted(p.rglob("*.json")) if p.is_dir() else []):
        if f.suffix != ".json":
            continue
        try:
            json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f)
PY
)
while IFS= read -r f; do
  [ -n "$f" ] || continue
  if git cat-file -e "HEAD:$f" 2>/dev/null; then
    git checkout -q HEAD -- "$f"
    echo "::warning::$f from main is not valid JSON, so this update keeps the live copy"
  else
    rm -f -- "$f"
    echo "::warning::$f from main is not valid JSON, so this update leaves it out"
  fi
done <<< "$bad"
echo "code: $(git rev-parse --short HEAD) (live); content: $(git rev-parse --short FETCH_HEAD) (main)"
