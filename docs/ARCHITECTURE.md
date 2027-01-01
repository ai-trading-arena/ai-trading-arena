# AI Trading Arena: Architecture and Design

Status: **approved and running** (2026-12-20). Setup is done; the practice run started Dec 21 and Season 1 starts Jan 4. Section 11 records the decisions made so far.

## 1. What we are building

A simulated trading competition. Agents ("competitors") each get a fictional
$100,000 brokerage account, trade real instruments at real market prices with
realistic costs and taxes, and compete over a fixed window ("season"). No real
money and no real orders, ever.

**Season 1** (Jan 4 to Apr 2, 2027, 63 trading days, opening bell to closing bell):

| Competitor | Goal (after tax) | Personality |
|---|---|---|
| Moonshot   | $200,000 (Season 1; $1M in practice) | Real listed call options on its momentum leader, sized by "bold play" (more while far from the goal), plus leveraged momentum |
| Staccato | $250,000   | Swing trades 3x ETFs: buys sharp dips in an uptrend, sells on the bounce |
| Tempo     | $125,000   | Momentum: the top 3 climbing ETFs, up to 2x, gold, bonds or T-bills when the market trend turns down |
| Harmony   | $110,000   | Risk parity across stocks, bonds, gold and steady sectors (only what is above its trend line, at most 60% in one fund) |
| Whale Watcher | none yet | Buys stocks with big insider-buying clusters (SEC Form 4 filings), monthly; spare money in SPY |
| Crystal Ball | $200,000 (stops betting there; practice run $500,000) | Prediction markets on every topic except violence, crime and death: bold-play bets on near coin-flip Kalshi event contracts, up to 12 open, one per game (at most 25% of the account on one game, owner rule Dec 23), scanned 10 AM to 4 PM (public market data, simulated fills) |
| Magnum Opus | none | Portfolio chosen nightly by Claude's judgment (formerly Claude's Pick), traded by plain code under real-money rules: no borrowing, leverage, options or crypto |
| Blue Chip | none | Real-money quality: the 6 strongest of 13 large, steady companies above their trend line; defensive funds and T-bills when the market's trend breaks; never borrows |
| HODL My Beer | $200,000 | Crypto breakout: waits in T-bills, buys Bitcoin, Ether or Solana on a breakout to a new high, steps off when it fades |
| Distortion | none | Started from the owner's Volatility Vampire recipe: 35% Bitcoin, 35% 3x chip stocks (SOXL), 30% gold, rebalanced weekly; tuned by Claude within its charter from there |
| **S&P 500 (benchmark)** | none | Buys SPY at the first open and never trades. The yardstick. |

Whale Watcher and Crystal Ball were built during the research phase and **join on
Jan 4 win or lose**: the point of the arena is to see how AI does against these goals, not
to field only bots that look good on paper. Both already trade in the practice run. A bot
marked `"pending"` in a season file shows on the dashboard as "in testing" and doesn't trade.

**The League**: family members enter plain-English portfolio recipes under
nicknames. It runs beside Season 1 with the same dates and cash, on its own public League tab
(nicknames only); see `docs/FAMILY.md`. Since Dec 24 (owner decision) recipes may borrow, sell short and buy calls
and puts, under the same broker rules as the bots (section 6).

The goals are deliberately extreme. The point is to see how an agentic system
attacks an impossible target, how it fails, and what we learn. Every bot is
judged against the boring alternative: just buying an S&P 500 fund. Beating
it, net of costs and taxes, is the real test.

Short-term gains are taxed as ordinary income, so each competitor has to earn
well above its goal before tax. The scoreboard ranks on **after-tax value at the
final close**, because that is what you would actually keep.

Later seasons add more criteria and new competitors, including agents designed by
family members. The architecture treats "season" and "competitor" as first-class from
day one so that is a config change, not a rebuild.

## 2. Design principles

1. **Code trades, Claude thinks.** Every tick is plain deterministic Python, so trading costs zero Claude usage and can't hallucinate an order. Claude does analysis, research, review and engineering on a schedule.
2. **Real, not flattering.** Fills cross the spread and pay slippage and fees; margin rules and margin calls are enforced; taxes are computed lot by lot with wash sales. If the simulation errs, it errs against us.
3. **No look-ahead.** Decisions use data available at decision time only; backtests fill at the next open.
4. **Every change is versioned and explained.** Strategy versions, releases and parameter tweaks are logged, so you can see why a competitor behaved as it did.
5. **Fair competition.** All competitors see the same prices at the same tick and pay the same costs. Season rules cap what each one may do.
6. **Cheap to run.** Free GitHub Actions for compute, static files for the UI, and a Claude budget sized to the Pro plan.

## 3. System overview

```mermaid
flowchart LR
  subgraph GitHub["GitHub repo"]
    subgraph Actions["GitHub Actions (free compute)"]
      T[Tick runner<br/>every 15 min in market hours]
      H[Nightly job<br/>prices, event calendar, finals,<br/>backtest, odds]
    end
    M[(main branch<br/>code, config, skills,<br/>prices, backtests)]
    D[(data branch<br/>state, ledgers, run log, site JSON)]
    P[GitHub Pages<br/>live dashboard]
  end
  subgraph Claude["Claude (your Pro plan)"]
    A[Daily analyst + reviewer]
    R[Researcher<br/>Dec 21 - Jan 3]
    BL[Builder<br/>ships approved items]
    CR[Control Room page<br/>claude.ai artifact + db]
  end
  Q[Market data<br/>Alpaca real-time, Yahoo fallback]
  Q --> T & H
  M --> T & H
  H -->|prices, backtests| M
  T --> D --> P
  D --> A
  A -->|proposals| CR
  CR -->|your picks| BL
  BL -->|release| M
  R -->|strategy candidates + backtests| M
  You((You: phone / Mac)) --> P & CR
```

## 4. Components

