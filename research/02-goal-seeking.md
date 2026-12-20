# 02 Goal-seeking sizing (Dec 20 sprint)

Question: can more or less risk, stop settings or concentration raise each stock bot's chance of hitting its
goal without blowing up? Each variant was run on every 63-day window since 2014 (after fees and generic tax),
judged on 2014 to 2019 and checked on 2020 onward. "Hit" = reached the goal after tax at the final bell.

| Bot | Variant | 2014-2019 hit / made money | 2020+ hit / made money | Busted (lost half) |
|---|---|---|---|---|
| Cautious ($110K) | current | 12.3% / 58% | 8.9% / 65% | 0% |
| Cautious | **more risk (vol x1.5, max gross +0.5)** | **24.6% / 59%** | **28.4% / 65%** | 0% |
| Cautious | concentrated (top 1) | 18.8% / 64% | 8.3% / 54% | 0% |
| Steady ($125K) | current | 3.1% / 53% | 2.1% / 66% | 0% |
| Steady | **more risk (vol x1.5, max gross +0.5)** | **4.2% / 54%** | **11.2% / 64%** | 0% |
| Steady | concentrated (top 1) | 9.2% / 56% | 2.4% / 56% | 0% |
| Aggressive ($250K) | current | 0.0% / 47% | 0.0% / 62% | 1% / 0% |
| Aggressive | **tighter stop (x0.6)** | **0.0% / 53%** | **0.0% / 61%** | 0% |
| Moonshot ($1M) | all 7 variants | 0.0% | 0.0% | 6 to 18% |

## Findings
- **More risk helps the two modest goals**, and it held up out of sample: Cautious roughly doubles or triples its
  hit rate, Steady's 2020+ hit rate goes from 2% to 11%, with no blow-ups. That matches the bold-play math: when
  the goal is far above the expected return, you need more risk to have any chance.
- **Concentrating in one pick looked best in-sample for Steady and Cautious but fell apart after 2020**: classic
  overfitting, rejected.
- **Aggressive and Moonshot can't reach their goals with stocks and ETFs alone** in 63 trading days, in any variant.
  Moonshot needs options (research topic 01). A tighter stop lifts Aggressive's in-sample "made money" rate and
  costs nothing after 2020.
- Bank-the-goal rule (owner, Dec 20) applies to all of them: once a goal is reached, the goal amount goes to
  T-bills and only the extra keeps trading.

## Proposal (needs the owner's OK: structural parameter changes)
Cautious and Steady: vol_target x1.5 and max_gross +0.5. Aggressive: trailing stop x0.6. Moonshot: unchanged until
options research lands.
