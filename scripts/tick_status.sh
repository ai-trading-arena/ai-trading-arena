#!/usr/bin/env bash
# End-of-tick self-check (architecture review P0-2, Dec 24): run the monitor (arena/monitor.py, limits from
# config/schedule.json) and write <store>/status.json and <store>/site/status.json, which the tick's Save state step
# commits to the data branch and its Pages artifact publishes. status.json is the arena's one status file and its
# dead-man signal: a watchdog that finds it too old (`python -m arena.monitor --watch status.json`) knows ticks stopped.
#
#   scripts/tick_status.sh <store>        (env: GH_TOKEN and REPO for the run list; PRIVATE_WORDS for the guard)
#
# It NEVER fails the tick: every problem is a ::warning:: and the exit code is always 0. Time budget: about 8 s per
# GitHub API read and STATUS_BUDGET seconds (default 45) for the monitor itself. Reads no trading secrets.
# Each part sees only what it needs (security scan L3, Dec 24): GH_TOKEN goes to gh alone (the run list and
# releases), PRIVATE_WORDS to the guard alone; the monitor itself gets neither.
set -uo pipefail
store="${1:-store}"
budget="${STATUS_BUDGET:-45}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

if [ -n "${GH_TOKEN:-}" ] && [ -n "${REPO:-}" ] && command -v gh >/dev/null && command -v jq >/dev/null; then
  # The newest few runs of each workflow the monitor judges (CI on main for live vs main, the nightly, the clock ...).
  for wf in ci nightly heartbeat family-card pages tick; do
    timeout 8 gh api "repos/$REPO/actions/workflows/$wf.yml/runs?per_page=5" > "$tmp/runs-$wf.json" 2>/dev/null || rm -f "$tmp/runs-$wf.json"
  done
  if ls "$tmp"/runs-*.json >/dev/null 2>&1; then
    jq -s '{workflow_runs: [.[].workflow_runs[]]}' "$tmp"/runs-*.json > "$tmp/runs.json" 2>/dev/null || rm -f "$tmp/runs.json"
  fi
  timeout 8 gh api "repos/$REPO/releases?per_page=20" > "$tmp/releases.json" 2>/dev/null || rm -f "$tmp/releases.json"
fi
args=()
for f in runs releases; do [ -s "$tmp/$f.json" ] && args+=("--$f" "$tmp/$f.json"); done

live_sha=$(git rev-parse HEAD 2>/dev/null || true)
content_sha=$(git rev-parse FETCH_HEAD 2>/dev/null || true)
STORE_DIR="$store" LIVE_SHA="$live_sha" CONTENT_SHA="$content_sha" \
  timeout "$budget" env -u GH_TOKEN -u GITHUB_TOKEN -u PRIVATE_WORDS python -m arena.monitor "${args[@]}" --write-status "$store"
code=$?
# 0 = OK or WARN, 1 = a FAIL (shown in status.json for Claude's watchdog to fix); anything else: the check broke.
if [ "$code" -gt 1 ]; then
  echo "::warning::the end-of-tick self-check did not finish (exit $code); status.json keeps its last version"
  git -C "$store" checkout -q -- status.json site/status.json 2>/dev/null || true
fi

# The same private-words guard as every other public file; on a hit (word never printed) leave both copies out.
files=()
for f in "$store/status.json" "$store/site/status.json"; do [ -f "$f" ] && files+=("$f"); done
if [ "${#files[@]}" -gt 0 ] && ! env -u FAMILY_LEAGUE -u ALPACA_API_KEY -u ALPACA_SECRET_KEY -u GH_TOKEN -u GITHUB_TOKEN python -m arena.privacy "${files[@]}"; then
  echo "::warning::status.json held a private word, so this update publishes no status"
  git -C "$store" checkout -q -- status.json site/status.json 2>/dev/null || rm -f "$store/status.json" "$store/site/status.json"
fi
exit 0
