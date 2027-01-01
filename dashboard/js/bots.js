/* The Bots tab: bot profiles, options explained, goal odds, holdings tables. */
import { tone, SEG, avatar, chartW, chg, diaryLine, el, fmtDT, fmtDate, fmtWDay, getJSON, key, nyDate, optName, optShort, pct, pctFine, persona, stack, state, svg, symInfo, term, usd, usdK, why } from "./ui.js";
import { allocationBar, compareBox, drawdownBox, histogram, valueChart } from "./charts.js";
import { setHash, showTab } from "./router.js";
import { renderMoves } from "./leaderboard.js";
import { betCard, betLesson } from "./predictions.js";
import { oddsBar } from "./leaderboard.js";
import { betTimeline, insightsBox } from "./insights.js";
// ---------------------------------------------------------------- odds
// Under a year of history (Crystal Ball) is too little to measure: "+229% a year" from weeks misleads (P1-2).
const histYears = p => p && p.full_run && p.full_run.start ? (Date.parse(p.full_run.end) - Date.parse(p.full_run.start)) / 3.156e10 : 0;
const shortHist = p => histYears(p) < 1;
const shortNote = (c, p) => {
  const mo = Math.max(1, Math.round(histYears(p) * 12));
  return `${c.name}: only about ${mo} month${mo > 1 ? "s" : ""} of past prices exist (${fmtDate(p.full_run.start)} to ${fmtDate(p.full_run.end)}), too little history to measure, so it is left out of the all-bots comparison. ` +
    (c.strategy === "crystal" ? "If the crowd's odds are fair, fees make betting a losing game on average." : "");
};
// The all-bots table and histograms are the same on every page: one fold (P2-5).
function foldHistory() {
  const a = document.getElementById("odds-intro"), b = document.getElementById("odds-hists");
  if (!a || a.closest("details.allhist")) return;
  const p1 = a.closest(".panel"), p2 = b.closest(".panel");
  const fold = el("details", { class: "panel allhist" }, el("summary", {}, el("h2", {}, "How all bots did in past markets")));
  p1.before(fold);
  for (const p of [p1, p2]) { const h = p.querySelector("h2"); h.replaceWith(el("h3", {}, h.textContent)); p.classList.remove("panel"); fold.append(p); }
}
export async function renderOdds() {
  foldHistory();
  if (!state.backtest) {
    try { state.backtest = await getJSON("data/backtest.json"); } catch { document.getElementById("odds-intro").textContent = "No backtest yet."; return; }
  }
  const bt = state.backtest, comps = state.summary.seasons.find(s => s.mode === "official").competitors;
  document.getElementById("odds-intro").textContent =
    `Each strategy was run on every 3-month stretch (${bt.window_days} trading days) from 2014 to ${fmtDate(bt.data_end)}, starting with $100,000, with real costs and taxes. Updated ${fmtDT(bt.generated)}.`;
  const pf = c => bt.portfolios[c.id] && !shortHist(bt.portfolios[c.id]) ? bt.portfolios[c.id] : null;
  const short = comps.filter(c => bt.portfolios[c.id] && shortHist(bt.portfolios[c.id]));
  const fmtP = v => v === null || v === undefined ? "n/a" : (v * 100).toFixed(1) + "%";
  // Nine columns: scrolls sideways on a phone, name pinned left.
  document.getElementById("odds-table").replaceChildren(el("div", { class: "scroll" }, (el("table", { class: "pin1" },
    el("thead", {}, el("tr", {}, ...["Competitor", "Hit goal", "Made money", "Lost half", "Median", "Bad case (10%)", "Good case (90%)", "Long run / yr", "Worst drop"].map(h => el("th", {}, h)))),
    el("tbody", {}, comps.filter(pf).map(c => {
      const w = pf(c).windows_all, f = pf(c).full_run;
      return el("tr", {}, el("td", {}, key(c), c.name),
        el("td", {}, fmtP(w.hit_goal)), el("td", {}, fmtP(w.profit)), el("td", {}, fmtP(w.lose_half)), el("td", {}, usd(w.median)),
        el("td", {}, usd(w.p10)), el("td", {}, usd(w.p90)), el("td", {}, pct(f.cagr)), el("td", {}, pct(f.max_dd, 0)));
    }), comps.filter(c => !pf(c) && !c.benchmark && !short.includes(c)).map(c => el("tr", { class: "pending-row" }, el("td", {}, key(c), c.name),
      el("td", { colspan: 8, class: "muted" }, c.pending ? "Backtest in progress: being built and tested now. Results here by Jan 2."
        : c.strategy === "claude" ? "Can't be backtested: Claude makes a fresh judgment call each night with that day's news, and the past can't be replayed without knowing what happened next."
        : "Not backtested yet: results appear after the next nightly run."))))))),
    ...short.map(c => el("p", { class: "muted small" }, shortNote(c, bt.portfolios[c.id]))),
    el("p", { class: "muted small" }, "Each chart below has its own dollar scale."));
  document.getElementById("odds-hists").replaceChildren(...comps.filter(pf).map(c => histogram(c, pf(c))));
}
// This bot's own history-test line.
function myHistory(c) {
  const bt = state.backtest, p = bt && bt.portfolios[c.id];
  if (!bt) return null;
  const box = el("section", { class: "panel" }, el("h3", {}, "How it did in past markets"));
  if (!p) return box.append(el("p", { class: "muted" }, c.strategy === "claude" ? "Can't be tested on the past: Claude makes a fresh judgment call each night with that day's news." : "Its history test isn't ready yet.")), box;
  if (shortHist(p)) return box.append(el("p", {}, shortNote(c, p))), box;
  const w = p.windows_all, f = p.full_run;
  box.append(el("p", {}, `In ${w.n.toLocaleString()} past 3-month stretches since 2014, it made money in ${Math.round(w.profit * 100)}%`,
    c.goal && w.hit_goal != null ? ` and reached ${usdK(c.goal)} in ${(w.hit_goal * 100).toFixed(1)}%` : "",
    `. A typical stretch ended at ${usd(w.median)}; a bad one (1 in 10) at ${usd(w.p10)}. Run the whole time, it ${f.cagr >= 0 ? "grew" : "shrank"} about ${Math.abs(f.cagr * 100).toFixed(1)}% a year, and its worst drop was ${Math.round(Math.abs(f.max_dd) * 100)}%.`),
    histogram(c, p),
    el("p", { class: "muted small" }, "Each bar counts past 3-month stretches that ended in that range. All bots are compared at the bottom of the page."));
  return box;
}

