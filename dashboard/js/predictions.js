/* Crystal Ball's open-bet cards and the prediction-market lesson, shown on its bot page (the Predictions tab was folded in, Dec 22). */
import { el, state, usd } from "./ui.js";
// ---------------------------------------------------------------- predictions board
// How Crystal Ball bets, from its real settings (arena/site.py copies them from config/prediction_markets.json),
// so this text can't fall behind a strategy change.
const hr = h => `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`;
function howItBets() {
  const st = ((state.summary.bots || {}).crystal || {}).settings || {}, goal = usd(((state.summary.bots || {}).crystal || {}).charter?.goal || 200000);
  if (!st.max_positions) return `Crystal Ball buys the cheaper side of near coin flips, staking just enough that winning moves it toward ${goal}.`;
  return `From ${hr(st.scan_hours[0])} to ${hr(st.scan_hours[1])} ET Crystal Ball looks for near coin flips (crowd odds between ${Math.round(st.odds_band[0] * 100)}% and ${Math.round(st.odds_band[1] * 100)}%) that end within ${st.max_days_to_close} days. ` +
    `It buys the cheaper side and keeps up to ${st.max_positions} bets open, staking just enough that if they all win it reaches ${goal} after tax.` +
    (st.max_share_per_event ? ` It makes one bet per game, never more than ${Math.round(st.max_share_per_event * 100)}% of its account on one.` : "") +
    (st.stop_at_goal ? " Once it gets there, it stops placing new bets and lets the open ones finish." :
      " Once it gets there, it keeps the goal safe and bets only the extra.");
}
export const betLesson = () => el("div", { class: "panel prose" }, el("h3", {}, "How to read a prediction market"),
    el("p", {}, "Each question has a Yes and a No. A contract pays $1 if its side happens and $0 if not, so its price is the crowd's guess at the odds: 62¢ means the crowd thinks 62%."),
    el("p", {}, howItBets()),
    el("p", { class: "muted small" }, "Every topic is open, but Crystal Ball never bets on violence, crime or death."));

// How much of its money rides on this bet's game (P-20261223-2): the stake of every open bet on the game over the
// account's value at the latest update (arena/insights.py game_shares).
const where = g => g.is_game === false ? "question" : "game";
const riding = g => { const n = Math.round((g.game_share || 0) * 100), w = Math.min(100, Math.max(n, 1));
  return g.game_share == null ? null : el("div", { class: "gshare small" },
    el("div", { class: "gbar", role: "img", "aria-label": `${n}% of its money` }, el("span", { style: `width:${w}%` })),
    el("span", {}, `${n}% of its money is on this ${where(g)}` + (g.game_bets > 1 ? ` (${g.game_bets} bets together)` : ""))); };
export const betCard = q => { const p = Math.round((q.price || 0) * 100), close = q.close_time ? new Date(q.close_time) : null;
    const hrs = close ? Math.max(0, (close - new Date()) / 36e5) : null;
    return el("div", { class: "pcard" }, el("p", { class: "pq" }, q.question || q.sym),
      el("div", { class: "pbar" }, el("span", { class: "yes", style: `width:${q.side === "yes" ? p : 100 - p}%` }, "Yes " + (q.side === "yes" ? p : 100 - p) + "%"), el("span", { class: "no" }, "No " + (q.side === "yes" ? 100 - p : p) + "%")),
      riding(q),
      el("div", { class: "pmeta small" }, el("span", {}, `Crystal Ball holds ${q.side === "yes" ? "Yes" : "No"}: ${q.qty.toLocaleString()} contracts`), el("span", {}, `Worth ${usd(q.value)} · pays ${usd(q.qty)} if right`),
        hrs != null ? el("span", { class: "muted" }, hrs < 24 ? `closes in ${Math.round(hrs)} h` : (d => `closes in ${d} day${d === 1 ? "" : "s"}`)(Math.round(hrs / 24))) : null)); };
