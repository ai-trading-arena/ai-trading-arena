# 12. Crystal Ball: bigger stakes near the deadline, and other sizing levers

Date: 2026-12-22. Bot: Crystal Ball (charter "Prediction markets", goal $500,000 from $100,000 in a 3-month season).
Verdict: **no change.** Nothing clearly helped; the evidence is far too thin to move settings.

## Question

Classic bold-play theory (Dubins and Savage, "How to Gamble If You Must"): in a game where the house has the edge,
the best way to reach a far-off goal is a few big bets, not many small ones, and a player who is behind with little
time left should bet bigger on fewer events. Should Crystal Ball's stakes grow as the deadline gets closer while it is
still far from the goal? Related levers inside the charter: max open bets, the stake cap per market (share of the
day's volume), the price band, how soon a market must close, and stopping once the after-tax goal is reached (it
already does).

## Data and method

- History: the `kalshi-data` release, 20,723 settled markets with daily prices. Almost all of it is from
  **Oct 12 to Dec 21, 2026 (71 days with real activity)**; Aug and Sep have 1 to 3 markets a day. So there is
  **no full 91-day season** in the data. The official backtest's 6 windows all start before Oct 12, so they are
  really one path (same low point, $81,302, in all six).
- So I used shorter rolling windows with the goal scaled to the same pace as 5x in 91 days:
  21-day windows (goal $144,978, 51 windows started every day) and 35-day windows (goal $185,710, 37 windows).
  Windows overlap heavily: in practice this is two or three independent stretches, not 51 or 37 tests.
- Same daily simulation as `arena/predict_backtest.py` (end-of-day quotes, fills at the ask plus 1 cent, Kalshi fee,
  short-term tax), with variant sizing rules in a scratch copy of `decide()`. Ruin = falling below $10,000.
- Variants: `ramp` grows the per-market stake cap by (1 + ramp x share of the window gone) while equity is below the
  steady path to the goal; `+c` also cuts max open bets by the same factor (fewer, bigger bets near the deadline);
  `single` sizes every bet so that one win alone reaches the goal (the current code splits the gap across bets);
  `posN` = at most N open bets (now 12).

## Results

35-day windows (goal $185,710, 37 windows):

| Variant | Goal hit | Median | Bad case (p10) | Worst | Profit | Ruin |
|---|---|---|---|---|---|---|
| Current (12 bets) | 3% | $144,135 | $81,734 | $70,237 | 78% | 0% |
| Ramp 1 | 5% | $149,383 | $84,507 | $59,883 | 68% | 0% |
| Ramp 2 | 16% | $136,802 | $73,766 | $42,055 | 68% | 0% |
| Ramp 2 + fewer bets | 27% | $166,577 | $112,117 | $106,783 | 100% | 0% |
| One win reaches goal | 3% | $144,135 | $81,734 | $70,237 | 78% | 0% |
| 5 bets | 3% | $156,850 | $105,926 | $90,298 | 97% | 0% |
| 6 bets | 30% | $174,048 | $106,211 | $89,921 | 97% | 0% |
| 7 bets | 38% | $174,051 | $105,521 | $80,024 | 97% | 0% |
| 8 bets | 5% | $145,976 | $105,417 | $80,135 | 95% | 0% |
| Stake cap 5% of volume | 0% | $126,467 | $108,106 | $102,907 | 100% | 0% |
| Stake cap 20% of volume | 16% | $162,920 | $59,992 | $38,846 | 79% | 0% |
| Price band 40-60c | 16% | $170,530 | $86,829 | $81,725 | 74% | 0% |
| Closes within 3 days | 0% | $125,160 | $105,858 | $101,174 | 100% | 0% |
| Closes within 14 days | 5% | $156,764 | $101,432 | $70,633 | 89% | 0% |

(The Ramp 1, Ramp 2, stake cap, price band and closing rows used windows started every 2 days, 19 windows.)

21-day windows (goal $144,978, 51 windows): current 16%, 3 bets 16%, 6 bets 31%, 8 bets 24%, 9 bets 14%,
ramp 2 + fewer bets 25%, ramp 1 + fewer bets 33%. Ruin 0% everywhere; worst case $62,084 for the current rules.

The one full path (Oct 12 to Dec 21, 71 days): current $152,322, ramp 2 $178,268, ramp 2 + fewer bets $232,927,
6 bets with one-win sizing $199,378. None reaches the $500,000 goal (or the pace-scaled $351,035).

## What it means, in plain words

- **Every goal hit comes from the same few weeks.** Windows that start in late October hit the goal for the
  "fewer bets" variants; windows that start in November or December almost never do, for any variant. The
  differences in the table are about how each rule happened to catch one lucky stretch.
- **The results jump around for tiny changes.** 5 bets: 3%. 6 bets: 30%. 7 bets: 38%. 8 bets: 5%. A real effect
  would change smoothly; this pattern means the result hinges on which one or two markets got picked in late
  October. Adopting "7 bets" would be tuning to noise.
- **There is no betting edge to grow.** The near-coin-flip markets Crystal Ball can pick won 44.6% of the time at
  an average price of 43.8 cents, before about 2.7 cents of slippage and fees per contract. So each bet loses a
  little on average, and the backtest's profit so far is luck. That fits bold-play theory's advice (fewer, bigger
  bets when the odds are against you), but our data can't confirm it helps here.
- **Bigger stakes near the deadline (ramp) alone** raised the hit rate a little and made the bad cases clearly
  worse (worst window $42,055 instead of $70,237). With fewer bets added it looked better, but that is the same
  jumpy "fewer bets" effect.
- **Stopping at the goal** already works as intended and stays.

## Decision

No setting changes. Crystal Ball keeps 12 open bets, a 10% share-of-volume cap, the 35 to 65 cent band and
markets closing within 7 days. Revisit "fewer bets plus bigger stakes when behind near the deadline" once the
history covers a few months more (at least one full 91-day stretch outside Oct and Nov 2026); the test to repeat
is the 35-day table above, and adopt only if 5, 6, 7 and 8 bets all beat 12 in both halves of the windows.
Noted, not fixed: `config/prediction_markets.json` says "one win reaches the goal", while the code splits the gap
across the open bets (all of them must win to reach it); the two give the same results here because the volume cap
binds first.
