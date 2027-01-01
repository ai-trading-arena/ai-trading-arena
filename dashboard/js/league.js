/* The League tab (nicknames only). */
import { tone, LEAGUE_SLOTS, NY, avatar, dayHash, chartW, color, el, narrow, svg, fmtDate, fmtWDay, getJSON, vsSP, newForSeason1, nyDate, nyDay, optName, pct, pctFine, raceSwitch, recipeWords, state, symInfo, term, tier2Lines, usd, visibleRaces, vsSpFair } from "./ui.js";
import { compareChart, renderRace, replayDays, sparkline, valueOn } from "./charts.js";
import { awardRacePanel, weeksPanel } from "./leaderboard.js";
// "This week in The League" (backlog L1, Dec 28): the first thing a weekly visitor sees. From the curves the race
// already loaded: the podium with rank moves since a week ago, the top mover, a rough week, the closest race and how
// many players beat the S&P 500 this week. Claude's headline (written with the Saturday family summary) leads when it
// is from the last 8 days; otherwise a plain one is made from the numbers.
// The newest close and the close a week before it (null when the season is younger than a week).
function weekBase(live) {
  const days = replayDays(live);
  if (days.length < 2) return null;
  const last = days[days.length - 1], back = new Date(new Date(last + "T12:00:00Z").getTime() - 7 * 864e5).toISOString().slice(0, 10);
  const base = days.filter(d => d <= back).pop() || null;
  return { last, base, then: c => base ? valueOn(c, base, live) : live.starting_cash };
}

function weekCard(live, players, bench) {
  const wb = weekBase(live), started = players.filter(c => c.started);
  if (!wb || started.length < 2) return null;
  const { last, base, then } = wb;
  const rows = started.map(c => ({ c, now: c.after_tax, then: then(c) })).map(r => ({ ...r, d: r.now - r.then, p: r.now / r.then - 1 }));
  const rankNow = [...rows].sort((a, b) => b.now - a.now), rankThen = [...rows].sort((a, b) => b.then - a.then);
  const spP = bench && bench.started ? bench.after_tax / then(bench) - 1 : null;
  const money = v => `${v >= 0 ? "+" : "-"}${usd(Math.abs(v))}`;
  const byMove = [...rows].sort((a, b) => b.d - a.d), top = byMove[0], low = byMove[byMove.length - 1];
  const gaps = rankNow.slice(1).map((r, i) => ({ a: rankNow[i], b: r, g: rankNow[i].now - r.now })).sort((x, y) => x.g - y.g);
  const beat = spP == null ? null : rows.filter(r => r.p > spP).length;
  const lw = ((state.summary.league_week || {})[live.id]) || null;
  const fresh = lw && lw.headline && (new Date(last) - new Date(lw.date)) / 864e5 <= 8;
  const headline = fresh ? lw.headline : top.d > 0 ? `${who(top.c)} had the best week: ${money(top.d)}.` : "A quiet week in The League.";
  // Rank moves only when a week ago meant something: not when everyone was still level (a season's first week), and
  // not for a player who joined during the week. The up/down styles draw the arrow.
  const level = Math.max(...rows.map(r => r.then)) - Math.min(...rows.map(r => r.then)) < 1;
  const joinedSince = c => { const d = state.details[live.id + "/" + c.id], p0 = d && d.curve && d.curve[0]; return !base || (p0 && p0[0].slice(0, 10) > base); };
  const move = r => { if (level || joinedSince(r.c)) return null; const i = rankThen.indexOf(r) - rankNow.indexOf(r);
    const n = Math.abs(i), word = `${n} place${n > 1 ? "s" : ""}`;
    return i ? el("span", { class: "muted", title: `${i > 0 ? "up" : "down"} ${word} since a week ago` }, " (", el("span", { class: tone(i) }, word), ")") : null; };
  return el("section", { class: "panel week-card" },
    el("div", { class: "week-top" }, el("h2", {}, "This week in The League"),
      el("span", { class: "muted small" }, base ? `${fmtDate(base + "T12:00:00")} to ${fmtDate(last + "T12:00:00")}` : `Through ${fmtDate(last + "T12:00:00")}`)),
    el("p", { class: "week-head" }, headline),
    el("ol", { class: "podium" }, rankNow.slice(0, 3).map((r, i) => el("li", {},
      el("span", { class: "medal", "aria-hidden": "true" }, ["🥇", "🥈", "🥉"][i]), el("b", {}, who(r.c)), move(r),
      el("span", { class: "muted" }, ` ${usd(r.now)} · `), el("span", { class: tone(r.d) }, `${money(r.d)} this week`)))),
    el("ul", { class: "week-facts" },
      top.d > 0 ? el("li", {}, "🚀 Top mover: ", el("b", {}, who(top.c)), ` ${money(top.d)} (${pctFine(top.p)})`) : null,
      low !== top && low.d < 0 ? el("li", {}, "🧊 Rough week: ", el("b", {}, who(low.c)), ` ${money(low.d)}. Next week is a new week.`) : null,
      gaps.length ? el("li", {}, "🏁 Closest race: ", el("b", {}, gaps[0].a.c.name), " and ", el("b", {}, gaps[0].b.c.name), `, ${usd(gaps[0].g)} apart`) : null,
      beat != null ? el("li", {}, `📈 ${beat} of ${rows.length} beat the S&P 500 this week (it went ${pctFine(spP)})`) : null,
      ...rows.filter(r => (live.board?.changes[r.c.id] || {}).effective > (base || "") && live.board.changes[r.c.id].effective <= last)
        .map(r => el("li", {}, "🔁 New recipe: ", el("b", {}, who(r.c)), ` switched on ${fmtDate(live.board.changes[r.c.id].effective + "T12:00:00")}`))));
}

