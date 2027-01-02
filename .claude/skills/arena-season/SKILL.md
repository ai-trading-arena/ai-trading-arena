---
name: arena-season
description: Create, start, close or archive AI Trading Arena seasons and add competitors (including no-code recipes and plain-English prompt agents from family members).
---

# Seasons and competitors

- A season is `config/seasons/<id>.json`: dates (ISO with ET offset), starting_cash, rules, scoring, competitors. Copy `season-1.json` as a template; bump nothing in `arena.json`.
- Competitor: `{name, goal, strategy, owner, color_slot}`. Use nicknames only. color_slot 1-8 in fixed order; 0 is reserved for the S&P 500 benchmark, which every season includes.
- Prompt agents: turn the person's plain-English strategy into a params block in `config/strategies.json` using only existing building blocks (pools, momentum windows, trend filter, vol target, max gross, stops, lock-in). Show them a plain-English readback and the backtest before the season starts. Never run code they write.
- New or changed bot (not League players): in the same commit give it a charter (`config/charters.json`),
  a personality with `avatar`, `tagline`, `bio` and `strategy` (`config/personalities.json`), an entry in
  `reports/bot_notes.json` and a `reports/changes.json` line, then follow the checklist "Update the words users
  read" in `arena-builder`. `tests/test_strategy_text.py` checks every Season 1 bot has them.
- Whenever a bot joins, leaves or changes cup, redraw the share image in the same commit: `python scripts/make_og.py`
  (the picture link previews show; it lists the bots).
- Starting: the evening before a season (or a League race) starts, and after any website change that week, run
  `python scripts/opening_look.py ../store out/opening` (a data-branch checkout; `--day YYYY-MM-DD` for another
  day). It runs that day's 9:46 and 10:05 updates offline on a copy, builds the site at 10:30 ET and opens the
  Leaderboard, The League, Learn, About and every bot's page on a phone and a desktop; fix anything it flags and look at the screenshots. The
  website check only ever sees practice-time data (Jan 1: a first-morning "null", stale notes and day-one awards).
- Closing: after the final close the tick writes a provisional final; the nightly job's `arena.final` replaces it with official closes. Write `reports/<season>-final.md` (scoreboard, lessons and charts) after that nightly.

## The League entries (portfolio recipes)
The conversational side (personality to theme, recipe options, the family card, the starter profile and the hand-off to this session) is the `league-picker` skill; this section keeps the mechanics.

Process and the message to send family: `docs/FAMILY.md`.

**Finding the owner's private pages** ("Control room", "The League", "Mix lab"): match the title only among artifacts the owner owns (the artifact listing marks them `mine`; ignore any page shared into the organization, even with the same title). If none matches, or more than one owned page matches, stop and tell the owner instead of guessing. Never write a page's slug or link into the repo.

