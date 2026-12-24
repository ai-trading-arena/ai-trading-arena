# Runbook: what to do when something goes wrong

For the owner and for future Claude sessions. Plain steps, newest setup as of Dec 22, 2026. Everything here is
simulated money; nothing on this page can move real money.

## (a) A tick or CI run fails

- **Where to look:** the repo's Actions tab on GitHub. A failed run has a red mark; open it and the failing step
  shows the error. The `Trading tick` workflow is the bots; `CI` is the checks on every push to `main`. Failure
  emails from GitHub point at the same runs.
- **The bots keep running.** Ticks run the code on the `live` branch, which CI moves forward only after every
  check passes on `main`. A broken push to `main` stops at CI; the bots keep trading on the last good version.
- **Why did it fail:** the run log in Actions. For ticks, the data branch also keeps a run log with each update's
  warnings, and `STORE_DIR=../store python -m arena.health 1` sums up the last day ("Healthy" or "Needs a look"
  with the reason). The dashboard footer lists the latest warnings, and a red banner appears if updates are late.
- **What to do:** fix on `main` and push. CI promotes the fix to `live` once it passes. One missed tick is fine:
  the next one catches up.
- **CI red at `live-data-check`:** the new code broke on a copy of the real data; see section (j).
- **CI red at `workflow-lint`:** a workflow file has an error actionlint found (the log names the file and line).
  Fix it on main at once: `tick.yml` and `heartbeat.yml` run from main as soon as they are pushed, so a broken one
  can stop ticks before CI finishes. Revert the commit if the fix isn't obvious.

## (b) A state file is lost or corrupted

