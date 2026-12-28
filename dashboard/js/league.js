/* The League tab (nicknames only). */
import { color, el, fmtDate, getJSON, nyDate, optName, pct, pctFine, raceSwitch, recipeWords, state, symInfo, term, usd, visibleRaces, vsSpFair } from "./ui.js";
import { compareChart, renderRace, sparkline } from "./charts.js";
import { awardRacePanel, weeksPanel } from "./leaderboard.js";
// A League player's card, built from their own intro (L0, owner Dec 28: "use the info to jazz up the entries"):
// their emblem and tagline, their holdings under their own names with how each has done since it was bought, their
// rule by its own name, and their sign-off, in the player's own color. The full intro is one tap away (the popup).
const sinceBought = p => p.cost ? p.unrealized / Math.abs(p.cost) : null;
function playerCard(c, i, live, bench, players) {
  const pr = c.profile || {}, labels = pr.labels || {};
  const ids = players.map(x => x.id).sort(), slot = (ids.indexOf(c.id) % 7) + 1;
  const name = sym => labels[sym] || optName(sym) || (symInfo(sym) || [sym])[0];
  const all = (c.positions || []).slice().sort((a, b) => Math.abs(b.value) - Math.abs(a.value)), held = all.slice(0, 8);
  const gap = bench && bench.started && c.started ? vsSp(c, bench) : null;
  return el("article", { class: "fam-card", id: "fam-" + c.id, tabindex: "-1", style: `--acc:${color(slot)}` },
    el("div", { class: "fam-top" }, el("span", { class: "rank" }, c.started ? `#${i + 1}` : ""),
      pr.emblem ? el("span", { class: "fam-emblem", "aria-hidden": "true" }, pr.emblem) : null,
      el("div", { class: "fam-id" }, el("h3", {}, c.name),
        pr.tagline ? el("p", { class: "fam-tag" }, pr.tagline) : pr.style ? el("p", { class: "fam-tag" }, pr.style) : null)),
    el("div", { class: "fam-score" }, el("div", { class: "value" }, usd(c.after_tax)),
      c.started ? el("div", { class: "chg " + (Math.abs(c.return_pct || 0) < 0.00005 ? "flat" : c.return_pct > 0 ? "up" : "down") }, `${pctFine(c.return_pct || 0)} `, term("after tax"),
        gap !== null ? el("span", { class: "muted" }, ` · ${Math.abs(gap) < 0.5 ? "about even with" : gap > 0 ? "beating" : "behind"} the S&P 500`) : null)
        : el("div", { class: "chg flat" }, live.status === "upcoming" ? "Starts with everyone on opening day" : "Joins at the next update (within 15 minutes on a market day)")),
    pr.latest ? el("p", { class: "fam-latest" }, el("b", {}, "This week: "), pr.latest.text) : null,
    held.length ? el("ul", { class: "fam-holdings", "aria-label": "What it owns now" }, held.map(p => {
      const g = sinceBought(p);
      return el("li", {}, el("span", { class: "h-name" }, name(p.sym), p.short ? el("span", { class: "muted" }, " (short)") : null),
        el("span", { class: "h-w" }, `${Math.round(Math.abs(p.weight) * 100)}%`),
        el("span", { class: "h-g " + (g == null || Math.abs(g) < 0.0005 ? "flat" : g > 0 ? "up" : "down"), title: "since it was bought" }, g == null ? "" : Math.abs(g) < 0.0005 ? "0.0%" : `${g > 0 ? "+" : ""}${(g * 100).toFixed(1)}%`));
    })) : c.recipe ? el("p", { class: "small" }, recipeWords(c.recipe)) : null,
    all.length > held.length ? el("p", { class: "muted small" }, `+${all.length - held.length} more`) : null,
    pr.rule ? el("p", { class: "fam-rule" }, el("b", {}, (pr.rule.name || "Rule") + ": "), pr.rule.text) : null,
    c.borrowed > 1 ? el("p", { class: "muted small" }, `Borrowing ${usd(c.borrowed)} on margin.`, c.margin_calls ? ` ${c.margin_calls} margin call${c.margin_calls === 1 ? "" : "s"} so far.` : "") : null,
    el("details", { class: "ideas" }, el("summary", {}, "💡 Ideas for the next rebalance"),
      c.ideas && (c.ideas.ideas || []).length ? [el("ul", {}, c.ideas.ideas.map(x => el("li", {}, x))),
        el("p", { class: "muted small" }, `Claude's ideas, ${fmtDate(c.ideas.updated + "T12:00:00")}. Suggestions only: nothing changes unless you send a change.`)]
        : el("p", { class: "muted small" }, "Claude writes 2 or 3 ideas in the last week of each month, before the change window on the 1st. Suggestions only: your portfolio changes only if you send a change.")),
    sparkline(c),
    pr.signoff ? el("p", { class: "fam-signoff" }, pr.signoff) : null);
}

