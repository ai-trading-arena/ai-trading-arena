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

// "Since yesterday" chips (owner, Jan 1): each team's cup-point change between the last two scored closes, and a lead
// change when the leader differs. [] before the second scored close.
export function sinceChips(past, s, teams) {
  const rows = cupRows(past, s).filter(r => r.cup && typeof r.cup === "object"), cur = rows[rows.length - 1], prev = rows[rows.length - 2];
  if (!prev) return [];
  const chg = teams.filter(t => num(cur.cup[t.name], null) !== null && num(prev.cup[t.name], null) !== null).map(t => [t, cur.cup[t.name] - prev.cup[t.name]]);
  if (!chg.length) return [];
  const a = top(cur.cup), b = top(prev.cup), day = new Date(prev.d + "T12:00:00").toLocaleDateString("en-US", { weekday: "short" });
  const chip = (cls, ...k) => el("span", { class: "chip " + cls }, ...k);
  if (chg.every(([, d]) => Math.abs(d) < 0.005)) return [el("span", { class: "since-h" }, `No cup points changed since ${day}'s close.`)];
  return [el("span", { class: "since-h" }, `Since ${day}'s close`),
    ...chg.map(([t, d]) => chip(d > 0.004 ? "gain" : d < -0.004 ? "loss" : "flat", dot(t), t.name, el("b", {}, Math.abs(d) < 0.005 ? "±0" : (d > 0 ? "+" : "−") + fmtPts(Math.abs(d))))),
    a && b && a !== b ? chip("swap", "👑 ", el("b", {}, a), " takes the lead from ", b) : null];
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
// How many closes in a row the current leader has led (each team's move since the last close is in the chips).
export function streakLine(cup, past, s) {
  const rows = cupRows(past, s).filter(r => r.cup && typeof r.cup === "object"), lead = txt(cup.leader, 30);
  let n = 0;
  for (let i = rows.length - 1; i >= 0 && lead && top(rows[i].cup) === lead; i--) n++;
  return n >= 2 ? `👑 ${lead} has led ${n} closes running.` : "";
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
  const d = nyDays(s), chips = started ? sinceChips(past, s, teams) : [];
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
      el("h2", { class: "hero-label" }, practice ? "Championship Cup: practice run" : "Championship Cup",
        el("span", {}, started ? (s.status === "finished" ? " · final" : ` · ${d.left} day${d.left === 1 ? "" : "s"} left · if it ended today`) : "")),
      el("ol", { class: "cup-score", "aria-label": "Cup points by team" }, rows),
      el("p", { class: "cup-why" }, heroLine(cup, teams, started, out)),
      (t => t ? el("p", { class: "cup-quip" }, el("span", { "aria-hidden": "true" }, "🎙️ "), t) : null)(started && cup ? quip(cup, teams, past, s) : ""),
      (c => c.length ? el("div", { class: "cup-since", role: "group", "aria-label": "Since the last close" }, c) : null)(chips),
      ...[started && cup ? streakLine(cup, past, s) : ""].filter(Boolean).map(t => el("p", { class: "small side-fact" }, t)),
      practice && started ? el("p", { class: "small muted" }, "Practice only: these points don't count. The real cup starts at the opening bell on Jan 4.") : null),
    // Owner review (Jan 1): once the race runs, the right side is Claude's take on the day (the daily report's headline
    // and key points, filled by renderReport); the days left moved into the title line. Before the start: the countdown.
    started ? el("div", { class: "hero-side hero-take", id: "hero-take" }) : el("div", { class: "hero-side" },
      el("small", {}, s.status === "upcoming" || d.toStart > 0 ? "Starts in" : s.status === "finished" ? "Final" : "Days left"),
      el("b", { class: "hero-mid" }, d.toStart > 0 ? `${d.toStart} day${d.toStart === 1 ? "" : "s"}` : s.status === "finished" ? "Done" : `${d.left} day${d.left === 1 ? "" : "s"}`),
      d.toStart > 0 ? el("p", { class: "small" }, `${d.total} days of racing after that.`) : null,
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
// ---------------------------------------------------------------- the cup board (owner review, Jan 1)
// One line per cup: who leads, by how much in the cup's own measure, our best entry against the best rival's, and
// where that leaves us. Each line opens to the team-by-team detail (bars, notes, the cup's rules).
// "Close" means one ordinary stretch could flip it: the best entries under 2% of value apart in the value cups; in the
// Real-Money Cup within 0.05 of score, or (while nobody qualifies) our best within 2% of its S&P 500; for the depth
// bonuses within one bot on the share or 2% on the average. A cup we lead only on a tie is Close too.
const CLOSE_V = 0.02, CLOSE_S = 0.05;
const ST = { ours: "Ours", close: "Close", behind: "Behind", open: "Open", wait: "Waiting", off: "Off" };
function renderGrid(data, s) {
  const box = document.getElementById("cup-strip");
  if (!box) return;
  const cup = cupFor(data, s), teams = cupTeams(data, cup), started = s.competitors.some(c => c.started);
  const live = teams.filter(t => t.state !== "pending"), waiting = teams.filter(t => t.state === "pending"), us = teams[0].name;
  Object.assign(box, { hidden: false, className: "cup-board" });
  box.removeAttribute("role");
  box.style.setProperty("--teams", live.length);
  box.setAttribute("aria-label", "The cups at a glance");
  const rows = [...["moonshot", "real_money", "active_alpha", "prediction"].map(k => cupRow(k, cup, live, s, started)), depthRow(cup, live, s, started)];
  box.replaceChildren(el("div", { class: "cb-head", "aria-hidden": "true" }, ["Cup", "Leading", "Margin", "Our best vs their best", us].map(x => el("span", {}, x))), ...rows,
    started ? el("p", { class: "small muted cb-foot" }, pctNote(data, s, live, us)) : "",
    waiting.length ? el("p", { class: "small muted cb-foot" }, `${waiting.map(t => t.name).join(" and ")} signed up; entries show here once ${waiting.length > 1 ? "their scoreboards are" : "its scoreboard is"} live.`) : "");
}
// Owner asked (Jan 1) whether the percentages are today's or the total: the total, since each team's own start.
function pctNote(data, s, teams, us) {
  const day = d => fmtDate(new Date(d.length === 10 ? d + "T12:00:00" : d)).replace(/, \d{4}$/, "");
  const starts = teams.map(t => {
    const d = t.name === us ? s.start : ((Array.isArray(data.teams) ? data.teams : []).find(x => x && txt(x.name, 30) === t.name) || {}).start;
    return typeof d === "string" && d ? `${t.name} ${day(d)}` : null; }).filter(Boolean);
  return `Percentages are each bot's total change since its team started at $100,000, after tax, not today's move. The cups go to the value that adds up to.${starts.length ? ` Started: ${starts.join(", ")}.` : ""}`;
}
const winnersOf = (cup, key) => ((cupOf(cup, key) || {}).winners || []).map(w => txt(w.team, 30));
// The leading cell: the team (dot and name), a tie, or nothing yet.
function leadOf(win, teams, started, cup) {
  if (!started || !cup) return el("span", { class: "muted" }, "Not scored yet");
  if (!win.length) return el("span", { class: "muted" }, "Not awarded yet");
  if (win.length > 1) return `Tied: ${win.join(", ")}`;
  const t = teams.find(x => x.name === win[0]);
  return [t ? dot(t) : null, el("b", {}, win[0])];
}
function boardRow(m, key, lead, margin, line, st, us, ...detail) {
  // Owner (Jan 1): the summary line and every team's entries both show, no clicking to open.
  return el("div", { class: "cb-row st-" + st, "data-cup": key, role: "group", "aria-label": m.title },
    el("div", { class: "cb-sum" },
      el("span", { class: "cb-cup" }, el("span", { "aria-hidden": "true" }, m.emoji + " "), el("b", {}, m.title), el("span", { class: "cupc-pts" }, `${m.pts} pt${m.pts > 1 ? "s" : ""}`)),
      el("span", { class: "cb-lead" }, lead), el("span", { class: "cb-margin" }, margin), el("span", { class: "cb-line" }, [line].flat(4)),
      el("span", { class: "cb-st" }, el("span", { class: "vh" }, us + ": "), ST[st])),
    el("div", { class: "cb-detail" }, el("p", { class: "small muted cb-how" }, m.how), ...detail));
}
function cell(t, lead, pts, ...body) {
  return el("div", { class: "cg-cell" + (lead ? " lead" : "") + (t.state === "in" ? "" : " wait") },
    el("span", { class: "cg-team" }, dot(t), t.name), lead ? el("span", { class: "cg-lead" }, `🏆 Leading: +${fmtPts(pts)}`) : null, ...body);
}
const cells = (...c) => el("div", { class: "cb-cells" }, ...c);
// "Crystal Ball" or, with more than one rival, "Crystal Ball (Team)": the rival's bot in the one-line matchup.
const who = (e, t, n) => (n > 1 && !t.us ? `${e.bot} (${t.name})` : e.bot);
function cupRow(key, cup, teams, s, started) {
  const m = CUPS[key], rm = key === "real_money", us = teams[0].name;
  if (key === "prediction" && !predOn(cup)) {
    const ours = s.competitors.find(c => c.bucket === "prediction");
    return boardRow(m, key, el("span", { class: "muted" }, "Off for now"), "", ours ? `${ours.name} races in the Moonshot Cup` : "No prediction bots yet", "off", us,
      el("p", { class: "small" }, ours ? `Only one team has a prediction bot, so ${ours.name} races in the Moonshot Cup. This cup turns on (and the total goes to 11 points) once a second team enters one.`
        : "No team has entered a prediction-market bot."));
  }
  const ent = teams.map(t => (t.state === "in" ? entries(cup, key, t, s) : []));
  const val = e => (rm ? (e.eligible && e.score !== null ? e.score : null) : e.r);
  const all = ent.flat().filter(e => val(e) !== null), top = Math.max(rm ? 0.1 : 0.01, ...all.map(e => Math.abs(val(e))));
  const win = started && cup ? winnersOf(cup, key) : [], later = joining(s).filter(c => c.bucket === key);
  const rmv = v => (v > 0 ? `score ${v.toFixed(2)}` : `${pct(v)} return`);
  // Each team's headline entry: the best scored one (Real-Money: qualified first, then the highest return).
  const cmp = (a, b) => (rm ? (val(b) ?? -9) - (val(a) ?? -9) || b.r - a.r : b.at - a.at);
  const bestOf = teams.map((t, i) => ({ t, e: [...ent[i]].sort(cmp)[0] })).filter(x => x.e);
  const mine = bestOf.find(x => x.t.us), theirs = bestOf.filter(x => !x.t.us).sort((a, b) => cmp(a.e, b.e))[0];
  const sp = n => num(((cup && cup.sp) || {})[n], null);
  const n = teams.filter(t => !t.us && t.state === "in").length;
  const say = x => who(x.e, x.t, n) + " " + (!rm ? usd(x.e.at) : val(x.e) !== null ? rmv(val(x.e)) : x.e.beats_sp ? "needs a daily curve"
    : sp(x.t.name) !== null ? `${usd(sp(x.t.name) - x.e.at)} short of the S&P 500` : "trails the S&P 500");
  const order = bestOf.filter(x => !rm || val(x.e) !== null).sort((a, b) => (rm ? val(b.e) - val(a.e) : b.e.at - a.e.at));
  const d = order.length > 1 ? (rm ? val(order[0].e) - val(order[1].e) : order[0].e.at - order[1].e.at) : null;
  const margin = !win.length || d === null ? (rm && win.length ? "Only one qualifies" : "") : rm ? (val(order[1].e) > 0 ? `${d.toFixed(2)} score` : `${(d * 100).toFixed(1)} pts`) : usd(d);
  let st = !started || !cup ? "wait" : "open";
  if (st === "open" && mine) {
    const weLead = win.includes(us), near = !theirs ? false : rm ? val(mine.e) !== null && val(theirs.e) !== null && Math.abs(val(mine.e) - val(theirs.e)) < CLOSE_S
      : Math.abs(mine.e.at - theirs.e.at) / Math.max(mine.e.at, theirs.e.at) < CLOSE_V;
    const spNear = rm && !win.length && (mine.e.beats_sp || (sp(us) && (sp(us) - mine.e.at) / sp(us) < CLOSE_V));
    st = win.length ? (near || (weLead && win.length > 1) ? "close" : weLead ? "ours" : "behind") : spNear ? "close" : "open";
  } else if (st === "open" && win.length) st = "behind";
  const line = !started || !cup ? `Ours: ${mine ? ent[0].map(e => e.bot).join(", ") : "no bot yet"}` : [mine ? el("b", {}, say(mine)) : "No bot entered", theirs ? [" vs ", say(theirs)] : ""];
  const soon = later.length ? el("span", { class: "muted" }, ` (+ ${later.map(c => c.name).join(", ")} from ${later[0].joins})`) : null;
  const call = !started ? "Scored from the opening bell." : !cup ? "Scored at the next scoreboard update."
    : win.length > 1 ? `Tied: ${win.join(" and ")} split it.` : win.length ? "" : rm ? "Up for grabs: the first Real-Money bot to pass the S&P 500 takes the lead." : "Not awarded yet.";
  return boardRow(m, key, leadOf(win, teams, started, cup), margin, [line, soon], st, us, call ? el("p", { class: "small cg-call" }, call) : null, cells(teams.map((t, i) => {
    const lead = win.includes(t.name), pts = m.pts / Math.max(1, win.length);
    if (t.state !== "in") return cell(t, false, 0, el("span", { class: "small muted" }, status[t.state]));
    // Our entries that join later (Jan 1: Distortion isn't in the practice run): named in our cell, with the day.
    const soonP = t.us ? later.map(c => el("p", { class: "small muted cg-soon" }, `${c.name} joins at the opening bell, ${c.joins}.`)) : [];
    if (!ent[i].length) return cell(t, false, 0, soonP.length ? soonP : el("span", { class: "small muted" }, "No bot entered"));
    return cell(t, lead, pts, el("ul", { class: "cg-bots" }, ent[i].map(e => {
      const v = val(e), label = !started ? "not started" : rm ? (v !== null ? rmv(v) : e.beats_sp ? "no daily curve yet" : "behind S&P 500") : pct(e.r);
      const bar = rm ? el("span", { class: "cb rm" + (v === null ? " out" : ""), role: "img", "aria-label": `${e.bot}: ${label}` },
          v === null ? null : el("i", { style: `width:${Math.max(2, v / top * 100)}%;background:var(--series-${t.i + 1})` }))
        : el("span", { class: "cb", role: "img", "aria-label": `${e.bot}: ${label}` },
          el("i", { style: `left:${e.r < 0 ? 50 - Math.abs(e.r) / top * 50 : 50}%;width:${Math.abs(e.r) / top * 50}%;background:var(--series-${t.i + 1})` }));
      return el("li", {}, el("span", { class: "cg-bot" }, e.bot), el("span", { class: "cr-v" + (rm ? "" : e.r > 0.00005 ? " up" : e.r < -0.00005 ? " down" : "") }, label), bar,
        rm && started ? el("span", { class: "cr-sub muted" }, `${pct(e.r)} return, worst drop ${e.max_dd === null ? "not known" : pct(-Math.abs(e.max_dd))}, ${e.beats_sp ? "beats" : "trails"} the S&P 500`) : null);
    })), ...soonP);
  })));
}
const DEPTH = { emoji: "🏅", title: "Depth bonuses", pts: 2, how: "1 pt each, for teams with 3+ Real-Money and Active Alpha bots: most beating the S&P 500, best average value." };
function depthRow(cup, teams, s, started) {
  const dep = (cup && cup.depth) || {}, us = teams[0].name;
  const ws = started ? winnersOf(cup, "bonus_share") : [], wa = started ? winnersOf(cup, "bonus_average") : [];
  const info = teams.map(t => { const x = dep[t.name], n = x ? num(x.n, 0) : 0, share = x ? num(x.share, null) : null;
    return { t, n, share, k: share === null ? 0 : Math.round(share * n), avg: x ? num(x.average, null) : null }; });
  const ok = info.filter(x => x.t.state === "in" && x.share !== null), mine = ok.find(x => x.t.us);
  const theirs = ok.filter(x => !x.t.us).sort((a, b) => b.share - a.share || b.avg - a.avg)[0];
  const byK = [...ok].sort((a, b) => b.k - a.k), byA = [...ok].sort((a, b) => b.avg - a.avg);
  const win = [...new Set([...ws, ...wa])], both = ws.length === 1 && wa.length === 1 && ws[0] === wa[0];
  const lead = !started || !cup ? leadOf([], teams, started, cup) : both ? leadOf(ws, teams, true, cup) : win.length ? `Split: ${win.join(", ")}` : leadOf([], teams, true, cup);
  const margin = byK.length > 1 ? [`${byK[0].k - byK[1].k} bot${byK[0].k - byK[1].k === 1 ? "" : "s"}`, el("small", {}, `${usd(byA[0].avg - byA[1].avg)} avg`)] : "";
  const pts = n => (ws.includes(n) ? 1 / ws.length : 0) + (wa.includes(n) ? 1 / wa.length : 0), ours = pts(us);
  const near = mine && theirs && (Math.abs(mine.k - theirs.k) <= 1 || Math.abs(mine.avg - theirs.avg) / Math.max(mine.avg, theirs.avg) < CLOSE_V);
  const st = !started || !cup ? "wait" : !win.length ? "open" : ours >= 2 && !near ? "ours" : ours > 0 || near ? "close" : "behind";
  const say = (x, long) => `${x.k} of ${x.n}${long ? " beat the S&P 500" : ""}, avg ${usd(x.avg)}`;
  // Our Real-Money and Active Alpha bots not in this race (Jan 1: Distortion joins on Jan 4) count toward depth later.
  // Counted against our Season 1 cup roster's Real-Money and Active Alpha entries.
  const dq = b => ["real_money", "active_alpha"].includes(b), later = joining(s).filter(c => dq(c.bucket));
  const ros = Object.entries(state.summary.cup_entry?.roster || {}).filter(([, b]) => dq(b)), here = new Set(s.competitors.map(c => c.id));
  const soon = later.length ? `${ros.filter(([id]) => here.has(id)).length} of ${ros.length} counted: ${later.map(c => c.name).join(", ")} join${later.length > 1 ? "" : "s"} ${later[0].joins}` : "";
  const line = mine ? [el("b", {}, say(mine, 1)), theirs ? [" vs ", say(theirs)] : "", soon ? el("span", { class: "muted" }, ` (${soon})`) : ""] : !cup ? "Scored from the opening bell" : "We need 3 Real-Money and Active Alpha bots";
  const call = !started ? "Scored from the opening bell." : !cup ? "Scored at the next scoreboard update."
    : ws.length || wa.length ? `Most beating the S&P 500: ${ws.join(" and ") || "nobody yet"}. Best average: ${wa.join(" and ") || "nobody yet"}.` : "Not awarded yet: no team has 3 Real-Money and Active Alpha bots.";
  return boardRow(DEPTH, "depth", lead, margin, line, st, us, el("p", { class: "small cg-call" }, call), cells(info.map(({ t, n, share, avg }) => {
    if (t.state !== "in") return cell(t, false, 0, el("span", { class: "small muted" }, status[t.state]));
    const p = pts(t.name), note = t.us && soon ? el("p", { class: "small muted cg-soon" }, soon + ".") : null;
    if (share === null) return cell(t, false, 0, el("span", { class: "small muted" }, !cup ? "Not scored yet" : `Only ${n} bot${n === 1 ? "" : "s"}: needs 3`), note);
    return cell(t, p > 0, p, el("span", { class: "small" }, `${Math.round(share * n)} of ${n} beat the S&P 500`),
      el("span", { class: "cb rm", role: "img", "aria-label": `${t.name}: ${Math.round(share * 100)}% beat the S&P 500` },
        el("i", { style: `width:${Math.max(2, share * 100)}%;background:var(--series-${t.i + 1})` })),
      el("span", { class: "small" }, `Average ${usd(avg)}`), note);
  })));
}

// For a bot card: its cup, and the best rival entry in the same cup (null when no rival has declared one).
export function cupKey(c, cup) { return c.bucket === "prediction" && !predOn(cup) ? "moonshot" : c.bucket; }
export function rivalBest(c, data, s) {
  const cup = cupFor(data, s), key = cupKey(c, cup);
  if (!cup || !CUPS[key]) return null;
  return cupTeams(data, cup).filter(t => !t.us && t.state === "in").map(t => ({ t, e: entries(cup, key, t, s)[0] })).filter(x => x.e)
    .sort((a, b) => b.e.at - a.e.at)[0] || null;
}
