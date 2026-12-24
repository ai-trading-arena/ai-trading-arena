# AI Trading Arena: operations architecture review (Dec 24, 2026)

Read-only review. Evidence: the workflows, `arena/`, `scripts/`, the live run log on `data` (131 ticks, Dec 21 to 24) and the Actions run history for the last 100 runs.

## Verdict

The core loop is in good shape. The heartbeat has fixed GitHub's dropped crons: on Dec 22 to 24, market-hour ticks landed at about :00:50, :15:50, :30:50 and :45:50, and the daily decision ran at 9:45:47 to 9:45:53 each day. Ticks take 3 to 34 s of engine time and 64 s of wall time (96 s at most), well inside the 4-minute budget and 8-minute limit. One bot's crash, one source's outage or a bad JSON file from main no longer stops the others.

The weak spots are the layers around that loop:
1. The "central monitor" hardly runs. `monitor.yml` ran 5 times in about 32 hours on its hourly cron.
2. Nothing rolls back a bad release on its own. The Dec 23 outage needed Claude.
3. Some paths reach the bots without passing CI: workflow files, nightly CSV content and the insider tarball.
4. The release check mostly exercises the off-hours code path.
5. The Claude routines overlap, and the hourly watchdog fires into a session that is busy for hours every night.

None of this needs paid servers.

## 1. Inventory

| Process | When (ET) | Fails how / who notices / recovery |
|---|---|---|
| `heartbeat.yml` (the clock) | Always one run. It dispatches `tick.yml` every 15 min from 9:00 to close+50 on NYSE days and every 60 min otherwise (`scripts/heartbeat_mode.py:22-25`), and hands off before the 6 h limit (`heartbeat.yml:93`). It also starts the nightly if it hasn't begun by 02:00 UTC Tue to Sat (`:51-70`) | Restarted by any tick's `keepalive` (`tick.yml:96-115`) unless it failed in the last hour, plus 8 backup crons (`heartbeat.yml:14-21`). History: unbroken since Dec 22 01:59 UTC. Scheduled backups queue and get cancelled, which is harmless noise |
| `tick.yml` | Dispatched by the heartbeat. Its own crons (`:7-9`) are backups: 10 of the last 100 runs were scheduled | Exit 3 or 4 from `tick_update.sh` makes it red and saves nothing. Noticed by the run log gap, the monitor and the Claude watchdog. No automatic recovery: the next tick runs the same code |
| `nightly.yml` | 8:37 PM ET Mon to Fri (9:37 PM in summer time), about 12 min. Fetch on `main` code, finals on `live` code, backtest, odds, commit to main | The heartbeat backs up its start. Late scheduled runs skip themselves (`once` job). The fetch job has no `timeout-minutes` (`nightly.yml:52`), so a hung Yahoo download holds the queue for 6 h |
| `monitor.yml` | Hourly cron at :26 (`:11`) | Never fails. Output goes only to the Actions run summary. **Ran 5 times in 32 h** |
| `ci.yml` | Every push. On main it runs `live-data-check`, then `promote` | Red CI means `live` stays put. The monitor warns, but nothing checks how long `live` has trailed main |
| `pages.yml` | Code changes on main, and dispatched by promote | Each tick also deploys. The two use different concurrency groups, so an older artifact can briefly win |
| `family-card.yml` | Sat 9:41 AM, plus an extra 8:41 AM in winter | Monitor warns only after 11:00. The iOS Shortcut runs at 10:00, and there is no heartbeat backstop |
| `insiders.yml` quarterly (Jan 5 04:17), `kalshi.yml` monthly, `codeql`, `roster-check` | | Monitor warns |
| Claude nightly worker | 11:43 PM ET, standing session. Pick, report, research and builder, health | Missing pick shows as a stale pick (monitor). The bot holds for up to 5 days |
| Claude spare-capacity run | 5:17 AM, same session | Not observable from the repo |
| Claude hourly watchdog | Fires into the same worker session | Queued while the nightly turn runs (often hours), so it is blind from about midnight to 3 AM. Its prompt is not in the repo |
| Claude morning check | 9:55 AM, fresh session, through Jan 8 | Can detect problems. It may not be able to push |
| Claude market-hours failure check | Hourly, fresh session, push notification (new Dec 24) | Overlaps with the watchdog. Detection only unless the session has push credentials |

### Daily timeline (ET) and whether the code does it

