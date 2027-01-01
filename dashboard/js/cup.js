/* The Championship Cup on the Leaderboard (rules v5, Dec 28): the scoreboard hero (each team's points if the season
   ended today) and one card per cup, our entry against each rival's best. Scored on our side by arena/cup.py into
   data/rivals.json ("cup"); when that file has no cup for this race yet, our own bots fill in from summary.json.
   Rival text is set as text only, and only plain fields are read: names are trimmed, numbers must be finite. */
import { dayHash, el, fmtDate, getJSON, nyDayNum, pct, state, usd } from "./ui.js";

const num = (v, d) => (typeof v === "number" && isFinite(v) ? v : d);
const txt = (v, n) => String(v ?? "").replace(/[\u0000-\u001f]/g, "").trim().slice(0, n);
const fmtPts = v => (Number.isInteger(v) ? String(v) : v.toFixed(1));
export const CUPS = {
  moonshot: { emoji: "🚀", title: "Moonshot Cup", short: "Moonshot", pts: 2, how: "Highest value after tax. A team's best 2 count." },
  real_money: { emoji: "💼", title: "Real-Money Cup", short: "Real-Money", pts: 3, how: "Must beat the S&P 500 after tax, then the best return divided by its worst drop." },
  active_alpha: { emoji: "⚡", title: "Active Alpha Cup", short: "Active Alpha", pts: 3, how: "Highest value after tax. A team's best 2 count." },
  prediction: { emoji: "🔮", title: "Prediction Cup", short: "Prediction", pts: 1, how: "Highest value among prediction-market bots, once 2 teams enter one." },
};

let loading = null, loaded = null;
// data/rivals.json, fetched once per visit and shared with the Rivals panel; rivalsNow() is null until it arrives.
export const loadRivals = () => loading || (loading = getJSON("data/rivals.json").then(d => (d && typeof d === "object" ? d : {}), () => ({})).then(d => (loaded = d)));
export const rivalsNow = () => loaded;
let hist = null;
// data/rivals_history.json: one row per New York day (each team's average and best bot, and cup points once scored).
export const loadHistory = () => hist || (hist = getJSON("data/rivals_history.json").then(r => (Array.isArray(r) ? r.filter(x => x && typeof x === "object") : []), () => []));

