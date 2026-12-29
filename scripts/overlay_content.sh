#!/usr/bin/env bash
# The bots run code from the `live` branch, which CI moves forward only after every check passes on main.
# Content that isn't code still comes straight from main, so it is never held back by a failing check:
# nightly prices and backtests, the event calendar, Claude's nightly pick (validated in code), and reports.
# Those files skip CI, so each one is checked here before it reaches the tick (architecture review M2, Dec 23;
# price files added Dec 24): a JSON file that doesn't parse, or a price file (data/history/*.csv) that is
# malformed, has its dates out of order, has a missing or implausible close, or ends earlier than the live copy,
# is put back to the live copy (or left out if live has none), with a log line.
# If main can't be fetched at all (GitHub hiccup), the update goes on with the live copies and a warning instead
# of failing: the bots still mark, check stops and save.
set -euo pipefail
paths=(data/history data/backtest data/events.json data/earnings.json config/claude_pick.json reports)
fetched=0
for i in 1 2 3; do
  if git fetch -q --depth=1 origin main; then fetched=1; break; fi
  [ "$i" = 3 ] || sleep $((i * 5))
done
if [ "$fetched" != 1 ]; then
  echo "::warning::could not fetch main's content after 3 tries: this update uses the live branch's copies"
  echo "code: $(git rev-parse --short HEAD) (live); content: live copies (main unreachable)"
  exit 0
fi
for p in "${paths[@]}"; do
  if git cat-file -e "FETCH_HEAD:$p" 2>/dev/null; then git checkout -q FETCH_HEAD -- "$p"; fi
done
# One Python run (standard library only: it runs before the tick installs anything) checks every JSON file under
# those paths and every price file, and prints "<file>\t<reason>" for each that fails.
bad=$(python3 - "${paths[@]}" <<'PY'
import csv, json, math, pathlib, subprocess, sys
from datetime import date

PRICE_COLS = ["Date", "Open", "High", "Low", "Close", "Volume"]
MAX_PRICE = 1e12              # split-adjusted history of a fund with many reverse splits runs into the billions
MAX_DAY_MOVE = 5.0            # a close more than 5x (or under 1/5 of) the day before is a bad print, not a market


def _rows(text):
    rows = list(csv.reader(text.splitlines()))
    if not rows or rows[0][:len(PRICE_COLS)] != PRICE_COLS:
        raise ValueError("columns are not " + ",".join(PRICE_COLS))
    return rows[1:]


def check_prices(f, live_last):
    """None if the price file is fine, else why not. `live_last` is the live copy's last date (or None)."""
    rows = _rows(f.read_text(encoding="utf-8"))
    if not rows:
        return "has no price rows"
    prev_d, prev_c = None, None
    for n, row in enumerate(rows, 2):
        if len(row) < len(PRICE_COLS):
            return f"line {n} is short"
        try:
            d = date.fromisoformat(row[0][:10])
        except ValueError:
            return f"line {n} has no valid date"
        if prev_d is not None and d <= prev_d:
            return f"dates are not in increasing order at line {n}"
        try:
            c = float(row[4])
        except ValueError:
            return f"line {n} has no close"
        if not math.isfinite(c) or c <= 0 or c > MAX_PRICE:
            return f"line {n} has an implausible close"
        if prev_c and not (1 / MAX_DAY_MOVE <= c / prev_c <= MAX_DAY_MOVE):
            return f"line {n} jumps more than {MAX_DAY_MOVE:g}x in a day"
        prev_d, prev_c = d, c
    if live_last is not None and prev_d < live_last:
        return f"ends {prev_d}, before the live copy ({live_last})"
    return None


def live_last_date(f):
    try:
        text = subprocess.run(["git", "show", f"HEAD:{f}"], capture_output=True, text=True, check=True).stdout
        rows = _rows(text)
        return date.fromisoformat(rows[-1][0][:10]) if rows else None
    except (subprocess.CalledProcessError, ValueError, IndexError):
        return None


changed = set(subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "data/history"],
                             capture_output=True, text=True).stdout.split())
for arg in sys.argv[1:]:
    p = pathlib.Path(arg)
    files = [p] if p.is_file() else sorted(p.rglob("*")) if p.is_dir() else []
    for f in files:
        try:
            if f.suffix == ".json":
                json.loads(f.read_text(encoding="utf-8"))
            elif f.suffix == ".csv" and f.parent == pathlib.Path("data/history"):
                why = check_prices(f, live_last_date(f) if str(f) in changed else None)
                if why:
                    print(f"{f}\t{why}")
            elif f.suffix == ".csv" and f.parent == pathlib.Path("data/history/actions"):
                with open(f, encoding="utf-8", newline="") as fh:
                    head = next(csv.reader(fh), [])
                if not {"date", "symbol", "amount"} <= set(head):
                    print(f"{f}\tcolumns are not date,symbol,amount")
        except (OSError, ValueError, csv.Error) as e:   # UnicodeDecodeError is a ValueError
            why = "is not valid JSON" if f.suffix == ".json" else str(e) if isinstance(e, ValueError) else ""
            print(f"{f}\t{why or 'does not parse'}")
PY
)
while IFS=$'\t' read -r f why; do
  [ -n "$f" ] || continue
  if git cat-file -e "HEAD:$f" 2>/dev/null; then
    git checkout -q HEAD -- "$f"
    echo "::warning::$f from main $why, so this update keeps the live copy"
  else
    rm -f -- "$f"
    echo "::warning::$f from main $why, so this update leaves it out"
  fi
done <<< "$bad"
echo "code: $(git rev-parse --short HEAD) (live); content: $(git rev-parse --short FETCH_HEAD) (main)"
