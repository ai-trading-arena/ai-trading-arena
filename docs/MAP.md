# Map: what is where

Every place the arena shows something, where its facts come from, and who keeps it current. When something
changes, the table "When X changes, update all of these" says every place it must reach, so the owner never has to
check consistency by hand. `tests/test_map.py` checks the parts a test can reach; the nightly session checks the
private pages (arena-nightly, step 7b).

Private pages are found by title among the owner's own claude.ai artifacts. Their links never go in this repo.

## Public: anyone can see

| Where | What it shows | Built from | Kept current by |
|---|---|---|---|
| Website, Leaderboard tab | The Championship Cup (points per team, since-yesterday chips, Claude's take, the cup board with every team's entries), the live light, today's headline, standings, latest moves | `data/summary.json`, `data/moves.json` (latest moves, since Jan 1), `data/rivals.json`, `data/rivals_history.json` | Every trading update (`arena/site.py`), Pages redeploys |
| Website, Bots tab | Each bot's page: chart, holdings, trades, rules in plain words (Insights box), notes, change log | `data/<season>/<bot>.json`, `data/bot_changes.json`, `config/personalities.json`, `reports/bot_notes.json`, `config/charters.json` | Trading updates; text changes ship with each strategy change |
| Website, The League tab | Family players' standings, cards, race replay, "This week in The League" | `data/summary.json` (League seasons), `config/league_roster.json`, `reports/league_profiles.json` | Trading updates; roster commits |
| Website, Learn tab | Lessons (bold bets, prediction markets), glossary, the Season 1 preview | `data/summary.json`, `data/preview.json`, `data/backtest.json` | Nightly backtest, site build |
| Website, About tab | How it works, system status, practice wrap-up | `data/status.json`, `data/practice_wrapup.json` | Every update's self-check (`arena/monitor.py`) |
| Our scoreboard file | What the rivals read: values, buckets, daily curves, `cup_entry` (team Opus Capital, roster, fill model) | `data/summary.json` | Every trading update |
| Family card (Saturdays) | The week's standings picture and caption | `data/family/latest.png`, `latest.txt` (`scripts/family_card.py`) | Family card workflow |
| Monthly work card | Every bot's month, the scorecard, what Claude changed (new bots and new engines by name, from `bot_changes.json`), and in a practice month what's next (bots joining the real race, from the season file) | `data/work/latest.*` | First-Saturday run of `family-card.yml` (`scripts/family_card.py --work`) |
| GitHub repo | Code, `reports/CHANGELOG.md`, `research/`, daily reports, docs | `main` branch | Every commit (`scripts/ship.sh`) |

The rivals can read everything public, our changelog included. Game plans go only in the private war room.

## Private: the owner only (claude.ai pages, found by title)

| Page | What it holds | Fed by | Kept current by |
|---|---|---|---|
| "Opus Capital war room" (Data dashboard; its artifact title currently reads "Season facts") | Cup score by team, head to head per cup, our roster, scouting on every rival bot, insights, threats, ideas, decisions | `scripts/warroom_data.py` on the data branch (six CSVs) plus `.warroom/notes.csv` written by Claude | Nightly step 7b (skill arena-rivalry); also after any rivalry change |
| "The League" | League roster with nicknames, standings, the family-chat message (`messages/latest`), report cards, family picks and results | Data branch standings joined with its own roster | Nightly step 8; League picker session |
| "Control room" | Proposals for the owner to approve, the weekly health check | Reviewer and nightly sessions | Daily review; Fridays |
| "Mix lab" | Try-a-mix tool with monthly prices | `site.recipe_prices` | Monthly (1st) |
| "Arena setup checklist" | One-time setup steps from Dec 20 | Static | Not updated |

Other private places: the League picker session (a separate Claude session that turns family wishes into entries;
skill league-picker), GitHub Secrets (keys, private words; never shown), scheduled tasks (watchdog, nightly worker,
backlog worker).

## Outside: other people's sites we read

| Where | What we take | How |
|---|---|---|
| Zero-Day Alpha's scoreboard | Bots, values, buckets, drops | `config/rivals.json` `rivals`; fetched server-side by `arena/rivals.py` |
| Osprey's scoreboard | Bots, values, buckets, daily curves | Same; sign-up buckets in `config/rivals.json` as a fallback |
| Yahoo, Alpaca, SEC, Kalshi, Fed/CPI calendars | Prices, quotes, insider buys, prediction markets, event dates | Data fetchers in `scripts/` and `arena/` (read-only) |

