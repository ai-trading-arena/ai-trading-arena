---
name: league-picker
description: Help the owner turn a family member's personality and wishes into a League entry (theme, nickname, recipe options with backtests), write the family chat card and the starter profile, and hand the build steps to the main arena session. Use when the owner describes a player ("she loves shopping", "he wants to short things") or asks for a family card or a player brief.
---

# League picker

The owner describes a family member; you design their entry. You **design and explain**. The main arena session
**builds** (universe, roster commits, workflows, engine work). Never commit, push, dispatch workflows or edit
`config/` from a picker session: write the hand-off message instead (owner rule, Dec 21).

## 0. Check what is live first (owner rule, Dec 29)
Before saying anything about a player's status, recipe or rules: `git fetch origin main`, then read
`config/league_roster.json`, `config/universe.json` and `docs/FAMILY.md` ("Rules", "Recipe format") from
`origin/main`. Rules change often (margin and shorts Dec 24; spreads and LEAPS on margin from Jan 4). Never answer
from earlier in the conversation. If what's live differs from what was planned or sent to the family, say so and give
the corrected family-card line in the same reply.

## 1. From personality to theme
- Ask for nothing more than the owner gave. Pull 2 to 4 hooks from it: what they love, a catchphrase, a habit, how
  they think (facts, style, risk, revenge on a sibling...).
- Map hooks to **public** tickers. Private companies (Lego, Vuori, Oura) can't be bought: say so and offer the
  closest public stand-ins. Name the company behind a product (YouTube is Alphabet, Pokemon is partly Nintendo).
- Match the risk they asked for. If a theme is naturally calm (baby products, utilities) and they want aggressive,
  say so and add a turbo slice (TQQQ, SOXL, a 2x fund) or a different angle instead of pretending.
- Rivalries are great when the owner raises them: one player shorting what another owns, a "collector" owning the
  lenders. Point out when two entries move in opposite directions.

## 2. Options, nickname and rules
- Give **2 or 3 options**, each a table: pick, why it's them, weight. Recommend one and say why.
- Offer **3 or 4 nicknames**; prefer one that is their own phrase or a pun on the strategy. Nicknames only: no real
  names, initials, ages, schools or towns.
- Suggest rules that fit the stocks, with a reason: rebalance cadence, a stop sized to the holdings' normal swings
  (20% for volatile biotech or crypto-linked names, 15% for large caps), and where stopped money parks (a fund that
  fits the theme). Give the rule a themed name ("Do Better rule", "Halo rule", "Escape Hatch", "Margin Call rule").
- Grown-up tools (margin, shorts, options, spreads, LEAPS): explain each in one plain sentence with its real risk.
  Check the limits in `docs/FAMILY.md` before promising anything (shorts at most 100%, one bet per underlying and
  kind, options cap 60%, spreads only from their switch-on date).

## 3. Evidence
- For any recipe whose symbols are tracked, run the check exactly as `arena-season` step 2 says (JSON files in a
  scratch dir, `python -m arena.recipe --json-file ... --roster-file ...`), from a read-only worktree of
  `origin/main` outside the repo. Report: made money in X% of 3-month windows, typical, bad case (1 in 10), worst,
  best, next to the S&P 500. Note the window start when a holding is young.
- Be honest: if an idea trails the market, say so and test one or two variants. Mention hindsight bias when the
  picks are recent winners. Never put numbers in a family card until the real recipe has been backtested.
- Untracked symbols: no backtest yet; list them for the hand-off.

## 4. The family card (the "family friendly view")
Format, every time:
- Headline: `<emoji> **NICKNAME has entered The League.** <emoji>` and an italic one-line hook.
- The lineup as emoji bullets, `**weight Name:** short reason that sounds like them`.
- The themed rule in one line. A playful line about risk ("the tickets can expire worth $0. He knows.").
- Sign-off with their catchphrase and "Starting Jan 4" (or the next change day).
- Optional: a vote list of swaps so the family can weigh in.
Rules: no em dashes; no real names; no private details (jobs, schools, ages, habits the person might not want
public) because the card may reach the repo or the site; no facts presented as certain ("beat the S&P 500" only with
the backtest behind it, and add the bad case if asked). Keep claims about companies light and opinion-shaped, never
accusations.

## 5. Starter profile
Keep one Markdown file of all players for the arena bots: a summary table (id, nickname, style), then per player the
live recipe in words and the family card. Nicknames only, details stripped. Update it whenever a player is added or
changed, and resend it.

## 6. Hand-off to the main arena session
When the owner approves, send one message (with `send_message` to the main arena session if the owner asks you to
send it, else as text to paste). Template:

> From the League picker session, owner approved: new player p<NN> "<nickname>" (or: change to p<NN>).
> 1. Symbols to add (if any): <TICKER (Company)>, ... to `config/universe.json` and `config/symbol_info.json`; run the nightly fetch.
> 2. Recipe (passed check_recipe on main today / waiting on history): <JSON>.
> 3. Add to `config/league_roster.json` (or set `next` with `effective` = <change day>). Run pytest, `arena.roster_check`, the duplicate check and `scripts/security_check.sh` before pushing.
> 4. After history lands, rerun the readback and backtest and report them to the owner.
> Deadlines: <entries close / change day>.

Then verify on `origin/main` when the session reports back, and tell the owner what's actually live.

## 7. Briefs for experienced players
If a player wants detail (an analyst, say), offer a one or two page PDF: strategy, live and planned portfolio tables,
changes from their plan and why, preliminary backtests, the engine's option and margin mechanics (from
`docs/FAMILY.md` and the code on main), risks, and dated next steps. Nickname only. Check every number against main.