// Rank over time (backlog L8, Dec 28): each player's place at every close, in their race color, so a comeback shows.
// A player who hadn't joined yet has no point that day. Emblem and name at the end of each line.
function rankChart(live, players) {
  const days = replayDays(live), started = players.filter(c => c.started);
  if (days.length < 3 || started.length < 3) return null;
  const ids = players.map(x => x.id).sort(), slot = c => LEAGUE_SLOTS[ids.indexOf(c.id) % LEAGUE_SLOTS.length];
  const first = c => { const d = state.details[live.id + "/" + c.id], p0 = d && d.curve && d.curve[0]; return p0 ? p0[0].slice(0, 10) : days[0]; };
  const small = narrow(), n = started.length, W = chartW(720), padL = 8, padR = small ? 34 : Math.min(190, W * 0.38), rowH = 26, H = n * rowH + 20;
  const X = i => padL + i * (W - padL - padR) / (days.length - 1), Y = r => 12 + r * rowH;
  const ranks = days.map(d => { const inn = started.filter(c => first(c) <= d).sort((a, b) => valueOn(b, d, live) - valueOn(a, d, live));
    return Object.fromEntries(inn.map((c, r) => [c.id, r])); });
  const lines = started.map(c => {
    const pts = days.map((d, i) => ranks[i][c.id] == null ? null : [X(i), Y(ranks[i][c.id])]).filter(Boolean);
    const last = pts[pts.length - 1], col = color(slot(c));
    return [svg("polyline", { points: pts.map(p => p.join(",")).join(" "), fill: "none", stroke: col, "stroke-width": 2.5, "stroke-linejoin": "round" }),
      svg("circle", { cx: last[0], cy: last[1], r: 4, fill: col }),
      svg("text", { x: last[0] + 8, y: last[1] + 4, class: "rank-label" }, small ? ((c.profile && c.profile.emblem) || c.name.slice(0, 2)) : `${(c.profile && c.profile.emblem) || ""} ${c.name}`.trim(),
        svg("title", {}, c.name))];
  });
  return el("section", { class: "panel rank-chart" }, el("h3", {}, "📊 Places over time"),
    el("p", { class: "muted small" }, `Each player's place at every close, ${fmtDate(days[0] + "T12:00:00")} to ${fmtDate(days[days.length - 1] + "T12:00:00")}. Top line is first place.`),
    svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "rank-svg", role: "img", "aria-label": `Places over time for ${n} players; now first: ${[...started].sort((a, b) => b.after_tax - a.after_tax)[0].name}` },
      ...[...Array(n).keys()].map(r => svg("line", { x1: padL, x2: W - padR, y1: Y(r), y2: Y(r), class: "rank-grid" })), ...lines.flat()));
}

// Bots corner (backlog L6, Dec 28): how the AI bots handled the same week, from their own race (the practice run
// while League practice runs, Season 1 after), each with its diary line from last night, and the best bot against the
// best player. Uses the bots' curves the Leaderboard already loaded; without them, results since the start.
function botsCorner(live, players) {
  const off = state.summary.seasons.find(s => s.mode === (live.mode === "rehearsal" ? "rehearsal" : "official") && !s.id.startsWith("family"));
  const bots = off ? off.competitors.filter(c => c.started && !c.benchmark && !c.pending) : [];
  if (!bots.length) return null;
  const loaded = bots.every(c => state.details[off.id + "/" + c.id]), wb = loaded ? weekBase(off) : null;
  const pw = live.starting_cash && weekBase(live);
  const wk = (c, s, w) => w ? c.after_tax / w.then(c) - 1 : c.after_tax / s.starting_cash - 1;
  const rows = bots.map(c => ({ c, r: wk(c, off, wb) })).sort((a, b) => b.r - a.r);
  const bestP = players.filter(c => c.started).map(c => ({ c, r: wk(c, live, pw) })).sort((a, b) => b.r - a.r)[0];
  const span = wb ? "this week" : "so far", diary = state.summary.diary;
  const soon = newForSeason1(off);   // Season 1 bots not in the practice run (Jan 1: Distortion)
  return el("section", { class: "panel bots-corner" }, el("h3", {}, "🤖 Bots corner"),
    el("p", { class: "muted small" }, `How the AI bots handled the same market ${span}${diary ? `, in their own words from ${fmtDate(diary.date + "T12:00:00")}` : ""}.`),
    bestP ? el("p", { class: "bc-duel" }, "Best bot ", el("b", {}, rows[0].c.name), ` ${pctFine(rows[0].r)} vs best player `, el("b", {}, bestP.c.name), ` ${pctFine(bestP.r)}: `,
      el("b", {}, bestP.r > rows[0].r ? "the family wins this round." : "the bots win this round.")) : null,
    el("ul", { class: "bc-list" }, rows.map(({ c, r }) => el("li", {},
      el("span", { class: "bc-name" }, avatar(c), " ", c.name), el("span", { class: tone(r) }, pctFine(r)),
      diary && diary.lines && diary.lines[c.id] ? el("span", { class: "bc-say muted" }, `"${diary.lines[c.id]}"`) : null)),
      ...soon.map(c => el("li", { class: "bc-soon" }, el("span", { class: "bc-name" }, avatar(c), " ", c.name),
        el("span", { class: "muted" }, "new, joins Jan 4")))));
}

