/* AI Trading Arena dashboard. Vanilla JS, no dependencies, loaded as ES modules (no bundler).
   Data: data/summary.json (small, loads first), data/<season>/<id>.json, data/bot_changes.json and
   data/backtest.json (lazy). All data text is set via textContent.
   This entry module boots the page; each tab lives in js/<tab>.js and shared helpers in js/ui.js.
   Side effects (listeners, boot) stay here so the modules can import each other safely. */
import { el, getJSON, state, visibleRaces } from "./js/ui.js";
import { drawCurve } from "./js/charts.js";
import { route, showTab, tabHints, tabsA11y } from "./js/router.js";
import { renderHeadline, renderHealth, renderIntro, renderLiveLight, renderMarketDay, renderReport, selectSeason } from "./js/leaderboard.js";
import { renderRivals } from "./js/rivals.js";
import { renderAboutBots, renderGlossary } from "./js/learn.js";
import { renderStatus } from "./js/status.js";
import { previewLink } from "./js/preview.js";
// ---------------------------------------------------------------- boot
async function boot() {
  try {
    state.summary = await getJSON("data/summary.json");
    // League profiles are sent once (site.share_profiles); put each back on its player in every season.
    const lp = state.summary.league_profiles || {};
    for (const s of state.summary.seasons || []) for (const c of s.competitors || []) if (!c.profile && lp[c.id]) c.profile = lp[c.id];
  } catch (e) {
    document.getElementById("cards").replaceChildren(el("p", { class: "empty" }, "No data yet. The first trading tick will create it."));
    return;
  }
  // The League's seasons (and its practice run) live on The League tab, not here.
  const seasons = visibleRaces(state.summary.seasons.filter(s => s.mode !== "family" && !s.id.startsWith("family")));
  state.races = seasons;
  // Open on what's happening now, judged by the visitor's clock (the data may be hours old):
  // the race under way, else the next one to start, else the most recent results.
  const now = Date.now(), t = x => new Date(x).getTime();
  const pick = seasons.filter(s => t(s.start) <= now && now <= t(s.end)).sort((a, b) => (b.mode === "official") - (a.mode === "official"))[0]
    || seasons.filter(s => t(s.start) > now).sort((a, b) => t(a.start) - t(b.start))[0]
    || [...seasons].sort((a, b) => t(b.end) - t(a.end))[0];
  document.querySelectorAll("[data-basis]").forEach(b => b.onclick = () => {
    state.basis = b.dataset.basis;
    document.querySelectorAll("[data-basis]").forEach(x => x.setAttribute("aria-pressed", x === b));
    drawCurve();
  });
  document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
  renderHealth();
  renderLiveLight();
  renderReport();
  renderHeadline();
  renderGlossary();
  renderAboutBots();
  renderStatus();   // not awaited: the status file never holds up the page
  tabHints();
  tabsA11y();
  renderIntro();
  previewLink();   // the Season 1 preview, until the opening bell
  renderMarketDay();
  if ((state.summary.rivals || []).length) renderRivals();   // it shows its panel once two teams can be compared
  document.addEventListener("click", e => { if (!e.target.closest(".term")) document.getElementById("gloss").hidden = true; });
  await selectSeason(pick.id);
  route();
  addEventListener("hashchange", route);
}

window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(drawCurve, 150); });
boot();