// Head-to-head (new, Dec 22): any two players, or a player and the S&P 500, as % change on one chart.
// Curves come from the per-player detail files renderFamily already loaded for the race replay.
export function leagueCompare(season) {
  const short = c => ({ ...c, name: c.benchmark ? "S&P 500" : c.name });
  const pool = season.competitors.filter(c => c.started && (state.details[season.id + "/" + c.id] || {}).curve?.length > 1).map(short);
  if (pool.length < 2 || !pool.some(c => !c.benchmark)) return null;
  const players = pool.filter(c => !c.benchmark).sort((a, b) => b.after_tax - a.after_tax);
  const bench = pool.find(c => c.benchmark);
  let a = players[0].id, b = bench ? bench.id : players[1].id;
  const out = el("div", { class: "cmp-out", "aria-live": "polite" });
  const draw = () => {
    const ca = pool.find(c => c.id === a), cb = pool.find(c => c.id === b);
    out.replaceChildren(a === b ? el("p", { class: "muted small" }, "Pick two different names to compare.")
      : compareChart([[ca, state.details[season.id + "/" + a].curve], [cb, state.details[season.id + "/" + b].curve]], season.starting_cash));
  };
  const pick = (id, label, val, set) => [el("label", { for: id, class: "small" }, label),
    el("select", { id, onchange: e => { set(e.target.value); draw(); } },
      [...players, ...(bench ? [bench] : [])].map(c => el("option", { value: c.id, selected: c.id === val }, c.name)))];
  draw();
  return el("section", { class: "panel" }, el("h2", {}, "⚔️ Head-to-head"),
    el("p", { class: "muted small" }, "Pick two players, or a player and the S&P 500, to see both on one chart as % change since the start, after tax."),
    el("div", { class: "cmp lg-cmp" }, ...pick("lg-cmp-a", "Compare ", a, v => { a = v; }), ...pick("lg-cmp-b", " with ", b, v => { b = v; })),
    out);
}
// ---------------------------------------------------------------- family league (public, nicknames only)
// "Entries close" reminder (backlog, Dec 21): shown on The League tab until the official League's deadline passes.
export function entriesBanner() {
  const lg = state.summary.seasons.find(s => s.entries_close && s.mode === "family");
  if (!lg) return null;
  const close = new Date(lg.entries_close + "T23:59:59-05:00"), now = Date.now();
  if (now > close.getTime() || now > new Date(lg.start).getTime()) return null;
  const days = Math.ceil((close.getTime() - now) / 864e5);
  const when = close.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: "America/New_York" });
  return el("section", { class: "panel entries", role: "note" },
    el("b", {}, days <= 1 ? "Last day to join The League!" : `${days} days left to join The League.`),
    el("span", {}, ` Entries close ${when}, and no new players can join after that. Describe a portfolio in your own words and text it to the League organizer, to start with everyone on ${nyDate(lg.start)}.`));
}
// A player's gap to the S&P 500 since the player's own first day (sp_base from the site build, Dec 25): a player who
// joined later is not blamed for what the S&P 500 made before they joined.
const vsSp = vsSpFair;
// Honest hero line: "leads" only when the leader is beating the S&P 500; otherwise say nobody is yet.
function leadLine(lead, bench) {
  if (!bench || !bench.started || vsSp(lead, bench) > 0) return [el("b", {}, lead.name), ` leads at ${pct(lead.return_pct)} after tax`];
  const gap = -vsSp(lead, bench);
  return ["Nobody is beating the S&P 500 yet. Closest: ", el("b", {}, lead.name), gap < 0.5 ? ", about even with it." : `, ${usd(gap)} behind.`];
}
export async function renderFamily() {
  const box = document.getElementById("family");
  const fams = visibleRaces(state.summary.seasons.filter(s => s.mode === "family" || (s.mode === "rehearsal" && s.id.startsWith("family"))));
  const nowF = Date.now(), tF = x => new Date(x).getTime();
  const live = fams.find(s => s.id === state.familySeason) || fams.find(s => tF(s.start) <= nowF && nowF <= tF(s.end))
    || fams.filter(s => tF(s.start) > nowF).sort((a, b) => tF(a.start) - tF(b.start))[0] || fams[0];
  if (!live) { box.replaceChildren(el("p", { class: "muted" }, "The League appears here once it has players.")); return; }
  const players = live.competitors.filter(c => !c.benchmark);
  const bench = live.competitors.find(c => c.benchmark);
  // The AI bots' race that matches this one: the practice run while League practice runs, else Season 1 (UX review P2-13).
  const off = state.summary.seasons.find(s => s.mode === (live.mode === "rehearsal" ? "rehearsal" : "official") && !s.id.startsWith("family"));
  const bestBot = off ? off.competitors.filter(c => c.started && !c.benchmark).sort((a, b) => b.after_tax - a.after_tax)[0] : null;
  for (const c of live.competitors.filter(c => c.started)) {   // the S&P 500 too, for the race replay's gray tick
    const k = live.id + "/" + c.id;
    if (!state.details[k]) { try { state.details[k] = await getJSON(`data/${c.detail || k + ".json"}`); } catch { state.details[k] = { curve: [], trades: [] }; } }
  }
  // Rank only players who have traded; anyone still waiting for their first trade goes last, unnumbered.
  const ranked = [...players.filter(c => c.started).sort((a, b) => b.after_tax - a.after_tax), ...players.filter(c => !c.started)];
  const lead = ranked.find(c => c.started);
  const raceBox = el("section", { class: "panel race" });
  const pick = el("div", { class: "fam-pick" }, raceSwitch(fams, live, id => { state.familySeason = id; renderFamily(); }));
  box.replaceChildren(pick, ...[entriesBanner()].filter(Boolean),
    el("section", { class: "hero" }, el("div", { class: "hero-main" }, el("small", {}, live.mode === "rehearsal" ? "League practice" : "The League"),
        el("div", { class: "hero-num" }, lead ? usd(lead.after_tax) : `${players.length} player${players.length === 1 ? "" : "s"}`),
        el("p", {}, lead ? leadLine(lead, bench) : `Everyone starts with $100,000 of pretend money on ${nyDate(live.start)}.`)),
      el("div", { class: "hero-side" }, el("small", {}, "The bars to beat"),
        el("p", {}, `📈 S&P 500: ${bench && bench.started ? pct(bench.return_pct) : "starts " + nyDate(live.start)}`),
        el("p", {}, `🤖 Best AI bot${off && off.mode === "rehearsal" ? " (practice)" : ""}: ${bestBot ? `${bestBot.name} ${pct(bestBot.return_pct)}` : "starts " + nyDate(off ? off.start : live.start)}`))),
    raceBox,
    // The players' own cards come right after the race (UX review Dec 28, backlog L14): they are why people visit.
    el("div", { class: "fam-grid" }, ranked.map((c, i) => playerCard(c, i, live, bench, players))),
    ...[weeksPanel(live, "🏆 Player of the week"), leagueCompare(live), awardRacePanel(live)].filter(Boolean),
    el("section", { class: "panel prose" }, el("h3", {}, "How The League works"),
      el("p", {}, "Each player describes a portfolio in their own words; Claude turns it into a real one and reads it back for approval. Same $100,000 of pretend money, same prices, costs and taxes as the bots. Players can change their portfolio once a month; it switches on the first trading day of the next month."),
      el("p", {}, "Since Dec 24 players can also use the bots' tools, with the same real rules: ", term("leverage", "borrowing"), " (up to 2x, with interest and ", term("margin call", "margin calls"), "), ", term("short", "shorts"), " (a bet that a price falls, with no limit on the loss) and buying calls and puts (", term("option", "options"), ", paid in cash, which can expire worthless)."),
      el("p", { class: "muted small" }, "Nicknames only. No real names, ever. Pretend money, not investment advice.")));
  // On this tab each player gets their own color and shape (stable by player id), like the bots do.
  const ids = players.map(c => c.id).sort();
  const colored = { ...live, competitors: live.competitors.map(c => c.benchmark ? c : { ...c, color_slot: (ids.indexOf(c.id) % 7) + 1 }) };
  renderRace(colored, raceBox);
}

