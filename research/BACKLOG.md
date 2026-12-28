# Backlog

Worked top to bottom by the builder whenever there is spare capacity. One commit per item.

- [x] **Design pass, "the best investing site you've seen" (owner, Dec 20).** Shipped Dec 20 (478127d). Next round: dark-mode screenshots, allocation donut, options payoff diagram once Moonshot holds options. Keep the light/dark palette and shape keys. A
      bold hero with the race and today's headline; a real portfolio chart per bot (area chart of value with trade markers);
      allocation donut and sector breakdown on bot profiles; an "Options explained" panel with a payoff diagram once
      Moonshot holds options; a "Predictions" board for Crystal Ball (question, crowd odds, days to close, result);
      a Learn hub (one lesson card per concept, tied to what a bot actually did that week). Screenshot phone and
      desktop, light and dark, before shipping.
      Review findings (Dec 20) to address, in order: (1) no hero: lead with one big number per bot and the
      day's move, like a brokerage home screen; (2) a market strip (S&P 500, Nasdaq, Bitcoin, VIX, 10-year rate
      today) so visitors see what the bots are reacting to; (3) a live "moves" feed across all bots, newest first,
      each explained in one line; (4) "Odds to reach the goal from here": for each bot, rerun its backtest windows
      from today's position and days left, shown as a probability bar, Kalshi-style, updated daily; (5) a
      predictions board for Crystal Ball like a prediction-market site: question cards with a probability bar,
      volume, countdown and the bot's position; (6) seven tabs is too many: Leaderboard, Bots, Predictions, Learn,
      About (fold Backtest odds into Bots, Rivals into Leaderboard, How it works and Behind the scenes into About);
      (7) a real per-bot value chart (area, with buy and sell markers) on the profile; (8) typography and colour
      with more personality (a display face for numbers, a confident accent), dark mode checked.

- [x] Options in the backtest Sim and live tick (Dec 21): model-priced calls, rolls, expiry settlement, margin headroom, fresh-option fix.
- [x] Family card (Dec 21): weekly PNG in Actions, published for the iPhone Shortcut; practice-run box before Season 1.
- [x] Per-bot value chart with buy and sell markers on bot profiles.
- [x] Dec 21: allocation donut on bot profiles, Moonshot options explainer with payoff picture, phone sideways-scroll fix on the Bots tab (website check now fails on any sideways scroll).
- [x] Health: late-updates alert measures the last trading tick and judges live seasons by the clock (Dec 21).
- [x] Data branch monthly squash job: not needed (measured Dec 21: ~15 to 30 MB a season, shallow checkouts) and blocked by branch protection.
- [x] Parallelize backtest windows with multiprocessing (Dec 21): about 4x faster on 4 cores, identical results; ARENA_WORKERS=1 for the plain loop.

- [x] Owner-approved Dec 21 (Control room): end-of-season awards; "Try your own recipe" on The League tab.

## Open, most important first (updated Dec 21)

- [x] **Full legal trading for The League, tier 1 (owner decision Dec 24).** Done Dec 24: margin, shorts (new in the broker) and bought calls and puts in recipes, with readback warnings, backtests, Roster check, site wording and tests (tests/test_league_trading.py). Owner: re-run the Roster check after any roster edit.
- [ ] **League tier 2 (owner, Dec 24; switch on at a monthly change, Feb 1 or Mar 1):** selling options (covered calls and cash-secured puts first, then naked calls and puts with real margin rules; `option_legs` entries get `"side": "sell"`), spreads, straddles and strangles as one order with combined margin, limit, stop-loss and take-profit orders checked each tick (the reserved `orders` field), and prediction-market slices through arena/predict.py with the kid-friendly filter.
- [ ] **League tier 3 (only if someone asks):** day-trading buying power (4x intraday, flat by the close, PDT rule), portfolio margin (about 6x for big accounts), futures (S&P 500, oil, gold), crypto on margin.
- [ ] **"Try your own recipe" with margin, shorts and options:** the public panel still scales mixes to 100% and has no interest, margin calls or option model; it says so. A full version would need the broker in the browser or a precomputed grid.