**Full market day**
- 00:00 to 09:00: hourly ticks (crypto marks and stops, Crystal Ball settles).
- 09:00 and 09:15: pre-market marks.
- 09:30: first regular-hours tick (stock stops and margin).
- 09:45: decisions (`live.py:41`, `:221`).
- 10:00 to 16:00: Crystal Ball scans. Stops every 15 min.
- 16:00 to 16:50: post-close marks.
- Then hourly again. Nightly at 20:37, worker at 23:43, CI and promote after it.
- **Verified in the run log:** Dec 22 had 28 regular ticks against 26 expected; Dec 23 had 26, with the outage gap from 10:15 to 11:05.

**Half day (Dec 24, 1 PM close)**
- `calendar.py:17` lists the early closes, so market mode ends at 13:50.
- `health.expected_ticks` expects 14 ticks, and the monitor window follows `close_time`.
- Crystal Ball still scans until 16:00, which is correct because Kalshi is open.

**Holiday (Dec 25, Jan 1)**
- Off-hours mode all day: hourly ticks, no stock decisions, crypto stops checked hourly.
- Crystal Ball scans from 10 to 16, because its scan hours ignore the NYSE calendar. That is fine.
- The nightly still runs on Friday Dec 25 evening. It adds no new bar, and the monitor's content check uses trading days, so nothing flags.

**Weekend**
- Hourly ticks, with tick crons every 4 h as a backup.
- No nightly on Saturday or Sunday evening.
- Family card on Saturday.
- The Claude worker still runs; Friday's pick stays fresh through Monday (`monitor.py` pick logic).

**Season start (Mon Jan 4)**
- The practice seasons end Jan 3 at 23:59. The next tick writes their provisional finals.
- 09:30: Season 1 starts (`started = now >= start_dt`).
- 09:45: first decisions. 10:00: first Crystal Ball scan.
- That evening the nightly writes the official practice finals.
- The reset rehearsal (`scripts/reset_rehearsal.py`) covers this walk.

**Season end (Fri Apr 2, 16:00 EDT)**
- The 16:01 tick writes provisional finals. The 21:37 nightly writes the official ones.
- The monitor warns 30 h after the end and fails at 54 h.

**DST (Mar 14)**
- Tick crons span 13 to 21 UTC, the heartbeat and monitor use ET, and the family card has a cron for each offset. Nothing to change.

**Calendar horizon**
- `calendar.py:9-16` stops at 2027. That is fine for Season 1, but nothing fails loudly when it runs out.

## 2. External calls

| Provider | Where | Timeout / retry | When down |
|---|---|---|---|
| Alpaca stocks, crypto and options (IEX, indicative; read-only, paper keys) | `data.py:328-348`, `:269-305` | 20 s, capped by the tick budget. **No retry** | Falls back to Yahoo per symbol. A held price that is missing makes that bot sit out. An empty option chain means model prices. Degrades well |
| Yahoo live (yfinance) | `data.py:351-355` | 10 s, no retry. **Not routed through `safe_get`**: yfinance has its own HTTP stack, so the "everything goes through the allowlist" claim is not literally true. No trading risk, since Yahoo can't take orders | Only the backup source. With both sources down, nobody trades (correct) |
| Yahoo history (nightly) | `fetch_history.py:191-218` | No timeout on `yf.download` | Alpaca bars only fill days for symbols Yahoo partly returned. If Yahoo is fully down, `frames` is empty, the nightly fails, and the bots decide on stale closes (a warning after 4 days, `live.py:619-621`). Payouts come only from Yahoo |
| Kalshi | `kalshi.py:18-32` | 30 s capped. Retries only on 429; a 5xx or timeout fails at once. The series list is cached daily | Crystal Ball skips that update. The monitor fails it when more than half the day's scans are skipped. Good |
| SEC, Fed, BLS | nightly | 30 to 300 s, polite sleeps | Best-effort: keeps the old data with a warning. Good |
| Rival pages | `rivals.py` | 20 s total, at most hourly | Keeps the last file. Good |
| **GitHub itself** (hidden dependencies of every tick) | `overlay_content.sh:8` `git fetch`; `pip install` from PyPI (`tick.yml:30`); `gh release download` plus `tar` (`get_insider_data.sh:5-9`) | None retried, and all run under `set -e` | Any one of them failing makes the whole tick fail. Specific race: the nightly runs `gh release upload --clobber prices.tar.gz` (`nightly.yml:83-84`), which deletes and re-uploads the file. A tick in that window downloads no tarball, `tar` exits non-zero, and the tick goes red |