// When a player who hasn't traded yet starts: the next market open, unless this race ends first (Jan 1: Tech Check
// joined after the practice run's last trading day), then The League's own start.
function startsText(live) {
  const closed = (state.summary.market_day || {}).closed || {}, end = new Date(live.end);
  const d = new Date(); d.setUTCHours(d.getUTCHours() + 1);
  for (let i = 0; i < 10; i++, d.setUTCDate(d.getUTCDate() + 1)) {
    const day = nyDay(d), wd = new Date(day + "T12:00:00Z").getUTCDay();
    if (wd === 0 || wd === 6 || closed[day]) continue;
    if (new Date(day + "T14:30:00Z") > end) break;
    return "Joins at the next update on a market day";
  }
  const lg = state.summary.seasons.find(s => s.mode === "family");
  return lg ? `First trades when The League starts, ${fmtDate(lg.start)}` : "Joins when the next race starts";
}

// Standings at a glance (owner, Dec 29): rank, player, return after tax and against the S&P 500, a crown on the leader
// and places moved since the previous close, then the commentary: one line from each pool arena/site.py wrote
// (league_board), picked by the New York date so a daily visit reads fresh.
const daily = (pool, k) => pool[dayHash(k) % pool.length];
const who = c => [(c.profile && c.profile.emblem) || "", c.name].join(" ").trim();
function standings(live, bd, bench, off, bestBot) {
  const by = Object.fromEntries(live.competitors.map(c => [c.id, c])), rows = bd.table.map(r => ({ ...r, c: by[r.id] })).filter(r => r.c);
  const lead = rows[0].c, ln = bd.lines.map(daily);
  return el("section", { class: "panel lg-stand" }, el("h2", {}, live.mode === "rehearsal" ? "League practice standings" : "The League standings"),
    el("p", { class: "lg-lead" }, el("b", {}, lead.name), bd.gap < 1 ? ` and ${rows[1].c.name} are level at the top.` : ` leads at ${pctFine(lead.return_pct || 0)} after tax, ${usd(bd.gap)} ahead of ${rows[1].c.name}${bd.lead_n >= 2 ? ` (${bd.lead_n} closes running)` : ""}.`),
    el("ol", { class: "lg-table" }, [...rows.map(r => el("li", { class: r.rank === 1 ? "lead" : "" },
      el("span", { class: "lg-rk" }, r.rank), el("b", { class: "lg-nm" }, who(r.c), r.rank === 1 ? el("span", { role: "img", "aria-label": "leading" }, " 👑") : null),
      el("span", { class: "lg-ret " + (r.c.return_pct > 0 ? "up" : r.c.return_pct < 0 ? "down" : "") }, pctFine(r.c.return_pct || 0)),
      el("span", { class: "lg-sp muted" }, r.vs_sp == null ? "" : vsSP(r.vs_sp)),
      el("span", { class: "lg-mv " + tone(r.move, 0.5, "muted"), title: "places moved since the previous close" },
        r.move == null ? "new" : r.move ? Math.abs(r.move) : "="))),
      // Players who haven't traded yet (Jan 1: Tech Check joined after practice's last trading day): listed, unranked.
      ...live.competitors.filter(c => !c.benchmark && !rows.some(r => r.id === c.id)).map(c => el("li", { class: "waiting" },
        el("span", { class: "lg-rk muted" }, "·"), el("b", { class: "lg-nm" }, who(c)),
        el("span", { class: "lg-wait muted" }, live.mode === "rehearsal" ? "Starts with The League on Jan 4" : "Waiting for its first trade")))]),
    ln.length ? el("p", { class: "lg-quip" }, "🎙️ ", ln[0]) : null,
    ln.length > 1 ? el("ul", { class: "lg-since" }, el("li", { class: "muted" }, bd.prev ? `Since the ${fmtWDay(bd.prev + "T12:00:00")} close:` : "Lately:"), ln.slice(1).map(t => el("li", {}, t))) : null,
    el("p", { class: "muted small" }, `Bars to beat: S&P 500 ${bench && bench.started ? pct(bench.return_pct) : "not started"} · best AI bot${off && off.mode === "rehearsal" ? " (practice)" : ""} `,
      bestBot ? `${bestBot.name} ${pct(bestBot.return_pct)}` : "not started", ". Returns are after tax; arrows show places moved since the previous close."));
}
// Category crowns (owner, Dec 29): award-style superlatives from the race's own numbers (arena/site.py), ties share.
function crowns(live, bd) {
  const by = Object.fromEntries(live.competitors.map(c => [c.id, c]));
  return bd.cats.length ? el("section", { class: "panel lg-crowns" }, el("h3", {}, "👑 Category crowns"),
    el("ul", {}, bd.cats.map(k => el("li", {}, el("span", { class: "lg-ic", "aria-hidden": "true" }, k.icon), el("b", {}, k.title),
      el("span", { class: "lg-win" }, "👑 ", k.ids.map(i => by[i] ? who(by[i]) : i).join(" & ")), el("span", {}, k.text), el("span", { class: "muted small" }, k.how))))) : null;
}
// What they changed (owner, Dec 29): the latest recipe change and how it has gone since, against the S&P 500.
// Short, not both recipes read back in full (owner, Jan 1: it swamped the card): the player's one-line style for a
// switch that's coming, else the new recipe's first sentence.
const firstSentence = t => { const s = recipeWords(t || ""); const i = s.search(/\.\s/); return i > 0 ? s.slice(0, i + 1) : s; };
function changeLine(ch, pr = {}) {
  if (!ch) return null;
  const on = fmtDate(ch.effective + "T12:00:00");
  return el("p", { class: "fam-change" }, el("b", {}, ch.since == null ? `🔁 Switching on ${on}: ` : `🔁 Changed ${on}: `),
    (ch.since == null && pr.style) || firstSentence(ch.words) || "a new recipe",
    ch.since == null ? "" : [" Since then ", el("span", { class: tone(ch.since) }, pctFine(ch.since)), ch.sp == null ? "" : ` vs the S&P 500's ${pctFine(ch.sp)}`, "."]);
}

