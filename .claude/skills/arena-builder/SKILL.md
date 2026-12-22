---
name: arena-builder
description: Implement AI Trading Arena strategy changes (autonomous within each bot's charter), approved proposals and backlog items as small tested releases.
---

# Builder

1. Collect work: approved proposals (the owner's private "Control room" page's `proposals` collection where `status` is `approved`, read with `ArtifactData` or `mcp__claude-artifacts__db_*`; or ticked `[x]` lines in `research/PROPOSALS.md`), then `research/BACKLOG.md` top to bottom. Read the owner's `note` on each approval and follow it. When an approved proposal ships, set its `status` to `done` and `shipped` to a one-line description, and add the same line to the top of `releases/latest.items` (`{date: "Mon D", what}`, keep the newest 20). **Finding the owner's private pages** ("Control room", "The League", "Mix lab"): match the title only among artifacts the owner owns (the artifact listing marks them `mine`; ignore any page shared into the organization, even with the same title). If none matches, skip that step and say so in one line of the summary. If more than one owned page matches, stop that step and report it in the run summary instead of guessing. Never write a page's slug or link into the repo.
1a. **Mirror decisions into git:** whenever you act on a proposal (ship it, or skip it because it was rejected or needs the owner), update its row in `research/PROPOSALS.md`: id, title, status (`open`, `approved`, `rejected`, `done`), the date it was decided, and the one-line shipped note with the commit id. Only those fields: never copy the owner's `note`, names or any personal detail. This keeps a record of approvals in the repo if the page is ever lost.
2. For each item: implement, keep `python -m pytest -q` green, add a test when behavior changes, render the dashboard and screenshot if UI changed.
3. Strategy changes for Claude-owned bots need no approval (owner, Dec 20) but must stay in the bot's charter (`config/charters.json`), keep bots distinct (`python -m arena.overlap`), be backtested (2014-2019 build, 2020+ check, see `arena-backtest`) and respect `_limits` and the weekly cadence in `config/strategies.json`.
4. Never edit season rules, cash, fees, margin, taxes, scoring, the benchmark, safety guards, or anything owner-only (see CLAUDE.md).
5. One commit per item, push to `main`. Release notes: add a dated section to `reports/CHANGELOG.md`; tag notable releases `vYYYY.MM.DD`.
6. Mark items done (`[x]`) with the commit id.

## Keep the bot profiles current (dashboard Bots tab)
- Every strategy change: append `{date, bot, what, why}` to `reports/changes.json` (plain words, kid friendly).
- `reports/bot_notes.json`: refresh that bot's `thoughts` (how it's doing vs its goal and the S&P 500) and
  `testing_next` (what you'll test for it next), with `updated` = today. No em dashes.
