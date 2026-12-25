/* Season 1 preview (P-20261225-2): one screen with each bot's goal, how often it got there in past markets, what a
   typical and a bad season looked like, and one sentence on its personality. Opened from the Leaderboard until
   Season 1 starts, then from the About tab (#preview). Reads data/preview.json, which arena/site.py builds from
   the nightly backtest, so the words stay current. */
import { el, fmtDate, getJSON, state } from "./ui.js";

export async function renderPreview() {
  const box = document.getElementById("preview-body");
  if (!box) return;
  if (!state.preview) {
    try { state.preview = await getJSON("data/preview.json"); }
    catch (e) { box.replaceChildren(el("p", { class: "empty" }, "The Season 1 preview isn't ready yet. It fills in after the nightly backtest.")); return; }
  }
  const v = state.preview, out = [];
  out.push(el("p", {}, `What ${v.stretches ? v.stretches + " past 3-month stretches" : "past markets"} say about each bot, each starting with $100,000 of pretend money`
    + (v.data_end ? `, using prices up to ${fmtDate(v.data_end)}` : "") + ". Values are after tax."));
  out.push(el("p", { class: "pv-note" }, v.note));
  out.push(el("div", { class: "pv-list" }, (v.bots || []).map(b => el("article", { class: "pv-bot" + (b.benchmark ? " pv-bench" : "") },
    el("h3", {}, `${b.avatar || ""} ${b.name}`.trim(), b.tagline ? el("small", {}, " " + b.tagline) : null),
    el("p", { class: "pv-goal" }, b.goal_text),
    el("p", {}, el("b", {}, "Chance: "), b.chance_text),
    b.typical_text ? el("p", {}, b.typical_text, " ", b.bad_text) : null,
    b.note ? el("p", { class: "small muted" }, b.note) : null,
    b.personality ? el("p", { class: "muted" }, b.personality) : null))));
  box.replaceChildren(...out);
}

// The Leaderboard's link, shown until Season 1's opening bell by the visitor's clock.
export function previewLink() {
  const s = (state.summary.seasons || []).find(x => x.mode === "official"), box = document.getElementById("preview-cta");
  if (!box || !s || Date.now() >= new Date(s.start)) return;
  box.hidden = false;
  box.replaceChildren(el("b", {}, "Season 1 starts " + fmtDate(s.start) + ". "), "Who is likely to reach their goal? ",
    el("a", { href: "#preview" }, "See the Season 1 preview"));
}
