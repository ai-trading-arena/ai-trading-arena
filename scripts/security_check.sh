#!/usr/bin/env bash
# Run before every push (owner's rule, Dec 21: this is public, always scan). CI (ci.yml) runs the same checks except
# step 4, the secret-pattern scan, plus CodeQL (codeql.yml).
#   1. Known vulnerabilities in every locked dependency, transitive ones included (pip-audit)
#   2. Python security lint, medium and high severity (bandit)
#   3. Simulation-only safety tests (no brokerage order or account endpoints)
#   4. Secret patterns in tracked files and recent commit messages
#   5. Private-words guard (real names, schools, towns) when PRIVATE_WORDS is set
#   6. The League roster, config/league_roster.json (owner, Dec 25): ids, nicknames (private words when
#      PRIVATE_WORDS is set) and recipes, named by player id only
set -euo pipefail
cd "$(dirname "$0")/.."
echo "1/6 dependency CVEs";   pip-audit --progress-spinner off -r requirements.lock -r requirements-dev.lock -r requirements-card.lock
echo "2/6 bandit";           bandit -q -r arena scripts -ll
echo "3/6 safety tests";     python -m pytest -q tests/test_safety.py
echo "4/6 secret patterns"
PATTERNS='(AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9]{32,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|xox[baprs]-[A-Za-z0-9-]{10,}|PK[A-Z0-9]{18}[^A-Za-z0-9])'
if git grep -nIE "$PATTERNS" -- . ':!scripts/security_check.sh' >/dev/null || git log -30 --format='%B' | grep -qE "$PATTERNS"; then
  echo "FAILED: something that looks like a secret key is in the repo or a recent commit message"; exit 1
fi
echo "5/6 private words";    python -m arena.privacy .
echo "6/6 League roster";    python -m arena.roster_check --file config/league_roster.json --allow-empty  # --allow-empty: remove once the file has the players
echo "security check passed"
