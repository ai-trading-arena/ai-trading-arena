# Backlog

_Done items moved to research/DONE.md (Dec 28, backlog A4): this file keeps open work only._


Worked top to bottom by the builder whenever there is spare capacity. One commit per item.

## Loose ends from Dec 28 (rivalry, goals, League, war room)
- [x] **Dec 29: rival name and cup grid.** Done Dec 29: the 11:21 fetch has Zero-Day Alpha by name with all 8 bots and the cup block; no fix needed.
- [x] **By Jan 3: map the rivals' declared buckets.** Done Dec 29 for Zero-Day Alpha (it declared: Cross-Asset Rotator in Active Alpha, Whale Watcher and AI, Tech & Defense in Real-Money, Crypto Breakout in Moonshot); the cup, the grid and scripts/warroom_data.py use declared buckets first. Portfolio TBD still has no address.
- [x] **League standings arrows show "new" for 5 of 8 players** Checked Dec 29: not a bug. Those five first traded Dec 28, which was then the latest close, so they had nothing to compare with; on Dec 29 all eight have arrows. Pinned by test_a_late_joiner_is_new_on_its_first_close_then_gets_an_arrow.
- [x] **summary.json size, checked on real data.** Done Dec 29: the monitor warns (site_size) over 140 KB on the real file; it is 133 KB after the shared League profiles.
- [x] **summary.json will pass its budget again once Season 1 trades (by Jan 4).** Done Dec 29: once a real season has started, finished practice runs keep only their standings in summary.json (`site.slim_finished_practice`; the website hides them then). On the Dec 29 live data that is 134 KB to 74 KB, leaving room for Season 1 and the League (about 60 KB with moves). Proof: Jan 4 clock, 20 screenshots and every table identical with and without it. Watchdog, Dec 29: moving the change logs out made it 135 KB, but the two official seasons will add their own positions, sparklines and moves (the practice seasons take about 71 KB with theirs) while the finished practice runs stay in the file. Slim finished seasons, or send `moves` in its own file.
- [x] **Send `moves` in its own file.** Done Jan 1: `data/moves.json`, loaded by the Latest moves panel (summary.json about 15 KB lighter now). Watchdog, Jan 1: summary.json is 149 KB of its 153 KB budget (site_size WARN since Dec 31, 10:21 PM ET). Checked on the live file: it drops to 84 KB by itself when Season 1 starts on Jan 4 (finished practice runs are slimmed), but two weeks of real trades, positions and sparklines should bring it back to roughly 147 KB. The practice moves alone are 15 KB; only load them when a view needs them, like bot_changes.json. No change before Jan 4 is needed: the budget is a guide, nothing stops at it.
- [x] **War room refresh.** Done Dec 29: step 7b of the arena-nightly skill; first refresh made (HODL My Beer in, declared rosters, notes rewritten for the 0 to 8 practice score); a renamed rival bot keeps one history line (test_warroom_data.py).
- [x] **One gate-and-push script.** Done Dec 29: scripts/ship.sh, called by every skill that pushes (tests/test_ship.py checks its order). Dec 28 a push went out with the website check failing because a heredoc split the shell chain. Add scripts/ship.sh: pytest, ui_smoke, security_check, freeze, roster_check, rebase, pytest again, push, all-or-nothing; skills and docs call it instead of hand-written chains.
- [x] **Release check: keep a forced-trade case.** Done Dec 29: tests/test_release_check.py starts Cautious from scratch and requires its 9:46 buys. Dec 28 the release-check test stopped requiring a trade at 9:46 (real-quote options made the sample morning quiet). Add one scenario that must trade (e.g. a fresh account), so the check still proves an order path end to end.
- [x] **HODL My Beer on weekends.** Done Dec 31 (research/24): deciding every day made money a bit more often but didn't raise the odds of reaching $200K in both halves (2.2% vs 8.6% in 2018-2019, 13.9% vs 13.3% since 2020); no change. Like the backtest, the live tick decides only on stock-market days, so a Saturday crypto breakout waits until Monday. Test whether deciding on weekends (crypto trades 24/7) would have changed research/18's results before changing anything.
- [x] **Share image when the roster changes.** Done Dec 29: in the arena-season skill's new-bot checklist. Run `python scripts/make_og.py` whenever a bot joins, leaves or changes cup (add to the arena-season skill's checklist).
- [ ] **First Saturday card with 11 bots (Jan 9; Distortion joins Season 1 on Jan 4).** The weekly card now puts Learn and Coming up side by side to fit 10 standings rows; check the real one before 10 AM.
- [x] **War room page check.** Dec 29: no failure recorded and the page runs cleanly on the refreshed data in a local harness; the page's own check runs the next time the owner opens it.

