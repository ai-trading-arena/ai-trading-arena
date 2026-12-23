---
name: arena-analyst
description: Write the AI Trading Arena daily report after the US market close from the live ledgers (the practice run too, before Jan 4); on Fridays, tune the rule-based bots within their charters and limits.
---

# Daily analyst

1. `git worktree add ../store data` (or `git -C ../store pull`). Read `../store/site/summary.json` (small) for standings; open a competitor's ledger only to explain a specific move.
2. Write `reports/YYYY-MM-DD.md` (plain language, no em dashes, no personal data). Its first line must be
   `Headline: <one fun sentence about the day>`; the dashboard shows it in the headline strip.
   The second line is `As of: <Tue Dec 22, 7:22 PM ET>`: the time of the tick whose numbers you quote
   (`tick.time` in `summary.json`, in Eastern time). The site prints it, because the board above the report keeps
   updating and will show newer numbers.
   Then a `# Key points` section: 3 to 5 short bullets (one line each, kid-readable) saying who leads and why and what
   to watch. The front page shows only the headline and these bullets; everything else opens under "Read the full
   report". The site skips the Scoreboard section (its cards are the live scoreboard) and folds "Odd things and bugs"
   and "Costs and taxes" behind "Behind the scenes".
   Dates come from the season files, never from memory: the practice run is Dec 21 to Jan 3 (the site's race switch
   shows the same), and its last trading day is Thu Dec 31.
   Also write `reports/diary/YYYY-MM-DD.json`: one short first-person diary line per bot id, in its personality
   from `config/personalities.json` (e.g. `{"moonshot": "Rode Nvidia up 6% today. Feeling dizzy."}`). Kid friendly,
   under 120 characters, true to what the bot actually did today, no em dashes, no family entries.
   - **Scoreboard:** after-tax value, day and season change, progress to goal, gap vs S&P 500.
   - **What happened:** market in two sentences; each bot's key trades and why its rules fired.
   - **Costs and taxes:** fees, slippage, interest, tax owed.
   - **What we learned today:** one honest takeaway.
   - **Watch tomorrow:** one line per bot.
   Make it insightful, not a list of numbers: say WHY each bot moved (which holding or bet drove it, from the state's
   `lots` vs `last_prices`, or the realized rows), tie each move to the bot's rule (`config/strategies.json`), give
   Crystal Ball's biggest wins and losses with the side it took (YES or NO, from the `settle` rows of its
   `ledger/crystal/trades.jsonl`, about 40 lines), and Moonshot's option risk (strike vs price, days to expiry).
   Add an **Odd things and bugs** section when something looks wrong (say it plainly; a real bug also goes into
   `research/BACKLOG.md`), and run `STORE_DIR=../store python -m arena.health 1`.
   Format: the site's renderer only knows `#` headings, `- ` bullets, paragraphs and `**bold**`: no tables, no links,
   and no `**` inside quoted market titles. Name League players by nickname only.
3. Tuning follows the one rule in CLAUDE.md ("Strategy autonomy" and "Cadence", owner reconfirmed Dec 21): only on Fridays (see below), never the benchmark, and every change logged in `reports/CHANGELOG.md` with the reason. Big and structural changes to Claude-owned bots are Claude's call when a backtest supports them and they stay inside the bot's charter; they don't need a proposal. Changes to season rules, fees, margin, taxes or scoring always do (the season freeze test enforces that).
4. Commit and push. The next tick publishes the report to the dashboard.

## Practice run (before Jan 4)
The nightly runs this skill for the practice run on every NYSE trading day before Season 1 (seasons `rehearsal`
and `family-practice` in `site/summary.json`), first and kept short, so a report never lapses.
- Same file name (`reports/YYYY-MM-DD.md`, the day traded) and the same sections, but the Headline starts with
  "Practice day N:" and the first paragraph says plainly that this is the practice run, that nothing counts, and
  that every account resets to $100,000 when Season 1 and The League start on Jan 4.
- Lead with what practice is for: anything that traded differently from its charter or looks broken goes in
  "Odd things and bugs" and the backlog.
- Friday tuning follows the same cadence as during a season.
- No report on days the stock market was closed (weekends, Dec 25, Jan 1).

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
- Update the words users read for every bot you changed, in the tuning commit (checklist below). Friday is also
  when `thoughts` in `reports/bot_notes.json` get their weekly refresh for every bot.

## Update the words users read (same commit as the strategy change)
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
- [ ] Docs: the competitor table in `docs/ARCHITECTURE.md`, and `README.md` if it describes the bot.
- [ ] No backtest dollar figures or percentages in these texts unless pulled from data (they change nightly; the
      Bots tab shows them from `data/backtest/results.json`). A setting's number in the text must match the setting.
- [ ] `python -m pytest -q tests/test_strategy_text.py` passes, and the bot's profile looks right at phone width
      (`CHROMIUM_PATH=... python scripts/ui_smoke.py`). No em dashes.

## League ideas (last week of each month, and before Jan 4)
For each League player, write 2 or 3 ideas for their next monthly change into `reports/league_ideas.json`
under `players.<id>` (`p01`...; never a nickname or name in the repo): `{"updated": "YYYY-MM-DD", "ideas": [...]}`.
Base them on their actual holdings and results: what drove gains or losses, concentration, how their safety net
behaved, what the bots and market did. Each idea is one or two plain, kid-friendly sentences, ideally with a
backtest number (`python -m arena.recipe --json ...`). Suggestions only, never pushy, never a promise; no em dashes.