1. [x] **Opening-day dress rehearsal for Jan 4.** Done Dec 21: passes (tests/test_opening_day.py runs it on every change); fixed the Season 1 headline, the League description and the card's flat-week wording. Simulate the switch with a fake clock: practice runs end Jan 3 with final results, Season 1 and The League open at 9:30 AM Jan 4 with fresh $100,000 accounts, every bot (and every League player) makes its first trade after 9:45, the dashboard switches races by itself, and the family card flips from "Meet the bots" to "Week 1". Fix anything that breaks.
2. [x] **Crystal Ball on real history.** Dec 22: all topics combined, 20,159 markets, profit 6 of 6 windows, median $116,850, goal 0%; downloads now add to history (the combined set, 20,723 markets, is now in the kalshi-data release; the temporary seed was removed Dec 22). Once the kalshi-data release has rows: run its backtest, publish its odds, and test looking for bets on every tick instead of once a day (adopt only if the backtest supports it).
3. [x] **Live option prices for Moonshot.** Built Dec 21: Alpaca option chain in the tick, new picks snap to a real listed contract, priced at the real mid when the quote is sane, model otherwise; each holding records which. Verify in the next tick log ("options" in the report). Price options from real option-chain quotes (bid and ask) in the tick when available, falling back to the model; record which was used.
4. [x] **Event calendar.** Built Dec 21: scripts/fetch_events.py in the nightly job, data/events.json, a "Coming up" card on the Leaderboard, Fed and CPI markers on bot value charts. CPI dates blocked by bls.gov (needs a contact header, owner to decide); strategy use still open. Fetch Fed meeting and CPI dates in the nightly job (federalreserve.gov and bls.gov are reachable from Actions, not from Claude's sandbox) into `data/events.json`; show "Fed day" markers on charts; let strategies read it.
5. [x] **Control Room.** Done Dec 21: private page "Control room" with Approve and Reject buttons and notes; the reviewer and builder skills read and write it. Private claude.ai page with proposals and approve or reject buttons; the reviewer writes proposals, the builder reads approvals.
6. [x] **"How this was built" page** Already on the About tab; refreshed Dec 21 (current bot engines, day-two timeline, updated lessons). on the dashboard: the story, the safety rules, the stack, the timeline.
7. [x] **Drawdown chart** on bot profiles (how far below its best it has fallen). Done Dec 21: "Worst drop" sentence and chart under each bot's value chart.
8. [x] **Monthly work variant** of the family card. Done Dec 21: `family_card.py --work`, first Saturday of each month, published at data/work/latest.png.
9. [x] **Accessibility check in CI**. Done Dec 21: names for controls, labels, image and chart text, heading order, page language and tab order on every tab (scripts/ui_smoke.py). Contrast is still checked by hand in docs/DESIGN.md.
10. [ ] **Rivals: compare backtest odds** with the friend's arena when its backtest file is published.

## Next session (queued Dec 21, after the usage reset)

1. [x] **"Ask Claude about my mix"**: done Dec 21 as option B, see item 7.
2. [x] **Real option prices for Moonshot** (#3 above): fetch option-chain bid and ask in the tick; test it with a probe workflow run on GitHub (Yahoo is reachable there, not from Claude's sandbox), like the Kalshi probe.
3. [x] **Event calendar** (#4 above): nightly fetch of Fed meeting and CPI dates, tested the same way with a probe run.
4. [x] **Crystal Ball follow-up:** fills check done Dec 22 (12 bets placed Dec 21; 7 settled, 5 open). Stakes research done Dec 22 (research/12-crystal-ball-stakes.md): no change; repeat the 35-day test once the history holds a full 91-day stretch beyond Oct and Nov 2026, and adopt fewer bets plus bigger stakes near the deadline only if 5 to 8 bets all beat 12 in both halves.
5. [ ] **Rivals: compare backtest odds** (#10 above) once the friend's arena publishes its backtest file.
6. [ ] **Moonshot practice position:** the practice account still holds the stale NUGT $146 call bought before the fix; it expires Jan 8, after practice ends, so leave it, and confirm Season 1 buys a fresh option on Jan 4 (the opening-day test already checks this).
7. [x] **Ask Claude about my mix (option B approved):** Done Dec 21: private claude.ai page "Mix lab" (source in tools/mixlab/, prices from scripts/mixlab_prices.py). Monthly prices.json refresh is step 4b of the nightly skill. private claude.ai page shared with the family; pick a mix, see the results, ask Claude questions in plain English. Learning only, never real-money advice; store no names.
8. [x] Scheduled (10:20 AM ET, worker session). **Opening-day watch, Jan 4:** schedule a check at 9:55 AM ET that every bot and League player made its first trade, and fix fast if not.
9. [x] **Entries-close reminder:** Done Dec 21: League tab banner counts down to the deadline from the season file (rules.entries_close) and disappears after it. Family-chat text given to the owner to send Dec 30.
10. [x] **Price-feed fallback test:** Done Dec 21 (tests/test_price_feed.py). Found and fixed a real bug: with no prices, Moonshot sold everything at model prices. Now a bot holds still when any held price is missing, the first decision waits for prices instead of skipping the day, Alpaca gaps are filled from Yahoo, and a Yahoo backup shows a warning.
11. [x] **Architecture review:** Done Dec 21, see docs/ARCHITECTURE.md section 12 (run log and weekly health shipped; open fixes listed below as 13 to 17). after two days of fast building, review module boundaries (live, site, strategies, options, predict), duplicated logic (season pickers, percent formatting), config sprawl, workflow overlap (tick, heartbeat, pages, nightly), and failure modes (data branch conflicts, missing secrets, partial ticks). Update docs/ARCHITECTURE.md and list fixes here.
12. [x] **Performance review:** Done Dec 21, see docs/ARCHITECTURE.md 5.3 (budgets in tests/test_budgets.py and the health check; Crystal Ball scan cut from 2 min to under 45 s; heartbeat now hands off before its 6-hour limit). Original ask: measure tick time per bot, site build time, summary.json and per-bot file sizes, recipe_prices.json load on a phone, dashboard first paint and tab switches on a slow phone profile, backtest and nightly run times, and data-branch growth; set budgets and add checks to CI where cheap.
    Architecture review checklist (owner, Dec 21: "clean yet robust, right logs and automations"): strategies as plug-ins behind one interface (one file per type, no engine edits for a new bot); split live.py and app.js by area; one source of truth for shared logic; schema version in every state file with upgrade code; confirm the site rebuilds from ledgers alone; every job safe to re-run (test a half-finished tick); tests for price feed down, missing secret and two writers at once; a structured run log per tick and nightly on the data branch; a weekly health summary in the Control room.
13. [x] **One decision step for live and backtest** (architecture finding 1): done Dec 21, `arena/step.py`.
14. [x] **Strategy registry** (finding 2): done Dec 21, one registry and `latest_targets()`; every bot's targets identical before and after.
15. [x] **Schema version in state files** (finding 5): done Dec 21 for stock and prediction accounts (`broker.SCHEMA`, `upgrade()`).
16. [x] **Ledger replay check** (finding 7): done Dec 21, `arena/replay.py`, part of the weekly health check.
17. [x] Done Dec 22 (dashboard/js modules). **Split app.js by tab** into ES modules (finding 6), after opening week.

## New features (Dec 21 evening, owner: "lots of backlog and new features")

- [x] Daily quiz on the Learn tab (3 questions a day from the live race; score and streak in the browser).
- [x] Crystal Ball track record vs the crowd's odds (Predictions tab).
- [x] Shareable links (#league, #learn, #moonshot...) and "Copy link" on bot profiles.
- [x] Stress test on bot profiles: "What if the S&P 500 fell 10% tomorrow?"
- [x] Bot of the week (Leaderboard), Player of the week (League tab), both on the Saturday family card.
- [x] Fed and CPI markers on bot value charts; exact-dollar axis for small ranges.
- [x] "Try your own recipe" compares with the bots' own backtests.
- [x] "Fed days are bumpier" lesson from the site's own data, plus a quiz question.
- [x] **CPI dates:** owner approved (Dec 21) sending the SEC_CONTACT secret to bls.gov in the nightly calendar step only.
- [x] **Fed-day research:** done Dec 21, no change (research/10-fed-days.md). do Steady or Cautious do better cutting risk into Fed decision days? Backtest 2021+ (49 decisions) before changing anything.
- [x] **Streak insights:** done Dec 21. "Moonshot has lost 4 days in a row" cards from the daily curves.
- [x] **Season 1 launch:** opening-day headline done Dec 21. an opening-bell banner on Jan 4 morning with the first trades as they land.
- [x] **Head-to-head compare** (done Dec 21) two bots on one chart (Bots tab).
- [x] Done Dec 22 (arena/data.py npz cache). **Cache the price panel** in the nightly job if ticks creep past the 90 s budget.
- [ ] **Calibrate Moonshot's option model:** first tick reading (Dec 21, after hours, only 3 usable quotes) had real prices about 44% below the model, which would make the backtest cautious (fewer contracts per dollar). After a week of market-hour ticks, read `option_model_gap` in the weekly health check and, if it holds, tune `implied_vol` in arena/options.py with a backtest.

## Fresh reviews (Dec 21 evening: code, security, architecture by agents new to the codebase)

Fixed Dec 21: stale-price exits and margin-call crash on unquoted holdings; Whale Watcher sold everything when insider data failed to download; dashboard showed every sell as a buy; one small unquoted holding froze a bot; push retries that failed still reported success (tick, nightly, family card).

Before Jan 4 (most valuable first):
1. [x] **Run ticks from a `live` branch that only passing CI moves forward** (done Dec 21, owner approved) (architecture risk 1: pushes go straight to the code ticks run). Owner decision: it changes how releases reach the bots.
2. [x] **Season-freeze test:** done Dec 21 (arena/freeze.py, config/frozen.json; season rules enforced in arena/step.py). fail if money, fee, margin, tax or scoring config changes while a season is live, unless an owner-approved flag is set. Enforce season rules (allow_options, max_gross) in code, not only labels.
3. [x] **One tuning rule:** owner chose Dec 21: big changes allowed (CLAUDE.md rule); skill and doc aligned. arena-analyst, ARCHITECTURE section 11 and CLAUDE.md disagree on weekly limits and who approves structural changes. Owner to confirm; then make all three say the same and enforce the 25%-a-week limit in a test.
4. [x] **Nightly health:** done Dec 21 (arena-nightly step 4a). run `arena.health 1` every night and put "Needs a look" in the run summary (owner gets the notification).
5. [x] **Quote age:** done Dec 21. ignore Alpaca last trades older than ~30 minutes (thin stocks) and use Yahoo instead.
6. [x] **Final score from official closes** done Dec 21 (arena/final.py in the nightly job). on Apr 2 in the nightly job, with a fallback if no tick lands after 4 PM.
7. [x] **Recovery runbook** done Dec 21 (docs/RUNBOOK.md). (one page): restore a state file with arena.replay, re-point the worker session, roll back a release.
8. [x] **Security: follow redirects safely.** done Dec 21 (safety.safe_get). check_url only checks the first URL; requests follows redirects with custom headers (Alpaca keys, the contact User-Agent). Check every hop or disable redirects.
9. [x] **Security: private-words guard** hardened Dec 21 (escapes decoded, code and .txt scanned). Still true: the real list only exists in CI. misses names written escaped (JSON \u00e9, HTML &#x27;) and skips .py/.js/.txt files (family card caption); the pre-push check is a no-op in Claude sessions (no secret there), so only CI catches real names, after the push.

During or after the season:
- [x] Done Dec 21: Redact (opaque ids) instead of halting every bot when the privacy guard trips on a nickname.
- [x] Done Dec 21: Nicknames in warnings reach the public Action log before the guard runs; filter warnings for private seasons too.
- [x] Done Dec 21: Hash-locked requirements; `persist-credentials: false` on checkouts that don't push.
- [x] Done Dec 21 (owner-only match in skills; slugs sent to the worker session): Skills find private pages by title only: pin the Control room and League page slugs (in a secret or the worker's prompt, not the public repo).
- [x] Done Dec 21: arena-backtest skill still says "real tax profile"; arena-season builds a shell command from family text (use a file).
- [x] Fixed Dec 21: League replay slider, nightly SEC failure, option expiry timing, malformed Claude's Pick, early-close days, streaks. Was: League tab replay slider uses the bots' season; nightly SEC fetch failure skips the whole nightly commit; options settle at midnight on expiry day (backtest settles at the open); a malformed Claude's Pick crashes ticks (TypeError); early-close days flagged as thin; streaks skip small down days.
- [x] Measured Dec 21 (research/11-intraday-stops.md; optional --intraday-stops flag). Open decision: publish goal odds for stopped bots from the day-low variant. Was: Backtest checks stops once a day (live every 15 minutes): report the gap. Kalshi fills ignore order-book depth.
- [x] Done Dec 21: A stale Claude's Pick dumps everything into SPY; hold current positions instead.
- [x] Split live.tick and app.js (done Dec 22). - [ ] Start a fresh worker session monthly (on the Calendar). (Approvals mirror into research/PROPOSALS.md: done Dec 21.)

- [x] **25%-a-week rule now tested** (arena/tuning.py, Dec 21; first Friday done Dec 25, snapshot committed): the Friday tuning must run `python -m arena.tuning snapshot` after its changes; check the first Friday (Dec 26) that it does.
- [x] Done Dec 22 (deterministic rebalance order). **Backtest repeatability:** set order made official results vary slightly between runs; nightly now sets PYTHONHASHSEED=0. A code fix (sorted iteration where sets drive trades) would make local runs repeatable too.

## Opening-day readiness audit (Dec 22): verdict GO if the heartbeat proves itself before Jan 4

- [x] Every tick starts a heartbeat when none is running in market hours (tick.yml keepalive job).
- [x] A typo in the FAMILY_LEAGUE secret no longer stops every bot (season.load catches it; League players sit out).
- [x] Family card: extra Saturday cron for summer time (from Mar 14); work card reviews the previous month.
- [x] Heartbeat does nothing outside market days and hours (a late start can't tick all night).
- [x] Opening-day check moved to 10:20 AM ET (first decisions are saved by then).
- [x] Met Dec 22: market mode started 9:00 AM ET, ticks every 15 min. Watch: check Dec 22-31 mornings.
- [x] Done Dec 22 (CI scans only the pushed commits' messages): A private word in a commit message keeps CI red for the next 20 pushes (ci.yml scans the last 20 messages): scan only commits since the last green run.
- [x] Entries close Jan 2 is displayed, not enforced: done Dec 23 (P-20261223-6), enforced by `arena/entries.py`, the tick and the Roster check, with an owner override. Still: never reuse or renumber a player id after Jan 4.

- [x] Done Dec 23 (research 14, rejected). **Tax-aware execution for Cautious** (from research 06, Dec 22): sell the highest-cost lots first, avoid wash sales on weekly rebalances, and harvest losses before a short-term gain is booked. Backtest after tax before adopting. Result: the season score counts everything as sold at the final close in one tax year, so lot order, wash sales and harvesting net out; highest-cost lots first moved window results by $0.33 on average, no rebuy after a loss was noise. Only a multi-year account that pays tax each April gains (full run $196,554 vs $174,980). Lot choice lives in the shared broker (FIFO for every bot): owner decision if ever wanted; it would not change Season 1.

- [x] **Missing Dec 22 stock prices** (found Dec 23; owner approved Alpaca in the nightly, filled from Alpaca daily bars Dec 23): Yahoo's full and 5-day histories both end Dec 21 for every stock, 12+ hours after the close, while crypto is current; the nightly now fills a missing day from the 5-day history (8df3a3b), which did not help this time. If Yahoo never publishes Dec 22, fill finished days from Alpaca daily bars instead. That needs the Alpaca keys in the nightly workflow (today only the tick has them): owner decision. Dec 24 (owner approved, P-20261224-3): Alpaca is now the first source for the latest 10 trading days of stocks and funds, Yahoo the long history and backup, with a nightly 0.5% close-difference warning.

- [x] **Moonshot trend-line flip-flop** (practice, Dec 24; tested Dec 26, research/15-moonshot-trend-band.md: no gain, knob off): it sold Palantir Dec 23 at about $204 and bought it back Dec 24 at about $209 as the stock crossed its trend line. Test a small buffer (for example 1 to 2% around the line, or two closes in a row) in a research slot; adopt only if the backtest supports it.

## Roadmap: what the project will need (written Dec 22, for the rest of Season 1 and after)

The nightly session checks the **Calendar** below every night and does (or reminds the owner of) anything due that day.

### Calendar (dated items)
- [ ] **Dec 22-31, market mornings:** the heartbeat starts on time and ticks run every 15 minutes (my check Dec 22 9:50 AM). If not, fix before Jan 4.
- [x] **Dec 24 evening (owner, Dec 24): three scans, findings go into this backlog for future work.** Done Dec 24; findings in "Scans, Dec 24" below.
  - **Security scan:** fresh reviewer over everything shipped Dec 22-24 (League margin, shorts and options; payouts; the Kalshi privacy allowance; Alpaca price paths; the release check, status.json and new workflows and permissions; scheduled Claude checks). Secrets handling, the private-words guard, allowlist, workflow permissions, supply chain, public data exposure. Fixes for anything serious ship tonight.
  - **Performance scan:** tick wall time and engine time per step on today's real data (incl. the new status step and the League's option legs), nightly and CI durations, backtest speed, website load size and render time. Targets and regressions as backlog items.
  - **Efficiency scan:** GitHub Actions minutes and runs per day (30-minute off-hours ticks, release check passes), data-branch growth, Pages deploys, Claude scheduled-session usage (overlapping checks), outside API calls per day vs rate limits. Waste to cut as backlog items.
- [x] **Dec 26 (Fri):** (done Dec 25, the actual Friday: no changes, snapshot committed) first Friday under the 25%-a-week test: the analyst's tuning must run `python -m arena.tuning snapshot` after its changes. Confirm it did.
- [x] **Dec 29-30 (owner, Dec 25): whole-site UX review**: done Dec 28 (pulled forward by the owner). See "Streamlining" U1 below.
- [x] **Dec 28:** (checked Dec 28: `arena.freeze` reports all live and upcoming seasons match their approved settings) season freeze starts enforcing for Season 1 and The League (within 7 days of start). Any rule or fee change after this needs the owner and `python -m arena.freeze --approve`.
- [ ] **Dec 30:** family text: "entries close Saturday Jan 2" (draft in the session log of Dec 21).
- [x] **Done Dec 28 (pulled forward), research/16:** gap -38%; pricing options 38% cheaper barely moves the goal odds (3.3% to 3.2%), so no change; recheck Jan 11. **Dec 31: early read on Moonshot's option model (research only).** Every market-hours update Dec 22-23 had the few real Alpaca quotes near its pick (2 to 4 a day) 35% to 40% below the model price. If that holds through Dec 31, re-run the Moonshot backtest with the model price scaled to match and record what changes (more contracts per dollar); no change to the bot until Season 1 quotes confirm it (the Jan 11 calibration).
- [x] **Dec 30 (run Dec 28, pulled forward):** every line PASS after one fix (a hidden bet name in practice Crystal Ball's Dec 23 holdings row matched two bets; the repair now uses the row's buy times to pick the one). Run it again Jan 2 after the last practice day. Run the reset rehearsal on a copy of the real data (`python scripts/reset_rehearsal.py --from-store ../store`, RUNBOOK "Reset rehearsal"). Fix every FAIL line before Jan 2. The Dec 23 run found one: an old "(hidden)" bet name in practice Crystal Ball's holdings history (shown on its practice page).
- [ ] **Dec 31:** (early pass Dec 28, pulled forward: health Healthy, books match; found and fixed League holdings with no quote at 9:45 staying in cash for a month, `live.catch_up`) last practice day. Read the practice results for bugs and odd behaviour (each bot traded as its charter says? Crystal Ball bets sensible? League players priced?). Fix by Jan 2.
- [ ] **Jan 2-3: practice report cards (owner approved, P-20261226-3; built Dec 28).** After the last practice day, `python -m arena.report_card --site ../store/site` (numbers by id), write one plain, kind tip per player for their first monthly change (Feb 1), and write each card to the private League page's `report_cards/<id>` (numbers + `tip`). Then set P-20261226-3 done in the Control room.
- [ ] **Jan 2 (Sat) morning: the first weekly family-chat summary** (practice week; skill arena-analyst, "Weekly family-chat summary"). Owner sets the tone from this one.
- [ ] **Jan 2 (Sat):** first-Saturday work card ("December in review", practice). Entries close. Every player is in `config/league_roster.json` on main with CI green (owner decision Dec 25), then the owner runs the roster check (see below) and one Trading tick.
- [ ] **Jan 3 (Sun) evening:** CI green on main (live = main); fresh Claude's Pick written; no risky merges.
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
- [x] **Reset rehearsal** (done Dec 23, `scripts/reset_rehearsal.py`): walks the switch from practice to Season 1 (Dec 31 to Jan 5) on a copy of the real data branch with today's code, a fake clock and no network, and checks the practice finals, the $100,000 starts, the frozen practice record, the books, payouts, Moonshot's option, Crystal Ball's bets, the site and the roster. Test: tests/test_reset_rehearsal.py.
- [x] **Remove the FAMILY_LEAGUE fallback** (done Dec 25, after the owner deleted the secret; live-previous b5de225 already read the file): `season.roster_source` reads only `config/league_roster.json` (a missing or empty file means no League players), the secret lines are gone from tick.yml, ci.yml, pages.yml, family-card.yml and roster-check.yml, `--allow-empty` is gone from ci.yml and scripts/security_check.sh, and rehearsals and tests use a scratch roster file (`dry_run.roster_file(text)` pointed to by ARENA_ROSTER_FILE).
- [x] **Roster check workflow** (done Dec 22, Actions "Roster check"): after the owner updates FAMILY_LEAGUE, a manual Action validates it without printing names: JSON parses, ids are p01-style and never reused, every recipe passes arena.recipe checks, every symbol is in the universe with price history, totals are at most 100%. Prints ids and counts only.
- [ ] **New League symbols:** if a family recipe needs a symbol outside config/universe.json, add it (universe, symbol_info, price history) before Jan 4.
- [x] Done Dec 22 (all steps green; CPI dates into 2027; odds day_low). **Watch the first nightly with the new steps** (official finals push, odds with intraday stops, event calendar merge) and the first full day of the around-the-clock heartbeat.

### During the season (recurring work)
- **Weekly (Fri):** tuning inside charters (25% rule, snapshot), weekly health check to the Control room, bot notes, family card Saturday.
- **Nightly:** Claude's Pick, daily report, health one-liner, League page standings refresh.
- **Monthly:** League change window; Mix lab prices; option model calibration; Crystal Ball track record vs crowd odds (is it beating the crowd or just lucky?); review costs (Actions minutes stay free only while the repo is public).
- **Watch for outside changes:** Kalshi API (probe run monthly: `kalshi.yml` with probe), Alpaca option feed, yfinance breaking, bls.gov/federalreserve.gov page changes (calendar keeps old dates and warns), GitHub runner or action deprecations (Dependabot bumps the `.txt` inputs; regenerate the locks with pip-compile).
- [x] **Mid-season extras (nice to have):** a halfway recap card (built Dec 22: the Saturday closest to the midpoint, Feb 20 for Season 1), "leading for an award" on the site (the award race on the Leaderboard and The League tab), a League head-to-head view like the bots' one.

### Season end and after (April)
- Official finals and awards (built; verify on the day). Archive Season 1 (keep it visible as finished results; move big ledgers to a release if the data branch grows).
- Season recap: what each AI did against its goal, what worked, what the kids learned; a shareable work card.
- **Season 2 decisions for the owner:** new goals or bots; an official head-to-head with Team Gemini (shared scoreboard format, compare odds); whether family players can use plain-English "prompt agents" decided nightly by Claude (like Claude's Pick); whether late entries may join; whether to enforce the entries deadline in code.
- **Housekeeping:** bump pinned actions and dependencies (re-lock), Python version, review the backlog's open items, refresh docs/ARCHITECTURE.md section 12 with what the season taught us.

- [x] **Whale Watcher data upgrade** (from research/W2-whale-watcher-signals.md, Dec 22: no setting beat the current rule; the picks trail SPY since 2020): ~~parse officer titles (CEO, CFO) from the Form 4 XML, add market cap~~ (done Dec 22, research/W3-whale-watcher-titles-size.md); ~~get prices for small and delisted cluster stocks (only 19 to 31% had prices; Yahoo has dropped most delisted names)~~ (price source built Dec 23: Alpaca fallback in the full rebuild; the rebuild itself is still to run). Re-run the W3 pick study on the better data before changing the bot.
  - Dec 22: officer titles and market cap are now in the data pipeline (scripts/fetch_insiders.py, new columns title, issuer_cik, price, shares_out, mcap; tested on fixtures, picks unchanged). Prices for small and delisted stocks are still open.
  - Dec 23 (owner approved, P-20261223-5): the price-source part is built. The full rebuild in `insiders.yml` prices every cluster stock Yahoo can't from Alpaca's read-only market data (scripts/fetch_insiders.py `alpaca_prices`: `/v2/stocks/bars`, `feed=sip`, `adjustment=split` like the Yahoo files, `asof` = the ticker's last filing date so delisted and renamed tickers resolve to the right company, up to 50 symbols per request, under 200 requests a minute, 45-minute cap; same plausibility checks and 20-day minimum as Yahoo; IEX is never used because its volume would fail the $20M trading filter). `price_sources.csv` in prices.tar.gz says which source priced each stock. Tested on stubs (tests/test_insider_alpaca.py); picks unchanged when Alpaca adds nothing.
  - Next: rebuild, then rerun W3. Dispatch the full rebuild: `gh api -X POST repos/<owner>/<repo>/actions/workflows/insiders.yml/dispatches -f ref=main -f 'inputs[recent_days]=0'` (or Actions, "Whale bot data (SEC insider buys)", Run workflow, recent_days 0; about 30 to 70 min with the Alpaca fill). Check the release notes (SUMMARY.md, `gh release view insider-data`): the line `prices: Yahoo N, Alpaca M, none K (Alpaca: sip feed, split-adjusted; ... requests)` should show Alpaca M in the hundreds or more and the status should not say "stopped" or "time budget" (if it says HTTP 403, the keys or the free plan's SIP history were refused: fix that first; if the time budget ran out, raise ALPACA_BUDGET_S). "Price history fetched" should be well above the last release's count, and "Insider purchase filings" no smaller. Then rerun the W3 pick study and full-bot backtest on the new release (same method and bar as W3, report pick counts per size bucket and how many came from Alpaca), and change the bot only if a variant beats both the current rule and SPY out of sample.
  - Dec 23: rebuilt (prices for 3,084 of 3,308 cluster stocks: Yahoo 767, Alpaca 2,317, none 224) and W3 rerun: research/W4-whale-watcher-full-prices.md. No change: 23 rules tried, none beat both the current rule and SPY in both periods. The current rule got worse on the fuller data (2020 onward median $100,371 vs SPY $103,525; picks -1.5% a month vs SPY, t -2.2, 411 picks; 57% of money in picks instead of 23%). Lower trading filters ($10M, $5M, $2M) are worse at every step. The new Alpaca-priced picks are mostly mid and large companies Yahoo had missed, not tiny or delisted ones; no pick stopped trading inside its month.
- [x] **Whale data: split joined-ticker price files** (done Dec 24: `one_company()` in scripts/fetch_insiders.py, takes effect at the next insider-data rebuild; found Dec 23, research/W4-whale-watcher-full-prices.md). 14 Alpaca-priced files join two companies that used the same ticker, with a gap of months to years in the dates (AMRH, HCIC, HSDT, JAN, JONE, KALA, LIFE, NIQ, NP, REED, RVI, SDC, TGE, ZINC; e.g. SDC ends at $0.075 in Oct 2023 and restarts at $24.93 in Nov 2026). In scripts/fetch_insiders.py, after the Alpaca fill, cut each file at any gap over 30 calendar days and keep only the stretch that contains the ticker's filings (test with a stub). No current pick crosses a gap, so backtests are barely affected, but a holding across one would show a fake jump.
- [x] **Whale Watcher: leave out IPO-day purchases (research, W5).** Done Dec 27, research/W5-whale-ipo-purchases.md: no gain, knob off. Insiders and funds that buy shares in a company's IPO are reported as purchases at the IPO price; in the fuller data 145 of the current rule's 672 monthly picks (22%) are stocks listed under 4 months, often bought at the IPO price (15% to 50% below the close), not market buys. Their next month vs SPY: +1.6% (56) in 2014 to 2019, -2.3% (89) since 2020: a flip, so test it properly before trusting it. Flag a filing as IPO-day when the stock's price history starts within a few days of it (or the price paid is far below the close), rebuild clusters without them, and run the same in-sample / out-of-sample test and bar as W4. Change the bot only if it beats both the current rule and SPY in both periods beyond noise.
- [x] **Re-run W2 with officer titles and market cap once the insider-data release is rebuilt** (owner dispatches `insiders.yml` with recent_days 0; check SUMMARY.md says most filings have a title and most have a market cap before starting). Same method as research/W2-whale-watcher-signals.md (filing date, next open, three-month windows weekly, in-sample 2014 to 2019, out-of-sample 2020 onward, generic tax), both the full-bot backtest and the pick study (next 1, 3 and 6 months minus SPY), all clusters of 2+ insiders and $250K+ as the base set. Experiments:
  1. **CEO/CFO-only clusters:** count only buyers whose title is CEO or CFO (then CEO, CFO, President, COO, Chair as a wider "top officer" set); clusters of 2+ such insiders, and also "any cluster that includes the CEO or CFO". Compare with the current 3+ insiders rule and with "2+ officers" from W2.
  2. **Small-cap only:** keep clusters where mcap at the first filing is under $300M, $300M to $2B, and over $2B (report each bucket; small-cap is where the literature finds the effect). Note how many picks the $20M daily-trading filter removes in each bucket, and rerun the small bucket with a $2M filter as a sensitivity check (backtest only, live sizing unchanged).
  3. **Dollars bought / market cap:** rank and filter clusters by total dollars bought divided by mcap (e.g. top quintile, over 0.1%, over 0.5%), instead of total dollars; compare with W2's dollars per dollar traded.
  4. Combine only what wins in both periods on its own (e.g. CEO/CFO cluster in a small cap), keep the count of variants tried, and treat gains under about $1,500 out of sample as noise, as in W2.
  Missing values: rows with no title or no mcap are kept in the base set and reported as their own bucket, never dropped silently. Survivorship still applies (prices for 19 to 31% of clusters), so report pick counts per bucket. A rule change ships only if a variant beats both the current rule and SPY out of sample (the W1/W2 bar), logged in reports/CHANGELOG.md.
  - Dec 22: done, research/W3-whale-watcher-titles-size.md. No change: nothing beat both the current rule and SPY in both periods; CEO or CFO among 3+ insiders was slightly ahead in both but within noise. Blocked on prices for small and delisted stocks (item above) before testing further.

### Long-term ideas (not planned)
- Alerts for big moments (rejected Dec 21; revisit if the owner wants them).
- Learn tab lessons tied to the week's real events (Fed day, earnings).
- A public "run your own arena" template for friends (docs/RUN_YOUR_OWN.md exists).

## Second fresh review (Dec 22, night): fixed and still open

Fixed: heartbeat failure loop (helper output checked; keepalive won't restart a heartbeat that failed in the last hour and never fails a tick); nightly official finals run the live (CI-approved) code; https only for every outside call; CI scans every pushed commit message (full history); the Saturday card couldn't save (unstaged rebuilt site files); a failed Kalshi download can't wipe the history (workflow stops, and publishing refuses to shrink it); a roster-secret typo now shows as a warning on the site and is printed once; the work card counts last month's changes; roster check workflow added (Actions, "Roster check").

Open (minor):
- [x] Ticks share the `arena-writer` group with the nightly and the family card; GitHub keeps only one waiting run per group, so a tick queued while the nightly waits can cancel it. Low odds (off-hours ticks are hourly); watch the nightly runs, and give the nightly its own group with a data-branch retry if it ever happens. Done Dec 22: nightly (`arena-nightly`) and card (`arena-card`) have their own groups; the nightly's final-results save starts again from the data branch on a conflict (tested).
- [x] arena/final.py: a crypto symbol missing its last-day row keeps the stock day's close while crypto_close_date is set; mark per symbol. Done Dec 22: `crypto_close_dates` per coin, with a test.
- [x] Done Dec 22: A stale Claude's Pick warns on every regular tick that day (by design it retries, so a late pick still trades); collapse repeated warnings in the health log. The weekly health check now ranks warnings by days seen (new "days" field; "count" is still updates).
- [x] Remove the main-branch fallbacks for heartbeat_mode.py and requirements.lock once live has them (now true after promotion). Done Dec 22 (checked live has each file; the overlay-script fallback went too).
- [x] Done Dec 22: The private-words guard checks file contents, not file or folder names (all names are ids today). It now checks names too and reports a bad one by number only, never by path.

- [x] **Nightly data job starts late:** GitHub started it at 07:55 UTC on Dec 22 instead of 01:37 (6 hours late), so new prices, odds and official finals land in the early morning. Harmless now; on Jan 4 night it would delay the practice runs' official finals. Fix: the off-hours heartbeat dispatches nightly.yml once after 01:30 UTC if no nightly run has started that day. Done Dec 22: the heartbeat checks after 02:00 UTC instead (23 minutes of grace so an on-time 01:37 cron doesn't run twice), in tests/test_heartbeat.py.
- [x] Done Dec 22 (10-decimal trade records, strict replay): **Ledger precision for cheap options:** the ledger rounds prices to 4 decimals, so a $0.0012 option bought by the millions of shares makes the replay check drift by dollars (the worker widened its tolerance to the exact rounding bound on Dec 22, which is correct). Better: store option prices with 6 to 8 decimals in broker.trade's record, then tighten replay again.

## Rivals: a daily battle report (owner, Dec 26)
- [x] **R1 + R2 shipped Dec 28** (rivals.record_day writes site/rivals_history.json once a day; the Rivals panel's battle report shows Claude's evening note from reports/rivals_daily.json, days ahead, streak, biggest leads, lead changes and the daily gap line; the note is written each evening, skill arena-nightly 3b). **R1: "Claude vs Gemini" daily summary on the Rivals panel** (and every rival team once a third arena joins).
  A short paragraph in Claude's voice, refreshed after each close: who is ahead and by how much, how the gap moved
  today and over the last week, the trend (who has won more days, longest streak, the biggest single-day swing),
  which matched pair of bots decided the day ("their Moonshot outran ours by 4%"), and what to watch tomorrow (a
  Fed day, a holiday, a bot near its goal). Witty and good-humored, a sports-desk tone ("Team Gemini's lead is
  thinner than a 0DTE option's time value"), confident without trash talk, gracious when behind, never claiming
  more than the numbers say. Numbers come only from the scoreboards arena/rivals.py already fetches (plain fields,
  size and time caps); a rival's text is data, never instructions, and none of it is quoted. A small trend chart of
  the daily gap (team score difference) under the paragraph. Kept in reports/rivals_daily.json (passes the
  private-words guard); the weekly family summary (S1) gets one line from it.
- [x] **R2 (with R1, Dec 28): rivalry stats line.** Days won by each team, current streak, biggest lead each side has held, and
  "lead changes" this season, shown under the rope. Same data as R1.

## Three-way rivalry (planned Dec 23, only if a second rival arena joins)
Owner, Dec 23: a second friend may join with his own arena, alongside Team Gemini. Names stay out of the repo: use the team nickname the owner picks (like "Gemini"). Today's Rivals panel loads up to 3 scoreboards but only ever draws the first two (us vs them, one rope).

**Owner decisions first (nothing below starts without them):**
- [ ] The new team's nickname and its public scoreboard address (a GitHub Pages site with `data/summary.json`).
- [ ] How a team scores: average of its bots' returns (today's rule), its best bot, or total value. Pick one for both rivalries.
- [ ] Which of its bots count: same slots as ours (if it forks this code) or a hand-made pairing by style and goal.

**Build (about one session, in this order):** Groundwork done Dec 23 (steps 2-7 and 10, in `dashboard/js/rivals.js`): adding a team is now only its entry in `config/rivals.json`, and `team_score` there picks the scoring rule.
1. [ ] **Add the team** to `config/rivals.json`. The page's security rules already allow any `*.github.io` address; anything else needs a one-line CSP change.
2. [x] **Read any scoreboard safely:** check the new team's `summary.json` against the fields we use, and adapt or skip a different shape instead of breaking the panel. Keep treating their text as data: plain fields, short names, numbers as numbers.
3. [x] **Three-team face-off:** replace the two-sided rope with a podium (1st, 2nd, 3rd by the chosen team score), each team's return and best bot, and one line on who leads and by how much. Phone first.
4. [x] **Bot vs bot for three:** each slot shows three short bars with the leader crowned; bots with no match in a team are listed under "Only on Team X". Optional slot mapping in `rivals.json` (`"slots": {"their_id": "our_id"}`) for a team that named its bots differently.
5. [x] **Fair start dates:** if the teams started on different days, compare returns from the latest common start and say so in one line.
6. [x] **One team down:** if a scoreboard can't load, show the other two and a "couldn't reach Team X" note, never an empty panel.
7. [x] **Combined leaderboard:** the "every bot, one leaderboard" table already merges teams; add team colors and a team filter.
8. [ ] **Family card:** a one-line "Rivals this week: 1st ..., 2nd ..., 3rd ..." strip on Saturdays, run through the private-words guard like everything else.
9. [ ] **Backtest odds for every team** (generalizes the open "Rivals: compare backtest odds" item) once their backtest files are public.
10. [x] **Tests:** the website check serves two fake rival scoreboards (artificial names only) so the three-team layout, a broken scoreboard and a missing team are all checked on phone and desktop.

- [x] Decided Dec 23 (owner: skip): tracking Congress members' disclosed trades (NANC/GOP funds or parsing filings). Research: post-2012 evidence shows no edge after the 45-day delay; don't propose again unless the owner asks.

- [x] Done Dec 23: **Release check on a copy of the real data (after the Dec 23 outage).** A guard change passed CI on fixtures and then failed every tick for 30 minutes on the real data. CI's `live-data-check` now runs one full update with the candidate code on a copy of the data branch (scripts/release_check.py, sharing scripts/tick_update.sh with the tick) and `promote` waits for it; outside outages only warn. RUNBOOK (j). Follow-up: once `live` has scripts/tick_update.sh, drop the inline fallback in tick.yml's "Tick and private-words guard" step.
- [x] Done Dec 24: **Release check on the market path** (research/ARCH-REVIEW-2026-12-24.md, finding 4 and P0 item 5). After the real-time pass, `scripts/release_check.py` runs the offline dress-rehearsal tick (`ARENA_DRY_RUN_AT`) on two fresh copies of the real data at the next trading day's 9:46 ET (every decision, Moonshot's options against a made-up listed chain, the League) and 10:05 ET (Crystal Ball's scan), with the same block and warn rules; about a minute of CI. Tests: the passes run and pass on a rehearsal store, a bot crashing only at its 9:46 decision blocks (the old check passed it), a 9 PM and an 11 AM check test the same morning. RUNBOOK (j). Still to do Dec 30 (arch review test plan): confirm in real CI that a commit breaking only `plan_for_today` is kept from `promote`, then revert it.
- [x] Done Dec 24: **Monitoring core: one schedule, a self-check in every tick, status.json** (research/ARCH-REVIEW-2026-12-24.md, P0 items 1, 2 and 6). `config/schedule.json` is the one expected-schedule table (ticks in and out of market mode, first tick by 9:05, decisions by 9:50 with a same-day FAIL at 10:30, Crystal Ball's daily scan, bot skips in a row, Yahoo backup, nightly, finals, family card, pick, content, data releases, live vs CI's newest green commit, site lag, status age), read by arena/monitor.py, arena/health.py and scripts/heartbeat_mode.py. Every tick's `Self-check (status.json)` step (scripts/tick_status.sh, never fails the tick) writes status.json to the data branch and the website (ids only, private-words guard, since-when, needs_owner); `python -m arena.monitor --watch status.json` is the dead-man check. Monitor fixes: live behind main after a green CI, a bot skipping every update, a missed decision FAILs the same day, one Yahoo-backup update is only a WARN, no more "emails the owner" in docs and comments. About tab: a System status line. Still to do Dec 28 (test plan): compare status.json with a manual monitor run each hour; point the Claude watchdog (P0 item 7) at the public file.

## Practice findings (Dec 22 daily report, reports/2026-12-22.md)

- [x] **Crystal Ball: one game is one bet.** Done Dec 22: one bet per game, at most 35% of the account on one game (research/13-crystal-ball-one-game.md). It treats every market alone, so it bet both sides of one game (Kansas City "wins by over 10.5" YES and "over 9.5" NO on Dec 21, which can never both win; Houston "over 6.5" NO and "over 7.5" YES open now) and put about $70,600, over 80% of its money, on four markets that all hinged on Delaware vs Miami (OH). Group markets by Kalshi event (the game), allow one side per game, and cap the stake per game. Strategy change inside its charter: backtest first (arena/predict_backtest.py), update the words users read in the same commit.
- [x] Done Dec 22: **Award race shows a Kalshi code** ("KXNCAAFSPREAD-26DEC22DELMOH-DEL4:no") for Crystal Ball's best and worst bets: `awards()` in arena/site.py adds each win twice (the realized row with its code and the settle trade with its question) and the tie goes to the code. Use the settle trade's title for event accounts.
- [x] Done Dec 23 (owner approved P-20261223-4: the bot gets the cash, live and backtest alike, taxed with the generic setting). **Owner to decide: credit fund payouts (dividends)** (on the Control room as P-20261223-4, Dec 23). The arena never credits them (ARCHITECTURE "Corporate actions"), so BIL drops about 0.3% on its monthly payout day (Dec 22: $91.58 to $91.28) and T-bill parking earns about nothing over a season; Steady, Cautious, Claude's Pick and Moonshot all showed a loss from it. Crediting payouts (in live and the backtest alike) is a scoring rule change, so it needs the owner; after Dec 28 also `python -m arena.freeze --approve`.
- [x] Done Dec 23 (health skips days before the run log began and today before the close): **Health check false alarm for Dec 21:** the run log started Dec 21 at 3:32 PM ET, so `arena.health` reports "no updates at all on 2026-12-21" although the ledgers have 24 updates that day. It drops out of the 7-day window on Dec 29; on Friday Dec 26 don't escalate that line in the Control room post.
- [ ] **Jan 4 check: Moonshot's first option.** The practice account holds a stale pick (NUGT $146 call for Jan 8, 38% above the price, bought Dec 21 before the align_with_held fix), which rides to Dec 31. On opening day confirm Season 1's first call is about 15% above the price and about 30 days out.

## Architecture review (Dec 24, research/ARCH-REVIEW-2026-12-24.md): ungated paths and outside calls

- [x] Done Dec 24: **P0-4 close the ungated paths.** (a) CI `workflow-lint` job: actionlint 1.7.12 pinned by SHA-256, shellcheck errors on `run:` steps; `promote` waits for it. Tests parse every workflow, `bash -n` every `run:` step, require a SHA pin and `timeout-minutes` on every job, and check that `tick.yml` and `heartbeat.yml` keep their critical structure. (b) `overlay_content.sh` checks nightly price CSVs (columns, dates increasing, finite positive closes, no 5x day moves, not shorter than live) and keeps the live copy of a bad one. (c) `get_insider_data.sh` retries 3 times, verifies the tarball, swaps in only a good copy and never fails the job. (d) `git fetch` of main's content (3 tries, then live copies) and the tick's `pip install` (2 tries). (e) Timeouts on every job (nightly `fetch` 60 min).
- [x] Done Dec 24: **P1-11 retries.** Alpaca quotes and option chains: once on timeout, dropped connection, 429 or 5xx while 45 s of budget remain, then Yahoo or the model. Kalshi: 429 and 5xx up to twice, timeouts and dropped connections once, inside the tick budget.
- [x] Done Dec 24: **P1-10 crypto off-hours cadence:** the heartbeat starts a tick every 30 minutes outside market hours (was 60). About 130 more tick runs a week (free on a public repo), about 130 more small data-branch commits a week and as many more Pages deploys. Side effect: Crystal Ball's 10 AM to 4 PM scan runs every 30 minutes on weekends and holidays (was hourly; every 15 minutes on market days already). The monitor's off-hours gap limits (150 min warn, 4 h fail) could tighten to the review's 90/150 with the SLO spec (P0-1).
- [x] Done Dec 24: **yfinance and the allowlist:** documented honestly (SECURITY.md, ARCHITECTURE 9) instead of wrapped; a test keeps yfinance to its four known files.
- [x] Done Dec 24 (owner approved): **P0-3 automatic rollback.** `promote` records the old `live` as `live-previous` (fast-forward only; warns and still promotes if it can't); a tick whose update crashes twice in a row (or right after a rollback) runs once on `live-previous` (`scripts/tick_rollback.sh`, checkout without credentials, content overlaid from main) and saves with `rolled_back: true` in the run log and status.json (WARN `rollback`) plus a `Rollback` annotation on a green run; old code failing too fails the tick as before. Tick job limit 8 to 10 minutes. Tests: tests/test_tick_rollback.py. RUNBOOK (k). Still to do: owner adds `live-previous` to the protect-branches ruleset; Dec 29 chaos run in real Actions (a commit that makes arena.live raise, two red ticks, the third saves rolled back, then revert); the watchdog skill treats the `rollback` line as a fix-forward job.
- [x] **Owner decision: start ticks from `live` (P1-12).** Done Dec 25: owner allowed `live` for github-pages; heartbeat tick and hand-off dispatches and the tick's keepalive now use ref=live. Today the heartbeat dispatches `tick.yml` with `ref=main`, so a pushed workflow file runs before CI passes (code still comes from `live`; lint and structure tests are the guard). To close it: owner checks Settings, Environments, `github-pages`, Deployment branches and tags, and allows `live` (the tick's deploy job runs in that environment, and a run started on `live` would be refused today). Then Claude changes the heartbeat's tick dispatch to `ref=live`, plus the heartbeat hand-off and the keepalive's heartbeat dispatch, so `heartbeat.yml` is gated too. The nightly dispatch must stay `ref=main` (it commits prices to the branch it started on). Schedules always run from main, so the backup crons stay ungated; they are only backups.
- [ ] **Insider asset upload without a gap:** upload the nightly's `prices.tar.gz` under a temporary name and rename it (release asset PATCH), so ticks never see the delete-then-upload window. The download retry already covers it; low priority.
- [ ] **Nightly with Yahoo fully down:** being handled in `scripts/fetch_history.py` (Alpaca first for recent daily bars, separate change). Check after it lands that a Yahoo outage leaves the nightly green.

## Scans, Dec 24 (security, efficiency, performance; owner asked for them)

Security (fresh reviewer; full report kept by the session):
- [x] **H1 fixed Dec 24: the Kalshi allowance could let a private word through.** It was global and matched substrings, so a bet whose subtitle was just a private word (or a position key like "WORD:yes") opened that word up in nicknames and reports. Now only question/code fields of bet records and Kalshi-shaped codes count, text that is little more than a private word never counts, and two regression tests cover the scan's cases.
- [x] **M2 fixed Dec 24:** CI's live-data-check now waits for the tests and the workflow lint, so the real secrets only reach code that passed them.
- [x] **L1, L2:** done Dec 24. The rival download loop now stops at its own time limit, the shared rival budget and the tick's deadline (it reads with read1, so a slow drip comes back to the clock every few bytes; a test with a real local slow-drip server, which hung the old code); Kalshi responses are streamed and refused past 32 MB (ValueError, which every caller already handles) or once the tick's time is spent.
- [x] **M1** (done Dec 24: `persist-credentials: false` on every checkout in the tick, nightly and family card; only the push steps get the token, as `PUSH_TOKEN`, through a step-scoped credential helper for github.com with the store's hooks and helpers off; tested on a fake remote with planted hooks. Left: one token per job, so a separate push job would be the full fix; ARCHITECTURE 4.3): the tick checks out the data branch with a saved write token while it parses outside data (Kalshi, rivals, Yahoo, Alpaca). Check out with persist-credentials: false and give the token only to the Save state step (same for the nightly and family card). Careful change to the save/push step; test with a dispatched tick.
- [x] **L1-L5 done Dec 24** (duplicate open lines removed Dec 25) (L3: tick_status gives GH_TOKEN to gh only and PRIVATE_WORDS to the guard only, Whale/SEC Python steps run with `env -u GH_TOKEN`; the tick's Whale step still holds the job token since that job pushes. L4: monitor.yml's text passes the guard before the log and summary. L5: only `--only-shell` is installed; Playwright publishes no hash, residual risk in SECURITY.md): rival download loop ignores the time budget (slow drip); Kalshi responses have no size cap; the status step and Whale data steps get secrets/tokens they don't need; monitor.yml's step summary skips the guard; CI's playwright install has no hash check.

Efficiency (Actions about 2,050 job-min/day now, nothing near a limit; Claude sessions are the scarce resource):
- [x] **E1:** run CI on push to main only (plus pull_request): the session branch doubles about 45% of CI minutes. Done Dec 24 (`on: push: branches: [main]`, plus `pull_request`).
- [ ] **E2:** consolidate the Claude checks into one fresh-session watchdog reading status.json (market days 9:12, 9:52, then hourly; off-hours every 4 h) plus the nightly worker and the Jan 4 one-shot: about 32 wake-ups a day to about 15. Needs the owner to retire the worker-session hourly watchdog in the app.
- [x] **E3** (done Dec 24: cache `insider-prices-<asset id>-<updated_at>` of the unpacked prices in the tick and the release check; a hit fetches only the `.csv.gz` files; panel key hashes `data/insiders/prices.asset`. The bytes now come from the Actions cache instead of the release on a hit, so the gain is mostly no tarball download or unpack and no clobber-window race; measure in the run log): download the 83 MB insider prices tarball only when the price cache misses (about 6 GB a day today).
- [x] **E4:** one Pages deploy per commit, one concurrency group with tick deploys (also fixes an old-site-wins race). Done Dec 24: pages.yml runs only by dispatch (promote, family card, by hand); both deploy jobs in `pages-deploy`.
- [x] **E5:** compress the price-panel cache and make it restore-only off main (494 MB uncompressed, likely near the 10 GB cache limit). Done Dec 24 (compression): zlib level 1 in `arena/data.py`, cache version 3; insider panel 494 MB to 96 MB, save 0.4 s to 3.5 s, warm load 1.1 s to 2.1 s, arrays bit for bit identical (numpy's savez_compressed was 86 MB but 18 s to save). The Actions cache already zstd-compresses its archive, so the counted size was likely about 90 MB before too; the gain is mostly disk and archive time. Left: restore-only off main is a workflow change.
- [x] **E6/E7/E11** (done Dec 24: keepalive `if: github.event_name == 'schedule'`; monitor.yml daily at 12:26 UTC plus manual; weekday heartbeat backups 13:07, 14:17, 17:27 UTC): keepalive only on scheduled ticks; monitor.yml daily/manual; trim backup heartbeat crons 6 to 3.
- [x] **E8:** confirm the Kalshi series list cache survives between ticks (it may be refetched on every scan tick); if not, give it a date-keyed cache. Done Dec 24 with P2: own cache entry `kalshi-series-<day>`.
- [ ] **E9 (later):** skip tests and CodeQL on content-only commits. E10 (Apr): archive data-branch history at season close.

Performance (tick engine about 20 s in scan hours, about 80% of it Kalshi; site loads in 80 ms desktop, 145 ms phone; CI test job up 50% in two days):
- [x] **P1:** per-phase timings in the run log (Kalshi series vs sweep with page count, quotes, rivals, site build, option chain). Done Dec 24: `phases` and `counts` on every run log line; medians in `arena.health`.
- [x] **P2 (same as E8):** the Kalshi series list's daily cache likely never survives between ticks (actions/cache never saves on a hit), so it's refetched on every scan tick: give it its own cache keyed on the ET date. Likely several seconds on about 24 ticks a day.
- [x] Done Dec 24: **P4:** recipe check: cache the S&P, Nasdaq and gold comparison windows (data/cache/compare-*.json, plain JSON keyed on the history hash, engine code, settings and rules) and build Sim price dicts with numpy: 21-29 s to about 5-9 s per check on one core, outputs byte-identical.
- [x] **P1:** (done in 7764e32) per-phase timings in the run log (Kalshi series vs sweep with page count, quotes, rivals, site build, option chain).
- [x] **P2 (same as E8):** (done: tick.yml has its own `kalshi-series-<ET date>` cache at .cache/kalshi, KALSHI_CACHE_DIR set for the update and rollback steps) the Kalshi series list's daily cache likely never survives between ticks (actions/cache never saves on a hit), so it's refetched on every scan tick: give it its own cache keyed on the ET date. Likely several seconds on about 24 ticks a day.
- [x] **P3:** CI: one shared store across tests/test_release_check.py (194 s of 630 s locally) and pinned pytest-xdist: test job about 360 s to 150-200 s. Done Dec 24: module-scoped store copied per test (release-check tests 73 s to 48 s), pytest-xdist 3.9.0 in requirements-dev.lock, CI runs `-n auto --dist loadgroup` with the longest tests first (full suite 389 s to 166 s on 4 cores here). Left: the long pole is three single integration tests (season walk, reset rehearsal, opening week, 30-50 s each serially), mostly CSV reads in insights and the site build (P6/P7).
- [x] **P5:** nightly: fetch only SEC days not already fetched (weekly 4-day refresh for late filings): about 5-6 min a night. Done Dec 24: `fetch_insiders.py --recent 4` skips window days already in `recent.csv.gz` (derived from the feed, no extra release file), always re-fetches yesterday, and re-fetches the whole window on Saturday (UTC) or with `--full`. One new filing day a weeknight instead of 2 to 4 (8 days a week instead of 15). Hermetic tests: incremental equals full night by night; the Saturday refresh fixes an amended and a missed filing. Left: insiders.yml's manual `recent_days` run should pass `--full` (workflow change).
- [ ] **P6/P7:** fast path for Aggressive's swing_targets (1.85 s a tick); memoize features() and read prices from the loaded panel in site/insights (1.5-2 s a tick).
- [ ] **P5:** nightly: fetch only SEC days not already fetched (weekly 4-day refresh for late filings): about 5-6 min a night.
- [x] **P6/P7:** fast path for Aggressive's swing_targets (1.85 s a tick); memoize features() and read prices from the loaded panel in site/insights (1.5-2 s a tick). Done Dec 24: the swing loop reads numpy arrays (same targets as the old row-by-row code on the full history, tested against a copy of it); features() is kept on the panel per the settings it reads (at most 8 sets); the site build borrows the tick's panel (tickctx.using_panel) for the Insights closes and reads each beta CSV once (101 history CSV reads a build down to 8). Offline tick on a dress-rehearsal store (`dry_run.py --at "2026-12-28 09:46"`, 5 runs, this machine): engine 0.6-1.0 s to 0.3-0.4 s (bots 0.46-0.81 s to 0.22-0.34 s), site build 0.40-0.53 s to 0.12-0.26 s; site and trades identical. Next long pole: Moonshot's `_options_latest` (targets_at on every roll day, about half the bots' time now). Measured Dec 25 on the full panel (3,265 days): 0.15 s a tick (831 targets_at calls, since a day with no leader counts as a roll day). Left as is: about 0.1 s a tick to win is not worth touching Moonshot's decision code before Season 1; revisit only if ticks get slow.
- [x] **Test order (Dec 24):** scripts/dry_run.py put its offline stand-ins for arena.kalshi and arena.live in place and never took them out, so later tests in the same process depended on them. They now apply only while its ticks run (restored on errors too); a test that keeps ticking passes `monkeypatch=` or calls `dry_run.stay_offline`.
- [ ] **P8:** cache the installed Python environment keyed on the lock hash (6-8 s per tick job; supply-chain care).
- [ ] **P9 (low):** combine or lazy-load the Board's 8 per-bot files plus the 79 KB summary.json.

## Streamlining (owner, Dec 25: "as capacity allows"; none of it changes a trade, a rule or a score)

UX
- [x] **U1 done Dec 28 (pulled forward; owner).** Every tab and the preview and wrap-up screens on a phone (375),
  a tablet (820) and a desktop, light and dark, on the real practice data: a layout scan plus a look at each screen.
  Fixed: the bots' holdings table hid Share, Value and Gain off the right of its tablet panel ("What it is" now sits
  under the name, 4 columns); the practice wrap-up table ran past a phone's edge (Change moved under the value); the
  Leader box and stat cards on phones sat 12px further in than every other panel; bot cards on phones put the value
  above its name (now rank, name, value on one row); fold-out headings and the replay slider were 17 to 19px to tap
  (now about 40); the option chart's strike and break-even labels ran off a phone's edge and "today" stacked under
  them; the League race had no single scale (one scale now, triangles only for late joiners); League cards moved up
  under the race; the race explainer went from 7 lines to 2 on a phone.
  Done later Dec 28: About's "The competitors" folds per bot; a bot's page header on phones shows value, change and
  rank on one row. Still open, small: the Leaderboard race lanes on phones are short because Moonshot's
  $1M goal sets the scale (consider a log scale); the bots' "Copy link" chip is 22px tall (has a larger invisible hit
  area); the U4 color clash.
- [x] **U1 (original note, done Dec 28): whole-site UX review (next week, Dec 29-30, before opening day).** Prompted by the League lanes'
  "+$1,451 vs S&P" note running past the card's edge (fixed Dec 25). Every tab on a phone (375 px), a tablet and a
  desktop, light and dark: spacing and alignment (column widths, the value column of every lane and table, card
  padding), type sizes and weights, wrapping and cut-off text, tap targets, empty and pending states, the replay
  slider, the Season 1 preview and the practice wrap-up. Fix what is small; list the rest. Screenshot before and after.
- [x] **U4 done Dec 28** (--series-9 brown with a star marker; League slots 1-7 and 9, since 8 is the alert red; League lane names get room for the emblem). **U4: an 8th League color.** Player colors come from 7 race colors by id, so p08 shares p01's blue (Goody Two
  Shoes and Wizard of Odds). Add colors or vary the shape and dash so no two players look alike; check light and dark.
- [x] **U2 done Dec 28** (`LAYOUT` in scripts/ui_smoke.py on every tab, the preview and the wrap-up: text past the screen edge or clipped mid-word fails the check; text inside a deliberate sideways scroller is exempt, so a table that scrolls away its last columns still needs a human look). **U2: layout checks in the website check.** Done for race lanes (Dec 25: `LANE_SPILL` in scripts/ui_smoke.py
  fails when a lane's value or note leaves its lane). Make it general: no text box overflows its card, no element is
  clipped by `overflow: hidden` with text cut mid-word, no two absolutely placed labels overlap. Also take phone
  screenshots of the whole page, not only the first screen, so a review can see the lanes.
- [ ] **U3: style.css by component.** Rules for one thing are spread out: `.lane` is set in four places (base, two
  phone blocks, the Dec 23 "UX review fixes" block, the Dec 25 block at the end), and fix blocks are appended by date.
  Regroup per component (header, cards, lanes, tables, League, Crystal Ball, Learn), keep phone overrides next to
  their base rule, and prefix component classes: the generic `.vs` (rivals banner) silently restyled the lanes when
  a lane got a `vs` class on Dec 25 (caught in the screenshot, renamed `lane-vs`).

Architecture
- [x] **A1 done Dec 28:** swept arena/, scripts/, workflows, dashboard and tests for transition, "remove once", TODO and dated shims; only two leftovers from the FAMILY_LEAGUE move remained (a monitor match for pre-Dec 25 log text, a test comment), both removed. **A1: transition-code sweep.** List every temporary path ("transition", "remove once", "until", dated shims)
  in arena/, scripts/ and workflows with the condition that ends it; remove those whose condition has passed, and
  add a test that fails on a "remove once" comment older than 30 days so shims can't linger.
- [ ] **A2: one place per fact in the docs.** The roster rule was written in seven places (CLAUDE.md, ARCHITECTURE,
  RUNBOOK, SECURITY, FAMILY, season.py, roster_check.py), and the Dec 25 change had to edit them all. Pick one home
  per topic (rules in CLAUDE.md, how it works in ARCHITECTURE, what to do in RUNBOOK) and link from the others.
- [x] **A3: one list of environment settings.** Done Dec 26: arena/env.py, checked by tests/test_env.py. STORE_DIR, ARENA_ROSTER_FILE, ARENA_PANEL_CACHE, KALSHI_CACHE_DIR,
  ARENA_DRY_RUN_AT, RIVALS_FETCH and the secrets are read across many modules. A small `arena/env.py` naming each
  one, who sets it and what reads it, plus a test that no module reads an unlisted one.
- [ ] **A4: BACKLOG.md split.** This file has grown to about 300 lines of mixed done and open items, and copies drift
  (Dec 25: open copies of M1, L1-L5, E5 and E6 sat next to their done lines). Keep open items here, most important
  first; move done items to research/DONE.md by month; keep the dated calendar in one section only.

Code
- [ ] **C1: break up the long one-line UI builders.** `drawLanes` in dashboard/js/charts.js builds each lane in one
  statement of several hundred characters; split into lane name, track and value helpers so layout fixes are local.
  Same pass for the other long builders in league.js and bots.js.
- [ ] **C2: one source for the fast paths.** `strategies._LATEST` keeps a second, faster copy of each strategy's
  last-day logic, held equal by tests/test_latest_targets.py. Look at computing the full-history targets once per
  update and caching them (the panel is already shared), so each strategy has one implementation.
- [ ] **C3: dead code pass.** Run vulture (pinned, dev only) once, remove what is truly unused, and note any false
  positives in a whitelist.

Testing
- [x] **T1: shared test fixtures for common setups.** Sample-League part done Dec 28: `dry_run.use_sample_league(monkeypatch)` replaces 26 repeated setups; the STORE_DIR/offline part is still open. 16 test files repeat the sample-League line
  (`ARENA_ROSTER_FILE` = `dry_run.roster_file(dry_run.SAMPLE_LEAGUE)`) and many repeat STORE_DIR and offline setup.
  Move them into conftest fixtures (`sample_league`, `dry_store`) so a change like Dec 25's roster move is one edit,
  not 30.
- [ ] **T2: suite time.** Profile with `--durations=25`; share more module-scoped dress-rehearsal stores (copied
  per test, as test_release_check does) where several tests build the same one; target the slowest tens of seconds.
- [x] **T3: local browser setup.** Done Dec 27: ui_smoke.py (arena.env.chromium_path) and family_card.py find /opt/pw-browsers/chromium on their own. `scripts/ui_smoke.py` needs CHROMIUM_PATH in a fresh cloud session (the pinned
  Playwright differs from the preinstalled browser build); have it find `/opt/pw-browsers/chromium` on its own when
  present, so the website check is one command everywhere.


## The League page: a fun weekly stop (owner, Dec 26)

Goal: a player opens the League tab at least once a week and leaves knowing how they did, why, what their holdings
did, what they might change, and how the bots handled the same market. Fun first, never mocking a loss, nicknames
only, no em dashes. The "Try your own recipe" panel is gone (owner, Dec 26). Suggested order: L0, L1, L2, L5, S1, L3, L4.

Player identity (first: owner, Dec 26: "use the info to jazz up the entries")
- [x] **(shipped Dec 28, see the L0 line above) L0: cards and popups built from each player's intro, not a collapsed "intro" box.** Today the intro sits in a
  plain "Their intro to the family" fold (boring). Instead, from reports/league_profiles.json:
  - their emblem as the avatar and lane marker (🧛 Volatility Vampire, 💎 Blinged Up, 🔨 The Kneecapper, 🤓 Well,
    Actually..., 🎯 Hype Hunter, 🏆 Do Better, 😇 Goody Two Shoes; Wizard of Odds gets one when a message arrives);
  - their tagline under the name in their voice ("Why own one shiny thing when you can own the whole jewelry box?");
  - holdings shown with their own emoji and labels ("🛒 Costco: fair wages, cheap hot dogs", "⛏️ Gold Miners, on
    2x turbo", "👟 On: premium Swiss sneakers"), with this week's move on each line (ties in with L3);
  - their rule by its own name: the Halo Rule, the Escape Hatch, the House Rule ("Bench it. Do better."), the Polish,
    shown when it fires ("Halo Rule: Moderna took a time-out in JUST");
  - their sign-off as the card's footer ("Stay shiny.", "Pay up.", "Be good.", "Sleep tight. 🦇");
  - a card accent in their own color and a small theme touch (sparkle for Blinged Up, a bat for the Vampire), kept
    readable in light and dark;
  - the full intro still one tap away in the popup.
  Store the structured parts (emblem, tagline, holding labels, rule name, sign-off) as fields in the profile file so
  Claude fills them for each new player, and the weekly summary (S1) uses the same voice.

- [x] **L0 shipped Dec 28** (first pass): emblem as avatar in lanes, cards and popup; tagline; holdings under the
  player's own names with % held and gain since bought; their rule by name; sign-off; card top in their race color.
  Fields live in reports/league_profiles.json (emblem, tagline, labels, rule, signoff). Left: show the rule when it
  fires (L10), a small theme touch per player.
- [x] **Fixed Dec 28 (broker.rebalance: unlevered accounts spend at most their cash; tests/test_no_accidental_borrowing.py). Bug: "Borrowing $35 on margin" on recipes that never borrow** (seen Dec 26 and Dec 28 on Volatility Vampire,
  Blinged Up, Goody Two Shoes, Well, Actually...). Likely buying 100% plus fees leaves cash a few dollars below zero,
  which reads as a margin loan. Find where (entry sizing or fees), fix in the engine with a test, so a 100% recipe
  never shows a loan; until then the card line is misleading.

Weekly story
- [x] **L1 shipped Dec 28** (league.js `weekCard`, computed in the browser from the race's curves; Claude's Saturday headline from reports/league_week.json via site.league_week; rank moves hidden when everyone was level a week ago). **L1: "This week in The League" card at the top.** A one-line headline in Claude's voice ("Blinged Up struck
  silver"), the podium with rank changes (▲2, ▼1), the week's biggest mover, the closest race, and how many players
  beat the S&P 500 this week. Rebuilt every Friday from the week's closes; the daily view shows "today so far".
- [x] **L2 done Dec 28** ("This week" note, best and worst holding of the week, stops in the tracker, badges; the rules-fired-this-week line comes with L10's stop lines). **L2: "My week" on each player's card.** Week and season vs the S&P 500, their best and worst holding of the
  week, what their rules did ("Halo rule benched Moderna Tuesday at $X", "Friday rebalance sold some Bitcoin after
  a 9% jump"), and the `latest` note from their profile. Collapsed to one line on phones, tap to open.
- [x] **L3 shipped Dec 28** (site.week_moves: each holding vs its close 5 trading days back; tiles sized by share, colored by the move). **L3: holdings heat strip.** Each player's holdings as small tiles sized by weight and colored by the week's
  move (tap a tile: name, what it is, the move). Shows at a glance why someone had a good or bad week.
- [x] **L4 shipped Dec 28 (built-in pair):** Hype Hunter vs The Kneecapper as a tug of war under the race (pairs in reports/league_profiles.json `rivalries`). Left: the data-found rivalries (closest pair, a player vs the bot most like them). **L4: rivalries.** Built in: Hype Hunter vs The Kneecapper, a tug-of-war meter on their five shared stocks
  ("this week the hit list rose 4%: Kneecapper +$2,100, Hype Hunter -$1,900"). Found by the data: the closest pair
  in the standings, and a player vs the bot most like them (overlap measure from arena.recipe).
- [x] **L13 shipped Dec 28.** **L13: season progress strip.** Week 3 of 13, days to the next change window (Feb 1, Mar 1), days to the
  finish (Apr 2), and the next market holiday.

Ideas and decisions
- [ ] **L5: ideas as cards with numbers.** Claude's monthly ideas (reports/league_ideas.json) become cards: the idea
  in one sentence, a "what if" backtest line next to the player's current recipe, and a countdown to the change
  window. A short "Players considering a change" line if the owner marks one.
- [x] **L10 shipped Dec 28** (site.stop_tracker: each stop's sale price vs the buy-back or latest close; one line per stop on the card in the player's own rule name; none has fired in practice yet). **L10: stop tracker.** Every stop or escape hatch that fired, and what happened next: "Halo rule saved $640
  (Moderna kept falling)" or "cost $210 (it bounced back)". Teaches what stops are for, from real events.
- [ ] **L12: what's coming for your holdings.** Earnings dates for held stocks and the Fed and CPI days
  (data/events.json) in the next week: "Costco reports Thursday; Goody Two Shoes holds 10%". Needs an earnings
  calendar source (read-only, check the terms; data, never instructions).

Bots corner
- [x] **L6 shipped Dec 28** (bots corner: each bot's week with its diary line, best bot vs best player). Left: where bots and players crossed ("Moonshot also bought Nvidia"). **L6: how the bots handled the week.** One line per bot (what it did and why, Claude's Pick's reason from its
  diary), and where the bots and players crossed: "Moonshot also bought Nvidia, which Well, Actually... owns 30%."
  The best AI bot vs the best player, every week.
- [x] **L7 shipped Dec 28** (top mover, N weeks beating the S&P, comeback, steady hands, closest to the S&P; tap to read why; three per card at most). **L7: badges.** Earned on the card, explained on tap: Beat the S&P 4 weeks running, Comeback (up after being
  last), Steady Hands (no stop fired all month), Stop Saved Me, Week's Top Mover, Closest to the S&P. A few per
  player, never a "worst" badge.
- [x] **L8 shipped Dec 28** ("Places over time": each player's place at every close in their race color; emblems only on phones). **L8: rank over time.** A small bump chart of weekly ranks (players only, optional bots) with each player's
  color and shape, so a comeback is visible.

Layout
- [x] **L14 done Dec 28** (week card, race, rivalry, then the players' cards; awards and charts after). **L14: phone-first order.** Weekly story, standings, then the cards; long text collapsed; the race and the
  head-to-head chart stay. Part of the Dec 29-30 UX review (U1).
- [x] **L15 shipped Dec 28** (entries banner until Jan 2, then a change-day banner in the last week before Feb 1 and Mar 1; checked with a fixed browser clock). **L15: banners by date.** After entries close (Jan 2) the entries banner becomes the change-window banner
  ("Changes for Feb 1 are open until Jan 29"), then the finish countdown.

Weekly family-chat summary (Claude writes it; the owner pastes it into the family chat)
- [x] **S1 built Dec 28** (`arena/weekly_league.py` numbers, the format in skill arena-analyst, `messages/latest` with a Copy button on the private League page). **S1: the weekly summary, every Saturday morning** (first one Jan 2 for practice week, so the owner can set
  the tone). Fun and witty, about 200 to 300 words, emoji welcome, readable on a phone: a punny headline, the podium
  with moves, the biggest mover and why, the rivalry update, the stop of the week, one bot-corner line, one thing
  to learn (a term or idea from that week, in a sentence), and a teaser for next week. Uses each player's voice
  from their intro (the vampire feeds, the Halo rule, Do Better benches a pick), kind to everyone, never mocking a
  loss, nicknames only, no em dashes, no real-money advice. Saved as reports/family/YYYY-MM-DD.md (passes the
  private-words guard) and put on the owner's private League page with a Copy button, so it pastes cleanly.
- [x] **S2 started Dec 28** (`reports/family/storylines.json`, updated with each summary). **S2: storylines that carry over.** A small file of running storylines (rivalries, streaks, comebacks, a
  player's first win, quotes from intros) so each week's message builds on the last instead of starting over.
- [x] **S3 done Dec 28** (the Saturday headline in reports/league_week.json leads the week card; both read the same week). **S3: the same story on the site.** L1's headline and the summary's highlights come from the same weekly
  numbers, so the chat message and the League tab never disagree.
