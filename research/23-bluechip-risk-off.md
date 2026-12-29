# 23 Blue Chip: one defensive fund or a few when the market's trend breaks (Dec 29, 2026)

Question (backlog, found Dec 29): in risk-off, Blue Chip holds the single strongest of XLU, XLV, GLD and TLT. Its 25%
per-holding cap then leaves about 74% in T-bills. Would holding the strongest 2, 3 or 4 of them (each up to 25%) do better?

Setup: today's Blue Chip settings, with only the number of risk-off funds changed (a temporary `risk_off_n` knob,
not kept). Every 63-trading-day window, a fresh $100,000 every 5 days, after tax (generic setting), plus one
continuous run since 2014. In-sample: windows starting 2014-2019. Out-of-sample: 2020 on.

| Risk-off funds | 2014-19 median | made money | bad case (1 in 10) | 2020+ median | made money | bad case (1 in 10) | Full run CAGR | Max drop |
|---|---|---|---|---|---|---|---|---|
| 1 (today) | $102,802 | 73.8% | $97,080 | $102,803 | 71.7% | $96,744 | 13.5% | -18.9% |
| 2 | $103,039 | 76.9% | $97,607 | $102,666 | 65.8% | $96,559 | 13.5% | -17.3% |
| 3 | $103,148 | 78.1% | $97,637 | $102,757 | 65.5% | $96,277 | 13.8% | -17.1% |
| 4 | $103,148 | 78.5% | $97,637 | $102,757 | 65.2% | $96,227 | 13.8% | -17.4% |

Verdict: no change. More defensive funds helped in 2014-2019, but after 2020 they lost more often (windows that made
money fell from 72% to about 65%) and the bad case got worse. When stocks and bonds have fallen together, as in
2022, a basket of defensive funds is no safer than T-bills. The T-bill-heavy risk-off mode is doing its job.
Rerun: `python <scratch>/bc_riskoff.py` style loop over Sim with `risk_off_n` 1 to 4 (add the knob back in
`strategies.targets_at` first).