## Owner decisions waiting (from research/22, Dec 29)
- [x] **Backtest option fill cost.** (owner, Dec 29: switch to the documented 2% half-spread; done) Backtests fill options at the model price +/- 5 bp (the broker's option-class slippage, broker.py:293), not the 2% / $0.02 half-spread config/arena.json documents. Using the documented half-spread lowers option results by about 2 to 6 points a quarter (Moonshot's odds and every League option backtest). Cost model: owner's call.
- [ ] **Backtest option volatility.** The model uses max(rv20, 15%) x 1.10; the documented 0.9 x rv60 term is never passed in (options.py:93). Owner's call.
- [x] **Option readback: delta, breakeven, max profit/loss** (done Dec 30: `arena.recipe` prints an OPTION line per single option; tests/test_option_readback.py) for single options (about half a day with tests, bs_delta / bs_price at the last close).

## Parked (owner, Dec 29)
- **S&P lock for the depth bonus: declined (owner, Dec 30).** Idea: once a Real-Money or Active Alpha bot is 1% ahead of the S&P 500, it holds the S&P for the rest of the season. Quick check from daily closes (Steady, Aggressive, Blue Chip, every 63-day window): the share beating the S&P rose from 53% / 59% to 86% / 88% (2014-19 / 2020 on), average value unchanged, but the best Active Alpha bot's good case (1 in 10, 2020 on) fell from $130K to $115K, and it would put two bots on the same holding. Don't propose it again unless the owner asks.
- **Anti-copying delay for cup bots on the public site**: built on branch `parked/anti-copy-delay` (commit 95f194f4): holdings and trades of cup bots shown as of the previous close; values, curves and the cup stay live. Parked because the public repo's data branch and config/claude_pick.json show live holdings anyway; the owner proposed a fair-play rule to the rivals instead ("no bot may use another arena's holdings or trades"; our side enforced by tests/test_fair_play.py). Revisit only if the rivals reject the rule.
- **Lighter first load** (after Jan 4): branch `parked/lighter-first-load` (commit db9dbcc9): per-season curves.json, full bot files on demand; 32 -> 23 requests, ~49 KB less; 30 of 30 views identical. Merge after opening day.

## Infra (found Jan 1)
- [x] **Two nightly runs can collide.** Fixed Jan 1: the nightly now checks out the latest `main` (`ref: main`), so a run queued behind another starts from its saved prices; confirm at the next back-to-back dispatch. Jan 1: a second dispatched nightly checked out the commit it was dispatched on, then could not rebase its price files onto the first run's commit and failed to save ("could not save after several tries"). Fix: check out the latest `main` at the start of the job (or regenerate on conflict), and test it with two back-to-back dispatches.

## After Jan 4: strategy
- [ ] **Staccato waits in QLD (research/25, Jan 1).** Adopt `idle: QLD` (and consider 2 slots, RSI < 10) after opening day if `arena.overlap` stays under 50% against Tempo and Distortion: above $115K 24% to 40% since 2020, bad case $84K to $73K. Update Staccato's bot text and CHANGELOG in the same commit.

