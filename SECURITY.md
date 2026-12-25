# Security

This is a simulation. It holds no money, places no orders and has no user accounts.
The only secrets are read-only market-data keys and private settings, stored in GitHub's encrypted secrets.

**Found a problem?** Please use GitHub's private vulnerability reporting (Security tab, Report a vulnerability)
rather than a public issue. Don't include personal information in a report.

## How it is protected
- Simulation only: brokerage order and account addresses are blocked in code (`arena/safety.py`) and by tests.
- Least-privilege GitHub Actions: each job gets only the permissions it needs; fork pull requests need approval
  and never see secrets; no `pull_request_target` workflows. Every action is pinned to a commit SHA, every job has
  a timeout, and CI lints every workflow with actionlint (pinned by version and SHA-256) before `live` moves.
- Outside calls: our code reads the network only through `arena/safety.py`'s `safe_get` (host allowlist, https,
  redirects checked). One exception, stated plainly: yfinance uses its own HTTP stack, so its reads of Yahoo
  prices don't pass the allowlist in code. It is used only for Yahoo prices, in the files `tests/test_external_calls.py`
  lists, and sends no keys.
- Known gap: workflow files run from `main` as soon as they are pushed (the heartbeat dispatches ticks with
  `ref=main`, and schedules always use main), before CI has passed. The bots' code still comes from `live`; the
  lint and structure tests above catch broken files, and dispatching from `live` is an open owner decision
  (docs/ARCHITECTURE.md 4.3).
- The release check (`live-data-check` in `ci.yml`) gets the same secrets as the trading tick, and only on pushes to `main`: it checks the data branch out read-only, without credentials, has `contents: read` only, and never commits or pushes. Inside `scripts/tick_update.sh` (shared with the tick) the update never sees `PRIVATE_WORDS` and the guard never sees the market-data keys. Its log shows what a tick's log shows; private League accounts appear by id only. The League roster is not a secret any more: it is `config/league_roster.json` (owner decision, Dec 25), nicknames and recipes only, checked by `arena.roster_check` and the private-words guard in CI. `FAMILY_LEAGUE` is passed only until that file has the players, then removed from the workflows, and the owner deletes the secret.
- Write tokens (Dec 24): jobs that read outside data and push check out with `persist-credentials: false`; only the
  push steps get the token, through a step-scoped credential helper for github.com with hooks off, and Python steps
  never get it (`env -u`). One token per job means a job that pushes still holds a writable token in its `gh` steps;
  docs/ARCHITECTURE.md 4.3 says what remains. The monitor's public output passes the private-words guard.
- Known gap, browsers: the website check and the family card run Chromium that Playwright downloads from its own
  CDN over HTTPS. Playwright publishes no checksum for these builds, so there is no hash to verify. What pins it: the
  Playwright package is hash-locked, each Playwright version names exactly one browser build, only the headless
  shell is installed (`--only-shell`), and the card job no longer keeps a write token in `.git` while it runs.
- `scripts/security_check.sh` runs before every push: dependency CVEs, a Python security linter (bandit), the
  simulation-only safety tests, a secret-pattern scan and the private-words guard.
- Dependencies locked: `requirements*.txt` list the packages we ask for, and `requirements*.lock` pin every
  package they pull in, transitive ones included, to an exact version and hash. Workflows install only with
  `pip install --require-hashes -r <file>.lock` (a test enforces it). To add or upgrade a package, edit the
  `.txt` file, then re-run pip-compile with Python 3.12 for each lock and commit both:
  `pip-compile --generate-hashes --allow-unsafe --strip-extras --no-emit-index-url -o requirements.lock requirements.txt`
  (`requirements-dev.lock` is built from `requirements.txt requirements-dev.txt`, `requirements-card.lock` from
  `requirements-card.txt`; add `--upgrade-package NAME` to move one package). Dependabot proposes updates, and
  `pip-audit` scans every locked package for known vulnerabilities on every change. CodeQL scans the code weekly
  and on every change.
- The dashboard is static, renders all data as text (never as HTML), and sets a strict Content Security Policy.
- A private-words guard blocks real names, schools and towns from anything we publish or write. Text that comes from Kalshi itself (a market's question and code) passes, by the owner's choice.
- Rival arenas' scoreboards (`config/rivals.json`) are read on our side, never by visitors' browsers: `arena/rivals.py` fetches only https `*.github.io` addresses through `safe_get` (timeout, 400 KB cap, no redirect off the host's checks), keeps plain fields (short ids, text names, finite numbers) and writes `data/rivals.json`, which passes the private-words guard like all published data. The page's `connect-src` is `'self'` only.
- Who writes the code branches: only CI's `promote` job (after every check passes on `main`) writes `live` and `live-previous`, both as fast-forwards, never forced. `live-previous` is the release before `live`, which the trading tick runs once when the newest release crashes twice in a row (owner approved Dec 24); the tick checks it out without credentials and only reads the run list (`actions: read`) to decide. No session or person pushes either branch by hand.
- The `protect-branches` ruleset blocks force pushes and deletion on `main`, `data` and `live` (and `live-previous` once the owner adds it, Dec 24). Only the owner can switch it off (Settings, Rules, Rulesets); Claude's sessions cannot change rulesets or move tags. It has been switched off only briefly, for owner-approved history cleanup; CI's "Removed history stays out" step keeps removed commits from coming back.