// Built-in rivalries (backlog L4, Dec 28): pairs from reports/league_profiles.json, like Hype Hunter (shorts five
// stocks) vs The Kneecapper (owns the same five). A rope pulled toward whoever is ahead for the season, with both
// players' week and season in dollars.
function rivalryPanels(live) {
  const wb = weekBase(live), byId = Object.fromEntries(live.competitors.map(c => [c.id, c]));
  return (state.summary.league_rivalries || []).filter(r => byId[r.a] && byId[r.b] && byId[r.a].started && byId[r.b].started).map(r => {
    const a = byId[r.a], b = byId[r.b], start = live.starting_cash;
    const season = c => c.after_tax - start, week = c => wb ? c.after_tax - wb.then(c) : season(c);
    const gap = season(a) - season(b), money = v => `${v >= 0 ? "+" : "-"}${usd(Math.abs(v))}`;
    const pos = 50 + Math.max(-44, Math.min(44, gap / (start * 0.05) * 44));   // a $5,000 gap pulls the rope all the way
    const side = (c, right) => el("div", { class: "riv-side" + (right ? " r" : "") },
      el("span", { class: "riv-emblem", "aria-hidden": "true" }, (c.profile && c.profile.emblem) || ""), el("b", {}, c.name),
      el("span", { class: tone(week(c)) }, `${money(week(c))} this week`),
      Math.abs(week(c) - season(c)) >= 1 ? el("span", { class: "muted small" }, `${money(season(c))} so far`) : null);
    const lead = Math.abs(gap) < 1 ? "Dead even." : `${gap > 0 ? a.name : b.name} is ahead by ${usd(Math.abs(gap))}.`;
    return el("section", { class: "panel rivalry" }, el("h3", {}, `⚔️ ${r.title || "Rivalry"}`),
      r.text ? el("p", { class: "muted small" }, r.text) : null,
      el("div", { class: "riv-top" }, side(a, false), el("span", { class: "vs-badge" }, "VS"), side(b, true)),
      el("div", { class: "rope", role: "img", "aria-label": lead }, el("span", { class: "rope-l", style: `width:${pos}%` }),
        el("span", { class: "rope-r", style: `width:${100 - pos}%` }), el("i", { class: "knot", style: `left:${pos}%` })),
      el("p", { class: "riv-call" }, lead));
  });
}

// Ideas heading (backlog L5, Dec 28): how many ideas, for which change day, and how far away it is.
function ideasTitle(ideas) {
  const n = ideas && (ideas.ideas || []).length, day = ideas && ideas.for_change;
  if (!n) return "💡 Ideas for the next rebalance";
  const d = day ? Math.ceil((new Date(day + "T09:30:00-05:00") - Date.now()) / 864e5) : null;
  const when = day ? new Date(day + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }) : "the next change day";
  return `💡 ${n} idea${n > 1 ? "s" : ""} for ${when}` + (d != null && d > 0 ? ` (${d} day${d > 1 ? "s" : ""} away)` : "");
}

