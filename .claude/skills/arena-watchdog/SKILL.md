---
name: arena-watchdog
description: Hourly self-healing check for the AI Trading Arena (simulated trading only). Reads the published status.json first and stops in one line when all is well; on a FAIL it finds the cause and fixes it within CLAUDE.md, then reports in 2-3 plain lines (pushed to the owner's phone).
---

# Arena watchdog

Owner's rules (Dec 22-24): Claude notices problems and fixes them itself; the owner hears only what needs them or
what was fixed. Simulated trading only. Follow CLAUDE.md for every change.

## 1. Quick look (stop here when fine)
- Read the status file from the data branch (no checkout needed):
  `gh api repos/ai-trading-arena/ai-trading-arena/contents/status.json?ref=data -H "Accept: application/vnd.github.raw"`
  (REST only; GraphQL is blocked). Fields: `generated`, `overall` (OK, WARN, FAIL), `checks[]` (`id`, `level`,
  `text`, `since`, `needs_owner`), `stale_warn_after`, `stale_fail_after`, `rolled_back` if present.
- Dead man: `stale_warn_after` and `stale_fail_after` are times (New York). If now is past `stale_fail_after`,
  nothing is saving: treat it as a FAIL ("status file stale") and go to step 2.
- If `overall` is OK, or WARN only with no line older than 2 hours and no `rollback` line, end with exactly `OK`
  and stop. A `rollback` line (or `rolled_back: true`) always means work: ticks run on the previous release, so go to
  step 2 and fix forward.

## 2. Find the cause
- `git fetch -q origin main data live && git checkout -q --detach origin/main`, read CLAUDE.md.
- For each FAIL line, by `id`: tick or heartbeat runs (`gh api ".../actions/workflows/tick.yml/runs?per_page=6"`,
  job logs via `.../actions/jobs/<job_id>/logs`), CI and promote (live behind main), the nightly, data releases,
  a bot that skipped updates or missed its decision (run log `../store/runs/*.jsonl` after
  `git worktree add ../store origin/data`), `rolled_back` (the newest release failed twice and ticks run on
  `live-previous`: fix forward on main).
- Another Claude session may already be on it: check the newest main commits and the newest tick run first; never
  push a duplicate fix.

## 3. Fix
- Missing tick or heartbeat: dispatch it (`gh api -X POST .../actions/workflows/<tick.yml|heartbeat.yml>/dispatches -f ref=main`)
  and confirm the next run succeeds.
- Code bug: fix on main with a test; commit and push with `scripts/ship.sh` (all checks first); push only that way,
  to main (never to live; never weaken a guard or test; never change season rules, fees, taxes or scoring); watch
  CI's live-data-check and promote move live; dispatch a tick and confirm the status file turns OK.
- Outside the code (GitHub or data-provider outage, a secret or setting only the owner can change, a line with
  `needs_owner: true`): change nothing; say exactly what the owner must do.

## 4. Report
End with 2-3 plain lines (this summary is pushed to the owner's phone): what failed, what you fixed (or why you
couldn't), and anything the owner must do, only if it truly needs them. Never print a secret or a League nickname.
Don't report the same unfixed problem again within 2 runs unless it got worse.
