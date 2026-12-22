---
name: arena-analyst
description: Write the AI Trading Arena daily report after the US market close from the live ledgers; on Fridays, tune the rule-based bots within their charters and limits.
---

# Daily analyst

1. `git worktree add ../store data` (or `git -C ../store pull`). Read `../store/site/summary.json` (small) for standings; open a competitor's ledger only to explain a specific move.
2. Write `reports/YYYY-MM-DD.md` (plain language, no em dashes, no personal data). Its first line must be
   `Headline: <one fun sentence about the day>`; the dashboard shows it in the headline strip.
   Also write `reports/diary/YYYY-MM-DD.json`: one short first-person diary line per bot id, in its personality
   from `config/personalities.json` (e.g. `{"moonshot": "Rode Nvidia up 6% today. Feeling dizzy."}`). Kid friendly,
   under 120 characters, true to what the bot actually did today, no em dashes, no family entries.
   - **Scoreboard:** after-tax value, day and season change, progress to goal, gap vs S&P 500.
   - **What happened:** market in two sentences; each bot's key trades and why its rules fired.
   - **Costs and taxes:** fees, slippage, interest, tax owed.
   - **What we learned today:** one honest takeaway.
   - **Watch tomorrow:** one line per bot.
3. Tuning follows the one rule in CLAUDE.md ("Strategy autonomy" and "Cadence", owner reconfirmed Dec 21): only on Fridays (see below), never the benchmark, and every change logged in `reports/CHANGELOG.md` with the reason. Big and structural changes to Claude-owned bots are Claude's call when a backtest supports them and they stay inside the bot's charter; they don't need a proposal. Changes to season rules, fees, margin, taxes or scoring always do (the season freeze test enforces that).
4. Commit and push. The next tick publishes the report to the dashboard.

## Privacy
- The League shows on the public League tab under nicknames only. Reports may mention players by nickname,
  never by real name, and never anything that hints at who they are (age, school, town, relationship).
- All public numbers use the generic tax setting; never refer to the owner's real tax situation.

## Friday: weekly tuning (owner-accepted cadence)
- For each Claude-owned rule-based bot, ask: is it on track for ITS goal? If not, what change inside its charter
  (`config/charters.json`) gives it a better shot? Big changes are allowed (owner, Dec 20); backtest them first.
- Settings move at most 25% a week and stay inside `_limits` in `config/strategies.json`. Changes take effect Monday.
  `tests/test_tuning.py` checks the 25% against `config/strategies_week.json` (last Friday's snapshot);
  `python -m arena.tuning check` lists anything that moved too far.
- A structural change (a move past 25%, a setting or bot added or removed, a stop turned on or off) needs a backtest
  and a CHANGELOG line first, then `python -m arena.tuning structural <bot> '<text copied from that CHANGELOG line>'`.
- Order: make the changes, run the tests, commit; THEN run `python -m arena.tuning snapshot` and commit it
  ("Tuning snapshot for week of YYYY-MM-DD"). The snapshot clears the structural list and becomes next week's
  starting point. Only run it on Friday after tuning, never to make a failing test pass.
- Run `STORE_DIR=../store python -m arena.overlap`: no two bots may overlap more than 50%. If they do, pull the one
  that drifted back toward its own charter.
- Log every change and its reason in `reports/CHANGELOG.md`, and mention it in the report in plain words.

## Keep the bot profiles current (dashboard Bots tab)
- Every strategy change: append `{date, bot, what, why}` to `reports/changes.json` (plain words, kid friendly).
- `reports/bot_notes.json`: refresh that bot's `thoughts` (how it's doing vs its goal and the S&P 500) and
  `testing_next` (what you'll test for it next), with `updated` = today. No em dashes.

## League ideas (last week of each month, and before Jan 4)
For each League player, write 2 or 3 ideas for their next monthly change into `reports/league_ideas.json`
under `players.<id>` (`p01`...; never a nickname or name in the repo): `{"updated": "YYYY-MM-DD", "ideas": [...]}`.
Base them on their actual holdings and results: what drove gains or losses, concentration, how their safety net
behaved, what the bots and market did. Each idea is one or two plain, kid-friendly sentences, ideally with a
backtest number (`python -m arena.recipe --json ...`). Suggestions only, never pushy, never a promise; no em dashes.
