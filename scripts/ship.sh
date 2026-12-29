#!/usr/bin/env bash
# Gate and push, all or nothing (backlog, Dec 29). Run it after committing; it pushes main only if every check
# passes, before and after rebasing onto the latest main:
#   1. full test suite   2. website check   3. security check   4. season freeze   5. League roster check
#   6. rebase onto origin/main   7. full test suite again if the rebase brought anything in   8. push (4 tries)
# Any failure stops it with a non-zero exit and nothing is pushed. Replaces the hand-written `a && b && c` chains in
# the skills: Dec 28 a heredoc split one of those chains and a push went out with the website check failing.
#
#   scripts/ship.sh            (from the repo root, on main, with your commits made)
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n== ship: %s\n' "$1"; }
tests() { python -m pytest -q -n auto --dist loadgroup -p no:cacheprovider; }

[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || { echo "ship: not on main"; exit 1; }
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "ship: uncommitted changes; commit them (or stash) first"
  exit 1
fi

step "1/8 tests";            tests
step "2/8 website check";    python scripts/ui_smoke.py
step "3/8 security check";   bash scripts/security_check.sh
step "4/8 season freeze";    python -m arena.freeze
step "5/8 League roster";    python -m arena.roster_check

step "6/8 rebase onto origin/main"
git fetch -q origin main
if git merge-base --is-ancestor origin/main HEAD; then
  step "7/8 tests again: skipped (nothing new on main)"
else
  git rebase -q origin/main
  step "7/8 tests again (main moved)"; tests
fi

step "8/8 push"
for i in 1 2 3 4; do
  if git push -q origin main; then echo "ship: pushed $(git rev-parse --short HEAD)"; exit 0; fi
  # Refused: usually main moved while the checks ran (other sessions push too). Rebase onto it and test again
  # before the next try, so what goes out is always what was tested.
  sleep $((2 ** i))
  git fetch -q origin main
  if ! git merge-base --is-ancestor origin/main HEAD; then
    step "main moved during the checks: rebase and test again (try $((i + 1)) of 5)"
    git rebase -q origin/main
    tests
  fi
done
git push -q origin main && { echo "ship: pushed $(git rev-parse --short HEAD)"; exit 0; }
echo "ship: push failed after 5 tries"
exit 1
