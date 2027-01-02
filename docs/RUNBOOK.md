# Runbook: what to do when something goes wrong

For the owner and for future Claude sessions. Plain steps, newest setup as of Dec 22, 2026. Everything here is
simulated money; nothing on this page can move real money.

## (a) A tick or CI run fails

- **Where to look:** the repo's Actions tab on GitHub. A failed run has a red mark; open it and the failing step
  shows the error. The `Trading tick` workflow is the bots; `CI` is the checks on every push to `main`. The
  website's `data/status.json` (section h) says what is wrong in plain words.
- **The bots keep running.** Ticks run the code on the `live` branch, which CI moves forward only after every
  check passes on `main`. A broken push to `main` stops at CI; the bots keep trading on the last good version.
- **Why did it fail:** the run log in Actions. For ticks, the data branch also keeps a run log with each update's
  warnings, and `STORE_DIR=../store python -m arena.health 1` sums up the last day ("Healthy" or "Needs a look"
  with the reason). The dashboard footer lists the latest warnings, and a red banner appears if updates are late.
- **What to do:** fix on `main` and push. CI promotes the fix to `live` once it passes. One missed tick is fine:
  the next one catches up.
- **CI red at `live-data-check`:** the new code broke on a copy of the real data; see section (j).
- **CI red at `workflow-lint`:** a workflow file has an error actionlint found (the log names the file and line).
  Fix it on main. Since Dec 25 the heartbeat starts ticks (and its own hand-off) from `live`, so a broken workflow
  file only reaches the ticks after CI promotes it; the backup schedules still run from main, so fix it promptly
  and revert the commit if the fix isn't obvious.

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
- If the bad release crashes every update, the tick rolls back by itself after the second crash in a row: section (k).

## (e) The private-words guard blocks a publish

- The guard found a real name, school or town in something about to go public. It never says which word, on
  purpose.
- Most likely a League nickname. Ask Claude to change that player's nickname in `config/league_roster.json` and
  commit it (CI's private-words guard and roster check confirm it). The next run publishes again.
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
  when the nightly replaces that file); `pip install` tries twice. Unchanged insider prices come from the Actions
  cache (`insider-prices-<asset id>-<time>`, Dec 24): if Whale Watcher's prices ever look wrong while the release is
  right, delete those cache entries (Actions, Caches) and the next update downloads the tarball again.
- **A bad price file from the nightly** (warning "data/history/X.csv from main ..., so this update keeps the live
  copy"): the bots trade on the live branch's copy of that file, which lacks the newest day. Look at the nightly
  run that wrote it and rerun the nightly (or fix the file on main). The warning stops once main's copy is good.
- **Yahoo down at night:** the nightly's price step fails and the bots decide on the last good closes (a warning
  after 4 days). Rerun `nightly.yml` once Yahoo is back.
- **Nothing to do** otherwise. All recover on their own at a later update. The nightly health check says "Needs a look"
  when Alpaca was down; if Crystal Ball keeps skipping for days, check the `kalshi.yml` run logs in Actions.

## (h) Monitoring: status.json and the schedule

- **What should happen when:** `config/schedule.json` is the one table of expectations (SLOs) for every recurring
  process, in New York time: ticks every 15 minutes in market mode (9 AM to 50 minutes after the close, so 1:50 PM
  on a half day) and hourly otherwise; the first market-day tick by 9:05; every live, non-pending stock bot decided by
  9:50 (WARN at 10:05, FAIL at 10:30 the same day); Crystal Ball's first scan after 10 AM every day (FAIL at 11:00);
  the nightly done by the next morning; official finals 30 to 54 hours after a season ends; the family card on Saturday
  by 9:55; Claude's Pick from the last trading night; price history to the last close; the data releases fresh; `live`
  on the newest green CI commit within 30 minutes. Holidays and weekends are off-hours all day. Every limit the
  monitor, the health check and the heartbeat use comes from this file (`arena/schedule.py`). See a day's plan:
  `python -m arena.schedule 2026-12-24`.