// Heat strip (backlog L2, L3, Dec 28): every holding as a tile, as wide as its share and colored by its move over about
// a week (green up, red down, stronger for bigger moves), tap a tile for the numbers; plus the week's best and worst.
function heatStrip(all, name) {
  // A short gains when its stock falls (Dec 28: The Kneecapper's shorts showed green when they cost it), so every
  // tile, color and best/worst uses the move for the player: the stock's week, flipped for a short.
  const wk = all.filter(p => typeof p.week === "number" && Math.abs(p.weight) > 0.005).map(p => ({ ...p, week: p.short ? -p.week : p.week }));
  if (wk.length < 2) return null;
  // Color = this week's move (owner, Dec 28: small moves all looked alike): full strength at +/-5%, square-root curve
  // so a 0.5% week and a 2% week differ. Width = share of the portfolio.
  const tone = v => Math.abs(v) < 0.0005 ? "var(--surface-2)" : toneOf(v);
  const toneOf = v => { const a = Math.sqrt(Math.min(1, Math.abs(v) / 0.05)); return `color-mix(in srgb, ${v >= 0 ? "var(--up)" : "var(--down)"} ${Math.round(14 + a * 74)}%, var(--surface-2))`; };
  // A label's leading symbol: an emoji, or any other sign such as ₿ (Dec 28: "₿ MicroStrategy" showed its ticker).
  const icon = p => { const m = name(p.sym).match(/^([^\p{L}\p{N}\s]+)\s/u); return m ? m[1] : ""; };
  // Each tile: its emoji (the holdings list below pairs it with the name) or ticker, and the week's move when it fits.
  const label = p => { const w = Math.abs(p.weight), tag = icon(p) || p.sym.replace("-USD", "");
    if (w >= 0.05) return [el("span", { class: "ht-n" }, tag), el("span", { class: "ht-p" }, pct(p.week))];   // % hides when narrow (CSS)
    return w >= 0.05 ? el("span", { class: "ht-n" }, tag) : ""; };
  const sorted = [...wk].sort((a, b) => b.week - a.week), best = sorted[0], worst = sorted[sorted.length - 1];
  return el("div", { class: "heat" },
    el("div", { class: "heat-strip", role: "img", "aria-label": "This week, holding by holding: " + wk.map(p => `${name(p.sym).split(":")[0]} ${pct(p.week)}`).join(", ") },
      wk.map(p => el("span", { class: "heat-tile", style: `flex:${Math.abs(p.weight)} 1 0;background:${tone(p.week)}`, title: `${name(p.sym).split(":")[0]}: ${pct(p.week)} this week` }, label(p)))),
    el("p", { class: "heat-note small" }, "This week: best ", el("b", {}, name(best.sym).split(":")[0]), best.short ? " (short)" : "", ` ${pct(best.week)}`,
      worst.week < best.week ? [" · worst ", el("b", {}, name(worst.sym).split(":")[0]), worst.short ? " (short)" : "", ` ${pct(worst.week)}`] : null),
    el("p", { class: "heat-key muted small" }, "Width: share of the money. Color: this week's gain or loss, deeper for bigger", wk.some(p => p.short) ? " (a short gains when its stock falls)." : "."));
}

// A League player's card, built from their own intro (L0, owner Dec 28: "use the info to jazz up the entries"):
// their emblem and tagline, their holdings under their own names with how each has done since it was bought, their
// rule by its own name, and their sign-off, in the player's own color. The full intro is one tap away (the popup).
const sinceBought = p => p.cost ? p.unrealized / Math.abs(p.cost) : null;
// Badges (backlog L7, Dec 28): earned from the race's own numbers, explained on tap (title), never a "worst" badge.
// Top mover this week, beat the S&P 500 N weeks running, comeback (bottom half to the top 3), steady hands (a safety
// net that hasn't needed to fire), closest to the S&P 500.
function badges(live, players, bench) {
  const out = {}, add = (id, icon, label, why) => (out[id] = out[id] || []).push({ icon, label, why });
  const started = players.filter(c => c.started), days = replayDays(live);
  if (started.length < 2 || days.length < 2) return out;
  const wb = weekBase(live);
  const week = started.map(c => ({ c, d: c.after_tax - wb.then(c) })).sort((a, b) => b.d - a.d);
  if (week[0].d > 0) add(week[0].c.id, "🚀", "Top mover", `Best week in The League: +${usd(week[0].d)}.`);
  // Weekly closes (the last close of each Mon-Sun week): beat the S&P 500 how many weeks in a row, newest first.
  const wk = d => { const t = new Date(d + "T12:00:00Z"); return new Date(t.getTime() - ((t.getUTCDay() + 6) % 7) * 864e5).toISOString().slice(0, 10); };
  const ends = days.filter((d, i) => i === days.length - 1 || wk(days[i + 1]) !== wk(d));
  if (bench && bench.started && ends.length >= 2) for (const c of started) {
    let n = 0;
    for (let i = ends.length - 1; i > 0; i--) {
      const a = valueOn(c, ends[i - 1], live), b = valueOn(c, ends[i], live), sa = valueOn(bench, ends[i - 1], live), sb = valueOn(bench, ends[i], live);
      if (b / a > sb / sa) n++; else break;
    }
    if (n >= 2) add(c.id, "📈", `${n} weeks beating the S&P`, `Beat the S&P 500 ${n} weeks in a row.`);
  }
  // Comeback: in the bottom half at some close, in the top 3 now.
  const now = [...started].sort((a, b) => b.after_tax - a.after_tax).map(c => c.id);
  const firstDay = c => { const d = state.details[live.id + "/" + c.id], p0 = d && d.curve && d.curve[0]; return p0 ? p0[0].slice(0, 10) : days[0]; };
  for (const id of now.slice(0, 3)) {
    // Only days when this player and at least 4 players were in, after the first two days (ranks are noise then).
    const low = days.slice(2).some(d => {
      const inn = started.filter(c => firstDay(c) <= d), mine = days.indexOf(firstDay(started.find(c => c.id === id)));
      if (inn.length < 4 || !inn.some(c => c.id === id) || days.indexOf(d) < mine + 2) return false;   // not its first two days
      return inn.sort((a, b) => valueOn(b, d, live) - valueOn(a, d, live)).map(c => c.id).indexOf(id) >= Math.ceil(inn.length / 2);
    });
    if (low) add(id, "🔄", "Comeback", "Was in the bottom half, now in the top 3.");
  }
  for (const c of started) {
    const p = c.profile || {};
    if (p.rule && /stop|fall|drop|climbs/i.test(p.rule.text || "") && !(c.stops || []).length && days.length >= 5)
      add(c.id, "🧘", "Steady hands", `${p.rule.name || "The safety net"} hasn't needed to fire yet.`);
  }
  if (bench && bench.started) {
    const close = started.map(c => ({ c, g: Math.abs(vsSp(c, bench)) })).sort((a, b) => a.g - b.g)[0];
    if (close) add(close.c.id, "🎯", "Closest to the S&P", `Within ${usd(close.g)} of the S&P 500 over the same days.`);
  }
  for (const id in out) out[id] = out[id].slice(0, 3);   // three at most, so a card never turns into a badge wall
  return out;
}