- State files (each bot's cash and holdings) live on the `data` branch. The trade ledgers next to them are
  append-only, so they are the record of truth.
- **Check:** `git worktree add ../store data`, then `STORE_DIR=../store python -m arena.replay`. It rebuilds every
  account from its ledger and compares with the state file. It prints "every account matches its ledger", or
  lists what differs and exits with an error.
- **Restore:** the data branch keeps every version in git history. Find the last good one with
  `git -C ../store log -- seasons/<season>/state/<bot>.json`, restore it with
  `git -C ../store checkout <commit> -- seasons/<season>/state/<bot>.json`, run the replay check again, then
  commit and push the data branch. Pause the tick workflow while you do this so it doesn't write at the same time.

## (c) The scheduled Claude session stops working

- The nightly run and the early-morning backlog run are two scheduled tasks on the owner's claude.ai account.
  Both send their instructions into one standing "scheduled worker" session that has this repo attached, so it
  can push.
- **Signs:** no "Claude's Pick for ..." commit for a night or more, no new lines in `reports/CHANGELOG.md`, or the
  dashboard shows an old pick date.
- **Fix:** start a new claude.ai Claude Code session with this repo attached, give it the same title, then open
  the two scheduled tasks (claude.ai, Routines) and point both at the new session. Archive the old one.
- **Meanwhile:** trading never depends on these sessions. Claude's Pick keeps following its last pick for up to 5 days;
  after 5 days without a new pick it keeps what it holds and skips trading (warning "Claude's Pick held: no fresh pick").

## (d) Roll back a bad release

- On `main`: `git revert <bad commit>` (or several), run `scripts/security_check.sh`, push.
- CI checks the revert and promotes it to `live`, and the next tick runs it. Never force-push `main` or `live`.
- If the bad release already traded, the trades stay in the ledgers (they're the record). Fix forward from there.

## (e) The private-words guard blocks a publish

- The guard found a real name, school or town in something about to go public. It never says which word, on
  purpose.
- Most likely a League nickname. Change that player's nickname on the private "The League" page, click
  **Copy secret value** there, and update the `FAMILY_LEAGUE` secret (Settings, Secrets and variables, Actions).
  The next run publishes again.
- If it's not a nickname, look at what changed in that run (a report, a reason, a news line) and reword it.
  Never weaken the guard or edit `PRIVATE_WORDS` to get past it.

## (f) A season rule must change mid-season

- Only the owner can approve this (fees, margin, taxes, starting cash, scoring, season rules or dates).
- After the owner says yes: make the change, then run `python -m arena.freeze --approve 'reason'` (add a season
  id to limit it to one season). That records the new fingerprint; without it the season freeze test fails and
  CI won't promote the change. Log the change and the owner's reason in `reports/CHANGELOG.md`.

## (g) Alpaca, Kalshi, Yahoo or GitHub is down

- **Alpaca (prices):** ticks fall back to Yahoo prices, about 15 minutes behind. The dashboard footer says
  "Yahoo (backup, Alpaca was down)". If a bot has no price for a holding, it sits out that update instead of
  trading blind. If no source has prices, nobody trades that update.
- **Alpaca (nightly price history):** the nightly takes the latest 10 trading days of stocks and funds from Alpaca and
  the long history from Yahoo. If Alpaca fails or lacks a symbol or day, Yahoo's bars are kept and the run log
  says so ("using Yahoo"); the nightly never fails over it. The line `prices: Alpaca N symbols for the last 10 days,
  Yahoo M; K close differences over 0.5%` sums it up. A close-difference warning names the symbol, day and both
  closes: one or two now and then is a late correction in one source; many on the same day means a source
  problem worth a look (compare with the exchange's close for that day).
- **Kalshi (prediction markets):** Crystal Ball skips the update and the site shows "Crystal Ball skipped this
  update: prediction-market data problem". The other bots are not affected.
- **Short hiccups heal inside the update** (Dec 24): Alpaca is asked again once before Yahoo takes over, and Kalshi
  is asked again on a server error or timeout, as long as the update's 4-minute budget allows.
- **GitHub hiccups don't fail the update:** fetching main's content tries 3 times and then uses the live branch's
  copies (warning "could not fetch main's content"); the insider download tries 3 times and then keeps what it
  had, so Whale Watcher waits (warning "insider data didn't download"; normal for one update around 8:45 PM ET,
  when the nightly replaces that file); `pip install` tries twice.
- **A bad price file from the nightly** (warning "data/history/X.csv from main ..., so this update keeps the live
  copy"): the bots trade on the live branch's copy of that file, which lacks the newest day. Look at the nightly
  run that wrote it and rerun the nightly (or fix the file on main). The warning stops once main's copy is good.
- **Yahoo down at night:** the nightly's price step fails and the bots decide on the last good closes (a warning
  after 4 days). Rerun `nightly.yml` once Yahoo is back.
- **Nothing to do** otherwise. All recover on their own at a later update. The nightly health check says "Needs a look"
  when Alpaca was down; if Crystal Ball keeps skipping for days, check the `kalshi.yml` run logs in Actions.

## (h) Monitoring: what the alerts mean

- **One check for everything:** `python -m arena.monitor` (with `STORE_DIR=../store`) prints one line per part of the
  arena, worst first. **FAIL** means something is broken now (bots not trading, data not updating). **WARN** means
  worth a look today; most fix themselves within the hour. **OK** is fine. It checks: the nightly health verdict for the
  last 24 hours, the newest save on the data branch (3 hours in market hours, 6 otherwise), when the last trading update
  ran, that every bot made today's decision (a green tick can still trade nothing), Crystal Ball's skipped scans and
  unsettled bets, that every account matches its trade ledger, official final results once a season ends, the
  website's data, the price history, the event calendar, the backtest, Claude's Pick, the changelog (are the
  Claude sessions running), and, given the run and release lists, the latest run of each workflow and the data releases.
- **Who runs it:** the `Arena monitor` workflow every hour (GitHub skips some), and the hourly watchdog session.
- **No emails, on purpose** (owner, Dec 23): the monitor never fails a run. Claude's scheduled checks (the hourly
  watchdog and, through Jan 8, the 9:55 AM morning check) run it and fix what it finds; you hear from them only when
  something truly needs you (a secret only you can change). To look yourself: Actions, "Arena monitor", latest run.
- **What each line means and the fix Claude applies (or you can):**
  - *Health check (last 24 hours): Needs a look*: the same verdict the nightly session reads; the line says why
    (missed or slow updates, Alpaca down, accounts that don't match their ledgers).
  - *Data branch: nothing saved for ...*: ticks aren't saving: section (a).
  - *Crystal Ball: skipped N of its M scans today*: Kalshi trouble, section (g). Nothing to do unless it lasts days.
  - *Nightly job: no successful run since ...*: Actions, "Nightly data and backtest", Run workflow.
  - *Trading updates: the last one ran ... ago*: Actions, "Market-day heartbeat", Run workflow. Then section (a).
  - *Bots that missed a whole day's decision*: the bot sat out a full trading day. The latest update's warnings say
    why (no price, no fresh pick, insider data). Usually Claude fixes it the next night; if it is The League, check
    the FAMILY_LEAGUE secret (section e and the roster check).
  - *The League: the player list could not be read*: update FAMILY_LEAGUE with the League page's
    "Copy secret value" button, then run "Roster check".
  - *The League: entries are closed, so these players sit out*: section (i).
  - *Books: accounts no longer match their trade ledgers*: section (b).
  - *Price history* or *Actions: the latest 'Nightly data and backtest' run failed*: Actions, "Nightly data and
    backtest", Run workflow. If it fails again, the watchdog session looks at the log.
  - *Claude's Pick ... missed ... nights* or *Claude sessions: nothing logged*: the scheduled Claude session is
    not running: section (c). Trading carries on; Claude's Pick holds what it has.
  - *Website: ... behind*: the site didn't redeploy. Actions, "Publish dashboard", Run workflow.
  - *Final results: ... no official final yet*: Actions, "Nightly data and backtest", Run workflow (it saves them).
  - *Whale Watcher data* or *Crystal Ball history*: Actions, the matching data workflow, Run workflow.
  - *Family card: no successful run this Saturday*: Actions, "Family card (Saturday)", Run workflow.
- **Nothing here can move money.** The monitor only reads.

## (i) Entries closed: a late player or an off-window recipe change

- After Jan 2 the run log, the monitor and the Roster check say "p07 joined after entries closed" or "p03 changed its
  recipe outside the monthly change window", by id. That player sits out; everyone else trades as before.
- A mistake in the secret (wrong recipe pasted, an id renumbered): put it back with the League page's
  **Copy secret value** button, then run "Roster check". The player trades again at the next update.
- A monthly change: put the new recipe in the player's `"next"` with `"effective"` set to the next change day
  (Feb 1 or Mar 1, `rules.change_days` in `config/seasons/family-league.json`), any time up to that day.
- On purpose (you want to let a late player in, or accept a change now): the Roster check's PROBLEM line ends with
  a line like `{"id": "p07", "recipe": "1a2b3c4d5e6f7a8b"}`. Ask Claude to add it to `"entries_overrides"` in
  `config/seasons/family-league.json` and push to `main`; the ticks pick it up once CI passes (a few minutes).
  It accepts that player with that exact recipe only. No freeze approval is needed: overrides aren't a season rule.

## (j) The release check blocks a release

- **What it is:** CI's `live-data-check` job, on every push to `main` (owner-accepted after the Dec 23 outage, when a
  guard change passed every test and then failed every tick on the real data for 30 minutes). Before `promote` moves
  `live`, it runs one full trading update with the new code on a **copy** of the real `data` branch, set up exactly
  like a tick (same secrets, content from main, insider data, price cache), through `scripts/tick_update.sh`, the
  same update-and-guard script `tick.yml` runs. Then it checks every account's books against its ledger and that the
  website files were written. It never commits or pushes; the copy is thrown away.
- **It blocks (`live` stays on its current code, the bots keep trading) when the new code is at fault:** the update
  crashed or no bot could save, a bot hit an error the last real update didn't have, the site build failed, the
  private-words guard still blocked after hiding, a book stopped matching its ledger, or the update ran past 7
  minutes (a real tick is killed at 8).
- **It only warns** when an outside source is down (Kalshi, Yahoo, Alpaca, a rival's site: connection errors,
  timeouts, HTTP errors, no prices), and for problems already in the live data before this update (a bot error the
  last real update also had, books already off). Warnings never stop a release.
- **What to do:** open the failed CI run, step "One trading update on a copy of the real data". The `::error::` lines
  say what broke (bots by name, League players by id only). Reproduce locally with `git worktree add ../store data`,
  then `python scripts/release_check.py ../store` (it works on a copy; add the secrets as env variables to match).
  Fix on `main` and push; the next CI run checks again. If it looks like an outside hiccup that slipped through
  (an error from a site we read), use "Re-run failed jobs" once. Never push to `live` by hand to get around it.
- **Three passes, each on its own fresh copy (Dec 24, arch review finding 4):**
  1. **Real time:** the update at whatever time CI runs, with live quotes. Pushes mostly land at night, so this is
     usually a crypto-and-settlement update with the site build (it still exercises the guard, the books and the
     site on the real data).
  2. **Next trading day, 9:46 ET, offline:** every bot's daily decision, Moonshot's options (against a made-up
     listed chain) and the League recipes.
  3. **Next trading day, 10:05 ET, offline:** the same plus Crystal Ball's market scan.

  Passes 2 and 3 use the dress rehearsal's offline tick (`scripts/dry_run.py --at`, through `ARENA_DRY_RUN_AT`):
  quotes are the last daily close, Kalshi markets are a small sample, and rivals, Alpaca and the option chain are
  never called, so an outside service can't make them flaky. They get the League roster and the private words,
  like the tick. "Next trading day" is always after today, so a check at 9 PM and one at 11 AM test the same
  morning. The same rules block (crash, guard still blocking, new book mismatch, missing site file, a new bot
  error) and the same rules warn; a pass that runs past 3 minutes blocks (it calls nothing outside, so that is a
  hang). An `::error::` line from these passes is labelled with the date, the time and "(offline)".
- **Reproduce one market pass** on your copy: `ARENA_DRY_RUN_AT=2026-12-28T09:46 scripts/tick_update.sh <copy>`
  (never on the real store). Together the passes add about a minute to the job (each is one process start, the
  price panel from the cache and a few seconds of engine time); the job's limit is 16 minutes.
## Reset rehearsal (run Dec 30, and again after any risky change before Jan 4)

- **What it is:** a practice run of the switch from practice to Season 1 (Dec 31 close, the Jan 1-3 holiday and
  weekend, Jan 4 opening day and that night's official finals, Jan 5 morning) on a **copy** of the real data branch,
  with today's code and a fake clock. Nothing is published, nothing is pushed, and the real data is never written.
  No network: prices are made-up days added to a copy of the price history, prediction markets are made-up samples.
- **How:** `git fetch origin data && git worktree add ../store origin/data` (or `git -C ../store pull` if it's there),
  then `python scripts/reset_rehearsal.py --from-store ../store`. About a minute. Add `--keep /tmp/reset` to keep the
  copy for a look afterwards. Without the FAMILY_LEAGUE secret it uses a stand-in roster: the same player ids and
  recipes, made-up nicknames. With PRIVATE_WORDS set it also runs the private-words guard.
- **Reading it:** one PASS, FAIL or NOTE line per check, accounts by id only, then a verdict. It exits with an error on
  any FAIL. It checks: Season 1 and The League start at $100,000 on Jan 4 and trade at the first decision; practice
  accounts get official finals and stop trading; practice_record.json freezes with every account and stays frozen;
  every account matches its ledger; no "(hidden)" text; the site builds and the Leaderboard opens on Season 1;
  payouts in the window are paid once (made-up SPY and BIL payouts are added if the price history has none);
  Moonshot's practice option is priced and Season 1 buys a fresh one; Crystal Ball's practice account stops betting
  and Season 1's first bets settle; the League roster check.
- **A FAIL:** fix it on `main` (with a test), let CI promote it, and run the rehearsal again. A FAIL that says the text
  was "already in the live data" is in the data branch itself; it needs a data fix (section b's restore steps,
  or a one-off repair), not only a code fix.

## Opening week checklist (owner, from the Dec 22 readiness audit)

- **Dec 30:** the reset rehearsal (section above) on a fresh copy of the data branch. Every line should say PASS.
- **Dec 22 to Dec 31:** on a couple of market mornings, open GitHub, then Actions, then "Market-day heartbeat". A run should start before about 9:30 AM ET. Every trading tick now also starts a heartbeat if none is running, so one tick getting through is enough. The heartbeat now runs around the clock: a tick every 15 minutes from 9:00 AM to 4:50 PM ET on trading days, every 60 minutes at night, on weekends and holidays (crypto). Each run lasts up to about 5h45m and starts the next one itself, so seeing one run in progress at any hour is normal. If GitHub hasn't started the nightly run by 02:00 UTC (9 PM ET in winter, 10 PM in summer) Tuesday to Saturday, the heartbeat starts it, so a "Nightly data and backtest" run started by workflow_dispatch around then is normal. A scheduled nightly that finishes in seconds with "skipping this late scheduled run" is also normal: the heartbeat already started tonight's run.
- **By the end of Jan 2 (entries close Jan 2, enforced):** update the FAMILY_LEAGUE secret with the League page's "Copy secret value" button, never by hand, and never renumber player ids (p01, p02...). Then run "Trading tick" once from Actions and check it goes green. A typo in the secret no longer stops the bots (the League's players sit out and the run log warns), but fix it the same day. The first trading update after midnight ET records who is in; a player added after that sits out unless you accept it (section (i)).
- **Jan 2, right after updating the secret:** run "Roster check" from Actions. It checks every player's id, nickname and recipe against The League's rules and the private-words list, and names problems by player id only. Fix the secret until it says "N players OK".
- **Jan 3, after the first update of the day:** run "Roster check" once more. It now compares the roster with the record of who is in (a NOTE says if the record isn't written yet) and should still say "N players OK". Run it again after every later change to the secret.
- **Jan 3 evening:** check the latest CI run on main is green (the bots run the last version that passed). No risky changes after Jan 2.
- **Jan 4 about 9:15 AM ET:** Actions, then "Market-day heartbeat", then "Run workflow" as a backup. Harmless if one is already running.
- **Jan 4 after about 8:40 PM ET:** the nightly run should have saved the practice runs' official final results ("Official final results" step).