// "Since the last close": the change from the day before the latest row, in cup points when both days have them,
// and in each team's average bot return.
export function sinceLine(rows, s, teams) {
  const mine = rows.filter(r => r.season === s.id && typeof r.d === "string" && /^\d{4}-\d\d-\d\d$/.test(r.d)).sort((a, b) => (a.d < b.d ? -1 : 1));
  const cur = mine[mine.length - 1], prev = cur && mine.filter(r => r.d < cur.d).pop();
  if (!prev) return "";
  const day = new Date(prev.d + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  const avg = (r, t) => num(t.us ? (r.us || {}).avg : ((r.them || {})[t.name] || {}).avg, null);
  const bits = [];
  if (cur.cup && prev.cup && typeof cur.cup === "object" && typeof prev.cup === "object") {
    const pts = teams.filter(t => num(cur.cup[t.name], null) !== null && num(prev.cup[t.name], null) !== null)
      .map(t => [t.name, cur.cup[t.name] - prev.cup[t.name]]);
    if (pts.length) bits.push(pts.every(([, d]) => Math.abs(d) < 0.01) ? "no change in cup points" : "cup points " + pts.map(([n, d]) => `${n} ${d > 0 ? "+" : d < 0 ? "-" : ""}${fmtPts(Math.abs(d))}`).join(", "));
  }
  const ar = teams.map(t => [t.name, avg(cur, t), avg(prev, t)]).filter(([, a, b]) => a !== null && b !== null);
  if (ar.length) bits.push("average bot " + ar.map(([n, a, b]) => `${n} ${pct(a - b, 2)}`).join(", "));
  return bits.length ? `Since the ${day} close: ${bits.join("; ")}.` : "";
}

// ---------------------------------------------------------------- the commentary booth
// Good-natured sports-commentary lines about the bots (owner, Dec 29: "I like witty competition"), picked from a small
// pool by the date so they change day to day. Standings only: never advice, never about the people.
const LINES = {
  change: ["Lead change! {L} takes the top spot from {T}.", "{L} just slipped past {T}. Somebody check the replay.", "New name at the top: {L}. {T} will want that one back."],
  tie: ["Dead heat. Nobody blink.", "All square. The scoreboard refuses to pick a favorite.", "Level on points. This one's going the distance."],
  close: ["A nail-biter: one good day flips it.", "{L} is ahead by a whisker, and {T} can hear the footsteps.", "Too close to call. Bring snacks."],
  blowout: ["{L} is running away with it. {T} is rereading the rulebook.", "Blowout alert: {L} has the cup in a headlock.", "{T} needs a comeback for the ages."],
  lead: ["{L} sets the pace, but nothing is safe yet.", "{L} is out front; {T} is just warming up.", "{L} leads. {T} is plotting a reply."],
  solo: ["{L} is racing its own shadow until a rival declares.", "Unopposed so far. {L} would like some company.", "{L} has the track to itself. For now."],
  us: ["{L} is composing a masterpiece.", "{L}'s orchestra is in tune today."],
  usBack: ["{T} is composing a comeback.", "{T} is tuning up for the second movement."],
  hack: ["{L} found a vulnerability in {T}'s lineup.", "{L} is patching its way to the top."],
};
const pick = (k, L, T) => { const pool = LINES[k], h = dayHash(k);
  return pool[h % pool.length].replace(/\{L\}/g, L).replace(/\{T\}/g, T); };
const top = pts => { const r = Object.entries(pts || {}).filter(([, v]) => num(v, null) !== null).sort((a, b) => b[1] - a[1]);
  return r.length && (r.length === 1 || r[0][1] > r[1][1]) && r[0][1] > 0 ? r[0][0] : null; };
function cupRows(past, s) {
  return past.filter(r => r.season === s.id && typeof r.d === "string" && /^\d{4}-\d\d-\d\d$/.test(r.d)).sort((a, b) => (a.d < b.d ? -1 : 1));
}
export function quip(cup, teams, past, s) {
  const p = n => num((cup.points || {})[n], 0), lead = txt(cup.leader, 30);
  const sc = teams.filter(t => t.state === "in").map(t => t.name).sort((a, b) => p(b) - p(a));
  if (sc.length < 2) return sc[0] && p(sc[0]) > 0 ? pick("solo", sc[0], "") : "";
  const [a, b] = sc, gap = p(a) - p(b), rows = cupRows(past, s).filter(r => r.cup && typeof r.cup === "object");
  const before = rows.length > 1 ? top(rows[rows.length - 2].cup) : null;
  if (!lead || gap < 0.01) return pick("tie", a, b);
  if (before && before !== lead && sc.includes(before)) return pick("change", lead, before);
  const us = teams.find(t => t.us), themed = (k, x) => (k ? pick(k, lead, x) : "");
  const flavor = lead === us.name ? "us" : b === us.name ? "usBack" : /zero-day/i.test(lead) ? "hack" : "";
  return gap >= 5 ? pick("blowout", lead, b) : gap <= 1 ? pick("close", lead, b) : (new Date().getDate() % 2 && flavor ? themed(flavor, b) : pick("lead", lead, b));
}
// How many closes in a row the current leader has led, and the biggest mover since the last close.
export function streakLine(cup, past, s) {
  const rows = cupRows(past, s).filter(r => r.cup && typeof r.cup === "object"), lead = txt(cup.leader, 30);
  let n = 0;
  for (let i = rows.length - 1; i >= 0 && lead && top(rows[i].cup) === lead; i--) n++;
  return n >= 2 ? `👑 ${lead} has led ${n} closes running.` : "";
}
export function moverLine(past, s, teams) {
  const rows = cupRows(past, s), cur = rows[rows.length - 1], prev = cur && rows.filter(r => r.d < cur.d).pop();
  if (!prev) return "";
  const day = new Date(prev.d + "T12:00:00").toLocaleDateString("en-US", { weekday: "short" });
  const pts = cur.cup && prev.cup ? teams.map(t => [t.name, num(cur.cup[t.name], null), num(prev.cup[t.name], null)]).filter(x => x[1] !== null && x[2] !== null)
    .map(([n, a, b]) => [n, a - b]).filter(x => Math.abs(x[1]) >= 0.01).sort((x, y) => Math.abs(y[1]) - Math.abs(x[1])) : [];
  if (pts.length) return `${pts[0][1] > 0 ? "📈" : "📉"} Biggest mover since ${day}'s close: ${pts[0][0]}, ${pts[0][1] > 0 ? "+" : "-"}${fmtPts(Math.abs(pts[0][1]))} cup pts.`;
  const avg = (r, t) => num(t.us ? (r.us || {}).avg : ((r.them || {})[t.name] || {}).avg, null);
  const ar = teams.map(t => [t.name, avg(cur, t), avg(prev, t)]).filter(x => x[1] !== null && x[2] !== null).map(([n, a, b]) => [n, a - b])
    .sort((x, y) => Math.abs(y[1]) - Math.abs(x[1]));
  return ar.length && Math.abs(ar[0][1]) >= 0.0005 ? `${ar[0][1] > 0 ? "📈" : "📉"} Biggest mover since ${day}'s close: ${ar[0][0]}, average bot ${pct(ar[0][1], 2)}.` : "";
}

export const cupSeason = s => !!s && ["official", "rehearsal"].includes(s.mode) && !s.id.startsWith("family") && s.competitors.some(c => c.bucket);

// Every team in the rivalry and where it stands: "in" (scored), "undeclared" (no buckets yet), "down" (scoreboard
// not read at the last update) or "pending" (signed up, no scoreboard yet). i picks the team's series color.
export function cupTeams(data, cup) {
  const us = txt(state.summary.team_name, 30) || "Claude", got = Array.isArray(data.teams) ? data.teams.filter(t => t && typeof t === "object") : [];
  const declared = new Set((cup && Array.isArray(cup.declared) ? cup.declared : []).map(n => txt(n, 30)));
  const rivals = (state.summary.rivals || []).slice(0, 3).map(r => txt(r && r.name, 20)).filter(Boolean).map((name, k) => {
    const t = got.find(x => txt(x.name, 20) === name);
    return { name, i: k + 1, state: !t || t.error ? "down" : declared.has(name) ? "in" : "undeclared" };
  });
  const pending = (state.summary.rivals_pending || []).map(n => txt(n, 20)).filter(Boolean).map(name => ({ name, i: null, state: "pending" }));
  return [{ name: us, i: 0, state: "in", us: true }, ...rivals, ...pending];
}

// This race's cup, or null (scored for another race, not scored yet, or not in the cup format).
export const cupFor = (data, s) => (data.cup && Array.isArray(data.cup.cups) && data.cup.season === s.id ? data.cup : null);
const cupOf = (cup, key) => (cup ? cup.cups.find(c => c && c.key === key) : null);
const predOn = cup => !!cupOf(cup, "prediction");

// One team's counted bots in a cup, best first: from the scored cup, else (our team only) from our own bots.
export function entries(cup, key, team, s) {
  const row = cup && (cupOf(cup, key) || {}).entries;
  if (Array.isArray(row)) {
    const e = row.find(x => x && txt(x.team, 30) === team.name);
    return e && Array.isArray(e.bots) ? e.bots.filter(b => b && typeof b === "object" && num(b.at, null) !== null).slice(0, 2)
      .map(b => ({ ...b, bot: txt(b.bot, 40), r: num(b.r, 0), score: num(b.score, null), max_dd: num(b.max_dd, null) })) : [];
  }
  if (!team.us) return [];
  const bench = s.competitors.find(c => c.benchmark), cash = s.starting_cash || 100000;
  const keep = key === "moonshot" && !predOn(cup) ? ["moonshot", "prediction"] : [key];
  return s.competitors.filter(c => keep.includes(c.bucket) && !c.pending).sort((a, b) => b.after_tax - a.after_tax).slice(0, key === "prediction" ? 1 : 2)
    .map(c => { const r = c.after_tax / cash - 1, beats = !!bench && c.after_tax > bench.after_tax;
      return { bot: c.name, at: c.after_tax, r, beats_sp: beats, max_dd: c.max_dd ?? null, score: r > 0 && c.max_dd != null ? r / Math.max(0.05, Math.abs(c.max_dd)) : r <= 0 ? r : null, eligible: beats && c.max_dd != null }; });
}

// Cup entries that aren't in this race (Jan 1: Distortion is new for Season 1, so the practice run's line-up doesn't have
// it): the Season 1 bot with its bucket and the day it joins.
export function joining(s) {
  const ce = state.summary.cup_entry || {}, s1 = (state.summary.seasons || []).find(x => x.id === ce.season);
  if (!s1 || s1 === s || s1.id === s.id) return [];
  const here = new Set(s.competitors.map(c => c.id)), joins = fmtDate(new Date(s1.start)).replace(/, \d{4}$/, "");
  return Object.entries(ce.roster || {}).filter(([id]) => !here.has(id))
    .map(([id, bucket]) => ({ ...(s1.competitors.find(c => c.id === id) || {}), bucket, joins })).filter(c => c.name);
}
const dot = t => el("i", { class: "team-dot" + (t.i === null ? " hollow" : ""), style: t.i === null ? "" : `background:var(--series-${t.i + 1})`, "aria-hidden": "true" });
const status = { undeclared: "No buckets declared yet", down: "Scoreboard not read at the last update", pending: "Signed up, no scoreboard yet" };

function nyDays(s) {
  const n = nyDayNum, total = n(s.end) - n(s.start) + 1, today = n(Date.now());
  return { total, done: Math.max(0, Math.min(total, today - n(s.start) + 1)), toStart: n(s.start) - today, left: Math.max(0, n(s.end) - today) };
}

// ---------------------------------------------------------------- hero
export async function renderCupHero(box, s) {
  box.classList.add("cup-hero");
  const [data, past] = await Promise.all([loadRivals(), loadHistory()]);
  if (state.season !== s) return;
  const cup = cupFor(data, s), started = s.competitors.some(c => c.started), teams = cupTeams(data, cup);
  const out = cup ? num(cup.out_of, 10) : predOn(cup) ? 11 : 10, practice = s.mode === "rehearsal";
  const scored = t => t.state === "in" && (cup || !started);
  const pts = t => (!started ? 0 : num((cup.points || {})[t.name], 0));
  const d = nyDays(s);
  const rows = teams.map(t => {
    const p = scored(t) ? pts(t) : null;
    const crown = started && cup && txt(cup.leader, 30) === t.name;
    return el("li", { class: "cs-row" + (t.us ? " us" : "") + (crown ? " lead-row" : "") }, el("span", { class: "cs-team" }, dot(t), el("b", {}, t.name), crown ? el("span", { class: "crown", role: "img", "aria-label": "leading" }, " 👑") : null),
      p === null ? el("span", { class: "cs-wait" }, t.state === "in" ? "Not scored yet" : { undeclared: "No buckets yet", down: "Scoreboard not read", pending: "No scoreboard yet" }[t.state])
        : el("span", { class: "cs-pts" }, el("b", {}, fmtPts(p)), el("small", {}, ` of ${out}`)),
      p === null ? null : el("span", { class: "pips", role: "img", "aria-label": `${t.name}: ${fmtPts(p)} of ${out} points` },
        ...Array.from({ length: out }, (_, k) => el("i", { style: `--f:${Math.max(0, Math.min(1, p - k))}` }))));
  });
  box.replaceChildren(
    el("div", { class: "hero-main" },
      el("h2", { class: "hero-label" }, practice ? "Championship Cup: practice run" : "Championship Cup", el("span", {}, started ? " · if the season ended today" : "")),
      el("ol", { class: "cup-score", "aria-label": "Cup points by team" }, rows),
      el("p", { class: "cup-why" }, heroLine(cup, teams, started, out)),
      (t => t ? el("p", { class: "cup-quip" }, el("span", { "aria-hidden": "true" }, "🎙️ "), t) : null)(started && cup ? quip(cup, teams, past, s) : ""),
      (t => t ? el("p", { class: "small cup-since" }, t) : null)(started ? sinceLine(past, s, teams) : "")),
    el("div", { class: "hero-side" },
      el("small", {}, s.status === "upcoming" || d.toStart > 0 ? "Starts in" : s.status === "finished" ? "Final" : "Days left"),
      el("b", { class: "hero-mid" }, d.toStart > 0 ? `${d.toStart} day${d.toStart === 1 ? "" : "s"}` : s.status === "finished" ? "Done" : `${d.left} day${d.left === 1 ? "" : "s"}`),
      el("p", { class: "small" }, d.toStart > 0 ? `${d.total} days of racing after that.` : `Day ${Math.max(1, d.done)} of ${d.total}.`),
      ...[started && cup ? streakLine(cup, past, s) : "", started ? moverLine(past, s, teams) : ""].filter(Boolean).map(t => el("p", { class: "small side-fact" }, t)),
      practice ? el("p", { class: "small muted" }, "Practice only: these points don't count. The real cup starts at the opening bell on Jan 4.") : null));
  renderGrid(data, s);
}

function heroLine(cup, teams, started, out) {
  const scored = teams.filter(t => t.state === "in");
  if (!started) return `Every team starts at 0 of ${out}. The points go to the best bots in each cup on the final day.`;
  if (!cup) return "The cup points appear after the next scoreboard update.";
  const p = n => num((cup.points || {})[n], 0), lead = txt(cup.leader, 30);
  if (!lead) return scored.length > 1 && p(scored[0].name) > 0 ? `Tied at ${fmtPts(p(scored[0].name))} points.` : "No cup points awarded yet.";
  const won = cup.cups.filter(c => (c.winners || []).some(w => txt(w.team, 30) === lead));
  const names = won.filter(c => CUPS[c.key]).map(c => CUPS[c.key].short + ((c.winners || []).length > 1 ? " (shared)" : ""));
  const bonus = won.filter(c => String(c.key).startsWith("bonus_")).length;
  if (bonus) names.push(bonus === 2 ? "both depth bonuses" : "a depth bonus");
  const list = names.length > 1 ? names.slice(0, -1).join(", ") + " and " + names[names.length - 1] : names[0];
  const rm = cupOf(cup, "real_money"), off = rm && !(rm.winners || []).length ? " The Real-Money Cup's 3 points are up for grabs until a Real-Money bot passes the S&P 500." : "";
  return `${lead} leads with ${fmtPts(p(lead))} of ${out}` + (list ? `, ahead on ${list}.` : ".") + off;
}
// ---------------------------------------------------------------- the team x cup grid
// Rows are the cups, columns the teams: each cell holds that team's counted bots with the cup's own measure, on one
// scale per row, and the leading cell says so in words. On phones each row folds into a card, team by team.
function renderGrid(data, s) {
  const box = document.getElementById("cup-strip");
  if (!box) return;
  const cup = cupFor(data, s), teams = cupTeams(data, cup), started = s.competitors.some(c => c.started);
  box.hidden = false;
  box.style.setProperty("--teams", teams.length);
  box.setAttribute("role", "table");
  box.setAttribute("aria-label", "The cups by team");
  const keys = ["moonshot", "real_money", "active_alpha", "prediction"];
  // A team signed up without a scoreboard gets one cell down its whole column, not the same words in every row.
  const live = teams.filter(t => t.state !== "pending"), waiting = teams.filter(t => t.state === "pending");
  const rows = [...keys.map(k => cupRow(k, cup, live, s, started)), depthRow(cup, live, s, started)];
  waiting.forEach(t => rows[0].append(el("div", { class: "cg-cell wait cg-pending", role: "cell", "aria-rowspan": rows.length, style: `grid-row: span ${rows.length}` },
    el("span", { class: "cg-team" }, dot(t), t.name), el("span", { class: "small muted" }, `${t.name} has signed up. Its entries show here once its scoreboard is live.`))));
  box.replaceChildren(
    el("div", { class: "cg-row cg-head", role: "row" }, el("span", { class: "cg-cup", role: "columnheader" }, "Cup"),
      teams.map(t => el("span", { class: "cg-cell", role: "columnheader" }, el("span", {}, dot(t), t.name)))), ...rows);
}
const winnersOf = (cup, key) => ((cupOf(cup, key) || {}).winners || []).map(w => txt(w.team, 30));
function rowHead(title, pts, how, call, emoji) {
  return el("div", { class: "cg-cup", role: "rowheader" }, el("b", {}, emoji ? el("span", { "aria-hidden": "true" }, emoji + " ") : null, title), el("span", { class: "cupc-pts" }, `${pts} pt${pts > 1 ? "s" : ""}`),
    el("span", { class: "small muted cg-how" }, how), call ? el("span", { class: "small cg-call" }, call) : null);
}
function cell(t, lead, pts, ...body) {
  return el("div", { class: "cg-cell" + (lead ? " lead" : "") + (t.state === "in" ? "" : " wait"), role: "cell" },
    el("span", { class: "cg-team" }, dot(t), t.name), lead ? el("span", { class: "cg-lead" }, `🏆 Leading: +${fmtPts(pts)}`) : null, ...body);
}
function cupRow(key, cup, teams, s, started) {
  const m = CUPS[key], rm = key === "real_money";
  if (key === "prediction" && !predOn(cup)) {
    const ours = s.competitors.find(c => c.bucket === "prediction");
    return el("div", { class: "cg-row off", role: "row" }, rowHead(m.title, m.pts, "Off for now", null, m.emoji),
      el("div", { class: "cg-cell cg-span small", role: "cell", style: `grid-column: 2 / span ${teams.length}` }, ours ? `Only one team has a prediction bot, so ${ours.name} races in the Moonshot Cup. This cup turns on (and the total goes to 11 points) once a second team enters one.`
        : "No team has entered a prediction-market bot."));
  }
  const ent = teams.map(t => (t.state === "in" ? entries(cup, key, t, s) : []));
  const val = e => (rm ? (e.eligible && e.score !== null ? e.score : null) : e.r);
  const all = ent.flat().filter(e => val(e) !== null), top = Math.max(rm ? 0.1 : 0.01, ...all.map(e => Math.abs(val(e))));
  const best = ent.map(es => es.find(e => val(e) !== null)), win = started ? winnersOf(cup, key) : [];
  const order = teams.map((t, i) => ({ t, e: best[i] })).filter(x => x.e).sort((a, b) => val(b.e) - val(a.e));
  // A Real-Money score is return / worst drop when the return is positive, else the return itself (shown as a %).
  const rmv = v => (v > 0 ? `score ${v.toFixed(2)}` : `${pct(v)} return`);
  const gap = order.length > 1 ? (rm ? (val(order[0].e) > 0 ? `${order[0].t.name} ahead, ${rmv(val(order[0].e))} to ${val(order[1].e) > 0 ? val(order[1].e).toFixed(2) : rmv(val(order[1].e))}.`
      : `${order[0].t.name} ahead: no Real-Money bot is up yet, so the smaller loss leads (${pct(val(order[0].e))} vs ${pct(val(order[1].e))}).`)
    : `${order[0].t.name} ahead by ${usd(Math.abs(order[0].e.at - order[1].e.at))}.`) : "";
  const call = !started ? "Scored from the opening bell." : !cup ? "Scored at the next scoreboard update."
    : win.length > 1 ? `Tied: ${win.join(" and ")} split it.` : win.length ? gap || `${win[0]} unopposed so far.` : rm ? "Up for grabs: the first Real-Money bot to pass the S&P 500 takes the lead." : "Not awarded yet.";
  return el("div", { class: "cg-row", role: "row" }, rowHead(m.title, m.pts, m.how, call, m.emoji), teams.map((t, i) => {
    const lead = win.includes(t.name), pts = m.pts / Math.max(1, win.length);
    if (t.state !== "in") return cell(t, false, 0, el("span", { class: "small muted" }, status[t.state]));
    // Our entries that join later (Jan 1: Distortion isn't in the practice run): named in our cell, with the day.
    const later = t.us ? joining(s).filter(c => c.bucket === key).map(c => el("p", { class: "small muted cg-soon" }, `${c.name} joins at the opening bell, ${c.joins}.`)) : [];
    if (!ent[i].length) return cell(t, false, 0, later.length ? later : el("span", { class: "small muted" }, "No bot entered"));
    return cell(t, lead, pts, el("ul", { class: "cg-bots" }, ent[i].map(e => {
      const v = val(e), label = !started ? "not started" : rm ? (v !== null ? rmv(v) : e.beats_sp ? "no daily curve yet" : "behind S&P 500") : pct(e.r);
      const bar = rm ? el("span", { class: "cb rm" + (v === null ? " out" : ""), role: "img", "aria-label": `${e.bot}: ${label}` },
          v === null ? null : el("i", { style: `width:${Math.max(2, v / top * 100)}%;background:var(--series-${t.i + 1})` }))
        : el("span", { class: "cb", role: "img", "aria-label": `${e.bot}: ${label}` },
          el("i", { style: `left:${e.r < 0 ? 50 - Math.abs(e.r) / top * 50 : 50}%;width:${Math.abs(e.r) / top * 50}%;background:var(--series-${t.i + 1})` }));
      return el("li", {}, el("span", { class: "cg-bot" }, e.bot), el("span", { class: "cr-v" + (rm ? "" : e.r > 0.00005 ? " up" : e.r < -0.00005 ? " down" : "") }, label), bar,
        rm && started ? el("span", { class: "cr-sub muted" }, `${pct(e.r)} return, worst drop ${e.max_dd === null ? "not known" : pct(-Math.abs(e.max_dd))}, ${e.beats_sp ? "beats" : "trails"} the S&P 500`) : null);
    })), ...later);
  }));
}
function depthRow(cup, teams, s, started) {
  const dep = (cup && cup.depth) || {};
  const ws = started ? winnersOf(cup, "bonus_share") : [], wa = started ? winnersOf(cup, "bonus_average") : [];
  const call = !started ? "Scored from the opening bell." : !cup ? "Scored at the next scoreboard update."
    : ws.length || wa.length ? `Most beating the S&P 500: ${ws.join(" and ") || "nobody yet"}. Best average: ${wa.join(" and ") || "nobody yet"}.` : "Not awarded yet: no team has 3 Real-Money and Active Alpha bots.";
  return el("div", { class: "cg-row", role: "row" }, rowHead("Depth bonuses", 2, "1 pt each, teams with 3+ Real-Money and Active Alpha bots: most beating the S&P 500, best average value.", call, "🏅"),
    teams.map(t => {
      if (t.state !== "in") return cell(t, false, 0, el("span", { class: "small muted" }, status[t.state]));
      const d = dep[t.name], n = d ? num(d.n, 0) : 0, share = d ? num(d.share, null) : null, avg = d ? num(d.average, null) : null;
      const pts = (ws.includes(t.name) ? 1 / ws.length : 0) + (wa.includes(t.name) ? 1 / wa.length : 0);
      if (share === null) return cell(t, false, 0, el("span", { class: "small muted" }, !cup ? "Not scored yet" : `Only ${n} bot${n === 1 ? "" : "s"}: needs 3`));
      return cell(t, pts > 0, pts, el("span", { class: "small" }, `${Math.round(share * n)} of ${n} beat the S&P 500`),
        el("span", { class: "cb rm", role: "img", "aria-label": `${t.name}: ${Math.round(share * 100)}% beat the S&P 500` },
          el("i", { style: `width:${Math.max(2, share * 100)}%;background:var(--series-${t.i + 1})` })),
        el("span", { class: "small" }, `Average ${usd(avg)}`));
    }));
}

// For a bot card: its cup, and the best rival entry in the same cup (null when no rival has declared one).
export function cupKey(c, cup) { return c.bucket === "prediction" && !predOn(cup) ? "moonshot" : c.bucket; }
export function rivalBest(c, data, s) {
  const cup = cupFor(data, s), key = cupKey(c, cup);
  if (!cup || !CUPS[key]) return null;
  return cupTeams(data, cup).filter(t => !t.us && t.state === "in").map(t => ({ t, e: entries(cup, key, t, s)[0] })).filter(x => x.e)
    .sort((a, b) => b.e.at - a.e.at)[0] || null;
}