// What's coming (L12, Dec 28): earnings dates for stocks players hold and the Fed and CPI days, next 7 days.
const dayName = d => new Date(d + "T12:00:00").toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" });
const stockName = s => (symInfo(s) || [s])[0];
function comingPanel(live, players) {
  const cu = live.coming_up;
  if (!cu) return null;
  const who = Object.fromEntries(players.map(c => [c.id, c]));
  const bySym = {};
  for (const [id, rows] of Object.entries(cu.players || {})) for (const r of rows) (bySym[r.sym] = bySym[r.sym] || { date: r.date, holders: [] }).holders.push([who[id], r.weight]);
  const items = [
    ...(cu.market || []).map(e => ({ date: e.date, node: [el("b", {}, e.kind === "fed" ? "🏛️ Fed rate decision" : "🧾 Inflation report (CPI)"), ` ${dayName(e.date)}. ${e.kind === "fed" ? "Interest-rate news can swing everyone." : "Inflation news can move stocks and bonds."}`] })),
    ...Object.entries(bySym).map(([s, v]) => ({ date: v.date, node: [el("b", {}, `📣 ${stockName(s)} reports earnings`), ` ${dayName(v.date)}. Held by `,
      ...v.holders.filter(h => h[0]).sort((a, b) => b[1] - a[1]).flatMap((h, i) => [i ? ", " : "", el("span", {}, `${(h[0].profile || {}).emblem || ""} ${h[0].name}`), ` (${Math.round(h[1] * 100)}%)`]), "."] })),
  ].sort((a, b) => a.date < b.date ? -1 : 1);
  if (!items.length) return null;
  return el("section", { class: "panel coming" }, el("h3", {}, "📅 Coming up this week"),
    el("ul", { class: "coming-list" }, items.map(x => el("li", {}, ...x.node))),
    el("p", { class: "muted small" }, "Earnings days can move a stock 5 to 10% in a day, up or down. Dates come from public calendars and can shift."));
}

