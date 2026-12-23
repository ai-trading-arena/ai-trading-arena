# The League: how to play

Family members join with a **portfolio recipe**: what to buy with $100,000 of
pretend money, plus a couple of optional rules. No apps, no accounts, no code.

## The message to send family

Copy everything in the box into the family group chat.

> 🏁 **Join The League at the AI Trading Arena!**
>
> You get **$100,000 of pretend money** to invest from **Jan 4 to Apr 2**. You race each other, the AI bots and
> the S&P 500. No real money, no real trades, no app or account needed. Just text me back.
>
> **Send me two things:**
> 1. **A nickname** (not your real name, e.g. "Taco Tycoon" or "Captain Compound")
> 2. **Your portfolio**, in your own words. Pick any of these styles, or make up your own:
>
> - **Favorites:** "Half Apple, half Nike."
> - **Stuff I use every day:** "Equal amounts of Apple, Netflix, Amazon, Starbucks and Spotify."
> - **Keep it simple:** "All of it in the S&P 500." (Brave: that's the bar everyone's trying to beat!)
> - **Safe with a little fun:** "60% S&P 500, 20% bonds, 20% Nvidia."
> - **Big swing:** "70% Bitcoin, 30% Tesla."
> - **A theme:** "I want to bet on AI" or "video games" or "space". Claude picks the companies.
> - **A sector:** "Healthcare and energy, 50/50."
>
> **Optional rules you can add:**
> - "Sell anything that drops 15%" (a safety net)
> - "Rebalance every month" (trade back to your percentages so one winner doesn't take over)
>
> **Don't worry about getting it perfect.** Claude (the AI running the arena) turns your idea into a real
> portfolio: it finds the right stock symbols, makes the percentages add up, and suggests tweaks if something
> won't work. You get a plain-English readback, plus how your idea would have done in past years, before it's final.
>
> Entries close **Jan 2** (no new players after that). Changed your mind later? You can send a new portfolio once a month: it switches on the
> first trading day of the next month (Feb 1 or Mar 1). Results show on the website's The League tab and the Saturday
> card in this chat. 🔮🐋🚀

## What Claude does with each reply

- **Translates:** company names to symbols (Nike to NKE, Disney to DIS), themes to 3 to 6 well-known companies
  (and says which), "bonds" to a bond fund, "the market" to the S&P 500.
- **Fixes:** percentages that add up to more or less than 100% (leftover stays in cash), duplicates, anything not
  allowed (borrowing, options, shorting) with a close allowed alternative.
- **Suggests, never forces:** if a pick has very little history or is extremely risky, Claude says so and offers an
  option; the player decides.
- **Adds** any stock not tracked yet to `config/universe.json` so its prices get fetched.
- **Reads it back** in plain words with a backtest line, for the player to approve.

## What happens next

1. Paste the reply into a Claude Code session for this repo, with the nickname.
2. Claude turns it into a recipe, saves it and the current players as JSON files, and runs
   `python -m arena.recipe --json-file recipe.json --roster-file roster.json` (files, so no quote in a nickname can break the command): a readback, a backtest, how it compares with simply owning the S&P 500, the Nasdaq-100 or gold, and whether it nearly copies someone already in The League.
   That prints the readback and how the recipe did in every three-month window since 2014, next to the S&P 500.
3. Forward the readback to the family member. Once they say yes, Claude adds them to the **roster**.
4. Before the owner pastes the secret, Claude can check the roster locally: write it to a scratch file outside the repo and run `FAMILY_LEAGUE="$(cat <scratch>/league.json)" python -m arena.roster_check` (prints "N players OK"). After updating the FAMILY_LEAGUE secret, run Actions, "Roster check": it checks ids, nicknames, recipes and the private-words list, names any problem by player id only, and ends with "N players OK" when the roster is clean.
5. Everyone follows the race on the public site's **The League** tab (nicknames only) and the Saturday card. The owner's
   private The League page on claude.ai is just for managing the roster.

## Privacy: nicknames only

The League shows on the public **The League** tab under nicknames (owner, Dec 21). Nothing ties a nickname to a person:
- The roster (nicknames and recipes) lives only in the `FAMILY_LEAGUE` GitHub secret, as JSON:
  `{"competitors": {"p01": {"name": "<nickname>", "goal": null, "params": {<recipe>}}}}`.
- Ids are opaque (`p01`, `p02`, ...), so the trade ledgers on the `data` branch say "p03 bought AAPL", never who.
- `family-league` (Jan 4 to Apr 2) and `family-practice` (until Jan 3) are public seasons shown only on the League tab,
  with each player's portfolio in plain words. Real names, schools and towns are blocked by the private-words guard.
- The master copy of the roster lives in the owner's private **The League** page on claude.ai, which also
  shows the standings. Its **Copy secret value** button builds the JSON; the owner pastes it into the secret
  (Settings, Secrets and variables, Actions, `FAMILY_LEAGUE`, Update).
- The **private-words guard** (`PRIVATE_WORDS` secret: real names, schools, towns) blocks any publish or
  commit that contains one of them. It covers the Saturday card too.

## Rules

- Nicknames only. No real names or initials, ages, schools, towns, teams or photos.
- Stocks, ETFs and crypto from `config/universe.json`. A stock that isn't listed yet can be added; its price history arrives with the next nightly run.
- No borrowing (margin), no options, no shorting. Weights add up to 100% or less.
- **Monthly changes (owner, Dec 20):** a player may send a new portfolio any time; it takes effect on the first trading
  day of the next month (Feb 1, Mar 1). Claude stores it in the roster as `"next": {"effective": "YYYY-MM-DD", "params": {...}}`;
  the engine switches on that date and makes one full rebalance. Claude never changes a family portfolio on its own.
- Any number of players, until entries close.
- **Entries close Jan 2, and it is enforced (owner, Dec 23):** the first trading update after Jan 2 records which
  player ids are in and a fingerprint (a hash) of each one's recipe, on the data branch, never a nickname. After that,
  a new id sits out (no account, no trades), and a player whose recipe changed outside the monthly change window sits
  out too (keeps its account, does not trade) until the recipe is put back. A monthly change is done the normal way:
  the new recipe goes in `"next"` with `"effective"` set to one of the season's change days (`rules.change_days`:
  2027-02-01, 2027-03-01); it can be added any time up to that day. Players already in are never affected.
  The Roster check says the same thing, by id, before any tick does.
- **Owner override (on purpose only):** to let in a late player or accept an off-window change, add the line the
  Roster check prints, `{"id": "p07", "recipe": "<fingerprint>"}`, to `"entries_overrides"` in
  `config/seasons/family-league.json` and push it to `main` (it reaches the ticks once CI passes). It accepts exactly
  that player with exactly that recipe; any later change is checked as usual. Ids and fingerprints only, never a nickname.
- Kids never need a GitHub, Alpaca or Claude account: entries come in by text to the owner.

## Mix lab (private page)

"Mix lab" is a private claude.ai page the owner shares with the family. Pick funds and percentages (or a preset), see how $100,000 of practice money would have done since 2014 next to the S&P 500, year by year, then ask Claude questions about the mix in plain English. Claude is told it is a kids' learning game: it explains, never gives real-money advice and never asks for personal details. Nothing typed is saved; each person uses their own Claude account.

- Page source: `tools/mixlab/index.html`. Its price file is built with `python scripts/mixlab_prices.py OUT_DIR` and published beside the page; refresh it about once a month.
- It is separate from the public site: the public site never talks to Claude.
