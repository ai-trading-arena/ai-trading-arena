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

## Try it now

Open the card address above in Safari to see this week's card. In the Shortcut, tap the play button to run it once.
