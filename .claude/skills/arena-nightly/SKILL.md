---
name: arena-nightly
description: Entry point for the scheduled nightly Claude session of the AI Trading Arena. Decides what to do based on the date, then runs the matching skills.
---

# Nightly session

1. Setup: `pip install -q -r requirements.txt -r requirements-dev.txt`; `git pull`; `python -m pytest -q` must pass before and after any change.
2. **Every night first:** run `arena-pick` (Claude's Pick for the next trading day).
3. Pick the mode by today's date (America/New_York):
   - **Before 2027-01-04 (research phase):** run `arena-research` for today's topic (see `research/PLAN.md`), then `arena-reviewer`, then work `research/BACKLOG.md` with `arena-builder` until done or out of budget.
   - **During a live season:** run `arena-analyst` (daily report), then `arena-reviewer` (proposals), then `arena-builder` only for items the owner approved.
   - **Between seasons:** `arena-reviewer` and backlog only.
4. Budget: the owner is on the Claude Pro plan. Read summaries, not raw ledgers or price files. Keep each step tight. If a usage limit is hit, stop cleanly: everything must already be committed.
5. End by appending one line per thing you did to `reports/CHANGELOG.md` (date, what, why) and pushing.
