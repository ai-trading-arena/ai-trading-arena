# 13. Crystal Ball: one game is one bet

Date: 2026-12-22. Bot: Crystal Ball (charter "Prediction markets", goal $500,000 from $100,000).
Verdict: **adopt** one bet per game or event, and at most 35% of the account on one game.

## Problem (practice run, Dec 21 and 22)

Crystal Ball treated every market alone. On Dec 21 it bet YES on "Kansas City wins by over 10.5" and NO on
"over 9.5" (two lines of one game's spread: they can't both win, so the pair mostly pays fees). On Dec 22 about
$70,600, over 80% of its money, rode on four markets that all hinged on Delaware vs Miami (OH). It won, but one
game had become a single point of failure.

## The event key (arena/predict.py `event_key`)

Kalshi tickers are SERIES-EVENT-MARKET. A game's event segment is its date plus team codes, and every series about
that game shares it: `KXNFLGAME-26DEC21NEKC-KC`, `KXNFLSPREAD-26DEC21NEKC-KC10` and the totals all carry
`26DEC21NEKC`. So when the segment is a date followed by at least 4 letters, the segment alone is the key.
Otherwise (a bare date or code, like a city's temperature brackets `KXHIGHLAX-26OCT18-B78.5`) the series stays in
the key, which is Kalshi's own event (`KXHIGHLAX-26OCT18`), so two cities on one day stay separate.

Checked on the `kalshi-data` release (20,723 settled markets): 5,361 Kalshi events become 4,975 groups; 181 groups
join several series. Grouping series by league prefix, the only groups that mix prefixes (16) are one soccer match
across its own first-half and both-teams-to-score series, and one ocean's storm counts (hurricanes and named
storms), which really do move together. No two sports and no two games were merged. All 23 practice-run bets
(Dec 21 and 22) group as expected: the four Delaware bets are one game, the five Kansas City bets are one game,
the two Houston lines are one game.

## Method

Same simulation and windows as research 12: end-of-day quotes, fills at the ask plus 1 cent, Kalshi fee,
short-term tax, windows started every day from Oct 12, 2026 (the history has only 71 busy days), goals scaled to
the same pace as 5x in 91 days. Ruin = below $10,000. The current rules reproduce research 12 exactly.
Windows overlap heavily: this is two or three independent stretches, not 37 or 51 tests.

## Results

35-day windows (goal $185,710, 37 windows):

| Rule | Goal hit | Median | Bad case (p10) | Worst | Profit | Ruin |
|---|---|---|---|---|---|---|
| Current (no game rule) | 3% | $144,135 | $81,734 | $70,237 | 78% | 0% |
| One bet per game, no cap | 3% | $130,154 | $106,373 | $102,006 | 100% | 0% |
| One per game, cap 15% | 0% | $111,304 | $105,807 | $102,006 | 100% | 0% |
| One per game, cap 25% | 0% | $122,287 | $106,373 | $102,006 | 100% | 0% |
| **One per game, cap 35% (adopted)** | 3% | $130,154 | $106,373 | $102,006 | 100% | 0% |
| Cap 25% only, both sides allowed | 0% | $124,568 | $77,727 | $68,568 | 78% | 0% |
| Two per game, cap 25% | 0% | $104,959 | $71,757 | $59,980 | 59% | 0% |

21-day windows (goal $144,978, 51 windows):

| Rule | Goal hit | Median | Bad case (p10) | Worst | Profit | Ruin |
|---|---|---|---|---|---|---|
| Current (no game rule) | 16% | $113,111 | $83,417 | $62,084 | 67% | 0% |
| One bet per game, no cap | 2% | $111,435 | $97,513 | $87,854 | 82% | 0% |
| One per game, cap 25% | 0% | $111,435 | $97,513 | $89,164 | 82% | 0% |
| **One per game, cap 35% (adopted)** | 2% | $111,435 | $97,513 | $87,854 | 82% | 0% |
| Cap 25% only, both sides allowed | 0% | $111,953 | $74,218 | $69,639 | 67% | 0% |

The one full path (Oct 12 to Dec 21): current $152,322 (low point $81,302), adopted $140,992 (low point $87,854).
Under the current rules about a third of all bets (34% on 35-day windows) were on a game it already had a bet on.

## What it means, in plain words

- **The bad cases got much better.** The worst 35-day stretch ends at $102,006 instead of $70,237, and every 35-day
  window makes money (78% before). Betting both ways on a game only paid fees, and stacking bets on one game made
  one result decide the whole account.
- **It gave up some lucky goal hits, and here is exactly why.** All eight 21-day goal hits under the current rules
  came from one thing: two bets on the same state governor's race (NO on one party and YES on the other, about
  44% of the account in total), which both won. That is one bet on one election, just doubled. With one bet per
  game it keeps the bigger of the two (about 32% of the account) and ends near $131,000 instead of $148,000, short
  of the pace goal. So the drop from 16% to 2% is the price of no longer secretly doubling up on one event, not a
  worse way of picking. On 35-day windows the goal-hit rate is unchanged (3%).
- **The median fell on 35-day windows** ($144,135 to $130,154) for the same reason: the lucky stacks are gone.
  On 21-day windows it barely moved.
- **Cap per game: 35%.** It never bound in these windows (results are the same as no cap), while 15% to 25% cut
  the median further and removed the last goal hit. Live markets are much busier than the backtest's, so the
  cap does bind there: on Dec 22 the Delaware bets were over 80% of the account.
- Keeping both sides but capping a game at 25% fixes neither problem (worst $68,568); allowing two bets per game
  brings the contradictory pairs back and is the worst row.

## Decision

Adopted (`max_bets_per_event` 1, `max_share_per_event` 0.35 in `config/prediction_markets.json`). A market on a game
it already holds is skipped and counted as "same game as a bet it already holds" in the scan record shown on its
page. If bigger bets are wanted to chase the goal, the honest lever is the stake on one bet (research 12's "fewer,
bigger bets"), not stacking markets of one game; re-test that once more months of prices exist.

## Dec 23: cap lowered to 25% (owner's Season 1 rule)

The owner chose a 25% cap per game for Season 1 (Control room P-20261223-3). Re-run on today's Kalshi history (101 days, Aug 15 to Dec 21): 35%, 25% and 10% give identical results on 91-day (6 windows, median $102,547, goal hit 0%), 35-day (14) and 21-day (16) windows, because per-market liquidity limits keep every backtest bet under 10% of the account. So the backtest can't price the cap; it only binds live, where markets are busier. `max_share_per_event` is now 0.25.