## After Jan 4: from the Dec 29 code-economy review
- [ ] **Split each bot's site file** (built, branch db9dbcc9, see Parked) into a small curve file (first screen: value chart, race replay, moves) and the full detail (trades, holdings) loaded when a bot page opens: about 190 KB less on first load.
- [ ] **Moonshot's option logic in one place** (live fast path and full backtest each build the leader, strike and margin cap); test_fast_latest_equals_full_history guards it.
- [ ] **Dated history out of code comments** (336 lines like "(Dec 23)"): keep the rule each comment states, move the history to CHANGELOG.
- [x] **(Dropped Dec 31: measured, not worth it. The suite runs in parallel in about 50 s, bounded by its single slowest test, test_reset_rehearsal at 30 s; sharing setup wouldn't shorten the wall time.) One shared practice store for the 6 slow tests** that each build the same dry-run store (about 30 s of the suite), if test isolation can be kept.

## Open, most important first (updated Dec 21)

- [x] **League tier 2, part 1 (owner approved Dec 29, "I approve jan 2"; from Jan 4, `strategies.TIER2_FROM`):** defined-risk vertical spreads (bull call, bear put, short put and bear call spreads, `"side": "sell"` legs paired with a covering bought leg; a short put spread plus a call as a risk reversal), held at their maximum loss with credit-spread collateral in cash, and LEAPS on 75% margin. Live puts now get a quote chain too (before, only calls were fetched). Follow-ups: calibrate spread fills against real Alpaca quotes in the first week; consider a spread payoff picture on the card.
- [ ] **League tier 2, the rest (owner, Dec 24; switch on at a monthly change, Feb 1 or Mar 1):** selling options (covered calls and cash-secured puts first, then naked calls and puts with real margin rules; `option_legs` entries get `"side": "sell"`), spreads, straddles and strangles as one order with combined margin, limit, stop-loss and take-profit orders checked each tick (the reserved `orders` field), and prediction-market slices through arena/predict.py with the kid-friendly filter.
- [ ] **League tier 3 (only if someone asks):** day-trading buying power (4x intraday, flat by the close, PDT rule), portfolio margin (about 6x for big accounts), futures (S&P 500, oil, gold), crypto on margin.
- [ ] **"Try your own recipe" with margin, shorts and options:** the public panel still scales mixes to 100% and has no interest, margin calls or option model; it says so. A full version would need the broker in the browser or a precomputed grid.

10. [ ] **Rivals: compare backtest odds** with the friend's arena when its backtest file is published.

## Next session (queued Dec 21, after the usage reset)

5. [ ] **Rivals: compare backtest odds** (#10 above) once the friend's arena publishes its backtest file.
6. [ ] **Moonshot practice position:** the practice account still holds the stale NUGT $146 call bought before the fix; it expires Jan 8, after practice ends, so leave it, and confirm Season 1 buys a fresh option on Jan 4 (the opening-day test already checks this).

## New features (Dec 21 evening, owner: "lots of backlog and new features")

- [ ] **Calibrate Moonshot's option model:** first tick reading (Dec 21, after hours, only 3 usable quotes) had real prices about 44% below the model, which would make the backtest cautious (fewer contracts per dollar). After a week of market-hour ticks, read `option_model_gap` in the weekly health check and, if it holds, tune `implied_vol` in arena/options.py with a backtest.

## Fresh reviews (Dec 21 evening: code, security, architecture by agents new to the codebase)

Fixed Dec 21: stale-price exits and margin-call crash on unquoted holdings; Whale Watcher sold everything when insider data failed to download; dashboard showed every sell as a buy; one small unquoted holding froze a bot; push retries that failed still reported success (tick, nightly, family card).

Before Jan 4 (most valuable first):

During or after the season:

## Opening-day readiness audit (Dec 22): verdict GO if the heartbeat proves itself before Jan 4

- [x] **Crystal Ball backtest bets 20x smaller than live** (fixed Dec 29: history now has the sports markets; stakes median $652 vs $4,853 live, the rest is intraday vs end-of-day volume; exposure cap re-test inconclusive on 7 windows, see research/19; re-test with a full NFL season) (research/19, Dec 28): median stake $245 in the backtest vs $4,853 live, because the 10%-of-volume cap reads a daily history row's volume in the backtest and the 24-hour volume live. Diagnosis corrected Dec 29 (probe run): candle volumes are fine; the history simply has none of the NFL, college football and NBA game markets the bot bets live (the download stopped at its time budget before reaching them). Fixed: fetch_kalshi.py visits those series first; a full download is running. Earlier note: NFL rows median 104 and 90th percentile 1,822 contracts, while one live NFL buy was 53,459 contracts (needs 24-hour volume above 534,000 under the 10% rule). Likely a unit or window mismatch in how candle volume is read (volume vs volume_fp, or candles per period). Kalshi is not reachable from Claude's sandbox: confirm with a `kalshi.yml` probe run that prints one market's candle volumes next to its volume_24h, fix the fetch, rebuild the history. Then make the backtest use comparable volume (or cap live the same way), re-run its odds and the Season 1 preview, then re-test `max_open_share` (knob added, off). Before Jan 4 if possible: Crystal Ball's published odds look much safer than its live behaviour.
- [ ] **Crystal Ball: re-run research/20 in late January** (Dec 29): with 4 or more new weeks of sports history, re-run `scripts/crystal_experiments.py --start 2026-11-02 --split <new split> --window-days 28 --step 3 --seasons 300 --band "coin 35-65 cheaper"`; adopt a `max_open_share` cap only if it helps P(>$100K) and P(lose half) in both halves. The goal is now $200K with a stop there (owner, Dec 31); a lead lock below that is the owner's decision.

- [x] **Blue Chip in risk-off holds 74% T-bills** (found Dec 29). Done Dec 29 (research/23): 2, 3 or 4 defensive funds helped in 2014-2019 but lost more often from 2020 (made money 72% to 65%); no change.: its risk-off mode picks one fund and its 25% per-holding cap then parks the rest in BIL. research/17 noted that cash-heavy versions lagged in rising markets. Research slot: in risk-off, hold the top 3 or 4 of XLU, XLV, GLD, TLT (each up to 25%) instead of one; backtest 2014-2019 vs 2020 on; it stays inside its charter (never borrows, no leveraged funds).

## Roadmap: what the project will need (written Dec 22, for the rest of Season 1 and after)

The nightly session checks the **Calendar** below every night and does (or reminds the owner of) anything due that day.

### Calendar (dated items)
- [x] **Dec 22-31, market mornings:** Done Dec 31: the week's health check counted all 52 expected market-hour updates, none slow. the heartbeat starts on time and ticks run every 15 minutes (my check Dec 22 9:50 AM). If not, fix before Jan 4.
- [x] **Dec 30:** family text: "entries close Saturday Jan 2". Done Dec 31 (a day late): on the private League page as `messages/latest` for its Copy button (nine teams in, entries close Sat Jan 2, reset Jan 4, changes Feb 1 and Mar 1).
- [x] **Dec 31: done.** Last practice day read: health Healthy (all 52 market-hour updates), every account matches its ledger, every League player priced and trading, Crystal Ball within its per-game cap, Tempo and Blue Chip defensive because the market is below its trend lines (correct, not a bug), p09's options all filled on real quotes (report sent to the picker session). Moonshot's -52% is the old $1M practice sizing; the Jan 4 check covers its first Season 1 option. (early pass Dec 28, pulled forward: health Healthy, books match; found and fixed League holdings with no quote at 9:45 staying in cash for a month, `live.catch_up`) last practice day. Read the practice results for bugs and odd behaviour (each bot traded as its charter says? Crystal Ball bets sensible? League players priced?). Fix by Jan 2.
- [x] **(Done Jan 1: all 10 cards with a tip each on the private League page; Tech Check, joined Dec 31, has nothing to grade yet) Jan 2-3: practice report cards (owner approved, P-20261226-3; built Dec 28).** (Dress rehearsal Dec 29 on live data: all 8 cards build; late joiners are measured from their own first day; a player with no down day yet has no worst day, which the League page shows fine. The page's family picks list was updated the same day: Moonshot $200K, Magnum Opus, HODL My Beer.) After the last practice day, `python -m arena.report_card --site ../store/site` (numbers by id), write one plain, kind tip per player for their first monthly change (Feb 1), and write each card to the private League page's `report_cards/<id>` (numbers + `tip`). Then set P-20261226-3 done in the Control room.
- [x] **Rollback chaos test (planned Dec 29) done Dec 28 after the close, owner approved: passed.** Two crashed ticks, the second saved on live-previous with the Rollback annotation, rolled_back in the run log and the status WARN; reverted, live-previous re-pointed to good code (RUNBOOK k, with the workflow-scoped crash the CI gate needs). The Dec 30 release-check test also passed (Dec 28 evening, owner approved): a commit that crashed only Cautious's 9:46 decision (scoped to CI's live-data-check job, so the unit tests stayed green) failed the release check's 9:46 and 10:05 passes and promote was skipped; live never moved; reverted.
- [x] **Dec 29 morning: Blue Chip's first decision** (checked Dec 29 11:01 ET: 2 holdings, health care fund XLV 25% and T-bills 74%, cash $987, nothing above 25%; not six stocks because QQQ is below its 150-day line, so it is in its risk-off mode, where one fund capped at 25% leaves three quarters in T-bills: see the next item) (new bot, research/17): check it bought about 6 stocks, none above 25%, cash at or above zero, and its page, card and Insights box read well.
- [ ] **By Jan 3, 11:59 PM ET: owner posts our cup declaration to the other teams.** Built Dec 28: summary.json carries `cup_entry` (team, bot -> bucket roster, fill model) and each bot's `bucket` and `daily` curve. Roster: Moonshot and HODL My Beer (Moonshot), Blue Chip and Magnum Opus (Real-Money), Staccato and Distortion (Active Alpha; owner decision Jan 1: Distortion replaces Tempo, which now plays on our site only; Staccato was renamed Dec 31 from Aggressive, same bot id), Crystal Ball (Prediction). Scoreboard: https://ai-trading-arena.github.io/ai-trading-arena/data/summary.json. Config pin commit: 90d8f798. Checked Dec 31: since the pin only one description line in config/arena.json changed (`_short_doc`, League tier 2 text, commit 28a564ae); no value changed. Say so in the post.
- [x] **Before Apr 2: official finals to the rivals' rules (v5).** Done Dec 31: `arena.final` values a held option at its real bid on the last trading day (the ask for a sold leg), else intrinsic at the official close, never the model; the first update after the final bell records `close_quotes` for crypto, and final uses them when that update ran within 30 minutes of the end, else the daily close. Tests in tests/test_final.py; the practice finals on Jan 4 night are the first real run (check them Jan 5). Checked Dec 28: `arena.final` still (a) reprices held options with the backtest model, but v5 values them at the real bid at the 4:00 PM close, or intrinsic value with no quote: record the last real bid per held contract on the closing tick (the 4:00-4:15 PM tick already fetches the chain) and use it in final; and (b) values crypto at its own daily close (midnight UTC), but v5 says 4:00 PM ET: use the closing tick's crypto quote. Both change only the Apr 2 official value; test on a practice store before Mar 31.
- [x] **(Done Jan 2: reports/family/2027-01-02.md, on the League page's Copy button) Jan 2 (Sat) morning: the first weekly family-chat summary** (practice week; skill arena-analyst, "Weekly family-chat summary"). Owner sets the tone from this one.
- [ ] **Jan 2 (Sat):** first-Saturday work card ("December in review", practice). Entries close. Every player is in `config/league_roster.json` on main with CI green (owner decision Dec 25), then the owner runs the roster check (see below) and one Trading tick.
- [x] **(Done Jan 1, practice trading is over) p09's profile to its Jan 4 recipe** (reports/league_profiles.json `style` and `rule`: three 4-month call spreads on chips, the Nasdaq-100 and gold, with 2x Nasdaq-100, energy, long bonds and T-bills), once practice has ended.
- [ ] **Jan 3 (Sun) evening:** CI green on main (live = main); fresh Claude's Pick written; no risky merges; `python scripts/opening_look.py ../store out/opening` passes (first run Jan 1 passed after four fixes) and its screenshots look right.
- [ ] **Jan 4 (Mon):** opening day. Owner starts the heartbeat by hand at 9:15 AM as a backup; automatic check at 10:20 AM. Evening: practice runs' official finals saved by the nightly.
- [ ] **Jan 9 (Sat):** first "Week 1" family card. Check it before 10 AM.
- [ ] **Jan 18 (MLK Day), Feb 15 (Presidents Day), Mar 26 (Good Friday):** market holidays: no stock decisions; crypto and Crystal Ball still run. Glance at the health check the next morning.
- [ ] **Late Jan / late Feb:** League "ideas" for the monthly change window (players' new recipes take effect Feb 1 and Mar 1); collect family changes, run recipe checks, commit each one to `config/league_roster.json` (`next`, effective the change day) before the 1st.
- [ ] **Jan 11 onward (after a week of market-hours ticks):** calibrate Moonshot's option model from `option_model_gap` in the weekly health check; backtest before changing.
- [ ] **Mar 13-15:** daylight saving starts Mar 14. Check that ticks, the 9:45 decision and the family card (summer-time run) shifted correctly.
- [ ] **Apr 2 (Fri):** last trading day of Season 1 (Good Friday was Mar 26). Provisional finals at the close, official finals in the nightly, awards on the site.
- [ ] **Apr 3: reveal the family's Season 1 picks** (P-20261225-3): write doc `results/season-1` on the private League page ({final: true, winner: <bot id that finished first>, reached: [bot ids that reached their goals]}); the page then marks who guessed right. Picks closed at 9:30 AM ET Jan 4.
- [ ] **Apr 3 (Sat):** final family card with awards; work card for March; season recap report.
- [ ] **Monthly (1st):** Mix lab prices refresh; start a fresh worker session if the old one is slow or confused (owner re-points the scheduled tasks); data branch size check; re-run the security reviews if a lot changed.

### Before Jan 4 (build now)
- [ ] **New League symbols:** if a family recipe needs a symbol outside config/universe.json, add it (universe, symbol_info, price history) before Jan 4.

### During the season (recurring work)
- **Weekly (Fri):** tuning inside charters (25% rule, snapshot), weekly health check to the Control room, bot notes, family card Saturday.
- **Nightly:** Claude's Pick, daily report, health one-liner, League page standings refresh.
- **Monthly:** League change window; Mix lab prices; option model calibration; Crystal Ball track record vs crowd odds (is it beating the crowd or just lucky?); review costs (Actions minutes stay free only while the repo is public).
- **Watch for outside changes:** Kalshi API (probe run monthly: `kalshi.yml` with probe), Alpaca option feed, yfinance breaking, bls.gov/federalreserve.gov page changes (calendar keeps old dates and warns), GitHub runner or action deprecations (Dependabot bumps the `.txt` inputs; regenerate the locks with pip-compile).

### Season end and after (April)
- Official finals and awards (built; verify on the day). Archive Season 1 (keep it visible as finished results; move big ledgers to a release if the data branch grows).
- Season recap: what each AI did against its goal, what worked, what the kids learned; a shareable work card.
- **Season 2 decisions for the owner:** new goals or bots; an official head-to-head with Team Gemini (shared scoreboard format, compare odds); whether family players can use plain-English "prompt agents" decided nightly by Claude (like Claude's Pick); whether late entries may join; whether to enforce the entries deadline in code.
- **Housekeeping:** bump pinned actions and dependencies (re-lock), Python version, review the backlog's open items, refresh docs/ARCHITECTURE.md section 12 with what the season taught us.

### Long-term ideas (not planned)
- Alerts for big moments (rejected Dec 21; revisit if the owner wants them).
- Learn tab lessons tied to the week's real events (Fed day, earnings).
- A public "run your own arena" template for friends (docs/RUN_YOUR_OWN.md exists).

## Second fresh review (Dec 22, night): fixed and still open

Fixed: heartbeat failure loop (helper output checked; keepalive won't restart a heartbeat that failed in the last hour and never fails a tick); nightly official finals run the live (CI-approved) code; https only for every outside call; CI scans every pushed commit message (full history); the Saturday card couldn't save (unstaged rebuilt site files); a failed Kalshi download can't wipe the history (workflow stops, and publishing refuses to shrink it); a roster-secret typo now shows as a warning on the site and is printed once; the work card counts last month's changes; roster check workflow added (Actions, "Roster check").

Open (minor):

## Rivals: a daily battle report (owner, Dec 26)

## Three-way rivalry (planned Dec 23, only if a second rival arena joins)
Owner, Dec 23: a second friend may join with his own arena, alongside Team Gemini. Names stay out of the repo: use the team nickname the owner picks (like "Gemini"). Today's Rivals panel loads up to 3 scoreboards but only ever draws the first two (us vs them, one rope).

**Owner decisions first (nothing below starts without them):**
- [x] (Done Dec 30: Osprey, with Zero-Day Alpha; the cup rules decide scoring and buckets.) The new team's nickname and its public scoreboard address (a GitHub Pages site with `data/summary.json`).
- [x] How a team scores: average of its bots' returns (today's rule), its best bot, or total value. Pick one for both rivalries.
- [x] Which of its bots count: same slots as ours (if it forks this code) or a hand-made pairing by style and goal.

**Build (about one session, in this order):** Groundwork done Dec 23 (steps 2-7 and 10, in `dashboard/js/rivals.js`): adding a team is now only its entry in `config/rivals.json`, and `team_score` there picks the scoring rule.
1. [ ] **Add the team** to `config/rivals.json`. The page's security rules already allow any `*.github.io` address; anything else needs a one-line CSP change.
8. [ ] **Family card:** a one-line "Rivals this week: 1st ..., 2nd ..., 3rd ..." strip on Saturdays, run through the private-words guard like everything else.
9. [ ] **Backtest odds for every team** (generalizes the open "Rivals: compare backtest odds" item) once their backtest files are public.

## Practice findings (Dec 22 daily report, reports/2026-12-22.md)

- [ ] **Jan 4 check: Moonshot's first option.** The practice account holds a stale pick (NUGT $146 call for Jan 8, 38% above the price, bought Dec 21 before the align_with_held fix), which rides to Dec 31. On opening day confirm Season 1's first call is about 15% above the price and about 30 days out.

## Architecture review (Dec 24, research/ARCH-REVIEW-2026-12-24.md): ungated paths and outside calls

- [x] **Insider asset upload without a gap** (Dec 28): `scripts/swap_release_asset.sh` uploads prices.tar.gz under a temporary name, then deletes the old asset and renames the new one back to back (a sub-second gap instead of the whole upload). Used by nightly.yml and insiders.yml; the download retry stays. Check the first nightly after this lands: the asset is still called prices.tar.gz and no `.next-` copy is left.
- [x] **Nightly with Yahoo fully down:** (done Dec 29: fetch_history.py keeps each symbol's saved history when Yahoo returns nothing or errors, Alpaca still adds the latest days, and the step stays green; tests/test_fetch_history.py) being handled in `scripts/fetch_history.py` (Alpaca first for recent daily bars, separate change). Check after it lands that a Yahoo outage leaves the nightly green.

## Scans, Dec 24 (security, efficiency, performance; owner asked for them)

Security (fresh reviewer; full report kept by the session):

Efficiency (Actions about 2,050 job-min/day now, nothing near a limit; Claude sessions are the scarce resource):
- [x] **E2 done Dec 29 (owner):** one watchdog scheduled task ("AI Trading Arena: watchdog") at 12:12, 4:12 and 8:12 AM, hourly 9:12 AM to 4:12 PM and 8:12 PM New York time, every day: 12 runs a day instead of 14, no overlaps. Extras: heartbeat check at 9:12, decisions at 10:12, nightly at 4:12. The off-hours watchdog and the old hourly Actions watchdog are switched off (kept for their history).
- [ ] **E9 (later):** skip tests and CodeQL on content-only commits. E10 (Apr): archive data-branch history at season close.

Performance (tick engine about 20 s in scan hours, about 80% of it Kalshi; site loads in 80 ms desktop, 145 ms phone; CI test job up 50% in two days):
- [x] **P6/P7** (measured Dec 28, nothing left to do): a whole offline tick with every bot and the site build takes 0.88 s; Aggressive's latest swing decision is 0.03 s. The largest piece left is Moonshot's option history (0.4 s), not worth the complexity.
- [x] **P5** (found done Dec 28): `fetch_insiders.py --recent` skips days already in the feed and downloads only yesterday, today and the Saturday refresh (`--full` forces the window).
- [ ] **P8 (low, assessed Dec 28):** the tick already caches pip downloads (setup-python `cache: pip`); the remaining 6-8 s is the install itself. Caching site-packages would save it but restores code from a cache instead of hash-checked wheels; not worth it before the season.
- [ ] **P9 (low):** combine or lazy-load the Board's 8 per-bot files plus the 79 KB summary.json.

## Streamlining (owner, Dec 25: "as capacity allows"; none of it changes a trade, a rule or a score)

UX
- [ ] **U3: style.css by component.** Rules for one thing are spread out: `.lane` is set in four places (base, two
  phone blocks, the Dec 23 "UX review fixes" block, the Dec 25 block at the end), and fix blocks are appended by date.
  Regroup per component (header, cards, lanes, tables, League, Crystal Ball, Learn), keep phone overrides next to
  their base rule, and prefix component classes: the generic `.vs` (rivals banner) silently restyled the lanes when
  a lane got a `vs` class on Dec 25 (caught in the screenshot, renamed `lane-vs`).

Architecture
- [x] **A2 done Dec 29:** the League roster rule now lives in docs/FAMILY.md (CLAUDE.md keeps the owner's rule); SECURITY and ARCHITECTURE point to it. Rule for new docs: rules in CLAUDE.md, how it works in ARCHITECTURE, what to do in RUNBOOK, family-facing in FAMILY, and link instead of repeating. Tax and fee facts now live in the ARCHITECTURE realism table only (README keeps a one-line summary, Learn cards explain in plain words); Dec 29 fixed its outdated option-fill row and added prediction-market costs. **A2: one place per fact in the docs.** The roster rule was written in seven places (CLAUDE.md, ARCHITECTURE,
  RUNBOOK, SECURITY, FAMILY, season.py, roster_check.py), and the Dec 25 change had to edit them all. Pick one home
  per topic (rules in CLAUDE.md, how it works in ARCHITECTURE, what to do in RUNBOOK) and link from the others.
- [x] **A4 done Dec 28 (169 done items moved to research/DONE.md).** **A4: BACKLOG.md split.** This file has grown to about 300 lines of mixed done and open items, and copies drift
  (Dec 25: open copies of M1, L1-L5, E5 and E6 sat next to their done lines). Keep open items here, most important
  first; move done items to research/DONE.md by month; keep the dated calendar in one section only.

Code
- [ ] **C1: break up the long one-line UI builders.** `drawLanes` in dashboard/js/charts.js builds each lane in one
  statement of several hundred characters; split into lane name, track and value helpers so layout fixes are local.
  Same pass for the other long builders in league.js and bots.js.
- [ ] **C2: one source for the fast paths.** `strategies._LATEST` keeps a second, faster copy of each strategy's
  last-day logic, held equal by tests/test_latest_targets.py. Look at computing the full-history targets once per
  update and caching them (the panel is already shared), so each strategy has one implementation.
- [x] **C3 done Dec 28** (vulture once, not added to the project: removed entries.is_closed, schedule.in_market_mode, health.EXPECTED_PER_DAY; kept on purpose: options.bs_delta (option math used in research), predict.SKIP_REASONS / DECIDE_REASONS (Crystal Ball's reason vocabulary), stub-lambda arguments in dry_run and reset_rehearsal (they match real signatures)). **C3: dead code pass.** Run vulture (pinned, dev only) once, remove what is truly unused, and note any false
  positives in a whitelist.

Testing
- [x] **T2 measured Dec 28, no change:** the parallel suite takes about 60 s; the long pole is three end-to-end walks (reset rehearsal 26 s, season walk 22 s, opening week 15 s) plus the insider-data identity check (14 s). They are the tests most worth having; splitting them would save seconds, not minutes. Revisit if the suite passes 2 minutes. **T2: suite time.** Profile with `--durations=25`; share more module-scoped dress-rehearsal stores (copied
  per test, as test_release_check does) where several tests build the same one; target the slowest tens of seconds.

## The League page: a fun weekly stop (owner, Dec 26)

Goal: a player opens the League tab at least once a week and leaves knowing how they did, why, what their holdings
did, what they might change, and how the bots handled the same market. Fun first, never mocking a loss, nicknames
only, no em dashes. The "Try your own recipe" panel is gone (owner, Dec 26). Suggested order: L0, L1, L2, L5, S1, L3, L4.

Player identity (first: owner, Dec 26: "use the info to jazz up the entries")

Weekly story

Ideas and decisions
- [x] **L5 shipped Dec 28** (numbered idea cards; heading with count, change day and days away; an idea may be {text, what_if} for a backtest line). Left: "players considering a change". **L5: ideas as cards with numbers.** Claude's monthly ideas (reports/league_ideas.json) become cards: the idea
  in one sentence, a "what if" backtest line next to the player's current recipe, and a countdown to the change
  window. A short "Players considering a change" line if the owner marks one.
- [x] **L12 done Dec 28: what's coming for your holdings.** `scripts/fetch_earnings.py` (nightly, yfinance's public calendar, dates only) writes data/earnings.json; `site.coming_up` lists each League player's holdings reporting in the next 7 days plus Fed and CPI days; the League tab shows a "Coming up this week" panel and a line on each card. Check the first nightly: data/earnings.json has dates for most stocks and its problems list is short.
- [x] **Small bug: "Borrowing $58 on margin" on a 100% recipe (p01, practice).** Checked Dec 29: every negative cash balance (8 practice accounts, Whale Watcher's $11,542 GLXY buy included) comes from buys on Dec 21 to 23, before the Dec 28 no-borrowing rule; none since. They stay until the Jan 4 reset because those accounts sit inside their rebalance band. New guard: the monitor FAILs if a Real-Money Cup bot's cash goes below $0 in an official season (rivals' rules: no borrowing).

Bots corner

Layout

Weekly family-chat summary (Claude writes it; the owner pastes it into the family chat)
