# 11. Stops checked once a day vs all day (Dec 22, 2026)

**Question.** The backtest checks stop-losses once a day, at the open (`arena/backtest.py` `Sim.run` through
`arena/step.py` `guard`). The live tick checks them every 15 minutes. So how often do the published backtests and
goal odds miss a stop that would fire live, and what does that do to the results?

**Method.** No intraday prices, so the day's low stands in for "the worst 15-minute quote". New research flag
`python -m arena.backtest --intraday-stops --no-save` (off by default, never saved): after the open's normal check
and the day's trades, anything still held whose low went through its stop level is sold at that level (or at the
open, if lower), with the usual fees and slippage, and the usual 5-day cooldown. Peaks still come from opens and
closes only. Same data (2014 to Dec 2026, 12.1 years of full run), same season rules, generic tax setting, every
63-day window starting each week (stepping 5 days). Hash seed fixed so both runs order trades the same way.

Bots with a stop: Steady (12% trailing), Moonshot (22% trailing, stock and fund part only; options have no stop),
Whale Watcher (25% trailing). Aggressive, Cautious, Claude's Pick and the S&P 500 have no stop and are unaffected.
Family recipes use stops too, so two made-up example recipes are included (the real League recipes are private):
A = 50% QQQ, 25% NVDA, 25% AAPL, monthly, 15% trailing stop, sold for good; B = 30% TSLA, 30% AMD, 40% SPY,
monthly, 15% below purchase, money parked in SPY.

## Results

"Stops a year" is from the 12-year full run; "low-only" is how many of those the open check had not caught that
day. Median, goal-hit and profit are over all 63-day windows (after tax, $100,000 start).

| Bot | Stops a year (open only) | Stops a year (day low) | of which low-only | Median, open only | Median, day low | Goal hit, open only | Goal hit, day low | Full-run growth a year |
|---|---|---|---|---|---|---|---|---|
| Steady ($125k) | 4.8 | 7.5 | 6.3 | $102,922 | $102,708 | 8.4% | 7.5% | 10.6% vs 8.6% |
| Moonshot ($1M) | 0.3 | 0.3 | 0.2 | $45,350 | $46,432 | 2.2% | 2.0% | -47.3% vs -47.6% |
| Whale Watcher (no goal) | 2.4 | 3.6 | 3.2 | $102,119 | $101,993 | profit 67.4% | profit 66.4% | 4.0% vs 3.7% |
| Recipe A (15% trailing) | 0.2 | 0.2 | 0.2 | $104,937 | $104,484 | profit 66.6% | profit 65.7% | n/a (sold for good) |
| Recipe B (15% below purchase, park SPY) | 3.1 | 2.5 | 2.4 | $103,272 | $103,103 | profit 60.7% | profit 61.0% | 31.0% vs 31.5% |

## What it means, in plain words

- **Steady is the one that matters.** Watched all day, its 12% stop fires about 7 or 8 times a year instead of
  about 5, mostly on days a fund dipped hard and recovered by the next open. Selling into those dips and sitting
  out the 5-day cooldown costs it: goal odds drop from 8.4% to about 7.5% of three-month windows, and the 12-year
  growth from 10.6% to 8.6% a year. The published goal odds for Steady are probably about one point too high.
- **Whale Watcher** fires about one more stop a year and gives up a little (4.0% to 3.7% a year), with a slightly
  smaller worst drop. **Moonshot** barely notices: its stop sits far away (22%) and most of its risk is in options,
  which have no stop. **Recipes** with a wide 15% stop move by a few hundred dollars at most.
- **This is still an estimate, not the live truth.** The live tick also raises each holding's high-water mark
  every 15 minutes, so its stops sit higher than here and fire a bit more often; on the other side, a real fill
  happens at the next 15-minute price, often a little below the stop level, not exactly on it. Both point the same
  way: live stops fire at least as often as the "day low" column says.

**Conclusion.** Daily-open backtests understate how often stops fire live, by roughly half again for Steady and
Whale Watcher, and overstate Steady's goal odds by about a point. Nothing changes today: no bot settings were
touched, and the official backtest still uses the open-only check. Two options for a later, separate decision:
publish goal odds from the "day low" variant for bots with a stop, or (a live change) check stops only at the open
and close so live matches the backtest. A tighter stop would make the gap bigger; Steady's next Friday tuning
should look at its stop with `--intraday-stops` as well as without.

## Decision (Dec 22): goal odds use the day low

The published "chance to reach its goal from here" (`arena/odds.py`, written nightly to `data/backtest/odds.json`)
now replays every bot that has a stop with stops also checked against each day's low, the same option as
`--intraday-stops` (`Sim(..., intraday_stops=True)`). Bots without a stop are replayed exactly as before. The
official backtest (`results.json`: hit rates, medians, full runs on the Bots tab) still checks stops at the open
only, so its headline numbers do not change. odds.json says so: `"stops": "day_low"` at the top and
`"intraday_stops": true/false` per bot. Same format otherwise, so the website needed no change.

Odds for season 1 before the start (63 trading days, $100,000, 598 stretches, generic tax setting):

| Bot | Stop | Odds, open only (before) | Odds, day low (now) |
|---|---|---|---|
| Steady (+25%) | 12% trailing | 8.4% | 7.5% |
| Moonshot (+900%) | 22% trailing (not on options) | 2.2% | 2.0% |
| Aggressive (+150%) | none | 0.0% | 0.0% (unchanged) |
| Cautious (+10%) | none | 9.5% | 9.5% (unchanged) |

Whale Watcher has no goal and Claude's Pick and Crystal Ball have no replayable odds, so they have none here. The
odds come out the same with any hash seed (checked with three). Still an estimate: the day low is a stand-in for the
live 15-minute check, and the caveats above still apply.
