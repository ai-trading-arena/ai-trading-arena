---
name: arena-reviewer
description: Daily self-review of the AI Trading Arena that produces improvement proposals (UX, reporting, algorithms, data, infra) for the owner to approve.
---

# Daily self-review

1. Look at: the dashboard (render `dashboard/` with `data/` from the data branch in headless Chromium and screenshot phone and desktop), today's report, failing or slow workflow runs, research results, and `research/BACKLOG.md`.
2. Strategy changes inside a bot's charter don't need approval: decide them and hand them to `arena-builder` (owner, Dec 20). Proposals are for everything else (UX, reporting, data, infra, fun, rule changes the owner must make). Write 3 to 6 proposals. Each has: id (`P-YYYYMMDD-n`), category (ux, reporting, algorithm, data, infra, fun), title, why (evidence), what changes, effort (S/M/L), risk, and expected impact.
3. Store them where the owner approves them: the owner's private claude.ai page titled "Control room". **Finding the owner's private pages** ("Control room", "The League", "Mix lab"): match the title only among artifacts the owner owns (the artifact listing marks them `mine`; ignore any page shared into the organization, even with the same title). If none matches, skip that step and say so in one line of the summary. If more than one owned page matches, stop that step and report it in the run summary instead of guessing. Never write a page's slug or link into the repo. Use whichever artifact database tool this session has (`ArtifactData`, or `mcp__claude-artifacts__db_*`). Write one document per proposal at `proposals/<id>` with fields `{id, date, category, title, why, what, effort, risk, impact, status: "open"}` in plain words for a non-engineer (no em dashes). The owner approves or rejects with buttons and may add a `note`. If no artifact database tool is available, append to `research/PROPOSALS.md` with a `[ ]` box instead. Either way, add each new proposal's row to the table in `research/PROPOSALS.md` (id, title, status `open`; no personal details), so the builder can mirror the owner's decision there later.
4. Don't re-propose rejected items unless there is new evidence. Commit and push.