// An option under the player's own label for it (Jan 1: "GLD call option, $310, ends Apr 16" read like a contract):
// labels["GLD call"] plus the strike and end date, short.
function optLabel(sym, labels) {
  const m = /^(\S+) \d{4}-(\d{2})-(\d{2}) ([CP]) ([\d.]+)$/.exec(sym), lab = m && labels[`${m[1]} ${m[4] === "C" ? "call" : "put"}`];
  return lab ? `${lab} ($${m[5]}, ${fmtDate(`2000-${m[2]}-${m[3]}T12:00:00`)})` : null;
}
function playerCard(c, i, live, bench, players, earned = [], bd) {
  const pr = c.profile || {}, labels = pr.labels || {};
  const ids = players.map(x => x.id).sort(), slot = LEAGUE_SLOTS[ids.indexOf(c.id) % LEAGUE_SLOTS.length];
  const name = sym => labels[sym] || optLabel(sym, labels) || optName(sym) || (symInfo(sym) || [sym])[0];
  // A spread's two legs show as one line (tier2Lines), not as two holdings.
  const all = (c.positions || []).filter(p => !p.spread).sort((a, b) => Math.abs(b.value) - Math.abs(a.value)), held = all.slice(0, 8);
  const gap = bench && bench.started && c.started ? vsSp(c, bench) : null;
  return el("article", { class: "fam-card", id: "fam-" + c.id, tabindex: "-1", style: `--acc:${color(slot)}` },
    el("div", { class: "fam-top" }, el("span", { class: "rank" }, c.started ? `#${i + 1}` : ""),
      pr.emblem ? el("span", { class: "fam-emblem", "aria-hidden": "true" }, pr.emblem) : null,
      el("div", { class: "fam-id" }, el("h3", {}, c.name),
        pr.tagline ? el("p", { class: "fam-tag" }, pr.tagline) : pr.style ? el("p", { class: "fam-tag" }, pr.style) : null)),
    earned.length ? el("div", { class: "fam-badges" }, earned.map(b => el("details", { class: "fam-badge" },
      el("summary", {}, `${b.icon} ${b.label}`), el("span", { class: "fam-badge-why" }, b.why)))) : null,
    el("div", { class: "fam-score" }, el("div", { class: "value" }, usd(c.after_tax)),
      c.started ? el("div", { class: "chg " + tone(c.return_pct || 0, 0.00005, "flat") }, `${pctFine(c.return_pct || 0)} `, term("after tax"),
        gap !== null ? el("span", { class: "muted" }, ` · ${Math.abs(gap) < 0.5 ? "about even with" : gap > 0 ? "beating" : "behind"} the S&P 500`) : null)
        : el("div", { class: "chg flat" }, live.status === "upcoming" ? "Starts with everyone on opening day" : startsText(live))),
    pr.latest ? el("p", { class: "fam-latest" }, el("b", {}, "This week: "), pr.latest.text) : null,
    changeLine(bd && bd.changes[c.id], pr),
    heatStrip(all, name),
    held.length ? el("ul", { class: "fam-holdings", "aria-label": "What it owns now" }, held.map(p => {
      const g = sinceBought(p);
      return el("li", {}, el("span", { class: "h-name" }, name(p.sym), p.short ? el("span", { class: "muted" }, " (short)") : null),
        el("span", { class: "h-w" }, `${Math.round(Math.abs(p.weight) * 100)}%`),
        el("span", { class: "h-g " + (g == null ? "flat" : tone(g, 0.0005, "flat")), title: "since it was bought" }, g == null ? "" : pct(g)));
    })) : c.plan ? el("ul", { class: "fam-holdings plan", "aria-label": "What it will buy" }, Object.entries(c.plan).slice(0, 8).map(([s, w]) =>
      el("li", {}, el("span", { class: "h-name" }, name(s)), el("span", { class: "h-w" }, `${Math.round(w * 100)}%`), el("span", { class: "h-g flat" }, ""))))
      : c.recipe ? el("p", { class: "small" }, recipeWords(c.recipe)) : null,
    !held.length && c.plan && Object.keys(c.plan).length > 8 ? el("p", { class: "muted small" }, `+${Object.keys(c.plan).length - 8} more`) : null,
    all.length > held.length ? el("p", { class: "muted small" }, `+${all.length - held.length} more`) : null,
    tier2Lines(c),
    pr.rule ? el("p", { class: "fam-rule" }, el("b", {}, (pr.rule.name || "Rule") + ": "), pr.rule.text) : null,
    c.stop_watch ? el("p", { class: "fam-net" + (c.stop_watch.gap < 0.03 ? " near" : "") }, `🪢 ${(pr.rule && pr.rule.name) || "Safety net"}: closest is ${name(c.stop_watch.sym).split(":")[0]}, `,
      el("b", {}, `${(Math.max(0, c.stop_watch.gap) * 100).toFixed(1)}%`), " from its stop.") : null,
    ((live.coming_up || {}).players || {})[c.id] ? el("p", { class: "fam-coming" }, "📅 Coming up: ",
      live.coming_up.players[c.id].map((r, k) => [k ? "; " : "", el("b", {}, name(r.sym)), ` reports ${dayName(r.date).split(",")[0]} (${Math.round(r.weight * 100)}% of it)`]).flat(), ".") : null,
    // Stop tracker (L10): what each stop that fired did, in the player's own rule name.
    (c.stops || []).length ? el("ul", { class: "fam-stops" }, c.stops.slice().reverse().map(x => {
      const nm = name(x.sym).split(":")[0], when = fmtDate(x.day + "T12:00:00"), px = v => usd(v, v < 10 ? 2 : 0);
      const verdict = Math.abs(x.saved) < 1 ? "about even" : x.saved > 0 ? `saved ${usd(x.saved)}` : `cost ${usd(-x.saved)}`;
      return el("li", {}, `${(pr.rule && pr.rule.name) || "Safety net"} ${x.short ? "bought back" : "sold"} ${nm} on ${when} at ${px(x.price)}; `,
        x.how === "bought back" ? `${x.short ? "the bet came back" : "it came back"} at ${px(x.later)}: ` : `it's at ${px(x.later)} now: `,
        el("b", { class: tone(x.saved, 1) }, verdict), x.how === "now" ? " so far." : ".");
    })) : null,
    c.borrowed > 1 ? el("p", { class: "muted small" }, `Borrowing ${usd(c.borrowed)} on margin.`, c.margin_calls ? ` ${c.margin_calls} margin call${c.margin_calls === 1 ? "" : "s"} so far.` : "") : null,
    el("details", { class: "ideas" }, el("summary", {}, ideasTitle(c.ideas)),
      c.ideas && (c.ideas.ideas || []).length ? [el("ol", { class: "idea-cards" }, c.ideas.ideas.map(x => el("li", { class: "idea-card" },
        typeof x === "string" ? x : [x.text || "", x.what_if ? el("span", { class: "idea-what-if" }, x.what_if) : null]))),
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
  if (now > close.getTime() || now > new Date(lg.start).getTime()) return changeBanner(lg, now);
  const days = Math.ceil((close.getTime() - now) / 864e5);
  const when = close.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: NY });
  return el("section", { class: "panel entries", role: "note" },
    el("b", {}, days <= 1 ? "Last day to join The League!" : `${days} days left to join The League.`),
    el("span", {}, ` Entries close ${when}, and no new players can join after that. Describe a portfolio in your own words and text it to the League organizer, to start with everyone on ${nyDate(lg.start)}.`));
}
// After entries close (L15, Dec 28): the next monthly change window. Changes are sent before the 1st and switch on
// at that day's first trading update; in the last week before a change day the banner says so loudly.
function changeBanner(lg, now) {
  const next = (lg.change_days || []).map(d => new Date(d + "T09:30:00-05:00")).find(d => d.getTime() > now);
  if (!next || now > new Date(lg.end).getTime()) return null;
  const days = Math.ceil((next.getTime() - now) / 864e5);
  const when = next.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: NY });
  if (days > 7) return null;
  return el("section", { class: "panel entries", role: "note" },
    el("b", {}, days <= 1 ? "Change day is tomorrow!" : `${days} days to the next change day.`),
    el("span", {}, ` Want a different portfolio? Text your change to the League organizer before ${when}; it switches on that morning. Check your card's "Ideas for the next rebalance" first.`));
}