// ---------------------------------------------------------------- bot profiles
export const SETTING_NAMES = {
  top_n: ["Holdings at once", v => v], vol_target: ["Risk level (volatility target)", v => Math.round(v * 100) + "% a year"],
  max_gross: ["Most it can invest (with borrowing)", v => v.toFixed(1) + "x its money"], trailing_stop: ["Safety net", v => v >= 1 ? "none" : `sell after a ${Math.round(v * 100)}% drop from the high`],
  rebalance_band: ["Rebalances when a holding drifts", v => v >= 1 ? "never" : "more than " + Math.round(v * 100) + "%"], trend_sma: ["Trend line", v => v + "-day average"],
  lock_in: ["Banks its goal when reached", v => v ? "yes" : "no"], lookback_days: ["Looks back for insider buying", v => v + " days"],
  min_insiders: ["Insiders needed", v => v + " or more"], min_usd: ["Insider buying needed", v => usdK(v)], max_weight: ["Biggest single holding", v => Math.round(v * 100) + "%"],
  stale_days: ["Holds its positions after", v => v + " days without a fresh pick"],
  // Swing trading (Staccato), insider filler (Whale Watcher), risk parity (Harmony).
  slots: ["Swing trades at once", v => "up to " + v], max_hold: ["Longest swing trade", v => v + " trading days"],
  idle: ["Waits between trades in", v => v], fallback: ["Spare money waits in", v => v], refresh: ["Re-checks its mix", v => v === "weekly" ? "every week" : "every month"],
  // Options and prediction bets: built by arena/site.py from the real settings.
  option_slice: ["Money in call options", v => `${Math.round(v[0] * 100)}% at the start, down to ${Math.round(v[1] * 100)}% near the goal`],
  option_otm: ["Option strike", v => Math.round(v * 100) + "% above today's price"], option_dte: ["Option length", v => "about " + v + " days"],
  option_roll_dte: ["Swaps for a fresh option", v => v + " days before it expires"],
  max_positions: ["Most bets open at once", v => v], odds_band: ["Only near coin flips", v => `crowd odds between ${Math.round(v[0] * 100)}% and ${Math.round(v[1] * 100)}%`],
  max_days_to_close: ["Questions that end within", v => v + " days"], max_share_of_volume: ["Biggest bet in one market", v => Math.round(v * 100) + "% of a day's trading"],
  max_share_per_event: ["Most on one game", v => `one bet per game, at most ${Math.round(v * 100)}% of its account`],
  scan_hours: ["Looks for bets", v => `${hourET(v[0])} to ${hourET(v[1])} ET`],
};
const hourET = h => `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`;
export const fmtSetting = (k, v) => SETTING_NAMES[k] ? [SETTING_NAMES[k][0], String(SETTING_NAMES[k][1](v))] : null;