## 3. Monitoring and logging

**What exists**
- Run log: `runs/YYYY-MM.jsonl` on `data`, one structured line per tick.
- `arena.health`: coverage against expected ticks.
- `arena.monitor`: 10 checks, with OK/WARN/FAIL and a `fail_key`.
- The dashboard's late banner.
- Actions logs, kept 90 days.
- This is a good base.

**Gaps**
1. **No single place compares expected with actual.** The expectations are scattered constants: `DECIDE_BY` (`monitor.py:30`), tick thresholds (`:110-112`), `EXPECTED_PER_DAY` (`health.py:18`), the heartbeat window, the nightly due time and the card due time.
2. **No persisted status.** Monitor output lives only in a run summary that rarely gets created. Claude sessions must rebuild it themselves with `gh api`, which fresh sessions may not be able to do.
3. **Blind spots:**
   - Nothing checks `live` against the main tip. A blocked promote on Jan 3 would quietly run old code on Jan 4.
   - A bot that "skipped this update" every tick (stops not checked) is invisible until it misses a decision.
   - A missed decision is only a WARN on day one and becomes a FAIL the next day (`monitor.py:180-187`). On Jan 4 a crashed bot would not FAIL until Jan 5.
   - Nothing checks whether the daily report was published.
4. **False positives:**
   - A single Yahoo-backup tick makes `health` say "Needs a look" (`health.py:91-92`), and the monitor then reports a FAIL for 24 hours (`monitor.py:247`).
   - Cancelled heartbeat backups add noise to the run list.
5. **Doc drift:**
   - ARCHITECTURE 4.3 says the monitor fails a run to email the owner, but `monitor.yml` never fails.
   - `live.py:648-649` and `:663` still describe red runs as an "email to the owner".

## 4. Self-healing

**Good**
- The heartbeat, keepalive and backup crons, with a no-loop guard (`tick.yml:112-113`).
- The nightly backstop and its de-duplication.
- Push retries with rebase (`tick.yml:72`, `nightly.yml` `redo()`).
- Separate concurrency queues, so a waiting nightly is never cancelled.
- No locks to go stale: concurrency groups plus 8- and 350-minute timeouts.
- Per-bot isolation with ledger rollback (`live.py:338-352`).
- Bad JSON content is replaced by the live copy.

**Missing**
1. **Automatic rollback.** When live code crashes (exit 3), every tick fails until a human or Claude fixes main and CI promotes it. On Dec 23 that took about 35 minutes and 3 ticks.
2. **Ungated paths:**
   - The heartbeat dispatches `tick.yml` with `ref=main` (`heartbeat.yml:84`), and schedules always use main. So a typo in `tick.yml` or `heartbeat.yml` reaches production unchecked, and CI does not lint workflows.
   - Nightly content (`data/history/*.csv`) skips CI, and `overlay_content.sh` validates only JSON files. A truncated CSV would crash `load_panel` for every bot.
3. **The release check runs at push time, mostly at night**, so it exercises the off-hours, crypto-only path. The 9:45 decision, options chains, the Crystal Ball scan and stock stops are not run against real data before promote. `tick_update.sh:14-19` already supports `ARENA_DRY_RUN_AT`, which would cover this.
4. **Claude fix loops have no record.** The repo cannot tell whether the watchdog ran, what it saw or what it fixed.

**Still needs a human:** secrets (`FAMILY_LEAGUE`, keys), repository and environment settings, rulesets, season-rule approvals, and the Saturday Send tap.

## 5. Can the bots trade whenever their market allows?

**Stocks and ETFs: yes.**
- Marks and stops run every 15 min from 9:30 to close, and the decision runs at the first tick after 9:45.
- Measured latency from scheduled slot to engine is under 1 minute.
- Fifteen-minute granularity is more than enough. Strategies decide once a day on closes through yesterday, and the backtest uses daily bars, so live stop checks are already finer than the backtest.

**Options: yes, in regular hours.**
- Alpaca's free "indicative" feed is delayed, roughly 15 min. Marks fall back to the model, and the gap between them is logged.

**Crypto: partly, by design.**
- Stops and margin are checked every 60 min, 24/7 (`live.py:177`).
- New target decisions happen only on NYSE trading days at 9:45 (`live.py:221` requires `t.regular`), which keeps parity with the backtest.
- With Moonshot's margined crypto, a 60-minute overnight stop check is the real exposure. A 30-minute off-hours interval costs nothing on a public repo.

