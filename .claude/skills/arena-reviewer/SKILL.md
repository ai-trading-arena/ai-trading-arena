---
name: arena-reviewer
description: Daily self-review of the AI Trading Arena that produces improvement proposals (UX, reporting, algorithms, data, infra) for the owner to approve.
---

# Daily self-review

1. Look at: the dashboard (render `dashboard/` with `data/` from the data branch in headless Chromium and screenshot phone and desktop), today's report, failing or slow workflow runs, research results, and `research/BACKLOG.md`.
2. Strategy changes inside a bot's charter don't need approval: decide them and hand them to `arena-builder` (owner, Dec 20). Proposals are for everything else (UX, reporting, data, infra, fun, rule changes the owner must make). Write 3 to 6 proposals. Each has: id (`P-YYYYMMDD-n`), category (ux, reporting, algorithm, data, infra, fun), title, why (evidence), what changes, effort (S/M/L), risk, and expected impact.
3. Store them where the owner approves them: the Control Room page's database (see `docs/ARCHITECTURE.md` 4.5) once it exists; until then append to `research/PROPOSALS.md` with a `[ ]` box the owner can tick on GitHub.
4. Don't re-propose rejected items unless there is new evidence. Commit and push.