- **One status file:** every tick ends with a self-check (`scripts/tick_status.sh`, the tick's `Self-check` step,
  which never fails the tick). It runs `python -m arena.monitor` and writes `status.json` to the data branch and
  `data/status.json` on the website. It holds the time it was written, the overall level (OK, WARN or FAIL), a
  one-line summary, the day type and mode, what should happen next, when the file itself counts as stale, the code
  and content commits, and one line per check with `level`, plain-English `text`, `since` (when it reached that
  level) and `needs_owner` (true only for what only the owner can do, such as approving a League roster change). Ids only:
  League players by id, never a nickname, and the private-words guard runs on it like every public file.
- **Dead-man signal:** a new file every tick, so an old one means the arena is down. In market hours it should be at
  most 20 minutes old (WARN after 30, FAIL after 60); otherwise 75 minutes (WARN after about 2 hours, FAIL after
  about 4). A watchdog needs nothing but the public file:
  `curl -s <site>/data/status.json > s.json && python -m arena.monitor --watch s.json` (exit 1 means FAIL). The
  About tab's "System status" line reads the same file and says when it has gone stale.
- **FAIL** means something is broken now (bots not trading, data not updating). **WARN** means worth a look today;
  most fix themselves within the hour. **OK** is fine.
- **Who reads it:** Claude's scheduled checks read status.json (no credentials needed) and fix what it shows. The
  `Arena monitor` workflow still runs the same check on demand (Actions, "Arena monitor", Run workflow). Locally:
  `STORE_DIR=../store python -m arena.monitor`.
- **Which part of an update is slow** (Dec 24): each run log line has `phases` (seconds per part: `panel`, `quotes`, `quotes_alpaca`, `quotes_yahoo`, `competitors`, `option_chain`, `kalshi_settle_mark`, `kalshi_series`, `kalshi_sweep`, `kalshi_scan_fallback`, `site_build`, `rivals`; a part inside another counts in both) and `counts` (`kalshi_sweep_pages`, `kalshi_scan_pages`, `kalshi_series_fetches`, `option_chain_pages`). `STORE_DIR=../store python -m arena.health 1` lists the median of each, slowest first (`phase_medians`). `kalshi_series_fetches` should show at most once a day: more means the series cache (tick.yml, `kalshi-series-<day>`) is not being restored. `kalshi_seconds` is still there for older readers.
- **No emails, on purpose** (owner, Dec 23): nothing here fails a run or emails anyone. You hear from Claude only
  when a line says `needs_owner`, or a FAIL has lasted and Claude could not fix it.
