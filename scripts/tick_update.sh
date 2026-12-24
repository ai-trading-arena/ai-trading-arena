#!/usr/bin/env bash
# One trading update, then the private-words guard, on a store folder (a checkout of the data branch).
# tick.yml runs it on the real store before saving; CI's live-data-check runs it on a COPY of the real store
# before every release (scripts/release_check.py), so the two always run the same steps. The check's market-hours
# passes set ARENA_DRY_RUN_AT (the dress rehearsal's offline tick at that ET time); tick.yml never does.
#
#   scripts/tick_update.sh <store>
#
# Exit 0: ready to save. 3: the update itself failed (nothing saved). 4: private words still in the data after hiding.
# Each step gets only the secrets it needs, as the separate tick.yml steps did: the update never sees PRIVATE_WORDS,
# the guard never sees the League roster or the market-data keys. Nothing here commits or pushes.
set -euo pipefail
store="${1:?usage: scripts/tick_update.sh <store>}"

if [ -n "${ARENA_DRY_RUN_AT:-}" ]; then   # release check and tests only: the dress rehearsal's offline tick at that ET time
  tick=(python scripts/dry_run.py "$store" --at "$ARENA_DRY_RUN_AT")
else
  tick=(python -m arena.live)
fi
STORE_DIR="$store" env -u PRIVATE_WORDS "${tick[@]}" || exit 3

# One bad nickname must not stop every bot's trades being saved: hide the match (a League player shows by id),
# check again, and only if something is still there keep the website's last good version and save the bots.
guard=(env -u FAMILY_LEAGUE -u ALPACA_API_KEY -u ALPACA_SECRET_KEY python -m arena.privacy)
"${guard[@]}" --redact "$store" && exit 0
echo "::warning::Private words left in the site data: the website keeps its last version this update"
git -C "$store" checkout -q -- site 2>/dev/null || true
git -C "$store" clean -fdq -- site 2>/dev/null || true
"${guard[@]}" "$store" || exit 4
