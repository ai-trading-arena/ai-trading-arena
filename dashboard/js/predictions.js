/* The Predictions tab (Crystal Ball's prediction-market board). */
import { el, getJSON, state, usd } from "./ui.js";
import { oddsBar } from "./leaderboard.js";
// ---------------------------------------------------------------- predictions board
// How Crystal Ball bets, from its real settings (arena/site.py copies them from config/prediction_markets.json),
// so this text can't fall behind a strategy change.
const hr = h => `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`;
function howItBets() {
  const st = ((state.summary.bots || {}).crystal || {}).settings || {}, goal = usd(((state.summary.bots || {}).crystal || {}).charter?.goal || 500000);
  if (!st.max_positions) return `Crystal Ball buys the cheaper side of near coin flips, staking just enough that winning moves it toward ${goal}.`;
  return `From ${hr(st.scan_hours[0])} to ${hr(st.scan_hours[1])} ET Crystal Ball looks for near coin flips (crowd odds between ${Math.round(st.odds_band[0] * 100)}% and ${Math.round(st.odds_band[1] * 100)}%) that end within ${st.max_days_to_close} days. ` +
    `It buys the cheaper side and keeps up to ${st.max_positions} bets open, staking just enough that if they all win it reaches ${goal} after tax.` +
    (st.max_share_per_event ? ` It makes one bet per game, never more than ${Math.round(st.max_share_per_event * 100)}% of its account on one.` : "") +
    " Once it gets there, it keeps the goal safe and bets only the extra.";
}
export async function renderPredictions() {
  const box = document.getElementById("predictions");
  const s = ["official", "rehearsal"].includes(state.season.mode) ? state.season : state.summary.seasons.find(x => x.mode === "official");
  const c = s.competitors.find(x => x.strategy === "crystal");
  const lesson = el("div", { class: "panel prose" }, el("h3", {}, "How to read a prediction market"),
    el("p", {}, "Each question has a Yes and a No. A contract pays $1 if its side happens and $0 if not, so its price is the crowd's guess at the odds: 62¢ means the crowd thinks 62%."),
    el("p", {}, howItBets()),
    el("p", { class: "muted small" }, "Every topic is open, but Crystal Ball never bets on violence, crime or death."));
  if (!c) { box.replaceChildren(lesson); return; }
  const key_ = s.id + "/" + c.id;
  if (c.started && !state.details[key_]) { try { state.details[key_] = await getJSON(`data/${c.detail || key_ + ".json"}`); } catch { state.details[key_] = { trades: [] }; } }
  const pos = (c.positions || []);
  const card = q => { const p = Math.round((q.price || 0) * 100), close = q.close_time ? new Date(q.close_time) : null;
    const hrs = close ? Math.max(0, (close - new Date()) / 36e5) : null;
    return el("div", { class: "pcard" }, el("p", { class: "pq" }, q.question || q.sym),
      el("div", { class: "pbar" }, el("span", { class: "yes", style: `width:${q.side === "yes" ? p : 100 - p}%` }, "Yes " + (q.side === "yes" ? p : 100 - p) + "%"), el("span", { class: "no" }, "No " + (q.side === "yes" ? 100 - p : p) + "%")),
      el("div", { class: "pmeta small" }, el("span", {}, `Crystal Ball holds ${q.side === "yes" ? "Yes" : "No"}: ${q.qty.toLocaleString()} contracts`), el("span", {}, `Worth ${usd(q.value)} · pays ${usd(q.qty)} if right`),
        hrs != null ? el("span", { class: "muted" }, hrs < 24 ? `closes in ${Math.round(hrs)} h` : `closes in ${Math.round(hrs / 24)} days`) : null)); };
  const allTrades = (state.details[key_] || {}).trades || [];
  const allSettled = allTrades.filter(t => t.side === "settle"), settled = allSettled.slice(0, 12);
  // Track record (new, Dec 21): the price paid is the crowd's odds, so compare them with how often it really won.
  const paid = {};
  for (const t of allTrades) if (t.side === "buy") (paid[t.sym] = paid[t.sym] || []).push(t.price);
  const odds = allSettled.map(t => paid[t.sym] ? paid[t.sym].reduce((a, b) => a + b, 0) / paid[t.sym].length : null).filter(x => x != null);
  const wins = allSettled.filter(t => t.price > 0).length, net = allSettled.reduce((a, t) => a + (t.gain || 0), 0);
  const record = allSettled.length ? el("div", { class: "panel" }, el("h3", {}, "Track record"),
    el("div", { class: "bot-stats" }, el("div", {}, el("small", {}, "Bets settled"), el("b", {}, allSettled.length)),
      el("div", {}, el("small", {}, "Won"), el("b", {}, `${Math.round(wins / allSettled.length * 100)}%`)),
      el("div", {}, el("small", {}, "Net from settled bets"), el("b", { class: net >= 0 ? "up" : "down" }, usd(net)))),
    odds.length ? el("p", {}, `The crowd's average price on these bets was ${Math.round(odds.reduce((a, b) => a + b, 0) / odds.length * 100)}¢, so it expected Crystal Ball to win about that often. It actually won ${Math.round(wins / allSettled.length * 100)}% of ${allSettled.length}. `,
      allSettled.length < 20 ? "Too few bets to tell luck from skill yet." : wins / allSettled.length > odds.reduce((a, b) => a + b, 0) / odds.length + 0.05 ? "Better than the crowd expected, so far." : "About what the crowd expected: prediction markets are hard to beat.") : null) : null;
  box.replaceChildren(...[
    el("div", { class: "panel" }, el("h2", {}, "🔮 Crystal Ball's predictions"), el("div", { class: "bot-stats" },
      el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))), el("div", {}, el("small", {}, "Open bets"), el("b", {}, pos.length)),
      el("div", {}, el("small", {}, "Won / lost"), el("b", {}, `${wins} / ${allSettled.length - wins}`))), oddsBar(c)),
    pos.length ? el("div", { class: "pgrid" }, pos.map(card)) : el("div", { class: "panel" }, el("p", { class: "muted" }, c.started ? "No open bets right now." : "First bets after 10 AM ET on the first trading day.")),
    record,
    settled.length ? el("div", { class: "panel" }, el("h3", {}, "Recently settled"), el("ul", { class: "why" }, settled.map(t => el("li", {}, el("b", {}, t.price > 0 ? "✅ Won: " : "❌ Lost: "), t.sym, " ", el("span", { class: t.gain >= 0 ? "up" : "down" }, usd(t.gain)))))) : null,
    lesson].filter(Boolean));
}