- **What each line means and the fix Claude applies (or you can):**
  - *Arena status: written ... ago ... looks down*: ticks stopped or fail before their end. Actions, "Market-day
    heartbeat", Run workflow, then section (a).
  - *Trading updates: the last one ran ... ago* or *no market-day update since 9:00 AM*: the heartbeat stopped.
    Actions, "Market-day heartbeat", Run workflow. Then section (a).
  - *Bots that missed today's decision* (FAIL from 10:30, or 11:00 for Crystal Ball) or *missed a whole day's
    decision*: the latest update's warnings say why (no price, no fresh pick, insider data, a crash). If it is The
    League, check `config/league_roster.json` (section e and the roster check).
  - *Bots whose update keeps crashing* (2 updates in a row): a code bug; nothing is saved for that bot, so its stops go
    unchecked. Fix on main (section a); one skip alone is a WARN.
  - *Release: CI passed ... but the bots still run ...*: the promote job did not move `live`. Actions, CI, re-run the
    failed `promote` job. *CI failed on the latest push to main*: a WARN (live rightly stays put), a FAIL in the 16
    hours before a season starts: fix main.
  - *Prices: Alpaca failed at N updates in the last 24 hours*: more than 3 is a FAIL; check the Alpaca keys and
    status (section g). One backup update is only a WARN.
  - *Health check (last 24 hours): Needs a look*: the run-log verdict; the line says why (missed or slow updates,
    accounts that don't match their ledgers).
  - *Data branch: nothing saved for ...*: ticks aren't saving: section (a).
  - *Crystal Ball: skipped N of its M scans today*: Kalshi trouble, section (g). Nothing to do unless it lasts days.
  - *Nightly job: no successful run since ...*: Actions, "Nightly data and backtest", Run workflow.
  - *The League: the player list could not be read* (needs_owner): `config/league_roster.json` does not parse
    (CI's roster check should have stopped that). Run "Roster check", fix the file by commit.
  - *The League: entries are closed, so these players sit out* (needs_owner): section (i).
  - *Books: accounts no longer match their trade ledgers*: section (b).
  - *Price history* or *Actions: the latest 'Nightly data and backtest' run failed*: Actions, "Nightly data and
    backtest", Run workflow. If it fails again, Claude looks at the log.
  - *Claude's Pick ... missed ... nights* or *Claude sessions: nothing logged*: the scheduled Claude session is
    not running: section (c). Trading carries on; Claude's Pick holds what it has.
  - *Website: ... behind*: the site didn't redeploy. Actions, "Publish dashboard", Run workflow.
  - *Final results: ... no official final yet*: Actions, "Nightly data and backtest", Run workflow (it saves them).
  - *Whale Watcher data* or *Crystal Ball history*: Actions, the matching data workflow, Run workflow.
  - *Family card: no successful run this Saturday*: the heartbeat starts it between 9:20 and 9:50 AM ET if GitHub
    hasn't, so look for a failed run first. Then Actions, "Family card (Saturday)", Run workflow.
  - *A status line was hidden*: a line matched the private-words list; find it with the monitor run locally.
- **Changing a limit:** edit `config/schedule.json` (the tests check it still covers every workflow). It changes
  alarms only, never trading. The heartbeat's cadence lives there too, so keep `tick.every_min` and
  `heartbeat.market_every_min` equal.
- **Nothing here can move money.** The monitor only reads.

## (i) Entries closed: a late player or an off-window recipe change

- After Jan 2 the run log, the monitor and the Roster check say "p07 joined after entries closed" or "p03 changed its
  recipe outside the monthly change window", by id. That player sits out; everyone else trades as before.
- A mistake in the roster (wrong recipe, an id renumbered): put `config/league_roster.json` back by commit (git
  history has the earlier version), then run "Roster check". The player trades again at the next update after CI.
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
  minutes (a real tick is killed at 10, which leaves room for one rollback update).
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
## (k) Automatic rollback: the bots run the previous release

- **What it is (owner approved Dec 24, arch review P0-3):** when a new release's update crashes (nothing saved) twice
  in a row, the tick runs that update once more on the release before it and saves it. CI's `promote` job records the
  commit `live` is leaving as the `live-previous` branch every time it moves `live` (a fast-forward, never forced;
  no other workflow or person writes it). In `tick.yml`, when `scripts/tick_update.sh` exits 3 and the previous
  completed tick run failed too, or the previous saved update was already a rollback, the `Rollback decision` step
  (`scripts/tick_rollback.sh decide`, reads the run list with the job token) says yes; the store is put back to its
  checkout, `live-previous` is checked out without credentials into `rollback-code/`, content from main is laid on
  top exactly as usual (`scripts/overlay_content.sh`), and that code's own `scripts/tick_update.sh` runs once.
- **What it looks like:** a green `Trading tick` run with a `Rollback` warning annotation, "Running on the previous
  code: the newest release failed twice; Claude's checks will fix it", and a step summary naming both commits. The
  run log row has `rolled_back: true`, `live_code` and `previous_code`; `status.json` has `rolled_back: true`, a
  `rollback` object with both commits, and a WARN line with id `rollback`. The next crash rolls back again at once
  (the previous update was a rollback), so the bots stay on the old code until a fix reaches `live`.
- **When it does not roll back** (the tick fails as it always did): the first crash in a row; no `live-previous`
  branch yet, or it is the same commit as `live`; the run list can't be read; the first attempt used up more than
  150 seconds (no room left in the job's 10 minutes); exit 4 (the private-words guard, section e) or any other
  failure that isn't the update crashing. If the old code fails too, the data or an outside source is at fault, not
  the release: the store is reset, nothing is saved and the tick is red. One attempt per tick, never a loop.
- **How Claude fixes it (fix forward):** find the crash in the first failed tick of the pair (step "Tick and
  private-words guard"), fix it on `main` (or `git revert` the bad commit, section d), run
  `scripts/security_check.sh`, push. CI checks it and moves `live`; the next tick runs the fix and the `rollback`
  line clears. Never push to `live` or `live-previous` by hand. Note: that promote moves `live-previous` to the bad
  release, so if the fix crashes too, the rollback would run the bad release and most likely fail as well (no worse
  than without a rollback).
- **Owner, one time:** add `live-previous` to the branch ruleset so it can't be force-pushed or deleted: Settings >
  Rules > Rulesets > protect-branches > Target branches > add `live-previous` (Claude's sessions can't change
  rulesets). Until then the branch works but has no protection.
- **Test it (done Dec 28 after the close, owner approved; passed):** the hermetic tests are
  `tests/test_tick_rollback.py`. In real Actions the crash must be scoped to the Trading tick workflow
  (`os.environ["GITHUB_WORKFLOW"] == "Trading tick"` in `arena/live.py`'s `__main__`): a plain crash also fails CI's
  tests and its release check, so it never reaches `live` and nothing rolls back. Then: push it (green tests), wait
  for promote (`live` = chaos, `live-previous` = the good release), dispatch a tick (crashes: "no rollback applies"),
  dispatch another (crashes, then saves on `live-previous`: green run, `Rollback` annotation naming both commits, run
  log `rolled_back: true`, status.json WARN `rollback`). Expect a FAIL line `run:tick.yml` in that status until the
  next green run (it still sees the first crashed run) and a GitHub "run failed" email. Revert, wait for promote,
  then push one more harmless commit so `live-previous` moves off the chaos commit; dispatch a tick and confirm a
  normal save. Dec 28 run: chaos 7141215c, rollback ran 748aef43 at 4:11 PM ET, revert 45e7b2df.
- **Release check test (section j, done Dec 28 evening, passed):** a commit that breaks only one bot's 9:46 decision,
  scoped to CI's `live-data-check` job (`GITHUB_JOB`), keeps the unit tests green; the release check's 9:46 and
  10:05 passes fail with that bot's error and `promote` is skipped, so `live` doesn't move. Revert afterwards.

## Reset rehearsal (run Dec 30, and again after any risky change before Jan 4)

(It can run any time before the switch, Dec 31 evening and the holiday weekend included: the walk starts after the copy's last update. Dec 31 run: caught p09's Jan 4 recipe being benched; fixed, then ready.)

- **What it is:** a practice run of the switch from practice to Season 1 (Dec 31 close, the Jan 1-3 holiday and
  weekend, Jan 4 opening day and that night's official finals, Jan 5 morning) on a **copy** of the real data branch,
  with today's code and a fake clock. Nothing is published, nothing is pushed, and the real data is never written.
  No network: prices are made-up days added to a copy of the price history, prediction markets are made-up samples.
- **How:** `git fetch origin data && git worktree add ../store origin/data` (or `git -C ../store pull` if it's there),
  then `python scripts/reset_rehearsal.py --from-store ../store`. About a minute. Add `--keep /tmp/reset` to keep the
  copy for a look afterwards. It uses `config/league_roster.json` (while that has no players, a stand-in roster:
  the same player ids and recipes, made-up nicknames). With PRIVATE_WORDS set it also runs the private-words guard.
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
- **By the end of Jan 2 (entries close Jan 2, enforced):** every player is in `config/league_roster.json` on `main` (owner decision Dec 25: roster changes are commits; never renumber player ids p01, p02...), and CI for that commit is green. Then run "Trading tick" once from Actions and check it goes green. CI refuses a broken roster, so it never reaches the ticks; if one did, the League's players sit out and the run log warns: fix it the same day. The first trading update after midnight ET records who is in; a player added after that sits out unless you accept it (section (i)).
- **Jan 2, after the last roster commit:** run "Roster check" from Actions. CI already checked every player's id, nickname and recipe against The League's rules and the private-words list; this adds the data branch (new vs existing players). Problems are named by player id only. Fix the file until it says "N players OK".
- **Jan 3, after the first update of the day:** run "Roster check" once more. It now compares the roster with the record of who is in (a NOTE says if the record isn't written yet) and should still say "N players OK". Run it again after every later change to the roster file.
- **Jan 3 evening:** check the latest CI run on main is green (the bots run the last version that passed). No risky changes after Jan 2.
- **Jan 4 about 9:15 AM ET:** Actions, then "Market-day heartbeat", then "Run workflow" as a backup. Harmless if one is already running.
- **Jan 4 after about 8:40 PM ET:** the nightly run should have saved the practice runs' official final results ("Official final results" step).
