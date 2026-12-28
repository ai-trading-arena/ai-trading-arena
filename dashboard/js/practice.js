/* Practice wrap-up (P-20261223-1): one screen with the practice run's standings, the bugs it caught and what changed
   for each bot. Opened from the About tab (#practice); reads data/practice_wrapup.json, which arena/site.py freezes
   once practice has its final results, so it stays the same after Season 1 starts. */
import { el, fmtDate, getJSON, pct, state, usd } from "./ui.js";

const L = "text-align:left";
function standings(s) {
  const bench = s.standings.find(r => r.benchmark);
  const rows = s.standings.map((r, i) => el("tr", {},
    el("td", {}, String(i + 1)),
    el("td", { style: L }, r.name.replace(" (buy & hold)", "")),
    // Change sits under the value (UX review Dec 28): four columns fit a phone without scrolling sideways.
    el("td", {}, usd(r.after_tax), el("div", { class: "muted small" }, pct(r.return_pct))),
    el("td", {}, r.benchmark ? "yardstick" : !bench ? "" : Math.abs(r.after_tax - bench.after_tax) < 0.5 ? "even"
      : (r.after_tax > bench.after_tax ? "+" : "-") + usd(Math.abs(r.after_tax - bench.after_tax)))));
  return el("div", { class: "scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, ...["#", s.kind === "league" ? "Player" : "Bot", "After tax", "vs S&P 500"].map((h, i) => el("th", i === 1 ? { style: L } : {}, h)))),
    el("tbody", {}, rows)));
}

export async function renderPractice() {
  const box = document.getElementById("practice-body");
  if (!box) return;
  if (!state.practice) {
    try { state.practice = await getJSON("data/practice_wrapup.json"); }
    catch (e) {
      box.replaceChildren(el("p", { class: "empty" }, "The practice wrap-up isn't ready yet. It fills in during the practice run and is final after Jan 3."));
      return;
    }
  }
  const w = state.practice, out = [];
  const seasons = (w.seasons || []).filter(s => (s.standings || []).length);
  out.push(el("p", {}, w.frozen ? "Final practice results, from the official closing prices." :
    `Practice so far, updated ${w.as_of ? fmtDate(w.as_of) : "recently"}. The final results land after the practice run ends on Jan 3.`));
  if (w.intro) out.push(el("p", {}, w.intro));
  for (const s of seasons) {
    out.push(el("h3", {}, s.kind === "league" ? "The League practice" : "The bots"), standings(s));
    if (s.kind === "league" && w.league_note) out.push(el("p", { class: "small" }, w.league_note));
  }
  if (!seasons.length) out.push(el("p", { class: "empty" }, "No practice standings yet."));
  if ((w.bugs || []).length) out.push(el("h3", {}, "Bugs practice caught"),
    el("ul", {}, w.bugs.map(b => el("li", {}, el("b", {}, b.what), b.fix ? " " + b.fix : ""))));
  if ((w.bots || []).length) out.push(el("h3", {}, "What changed for each bot"),
    el("ul", {}, w.bots.map(b => el("li", {}, el("strong", {}, b.name + ":"), " " + b.line))));
  box.replaceChildren(...out);
}