## On the site: where every bot and player appears
Check all of these after adding, renaming or re-bucketing a bot or a player (owner, Jan 1). `scripts/ui_smoke.py`
fails if a Season 1 bot is missing from the cup cards, the value chart legend or the bot picker, or a
League player from the standings.
- **Leaderboard:** the Cup scoreboard (since-yesterday chips; on the right, Claude's take: the daily report's headline
  and key points) and the cup board (one summary line per cup with leader, margin, our best vs theirs and our status,
  and every team's entries always shown under it, the points-winning cell highlighted, who joins at the opening bell),
  "Opus Capital's bots, by cup" cards (fixed grid) and the "not in the cup" list, the value chart and its legend, latest
  moves (cup bots first, the rest folded; filter chips), Bot of the week and the award race (results only), the full
  daily report (folded, at the bottom).
- **Bots tab:** the bot picker and each bot's page (Insights box, holdings or planned mix, backtest, change log).
- **The League tab:** the standings (players who haven't traded yet listed, unranked), player cards (profile intro,
  labels, rule, latest, planned mix), "Everyone's money over time" (one row per player with the S&P 500), category
  crowns, the hit list, the award race, "This week in The League".
- **Learn and About:** lessons and the quiz that name bots, About's bot list, the Season 1 preview (from the nightly
  backtest and odds).
- **Opening morning:** `scripts/opening_look.py` shows the Leaderboard, The League and every bot's page as they will be on the next trading day (run it
  before a season starts; see the arena-season skill).
- **Images and cards:** `dashboard/og.png` (`scripts/make_og.py`), the Saturday family card, the monthly work card
  (rows, the change line and "What's next"; `tests/test_family_card.py` checks a new bot shows up in each).
- **Private:** the war room, The League page (roster, `BOTS` picks list, family message), the cup declaration draft.
During the practice run, a Season 1 bot that isn't in it shows as "joins Jan 4" everywhere above.

## When X changes, update all of these

| Change | Every place it must reach |
|---|---|
| A rival team joins, leaves or renames | `config/rivals.json`; arena-rivalry skill (its description and "Teams"); this map; war room page (team order, team emoji, scouting text) and its notes; nightly battle note. The public Rivals panel and cup follow the config. |
| A bot's goal, name or bucket | `config/seasons/season-1.json`; `config/charters.json`; `config/personalities.json`; `reports/bot_notes.json`; `docs/ARCHITECTURE.md` Season 1 table; strategy `_doc` text; `config/rivals.json` buckets (bucket changes only before Jan 3); war room notes and data; The League page's bot list (names and goals); the League picker session (tell it); the latest daily report and diary the site shows; `data/backtest/*.json` names (rebuilt nightly); `reports/CHANGELOG.md` |
| A bot's strategy | The strategy config and code; personalities, bot notes, Insights sentences, Learn cards (skill arena-builder, "Update the words users read"); CHANGELOG; war room notes if it changes a cup |
| A League player joins or changes recipe | arena-season step 4b checklist (symbols, roster, profile, colors, The League page, family card, reply to the picker session) |
| A cost, fee, margin or tax rule (owner only) | `config/arena.json`; `arena.freeze`; docs/FAMILY.md "the fine print"; docs/ARCHITECTURE.md; the rivals' config pin (needs all teams' agreement); research notes that quote costs |
| A season's dates or rules (owner only) | `config/seasons/*.json`; `arena.freeze --approve`; docs; family text; scheduled tasks dated to it |
| A new private page | This map (title, purpose, who updates it); the skill that updates it |

## Done means seen live
A visible change is finished only when the live site shows it: after CI promotes `live` and the next website
build or trading update runs, read `https://ai-trading-arena.github.io/ai-trading-arena/data/summary.json` and
`data/rivals.json` (or screenshot the page) and confirm. Until then, tell the owner when it will show, not that it
is done. (Dec 31: the renames were on main but the cup showed old names for an hour.)

## Checks that keep it honest

- `tests/test_map.py`: charter goals match Season 1; the ARCHITECTURE table lists every bot with its goal; the
  rivalry skill and this map name exactly the current teams; this map lists every private page the skills use and
  holds no private links; no retired bot name (Aggressive, Steady, Cautious, Claude's Pick) shows in what users
  read except as history.
- `tests/test_strategy_text.py`: bot text has no stale dollar figures and is updated with strategy changes.
- `arena.roster_check`, `arena.freeze`, `arena.overlap`: the League roster, season rules and bot distinctness.
- Nightly step 7b: the war room's team list matches `config/rivals.json`, and every rival bot has a scouting note.
- Nightly step 8: The League page's bot list (names and goals for the family picks) matches the Season 1 file.
