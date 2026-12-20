# AI Trading Arena: notes for Claude

Simulated trading competition. Read `docs/ARCHITECTURE.md` first.

## Hard rules
- **Simulation only.** Never add code that places orders, moves money, or calls a brokerage trading API. `arena/safety.py` and `tests/test_safety.py` enforce this; never weaken them.
- **No personal data in the repo, commits, dashboard, reports or family cards**: no names, emails, income, location or family details. The household tax profile comes only from the `TAX_PROFILE` secret in Actions. Family competitors use nicknames.
- Never change season rules, starting cash, fees, margin, tax logic or the scoring formula unless the owner asks directly.
- No em dashes in user-facing text (dashboard, reports, cards, docs).
- Commit after each finished unit of work so a usage limit never loses work. Push to `main` (no PRs for this repo).

## Layout
- `arena/` engine: broker, taxes, options, data, strategies, backtest, live tick, site JSON, safety.
- `config/` universe, fees/margin/tax rules (`arena.json`), strategy params (`strategies.json`), seasons (`seasons/*.json`).
- `dashboard/` static UI (GitHub Pages), reads `data/*.json` built by `arena/site.py`.
- `data/history/` daily prices (nightly job). `data/backtest/results.json` official backtest (nightly job, uses the real tax profile).
- `data` branch: live state and ledgers (written by the tick workflow only).
- `research/` research notes and `BACKLOG.md`. `reports/` daily reports and `CHANGELOG.md`.

## Commands
- Tests: `python -m pytest -q`
- Backtest (local, default tax profile, good for comparing ideas): `python -m arena.backtest [competitor ...] --no-save`
- Official backtest with the real tax profile: dispatch the `nightly.yml` workflow (`gh api -X POST repos/<owner>/<repo>/actions/workflows/nightly.yml/dispatches -f ref=main`), then pull `main`.
- Live state: `git worktree add ../store data` then `STORE_DIR=../store python -m arena.site` style reads.
