# Proposals and decisions

The owner approves or rejects improvement proposals on the private "Control room" claude.ai page. This file is
the copy in git, so the record survives if that page is ever lost. The nightly builder (skill `arena-builder`)
fills it in: each time it acts on a proposal it adds or updates the proposal's row below. Only the id, title,
status, decided date and shipped note go here; never the owner's notes, names or any personal detail.

Status is one of: open, approved, rejected, done.

| id | title | status | decided | shipped |
|----|-------|--------|---------|---------|
| P-20261221-1 | A "try your own recipe" page for the family | done | 2026-12-21 | League tab |
| P-20261221-2 | Phone alerts for big moments | rejected | 2026-12-21 | |
| P-20261221-3 | End-of-season awards | done | 2026-12-21 | awards on the site |
| P-20261221-4 | Ask Claude about my mix, in plain English | done | 2026-12-21 | Mix lab page |
| P-20261222-1 | Claude's Pick diary | done | 2026-12-22 | diary of nightly picks on Claude's Pick's page |
| P-20261222-2 | Show Moonshot's bet size and why | done | 2026-12-22 | options bet line on Moonshot's page and in Latest moves |
| P-20261222-3 | Learn card: why Moonshot bets more when it's far behind | done | 2026-12-22 | coin-flip Learn card and quiz question |
| P-20261222-4 | Morning check that trading started, Dec 22 to Jan 8 | done | 2026-12-22 | 9:55 AM ET fix-it check, market days to Jan 8 |
| P-20261223-1 | Practice wrap-up before the reset | done | 2026-12-23 | #practice screen from About; final text pass due Jan 3 |
| P-20261223-2 | Show how much Crystal Ball has riding on each game | done | 2026-12-23 | money-on-this-game bar on each open-bet card, Insights note above a quarter |
| P-20261223-3 | Decide: a cap on any single Crystal Ball bet for Season 1? | done | 2026-12-23 | Owner chose 25% per game; max_share_per_event 0.25 (backtest: no difference, cap binds only live) |
| P-20261223-4 | Decide: should bots get fund payouts (dividends) in Season 1? | done | 2026-12-23 | Owner approved: payouts credited live and in the backtest, taxed as ordinary income (generic setting); commit 7f0b9aa |
| P-20261223-5 | Use Alpaca's price history for Whale Watcher's small and gone-private stocks | approved | 2026-12-23 | Built: insiders.yml rebuild fills prices Yahoo lacks from Alpaca (read-only, SIP, split-adjusted); research rerun pending the rebuild |
| P-20261223-6 | Decide: enforce "entries close Jan 2" for The League? | done | 2026-12-23 | Owner approved: after Jan 2 a new player or a recipe changed outside the monthly change window sits out, by id; owner override via entries_overrides (arena/entries.py) |
| P-20261223-7 | Decide: tax fund payouts exactly, or keep today's shortcut? | done | 2026-12-24 | Owner chose exact: payouts are ordinary income on their own, trading losses offset them only up to the $3,000 yearly limit (arena/taxes.py); backtest medians unchanged |
| P-20261224-1 | A "market closed" banner on holidays and half days | done | 2026-12-24 | one-line banner at the top of the Leaderboard |
| P-20261224-2 | Alert within 15 minutes when trading updates fail | open | | |
| P-20261224-3 | Make Alpaca the first source for daily stock prices | done | 2026-12-24 | Owner approved: nightly takes the latest 10 trading days of stocks and funds from Alpaca (SIP, split-adjusted), Yahoo for the long history, crypto, VIX, payouts and as the backup; warns on a close gap over 0.5% (scripts/fetch_history.py) |
| P-20261225-3 | Family picks: who will win Season 1? | done | 2026-12-25 | picks section on the private League page; results doc written Apr 3 |
| P-20261225-2 | Season 1 preview: each bot's honest odds before Jan 4 | done | 2026-12-25 | #preview screen (Leaderboard link until Jan 4, then About), site/preview.json from the nightly backtest, preview box on the Jan 2-3 family card |
| P-20261226-1 | Quieter health warnings: count missing prices only when the market is open | done | 2026-12-28 | health.expected_offhours: an off-hours missing stock/fund/option price is tallied as `expected_offhours`, not ranked in top_warnings; the monitor's 'sitting out' WARN skips them; crypto counts around the clock |
| P-20261226-2 | Explain Crystal Ball's holiday and weekend jumps | done | 2026-12-28 | Crystal Ball's card on closed stock-market days (holidays, weekends; New York date, visitor's clock): 'Markets closed today; Crystal Ball's bets on games still settle.' plus its biggest settled win or loss of that day (leaderboard.crystalClosedLine, tested in ui_smoke) |
| P-20261226-3 | A one-week practice report card for The League | built | 2026-12-28 | arena/report_card.py (numbers by id) and a 'Practice report cards' section on the private League page (report_cards collection); cards with Claude's tips are written Jan 2-3 (BACKLOG) |

## Waiting for a decision (used only when no page tool was available)

The reviewer adds proposals here with a `[ ]` box when it can't reach the Control room page. The owner ticks
`[x]` to approve.