export async function renderBots() {
  let s = ["official", "rehearsal"].includes(state.season.mode) ? state.season : state.summary.seasons.find(x => x.mode === "official");
  // Season 1 bots that aren't in the practice run (Jan 1: Distortion) get a pill and a page too.
  const s1 = state.summary.seasons.find(x => x.mode === "official");
  const extra = s1 && s1.id !== s.id ? s1.competitors.filter(x => !s.competitors.some(y => y.id === x.id)) : [];
  const bots = [...s.competitors, ...extra];
  state.botPick = state.botPick && bots.some(c => c.id === state.botPick) ? state.botPick : bots[0].id;
  document.getElementById("bot-pick").replaceChildren(...bots.map(c => el("button", { class: "pill" + (c.id === state.botPick ? " on" : ""), role: "tab",
    "aria-selected": c.id === state.botPick, onclick: () => { state.botPick = c.id; setHash(c.id); renderBots(); } }, avatar(c), c.name.replace(" (buy & hold)", ""))));
  // Keep the chosen pill in view on a phone (P2-8).
  const pickRow = document.getElementById("bot-pick"), on = pickRow.querySelector(".on");
  if (on) pickRow.scrollLeft = on.offsetLeft - pickRow.offsetLeft - (pickRow.clientWidth - on.offsetWidth) / 2;
  const c = bots.find(x => x.id === state.botPick), info = (state.summary.bots || {})[c.id] || {}, ch = info.charter || {}, notes = info.notes || {};
  if (extra.includes(c)) s = s1;
  const key_ = s.id + "/" + c.id;
  if (c.started && !state.details[key_]) {
    try { state.details[key_] = await getJSON(`data/${c.detail || key_ + ".json"}`); } catch { state.details[key_] = { curve: [], trades: [], holdings: [] }; }
  }
  // Every bot's change log, in its own file so the first load stays small (arena/site.py). A failed fetch is retried next time.
  if (!state.botChanges) { try { state.botChanges = await getJSON("data/bot_changes.json"); } catch { /* the box says so */ } }
  const d = state.details[key_] || { trades: [], holdings: [] };
  const p = persona(c) || {};
  const bench = bots.find(x => x.benchmark && x.started);
  const ranked = bots.filter(x => x.started).sort((a, b) => b.after_tax - a.after_tax);
  const rank = ranked.findIndex(x => x.id === c.id);
  const hero = el("div", { class: "bot-hero" },
    el("div", { class: "bot-av" }, p.avatar || ""),
    el("div", {}, el("h2", {}, c.name), el("p", { class: "muted" }, p.tagline || ""),
      el("div", { class: "chips" }, TAGS[c.id] || ch.family ? el("span", { class: "chip" }, TAGS[c.id] || ch.family) : null, c.goal ? el("span", { class: "chip" }, "Goal " + usdK(c.goal)) : el("span", { class: "chip" }, "Goal: beat the S&P 500"),
        el("button", { type: "button", class: "chip linkbtn", onclick: async e => { const b = e.currentTarget, url = location.origin + location.pathname + "#" + c.id;
          try { await navigator.clipboard.writeText(url); b.textContent = "Link copied"; } catch { b.textContent = url; } setTimeout(() => { b.textContent = "Copy link"; }, 2500); } }, "Copy link"))),
    el("div", { class: "bot-stats" },
      el("div", {}, el("small", {}, "Value after tax"), el("b", {}, usd(c.after_tax))),
      el("div", {}, el("small", {}, "Change"), el("b", { class: tone(c.return_pct || 0, 0.00005) }, pctFine(c.return_pct || 0))),
      !c.goal && !c.benchmark && bench && c.started ? el("div", {}, el("small", {}, "vs the S&P 500"), el("b", {}, chg(c.after_tax - bench.after_tax))) : null,
      el("div", {}, el("small", {}, "Rank"), el("b", {}, rank >= 0 ? `#${rank + 1} of ${ranked.length}` : "Not started"))),
    el("div", { class: "hero-odds" }, oddsBar(c)));
  // Stress test (new, Dec 21): an estimate from each holding's one-year beta, options repriced.
  const st_ = c.stress, sp = st_ ? Math.abs(st_.pct) : 0;
  const stressBox = st_ ? el("section", { class: "panel stress" }, el("h3", {}, "🧪 What if the S&P 500 fell 10% tomorrow?"),
    el("p", {}, sp < 0.01 ? `${c.name} would barely move: it's sitting mostly in cash or T-bills.`
      : [`${c.name} would ${st_.pct < 0 ? "lose" : "gain"} about `, el("b", { class: tone(st_.pct) }, `${Math.round(sp * 100)}% (${usd(Math.abs(st_.dollars))})`),
        sp > 0.15 ? ", more than the market itself, because of borrowed money, 3x funds or options." : sp < 0.07 ? ", less than the market, because some of its money is in safer things." : ", about as much as the market."]),
    el("p", { class: "muted small" }, "An estimate from how each holding moved with the S&P 500 over the last year. Real crashes can be worse.")) : null;
  // How it trades (personalities.json, checked by tests/test_strategy_text.py), then its charter.
  const strategy = el("section", { class: "panel" }, el("h3", {}, "The strategy"), el("p", {}, p.strategy || ch.core || p.bio || ""),
    ch.may_use ? el("p", { class: "muted" }, "Allowed to use: ", ch.may_use.map(plain).join(", ")) : null,
    Object.keys(info.settings || {}).some(k => SETTING_NAMES[k]) || (ch.core && p.strategy) ? el("details", { class: "more" }, el("summary", {}, "Current settings and charter"),
      el("dl", { class: "settings" }, Object.entries(info.settings || {}).map(([k, v]) => fmtSetting(k, v)).filter(Boolean).map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v)))),
      ch.core && p.strategy ? el("p", { class: "muted small" }, "Its charter (the style it must keep when Claude reworks it): ", ch.core) : null) : null);
  const thinking = el("section", { class: "panel two-col" },
    el("div", {}, el("h3", {}, "How it's doing"), el("p", {}, notes.thoughts || "No notes yet."), notes.updated ? el("p", { class: "muted small" }, "Claude's read, " + fmtDate(notes.updated + "T12:00:00")) : null, diaryLine(c)),
    el("div", {}, el("h3", {}, "Testing next"), el("p", {}, notes.testing_next || "Nothing planned.")));
  const chartBox = el("section", { class: "panel" }, el("h3", {}, "Value over time"),
    (d.curve || []).length > 1 ? valueChart(d.curve, d.trades || [], s.starting_cash, c.goal, c) : el("p", { class: "muted" }, "The chart starts with its first trading day."),
    el("p", { class: "muted small" }, "▲ buys and ▼ sells. Dashed line: starting $100,000. Always at least 2% up and down, so small wiggles look small."),
    (d.curve || []).length > 1 ? drawdownBox(d.curve, s.starting_cash) : null,
    (d.curve || []).length > 1 ? compareBox(s, c, bots) : null);
  const pk = state.summary.claude_pick;
  const pickBox = c.strategy === "claude" && (d.diary || []).length ? pickDiary(d.diary)
    : c.strategy === "claude" && pk ? el("section", { class: "panel pick" }, el("h3", {}, `Claude's latest call (${fmtDate(pk.as_of + "T12:00:00")})`), el("p", {}, pk.reasoning)) : null;
  // holdings now
  const isEvent = c.strategy === "crystal";
  const pos = c.positions || [];
  // Before its first trade: Magnum Opus shows tonight's pick, a bot on a fixed mix its recipe (Distortion, Jan 1).
  const plan = c.started || c.pending ? null : c.strategy === "claude" && pk ? pk.targets : c.plan;
  const nowBox = el("section", { class: "panel" }, el("h3", {}, isEvent ? "Open predictions" : "What it owns now"),
    !c.started ? el("p", { class: "muted" }, c.pending ? c.pending : "Starts trading at the opening bell." + (plan ? " Here's what it is set up to buy:" : "")) : null,
    plan ? holdTable(Object.entries(plan).map(([s, w]) => ({ sym: s, weight: w }))) : null,
    c.started && !pos.length ? el("p", { class: "muted" }, "All cash right now.") : null,
    c.started && pos.length && isEvent ? betSummary(c, pos) : c.started && pos.length ? allocationBar(pos) : null,
    c.started && pos.length ? (isEvent ? el("div", { class: "pgrid" }, pos.map(betCard)) : holdTable(pos)) : null,
    isEvent ? el("details", { class: "more" }, el("summary", {}, "How to read a prediction market"), ...[...betLesson().childNodes].slice(1)) : null);
  // Holdings over time: a bar per day, the 6 biggest named, the rest "Other". Crystal Ball gets a bet timeline.
  const byDay = {};
  for (const h of (d.holdings || [])) if (Object.keys(h.w).length) byDay[h.d] = h;
  const hist = Object.values(byDay), step = Math.max(1, Math.ceil(hist.length / 16));
  const sample = hist.filter((_, i) => i % step === 0 || i === hist.length - 1);
  const peak = {};
  for (const h of sample) for (const [s, w] of Object.entries(h.w)) peak[s] = Math.max(peak[s] || 0, w);
  const order = Object.keys(peak).sort((a, b) => peak[b] - peak[a]).slice(0, 6);
  const lab = s => s === "BIL" ? "T-bills (BIL)" : optShort(s);
  const grp = h => { const o = Object.entries(h.w).filter(([s]) => order.includes(s)).sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0]));
    const rest = Object.entries(h.w).filter(([s]) => !order.includes(s)).reduce((t, [, w]) => t + w, 0); return rest > 0.002 ? [...o, ["Other", rest]] : o; };
  const colorFor = s => s === "Other" ? "var(--series-ctx)" : SEG[order.indexOf(s)];
  const topOf = h => Object.entries(h.w).sort((a, b) => b[1] - a[1])[0];
  const flip = sample.map((h, i) => [h, i && topOf(h)[0] !== topOf(sample[i - 1])[0] ? topOf(sample[i - 1])[0] : null]).filter(x => x[1]).pop();
  const take = !sample.length ? "" : flip ? `On ${fmtDate(flip[0].d + "T12:00:00")} its biggest holding switched from ${lab(flip[1])} to ${lab(topOf(flip[0])[0])} (${Math.round(topOf(flip[0])[1] * 100)}%).`
    : `Its biggest holding has been ${lab(topOf(sample[0])[0])} the whole time${sample.length > 1 ? "" : " so far"}.`;
  // Bars only after 5 days and a change in the mix; before that they'd be identical (P2-4).
  const sig = h => Object.entries(h.w).filter(([, w]) => w > 0.02).map(([s, w]) => s + Math.round(w * 10)).sort().join();
  const says = hist.length >= 5 && new Set(hist.map(sig)).size > 1;
  const overTime = isEvent || says || sample.length ? el("section", { class: "panel" }, el("h3", {}, isEvent ? "Bet timeline" : "Holdings over time"),
    isEvent ? betTimeline((d.insights || {}).timeline) : !says ? el("p", {}, take, hist.length < 5 ? " Day-by-day bars start after 5 trading days." : "") : [el("p", {}, take), el("div", { class: "htime" }, sample.map(h => el("div", { class: "hrow" }, el("span", { class: "muted small" }, fmtDate(h.d + "T12:00:00")),
      el("div", { class: "hbarstack", role: "img", "aria-label": grp(h).map(([s, w]) => `${lab(s)} ${Math.round(w * 100)}%`).join(", ") },
        grp(h).map(([s, w]) => el("span", { title: `${lab(s)} ${Math.round(w * 100)}%`, style: `width:${Math.min(100, w * 100)}%;background:${colorFor(s)}` }))))),
      el("div", { class: "legend" }, [...order, ...(sample.some(h => grp(h).some(([s]) => s === "Other")) ? ["Other"] : [])].map(s => el("span", {}, el("span", { class: "swatch", style: `background:${colorFor(s)}` }), lab(s)))))]
      ) : null;
  // options
  const opts = pos.filter(x => / /.test(x.sym));
  const optBox = c.id === "moonshot" ? el("section", { class: "panel" }, el("h3", {}, "Options, explained"),
    opts.length ? opts.map(optionCard) : el("p", {}, c.started ? "No options right now. Moonshot buys call options on its strongest pick, about a month out, and swaps them for fresh ones before they expire. They can multiply in value or expire worthless."
      : "No options yet. On its first trading day Moonshot buys call options on its strongest pick, about a month out. They can multiply in value or expire worthless."),
    el("p", { class: "muted small" }, term("option", "What is an option?"))) : null;
  // changes
  const log = info.changes || (state.botChanges ? state.botChanges[c.id] || [] : null), nCh = (log || []).length;
  const changes = el("section", { class: "panel" }, el("details", { class: "more" }, el("summary", {}, `What changed and why (${nCh ? nCh + " change" + (nCh > 1 ? "s" : "") : log ? "none yet" : "not loaded"})`),
    nCh ? el("ol", { class: "changes" }, log.map(x => el("li", {}, el("b", {}, fmtDate(x.date + "T12:00:00") + ": "), x.what, el("div", { class: "muted small" }, "Why: " + x.why))))
      : el("p", { class: "muted" }, log ? "No changes yet." : "The change log could not be loaded. Try again in a minute.")));
  // recent moves
  const moves = (d.trades || []).slice(0, 3);
  const allMoves = () => { try { sessionStorage.setItem("arena-moves-bot", c.id); } catch { /* private mode */ } state.movesDays = 0;
    showTab("board"); renderMoves(); const m = document.getElementById("moves"); if (m) m.scrollIntoView({ block: "start" }); };
  const movesBox = el("section", { class: "panel" }, el("h3", {}, "Latest moves"),
    moves.length ? el("ul", { class: "why" }, moves.map(x => el("li", {}, el("b", {}, fmtDT(x.time) + ": "), why(x, c)))) : el("p", { class: "muted" }, "No trades yet."),
    (d.trades || []).length > 3 && s === state.season ? el("button", { type: "button", class: "linkbtn tap", onclick: allMoves }, `All ${c.name}'s moves on the Leaderboard →`) : null);
  const learn = el("section", { class: "panel learnbox" }, el("h3", {}, "Learn from this bot"),
    el("p", {}, ...(LEARN_BY_BOT[c.id] || ["Tap any dotted word to learn what it means."]).flatMap(x => typeof x === "string" ? [x] : [term(x[0], x[1])])));
  document.getElementById("bot-profile").replaceChildren(hero, el("div", { class: "bot-grid" },
    // What it owns and its moves first; settings and change log folded.
    el("div", {}, ...[pickBox, nowBox, insightsBox(c, d, info.settings), isEvent ? overTime : null, movesBox, chartBox, optBox, strategy, thinking, isEvent ? null : overTime].filter(Boolean)), el("div", {}, ...[stressBox, myHistory(c)].filter(Boolean), learn, changes)));
  if (!state.backtest) getJSON("data/backtest.json").then(b => { state.backtest = b; if (state.botPick === c.id) renderBots(); }).catch(() => {});
}
// Claude's Pick diary (P-20261222-1): a card per night, newest first, from the pick history Claude keeps (built by
// arena/insights.py pick_diary into the bot's own file). Five at first, five more per tap.
function pickDiary(rows) {
  const tot = {};
  for (const r of rows) for (const [s, w] of Object.entries(r.w)) tot[s] = (tot[s] || 0) + w;
  const order = Object.keys(tot).sort((a, b) => tot[b] - tot[a]);
  const col = s => s === "cash" ? "var(--series-ctx)" : SEG[order.indexOf(s) % SEG.length];
  const nm = s => s === "cash" ? "Cash" : s === "BIL" ? "T-bills (BIL)" : `${(symInfo(s) || [s])[0]} (${s})`;
  const move = v => el("b", { class: tone(v, 0.00005) }, pctFine(v));   // .up/.down add the arrow
  const card = r => {
    const mix = Object.entries(r.w).sort((a, b) => b[1] - a[1]), cash = 1 - mix.reduce((a, [, w]) => a + w, 0);
    if (cash > 0.005) mix.push(["cash", cash]);
    const day = fmtWDay(r.day + "T12:00:00");
    return el("li", {}, el("h4", {}, `${fmtWDay(r.d + "T12:00:00")} night`),
      el("div", { class: "hbarstack", role: "img", "aria-label": mix.map(([s, w]) => `${nm(s)} ${Math.round(w * 100)}%`).join(", ") },
        mix.map(([s, w]) => el("span", { title: `${nm(s)} ${Math.round(w * 100)}%`, style: `width:${w * 100}%;background:${col(s)}` }))),
      el("div", { class: "legend" }, mix.map(([s, w]) => el("span", {}, el("span", { class: "swatch", style: `background:${col(s)}` }), `${nm(s)} ${Math.round(w * 100)}%`))),
      el("p", {}, r.why),
      el("p", { class: "small" }, `Next trading day (${day}): `, r.chg == null ? el("span", { class: "muted" }, "not known yet") : [move(r.chg),
        r.sp != null ? el("span", { class: "muted" }, " vs the S&P 500 ", pctFine(r.sp)) : null]));
  };
  let n = 5;
  const list = el("ol", { class: "pick-diary" }), more = el("button", { type: "button", class: "pill" });
  const draw = () => {
    list.replaceChildren(...rows.slice(0, n).map(card));
    more.hidden = rows.length <= n;
    more.textContent = `Show more (${rows.length - n} older)`;
  };
  more.addEventListener("click", () => { n += 5; draw(); });
  draw();
  return el("section", { class: "panel pick" }, el("h3", {}, "Claude's diary"),
    el("p", { class: "muted small" }, "One card per night: what Claude picked, why, and how the bot did the next trading day."),
    list, more);
}
// Crystal Ball's bets in one sentence, not a chart (P2-3).
function betSummary(c, pos) {
  const stake = pos.reduce((a, p) => a + (p.value - (p.unrealized || 0)), 0), worth = pos.reduce((a, p) => a + p.value, 0);
  return el("p", {}, el("b", {}, `${pos.length} bet${pos.length > 1 ? "s" : ""} open`), `: ${usd(stake)} at stake (worth ${usd(worth)} now, `, chg(worth - stake), `). `,
    c.cash != null ? `${usd(c.cash)} is waiting in cash for the next bets.` : "");
}
// Charter words in plain English (P2-11).
const TAGS = { moonshot: "Bets on options", aggressive: "Quick swing trades", steady: "Rides trends", cautious: "Spreads its bets",
  whale: "Copies insiders", crystal: "Bets on yes-or-no questions", claude: "Claude decides", sp500: "Buys the whole market" };