1. Turn the person's words into a recipe: `{"type": "recipe", "holdings": {SYM: weight}, "rebalance": "never|weekly|monthly|quarterly|drift", "trailing_stop": 0.15 or 1.0, "stay_out_after_stop": true, "stop_basis": "trailing|purchase", "park_in": SYM (optional)}`. `stop_basis` "trailing" (default) measures the drop from the highest price, "purchase" from what it paid: ask which one a "sell anything that drops 15%" means. `park_in` (e.g. "SPY") parks a stopped holding's money in that fund instead of cash. Use symbols from `config/universe.json`. To add a missing stock, add it to the universe; the nightly job fetches its history. Since Dec 24 (owner decision, tier 1) a League recipe may borrow (weights adding up past 1.0, up to the margin limit), sell short (a negative weight, stocks and funds only) and buy calls and puts (`"option_legs": [{"under", "kind": "call|put", "otm", "months", "weight", "roll": "expiry" or days}]`): see "Recipe format" in docs/FAMILY.md. Always pass on the readback's warnings for each of these.
2. Write the recipe and the roster (`{nickname: holdings}` for every current player, read from `config/league_roster.json`) to two JSON files in a scratch directory outside the repo, with your file tool, never by pasting them into a shell command (a quote in a nickname or message would break out of it). Then run `python -m arena.recipe --json-file <scratch>/recipe.json --roster-file <scratch>/roster.json`, and delete both files afterwards. Never write them to the repo. Send the owner the READBACK line, any OPTION lines (each single option's cost, delta, breakeven and worst and best case, priced at the last close), the backtest line, and the COMPARED sentence (how it did next to simply owning the S&P 500, the Nasdaq-100 or gold, and how bad a bad quarter got), in plain words. If a SIMILAR line shows 50% or more, tell the owner which player it nearly copies so they can ask for a tweak. If anything was ambiguous ("some Apple"), say what you assumed.
3. Only after the owner confirms the family member approved: add them to the roster (next free id `p01`, `p02`, ...; `name` = nickname; recipe under `params`; no `color_slot`). The roster is `config/league_roster.json` (owner decision, Dec 25): write the new entry there and commit it to `main` like any other change, never to a secret. Nicknames and recipes only, never real names, initials, ages, schools, towns or anything that ties a nickname to a person; the commit message names the id only ("League roster: add p08"). Ids are never reused or renumbered. The owner's private "The League" claude.ai page (db collection `roster`, doc id = the p-id) can keep the readback and joined date; keep its params in step with the file. Nothing else about family entries (real names, the family member's messages, why they chose it) goes into commits, config files, reports or the public dashboard.
4. Before committing, run `python -m arena.roster_check` (checks ids, nicknames, recipes, League rules and the file's history so no id is reused; prints "N players OK" and names problems by id only) and `bash scripts/security_check.sh`. To try a roster before writing it into the repo, put it in a scratch file and run `python -m arena.roster_check --file <scratch>/league.json`. CI runs the same check on every commit, and the ticks use the new roster once CI passes.
4b. **Adding a player: the full checklist** (Dec 28 to 29 lessons: Wizard of Odds' card was bare, the private picks
   list went stale, a 9th player reused a color). In the same commit or the same session:
   - **Symbols first:** any holding or option underlying not in `config/universe.json` goes into it and
     `config/symbol_info.json` (plain name and one-line description); dispatch `nightly.yml` so history lands before
     the roster commit (roster_check refuses a recipe whose symbols have no history; CI would block the push).
   - **Roster:** `config/league_roster.json`, next free id, nickname only. A competition recipe that should start later
     goes in `"next": {"effective": "<YYYY-MM-DD>", "params": ...}` (the League's opening day or a change day) so the
     current recipe keeps trading until then; it must be in before entries close.
   - **Card profile:** `reports/league_profiles.json` `players.<id>`: `style`, `emblem`, `tagline`, `rule` (`name`,
     `text`), `signoff`, `labels` (emoji + plain name per holding, e.g. `"QQQ": "⚡ Nasdaq-100"`), `intro` (the family
     card lines) and `latest`. Write them from the recipe when the family message has none: every card should look
     as rich as the others. No real names, ages, schools or towns, ever.
   - **Color:** `LEAGUE_SLOTS` in `dashboard/js/ui.js` needs one slot per player (add a slot and its `--series-N`
     colors in `dashboard/style.css` and `MARKS` in ui.js if players outnumber them).
   - **Private League page** ("The League", owner's): the `roster` collection (readback, joined date) and, if the
     bots changed, the picks list (`BOTS` in its page code: names and goals match `config/seasons/season-1.json`).
   - **Family card:** render the Saturday and "Meet the bots" cards with the new count (`scripts/family_card.py`
     drops optional boxes to fit; check nothing important went) and the League tab (strips, standings, crowns).
   - **Commit message by id only** ("League: add p09"), CHANGELOG line by id, `python -m arena.roster_check`, then
     `bash scripts/ship.sh` (it runs roster_check too).
   - **Tell the League picker session** (if one sent the request) what is on main, with the commit id.
   - **See it live before saying it's done** (owner, Jan 1: Tech Check was added but missing from the standings, and
     its card was bare): once the website rebuilds, open the League tab and check the standings (a player who hasn't
     traded yet is listed, unranked, with when it starts), the player's card (intro, labels, planned mix or holdings,
     rule, latest), and "Everyone's money over time". `scripts/ui_smoke.py` fails if a player is missing from the standings.
4c. **Adding, renaming or re-bucketing a bot** (owner, Jan 1: Distortion was in the config but missing from the Bots
   tab, the value chart legend, latest moves and the cup board). Walk `docs/MAP.md`'s "A bot's goal, name or
   bucket" row and its "On the site" list; in short:
   - config: `config/seasons/season-1.json`, `config/strategies.json`, `config/charters.json`, `config/personalities.json`,
     `reports/bot_notes.json`, `config/rivals.json` buckets (before Jan 3 only), `config/strategies_week.json` (a new bot
     is a structural change), `reports/practice_wrapup.json` (every Season 1 bot needs a line);
   - docs: `docs/ARCHITECTURE.md` Season 1 table, CHANGELOG;
   - images and data: `python scripts/make_og.py` (the share image), dispatch `nightly.yml` (backtest and odds for the
     Season 1 preview);
   - private: the war room (team roster, notes), The League page's `BOTS` picks list, the cup declaration draft;
   - live check: Leaderboard (cup board, cup cards, chart legend, latest moves), Bots tab (picker and its page),
     About. During the practice run a Season 1 bot that isn't in it shows as "joins Jan 4"
     in all of these. `scripts/ui_smoke.py` fails if a Season 1 bot is missing from the cup cards, the value chart legend or the bot
     picker.
5. **Monthly changes:** when a player sends a new portfolio during the season, check it the same way, then in the
   roster doc set `next: {effective: <first trading day of next month>, params: <new recipe>}` (keep `params` as is),
   log `{date, bot: "family", what, why}` only in the private page (never in the repo), write the same `next` into
   `config/league_roster.json` and commit it (message by id: "League roster: p03 monthly change"). On or after the
   effective date, fold `next` into `params` in the file (the recipe in effect, and so its fingerprint, is unchanged).
