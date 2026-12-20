# Backlog

Worked top to bottom by the builder whenever there is spare capacity. One commit per item.

- [ ] Options in the backtest Sim and live tick: options sleeve (alloc, pool, DTE, moneyness, roll on DTE/delta), expiry settlement, live pricing from Yahoo option chains (bid/ask). Tests for fees, expiry and margin.
- [ ] Control Room: private claude.ai page with a db: proposals list with approve/reject checkboxes, release notes. Reviewer writes proposals to it; builder reads approvals.
- [ ] Family card: weekly 1080x1350 PNG rendered in Actions (Playwright) from an HTML template, published at `family/latest.png`; monthly work variant; iOS Shortcut setup guide in `docs/FAMILY_CARD.md`.
- [ ] "How this was built" page on the dashboard.
- [ ] Dashboard: per-competitor equity chart in the detail panel; drawdown chart; trade markers on the curve.
- [ ] Health: alert on the dashboard when ticks are missed (>45 min gap during market hours).
- [ ] Data branch monthly squash job (keep ledgers whole).
- [ ] Parallelize backtest windows with multiprocessing when research needs it.
- [ ] Event calendars: FOMC/CPI static file, earnings dates nightly.