**Crystal Ball:** scans from 10 to 16 ET every day, including weekends and holidays, as configured (`prediction_markets.json:52,66`). Settling and marking run on every tick.

**Half days, holidays and DST:** handled (section 1).

## 6. Target architecture

**Principle:** GitHub Actions heals infrastructure, Claude heals code, and the owner is contacted only for things only the owner can do. Each layer watches the one below it through one file.

```
heartbeat (clock) -> tick (trade + self-check + rollback) -> data/status.json (+ site/data/status.json)
      ^                                                            |
 keepalive + backup crons + Claude dispatch              Claude watchdog (hourly, reads 1 public file)
```

### P0: build Dec 25-27, test Dec 28-31

1. **SLO spec `config/schedule.json`**, read by `monitor.py`, `health.py` and the watchdog skill, replacing the scattered constants. Effort S to M, low risk. Test with unit tests at fake times: a full day, Dec 24, Dec 25, a Saturday, Jan 4 and Apr 2.

   | Check | Expectation | WARN / FAIL |
   |---|---|---|
   | Market tick gap (9:30 to close+15) | at most 15 min | 25 / 45 min |
   | Off-hours tick gap | at most 60 min | 90 / 150 min |
   | Stock decisions | every live bot by 9:50 | 10:05 / 10:30 (FAIL the same day) |
   | Bot skipped in a row | 0 | 1 / 2 consecutive ticks |
   | Crystal Ball scans (10 to 16) | at least 50% done | 2 skipped / more than half |
   | Nightly success | by 22:00 (02:00 UTC backstop) | 23:00 / 04:00 |
   | Claude's Pick `as_of` | previous trading day, by 09:30 | 09:00 / 09:40 on a trading day |
   | Daily report | by 09:00 the next trading day | 09:00 / 12:00 |
   | `live` vs main tip | within 30 min of a main push | 30 min / 3 h (FAIL any time Jan 3 after 18:00) |
   | Site lag behind the last tick | 20 min | 30 / 60 min |
   | Family card | Saturday by 9:55 | 9:50 / 9:58 |
   | Official finals | season end + 30 h | 30 / 54 h |
   | `status.json` age (dead-man) | at most 20 min in market hours, 75 min otherwise | 1.5x / 3x |
   | Yahoo backup | | WARN only; FAIL if more than 3 ticks in 24 h |

2. **Monitor in every tick, writing `store/status.json`** (published as `site/data/status.json` behind the privacy guard). Contents: time, code and content commits, session, quote source, bots saved and failed, today's decisions, any rollback, monitor verdict, and FAIL lines by id. Add a `Self-check` step after the update with `continue-on-error`, and give the tick job `actions: read` for the run list. This replaces the unreliable `monitor.yml` cron; keep that workflow for on-demand runs. Effort M, low risk (the check never fails the tick). Test: compare `status.json` with a manual `arena.monitor` run on Dec 28.

3. **Automatic rollback in the tick.**
   - `promote` first records the old live commit as a `live-previous` branch, written by the workflow only, which keeps the "never push to `live` by hand" rule.
   - In `tick.yml`, if `tick_update.sh` exits 3: reset the store, check out `live-previous`, run once more, and save with `rollback: true` in the run log and `status.json`, plus a `::warning::`.
   - The watchdog treats an active rollback as a FAIL to fix forward.
   - Effort M. Risk: if new code changed a state schema, the old code refuses it (`broker.upgrade`), so it is never worse than today. **Owner OK needed** for the new branch and the ruleset entry.
   - Test Dec 29 (practice): dispatch a tick with a `chaos=crash` input that raises in `arena.live` only when set; confirm the tick saves via the fallback and the monitor shows a FAIL.

4. **Close the ungated paths.**
   - (a) Add `actionlint` and a YAML-parse test to CI.
   - (b) `overlay_content.sh` validates `data/history/*.csv`: each file parses, dates increase, and the last bar is not older than the live copy. Otherwise keep the live copy.
   - (c) `get_insider_data.sh`: retry the download, and if `tar` fails keep going (Whale waits) instead of failing the tick. Upload the nightly asset under a temp name and then rename it, or skip clobbering during market hours.
   - (d) Retry `git fetch` and `pip install` once.
   - (e) Give the nightly `fetch` job `timeout-minutes: 60`.
   - Effort S each, low risk. Test with fixtures for a broken CSV and a missing tarball.