const plain = w => ({ "anything in the universe except options": "any stock or fund in the arena, except options", "leveraged ETFs": "2x and 3x funds",
  "inverse ETFs": "funds that rise when the market falls", margin: "borrowed money", "modest margin": "a little borrowed money", ETFs: "funds",
  "SPY as filler": "the S&P 500 fund for spare money", SPY: "the S&P 500 fund" })[w] || w;
// One option in plain words, plus its payoff at expiry with today's price, the strike and break-even marked.
export function optionCard(x) {
  const m = /^(\S+) (\d{4}-\d{2}-\d{2}) ([CP]) ([\d.]+)$/.exec(x.sym);
  if (!m) return holdTable([x]);
  const [, u, expS, kind, kS] = m, K = +kS, S = x.under || 0, qty = x.qty, cost = x.cost || x.value - (x.unrealized || 0);
  const isCall = kind === "C", nm = (symInfo(u) || [u])[0];
  const exp = new Date(expS + "T16:00:00-05:00"), expTxt = nyDate(exp);
  const be = isCall ? K + cost / qty : K - cost / qty;
  const payoff = P => Math.max(0, isCall ? P - K : K - P) * qty;
  const pctTo = v => S ? `${Math.abs((v / S - 1) * 100).toFixed(0)}%` : "?";
  const contracts = Math.round(qty / 100);
  const words = el("p", {},
    `Moonshot owns ${contracts.toLocaleString()} ${isCall ? "call" : "put"} option contracts on ${nm} (${u}). Each one is the right to ${isCall ? "buy" : "sell"} 100 shares at $${K} until ${expTxt}. `,
    S ? `${u} is at ${usd(S, 2)} now, so it has to ${isCall ? "rise" : "fall"} ${pctTo(K)} by ${expTxt} just to be worth anything at the end, and ${pctTo(be)} for Moonshot to get its money back. ` : "",
    `It paid ${usd(cost)} and the options are worth ${usd(x.value)} today. If ${u} ends ${isCall ? "at or below" : "at or above"} $${K}, they expire worth $0.`);
  const lo = Math.min(S || K, K) * 0.7, hi = Math.max(K, be, S || K) * 1.25, W = chartW(560), H = 200, pl = 56, pr = 12, pt = 12, pb = 30;
  const maxY = Math.max(payoff(hi), cost) * 1.05;
  const X = P => pl + (P - lo) / (hi - lo) * (W - pl - pr), Y = v => pt + (1 - v / maxY) * (H - pt - pb);
  const pts = [lo, K, hi].map(P => `${X(P).toFixed(1)},${Y(payoff(P)).toFixed(1)}`).join(" ");
  const vline = (P, label, cls) => P >= lo && P <= hi ? [svg("line", { x1: X(P), x2: X(P), y1: pt, y2: H - pb, class: "pay-mark " + cls }),
    // A line in the right part of the chart gets its label on its left, so no label runs off the edge (UX review Dec 28).
    // "today" sits at the foot of its own line (left of it when there is room), never stacked under the strike's labels.
    ...(left => [svg("text", { x: left ? X(P) - 4 : X(P) + 4, "text-anchor": left ? "end" : "start",
      y: cls === "today" ? H - pb - 8 : pt + 12 + (cls === "be" ? 14 : 0), class: "pay-label" }, label)])(cls === "today" ? X(P) - pl > 80 : X(P) > W * 0.6)] : [];
  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "payoff", role: "img",
      "aria-label": `Value at expiry: $0 up to ${u} at $${K}, then rising. Break-even ${usd(be, 2)}. Today ${usd(S, 2)}.` },
    svg("line", { x1: pl, x2: W - pr, y1: Y(cost), y2: Y(cost), class: "pay-cost" }),
    svg("text", { x: W - pr, y: Y(cost) - 4, "text-anchor": "end", class: "pay-label" }, `paid ${usdK(cost)}`),
    svg("polyline", { points: pts, class: "pay-line" }),
    ...vline(K, `strike $${K}`, "k"), ...vline(be, `break-even ${usd(be, 0)}`, "be"), ...vline(S, `today ${usd(S, 0)}`, "today"),
    svg("text", { x: pl - 6, y: Y(0), "text-anchor": "end", class: "pay-axis" }, "$0"),
    svg("text", { x: pl - 6, y: Y(maxY / 1.05) + 4, "text-anchor": "end", class: "pay-axis" }, usdK(maxY / 1.05)),
    svg("text", { x: X(lo), y: H - 8, class: "pay-axis" }, usd(lo, 0)),
    svg("text", { x: W - pr, y: H - 8, "text-anchor": "end", class: "pay-axis" }, `${usd(hi, 0)} = price of ${u} on ${expTxt}`));
  return el("div", { class: "optcard" }, words, chart,
    el("p", { class: "muted small" }, "The line shows what the options would be worth on the last day for each possible price. Below the strike they are worth nothing; above it, every extra dollar counts ", contracts.toLocaleString(), " × 100 times. ",
      x.priced === "market" ? "Its value comes from the real market's bid and ask for this contract."
        : x.priced === "last quote" ? "No live quote right now: its value is the last real quote (kept up to 2 trading days)."
        : x.priced === "intrinsic" ? "No real quote for over 2 trading days: it's valued at what it would pay if used today."
        : "Its value is estimated with a pricing model (no live quote right now)."));
}

