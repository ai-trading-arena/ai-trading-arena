# Proposals and decisions

The owner approves or rejects improvement proposals on the private "Control room" claude.ai page. This file is
the copy in git, so the record survives if that page is ever lost. The nightly builder (skill `arena-builder`)
fills it in: each time it acts on a proposal it adds or updates the proposal's row below. Only the id, title,
status, decided date and shipped note go here; never the owner's notes, names or any personal detail.

Status is one of: open, approved, rejected, done.

| id | title | status | decided | shipped |
|----|-------|--------|---------|---------|

## Waiting for a decision (used only when no page tool was available)

The reviewer adds proposals here with a `[ ]` box when it can't reach the Control room page. The owner ticks
`[x]` to approve.
