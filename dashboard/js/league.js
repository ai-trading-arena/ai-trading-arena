/* The League tab (nicknames only) and Try your own recipe. */
import { el, fmtDate, getJSON, nyDate, optName, pct, pctFine, raceSwitch, recipeWords, richLines, stack, state, symInfo, term, usd, visibleRaces, vsSpFair } from "./ui.js";
import { compareChart, renderRace, sparkline } from "./charts.js";
import { awardRacePanel, weeksPanel } from "./leaderboard.js";
// ---------------------------------------------------------------- try your own recipe (owner-approved, Dec 21)
// A quick, in-browser guide: how a mix of funds did in every 13-week stretch since 2014, from weekly closes, before
// taxes and trading costs, next to simply owning the S&P 500, the Nasdaq-100 or gold. Nothing is saved or sent.
export const TRY = { rows: [["DIS", 50], ["RBLX", 30], ["ESPO", 20]], mode: "hold", result: null, prices: null };
export function tryStats(ends) {
  const a = [...ends].sort((x, y) => x - y), q = f => a[Math.min(a.length - 1, Math.floor(f * (a.length - 1)))];
  return { n: a.length, profit: a.filter(v => v > 100000).length / a.length, median: q(0.5), p10: q(0.1), p90: q(0.9), worst: a[0], best: a[a.length - 1] };
}
export function trySimulate(weights, mode, P) {
  const syms = Object.keys(weights), n = P.dates.length, L = 13, out = { recipe: [], "S&P 500": [], "Nasdaq-100": [], Gold: [] };
  let first = null;
  for (let s0 = 0; s0 + L < n; s0++) {
    const ok = sym => { const sr = P.series[sym]; if (!sr) return false; for (let k = s0; k <= s0 + L; k++) if (sr[k] == null) return false; return true; };
    if (!syms.every(ok) || !["SPY", "QQQ", "GLD"].every(ok)) continue;
    if (first == null) first = P.dates[s0];
    let v = 1;
    if (mode === "hold") v = syms.reduce((t, x) => t + weights[x] * P.series[x][s0 + L] / P.series[x][s0], 0);
    else {
      const every = mode === "weekly" ? 1 : 4;
      for (let k = s0; k < s0 + L; k += every) {
        const end = Math.min(k + every, s0 + L);
        v *= syms.reduce((t, x) => t + weights[x] * P.series[x][end] / P.series[x][k], 0);
      }
    }
    out.recipe.push(v * 100000);
    for (const [label, x] of [["S&P 500", "SPY"], ["Nasdaq-100", "QQQ"], ["Gold", "GLD"]]) out[label].push(100000 * P.series[x][s0 + L] / P.series[x][s0]);
  }
  if (!out.recipe.length) return null;
  const st = Object.fromEntries(Object.entries(out).map(([k, v]) => [k, tryStats(v)]));
  return { since: first, stats: st };
}
export function tryVerdict(st) {
  const me = st.recipe.median, others = Object.entries(st).filter(([k]) => k !== "recipe");
  const beat = others.filter(([, v]) => me > v.median).map(([k]) => k), lost = others.filter(([, v]) => me <= v.median).map(([k]) => k);
  const best = others.sort((a, b) => b[1].median - a[1].median)[0];
  let line = !lost.length ? "In a typical 3 months your mix beat all three simple choices."
    : !beat.length ? `In a typical 3 months, simply owning ${best[0]} did better (${usd(best[1].median)} vs ${usd(me)}). Your mix's good case was ${usd(st.recipe.p90)}, though.`
    : `In a typical 3 months your mix beat ${beat.join(" and ")} but not ${lost.join(" and ")}.`;
  const bad = st.recipe.p10, spx = st["S&P 500"].p10;
  if (bad < spx - 1000) line += ` The price: in a bad quarter (1 in 10) it fell to ${usd(bad)}, vs ${usd(spx)} for the S&P 500.`;
  else if (bad > spx + 1000) line += ` And its bad quarters were gentler than the S&P 500's (${usd(bad)} vs ${usd(spx)}).`;
  return line;
}
export function tryRecipePanel() {
  const syms = Object.keys(state.summary.classes || state.summary.symbols || {}).filter(x => x !== "BIL" && (state.summary.symbols || {})[x])
    .sort((a, b) => ((state.summary.symbols[a] || [a])[0]).localeCompare((state.summary.symbols[b] || [b])[0]));
  const box = el("section", { class: "panel tryit", id: "try" });
  const draw = () => {
    const total = TRY.rows.reduce((t, r) => t + (+r[1] || 0), 0);
    const rows = TRY.rows.map(([sym, w], i) => el("div", { class: "try-row" },
      el("label", { class: "sr-only", for: `try-sym-${i}` }, `Fund ${i + 1}`),
      el("select", { id: `try-sym-${i}`, onchange: e => { TRY.rows[i][0] = e.target.value; } },
        syms.map(x => el("option", { value: x, selected: x === sym }, `${(state.summary.symbols[x] || [x])[0]} (${x})`))),
      el("label", { class: "sr-only", for: `try-w-${i}` }, `Percent for fund ${i + 1}`),
      el("input", { id: `try-w-${i}`, type: "number", min: "0", max: "100", step: "5", inputmode: "numeric", value: String(w),
        oninput: e => { TRY.rows[i][1] = e.target.value; const t = TRY.rows.reduce((a, r) => a + (+r[1] || 0), 0); box.querySelector(".try-total").textContent = `Total: ${t}%` + (t === 100 ? "" : " (it will be scaled to 100%)"); } }),
      el("span", { "aria-hidden": "true" }, "%"),
      TRY.rows.length > 1 ? el("button", { type: "button", class: "try-x", "aria-label": `Remove fund ${i + 1}`, title: "Remove", onclick: () => { TRY.rows.splice(i, 1); draw(); } }, "✕") : null));
    const res = TRY.result;
    const fmtRow = (label, v, cls) => el("tr", { class: cls || "" }, el("td", {}, label), el("td", {}, Math.round(v.profit * 100) + "%"),
      el("td", {}, usd(v.median)), el("td", {}, usd(v.p10)), el("td", {}, usd(v.p90)));
    box.replaceChildren(
      el("h3", {}, "Try your own recipe"),
      el("p", { class: "muted" }, "Pick funds and percentages and see how the mix did in every 3-month stretch since 2014, next to simply owning the S&P 500, the Nasdaq-100 or gold. A quick guide before taxes and trading costs, for plain mixes only: borrowing, shorts and options get a full backtest from Claude when you send your idea. To join, tell the person who runs The League your idea."),
      el("div", { class: "try-rows" }, rows),
      el("p", { class: "muted small try-total" }, `Total: ${total}%` + (total === 100 ? "" : " (it will be scaled to 100%)")),
      el("div", { class: "try-actions" },
        TRY.rows.length < 8 ? el("button", { type: "button", class: "btn-ghost", onclick: () => { TRY.rows.push(["SPY", 10]); draw(); } }, "Add a fund") : null,
        el("label", { for: "try-mode" }, "Rebalance ",
          el("select", { id: "try-mode", onchange: e => { TRY.mode = e.target.value; } },
            [["hold", "never (buy and hold)"], ["monthly", "every month"], ["weekly", "every week"]].map(([v, t]) => el("option", { value: v, selected: v === TRY.mode }, t)))),
        el("button", { type: "button", class: "btn", onclick: run }, "Try it")),
      el("div", { class: "try-out", "aria-live": "polite" },
        res && res.error ? el("p", {}, res.error) : null,
        res && res.stats ? [
          el("p", { class: "try-verdict" }, tryVerdict(res.stats)),
          el("div", { class: "scroll" }, stack(el("table", {}, el("thead", {}, el("tr", {}, ...["", "Made money", "Typical", "Bad case (1 in 10)", "Good case (1 in 10)"].map(h => el("th", {}, h)))),
            el("tbody", {}, fmtRow("Your mix", res.stats.recipe, "me"), fmtRow("S&P 500", res.stats["S&P 500"]), fmtRow("Nasdaq-100", res.stats["Nasdaq-100"]), fmtRow("Gold", res.stats.Gold))))),
          el("p", { class: "muted small" }, `${res.stats.recipe.n} three-month stretches from ${new Date(res.since + "T12:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })} on (the first date every fund in your mix had a price), before taxes and trading costs. Worst ${usd(res.stats.recipe.worst)}, best ${usd(res.stats.recipe.best)}. Starting money: $100,000.`),
          // The bots' own 3-month backtests (new, Dec 21), for a "could my idea beat the AI?" comparison. Their own
          // table: they are measured differently (after taxes and costs, every stretch since 2014).
          ...(state.backtest ? (bots => bots.length ? [el("h4", {}, "For comparison: the bots"),
            el("p", { class: "muted small" }, "Every 3-month stretch since 2014, after their taxes and trading costs, so not quite the same test as your mix."),
            el("div", { class: "scroll" }, stack(el("table", { class: "try-bots" }, el("thead", {}, el("tr", {}, ...["Bot", "Made money", "Typical", "Bad case (1 in 10)", "Good case (1 in 10)"].map(h => el("th", {}, h)))),
              el("tbody", {}, bots.map(([id, b]) => fmtRow(b.name, b.windows_all, "bot"))))))] : [])(
            Object.entries(state.backtest.portfolios || {}).filter(([id, b]) => b.windows_all && b.windows_all.n >= 30 && id !== "sp500")
              .sort((a, b) => b[1].windows_all.median - a[1].windows_all.median)) : [])] : null));
  };
  async function run() {
    if (!state.backtest) { try { state.backtest = await getJSON("data/backtest.json"); } catch { /* the bots' rows are optional */ } }
    const w = {};
    for (const [sym, pctv] of TRY.rows) w[sym] = (w[sym] || 0) + Math.max(0, +pctv || 0);
    const tot = Object.values(w).reduce((a, b) => a + b, 0);
    if (!tot) { TRY.result = { error: "Give at least one fund a percentage above 0." }; return draw(); }
    for (const k in w) if (!w[k]) delete w[k]; else w[k] /= tot;
    try {
      if (!TRY.prices) { box.querySelector(".try-out").textContent = "Loading price history…"; TRY.prices = await getJSON("data/recipe_prices.json"); }
      const r = trySimulate(w, TRY.mode, TRY.prices);
      TRY.result = r || { error: "There isn't enough price history for that mix yet." };
    } catch { TRY.result = { error: "Couldn't load the price history. Try again in a minute." }; }
    draw();
  }
  draw();
  return box;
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
    el("span", {}, ` Entries close ${when}, and no new players can join after that. Describe a portfolio in your own words (or try one below) and text it to the League organizer, to start with everyone on ${nyDate(lg.start)}.`));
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
    ...[leagueCompare(live), awardRacePanel(live), weeksPanel(live, "🏆 Player of the week")].filter(Boolean),
    el("div", { class: "fam-grid" }, ranked.map((c, i) => el("article", { class: "fam-card", id: "fam-" + c.id, tabindex: "-1" },
      el("div", { class: "fam-top" }, el("span", { class: "rank" }, c.started ? `#${i + 1}` : ""), el("h3", {}, c.name)),
      c.profile && c.profile.style ? el("p", { class: "muted small fam-style" }, c.profile.style) : null,
      el("div", { class: "value" }, usd(c.after_tax)),
      c.started ? el("div", { class: "chg " + (Math.abs(c.return_pct || 0) < 0.00005 ? "flat" : c.return_pct > 0 ? "up" : "down") }, `${pctFine(c.return_pct || 0)} `, term("after tax"),
        bench && bench.started ? el("span", { class: "muted" }, ` · ${Math.abs(vsSp(c, bench)) < 0.5 ? "about even with" : vsSp(c, bench) > 0 ? "beating" : "behind"} the S&P 500`) : null)
        : el("div", { class: "chg flat" }, live.status === "upcoming" ? "Starts with everyone on opening day" : "Joins at the next update (within 15 minutes on a market day)"),
      c.recipe ? el("p", { class: "small" }, recipeWords(c.recipe)) : null,
      c.profile && c.profile.latest ? el("p", { class: "small fam-latest" }, el("b", {}, "Latest: "), c.profile.latest.text) : null,
      c.profile && c.profile.intro ? el("details", { class: "ideas intro" }, el("summary", {}, "📣 Their intro to the family"), richLines(c.profile.intro)) : null,
      el("details", { class: "ideas" }, el("summary", {}, "💡 Ideas for the next rebalance"),
        c.ideas && (c.ideas.ideas || []).length ? [el("ul", {}, c.ideas.ideas.map(x => el("li", {}, x))),
          el("p", { class: "muted small" }, `Claude's ideas, ${fmtDate(c.ideas.updated + "T12:00:00")}. Suggestions only: nothing changes unless you send a change.`)]
          : el("p", { class: "muted small" }, "Claude writes 2 or 3 ideas in the last week of each month, before the change window on the 1st. Suggestions only: your portfolio changes only if you send a change.")),
      (c.positions || []).filter(p => !p.short).length ? el("p", { class: "muted small" }, "Owns now: " + c.positions.filter(p => !p.short).slice(0, 6).map(p => `${optName(p.sym) || (symInfo(p.sym) || [p.sym])[0]} ${Math.round(p.weight * 100)}%`).join(" · ")) : null,
      // Owner decision Dec 24: borrowing and shorts, in plain words.
      (c.positions || []).some(p => p.short) ? el("p", { class: "muted small" }, "Owes (short): " + c.positions.filter(p => p.short).slice(0, 4).map(p => `${Math.abs(p.qty).toLocaleString("en-US", { maximumFractionDigits: 0 })} shares of ${(symInfo(p.sym) || [p.sym])[0]}, ${usd(Math.abs(p.value))}`).join(" · ")) : null,
      c.borrowed > 1 ? el("p", { class: "muted small" }, `Borrowing ${usd(c.borrowed)} on margin.`, c.margin_calls ? ` ${c.margin_calls} margin call${c.margin_calls === 1 ? "" : "s"} so far.` : "") : null,
      sparkline(c)))),
    tryRecipePanel(),
    el("section", { class: "panel prose" }, el("h3", {}, "How The League works"),
      el("p", {}, "Each player describes a portfolio in their own words; Claude turns it into a real one and reads it back for approval. Same $100,000 of pretend money, same prices, costs and taxes as the bots. Players can change their portfolio once a month; it switches on the first trading day of the next month."),
      el("p", {}, "Since Dec 24 players can also use the bots' tools, with the same real rules: ", term("leverage", "borrowing"), " (up to 2x, with interest and ", term("margin call", "margin calls"), "), ", term("short", "shorts"), " (a bet that a price falls, with no limit on the loss) and buying calls and puts (", term("option", "options"), ", paid in cash, which can expire worthless)."),
      el("p", { class: "muted small" }, "Nicknames only. No real names, ever. Pretend money, not investment advice.")));
  // On this tab each player gets their own color and shape (stable by player id), like the bots do.
  const ids = players.map(c => c.id).sort();
  const colored = { ...live, competitors: live.competitors.map(c => c.benchmark ? c : { ...c, color_slot: (ids.indexOf(c.id) % 7) + 1 }) };
  renderRace(colored, raceBox);
}