export const LEARN_BY_BOT = {
  moonshot: ["Moonshot shows what ", ["leverage"], " and ", ["option", "options"], " do: they make big goals possible and big losses likely. Watch how often it ends up near zero."],
  aggressive: ["Staccato trades ", ["leveraged ETF", "leveraged ETFs"], ". A 3x fund doesn't give 3x over months: in a choppy market it slowly leaks value."],
  steady: ["Tempo follows trends. Its ", ["safety net"], " sells losers early, so it rarely crashes but can get whipsawed in sideways markets."],
  cautious: ["Harmony spreads its bets and parks what doesn't qualify in ", ["T-bills"], ". It shows how lowering ", ["volatility"], " trades upside for a smoother ride."],
  whale: ["Whale Watcher copies ", ["insider buying"], " and parks the rest in the ", ["S&P 500"], ". The test: do company bosses know something the market doesn't?"],
  crystal: ["Crystal Ball shows how a ", ["prediction market"], " works: a 40 cent price means the crowd thinks 40%. If the crowd's odds are fair, fees make betting a losing game on average. Watch whether its wins beat the odds it paid."],
  claude: ["Magnum Opus (Claude's own pick) is pure judgment, no fixed rules. Its diary puts each night's reasoning next to what happened the next day: does good-sounding reasoning win?"],
  bluechip: ["Blue Chip shows what an ordinary account can do: no borrowing, no ", ["leveraged ETF", "leveraged funds"], ", just big, steady companies and a ", ["safety net"], ". The question: can careful stock picking beat the ", ["S&P 500"], " with smaller drops?"],
  crypto_breakout: ["HODL My Beer follows a simple ", ["trend"], " rule on the biggest coins: buy a new high, sell a new low. Crypto can double or halve in weeks, which is why it races for the Moonshot Cup."],
  sp500: ["The ", ["S&P 500"], " is the ", ["benchmark"], ": most professional investors fail to beat it over time."],
};
export function holdTable(rows) {
  return el("div", { class: "scroll" }, stack(el("table", { class: "holds" }, el("thead", {}, el("tr", {}, ...["Holding", "Share", "Value", "Gain"].map(h => el("th", {}, h)))),
    el("tbody", {}, rows.map(r => { const si = symInfo(r.sym); return el("tr", {},
      // What it is goes under the name (UX review Dec 28): four columns fit a half-width panel on a tablet.
      el("td", { class: "h-what" }, optName(r.sym) ? el("b", {}, optName(r.sym)) : [el("b", {}, r.sym), si ? el("div", { class: "muted small" }, si[0]) : null],
        el("div", { class: "small h-desc" }, si ? si[1] : / /.test(r.sym) ? "An option contract." : "A company stock.")),
      el("td", {}, el("div", { class: "wbar" }, el("span", { style: `width:${Math.min(100, (r.weight || 0) * 100)}%` })), Math.round((r.weight || 0) * 100) + "%"),
      el("td", {}, r.value != null ? usd(r.value) : ""), el("td", {}, r.unrealized != null ? chg(r.unrealized) : "")); })))));
}