5. **Release check on the market path.** `release_check.py` runs a second pass with `ARENA_DRY_RUN_AT` set to the last trading day's 9:46 and 10:05 (offline quotes), so decisions, options and the Crystal Ball path run on real state before promote. Effort S to M, low risk. Test: push a commit that breaks only `plan_for_today` and confirm promote is blocked.

6. **Monitor fixes.** Missed decision becomes a FAIL the same day; add the consecutive-skip check, the `live`-lag check and the report-freshness check; downgrade a single Yahoo backup; fix the doc drift. Effort S.

7. **Consolidate the Claude routines into 3**, and put their playbook in the repo as `.claude/skills/arena-watchdog/SKILL.md`.
   - **Nightly worker:** unchanged, with the 5:17 AM run kept as an optional backlog run in the same session.
   - **Arena watchdog:** hourly, 24/7, fresh session. It replaces the hourly Actions watchdog, the 9:55 morning check and the market-hours failure check.
     - It reads only `status.json` from the public site. No credentials are needed, and the file's age is the dead-man check.
     - At the 10:00 fire it also runs the morning checklist.
     - A FAIL the workflows can't heal (a code bug or an active rollback) goes to the worker session via `send_message`. If the fresh session has push rights, it fixes the problem itself.
   - **One-shot Jan 4 opening-day check.**
   - This avoids hourly messages queueing behind the nightly turn and the duplicate alerts.
   - Test Dec 28-31: break a check on purpose (for example, a stale pick) and time detection, then the fix.

8. **Push-notification rules** (in the skill):
   - Notify only when (1) the owner must act (secret, setting, approval), (2) a FAIL has lasted 2 consecutive watchdog fires without a fix, or (3) after an automatic fix or rollback, as one line per incident (deduplicated by `fail_key`).
   - Never for a WARN, never "all OK", at most one per incident, with quiet hours from 22:00 to 07:00 except for a market-day trading FAIL.

### P1: during the season

9. **Heartbeat self-checks.** Each loop, the heartbeat reads `status.json`. If 3 dispatched ticks have produced no update, it logs and dispatches the family card, nightly or pages workflows by the SLO table (it already does this for the nightly), and adds a family-card backstop at 9:50 on Saturday. Effort S.
10. **Crypto off-hours interval of 30 min** while any account holds margined crypto (`OFFHOURS_INTERVAL`). $0, low risk. Test: watch the weekend of Jan 9.
11. **Kalshi retries** on 5xx and timeouts (1 retry within budget). **Alpaca retries** once on connection errors before falling back to Yahoo. Effort S.
12. **Dispatch ticks with `ref=live`**, so `tick.yml` itself is gated. This needs the `github-pages` environment's deployment-branch policy to allow `live`; I couldn't read it through the proxy, so the owner should check. Effort S, medium risk because the deploy may be refused.
13. **Weekly chaos and rehearsal on Saturdays** (no market): a `chaos.yml` dispatch on a copy of the data runs `release_check` with injected faults:
    - Alpaca down, Yahoo down, Kalshi 500s
    - a corrupt CSV, a missing tarball
    - a crashing bot, a crashing site build, the private-words guard tripping
    - It asserts the expected degrade, rollback and monitor line for each, and posts one summary line to `status.json`. Effort M.

### P2: later

14. Extend the calendar, with a test that it covers the season end plus 60 days.
15. Serialize the Pages deploys from the tick and from `pages.yml` in one concurrency group.
16. An optional external cron (for example cron-job.org, free) dispatching the heartbeat with a fine-grained token limited to actions:write. This is only needed if GitHub's dispatching degrades. It is a new third party holding a scoped token, so it needs the owner's OK.

### Test plan, Dec 28-31

| Day | Tests |
|---|---|
| Dec 28 | P0-1, 2 and 6 live; compare `status.json` with a manual monitor run each hour |
| Dec 29 | Rollback chaos run (P0-3); broken-CSV and missing-tarball fixtures (P0-4) |
| Dec 30 | Reset rehearsal (already planned); market-path release check (P0-5) blocks a deliberately broken commit |
| Dec 31 | Watchdog drills: a stale pick, a stopped heartbeat (cancel it by hand), a site lag. Measure detection and fix times; target under 70 min and zero owner pushes except the drill summary |
| Jan 2-3 | Freeze. Confirm `live` equals main and the SLO table is all OK through the weekend |
