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
4. Commit, then push with `scripts/ship.sh` (all checks, rebase, push; nothing goes out if one fails; never push to `live`: CI
   promotes it). The website redeploys within a few minutes.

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
- Run `STORE_DIR=../store python -m arena.overlap rehearsal` before Jan 4 (the practice run; the default `season-1`
  has no accounts yet and always prints "All bots distinct"), `STORE_DIR=../store python -m arena.overlap` (Season 1) from Jan 4: no two bots may overlap more than 50%. If they do, pull the one
  that drifted back toward its own charter.
- Log every change and its reason in `reports/CHANGELOG.md`, and mention it in the report in plain words.
- Update the words users read for every bot you changed, in the tuning commit (the checklist "Update the words users read" in `arena-builder`). Friday is also
  when `thoughts` in `reports/bot_notes.json` get their weekly refresh for every bot.

## League ideas (last week of each month, and before Jan 4)
For each League player, write 2 or 3 ideas for their next monthly change into `reports/league_ideas.json`
under `players.<id>` (`p01`...; never a nickname or name in the repo): `{"updated": "YYYY-MM-DD", "ideas": [...]}`.
Base them on their actual holdings and results: what drove gains or losses, concentration, how their safety net
behaved, what the bots and market did. Each idea is one or two plain, kid-friendly sentences, ideally with a
backtest number (`python -m arena.recipe --json ...`). Suggestions only, never pushy, never a promise; no em dashes.
An idea can also be `{"text": "...", "what_if": "With it: made money in 74% of past 3-month stretches, typical $104,100 (now 72%, $103,750)."}`: the card shows the what-if line under the idea.

## League player profiles (every Friday, and when a player joins or changes)
`reports/league_profiles.json` (owner, Dec 26) holds each player's profile under `players.<id>`: `style` (one line
on how they play), `intro` (the message that introduced them in the family chat, in their own voice) and
`latest` (`{"date": "YYYY-MM-DD", "text": "..."}`), shown in the player's popup and on their League card.
- Every Friday with the weekly report, rewrite each player's `latest`: one or two sentences on how their week went
  and why (what moved their holdings, their stop or rebalance, how they stand vs the S&P 500), in the spirit of
  their intro's voice (a vampire feeding on swings, the Halo rule), kind to everyone and never mocking a loss.
- Keep `intro` as the family wrote it; edit it only when the owner sends a new one. A new player gets a profile in
  the same commit that adds them to `config/league_roster.json` (`intro` null until the owner sends a message).
- Ids only as keys, nicknames only in text, no em dashes; the private-words guard checks this file.

## Weekly family-chat summary (every Saturday morning; first one Jan 2 for practice week)
The owner pastes this into the family chat, so it has to be fun to read on a phone. Owner, Dec 26: "fun, witty".
1. Numbers: `python -m arena.weekly_league --site ../store/site --season family-league --bots season-1` (in
   practice: `--season family-practice --bots rehearsal`). Ids only; read nicknames, emblems, taglines, rule names
   and sign-offs from `reports/league_profiles.json`, and the storylines from `reports/family/storylines.json`.
2. Write 200 to 300 words in this order, short lines, emoji welcome:
   - a punny headline about the week's big story ("💎 Blinged Up strikes silver");
   - the podium (🥇🥈🥉) with each player's week and rank moves (▲2), then one line for everyone else, so nobody is
     left out;
   - the top mover and why, in their own voice (the vampire feeds, the Halo Rule, Bench it. Do better.);
   - the rivalry: Hype Hunter vs The Kneecapper (who collected this week), plus any closest race;
   - stop of the week: a rule that fired and what happened next (skip if none);
   - bots corner: one line on the best and worst AI bot of the week;
   - learn one thing: a term or idea the week showed, in one sentence;
   - a teaser for next week (a Fed day, a change window, a race to watch) and a sign-off.
3. Tone: witty and warm, a sports-desk voice. Kind to everyone: tease a strategy, never a person, and never mock a
   loss (a bad week is "a rough week for the jewelry box", not a joke at someone's expense). No real-money advice,
   nicknames only, no em dashes, no real names, schools or towns. Numbers rounded and right.
4. Save it as `reports/family/YYYY-MM-DD.md` (the Saturday's date; the private-words guard checks it), update
   `reports/family/storylines.json` (streaks, comebacks, firsts, rivalry score: a few lines, ids as keys), and put
   the text on the owner's private League page as `messages/latest` ({"date", "text"}) so its Copy button has it.
5. Put the punny headline in `reports/league_week.json` under the season id (`{"family-league": {"date":
   "YYYY-MM-DD", "headline": "..."}}`): it leads the "This week in The League" card on the public League tab for
   8 days (nicknames only, under 200 characters).
