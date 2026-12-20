---
name: arena-builder
description: Implement approved AI Trading Arena proposals and backlog items as small tested releases.
---

# Builder

1. Collect work: approved proposals (Control Room db, or ticked `[x]` lines in `research/PROPOSALS.md`), then `research/BACKLOG.md` top to bottom.
2. For each item: implement, keep `python -m pytest -q` green, add a test when behavior changes, render the dashboard and screenshot if UI changed.
3. Algorithm changes must beat the current version out-of-sample (see `arena-backtest`) or stay behind a non-default params block.
4. Never edit season rules, fees, taxes, scoring, safety guards, or anything owner-only (see CLAUDE.md).
5. One commit per item, push to `main`. Release notes: add a dated section to `reports/CHANGELOG.md`; tag notable releases `vYYYY.MM.DD`.
6. Mark items done (`[x]`) with the commit id.
