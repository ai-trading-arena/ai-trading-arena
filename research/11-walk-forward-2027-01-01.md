# 11 Walk-forward check of every bot's chosen version (Jan 1, 2027)

Follow-up to the early read (`11-early-read-2026-12-24.md`). Data: the official backtest of Jan 2 UTC (prices
through Dec 31, 2026, generic tax setting), 600 three-month windows per bot, each a fresh $100,000 account,
compared with the S&P 500 window that starts the same day. `python -m arena.overlap` on the Season 1 roster: all bots
distinct, no pair above 50%.

**What this is and isn't.** A true walk-forward would refit each bot's settings on a rolling window and test the next
quarter. The bots' settings were picked on the whole history, so instead this checks the thing a refit protects
against: whether a bot's edge comes from one lucky stretch. It splits the windows into 2014-19 and 2020-26 and by
calendar year. A bot whose edge lives in one period, or in one year, is suspect. Magnum Opus (judgment, no replay)
and Crystal Ball (prediction-market history too short for windows) are not covered.

## Results: after-tax value minus the S&P 500's, same start day

| Bot | Beat the S&P 500 | 2014-19 median gap (beat) | 2020-26 median gap (beat) | Years ahead | Best year's share of gains |
|---|---|---|---|---|---|
| Distortion | 65% | +$7,731 (67%) | +$6,073 (63%) | 9 of 13 | 20% |
| Staccato | 62% | +$1,479 (63%) | +$2,773 (62%) | 9 of 13 | 15% |
| HODL My Beer | 57% | +$4,508 (59%) | +$3,288 (56%) | 7 of 13 | 27% |
| Tempo | 56% | -$205 (49%) | +$2,559 (62%) | 9 of 13 | 14% |
| Blue Chip | 56% | +$336 (55%) | +$1,035 (57%) | 10 of 13 | 13% |
| Harmony | 42% | -$520 (43%) | -$1,057 (41%) | 7 of 13 | 17% |
| Moonshot | 41% | -$45,291 (34%) | -$8,295 (46%) | 3 of 13 | 12% |
| Whale Watcher | 38% | -$222 (47%) | -$2,866 (31%) | 4 of 13 | 18% |

## What it says

- **Distortion, Staccato and Blue Chip hold up in both halves.** Their edge is about the same before and after
  2020 and spread over many years, so none looks tuned to one stretch. Blue Chip was ahead in 10 of 13 years, the
  steadiest of all.
- **HODL My Beer's edge is real but lumpy.** Both halves are positive, but 27% of its gains came in one year (2020;
  2017 is next), the most concentrated of any bot. That fits a crypto breakout rule: long flat spells, then a big
  run. Expect long quiet stretches in T-bills, as in practice.
- **Tempo leans on recent years.** It trailed the S&P 500 slightly in 2014-19 (49% of windows) and led in 2020-26
  (62%). That's the pattern a setting fitted to recent data leaves. Tempo now races on our site only (not in the
  Cup, owner Jan 1), so nothing changes tonight; Friday tuning should not read its recent lead as proof.
- **Harmony and Whale Watcher trail the S&P 500 in both halves.** For Harmony that is by design: its goal is a
  calm $110K, not beating the index. Whale Watcher's gap widened after 2020 (31% of windows ahead), matching
  research W2 to W4: no insider rule here beats the index. Say so plainly on its page, as the early read advised.
- **Moonshot is a long shot in every period**, as designed, and better since 2020 at its $200K setting.
- **2026 was a bad year for every bot against the S&P 500.** Every bot trailed it in 2026 windows, which is
  worth knowing before reading the first weeks of Season 1 as a verdict on any one bot.

## Decision

No strategy changes (none are allowed to live bots here without a backtest that supports one, and none of these
findings calls for one). Two notes for later: Friday tuning of Tempo should weigh 2014-19 as much as recent years,
and a true rolling refit of the rule-based bots stays on the research list for after opening day.
