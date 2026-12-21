# Backlog

Worked top to bottom by the builder whenever there is spare capacity. One commit per item.

- [x] **Design pass, "the best investing site you've seen" (owner, Dec 20).** Shipped Dec 20 (478127d). Next round: dark-mode screenshots, allocation donut, options payoff diagram once Moonshot holds options. Keep the light/dark palette and shape keys. A
      bold hero with the race and today's headline; a real portfolio chart per bot (area chart of value with trade markers);
      allocation donut and sector breakdown on bot profiles; an "Options explained" panel with a payoff diagram once
      Moonshot holds options; a "Predictions" board for Crystal Ball (question, crowd odds, days to close, result);
      a Learn hub (one lesson card per concept, tied to what a bot actually did that week). Screenshot phone and
      desktop, light and dark, before shipping.
      Review findings (Dec 20) to address, in order: (1) no hero: lead with one big number per bot and the
      day's move, like a brokerage home screen; (2) a market strip (S&P 500, Nasdaq, Bitcoin, VIX, 10-year rate
      today) so visitors see what the bots are reacting to; (3) a live "moves" feed across all bots, newest first,
      each explained in one line; (4) "Odds to reach the goal from here": for each bot, rerun its backtest windows
      from today's position and days left, shown as a probability bar, Kalshi-style, updated daily; (5) a
      predictions board for Crystal Ball like a prediction-market site: question cards with a probability bar,
      volume, countdown and the bot's position; (6) seven tabs is too many: Leaderboard, Bots, Predictions, Learn,
      About (fold Backtest odds into Bots, Rivals into Leaderboard, How it works and Behind the scenes into About);
      (7) a real per-bot value chart (area, with buy and sell markers) on the profile; (8) typography and colour
      with more personality (a display face for numbers, a confident accent), dark mode checked.

- [ ] Options in the backtest Sim and live tick: options sleeve (alloc, pool, DTE, moneyness, roll on DTE/delta), expiry settlement, live pricing from Yahoo option chains (bid/ask). Tests for fees, expiry and margin.
- [ ] Control Room: private claude.ai page with a db: proposals list with approve/reject checkboxes, release notes. Reviewer writes proposals to it; builder reads approvals.
- [ ] Family card: weekly 1080x1350 PNG rendered in Actions (Playwright) from an HTML template, published at `family/latest.png`; monthly work variant; iOS Shortcut setup guide in `docs/FAMILY_CARD.md`.
- [ ] "How this was built" page on the dashboard.
- [ ] Dashboard: per-competitor equity chart in the detail panel; drawdown chart; trade markers on the curve.
- [x] Dec 21: allocation donut on bot profiles, Moonshot options explainer with payoff picture, phone sideways-scroll fix on the Bots tab (website check now fails on any sideways scroll).
- [x] Health: alert on the dashboard when ticks are missed (>45 min gap during market hours). Fixed Dec 21: it now measures the last trading tick (not the last page rebuild) and judges live seasons by the clock.
- [x] Data branch monthly squash job: not needed (measured Dec 21: ~15 to 30 MB a season, shallow checkouts) and blocked by branch protection.
- [x] Parallelize backtest windows with multiprocessing (Dec 21): about 4x faster on 4 cores, identical results; ARENA_WORKERS=1 for the plain loop.
- [ ] Event calendars: FOMC/CPI static file, earnings dates nightly.