// Season progress (L13, Dec 28): week N of the season, the next change day, days to the finish.
function progressStrip(live) {
  const start = new Date(live.start).getTime(), end = new Date(live.end).getTime(), now = Date.now();
  if (now < start || now > end) return null;
  const weeks = Math.max(1, Math.round((end - start) / (7 * 864e5)));   // 13 for the League, 2 for its practice run
  const week = Math.min(weeks, Math.floor((now - start) / (7 * 864e5)) + 1), left = Math.ceil((end - now) / 864e5);
  const next = (live.change_days || []).map(d => new Date(d + "T09:30:00-05:00")).find(d => d.getTime() > now);
  const fmt = d => d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: NY });
  return el("div", { class: "progress-strip", role: "note" },
    el("span", {}, el("b", {}, `Week ${week} of ${weeks}`)),
    next ? el("span", {}, `Next change day: ${fmt(next)}`) : null,
    el("span", {}, `${left} day${left === 1 ? "" : "s"} to the finish (${fmt(new Date(end))})`),
    el("div", { class: "pbar", "aria-hidden": "true" }, el("span", { style: `width:${Math.round((now - start) / (end - start) * 100)}%` })));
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
  const bd = live.board;
  box.replaceChildren(pick, ...[entriesBanner()].filter(Boolean),
    bd ? standings(live, bd, bench, off, bestBot) : el("section", { class: "hero" }, el("div", { class: "hero-main" }, el("small", {}, live.mode === "rehearsal" ? "League practice" : "The League"),
        el("div", { class: "hero-num" }, lead ? usd(lead.after_tax) : `${players.length} player${players.length === 1 ? "" : "s"}`),
        el("p", {}, lead ? leadLine(lead, bench) : `Everyone starts with $100,000 of pretend money on ${nyDate(live.start)}.`)),
      el("div", { class: "hero-side" }, el("small", {}, "The bars to beat"),
        el("p", {}, `📈 S&P 500: ${bench && bench.started ? pct(bench.return_pct) : "starts " + nyDate(live.start)}`),
        el("p", {}, `🤖 Best AI bot${off && off.mode === "rehearsal" ? " (practice)" : ""}: ${bestBot ? `${bestBot.name} ${pct(bestBot.return_pct)}` : "starts " + nyDate(off ? off.start : live.start)}`))),
    progressStrip(live),
    weekCard(live, players, bench),
    ...[comingPanel(live, players)].filter(Boolean),
    raceBox,
    ...rivalryPanels(live), bd && crowns(live, bd),
    // The players' own cards come right after the race (UX review Dec 28, backlog L14): they are why people visit.
    (b => el("div", { class: "fam-grid" }, ranked.map((c, i) => playerCard(c, i, live, bench, players, b[c.id] || [], bd))))(badges(live, players, bench)),
    ...[botsCorner(live, players), rankChart(live, players), weeksPanel(live, "🏆 Player of the week"), leagueCompare(live), awardRacePanel(live)].filter(Boolean),
    el("section", { class: "panel prose" }, el("h3", {}, "How The League works"),
      el("p", {}, "Each player describes a portfolio in their own words; Claude turns it into a real one and reads it back for approval. Same $100,000 of pretend money, same prices, costs and taxes as the bots. Players can change their portfolio once a month; it switches on the first trading day of the next month."),
      el("p", {}, "Since Dec 24 players can also use the bots' tools, with the same real rules: ", term("leverage", "borrowing"), " (up to 2x, with interest and ", term("margin call", "margin calls"), "), ", term("short", "shorts"), " (a bet that a price falls, with no limit on the loss) and buying calls and puts (", term("option", "options"), ", paid in cash, which can expire worthless). From Jan 4 they can also trade spreads with a limit on the loss (a bought option that covers a sold one, its most it can lose held in cash) and LEAPS, options more than 9 months out, a quarter on margin."),
      el("p", { class: "muted small" }, "Nicknames only. No real names, ever. Pretend money, not investment advice.")));
  // On this tab each player gets their own color and shape (stable by player id), like the bots do.
  const ids = players.map(c => c.id).sort();
  const colored = { ...live, competitors: live.competitors.map(c => c.benchmark ? c : { ...c, color_slot: LEAGUE_SLOTS[ids.indexOf(c.id) % LEAGUE_SLOTS.length] }) };
  renderRace(colored, raceBox);
}

