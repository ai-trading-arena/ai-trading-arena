/* Tabs and shareable links (#bots, #league, #moonshot ...), keyboard support for the tab bar. */
import { state } from "./ui.js";
import { renderBots, renderOdds } from "./bots.js";
import { renderFamily } from "./league.js";
import { renderLearn } from "./learn.js";
import { renderPractice } from "./practice.js";
import { renderPreview } from "./preview.js";
// Shareable links (new, Dec 21): #bots, #league, #learn, #about, or a bot's id (#moonshot) open that
// view directly, so a link in the family chat lands in the right place.
export const HASH_OF = { board: "", family: "league" }, TAB_OF = { league: "family", bots: "bots", learn: "learn", about: "about", practice: "practice", preview: "preview" };   // #practice: the practice wrap-up, opened from About; #preview: the Season 1 preview
export function setHash(name) {
  const h = name in HASH_OF ? HASH_OF[name] : name;
  if (("#" + h) === location.hash || (!h && !location.hash)) return;
  try { history.replaceState(null, "", h ? "#" + h : location.pathname + location.search); } catch (e) {}
}
export function route() {
  let h = decodeURIComponent(location.hash.slice(1));
  if (!h) return;
  if (h === "predictions") h = "crystal";   // the Predictions tab moved into Crystal Ball's page (Dec 22): old links still work
  // The S&P 500 has a page too (#sp500), so the benchmark is a valid link (UX review P2-8).
  const bot = state.season && state.season.competitors.find(c => c.id === h);
  state.routing = true;
  if (bot) { state.botPick = bot.id; showTab("bots"); }
  else if (TAB_OF[h]) showTab(TAB_OF[h]);
  state.routing = false;
  if (bot) {
    setHash(bot.id);
    // Phones: bring the chosen bot's pill into view in the sideways pill row.
    const pill = document.querySelector('#bot-pick [aria-selected="true"]');
    if (pill && pill.parentElement) { const row = pill.parentElement; row.scrollLeft = pill.offsetLeft - row.offsetLeft - (row.clientWidth - pill.offsetWidth) / 2; }
  }
}
export function showTab(name) {
  document.querySelectorAll(".tabs button").forEach(b => { b.setAttribute("aria-selected", b.dataset.tab === name); b.tabIndex = b.dataset.tab === name ? 0 : -1; });
  document.querySelectorAll(".tab").forEach(t => (t.hidden = t.id !== "tab-" + name));
  document.body.dataset.tab = name;   // the Leaderboard hides the "Today" line while Claude's take shows it (style.css)
  const btn = document.querySelector(`.tabs button[data-tab="${name}"]`);
  if (btn) btn.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
  if (!state.routing) setHash(name === "bots" ? state.botPick || "bots" : name);
  if (name === "bots") { renderBots(); renderOdds(); }
  if (name === "learn") renderLearn();
  if (name === "family") renderFamily();
  if (name === "practice") { renderPractice(); scrollTo(0, 0); }
  if (name === "preview") { renderPreview(); scrollTo(0, 0); }
}

// Keyboard and screen readers: real tabs (arrow keys move between them) and labelled panels.
export function tabsA11y() {
  const btns = [...document.querySelectorAll(".tabs button")];
  btns.forEach((b, i) => {
    b.id = "tabbtn-" + b.dataset.tab;
    b.setAttribute("aria-controls", "tab-" + b.dataset.tab);
    b.tabIndex = b.getAttribute("aria-selected") === "true" ? 0 : -1;
    const panel = document.getElementById("tab-" + b.dataset.tab);
    if (panel) { panel.setAttribute("role", "tabpanel"); panel.setAttribute("aria-labelledby", b.id); }
    b.addEventListener("keydown", e => {
      const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (k) { e.preventDefault(); const n = btns[(i + k + btns.length) % btns.length]; n.focus(); showTab(n.dataset.tab); }
      if (e.key === "Home" || e.key === "End") { e.preventDefault(); const n = e.key === "Home" ? btns[0] : btns[btns.length - 1]; n.focus(); showTab(n.dataset.tab); }
    });
  });
}

// Phone: fade the edges of the tab bar and show arrows when more tabs are off screen.
export function tabHints() {
  const nav = document.querySelector(".tabs"), wrap = document.querySelector(".tabs-wrap");
  if (!nav || !wrap) return;
  const upd = () => {
    wrap.classList.toggle("can-left", nav.scrollLeft > 4);
    wrap.classList.toggle("can-right", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4);
  };
  nav.addEventListener("scroll", upd, { passive: true });
  window.addEventListener("resize", upd);
  wrap.querySelectorAll(".tab-arrow").forEach(a => a.onclick = () => nav.scrollBy({ left: (a.dataset.dir === "left" ? -1 : 1) * nav.clientWidth * 0.7, behavior: "smooth" }));
  upd();
}

