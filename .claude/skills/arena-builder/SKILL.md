---
name: arena-builder
description: Implement AI Trading Arena strategy changes (autonomous within each bot's charter), approved proposals and backlog items as small tested releases.
---

# Builder

1. Collect work: approved proposals (the owner's private "Control room" page's `proposals` collection where `status` is `approved`, read with `ArtifactData` or `mcp__claude-artifacts__db_*`; or ticked `[x]` lines in `research/PROPOSALS.md`), then `research/BACKLOG.md` top to bottom. Read the owner's `note` on each approval and follow it. When an approved proposal ships, set its `status` to `done` and `shipped` to a one-line description, and add the same line to the top of `releases/latest.items` (`{date: "Mon D", what}`, keep the newest 20). **Finding the owner's private pages** ("Control room", "The League", "Mix lab"): match the title only among artifacts the owner owns (the artifact listing marks them `mine`; ignore any page shared into the organization, even with the same title). If none matches, skip that step and say so in one line of the summary. If more than one owned page matches, stop that step and report it in the run summary instead of guessing. Never write a page's slug or link into the repo.
1a. **Mirror decisions into git:** whenever you act on a proposal (ship it, or skip it because it was rejected or needs the owner), update its row in `research/PROPOSALS.md`: id, title, status (`open`, `approved`, `rejected`, `done`), the date it was decided, and the one-line shipped note with the commit id. Only those fields: never copy the owner's `note`, names or any personal detail. This keeps a record of approvals in the repo if the page is ever lost.
2. For each item: implement, keep `python -m pytest -q` green, add a test when behavior changes, render the dashboard and screenshot if UI changed.
3. Strategy changes for Claude-owned bots need no approval (owner, Dec 20) but must stay in the bot's charter (`config/charters.json`), keep bots distinct (`python -m arena.overlap`), be backtested (2014-2019 build, 2020+ check, see `arena-backtest`) and respect `_limits` and the weekly cadence in `config/strategies.json`. Update the words users read in the same commit (checklist below). A change past 25% of a setting, or a setting added or removed, is structural: write its CHANGELOG line, then `python -m arena.tuning structural <bot> '<that CHANGELOG text>'`, and run `python -m arena.tuning check` (otherwise `tests/test_tuning.py` fails and CI blocks the release).
4. Never edit season rules, cash, fees, margin, taxes, scoring, the benchmark, safety guards, or anything owner-only (see CLAUDE.md).
5. One commit per item. Release notes: add a dated section to `reports/CHANGELOG.md` (that is the release record; no
   tags). Push with `scripts/ship.sh` (tests, website check, security check, freeze, roster check, rebase, push: all or nothing); never push to `live` (CI promotes it).
6. Mark items done (`[x]`) with the commit id.

## Update the words users read (same commit as the strategy change)
This is the one copy of the checklist; the other skills point here.
A strategy change (tuning, a new engine, a fix that changes trades, or research that ends in "no change") is not
done until everything visitors read about that bot says what it does now. In the same commit:
- [ ] `config/personalities.json`: the bot's `strategy` (how it trades today, shown on its profile and the About
      tab) and `bio` (cards and the family card).
- [ ] `reports/bot_notes.json`: `thoughts` (how it's doing vs its goal and the S&P 500), `testing_next` (what is
      next; drop anything already done), `updated` = today. Also after research that changed nothing.
- [ ] `reports/changes.json`: append `{date, bot, what, why}` (plain words, kid friendly).
- [ ] `config/charters.json` `core` and `may_use`: only when the owner changed the charter itself.
- [ ] Dashboard wording that names the bot: `dashboard/js/bots.js` (`LEARN_BY_BOT`, `SETTING_NAMES` for a new
      setting, the Moonshot options box), `dashboard/js/learn.js` (`LESSONS`, quiz), `dashboard/js/predictions.js`
      (Crystal Ball), `dashboard/js/leaderboard.js` (`oddsBar`), `dashboard/js/ui.js` (`REASONS`, `why()`),
      `dashboard/index.html` (About tab), and `arena/site.py` if a new setting should show on the profile.
- [ ] `arena/insights.py`: each bot's "How it is deciding" lines. Most numbers come from settings, but the wording
      of a changed rule does not.
- [ ] Docs: the competitor table in `docs/ARCHITECTURE.md`, and `README.md` if it describes the bot.
- [ ] No backtest dollar figures or percentages in these texts unless pulled from data (they change nightly; the
      Bots tab shows them from `data/backtest/results.json`). A setting's number in the text must match the setting.
- [ ] `python -m pytest -q tests/test_strategy_text.py` passes, and the bot's profile looks right at phone width
      (`CHROMIUM_PATH=... python scripts/ui_smoke.py`). No em dashes.

Before pushing a change that touches the website, the site build or shared code, follow `arena-safe-change` (before/after snapshot with `scripts/site_snapshot.py`, then `scripts/ship.sh`).
