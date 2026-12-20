---
name: arena-season
description: Create, start, close or archive AI Trading Arena seasons and add competitors (including no-code recipes and plain-English prompt agents from family members).
---

# Seasons and competitors

- A season is `config/seasons/<id>.json`: dates (ISO with ET offset), starting_cash, rules, scoring, competitors. Copy `season-1.json` as a template; bump nothing in `arena.json`.
- Competitor: `{name, goal, strategy, owner, color_slot}`. Use nicknames only. color_slot 1-8 in fixed order; 0 is reserved for the S&P 500 benchmark, which every season includes.
- Prompt agents: turn the person's plain-English strategy into a params block in `config/strategies.json` using only existing building blocks (pools, momentum windows, trend filter, vol target, max gross, stops, lock-in). Show them a plain-English readback and the backtest before the season starts. Never run code they write.
- Closing: after the final close the tick marks each account `final`; write `reports/<season>-final.md` with the scoreboard, lessons and charts.