### 4.1 Engine (`arena/`, Python 3.12)
| Module | Job |
|---|---|
| `broker.py` | Simulated account: fills, fees, Reg T + FINRA 4210 margin, margin calls, PDT rule, FIFO tax lots, wash sales, option expiry; short selling for League accounts (Dec 24: `state["shorts"]`, ledger sides SHORT and COVER); tier 2 spreads (Dec 29: the sold leg in `state["shorts"]`, the pair in `state["spreads"]`, `open_spread`/`close_spread`, collateral held aside by `free_cash`) and LEAPS margin (`state["leaps_margin"]`) |
| `taxes.py` | Incremental federal brackets, NIIT, state tax, $3K loss limit, carryforward |
| `options.py` | Option symbols, Black-Scholes model for backtests, strike/expiry rules; League recipe legs, tier 2 spreads (`trade_spreads`, `snap_spreads`, `spread_numbers`) and LEAPS rules |
| `data.py` | History panel loader (cached in `data/cache`), live quotes (Alpaca, else Yahoo), option quotes (Alpaca) |
| `strategies.py` | Strategy types in one registry (see 4.2) |
| `step.py` | One trading step (`guard()` then `decide()`) shared by the live tick and the backtest |
| `backtest.py` | Full-history run + rolling 63-day "season windows" scoring |
| `live.py` | One tick: quotes, mark, stops, margin, decisions, simulated fills, save. Each bot runs on its own (one bot's error skips only that bot) |
| `tickctx.py` | The tick's one time budget (4 minutes) that Kalshi, rival and quote requests check, plus warnings raised below the tick's report |
| `store.py` | Reads and writes state, ledgers, site JSON and the run log on the data branch |
| `season.py` | Seasons and competitors from `config/seasons/`, plus The League roster (`config/league_roster.json`, a season's `roster_file`) |
| `site.py` | Builds compact JSON for the dashboard |
| `rivals.py` | Rival arenas' public scoreboards (`config/rivals.json`, up to 3, `*.github.io` only), fetched by the tick and Pages into the site's `rivals.json`; visitors' browsers never call another site |
| `insights.py` | Each bot page's Insights box (what moved it, best and worst holdings, how it is deciding, Moonshot's options bet size and why; Crystal Ball's bet stats, latest market scan and bet timeline) and Magnum Opus's diary (each night's pick with the next trading day's result), written into the bot's own detail file. `coinflip.py`: exact coin-flip odds for the Learn card on bold bets |
| Checks and tools | `final.py` (official finals: closing prices; options at the real bid, or intrinsic with no quote; crypto at the quote of the first update after the final bell, per the Season 1 rules with the rival arenas), `freeze.py` (season freeze), `tuning.py` (25%-a-week rule), `health.py` (run-log summary), `monitor.py` (is everything OK right now), `replay.py` (state vs ledgers), `privacy.py` (private-words guard), `safety.py` (simulation only), `odds.py`, `overlap.py`, `recipe.py`, `roster_check.py` (League roster), `entries.py` (entries close: the record of who is in, by id and recipe fingerprint), `calendar.py` (NYSE days), `config.py` (config loader) |
| Other bots | `claude_pick.py` (Claude's Pick), `predict.py`, `kalshi.py` and `predict_backtest.py` (Crystal Ball) |

All of these are built and running. The backtest runs every bot over every 63-day window since 2014, with
windows in parallel processes.

### 4.2 Strategy plugins and competitors
A **strategy** is a Python class with one required method:

```python
class Strategy:
    def decide(self, ctx) -> Decision:   # ctx: prices, history, account, calendar, season rules
        ...                               # Decision: target weights and/or explicit orders
```

A **competitor** is a strategy plus parameters, an owner and a budget:

```json
{ "id": "moonshot", "owner": "claude", "strategy": "momentum_options@v3",
  "params": {...}, "goal": 1000000, "edit_policy": "claude-tunable" }
```

Three ways to make a competitor, so future seasons can include non-programmers:
1. **Code strategies** (Claude-built, like Season 1).
2. **Recipes**: a no-code JSON built from blocks (universe, signal, sizing, risk rules, exits) using a form in the Control Room. Beginner-friendly: "buy the 3 strongest tech stocks, sell if down 10%".
3. **Prompt agents**: someone writes a plain-English strategy; Claude compiles it into a recipe at season start and shows the result for approval. It never runs arbitrary code.

Season rules then decide, per competitor: allowed instruments, max leverage,
whether options are allowed, how often its owner may change it, and its Claude
budget, so a beginner's agent and a Claude agent compete on equal terms.

### 4.3 Runner (GitHub Actions)
| Workflow | When | Typical run |
|---|---|---|
| `tick.yml` | Every 15 min on weekdays, about 8 AM to 5 PM ET (an hour later in summer time); hourly on weeknights and every 4 h on weekends (crypto). Its `keepalive` job, on scheduled ticks only (efficiency scan E6, Dec 24: a tick the heartbeat started means a heartbeat is running), starts a heartbeat if none is running | ~3 min |
| `heartbeat.yml` | Runs around the clock, one at a time: starts `tick.yml` every 15 min in market hours (9 AM to 50 min after the close, New York time, NYSE days) and every 30 min otherwise (crypto marks, stops and margin; 60 min until Dec 24), handing off to a fresh run before GitHub's 6-hour job limit. Any scheduled tick starts a heartbeat if none is running (`keepalive` job in tick.yml); three weekday backup start times (13:07, 14:17 and 17:27 UTC; six until Dec 24, scan E11) and two off-hours ones too. Tick's own schedule is the last backup | up to ~6 h per run, mostly sleeping |
| `nightly.yml` | 8:37 PM ET Mon to Fri (9:37 PM in summer time): daily prices, Fed and CPI event calendar, insider and Kalshi data, official final results for a finished season, then the official backtest and goal odds. A late scheduled run skips itself if the heartbeat already started tonight's run (`once` job) | 11 to 13 min |
| `pages.yml` | Started by CI's `promote` job once `live` moves to a tested main commit, by the family card, or by hand: one deploy per commit (no push trigger since Dec 24; it deployed old live code first, then promote deployed again). Its deploy job and the tick's share one queue (`pages-deploy`, job level, running deploys finish, the newest waiting one wins). A push that fails CI, and the nightly's own commit (the workflow token starts no workflows), show their content at the next tick | ~1 min |
| `family-card.yml` | Saturday 9:41 AM ET: the family card, plus the work card on the first Saturday of a month | a few min |
| `insiders.yml` | Quarterly, or on demand: SEC insider purchases (with officer title and market cap at filing time) + prices (Yahoo, then Alpaca's read-only market data for stocks Yahoo lacks, owner approved Dec 23), published as the `insider-data` release | ~15 to 20 min |
| `kalshi.yml` | Monthly, or on demand: settled Kalshi markets for Crystal Ball's backtest, published as the `kalshi-data` release | hours (5.5 h limit) |
| `ci.yml` | Pushes to `main` and pull requests (not other branches: a Claude session's branch carries the same commits it then pushes to `main`, so CI ran twice; efficiency scan E1, Dec 24): tests (on every core with pytest-xdist, `-n auto --dist loadgroup`), CVE scan, bandit, website check, private-words guard, workflow lint (`workflow-lint`: actionlint pinned by version and SHA-256, with shellcheck's error checks on `run:` steps); on main also `live-data-check` (one real-time update with the new code on a copy of the real data branch, then the next trading day's 9:46 and 10:05 ET updates offline on fresh copies); then `promote` records the old `live` as `live-previous` (the tick's rollback code) and moves `live` to the tested `main` commit | a few min |
| `roster-check.yml` | By hand, after a roster commit (CI already checks `config/league_roster.json` on every push): adds the data branch checks (new vs existing ids, the entries record), naming problems by player id only | ~1 min |
| `codeql.yml` | Every push to main and weekly: CodeQL security scan | a few min |
| `monitor.yml` | On demand, plus one backup run a day at 12:26 UTC (hourly until Dec 24, scan E7): the same `python -m arena.monitor` every tick already runs at its end (section 4.3a). Read-only; it never fails a run and never emails (owner, Dec 23): FAIL lines show as warnings in the run summary. Its text passes the private-words guard before it reaches the public log or summary (scan L4); on a hit only the counts are shown | under 1 min |

Ticks share the `arena-writer` concurrency group, so two ticks never write state at the same time. The nightly
(`arena-nightly`) and the family card (`arena-card`) have their own queues, because GitHub keeps only one waiting
run per group; each writes files a tick doesn't and retries its push with `pull --rebase`. GitHub's scheduler can be late by a few minutes; the engine
uses the actual quote time, never the scheduled time. A health check flags
missed ticks on the dashboard. Every job has a `timeout-minutes` (a test checks it), so a hung download can't hold
a queue for GitHub's 6-hour default; the nightly's `fetch` job stops at 60 minutes (it takes about 12).

**What reaches the bots without passing CI, and how each is guarded (architecture review, Dec 24):**
- **Workflow files.** Since Dec 25 (owner allowed `live` in the github-pages environment) the heartbeat starts
  `tick.yml` and its own hand-off with `ref=live`, and the tick's keepalive restarts the heartbeat on `live`, so the
  workflow files the bots normally run have passed CI too. GitHub still runs schedules from main, so the backup
  crons run `tick.yml` and `heartbeat.yml` from main as soon as they are pushed (the code they run still comes from
  `live`), and the nightly stays on main because it commits prices to the branch it starts on. Guards: CI's `workflow-lint` job (actionlint) and `tests/test_external_calls.py`, which
  parses every workflow, runs `bash -n` on every `run:` step, and checks that `tick.yml` and `heartbeat.yml` keep
  their critical structure (live checkout, step order, permissions, queues, timeouts, hand-off). Residual risk: a
  push to main reaches the next tick before CI finishes, so a workflow change that is valid but wrong still runs
  once. Closing it needs ticks dispatched with `ref=live`, which needs an owner setting (BACKLOG, owner decisions).
  The nightly must stay on `ref=main` because it commits prices to the branch it was started on.
- **Nightly content from main** (`scripts/overlay_content.sh`): JSON files must parse, and price files
  (`data/history/*.csv`) must have the usual columns, dates in increasing order, a finite positive close on every
  row, no day-to-day move over 5x, and must not end earlier than the live copy. A file that fails keeps the live
  copy (or is left out if live has none) with a warning. If main can't be fetched after 3 tries, the update goes
  on with live's copies.
- **The insider tarball** (`scripts/get_insider_data.sh`): the nightly's `--clobber` upload deletes and re-uploads
  the file, so a tick can find it missing or cut short. The script tries 3 times, checks the tarball unpacks, swaps
  it in only then, and never fails the job: Whale Watcher waits if it has no data. Since Dec 24 (efficiency scan E3)
  the 83 MB tarball is downloaded only when it changed: the tick and the release check first read the release
  asset's id and upload time ("Whale data version"), an `actions/cache` entry `insider-prices-<id>-<time>` holds the
  unpacked price files, `price_sources.csv` and `data/insiders/prices.asset` (the version they came from), and on a
  hit only the small `.csv.gz` filings files are fetched. A changed asset, a missing cache entry or a release that
  can't be read means the full download, as before. The price-panel cache key hashes `prices.asset` instead of the
  tarball, which is no longer kept after unpacking.

**Write tokens (security scan M1/L3, Dec 24).** Jobs that read outside data and also push (the tick, the nightly,
the family card) check every branch out with `persist-credentials: false`, so no token sits in `.git/config` while
Kalshi, rivals, Yahoo, Alpaca, SEC or Chromium run. Only the push steps (tick "Save state", nightly "Save final
results" and "Commit", card "Save and publish") get the job token, as `PUSH_TOKEN`, and hand it to git through a
credential helper for github.com that reads it from the step's environment (never on a command line, printed or
saved), with the checkout's own hooks and credential helpers switched off. Steps that read the run list or download
release assets (Whale data, rollback decision, self-check) pass `GH_TOKEN` to `gh` only; the Python they run gets
`env -u GH_TOKEN`, and the self-check's monitor gets neither the token nor `PRIVATE_WORDS` (only the guard does).
Residual risk, stated plainly: GitHub gives one token per job, so in a job that must push, the token those `gh`
steps hold can write, and code that already runs inside the job (a process left running, a changed git config in
the store) could still reach a later step. Moving the push into its own job would close that (backlog).

**Retries on outside calls**, all inside the tick's 4-minute budget (`arena/tickctx.py`): Alpaca quotes and option
chains are asked again once after 1 s on a timeout, dropped connection, 429 or 5xx while 45 s of budget remain,
then fall back to Yahoo or the model price; Kalshi retries a 429 or 5xx up to twice and a timeout or dropped
connection once (2 s, then 4 s backoff); `git fetch` of main's content tries 3 times; the tick's `pip install`
tries twice (pip also retries each download itself); saving state retries its push 4 times. If Yahoo is fully
down at night, the nightly's price step is being changed to take recent daily bars from Alpaca first
(`scripts/fetch_history.py`, separate change).

### 4.3a Monitoring: the schedule and status.json (Dec 24)
The principle (architecture review, Dec 24): GitHub Actions heals infrastructure, Claude heals code, and the owner is
contacted only for what only the owner can do. Each layer watches the one below it through one file.

- **Expected schedule:** `config/schedule.json` is the one table of what should happen when, in New York time and
  calendar-aware (trading day, half day, holiday, weekend, season start and end): tick cadence and gap limits in and
  out of market mode, the first tick by 9:05, every live non-pending bot decided by 9:50 (FAIL the same day at
  10:30), Crystal Ball's daily scan, consecutive bot skips, Yahoo-backup limits, the nightly, official finals, the
  family card, Magnum Opus's pick, content and data-release freshness, `live` against CI's newest green commit, the
  website's lag and status.json's own age. `arena/schedule.py` loads it (built-in defaults with the same numbers if it
  is broken); `arena/monitor.py`, `arena/health.py` and `scripts/heartbeat_mode.py` read their limits from it, so the
  alarms and the clock always agree. `python -m arena.schedule [date]` prints a day's plan.
- **Self-check in every tick:** after the update and the private-words guard, the tick's `Self-check (status.json)`
  step (`scripts/tick_status.sh`, `continue-on-error`, 2-minute limit, no trading secrets) reads the run list and
  releases with the workflow token (`actions: read`), runs the monitor and writes `status.json` on the data branch
  and `site/status.json`, which the Save state step commits and the Pages artifact publishes as `data/status.json`.
- **status.json:** generated time, overall OK/WARN/FAIL and since when, a one-line summary, day type and mode, the
  next expected event, `stale_warn_after` and `stale_fail_after`, code and content commits, `rolled_back` and `rollback` (the tick ran the previous release, RUNBOOK (k)), and one line per check
  (`id`, `level`, plain `text`, `since`, `needs_owner`). Ids only; lines matching the private-words list are hidden.
- **Dead-man:** every tick rewrites it, so its age says whether the arena is alive (20 minutes in market hours, 75
  otherwise; WARN at 1.5x, FAIL at 3x). `python -m arena.monitor --watch status.json` is the whole watchdog check (one scheduled Claude task since Dec 29: 12:12, 4:12 and 8:12 AM, hourly 9:12 AM to 4:12 PM and 8:12 PM ET),
  on the public file, with no credentials. The About tab's System status line (`dashboard/js/status.js`) reads it too.
- **Nothing emails.** The monitor and the self-check never fail a run; Claude's scheduled checks read status.json and
  fix what they can, and tell the owner only about `needs_owner` lines or a FAIL they could not fix.

### 4.4 Claude loop (scheduled cloud sessions on your account)
Each job is a **repo skill** in `.claude/skills/`, so every session follows the
same written playbook:

| Skill | Cadence | Output |
|---|---|---|
| `arena-nightly` | Every night (11:43 PM ET) | Entry point: picks the skills to run from the date, plus a nightly health check |
| `arena-pick` | Nightly | Magnum Opus (formerly Claude's Pick): chooses the portfolio, explains it, writes `config/claude_pick.json` |
| `arena-research` | Daily, Dec 21 to Jan 3 | Implements and backtests one algorithm family per day; writes `research/<topic>.md` |
| `arena-analyst` | Every trading day after the close (the practice run too, before Jan 4) | Market + portfolio report on the dashboard; on Fridays, tunes the rule-based bots inside their charters and limits |
| `arena-reviewer` | Daily, same session as analyst | 3 to 6 proposals (UX, reporting, algorithms, data, infra), each with evidence, effort and risk |
| `arena-builder` | Nightly: backlog items before Jan 4; during a season, approved items and strategy changes (no approval needed inside a charter) | Implements picks and strategy changes, runs tests + backtests, commits to main with a changelog entry |
| `arena-backtest` | Used by the others | Standard way to run and compare backtests |
| `arena-season` | On demand | Create/close seasons, add competitors (incl. compiling prompt agents) |

**Guardrails on self-improvement:**
- **Charters** (`config/charters.json`): each bot has its own goal and strategy family (convexity, swing trading, trend following, diversified allocation, smart money, prediction markets, judgment). Bots must stay distinct; a weekly overlap check flags any two that drift together.
- **Autonomy (owner, Dec 20):** Claude may make any strategy change, big or small, inside a bot's charter without asking, as long as it chases that bot's goal and stays simulation-only. Every change is backtested (2014-2019 to build, 2020+ to check) and logged with its reason in `reports/CHANGELOG.md`.
- **Cadence:** rule-based bots are tuned weekly (Friday night), at most 25% per setting per week, inside written limits; structural changes ship when evidence supports them, not after one bad day. Magnum Opus is decided nightly.
- The builder can't change season rules, money, fees, taxes or the scoring formula. Those need your direct ask.
- Every release is a commit on `main` (the release record is `reports/CHANGELOG.md`; there are no release tags), and the bots only run commits that passed CI (the `live` branch), so any release can be reverted.

### 4.5 User interface
Two surfaces, both phone friendly:

1. **Live dashboard** (GitHub Pages, refreshed every tick):
   - Leaderboard with progress-to-goal bars
   - Equity curves vs. S&P 500
   - After-tax value and tax owed
   - Positions, trade blotter, cost breakdown (fees, slippage, interest, tax)
   - Daily Claude report, backtest odds, health status
   - Tabs: Leaderboard, Bots, The League, Learn, About (Crystal Ball's bets live on its bot page; #predictions links open it)
   - The League's standings board (Dec 29): each League season in `summary.json` carries `board` from `arena/site.py` (`league_board`): standings with places moved since the previous NYSE close, pools of commentary lines (the page picks one per pool by the New York date), category crowns, and each player's recipe change (`recipe_change`: the roster's `"next"`, plus an optional `"changes"` list of earlier ones) with its return since against the S&P 500. Per-day ranks come from each player's daily closes (their equity ledger on the data branch), so no extra history file. Each League card's `stop_watch` is its holding closest to the safety net
   - Practice wrap-up (`practice.js`, #practice, linked from About): final practice standings for the bots and The League, the bugs practice caught and what changed for each bot. `arena/site.py` writes `practice_wrapup.json` from the practice seasons and freezes the standings in the store (`practice_record.json`) once every account has its official final, so it stays the same after Season 1 starts; the words come from `reports/practice_wrapup.json`
   - Season 1 preview (`preview.js`, #preview, linked from the Leaderboard until Season 1 starts, then from About; P-20261225-2): each bot's goal, its chance from past 3-month stretches, a typical and a bad season after tax and its one-sentence personality. `arena/site.py` (`preview()`) writes `preview.json` from `data/backtest/results.json` and `odds.json` (goal odds from the start while they are for this season from $100,000, else the backtest's hit rate); missing files leave the numbers out. The family card's Jan 2-3 "Meet the bots" card adds a preview box from the same file
   - Each bot page's Insights box (`insights.js`, written by `arena/insights.py`) the rival arenas' battle report and head-to-head or podium (`rivals.js`), and the Championship Cup scoreboard and cup board (one line per cup, opening to each team's entries) at the top of the Leaderboard (`cup.js`), both from the site's `rivals.json`, and the cup points over time chart under the scoreboard (`cuptrend.js`, from `rivals_history.json`)
2. **Control Room** (private claude.ai page, opens in the Claude app):
   - Proposals list with checkboxes (your picks are saved in the page's database and read by the nightly builder)
   - Release notes
   - Later: season setup and the no-code strategy builder

## 5. Data, storage and performance

### 5.1 Data sources
| Need | Source | Notes |
|---|---|---|
| Live stock/ETF quotes | Alpaca market data (free key) | Real-time IEX feed; Yahoo fallback |
| Live crypto | Alpaca crypto | 24/7 |
| Option quotes (live) | Alpaca options market data | Real bid/ask only (Season 1 rules v5, Dec 28): no quote, no trade; a held contract keeps its last real quote up to 2 trading days, then intrinsic value |
| Daily history | Alpaca market data for the latest 10 trading days of stocks and funds (SIP feed, split-adjusted, read-only; owner approved Dec 24, P-20261224-3); Yahoo via yfinance for the long history, crypto, ^VIX, payouts and as the backup | 2014 onward, about 75 symbols, nightly refresh into `data/history/` on main (`scripts/fetch_history.py`). Each night the two sources' closes are compared on the shared days and any gap over 0.5% is a warning in the run log (Alpaca's close is used). Only finished sessions are written, half days included |
| Volatility regime | ^VIX daily | |
| Event calendar | Fed decisions (federalreserve.gov), CPI (bls.gov), nightly into `data/events.json (and data/earnings.json, next earnings date per stock from scripts/fetch_earnings.py, for the League's coming-up list)` | Fed-day option for strategies, chart markers and lessons on the dashboard |
| Insider buying | SEC Form 4 filings | Whale Watcher; `insider-data` release, quarterly plus recent days nightly (`fetch_insiders.py --recent 4`: only days not yet in `recent.csv.gz`, plus yesterday; the Saturday run re-fetches the whole window for missed or changed filings; `--full` forces it) |
| Prediction markets | Kalshi public market data (read-only) | Crystal Ball, live and backtest |
| Rival scoreboards | Other arenas' public GitHub Pages sites (`config/rivals.json`) | Read-only, fetched server-side by the tick and Pages (`arena/rivals.py`), never by visitors' browsers |
| News/sentiment | Claude analyst session only | Expensive; used for daily context, not per tick |

### 5.2 Storage layout
Fast-changing live data is kept off `main` so 15-minute ticks don't bloat the code history:

```
main branch                              data branch (written by workflows only)
  arena/          engine                   seasons/<id>/state/<comp>.json   current account (<200 KB)
  config/         rules, universe,         seasons/<id>/ledger/<comp>/trades.jsonl, equity.jsonl, holdings.jsonl
                  seasons/<id>.json        site/  summary.json + per-competitor JSON (what Pages serves),
  .claude/skills/                                 family/ and work/ cards
  dashboard/      UI source                runs/<YYYY-MM>.jsonl             one line per tick (health log)
  data/history/   daily prices (nightly)
  data/backtest/  results + odds (nightly)
  data/events.json  Fed and CPI dates (nightly)
  reports/        daily reports, CHANGELOG
  research/       notes
  docs/
```

Insider filings and Kalshi history are GitHub release files (`insider-data`, `kalshi-data`), downloaded when needed.
The merged price panel is cached in `data/cache/` (not committed; ticks keep it with the Actions cache) as a zlib-compressed `.npz` of plain arrays, loaded with `allow_pickle=False` and checked against a hash of its inputs (cache version 3, Dec 24: the insider panel is about 96 MB instead of 494 MB, loads in about 2 s, bit for bit the same). The recipe check's S&P 500, Nasdaq-100 and gold comparison windows are cached there too (`compare-*.json`, plain JSON, keyed on the panel's input hash, the engine's code, the effective settings and the season rules).

- **Size:** a season with 4 competitors produces about 5 MB of ledgers; the daily price files on `main` are about 13 MB in all, rewritten nightly. The data branch is not squashed: workflows check out only its latest snapshot, state files total about 22 KB, so it grows roughly 15 to 30 MB a season (measured Dec 21), and branch protection forbids rewriting its history.
- **Scaling to more competitors:** state is one small JSON per competitor, so each tick costs about +1 s per 10 competitors. A season with 20 competitors still finishes a tick in under a minute.

### 5.3 Performance
Measured Dec 21 (performance review), with budgets the tests or the weekly health check enforce:

| What | Measured | Budget | Enforced by |
|---|---|---|---|
| Tick, whole step in Actions | 129 s (Crystal Ball's 2-minute market scan was most of it) | under 90 s | weekly health check flags slow updates |
| Tick without network (dry run) | about 25 s: 13 s loading price history, 9 s strategy targets | | |
| Whole tick workflow | about 3 min (pip 10 s, checkouts 3 s, deploy 7 s) | 8 min hard limit | workflow timeout |
| `summary.json` | 55 KB (14 KB gzipped) | 150 KB | tests/test_budgets.py |
| Per-bot detail files | 1 to 5 KB | 400 KB | tests/test_budgets.py |
| `recipe_prices.json` | 312 KB (111 KB gzipped), loaded only when "Try it" is opened | 600 KB | tests/test_budgets.py |
| `app.js` + `js/*.js` / `style.css` | about 173 KB / 45 KB (Dec 23), ES modules, no framework | 180 KB / 60 KB (little headroom left) | tests/test_budgets.py |
| Nightly workflow | 11 to 13 min | | |
| Data branch growth | about 15 to 30 MB a season | | |

- **Fix shipped:** Crystal Ball now asks Kalshi once for every open market closing in its 7-day window (about 45 s at most) instead of walking thousands of topic series one by one for 2 minutes; the old scan stays as the fallback.
- **Tried and dropped:** aligning each price file to the calendar before merging saved only 2 s of the 13 s load and changed some column types, so it was reverted.
- **Price cache (done):** the merged price panel is saved once in `data/cache/` (plain arrays, keyed by the price files' content, never pickle) and kept between ticks with the Actions cache, so most ticks skip re-reading every CSV file.
- **Dashboard:** loads `summary.json` first, then each competitor's detail on demand. Static files on GitHub's CDN.
- **Backtests:** windows run in parallel processes (about 4x faster on 4 cores).

## 6. Realism model
| Item | Model |
|---|---|
| Commissions | $0 stocks/ETFs; $0.65 + $0.03 regulatory per option contract; 0.25% crypto |
| Regulatory fees | SEC Section 31 on sales, FINRA TAF per share (capped) |
| Spread/slippage | Stocks, funds and crypto: 1 to 10 bps by asset class + square-root market impact (`config/arena.json`). Options, live: real quotes only, buy at the ask and sell at the bid, marked at the midpoint; a spread over 50% of the midpoint counts as no quote; a held contract keeps its last real quote up to 2 trading days, then intrinsic value (rivals' rules v5, Dec 28). Backtests price options with the model mid (Black-Scholes, 4% rate, no dividends, IV = max(20-day realized vol, 15%) x 1.10) and fill at that mid plus (buy) or minus (sell) the documented half-spread, max(`option_half_spread_pct` 2%, `option_min_half_spread` $0.02 a share) (owner, Dec 29; before that mid +/- 5 bps, research/22). Option buys are sized by their fill price, so a recipe weight is what the option costs including the spread (fees on top), and a LEAPS loan stays inside 25% of its marked value |
| Prediction markets | Kalshi's taker fee, ceil(7% x contracts x price x (1 - price)) per order, plus $0.01 a contract of slippage on real bid/ask quotes (`config/arena.json` fees, pinned for the rivalry) |
| Margin | Reg T 50% initial; maintenance 25%, or 25% x leverage for leveraged ETFs (FINRA 4210); crypto and options cash-only; 7.25% interest; margin calls force-sell |
| Short selling (League accounts only, owner decision Dec 24) | Negative recipe weights on stocks and funds. Reg T 150% to open (proceeds + 50%); FINRA 4210 maintenance: the greater of 30% (x leverage for a leveraged ETF, at most 100%) or $5 a share at $5 and up, the greater of $2.50 a share or 100% under $5; 0.5% a year borrow fee, charged daily; payouts charged to the short on the ex-date; short proceeds never reduce margin interest; margin calls buy back (cover); losses uncapped; closing a short is a short-term gain or loss (no wash sales on shorts). Longs and shorts share one margin limit. No crypto or option shorts |
| League options (owner decision Dec 24) | Recipes buy calls and puts (`option_legs`): same contracts, chain, prices and settlement as Moonshot; paid in cash only (`options_paid_in_cash`: a League account sells some stocks and funds to raise the cash rather than borrow). Live, each underlying's chain is fetched for every type it holds or wants (calls and puts, Dec 29) |
| League tier 2 (owner, Dec 29: "I approve jan 2"; `strategies.TIER2_FROM`, 2027-01-04, the one line to move) | **Defined-risk vertical spreads**: a recipe's `"side": "sell"` leg paired with a bought leg of the same underlying, type and months (same expiry, same contracts): bull call and bear put spreads (debit), short put spreads and bear call spreads (credit); a short put spread plus a long call is a defined-risk risk reversal. The bought leg's `weight` is the spread's maximum loss as a share of the account. Margin: the maximum loss from here, in full (no loan value); a debit spread pays its net premium; a credit spread keeps strike width x 100 x contracts in cash (the credit plus the player's own cash), never borrowed and never spent on anything else; it can't open without that cash. Naked or mismatched sold legs are refused by the recipe and roster checks; the engine also never opens, or keeps, a sold leg without its cover. A spread opens, rolls and closes as one unit, only when every leg has a real quote (each leg buys at the ask and sells at the bid; both strikes snap to listed contracts on one expiry, within 3%); marks at midpoints; backtests use the model. Fees: per contract per leg. Expiry: each leg settled at intrinsic value in cash (simplified: no early assignment, no shares delivered). Taxes as for other options (a sold leg's gain or loss is short-term). **LEAPS on margin**: a bought leg with `"margin": true` and 9 months or more (over 270 days to expiry) may be 25% borrowed (Reg T loan value; 75% requirement) at the usual 7.25% interest; a margin call when the loan passes 25% of its current value; with 270 days or fewer left it has no loan value. Before the switch-on date recipes using these are refused ("available from ...") and the live tick doesn't trade them; backtests always may |
| PDT | Day trades blocked under $25K equity |
| Taxes | FIFO lots; short-term as ordinary income on top of a base income (the generic setting in `config/arena.json`); fund payouts as ordinary income in their own bucket (treated as non-qualified; owner, Dec 24, P-20261223-7: never netted against trading losses, so a net capital loss offsets them only up to the $3K yearly limit; they count as investment income for NIIT); NIIT; state tax; wash sales (not crypto); $3K loss limit |
| Tax timing | Liability accrues live and is shown at all times. The real Q1 2027 estimated payment is due Apr 15, after the season, so the final score deducts the full liability at the Apr 2 close. |
| Corporate actions | Splits via adjusted history. Cash payouts (dividends) are credited (owner, Dec 23, P-20261223-4): `scripts/fetch_history.py` saves each stock and fund's ex-dates and dollars per share to `data/history/actions/dividends.csv` (a failed download never wipes it), and `arena.step.payouts`, the one path for live and the backtest, pays shares held at the close before the ex-date x the amount, once per (symbol, ex-date), at the first update on or after the ex-date (live keeps two weeks of start-of-day holdings, since a payout can reach the files a day late). Each one is a `DIVIDEND` row in the trades ledger (qty = shares, price = dollars per share, no fees) and ordinary income in the tax record. Options, crypto and prediction bets get none; Whale Watcher's insider-universe stocks have no payout data yet |
| Not modeled | Short selling by the bots (they use inverse ETFs), naked (uncovered) short options, straddles, strangles and other multi-leg combinations beyond vertical spreads, early assignment, limit and stop orders, futures, hard-to-borrow, halts |

The household tax profile (income, filing status, state) is **not stored in the repo**. It lives in a GitHub
secret (`TAX_PROFILE`). Since Dec 20 every public number (dashboard, backtests, cards) uses the generic
default in `config/arena.json` instead, because real after-tax figures could hint at the household's
tax bracket to people who know the owner.

## 7. Strategy approach and research plan

**The math problem.** Hitting a goal far above expected return in a short
window is a different problem from "make good returns". The probability-optimal
answer (Dubins and Savage, "bold play") is to take enough risk that the goal
becomes reachable, and to stop taking risk the moment it is reached. So every
competitor gets:
1. An engine sized to its goal: options and max leverage for Moonshot, swing trades for Staccato (formerly Aggressive), momentum for Tempo (formerly Steady), risk parity for Harmony (formerly Cautious).
2. A **bank-the-goal rule** (owner's change, Dec 20): once after-tax value clears the goal, the goal amount moves to T-bills and stays there, and only the extra above the goal keeps trading with the bot's normal strategy. Crystal Ball stops betting at its goal instead (owner, Dec 29: `stop_at_goal` in config/prediction_markets.json); open bets ride to settlement.

**Baseline result vs. the S&P 500 (prototype, no options, no lock-in):** the
plain buy-and-hold benchmark had the best median 90-day outcome and made money
in 73% of windows, more often than any bot. Over the full 2014 to 2026 run it
compounded 11.1%/yr with a 34% worst drop; Staccato (then Aggressive) matched its
return only by suffering an 80% drop, and Moonshot lost nearly everything.
In addition, over 600+
historical 63-day windows, no competitor reached its goal more than 2% of the
time. That is the bar research has to beat.

**Research schedule, Dec 21 to Jan 3:** one topic per nightly session, each implemented and backtested the same
way. The live order and what is done is in `research/PLAN.md`.

**Validation protocol:** in-sample 2014 to 2019, out-of-sample 2020 to present.
Report goal-hit rate, median outcome, P(lose 50%), and P(wipeout). Prefer simple
rules that hold up out of sample over tuned ones that only shine in-sample.

## 8. Claude budget (Pro plan)

Pro has rolling 5-hour and weekly usage limits that your own Claude use shares.
Plan:

| Period | Scheduled sessions | Est. share of Pro capacity |
|---|---|---|
| Dec 21 to Jan 3 | 1 research session/day | moderate |
| Season | 1 analyst+reviewer/day after close; builder only on nights you approve items; Friday tuning and the weekly health check | low to moderate |

Sessions are told to keep reads tight (summaries, not raw ledgers). If limits
start to bite, the dashboard shows it and the analyst drops to every other day.
Trading never depends on Claude, so a missed session never misses a trade.

**Using spare capacity.** Claude sessions cannot read how much of a usage
window is left, so "spend it right before it resets" can't be measured
directly. Instead:
- An **improvement backlog** (`research/BACKLOG.md`) is always kept full of small, independent tasks: extra backtests, UI polish, tests, research follow-ups.
- **Opportunistic sessions** run at hours when you are usually not using Claude (late night and early morning ET). Each one pulls the top backlog items and works until done or until it hits the limit.
- Work is committed after every item, so hitting a limit mid-session loses nothing.
- Cadence is a single setting, so it can be raised or lowered after watching a week of real usage.

**How the scheduled Claude sessions run (Dec 21).** Two scheduled tasks on the owner's claude.ai account,
"AI Trading Arena nightly (worker)" at 11:43 PM ET and "AI Trading Arena spare-capacity backlog (worker)" at
5:17 AM ET, both send their instructions into one standing session titled "AI Trading Arena: scheduled worker".
That session was started with this repo attached, so it can push. Each run begins with `git pull`, runs
`scripts/security_check.sh` before every push, and stops with a one-line error if a push is refused.
Why not a fresh session per run: a fresh scheduled session starts without push access to this repo, and attaching
it needs a person to approve, which nobody can do at 11:43 PM. Until Dec 21 both runs quit after a few seconds
for that reason. If the worker session is ever archived, start a new one with this repo attached and re-point
the two scheduled tasks at it (claude.ai, Routines). Trading itself never depends on these sessions.

## 9. Hosting, access and security

**Decision: the repo is public** (Dec 20), owned by a neutral GitHub organization.
- Unlimited free Actions minutes; private repos get 2,000/month, which 15-minute ticks plus nightly backtests would exceed.
- Free GitHub Pages dashboard on your phone and work Mac with no login.
- **What becomes visible:** code, strategies, simulated trades and balances.
- **Never visible:** API keys and your tax profile (GitHub Secrets, encrypted, not exposed to forks or pull requests), and the Control Room (private claude.ai page).
- **Future competitors:** use nicknames on the public dashboard.
- **Outside calls:** every request we make goes through `arena/safety.py`'s `safe_get` (host allowlist, https only, redirects checked hop by hop), with one honest exception: yfinance has its own HTTP stack (curl_cffi), so its Yahoo price reads don't pass through `safe_get`. It is only used to read prices from Yahoo's hosts, in four files a test lists (`tests/test_external_calls.py`), sends no keys, and Yahoo can't take orders. Wrapping its session was judged not robust enough (its redirects and cookie fetches happen inside curl).
- **Rival arenas:** the only network reads besides market data are the rival scoreboards in `config/rivals.json` (exact `*.github.io` hosts, https, timeout and size cap via `arena/safety.py`), fetched on our side; the page's `connect-src` stays `'self'`.
- **Hardening:** no `pull_request_target` workflows; fork PRs need approval to run; Issues and Projects are off (no public comments); no secrets in code.
- **Private-words guard:** the `PRIVATE_WORDS` secret lists real names, schools and towns. Every tick, nightly run and push is checked (`arena/privacy.py`), including JSON- and HTML-escaped forms and code files. In ticks, the website and the family card a match is hidden first (a League player shows by id, other text becomes "(hidden)") and checked again; if anything is still left, the website keeps its last version and the bots' trades are still saved. See docs/RUNBOOK.md for what to do when it trips.
- **Tax privacy:** everything public uses a generic tax setting, so after-tax numbers can't hint at the household's bracket.
- **The League:** roster in `config/league_roster.json` (rules and checks: docs/FAMILY.md); `season.roster_source` reads it, and a missing or empty file means no League players. Entries close is enforced (`arena/entries.py`): the first tick after `rules.entries_close` records each id and a hash of its recipe in `store/seasons/family-league/entries_lock.json`; later a new id, or a recipe changed except through `"next"` on one of `rules.change_days`, sits out, unless `entries_overrides` in the season file accepts it.
- **Secrets in use:** `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` (market data only: the tick, and the nightly price download: the latest 10 trading days of stocks and funds, owner approved Dec 23 and Dec 24), `PRIVATE_WORDS`, `SEC_CONTACT`. `TAX_PROFILE` is kept but no longer used.

**Alternative if you'd rather keep it private:** 30-minute ticks (fits the free
minutes) and the dashboard hosted on Cloudflare Pages behind a free Cloudflare
Access login. That works, but needs a Cloudflare account and ~15 minutes of
setup that I would walk you through.

## 9a. Family updates (weekly infographic for the group chat)

Every Saturday morning a workflow renders a **"Week N in the Arena"** card:
a portrait PNG (1080 x 1350) that looks good in an iMessage thread, plus a
two-line caption. Plain code builds it from the site data with an HTML template and the headless browser
already used for testing, so it costs no Claude usage. Before Season 1 it is a "Meet the bots" preview.

What's on it:
- **The race:** each bot's after-tax result this week, with the leader
- **Play of the week:** the best trade and the worst one, in one plain sentence each
- **"Learn it in 10 seconds":** one concept explained for all ages (what a stop-loss is, why taxes matter, what leverage does)
- **The League:** the top players by nickname
- A small footer: "Simulated money. No real trades. Not investment advice."

**Getting it into the family chat:** nothing outside Apple can post into an
iMessage group, so the last step is one tap on your phone:
1. The card is made at 9:41 AM ET, published at a fixed address, `.../data/family/latest.png`, and archived by week.
2. An **iOS Shortcut** (setup in `docs/FAMILY_CARD.md`) runs every Saturday at 10 AM. It downloads the latest card and opens a message to the family group with the card ready. You tap Send.

**Sharing beyond family (e.g. coworkers):** the dashboard is read-only and
holds nothing personal, so its link can be shared as is. Its **About** tab explains how it works: the
competitors, what Claude does versus plain code, and what makes it realistic. A **monthly** "work" card (a
month-in-review of the bots only, never The League) is made on the first Saturday of each month, at
`.../data/work/latest.png`.

## 10. Timeline (as planned Dec 20; history now)
| Dates | Milestone |
|---|---|
| Dec 21 | Architecture approved; refactor into seasons/competitors; data branch; skills |
| Dec 22 to 23 | Options + lock-in in engine; live tick runner in **rehearsal mode** on real prices |
| Dec 23 to 27 | Dashboard + Control Room v1; daily reviewer starts proposing |
| Dec 27 | First family card (a "meet the bots" preview) + iOS Shortcut instructions |
| Dec 21 to Jan 3 | Daily research sessions; strategy candidates compete in backtests |
| Jan 2 | Strategy freeze for Season 1 |
| Jan 3 | Full dress rehearsal; reset all accounts to $100,000 |
| **Jan 4, 9:30 ET** | **Season 1 starts** |
| Apr 2, 16:00 ET | Final close, after-tax scoring, season report |

## 11. Decisions made (Dec 20)
1. Public repo, in a neutral organization, with the hardening in section 9.
2. Scheduled Claude sessions: nightly (11:43 PM ET) and early-morning backlog (5:17 AM ET).
3. Mid-season: Claude tunes and restructures Claude-owned bots on its own (owner, Dec 20, reconfirmed Dec 21): inside each bot's charter, backtested first, weekly on Fridays, each setting at most 25% a week inside `_limits`, logged in the changelog. Season rules, fees, margin, taxes and scoring need the owner's approval (enforced by the season freeze test).
4. Alpaca paper account set up; its keys read market data only.
5. Family card: published at a public address for the iPhone Shortcut; nicknames only, checked by the private-words guard.
6. Public numbers use a generic tax setting (not the household's real one).
7. Two more bots join Season 1 win or lose: Whale Watcher (insider buying) and Crystal Ball (kid-friendly prediction markets, goal $500,000, $200,000 with a stop there from Dec 29; since Dec 21 every topic except violence, crime and death).
8. The League: any number of players, entries by text to the owner, nicknames only; shown on the public League tab (Dec 21); monthly portfolio changes.


## 12. Architecture review (Dec 21)

Owner's ask: "clean yet robust, with the right logs and automations." Two days of fast building left about 3,900 lines of Python and one 1,400-line dashboard script. The shape is sound; the risks are drift between copies of the same logic and silent failures.

**What holds up**
- One writer at a time: ticks share the `arena-writer` concurrency group (the nightly and the family card have their own queues, `arena-nightly` and `arena-card`, since Dec 22), and a tick that crashes never commits (the save step runs only after the tick and the private-words guard pass). Re-running a tick is safe.
- State is small JSON per competitor plus append-only ledgers, written atomically (temp file, then rename).
- Safety is enforced in code and tests (simulation-only guard, private-words guard, pinned actions and dependencies).
- A dress rehearsal (`scripts/dry_run.py`) runs every bot through real ticks with no network on every change; the opening-day and outage tests build on it.

**Findings, most important first**
1. **Live and backtest decide in two places.** `live.tick` and `backtest.Sim.run` each sequence options alignment, lock-in, stops, margin, exits and rebalancing. The stale-option bug (Dec 21) was exactly this drift. Fix: `arena/step.py` (`guard()` then `decide()`), called by both. Status: done Dec 21. The one real difference it removed: the backtest applied the goal lock-in before the morning's prices and stops, the live tick after; both now do it after. Backtest effect: Moonshot $1M hits 2.0% to 2.2%, Tempo (then Steady) goal hits 8.0% to 8.4%, everything else unchanged.
2. **Strategy types are dispatched in three places** (`strategies.targets_at`, `strategies.target_series`, `live._strategy_targets`). Fix: one registry in `strategies.py` (`_registry()`: type name to a function that returns one target dict per day) and `latest_targets()` for the live tick; a new bot type is one function plus one line. Status: done Dec 21, with identical targets for every bot before and after. Moving each type into its own file is optional now.
3. **Silent price gaps.** A tick with missing prices let Moonshot sell at stale and model prices. Status: fixed Dec 21 (bots sit out when a held price is missing; decisions wait; Yahoo fills Alpaca's gaps; backup source warns). Tests: `tests/test_price_feed.py`.
4. **No run history.** Tick reports lived only in Action logs (kept 90 days, not searchable). Status: fixed Dec 21: every tick appends a line to `runs/<YYYY-MM>.jsonl` on the data branch; `python -m arena.health` summarizes a week (coverage of market-hour updates, missed days, price sources, slowest tick, top warnings) and the nightly session posts it to the Control room on Fridays.
5. **No schema version in state files.** A future change to the account format would break old seasons silently. Fix: `"schema": 1` in every account and `broker.upgrade()` on load; a state from a newer engine is refused. Status: done Dec 21 (stock and prediction accounts).
6. **`dashboard/app.js` is one 1,400-line file.** Fine for a static page without a build step, but hard to review. Fix: split by tab into ES modules (`leaderboard.js`, `bots.js`, `league.js`, `predictions.js`, `learn.js`, shared `ui.js`, `charts.js`, `router.js`; `app.js` only boots the page), loaded as `type="module"`; no bundler. Status: done Dec 22, before opening week (dashboard/js/*.js, pixel-identical screenshots). Since then `predictions.js` became Crystal Ball's bet cards on its bot page, and `insights.js` and `rivals.js` joined as shared pieces; none of them is a tab.
7. **The site cannot yet be rebuilt from ledgers alone.** `site.build` reads state files, which are derived from ledgers; if a state file were lost, the season could not be replayed. Fix: `python -m arena.replay` rebuilds every account's holdings and cash from `trades.jsonl` and compares them with the state file; it runs inside the weekly health check. Status: done Dec 21 (all live accounts match).
8. **Season pickers and percent formatting are duplicated** between `dashboard/js/` and `scripts/family_card.py` (Python). Acceptable across languages; keep the rules in `config/` (dates, labels) rather than code, as the race switch already does.

**Blast radius (Dec 23 review):** one failure no longer stops every bot.
- Each competitor's update runs on its own. If it raises, that bot keeps its last saved state (its ledger lines from that update are undone), the run log says "<bot> skipped this update: <short error>" (a private League shows the error type only), and every other bot still trades and saves. If the site build raises, the website keeps its last files, the run log is still written and the bots' state is saved. `python -m arena.live` exits non-zero only when every bot failed, so nothing could be saved.
- Content overlaid from main skips CI, so it can't stop a tick: `overlay_content.sh` puts back the live copy of any JSON file that doesn't parse (with a log line), and `site.py` reads reports, the event calendar, backtests and odds through `_load_optional()`, which skips a broken or wrongly shaped file with a warning on the health line.
- Rival scoreboards are fetched at most once an hour, with 20 seconds in all for every team and the fair-start curves, common-start values are reused once found, and any rival error keeps the last file with a warning.
- The tick has one time budget (`arena/tickctx.py`, 4 minutes, well inside the 10-minute job limit, which leaves room for one rollback update). Kalshi requests, the market scan and its fallback, rivals and quote requests check it; when it runs low, optional steps (Crystal Ball's scan, rivals, extra option-chain pages) are skipped with a warning instead of losing the tick. Kalshi's series list is fetched once a day (`store/cache/kalshi_series.json`).
- The tick has one time budget (`arena/tickctx.py`, 4 minutes, well inside the 8-minute job limit). Kalshi requests, the market scan and its fallback, rivals and quote requests check it; when it runs low, optional steps (Crystal Ball's scan, rivals, extra option-chain pages) are skipped with a warning instead of losing the tick. Kalshi's series list is fetched once a New York day: the tick keeps it in `.cache/kalshi/kalshi_series.json` (`KALSHI_CACHE_DIR`; `data/cache` by default) under its own Actions cache entry, `kalshi-series-<YYYY-MM-DD>`, restored before the update and saved after the day's first scan (Dec 24; under the price panel's key it was never saved again, so it was fetched on every scan tick).
- Every run log line (`runs/<YYYY-MM>.jsonl`) carries per-phase timings (`arena/tickctx.py` `timed`, Dec 24): `phases` in seconds (`panel`, `quotes` with its `quotes_alpaca` and `quotes_yahoo` parts, `competitors` for every bot's update, inside it `option_chain`, `kalshi_settle_mark`, `kalshi_series`, `kalshi_sweep` and `kalshi_scan_fallback`, then `site_build` with `rivals` inside it) and `counts` (`kalshi_sweep_pages`, `kalshi_scan_pages`, `kalshi_series_fetches`, `option_chain_pages`). `kalshi_seconds` stays as before. `python -m arena.health` shows the median of each phase. The end-of-tick self-check runs after the line is written, so its time shows only as the Actions step's.
- Tests never reach the network (`tests/conftest.py` refuses requests, yfinance and outside sockets unless a test installs a fake).

**When something breaks:** docs/RUNBOOK.md (failed ticks or CI, lost state, the worker session, rollbacks, the private-words guard, mid-season rule changes, data outages).

**Release gate (owner-approved Dec 21, after a fresh architecture review):** ticks, the family card and the website check out the `live` branch, which the `promote` job in `ci.yml` fast-forwards to a `main` commit only after tests, the security scans, the website check and the private-words guard pass on it. A broken push to `main` now stops at CI instead of stopping the bots. Content that isn't code (data/history, data/backtest, data/events.json, config/claude_pick.json, reports/) is overlaid from `main` by `scripts/overlay_content.sh`, because the nightly data commit is made with the workflow token and doesn't trigger CI. **Release check on the real data (Dec 23, after the outage):** `promote` also needs `live-data-check`, which runs one full trading update with the candidate code on a copy of the `data` branch (read-only checkout, no credentials, nothing pushed) through `scripts/release_check.py`. It calls `scripts/tick_update.sh`, the same update-and-guard script the tick runs, then replays the books and checks the site files. The candidate crashing, the guard blocking or new book mismatches stop the release; an outside source being down only warns (RUNBOOK (j)). **Market-hours passes (Dec 24):** pushes mostly land at night, when that update only runs the off-hours path, so the check then runs the same script twice more on fresh copies with the dress rehearsal's offline tick (`ARENA_DRY_RUN_AT`: last-close quotes, a made-up listed option chain, sample Kalshi markets, no rivals or Alpaca) at the next trading day's 9:46 ET (every bot's decision, Moonshot's options, the League recipes) and 10:05 ET (Crystal Ball's scan), with the League roster and the private words. The same block and warn rules apply to every pass; together they add about a minute. **Automatic rollback (owner approved Dec 24, arch review P0-3):** before `promote` moves `live`, it records the commit `live` is leaving as the `live-previous` branch (fast-forward only, never forced; if that push fails it warns and still promotes, with no rollback for that release). `promote` is the only writer of `live` and `live-previous`. When a tick's update crashes (`scripts/tick_update.sh` exit 3) and the previous completed tick run failed too, or the previous saved update was already a rollback, `tick.yml` resets the store, checks out `live-previous` without credentials, overlays main's content the usual way and runs that code's `tick_update.sh` once (`scripts/tick_rollback.sh`). A success is saved with `rolled_back: true` in the run log and `status.json` (a WARN line, id `rollback`) and a `Rollback` warning annotation on a green run; if the old code fails too, the data is at fault and the tick fails as before. Never a loop. The tick job's limit went from 8 to 10 minutes to leave room for the second update. RUNBOOK (k).

**Logs and automations now in place:** tick run log (data branch), weekly health in the Control room, late-update alert on the site, opening-day check scheduled for Jan 4 10:20 AM ET, heartbeat keepalive from every tick, official final results in the nightly job, nightly worker session (11:43 PM ET) and spare-capacity session (5:17 AM ET).
