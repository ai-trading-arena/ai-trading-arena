# Changelog

## 2026-12-20
- 2026-12-21: Bug fix (options): accounts without an option buy a fresh one at today's price (options.align_with_held) in the live tick and the backtest. The practice Moonshot bought the history's Dec 9 pick (strike 39% above today's price). Fixed backtest at 50% premium: $1M 3.8% in-sample (0.6% since 2020), wiped 11% (6% since 2020), median $36K. The practice-run position stays as bought (practice resets Jan 4).
- 2026-12-21: Moonshot premium_frac 0.6 to 0.5 (fixes the wipe-out jump from the morning's margin-headroom change). $1M hits 3.8% to 3.5% in-sample, 0.6% unchanged since 2020; wiped below $10K 34% to 15% in-sample, 18% to 9% since 2020; median $18K to $32K.
- 2026-12-21: Cautious max_weight 0.6 per fund (first practice day held 195% in XLV, against its diversified, modest-margin charter). Worst quarter $70K to $82K; goal odds 8.5% to 6.5% in-sample, 19.5% to 11.8% since 2020.
- Engine prototype, seasons, live tick runner (rehearsal), dashboard v1, skills, safety guard.
- Owner approved (research/02-goal-seeking.md): Cautious vol_target 0.18 to 0.27 and max_gross 1.2 to 1.7; Steady vol_target 0.30 to 0.45 and max_gross 1.5 to 2.0; Aggressive trailing_stop 0.18 to 0.108. Why: more risk roughly triples the goal-hit rate of the modest-goal bots with no blow-ups in any window, in and out of sample.
- Owner's rule: bots bank their goal in T-bills and keep trading the extra instead of stopping.
- New competitors: Whale Watcher, Crystal Ball, Claude's Pick (join Season 1 win or lose).
- 2026-12-21: Cautious moved to its own risk-parity engine (overlap with Steady 79% to 21%); goal odds since 2020 28% to about 20%, made money more often. Steady keeps momentum. See research/09-cautious-risk-parity.md.
- 2026-12-21: Aggressive moved to its own swing-trading engine (overlap with Moonshot 23% of days to 0%; made money in 67% of windows vs 53%). See research/03-aggressive-swing.md.
- 2026-12-21: Steady crash guard and real-correlation sizing tested: no change; optional settings added, off. See research/05-steady-regime.md.
- 2026-12-21: Aggressive goal-reach tests (idle 3x funds, concentration, earlier entries): no change; the $250,000 goal looks out of reach for a swing charter. Optional idle_risk_on setting added, off. See research/08-aggressive-goal-reach.md.
- 2026-12-21: Crystal Ball data fix: Kalshi now sends contract counts as fixed-point strings (volume_fp), so every market read as zero volume and the 4-hour download kept nothing. Counts in both formats are accepted (history and live scanning), thin markets are skipped before fetching candles, a probe mode shows Kalshi's response shapes, and an empty download never replaces the release. Probe: 499 usable markets in 4 minutes.
- 2026-12-21: Code review fix: Moonshot keeps margin headroom (options plus margin use at most 85%); forced-sale days 31 to 10 in two years, $1M hits 1.5% to 3.8% in 2014-2019 (0.6% since 2020 unchanged). Live slippage data now covers Aggressive's pool. Option holdings get readable names on the dashboard.
- 2026-12-21: Steady regime filters tested (VIX, breadth, stops): no change kept; optional knobs added with defaults that keep current behavior. See research/05-steady-regime.md.
- 2026-12-21: Moonshot gets an options engine (60% in 15% OTM 30-day calls on its momentum leader). First backtest hits of $1M: 1.5% of windows 2014-2019. Broker fix: options now count as holdings in rebalancing.
