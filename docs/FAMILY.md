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
> **New: the same tools the AI bots use are allowed now**, with the same real rules:
> - **Borrowing (margin):** "150% S&P 500" borrows $50,000. Warning: you pay interest, losses grow as fast as gains, and a big drop forces sales (a margin call).
> - **Shorting:** "Short Tesla 20%" bets that a price falls. Warning: if the price rises instead, there's no limit to the loss, and you pay a borrow fee.
> - **Calls and puts (options):** "10% in calls on Nvidia, 20% above today's price, about 2 months out, roll when they expire." Warning: options can expire worthless, and then that money is gone.
> - **Spreads with a limit on the loss (from the League's first day, Jan 4):** "a bull call spread on Nvidia, buy at today's price, sell 10% above, 2 months out, risking 5%." You can lose at most what you risk, and make at most the gap between the two prices. A "short put spread" collects cash up front instead; pair it with a call for a defined-risk risk reversal.
> - **LEAPS (options more than 9 months out) on margin:** you may borrow up to a quarter of their cost. Warning: interest, and a margin call if they fall a lot.
>
> **Don't worry about getting it perfect.** Claude (the AI running the arena) turns your idea into a real
> portfolio: it finds the right stock symbols, makes the percentages add up, and suggests tweaks if something
> won't work. You get a plain-English readback, plus how your idea would have done in past years, before it's final.
>
> Entries close **Jan 2** (no new players after that). Changed your mind later? You can send a new portfolio once a month: it switches on the
> first trading day of the next month (Feb 1 or Mar 1). Results show on the website's The League tab and the Saturday
> card in this chat. 🔮🐋🚀

## What Claude does with each reply
Designing an entry with the owner (theme, nickname, options, the family card) follows the `league-picker` skill; building it here follows `arena-season`.

- **Translates:** company names to symbols (Nike to NKE, Disney to DIS), themes to 3 to 6 well-known companies
  (and says which), "bonds" to a bond fund, "the market" to the S&P 500.
- **Fixes:** percentages that add up to less than 100% (leftover stays in cash), duplicates, and anything past the
  limits below (too much borrowing, a short on crypto, selling options on their own) with a close allowed alternative
  (selling an option is only allowed as half of a spread whose other half covers it).
- **Translates the grown-up tools** (owner decision Dec 24): "150% S&P 500" to `{"SPY": 1.5}` (borrowing), "short
  Tesla 20%" to `{"TSLA": -0.2}`, and "10% in calls on Nvidia, 20% above today's price, about 2 months out, rolled
  when they expire" to an `option_legs` entry (see "Recipe format" below). Always reads back the warnings.
- **Suggests, never forces:** if a pick has very little history or is extremely risky, Claude says so and offers an
  option; the player decides.
- **Adds** any stock not tracked yet to `config/universe.json` so its prices get fetched.
- **Reads it back** in plain words with a backtest line, for the player to approve.

## What happens next

1. Paste the reply into a Claude Code session for this repo, with the nickname.
2. Claude turns it into a recipe, saves it and the current players as JSON files, and runs
   `python -m arena.recipe --json-file recipe.json --roster-file roster.json` (files, so no quote in a nickname can break the command): a readback, a backtest, how it compares with simply owning the S&P 500, the Nasdaq-100 or gold, and whether it nearly copies someone already in The League.
   That prints the readback and how the recipe did in every three-month window since 2014, next to the S&P 500.
3. Forward the readback to the family member. Once they say yes, Claude adds them to the **roster**:
   `config/league_roster.json`, one entry under the next unused id (owner decision, Dec 25). That is an ordinary
   commit to `main`, its message naming the id only ("League roster: add p08").
4. Before committing, Claude runs `python -m arena.roster_check` (prints "N players OK"). CI runs the same check and
   the private-words guard on every commit: ids, nicknames, recipes against The League's rules and the private-words
   list, problems named by player id only. A commit that fails never reaches the trading ticks, and once CI passes the
   ticks and the League tab use the new roster within minutes. Actions, "Roster check" also compares the roster with
   the data branch (new vs existing players, and after entries close the record of who is in).
5. Everyone follows the race on the public site's **The League** tab (nicknames only) and the Saturday card. The owner's
   private The League page on claude.ai is just for managing the roster.

## Recipe format

A recipe is JSON in a player's `params` in `config/league_roster.json`. Old recipes keep working exactly as before (same trades, same
entries-close fingerprint).

