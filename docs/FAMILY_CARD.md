# Family card: iPhone Shortcut setup

Every Saturday morning the arena makes a new card and puts it here:

**https://ai-trading-arena.github.io/ai-trading-arena/data/family/latest.png**

(The caption text is at `.../data/family/latest.txt`.) This Shortcut grabs it at 10 AM and opens a message to the
family group with the card attached. You tap Send. Apple doesn't let any app post to an iMessage group by itself,
so that one tap stays yours.

## One-time setup (5 minutes, on your iPhone)

1. Open the **Shortcuts** app. Tap **Automation** at the bottom, then **+** (or **New Automation**).
2. Choose **Time of Day**. Set **10:00 AM**, choose **Weekly**, select only **Saturday**.
   Choose **Run After Confirmation** (it asks before running), then tap **Next**.
3. Tap **New Blank Automation**, then **Add Action**.
4. Search for **Get Contents of URL** and add it. Tap the URL field and paste the card address above.
5. Tap the search bar, find **Send Message** and add it. Tap **Recipients** and pick your family group chat.
   The message field fills with "Contents of URL" automatically: that's the card.
6. Tap **Done**.

On Saturday at 10 AM you get a notification. Tap it, check the card, and tap **Send**.

Halfway through a season (Feb 20 for Season 1) that week's card is a "Halfway there" recap instead: standings, the biggest mover, distance to each goal, the award race and The League top 3.

## Try it now

Open the card address above in Safari to see this week's card. In the Shortcut, tap the play button to run it once.

## Monthly work card

On the first Saturday of each month the same workflow also makes a month-in-review card for sharing at work:
the bots only (never The League or anything family), how many beat the S&P 500 after costs, one example of what
Claude changed, and how the arena works. It is published at `.../data/work/latest.png` with a caption in
`.../data/work/latest.txt`, and runs through the same private-words check as the family card.
