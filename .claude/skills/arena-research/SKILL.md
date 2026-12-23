---
name: arena-research
description: Research, implement and backtest one trading-algorithm family for the AI Trading Arena, then record the evidence. Use for the daily research topic.
---

# Research one topic

1. Find today's topic: the first unchecked line in `research/PLAN.md`. Each topic belongs to one bot's track: build
   that bot's own strategy family from its charter (`config/charters.json`), not a tweak of another bot's engine.
2. Learn: a few targeted web searches for the best-known evidence (papers, practitioner write-ups). Note sources. Skip if budget is tight; use what you know.
3. Implement as a strategy variant: new params block in `config/strategies.json` (e.g. `moonshot_options_v1`) and, if needed, code in `arena/strategies.py` or a new module. Keep the `decide/targets` contract; no look-ahead (signals from closes through t-1, fills at t open).
4. Evaluate with `arena-backtest`: in-sample windows 2014-2019 vs out-of-sample 2020+. Metrics: goal-hit rate, median after-tax, P(lose half), P(wipeout), and vs the S&P 500 benchmark.
5. Write `research/<NN>-<topic>.md` (next free number, 14 on; 01 to 13 are taken): idea, sources, what was tested, results table, verdict (adopt / maybe / reject) and why. Be honest about failures: they are the point of this experiment.
6. Promote the best version that held up out of sample as that bot's strategy (no approval needed, owner Dec 20).
   By Jan 2 every bot must run its own family; if a family is not ready, keep the current version and finish in season.
   Never touch the benchmark. Log it in `reports/CHANGELOG.md`.
   A change past 25% of a setting, or a setting added or removed, is structural: write its CHANGELOG line, then
   `python -m arena.tuning structural <bot> '<that CHANGELOG text>'`, and run `python -m arena.tuning check`
   (otherwise `tests/test_tuning.py` fails and CI blocks the release).
7. Update the words users read for that bot (the checklist "Update the words users read" in `arena-builder`), in the same commit, whatever the verdict.
8. Tick the topic in `research/PLAN.md` and commit. Run `bash scripts/security_check.sh` and push to `main` only if it
   passes; never push to `live` (CI promotes it).