```json
{"type": "recipe",
 "holdings": {"SPY": 1.3, "TSLA": -0.2},
 "option_legs": [{"under": "NVDA", "kind": "call", "otm": 0.20, "months": 2, "weight": 0.10, "roll": "expiry"}],
 "rebalance": "monthly", "trailing_stop": 1.0}
```

- `holdings`: symbol to weight (fraction of the account). Over 1.0 in total borrows; a negative weight is a short.
- `option_legs`: one entry per option bet. `kind` "call" (strike = price x (1 + otm)) or "put" (strike = price x
  (1 - otm)); `otm` from -0.5 to 1.0 (0.9 for puts; below 0 is in the money); `months` from 0.5 to 12 (expiry: the
  Friday on or after that); `weight` above 0, at most 0.6; `roll` "expiry" (hold to expiry, then buy a fresh one at
  the next decision) or a number of days (sell that many days before expiry and buy a fresh one, like Moonshot's 7).
  Between rolls an option is left alone (no topping up, no trimming). One bet per stock and kind. `side` is "buy"
  (or left out), or "sell" for a spread's sold leg (tier 2, below).
- **Tier 2 (owner, Dec 29; from Jan 4, the official League's first day):**
  - A spread is two legs on the same stock, kind and `months`: one bought (it carries the `weight`: the most the
    spread can lose, as a share of the account) and one `"side": "sell"` with no weight and no roll of its own (it
    rolls with the bought leg). The strikes must be at least 2% apart. Bull call spread: buy the lower-strike call,
    sell the higher. Bear put spread: buy the higher-strike put, sell the lower. Short put spread: sell the
    higher-strike put, buy the lower (it collects cash; the most it can lose is held aside in cash as collateral).
    Bear call spread: sell the lower-strike call, buy the higher. A sold leg on its own (naked), on another stock,
    kind or expiry is refused. A spread opens, rolls and closes as one bet, only when both legs have a real quote.
    At expiry each leg is settled in cash at its value then (no early assignment, no shares).
  - A short put spread plus a bought call on the same stock is a defined-risk risk reversal.
  - LEAPS: a bought leg with `"margin": true` and `months` 9 or more may be 25% borrowed (interest 7.25% a year; a
    margin call if the loan passes a quarter of its value, or once 9 months or fewer are left).
  - The switch-on date is `TIER2_FROM` in `arena/strategies.py` (2027-01-04). Before it, recipes using these are
    refused ("available from ...") and the live tick doesn't trade them.

Example (made-up player, artificial tokens only):

```json
{"type": "recipe",
 "holdings": {"SPY": 0.5},
 "option_legs": [
   {"under": "NVDA", "kind": "call", "otm": 0.0, "months": 2, "weight": 0.05},
   {"under": "NVDA", "kind": "call", "side": "sell", "otm": 0.10, "months": 2},
   {"under": "QQQ", "kind": "put", "side": "sell", "otm": 0.03, "months": 1},
   {"under": "QQQ", "kind": "put", "otm": 0.08, "months": 1, "weight": 0.05},
   {"under": "QQQ", "kind": "call", "otm": 0.05, "months": 1, "weight": 0.03},
   {"under": "MSFT", "kind": "call", "otm": 0.10, "months": 12, "weight": 0.20, "margin": true}],
 "rebalance": "monthly"}
```

  For "Qxowner A" this reads back as a bull call spread on Nvidia (risking 5%), a short put spread on the Nasdaq-100
  fund (5% at most, held aside in cash) that with the QQQ call makes a defined-risk risk reversal, and Microsoft
  LEAPS that may borrow up to a quarter of their cost. The League card then shows each spread as one line, for
  example "Bull call spread on NVDA, 140/160, Feb 19: most it can lose $5,000, most it can make $6,100."
- `orders` is reserved for limit, stop-loss and take-profit orders (tier 2) and is refused for now.
- A trailing stop also covers shorts: it buys a short back once its price rises that much above its low (or above
  where it sold, with `"stop_basis": "purchase"`).
- `python -m arena.recipe --json-file recipe.json` reads it back in plain words with every warning (interest, the
  drop that would trigger a margin call, "a short can lose more than you put in", "options can expire worthless")
  and backtests it under The League's rules, the same way as the bots.

## Privacy: nicknames only

The League shows on the public **The League** tab under nicknames (owner, Dec 21). Nothing ties a nickname to a person:
- The roster (nicknames and recipes) lives in `config/league_roster.json` in this public repo (owner decision,
  Dec 25: the League has been public since Dec 21, so a secret protected nothing, and pasting it by hand once missed
  a player). The format:
  `{"competitors": {"p01": {"name": "<nickname>", "goal": null, "params": {<recipe>}, "next": {...}}}}`.
  Nicknames and recipes only: never real names, initials, ages, schools, towns or anything that ties a nickname to
  a person, there or in a commit message.
- Ids are opaque (`p01`, `p02`, ...) and never reused (the roster check reads the file's history), so the trade
  ledgers on the `data` branch say "p03 bought AAPL", never who.
- **Adding a player or a monthly change is a commit to that file.** CI runs `arena.roster_check` on it (ids,
  nicknames, recipes, League rules, private words) and the private-words guard on the whole repo; a bad nickname or
  recipe can't reach the ticks. A monthly change goes in the player's `"next"` with `"effective"` set to a change day
  (`rules.change_days`), keeping `params` as it is until that day.
- `family-league` (Jan 4 to Apr 2) and `family-practice` (until Jan 3) are public seasons shown only on the League tab,
  with each player's portfolio in plain words. Real names, schools and towns are blocked by the private-words guard.
- Each player's profile, `reports/league_profiles.json` (owner, Dec 26): a one-line style, the intro message from the
  family chat (their own voice) and Claude's latest note, refreshed every Friday. It shows in the player's popup and
  on their League card. Keyed by id, nicknames only.
- The owner's private **The League** page on claude.ai keeps the readbacks, notes and standings. The roster of
  record is `config/league_roster.json`; there is nothing to paste any more (the old `FAMILY_LEAGUE` secret was
  deleted Dec 25 and nothing reads it).
- The **private-words guard** (`PRIVATE_WORDS` secret: real names, schools, towns) blocks any publish or
  commit that contains one of them. It covers the Saturday card too.

## Rules

- Nicknames only. No real names or initials, ages, schools, towns, teams or photos.
- Stocks, ETFs and crypto from `config/universe.json`. A stock that isn't listed yet can be added; its price history arrives with the next nightly run.
- **Full legal trading, tier 1 (owner decision, Dec 24):** borrowing (margin), shorts and buying calls and puts are
  allowed, with the same rules and the same simulated broker as the bots. Still pretend money: no real trades.
  - **Borrowing:** weights may add up to more than 100%, up to the Reg T limit: the broker lends up to half of what
    stocks and funds cost (less for leveraged funds, nothing for crypto or options), so at most about 200%
    (the broker keeps 2% spare, so 200% becomes 196%). Interest is 7.25% a year, charged daily. If the account's own
    money falls below 25% of what it owns (more for leveraged funds), the broker sells to cover the loan (a margin call).
    *Warning: losses grow as fast as gains, and a big drop forces sales at the worst time.*
  - **Shorts:** a negative weight sells borrowed shares, e.g. `{"TSLA": -0.2}`. Reg T: 150% to open (the sale money
    plus 50%). A margin call buys the shares back when the account's own money falls below 30% of the short's value
    (more for leveraged funds and cheap stocks, FINRA 4210). The short pays a 0.5% a year borrow fee and pays the
    lender every dividend. Stocks and funds only (no crypto). Each short at most 50% of the account, all shorts at most
    100%. Shorts and longs share one margin limit. *Warning: a price can rise without limit, so a short can lose more
    than you put in.*
  - **Calls and puts (bought only):** listed options on stocks and funds in the universe, priced like Moonshot's:
    real quotes only in the live game, a pricing model in backtests (see "Options: the fine print" below). Paid in
    cash, never with borrowed money: when the cash runs out, the broker sells a little of the player's stocks and
    funds to pay for new ones. All option bets together at most 60% of the account, counted when they are bought.
    *Warning: options can expire worthless.*
  - **Tier 2 (owner approved Dec 29, from Jan 4):** defined-risk vertical spreads (bull call, bear put, short put
    and bear call spreads, a risk reversal from a short put spread plus a call) and LEAPS on 75% margin: see
    "Recipe format". Not yet: naked short options, covered calls and cash-secured puts, straddles and strangles,
    limit and stop orders, prediction-market slices. Tier 3 (only if asked): day-trading buying power, portfolio
    margin, futures, crypto on margin.
- Taxes: closing a short is a short-term gain or loss; the wash-sale rule is not applied to shorts (a simplification).

### Options: the fine print (checked against the code, Dec 29)

For players who want the exact mechanics. Research note 22 (`research/22-p09-option-structures.md`) has the code
references.

- **The 60% limit is checked on the recipe, at the price you pay.** Each bought leg's `weight` is the share of the
  account spent on it when it is bought or rolled, and all the weights together must be 60% or less. Nothing trims
  an option later: a winner can grow past 60% of the account between rolls, and a loser is not topped up. For a
  spread, the weight is the spread's most it can lose (what it costs, net, for a bull call spread), not the price of
  the bought call on its own.
- **One bet per stock and kind.** A recipe can have one bought call and one bought put on each stock or fund. A
  spread uses that one slot: you can't hold a single call and a call spread on the same fund, but a call spread and
  a put spread on it is fine. A spread's sold leg must end on the same date (`months`) as its bought leg.
- **Live game: real quotes only.** An option trades only when it has a real two-sided quote (buy at the ask, sell
  at the bid) with a gap of no more than half its midpoint. It is valued at the midpoint. A held option with no
  quote keeps its last real quote for up to 2 trading days, then counts at what it would be worth if it expired
  right then (its intrinsic value), until a quote comes back. A spread trades only when both legs have a quote.
  Your strike and date are moved to the nearest listed contract (within 8% of the strike for a single option, 3%
  for each leg of a spread, and 10 days of the date).
- **Backtests use a model, not real quotes.** The price is Black-Scholes with a 4% interest rate, no dividends and
  a volatility of the fund's last 20 days of moves, at least 15%, times 1.10. Since Dec 29 buying pays 2% above that
  price and selling gets 2% below it (at least 2 cents a share each way), about what real quotes cost on busy
  funds. A spread pays it on both legs. Options far from today's price on quiet funds can cost more than that live.
- **Fees:** $0.65 commission plus $0.03 regulatory fee per contract, per leg, when it opens, when it closes, and when it is settled in the money at expiry (one that expires
  worthless pays none).
- **Fractional contracts.** The game buys exactly the dollar amount asked, so it may hold, say, 37.4 contracts. Fees
  are charged on the fraction too.
- **No early exercise or assignment.** Options are held until they are sold, rolled or expire. At expiry each one is
  settled in cash at its intrinsic value: in the live game from the market open on expiry day, in backtests at that
  day's opening price. No shares change hands.
- **The final score counts open options at their value.** The after-tax score values everything at its current
  price (options at their midpoint) and takes off the tax as if all of it were sold that day (all short-term).
  It does not take off the bid/ask gap or the fees a real sale would pay.
- **What the readback shows:** strikes as "x% above today's price", the money at risk and, for spreads, that the
  loss has a limit. Once a spread is held, the League card shows its most it can lose and most it can make in
  dollars. The game does not show option Greeks (delta and so on), break-even prices, or the most a single call
  or put can lose and make in dollars. Adding delta, break-even and the dollar limits to the readback is possible
  (the engine already has the pricing and delta math), about half a day of work with tests, if the owner wants it.
- **Monthly changes (owner, Dec 20):** a player may send a new portfolio any time; it takes effect on the first trading
  day of the next month (Feb 1, Mar 1). Claude stores it in the roster as `"next": {"effective": "YYYY-MM-DD", "params": {...}}`;
  the engine switches on that date and makes one full rebalance. Claude never changes a family portfolio on its own.
- Any number of players, until entries close.
- **Entries close Jan 2, and it is enforced (owner, Dec 23):** the first trading update after Jan 2 records which
  player ids are in and a fingerprint (a hash) of each one's recipe, on the data branch, never a nickname. After that,
  a new id sits out (no account, no trades), and a player whose recipe changed outside the monthly change window sits
  out too (keeps its account, does not trade) until the recipe is put back. A monthly change is done the normal way:
  the new recipe goes in `"next"` with `"effective"` set to one of the season's change days (`rules.change_days`:
  2027-02-01, 2027-03-01); it can be added any time up to that day. A recipe staged before entries close for the
  League's first day (2027-01-04) is the player's opening recipe and is fine too. Players already in are never affected.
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
