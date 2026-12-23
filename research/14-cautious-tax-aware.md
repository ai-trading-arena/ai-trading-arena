# 14 Cautious: tax-aware execution (Dec 23, 2026)

Backlog item from research 06: sell the highest-cost lots first, avoid wash sales on the weekly rebalances, and
harvest losses before a short-term gain is booked. Cautious's charter names "tax-aware execution", so all three are
inside its family. The question was whether they help its after-tax score.

## What the engine allows

- **Which lots are sold is not a bot's choice today.** `arena/broker.py` closes lots first in, first out for every
  bot (`_close_lots` always takes `lots[0]`), and `docs/ARCHITECTURE.md` lists "FIFO lots" as the arena's tax rule.
  No strategy setting reaches it. Letting one bot sell its highest-cost lots first would change the shared broker
  and tax logic, which is the owner's call, so it was **not** changed. It was tested in memory only (a research
  script that sorts the lots before the normal FIFO code runs; nothing in `arena/` was edited).
- **Avoiding wash sales and harvesting losses are trading choices** (which funds to buy or sell, and when), so they
  could be a Cautious-only setting. Avoiding wash sales was tested the same way: after Cautious sells a fund at a
  loss, it does not buy that fund back for 30 days; it keeps what it still holds and leaves the rest in cash.

## Why the season score barely cares

The scoreboard ranks on after-tax value at the final close (`backtest.after_tax_value`): equity minus the tax owed
if everything were sold at that moment, with all of the season's gains and losses netted in one tax year. Under that
score:

- **Lot order is a wash.** Every lot is either sold during the season or counted as sold at the end, so the total
  taxable gain is the same whichever lots go first. Only the split between "sold" and "counted at the end" moves.
- **Wash sales cost nothing in the end.** The broker adds a disallowed loss to the cost of the replacement shares,
  and those shares are counted as sold at the final close, so the loss comes back. Cautious does trip the rule
  often (in 91% of 63-day windows; $2,750 of losses disallowed per window on average, median $1,765), but all of it
  is recovered by the final count.
- **Harvesting has nothing to harvest.** A loss realized early and a loss still open at the end offset the same
  gains in the same year. Selling a loser to book the loss either buys it back (a wash sale) or swaps it for a
  different fund (a change of strategy, not of tax), and pays fees either way. It was not run as a variant.

## Results

Every 63-day window starting every 5 days, after fees and the generic tax setting (`config/arena.json`), Cautious's
current settings; in-sample 2014-2019 (260 windows), out-of-sample 2020 on (338 windows). Columns: reached
$110,000 / made money / median after tax / lost 10% or more. Run locally with the generic tax setting, the same one
the official numbers use.

| Version | 2014-2019 | 2020 on |
|---|---|---|
| Current rule (FIFO, rebuys allowed) | 6.5% / 65% / $101,669 / 6.9% | 11.8% / 60% / $101,962 / 5.6% |
| Highest-cost lots first | 6.5% / 65% / $101,669 / 6.9% | 11.8% / 60% / $101,939 / 5.6% |
| No rebuy for 30 days after a loss sale | 6.5% / 64% / $101,619 / 6.2% | 12.4% / 60% / $101,652 / 4.1% |
| Both | 6.5% / 64% / $101,619 / 6.2% | 12.4% / 60% / $101,652 / 4.1% |
| S&P 500 (buy and hold) | 1.2% / 73% / $102,326 / 1.9% | 6.2% / 74% / $103,525 / 4.7% |

- Highest-cost lots first: the window results move by $0.33 on average (largest single change $297). Nothing.
- No rebuy after a loss: average after-tax change -$14 in-sample and +$45 out-of-sample per window, with a standard
  error of about $270 and $370 (windows overlap about 12.6 to 1). Goal hits go from 40 to 42 of 338 windows out of
  sample, the median falls $310, and fewer windows lose 10% (19 to 14), because it sits in cash after a loss. That is
  a change in what it holds, not a tax saving (average tax per window: $934 to $891 in-sample, $1,071 to $1,085 out
  of sample). Noise.

Where lot order does matter is a long account that pays its tax every April. In the full run from Nov 2014 (one
account, tax paid out of it each April 15), highest-cost lots first ends at $196,554 instead of $174,980 (5.7% a
year instead of 4.7%) and pays $30,976 of tax instead of $46,041, because it keeps its oldest, cheapest shares
until they turn long-term and defers the rest. The S&P 500 ends at $359,810 (11.2% a year) over the same span.
A season is 63 trading days and starts fresh, so none of that reaches the season score.

## Verdict

Reject for Season 1. Nothing in the season score improves beyond noise, so Cautious keeps its Dec 21 rules and no
setting was added.

Owner decision (only if wanted for multi-season accounts or the full-run numbers): let a bot choose its lot method
(for example highest cost first, as real brokers allow) in `arena/broker.py`. That changes the shared tax logic
("FIFO lots" in the architecture), so it is not Claude's to change. It would not change any Season 1 score.

Method note: the research script patched `Account._close_lots` (sort lots by cost, highest first, then the normal
code) and `Account.rebalance` (cap a fund's target at its current weight for 30 days after a loss sale) in memory,
then ran `backtest.windows` and `backtest.full_run` exactly as the official backtest does.
